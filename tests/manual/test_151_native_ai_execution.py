"""Custom and bundled AI policies execute through the ordinary player session."""

from contextlib import contextmanager
from dataclasses import dataclass
import random

import pytest

from dnd.action_dispatch import ActionDispatchError, dispatch_available_action
from dnd.actions_functional import get_available_actions, register_spell
from dnd.ai.feedback import NativeAIDecisionFeedback, NativeAIDecisionOutcome
from dnd.ai.instrumentation import AIExecutionPhase, AIInstrumentation, BoundedAIInstrumentationSink
from dnd.ai.policies.basic import BASIC_POLICY_ID
from dnd.ai.policy import PolicyDescriptor
from dnd.ai.registry import PolicyRegistry
from dnd.ai.runtime.assignment_lifecycle import AIAssignmentState
from dnd.ai.runtime.controller import NativeAIController
from dnd.ai.seat_policy import SeatDecisionInput
from dnd.content.characters.premades import FIGHTER_PREMADE_ID
from dnd.core.content.encounters import (EncounterDeploymentSpec, EncounterDeploymentZone,
    EncounterRecipe, EncounterRosterMember, EncounterRosterRecipe, EncounterRosterSlot,
    FixedRosterOpeningPolicy, PremadeCharacterRosterSource, RosterControllerDefaults, RosterControllerKind)
from dnd.entity import Entity
from dnd.player.application import capture_application_operation, initialize_audiences
from dnd.player.content_composition import ui_content_manifest
from dnd.player.commands import ActionSelection
from dnd.player.session import advance_controller, close_session, create_authored_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.evocation import MagicMissile
from tests.ai.test_seat_policy import action, binding, choices, decide, state
from tests.manual.test_09_action_discovery_and_costs import create_tutorial_actor, reset_action_state


STATEFUL_DESCRIPTOR = PolicyDescriptor(policy_id='test.stateful', version='1', display_name='Stateful test policy')
END_DESCRIPTOR = PolicyDescriptor(policy_id='test.end', version='1', display_name='End test policy')
FORGED_DESCRIPTOR = PolicyDescriptor(policy_id='test.forged', version='1', display_name='Forged-selection test policy')
MULTI_DESCRIPTOR = PolicyDescriptor(policy_id='test.multi', version='1', display_name='Repeated missiles')


@dataclass
class _StatefulMemory:
    projected_states: int = 0
    feedback_outcomes: tuple[NativeAIDecisionOutcome, ...] = ()


class _DashThenEndPolicy:
    descriptor = STATEFUL_DESCRIPTOR

    def decide(self, value: SeatDecisionInput, memory: _StatefulMemory):
        if memory.projected_states > 1:
            return None
        dash = next(row for row in value.choices.self_actions if row.semantic_key == 'dnd.actions.Dash')
        target = value.choices.target_sets[dash.target_set][0]
        return ActionSelection(dash.discovery_index, (target.index,))


class _EndPolicy:
    descriptor = END_DESCRIPTOR

    def decide(self, value: SeatDecisionInput, memory: _StatefulMemory):
        return None


class _ForgedSelectionPolicy:
    descriptor = FORGED_DESCRIPTOR

    def decide(self, value: SeatDecisionInput, memory: _StatefulMemory):
        return ActionSelection(999999, (0,))


class _RepeatedMissilesPolicy:
    descriptor = MULTI_DESCRIPTOR

    def decide(self, value: SeatDecisionInput, memory: _StatefulMemory):
        spell = next(row for row in value.choices.entity_actions if row.behavior_id == 'spell.magic_missile')
        target = value.choices.target_sets[spell.target_set][0]
        return ActionSelection(spell.discovery_index, (target.index, target.index))


def _reduce_state(memory: _StatefulMemory, value: SeatDecisionInput):
    assert value.state.current_actor_uuid == value.choices.entity_uuid
    assert value.state.current_turn_execution_id is not None
    memory.projected_states += 1


def _reduce_feedback(memory: _StatefulMemory, feedback: NativeAIDecisionFeedback):
    memory.feedback_outcomes = (*memory.feedback_outcomes, feedback.outcome)


def _registry(descriptor, policy_factory):
    registry = PolicyRegistry()
    registry.register(descriptor=descriptor, policy_factory=policy_factory, memory_factory=_StatefulMemory,
        reduce_state=_reduce_state, reduce_feedback=_reduce_feedback)
    return registry


def _recipe(policy_id, heroes):
    battlefield = 'battlefield.open_floor_bright'
    slots = []
    for side, count in (('heroes', heroes), ('enemies', 1)):
        roster = EncounterRosterRecipe.create(roster_id=f'roster.test_ai.{side}', title=side,
            members=tuple(EncounterRosterMember(member_id=f'unit_{i}', display_name=f'{side} {i}',
                deployment_role=f'fighter_{i}', source=PremadeCharacterRosterSource(premade_id=FIGHTER_PREMADE_ID))
                for i in range(count)))
        slots.append(EncounterRosterSlot(roster_slot_id=side, roster=roster, faction_id=side,
            deployment_zone_id=side, controller_defaults=RosterControllerDefaults(
                controller=RosterControllerKind.AI, participant_name=side, policy_id=policy_id)))
    deployment = EncounterDeploymentSpec.create(deployment_id='deployment.test_ai', title='AI test',
        battlefield_id=battlefield, zones=(EncounterDeploymentZone(zone_id='heroes',
            ordered_slots=tuple((5, 5 + i, 0) for i in range(heroes))),
            EncounterDeploymentZone(zone_id='enemies', ordered_slots=((6, 5, 0),))))
    return EncounterRecipe.create(encounter_id='encounter.test_ai', title='AI test', battlefield_id=battlefield,
        roster_slots=tuple(slots), deployment=deployment,
        opening_policy=FixedRosterOpeningPolicy(roster_slot_id='heroes'))


@contextmanager
def _game(descriptor=None, policy_factory=None, *, heroes=1):
    reset_engine_runtime()
    random_state = random.getstate()
    random.seed(0)
    sink = BoundedAIInstrumentationSink()
    registry = _registry(descriptor, policy_factory) if descriptor is not None else None

    def factory(**fields):
        return NativeAIController.create(**fields, registry=registry, instrumentation=AIInstrumentation(sink=sink))

    session = create_authored_session(_recipe(descriptor.policy_id if descriptor else BASIC_POLICY_ID, heroes),
        ai_controller_factory=factory)
    try:
        catalog = ui_content_manifest()
        audiences, _ = initialize_audiences(session, catalog)
        yield session, audiences, catalog, sink
    finally:
        close_session(session)
        reset_engine_runtime()
        random.setstate(random_state)


def _decision(session, audiences, catalog):
    for _ in range(64):
        controller = session.encounter.get_current_controller()
        previous = controller.assignment.feedback
        last_id = previous[-1].decision_id if previous else None
        operation = advance_controller(session)
        capture_application_operation(audiences, operation, catalog)
        feedback = controller.assignment.feedback
        if feedback and feedback[-1].decision_id != last_id:
            return controller, operation
    raise AssertionError('No AI decision reached within 64 captured boundaries')


def test_native_assignment_executes_stateful_custom_policy_without_timing_code():
    with _game(STATEFUL_DESCRIPTOR, _DashThenEndPolicy) as (session, audiences, catalog, sink):
        controller, first = _decision(session, audiences, catalog)
        same_controller, second = _decision(session, audiences, catalog)
        assert same_controller is controller
        assert first.action_result is not None and not first.action_result.canceled
        assert second.action_result is None
        memory = controller.assignment.policy_binding.memory
        assert memory.projected_states == 2
        assert memory.feedback_outcomes == (NativeAIDecisionOutcome.EXECUTED, NativeAIDecisionOutcome.END_TURN)
        assert tuple(row.outcome for row in controller.assignment.feedback) == memory.feedback_outcomes
        controller.close()
        phases = {timing.phase for timing in sink.timing_snapshot()}
        assert {AIExecutionPhase.ASSIGNMENT_INITIALIZATION, AIExecutionPhase.POLICY_CONSTRUCTION,
            AIExecutionPhase.MEMORY_CONSTRUCTION, AIExecutionPhase.DECISION_TOTAL, AIExecutionPhase.STATE_PROJECTION,
            AIExecutionPhase.MEMORY_REDUCTION, AIExecutionPhase.POLICY_DECISION,
            AIExecutionPhase.ACTION_EXECUTION, AIExecutionPhase.FEEDBACK_REDUCTION,
            AIExecutionPhase.ASSIGNMENT_TEARDOWN} <= phases
        assert sum(row.phase is AIExecutionPhase.MEMORY_REDUCTION for row in sink.timing_snapshot()) == 2
        assert sum(row.phase is AIExecutionPhase.FEEDBACK_REDUCTION for row in sink.timing_snapshot()) == 2


def test_native_controller_shares_one_side_assignment_but_not_opponent_memory():
    with _game(END_DESCRIPTOR, _EndPolicy, heroes=2) as (session, audiences, catalog, _):
        controllers = session.ai_controllers
        for _ in range(3):
            _decision(session, audiences, catalog)
        counts = sorted(controller.assignment.policy_binding.memory.projected_states for controller in controllers)
        assert counts == [1, 2]
        first, second = controllers
        assert first.assignment.policy_binding.memory is not second.assignment.policy_binding.memory
        assert first.seat_state() is not second.seat_state()
        for controller in controllers:
            assigned = tuple(combatant for combatant in session.encounter.combatants.values()
                if combatant.controller_uuid == controller.uuid)
            assert len(assigned) == controller.assignment.policy_binding.memory.projected_states
            assert controller.assignment.state is AIAssignmentState.STARTED
        first.close()
        first.close()
        assert first.assignment.state is AIAssignmentState.CLOSED


def test_native_policy_cannot_execute_a_forged_player_selection():
    with _game(FORGED_DESCRIPTOR, _ForgedSelectionPolicy) as (session, audiences, catalog, _):
        # Start/capture the turn separately, then verify rejection spends nothing.
        operation = advance_controller(session)
        capture_application_operation(audiences, operation, catalog)
        actor = session.encounter.get_current_entity()
        actions_before = actor.action_economy.actions.normalized_score
        controller, operation = _decision(session, audiences, catalog)
        assert operation.action_result is None
        assert actor.action_economy.actions.normalized_score == actions_before
        assert controller.assignment.feedback[-1].outcome is NativeAIDecisionOutcome.REJECTED


def test_shared_dispatcher_rejects_equal_but_non_authoritative_target() -> None:
    """Action dispatch requires the exact target object discovered in one row."""
    reset_action_state()
    actor = create_tutorial_actor(name="Actor", position=(2, 2, 0))
    Entity.update_all_entities_senses()
    available = get_available_actions(actor)
    dash = next(
        row for row in available.self_actions if row.template_name == "Dash"
    )
    target = dash.valid_targets[0]
    copied_target = target.model_copy(deep=True)

    with pytest.raises(ActionDispatchError, match="exact target"):
        dispatch_available_action(
            actor,
            action_info=dash,
            target=copied_target,
        )


def test_bundled_basic_policy_executes_natively_without_transport():
    with _game() as (session, audiences, catalog, _):
        controller, operation = _decision(session, audiences, catalog)
        assert operation.action_result is not None and not operation.action_result.canceled
        assert controller.assignment.feedback[-1].outcome is NativeAIDecisionOutcome.EXECUTED


def test_seat_policy_omits_affordable_action_without_a_target_binding():
    targetless = action(0, 'targetless', 0, category='spell', target_type='position_aoe',
        area_preview='deferred', damage_types=['lightning']).model_copy(update={'availability_status': 'no_valid_targets'})
    menu = choices(positions=(targetless,), targets=((),))
    assert decide(binding(), state(), menu) is None


def test_custom_policy_can_submit_the_players_ordered_multiple_targets():
    with _game(MULTI_DESCRIPTOR, _RepeatedMissilesPolicy) as (session, audiences, catalog, _):
        actor = session.encounter.get_current_entity()
        actor.action_economy.spell_slot_1.base = 2
        register_spell(actor, MagicMissile)
        targets = [entity for entity in session.game.entities.values() if entity.faction != actor.faction]
        before = sum(entity.get_normal_hp() for entity in targets)
        controller, operation = _decision(session, audiences, catalog)
        assert operation.action_result is not None and not operation.action_result.canceled
        assert controller.assignment.feedback[-1].outcome is NativeAIDecisionOutcome.EXECUTED
        assert actor.action_economy.spell_slot_1.normalized_score == 1
        assert sum(entity.get_normal_hp() for entity in targets) < before
