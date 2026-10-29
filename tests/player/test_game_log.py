"""Objective disk records stay passive; a gap or torn tail cannot claim completeness."""

from pathlib import Path
import json
from queue import Queue
from threading import Event as ThreadEvent
from uuid import uuid4

import pytest
from pydantic import ValidationError

from dnd.analytics.models import GameSummaryEvidenceV1, TerminalCursorV1
from dnd.core.base_object import BaseObject
from dnd.core.events import Event, EventQueue, EventType
from dnd.player.game_log import MAGIC, LogBatch, LogEnd, LogGap, LogHeader, NativeVersion, OperationBoundary, read_game_log, write_log_bytes
from dnd.player.game_replay import replay_game_log
from dnd.player.session import close_session
from dnd.runtime_reset import reset_engine_runtime
from server import game_log_writer, worker
from server.game_log_writer import (GameLogWriter, close_game_log, finish_game_log,
    run_game_log_writer, start_game_log, submit_batch)
from server.worker_protocol import Advance, Start


@pytest.fixture
def logged_game():
    runtime, _, _ = worker.start(Start(game_id='log-test', game_epoch=uuid4(),
        audience_ids={'party': uuid4()}, encounter_id=None, recipe=None, assignments=None, test_seed=0))
    try:
        yield runtime
    finally:
        close_session(runtime.session)
        reset_engine_runtime()


def test_objective_log_round_trips_after_native_registry_reset(logged_game):
    runtime = logged_game
    for _ in range(3):
        worker.dispatch(runtime, Advance())
    worker.finish_runtime_log(runtime)
    close_game_log(runtime.game_log)
    assert runtime.game_log.failure is None
    final_cursor = runtime.log_cursor
    path = runtime.game_log.path
    close_session(runtime.session)
    reset_engine_runtime()
    before = dict(BaseObject._registry)
    records = tuple(read_game_log(path))
    assert isinstance(records[0], LogHeader)
    assert records[0].schema_version == 2
    assert isinstance(records[-1], LogEnd) and records[-1].complete
    batches = [record for record in records if isinstance(record, LogBatch)]
    assert [version.index for batch in batches for version in batch.versions] == list(range(final_cursor))
    assert all(version.coded for batch in batches for version in batch.versions)
    assert records[-1].final_cursor == final_cursor
    assert EventQueue.event_cursor() == 0 and BaseObject._registry == before


def test_old_log_is_rejected_with_its_recorded_revision_before_snapshot_decoding(logged_game, tmp_path):
    header = json.loads(logged_game.game_log.header)
    header['schema_version'] = 1
    header['code_commit'] = '690559b93a'
    # A legacy XY snapshot must not produce a pile of XYZ tuple errors or
    # instantiate native objects before the user sees the version diagnosis.
    header['initial_entities'][0]['position'] = [4, 5]
    path = tmp_path / 'legacy.dndlog'
    with path.open('wb') as stream:
        stream.write(MAGIC)
        write_log_bytes(stream, json.dumps(header).encode('utf-8'))
    before = dict(BaseObject._registry)
    cursor = EventQueue.event_cursor()
    for reader in (read_game_log, replay_game_log):
        with pytest.raises(ValidationError, match='Unsupported objective log schema 1.*690559b93a') as error:
            list(reader(path))
        assert len(error.value.errors()) == 1
        assert BaseObject._registry == before and EventQueue.event_cursor() == cursor


def test_torn_or_missing_end_record_is_incomplete(logged_game, tmp_path):
    runtime = logged_game
    worker.finish_runtime_log(runtime)
    close_game_log(runtime.game_log)
    full = runtime.game_log.path.read_bytes()
    cut = tmp_path / 'cut.dndlog'
    cut.write_bytes(full[:-3])
    records = tuple(read_game_log(cut))
    assert isinstance(records[-1], LogGap)
    assert not any(isinstance(record, LogEnd) for record in records)


def test_full_producer_queue_marks_the_exact_lost_batch_and_drains(logged_game, tmp_path):
    header = logged_game.game_log.header
    writer = GameLogWriter(tmp_path / 'bounded' / 'objective.dndlog', header, Queue(1))
    batch = LogBatch(batch=0, versions=(), boundary=OperationBoundary(start_cursor=0, end_cursor=0, roots=()))
    assert submit_batch(writer, batch)
    assert not submit_batch(writer, batch.model_copy(update={'batch': 1}))
    assert writer.first_lost_batch == 1
    finish_game_log(writer, LogEnd(final_cursor=0, complete=True, final_entities=(),
        evidence=GameSummaryEvidenceV1(terminal_cursor=TerminalCursorV1(event_cursor=0, combat_log_cursor=0))))
    run_game_log_writer(writer)
    records = tuple(read_game_log(writer.path))
    assert isinstance(records[-1], LogEnd)
    assert not records[-1].complete and records[-1].first_lost_batch == 1
    assert not records[-1].evidence.event_history_complete
    assert not records[-1].evidence.combat_log_complete
    assert isinstance(records[-2], LogGap)
    assert [record.batch for record in records if isinstance(record, LogBatch)] == [0]


def test_unwritable_log_does_not_block_the_producer(logged_game, tmp_path):
    blocked = tmp_path / 'blocked'
    blocked.write_text('file, not a directory')
    writer = GameLogWriter(blocked / 'game' / 'objective.dndlog', logged_game.game_log.header, Queue(1))
    assert submit_batch(writer, LogBatch(batch=0, versions=(),
        boundary=OperationBoundary(start_cursor=0, end_cursor=0, roots=())))
    finish_game_log(writer, None)
    run_game_log_writer(writer)
    assert writer.finished.is_set() and writer.first_lost_batch == 0
    assert writer.failure.startswith('NotADirectoryError')


def test_header_and_terminal_snapshots_are_fixed_before_the_writer_runs(logged_game, tmp_path, monkeypatch):
    header = LogHeader.model_validate_json(logged_game.game_log.header)
    initial = header.initial_entities[0]
    initial_resources = dict(initial.resources)
    final = initial.model_copy(update={'resources': {'test_resource': 3}})
    end = LogEnd(final_cursor=0, complete=True, final_entities=(final,),
        evidence=GameSummaryEvidenceV1(terminal_cursor=TerminalCursorV1(event_cursor=0, combat_log_cursor=0)))
    release = ThreadEvent()

    def write_after_mutation(writer):
        # Hold only scheduling so the public start/finish handoff must freeze both
        # snapshots before the real writer and filesystem can observe mutations.
        release.wait()
        run_game_log_writer(writer)

    monkeypatch.setattr(game_log_writer, 'run_game_log_writer', write_after_mutation)
    writer = start_game_log(header, directory=tmp_path / 'snapshot')
    try:
        finish_game_log(writer, end)
        initial.resources['after_header_handoff'] = 9
        final.resources['test_resource'] = 0
    finally:
        release.set()
        close_game_log(writer)
    records = tuple(read_game_log(writer.path))
    assert writer.failure is None
    assert isinstance(records[0], LogHeader)
    assert records[0].initial_entities[0].resources == initial_resources
    assert isinstance(records[-1], LogEnd) and records[-1].complete
    assert records[-1].final_entities[0].resources == {'test_resource': 3}


def test_unserializable_batch_is_lost_without_stopping_later_submissions(logged_game, tmp_path):
    writer = GameLogWriter(tmp_path / 'encoding-failure' / 'objective.dndlog',
        logged_game.game_log.header, Queue(2))
    boundary = OperationBoundary(start_cursor=0, end_cursor=0, roots=())
    assert submit_batch(writer, LogBatch(batch=0, versions=(), boundary=boundary))
    # Event.context admits arbitrary native values; JSON discovers this unsupported value.
    event = Event(source_entity_uuid=uuid4(), event_type=EventType.BASE_ACTION,
        context={'native_value': object()}, use_register=False)
    version = NativeVersion(index=0, native_type='dnd.core.events.Event', event=event)
    assert not submit_batch(writer, LogBatch(batch=1, versions=(version,), boundary=boundary))
    assert writer.first_lost_batch == 1 and writer.failure is not None
    assert submit_batch(writer, LogBatch(batch=2, versions=(), boundary=boundary))
    finish_game_log(writer, LogEnd(final_cursor=0, complete=True, final_entities=(),
        evidence=GameSummaryEvidenceV1(terminal_cursor=TerminalCursorV1(event_cursor=0, combat_log_cursor=0))))
    run_game_log_writer(writer)
    records = tuple(read_game_log(writer.path))
    assert [record.batch for record in records if isinstance(record, LogBatch)] == [0, 2]
    assert isinstance(records[-2], LogGap) and records[-2].first_lost_batch == 1
    assert isinstance(records[-1], LogEnd)
    assert not records[-1].complete and records[-1].first_lost_batch == 1
    assert not records[-1].evidence.event_history_complete
    assert not records[-1].evidence.combat_log_complete
