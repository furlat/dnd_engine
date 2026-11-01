"""Wall rack and cresset recipes with an actual wall and receiving floor."""

from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.items.environment_item_builders import build_wall_candle
from dnd.content.items.world_prop_builders import build_display_prop, build_open_storage_prop, build_world_prop
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import PreparedObjectPlacement, get_map
from dnd.items.environment_interactables import StorageChest
from dnd.items.torches import WallTorch
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import (
    BoundaryStructureKind, CARDINAL_DELTAS, OPPOSITE_DIRECTION, WorldObjectPlacement, WorldPlacementKind,
)


MOUNTED_PROP_IDS = frozenset((
    'environment.furniture.wall_rack', 'environment.furniture.cresset',
    'environment.furniture.wall_pump', 'environment.furniture.hanging_shop_sign',
    'environment.furniture.hanging_utensils', 'environment.furniture.wall_shelves',
    'environment.furniture.hanging_banner', 'environment.furniture.captured_wall_banner',
))


def prepare_mounted_item(item: BaseItem, wall_uuid: UUID) -> PreparedObjectPlacement:
    """Admit the exact wall parent and one-cell body on its receiving floor.

    The published parent supplies the intact artwork's wall contact; the CENTER
    placement supplies the real floor for remnants and dropped contents. It is
    not a replacement source pivot. Wall destruction and retirement retain the
    existing attached-item cascade. The caller owns an item rejected here.
    """
    chains = item.item_id in ('environment.wall_chains.human', 'environment.wall_chains.golem')
    if not chains and item.item_id not in MOUNTED_PROP_IDS and item.item_id != 'environment.wall_candle':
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


def place_wall_prop(item_id: str, wall_uuid: UUID, *,
                    variant: ItemVisualVariantParameters | None = None) -> WorldItem | StorageChest:
    """Mount a static authored sign, banner or rack on its real wall and receiving floor."""
    if item_id not in MOUNTED_PROP_IDS:
        raise ValueError('No mounted world-prop recipe for this item')
    if not isinstance(BaseBlock.get(wall_uuid), BaseItem):
        raise ValueError('Mount requires an existing supporting item')
    item = (build_open_storage_prop(item_id, source_entity_uuid=uuid4(), supported_by_uuid=wall_uuid, variant=variant)
            if item_id == 'environment.furniture.wall_shelves'
            else build_world_prop(item_id, supported_by_uuid=wall_uuid, variant=variant))
    try:
        place_mounted_item(item, wall_uuid)
    except BaseException:
        if get_map().get_object_placement(item.uuid) is None and not item.retire():
            raise RuntimeError('Rejected wall prop could not be retired')
        raise
    return item


def place_wall_candle(wall_uuid: UUID, *, lit: bool = False) -> WallTorch:
    """Mount a candle; existing fixture actions own ignition and extinguishing."""
    if not isinstance(BaseBlock.get(wall_uuid), BaseItem):
        raise ValueError('Mount requires an existing supporting item')
    item = build_wall_candle(wall_uuid, supported_by_uuid=wall_uuid)
    try:
        place_mounted_item(item, wall_uuid)
    except BaseException:
        if get_map().get_object_placement(item.uuid) is None and not item.retire():
            raise RuntimeError('Rejected wall candle could not be retired')
        raise
    if lit:
        item.light()
    return item


def place_wall_rack(wall_uuid: UUID, *, look: str | None = None, capacity: int = 1,
                    source_entity_uuid: UUID | None = None) -> StorageChest:
    rack = build_display_prop('environment.furniture.wall_rack', look=look, capacity=capacity,
        source_entity_uuid=source_entity_uuid, supported_by_uuid=wall_uuid)
    try:
        place_mounted_item(rack, wall_uuid)
    except Exception:
        if get_map().get_object_placement(rack.uuid) is None and not rack.retire():
            raise RuntimeError('Rejected wall rack could not be retired')
        raise
    return rack


def place_empty_cresset(wall_uuid: UUID, *, source_entity_uuid: UUID | None = None) -> WorldItem:
    holder = build_world_prop('environment.furniture.cresset', source_entity_uuid=source_entity_uuid,
        supported_by_uuid=wall_uuid)
    try:
        place_mounted_item(holder, wall_uuid)
    except Exception:
        if get_map().get_object_placement(holder.uuid) is None and not holder.retire():
            raise RuntimeError('Rejected cresset could not be retired')
        raise
    return holder


def place_wall_pump(wall_uuid: UUID, *, dripping: bool = True) -> WorldItem:
    """The broken source pump remains dry as a resource, even when visibly dripping."""
    item = build_world_prop("environment.furniture.wall_pump", supported_by_uuid=wall_uuid,
        variant=ItemVisualVariantParameters(visual_variant_id="dripping" if dripping else "dry"))
    try:
        place_mounted_item(item, wall_uuid)
    except BaseException:
        if get_map().get_object_placement(item.uuid) is None:
            item.retire()
        raise
    return item
