"""Logging-enabled active-content cost and ownership probe, run without other tests."""

import argparse
from functools import partial
import json
from pathlib import Path
from uuid import uuid4

from devtools.performance.triskelion_content import (
    clock, elapsed, finish_operation, measured_action, measured_choices, prepare_scene, recipe,
)
from dnd.actions import Move
from dnd.actions_functional import execute_available_action
from dnd.conditions import Incapacitated
from dnd.content.glass import place_glass_shards
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.chain_builders import place_wall_chains
from dnd.core.base_object import BaseObject
from dnd.core.events import EventQueue
from dnd.core.values import ModifiableValue
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.items.wall_chains import fixture_on
from dnd.player.session import close_session
from dnd.types.surface_appearance import FaceAppearance, SurfaceAppearance
from dnd.types.world import CardinalDirection
from server import worker
from server.game_log_config import game_code_revision
from server.game_log_writer import close_game_log
from server.worker_protocol import Start


def ownership():
    return {'registered_objects': len(BaseObject._registry),
        'modifiable_values': len(ModifiableValue._registry),
        'handlers': len(EventQueue._event_handlers),
        'spatial_handlers': len(EventQueue._spatial_handlers)}


def chain_action(runtime, actor, fixture, target, name):
    cursor = EventQueue.event_cursor()
    start = clock()
    available = next(row for row in actor.get_available_actions().all_actions
        if row.source_item_uuid == fixture.uuid and row.template_name.startswith(name))
    selected = (next(row for row in available.valid_targets if row.target_uuid == target.uuid)
        if name == 'Bind with chains' else available.valid_targets[0])
    result = execute_available_action(actor, available, selected)
    native_done = clock()
    assert result is not None and not result.canceled
    row = finish_operation(runtime, cursor)
    row.update(kind=name, discovery_and_native=elapsed(start, native_done), total=elapsed(start, clock()))
    worker.collect_between_requests()
    return row


def glass_cycle(runtime, actor):
    rows, result = [], {}
    before_glass = ownership()
    before_values = set(ModifiableValue._registry)
    before_objects = {key: type(value).__name__ for key, value in BaseObject._registry.items()}
    cursor = EventQueue.event_cursor()
    patch = place_glass_shards((14, 11))
    finish_operation(runtime, cursor)
    hp = actor.get_hp()
    for phase in ('glass', 'cleared'):
        for repeat in range(3):
            actor.action_economy.reset_all_costs()
            rows.append(measured_choices(runtime, actor, phase + '_choices'))
            budget = actor.action_economy.movement_remaining()
            rows.append(measured_action(runtime, phase + '_move', partial(Move,
                source_entity_uuid=actor.uuid, end_position=(14, 11), use_register=False)))
            assert actor.action_economy.movement_remaining() == budget - (10 if phase == 'glass' else 5)
            rows.append(measured_action(runtime, phase + '_return', partial(Move,
                source_entity_uuid=actor.uuid, end_position=(13, 11), use_register=False)))
        if phase == 'glass':
            cursor = EventQueue.event_cursor()
            assert patch.deactivate()
            finish_operation(runtime, cursor)
    assert actor.get_hp() == hp
    result['before'] = before_glass
    result['after'] = ownership()
    result['values_added'] = [dict(name=value.name, owner=str(value.source_entity_uuid),
        base=value.base) for key, value in ModifiableValue._registry.items() if key not in before_values]
    result['objects_removed'] = [kind for key, kind in before_objects.items() if key not in BaseObject._registry]
    result["operations"] = rows
    return result


def sample(args):
    runtime = None
    report = {'status': 'running', 'revision': game_code_revision(), 'operations': [], 'released': [],
        'scope': 'Always-on objective log; real seat publication/encoding; three warm-up then ten measured chain cycles.'}
    start = clock()
    try:
        runtime, reply, _ = worker.start(Start(game_id='triskelion-active-probe', game_epoch=uuid4(),
            audience_ids={seat: uuid4() for seat in ('party', 'opponent')}, test_seed=0,
            encounter_id=None, recipe=recipe(), assignments=None))
        assert reply.rejection is None
        actor, _, _ = prepare_scene(runtime, 'sparse')
        target = next(row for row in runtime.session.game.entities.values() if row.uuid != actor.uuid)
        cursor = EventQueue.event_cursor()
        actor.move((13, 11))
        target.move((13, 12))
        incap = Incapacitated(source_entity_uuid=actor.uuid, target_entity_uuid=target.uuid)
        target.add_condition(incap)
        wall = build_authored_item('environment.wall.fantasy_f8', uuid4(),
            variant=ItemVisualVariantParameters(face_appearances=(FaceAppearance(face=CardinalDirection.EAST,
                appearance=SurfaceAppearance(appearance_key='triskelion.wall_lining.painted_red_wood_panelling')),)))
        wall.place_on_grid((12, 12), boundary_direction=CardinalDirection.EAST)
        fixture = place_wall_chains(wall.uuid)
        actor.update_entity_senses()
        target.update_entity_senses()
        finish_operation(runtime, cursor)
        for cycle in range(13):
            for name in ('Bind with chains', 'Release chains'):
                actor.action_economy.reset_all_costs()
                row = chain_action(runtime, actor, fixture, target, name)
                row['cycle'] = cycle
                if cycle >= 3:
                    report['operations'].append(row)
            assert not fixture_on(fixture.uuid).linked_conditions
            assert 'Restrained' not in target.active_conditions
            if cycle >= 3:
                report['released'].append(ownership())
        assert all(row == report['released'][0] for row in report['released']), report['released']
        # Native tiles lazily promote scalar costs to owned values on first modification.
        # Warm the complete movement/terrain cycle, then compare the same released phase.
        report['glass_warmup'] = glass_cycle(runtime, actor)
        report['glass'] = glass_cycle(runtime, actor)
        assert report['glass']['before'] == report['glass']['after'], report['glass']
        report['operations'].extend(report['glass'].pop('operations'))
        worker.finish_runtime_log(runtime)
        close_game_log(runtime.game_log)
        assert runtime.game_log.failure is None and runtime.game_log.first_lost_batch is None
        report['log'] = {'path': str(runtime.game_log.path), 'bytes': runtime.game_log.path.stat().st_size, 'complete': True}
        report['status'] = 'passed'
    except BaseException as error:
        report['status'] = 'failed'
        report['error'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        if runtime is not None:
            close_game_log(runtime.game_log)
            close_session(runtime.session)
        report['whole_fixture'] = elapsed(start, clock())
        args.output.write_text(json.dumps(report, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    worker.main = partial(sample, args)
    worker.run_process()


if __name__ == '__main__':
    main()
