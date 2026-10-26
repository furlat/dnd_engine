"""Generic basic-rule scoring and its player-seat registration boundary.

The seat behavior cases (recovery, setup/movement suppression, repeatable
attacks and concentration preservation) live in test_seat_policy.py.
"""

from dnd.ai.contracts.semantics import ActionTag
from dnd.ai.policies.basic import BASIC_POLICY_ID, BasicPolicy
from dnd.ai.policy import StatelessPolicyMemory
from dnd.ai.seat_policy import SeatDecisionInput
from dnd.ai.specification import PolicyCandidate, PolicyMetric, PolicyMetricValue
from dnd.player.choices import SelfBinding, SubjectBinding
from dnd.player.commands import ActionSelection
from tests.ai.test_seat_policy import action, attack, binding, choices, decide, enemy_subject, state


def _metric(metric: PolicyMetric, value: float) -> PolicyMetricValue:
    return PolicyMetricValue(metric=metric, value=value)


def test_basic_policy_prioritizes_urgent_recovery_before_pressure() -> None:
    candidates = (
        PolicyCandidate(
            candidate_id="attack",
            decision="execute:attack",
            semantic_tags=frozenset({ActionTag.DAMAGE_SINGLE_TARGET}),
            metrics=(_metric(PolicyMetric.EXPECTED_DAMAGE, 100.0),),
        ),
        PolicyCandidate(
            candidate_id="heal",
            decision="execute:heal",
            semantic_tags=frozenset({ActionTag.SUPPORT_HEAL}),
            metrics=(
                _metric(PolicyMetric.URGENCY, 0.5),
                _metric(PolicyMetric.EXPECTED_HEALING, 8.0),
            ),
        ),
    )
    policy = BasicPolicy[
        tuple[PolicyCandidate[str], ...],
        StatelessPolicyMemory,
        str,
    ](
        candidate_provider=lambda state, _memory: state,
        end_turn_factory=lambda _state: "end_turn",
    )

    assert policy.descriptor.policy_id == BASIC_POLICY_ID
    assert policy.decide(candidates, StatelessPolicyMemory()) == "execute:heal"


def test_basic_policy_scores_pressure_and_uses_stable_replay_ties() -> None:
    weaker = PolicyCandidate(
        candidate_id="weak",
        decision="execute:weak",
        semantic_tags=frozenset({ActionTag.DAMAGE_SINGLE_TARGET}),
        metrics=(_metric(PolicyMetric.EXPECTED_DAMAGE, 3.0),),
    )
    stronger_late_id = PolicyCandidate(
        candidate_id="z-strong",
        decision="execute:z",
        semantic_tags=frozenset({ActionTag.DAMAGE_SINGLE_TARGET}),
        metrics=(_metric(PolicyMetric.EXPECTED_DAMAGE, 9.0),),
        replay_key=("b",),
    )
    stronger_early_key = PolicyCandidate(
        candidate_id="a-strong",
        decision="execute:a",
        semantic_tags=frozenset({ActionTag.DAMAGE_SINGLE_TARGET}),
        metrics=(_metric(PolicyMetric.EXPECTED_DAMAGE, 9.0),),
        replay_key=("a",),
    )
    policy = BasicPolicy[
        tuple[PolicyCandidate[str], ...],
        StatelessPolicyMemory,
        str,
    ](
        candidate_provider=lambda state, _memory: state,
        end_turn_factory=lambda _state: "end_turn",
    )

    assert (
        policy.decide(
            (stronger_late_id, weaker, stronger_early_key),
            StatelessPolicyMemory(),
        )
        == "execute:a"
    )
    assert (
        policy.decide(
            (stronger_early_key, stronger_late_id, weaker),
            StatelessPolicyMemory(),
        )
        == "execute:a"
    )


def test_basic_policy_ends_turn_when_no_affordable_candidate_matches() -> None:
    unavailable = PolicyCandidate(
        candidate_id="unavailable",
        decision="execute:unavailable",
        semantic_tags=frozenset({ActionTag.DAMAGE_SINGLE_TARGET}),
        affordable=False,
    )
    policy = BasicPolicy[
        tuple[PolicyCandidate[str], ...],
        StatelessPolicyMemory,
        str,
    ](
        candidate_provider=lambda state, _memory: state,
        end_turn_factory=lambda _state: "end_turn",
    )

    assert policy.decide((unavailable,), StatelessPolicyMemory()) == "end_turn"
    assert policy.decide((), StatelessPolicyMemory()) == "end_turn"


def test_registered_basic_policy_consumes_player_state_and_choices():
    menu = choices(entity=(attack(),), subjects=(enemy_subject(),),
        targets=((SubjectBinding(kind='subject', index=3, subject=0),),))
    world = state()
    value = SeatDecisionInput(world, menu, {})
    policy = binding()
    policy.reduce_state(value)
    assert policy.decide(value) == ActionSelection(0, (3,))
    assert value.state is world
    assert value.choices is menu


def test_basic_policy_rejects_zero_utility_inverse_object_toggles():
    for name in ('activate', 'deactivate'):
        menu = choices(self_actions=(action(0, name, 0, is_item_use=True),),
            targets=((SelfBinding(kind='self', index=0),),))
        assert decide(binding(), state(), menu) is None
