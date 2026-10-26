"""Exact public bytes. Readers see only the committed length-prefixed file."""
from dataclasses import dataclass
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


@dataclass(slots=True)
class Recording:
    directory: Path
    quota_per_audience: int
    audiences: dict[str, AudienceSpool]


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
    return (all(spool.committed_bytes + required <= recording.quota_per_audience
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
    for seat, (position, _) in staged.items():
        spool = recording.audiences[seat]
        if position != spool.committed_bytes:
            raise ValueError('Recording commit does not follow its retained prefix')
    for seat, location in staged.items():
        spool = recording.audiences[seat]
        spool.committed_bytes = location[0] + location[1] + 4
        spool.record_count += 1


def discard_tails(recording: Recording) -> None:
    for spool in recording.audiences.values():
        spool.file.truncate(spool.committed_bytes)


def read_record(recording: Recording, seat: str, sequence: int, *, position: int | None = None) -> bytes:
    location = require_record(recording, seat, sequence, position=position)
    return read_chunk(recording, seat, location, 0, location[1])


def close_recording(recording: Recording) -> None:
    for spool in recording.audiences.values():
        spool.file.close()


def expire_recording(recording: Recording) -> None:
    """Remove only this game's owned public spool after its retention expires."""
    close_recording(recording)
    for spool in recording.audiences.values():
        spool.path.unlink(missing_ok=True)
        spool.record_count = 0
        spool.committed_bytes = 0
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
