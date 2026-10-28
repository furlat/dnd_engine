"""An occupied height edit is rejected before changing support or actor state.

Boundary: public GridMap edit and event admission. Inputs include an actor
arriving during admission; outputs are unchanged support and exact membership.
"""

import pytest

from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, Trigger
from dnd.core.gridmap import get_map
from dnd.core.world_edges import ElevationSurfaceKind
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from tests.manual.spell_regression_support import create_spell_regression_actor, reset_spell_regression_arena


@pytest.fixture
def world():
    reset_spell_regression_arena(4, 3)
    actor = create_spell_regression_actor('Resident', (1, 1), 'heroes')
    yield get_map(), actor
    reset_engine_runtime()


def edit(grid, position, height):
    return grid.set_tile_elevation(position, height=height,
                                   surface_kind=ElevationSurfaceKind.ORDINARY, slope_axis=None)


def test_occupied_edit_rejects_without_events_or_relocation(world):
    grid, actor = world
    cursor = EventQueue.event_cursor()
    with pytest.raises(ValueError, match='creature occupies'):
        edit(grid, actor.position, 2)
    assert grid.get_tile(*actor.position).height == 0
    assert actor.position == grid.get_entity_position(actor.uuid) == (1, 1)
    assert EventQueue.event_cursor() == cursor
    assert edit(grid, actor.position, 0) is False


def test_resident_arriving_during_edit_admission_keeps_its_support(world):
    grid, actor = world

    def arrive(event, owner):
        Entity.update_entity_position(actor, (2, 1))
        return event

    handler = EventHandler(source_entity_uuid=actor.uuid, event_processor=arrive,
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_TILE_CHANGED,
                                    event_phase=EventPhase.DECLARATION)])
    EventQueue.add_event_handler(handler)
    assert edit(grid, (2, 1), 2) is False
    assert grid.get_tile(2, 1).height == 0
    assert actor.position == grid.get_entity_position(actor.uuid) == (2, 1)
