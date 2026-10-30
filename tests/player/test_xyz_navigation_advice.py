"""Shared route advice lets the ordinary policy move away before taking stairs."""

from uuid import uuid4

import pytest

from dnd.actions import Move
from dnd.actions_functional import get_available_actions, execute_available_action
from dnd.core.gridmap import get_map
from dnd.core.navigation import route, route_connector_commands
from dnd.core.traversal_connectors import TraversalConnectorDefinition, TraversalConnectorKind, ConnectorProvocationPolicy
from dnd.entity import Entity
from dnd.items.environment import DirectionalDoor
from dnd.player.audience import PlayerAudience
from dnd.player.choice_projection import project_choices
from dnd.player.navigation import add_known_approach_routes
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection
from tests.ai.test_seat_policy import actor as public_actor, state, binding, decide
from tests.engine.test_combat_actions import strong_entity


@pytest.fixture(autouse=True)
def world():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


@pytest.mark.parametrize('connected', [True, False])
def test_stacked_advice_requires_a_known_route_and_policy_uses_its_away_step(connected):
    grid = get_map()
    grid.create_rectangle(0, 0, 7, 1, z=0)
    grid.create_rectangle(0, 1, 7, 1, z=2)
    if connected:
        grid.register_connector(TraversalConnectorDefinition(authored_id='connector.test.advice',
            kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
            endpoint_positions=((5,0,0),(5,1,2)), movement_cost_feet=10,
            bidirectional=True, enabled=True,
            provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    walker = strong_entity('Walker', (3,0,0), 'heroes', setup_actions=False)
    enemy = strong_entity('Upstairs enemy', (2,1,2), 'enemies', setup_actions=False)
    walker.register_action(Move(source_entity_uuid=walker.uuid, template=True))
    walker.action_economy.consume('movement', 25)
    Entity.update_all_entities_senses(max_distance=20)
    assert enemy.uuid in walker.senses.entities
    rich = get_available_actions(walker)
    menu = add_known_approach_routes(walker, project_choices(rich, walker.position))
    disclosed = state()
    disclosed.actors = {walker.uuid:public_actor(walker.uuid,'heroes',walker.position),
                        enemy.uuid:public_actor(enemy.uuid,'enemies',enemy.position)}
    disclosed.current_actor_uuid = walker.uuid
    disclosed.observer_uuid = walker.uuid
    disclosed.audience = PlayerAudience((walker.uuid,), (walker.uuid,))
    selected = decide(binding(), disclosed, menu)
    if not connected:
        assert menu.approach_routes == ()
        assert selected == decide(binding(), disclosed, menu.model_copy(update={"approach_routes": None}))
        return
    approach, = menu.approach_routes
    assert approach.actor_uuid == enemy.uuid
    assert [menu.positions[step.position] for step in approach.steps] == [
        (3,0,0),(4,0,0),(5,0,0),(5,1,2),(4,1,2),(3,1,2)]
    assert approach.steps[-1].cost_feet == 30
    chosen = rich.all_actions[selected.action_index]
    destination = chosen.valid_targets[selected.target_indices[0]]
    assert destination.position == (4,0,0)
    result = execute_available_action(walker, chosen, destination)
    assert result is not None and not result.canceled
    assert walker.position == destination.position


def test_flat_choices_do_not_run_or_publish_long_route_advice():
    grid = get_map()
    grid.create_rectangle(0,0,3,1,z=0)
    walker = strong_entity('Walker',(0,0,0),'heroes',setup_actions=False)
    choices = project_choices(get_available_actions(walker), walker.position)
    assert add_known_approach_routes(walker, choices) is choices


def test_stair_requires_joint_observation_then_remains_known_until_changed():
    grid = get_map()
    grid.create_rectangle(0,0,6,1,z=0)
    grid.set_tile(5,0,2)
    # 20 ft: the line from the upper tile to the stair foot crosses this edge at 11 ft (C1).
    door = DirectionalDoor(source_entity_uuid=uuid4(), item_id='test.stair.door', is_open=False, vertical_extent_steps=4)
    door.place_on_grid((4,0,0), boundary_direction=CardinalDirection.EAST)
    walker = strong_entity('Walker',(0,0,0),'heroes',setup_actions=False)
    Entity.update_all_entities_senses(max_distance=20)
    # Relocation is the input to a perception test; movement is queried below.
    Entity.update_entity_position(walker,(5,0,2))
    Entity.update_all_entities_senses(max_distance=20)
    connector = grid.register_connector(TraversalConnectorDefinition(authored_id='connector.test.knowledge',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((4,0,0),(5,0,2)), movement_cost_feet=1,
        bidirectional=True, enabled=True, provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    def query():
        return grid.compute_paths(walker.position, requesting_entity_uuid=walker.uuid, subjective=True)
    assert route_connector_commands(query(),(4,0,0)) == {}
    door.open()
    Entity.update_all_entities_senses(max_distance=20)
    assert route_connector_commands(query(),(4,0,0))
    door.close()
    Entity.update_all_entities_senses(max_distance=20)
    assert route_connector_commands(query(),(4,0,0))  # remembered after observation
    grid.set_connector_enabled(connector.uuid,False)
    grid.set_connector_enabled(connector.uuid,True)
    assert route_connector_commands(query(),(4,0,0)) == {}  # unseen revision is not disclosed
    door.open()
    Entity.update_all_entities_senses(max_distance=20)
    assert route_connector_commands(query(),(4,0,0))
