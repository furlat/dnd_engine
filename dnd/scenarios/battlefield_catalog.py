"""Authored battlefields and their sole deterministic runtime builders."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable, cast
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.world_prop_builders import build_world_prop, settle_world_prop
from dnd.content.items.window_builders import place_window
from dnd.content.items.environment_item_builders import (
    build_control_lever,
    build_directional_door,
    build_directional_wall,
    build_fireball_cannon,
    build_standing_torch,
    build_storage_chest,
    build_wall_torch,
    build_trap_lever,
)
from dnd.core.content.battlefields import (
    BattlefieldDefinition,
    BattlefieldPreview,
    BattlefieldPreviewCell,
    BattlefieldPreviewDirection,
    BattlefieldPreviewObject,
    BattlefieldPreviewObjectKind,
    BattlefieldPreviewTerrain,
    LightLevelName,
)
from dnd.core.gridmap import GridMap, get_map
from dnd.maps.authored_support import authored_support
from dnd.maps.xyz_buildings import battlefield_definition, build_xyz_buildings, document_preview
from dnd.maps import ironcrest, vertical_showdown, xyz_test_map
from dnd.core.base_block import BaseBlock, LightLevel
from dnd.core.base_conditions import BaseCondition
from dnd.core.base_tiles import Tile
from dnd.core.events import (
    EventPhase,
    EventQueue,
    WorldInitializedEvent,
    WorldObjectState,
)
from dnd.core.traversal_connectors import (
    ConnectorActionCostType,
    ConnectorProvocationPolicy,
    TraversalConnectorDefinition,
    TraversalConnectorKind,
)
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.types.display_regions import DisplayRegion
from dnd.types.position import WorldPosition
from dnd.types.world import CardinalDirection
from dnd.types.materials import Material, TileSurface
from dnd.items.consumables import build_healing_potion
from dnd.items.environment import DirectionalDoor, DirectionalWall
from dnd.items.environment_interactables import (
    LeverLink,
    StorageChest,
)
from dnd.blocks.base_item import BaseItem
from dnd.items.torches import WallTorch
from dnd.world_authoring import (
    project_world_connector,
    project_world_object,
    project_world_tile,
)
from dnd.spatial.environmental_conditions import (
    materialize_spike_trap_condition,
)
from dnd.maps.arena_layout import (
    DIFFICULT_TERRAIN_POSITIONS,
    DOOR_DIRECTIONS,
    DOOR_POSITION,
    HEALING_POTION_POSITIONS,
    SPIKE_ZONE_POSITIONS,
    STANDARD_BLOCKING_CHANNELS,
    TRAP_LEVER_POSITION,
    WALL_DIRECTIONS,
    WALL_POSITIONS,
    WALL_TORCH_POSITIONS,
    WATER_POSITIONS,
    StandardArenaObjects,
    StandardBarrierObjects,
    build_standard_arena_environment,
    create_standard_arena_floor,
    place_standard_directional_barrier,
    darken_arena,
)
@dataclass(frozen=True)
class BuiltBattlefield:
    """Runtime objects created for one catalog battlefield."""

    definition: BattlefieldDefinition
    environment: StandardArenaObjects | None
    notable_positions: dict[str, WorldPosition]
    object_uuids: dict[str, UUID]
    spike_traps: tuple[tuple[UUID, tuple[tuple[int, int], ...]], ...] = ()
    regions: tuple[DisplayRegion, ...] = ()   # authored display regions (an opus map); () for other builders


def _battlefield(
    battlefield_id: str,
    title: str,
    tags: tuple[str, ...],
    light_level: LightLevelName,
    capabilities: tuple[str, ...],
) -> BattlefieldDefinition:
    """Create one immutable battlefield catalog record."""
    return BattlefieldDefinition(
        battlefield_id=battlefield_id,
        title=title,
        tags=tags,
        light_level=light_level,
        capabilities=capabilities,
        preview=_preview_for_battlefield(battlefield_id),
    )


def _terrain_cell(
    position: tuple[int, int],
    terrain: BattlefieldPreviewTerrain,
    *,
    walkable: bool = True,
    walking_cost: int = 1,
    hazardous: bool = False,
) -> BattlefieldPreviewCell:
    """Create one non-default preview terrain cell."""
    return BattlefieldPreviewCell(
        position=(*position, 0),
        terrain=terrain,
        walkable=walkable,
        walking_cost=walking_cost,
        hazardous=hazardous,
    )


def _preview_object(
    position: tuple[int, int],
    kind: BattlefieldPreviewObjectKind,
    label: str,
    *,
    blocked_directions: tuple[BattlefieldPreviewDirection, ...] = (),
    is_open: bool | None = None,
) -> BattlefieldPreviewObject:
    """Create one static preview object placement."""
    return BattlefieldPreviewObject(
        position=(*position, 0),
        kind=kind,
        label=label,
        blocked_directions=blocked_directions,
        is_open=is_open,
    )


def _standard_hazards_preview(*, open_door: bool) -> BattlefieldPreview:
    """Project the shared standard hazard layout without constructing runtime objects."""
    cells = (
        *(_terrain_cell(position, "water", walkable=False) for position in WATER_POSITIONS),
        *(
            _terrain_cell(position, "difficult_terrain", walking_cost=2)
            for position in DIFFICULT_TERRAIN_POSITIONS
        ),
        *(
            _terrain_cell(position, "spikes", hazardous=True)
            for position in sorted(SPIKE_ZONE_POSITIONS)
        ),
    )
    objects = (
        *(
            _preview_object(
                position,
                "wall",
                "Wall",
                blocked_directions=cast(tuple[BattlefieldPreviewDirection, ...], WALL_DIRECTIONS),
            )
            for position in WALL_POSITIONS
        ),
        _preview_object(
            DOOR_POSITION,
            "door",
            "Door",
            blocked_directions=(
                ()
                if open_door
                else cast(tuple[BattlefieldPreviewDirection, ...], DOOR_DIRECTIONS)
            ),
            is_open=open_door,
        ),
        *(
            _preview_object(position, "wall_torch", "Wall Torch")
            for position in WALL_TORCH_POSITIONS
        ),
        *(
            _preview_object(position, "healing_potion", "Healing Potion")
            for position in HEALING_POTION_POSITIONS
        ),
        _preview_object(TRAP_LEVER_POSITION, "trap_lever", "Trap Lever"),
    )
    return BattlefieldPreview(cells=cells, objects=objects)


def _two_barrier_preview(*, first_door_y: int, second_door_y: int) -> BattlefieldPreview:
    """Project the paired directional barriers used by dark room maps."""
    objects = []
    for column, door_y, label in ((5, first_door_y, "First"), (9, second_door_y, "Second")):
        for y in range(3, 12):
            if y == door_y:
                objects.append(_preview_object(
                    (column, y),
                    "door",
                    f"{label} Door",
                    blocked_directions=("west",),
                    is_open=False,
                ))
            else:
                objects.append(_preview_object(
                    (column, y),
                    "wall",
                    f"{label} Wall",
                    blocked_directions=("west",),
                ))
    return BattlefieldPreview(objects=tuple(objects))


def _preview_for_battlefield(battlefield_id: str) -> BattlefieldPreview:
    """Return the canonical compact preview for one registered builder."""
    builder_id = battlefield_id.removeprefix("battlefield.")
    if builder_id in {"open_floor_bright", "open_floor_dark"}:
        return BattlefieldPreview()
    if builder_id == "visibility_two_doors_open":
        return BattlefieldPreview(objects=tuple(
            _preview_object((7, y), "door" if y in (5, 9) else "wall", "Aperture" if y in (5, 9) else "Wall",
                            blocked_directions=() if y in (5, 9) else ("west",),
                            is_open=True if y in (5, 9) else None)
            for y in range(3, 12)))
    if builder_id in {"visibility_doorway_open", "visibility_doorway_closed"}:
        opened = builder_id.endswith("_open")
        return BattlefieldPreview(objects=tuple(
            _preview_object(position, "wall", "Wall", blocked_directions=("west",))
            for position in WALL_POSITIONS
        ) + (_preview_object(DOOR_POSITION, "door", "Door",
                             blocked_directions=() if opened else ("west",), is_open=opened),))
    if builder_id == "standard_hazards_closed":
        return _standard_hazards_preview(open_door=False)
    if builder_id == "standard_hazards_open":
        return _standard_hazards_preview(open_door=True)
    if builder_id == "double_door_dark":
        return _two_barrier_preview(first_door_y=7, second_door_y=7)
    if builder_id == "reveal_labyrinth_dark":
        return _two_barrier_preview(first_door_y=6, second_door_y=8)
    if builder_id == "arcane_device_bright":
        return BattlefieldPreview(objects=(
            _preview_object((7, 7), "fireball_cannon", "Fireball Cannon"),
            _preview_object((6, 7), "healing_potion", "Healing Potion"),
        ))
    if builder_id == "field_cache_bright":
        return BattlefieldPreview(objects=(
            _preview_object((5, 7), "loot_chest", "Field Cache"),
        ))
    if builder_id == "multi_object_dark":
        standard = _standard_hazards_preview(open_door=True)
        return standard.model_copy(update={
            "objects": (
                *standard.objects,
                _preview_object((4, 10), "wall_torch", "Control-Room Torch"),
                _preview_object((6, 11), "fireball_cannon", "Fireball Cannon"),
                _preview_object((5, 10), "loot_chest", "Control Cache"),
            ),
        })
    if builder_id == "elevation_proving_ground":
        return BattlefieldPreview()
    if builder_id == "window_proving_ground":
        return BattlefieldPreview(objects=(
            _preview_object((4, 6), "wall", "Cleared Window", blocked_directions=("east",)),
            _preview_object((4, 8), "wall", "Wooden Window Insert", blocked_directions=("east",)),
        ))
    if builder_id == "visual_vertical_seam":
        objects: list[BattlefieldPreviewObject] = []
        for x in range(24, 32):
            objects.append(_preview_object(
                (x, 26),
                "wall",
                "Dressed Stone Wall",
                blocked_directions=("south",),
            ))
            objects.append(_preview_object(
                (x, 37),
                "wall",
                "Dressed Stone Wall",
                blocked_directions=("north",),
            ))
        for y in range(26, 38):
            objects.append(_preview_object(
                (24, y),
                "wall",
                "Dressed Stone Wall",
                blocked_directions=("west",),
            ))
            objects.append(_preview_object(
                (31, y),
                "door" if y == 31 else "wall",
                "Lodge Door" if y == 31 else "Dressed Stone Wall",
                blocked_directions=("east",),
                is_open=False if y == 31 else None,
            ))
        for x in range(35, 43):
            objects.append(_preview_object(
                (x, 44),
                "wall",
                "Wooden Storehouse Wall",
                blocked_directions=("north",),
            ))
            if x not in {38, 39}:
                objects.append(_preview_object(
                    (x, 38),
                    "wall",
                    "Wooden Storehouse Wall",
                    blocked_directions=("south",),
                ))
        for y in range(38, 45):
            objects.append(_preview_object(
                (35, y),
                "wall",
                "Wooden Storehouse Wall",
                blocked_directions=("west",),
            ))
            objects.append(_preview_object(
                (42, y),
                "wall",
                "Wooden Storehouse Wall",
                blocked_directions=("east",),
            ))
        objects.append(
            _preview_object((29, 32), "wall_torch", "Standing Torch")
        )
        return BattlefieldPreview(
            cells=tuple(
                _terrain_cell((x, y), "water", walkable=False)
                for x in range(34, 42)
                for y in range(27, 36)
            ),
            objects=tuple(objects),
        )
    raise ValueError(f"Unknown battlefield preview builder: {builder_id}")


BATTLEFIELDS: tuple[BattlefieldDefinition, ...] = (
    battlefield_definition(), battlefield_definition(exercise=True), xyz_test_map.battlefield_definition(),
    BattlefieldDefinition(
        battlefield_id="battlefield.vertical_showdown", title=vertical_showdown.TITLE, origin=(0, 0),
        width=vertical_showdown.SIZE[0], height=vertical_showdown.SIZE[1], tags=("xyz", "multi-floor", "dusk"),
        capabilities=("stacked-supports", "vertical-stairs"), preview=document_preview(vertical_showdown.document())),
    BattlefieldDefinition(
        battlefield_id="battlefield.lantern_crypt", title="The Lantern Crypt",
        width=22, height=14, light_level="darkness",
        tags=("interior", "exploration", "loot", "trap"),
        capabilities=("closed-door", "container-lid", "wall-torches", "spike-traps", "furniture"),
        preview=BattlefieldPreview(objects=(
            _preview_object((7,6),"door","Crypt passage",blocked_directions=("east",),is_open=False),
            _preview_object((12,6),"door","Burial hall",blocked_directions=("west",),is_open=False),
            _preview_object((3,3),"loot_chest","Expedition supplies"),
            _preview_object((6,11),"loot_chest","Sealed cache"),
        )),
    ),
    BattlefieldDefinition(
        battlefield_id="battlefield.lantern_gallery", title="The Lantern Gallery",
        width=73, height=39, light_level="darkness",
        tags=("interior", "exploration", "loot", "trap", "large"),
        capabilities=("closed-door", "container-lid", "wall-torches", "spike-traps", "furniture"),
        preview=BattlefieldPreview(objects=(
            _preview_object((7,6),"door","Crypt passage",blocked_directions=("east",),is_open=False),
            _preview_object((12,6),"door","Burial hall",blocked_directions=("west",),is_open=False),
            _preview_object((20,6),"door","Gallery passage",blocked_directions=("east",),is_open=False),
            _preview_object((24,6),"door","Lantern gallery",blocked_directions=("west",),is_open=False),
            _preview_object((69,34),"loot_chest","Curator's cache"),
        )),
    ),
    BattlefieldDefinition(
        battlefield_id="battlefield.storehouse_demo", title="Occupied Storehouse",
        width=13, height=9, light_level="darkness",
        tags=("interior", "door", "furniture", "demo"),
        capabilities=("closed-door", "remote-door", "container-lid", "furniture", "wall-torches"),
        preview=BattlefieldPreview(objects=(
            *(_preview_object((6, y), "door" if y == 4 else "wall",
                              "Storehouse Door" if y == 4 else "Storehouse Wall",
                              blocked_directions=("west",), is_open=False if y == 4 else None)
              for y in range(9)),
            _preview_object((2, 3), "loot_chest", "Supply Chest"),
            _preview_object((3, 4), "trap_lever", "Door Lever"),
            _preview_object((4, 1), "wall_torch", "Torch"),
            _preview_object((10, 1), "wall_torch", "Torch"),
        )),
    ),
    BattlefieldDefinition(
        battlefield_id="battlefield.environment_controls", title="Control Room and Store",
        width=13, height=10, light_level="darkness",
        tags=("environment", "controls", "container"),
        capabilities=("remote-light", "remote-door", "independent-controls", "container-lid"),
    ),
    BattlefieldDefinition(
        battlefield_id="battlefield.environment_workshop", title="Environment Workshop",
        width=12, height=11, light_level="darkness",
        tags=("environment", "lights", "lever"),
        capabilities=("placed-light", "linked-trap", "bright-workbench"),
    ),
    BattlefieldDefinition(battlefield_id="battlefield.weather_review", title="Weather and Solar Review Field",
                          width=28, height=28, tags=("bright", "open-field", "weather-review"),
                          capabilities=("open-floor", "bright-light")),
    BattlefieldDefinition(battlefield_id="battlefield.visibility_open_range", title="Bright Sight-Range Field",
                          width=26, height=7, tags=("bright", "open-field", "visibility"),
                          capabilities=("open-floor", "bright-light")),
    _battlefield("battlefield.visibility_two_doors_open", "Bright Two-Aperture Wall",
                 ("bright", "doorway", "visibility"), "bright",
                 ("bright-light", "open-door", "directional-barrier")),
    _battlefield("battlefield.visibility_doorway_open", "Bright Open Doorway",
                 ("bright", "doorway", "visibility"), "bright",
                 ("bright-light", "open-door", "directional-barrier")),
    _battlefield("battlefield.visibility_doorway_closed", "Bright Closed Doorway",
                 ("bright", "doorway", "visibility"), "bright",
                 ("bright-light", "closed-door", "directional-barrier")),
    _battlefield(
        "battlefield.standard_hazards_closed",
        "Dark Standard Hazards With Closed Door",
        ("darkness", "door", "water", "difficult-terrain", "spikes", "objects"),
        "darkness",
        ("closed-door", "water", "difficult-terrain", "spike-zone", "trap-lever", "floor-loot", "wall-torches"),
    ),
    _battlefield(
        "battlefield.open_floor_bright",
        "Bright Open Floor",
        ("bright", "open-field"),
        "bright",
        ("open-floor", "bright-light"),
    ),
    _battlefield(
        "battlefield.standard_hazards_open",
        "Dark Standard Hazards With Open Door",
        ("darkness", "open-door", "water", "difficult-terrain", "spikes", "objects"),
        "darkness",
        ("open-door", "water", "difficult-terrain", "spike-zone", "trap-lever", "floor-loot", "wall-torches"),
    ),
    _battlefield(
        "battlefield.double_door_dark",
        "Dark Double-Door Rooms",
        ("darkness", "two-doors", "three-rooms"),
        "darkness",
        ("closed-door", "two-directional-barriers", "darkness"),
    ),
    _battlefield(
        "battlefield.arcane_device_bright",
        "Bright Arcane Device Floor",
        ("bright", "fireball-cannon", "floor-loot"),
        "bright",
        ("open-floor", "bright-light", "fireball-cannon", "floor-potion"),
    ),
    _battlefield(
        "battlefield.reveal_labyrinth_dark",
        "Dark Reveal Labyrinth",
        ("darkness", "two-doors", "offset-doors", "reveal"),
        "darkness",
        ("closed-door", "two-directional-barriers", "darkness"),
    ),
    _battlefield(
        "battlefield.field_cache_bright",
        "Bright Field Cache",
        ("bright", "loot-chest", "open-field"),
        "bright",
        ("open-floor", "bright-light", "loot-chest"),
    ),
    _battlefield(
        "battlefield.multi_object_dark",
        "Dark Multi-Object Control Room",
        ("darkness", "open-door", "chest", "cannon", "lever", "wall-torch"),
        "darkness",
        ("open-door", "water", "difficult-terrain", "spike-zone", "trap-lever", "loot-chest", "fireball-cannon", "wall-torches"),
    ),
    _battlefield(
        "battlefield.open_floor_dark",
        "Dark Open Floor",
        ("darkness", "open-field"),
        "darkness",
        ("open-floor", "darkness"),
    ),
    _battlefield(
        "battlefield.visual_vertical_seam",
        "Visual Vertical Seam",
        ("darkness", "door", "water", "standing-torch", "large-map"),
        "darkness",
        ("closed-door", "water", "directional-barrier", "standing-torch"),
    ),
)

_ELEVATION_PROVING_BATTLEFIELD = _battlefield(
    "battlefield.elevation_proving_ground",
    "Elevation And Vertical Traversal Proving Ground",
    ("bright", "stairs", "ramp", "connectors"),
    "bright",
    (
        "bright-light",
        "progressive-stairs",
        "progressive-ramp",
        "ladder",
        "rope",
        "lift",
        "vertical-stairs",
        "passage",
    ),
)

BATTLEFIELDS_BY_ID = {
    spec.battlefield_id: spec
    for spec in (*BATTLEFIELDS, _ELEVATION_PROVING_BATTLEFIELD,
        _battlefield("battlefield.window_proving_ground", "Window Traversal Proving Ground",
            ("bright", "window", "passage"), "bright", ("cleared-window", "breakable-window")),
        ironcrest.battlefield_definition())
}


def _empty_runtime(definition: BattlefieldDefinition) -> BuiltBattlefield:
    """Return a runtime result for an object-free floor."""
    return BuiltBattlefield(
        definition=definition,
        environment=None,
        notable_positions={},
        object_uuids={},
    )


def _build_open_floor_bright(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """Build a bright object-free arena floor."""
    create_standard_arena_floor(grid)
    return _empty_runtime(definition)


def _build_open_floor_dark(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """Build a dark object-free arena floor."""
    create_standard_arena_floor(grid)
    darken_arena(grid)
    return _empty_runtime(definition)


def _build_visual_vertical_seam(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Build the coherent 64-by-64 pygame structural proving world."""
    earth = TileSurface(base_material=Material.EARTH)
    wood = TileSurface(base_material=Material.WOOD)
    water = TileSurface(base_material=Material.WATER)
    stair_heights = {(16, 24): 0, (16, 23): 1, (16, 22): 2}
    for x in range(64):
        for y in range(64):
            is_lodge_floor = 24 <= x <= 31 and 26 <= y <= 37
            is_storehouse_floor = 35 <= x <= 42 and 38 <= y <= 44
            is_water = 34 <= x <= 41 and 27 <= y <= 35
            is_terrace = 14 <= x <= 18 and 18 <= y <= 24
            stair_height = stair_heights.get((x, y))
            surface = (
                water
                if is_water
                else wood
                if is_lodge_floor or is_storehouse_floor or (is_terrace and stair_height is None)
                else earth
            )
            grid.set_tile(
                x,
                y, stair_height if stair_height is not None else 2 if is_terrace else 0,
                name=(
                    "Water"
                    if is_water
                    else "Wooden Floor"
                    if surface is wood
                    else "Earth"
                ),
                surface=surface,
                elevation_surface_kind=(ElevationSurfaceKind.STAIRS
                                        if stair_height is not None else ElevationSurfaceKind.ORDINARY),
                slope_axis=SlopeAxis.NORTH_SOUTH if stair_height is not None else None,
                walking_cost=0 if is_water else 1,
                swimming_cost=1 if is_water else 0,
                default_light=LightLevel.DARKNESS,
                fire_event=False,
            )

    object_uuids: dict[str, UUID] = {}

    def place_wall(
        key: str,
        display_name: str,
        material: Material,
        position: tuple[int, int],
        direction: CardinalDirection,
    ) -> None:
        wall = build_directional_wall(
            display_name=display_name,
            blocked_channels=STANDARD_BLOCKING_CHANNELS,
            material=material,
        )
        wall.place_on_grid(authored_support(get_map(), position), boundary_direction=direction)
        object_uuids[key] = wall.uuid

    for x in range(24, 32):
        place_wall(
            f"stone_south_{x}",
            "Dressed Stone Lodge Wall",
            Material.STONE,
            (x, 26),
            CardinalDirection.SOUTH,
        )
        place_wall(
            f"stone_north_{x}",
            "Dressed Stone Lodge Wall",
            Material.STONE,
            (x, 37),
            CardinalDirection.NORTH,
        )
    for y in range(26, 38):
        place_wall(
            f"stone_west_{y}",
            "Dressed Stone Lodge Wall",
            Material.STONE,
            (24, y),
            CardinalDirection.WEST,
        )
        if y != 31:
            place_wall(
                f"stone_east_{y}",
                "Dressed Stone Lodge Wall",
                Material.STONE,
                (31, y),
                CardinalDirection.EAST,
            )

    door = build_directional_door(
        display_name="Lodge Door",
        blocked_channels=STANDARD_BLOCKING_CHANNELS,
        is_open=False,
    )
    door.place_on_grid(authored_support(get_map(), (31, 31)), boundary_direction=CardinalDirection.EAST)
    object_uuids["door"] = door.uuid

    for x in range(35, 43):
        place_wall(
            f"wood_north_{x}",
            "Wooden Storehouse Wall",
            Material.WOOD,
            (x, 44),
            CardinalDirection.NORTH,
        )
        if x not in {38, 39}:
            place_wall(
                f"wood_south_{x}",
                "Wooden Storehouse Wall",
                Material.WOOD,
                (x, 38),
                CardinalDirection.SOUTH,
            )
    for y in range(38, 45):
        place_wall(
            f"wood_west_{y}",
            "Wooden Storehouse Wall",
            Material.WOOD,
            (35, y),
            CardinalDirection.WEST,
        )
        place_wall(
            f"wood_east_{y}",
            "Wooden Storehouse Wall",
            Material.WOOD,
            (42, y),
            CardinalDirection.EAST,
        )

    standing_torch = build_standing_torch()
    standing_torch.mount(authored_support(get_map(), (29, 32)), lit=False)
    object_uuids["standing_torch"] = standing_torch.uuid
    return BuiltBattlefield(
        definition=definition,
        environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({
            "observer": (29, 31),
            "near_probe": (30, 31),
            "door": (31, 31),
            "far_probe": (32, 31),
            "standing_torch": (29, 32),
            "lodge_floor": (29, 31),
            "pond_edge": (34, 31),
            "lodge_southwest": (24, 26),
            "lodge_northeast": (31, 37),
            "stone_straight": (31, 30),
            "storehouse_southwest": (35, 38),
            "storehouse_northeast": (42, 44),
            "storehouse_entrance": (38, 38),
            "wood_straight": (35, 41),
            "terrace": (16, 20),
            "stair_lower": (16, 24),
            "stair_middle": (16, 23),
            "stair_upper": (16, 22),
        }).items()},
        object_uuids=object_uuids,
    )


def _build_standard_hazards(
    definition: BattlefieldDefinition,
    grid: GridMap,
    *,
    open_door: bool,
) -> BuiltBattlefield:
    """Build the standard dark object and hazard package."""
    environment = build_standard_arena_environment(grid)
    if open_door:
        environment.barrier.door.open()
    door_position = grid.get_object_position(environment.barrier.door.uuid) or (7, 7, 0)
    return BuiltBattlefield(
        definition=definition,
        environment=environment,
        notable_positions={"door": door_position},
        object_uuids={"door": environment.barrier.door.uuid},
    )


def _build_lantern_crypt(
    definition: BattlefieldDefinition, grid: GridMap, *, gallery: bool = False,
) -> BuiltBattlefield:
    """An entry camp, trapped side vault and sealed burial hall, using native props."""
    entry={(x,y) for x in range(1,8) for y in range(2,9)}
    passage={(x,y) for x in range(8,12) for y in range(5,8)}
    hall={(x,y) for x in range(12,21) for y in range(2,11)}
    vault={(x,y) for x in range(4,8) for y in range(9,13)}
    cells=entry|passage|hall|vault
    if gallery:
        cells |= {(x,y) for x in range(21,24) for y in range(5,8)}
        cells |= {(x,y) for x in range(24,72) for y in range(2,38)}
    for x,y in sorted(cells):
        grid.set_tile(x,y, 0,name="Crypt flagstones",surface=TileSurface(base_material=Material.STONE),
            default_light=LightLevel.DARKNESS)
    objects: dict[str,UUID]={}
    # Place the outer shell exactly on exposed cell boundaries, not on a
    # second layer of artificial blocking floor tiles.
    directions=((CardinalDirection.NORTH,(0,1)),(CardinalDirection.EAST,(1,0)),
                (CardinalDirection.SOUTH,(0,-1)),(CardinalDirection.WEST,(-1,0)))
    for x,y in sorted(cells):
        for direction,(dx,dy) in directions:
            if (x+dx,y+dy) not in cells:
                wall=build_directional_wall(display_name="Crypt wall",blocked_channels=STANDARD_BLOCKING_CHANNELS)
                wall.place_on_grid(authored_support(get_map(), (x,y)),boundary_direction=direction)
    # These source walls have thickness inside their owner cell. Keep each
    # partition on the same side as its adjoining room walls; the opposite
    # owner blocks the same native edge but offsets the visible masonry.
    for key,column,direction in (("passage_door",7,CardinalDirection.EAST),
                                  ("hall_door",12,CardinalDirection.WEST)):
        for y in range(5,8):
            if y==6:
                door=build_directional_door(display_name="Crypt passage" if key=="passage_door" else "Burial hall door")
                door.place_on_grid(authored_support(get_map(), (column,y)),boundary_direction=direction)
                objects[key]=door.uuid
            else:
                wall=build_directional_wall(display_name="Crypt wall",blocked_channels=STANDARD_BLOCKING_CHANNELS)
                wall.place_on_grid(authored_support(get_map(), (column,y)),boundary_direction=direction)
    for x in range(4,8):
        if x==5:
            door=build_directional_door(display_name="Vault door")
            door.place_on_grid(authored_support(get_map(), (x,8)),boundary_direction=CardinalDirection.NORTH)
            objects["vault_door"]=door.uuid
        else:
            wall=build_directional_wall(display_name="Vault wall",blocked_channels=STANDARD_BLOCKING_CHANNELS)
            wall.place_on_grid(authored_support(get_map(), (x,8)),boundary_direction=CardinalDirection.NORTH)
    for key,position,name,amount in (("supplies",(3,3),"Expedition supplies",8),("cache",(6,11),"Sealed cache",16)):
        chest=build_storage_chest(name,include_loot_all_action=True,is_open=False)
        chest.chest_inventory.source_entity_uuid=chest.uuid
        chest.chest_inventory.add_item(build_healing_potion(chest.uuid,heal_amount=amount))
        chest.place_on_grid(authored_support(get_map(), position))
        objects[key]=chest.uuid
    for index,position in enumerate(((2,3),(6,3),(10,5),(13,3),(19,3),(19,9),(6,12))):
        torch=build_wall_torch()
        torch.bright_radius_feet=15
        torch.dim_radius_feet=15
        torch.mount(authored_support(get_map(), position),lit=False)
        objects[f"torch_{index}"]=torch.uuid
    # Both statues face the burial hall centre at (16, 6), independent of
    # camera rotation or the current positions of its occupants.
    statue_facings = {
        "statue_north": CardinalDirection.NORTH,
        "statue_south": CardinalDirection.SOUTH,
    }
    for key,item_id,position in (
        ("bed","environment.furniture.bed",(2,7)),
        ("desk","environment.furniture.writing_desk",(2,4)),
        ("supplies_crates","environment.furniture.crate_stack",(6,8)),
        ("statue_north","environment.furniture.winged_statue",(16,3)),
        ("statue_south","environment.furniture.animal_statue",(16,9)),
        ("hall_table","environment.furniture.table",(19,5)),
        ("hall_shelves","environment.furniture.bookshelf",(20,7)),
        ("vault_crates","environment.furniture.barrel_cluster",(4,12)),
    ):
        item=build_world_prop(item_id,defer_behaviors=True)
        item.place_on_grid(authored_support(get_map(), position), orientation=statue_facings.get(key))
        objects[key]=item.uuid
    trap_uuid=uuid4()
    lever=build_trap_lever(trap_uuid)
    lever.name="Vault trap lever"
    lever.place_on_grid(authored_support(get_map(), (6,7)))
    objects["trap_lever"]=lever.uuid
    notable_positions={"entry":(3,5),"supplies":(3,3),"vault_trap":(5,10),
        "cache":(6,11),"passage":(8,6),"burial_hall":(12,6)}
    if gallery:
        _furnish_lantern_gallery(objects)
        notable_positions.update({"gallery_entry":(26,6),"gallery_nave":(46,6),
            "gallery_centre":(46,20),"gallery_far":(68,20),"gallery_guardian":(68,33)})
    return BuiltBattlefield(definition=definition,environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in (notable_positions).items()},
        object_uuids=objects,spike_traps=((trap_uuid,((5,10),(6,10))),))


def _furnish_lantern_gallery(objects: dict[str, UUID]) -> None:
    """A colonnaded nave, reading bays and stores around unobstructed aisles."""
    for key,column,direction in (("gallery_passage_door",20,CardinalDirection.EAST),
                                  ("gallery_door",24,CardinalDirection.WEST)):
        for y in range(5,8):
            if y == 6:
                door=build_directional_door(display_name="Gallery passage" if column==20 else "Lantern gallery door")
                door.place_on_grid(authored_support(get_map(), (column,y)),boundary_direction=direction)
                objects[key]=door.uuid
            else:
                wall=build_directional_wall(display_name="Gallery portal wall",blocked_channels=STANDARD_BLOCKING_CHANNELS)
                wall.place_on_grid(authored_support(get_map(), (column,y)),boundary_direction=direction)

    furniture: list[tuple[str, str, tuple[int,int], CardinalDirection]] = []
    for y in (12,28):
        for x in (32,40,48,56,64):
            furniture.append((f"gallery_column_{x}_{y}","slender_monument",(x,y),CardinalDirection.EAST))
        for x,facing in ((28,CardinalDirection.EAST),(68,CardinalDirection.WEST)):
            furniture.append((f"gallery_statue_{x}_{y}","winged_statue" if y==12 else "animal_statue",(x,y),facing))
    for x in (33,39,45,51,57,63):
        for y,facing in ((16,CardinalDirection.NORTH),(24,CardinalDirection.SOUTH)):
            furniture.append((f"gallery_bench_{x}_{y}","stone_bench",(x,y),facing))
    for x in (29,31,33,35,37,39,41,43,57,59,61,63,65,67,69):
        furniture.append((f"gallery_books_{x}","bookshelf",(x,3),CardinalDirection.NORTH))
    for x in (30,36,42,58,64):
        furniture.append((f"gallery_desk_{x}","writing_desk",(x,8),CardinalDirection.SOUTH))
        furniture.append((f"gallery_seat_{x}","wooden_chair",(x,9),CardinalDirection.SOUTH))
    for x in (31,37,43):
        furniture.append((f"gallery_table_{x}","table",(x,33),CardinalDirection.EAST))
        for y in (31,35):
            furniture.append((f"gallery_dining_bench_{x}_{y}","wooden_bench",(x,y),CardinalDirection.EAST))
    for x in (58,62,66,70):
        for y,kind in ((31,"crate_stack"),(35,"barrel_cluster")):
            furniture.append((f"gallery_stores_{x}_{y}",kind,(x,y),CardinalDirection.WEST))
    for key,kind,position,facing in (
        ("gallery_alchemy","alchemy_bench",(51,34),CardinalDirection.SOUTH),
        ("gallery_ingredients","ingredient_shelves",(53,36),CardinalDirection.SOUTH),
        ("gallery_counter","preparation_counter",(55,34),CardinalDirection.SOUTH),
        ("gallery_tools","storage_shelving",(70,28),CardinalDirection.WEST),
        ("gallery_pottery","pottery_group",(26,34),CardinalDirection.EAST),
        ("gallery_manifest","notice_board",(26,4),CardinalDirection.EAST),
    ):
        furniture.append((key,kind,position,facing))
    for key,kind,position,facing in furniture:
        item=build_world_prop("environment.furniture."+kind,defer_behaviors=True)
        item.place_on_grid(authored_support(get_map(), position),orientation=facing)
        objects[key]=item.uuid

    for key,name,position in (
        ("gallery_entry_cache","Gallery supplies",(28,20)),
        ("gallery_library_cache","Archivist's chest",(58,4)),
        ("gallery_dining_cache","Steward's chest",(42,36)),
        ("gallery_curator_cache","Curator's cache",(69,34)),
    ):
        chest=build_storage_chest(name,include_loot_all_action=True,is_open=False)
        chest.chest_inventory.source_entity_uuid=chest.uuid
        chest.chest_inventory.add_item(build_healing_potion(chest.uuid,heal_amount=8))
        chest.place_on_grid(authored_support(get_map(), position))
        objects[key]=chest.uuid

    torch_positions = [(x,y) for x in (26,34,42,50,58,66,70) for y in (2,37)]
    torch_positions += [(x,y) for x in (24,71) for y in (10,18,26,34)]
    torch_positions += [(x,y) for x in (41,57) for y in (12,28)]
    for x,y in torch_positions:
        torch=build_wall_torch()
        torch.bright_radius_feet=15
        torch.dim_radius_feet=15
        torch.mount(authored_support(get_map(), (x,y)),lit=False)
        objects[f"gallery_torch_{x}_{y}"]=torch.uuid


def _build_lantern_gallery(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    return _build_lantern_crypt(definition,grid,gallery=True)


def _build_storehouse_demo(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """One small playable room using ordinary doors, loot, lights and furniture."""
    for x in range(definition.width):
        for y in range(definition.height):
            grid.set_tile(x, y, 0, name="Wooden Floor", surface=TileSurface(base_material=Material.WOOD),
                          default_light=LightLevel.DARKNESS)
    objects: dict[str, UUID] = {}
    door = build_directional_door(display_name="Storehouse Door")
    door.place_on_grid(authored_support(get_map(), (6, 4)), boundary_direction=CardinalDirection.WEST)
    objects["door"] = door.uuid
    for y in range(definition.height):
        if y != 4:
            wall = build_directional_wall(blocked_channels=STANDARD_BLOCKING_CHANNELS)
            wall.place_on_grid(authored_support(get_map(), (6, y)), boundary_direction=CardinalDirection.WEST)
    lever = build_control_lever(LeverLink(target_item_uuid=door.uuid, target_kind="door"))
    lever.name = "Door Lever"
    lever.place_on_grid(authored_support(get_map(), (3, 4)))
    objects["lever"] = lever.uuid
    chest = build_storage_chest("Supply Chest", include_loot_all_action=True, is_open=False)
    chest.chest_inventory.source_entity_uuid = chest.uuid
    chest.chest_inventory.add_item(build_healing_potion(chest.uuid, heal_amount=8))
    chest.place_on_grid(authored_support(get_map(), (2, 3)))
    objects["chest"] = chest.uuid
    for key, position in (("entry_torch", (4, 1)), ("store_torch", (10, 1))):
        torch = build_wall_torch()
        torch.mount(authored_support(get_map(), position), lit=False)
        objects[key] = torch.uuid
    for key, item_id, position in (
        ("bed", "environment.furniture.bed", (1, 7)),
        ("table", "environment.furniture.table", (8, 2)),
        ("crates", "environment.furniture.crate_stack", (10, 7)),
    ):
        item = build_world_prop(item_id, defer_behaviors=True)
        item.place_on_grid(authored_support(get_map(), position))
        objects[key] = item.uuid
    return BuiltBattlefield(definition=definition, environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({"entry": (2, 4), "door": (6, 4), "lever": (3, 4), "chest": (2, 3)}).items()},
        object_uuids=objects)


def _build_environment_workshop(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """A bright workbench and dark light-testing floor with real fixtures."""
    grid.create_rectangle(0, 0, definition.width, definition.height, z=0, default_light=LightLevel.DARKNESS)
    for x in range(definition.width):
        for y in range(3):
            grid.set_tile_base_light(authored_support(get_map(), (x, y)), LightLevel.BRIGHT_LIGHT)
    fixtures = {
        "standing_torch": (build_standing_torch(), (6, 5)),
        "wall_torch": (build_wall_torch(), (6, 8)),
        "second_torch": (build_standing_torch(), (8, 6)),
    }
    fixtures["second_torch"][0].bright_radius_feet = 20
    fixtures["second_torch"][0].dim_radius_feet = 20
    objects: dict[str, UUID] = {}
    for key, (fixture, position) in fixtures.items():
        fixture.place_on_grid(authored_support(get_map(), position))
        # The fixture remains findable when unlit; neighboring actor cells are dark.
        grid.set_tile_base_light(authored_support(get_map(), position), LightLevel.DIM_LIGHT)
        objects[key] = fixture.uuid
    for y in (5, 8):
        for x in (8, 9):
            grid.set_tile_base_light(authored_support(get_map(), (x, y)), LightLevel.DIM_LIGHT)
    linked_trap_uuid, other_trap_uuid = uuid4(), uuid4()
    lever = build_trap_lever(linked_trap_uuid)
    lever.place_on_grid(authored_support(get_map(), (3, 1)))
    objects["lever"] = lever.uuid
    return BuiltBattlefield(
        definition=definition, environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({"linked_trap": (5, 1), "other_trap": (7, 1)}).items()},
        object_uuids=objects,
        spike_traps=((linked_trap_uuid, ((5, 1),)), (other_trap_uuid, ((7, 1),))),
    )


def _build_environment_controls(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """A workbench and two light rooms with authored controls and one loot chest."""
    grid.create_rectangle(0, 0, definition.width, definition.height, z=0, default_light=LightLevel.DARKNESS)
    for x in range(8):
        for y in range(3):
            grid.set_tile_base_light(authored_support(get_map(), (x, y)), LightLevel.BRIGHT_LIGHT)
    objects: dict[str, UUID] = {}
    for key, position in (("light", (6, 5)), ("hidden_light", (10, 5)), ("second_light", (6, 1))):
        light = build_standing_torch()
        light.bright_radius_feet = light.dim_radius_feet = 5 if key == "second_light" else 20
        light.place_on_grid(authored_support(get_map(), position))
        grid.set_tile_base_light(authored_support(get_map(), position), LightLevel.DIM_LIGHT)
        objects[key] = light.uuid
    for position in ((3, 5), (3, 7), (6, 6), (10, 6)):
        grid.set_tile_base_light(authored_support(get_map(), position), LightLevel.DIM_LIGHT)
    for y in range(definition.height):
        if y == 4:
            door = build_directional_door(display_name="Store Door", is_open=False)
            door.place_on_grid(authored_support(get_map(), (8, y)), boundary_direction=CardinalDirection.WEST)
            objects["door"] = door.uuid
        else:
            wall = build_directional_wall(blocked_channels=STANDARD_BLOCKING_CHANNELS)
            wall.place_on_grid(authored_support(get_map(), (8, y)), boundary_direction=CardinalDirection.WEST)
    for key, target, position, engaged in (
        ("light_control", "light", (3, 5), True),
        ("hidden_light_control", "hidden_light", (3, 7), True),
        ("door_control", "door", (3, 1), False),
        ("second_control", "second_light", (5, 1), True),
    ):
        lever = build_control_lever(LeverLink(target_item_uuid=objects[target],
            target_kind="door" if target == "door" else "light"),
            is_engaged=engaged)
        lever.place_on_grid(authored_support(get_map(), position))
        objects[key] = lever.uuid
    chest = build_storage_chest("Store Chest", include_loot_all_action=True, is_open=False)
    chest.chest_inventory.source_entity_uuid = chest.uuid
    chest.chest_inventory.add_item(build_healing_potion(chest.uuid, heal_amount=8))
    chest.place_on_grid(authored_support(get_map(), (3, 2)))
    objects["chest"] = chest.uuid
    return BuiltBattlefield(definition=definition, environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({"door": (8, 4), "chest": (3, 2)}).items()}, object_uuids=objects)


def _build_visibility_open_range(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """An open field extending beyond the native twenty-tile optical radius."""
    grid.create_rectangle(0, 0, definition.width, definition.height, z=0)
    return _empty_runtime(definition)


def _build_visibility_two_doors(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """Two ordinary native apertures allow separated sight runs in one move."""
    create_standard_arena_floor(grid)
    identities: dict[str, UUID] = {}
    for y in range(3, 12):
        if y in (5, 9):
            door = build_directional_door(display_name="Aperture", blocked_channels=STANDARD_BLOCKING_CHANNELS, is_open=True)
            door.place_on_grid(authored_support(get_map(), (7, y)), boundary_direction=CardinalDirection.WEST)
            identities[f"door-{y}"] = door.uuid
        else:
            wall = build_directional_wall(blocked_channels=STANDARD_BLOCKING_CHANNELS)
            wall.place_on_grid(authored_support(get_map(), (7, y)), boundary_direction=CardinalDirection.WEST)
    return BuiltBattlefield(definition=definition, environment=None,
                            notable_positions={label: authored_support(get_map(), point) for label, point in ({"first_door": (7, 5), "second_door": (7, 9)}).items()},
                            object_uuids=identities)


def _build_visibility_doorway(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """Bright floor with the established directional wall and actual native door."""
    create_standard_arena_floor(grid)
    barrier = place_standard_directional_barrier(grid)
    if definition.battlefield_id.endswith("_open"):
        barrier.door.open()
    return BuiltBattlefield(definition=definition, environment=None,
                            notable_positions={label: authored_support(get_map(), point) for label, point in ({"door": DOOR_POSITION}).items()},
                            object_uuids={"door": barrier.door.uuid})


def _build_standard_hazards_closed(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """Build the standard hazard package with its door closed."""
    return _build_standard_hazards(definition, grid, open_door=False)


def _build_standard_hazards_open(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    """Build the standard hazard package and open its door."""
    return _build_standard_hazards(definition, grid, open_door=True)


def _place_directional_barrier(
    grid: GridMap,
    *,
    column: int,
    door_y: int,
    label: str,
) -> StandardBarrierObjects:
    """Place the directional barrier shape used by the two legacy labyrinths."""
    walls: list[DirectionalWall] = []
    door: DirectionalDoor | None = None
    for y in range(3, 12):
        position = (column, y)
        grid.set_tile(column, y, 0, name="Floor")
        if y == door_y:
            door = build_directional_door(
                display_name=f"{label} Door",
                blocked_channels=STANDARD_BLOCKING_CHANNELS,
                is_open=False,
            )
            door.place_on_grid(
                authored_support(get_map(), position),
                boundary_direction=CardinalDirection.WEST,
            )
        else:
            wall = build_directional_wall(
                display_name=f"{label} Wall",
                blocked_channels=STANDARD_BLOCKING_CHANNELS,
            )
            wall.place_on_grid(
                authored_support(get_map(), position),
                boundary_direction=CardinalDirection.WEST,
            )
            walls.append(wall)
    if door is None:
        raise ValueError("Directional barrier requires a door within rows 3 through 11.")
    return StandardBarrierObjects(door=door, walls=tuple(walls))


def _build_two_barriers(
    definition: BattlefieldDefinition,
    grid: GridMap,
    *,
    first_door_y: int,
    second_door_y: int,
    labels: tuple[str, str],
) -> BuiltBattlefield:
    """Build a dark floor with two independent directional barriers."""
    create_standard_arena_floor(grid)
    first = _place_directional_barrier(grid, column=5, door_y=first_door_y, label=labels[0])
    second = _place_directional_barrier(grid, column=9, door_y=second_door_y, label=labels[1])
    darken_arena(grid)
    first_position = grid.get_object_position(first.door.uuid) or (5, first_door_y, 0)
    second_position = grid.get_object_position(second.door.uuid) or (9, second_door_y, 0)
    return BuiltBattlefield(
        definition=definition,
        environment=None,
        notable_positions={"first_door": first_position, "second_door": second_position},
        object_uuids={"first_door": first.door.uuid, "second_door": second.door.uuid},
    )


def _build_double_door_dark(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Build the aligned two-door dark hunt floor."""
    return _build_two_barriers(
        definition,
        grid,
        first_door_y=7,
        second_door_y=7,
        labels=("First", "Second"),
    )


def _build_reveal_labyrinth_dark(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Build the offset-door darkness/reveal labyrinth."""
    return _build_two_barriers(
        definition,
        grid,
        first_door_y=6,
        second_door_y=8,
        labels=("Shadow", "Dawn"),
    )


def _build_arcane_device_bright(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Build the bright open floor with a Fireball cannon and healing potion."""
    create_standard_arena_floor(grid)
    cannon = build_fireball_cannon(charges=2)
    cannon.place_on_grid(authored_support(get_map(), (7, 7)))
    potion = build_healing_potion(uuid4(), heal_amount=12)
    potion.place_on_grid(authored_support(get_map(), (6, 7)))
    return BuiltBattlefield(
        definition=definition,
        environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({"fireball_cannon": (7, 7), "floor_potion": (6, 7)}).items()},
        object_uuids={"fireball_cannon": cannon.uuid, "floor_potion": potion.uuid},
    )


def _create_cache(name: str, *, heal_amount: int, include_full_loadout: bool) -> StorageChest:
    """Create one environment-owned loot chest."""
    chest = build_storage_chest(
        name,
        include_loot_all_action=True,
    )
    if include_full_loadout:
        chest.chest_inventory.add_item(build_authored_item(
            "spell_item.scroll_fireball",
            chest.uuid,
        ))
    chest.chest_inventory.add_item(build_authored_item(
        "spell_item.scroll_magic_missile",
        chest.uuid,
    ))
    chest.chest_inventory.add_item(build_authored_item(
        "consumable.acid_flask",
        chest.uuid,
    ))
    chest.chest_inventory.add_item(
        build_healing_potion(chest.uuid, heal_amount=heal_amount)
    )
    if include_full_loadout:
        chest.chest_inventory.add_item(
            build_authored_item("consumable.weapon_coat.fire", chest.uuid)
        )
    return chest


def _build_field_cache_bright(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Build the bright floor with the complete field-cache chest."""
    create_standard_arena_floor(grid)
    chest = _create_cache("Validation Field Cache", heal_amount=14, include_full_loadout=True)
    chest.place_on_grid(authored_support(get_map(), (5, 7)))
    return BuiltBattlefield(
        definition=definition,
        environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({"field_cache": (5, 7)}).items()},
        object_uuids={"field_cache": chest.uuid},
    )


def _build_multi_object_dark(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Build the standard floor plus the control-room object package."""
    environment = build_standard_arena_environment(grid)
    environment.barrier.door.open()
    wall_torch = build_wall_torch()
    wall_torch.mount(authored_support(get_map(), (4, 10)), lit=False)
    cannon = build_fireball_cannon(charges=2)
    cannon.place_on_grid(authored_support(get_map(), (6, 11)))
    chest = _create_cache("Validation Control Cache", heal_amount=12, include_full_loadout=False)
    chest.place_on_grid(authored_support(get_map(), (5, 10)))
    return BuiltBattlefield(
        definition=definition,
        environment=environment,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({
            "door": (7, 7),
            "control_cache": (5, 10),
            "wall_torch": (4, 10),
            "fireball_cannon": (6, 11),
        }).items()},
        object_uuids={
            "door": environment.barrier.door.uuid,
            "control_cache": chest.uuid,
            "wall_torch": wall_torch.uuid,
            "fireball_cannon": cannon.uuid,
        },
    )


_ELEVATION_PROVING_ROWS = (
    ((5, 4), 0, ElevationSurfaceKind.STAIRS, SlopeAxis.EAST_WEST),
    ((6, 4), 1, ElevationSurfaceKind.STAIRS, SlopeAxis.EAST_WEST),
    ((7, 4), 2, ElevationSurfaceKind.STAIRS, SlopeAxis.EAST_WEST),
    ((8, 4), 2, ElevationSurfaceKind.ORDINARY, None),
    ((5, 10), 2, ElevationSurfaceKind.ORDINARY, None),
    ((6, 10), 2, ElevationSurfaceKind.RAMP, SlopeAxis.EAST_WEST),
    ((7, 10), 1, ElevationSurfaceKind.RAMP, SlopeAxis.EAST_WEST),
    ((8, 10), 0, ElevationSurfaceKind.RAMP, SlopeAxis.EAST_WEST),
    ((2, 12), 1, ElevationSurfaceKind.ORDINARY, None),
    ((4, 12), 1, ElevationSurfaceKind.ORDINARY, None),
    ((6, 12), 2, ElevationSurfaceKind.ORDINARY, None),
    ((8, 12), 1, ElevationSurfaceKind.ORDINARY, None),
    ((12, 13), 2, ElevationSurfaceKind.ORDINARY, None),
)

_ELEVATION_PROVING_CONNECTORS = (
    TraversalConnectorDefinition(
        authored_id="connector.proving.ladder",
        kind=TraversalConnectorKind.LADDER,
        presentation_key="traversal.ladder",
        endpoint_positions=((1, 12, 0), (2, 12, 1)),
        movement_cost_feet=10,
        structural=True,
        action_cost_type=None,
        action_cost_amount=0,
        bidirectional=True,
        enabled=True,
        provocation_policy=(
            ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT
        ),
    ),
    TraversalConnectorDefinition(
        authored_id="connector.proving.rope",
        kind=TraversalConnectorKind.ROPE,
        presentation_key="traversal.rope",
        endpoint_positions=((3, 12, 0), (4, 12, 1)),
        movement_cost_feet=10,
        structural=True,
        action_cost_type=ConnectorActionCostType.ACTIONS,
        action_cost_amount=1,
        bidirectional=True,
        enabled=True,
        provocation_policy=(
            ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT
        ),
    ),
    TraversalConnectorDefinition(
        authored_id="connector.proving.lift",
        kind=TraversalConnectorKind.LIFT,
        presentation_key="traversal.lift",
        endpoint_positions=((5, 12, 0), (6, 12, 2)),
        movement_cost_feet=5,
        structural=True,
        action_cost_type=ConnectorActionCostType.BONUS_ACTIONS,
        action_cost_amount=1,
        bidirectional=True,
        enabled=True,
        provocation_policy=(
            ConnectorProvocationPolicy.DOES_NOT_PROVOKE
        ),
    ),
    TraversalConnectorDefinition(
        authored_id="connector.proving.vertical_stairs",
        kind=TraversalConnectorKind.VERTICAL_STAIRS,
        presentation_key="traversal.vertical_stairs",
        endpoint_positions=((7, 12, 0), (8, 12, 1)),
        movement_cost_feet=10,
        structural=True,
        action_cost_type=None,
        action_cost_amount=0,
        bidirectional=True,
        enabled=True,
        provocation_policy=(
            ConnectorProvocationPolicy.DOES_NOT_PROVOKE
        ),
    ),
    TraversalConnectorDefinition(
        authored_id="connector.proving.passage",
        kind=TraversalConnectorKind.PASSAGE,
        presentation_key="traversal.passage",
        endpoint_positions=((1, 13, 0), (12, 13, 2)),
        movement_cost_feet=15,
        action_cost_type=ConnectorActionCostType.ACTIONS,
        action_cost_amount=1,
        bidirectional=False,
        enabled=True,
        provocation_policy=(
            ConnectorProvocationPolicy.DOES_NOT_PROVOKE
        ),
    ),
)


def _build_elevation_proving_ground(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Build the maintained typed elevation and connector proving world."""
    create_standard_arena_floor(grid)
    for position, height, surface_kind, slope_axis in _ELEVATION_PROVING_ROWS:
        if not grid.set_tile_elevation(
            authored_support(get_map(), position),
            height=height,
            surface_kind=surface_kind,
            slope_axis=slope_axis,
        ):
            raise RuntimeError(
                f"battlefield elevation was rejected at {position}",
            )
    connector_uuids: dict[str, UUID] = {}
    for connector_definition in _ELEVATION_PROVING_CONNECTORS:
        connector = grid.register_connector(connector_definition)
        if connector is None:
            raise RuntimeError(
                "battlefield connector was rejected: "
                f"{connector_definition.authored_id}",
            )
        connector_uuids[connector.authored_id] = connector.uuid
    return BuiltBattlefield(
        definition=definition,
        environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({
            "stairs_start": (5, 4),
            "stairs_top": (8, 4),
            "ramp_top": (5, 10),
            "ramp_end": (8, 10),
        }).items()},
        object_uuids=connector_uuids,
    )


def _build_window_proving_ground(
    definition: BattlefieldDefinition,
    grid: GridMap,
) -> BuiltBattlefield:
    """Two ordinary authored assemblies for public recipe traversal captures."""
    create_standard_arena_floor(grid)
    cleared = place_window("environment.window.fantasy_g7", (4, 6, 0), CardinalDirection.EAST)
    blocked = place_window("environment.window.fantasy_g8", (4, 8, 0), CardinalDirection.EAST)
    objects = {"cleared_frame": cleared.wall.uuid, "blocked_frame": blocked.wall.uuid}
    if blocked.insert is not None:
        objects["blocked_insert"] = blocked.insert.uuid
    return BuiltBattlefield(definition=definition, environment=None,
        notable_positions={label: authored_support(get_map(), point) for label, point in ({"cleared_west": (4, 6), "cleared_east": (5, 6),
            "blocked_west": (4, 8), "blocked_east": (5, 8)}).items()}, object_uuids=objects)


def _build_xyz_test_map(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    probes, objects, regions = xyz_test_map.build_xyz_test_map(grid)
    return BuiltBattlefield(definition=definition, environment=None, notable_positions=probes, object_uuids=objects,
                            regions=regions)


def _build_vertical_showdown(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    probes, objects = vertical_showdown.build(grid)
    return BuiltBattlefield(definition=definition, environment=None, notable_positions=probes, object_uuids=objects)


def _build_xyz(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    probes, objects = build_xyz_buildings(grid, exercise=definition.battlefield_id == 'battlefield.xyz_exercise')
    return BuiltBattlefield(definition=definition, environment=None,
        notable_positions=probes, object_uuids=objects)


def _build_ironcrest(definition: BattlefieldDefinition, grid: GridMap) -> BuiltBattlefield:
    probes, objects, regions, _ = ironcrest.build_ironcrest(grid, cold_wall_torches=True)
    return BuiltBattlefield(
        definition=definition,
        environment=None,
        notable_positions=probes,
        object_uuids=objects,
        regions=regions,
    )


BattlefieldBuilder = Callable[
    [BattlefieldDefinition, GridMap],
    BuiltBattlefield,
]

_BUILDERS: dict[str, BattlefieldBuilder] = {
    "battlefield.xyz_buildings": _build_xyz,
    "battlefield.xyz_exercise": _build_xyz,
    "battlefield.xyz_test_map": _build_xyz_test_map,
    "battlefield.vertical_showdown": _build_vertical_showdown,
    "battlefield.lantern_gallery": _build_lantern_gallery,
    "battlefield.lantern_crypt": _build_lantern_crypt,
    "battlefield.storehouse_demo": _build_storehouse_demo,
    "battlefield.environment_controls": _build_environment_controls,
    "battlefield.environment_workshop": _build_environment_workshop,
    "battlefield.visibility_open_range": _build_visibility_open_range,
    "battlefield.weather_review": _build_visibility_open_range,
    "battlefield.visibility_two_doors_open": _build_visibility_two_doors,
    "battlefield.visibility_doorway_open": _build_visibility_doorway,
    "battlefield.visibility_doorway_closed": _build_visibility_doorway,
    "battlefield.standard_hazards_closed": _build_standard_hazards_closed,
    "battlefield.open_floor_bright": _build_open_floor_bright,
    "battlefield.standard_hazards_open": _build_standard_hazards_open,
    "battlefield.double_door_dark": _build_double_door_dark,
    "battlefield.arcane_device_bright": _build_arcane_device_bright,
    "battlefield.reveal_labyrinth_dark": _build_reveal_labyrinth_dark,
    "battlefield.field_cache_bright": _build_field_cache_bright,
    "battlefield.multi_object_dark": _build_multi_object_dark,
    "battlefield.open_floor_dark": _build_open_floor_dark,
    "battlefield.visual_vertical_seam": _build_visual_vertical_seam,
    "battlefield.elevation_proving_ground": _build_elevation_proving_ground,
    "battlefield.window_proving_ground": _build_window_proving_ground,
    ironcrest.BATTLEFIELD_ID: _build_ironcrest,
}


def get_battlefield(battlefield_id: str) -> BattlefieldDefinition:
    """Return one canonical battlefield by stable identifier."""
    try:
        return BATTLEFIELDS_BY_ID[battlefield_id]
    except KeyError as exc:
        raise ValueError(f"Unknown battlefield: {battlefield_id}") from exc


def build_battlefield(battlefield_id: str) -> BuiltBattlefield:
    """Construct one cold battlefield, publish it, then settle dynamics."""
    definition = get_battlefield(battlefield_id)
    builder = _BUILDERS[battlefield_id]
    grid = get_map()
    if EventQueue.event_cursor() != 0:
        raise ValueError("authored battlefield requires an empty EventQueue")
    if (
        grid.get_all_tiles()
        or grid.iter_object_placements()
        or grid.get_all_connectors()
        or grid.get_spatial_conditions()
    ):
        raise ValueError("authored battlefield requires an empty GridMap")
    if any(isinstance(block, Tile) for block in BaseBlock._registry.values()):
        raise ValueError("authored battlefield requires no registered Tile")

    grid.disable_events()
    try:
        built = builder(definition, grid)
        built = replace(built,
            spike_traps=tuple((identity, tuple(authored_support(grid, position) for position in positions))
                for identity, positions in built.spike_traps))
        if built.regions:
            grid.set_regions(built.regions)
        if definition.atmosphere is not None:
            grid.set_atmosphere(definition.atmosphere)
        world_event = _world_initialized_event(built, grid)
        _validate_cold_world(built, grid, world_event)
    except Exception:
        grid.enable_events(flush_pending=False)
        raise

    grid.enable_events(flush_pending=False)
    published_world = EventQueue.publish_completed_fact(world_event)
    _materialize_authored_spike_traps(built, published_world)
    _settle_authored_wall_torches(grid, published_world)
    _settle_authored_world_props(grid, published_world)
    return built


def _world_initialized_event(
    built: BuiltBattlefield,
    grid: GridMap,
) -> WorldInitializedEvent:
    """Snapshot the complete actor-free cold world."""
    tiles = tuple(
        project_world_tile(tile)
        for _, tile in sorted(grid.get_all_tiles().items())
    )
    objects: list[WorldObjectState] = []
    for placement in sorted(
        grid.iter_object_placements(),
        key=lambda row: (row.position, str(row.object_uuid)),
    ):
        item = BaseBlock.get(placement.object_uuid)
        if not isinstance(item, BaseItem):
            raise RuntimeError(
                f"world object {placement.object_uuid} is not a BaseItem",
            )
        objects.append(project_world_object(item, placement))
    connectors = tuple(
        project_world_connector(connector)
        for connector in grid.get_all_connectors()
    )
    return WorldInitializedEvent(
        source_entity_uuid=uuid5(
            NAMESPACE_URL,
            f"dnd-engine-world:{built.definition.battlefield_id}",
        ),
        source_entity_name="World",
        phase=EventPhase.COMPLETION,
        use_register=False,
        battlefield_id=built.definition.battlefield_id,
        battlefield_name=built.definition.title,
        bounds=grid.bounds,
        width=grid.width,
        height=grid.height,
        tiles=tiles,
        objects=tuple(objects),
        connectors=connectors,
        regions=built.regions,
        atmosphere=built.definition.atmosphere or grid.get_atmosphere(),
    )


def _validate_cold_world(
    built: BuiltBattlefield,
    grid: GridMap,
    world_event: WorldInitializedEvent,
) -> None:
    """Reject a partial or dynamically contaminated cold world."""
    if EventQueue.event_cursor() != 0:
        raise RuntimeError("cold authored build advanced the EventQueue")
    live_tiles = grid.get_all_tiles()
    if {row.position: row.tile_uuid for row in world_event.tiles} != {
        position: tile.uuid for position, tile in live_tiles.items()
    }:
        raise RuntimeError("cold world Tile closure does not match GridMap")
    registered_tiles = {
        block_uuid: block
        for block_uuid, block in BaseBlock._registry.items()
        if isinstance(block, Tile)
    }
    if registered_tiles != {tile.uuid: tile for tile in live_tiles.values()}:
        raise RuntimeError("cold world registered Tile closure is not exact")
    if any(
        tile.get_entity_uuids()
        or tile.active_conditions_by_uuid
        or tile.get_spatial_condition_uuids()
        for tile in live_tiles.values()
    ):
        raise RuntimeError("cold world contains occupancy or conditions")
    if grid.get_spatial_conditions():
        raise RuntimeError("cold world owns a SpatialCondition")
    if {
        row.placement.object_uuid: row.placement
        for row in world_event.objects
    } != {
        placement.object_uuid: placement
        for placement in grid.iter_object_placements()
    }:
        raise RuntimeError("cold world object closure does not match GridMap")
    for row in world_event.objects:
        item = BaseBlock.get(row.item.item_uuid)
        if isinstance(item, WallTorch) and (
            item.is_lit or item.get_attached_light_sources()
        ):
            raise RuntimeError("cold authored WallTorch is lit")
    if built.environment is not None:
        condition_uuid = built.environment.spike_condition_uuid
        if BaseCondition.get(condition_uuid) is not None:
            raise RuntimeError("reserved SpikeTrap identity is already live")
        if (
            built.environment.trap_lever.to_item_presentation_state()
            .linked_spatial_condition_uuid
            != condition_uuid
        ):
            raise RuntimeError("TrapLever does not expose its reserved trap identity")


def _materialize_authored_spike_traps(
    built: BuiltBattlefield,
    parent_event: WorldInitializedEvent,
) -> None:
    """Activate each reserved authored trap through its ordinary lifecycle."""
    traps = built.spike_traps
    if built.environment is not None:
        traps += ((built.environment.spike_condition_uuid, tuple(authored_support(get_map(), p) for p in SPIKE_ZONE_POSITIONS)),)
    for condition_uuid, positions in traps:
        condition = materialize_spike_trap_condition(
            set(positions), condition_uuid=condition_uuid, parent_event=parent_event,
        )
        if condition.uuid != condition_uuid:
            raise RuntimeError("SpikeTrap materialization changed reserved identity")


def _settle_authored_wall_torches(
    grid: GridMap,
    parent_event: WorldInitializedEvent,
) -> None:
    """Light cold-authored torches and publish their complete live facts."""
    for placement in sorted(
        grid.iter_object_placements(),
        key=lambda row: (row.position, str(row.object_uuid)),
    ):
        item = BaseBlock.get(placement.object_uuid)
        if not isinstance(item, WallTorch):
            continue
        ignite = item.light(parent_event=parent_event.uuid)
        attached_light_sources = item.get_attached_light_sources()
        if (
            ignite is None
            or ignite.canceled
            or ignite.phase is not EventPhase.COMPLETION
            or not item.is_lit
            or len(attached_light_sources) != 1
            or grid.get_light_source_position(next(iter(attached_light_sources)))
            != placement.position
        ):
            raise RuntimeError("authored WallTorch did not publish IGNITE")


def _settle_authored_world_props(
    grid: GridMap,
    parent_event: WorldInitializedEvent,
) -> None:
    """Install deferred physical-prop behaviors after the exact cold fact."""
    for placement in grid.iter_object_placements():
        item = BaseBlock.get(placement.object_uuid)
        if isinstance(item, BaseItem):
            settle_world_prop(item, parent_event)
