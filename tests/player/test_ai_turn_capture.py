"""The policy sees start-of-turn damage through the same completed seat capture."""

from pathlib import Path
import random

import pytest

from devtools.player_server_acceptance.fixtures import configuration
from dnd.ai.policies.basic import BASIC_POLICY_DESCRIPTOR
from dnd.ai.registry import PolicyRegistry
from dnd.ai.runtime.controller import NativeAIController
from dnd.core.content.encounters import FixedRosterOpeningPolicy
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import Event, EventPhase, EventQueue, EventType
from dnd.player.application import capture_application_operation, initialize_audiences, run_controller_turn
from dnd.player.content_composition import ui_content_manifest
from dnd.player.session import advance_controller, close_session, create_authored_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.spatial.environmental_conditions import FireSurface
from tests.player.test_emitted_update_replica import operation_since


@pytest.mark.parametrize('whole_turn', (False, True))
def test_start_damage_is_captured_before_policy_decides(whole_turn):
    reset_engine_runtime()
    random_state = random.getstate()
    random.seed(0)
    observed = []

    class ObserveTurn:
        descriptor = BASIC_POLICY_DESCRIPTOR

        def decide(self, value, memory):
            actor = value.state.current_actor_uuid
            observed.append((actor, value.state.actors[actor].normal_hp,
                             value.state.current_turn_execution_id))
            return None

    registry = PolicyRegistry()
    registry.register(descriptor=BASIC_POLICY_DESCRIPTOR, policy_factory=ObserveTurn,
                      memory_factory=list, reduce_state=lambda memory, value: None,
                      reduce_feedback=lambda memory, feedback: None)
    config = configuration('human_vs_ai', Path('.'))
    recipe = config.recipe.model_copy(update={
        'opening_policy': FixedRosterOpeningPolicy(roster_slot_id='blue')})
    session = create_authored_session(recipe, seat_assignments=config.assignments,
        ai_controller_factory=lambda **fields: NativeAIController.create(**fields, registry=registry))
    try:
        catalog = ui_content_manifest()
        runtimes, _ = initialize_audiences(session, catalog)
        actor = session.encounter.get_current_entity()
        hp = actor.get_normal_hp()
        start = EventQueue.event_cursor()
        fire = FireSurface(source_entity_uuid=actor.uuid, position=actor.position,
                           affected_positions={actor.position})
        fire.activate(parent_event=Event(name='Turn capture fire', event_type=EventType.BASE_ACTION,
                                        phase=EventPhase.EFFECT, source_entity_uuid=actor.uuid))
        capture_application_operation(runtimes, operation_since(session, start), catalog)
        with fixed_dice_faces(1, 1):
            if whole_turn:
                run_controller_turn(session, runtimes, catalog)
            else:
                operation = advance_controller(session)
                assert not observed
                capture_application_operation(runtimes, operation, catalog)
                state = session.encounter.get_current_controller().seat_state()
                assert state.actors[actor.uuid].normal_hp == hp - 2
                assert state.current_turn_execution_id == session.encounter.current_turn_execution_id
                operation = advance_controller(session)
                capture_application_operation(runtimes, operation, catalog)
        assert len(observed) == 1
        assert observed[0][:2] == (actor.uuid, hp - 2)
        assert observed[0][2] is not None
    finally:
        close_session(session)
        reset_engine_runtime()
        random.setstate(random_state)
