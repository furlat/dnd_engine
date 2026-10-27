"""Wall rack and cresset recipes with an actual wall and receiving floor."""

from uuid import UUID

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.items.world_prop_builders import build_display_prop, build_world_prop
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import PreparedObjectPlacement, get_map
from dnd.items.environment_interactables import StorageChest
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import (
    BoundaryStructureKind, CARDINAL_DELTAS, WorldObjectPlacement, WorldPlacementKind,
)


def prepare_mounted_item(item: BaseItem, wall_uuid: UUID) -> PreparedObjectPlacement:
    """Admit the exact wall parent and one-cell body on its receiving floor.

    The published parent supplies the intact artwork's wall contact; the CENTER
    placement supplies the real floor for remnants and dropped contents. It is
    not a replacement source pivot. Wall destruction and retirement retain the
    existing attached-item cascade. The caller owns an item rejected here.
    """
    if item.item_id not in ('environment.furniture.wall_rack', 'environment.furniture.cresset'):
        raise ValueError('This mounting recipe admits wall racks and cressets')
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
    dx, dy = CARDINAL_DELTAS[direction]
    floor_position = placement.position[0] + dx, placement.position[1] + dy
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
    prepared = grid.prepare_object_placement(item.uuid, floor_position, base_height_steps=placement.base_height_steps,
        orientation=orientation)
    if prepared is None:
        raise ValueError('Mounted item placement was rejected')
    return prepared


def place_mounted_item(item: BaseItem, wall_uuid: UUID) -> WorldObjectPlacement:
    """Place the item after its wall and actual adjacent floor admit it."""
    return get_map().commit_object_placement(prepare_mounted_item(item, wall_uuid))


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
