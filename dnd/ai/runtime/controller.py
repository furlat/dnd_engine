"""Deferred AI controller: reads its player seat and acts through the session."""

from collections.abc import Callable
from typing import ClassVar
from uuid import UUID

from pydantic import Field, PrivateAttr

from dnd.ai.instrumentation import AIInstrumentation
from dnd.ai.policies.basic import BASIC_POLICY_ID
from dnd.ai.registry import PolicyRegistry
from dnd.ai.runtime.assignment import NativeAIAssignment
from dnd.ai.seat_policy import SeatDecisionInput, register_seat_basic_policy
from dnd.controller import Controller, ControllerExecutionMode, ControllerStepResult, TurnContext
from dnd.entity import Entity
from dnd.player.commands import ActionSelection
from dnd.player.facts import PlayerState


class NativeAIController(Controller):
    _execution_mode: ClassVar[ControllerExecutionMode] = ControllerExecutionMode.DEFERRED_AUTONOMOUS
    name: str = 'Native AI'
    controller_type: str = 'native_ai'
    game_id: str
    assignment_id: str
    policy_id: str = BASIC_POLICY_ID
    maximum_decisions_per_turn: int | None = Field(default=None, ge=1)
    _instrumentation: AIInstrumentation | None = PrivateAttr(default=None)
    _assignment: NativeAIAssignment | None = PrivateAttr(default=None)
    _read_seat: Callable[[], PlayerState] | None = PrivateAttr(default=None)

    @classmethod
    def create(cls, *, source_entity_uuid: UUID, game_id: str, assignment_id: str,
               policy_id: str = BASIC_POLICY_ID,
               registry: PolicyRegistry[SeatDecisionInput, ActionSelection | None] | None = None,
               instrumentation: AIInstrumentation | None = None,
               maximum_decisions_per_turn: int | None = None) -> 'NativeAIController':
        controller = cls(source_entity_uuid=source_entity_uuid, game_id=game_id,
            assignment_id=assignment_id, policy_id=policy_id,
            maximum_decisions_per_turn=maximum_decisions_per_turn)
        controller._instrumentation = instrumentation or AIInstrumentation()
        if registry is None:
            registry = PolicyRegistry()
            register_seat_basic_policy(registry)
        controller._assignment = NativeAIAssignment(game_id=game_id, assignment_id=assignment_id,
            source_entity_uuid=source_entity_uuid, policy_id=policy_id, registry=registry,
            instrumentation=controller._instrumentation, maximum_decisions_per_turn=maximum_decisions_per_turn)
        return controller

    @property
    def assignment(self) -> NativeAIAssignment:
        if self._assignment is None:
            raise RuntimeError('Native AI controllers are made by NativeAIController.create')
        return self._assignment

    @property
    def instrumentation(self) -> AIInstrumentation:
        assert self._instrumentation is not None
        return self._instrumentation

    def bind_seat(self, read: Callable[[], PlayerState]) -> None:
        self._read_seat = read

    def seat_state(self) -> PlayerState:
        if self._read_seat is None:
            raise RuntimeError('Native AI needs an initialized player seat before deciding')
        return self._read_seat()

    def start(self, entities: list[Entity]) -> None:
        self.assignment.start()

    def close(self) -> None:
        self._read_seat = None
        if self._assignment is not None:
            self._assignment.close()

    def on_encounter_start(self, entities: list[Entity]) -> None:
        self.start(entities)

    def on_encounter_end(self, entities: list[Entity]) -> None:
        self.close()

    def execute_next_action(self, entity: Entity, context: TurnContext) -> ControllerStepResult:
        raise RuntimeError('Deferred AI decisions run through the player session command')

    def can_continue_turn(self, entity: Entity, context: TurnContext) -> bool:
        return True
