"""Disk-only replay matches delivered seat states and the native terminal summary."""

from copy import deepcopy
from uuid import uuid4

from pydantic import TypeAdapter
import pytest

from devtools.performance.gallery_crowd import publish
from dnd.conditions import Blinded
from dnd.analytics.game_summary import reduce_game_summary
from dnd.analytics.models import GameSummaryEvidenceV1, TerminalCursorV1
from dnd.core.base_object import BaseObject
from dnd.core.events import EventQueue
from dnd.core.values import ModifiableValue
from dnd.encounter import Encounter
from dnd.player.application import capture_application_operation
from dnd.player.facts import PlayerState, PlayerUpdate
from dnd.player.game_log import MAGIC, LogHeader, read_game_log, write_log_record
from dnd.player.game_replay import replay_game_log, summarize_game_log
from dnd.player.reduction import reduce_initialization, reduce_operation
from dnd.player.session import _operation, close_session
from dnd.spells.summoning import ConjureFey
from dnd.types.character_progression import CharacterClass
from tests.progression.prepared_class_support import prepared_build
from dnd.runtime_reset import reset_engine_runtime
from server import worker
from server.game_log_writer import close_game_log
from server.protocol import CommandRequest, EndTurnIntent, InitializationResponse, PlayerOperation
from server.worker_protocol import Advance, Command, Start


STATE = TypeAdapter(PlayerState)


def state_values(runtime, external):
    return {seat: STATE.dump_python(row.folded_state if row.folded_state is not None else external[seat], mode='json')
        for seat, row in runtime.audiences.items()}


def fold_delivered(runtime, external, records):
    by_audience = {publication.cursor.audience_id: seat for seat, publication in runtime.publications.items()}
    for record in records:
        seat = by_audience[record.cursor.audience_id]
        value = PlayerOperation.model_validate_json(record.model_dump_json())
        external[seat] = reduce_operation(external[seat], PlayerUpdate(generation=value.generation,
            observer_uuid=value.observer_uuid, lineages=value.lineages, hud=value.hud,
            combat_log_appends=value.combat_log_appends, content_additions=value.content_additions))


def test_native_turns_replay_with_empty_registries_and_the_same_summary(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_GAME_LOG_DIRECTORY', str(tmp_path / 'logs'))
    runtime, _, initial_records = worker.start(Start(game_id='replay-turns', game_epoch=uuid4(),
        audience_ids={'party': uuid4()}, test_seed=0, encounter_id=None, recipe=None, assignments=None))
    try:
        external = {}
        for record in initial_records:
            value = InitializationResponse.model_validate_json(record.model_dump_json())
            external['party'] = reduce_initialization(value.initialization, content_additions=value.content_additions)
        expected = [state_values(runtime, external)]
        native_events = [event.model_copy() for _, event in EventQueue.iter_events_since(0)]
        native_logs = deepcopy(runtime.session.encounter.combat_log)
        def observe_events(events):
            native_events.extend(event.model_copy() for event in events)
        def observe_logs(encounter, index, entry, event):
            if encounter is runtime.session.encounter:
                assert index == len(native_logs)
                native_logs.append(deepcopy(entry))
        EventQueue.add_on_event_batch_callback(observe_events)
        Encounter.add_combat_log_listener(observe_logs)
        try:
            for number in range(1, 17):
                publication = runtime.publications['party']
                actor = publication.boundary.input_actor_uuid
                request = (Advance() if actor is None else Command(seat_id='party', request=CommandRequest(
                    command_number=number, actor_uuid=actor, state_revision=publication.state_revision,
                    intent=EndTurnIntent())))
                reply, records, _ = worker.dispatch(runtime, request)
                assert reply.rejection is None
                fold_delivered(runtime, external, records)
                expected.append(state_values(runtime, external))
        finally:
            EventQueue.remove_on_event_batch_callback(observe_events)
            Encounter.remove_combat_log_listener(observe_logs)
        assert any(controller.assignment.feedback for controller in runtime.session.ai_controllers)
        assert len(native_events) == runtime.log_cursor
        header = LogHeader.model_validate_json(runtime.game_log.header)
        evidence = GameSummaryEvidenceV1(terminal_cursor=TerminalCursorV1(
            event_cursor=runtime.log_cursor, combat_log_cursor=runtime.session.encounter.combat_log_cursor))
        native_summary = reduce_game_summary(game_id=header.game_id, encounter_uuid=header.encounter_uuid,
            initial_entities=header.initial_entities, final_entities=worker.summary_entities(runtime.session),
            event_history=native_events, combat_logs=native_logs, evidence=evidence)
        worker.finish_runtime_log(runtime)
        close_game_log(runtime.game_log)
        path = runtime.game_log.path
        assert runtime.game_log.failure is None
    finally:
        close_session(runtime.session)
        reset_engine_runtime()
    before = dict(BaseObject._registry)
    values_before = dict(ModifiableValue._registry)
    replayed = [{seat: STATE.dump_python(state, mode='json') for seat, state in frame.states.items()}
        for frame in replay_game_log(path)]
    assert replayed == expected
    assert summarize_game_log(path) == native_summary
    assert EventQueue.event_cursor() == 0 and BaseObject._registry == before
    assert ModifiableValue._registry == values_before
    cut = tmp_path / 'cut.dndlog'
    cut.write_bytes(path.read_bytes()[:-3])
    with pytest.raises(ValueError, match='Incomplete game log'):
        list(replay_game_log(cut))
    assert len(list(replay_game_log(cut, allow_incomplete=True))) == len(expected)
    assert 'event_history_incomplete' in summarize_game_log(cut, allow_incomplete=True).completeness.issues
    rows = list(read_game_log(path))
    for name, altered in (
            ('wrong-final-cursor', [*rows[:-1], rows[-1].model_copy(update={'final_cursor': rows[-1].final_cursor + 1})]),
            ('missing-final-batch', [*rows[:-2], rows[-1]]),
            ('duplicate-end', [*rows, rows[-1]])):
        malformed = tmp_path / f'{name}.dndlog'
        with malformed.open('wb') as stream:
            stream.write(MAGIC)
            for row in altered:
                write_log_record(stream, row)
        with pytest.raises(ValueError):
            list(replay_game_log(malformed))
        with pytest.raises(ValueError):
            summarize_game_log(malformed)


def test_orphan_seat_replays_from_current_facts_after_original_history_is_gone(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_GAME_LOG_DIRECTORY', str(tmp_path / 'logs'))
    runtime, _, initial_records = worker.start(Start(game_id='replay-orphan', game_epoch=uuid4(),
        audience_ids={'party': uuid4()}, test_seed=0, encounter_id=None, recipe=None, assignments=None,
        player_builds=(prepared_build(CharacterClass.WIZARD, 11),)))
    try:
        value = InitializationResponse.model_validate_json(initial_records[0].model_dump_json())
        external = {'party': reduce_initialization(value.initialization, content_additions=value.content_additions)}
        expected = [state_values(runtime, external)]
        def settle(start):
            operation = _operation(runtime.session, start)
            updates = capture_application_operation(runtime.audiences, operation, runtime.catalog, retire_history=False)
            records = publish(runtime, updates)
            worker.record_runtime_operation(runtime, operation,
                tuple(runtime.publications[seat] for seat, _ in records), None)
            fold_delivered(runtime, external, tuple(record for _, record in records))
            expected.append(state_values(runtime, external))

        caster = runtime.session.game.entities[runtime.session.player_uuids[0]]
        encounter = runtime.session.encounter
        start = EventQueue.event_cursor()
        encounter.current_turn_index = encounter.initiative_order.index(caster.uuid)
        encounter.start_turn()
        settle(start)
        start = EventQueue.event_cursor()
        result = ConjureFey(source_entity_uuid=caster.uuid, form_id='wolf', cast_at_level=6,
            end_position=(12, 10, 0)).apply()
        assert result is not None and not result.canceled
        settle(start)
        member, = runtime.session.summoning.memberships.values()
        start = EventQueue.event_cursor()
        encounter.next_turn()
        assert encounter.get_current_entity() is member.entity
        member.entity.add_condition(Blinded(source_entity_uuid=caster.uuid, target_entity_uuid=member.entity.uuid))
        settle(start)
        assert not EventQueue.get_events_by_lineage(member.existence.origin.cast_lineage_uuid)
        start = EventQueue.event_cursor()
        assert caster.remove_condition('Concentrating')
        settle(start)
        orphan = member.owned_ai.assignment_id
        assert orphan in expected[-1]
        _, records, _ = worker.dispatch(runtime, Advance())
        fold_delivered(runtime, external, records)
        expected.append(state_values(runtime, external))
        start = EventQueue.event_cursor()
        assert member.entity.remove_condition_by_uuid(member.existence.uuid)
        settle(start)
        assert orphan not in expected[-1]
        worker.finish_runtime_log(runtime)
        close_game_log(runtime.game_log)
        assert runtime.game_log.failure is None
        path = runtime.game_log.path
    finally:
        close_session(runtime.session)
        reset_engine_runtime()
    before = dict(BaseObject._registry)
    values_before = dict(ModifiableValue._registry)
    frames = list(replay_game_log(path))
    assert any(orphan in frame.initializations for frame in frames)
    actual = [{seat: STATE.dump_python(state, mode='json') for seat, state in frame.states.items()}
        for frame in frames]
    assert actual == expected
    assert EventQueue.event_cursor() == 0 and BaseObject._registry == before
    assert ModifiableValue._registry == values_before
