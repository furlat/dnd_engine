"""One AI side's policy, bounded turn memory and authoritative feedback."""

from collections import deque
from uuid import UUID

from dnd.ai.feedback import NativeAIDecisionFeedback, NativeAIDecisionOutcome
from dnd.ai.instrumentation import AIExecutionPhase, AIInstrumentation, AIInstrumentationContext
from dnd.ai.registry import PolicyRegistry
from dnd.ai.runner import InstrumentedPolicyRunner
from dnd.ai.runtime.assignment_lifecycle import (
    AIAssignmentState, AIDecisionBudget, DEFAULT_MAXIMUM_CONSECUTIVE_CANCELED_ACTIONS,
    DEFAULT_MAXIMUM_DECISIONS_PER_TURN,
)
from dnd.ai.seat_policy import SeatDecisionInput, selection_key
from dnd.player.commands import ActionSelection
from dnd.player.facts import PlayerState


DEFAULT_FEEDBACK_RETENTION = 128


class NativeAIAssignment:
    """Policy execution only; the session supplies the seat's actual facts and menu."""

    def __init__(self, *, game_id: str, assignment_id: str, source_entity_uuid: UUID,
                 policy_id: str, registry: PolicyRegistry[SeatDecisionInput, ActionSelection | None],
                 instrumentation: AIInstrumentation, maximum_decisions_per_turn: int | None = None,
                 maximum_consecutive_canceled_actions: int = DEFAULT_MAXIMUM_CONSECUTIVE_CANCELED_ACTIONS,
                 feedback_retention: int = DEFAULT_FEEDBACK_RETENTION):
        self.game_id = game_id
        self.assignment_id = assignment_id
        self._instrumentation = instrumentation
        self._state = AIAssignmentState.CREATED
        self._budget = AIDecisionBudget(
            maximum_decisions_per_turn or DEFAULT_MAXIMUM_DECISIONS_PER_TURN,
            maximum_consecutive_canceled_actions)
        self._feedback = deque(maxlen=feedback_retention)
        self._context = AIInstrumentationContext(game_id=game_id, assignment_id=assignment_id,
            actor_uuid=str(source_entity_uuid), decision_id='assignment-initialization',
            policy=registry.require_descriptor(policy_id))
        with instrumentation.measure(context=self._context, phase=AIExecutionPhase.ASSIGNMENT_INITIALIZATION):
            self._binding = registry.create_binding(policy_id, instrumentation=instrumentation,
                instrumentation_context=self._context)
        self._runner = InstrumentedPolicyRunner(instrumentation)
        self._row_id: str | None = None
        self._epoch_id: str | None = None
        self._limited = False

    @property
    def state(self):
        return self._state

    @property
    def feedback(self) -> tuple[NativeAIDecisionFeedback, ...]:
        return tuple(self._feedback)

    @property
    def policy_binding(self):
        return self._binding

    def start(self) -> None:
        if self._state is AIAssignmentState.CLOSED:
            raise RuntimeError('Native AI assignment is closed')
        self._state = AIAssignmentState.STARTED

    def close(self) -> None:
        if self._state is AIAssignmentState.CLOSED:
            return
        with self._instrumentation.measure(context=self._context, phase=AIExecutionPhase.ASSIGNMENT_TEARDOWN):
            self._state = AIAssignmentState.CLOSED
            self._budget.close_turn()

    def begin_decision(self, state: PlayerState) -> AIInstrumentationContext:
        """Reserve one decision before timing the shared menu and Preview calls."""
        if self._state is not AIAssignmentState.STARTED:
            raise RuntimeError('Native AI assignment is not started')
        actor = state.current_actor_uuid
        if actor is None or not state.viewing_audience.controls(actor):
            raise ValueError('AI seat does not own this disclosed turn')
        self._budget.reset_for_turn((str(actor), state.current_turn_execution_id
            or (state.round_number, 0)))
        self._limited = self._budget.limit_reached
        sequence = self._budget.next_sequence() if self._limited else self._budget.begin_decision()
        self._context = AIInstrumentationContext(game_id=self.game_id, assignment_id=self.assignment_id,
            actor_uuid=str(actor), decision_id=f'{self.assignment_id}:{sequence}', policy=self._binding.descriptor)
        self._epoch_id = None
        self._row_id = None
        return self._context

    def decide(self, value: SeatDecisionInput) -> ActionSelection | None:
        self._epoch_id = str(value.choices.discovery_generation)
        if self._limited:
            return None
        with self._instrumentation.measure(context=self._context, phase=AIExecutionPhase.MEMORY_REDUCTION):
            self._binding.reduce_state(value)
        decision = self._runner.decide(binding=self._binding, state=value, context=self._context)
        if decision is not None:
            self._row_id = selection_key(value.choices, decision)
        return decision

    def resolve(self, outcome: NativeAIDecisionOutcome, *, event_uuid: UUID | None = None,
                error: Exception | None = None) -> bool:
        """Record the shared command's result; return whether its cancellation budget ended the turn."""
        if self._limited:
            outcome = NativeAIDecisionOutcome.LIMIT_REACHED
        feedback = NativeAIDecisionFeedback(decision_id=self._context.decision_id,
            actor_uuid=self._context.actor_uuid, epoch_id=self._epoch_id, row_id=self._row_id,
            outcome=outcome, event_uuid=str(event_uuid) if event_uuid is not None else None,
            error_type=type(error).__name__ if error is not None else None,
            error_message=str(error) if error is not None else None)
        with self._instrumentation.measure(context=self._context, phase=AIExecutionPhase.FEEDBACK_REDUCTION):
            self._binding.reduce_feedback(feedback)
            self._feedback.append(feedback)
        self._instrumentation.emit_event(context=self._context, event='native_ai_decision_resolved',
            attributes={'outcome': outcome.value, 'row_id': self._row_id or ''})
        return self._budget.record_resolution(action_canceled=outcome is NativeAIDecisionOutcome.CANCELED)
