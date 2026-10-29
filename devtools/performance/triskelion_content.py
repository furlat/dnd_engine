"""Fixed B6 content-cost probe: Move, Choices and one ordinary door.

Run from the source being compared, with its normal uv environment:
    uv run --no-sync python -m devtools.performance.triskelion_content --output PATH

Three serial repetitions of sparse, visible-100 and remote-100 scenes run in
fresh production worker runtimes. Keep this baseline fixture unchanged when
adding content; a candidate-specific fixture belongs in a separate case.
"""

import argparse
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from devtools.performance.gallery_crowd import publish
from dnd.actions import Move
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_directional_door
from dnd.core.content.encounters import (
    EncounterDeploymentSpec, EncounterDeploymentZone, EncounterRecipe,
    EncounterRosterMember, EncounterRosterRecipe, EncounterRosterSlot,
    FixedRosterOpeningPolicy, PremadeCharacterRosterSource,
    RosterControllerDefaults, RosterControllerKind,
)
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.items.environment import CloseDirectionalDoorAction, OpenDirectionalDoorAction
from dnd.player import application, session
from dnd.types.world import CardinalDirection, LightLevel
from dnd.world_authoring import set_world_tile_base_light
from server import worker
from server.game_log_config import game_code_revision
from server.game_log_writer import close_game_log
from server.protocol import ChoicesRequest
from server.worker_protocol import Advance, Choices, Start


CASES = ('sparse', 'visible-100', 'remote-100')
BATTLEFIELD = 'battlefield.weather_review'
ACTOR_POSITION = (12, 12, 0)
MOVE_DESTINATION = (12, 13, 0)
VISIBLE_POSITIONS = tuple((x, y, 0) for x in range(4, 14) for y in range(7, 17)
    if (x, y, 0) not in (ACTOR_POSITION, MOVE_DESTINATION, (13, 13, 0), (13, 14, 0))) + ((14, 7, 0), (14, 8, 0), (14, 9, 0), (14, 10, 0))
REMOTE_POSITIONS = tuple((x, y, 0) for x in range(100, 110) for y in range(100, 110))


def clock():
    return time.perf_counter(), time.process_time()


def elapsed(before, after):
    return {'wall_ms': (after[0] - before[0]) * 1000,
            'process_cpu_ms': (after[1] - before[1]) * 1000}


def recipe():
    slots = []
    zones = []
    for identity, position in (('party', ACTOR_POSITION), ('opponent', (26, 26, 0))):
        roster = EncounterRosterRecipe.create(roster_id=f'probe.{identity}', title=identity,
            members=(EncounterRosterMember(member_id='fighter', display_name=identity,
                deployment_role='fighter', source=PremadeCharacterRosterSource(
                    premade_id='hero.fighter_l5_shield_torch')),))
        slots.append(EncounterRosterSlot(roster_slot_id=identity, roster=roster,
            faction_id=identity, deployment_zone_id=identity,
            controller_defaults=RosterControllerDefaults(
                controller=RosterControllerKind.HUMAN, participant_name=identity)))
        zones.append(EncounterDeploymentZone(zone_id=identity, ordered_slots=(position,)))
    return EncounterRecipe.create(encounter_id='probe.triskelion_content',
        title='Triskelion content cost', roster_slots=tuple(slots), battlefield_id=BATTLEFIELD,
        deployment=EncounterDeploymentSpec.create(deployment_id='probe.triskelion_content',
            title='Content cost positions', battlefield_id=BATTLEFIELD, zones=tuple(zones)),
        opening_policy=FixedRosterOpeningPolicy(roster_slot_id='party'))


def finish_operation(runtime, cursor):
    """The existing Gallery/replay diagnostic path, with actual wire records."""
    marks = [clock()]
    operation = session._operation(runtime.session, cursor)
    marks.append(clock())
    updates = application.capture_application_operation(runtime.audiences, operation,
        runtime.catalog, retire_history=False)
    records = publish(runtime, updates)
    marks.append(clock())
    worker.record_runtime_operation(runtime, operation,
        tuple(runtime.publications[seat] for seat, _ in records), None)
    marks.append(clock())
    sizes = {seat: len(worker.response_bytes(runtime.session, record)) for seat, record in records}
    marks.append(clock())
    return {
        'operation_capture': elapsed(marks[0], marks[1]),
        'seat_publication': elapsed(marks[1], marks[2]),
        'log_prepare_encode_enqueue_retire': elapsed(marks[2], marks[3]),
        'seat_encoding': elapsed(marks[3], marks[4]),
        'event_versions': operation.end_cursor - cursor,
        'seat_bytes': sizes,
    }


def measured_action(runtime, name, factory):
    cursor = EventQueue.event_cursor()
    started = clock()
    action = factory()
    constructed = clock()
    outcome = action.apply()
    runtime.session.encounter.check_deaths()
    native_done = clock()
    row = finish_operation(runtime, cursor)
    finished = clock()
    assert outcome is not None and not outcome.canceled and outcome.phase.value == 'completion', name
    row.update(kind=name, construction=elapsed(started, constructed),
        native=elapsed(constructed, native_done), total=elapsed(started, finished))
    collected = clock()
    worker.collect_between_requests()
    row['between_requests_gc'] = elapsed(collected, clock())
    return row


def measured_choices(runtime, actor, name):
    request = Choices(seat_id='party', request=ChoicesRequest(actor_uuid=actor.uuid,
        state_revision=runtime.publications['party'].state_revision,
        force_attack=False, correlation_id=uuid4()))
    cursor = EventQueue.event_cursor()
    started = clock()
    reply, records, response = worker.dispatch(runtime, request)
    discovered = clock()
    assert reply.rejection is None and reply.query_error is None and response is not None
    assert not records and EventQueue.event_cursor() == cursor
    size = len(worker.response_bytes(runtime.session, response))
    encoded = clock()
    assert response.choices.entity_uuid == actor.uuid and response.choices.position_actions
    row = {'kind': name, 'discovery_and_response': elapsed(started, discovered),
        'seat_encoding': elapsed(discovered, encoded), 'total': elapsed(started, encoded),
        'response_bytes': size, 'discovery_generation': response.choices.discovery_generation}
    worker.collect_between_requests()
    row['between_requests_gc'] = elapsed(encoded, clock())
    return row


def prepare_scene(runtime, case):
    for _ in range(8):
        if not worker.needs_advance(runtime.session):
            break
        reply, records, _ = worker.dispatch(runtime, Advance())
        assert reply.rejection is None and reply.query_error is None
        for record in records:
            worker.response_bytes(runtime.session, record)
        worker.collect_between_requests()
    actor_uuid = runtime.publications['party'].boundary.input_actor_uuid
    assert actor_uuid is not None
    actor = runtime.session.game.entities[actor_uuid]
    assert actor.position == ACTOR_POSITION
    cursor = EventQueue.event_cursor()
    # Identical remote support in all scenes: only prop population changes.
    get_map().create_rectangle(100, 100, 10, 10, z=0)
    for position in VISIBLE_POSITIONS:
        set_world_tile_base_light(position, level=LightLevel.BRIGHT_LIGHT, author_uuid=actor.uuid)
    door = build_directional_door(display_name='Probe door')
    door.place_on_grid(MOVE_DESTINATION, boundary_direction=CardinalDirection.EAST)
    positions = VISIBLE_POSITIONS if case == 'visible-100' else REMOTE_POSITIONS if case == 'remote-100' else ()
    identities = set()
    for position in positions:
        prop = build_authored_item('environment.furniture.work_stool', actor.uuid)
        prop.place_on_grid(position)
        identities.add(prop.uuid)
    for entity in runtime.session.game.entities.values():
        entity.update_entity_senses()
    seen = {identity for identity, contact in actor.senses.objects.items() if contact.visual}
    assert len(identities) == (0 if case == 'sparse' else 100)
    assert len(identities & seen) == (100 if case == 'visible-100' else 0), (case, sorted(get_map().get_object_placement(identity).position for identity in identities - seen))
    if case == 'remote-100':
        assert all(identities.isdisjoint(entity.senses.objects)
            for entity in runtime.session.game.entities.values())
    publication = finish_operation(runtime, cursor)
    worker.collect_between_requests()
    return actor, door, {'props': len(identities), 'props_visible_to_actor': len(identities & seen),
        'prop_positions': positions, 'publication': publication}


def sample(args):
    report = {'status': 'running', 'fixture_version': 1, 'case': args.case,
        'source': str(Path(__file__).resolve().parents[2]), 'revision': game_code_revision(),
        'python': sys.version, 'executable': sys.executable, 'operations': []}
    runtime = None
    started = clock()
    try:
        runtime, reply, initial = worker.start(Start(game_id='triskelion-content-probe',
            game_epoch=uuid4(), audience_ids={seat: uuid4() for seat in ('party', 'opponent')},
            test_seed=0, encounter_id=None, recipe=recipe(), assignments=None))
        assert reply.rejection is None
        report['initial_bytes'] = [len(worker.response_bytes(runtime.session, record)) for record in initial]
        worker.collect_between_requests()
        report['startup'] = elapsed(started, clock())
        setup_start = clock()
        actor, door, report['scene'] = prepare_scene(runtime, args.case)
        report['setup'] = elapsed(setup_start, clock())
        rows = report['operations']
        rows.append(measured_choices(runtime, actor, 'choices_cold'))
        rows.append(measured_choices(runtime, actor, 'choices_warm'))
        assert rows[0]['discovery_generation'] == rows[1]['discovery_generation']
        rows.append(measured_action(runtime, 'move', partial(Move,
            source_entity_uuid=actor.uuid, end_position=MOVE_DESTINATION, use_register=False)))
        assert actor.position == MOVE_DESTINATION
        rows.append(measured_choices(runtime, actor, 'choices_after_move'))
        assert rows[-1]['discovery_generation'] != rows[0]['discovery_generation']
        for name, action_type, expected_open in (
                ('open_door', OpenDirectionalDoorAction, True),
                ('close_door', CloseDirectionalDoorAction, False)):
            rows.append(measured_action(runtime, name, partial(action_type,
                source_entity_uuid=actor.uuid, source_item_uuid=door.uuid, use_register=False)))
            assert door.is_open is expected_open
        drain_start = clock()
        worker.finish_runtime_log(runtime)
        close_game_log(runtime.game_log)
        report['log_finish_and_drain'] = elapsed(drain_start, clock())
        writer = runtime.game_log
        assert writer.end is not None and writer.first_lost_batch is None and writer.failure is None
        report['game_log'] = {'path': str(writer.path), 'bytes': writer.path.stat().st_size,
            'batches': runtime.log_batch, 'complete': True}
        report['status'] = 'passed'
    except BaseException as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        if runtime is not None:
            session.close_session(runtime.session)
        report['whole_fixture'] = elapsed(started, clock())
        args.output.write_text(json.dumps(report, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=CASES)
    parser.add_argument('--sample', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.sample:
        if args.case is None:
            parser.error('--sample requires --case')
        worker.main = partial(sample, args)
        worker.run_process()
        return
    reports = []
    for repetition in range(1, 4):
        for case in (args.case,) if args.case else CASES:
            output = args.output.with_name(f'{args.output.stem}.{case}.{repetition}.json')
            environment = dict(os.environ, PYTHONHASHSEED='0',
                DND_GAME_LOG_DIRECTORY=str(args.output.parent / f'{args.output.stem}-logs'))
            subprocess.run([sys.executable, '-m', 'devtools.performance.triskelion_content',
                '--sample', '--case', case, '--output', str(output)], env=environment, check=True)
            reports.append({'repetition': repetition, **json.loads(output.read_text())})
            print(json.dumps({'case': case, 'repetition': repetition, 'report': str(output)}), flush=True)
    args.output.write_text(json.dumps({'fixture_version': 1, 'repetitions': 3,
        'scope': 'Fixed baseline. Imports and worker bootstrap excluded; whole fixture includes '
            'setup, operations, between-request GC, final log encoding, writer drain and teardown.',
        'phase_notes': 'Process CPU includes all threads. Asynchronous compression/I/O can fall '
            'in any phase; whole_fixture captures it through drain. Log phase includes interval '
            'preparation, synchronous encoding/enqueue and retirement. Choices has no publication '
            'or objective log batch. Request totals exclude between-request GC.',
        'samples': reports}, indent=2) + '\n')


if __name__ == '__main__':
    main()
