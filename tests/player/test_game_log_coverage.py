"""Every native event family is coded; unsupported events make the log incomplete."""

import ast
from pathlib import Path
from queue import Queue
from uuid import uuid4

from dnd.actions import entity_action_economy_cost_evaluator
from dnd.analytics.models import GameSummaryEvidenceV1, TerminalCursorV1
from dnd.conditions import Prone
from dnd.core.base_actions import ActionEvent, BaseCost, Cost
from dnd.core.base_conditions import ConditionApplicationEvent
from dnd.core.base_object import BaseObject
from dnd.core.combat_log import CombatLogEntry, CombatLogEntryType, EmptyLogData
from dnd.core.creature_types import DamageType
from dnd.core.dice import AttackOutcome, fixed_dice_faces
from dnd.core.events import Damage, Event, EventPhase, EventQueue, EventType
from dnd.core.values import ModifiableValue, parts
from dnd.origins.dragonborn import DragonbornBreathWeaponEvent
from dnd.player.event_record import EVENT_MODELS
from dnd.player.capture import CaptureCheckpoint, capture_context
from dnd.player.game_log import (EVENT_DETACHMENT, LogBatch, LogEnd, LogGap, NativeVersion,
    OperationBoundary, detach_version, prepare_version, read_game_log)
from dnd.player.session import close_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.actor_facts import ActorFactChange
from server.game_log_writer import GameLogWriter, finish_game_log, run_game_log_writer, submit_batch
from tests.player.test_game_log import logged_game


class UncodedNativeEvent(Event):
    detail: str


def test_one_handoff_keeps_shared_logs_and_actor_facts_isolated_from_later_native_mutation(logged_game, tmp_path):
    actor = uuid4()
    child = CombatLogEntry(entry_type=CombatLogEntryType.ACTION, source_name='Actor',
        source_uuid=str(actor), compact='child before', verbose='before', detailed='before', data=EmptyLogData())
    log = child.model_copy(update={'compact': 'parent before', 'sub_entries': [child]})
    first = ActionEvent(source_entity_uuid=actor, combat_log=log, use_register=False)
    first.identified_entity_observer_uuids[str(actor)] = frozenset((str(actor),))
    first.located_entity_observer_uuids[str(actor)] = frozenset((str(actor),))
    first.located_position_observer_uuids['1,2'] = frozenset((str(actor),))
    child.identified_entity_observer_uuids[str(actor)] = frozenset((str(actor),))
    second = first.model_copy(update={'uuid': uuid4()})
    change = ActorFactChange(owner_uuid=actor, values={'normal_hp': 8})
    writer = GameLogWriter(tmp_path / 'snapshot' / 'objective.dndlog', logged_game.game_log.header, Queue(2))
    versions = tuple(prepare_version(index, event, actor_change=change)
        for index, event in enumerate((first, second)))
    batch = LogBatch(batch=0, versions=versions, boundary=OperationBoundary(
        start_cursor=0, end_cursor=2, roots=(), objective_logs=((0, log),),
        original_logs=((0, log),)))
    assert submit_batch(writer, batch)

    log.compact = 'parent after'
    child.compact = 'child after'
    log.sub_entries.append(child.model_copy(update={'compact': 'late child'}))
    first.children_events.append(uuid4())
    first.identified_entity_observer_uuids[str(actor)] = frozenset()
    first.located_entity_observer_uuids[str(actor)] = frozenset()
    first.located_position_observer_uuids['1,2'] = frozenset()
    child.identified_entity_observer_uuids[str(actor)] = frozenset()
    change.values['normal_hp'] = 3

    # The next handoff sees the new native state, even while the first waits for disk.
    assert submit_batch(writer, LogBatch(batch=1,
        versions=(prepare_version(2, first, actor_change=change),),
        boundary=OperationBoundary(start_cursor=2, end_cursor=3, roots=())))
    finish_game_log(writer, LogEnd(final_cursor=3, complete=True, final_entities=(),
        evidence=GameSummaryEvidenceV1(terminal_cursor=TerminalCursorV1(event_cursor=3, combat_log_cursor=1))))
    run_game_log_writer(writer)
    records = tuple(read_game_log(writer.path))
    assert writer.failure is None
    assert isinstance(records[-1], LogEnd) and records[-1].complete
    recorded, following = (record for record in records if isinstance(record, LogBatch))
    assert all(row.actor_change.values['normal_hp'] == 8 for row in recorded.versions)
    for row in recorded.versions:
        assert not row.event.children_events
        assert row.event.identified_entity_observer_uuids[str(actor)] == frozenset((str(actor),))
        assert row.event.located_entity_observer_uuids[str(actor)] == frozenset((str(actor),))
        assert row.event.located_position_observer_uuids['1,2'] == frozenset((str(actor),))
    for entry in (recorded.versions[0].event.combat_log,
                  recorded.versions[1].event.combat_log,
                  recorded.boundary.objective_logs[0][1], recorded.boundary.original_logs[0][1]):
        assert entry.compact == 'parent before' and len(entry.sub_entries) == 1
        assert entry.sub_entries[0].compact == 'child before'
        assert entry.sub_entries[0].identified_entity_observer_uuids[str(actor)] == frozenset((str(actor),))
    later, = following.versions
    assert later.actor_change.values['normal_hp'] == 3
    assert later.event.combat_log.compact == 'parent after'
    assert later.event.combat_log.sub_entries[-1].compact == 'late child'
    assert later.event.children_events == first.children_events
    assert later.event.identified_entity_observer_uuids[str(actor)] == frozenset()
    assert later.event.located_entity_observer_uuids[str(actor)] == frozenset()
    assert later.event.located_position_observer_uuids['1,2'] == frozenset()


def test_native_event_class_inventory_has_a_detachment_contract():
    """The explicit codec gate fails when a new production event lacks a contract."""
    root = Path(__file__).resolve().parents[2]
    classes = {}
    for path in (root / 'dnd').rglob('*.py'):
        module = '.'.join(path.relative_to(root).with_suffix('').parts)
        tree = ast.parse(path.read_text())
        imports = {}
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module:
                imports.update((name.asname or name.name, node.module + '.' + name.name) for name in node.names)
            elif isinstance(node, ast.Import):
                imports.update((name.asname or name.name.split('.')[0],
                    name.name if name.asname else name.name.split('.')[0]) for name in node.names)
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            bases = set()
            for base in node.bases:
                if isinstance(base, (ast.Name, ast.Attribute)):
                    first, _, tail = ast.unparse(base).partition('.')
                    bases.add(imports.get(first, module + '.' + first) + ('.' + tail if tail else ''))
            classes[module + '.' + node.name] = bases
    native = {'dnd.core.events.Event'}
    while added := {name for name, bases in classes.items() if native & bases} - native:
        native.update(added)
    declared = set(EVENT_DETACHMENT)
    declared.update(f'{model.__module__}.{model.__qualname__}'
        for wire, model in EVENT_MODELS.items() if wire in EVENT_DETACHMENT)
    assert not native - declared, f'Native events missing log contracts: {sorted(native - declared)}'


def test_uncoded_native_event_keeps_header_and_marks_log_incomplete(logged_game, tmp_path):
    event = UncodedNativeEvent(source_entity_uuid=uuid4(), event_type=EventType.BASE_ACTION,
        detail='future native payload', phase=EventPhase.COMPLETION, use_register=False)
    version = detach_version(0, event)
    assert not version.coded
    assert version.native_type == f'{UncodedNativeEvent.__module__}.{UncodedNativeEvent.__qualname__}'
    assert type(version.event) is Event and version.event.uuid == event.uuid
    writer = GameLogWriter(tmp_path / 'uncoded' / 'objective.dndlog', logged_game.game_log.header, Queue(1))
    assert submit_batch(writer, LogBatch(batch=0, versions=(version,),
        boundary=OperationBoundary(start_cursor=0, end_cursor=1, roots=(0,))))
    finish_game_log(writer, LogEnd(final_cursor=1, complete=True, final_entities=(),
        evidence=GameSummaryEvidenceV1(terminal_cursor=TerminalCursorV1(event_cursor=1, combat_log_cursor=0))))
    run_game_log_writer(writer)
    close_session(logged_game.session)
    reset_engine_runtime()
    records = tuple(read_game_log(writer.path))
    assert isinstance(records[-2], LogGap) and records[-2].reason == 'uncoded_event'
    assert isinstance(records[-1], LogEnd) and not records[-1].complete
    assert records[-1].first_lost_batch == 0
    retained = next(record for record in records if isinstance(record, LogBatch)).versions[0]
    assert not retained.coded and retained.event.uuid == event.uuid


def test_registered_condition_detaches_without_publishing_or_registering(logged_game):
    actor = next(iter(logged_game.session.game.entities.values()))
    condition = Prone(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid)
    event = ConditionApplicationEvent(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid,
        condition=condition, condition_state=condition.snapshot_state(), phase=EventPhase.COMPLETION)
    assert event.use_register and EventQueue.get_event_by_uuid(event.uuid) is event
    cursor, registered = EventQueue.event_cursor(), dict(BaseObject._registry)
    captured = capture_context(CaptureCheckpoint(EventQueue.generation_id()), end_cursor=cursor)
    assert event.turn_execution_id is None
    turn = EventQueue.begin_turn_execution()
    try:
        version = detach_version(EventQueue.get_event_index(event.uuid), event,
            actor_change=captured.records[event.uuid])
    finally:
        EventQueue.end_turn_execution(turn)
    assert EventQueue.event_cursor() == cursor and BaseObject._registry == registered
    assert version.coded and type(version.event) is Event and not version.event.use_register
    assert version.event.turn_execution_id is None
    assert version.condition.condition_uuid == condition.uuid
    assert version.actor_change.owner_uuid == actor.uuid
    assert version.condition_semantic == condition.get_semantic_key()
    payload = version.model_dump_json()
    close_session(logged_game.session)
    reset_engine_runtime()
    replayed = NativeVersion.model_validate_json(payload)
    assert not replayed.event.use_register and replayed.condition == version.condition
    assert EventQueue.event_cursor() == 0 and not BaseObject._registry


def test_action_costs_detach_executable_evaluators_without_changing_native_cost():
    cost = Cost(name='Action', cost_type='actions', cost=1, evaluator=entity_action_economy_cost_evaluator)
    event = ActionEvent(source_entity_uuid=uuid4(), costs=[cost], use_register=False)
    version = detach_version(0, event)
    assert type(version.event.costs[0]) is BaseCost
    assert version.event.costs[0].model_dump() == cost.model_dump()
    assert event.costs[0].evaluator is entity_action_economy_cost_evaluator


def test_dragonborn_record_keeps_cold_save_and_damage_rolls(logged_game):
    actor = next(iter(logged_game.session.game.entities.values()))
    damage = Damage(source_entity_uuid=actor.uuid, damage_type=DamageType.ACID,
        damage_dice=6, dice_numbers=3,
        damage_bonus=parts(ModifiableValue(source_entity_uuid=actor.uuid, base=0)))
    with fixed_dice_faces(2, 3, 4):
        roll = damage.get_dice(AttackOutcome.HIT).roll
    event = DragonbornBreathWeaponEvent(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid,
        ancestry='black', damage_type=DamageType.ACID, breath_geometry='line', save_ability='dexterity',
        save_dc=14, save_success=True, damage_dice_count=3, damages=[damage], damage_rolls=[roll],
        phase=EventPhase.COMPLETION, use_register=False)
    version = detach_version(0, event)
    payload = version.model_dump_json()
    close_session(logged_game.session)
    reset_engine_runtime()
    replayed = NativeVersion.model_validate_json(payload)
    assert replayed.coded and isinstance(replayed.event, DragonbornBreathWeaponEvent)
    assert replayed.event.ancestry == 'black' and replayed.event.breath_geometry == 'line'
    assert replayed.event.damage_type is DamageType.ACID
    assert replayed.event.save_ability == 'dexterity' and replayed.event.save_dc == 14
    assert replayed.event.save_success and replayed.event.damage_dice_count == 3
    assert replayed.event.damage_rolls == [roll] and replayed.event.damages == []
    assert EventQueue.event_cursor() == 0 and not BaseObject._registry
