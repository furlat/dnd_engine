"""The stage 2a report observes real decisions and does not excuse unrelated drift."""

from argparse import Namespace
from copy import deepcopy

from devtools.performance.memory_ai_inputs import compare_inputs, run, seat_inputs
from dnd.player.application import initialize_audiences
from dnd.player.content_composition import ui_content_manifest
from tests.player.test_ai_shadow_seats import session


def test_actual_decision_report_distinguishes_uncaptured_condition_expiry(tmp_path):
    report = run(Namespace(seed=0, scenario='expiring_dodge', boundaries=12,
        output=tmp_path / 'inputs.json'))
    assert report['status'] == 'reported'
    assert report['decision_count'] >= 4
    assert any(row['reason'] == 'action_completed' for row in report['decisions'])
    expiry = [diff for row in report['decisions'] for diff in row['differences']
        if diff['path'].endswith('.condition_keys')
        and 'condition.dodging' in diff['shadow']
        and 'condition.dodging' not in diff['old']]
    assert expiry
    assert all(diff['classification'] == 'turn_start_not_captured' for diff in expiry)
    # Unexpected differences are output, not turned into an all-input equality gate.
    assert report['unexpected'] == [dict(decision=row['decision'], actor_name=row['actor_name'], **diff)
        for row in report['decisions'] for diff in row['differences']
        if diff['classification'] == 'unexpected']


def test_report_requires_evidence_before_classifying_a_difference_as_known(session):
    runtimes, _ = initialize_audiences(session, ui_content_manifest())
    seat, = session.ai_seats
    state = runtimes[seat].folded_state
    identity = str(session.ai_seats[seat].controlled[0])
    baseline = seat_inputs(state)
    cases = (
        ('normal_hp', 10, 9, 10, set(), 'turn_start_not_captured'),
        ('normal_hp', 10, 9, 11, set(), 'unexpected'),
        ('condition_keys', ['internal'], [], [], {'internal'}, 'internal_conditions_filtered'),
        ('condition_keys', ['other'], [], [], {'internal'}, 'unexpected'),
    )
    for field, before, after, latest, internal, expected in cases:
        old, shadow, caught = (deepcopy(baseline) for _ in range(3))
        old['actors'][identity][field] = before
        shadow['actors'][identity][field] = after
        caught['actors'][identity][field] = latest
        rows = compare_inputs(old, shadow, state=state,
            internal_keys={identity: internal}, caught_up=caught)
        assert len(rows) == 1
        assert rows[0]['classification'] == expected, (field, before, after, latest)
