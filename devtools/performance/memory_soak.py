"""Fixed-world memory baseline through native turns, seat capture and delivery.

Two human-controlled actors walk a repeating route and Dodge. Fog, Blinded and
light sources expire or are replaced through their ordinary lifetimes. There
are no rests, slot replenishment, health resets or history pruning. This is a
memory diagnostic, not a timing lane or a gameplay-parity qualification.
"""

import argparse
from collections import Counter
import gc
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import tracemalloc
from uuid import uuid4

from dnd.actions import Dodge, DropConcentration, Move
from dnd.conditions import Blinded
from dnd.content.characters.premades import FIGHTER_PREMADE_ID, SORCERER_PREMADE_ID
from dnd.core.base_actions import ActionEvent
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
from server.protocol import EndTurnIntent, protocol_identity
from server.recording import close_recording, commit_records, open_recording, stage_record
from server.worker_protocol import Start


MIB = 2**20


def recipe():
    battlefield = 'battlefield.open_floor_bright'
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
            EncounterDeploymentZone(zone_id='caster', ordered_slots=((6, 6),)),
            EncounterDeploymentZone(zone_id='fighter', ordered_slots=((4, 6),))))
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
    updates = application.capture_application_operation(driver.runtime.audiences, operation, driver.runtime.catalog)
    driver.pending.extend(publish(driver.runtime, updates))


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


def run(directory, warmup, rounds):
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
            recipe=recipe(), assignments=None, test_seed=7))
        clients = SeatClients('faction', {'caster': 'caster', 'fighter': 'fighter'})
        driver = Driver(runtime, clients)
        record_frames(recording, tuple((publication.seat_id, record)
            for publication, record in zip(reply.publications, records, strict=True)))
        initialize_clients(clients, reply.publications, records)
        del reply, records
        settle(driver, recording)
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
                        light = grid.add_light_source((11, 8), 5, 10, appearance='torch')
                        if number >= 3:
                            zone = FogCloudZone(source_entity_uuid=identity, position=(11, 11),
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
                    destination = (6 if expected == 'caster' else 4, 7 if number % 2 else 6)
                    outcomes.append(action(driver, Move(source_entity_uuid=identity,
                        end_position=destination, use_register=False)))
                    settle(driver, recording)
                    if expected == 'caster' and number == 1:
                        outcomes.append(action(driver, FogCloud(source_entity_uuid=identity,
                            end_position=(11, 11), cast_at_level=1, use_register=False)))
                    else:
                        outcomes.append(action(driver, Dodge(source_entity_uuid=identity, use_register=False)))
                    settle(driver, recording)
                    driver.command(seat, identity, EndTurnIntent())
                    settle(driver, recording)
                assert len(runtime.session.game.entities) == 2
                census = owner_census(driver, recording)
                row = {'round': number, 'measured': number > warmup,
                    'round_ms': (perf_counter() - round_started) * 1000,
                    'actors': actors_state(driver), 'outcomes': outcomes, 'owners': census,
                    'rss_bytes': int(Path('/proc/self/statm').read_text().split()[1]) * os.sysconf('SC_PAGE_SIZE')}
                output.write(json.dumps(row) + '\n')
                output.flush()
                print(json.dumps({'round': number, 'traced_live_mib': census['traced_live_bytes'] / MIB,
                    'events': census['queue']['events']['entries']}), flush=True)
                del census, row, outcomes
        return perf_counter() - started
    finally:
        tracemalloc.stop()
        if runtime is not None:
            session.close_session(runtime.session)
        reset_engine_runtime()
        close_recording(recording)
        gc.unfreeze()
        gc.enable()


def summarize(directory, warmup, elapsed):
    count = sx = sy = sxx = sxy = 0
    first = last = None
    phases, world_changes, owner_changes = {}, {}, {}
    with (directory / 'rounds.jsonl').open() as source:
        for line in source:
            row = json.loads(line)
            if row['round'] <= warmup:
                continue
            owners = row['owners']
            counts = {f'queue.{key}': value['entries'] for key, value in owners['queue'].items()
                if key != 'source_cursor'}
            counts.update({f'registry.{group}.{kind}': value['count']
                for group, values in owners['registries'].items() for kind, value in values['types'].items()})
            reference = phases.setdefault(row['round'] % 6, (row['actors'], counts))
            if row['actors'] != reference[0]:
                world_changes[str(row['round'])] = row['actors']
            for key in counts.keys() | reference[1].keys():
                if counts.get(key, 0) != reference[1].get(key, 0):
                    owner_changes[key] = {'first': reference[1].get(key, 0), 'last': counts.get(key, 0)}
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
    result = {'measured_rounds': count, 'warmup_rounds': warmup, 'instrumented_seconds': elapsed,
        'traced_slope_mib_per_round': slope / MIB, 'budget_mib_per_round': 1,
        'within_future_retirement_budget': slope <= MIB,
        'matching_phase_world_stable': not world_changes, 'world_changes': world_changes,
        'matching_phase_queue_and_registry_counts_stable': not owner_changes, 'owner_changes': owner_changes,
        'phase_comparison': 'round modulo 6: two-position route and three-round Blinded cycle',
        'first': first, 'last': last,
        'scope': 'Baseline only. No retirement or replay parity is implemented or qualified.'}
    (directory / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    assert not world_changes, world_changes
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--warmup', type=int, default=5)
    parser.add_argument('--rounds', type=int, default=50)
    args = parser.parse_args()
    if args.warmup < 3 or args.rounds < 1:
        parser.error('Use at least three warmup rounds and one measured round')
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'run.json').write_text(json.dumps({'warmup_rounds': args.warmup,
        'measured_rounds': args.rounds, 'native_seed': 7, 'identities': 'fresh UUIDs',
        'python_hash_seed': os.environ.get('PYTHONHASHSEED'), 'python': sys.version,
        'executable': sys.executable, 'command': sys.argv, 'source': str(Path(__file__).resolve()),
        'trace': 'one frame; starts after startup; includes clients, host spool and diagnostic harness',
        'collection': 'worker request collection and freeze; no extra per-round collection',
        'timing': 'instrumented diagnostic only; not a latency qualification'}, indent=2) + '\n')
    elapsed = run(args.output, args.warmup, args.rounds)
    summary = summarize(args.output, args.warmup, elapsed)
    print(json.dumps({key: value for key, value in summary.items()
        if key not in ('world_changes', 'owner_changes')}), flush=True)


if __name__ == '__main__':
    main()
