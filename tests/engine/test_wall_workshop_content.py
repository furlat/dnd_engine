"""Authored low walls retain real walking barriers while exposing sight above."""

from uuid import uuid4

import pytest

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_secret_door
from dnd.core.creature_types import DamageType
from dnd.core.gridmap import get_map
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from tests.engine.test_triskelion_hazards_and_traps import arena

__all__ = ["arena"]


@pytest.mark.parametrize("item_id", ("environment.wall.dressed_stone_half", "environment.wall.redwood_half"))
@pytest.mark.parametrize("direction,end", ((CardinalDirection.EAST, (4, 3, 0)),
                                          (CardinalDirection.NORTH, (3, 4, 0))))
def test_half_wall_is_a_low_physical_barrier_and_clears_on_damage(arena, item_id, direction, end):
    grid = get_map()
    wall = build_authored_item(item_id, uuid4(), variant=ItemVisualVariantParameters(wall_base="none"))
    wall.place_on_grid((3, 3, 0), boundary_direction=direction)
    placement = grid.get_object_placement(wall.uuid)
    assert placement.top_height_steps == 1
    assert not grid.can_transition((3, 3, 0), end)    # a border wall in the ground band
    assert grid.raycast_clear((3, 3, 0), end, WorldEdgeChannel.OPTICAL)
    wall.receive_damage(wall.get_hp(), DamageType.BLUDGEONING, uuid4())
    assert grid.can_transition((3, 3, 0), end)


def test_secret_door_cannot_use_a_contradictory_half_wall_disguise(arena):
    with pytest.raises(ValueError, match="full-height"):
        build_secret_door(looks_like="environment.wall.dressed_stone_half")
