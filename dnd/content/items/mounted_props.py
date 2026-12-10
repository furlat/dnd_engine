"""Wall rack and cresset recipes with an actual wall and receiving floor."""

from collections.abc import Callable
from typing import TypeVar
from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.items.environment_item_builders import build_wall_candle
from dnd.content.items.world_prop_builders import (WORLD_PROP_PROFILES, build_display_prop, build_open_storage_prop,
    build_world_prop)
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import PreparedObjectPlacement, get_map
from dnd.items.environment_interactables import StorageChest
from dnd.items.torches import WallTorch
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import (
    BoundaryStructureKind, CARDINAL_DELTAS, OPPOSITE_DIRECTION, WorldObjectPlacement, WorldPlacementKind,
)


# Props `place_wall_prop` builds and mounts (a rack only in a static look: its stocked looks are `place_wall_rack`'s).
FixtureT = TypeVar('FixtureT', bound=BaseItem)

MOUNTED_PROP_IDS = frozenset((
    'environment.furniture.wall_rack', 'environment.furniture.hanging_shop_sign',
    'environment.furniture.hanging_utensils', 'environment.furniture.wall_shelves',
    'environment.furniture.hanging_banner', 'environment.furniture.captured_wall_banner',
    'environment.furniture.dartboard', 'environment.furniture.framed_painting',
    'environment.furniture.mounted_antlers', 'environment.furniture.mounted_shield',
    'environment.furniture.tapestry',
    'environment.furniture.empty_peg', 'environment.furniture.key_hook',
    'environment.furniture.notice', 'environment.furniture.tally_board',
    'environment.furniture.tool_rack',
    'environment.furniture.wall_bracket_lantern', 'environment.furniture.shop_awning',
    'environment.furniture.tavern_sign', 'environment.furniture.pentice',
    'environment.furniture.window_box', 'environment.furniture.door_hood',
    'environment.furniture.hoist_beam', 'environment.furniture.wall_shrine',
    'environment.furniture.wall_fountain', 'environment.furniture.hitching_ring',
    'environment.furniture.boot_scraper', 'environment.furniture.wall_trough',
    'environment.furniture.snowdrift_wall', 'environment.furniture.snowdrift_fence',
    'environment.furniture.icicles',
    # Audit drop (6-7 Dec 2026) wall-mounted fixtures & dungeon fittings
    'environment.furniture.wall_sconce', 'environment.furniture.gilded_crest',
    'environment.furniture.gilded_mirror', 'environment.furniture.candle_ledge',
    'environment.furniture.wall_drape', 'environment.furniture.wainscot_panel',
    'environment.furniture.arched_curtain', 'environment.furniture.portal_arch_wall',
    'environment.trap.flame_jet.wall', 'environment.wall_lever',
))
# Every wall fixture a mount admits: those props and the fixtures with their own recipes.
WALL_FIXTURE_IDS = MOUNTED_PROP_IDS | {
    'environment.furniture.cresset', 'environment.furniture.wall_pump', 'environment.wall_candle'}


def prepare_mounted_item(item: BaseItem, wall_uuid: UUID) -> PreparedObjectPlacement:
    """Admit the exact wall parent and one-cell body on its receiving floor.

    The published parent supplies the intact artwork's wall contact; the CENTER
    placement supplies the real floor for remnants and dropped contents. It is
    not a replacement source pivot. Wall destruction and retirement retain the
    existing attached-item cascade. The caller owns an item rejected here.
    """
    chains = item.item_id in ('environment.wall_chains.human', 'environment.wall_chains.golem')
    if not chains and item.item_id not in WALL_FIXTURE_IDS:
        raise ValueError('This finite mounting recipe requires an authored wall fixture')
    if item.supported_by_uuid != wall_uuid:
        raise ValueError('Mounted item must be constructed with its exact supporting wall')
    grid = get_map()
    wall = BaseBlock.get(wall_uuid)
    placement = grid.get_object_placement(wall_uuid)
    if wall is None or not wall.is_active or placement is None or placement.kind is not WorldPlacementKind.BOUNDARY:
        raise ValueError('Mount requires an intact placed boundary wall')
    structure = wall.get_boundary_structure()
    if structure is None or structure.structure is not BoundaryStructureKind.WALL:
        raise ValueError('Mount receiver must be a wall')
    direction = placement.boundary_direction
    assert direction is not None
    if chains and (not isinstance(wall, BaseItem) or wall.item_id != 'environment.wall.fantasy_f8'
            or not any(row.face is direction
                and row.appearance.appearance_key == 'authored.wall_lining.painted_red_wood_panelling'
                for row in wall.face_appearances)):
        raise ValueError('Chains require the exact painted redwood F8 receiving face')
    dx, dy = CARDINAL_DELTAS[direction]
    floor_position = placement.position[0] + dx, placement.position[1] + dy, placement.base_height_steps
    floor = grid.get_tile(*floor_position)
    if floor is None or floor.height != placement.base_height_steps:
        raise ValueError('Mount requires its existing adjacent floor at the wall base')
    # Source cresset normal is +X; source rack normal is -Y. Native NORTH rotates
    # -Y into +X, and subsequent cardinal rotations follow the receiving wall.
    orientation = direction
    if item.item_id == 'environment.furniture.wall_rack':
        orientation = {CardinalDirection.EAST: CardinalDirection.NORTH,
            CardinalDirection.NORTH: CardinalDirection.WEST,
            CardinalDirection.WEST: CardinalDirection.SOUTH,
            CardinalDirection.SOUTH: CardinalDirection.EAST}[direction]
    if item.item_id == 'environment.furniture.wall_pump':
        orientation = {CardinalDirection.EAST: CardinalDirection.SOUTH,
            CardinalDirection.NORTH: CardinalDirection.EAST,
            CardinalDirection.WEST: CardinalDirection.NORTH,
            CardinalDirection.SOUTH: CardinalDirection.WEST}[direction]
    if chains:
        orientation = OPPOSITE_DIRECTION[direction]
    prepared = grid.prepare_object_placement(item.uuid, floor_position, base_height_steps=placement.base_height_steps,
        orientation=orientation)
    if prepared is None:
        raise ValueError('Mounted item placement was rejected')
    return prepared


def place_mounted_item(item: BaseItem, wall_uuid: UUID) -> WorldObjectPlacement:
    """Place the item after its wall and actual adjacent floor admit it."""
    return get_map().commit_object_placement(prepare_mounted_item(item, wall_uuid))


def _mount_new(build: Callable[[], FixtureT], wall_uuid: UUID) -> FixtureT:
    """Build a fixture for a placed wall and mount it; nothing is built for a wall that is not placed, and a
    rejected fixture is retired."""
    if get_map().get_object_placement(wall_uuid) is None:
        raise ValueError('Mount requires an existing placed wall')
    item = build()
    try:
        place_mounted_item(item, wall_uuid)
    except BaseException:
        if get_map().get_object_placement(item.uuid) is None and not item.retire():
            raise RuntimeError('Rejected wall fixture could not be retired')
        raise
    return item


def place_wall_prop(item_id: str, wall_uuid: UUID, *,
                    variant: ItemVisualVariantParameters | None = None) -> WorldItem | StorageChest:
    """Mount a static authored sign, banner, utensils, shelves or a static-look rack on its real wall and
    receiving floor. Open stock (shelves) is an open storage body; a rack's stocked looks are `place_wall_rack`'s."""
    if item_id not in MOUNTED_PROP_IDS:
        raise ValueError('No mounted world-prop recipe for this item')
    profile = WORLD_PROP_PROFILES[item_id]
    look = variant.visual_variant_id if variant is not None else None
    if profile.static_looks and look not in profile.static_looks:
        raise ValueError('This look holds stock; mount it with its display recipe')
    if profile.open_storage:
        return _mount_new(lambda: build_open_storage_prop(item_id, source_entity_uuid=uuid4(),
                                                          supported_by_uuid=wall_uuid, variant=variant), wall_uuid)
    return _mount_new(lambda: build_world_prop(item_id, supported_by_uuid=wall_uuid, variant=variant), wall_uuid)


def place_wall_candle(wall_uuid: UUID, *, lit: bool = False) -> WallTorch:
    """Mount a candle; existing fixture actions own ignition and extinguishing."""
    item = _mount_new(lambda: build_wall_candle(wall_uuid, supported_by_uuid=wall_uuid), wall_uuid)
    if lit:
        item.light()
    return item


def place_wall_rack(wall_uuid: UUID, *, look: str | None = None, capacity: int = 1,
                    source_entity_uuid: UUID | None = None) -> StorageChest:
    return _mount_new(lambda: build_display_prop('environment.furniture.wall_rack', look=look, capacity=capacity,
        source_entity_uuid=source_entity_uuid, supported_by_uuid=wall_uuid), wall_uuid)


def place_empty_cresset(wall_uuid: UUID, *, source_entity_uuid: UUID | None = None) -> WorldItem:
    return _mount_new(lambda: build_world_prop('environment.furniture.cresset', source_entity_uuid=source_entity_uuid,
        supported_by_uuid=wall_uuid), wall_uuid)


def place_wall_pump(wall_uuid: UUID, *, dripping: bool = True) -> WorldItem:
    """The broken source pump remains dry as a resource, even when visibly dripping."""
    return _mount_new(lambda: build_world_prop("environment.furniture.wall_pump", supported_by_uuid=wall_uuid,
        variant=ItemVisualVariantParameters(visual_variant_id="dripping" if dripping else "dry")), wall_uuid)
