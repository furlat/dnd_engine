"""Door91's two ordinary leaves, placed and linked during construction."""

from uuid import UUID, uuid4

from dnd.content.items.environment_item_builders import build_authored_door
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorSwing
from dnd.items.environment import DirectionalDoor
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.world import CardinalDirection


def place_door91(
    position: tuple[int, int], direction: CardinalDirection, *,
    source_entity_uuid: UUID | None = None, is_open: bool = False,
    swing: DoorSwing = DoorSwing.OUTWARD,
) -> tuple[DirectionalDoor, DirectionalDoor]:
    """Place two adjacent one-cell doors; all placement admission precedes mutation.

    The second anchor is one cell counterclockwise along the opening. Both
    leaves retain ordinary wood defenses, separate health and clear remnants.
    Left/right selectors reserve the chosen appearances; artwork pose
    qualification remains separate from these native boundary facts.
    """
    dx, dy = {CardinalDirection.EAST: (1, 0), CardinalDirection.NORTH: (0, 1),
        CardinalDirection.WEST: (-1, 0), CardinalDirection.SOUTH: (0, -1)}[direction]
    anchors = (position, (position[0] - dy, position[1] + dx))
    grid = get_map()
    if any(grid.get_tile(x, y) is None or grid.get_tile(x + dx, y + dy) is None
            for x, y in anchors):
        raise ValueError('Door91 requires existing support on both sides of each leaf')
    owner = source_entity_uuid or uuid4()
    leaves = tuple(build_authored_door('environment.door.indoor_door_elegant',
        source_entity_uuid=owner, is_open=is_open, swing=swing,
        variant=ItemVisualVariantParameters(visual_variant_id=variant))
        for variant in ('triskelion_91_left', 'triskelion_91_right'))
    first, second = leaves
    first.paired_door_uuid = second.uuid
    second.paired_door_uuid = first.uuid
    prepared = []
    try:
        for leaf, anchor in zip(leaves, anchors, strict=True):
            token = grid.prepare_object_placement(leaf.uuid, anchor, boundary_direction=direction)
            if token is None:
                raise ValueError('Door91 leaf placement was rejected')
            prepared.append(token)
        if not all(grid.validate_prepared_object_placement(token) for token in prepared):
            raise ValueError('Door91 placement changed during admission')
    except Exception:
        for token in prepared:
            grid.cancel_object_placement(token, 'Door91 pair admission failed')
        retired = tuple(leaf.retire() for leaf in leaves)
        if not all(retired):
            raise RuntimeError('Rejected Door91 leaves could not be retired')
        raise
    # The existing finite-section commit installs every admitted boundary before
    # any completion is published. No rollback or temporary placed leaf is used.
    admitted = tuple(prepared)
    placements = grid.commit_object_sections(admitted, publish=False)
    for leaf, placement in zip(leaves, placements, strict=True):
        leaf.synchronize_floor_placement(placement)
    grid.publish_object_sections(admitted)
    return first, second
