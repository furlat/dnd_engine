"""The retained Door95 leaf and its finite lower crawl opening."""

from dnd.types.position import WorldPosition
from uuid import uuid4

from dnd.content.items.environment_item_builders import build_authored_door
from dnd.core.creature_types import Size
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorSwing
from dnd.core.traversal_connectors import ApertureTraversal, ConnectorProvocationPolicy, TraversalConnectorDefinition, TraversalConnectorKind
from dnd.items.environment import DirectionalDoor
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import CARDINAL_DELTAS


def place_door95(position: WorldPosition, direction: CardinalDirection) -> DirectionalDoor:
    """Tiny-only crawl at double terrain cost; open leaf admits normal movement.

    Jagged source gap tops out at H.144–.443. The coarse Tiny rule and hand
    passage are authored adaptations; source straps and the whole leaf survive.
    """
    door = build_authored_door("environment.door.triskelion_95", swing=DoorSwing.INWARD)
    dx, dy = CARDINAL_DELTAS[direction]
    connector = TraversalConnectorDefinition(authored_id=f"connector.chewed.{uuid4().hex}",
        kind=TraversalConnectorKind.PASSAGE, presentation_key="triskelion.door95.lower_gap",
        endpoint_positions=(position, (position[0] + dx, position[1] + dy, position[2])),
        movement_cost_feet=0, aperture=ApertureTraversal(frame_uuid=door.uuid, maximum_size=Size.TINY),
        bidirectional=True, enabled=True, provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
    try:
        placement, = get_map().place_object_assembly((door.uuid,), position, direction, connector_definition=connector)
    except BaseException:
        if get_map().get_object_placement(door.uuid) is None:
            door.retire()
        raise
    door.synchronize_floor_placement(placement)
    return door
