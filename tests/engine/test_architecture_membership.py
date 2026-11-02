"""Static-map membership: each builder says whether its object is architecture; connectors carry their assembly.

Observed at the cold world projection (`project_world_object`, `project_world_connector`), the records the static
map is folded from.
"""

from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

import pytest

from dnd.blocks.base_item import BaseItem
from dnd.content.items.cabinet_builders import place_wardrobe_passage
from dnd.content.items.environment_item_builders import (
    build_authored_door, build_cliff_face, build_solid_wall, build_wood_fence,
)
from dnd.content.items.interactive_props import place_ladder
from dnd.content.items.static_architecture import place_shaped_wall, place_spiral_stairs, place_timber_stairs
from dnd.content.items.trap_hardware_builders import materialize_trap_hardware
from dnd.content.items.window_builders import place_window
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.types.world import CardinalDirection
from dnd.world_authoring import project_world_connector, project_world_object, set_world_tile
from tests.engine.test_static_architecture import arena

__all__ = ["arena"]

HERE = (4, 4, 0)


def _on_boundary(item: BaseItem) -> BaseItem:
    item.place_on_grid(HERE, boundary_direction=CardinalDirection.EAST)
    return item


def _at_center(item: BaseItem) -> BaseItem:
    item.place_on_grid(HERE)
    return item


def _broken_wall() -> BaseItem:
    wall = _on_boundary(build_solid_wall("environment.wall.fantasy_a1", uuid4()))
    wall.destroy()
    return wall


def _window_insert() -> BaseItem:
    insert = place_window("environment.window.fantasy_g9", HERE, CardinalDirection.EAST).insert
    assert insert is not None
    return insert


def _timber_flight() -> BaseItem:
    for x in (4, 5):
        get_map().set_tile(x, 2, 2)
    return place_timber_stairs((4, 3, 0), authored_id="connector.test.flight")


def _fixed_ladder() -> BaseItem:
    set_world_tile((5, 4, 2), author_uuid=uuid4())
    return place_ladder(HERE, (5, 4, 2), authored_id="connector.test.ladder")


@dataclass(frozen=True)
class MembershipCase:
    name: str
    build: Callable[[], BaseItem]
    architecture: bool
    integrity: ItemIntegrity = ItemIntegrity.INTACT


CASES = (
    MembershipCase("wall", lambda: _on_boundary(build_solid_wall("environment.wall.fantasy_a1", uuid4())), True),
    MembershipCase("door", lambda: _on_boundary(build_authored_door("environment.door.indoor_door_elegant")), True),
    MembershipCase("cliff face", lambda: _on_boundary(build_cliff_face()), True),
    MembershipCase("fence", lambda: _on_boundary(build_wood_fence()), True),
    MembershipCase("window wall",
        lambda: place_window("environment.window.fantasy_g9", HERE, CardinalDirection.EAST).wall, True),
    MembershipCase("window insert", _window_insert, True),
    MembershipCase("shaped straight wall",
        lambda: place_shaped_wall("environment.wall.dressed_stone_intact_control", HERE), True),
    MembershipCase("shaped diagonal wall",
        lambda: place_shaped_wall("environment.wall.dressed_stone_diagonal_rising", HERE), True),
    MembershipCase("stair flight body", _timber_flight, True),
    MembershipCase("fixed ladder", _fixed_ladder, True),
    MembershipCase("broken wall", _broken_wall, True, ItemIntegrity.DESTROYED),
    MembershipCase("furniture prop", lambda: _at_center(build_world_prop("environment.furniture.wooden_chair")), False),
    MembershipCase("wardrobe", lambda: place_wardrobe_passage(HERE).body, False),
    MembershipCase("wardrobe back frame", lambda: place_wardrobe_passage(HERE).back, False),
    MembershipCase("trap hardware", lambda: materialize_trap_hardware(HERE)[0], False),
)


def check(case: MembershipCase) -> None:
    item = case.build()
    placement = get_map().get_object_placement(item.uuid)
    assert placement is not None, case.name
    state = project_world_object(item, placement).item
    assert (state.architecture, state.integrity) == (case.architecture, case.integrity), case.name


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_builders_state_architecture_membership(arena, case):
    check(case)


def test_spiral_stairs_are_ownerless_structure(arena):
    get_map().set_tile(5, 3, 2)
    connector = place_spiral_stairs(HERE, authored_id="connector.test.spiral", direction="up")
    state = project_world_connector(connector)
    assert (state.structural, state.owner_uuid, state.frame_uuid) == (True, None, None)


def test_flight_lanes_carry_their_owner_and_run(arena):
    body = _timber_flight()
    lanes = tuple(project_world_connector(connector) for connector in get_map().get_all_connectors())
    assert len(lanes) == 2
    assert {(lane.owner_uuid, lane.flight_run_cells, lane.structural) for lane in lanes} == {(body.uuid, 3, False)}
