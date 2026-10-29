"""Fixed-world candidate memory run through native turns, seat capture and delivery.

Two human-controlled actors walk a repeating route and Dodge. Fog, Blinded and
light sources expire or are replaced through their ordinary lifetimes. There
are no rests, slot replenishment or health resets. The current worker logs and
retires each operation. The writer drains before memory samples; this is a
memory diagnostic, not a timing lane or a replay-parity qualification.
"""

import argparse
from collections import Counter
import gc
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import tracemalloc
from uuid import uuid4

from dnd.actions import Dodge, DropConcentration, Move, TraverseConnector
from dnd.conditions import Blinded
from dnd.content.characters.premades import FIGHTER_PREMADE_ID, SORCERER_PREMADE_ID
from dnd.core.base_actions import ActionEvent
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import Duration
from dnd.core.condition_types import DurationType
from dnd.core.content.encounters import (EncounterDeploymentSpec, EncounterDeploymentZone,
    EncounterRecipe, EncounterRosterMember, EncounterRosterRecipe, EncounterRosterSlot,
    FixedRosterOpeningPolicy, PremadeCharacterRosterSource, RosterControllerDefaults,
    RosterControllerKind)
from dnd.core.events import EventPhase, EventQueue
from dnd.core.gridmap import get_map
from dnd.player import application, session
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.conjuration import FogCloud, FogCloudZone
from devtools.performance.gallery_crowd import (Driver, SeatClients, deliver, initialize_clients,
    publish)
from devtools.performance.memory_owners import owner_census
from server import worker
from server.game_log_config import GAME_LOG_DIRECTORY
from server.protocol import EndTurnIntent, protocol_identity
from server.recording import close_recording, commit_records, open_recording, stage_record
from server.worker_protocol import Start


MIB = 2**20

FIXTURES = {
    'flat': dict(battlefield='battlefield.open_floor_bright',
        routes={'caster': ((6, 6, 0), (6, 7, 0)), 'fighter': ((4, 6, 0), (4, 7, 0))},
        light=(11, 8, 0), fog=(11, 11, 0), door=None),
    'xyz': dict(battlefield='battlefield.xyz_exercise',
        routes={'caster': ((17, 0, 0), (17, -1, 2)), 'fighter': ((18, 2, 2), (18, 1, 2))},
        light=(18, 3, 2), fog=(18, 3, 2), door='tower_west_2'),
}

def recipe(scene='flat'):
    fixture = FIXTURES[scene]
    battlefield = fixture['battlefield']
    slots = []
    for side, premade in (('caster', SORCERER_PREMADE_ID), ('fighter', FIGHTER_PREMADE_ID)):
        roster = EncounterRosterRecipe.create(roster_id=f'roster.memory_soak.{side}', title=side,
            members=(EncounterRosterMember(member_id='owner', display_name=side, deployment_role=side,
                source=PremadeCharacterRosterSource(premade_id=premade)),))
        slots.append(EncounterRosterSlot(roster_slot_id=side, roster=roster, faction_id=side,
            deployment_zone_id=side, controller_defaults=RosterControllerDefaults(
                controller=RosterControllerKind.HUMAN, participant_name=side)))
    deployment = EncounterDeploymentSpec.create(deployment_id='deployment.memory_soak',
        title='Fixed-world memory soak', battlefield_id=battlefield, zones=(
            EncounterDeploymentZone(zone_id='caster', ordered_slots=(fixture['routes']['caster'][0],)),
            EncounterDeploymentZone(zone_id='fighter', ordered_slots=(fixture['routes']['fighter'][0],))))
    return EncounterRecipe.create(encounter_id='encounter.memory_soak', title='Fixed-world memory soak',
        battlefield_id=battlefield, deployment=deployment, roster_slots=tuple(slots),
        opening_policy=FixedRosterOpeningPolicy(roster_slot_id='caster'))


def record_frames(recording, records):
    for seat, record in records:
        location = stage_record(recording, seat, record.cursor.sequence, record.model_dump_json().encode())
        commit_records(recording, {seat: location})


def settle(driver, recording):
    record_frames(recording, driver.pending)
    deliver(driver.clients, driver.pending)
    driver.pending.clear()
    worker.collect_between_requests()


def publish_native(driver, start):
    operation = session._operation(driver.runtime.session, start)
    updates = application.capture_application_operation(driver.runtime.audiences, operation, driver.runtime.catalog,
        retire_history=False)
    records = publish(driver.runtime, updates)
    worker.record_runtime_operation(driver.runtime, operation,
        tuple(driver.runtime.publications[seat] for seat, _ in records), None)
    driver.pending.extend(records)


def action(driver, value):
    start = EventQueue.event_cursor()
    outcome = value.apply()
    assert outcome is not None and not outcome.canceled, outcome and outcome.status_message
    result = {'action': value.name, 'phase': outcome.phase.value,
        'completed': dict(sorted(Counter(event.event_type.value for _, event in EventQueue.iter_events_since(start)
            if event.phase is EventPhase.COMPLETION).items()))}
    publish_native(driver, start)
    return result


def actors_state(driver):
    return {actor.name: {'position': actor.position, 'hp': actor.get_normal_hp(),
        'maximum_hp': actor.get_max_hp(),
        'conditions': sorted((condition.name, condition.duration.duration)
            for condition in actor.active_conditions.values())}
        for actor in driver.runtime.session.game.entities.values()}


def run(directory, warmup, rounds, scene='flat'):
    fixture = FIXTURES[scene]
    recording = open_recording(directory / 'recording', ('caster', 'fighter'), 1024 * MIB)
    runtime = None
    try:
        # Same collection policy as a fresh worker process; no extra per-round GC.
        protocol_identity()
        gc.collect()
        gc.freeze()
        gc.disable()
        runtime, reply, records = worker.start(Start(game_id='memory-soak', game_epoch=uuid4(),
            audience_ids={seat: uuid4() for seat in ('caster', 'fighter')}, encounter_id=None,
            recipe=recipe(scene), assignments=None, test_seed=7))
        clients = SeatClients('faction', {'caster': 'caster', 'fighter': 'fighter'})
        driver = Driver(runtime, clients)
        record_frames(recording, tuple((publication.seat_id, record)
            for publication, record in zip(reply.publications, records, strict=True)))
        initialize_clients(clients, reply.publications, records)
        del reply, records
        settle(driver, recording)
        assert runtime.game_log is not None
        runtime.game_log.batches.join()
        grid = get_map()
        actors = {actor.name: actor for actor in runtime.session.game.entities.values()}
        caster = actors['caster']
        light = zone = old_blind = None
        tracemalloc.start(1)
        started = perf_counter()
        with (directory / 'rounds.jsonl').open('w') as output:
            for number in range(1, warmup + rounds + 1):
                round_started = perf_counter()
                outcomes = []
                for expected in ('caster', 'fighter'):
                    seat, identity = driver.input_seat()
                    settle(driver, recording)
                    actor = runtime.session.game.entities[identity]
                    assert actor.name == expected, (number, expected, actor.name)
                    if expected == 'caster':
                        if number == 3:
                            assert 'Concentrating' in caster.active_conditions
                            outcomes.append(action(driver, DropConcentration(
                                source_entity_uuid=identity, use_register=False)))
                            settle(driver, recording)
                            assert 'Concentrating' not in caster.active_conditions
                        start = EventQueue.event_cursor()
                        if light is not None:
                            grid.remove_light_source(light)
                        if zone is not None:
                            assert not grid.has_spatial_condition(zone.uuid)
                        light = grid.add_light_source(fixture['light'], 5, 10, appearance='torch')
                        if fixture['door'] is not None:
                            door = BaseBlock.get(runtime.session.battlefield.object_uuids[fixture['door']])
                            door.close() if number % 2 else door.open()
                        if number >= 3:
                            zone = FogCloudZone(source_entity_uuid=identity, position=fixture['fog'],
                                duration=Duration(duration=1, duration_type=DurationType.ROUNDS))
                            cause = ActionEvent(source_entity_uuid=identity,
                                phase=EventPhase.EXECUTION, name='Environmental fog refresh')
                            result = zone.activate(parent_event=cause)
                            assert result is not None and not result.canceled
                            cause.phase_to(EventPhase.COMPLETION)
                            del result, cause
                        publish_native(driver, start)
                        settle(driver, recording)
                    else:
                        assert 'Dodging' not in actor.active_conditions
                        if number % 3 == 1:
                            if old_blind is not None:
                                assert old_blind not in actor.active_conditions_by_uuid
                            start = EventQueue.event_cursor()
                            blind = Blinded(source_entity_uuid=identity, target_entity_uuid=identity,
                                duration=Duration(duration=2, duration_type=DurationType.ROUNDS))
                            old_blind = blind.uuid
                            actor.add_condition(blind, check_save_throw=False)
                            del blind
                            publish_native(driver, start)
                            settle(driver, recording)
                    destination = fixture['routes'][expected][number % 2]
                    if scene == 'xyz' and expected == 'caster':
                        traversal = next(form for form in TraverseConnector(
                            source_entity_uuid=identity, template=True, use_register=False).discovery_forms(
                                actor.action_scan(subjective=True))
                            if form.connector_traversal.command.destination_position == destination)
                        outcomes.append(action(driver, traversal))
                    else:
                        outcomes.append(action(driver, Move(source_entity_uuid=identity,
                            end_position=destination, use_register=False)))
                    settle(driver, recording)
                    if expected == 'caster' and number == 1:
                        outcomes.append(action(driver, FogCloud(source_entity_uuid=identity,
                            end_position=fixture['fog'], cast_at_level=1, use_register=False)))
                    else:
                        outcomes.append(action(driver, Dodge(source_entity_uuid=identity, use_register=False)))
                    settle(driver, recording)
                    driver.command(seat, identity, EndTurnIntent())
                    settle(driver, recording)
                assert len(runtime.session.game.entities) == 2
                # Memory-only normalization: never used for latency qualification.
                runtime.game_log.batches.join()
                census = owner_census(driver, recording)
                row = {'round': number, 'measured': number > warmup,
                    'round_ms': (perf_counter() - round_started) * 1000,
                    'actors': actors_state(driver), 'outcomes': outcomes, 'owners': census,
                    'rss_bytes': int(Path('/proc/self/statm').read_text().split()[1]) * os.sysconf('SC_PAGE_SIZE')}
                output.write(json.dumps(row) + '\n')
                output.flush()
                print(json.dumps({'round': number, 'traced_live_mib': census['traced_live_bytes'] / MIB,
                    'events': census['queue']['events']['entries'],
                    'retained_start': census['queue']['retained_start'],
                    'pending_lineages': len(census['queue']['unfinished_lineages']),
                    'retired_index_entries': sum(census['queue']['retired_index_entries'].values())}), flush=True)
                del census, row, outcomes
        worker.finish_runtime_log(runtime)
        return perf_counter() - started
    finally:
        tracemalloc.stop()
        if runtime is not None:
            session.close_session(runtime.session)
            writer = runtime.game_log
            if writer is not None:
                (directory / 'logging.json').write_text(json.dumps({'path': str(writer.path),
                    'finished': writer.finished.is_set(), 'first_lost_batch': writer.first_lost_batch,
                    'failure': writer.failure, 'has_end': writer.end is not None,
                    'disk_bytes': writer.path.stat().st_size if writer.path.exists() else None,
                    'complete': writer.finished.is_set() and writer.end is not None
                        and writer.first_lost_batch is None and writer.failure is None}, indent=2) + '\n')
        reset_engine_runtime()
        close_recording(recording)
        gc.unfreeze()
        gc.enable()


def phase_owner_counts(owners):
    counts = {f'queue.{key}': owners['queue'][key]['entries'] for key in (
        'events', 'uuid', 'indexes', 'lineage', 'children', 'type', 'phase', 'source', 'target',
        'presentations', 'contained_grants', 'handlers', 'handler_order', 'handler_triggers',
        'handler_simple_triggers', 'handler_sources', 'spatial_handlers', 'spatial_handler_sources',
        'handler_positions', 'spatial_handler_positions')}
    counts.update({f'queue.{key}.references': owners['queue'][key]['references'] for key in (
        'lineage', 'children', 'type', 'phase', 'source', 'target', 'handler_triggers',
        'handler_simple_triggers', 'handler_sources', 'spatial_handler_sources', 'spatial_handler_positions')})
    counts.update({f'registry.{group}.{kind}': value['count']
        for group, values in owners['registries'].items() for kind, value in values['types'].items()})
    counts.update({f'event_family.{kind}': value for kind, value in owners['event_families'].items()})
    counts.update({f'projection.shared.{key}': value['entries']
        for key, value in owners['projection_shared'].items()})
    counts.update({f'projection.{seat}.{key}': value['entries']
        for seat, values in owners['projection_seats'].items() for key, value in values.items()})
    counts.update({f'capture.{key}': owners['capture'][key]['entries']
        for key in ('root_of', 'trees', 'pending', 'latest_records')})
    counts.update({f'lights.{key}': value for key, value in owners['lights'].items()})
    counts.update({f'harness.{key}': owners['harness'][key] for key in ('clients', 'pending', 'setup_rows')})
    counts.update({f'client.{seat}.{key}': value['entries']
        for seat, values in owners['clients'].items() for key, value in values.items()})
    counts.update({f'ai.{seat}.{key}': value['entries']
        for seat, values in owners['ai'].items() for key, value in values.items()})
    counts.update({f'discovery.{key}': value for key, value in owners['discovery'].items()})
    counts.update({f'game.{key}': owners['game'][key] for key in ('actors', 'active_conditions')})
    counts['game.combat_log'] = owners['game']['combat_log']['entries']
    if owners['game']['committed_summon_casts'] is not None:
        counts['game.committed_summon_casts'] = owners['game']['committed_summon_casts']['entries']
    counts.update({f'spool.{seat}.metadata_bytes': value['metadata_shallow_bytes']
        for seat, value in owners['host_recording'].items()})
    counts.update({f'spool.{seat}.pending_records': value['assigned_record_count'] - value['record_count']
        for seat, value in owners['host_recording'].items()})
    counts.update({f'spool.{seat}.pending_bytes': value['assigned_bytes'] - value['disk_bytes']
        for seat, value in owners['host_recording'].items()})
    counts.update({f'spool.writer.{key}': value for key, value in owners['host_recording_writer'].items()
        if key != 'failure'})
    counts.update({f'log.{key}': owners['game_log'][key]
        for key in ('queued_batches', 'unfinished_writes', 'in_flight_writes', 'queued_versions',
            'queued_objective_logs', 'queued_bytes', 'queue_container_bytes')})
    return counts


def summarize(directory, warmup, elapsed):
    count = sx = sy = sxx = sxy = 0
    first = last = None
    phases, world_changes, owner_changes = {}, {}, {}
    comparisons = 0
    invalid_indexes, pending_seen, logging_failures, spool_failures = {}, {}, {}, {}
    discovery_failures = {}
    with (directory / 'rounds.jsonl').open() as source:
        for line in source:
            row = json.loads(line)
            if row['round'] <= warmup:
                continue
            owners = row['owners']
            counts = phase_owner_counts(owners)
            for key, value in owners['queue']['retired_index_entries'].items():
                if value:
                    invalid_indexes[f'{row["round"]}.{key}'] = value
            for pending in owners['queue']['unfinished_lineages']:
                identity = pending['lineage']
                pending_seen.setdefault(identity, {'first_round': row['round']})
                pending_seen[identity].update(pending, last_round=row['round'])
            if owners['game_log']['failure'] is not None:
                logging_failures[str(row['round'])] = owners['game_log']['failure']
            if owners['host_recording_writer']['failure'] is not None:
                spool_failures[str(row['round'])] = owners['host_recording_writer']['failure']
            if owners['discovery']['inactive_seat_generations'] or owners['discovery']['inactive_current_seat']:
                discovery_failures[str(row['round'])] = owners['discovery']
            phase = row['round'] % 6
            comparisons += int(phase in phases)
            reference = phases.setdefault(phase, (row['actors'], counts))
            if row['actors'] != reference[0]:
                world_changes[str(row['round'])] = row['actors']
            for key in counts.keys() | reference[1].keys():
                if counts.get(key, 0) != reference[1].get(key, 0):
                    owner_changes[f'{row["round"] % 6}.{key}'] = {
                        'first': reference[1].get(key, 0), 'last': counts.get(key, 0), 'round': row['round']}
            x, y = row['round'], owners['traced_live_bytes']
            point = {'round': x, 'traced_live_bytes': y, 'rss_bytes': row['rss_bytes'],
                'events': owners['queue']['events']['entries']}
            if first is None:
                first = point
            last = point
            count += 1
            sx += x
            sy += y
            sxx += x*x
            sxy += x*y
    slope = (count*sxy - sx*sy) / (count*sxx - sx*sx) if count > 1 else 0
    logging = json.loads((directory / 'logging.json').read_text())
    stable = not world_changes and not owner_changes and not invalid_indexes
    result = {'measured_rounds': count, 'warmup_rounds': warmup, 'instrumented_seconds': elapsed,
        'traced_slope_mib_per_round': slope / MIB, 'budget_mib_per_round': 1,
        'within_retirement_budget': slope <= MIB,
        'matching_phase_comparisons': comparisons,
        'matching_phase_world_stable': not world_changes if comparisons else None, 'world_changes': world_changes,
        'matching_phase_owner_counts_stable': not owner_changes if comparisons else None, 'owner_changes': owner_changes,
        'retired_indexes_clean': not invalid_indexes, 'retired_index_entries': invalid_indexes,
        'pending_lineages': list(pending_seen.values()), 'logging': logging, 'logging_failures': logging_failures,
        'spool_failures': spool_failures,
        'discovery_failures': discovery_failures,
        'memory_gate_passed': count >= 50 and stable and slope <= MIB and logging['complete']
            and not logging_failures and not spool_failures and not discovery_failures,
        'phase_comparison': 'round modulo 6: two-position route and three-round Blinded cycle',
        'first': first, 'last': last,
        'scope': 'Current candidate with logging and operation retirement enabled. Log queue drains before each '
            'memory sample; per-round times include that diagnostic wait and are not latency evidence. '
            'Direct worker plus real delivery spool; no Host archive task. Replay parity is a separate gate.'}
    (directory / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    assert not world_changes, world_changes
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--warmup', type=int, default=5)
    parser.add_argument('--rounds', type=int, default=50)
    parser.add_argument('--scene', choices=tuple(FIXTURES), default='flat')
    args = parser.parse_args()
    if args.warmup < 3 or args.rounds < 1:
        parser.error('Use at least three warmup rounds and one measured round')
    args.output.mkdir(parents=True, exist_ok=False)
    source_root = Path(__file__).resolve().parents[2]
    repository = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=source_root,
        text=True, capture_output=True)
    is_checkout = repository.returncode == 0 and Path(repository.stdout.strip()).resolve() == source_root
    revision = (subprocess.check_output(['git', 'describe', '--always', '--dirty'],
        cwd=source_root, text=True).strip() if is_checkout else None)
    (args.output / 'run.json').write_text(json.dumps({'warmup_rounds': args.warmup,
        'measured_rounds': args.rounds, 'native_seed': 7, 'identities': 'fresh UUIDs',
        'python_hash_seed': os.environ.get('PYTHONHASHSEED'), 'python': sys.version,
        'executable': sys.executable, 'command': sys.argv, 'source': str(Path(__file__).resolve()),
        'source_revision': revision,
        'source_provenance': 'working checkout' if is_checkout else 'source copy; snapshot provenance belongs to its creator',
        'mode': 'candidate', 'scene': args.scene, 'fixture': FIXTURES[args.scene],
        'logging': 'on', 'retirement': 'worker operation boundary',
        'game_log_directory': str(GAME_LOG_DIRECTORY),
        'writer_drain': 'batches.join at startup and before each round memory census; memory diagnostic only',
        'trace': 'one frame; starts after startup; includes clients, host spool and diagnostic harness',
        'collection': 'worker request collection and freeze; no extra per-round collection',
        'timing': 'instrumented diagnostic only; not a latency qualification'}, indent=2) + '\n')
    elapsed = run(args.output, args.warmup, args.rounds, args.scene)
    summary = summarize(args.output, args.warmup, elapsed)
    print(json.dumps({key: value for key, value in summary.items()
        if key not in ('world_changes', 'owner_changes')}), flush=True)
    if (not summary['logging']['complete'] or not summary['retired_indexes_clean']
            or (args.rounds >= 50 and not summary['memory_gate_passed'])):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
