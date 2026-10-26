"""Objective disk records stay passive; a gap or torn tail cannot claim completeness."""

from pathlib import Path
from queue import Queue
from uuid import uuid4

import pytest

from dnd.analytics.models import GameSummaryEvidenceV1, TerminalCursorV1
from dnd.core.base_object import BaseObject
from dnd.core.events import EventQueue
from dnd.player.game_log import LogBatch, LogEnd, LogGap, LogHeader, OperationBoundary, read_game_log
from dnd.player.session import close_session
from dnd.runtime_reset import reset_engine_runtime
from server import worker
from server.game_log_writer import GameLogWriter, close_game_log, finish_game_log, run_game_log_writer, submit_batch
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
    assert isinstance(records[-1], LogEnd) and records[-1].complete
    batches = [record for record in records if isinstance(record, LogBatch)]
    assert [version.index for batch in batches for version in batch.versions] == list(range(final_cursor))
    assert all(version.coded for batch in batches for version in batch.versions)
    assert records[-1].final_cursor == final_cursor
    assert EventQueue.event_cursor() == 0 and BaseObject._registry == before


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
    assert isinstance(records[-2], LogGap)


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
