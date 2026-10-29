"""Named retirement parity through the real capture, publication and log boundary.

Run each case in two fresh processes with --retirement off/on, then compare.
Set DND_GAME_LOG_DIRECTORY in each process environment to a distinct directory.
The transcript deliberately retains every packet and state; it is diagnostic
evidence and must never be used as a timing or memory measurement.
"""

# Seed before importing engine modules, using the existing transcript convention.
from devtools.performance import gallery_transcript as transcript

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from pydantic import TypeAdapter

from devtools.performance.gallery_crowd import publish
from dnd.actions import Move
from dnd.blocks.base_item import BaseItem
from dnd.conditions import Blinded
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.core.base_block import BaseBlock
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.equipment_types import WeaponSlot
from dnd.core.events import EventPhase, EventQueue, EventType, MechanismActivationEvent, MechanismInstallEvent
from dnd.core.life_types import LifeState
from dnd.core.gridmap import get_map
from dnd.items.spell_payloads import SpellPayloadItem
from dnd.monsters.traits import MultiattackAction
from dnd.player import application
from dnd.player.facts import PlayerInitialization, PlayerState, PlayerUpdate
from dnd.player.reduction import reduce_initialization, reduce_operation
from dnd.player.session import _operation, close_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.spatial.mechanisms import LaneGeometry, materialize_finite_trap
from dnd.spatial.triggers import materialize_tripwire
from dnd.spells.conjuration import FogCloud, FogCloudZone
from dnd.spells.evocation import DelayedBlastFireball
from dnd.spells.necromancy import SpareTheDying
from dnd.spells.summoning import ConjureFey
from dnd.types.character_progression import CharacterClass
from dnd.types.controls import ActivationLink
from server import worker
from server.game_log_writer import close_game_log
from server.protocol import InitializationResponse, PlayerOperation
from server.worker_protocol import Advance, Start
from tests.progression.prepared_class_support import prepared_build


INITIAL = TypeAdapter(PlayerInitialization)
STATE = TypeAdapter(PlayerState)
CASES = ('concentration_zone', 'delayed_blast', 'multiattack', 'tripwire', 'spare_the_dying', 'orphan')


def run(case, retirement, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    if 'DND_GAME_LOG_DIRECTORY' not in os.environ:
        raise ValueError('Set DND_GAME_LOG_DIRECTORY to a distinct directory for each seeded run')
    if retirement == 'off':
        worker.retire_settled_history = lambda *args, **kwargs: None
    packets = []
    initialize = application.initialize_recorded_audiences
    capture = application.capture_recorded_operation

    def initialized(*args, **kwargs):
        runtimes, values = initialize(*args, **kwargs)
        packets.append({'initializations': {seat: INITIAL.dump_python(value, mode='json')
            for seat, value in values.items()}, 'updates': {}})
        return runtimes, values

    def captured(*args, **kwargs):
        updates, values = capture(*args, **kwargs)
        packets.append({'initializations': {seat: INITIAL.dump_python(value, mode='json')
            for seat, value in values.items()}, 'updates': {seat: value.model_dump(mode='json')
            for seat, value in updates.items()}})
        return updates, values

    application.initialize_recorded_audiences = initialized
    application.capture_recorded_operation = captured
    runtime = None
    trace, retained = [], []
    try:
        runtime, _, initial_records = worker.start(Start(game_id='memory-parity-' + case,
            game_epoch=uuid4(), audience_ids={'party': uuid4()}, test_seed=0,
            encounter_id=None, recipe=None, assignments=None,
            player_builds=(prepared_build(CharacterClass.WIZARD, 17),
                           prepared_build(CharacterClass.CLERIC, 17))))
        initial = InitializationResponse.model_validate_json(initial_records[0].model_dump_json())
        external = {'party': reduce_initialization(initial.initialization,
            content_additions=initial.content_additions)}
        encounter = runtime.session.encounter
        caster, partner = (runtime.session.game.entities[identity] for identity in runtime.session.player_uuids)

        def snapshot(label, records):
            for record in records:
                value = PlayerOperation.model_validate_json(record.model_dump_json())
                external['party'] = reduce_operation(external['party'], PlayerUpdate(
                    generation=value.generation, observer_uuid=value.observer_uuid,
                    lineages=value.lineages, hud=value.hud, combat_log_appends=value.combat_log_appends,
                    content_additions=value.content_additions))
            current = encounter.get_current_entity()
            trace.append({'label': label, 'packets': list(packets),
                'published': [record.model_dump(mode='json') for record in records],
                'states': {seat: STATE.dump_python(row.folded_state if row.folded_state is not None
                    else external[seat], mode='json') for seat, row in runtime.audiences.items()},
                'actors': {str(identity): {'position': actor.position, 'faction': actor.faction,
                    'stats': actor.snapshot_entity_stats().model_dump(mode='json'),
                    'conditions': [condition.snapshot_state().model_dump(mode='json')
                        for condition in actor.active_conditions.values()]}
                    for identity, actor in runtime.session.game.entities.items()},
                'spatial_conditions': {str(condition.uuid): condition.snapshot_state().model_dump(mode='json')
                    for condition in get_map().get_spatial_conditions()},
                'payloads': {str(item.uuid): {'position': item.payload_position(), 'dice_count': item.dice_count}
                    for item in BaseItem.get_all_items() if isinstance(item, SpellPayloadItem)},
                'turn': {'actor': str(current.uuid) if current is not None else None, 'round': encounter.round_number}})
            packets.clear()
            retained.append({'label': label, 'start': EventQueue.retained_start(),
                'end': EventQueue.event_cursor(), 'pending': [str(identity)
                    for identity, _ in EventQueue.unfinished_lineages()]})

        def perform(label, callback):
            start = EventQueue.event_cursor()
            result = callback()
            encounter.check_deaths()
            operation = _operation(runtime.session, start)
            updates = application.capture_application_operation(runtime.audiences, operation,
                runtime.catalog, retire_history=False)
            rows = publish(runtime, updates)
            worker.record_runtime_operation(runtime, operation,
                tuple(runtime.publications[seat] for seat, _ in rows), None)
            snapshot(label, tuple(record for _, record in rows))
            return result

        def action(value):
            result = value.apply()
            assert result is not None and not result.canceled, result and result.status_message
            return result

        def old_origin_gone(identity):
            if retirement == 'on':
                assert not EventQueue.get_events_by_lineage(identity), (identity, retained)

        def old_prefix_gone(end):
            if retirement == 'on':
                assert EventQueue.retained_start() >= end, retained

        snapshot('startup', ())
        trace[-1]['published'] = [record.model_dump(mode='json') for record in initial_records]
        encounter.current_turn_index = encounter.initiative_order.index(caster.uuid)
        perform('caster turn starts', encounter.start_turn)
        if case == 'concentration_zone':
            cast = perform('cast fog', lambda: action(FogCloud(source_entity_uuid=caster.uuid,
                end_position=(11, 11, 0))))
            assert any(isinstance(condition, FogCloudZone) for condition in get_map().get_spatial_conditions())
            perform('next turn', encounter.next_turn)
            old_origin_gone(cast.lineage_uuid)
            assert perform('drop concentration', lambda: caster.remove_condition('Concentrating'))
            assert not any(isinstance(condition, FogCloudZone) for condition in get_map().get_spatial_conditions())
        elif case == 'delayed_blast':
            cast = perform('cast delayed blast', lambda: action(DelayedBlastFireball(
                source_entity_uuid=caster.uuid, end_position=(13, 10, 0))))
            item = next(item for item in BaseItem.get_all_items() if isinstance(item, SpellPayloadItem))
            perform('end caster turn and grow bead', encounter.next_turn)
            assert item.dice_count == 13
            old_origin_gone(cast.lineage_uuid)
            # The authored Wizard protects allies with Sculpt Spells.
            victim = next(actor for actor in runtime.session.game.entities.values() if actor.faction == 'enemies')
            before = victim.get_hp()
            with fixed_dice_faces(*([2] * 200)):
                assert perform('release blast', lambda: caster.remove_condition('Concentrating'))
            assert BaseBlock.get(item.uuid) is None and victim.get_hp() < before
        elif case == 'multiattack':
            weapon = build_authored_item('weapon.longsword', caster.uuid)
            def equip():
                assert caster.loot_item(weapon) and caster.equip_item(weapon.uuid, WeaponSlot.MELEE_MAIN)
            perform('equip sword', equip)
            perform('move to enemy', lambda: action(Move(source_entity_uuid=caster.uuid,
                end_position=(13, 10, 0))))
            setup_end = EventQueue.event_cursor()
            perform('next turn', encounter.next_turn)
            old_prefix_gone(setup_end)
            target = next(actor for actor in runtime.session.game.entities.values() if actor.position == (14, 10, 0))
            before = target.get_hp()
            def attack_twice():
                caster.action_economy.reset_all_costs()
                start = EventQueue.event_cursor()
                with fixed_dice_faces(15, 2, 15, 2):
                    result = action(MultiattackAction(source_entity_uuid=caster.uuid,
                        target_entity_uuid=target.uuid, attack_sequence=((WeaponSlot.MELEE_MAIN, 2),)))
                assert sum(event.event_type is EventType.ATTACK and event.phase is EventPhase.DECLARATION
                    for _, event in EventQueue.iter_events_since(start)) == 2
                return result
            perform('multiattack', attack_twice)
            assert target.get_hp() < before
        elif case == 'tripwire':
            def install():
                cause = EventQueue.publish_declaration(MechanismInstallEvent(name='Install linked tripwire',
                    source_entity_uuid=caster.uuid, use_register=False))
                cause = cause.phase_to(EventPhase.EXECUTION).phase_to(EventPhase.EFFECT)
                launcher = materialize_finite_trap((14, 11, 0), geometry=LaneGeometry(), direction=(-1, 0),
                    parent_event=cause)
                materialize_tripwire((10, 10, 0), (11, 10, 0), ActivationLink(target_condition_uuid=launcher.uuid),
                    parent_event=cause)
                cause.phase_to(EventPhase.COMPLETION)
                caster.update_entity_senses()
                return launcher
            launcher = perform('install tripwire', install)
            setup_end = EventQueue.event_cursor()
            perform('next turn', encounter.next_turn)
            old_prefix_gone(setup_end)
            def cross():
                start = EventQueue.event_cursor()
                action(Move(source_entity_uuid=caster.uuid, end_position=(11, 10, 0), prefer_safe=False))
                assert sum(isinstance(event, MechanismActivationEvent) and event.mechanism_uuid == launcher.uuid
                    and event.phase is EventPhase.COMPLETION and event.committed
                    for _, event in EventQueue.iter_events_since(start)) == 1
            perform('cross tripwire', cross)
        elif case == 'spare_the_dying':
            perform('move beside partner', lambda: action(Move(source_entity_uuid=caster.uuid,
                end_position=(10, 11, 0))))
            perform('partner falls dying', lambda: partner.receive_damage(partner.get_hp(), DamageType.FORCE, caster.uuid))
            assert partner.health.life_state is LifeState.DYING
            setup_end = EventQueue.event_cursor()
            perform('next turn', encounter.next_turn)
            old_prefix_gone(setup_end)
            def spare():
                caster.action_economy.reset_all_costs()
                return action(SpareTheDying(source_entity_uuid=caster.uuid, target_entity_uuid=partner.uuid))
            perform('stabilize partner', spare)
            assert partner.health.life_state is LifeState.STABLE and partner.get_hp() == 0
        elif case == 'orphan':
            cast = perform('conjure fey', lambda: action(ConjureFey(source_entity_uuid=caster.uuid,
                form_id='wolf', cast_at_level=6, end_position=(12, 10, 0))))
            member, = runtime.session.summoning.memberships.values()
            perform('summon turn', encounter.next_turn)
            assert encounter.get_current_entity() is member.entity
            perform('blind summon', lambda: member.entity.add_condition(Blinded(
                source_entity_uuid=caster.uuid, target_entity_uuid=member.entity.uuid)))
            old_origin_gone(cast.lineage_uuid)
            assert perform('orphan summon', lambda: caster.remove_condition('Concentrating'))
            orphan = member.owned_ai.assignment_id
            assert orphan in runtime.audiences and member.entity.faction == f'uncontrolled_summon:{member.entity.uuid}'
            reply, records, _ = worker.dispatch(runtime, Advance())
            assert reply.rejection is None
            snapshot('orphan decides', records)
            assert perform('summon departs', lambda: member.entity.remove_condition_by_uuid(member.existence.uuid))
            assert orphan not in runtime.audiences
        if retirement == 'on':
            assert retained[-1]['start'] > retained[0]['end'], retained
        worker.finish_runtime_log(runtime)
        close_game_log(runtime.game_log)
        assert runtime.game_log.failure is None and runtime.game_log.first_lost_batch is None, (
            runtime.game_log.failure, runtime.game_log.first_lost_batch)
        output.write_text(json.dumps({'case': case, 'retirement': retirement,
            'timing_qualified': False, 'log': str(runtime.game_log.path), 'retention': retained, 'trace': trace}))
        print(f'{case} {retirement}: {len(trace)} boundaries; retained start {retained[-1]["start"]}')
    finally:
        application.initialize_recorded_audiences = initialize
        application.capture_recorded_operation = capture
        if runtime is not None:
            close_session(runtime.session)
        reset_engine_runtime()


def compare(left, right):
    first, second = (json.loads(path.read_text()) for path in (left, right))
    assert first['case'] == second['case']
    assert first['retirement'] == 'off' and second['retirement'] == 'on'
    assert first['retention'][-1]['start'] == 0 < second['retention'][-1]['start']
    # Seeded UUIDs are compared exactly. Only wall-clock timestamps are removed.
    differences = transcript._first_differences(transcript._clean(first['trace']),
        transcript._clean(second['trace']))
    if differences:
        raise AssertionError(json.dumps(differences, indent=2))
    print(f'{first["case"]}: exact packets, delivered states and native actor/condition state at '
        f'{len(first["trace"])} boundaries')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest='command', required=True)
    recording = subparsers.add_parser('record')
    recording.add_argument('--case', choices=CASES, required=True)
    recording.add_argument('--retirement', choices=('off', 'on'), required=True)
    recording.add_argument('--output', type=Path, required=True)
    comparison = subparsers.add_parser('compare')
    comparison.add_argument('left', type=Path)
    comparison.add_argument('right', type=Path)
    args = parser.parse_args()
    if args.command == 'record':
        run(args.case, args.retirement, args.output)
    else:
        compare(args.left, args.right)
