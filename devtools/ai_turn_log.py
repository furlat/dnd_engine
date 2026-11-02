"""Native AI against native AI on an authored encounter: one row per decision, to judge AI changes.

Every roster slot plays `builtin.basic` (`tests.ai.support`, the AI tests' own composer). Rows are read from the
session's state around each decision, not from log text: round, actor, outcome, action and target (the decision's
row id), place before and after, every hit-point change, and the decision's own time. Seeded like the server
(`random.seed` before composition), so a change is judged on the same games before and after.

    PYTHONPATH=. python -m devtools.ai_turn_log encounter.vertical_showdown --seeds 1 2 3 --output log.jsonl
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
from statistics import median

from dnd.ai.feedback import NativeAIDecisionOutcome
from dnd.ai.instrumentation import AIExecutionPhase
from dnd.encounter import EncounterState
from dnd.player.application import capture_application_operation
from dnd.player.session import advance_controller, close_session
from dnd.runtime_reset import reset_engine_runtime
from tests.ai.support import NativeAITestGame, build_native_ai_test_game


def board(game: NativeAITestGame) -> dict:
    return {str(entity.uuid): (entity.name, tuple(entity.position), entity.get_normal_hp())
            for entity in game.session.game.entities.values()}


def decision_ms(game: NativeAITestGame, decision_id: str) -> float | None:
    return next((timing.wall_duration_ns / 1e6 for sink in game.instrumentation_sinks
                 for timing in sink.timing_snapshot() if timing.phase is AIExecutionPhase.DECISION_TOTAL
                 and timing.context.decision_id == decision_id), None)


def describe_row(row_id: str | None, names: dict) -> tuple[str | None, str | None]:
    """The decision's action template and its target (a creature's name, a place, or self)."""
    if row_id is None:
        return None, None
    _, template, destination, *_ = row_id.split('|')
    kind, _, value = destination.partition('=')
    return template, names.get(value, value) if kind == 'uuid' else value or kind


def play(encounter_id: str, seed: int, maximum_decisions: int) -> list[dict]:
    random.seed(seed)
    game = build_native_ai_test_game(encounter_id)
    rows = []
    try:
        decisions = 0
        for _ in range(maximum_decisions * 4):
            encounter = game.session.encounter
            if encounter.state is EncounterState.ENDED or decisions >= maximum_decisions:
                break
            controller = encounter.get_current_controller()
            feedback = controller.assignment.feedback
            previous = feedback[-1].decision_id if feedback else None
            before = board(game)
            round_number = encounter.round_number
            capture_application_operation(game.audiences, advance_controller(game.session), game.catalog)
            feedback = controller.assignment.feedback
            if not feedback or feedback[-1].decision_id == previous:
                continue
            decisions += 1
            last = feedback[-1]
            after = board(game)
            names = {uuid: name for uuid, (name, _, _) in after.items()}
            action, target = describe_row(last.row_id, names)
            name, start, _ = before.get(last.actor_uuid, (last.actor_uuid[:8], None, None))
            rows.append({'seed': seed, 'round': round_number, 'actor': name, 'actor_id': last.actor_uuid[:8],
                'outcome': last.outcome.value, 'action': action, 'target': target,
                'from': start, 'to': after.get(last.actor_uuid, (None, None))[1],
                'hp': {after[uuid][0] + ' ' + uuid[:8]: [hp, after[uuid][2]] for uuid, (_, _, hp) in before.items()
                       if uuid in after and after[uuid][2] != hp},
                'decision_ms': decision_ms(game, last.decision_id)})
        standing = [entity for entity in game.session.game.entities.values() if entity.get_normal_hp() > 0]
        rows.append({'seed': seed, 'end': game.session.encounter.state.value, 'decisions': decisions,
            'round': game.session.encounter.round_number,
            'sides_standing': sorted({str(entity.faction) for entity in standing}),
            'standing': sorted(f'{entity.name} {entity.get_normal_hp()}' for entity in standing)})
    finally:
        close_session(game.session)
        reset_engine_runtime()
    return rows


def summary(rows: list[dict]) -> dict:
    decisions = [row for row in rows if 'outcome' in row]
    times = sorted(row['decision_ms'] for row in decisions if row['decision_ms'] is not None)
    falls = [row for row in decisions if row['from'] and row['to'] and row['from'][2] - row['to'][2] >= 2
             and any(key.endswith(row['actor_id']) and after < before for key, (before, after) in row['hp'].items())]
    return {'decisions': len(decisions), 'outcomes': dict(Counter(row['outcome'] for row in decisions)),
        'actions': dict(Counter(row['action'] for row in decisions).most_common(12)),
        'decision_ms_median': round(median(times), 2) if times else None,
        'decision_ms_p90': round(times[int(len(times) * .9)], 2) if times else None,
        'self_damaging_drops': len(falls), 'games': [row for row in rows if 'end' in row]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('encounter')
    parser.add_argument('--seeds', type=int, nargs='+', default=[1])
    parser.add_argument('--decisions', type=int, default=200, help='Per game')
    parser.add_argument('--output', type=Path, help='JSONL rows; the summary is printed')
    args = parser.parse_args()
    rows = [row for seed in args.seeds for row in play(args.encounter, seed, args.decisions)]
    if args.output is not None:
        args.output.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    print(json.dumps(summary(rows), indent=1))


if __name__ == '__main__':
    main()
