"""Exact public bytes; assigned cursors wait for the committed file prefix."""
import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
import os
from pathlib import Path
import shutil
import struct
from typing import BinaryIO

from server.framing import MAX_PACKET_BYTES


class RecordUnavailable(OSError):
    """A previously committed public record can no longer be read."""


@dataclass(slots=True)
class AudienceSpool:
    path: Path
    file: BinaryIO
    record_count: int = 0
    committed_bytes: int = 0
    assigned_count: int = 0
    assigned_bytes: int = 0


@dataclass(slots=True)
class Recording:
    directory: Path
    quota_per_audience: int
    audiences: dict[str, AudienceSpool]
    # One frame per configured audience per batch, each bounded by MAX_PACKET_BYTES.
    # Include the in-flight batch in this limit; the serial pipe can hold one more.
    pending: deque[dict[str, tuple[int, bytes]]] = field(default_factory=deque)
    outstanding_batches: int = 0
    pending_bytes: int = 0
    writer: asyncio.Task[None] | None = None
    progress: asyncio.Event = field(default_factory=asyncio.Event)
    failure: str | None = None
    closing: bool = False
    wake: Callable[[], None] | None = None


MAX_OUTSTANDING_BATCHES = 2


def open_recording(directory: Path, seats: tuple[str, ...], quota: int) -> Recording:
    directory.mkdir(parents=True, exist_ok=False)
    audiences = {}
    try:
        for seat in seats:
            path = directory / (sha256(seat.encode()).hexdigest() + '.frames')
            audiences[seat] = AudienceSpool(path, path.open('w+b'))
    except BaseException:
        for spool in audiences.values():
            spool.file.close()
            spool.path.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return Recording(directory, quota, audiences)


def has_capacity(recording: Recording) -> bool:
    required = MAX_PACKET_BYTES + 4
    return (all(spool.assigned_bytes + required <= recording.quota_per_audience
                for spool in recording.audiences.values())
        and shutil.disk_usage(recording.directory).free >= required * len(recording.audiences))


def stage_record(recording: Recording, seat: str, sequence: int, payload: bytes) -> tuple[int, int]:
    spool = recording.audiences[seat]
    if sequence != spool.record_count or len(payload) > MAX_PACKET_BYTES:
        raise ValueError('Unexpected public sequence or oversized record')
    position = spool.committed_bytes
    if position + len(payload) + 4 > recording.quota_per_audience:
        raise OSError('Recording quota exhausted')
    spool.file.seek(position)
    spool.file.write(struct.pack('!I', len(payload)))
    spool.file.write(payload)
    spool.file.flush()
    return position, len(payload)


def commit_records(recording: Recording, staged: dict[str, tuple[int, int]]) -> None:
    """Commit an offline caller's synchronous batch, with no background writer."""
    if recording.outstanding_batches:
        raise RuntimeError('Synchronous writes cannot join an asynchronous recording')
    _commit_records(recording, staged)
    for seat in staged:
        spool = recording.audiences[seat]
        spool.assigned_count = spool.record_count
        spool.assigned_bytes = spool.committed_bytes


def _commit_records(recording: Recording, staged: dict[str, tuple[int, int]]) -> None:
    for seat, (position, _) in staged.items():
        spool = recording.audiences[seat]
        if position != spool.committed_bytes:
            raise ValueError('Recording commit does not follow its retained prefix')
    for seat, location in staged.items():
        spool = recording.audiences[seat]
        spool.committed_bytes = location[0] + location[1] + 4
        spool.record_count += 1


def check_recording(recording: Recording) -> None:
    if recording.failure is not None:
        raise OSError(f'Delivery recording writer failed: {recording.failure}')


async def queue_records(recording: Recording, records: dict[str, tuple[int, bytes]]) -> dict[str, tuple[int, int]]:
    """Reserve one complete native reply; only a full bounded queue waits for disk."""
    if not records:
        check_recording(recording)
        return {}
    while recording.outstanding_batches >= MAX_OUTSTANDING_BATCHES:
        check_recording(recording)
        recording.progress.clear()
        await recording.progress.wait()
    check_recording(recording)
    if recording.closing:
        raise OSError('Delivery recording is closing')
    locations = {}
    for seat, (sequence, payload) in records.items():
        spool = recording.audiences[seat]
        if sequence != spool.assigned_count or len(payload) > MAX_PACKET_BYTES:
            raise ValueError('Unexpected public sequence or oversized record')
        if spool.assigned_bytes + len(payload) + 4 > recording.quota_per_audience:
            raise OSError('Recording quota exhausted')
        locations[seat] = spool.assigned_bytes, len(payload)
    for seat, (position, length) in locations.items():
        spool = recording.audiences[seat]
        spool.assigned_count += 1
        spool.assigned_bytes = position + length + 4
    recording.pending.append(records)
    recording.outstanding_batches += 1
    recording.pending_bytes += sum(len(payload) + 4 for _, payload in records.values())
    if recording.writer is None or recording.writer.done():
        recording.writer = asyncio.create_task(_write_pending(recording), name='write-player-spool')
    return locations


def _write_batch(recording: Recording, records: dict[str, tuple[int, bytes]]) -> None:
    staged = {seat: stage_record(recording, seat, sequence, payload)
        for seat, (sequence, payload) in records.items()}
    _commit_records(recording, staged)


async def _write_pending(recording: Recording) -> None:
    while recording.pending:
        records = recording.pending.popleft()
        size = sum(len(payload) + 4 for _, payload in records.values())
        try:
            await asyncio.to_thread(_write_batch, recording, records)
        except Exception as error:
            # Do not retain an exception traceback holding the queued payloads.
            recording.failure = f'{type(error).__name__}: {error}'
            recording.pending.clear()
            recording.outstanding_batches = 0
            recording.pending_bytes = 0
            break
        else:
            recording.outstanding_batches -= 1
            recording.pending_bytes -= size
        finally:
            records = None
            recording.progress.set()
            if recording.wake is not None:
                recording.wake()


async def drain_recording(recording: Recording) -> None:
    """Wait for accepted writes, including when shutdown itself is cancelled."""
    if recording.writer is not None:
        try:
            await asyncio.shield(recording.writer)
        except asyncio.CancelledError:
            await recording.writer
            raise


async def wait_for_record(recording: Recording, seat: str, sequence: int) -> None:
    """An assigned cursor remains pending until its exact bytes commit or fail."""
    spool = recording.audiences[seat]
    if not 0 <= sequence < spool.assigned_count:
        raise RecordUnavailable('Public sequence is not assigned')
    while sequence >= spool.record_count:
        if recording.failure is not None or recording.closing and not recording.outstanding_batches:
            raise RecordUnavailable('Assigned public record could not be committed')
        recording.progress.clear()
        await recording.progress.wait()


def discard_tails(recording: Recording) -> None:
    for spool in recording.audiences.values():
        spool.file.truncate(spool.committed_bytes)


def read_record(recording: Recording, seat: str, sequence: int, *, position: int | None = None) -> bytes:
    location = require_record(recording, seat, sequence, position=position)
    return read_chunk(recording, seat, location, 0, location[1])


def close_recording(recording: Recording) -> None:
    if recording.outstanding_batches:
        raise RuntimeError('Pending delivery writes must drain before close')
    recording.closing = True
    recording.wake = None
    recording.progress.set()
    for spool in recording.audiences.values():
        spool.file.close()


def expire_recording(recording: Recording) -> None:
    """Remove only this game's owned public spool after its retention expires."""
    close_recording(recording)
    for spool in recording.audiences.values():
        spool.path.unlink(missing_ok=True)
        spool.record_count = 0
        spool.committed_bytes = 0
        spool.assigned_count = 0
        spool.assigned_bytes = 0
    recording.directory.rmdir()


def require_record(recording: Recording, seat: str, sequence: int, *,
                   position: int | None = None) -> tuple[int, int]:
    """Locate a retained frame, scanning once unless a stream knows its position."""
    spool = recording.audiences[seat]
    if not 0 <= sequence < spool.record_count:
        raise RecordUnavailable('Public sequence is not retained')
    committed_bytes = spool.committed_bytes
    remaining = sequence if position is None else 0
    position = 0 if position is None else position
    try:
        with spool.path.open('rb') as source:
            if os.fstat(source.fileno()).st_size < committed_bytes:
                raise RecordUnavailable('Committed public record is truncated')
            while True:
                if not 0 <= position <= committed_bytes - 4:
                    raise RecordUnavailable('Public frame is outside the committed prefix')
                source.seek(position)
                header = source.read(4)
                if len(header) != 4:
                    raise RecordUnavailable('Committed public record is truncated')
                length, = struct.unpack('!I', header)
                if length > MAX_PACKET_BYTES or position + length + 4 > committed_bytes:
                    raise RecordUnavailable('Invalid public record length')
                if remaining == 0:
                    return position, length
                position += length + 4
                remaining -= 1
    except RecordUnavailable:
        raise
    except OSError as error:
        raise RecordUnavailable('Public recording is unavailable') from error


def read_chunk(recording: Recording, seat: str, location: tuple[int, int], offset: int, size: int) -> bytes:
    spool = recording.audiences[seat]
    position, length = location
    if position < 0 or position + length + 4 > spool.committed_bytes:
        raise RecordUnavailable('Public frame is outside the committed prefix')
    if offset < 0 or size < 0:
        raise ValueError('Negative public record offset or chunk size')
    count = min(size, length - offset)
    if count < 0:
        raise ValueError('Record offset beyond committed payload')
    try:
        with spool.path.open('rb') as source:
            source.seek(position + 4 + offset)
            result = source.read(count)
    except OSError as error:
        raise RecordUnavailable('Public recording is unavailable') from error
    if len(result) != count:
        raise RecordUnavailable('Committed public record is truncated')
    return result
