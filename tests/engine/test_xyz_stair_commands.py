"""A known multi-floor walking route executes the chosen native stair transfer.

Knowledge is acquired by actual traversal first. No direct actor relocation or
fabricated sensory state is used to make the subsequent Move available.
"""

from uuid import uuid4

import pytest

from dnd.actions import Move, TraverseConnector
from dnd.actions_functional import get_available_actions, execute_available_action
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, StepMovementEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.navigation import route_cost, route_connector_commands
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy, TraversalConnectorDefinition, TraversalConnectorKind,
)
from dnd.runtime_reset import reset_engine_runtime
from tests.engine.test_combat_actions import strong_entity


@pytest.fixture
def scene():
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 3, z=0)
    grid.create_rectangle(0, 0, 3, 3, z=2)
    # An actual stair opening makes its lower landing observable from above.
    grid.remove_tile(1, 1, 2)
    connector = grid.register_connector(TraversalConnectorDefinition(authored_id='connector.xyz.walk',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((1, 1, 0), (2, 1, 2)), movement_cost_feet=7,
        bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    actor = strong_entity('Walker', (2, 1, 2), 'heroes', setup_actions=False)
    transfer = TraverseConnector(source_entity_uuid=actor.uuid, template=True).discovery_forms(
        actor.action_scan(subjective=True))[0]
    assert not transfer.apply().canceled
    assert actor.position == (1, 1, 0)
    assert not Move(source_entity_uuid=actor.uuid, end_position=(0, 1, 0)).apply().canceled
    actor.action_economy.reset_all_costs()
    actor.materialize_navigation(max_distance=20)
    yield grid, actor, connector
    reset_engine_runtime()


@pytest.mark.parametrize('grant', [None, 17])
def test_move_walks_stairs_and_debits_once(scene, grant):
    grid, actor, connector = scene
    target = (2, 2, 2)
    assert route_cost(actor.senses.paths, target) == 17
    commands = route_connector_commands(actor.senses.paths, target)
    assert commands[2].connector_uuid == connector.uuid
    before, cursor = actor.action_economy.movement_remaining(), EventQueue.event_cursor()
    result = Move(source_entity_uuid=actor.uuid, end_position=target, movement_allowance_feet=grant).apply()
    assert result is not None and not result.canceled
    assert actor.position == target
    assert actor.action_economy.movement_remaining() == before - (17 if grant is None else 0)
    steps = [event for _, event in EventQueue.iter_events_since(cursor)
             if isinstance(event, StepMovementEvent) and event.phase is EventPhase.COMPLETION and event.committed]
    assert [(event.from_position, event.to_position, event.movement_cost) for event in steps] == [
        ((0, 1, 0), (1, 1, 0), 5), ((1, 1, 0), (2, 1, 2), 7), ((2, 1, 2), target, 5)]
    assert all(grid.get_tile(*event.to_position) is not None for event in steps)


@pytest.mark.parametrize('change', ['veto', 'disable', 'occupy'])
def test_stair_takeoff_revalidates_and_stays_at_source(scene, change):
    grid, actor, connector = scene
    def on_step(event, _source):
        if event.source_entity_uuid == actor.uuid and event.from_position == (1, 1, 0):
            if change == 'veto':
                return event.cancel('Stop before the stair transfer')
            if change == 'disable':
                grid.set_connector_enabled(connector.uuid, False)
            else:
                strong_entity('Landing occupant', (2, 1, 2), 'heroes', setup_actions=False)
        return event
    handler = EventHandler(name='Stair takeoff change', source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.STEP_MOVEMENT, event_phase=EventPhase.EFFECT)],
        event_processor=on_step)
    EventQueue.add_event_handler(handler)
    before = actor.action_economy.movement_remaining()
    try:
        result = Move(source_entity_uuid=actor.uuid, end_position=(2, 2, 2)).apply()
    finally:
        EventQueue.remove_event_handler(handler)
    assert result is not None
    assert actor.position == (1, 1, 0)
    assert actor.action_economy.movement_remaining() == before - 5


def test_free_stair_remains_discoverable_after_movement_is_spent(scene):
    grid, actor, connector = scene
    assert not Move(source_entity_uuid=actor.uuid, end_position=(1, 1, 0)).apply().canceled
    grid.remove_connector(connector.uuid)
    grid.register_connector(TraversalConnectorDefinition(authored_id='connector.xyz.free',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((1, 1, 0), (2, 1, 2)), movement_cost_feet=0,
        bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.DOES_NOT_PROVOKE))
    actor.register_action(Move(source_entity_uuid=actor.uuid, template=True))
    actor.action_economy.consume('movement', actor.action_economy.movement_remaining())
    actor.materialize_navigation(path_max_distance=0)
    available = get_available_actions(actor)
    walk = next(row for row in available.position_actions if row.behavior_id == 'action.move')
    target = next(row for row in walk.valid_targets if row.position == (2, 1, 2))
    assert target.path_cost == 0
    result = execute_available_action(actor, walk, target)
    assert result is not None and not result.canceled
    assert actor.position == (2, 1, 2)
    assert actor.action_economy.movement_remaining() == 0


def test_route_cannot_walk_through_an_occupied_stair_landing(scene):
    grid, actor, _ = scene
    strong_entity('Known ally', (1, 1, 0), 'heroes', setup_actions=False)
    # The same ally is ordinary pass-through on a floor, but a transfer has to
    # commit on its landing. The return route must stop before that landing.
    assert route_cost(grid.compute_paths(actor.position, requesting_entity_uuid=actor.uuid), (2, 1, 0)) == 10
    paths = grid.compute_paths((2, 1, 2), requesting_entity_uuid=actor.uuid, subjective=True)
    assert route_cost(paths, (1, 1, 0)) is None
    assert route_cost(paths, (2, 1, 0)) is None
