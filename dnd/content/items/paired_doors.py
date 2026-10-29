"""Door91 linked leaves and Door92's single wide boundary owner."""

from dnd.types.position import WorldPosition
from uuid import UUID, uuid4

from dnd.content.items.environment_item_builders import build_authored_door
from dnd.content.items.passive_architecture_builders import build_passive_architecture
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorSwing
from dnd.items.environment import DirectionalDoor
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.world import CardinalDirection, MovementMode


def place_door92(position: WorldPosition, direction: CardinalDirection, *,
                 source_entity_uuid: UUID | None = None, is_open: bool = False,
                 swing: DoorSwing = DoorSwing.OUTWARD) -> DirectionalDoor:
    """One twenty-foot door: four edges, one state, one damage target.

    Both drawn leaves follow the ordinary double-hinged mechanism. No independent
    leaf controls or health are inferred from artwork decomposition.
    """
    grid = get_map()
    dx, dy = {CardinalDirection.EAST: (1, 0), CardinalDirection.NORTH: (0, 1),
        CardinalDirection.WEST: (-1, 0), CardinalDirection.SOUTH: (0, -1)}[direction]
    cells = tuple((position[0] - dy * step + dx * side,
                   position[1] + dx * step + dy * side, position[2]) for step in range(4) for side in (0, 1))
    tiles = tuple(grid.get_tile(*cell) for cell in cells)
    if any(tile is None for tile in tiles) or len({tile.height for tile in tiles}) != 1:
        raise ValueError("Door92 requires coplanar supports on both sides of all four edges")
    receiver_height = tiles[0].height
    door = build_authored_door("environment.door.triskelion_92",
        source_entity_uuid=source_entity_uuid, is_open=is_open, swing=swing)
    token = None
    try:
        token = grid.prepare_object_placement(door.uuid, position,
            boundary_direction=direction, orientation=direction)
        if token is None:
            raise ValueError("Door92 placement was refused")
        if any(grid.get_tile(*cell) is not tile or tile.height != receiver_height
                for cell, tile in zip(cells, tiles, strict=True)):
            raise ValueError("Door92 receivers changed during admission")
        placement, = grid.commit_object_sections((token,), publish=False)
    except Exception:
        if grid.get_object_placement(door.uuid) is None:
            if token is not None:
                grid.cancel_object_placement(token, "Door92 placement was refused")
            if not door.retire():
                raise RuntimeError("Rejected Door92 could not be retired")
        raise
    door.synchronize_floor_placement(placement)
    grid.publish_object_sections((token,))
    return door


def place_door91(
    position: WorldPosition, direction: CardinalDirection, *,
    source_entity_uuid: UUID | None = None, is_open: bool = False,
    swing: DoorSwing = DoorSwing.OUTWARD,
) -> tuple[DirectionalDoor, DirectionalDoor]:
    """Place two ordinary leaves and their independent fixed complementary masonry.

    The second anchor is one cell counterclockwise along the opening. Both
    leaves retain ordinary wood defenses, separate health and clear remnants.
    Left/right selectors reserve the chosen appearances; artwork pose
    qualification remains separate from these native boundary facts. One four-cell
    frame owner supplies the two solid outer piers and clear central opening; it
    is not owned by either leaf and survives their opening/destruction/retirement.
    """
    dx, dy = {CardinalDirection.EAST: (1, 0), CardinalDirection.NORTH: (0, 1),
        CardinalDirection.WEST: (-1, 0), CardinalDirection.SOUTH: (0, -1)}[direction]
    anchors = (position, (position[0] - dy, position[1] + dx, position[2]))
    grid = get_map()
    if any(grid.get_tile(x, y, z) is None or grid.get_tile(x + dx, y + dy, z) is None
            for x, y, z in anchors):
        raise ValueError('Door91 requires existing support on both sides of each leaf')
    frame_cells = tuple((position[0] - dy * offset, position[1] + dx * offset, position[2]) for offset in (-1, 0, 1, 2))
    height = grid.get_tile(*position).height
    receiving = set(frame_cells) | {(x + dx, y + dy, z) for x, y, z in anchors}
    if any((tile := grid.get_tile(*cell)) is None or tile.height != height
            or tile.get_movement_cost(MovementMode.WALKING) <= 0 for cell in receiving):
        raise ValueError('Door91 fixed masonry requires coplanar walking receivers')
    pier_cells = (frame_cells[0], frame_cells[-1])
    if any(grid.get_entities_at(cell) or any(grid.get_tile(*cell).get_center_object_bands()) for cell in pier_cells):
        raise ValueError('Door91 outer masonry receivers must be clear')
    owner = source_entity_uuid or uuid4()
    frame = build_passive_architecture('triskelion.door91.frame', source_entity_uuid=owner)
    leaves = tuple(build_authored_door('environment.door.indoor_door_elegant',
        source_entity_uuid=owner, is_open=is_open, swing=swing,
        variant=ItemVisualVariantParameters(visual_variant_id=variant))
        for variant in ('triskelion_91_left', 'triskelion_91_right'))
    first, second = leaves
    first.paired_door_uuid = second.uuid
    second.paired_door_uuid = first.uuid
    prepared = []
    try:
        frame_token = grid.prepare_object_placement(frame.uuid, position, orientation=direction)
        if frame_token is None:
            raise ValueError('Door91 masonry placement was rejected')
        prepared.append(frame_token)
        for leaf, anchor in zip(leaves, anchors, strict=True):
            token = grid.prepare_object_placement(leaf.uuid, anchor, boundary_direction=direction)
            if token is None:
                raise ValueError('Door91 leaf placement was rejected')
            prepared.append(token)
        if any((tile := grid.get_tile(*cell)) is None or tile.height != height
                or tile.get_movement_cost(MovementMode.WALKING) <= 0 for cell in receiving):
            raise ValueError('Door91 receiving floors changed during admission')
        placements = grid.commit_object_sections(tuple(prepared), publish=False,
            clear_receivers=pier_cells)
    except Exception:
        if grid.get_object_placement(frame.uuid) is not None:
            raise
        for token in prepared:
            grid.cancel_object_placement(token, 'Door91 pair admission failed')
        retired = tuple(item.retire() for item in (frame, *leaves))
        if not all(retired):
            raise RuntimeError('Rejected Door91 leaves could not be retired')
        raise
    # The existing finite-section commit installs every admitted boundary before
    # any completion is published. No rollback or temporary placed leaf is used.
    admitted = tuple(prepared)
    for item, placement in zip((frame, *leaves), placements, strict=True):
        item.synchronize_floor_placement(placement)
    grid.publish_object_sections(admitted)
    return first, second
