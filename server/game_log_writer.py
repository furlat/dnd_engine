"""Encode at the operation boundary; compress and write bounded byte batches."""

from dataclasses import dataclass, field
from pathlib import Path
from queue import Full, Queue
from threading import Event, Lock, Thread

from dnd.player.game_log import (MAGIC, LogBatch, LogEnd, LogGap, LogHeader,
    encode_log_record, write_log_bytes, write_log_record)
from server.game_log_config import GAME_LOG_DIRECTORY


@dataclass(frozen=True, slots=True)
class EncodedBatch:
    batch: int
    payload: bytes
    version_count: int
    objective_log_count: int


@dataclass(slots=True)
class GameLogWriter:
    path: Path
    header: bytes | None
    batches: Queue[EncodedBatch | None]
    stopping: Event = field(default_factory=Event)
    finished: Event = field(default_factory=Event)
    lock: Lock = field(default_factory=Lock)
    end: bytes | None = None
    next_batch: int = 0
    first_lost_batch: int | None = None
    failure: str | None = None
    thread: Thread | None = None


def lose_batch(writer: GameLogWriter, batch: int, reason: str) -> None:
    with writer.lock:
        if writer.first_lost_batch is None or batch < writer.first_lost_batch:
            writer.first_lost_batch = batch
        if writer.failure is None:
            writer.failure = reason


def start_game_log(header: LogHeader, *, directory: Path = GAME_LOG_DIRECTORY,
                   queue_batches: int = 32) -> GameLogWriter:
    if queue_batches < 1:
        raise ValueError('Game log queue must be bounded and positive')
    writer = GameLogWriter(directory / str(header.game_epoch) / 'objective.dndlog', None, Queue(queue_batches))
    try:
        writer.header = encode_log_record(header)
    except (ValueError, TypeError) as error:
        lose_batch(writer, 0, f'{type(error).__name__}: {error}')
    writer.thread = Thread(target=run_game_log_writer, args=(writer,), name=f'game-log-{header.game_epoch}', daemon=True)
    writer.thread.start()
    return writer


def submit_batch(writer: GameLogWriter, batch: LogBatch) -> bool:
    """Freeze borrowed values to bytes before returning; never wait for disk."""
    writer.next_batch = max(writer.next_batch, batch.batch + 1)
    if writer.stopping.is_set():
        lose_batch(writer, batch.batch, 'log_closed')
        return False
    if any(not version.coded for version in batch.versions):
        lose_batch(writer, batch.batch, 'uncoded_event')
    try:
        payload = encode_log_record(batch)
    except (ValueError, TypeError) as error:
        lose_batch(writer, batch.batch, f'{type(error).__name__}: {error}')
        return False
    try:
        writer.batches.put_nowait(EncodedBatch(batch.batch, payload,
            len(batch.versions), len(batch.boundary.objective_logs)))
    except Full:
        lose_batch(writer, batch.batch, 'queue_full')
        return False
    return True


def finish_game_log(writer: GameLogWriter, end: LogEnd | None) -> None:
    """Freeze the final snapshot, then signal the writer to drain accepted bytes."""
    payload = None
    if end is not None and writer.end is None:
        try:
            payload = encode_log_record(end)
        except (ValueError, TypeError) as error:
            lose_batch(writer, writer.next_batch, f'{type(error).__name__}: {error}')
    with writer.lock:
        if payload is not None and writer.end is None:
            writer.end = payload
        wake = not writer.stopping.is_set()
        writer.stopping.set()
    if wake:
        try:
            writer.batches.put_nowait(None)
        except Full:
            # A full queue already wakes the consumer; it exits after draining.
            pass


def close_game_log(writer: GameLogWriter) -> None:
    """World teardown drains the thread; an aborted game gets no invented end."""
    finish_game_log(writer, None)
    if writer.thread is not None:
        writer.thread.join()


def run_game_log_writer(writer: GameLogWriter) -> None:
    destination = None
    try:
        try:
            if writer.header is not None:
                writer.path.parent.mkdir(parents=True, exist_ok=False)
                destination = writer.path.open('xb')
                destination.write(MAGIC)
                write_log_bytes(destination, writer.header)
        except (OSError, ValueError, TypeError) as error:
            lose_batch(writer, 0, f'{type(error).__name__}: {error}')
        while not (writer.stopping.is_set() and writer.batches.empty()):
            batch = writer.batches.get()
            if batch is None:
                writer.batches.task_done()
                break
            try:
                if destination is not None:
                    try:
                        write_log_bytes(destination, batch.payload)
                    except (OSError, ValueError, TypeError) as error:
                        lose_batch(writer, batch.batch, f'{type(error).__name__}: {error}')
                        try:
                            destination.close()
                        except OSError as close_error:
                            lose_batch(writer, batch.batch, f'{type(close_error).__name__}: {close_error}')
                        destination = None
            finally:
                batch = None
                writer.batches.task_done()
        if destination is not None and writer.end is not None:
            with writer.lock:
                first_lost = writer.first_lost_batch
                end_bytes = writer.end
            try:
                if first_lost is not None:
                    # Only a failed log needs this cold-path rewrite. The normal
                    # writer never owns or serializes a native record model.
                    end = LogEnd.model_validate_json(end_bytes)
                    end = end.model_copy(update={
                        'complete': False, 'first_lost_batch': first_lost,
                        'evidence': end.evidence.model_copy(update={
                            'event_history_complete': False, 'combat_log_complete': False})})
                    end_bytes = encode_log_record(end)
                    write_log_record(destination, LogGap(first_lost_batch=first_lost, reason=writer.failure or 'lost_batch'))
                write_log_bytes(destination, end_bytes)
            except (OSError, ValueError, TypeError) as error:
                lose_batch(writer, writer.next_batch if first_lost is None else first_lost,
                    f'{type(error).__name__}: {error}')
    finally:
        try:
            if destination is not None:
                destination.close()
        except OSError as error:
            lose_batch(writer, writer.first_lost_batch or 0, f'{type(error).__name__}: {error}')
        finally:
            writer.finished.set()
