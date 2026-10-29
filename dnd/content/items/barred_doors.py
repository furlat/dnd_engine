"""The authored bar stays on its existing door and uses ordinary lock actions."""

from dnd.types.position import WorldPosition
from typing import Literal
from uuid import UUID

from dnd.content.items.environment_item_builders import build_authored_door
from dnd.core.item_types import DoorSwing
from dnd.items.environment import DirectionalDoor
from dnd.items.locks import install_lock
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.world import CardinalDirection


def place_barred_door(position: WorldPosition, direction: CardinalDirection, *,
                      bar_side: Literal["owner", "across"] = "owner",
                      source_entity_uuid: UUID | None = None) -> DirectionalDoor:
    """Place Door93 with its two fixed brackets and a removable, side-specific bar."""
    door = build_authored_door("environment.door.indoor_door_shabby_plain",
        source_entity_uuid=source_entity_uuid, swing=DoorSwing.INWARD,
        variant=ItemVisualVariantParameters(visual_variant_id="unbarred"))
    try:
        door.place_on_grid(position, boundary_direction=direction)
        install_lock(door, lock_dc=None, bar_side=bar_side, state_looks=("unbarred", "barred"))
        return door
    except Exception:
        door.retire()
        raise
