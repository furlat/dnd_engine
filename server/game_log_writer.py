"""One bounded, non-blocking producer queue and disk writer per native game."""

from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread

from dnd.player.game_log import MAGIC, LogBatch, LogEnd, LogGap, LogHeader, write_log_record
from server.game_log_config import GAME_LOG_DIRECTORY


@dataclass(slots=True)
class GameLogWriter:
    path: Path
    header: LogHeader
    batches: Queue[LogBatch]
    stopping: Event = field(default_factory=Event)
    finished: Event = field(default_factory=Event)
    lock: Lock = field(default_factory=Lock)
    end: LogEnd | None = None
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
    writer = GameLogWriter(directory / str(header.game_epoch) / 'objective.dndlog', header, Queue(queue_batches))
    writer.thread = Thread(target=run_game_log_writer, args=(writer,), name=f'game-log-{header.game_epoch}', daemon=True)
    writer.thread.start()
    return writer


def submit_batch(writer: GameLogWriter, batch: LogBatch) -> bool:
    """Never wait for disk or queue capacity. Loss does not stop the game."""
    if writer.stopping.is_set():
        lose_batch(writer, batch.batch, 'log_closed')
        return False
    if any(not version.coded for version in batch.versions):
        lose_batch(writer, batch.batch, 'uncoded_event')
    try:
        writer.batches.put_nowait(batch)
    except Full:
        lose_batch(writer, batch.batch, 'queue_full')
        return False
    return True


def finish_game_log(writer: GameLogWriter, end: LogEnd | None) -> None:
    """Signal the final record without waiting on the game loop."""
    with writer.lock:
        if end is not None and writer.end is None:
            writer.end = end
    writer.stopping.set()


def close_game_log(writer: GameLogWriter) -> None:
    """World teardown drains the thread; an aborted game gets no invented end."""
    finish_game_log(writer, None)
    if writer.thread is not None:
        writer.thread.join()


def run_game_log_writer(writer: GameLogWriter) -> None:
    destination = None
    try:
        try:
            writer.path.parent.mkdir(parents=True, exist_ok=False)
            destination = writer.path.open('xb')
            destination.write(MAGIC)
            write_log_record(destination, writer.header)
        except (OSError, ValueError, TypeError) as error:
            lose_batch(writer, 0, f'{type(error).__name__}: {error}')
        while True:
            try:
                batch = writer.batches.get(timeout=0.1)
            except Empty:
                if writer.stopping.is_set():
                    break
                continue
            try:
                if destination is not None:
                    try:
                        write_log_record(destination, batch)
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
                end = writer.end.model_copy(update={
                    'complete': writer.end.complete and first_lost is None,
                    'first_lost_batch': first_lost,
                    'evidence': writer.end.evidence.model_copy(update={
                        'event_history_complete': writer.end.evidence.event_history_complete and first_lost is None,
                        'combat_log_complete': writer.end.evidence.combat_log_complete and first_lost is None})})
            try:
                if first_lost is not None:
                    write_log_record(destination, LogGap(first_lost_batch=first_lost, reason=writer.failure or 'lost_batch'))
                write_log_record(destination, end)
            except (OSError, ValueError, TypeError) as error:
                lose_batch(writer, first_lost or 0, f'{type(error).__name__}: {error}')
    finally:
        try:
            if destination is not None:
                destination.close()
        except OSError as error:
            lose_batch(writer, writer.first_lost_batch or 0, f'{type(error).__name__}: {error}')
        finally:
            writer.finished.set()
