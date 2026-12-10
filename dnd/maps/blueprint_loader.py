"""Loader for canonical `nd.map_blueprint.v1` JSON documents into a live `dnd_engine.GridMap`.

Implements the Backend Lowering Matrix (`plan_vertical_support_and_map_editor.md` §3.4)
with ZERO modifications to `GridMap` combat admission:
  - Canonical axes: `+X = east`, `+Y = north` (matches `CARDINAL_DELTAS` directly — no side flip!).
  - Returns `{"objects": dict[str, UUID], "connectors": dict[str, UUID], "probes": dict, "warnings": list[str]}`.
  - Explicitly downgrades/warns on blueprint constructs that exceed fixed `static_architecture.py`
    recipes or `TraversalConnectorDefinition` cardinal constraints (`quarter`/`half`/`1x1 spiral`
    -> `PASSAGE`; 3H `bank` -> `CLIFF`; arbitrary bridge dims -> upper tiles + blocked abutments).
"""
from __future__ import annotations

import math
from typing import Any
from uuid import UUID, uuid4

from dnd.blocks.base_item import WorldItem
from dnd.content.items.authored_item_builders import DIRECT_ITEM_BUILDERS, build_authored_item
from dnd.content.items.door_profiles import DOOR_PROFILES
from dnd.content.items.environment_item_builders import (
    DIRECTIONAL_CHANNELS,
    LIGHT_FIXTURE_PRESETS,
    OBJECT_ARMOR_CLASS_BY_MATERIAL,
    build_authored_door,
    build_cliff_face,
    build_control_lever,
    build_directional_door,
    build_directional_wall,
    build_embankment,
    build_lit_prop,
    build_wall_torch,
    build_wood_fence,
)
from dnd.types.controls import ControlLink
from dnd.content.items.shaped_wall_builders import build_shaped_wall
from dnd.content.items.static_architecture import (
    bridge_deck_surface,
    place_bridge_abutments,
    place_timber_stairs,
)
from dnd.content.items.window_builders import place_window
from dnd.content.items.window_definitions import WINDOW_DEFINITIONS
from dnd.content.items.world_prop_builders import WORLD_PROP_PROFILES, build_world_prop
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import GridMap
from dnd.core.item_types import ItemDestructionProfile, ItemIntegrity
from dnd.core.layered_sight import SAMPLE_FEET
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy,
    TraversalConnectorDefinition,
    TraversalConnectorKind,
)
from dnd.items.environment import DirectionalWall
from dnd.items.torches import WallTorch
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.atmosphere import WeatherKind, WorldAtmosphereState, WorldWindState
from dnd.types.display_regions import (
    AreaSourceMode,
    DisplayRegion,
    DisplayRegionKind,
    EnvironmentKind,
    checked_regions,
)
from dnd.types.materials import Material, SurfaceAppearance, TileSurface
from dnd.types.position import WorldPosition
from dnd.types.senses import normalize_light_appearance
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.types.world import CardinalDirection, LightLevel
from dnd.types.world_placement import BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec

_CARD_MAP: dict[str, CardinalDirection] = {
    "east": CardinalDirection.EAST,
    "north": CardinalDirection.NORTH,
    "west": CardinalDirection.WEST,
    "south": CardinalDirection.SOUTH,
}
_STEP: dict[str, tuple[int, int]] = {
    "east": (1, 0),
    "north": (0, 1),
    "west": (-1, 0),
    "south": (0, -1),
}
_BACK: dict[str, str] = {"east": "west", "west": "east", "north": "south", "south": "north"}
_TURN_LEFT: dict[str, str] = {"east": "north", "north": "west", "west": "south", "south": "east"}
_QUARTER: dict[str, int] = {"east": 0, "north": 1, "west": 2, "south": 3}
_WOOD_SETS: frozenset[str] = frozenset({"plank_weathered", "timber_limewash", "log_hewn", "stave_hall_timber"})

# Fallback mapping when a blueprint object supplies `asset_id` without explicit `item_id`
# (e.g. Wave 2 forest_pack, harbor_ships, decorative siege ammo, or control levers).
_ASSET_ID_TO_ITEM_ID: dict[str, str] = {
    "shared_props/prop.alpine_larch.s1": "environment.vegetation.alpine_larch",
    "shared_props/prop.alpine_larch.autumn.s1": "environment.vegetation.alpine_larch_autumn",
    "shared_props/prop.ancient_oak.s1": "environment.vegetation.ancient_oak",
    "shared_props/prop.beech_tree.s1": "environment.vegetation.beech_tree",
    "shared_props/prop.silver_birch.s1": "environment.vegetation.silver_birch",
    "shared_props/prop.silver_birch.tall.s1": "environment.vegetation.silver_birch_tall",
    "shared_props/prop.bramble_bush.s1": "environment.vegetation.bramble_bush",
    "shared_props/prop.woodland_fern.s1": "environment.vegetation.woodland_fern",
    "shared_props/prop.woodland_fern.large.s1": "environment.vegetation.woodland_fern_large",
    "shared_props/prop.wildflower_tuft.s1": "environment.vegetation.wildflower_tuft",
    "shared_props/prop.mossy_boulder_cluster.s1": "environment.furniture.mossy_boulder_cluster",
    "shared_props/prop.mossy_oak_stump.s1": "environment.vegetation.mossy_oak_stump",
    "shared_props/prop.mushroom_cluster.s1": "environment.vegetation.mushroom_cluster",
    "shared_props/prop.fishing_smack.s1": "environment.furniture.fishing_smack",
    "shared_props/prop.cargo_barge.s1": "environment.furniture.cargo_barge",
    "shared_props/prop.merchant_sloop.s1": "environment.furniture.merchant_sloop",
    "shared_props/prop.boarding_gangplank.s1": "environment.furniture.boarding_gangplank",
    "shared_props/prop.dock_crane.s1": "environment.furniture.dock_crane",
    "shared_props/prop.ship_anchor.s1": "environment.furniture.ship_anchor",
    "shared_props/prop.ship_capstan.s1": "environment.furniture.ship_capstan",
    "shared_props/prop.ship_mast.s1": "environment.furniture.ship_mast",
    "shared_props/prop.ship_mast.broken.s1": "environment.furniture.ship_mast_broken",
    "shared_props/prop.ship_wheel.s1": "environment.furniture.ship_wheel",
    "shared_props/prop.rope_coil.s1": "environment.furniture.rope_coil",
    "shared_props/prop.trebuchet_stone.s1": "environment.furniture.trebuchet_stone",
    "shared_props/prop.ballista_bolt.s1": "environment.furniture.ballista_bolt",
    "shared_props/prop.control_lever.s1": "environment.control_lever",
    # Wave 4 C3 hero props: curved galleon kit, Ravenna coastal props & underground light-leak portals
    "shared_props/prop.galleon_bow.s1": "environment.furniture.galleon_bow",
    "shared_props/prop.galleon_bow_wreck.s1": "environment.furniture.galleon_bow_wreck",
    "shared_props/prop.galleon_mid_side.s1": "environment.furniture.galleon_mid_side",
    "shared_props/prop.galleon_mid_side_wreck.s1": "environment.furniture.galleon_mid_side_wreck",
    "shared_props/prop.galleon_mid_side_wreck_stbd.s1": "environment.furniture.galleon_mid_side_wreck",
    "shared_props/prop.galleon_stern.s1": "environment.furniture.galleon_stern",
    "shared_props/prop.galleon_stern_wreck.s1": "environment.furniture.galleon_stern_wreck",
    "shared_props/prop.galleon_deck_plank.s1": "environment.furniture.galleon_deck_plank",
    "shared_props/prop.galleon_deck_plank.s2": "environment.furniture.galleon_deck_plank",
    "shared_props/prop.galleon_cabin_bulkhead.s1": "environment.furniture.galleon_cabin_bulkhead",
    "shared_props/prop.galleon_mast_fore.s1": "environment.furniture.galleon_mast_tall",
    "shared_props/prop.galleon_mast_tall.s1": "environment.furniture.galleon_mast_tall",
    "shared_props/prop.galleon_mast_mizzen.s1": "environment.furniture.galleon_mast_tall",
    "shared_props/prop.mooring_line.s1": "environment.furniture.rope_coil",
    "shared_props/prop.mooring_line.short.s1": "environment.furniture.rope_coil",
    "shared_props/prop.mooring_line.long.s1": "environment.furniture.rope_coil",
    "shared_props/prop.umbrella_pine.s1": "environment.vegetation.umbrella_pine",
    "shared_props/prop.umbrella_pine.s2": "environment.vegetation.umbrella_pine",
    "shared_props/prop.driftwood_log.s1": "environment.furniture.driftwood_log",
    "shared_props/prop.driftwood_log.s2": "environment.furniture.driftwood_log",
    "shared_props/prop.dune_fence.s1": "environment.furniture.dune_fence",
    "shared_props/prop.dune_fence.s2": "environment.furniture.dune_fence",
    "shared_props/prop.dune_boardwalk.s1": "environment.furniture.dune_boardwalk",
    "shared_props/prop.dune_boardwalk.s2": "environment.furniture.dune_boardwalk",
    "shared_props/prop.culvert_arch.s1": "environment.furniture.culvert_arch",
    "shared_props/prop.culvert_arch.s2": "environment.furniture.culvert_arch",
    "shared_props/prop.retaining_grate_window.s1": "environment.furniture.retaining_grate_window",
    "shared_props/prop.retaining_grate_window.s2": "environment.furniture.retaining_grate_window",
}

_STONE_SURFACE = TileSurface(
    base_material=Material.STONE,
    appearance=SurfaceAppearance(appearance_key="fantasy.ground.a1"),
)
_WOOD_SURFACE = TileSurface(
    base_material=Material.WOOD,
    appearance=SurfaceAppearance(appearance_key="authored.floor.red-wood-panelling-0"),
)
_WATER_SURFACE = TileSurface(
    base_material=Material.WATER,
    appearance=SurfaceAppearance(appearance_key="fantasy.ground.a1"),
)

# (prefix, item_id, display_name, material, hit_points, vsteps, blocks_mv, occupies, blocks_opt, blocks_prop)
_FALLBACK_ASSET_SPECS: tuple[tuple[str, str, str, Material, int, int, bool, bool, bool, bool], ...] = (
    ("shared_floors/floor.cellar_grate_shaft", "environment.blueprint.cellar_grate_shaft", "Cellar Grate Shaft", Material.METAL, 30, 1, False, False, False, False),
    ("shared_decals/", "environment.blueprint.floor_decal", "Surface Decal", Material.EARTH, 5, 1, False, False, False, False),
    ("shared_cliffs/terrain.scree", "environment.blueprint.terrain_scree", "Loose Scree", Material.STONE, 10, 1, False, False, False, False),
    ("shared_terrain/terrain.cone", "environment.blueprint.terrain_cone", "Talus Cone", Material.EARTH, 10, 1, False, False, False, False),
    ("shared_terrain/terrain.hummock", "environment.blueprint.terrain_hummock", "Low Hummock", Material.EARTH, 10, 1, False, False, False, False),
    ("shared_vegetation/veg.marram", "environment.blueprint.marram_grass", "Marram Grass", Material.VEGETATION, 5, 1, False, False, False, False),
    ("shared_vegetation/veg.sea_rocket", "environment.blueprint.sea_rocket", "Sea Rocket", Material.VEGETATION, 5, 1, False, False, False, False),
    ("cave_rock/prop.cave.column", "environment.blueprint.cave_column", "Cavern Column", Material.STONE, 60, 2, True, True, True, True),
    ("cave_rock/prop.cave.stalagmite", "environment.blueprint.cave_stalagmite", "Cave Stalagmite", Material.STONE, 45, 2, True, True, True, True),
    ("shared_temple/temple.column.", "environment.blueprint.doric_column", "Doric Column", Material.STONE, 60, 2, True, True, True, True),
    ("shared_vegetation/veg.coastal_juniper", "environment.blueprint.coastal_juniper", "Coastal Juniper", Material.WOOD, 25, 2, True, True, True, True),
    ("cave_rock/prop.cave.fallen_block", "environment.blueprint.cave_fallen_block", "Fallen Cave Block", Material.STONE, 40, 1, True, True, False, True),
    ("shared_terrain/terrain.crag.", "environment.blueprint.terrain_crag", "Limestone Crag", Material.STONE, 60, 2, True, True, False, True),
    ("shared_terrain/terrain.dune.", "environment.blueprint.terrain_dune", "Sand Dune", Material.SAND, 20, 1, True, True, False, False),
)


_FALLBACK_PROP_SPEC_CACHE: dict[str, tuple[WorldPlacementSpec, ItemDestructionProfile]] = {}


def _build_blueprint_fallback_prop(raw_asset: str, *, want_destroyed: bool) -> WorldItem | None:
    """Build a direct `WorldItem` for known Wave-5 terrain/cave/decal asset IDs without `WORLD_PROP_PROFILES`."""
    for prefix, item_id, name, mat, hp, vsteps, blocks_mv, occupies, blocks_opt, blocks_prop in _FALLBACK_ASSET_SPECS:
        if raw_asset.startswith(prefix):
            cached = _FALLBACK_PROP_SPEC_CACHE.get(item_id)
            if cached is None:
                cached = _FALLBACK_PROP_SPEC_CACHE[item_id] = (
                    WorldPlacementSpec(
                        kind=WorldPlacementKind.CENTER,
                        occupies_bands=occupies,
                        vertical_extent_steps=vsteps,
                        footprint_offsets=((0, 0),),
                    ),
                    ItemDestructionProfile(
                        name=f"Broken {name.lower()}",
                        description=f"Cleared {name.lower()} remains.",
                        placement_spec=WorldPlacementSpec(
                            kind=WorldPlacementKind.CENTER,
                            occupies_bands=False,
                            vertical_extent_steps=1,
                            footprint_offsets=((0, 0),),
                        ),
                    ),
                )
            placement_spec, destruction_profile = cached
            source = uuid4()
            return WorldItem(
                source_entity_uuid=source,
                item_id=item_id,
                name=name,
                visual_item_name=name,
                description=f"{name} authored from blueprint asset '{raw_asset}'.",
                tags=["furniture", mat.value],
                is_pickable=False,
                is_targetable=True,
                architecture=False,
                blocks_movement=blocks_mv,
                blocks_optics_field=blocks_opt,
                blocks_propagation_field=blocks_prop,
                health=WorldItem.create_item_health(source, hp),
                integrity=ItemIntegrity.DESTROYED if want_destroyed else ItemIntegrity.INTACT,
                armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[mat],
                world_placement_spec=placement_spec,
                destruction_profile=destruction_profile,
            )
    return None


def _is_native_timber_stair(conn: dict[str, Any]) -> bool:
    return (
        str(conn.get("kind", "")) == "straight"
        and max(1, int(conn.get("width", 1))) == 2
        and int(conn.get("run") or 3) == 3
        and int(conn.get("rise", 0)) == 2
        and str(conn.get("art", "timber")) == "timber"
        and int(conn.get("cost_feet", 10)) == 10
    )


def _plan_connector_geometry(
    conn: dict[str, Any],
) -> tuple[
    list[WorldPosition],
    list[WorldPosition],
    set[WorldPosition],
    tuple[int, set[tuple[int, int]]],
]:
    """Compute canonical approach cells, arrival cells, body cells, and `(hi_z, upper_well_xy)` for one climb."""
    ckind = str(conn["kind"])
    sx, sy, base = (int(v) for v in conn["start"])
    cdir = str(conn["dir"])
    rise = int(conn["rise"])
    dx, dy = _STEP[cdir]
    lo_z = min(base, base + rise)
    hi_z = max(base, base + rise)
    body_xy: set[tuple[int, int]] = set()
    wells_xy: set[tuple[int, int]] = set()
    approach: list[WorldPosition] = []
    arrival: list[WorldPosition] = []

    if ckind == "straight":
        run = int(conn.get("run") or 3)
        width = max(1, int(conn.get("width", 1)))
        travel = cdir if rise >= 0 else _BACK[cdir]
        tdx, tdy = _STEP[travel]
        ldx, ldy = _STEP[_TURN_LEFT[travel]]
        foot_x = sx if rise >= 0 else sx + dx * (run - 1)
        foot_y = sy if rise >= 0 else sy + dy * (run - 1)
        for lane in range(width):
            fx = foot_x + ldx * lane
            fy = foot_y + ldy * lane
            approach.append((fx - tdx, fy - tdy, lo_z))
            arrival.append((fx + tdx * run, fy + tdy * run, hi_z))
            for k in range(run):
                cx, cy = fx + tdx * k, fy + tdy * k
                body_xy.add((cx, cy))
                # Matches support_validator headroom rule: final steps or descending stairs need upper well open
                if rise < 0 or k >= run - 2:
                    wells_xy.add((cx, cy))
    elif ckind == "ramp":
        run = int(conn.get("run") or 2 * abs(rise))
        width = max(1, int(conn.get("width", 1)))
        travel = cdir if rise >= 0 else _BACK[cdir]
        tdx, tdy = _STEP[travel]
        ldx, ldy = _STEP[_TURN_LEFT[travel]]
        foot_x = sx if rise >= 0 else sx + dx * (run - 1)
        foot_y = sy if rise >= 0 else sy + dy * (run - 1)
        for lane in range(width):
            fx = foot_x + ldx * lane
            fy = foot_y + tdy * 0 + ldy * lane
            approach.append((fx - tdx, fy - tdy, lo_z))
            arrival.append((fx + tdx * run, fy + tdy * run, hi_z))
            for k in range(run):
                body_xy.add((fx + tdx * k, fy + tdy * k))
    elif ckind in ("quarter", "half"):
        turn = str(conn.get("turn", "left"))
        d2 = _TURN_LEFT[cdir] if turn == "left" else _BACK[_TURN_LEFT[cdir]]
        d2x, d2y = _STEP[d2]
        approach.append((sx - dx, sy - dy, lo_z))
        if ckind == "quarter":
            arrival.append((sx + dx + 2 * d2x, sy + dy + 2 * d2y, hi_z))
            body_xy.update(((sx, sy), (sx + dx, sy + dy), (sx + dx + d2x, sy + dy + d2y)))
        else:
            arrival.append((sx - dx + d2x, sy - dy + d2y, hi_z))
            body_xy.update(((sx, sy), (sx + dx, sy + dy), (sx + dx + d2x, sy + dy + d2y), (sx + d2x, sy + d2y)))
        wells_xy.update(body_xy)
    elif ckind == "spiral":
        well = int(conn.get("well", 1))
        approach.append((sx - dx, sy - dy, lo_z))
        if well == 2:
            turn = str(conn.get("turn", "left"))
            td = _TURN_LEFT[cdir] if turn == "left" else _BACK[_TURN_LEFT[cdir]]
            tdx, tdy = _STEP[td]
            arrival.append((sx + tdx, sy + tdy, hi_z))
            body_xy.update(((sx, sy), (sx + dx, sy + dy), (sx + dx + tdx, sy + dy + tdy)))
        else:
            arrival.append((sx - dx, sy - dy, hi_z))
            body_xy.add((sx, sy))
        wells_xy.update(body_xy)
    elif ckind == "ladder":
        approach.append((sx - dx, sy - dy, lo_z))
        arrival.append((sx + dx, sy + dy, hi_z))
        body_xy.add((sx, sy))
        wells_xy.add((sx, sy))

    endpoints = set(approach) | set(arrival)
    body_cells = {
        (bx, by, bz)
        for bx, by in body_xy
        for bz in range(lo_z, hi_z + 1)
        if (bx, by, bz) not in endpoints
    }
    return approach, arrival, body_cells, (hi_z, wells_xy)


def _rot_ccw(dx: int, dy: int, q: int) -> tuple[int, int]:
    x, y = dx, dy
    for _ in range(q % 4):
        x, y = -y, x
    return (x, y)


def _canon_seam(x: int, y: int, side: str) -> tuple[int, int, str]:
    if side == "west":
        return (x - 1, y, "east")
    if side == "south":
        return (x, y - 1, "north")
    return (x, y, side)


def build_retaining_wall(*, height_steps: int = 2, display_name: str = "Retaining Wall") -> DirectionalWall:
    """Construct a directional masonry retaining wall using `BoundaryStructureKind.RETAINING_WALL`."""
    if height_steps < 1 or int(height_steps) != height_steps:
        raise ValueError("A retaining wall requires a positive integral height in steps")
    return DirectionalWall._create_bulk_wall(
        item_id="environment.retaining_wall",
        name=display_name,
        structure_kind=BoundaryStructureKind.RETAINING_WALL,
        material=Material.STONE,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.STONE],
        vertical_extent_steps=height_steps,
        blocked_channels=DIRECTIONAL_CHANNELS,
        is_targetable=False,
        include_in_senses_objects=False,
        include_in_adjacent_senses_objects=False,
        include_in_available_object_actions=False,
    )


def _build_parapet(*, display_name: str = "Parapet") -> DirectionalWall:
    """Low 1-step stone parapet standing on top of a retaining/cliff lip (blocks movement only)."""
    return DirectionalWall._create_bulk_wall(
        item_id="environment.directional_wall",
        name=display_name,
        structure_kind=BoundaryStructureKind.WALL,
        material=Material.STONE,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.STONE],
        vertical_extent_steps=1,
        blocked_channels=DIRECTIONAL_CHANNELS[:1],
    )


def _build_face_wall(
    face_kind: str,
    height_steps: int,
    label: str,
    warnings: list[str],
    *,
    warn_bank: bool = True,
) -> DirectionalWall:
    """Build a cliff, retaining wall, or embankment face provider for blueprint Step 3."""
    if face_kind == "retaining":
        return build_retaining_wall(height_steps=height_steps)
    if face_kind == "bank":
        if height_steps in (1, 2):
            return build_embankment(height_steps=height_steps)
        if warn_bank:
            warnings.append(f"Bank face '{label}' height={height_steps} exceeds embankment max 2; lowered to cliff.")
        return build_cliff_face(height_steps=height_steps)
    return build_cliff_face(height_steps=height_steps)


def _round_facts(centre: tuple[int, int], radius: float, half: float = 0.09375) -> tuple[set[tuple[int, int]], list[tuple[int, int, str]]]:
    x0, y0 = centre
    m = int(math.floor(radius + half + 0.5))
    inside: set[tuple[int, int]] = set()
    for dx in range(-m, m + 1):
        for dy in range(-m, m + 1):
            if (radius - half) - math.hypot(dx, dy) >= 0.10:
                inside.add((x0 + dx, y0 + dy))
    edges: list[tuple[int, int, str]] = []
    for (x, y) in sorted(inside):
        for side, (sx, sy) in _STEP.items():
            if (x + sx, y + sy) not in inside:
                edges.append((x, y, side))
    return (inside, edges)


def _pick_host_cell(grid: GridMap, cx: int, cy: int, z: int, cside: str) -> tuple[WorldPosition, CardinalDirection] | None:
    dx, dy = _STEP[cside]
    if grid.has_tile(cx, cy, z):
        return ((cx, cy, z), _CARD_MAP[cside])
    if grid.has_tile(cx + dx, cy + dy, z):
        return ((cx + dx, cy + dy, z), _CARD_MAP[_BACK[cside]])
    return None


def _default_light_from_meta(meta: dict[str, Any], override: LightLevel | None) -> LightLevel:
    if override is not None:
        return override
    name = str(meta.get("default_light", "bright")).lower()
    if name == "darkness":
        return LightLevel.DARKNESS
    if name == "dim":
        return LightLevel.DIM_LIGHT
    return LightLevel.BRIGHT_LIGHT


def _norm_connector_id(raw: str) -> str:
    clean = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in raw.lower()).strip("._-")
    if not clean:
        clean = "link"
    return clean if clean.startswith("connector.") else f"connector.bp.{clean}"


def _register_passage(
    grid: GridMap,
    authored_id: str,
    a: WorldPosition,
    b: WorldPosition,
    cost_feet: int,
    kind: TraversalConnectorKind = TraversalConnectorKind.PASSAGE,
    bidirectional: bool = True,
    flight_run_cells: int | None = None,
    *,
    presentation_key: str | None = None,
    structural: bool = False,
) -> UUID | None:
    defn = TraversalConnectorDefinition(
        authored_id=_norm_connector_id(authored_id),
        kind=kind,
        presentation_key=presentation_key or f"authored.blueprint.{kind.value}",
        endpoint_positions=(a, b),
        flight_run_cells=flight_run_cells,
        movement_cost_feet=int(cost_feet),
        structural=structural,
        bidirectional=bidirectional,
        enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT,
    )
    conn = grid.register_connector(defn)
    return conn.uuid if conn is not None else None


def _zero_tile_walking_cost(grid: GridMap, pos: WorldPosition) -> None:
    tile = grid.get_tile(*pos)
    if tile is not None and tile.walking_cost != 0:
        grid.set_tile(
            pos[0],
            pos[1],
            pos[2],
            fire_event=False,
            default_light=tile.default_light,
            walking_cost=0,
            swimming_cost=tile.swimming_cost,
            surface=tile.surface,
        )


def build_blueprint(
    grid: GridMap,
    blueprint: dict[str, Any],
    *,
    default_light: LightLevel | None = None,
    open_doors: bool = False,
    cold_wall_torches: bool = False,
) -> dict[str, Any]:
    """Populate `grid` from a canonical `nd.map_blueprint.v1` dictionary.

    Automatically binds `grid` as the active `get_map()` instance during loading and restores it
    on exit, batching derived spatial rebuilds via `grid.bulk_load()` before applying lights.
    """
    meta = blueprint.get("meta") or {}
    light = _default_light_from_meta(meta, default_light)
    default_art = str(meta.get("default_art_set", "ashlar_dressed"))

    objects: dict[str, UUID] = {}
    connectors: dict[str, UUID] = {}
    warnings: list[str] = []

    # Pre-index region environments so underground z < 0 chambers default to DARKNESS while open-air water keeps daylight.
    region_env_by_id: dict[str, EnvironmentKind] = {}
    for idx, reg in enumerate(blueprint.get("regions") or ()):
        if not isinstance(reg, dict):
            continue
        rid = str(reg.get("region_id") or reg.get("id") or f"region_{idx}").strip()
        if not rid:
            continue
        raw_kind = str(reg.get("kind") or "area").strip().lower()
        kind = raw_kind if raw_kind in _VALID_REGION_KINDS else "area"
        base_z = int(reg.get("base_height_steps") if reg.get("base_height_steps") is not None else reg.get("z", 0))
        tags_unique = tuple(sorted({str(t).strip() for t in (reg.get("tags") or ()) if str(t).strip()}))
        region_env_by_id[rid] = _infer_environment_kind(reg, kind, base_z, tags_unique)

    # Pre-index 4x2 native bridge surfaces AND non-native abutment cells (so step 1 sets walking_cost=0
    # BEFORE walls/doors/objects are placed, avoiding post-placement tile detachment errors!).
    native_bridge_surfaces: dict[tuple[int, int, int], TileSurface] = {}
    non_native_abutments: set[tuple[int, int, int]] = set()
    for br in blueprint.get("bridges") or ():
        ox, oy, oz = (int(v) for v in br["origin"])
        q = _QUARTER[str(br.get("dir", "east"))]
        blen = int(br.get("length", 4))
        bwid = int(br.get("width", 2))
        brise = int(br.get("rise", 2))
        if blen == 4 and bwid == 2 and brise == 2:
            bmat = "stone" if str(br.get("material", "timber")) == "stone" else "timber"
            for lx in range(4):
                for ly in range(2):
                    rx, ry = _rot_ccw(lx, ly, q)
                    native_bridge_surfaces[(ox + rx, oy + ry, oz + 2)] = bridge_deck_surface(
                        bmat, lx * 2 + ly, q  # type: ignore[arg-type]
                    )
        else:
            for lx in (0, blen - 1):
                for ly in range(bwid):
                    rx, ry = _rot_ccw(lx, ly, q)
                    non_native_abutments.add((ox + rx, oy + ry, oz))

    # Pre-index connector endpoints, stairwell openings, and non-native stair under-body blocks.
    conn_endpoints: set[WorldPosition] = set()
    stair_under_body_blocks: set[WorldPosition] = set()
    stair_wells_by_z: dict[int, set[tuple[int, int]]] = {}
    stair_arrs_by_z: dict[int, list[tuple[int, int]]] = {}
    for conn in blueprint.get("connectors") or ():
        ckind = str(conn.get("kind", ""))
        if ckind in ("rope", "lift", "passage"):
            ep = conn.get("endpoints") or ()
            if len(ep) >= 2:
                conn_endpoints.add((int(ep[0][0]), int(ep[0][1]), int(ep[0][2])))
                conn_endpoints.add((int(ep[1][0]), int(ep[1][1]), int(ep[1][2])))
            continue
        if "start" not in conn or "dir" not in conn:
            continue
        app_list, arr_list, body_cells, (well_z, wells_xy) = _plan_connector_geometry(conn)
        conn_endpoints.update(app_list)
        conn_endpoints.update(arr_list)
        if wells_xy:
            stair_wells_by_z.setdefault(well_z, set()).update(wells_xy)
        stair_arrs_by_z.setdefault(well_z, []).extend((pos[0], pos[1]) for pos in arr_list)
        # Native place_timber_stairs requires clear walkable lower receivers during placement and clears them itself.
        if not _is_native_timber_stair(conn):
            stair_under_body_blocks.update(body_cells)
    stair_under_body_blocks -= conn_endpoints

    roof_shells: dict[WorldPosition, dict[str, Any]] = {}
    roof_cells_by_building: dict[str, list[WorldPosition]] = {}
    roof_cells_by_xy: dict[tuple[int, int], list[WorldPosition]] = {}
    deck_cells_by_id: dict[str, set[tuple[int, int]]] = {}

    with GridMap.active_instance(grid):
        with grid.bulk_load():
            # 1. Tiles (and roof_shell / deck hydration)
            tile_rows: list[tuple[int, int, int, int, int, LightLevel, TileSurface]] = []
            for t in blueprint.get("tiles") or ():
                sk = str(t.get("support_kind", "ground"))
                x, y, z = int(t["x"]), int(t["y"]), int(t["z"])
                if sk == "roof_shell":
                    pos: WorldPosition = (x, y, z)
                    spec: dict[str, Any] = {
                        "support_kind": "roof_shell",
                        "terrain_id": str(t.get("terrain_id") or ""),
                        "quarter": int(t.get("quarter", 0)),
                    }
                    if t.get("roof_form"):
                        spec["roof_form"] = str(t["roof_form"])
                    if t.get("roof_piece_id"):
                        spec["roof_piece_id"] = str(t["roof_piece_id"])
                    if t.get("building_id"):
                        bid = str(t["building_id"])
                        spec["building_id"] = bid
                        roof_cells_by_building.setdefault(bid, []).append(pos)
                    roof_shells[pos] = spec
                    roof_cells_by_xy.setdefault((x, y), []).append(pos)
                    continue
                if sk == "cave_fill":
                    continue
                if sk == "deck" and t.get("deck_id"):
                    deck_cells_by_id.setdefault(str(t["deck_id"]), set()).add((x, y))
                coord = (x, y, z)
                walkable = (
                    bool(t.get("walkable", True))
                    and (coord not in non_native_abutments)
                    and (coord not in stair_under_body_blocks)
                )
                swimmable = bool(t.get("swimmable", False))
                ter = str(t.get("terrain_id", "flagstone_3d")).lower()
                is_wood = "oak" in ter or "wood" in ter or "plank" in ter or "deck" in ter
                surf = native_bridge_surfaces.get(coord) or (
                    _WATER_SURFACE if swimmable else (_WOOD_SURFACE if is_wood else _STONE_SURFACE)
                )
                if default_light is not None:
                    tile_light = default_light
                elif z < 0 and (not swimmable or region_env_by_id.get(str(t.get("region_id") or "")) == "underground"):
                    tile_light = LightLevel.DARKNESS
                else:
                    tile_light = light
                walk_cost = (2 if swimmable else 1) if walkable else 0
                tile_rows.append((x, y, z, walk_cost, 1 if swimmable else 0, tile_light, surf))
            grid.bulk_set_tiles(tile_rows)

            # 2. Edges (cardinal walls/doors/windows/fences/railings + diagonal center walls)
            occupied_edge_bands: set[tuple[int, int, str, int]] = set()
            for ei, e in enumerate(blueprint.get("edges") or ()):
                side = str(e["side"])
                ex, ey, ez = int(e["x"]), int(e["y"]), int(e["z"])
                eh = int(e.get("height_steps", 2))
                ekind = str(e.get("kind", "wall"))
                art = str(e.get("art_set") or default_art)
                label = str(e.get("label") or f"edge_{ei}")
                if str(e.get("integrity", "intact")) == "destroyed":
                    continue

                if side in ("ne", "nw", "se", "sw"):
                    if ekind == "arch":
                        continue
                    if not grid.has_tile(ex, ey, ez):
                        warnings.append(f"Skipped diagonal '{label}' at ({ex},{ey},{ez}): no host tile.")
                        continue
                    # Canonical +Y=north: 'nw' & 'se' cut corners along SW-NE (rising=1); 'ne' & 'sw' along NW-SE (falling=2)
                    rising = side in ("nw", "se")
                    fam = "redwood" if art in _WOOD_SETS else "dressed_stone"
                    if art not in ("ashlar_dressed", "ashlar_gray", "plank_weathered"):
                        warnings.append(f"Diagonal '{label}' art '{art}' lowered to shaped wall family '{fam}'.")
                    item_id = f"environment.wall.{fam}_diagonal_{'rising' if rising else 'falling'}"
                    item = build_shaped_wall(item_id, uuid4())
                    item.place_on_grid((ex, ey, ez), orientation=CardinalDirection.EAST, base_height_steps=ez)
                    objects[label] = item.uuid
                    continue

                cs = _canon_seam(ex, ey, side)
                for b in range(ez, ez + eh):
                    occupied_edge_bands.add((cs[0], cs[1], cs[2], b))
                if ekind == "arch":
                    continue
                host = _pick_host_cell(grid, ex, ey, ez, side)
                if host is None:
                    warnings.append(f"Skipped cardinal edge '{label}' at ({ex},{ey},{ez}) {side}: no adjacent tile.")
                    continue
                hpos, hdir = host
                mat = Material.WOOD if art in _WOOD_SETS else Material.STONE

                if ekind == "window":
                    wid = str(e.get("item_id") or "environment.window.decorative_97")
                    if wid not in WINDOW_DEFINITIONS:
                        wid = "environment.window.decorative_97"
                    asm = place_window(wid, hpos, hdir)
                    objects[label] = asm.wall.uuid
                    if asm.insert is not None:
                        objects[f"{label}_insert"] = asm.insert.uuid
                    if eh > 2:
                        cap_w = DirectionalWall(
                            source_entity_uuid=uuid4(),
                            item_id="environment.directional_wall",
                            name="Directional Wall",
                            material=mat,
                            armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[mat],
                            vertical_extent_steps=eh - 2,
                            architecture=True,
                        )
                        cap_w.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez + 2)
                        objects[f"{label}_upper"] = cap_w.uuid
                elif ekind == "door":
                    did = str(e.get("item_id") or "")
                    is_open = bool(open_doors or e.get("is_open", False))
                    if did and did in DOOR_PROFILES:
                        provider = build_authored_door(did, is_open=is_open)
                    else:
                        provider = build_directional_door(is_open=is_open)
                    provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez)
                    objects[label] = provider.uuid
                    door_ext = int(getattr(provider.world_placement_spec, "vertical_extent_steps", 2))
                    if eh > door_ext:
                        cap_d = DirectionalWall(
                            source_entity_uuid=uuid4(),
                            item_id="environment.directional_wall",
                            name="Directional Wall",
                            material=mat,
                            armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[mat],
                            vertical_extent_steps=eh - door_ext,
                            architecture=True,
                        )
                        cap_d.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez + door_ext)
                        objects[f"{label}_upper"] = cap_d.uuid
                elif ekind in ("fence", "railing"):
                    look = "picket" if "picket" in str(e.get("item_id", "")).lower() else "rail"
                    provider = build_wood_fence(variant=ItemVisualVariantParameters(visual_variant_id=look))
                    provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez)
                    objects[label] = provider.uuid
                else:
                    if eh != 2:
                        provider = DirectionalWall(
                            source_entity_uuid=uuid4(),
                            item_id="environment.directional_wall",
                            name="Directional Wall",
                            material=mat,
                            armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[mat],
                            vertical_extent_steps=eh,
                            architecture=True,
                        )
                    else:
                        provider = build_directional_wall(material=mat)
                    provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez)
                    objects[label] = provider.uuid

            # 3. Directional height faces (`cliff`, `retaining`, `bank`) + optional `parapet`
            for fi, f in enumerate(blueprint.get("faces") or ()):
                fx, fy, fz = int(f["x"]), int(f["y"]), int(f["base_z"])
                fh = int(f.get("height_steps", 2))
                fside = str(f["side"])
                fkind = str(f["kind"])
                high_z = fz + fh
                label = str(f.get("label") or f"face_{fi}")
                sdx, sdy = _STEP[fside]
                nx, ny = fx + sdx, fy + sdy
                if grid.has_tile(fx, fy, high_z):
                    hpos = (fx, fy, high_z)
                    hdir = _CARD_MAP[fside]
                elif grid.has_tile(nx, ny, fz):
                    hpos = (nx, ny, fz)
                    hdir = _CARD_MAP[_BACK[fside]]
                else:
                    warnings.append(f"Skipped face '{label}' at ({fx},{fy},{fz}) {fside}: no high/low tile.")
                    continue

                provider = _build_face_wall(fkind, fh, label, warnings, warn_bank=True)
                provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=fz)
                objects[label] = provider.uuid

                cs = _canon_seam(fx, fy, fside)
                # When both low-side tiles exist beneath an upper slab/deck host, block the low level too
                # so walkers on level lz cannot cross straight through the face (matches walk_graph).
                if hpos[2] != fz or any(
                    grid.has_tile(fx, fy, lz) and grid.has_tile(nx, ny, lz) and lz != hpos[2]
                    for lz in range(fz, high_z)
                ):
                    fdir = _CARD_MAP[fside]
                    bdir = _CARD_MAP[_BACK[fside]]
                    for lz in range(fz, high_z):
                        if lz == hpos[2]:
                            continue
                        if not (grid.has_tile(fx, fy, lz) and grid.has_tile(nx, ny, lz)):
                            continue
                        if any((cs[0], cs[1], cs[2], b) in occupied_edge_bands for b in range(fz, high_z)):
                            continue
                        if any(grid.has_boundary_objects_at((fx, fy, lz), fdir, b) for b in range(fz, high_z)):
                            continue
                        if any(grid.has_boundary_objects_at((nx, ny, lz), bdir, b) for b in range(fz, high_z)):
                            continue
                        low_prov = _build_face_wall(fkind, fh, label, warnings, warn_bank=False)
                        low_prov.place_on_grid((fx, fy, lz), boundary_direction=fdir, base_height_steps=fz)
                        objects[f"{label}_low_{lz}"] = low_prov.uuid
                        for b in range(fz, high_z):
                            occupied_edge_bands.add((cs[0], cs[1], cs[2], b))
                        break

                if f.get("parapet") and grid.has_tile(fx, fy, high_z):
                    if (cs[0], cs[1], cs[2], high_z) not in occupied_edge_bands:
                        pp = _build_parapet()
                        pp.place_on_grid((fx, fy, high_z), boundary_direction=_CARD_MAP[fside], base_height_steps=high_z)
                        objects[f"{label}_parapet"] = pp.uuid
                        occupied_edge_bands.add((cs[0], cs[1], cs[2], high_z))

            # 4. Round tower forms -> staircase cardinal walls (`facts_round`)
            for fm in blueprint.get("forms") or ():
                fid = str(fm["id"])
                cx, cy = int(fm["centre"][0]), int(fm["centre"][1])
                rad = float(fm["radius"])
                inside, ring_edges = _round_facts((cx, cy), rad)
                m_card = int(rad - 0.5)
                opening_slots: dict[tuple[int, int, str, int], str] = {}
                card_slot = {
                    "e": (cx + m_card, cy, "east"),
                    "n": (cx, cy + m_card, "north"),
                    "w": (cx - m_card, cy, "west"),
                    "s": (cx, cy - m_card, "south"),
                }
                for op in fm.get("openings") or ():
                    if op.get("at") in card_slot:
                        ox, oy, os = card_slot[str(op["at"])]
                        opening_slots[(ox, oy, os, int(op.get("base", 0)))] = str(op["kind"])
                for sb, st in fm.get("storeys") or ((0, 2),):
                    sb, st = int(sb), int(st)
                    eh = max(1, st - sb)
                    form_light = (
                        default_light if default_light is not None
                        else (LightLevel.DARKNESS if sb < 0 else light)
                    )
                    for (ix, iy) in inside:
                        if not grid.has_tile(ix, iy, sb):
                            grid.set_tile(ix, iy, sb, fire_event=False, default_light=form_light, surface=_STONE_SURFACE)
                    for ri, (rx, ry, rside) in enumerate(ring_edges):
                        cs = _canon_seam(rx, ry, rside)
                        if any((cs[0], cs[1], cs[2], b) in occupied_edge_bands for b in range(sb, st)):
                            continue
                        op_kind = opening_slots.get((rx, ry, rside, sb))
                        hdir = _CARD_MAP[rside]
                        try:
                            if op_kind == "door":
                                pv = build_directional_door(is_open=bool(open_doors))
                                pv.place_on_grid((rx, ry, sb), boundary_direction=hdir, base_height_steps=sb)
                                objects[f"{fid}_s{sb}_{ri}"] = pv.uuid
                            elif op_kind in ("window", "loop"):
                                asm = place_window("environment.window.decorative_97", (rx, ry, sb), hdir)
                                objects[f"{fid}_s{sb}_{ri}"] = asm.wall.uuid
                            else:
                                pv = build_directional_wall() if eh == 2 else DirectionalWall(
                                    source_entity_uuid=uuid4(), item_id="environment.directional_wall",
                                    vertical_extent_steps=eh, architecture=True,
                                )
                                pv.place_on_grid((rx, ry, sb), boundary_direction=hdir, base_height_steps=sb)
                                objects[f"{fid}_s{sb}_{ri}"] = pv.uuid
                        except ValueError as exc:
                            warnings.append(f"Round tower '{fid}' wall at {(rx, ry, sb)} {rside} skipped ({exc}).")
                        for b in range(sb, st):
                            occupied_edge_bands.add((cs[0], cs[1], cs[2], b))

            # 5. Bridges + bridge side parapets
            for br in blueprint.get("bridges") or ():
                bid = str(br["id"])
                ox, oy, oz = (int(v) for v in br["origin"])
                bdir = str(br.get("dir", "east"))
                blen = int(br.get("length", 4))
                bwid = int(br.get("width", 2))
                brise = int(br.get("rise", 2))
                bmat = "stone" if str(br.get("material", "timber")) == "stone" else "timber"
                if blen == 4 and bwid == 2 and brise == 2:
                    bodies = place_bridge_abutments((ox, oy, oz), material=bmat, orientation=_CARD_MAP[bdir])  # type: ignore[arg-type]
                    for bi, body in enumerate(bodies):
                        objects[f"{bid}_bank_{bi}"] = body.uuid
                else:
                    # Non-native abutment tiles were already created with walking_cost=0 in step 1 (zero detachment!).
                    warnings.append(
                        f"Bridge '{bid}' ({blen}x{bwid}, rise={brise}) differs from native 4x2 rise=2 recipe; "
                        "lowered to upper deck tiles + non-walkable abutment cells."
                    )
                if bool(br.get("parapet", True)):
                    dx, dy = _STEP[bdir]
                    left_s = _TURN_LEFT[bdir]
                    right_s = _BACK[left_s]
                    ldx, ldy = _STEP[left_s]
                    deck_z = oz + brise
                    for k in range(blen):
                        flanks = (
                            (ox + dx * k, oy + dy * k, right_s),
                            (ox + dx * k + ldx * (bwid - 1), oy + dy * k + ldy * (bwid - 1), left_s),
                        )
                        for pi, (px, py, pside) in enumerate(flanks):
                            cs = _canon_seam(px, py, pside)
                            if (cs[0], cs[1], cs[2], deck_z) in occupied_edge_bands:
                                continue
                            if not grid.has_tile(px, py, deck_z):
                                continue
                            pp = _build_parapet(display_name="Bridge Parapet")
                            pp.place_on_grid((px, py, deck_z), boundary_direction=_CARD_MAP[pside], base_height_steps=deck_z)
                            objects[f"{bid}_parapet_{k}_{pi}"] = pp.uuid
                            occupied_edge_bands.add((cs[0], cs[1], cs[2], deck_z))

            # 5b. Deck perimeter & stairwell hole railings
            for deck in blueprint.get("decks") or ():
                railing_cfg = str(deck.get("railing", "auto"))
                if not railing_cfg or railing_cfg == "none":
                    continue
                did = str(deck["id"])
                hz = int(deck["z"])
                d_cells = set(deck_cells_by_id.get(did, ()))
                if not d_cells:
                    d_cells = {(int(c[0]), int(c[1])) for c in (deck.get("cells") or ())}
                if not d_cells:
                    continue
                wells = stair_wells_by_z.get(hz, set())
                deck_surface_cells = d_cells - wells
                hole_railing = bool(deck.get("hole_railing", False))
                gaps: set[tuple[int, int, str]] = {
                    _canon_seam(int(g["x"]), int(g["y"]), str(g["side"]))
                    for g in (deck.get("gaps") or ())
                }
                for ax, ay in stair_arrs_by_z.get(hz, ()):
                    for side, (sdx, sdy) in _STEP.items():
                        if (ax + sdx, ay + sdy) in wells:
                            gaps.add(_canon_seam(ax, ay, side))
                for cx, cy in sorted(deck_surface_cells):
                    for side in ("east", "north", "west", "south"):
                        sdx, sdy = _STEP[side]
                        nx, ny = cx + sdx, cy + sdy
                        if (nx, ny) in deck_surface_cells:
                            continue
                        is_well = (nx, ny) in wells
                        if is_well and not hole_railing:
                            continue
                        if not is_well and grid.is_walkable(nx, ny, hz):
                            continue
                        cs = _canon_seam(cx, cy, side)
                        if cs in gaps or (cs[0], cs[1], cs[2], hz) in occupied_edge_bands:
                            continue
                        host = _pick_host_cell(grid, cx, cy, hz, side)
                        if host is None:
                            continue
                        hpos, hdir = host
                        rp = _build_parapet(display_name="Deck Railing")
                        rp.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=hz)
                        objects[f"{did}_rail_{cx}_{cy}_{side}"] = rp.uuid
                        occupied_edge_bands.add((cs[0], cs[1], cs[2], hz))

            # 6. Connectors (stairs, ramps, ladders, rope, lift, passage)
            for conn in blueprint.get("connectors") or ():
                cid = str(conn["id"])
                ckind = str(conn["kind"])
                cost = int(conn.get("cost_feet", 10))
                bidir = bool(conn.get("bidirectional", True))

                if ckind in ("rope", "lift", "passage"):
                    ep = conn["endpoints"]
                    a = (int(ep[0][0]), int(ep[0][1]), int(ep[0][2]))
                    b = (int(ep[1][0]), int(ep[1][1]), int(ep[1][2]))
                    tk = {
                        "rope": TraversalConnectorKind.ROPE,
                        "lift": TraversalConnectorKind.LIFT,
                        "passage": TraversalConnectorKind.PASSAGE,
                    }[ckind]
                    uid = _register_passage(
                        grid, cid, a, b, cost, kind=tk, bidirectional=bidir,
                        presentation_key=f"authored.blueprint.{ckind}", structural=(ckind != "rope"),
                    )
                    if uid:
                        connectors[cid] = uid
                    continue

                sx, sy, base = (int(v) for v in conn["start"])
                cdir = str(conn["dir"])
                rise = int(conn["rise"])
                dx, dy = _STEP[cdir]
                if ckind == "straight":
                    run = int(conn.get("run") or 3)
                    width = max(1, int(conn.get("width", 1)))
                    art = str(conn.get("art", "timber"))
                    lo = min(base, base + rise)
                    hi = max(base, base + rise)
                    travel = cdir if rise > 0 else _BACK[cdir]
                    tdx, tdy = _STEP[travel]
                    ldx, ldy = _STEP[_TURN_LEFT[travel]]
                    foot_x = sx if rise > 0 else sx + dx * (run - 1)
                    foot_y = sy if rise > 0 else sy + dy * (run - 1)
                    # Check native 2x3 rise=+2 timber flight recipe
                    if _is_native_timber_stair(conn):
                        rot_map = {"south": 0, "east": 1, "north": 2, "west": 3}
                        rq = rot_map[cdir]
                        off_x, off_y = _rot_ccw(0, 2, rq)
                        origin = (sx - off_x, sy - off_y, base)
                        orient = (CardinalDirection.EAST, CardinalDirection.NORTH, CardinalDirection.WEST, CardinalDirection.SOUTH)[rq]
                        try:
                            body = place_timber_stairs(origin, authored_id=_norm_connector_id(cid), orientation=orient)
                            objects[cid] = body.uuid
                            continue
                        except ValueError as exc:
                            warnings.append(f"Stair '{cid}' fell back from native place_timber_stairs ({exc}).")
                            _, _, body_cells, _ = _plan_connector_geometry(conn)
                            for bc in body_cells - conn_endpoints:
                                _zero_tile_walking_cost(grid, bc)
                    for lane in range(width):
                        fx = foot_x + ldx * lane
                        fy = foot_y + ldy * lane
                        a_pt: WorldPosition = (fx - tdx, fy - tdy, lo)
                        b_pt: WorldPosition = (fx + tdx * run, fy + tdy * run, hi)
                        if 1 <= run <= 3:
                            uid = _register_passage(
                                grid, f"{cid}.lane{lane}", a_pt, b_pt, cost,
                                kind=TraversalConnectorKind.VERTICAL_STAIRS, flight_run_cells=run,
                                presentation_key="authored.blueprint.vertical_stairs", structural=True,
                            )
                        else:
                            warnings.append(f"Stair '{cid}' run={run} > 3 lowered to PASSAGE connector.")
                            uid = _register_passage(
                                grid, f"{cid}.lane{lane}", a_pt, b_pt, cost,
                                presentation_key="authored.blueprint.straight", structural=True,
                            )
                        if uid:
                            connectors[f"{cid}.lane{lane}"] = uid
                elif ckind == "ramp":
                    run = int(conn.get("run") or 2 * rise)
                    width = max(1, int(conn.get("width", 1)))
                    ldx, ldy = _STEP[_TURN_LEFT[cdir]]
                    axis = SlopeAxis.EAST_WEST if cdir in ("east", "west") else SlopeAxis.NORTH_SOUTH
                    warnings.append(f"Ramp '{cid}' (0.5H/cell visual slope) approximated with integer tile RAMP flags + PASSAGE link.")
                    for k in range(run):
                        for lane in range(width):
                            rx, ry = sx + dx * k + ldx * lane, sy + dy * k + ldy * lane
                            if grid.has_tile(rx, ry, base):
                                grid.set_tile_elevation((rx, ry, base), height=base, surface_kind=ElevationSurfaceKind.RAMP, slope_axis=axis)
                    for lane in range(width):
                        a_pt = (sx - dx + ldx * lane, sy - dy + ldy * lane, base)
                        b_pt = (sx + dx * run + ldx * lane, sy + dy * run + ldy * lane, base + rise)
                        uid = _register_passage(
                            grid, f"{cid}.lane{lane}", a_pt, b_pt, cost,
                            presentation_key="authored.blueprint.ramp", structural=True,
                        )
                        if uid:
                            connectors[f"{cid}.lane{lane}"] = uid
                elif ckind in ("quarter", "half"):
                    turn = str(conn.get("turn", "left"))
                    d2 = _TURN_LEFT[cdir] if turn == "left" else _BACK[_TURN_LEFT[cdir]]
                    d2x, d2y = _STEP[d2]
                    a_pt = (sx - dx, sy - dy, base)
                    if ckind == "quarter":
                        b_pt = (sx + dx + 2 * d2x, sy + dy + 2 * d2y, base + rise)
                    else:
                        b_pt = (sx - dx + d2x, sy - dy + d2y, base + rise)
                    warnings.append(f"Turning stair '{cid}' ({ckind}) lowered to PASSAGE connector (non-cardinal endpoints).")
                    uid = _register_passage(
                        grid, cid, a_pt, b_pt, cost,
                        presentation_key=f"authored.blueprint.{ckind}", structural=True,
                    )
                    if uid:
                        connectors[cid] = uid
                elif ckind == "spiral":
                    well = int(conn.get("well", 1))
                    a_pt = (sx - dx, sy - dy, base)
                    b_pt = (sx - dx, sy - dy, base + rise)
                    if well == 2:
                        # 4th quadrant landing sits adjacent to entry cell along turn direction
                        turn = str(conn.get("turn", "left"))
                        td = _TURN_LEFT[cdir] if turn == "left" else _BACK[_TURN_LEFT[cdir]]
                        tdx, tdy = _STEP[td]
                        b_pt = (sx + tdx, sy + tdy, base + rise)
                    warnings.append(f"Spiral stair '{cid}' (well={well}) lowered to PASSAGE connector.")
                    uid = _register_passage(
                        grid, cid, a_pt, b_pt, cost,
                        presentation_key="authored.blueprint.spiral", structural=True,
                    )
                    if uid:
                        connectors[cid] = uid
                elif ckind == "ladder":
                    a_pt = (sx - dx, sy - dy, base)
                    b_pt = (sx + dx, sy + dy, base + rise)
                    warnings.append(f"Ladder '{cid}' lowered to PASSAGE connector (start cell separates approach & arrival by 2).")
                    uid = _register_passage(
                        grid, cid, a_pt, b_pt, cost,
                        presentation_key="authored.blueprint.ladder", structural=True,
                    )
                    if uid:
                        connectors[cid] = uid

            # 7. Attachments (mechanical lights only; cosmetic skipped)
            for att in blueprint.get("attachments") or ():
                aid = str(att["id"])
                akind = str(att["kind"])
                ax, ay, az = int(att["x"]), int(att["y"]), int(att["z"])
                if akind == "torch":
                    aside = str(att["side"])
                    dx, dy = _STEP[aside]
                    target = (ax, ay, az) if grid.has_tile(ax, ay, az) else ((ax + dx, ay + dy, az) if grid.has_tile(ax + dx, ay + dy, az) else None)
                    if target is not None:
                        torch = build_wall_torch()
                        torch.place_on_grid(target, orientation=_CARD_MAP[aside], base_height_steps=az)
                        objects[aid] = torch.uuid
                        warnings.append(f"Wall torch '{aid}' mounted tile-centered at {target} (face specificity omitted in GridMap).")
                elif akind == "beam":
                    warnings.append(f"Beam attachment '{aid}' skipped (native place_overhead_beam requires exact 5-cell fantasy_f8 span).")

            # 8. Center props (with idiomatic state hydration: state/integrity, is_open, is_lit, visual_variant_id)
            anchored_lit_ids: set[str] = {
                str(lt["anchor_object_id"])
                for lt in (blueprint.get("lights") or ())
                if lt.get("anchor_object_id") and bool(lt.get("lit", True))
            }
            for obj in blueprint.get("objects") or ():
                oid = str(obj["id"])
                iid = str(obj.get("item_id") or "")
                raw_asset = str(obj.get("asset_id") or "")
                if not iid and raw_asset in _ASSET_ID_TO_ITEM_ID:
                    iid = _ASSET_ID_TO_ITEM_ID[raw_asset]
                ox, oy, oz = int(obj["x"]), int(obj["y"]), int(obj["z"])
                if (not iid and not raw_asset) or not grid.has_tile(ox, oy, oz):
                    continue
                rq = int(obj.get("rotation_quarter", 0)) % 4
                orient = (CardinalDirection.EAST, CardinalDirection.NORTH, CardinalDirection.WEST, CardinalDirection.SOUTH)[rq]
                raw_state = str(obj.get("state") or "intact").strip().lower()
                raw_open = obj.get("is_open")
                raw_lit = obj.get("is_lit")
                raw_rig = str(obj.get("rig_state") or "").strip().lower()
                raw_var = str(obj.get("visual_variant_id") or "").strip()
                if not raw_var and raw_rig in ("ready", "loaded", "charging", "spent", "unlit", "sprung", "hoisting", "empty", "full", "partly_empty"):
                    raw_var = raw_rig
                want_destroyed = raw_state in ("destroyed", "broken")
                try:
                    if iid == "environment.control_lever":
                        raw_target_id = str(obj.get("target_object_id") or "")
                        target_uuid = objects.get(raw_target_id) if raw_target_id else None
                        raw_target_kind = str(obj.get("target_kind") or "door").strip().lower()
                        target_kind = "light" if raw_target_kind == "light" else "door"
                        prop = build_control_lever(
                            ControlLink(
                                target_item_uuid=target_uuid or uuid4(),
                                target_kind=target_kind,
                            ),
                            is_engaged=(raw_rig == "engaged"),
                        )
                    elif (raw_lit is not None or raw_rig == "unlit") and iid in LIGHT_FIXTURE_PRESETS:
                        prop = build_lit_prop(iid)
                    elif iid in WORLD_PROP_PROFILES:
                        prof = WORLD_PROP_PROFILES[iid]
                        v_param = None
                        if raw_var:
                            if raw_var in (prof.visual_variants or ()):
                                v_param = ItemVisualVariantParameters(visual_variant_id=raw_var)
                            elif obj.get("visual_variant_id"):
                                warnings.append(f"Prop '{oid}' ({iid}): ignored unsupported visual_variant_id '{raw_var}'")
                        if want_destroyed:
                            try:
                                prop = build_world_prop(
                                    iid,
                                    variant=v_param,
                                    integrity=ItemIntegrity.DESTROYED,
                                    defer_behaviors=True,
                                )
                            except ValueError:
                                prop = build_world_prop(iid, variant=v_param, defer_behaviors=True)
                                warnings.append(f"Prop '{oid}' ({iid}): no persistent destruction_profile; loaded intact.")
                        else:
                            prop = build_world_prop(iid, variant=v_param, defer_behaviors=True)
                    elif iid in DIRECT_ITEM_BUILDERS:
                        prop = build_authored_item(iid, uuid4())
                    else:
                        fallback_prop = _build_blueprint_fallback_prop(raw_asset, want_destroyed=want_destroyed) if raw_asset else None
                        if fallback_prop is None:
                            warnings.append(f"Prop '{oid}' ({iid or raw_asset}) skipped during GridMap lowering: unknown item_id")
                            continue
                        prop = fallback_prop
                    if want_destroyed and getattr(prop, "integrity", None) is not ItemIntegrity.DESTROYED:
                        if getattr(prop, "destruction_profile", None) is not None and hasattr(prop, "initialize_integrity"):
                            prop.integrity = ItemIntegrity.DESTROYED
                            prop.initialize_integrity()
                    eff_open = raw_open if isinstance(raw_open, bool) else (True if raw_rig == "open" else (False if raw_rig == "closed" else None))
                    if eff_open is not None and hasattr(prop, "is_open") and getattr(prop, "has_lid", True):
                        prop.is_open = eff_open
                    if raw_rig in ("engaged", "disengaged") and hasattr(prop, "is_engaged"):
                        prop.is_engaged = (raw_rig == "engaged")
                    place_kind = getattr(getattr(prop, "world_placement_spec", None), "kind", None)
                    if place_kind is WorldPlacementKind.BOUNDARY:
                        prop.place_on_grid((ox, oy, oz), boundary_direction=orient, base_height_steps=oz)
                    else:
                        prop.place_on_grid((ox, oy, oz), orientation=orient)
                    if raw_lit is True and not want_destroyed and oid not in anchored_lit_ids and hasattr(prop, "light"):
                        if not (cold_wall_torches and isinstance(prop, WallTorch)):
                            prop.light()
                    elif (raw_lit is False or raw_rig == "unlit") and getattr(prop, "is_lit", False) and hasattr(prop, "extinguish"):
                        prop.extinguish()
                    objects[oid] = prop.uuid
                except Exception as exc:
                    warnings.append(f"Prop '{oid}' ({iid or raw_asset}) skipped during GridMap lowering: {exc}")

        # 9. Point / typed city lights (runs AFTER exiting bulk_load so _cell_exists & _transit are populated!)
        lights_out: dict[str, UUID] = {}
        light_ids: list[str] = []
        light_specs = []
        for li, lt in enumerate(blueprint.get("lights") or ()):
            if not bool(lt.get("lit", True)):
                continue
            lid = str(lt.get("id") or f"light_{li}")
            resolved = _resolve_blueprint_light_origin(grid, lt)
            if resolved is None:
                continue
            light_pos, height_feet = resolved
            if lt.get("bright_feet") is not None or lt.get("dim_feet") is not None or lt.get("very_bright_feet") is not None:
                bright_ft = max(0, int(round(float(lt.get("bright_feet") or 0.0))))
                dim_ft = max(0, int(round(float(lt.get("dim_feet") or 0.0))))
                very_bright_ft = max(0, int(round(float(lt.get("very_bright_feet") or 0.0))))
            elif lt.get("radius") is not None:
                rad_cells = max(0.0, float(lt["radius"]))
                half_ft = max(5, int(round(rad_cells * 2.5)))
                bright_ft = half_ft
                dim_ft = half_ft
                very_bright_ft = 0
            else:
                bright_ft = 20
                dim_ft = 20
                very_bright_ft = 0
            if bright_ft == 0 and dim_ft == 0 and very_bright_ft == 0:
                continue
            app = normalize_light_appearance(lt.get("appearance"), default="torch")
            chex = lt.get("color_hex")
            if not isinstance(chex, str) or len(chex) != 7 or not chex.startswith("#"):
                col_v = lt.get("color")
                if isinstance(col_v, str) and len(col_v) == 7 and col_v.startswith("#"):
                    chex = col_v.lower()
                elif isinstance(col_v, (list, tuple)) and len(col_v) >= 3:
                    cr = max(0, min(255, int(round(float(col_v[0]) * 255.0))))
                    cg = max(0, min(255, int(round(float(col_v[1]) * 255.0))))
                    cb = max(0, min(255, int(round(float(col_v[2]) * 255.0))))
                    chex = f"#{cr:02x}{cg:02x}{cb:02x}"
                else:
                    chex = None
            energy_raw = lt.get("energy") if lt.get("energy") is not None else lt.get("intensity")
            intensity_v = float(energy_raw) if (energy_raw is not None and float(energy_raw) > 0.0) else None
            anchor_id = str(lt.get("anchor_object_id") or "")
            anchor_uuid = objects.get(anchor_id) if anchor_id else None
            if cold_wall_torches and anchor_uuid is not None and isinstance(BaseBlock.get(anchor_uuid), WallTorch):
                continue
            light_ids.append(lid)
            light_specs.append((light_pos, very_bright_ft, bright_ft, dim_ft, anchor_uuid, app, height_feet, chex, intensity_v))
        if light_specs:
            for lid, luuid in zip(light_ids, grid.add_light_sources_batch(light_specs), strict=True):
                lights_out[lid] = luuid

        # 10. Hydrate roof_shells, regions/areas, and world atmosphere onto GridMap
        if roof_shells:
            grid.set_roof_shells(roof_shells)

        atmosphere = _hydrate_atmosphere(meta, light)
        if atmosphere is not None:
            grid.set_atmosphere(atmosphere)

        hydrated_regions = _hydrate_regions(
            blueprint.get("regions") or (),
            roof_cells_by_building=roof_cells_by_building,
            roof_cells_by_xy=roof_cells_by_xy,
            warnings=warnings,
        )
        if hydrated_regions:
            hydrated_regions = grid.set_regions(hydrated_regions)

        probes: dict[str, tuple[int, ...]] = {}
        for pi, pr in enumerate(blueprint.get("probes") or ()):
            if not isinstance(pr, dict):
                continue
            pname = str(pr.get("name") or pr.get("id") or f"probe_{pi}")
            pt = pr.get("point") or pr.get("cell")
            if isinstance(pt, (list, tuple)) and len(pt) >= 3:
                probes[pname] = tuple(int(v) for v in pt[:3])
        return {
            "objects": objects,
            "connectors": connectors,
            "lights": lights_out,
            "probes": probes,
            "regions": hydrated_regions,
            "roof_shells": roof_shells,
            "atmosphere": atmosphere,
            "warnings": warnings,
        }


def _resolve_blueprint_light_origin(grid: GridMap, lt: dict[str, Any]) -> tuple[WorldPosition, int] | None:
    """Resolve explicit `cell`/`x,y,z` or `pos`-only blueprint lights to `(support_pos, height_feet)`."""
    cell_v = lt.get("cell")
    has_cell = False
    if isinstance(cell_v, (list, tuple)) and len(cell_v) >= 3:
        lx, ly, lz = int(cell_v[0]), int(cell_v[1]), int(cell_v[2])
        has_cell = True
    elif "x" in lt and "y" in lt:
        lx, ly, lz = int(lt.get("x", 0)), int(lt.get("y", 0)), int(lt.get("z", 0))
        has_cell = True
    else:
        pos_v = lt.get("pos")
        if not isinstance(pos_v, (list, tuple)) or len(pos_v) < 3:
            return None
        lx, ly = round(float(pos_v[0])), round(float(pos_v[2]))
        target_z = float(pos_v[1]) / 0.8165 - 1.0
        supports = grid.supports_at(lx, ly)
        if supports:
            best = min(
                supports,
                key=lambda t: (0 if (t.walking_cost or len(supports) == 1) else 1, abs(t.height - target_z)),
            )
            return ((lx, ly, best.height), SAMPLE_FEET)
        lz = int(round(target_z))

    if grid.has_tile(lx, ly, lz):
        return ((lx, ly, lz), SAMPLE_FEET)
    supports = grid.supports_at(lx, ly)
    if supports:
        best = min(
            supports,
            key=lambda t: (0 if (t.walking_cost or len(supports) == 1) else 1, abs(t.height - lz)),
        )
        if has_cell and lz > best.height:
            return ((lx, ly, best.height), SAMPLE_FEET + (lz - best.height) * 5)
        return ((lx, ly, best.height), SAMPLE_FEET)
    for dx, dy in _STEP.values():
        if grid.has_tile(lx + dx, ly + dy, lz):
            return ((lx + dx, ly + dy, lz), SAMPLE_FEET)
    return None


_VALID_REGION_KINDS: frozenset[str] = frozenset({
    "building", "storey", "room", "area", "district", "courtyard", "plaza", "dungeon", "secret",
})
_VALID_ENV_KINDS: frozenset[str] = frozenset({"outdoor", "covered_open", "indoor", "underground"})
_VALID_WEATHER_KINDS: frozenset[str] = frozenset({"clear", "overcast", "rain", "storm", "snow", "fog", "ash"})


def _parse_atmosphere_dict(raw: dict[str, Any]) -> WorldAtmosphereState | None:
    if not raw:
        return None
    preset_raw = raw.get("preset_id") or raw.get("preset")
    preset_id = str(preset_raw).strip() if preset_raw else None
    tod_raw = raw.get("time_of_day_hours")
    tod = float(tod_raw) % 24.0 if tod_raw is not None else None
    weather_raw = str(raw["weather"]).strip().lower() if raw.get("weather") else None
    weather: WeatherKind | None = weather_raw if weather_raw in _VALID_WEATHER_KINDS else None  # type: ignore[assignment]
    wind: WorldWindState | None = None
    wind_raw = raw.get("wind")
    if isinstance(wind_raw, dict):
        wind = WorldWindState(
            direction_deg=float(wind_raw.get("direction_deg", 35.0)) % 360.0,
            strength=max(0.0, min(3.0, float(wind_raw.get("strength", 0.58)))),
            swirl=max(0.0, min(2.0, float(wind_raw.get("swirl", 0.65)))),
        )
    if preset_id is None and tod is None and weather is None and wind is None:
        return None
    return WorldAtmosphereState(
        preset_id=preset_id,
        time_of_day_hours=tod,
        weather=weather,
        wind=wind,
    )


def _hydrate_atmosphere(meta: dict[str, Any], default_light: LightLevel) -> WorldAtmosphereState | None:
    raw_atmo = meta.get("atmosphere")
    if isinstance(raw_atmo, dict):
        parsed = _parse_atmosphere_dict(raw_atmo)
        if parsed is not None:
            return parsed
    has_wind = any(k in meta for k in ("wind_dir_deg", "wind_strength", "wind_swirl"))
    preset_raw = meta.get("atmosphere_preset") or meta.get("lighting_preset")
    if not has_wind and not preset_raw:
        return None
    wind = WorldWindState(
        direction_deg=float(meta.get("wind_dir_deg", 35.0)) % 360.0,
        strength=max(0.0, min(3.0, float(meta.get("wind_strength", 0.58)))),
        swirl=max(0.0, min(2.0, float(meta.get("wind_swirl", 0.65)))),
    ) if has_wind else None
    preset_id = str(preset_raw).strip() if preset_raw else (
        "bright_day" if default_light in (LightLevel.BRIGHT_LIGHT, LightLevel.VERY_BRIGHT)
        else "dim_twilight" if default_light is LightLevel.DIM_LIGHT
        else "dark_night"
    )
    return WorldAtmosphereState(preset_id=preset_id, wind=wind)


def _infer_environment_kind(
    raw: dict[str, Any],
    kind: str,
    base_z: int,
    tags: tuple[str, ...],
) -> EnvironmentKind:
    explicit = str(raw.get("environment_kind") or "").strip().lower()
    if explicit in _VALID_ENV_KINDS:
        return explicit  # type: ignore[return-value]
    if explicit in ("coastal", "alpine", "forest"):
        return "outdoor"
    if explicit == "cavern":
        return "underground"
    rid_low = str(raw.get("id") or raw.get("region_id") or "").lower()
    tag_text = " ".join(tags).lower()
    if kind == "dungeon" or base_z < 0 or any(
        tok in rid_low or tok in tag_text
        for tok in ("underground", "crypt", "vault", "mine", "cellar", "ossuary", "cavern", "sewer")
    ):
        return "underground"
    if any(tok in tag_text for tok in ("covered_open", "arcade", "colonnade", "pavilion", "porch")):
        return "covered_open"
    if bool(raw.get("is_interior", False)) or kind in ("building", "room", "storey", "secret"):
        return "indoor"
    return "outdoor"


def _hydrate_regions(
    raw_regions: Any,
    *,
    roof_cells_by_building: dict[str, list[WorldPosition]],
    roof_cells_by_xy: dict[tuple[int, int], list[WorldPosition]],
    warnings: list[str],
) -> tuple[DisplayRegion, ...]:
    hydrated: list[DisplayRegion] = []
    seen_ids: set[str] = set()
    for idx, reg in enumerate(raw_regions):
        if not isinstance(reg, dict):
            continue
        rid = str(reg.get("region_id") or reg.get("id") or f"region_{idx}").strip()
        if not rid or rid in seen_ids:
            continue
        seen_ids.add(rid)
        raw_kind = str(reg.get("kind") or "area").strip().lower()
        kind: DisplayRegionKind = raw_kind if raw_kind in _VALID_REGION_KINDS else "area"  # type: ignore[assignment]
        default_z = int(reg.get("z", reg.get("base_height_steps", 0)))
        cells_set: set[WorldPosition] = set()
        for c in reg.get("cells") or ():
            if isinstance(c, (list, tuple)):
                if len(c) >= 3:
                    cells_set.add((int(c[0]), int(c[1]), int(c[2])))
                elif len(c) == 2:
                    cells_set.add((int(c[0]), int(c[1]), default_z))
        roof_set: set[WorldPosition] = set()
        for rc in reg.get("roof_cells") or ():
            if isinstance(rc, (list, tuple)) and len(rc) >= 3:
                roof_set.add((int(rc[0]), int(rc[1]), int(rc[2])))
        if not roof_set and rid in roof_cells_by_building:
            roof_set.update(roof_cells_by_building[rid])
        if not roof_set and kind in ("building", "room") and cells_set:
            min_z = min(c[2] for c in cells_set)
            for cx, cy in {(c[0], c[1]) for c in cells_set}:
                for rpos in roof_cells_by_xy.get((cx, cy), ()):
                    if rpos[2] > min_z:
                        roof_set.add(rpos)
        if not cells_set and not roof_set:
            warnings.append(f"Region '{rid}' skipped: neither cells nor roof_cells present.")
            continue
        all_z = [c[2] for c in cells_set] or [c[2] for c in roof_set]
        base_h = int(reg["base_height_steps"]) if reg.get("base_height_steps") is not None else min(all_z)
        tags_unique = tuple(sorted({str(t).strip() for t in (reg.get("tags") or ()) if str(t).strip()}))
        top_raw = reg.get("top_height_steps") if reg.get("top_height_steps") is not None else reg.get("top_level")
        if top_raw is not None:
            top_h = max(base_h + 1, int(top_raw))
        else:
            storeys = 1
            for tag in tags_unique:
                if tag.startswith("storeys:"):
                    try:
                        storeys = max(1, int(tag.split(":", 1)[1]))
                    except ValueError:
                        pass
            roof_max = max((c[2] for c in roof_set), default=base_h + storeys * 2)
            top_h = max(base_h + 2, max(all_z) + 2, roof_max)
        env_kind = _infer_environment_kind(reg, kind, base_h, tags_unique)
        raw_source = str(reg.get("source_mode") or "auto").strip().lower()
        source_mode: AreaSourceMode = "manual" if raw_source == "manual" else "auto"
        raw_atmo = reg.get("atmosphere_override")
        if isinstance(raw_atmo, dict):
            atmo_override = _parse_atmosphere_dict(raw_atmo)
        elif isinstance(raw_atmo, str) and raw_atmo.strip():
            atmo_override = WorldAtmosphereState(preset_id=raw_atmo.strip())
        else:
            atmo_override = None
        parent_id = str(reg["parent_id"]).strip() if reg.get("parent_id") else None
        if kind == "storey" and parent_id is None:
            kind = "area"
        openings_set: set[WorldPosition] = set()
        for op in reg.get("openings") or ():
            if isinstance(op, (list, tuple)) and len(op) >= 3:
                openings_set.add((int(op[0]), int(op[1]), int(op[2])))
        try:
            hydrated.append(DisplayRegion(
                region_id=rid,
                kind=kind,
                parent_id=parent_id,
                cells=tuple(sorted(cells_set)),
                base_height_steps=base_h,
                top_height_steps=top_h,
                roof_cells=tuple(sorted(roof_set)),
                openings=tuple(sorted(openings_set)),
                name=str(reg["name"]).strip() if reg.get("name") else None,
                environment_kind=env_kind,
                acoustic_preset=str(reg["acoustic_preset"]).strip() if reg.get("acoustic_preset") else None,
                ambience_cue=str(reg["ambience_cue"]).strip() if reg.get("ambience_cue") else None,
                atmosphere_override=atmo_override,
                description_id=str(reg.get("description_id") or rid).strip(),
                source_mode=source_mode,
                tags=tags_unique,
            ))
        except Exception as exc:
            warnings.append(f"Region '{rid}' skipped during hydration: {exc}")
    if not hydrated:
        return ()
    return checked_regions(hydrated)
