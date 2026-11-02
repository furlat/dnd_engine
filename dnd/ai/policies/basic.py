"""Small deterministic bundled policy expressed entirely as typed data."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Generic, Sequence, TypeVar

from dnd.ai.contracts.semantics import (
    ActionSemantics,
    ActionTag,
    EffectOperation,
)
from dnd.ai.feedback import NativeAIDecisionFeedback, NativeAIDecisionOutcome
from dnd.ai.policy import PolicyDescriptor
from dnd.ai.specification import (
    DataDrivenPolicy,
    PolicyCandidate,
    PolicyMetric,
    PolicyMetricThreshold,
    PolicyMetricValue,
    PolicyRuleSpec,
    PolicyScoreTerm,
    PolicySpec,
)


StateT = TypeVar("StateT")
MemoryT = TypeVar("MemoryT")
DecisionT = TypeVar("DecisionT")

BASIC_POLICY_ID = "builtin.basic"
BASIC_POLICY_DESCRIPTOR = PolicyDescriptor(
    policy_id=BASIC_POLICY_ID,
    version="2",
    display_name="Basic",
    description=(
        "Deterministic bounded policy for recovery, immediate pressure, "
        "defense, interaction, movement, and exploration."
    ),
)


BASIC_POLICY_SPEC = PolicySpec(
    descriptor=BASIC_POLICY_DESCRIPTOR,
    rules=(
        PolicyRuleSpec(
            rule_id="urgent_recovery",
            required_tags=(ActionTag.SUPPORT_HEAL,),
            forbidden_tags=(ActionTag.TURN_END,),
            thresholds=(
                PolicyMetricThreshold(
                    metric=PolicyMetric.URGENCY,
                    minimum=0.000_001,
                ),
            ),
            score_terms=(
                PolicyScoreTerm(metric=PolicyMetric.URGENCY, weight=100.0),
                PolicyScoreTerm(
                    metric=PolicyMetric.EXPECTED_HEALING,
                    weight=1.0,
                ),
                PolicyScoreTerm(metric=PolicyMetric.RESOURCE_COST, weight=-1.0),
            ),
        ),
        PolicyRuleSpec(
            rule_id="urgent_support",
            any_tags=(ActionTag.SUPPORT_BUFF, ActionTag.DEFENSE_SELF),
            forbidden_tags=(ActionTag.TURN_END,),
            thresholds=(
                PolicyMetricThreshold(
                    metric=PolicyMetric.URGENCY,
                    minimum=0.000_001,
                ),
                PolicyMetricThreshold(
                    metric=PolicyMetric.DEFENSE_VALUE,
                    minimum=0.000_001,
                ),
            ),
            score_terms=(
                PolicyScoreTerm(metric=PolicyMetric.URGENCY, weight=50.0),
                PolicyScoreTerm(metric=PolicyMetric.DEFENSE_VALUE, weight=1.0),
                PolicyScoreTerm(metric=PolicyMetric.RESOURCE_COST, weight=-1.0),
            ),
        ),
        PolicyRuleSpec(
            rule_id="hostile_control",
            any_tags=(
                ActionTag.CONTROL_HARD,
                ActionTag.CONTROL_SOFT,
            ),
            forbidden_tags=(ActionTag.TURN_END,),
            thresholds=(
                PolicyMetricThreshold(
                    metric=PolicyMetric.CONTROL_VALUE,
                    minimum=0.000_001,
                ),
            ),
            score_terms=(
                PolicyScoreTerm(metric=PolicyMetric.CONTROL_VALUE, weight=1.0),
                PolicyScoreTerm(metric=PolicyMetric.RESOURCE_COST, weight=-0.25),
                PolicyScoreTerm(metric=PolicyMetric.RISK, weight=-1.0),
            ),
        ),
        PolicyRuleSpec(
            rule_id="direct_damage",
            any_tags=(
                ActionTag.DAMAGE_SINGLE_TARGET,
                ActionTag.DAMAGE_MULTI_TARGET,
                ActionTag.DAMAGE_AREA,
            ),
            forbidden_tags=(ActionTag.TURN_END,),
            thresholds=(
                PolicyMetricThreshold(
                    metric=PolicyMetric.EXPECTED_DAMAGE,
                    minimum=0.000_001,
                ),
            ),
            score_terms=(
                PolicyScoreTerm(
                    metric=PolicyMetric.EXPECTED_DAMAGE,
                    weight=1.0,
                ),
                PolicyScoreTerm(metric=PolicyMetric.RESOURCE_COST, weight=-0.25),
                PolicyScoreTerm(metric=PolicyMetric.RISK, weight=-1.0),
            ),
        ),
        PolicyRuleSpec(
            rule_id="self_setup",
            any_tags=(
                ActionTag.SETUP_SELF,
                ActionTag.DEFENSE_SELF,
                ActionTag.SUPPORT_BUFF,
            ),
            forbidden_tags=(ActionTag.TURN_END,),
            thresholds=(
                PolicyMetricThreshold(
                    metric=PolicyMetric.DEFENSE_VALUE,
                    minimum=0.000_001,
                ),
            ),
            score_terms=(
                PolicyScoreTerm(metric=PolicyMetric.DEFENSE_VALUE, weight=1.0),
                PolicyScoreTerm(metric=PolicyMetric.RESOURCE_COST, weight=-0.5),
            ),
        ),
        PolicyRuleSpec(
            rule_id="open_blocking_door",
            required_tags=(ActionTag.INTERACTION_DOOR_OPEN,),
            forbidden_tags=(ActionTag.TURN_END,),
            score_terms=(
                PolicyScoreTerm(metric=PolicyMetric.PROGRESS, weight=1.0),
                PolicyScoreTerm(metric=PolicyMetric.RISK, weight=-1.0),
            ),
        ),
        PolicyRuleSpec(
            rule_id="advance",
            required_tags=(ActionTag.MOVEMENT_VOLUNTARY,),
            forbidden_tags=(ActionTag.TURN_END,),
            thresholds=(
                PolicyMetricThreshold(
                    metric=PolicyMetric.PROGRESS,
                    minimum=0.000_001,
                ),
            ),
            score_terms=(
                PolicyScoreTerm(metric=PolicyMetric.PROGRESS, weight=1.0),
                PolicyScoreTerm(metric=PolicyMetric.RISK, weight=-1.0),
            ),
        ),
        PolicyRuleSpec(
            rule_id="gather_information",
            any_tags=(
                ActionTag.INFORMATION_REVEAL,
                ActionTag.INFORMATION_EXPLORE,
            ),
            forbidden_tags=(ActionTag.TURN_END,),
            score_terms=(
                PolicyScoreTerm(
                    metric=PolicyMetric.INFORMATION_VALUE,
                    weight=1.0,
                ),
                PolicyScoreTerm(metric=PolicyMetric.RISK, weight=-1.0),
            ),
        ),
        PolicyRuleSpec(
            rule_id="affordable_fallback",
            forbidden_tags=(
                ActionTag.TURN_END,
                ActionTag.SUPPORT_HEAL,
                ActionTag.DAMAGE_SINGLE_TARGET,
                ActionTag.DAMAGE_MULTI_TARGET,
                ActionTag.DAMAGE_AREA,
                ActionTag.ATTACK_WEAPON,
                ActionTag.ATTACK_SPELL,
                ActionTag.CONTROL_HARD,
                ActionTag.CONTROL_SOFT,
            ),
            score_terms=(
                PolicyScoreTerm(metric=PolicyMetric.PROGRESS, weight=1.0),
                PolicyScoreTerm(metric=PolicyMetric.RESOURCE_COST, weight=-1.0),
                PolicyScoreTerm(metric=PolicyMetric.RISK, weight=-1.0),
            ),
        ),
    ),
)


_MAXIMUM_RETAINED_TURN_FACTS = 64
_NONREPEATABLE_TAGS = frozenset(
    {
        ActionTag.CAPABILITY_TRANSFORM,
        ActionTag.DEFENSE_SELF,
        ActionTag.MOBILITY_EXTEND,
        ActionTag.SETUP_SELF,
    }
)
_MOVEMENT_TAGS = frozenset(
    {
        ActionTag.MOVEMENT_TELEPORT,
        ActionTag.MOVEMENT_VOLUNTARY,
    }
)
_STRIKE_TAGS = frozenset(
    {
        ActionTag.DAMAGE_AREA,
        ActionTag.DAMAGE_MULTI_TARGET,
        ActionTag.DAMAGE_SINGLE_TARGET,
    }
)


@dataclass(frozen=True, slots=True)
class _BasicRowFact:
    """Decision metadata retained only until authoritative feedback arrives."""

    semantic_id: str
    tags: frozenset[ActionTag]
    destination_positions: tuple[tuple[int, int, int], ...]
    target_uuid: str | None = None


@dataclass(slots=True)
class BasicActorMemory:
    """Bounded per-turn policy facts for one controlled actor."""

    turn_key: str | tuple[int, int] | None = None
    visited_positions: tuple[tuple[int, int, int], ...] = ()
    # Places this actor has stood on, across turns (bounded): exploring goes where it has not been.
    explored_positions: tuple[tuple[int, int, int], ...] = ()
    completed_nonrepeatable_semantic_ids: tuple[str, ...] = ()
    completed_movement_semantic_ids: tuple[str, ...] = ()
    blocked_row_ids: tuple[str, ...] = ()
    # Creatures this actor damaged this turn, and whether its strongest attack had no target from where it began
    # the turn (a better place to strike from exists). See `build_seat_candidates`.
    struck_ids: tuple[str, ...] = ()
    closes_in: bool = False
    current_rows: dict[str, _BasicRowFact] = field(default_factory=dict)

    def reset_for_turn(self, turn_key: str | tuple[int, int]) -> None:
        """Drop prior-turn suppression while preserving actor isolation."""
        self.turn_key = turn_key
        self.visited_positions = ()
        self.completed_nonrepeatable_semantic_ids = ()
        self.completed_movement_semantic_ids = ()
        self.blocked_row_ids = ()
        self.struck_ids = ()
        self.closes_in = False
        self.current_rows.clear()


@dataclass(slots=True)
class BasicPolicyMemory:
    """Assignment-owned state used to prevent repeated no-progress choices."""

    actors: dict[str, BasicActorMemory] = field(default_factory=dict)

    def actor(self, actor_uuid: str) -> BasicActorMemory:
        """Return the reducer-owned memory for one controlled actor."""
        memory = self.actors.get(actor_uuid)
        if memory is None:
            memory = BasicActorMemory()
            self.actors[actor_uuid] = memory
        return memory

    def known_actor(self, actor_uuid: str) -> BasicActorMemory | None:
        """Read actor memory without mutating policy state."""
        return self.actors.get(actor_uuid)


class BasicPolicy(
    DataDrivenPolicy[StateT, MemoryT, DecisionT],
    Generic[StateT, MemoryT, DecisionT],
):
    """Bundled policy whose runtime adapter supplies canonical candidates."""

    def __init__(
        self,
        *,
        candidate_provider: Callable[
            [StateT, MemoryT],
            Sequence[PolicyCandidate[DecisionT]],
        ],
        end_turn_factory: Callable[[StateT], DecisionT],
    ) -> None:
        super().__init__(
            specification=BASIC_POLICY_SPEC,
            candidate_provider=candidate_provider,
            end_turn_factory=end_turn_factory,
        )


def reduce_basic_feedback(
    memory: BasicPolicyMemory,
    feedback: NativeAIDecisionFeedback,
) -> None:
    """Commit only authoritative outcomes into bounded suppression memory."""
    if feedback.row_id is None:
        return
    actor_memory = memory.known_actor(feedback.actor_uuid)
    if actor_memory is None:
        return
    fact = actor_memory.current_rows.get(feedback.row_id)
    if feedback.outcome in {
        NativeAIDecisionOutcome.CANCELED,
        NativeAIDecisionOutcome.FAILED,
        NativeAIDecisionOutcome.REJECTED,
    }:
        actor_memory.blocked_row_ids = _remember_bounded(
            actor_memory.blocked_row_ids,
            feedback.row_id,
        )
        return
    if feedback.outcome is not NativeAIDecisionOutcome.EXECUTED or fact is None:
        return
    if fact.tags.intersection(_NONREPEATABLE_TAGS):
        actor_memory.completed_nonrepeatable_semantic_ids = (
            _remember_bounded(
                actor_memory.completed_nonrepeatable_semantic_ids,
                fact.semantic_id,
            )
        )
    if fact.tags.intersection(_STRIKE_TAGS) and fact.target_uuid is not None:
        actor_memory.struck_ids = _remember_bounded(actor_memory.struck_ids, fact.target_uuid)
    if fact.tags.intersection(_MOVEMENT_TAGS):
        actor_memory.completed_movement_semantic_ids = _remember_bounded(
            actor_memory.completed_movement_semantic_ids,
            fact.semantic_id,
        )
        for position in fact.destination_positions:
            actor_memory.explored_positions = _remember_bounded(actor_memory.explored_positions, position)
            actor_memory.visited_positions = _remember_bounded(
                actor_memory.visited_positions,
                position,
            )


def _defense_value(semantics: ActionSemantics) -> float:
    setup = semantics.self_setup
    if setup is None:
        return 0.0
    return float(
        setup.armor_class_bonus
        + setup.extra_actions_per_turn * 2
        + int(setup.increases_weapon_damage) * 2
        + len(setup.resistance_damage_types)
        + int(setup.grants_bonus_action_attack) * 2
        + int(setup.grants_incoming_attack_disadvantage) * 2
        + int(setup.grants_outgoing_attack_advantage)
        + int(setup.grants_invisibility) * 2
        + max(0.0, setup.movement_speed_multiplier - 1.0)
    )


def _has_positive_policy_utility(
    tags: frozenset[ActionTag],
    metrics: tuple[PolicyMetricValue, ...],
) -> bool:
    """Require typed positive utility before the permissive fallback rule."""
    values = {
        metric.metric: metric.value
        for metric in metrics
    }

    def positive(*metric_names: PolicyMetric) -> bool:
        return any(values.get(metric_name, 0.0) > 0.0 for metric_name in metric_names)

    if ActionTag.SUPPORT_HEAL in tags and positive(
        PolicyMetric.URGENCY,
        PolicyMetric.EXPECTED_HEALING,
    ):
        return True
    if tags.intersection(
        {
            ActionTag.DAMAGE_AREA,
            ActionTag.DAMAGE_MULTI_TARGET,
            ActionTag.DAMAGE_SINGLE_TARGET,
        }
    ) and positive(PolicyMetric.EXPECTED_DAMAGE):
        return True
    if tags.intersection(
        {ActionTag.CONTROL_HARD, ActionTag.CONTROL_SOFT}
    ) and positive(PolicyMetric.CONTROL_VALUE):
        return True
    if tags.intersection(
        {
            ActionTag.CAPABILITY_TRANSFORM,
            ActionTag.DEFENSE_SELF,
            ActionTag.SETUP_SELF,
            ActionTag.SUPPORT_BUFF,
        }
    ) and positive(PolicyMetric.DEFENSE_VALUE):
        return True
    if tags.intersection(
        {
            ActionTag.INFORMATION_EXPLORE,
            ActionTag.INFORMATION_REVEAL,
            ActionTag.INTERACTION_DOOR_OPEN,
            ActionTag.INTERACTION_HAZARD_DEACTIVATE,
            ActionTag.MOVEMENT_TELEPORT,
            ActionTag.MOVEMENT_VOLUNTARY,
        }
    ) and positive(
        PolicyMetric.INFORMATION_VALUE,
        PolicyMetric.PROGRESS,
    ):
        return True
    return False


def _remember_bounded(
    values: tuple[StateT, ...],
    value: StateT,
) -> tuple[StateT, ...]:
    """Append one unique value while retaining a deterministic fixed bound."""
    if value in values:
        return values
    return (*values, value)[-_MAXIMUM_RETAINED_TURN_FACTS:]


