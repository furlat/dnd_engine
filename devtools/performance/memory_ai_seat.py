"""Measure a shadow AI seat beside the current AI, without changing its policy.

Each operation is captured independently for external seats and for the same
seats plus AI audiences. The extra capture cost and the AI's in-memory fold are
reported separately. These paired captures share native history, not projection
state. They alternate order to expose cache/order noise. No AI bytes are encoded.

The optional --with-sheets lane publishes sheets for AI actors through the
existing publisher; it changes that lane's event stream and is reported as such.
Policy reads, deferred turn starts and summon control changes are not measured.
"""

import argparse
from dataclasses import replace
from functools import partial
import json
import os
from pathlib import Path
import sys
from time import perf_counter

from dnd.ai.runtime import knowledge_system
from dnd.player import application, session
from dnd.player.audience import PlayerAudience
from dnd.player.reduction import reduce_initialization, reduce_operation
from devtools.performance import gallery_crowd as gallery
from server import worker


CASES = ('caster_steps', 'spirit_guardians_walk', 'ice_storm', 'circle_of_death',
    'fireball', 'sleet_storm', 'long_game')


def ai_audiences(native_session):
    return {f'memory_ai_{index}': PlayerAudience(controller.controlled_entity_uuids,
        controller.controlled_entity_uuids)
        for index, controller in enumerate(native_session.ai_controllers)}


def run(args):
    original_capture = application.capture_application_operation
    original_worker_capture = worker.capture_application_operation
    original_advance = knowledge_system._advance
    original_sheets = session.publish_sheets
    knowledge = {'ms': 0.0, 'calls': 0}
    rows = []
    phase = 'setup'
    driver = None
    report = {'case': args.case, 'seats': args.seats, 'with_ai_sheets': args.with_sheets,
        'python': sys.version, 'command': sys.argv, 'status': 'running',
        'source': str(Path(__file__).resolve()), 'python_hash_seed': os.environ.get('PYTHONHASHSEED'),
        'scope': 'Paired projection cost estimate beside unchanged AI. No AI byte encoding, '
            'policy input migration, deferred turn start or summon ownership migration.'}

    def timed_advance(value):
        started = perf_counter()
        try:
            return original_advance(value)
        finally:
            knowledge['ms'] += (perf_counter() - started) * 1000
            knowledge['calls'] += 1

    def publish_sheets_with_ai(value):
        original_sheets(replace(value, seats={**value.seats, **ai_audiences(value)}))

    knowledge_system._advance = timed_advance
    if args.with_sheets:
        session.publish_sheets = publish_sheets_with_ai
    try:
        godmode, case, *variant = gallery.CASES[args.case]
        options = {**(variant[0] if variant else {}), 'blue_ai': True}
        if args.case == 'long_game':
            case = gallery.long_game_case(args.turns)
        driver, report['startup_ms'] = gallery.begin_world(godmode, options, args.seats)
        report['startup_ai_knowledge'] = dict(knowledge)
        runtime = driver.runtime
        audiences = ai_audiences(runtime.session)
        assert audiences, 'This probe requires an AI-controlled side'
        started = perf_counter()
        shadow, initializations = application.initialize_audiences(
            replace(runtime.session, seats={**runtime.session.seats, **audiences}), runtime.catalog)
        report['shadow_initialization_ms'] = (perf_counter() - started) * 1000
        started = perf_counter()
        states = {seat: reduce_initialization(initializations[seat],
            content_additions=application.seat_content(shadow[seat])) for seat in audiences}
        report['ai_initial_fold_ms'] = (perf_counter() - started) * 1000
        report['ai_seats'] = {seat: {'members': len(audience.controlled),
            'initial_hud_sheets': len(states[seat].hud_snapshot.sheets)
                if states[seat].hud_snapshot is not None else 0}
            for seat, audience in audiences.items()}
        del initializations
        previous_knowledge_ms = knowledge['ms']

        def capture(runtimes, operation, catalog):
            nonlocal previous_knowledge_ms
            timings, results = {}, {}
            order = ('external', 'augmented') if len(rows) % 2 == 0 else ('augmented', 'external')
            for lane in order:
                started = perf_counter()
                results[lane] = original_capture(runtimes if lane == 'external' else shadow, operation, catalog)
                timings[lane] = (perf_counter() - started) * 1000
            started = perf_counter()
            for seat in audiences:
                states[seat] = reduce_operation(states[seat], results['augmented'][seat])
            fold_ms = (perf_counter() - started) * 1000
            rows.append({'phase': phase, 'start_cursor': operation.start_cursor,
                'end_cursor': operation.end_cursor, 'first_lane': order[0],
                'root_types': [event.event_type.value for event in operation.roots],
                'ai_knowledge_since_previous_capture_ms': knowledge['ms'] - previous_knowledge_ms,
                'external_capture_ms': timings['external'], 'augmented_capture_ms': timings['augmented'],
                'ai_fold_ms': fold_ms,
                'incremental_ai_seat_ms': timings['augmented'] - timings['external'] + fold_ms})
            previous_knowledge_ms = knowledge['ms']
            return results['external']

        application.capture_application_operation = capture
        worker.capture_application_operation = capture
        caster, report['setup'], report['setup_ms'] = gallery.prepare_published(driver)
        phase = 'case'
        knowledge_before = dict(knowledge)
        operations = case(runtime, driver, 'ordinary', caster)
        gallery.receive_pending(driver)
        report['case_ai_knowledge'] = {key: knowledge[key] - knowledge_before[key] for key in knowledge}
        report['case_capture_totals'] = {key: sum(row[key] for row in rows if row['phase'] == 'case')
            for key in ('external_capture_ms', 'augmented_capture_ms', 'ai_fold_ms', 'incremental_ai_seat_ms')}
        report['case_capture_calls'] = sum(row['phase'] == 'case' for row in rows)
        report['operation_kinds'] = [row['kind'] for row in operations]
        report['final_ai_hud_sheets'] = {seat: len(state.hud_snapshot.sheets)
            if state.hud_snapshot is not None else 0 for seat, state in states.items()}
        report['captures'] = rows
        report['status'] = 'passed'
    except BaseException as error:
        report.update(status='failed', error_type=type(error).__name__, error=str(error))
        raise
    finally:
        application.capture_application_operation = original_capture
        worker.capture_application_operation = original_worker_capture
        knowledge_system._advance = original_advance
        session.publish_sheets = original_sheets
        if driver is not None:
            session.close_session(driver.runtime.session)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps({key: value for key, value in report.items() if key != 'captures'}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--seats', choices=('faction', 'character'), default='faction')
    parser.add_argument('--turns', type=int, default=50)
    parser.add_argument('--with-sheets', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    worker.main = partial(run, args)
    worker.run_process()


if __name__ == '__main__':
    main()
