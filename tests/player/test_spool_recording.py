"""The retained file is the reconnect source, including across partial writes."""
import struct

import pytest

from server.recording import (
    RecordUnavailable, close_recording, commit_records, discard_tails,
    open_recording, read_chunk, read_record, require_record, stage_record,
)


def test_committed_prefix_reads_forward_and_reconnects_without_exposing_a_staged_tail(tmp_path):
    recording = open_recording(tmp_path / 'recording', ('party',), 2_000_000)
    payloads = [b'initial'] + [bytes([number]) * (number * 1025) for number in range(1, 30)]
    try:
        for sequence, payload in enumerate(payloads):
            commit_records(recording, {'party': stage_record(recording, 'party', sequence, payload)})
        stage_record(recording, 'party', len(payloads), b'uncommitted')
        with pytest.raises(RecordUnavailable, match='not retained'):
            read_record(recording, 'party', len(payloads))
        position = 0
        for sequence, payload in enumerate(payloads):
            assert read_record(recording, 'party', sequence, position=position) == payload
            position += len(payload) + 4
        # A fresh connection finds its first retained frame from the same bytes.
        location = require_record(recording, 'party', 17)
        recovered = b''.join(read_chunk(recording, 'party', location, offset, 4096)
            for offset in range(0, location[1], 4096))
        assert recovered == payloads[17]
        discard_tails(recording)
        assert recording.audiences['party'].path.read_bytes() == b''.join(
            struct.pack('!I', len(payload)) + payload for payload in payloads)
        commit_records(recording, {'party': stage_record(recording, 'party', len(payloads), b'final')})
        assert read_record(recording, 'party', len(payloads), position=position) == b'final'
    finally:
        close_recording(recording)


@pytest.mark.parametrize('retained_bytes', (2, 7, 12))
def test_truncated_committed_prefix_is_unavailable_on_reconnect(tmp_path, retained_bytes):
    recording = open_recording(tmp_path / 'recording', ('party',), 1000)
    try:
        for sequence, payload in enumerate((b'first', b'second')):
            commit_records(recording, {'party': stage_record(recording, 'party', sequence, payload)})
        recording.audiences['party'].file.truncate(retained_bytes)
        with pytest.raises(RecordUnavailable, match='truncated'):
            require_record(recording, 'party', 0)
    finally:
        close_recording(recording)
