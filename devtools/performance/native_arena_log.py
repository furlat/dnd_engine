"""Objective-log cost for native arenas that have no game, encounter or seats.

This calls production fact capture, passive preparation, synchronous encoding
and the bounded byte writer. It does
not claim seat replay or game-summary coverage. Native clocks stop before this
work; the qualification gate uses the reported logged total including it.
"""

from dataclasses import dataclass
from time import perf_counter
from uuid import uuid4

from dnd.analytics.models import GameSummaryEvidenceV1, TerminalCursorV1
from dnd.core.events import EventQueue
from dnd.player.capture import CaptureCheckpoint, advance_capture
from dnd.player.content_composition import ui_content_manifest
from dnd.player.game_log import LogBatch, LogEnd, LogHeader, OperationBoundary, prepare_interval
from server.game_log_config import game_code_revision
from server.game_log_writer import GameLogWriter, close_game_log, finish_game_log, start_game_log, submit_batch


@dataclass(slots=True)
class NativeArenaLog:
    writer: GameLogWriter
    capture: CaptureCheckpoint
    cursor: int = 0
    batch: int = 0
    setup_ms: float = 0


def capture_arena(arena: NativeArenaLog) -> dict[str, float | int]:
    started = perf_counter()
    end = EventQueue.event_cursor()
    records = advance_capture(arena.capture, end)
    captured = perf_counter()
    versions = prepare_interval(arena.cursor, end, records)
    submit_batch(arena.writer, LogBatch(batch=arena.batch, startup=arena.batch == 0,
        versions=versions, boundary=OperationBoundary(start_cursor=arena.cursor,
            end_cursor=end, roots=())))
    elapsed = (perf_counter() - started) * 1000
    arena.cursor, arena.batch = end, arena.batch + 1
    return {'capture_ms': (captured - started) * 1000,
        'capture_encode_enqueue_ms': elapsed, 'versions': len(versions)}


def start_arena_log(label: str, enabled: bool) -> NativeArenaLog | None:
    if not enabled:
        return None
    started = perf_counter()
    header = LogHeader(game_id=f'native-arena:{label}', game_epoch=uuid4(), encounter_uuid=uuid4(),
        generation=EventQueue.generation_id(), code_commit=game_code_revision(),
        battlefield_id='diagnostic.native_arena', catalog=ui_content_manifest(), seats=(), initial_entities=())
    arena = NativeArenaLog(start_game_log(header), CaptureCheckpoint(EventQueue.generation_id()))
    capture_arena(arena)
    arena.setup_ms = (perf_counter() - started) * 1000
    return arena


def finish_arena_log(arena: NativeArenaLog | None, measurements: list[dict], names: list[str]) -> dict:
    if arena is None:
        return {'enabled': False}
    # Setup mutations outside the component clocks still belong to the record.
    if EventQueue.event_cursor() != arena.cursor:
        capture_arena(arena)
    finish_game_log(arena.writer, LogEnd(final_cursor=arena.cursor, complete=True, final_entities=(),
        evidence=GameSummaryEvidenceV1(terminal_cursor=TerminalCursorV1(event_cursor=arena.cursor,
            combat_log_cursor=0), initial_snapshot_complete=False, final_snapshot_complete=False)))
    close_game_log(arena.writer)
    complete = arena.writer.first_lost_batch is None and arena.writer.failure is None
    return {'enabled': True, 'scope': 'native arena objective versions; no seats or game-summary snapshots',
        'setup_ms_excluded': arena.setup_ms, 'path': str(arena.writer.path), 'complete': complete,
        'failure': arena.writer.failure, 'first_lost_batch': arena.writer.first_lost_batch,
        'operations': dict(zip(names, measurements, strict=True))}
