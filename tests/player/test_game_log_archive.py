"""The game archive owns a separate copy of exactly the committed seat prefix."""
import asyncio
import json
from uuid import uuid4

from server.game_log_archive import archive_player_spools
from server.recording import (close_recording, commit_records, drain_recording, expire_recording,
    open_recording, queue_records, stage_record)


def test_archive_excludes_an_uncommitted_tail_and_survives_reconnect_expiry(tmp_path):
    recording = open_recording(tmp_path / 'reconnect', ('party',), 1_000_000)
    epoch = uuid4()
    try:
        commit_records(recording, {'party': stage_record(recording, 'party', 0, b'{"initial":true}')})
        expected = recording.audiences['party'].path.read_bytes()
        stage_record(recording, 'party', 1, b'{"uncommitted":true}')
        close_recording(recording)
        assert archive_player_spools(recording, epoch, tmp_path / 'logs')
        archive = tmp_path / 'logs' / str(epoch) / 'players'
        manifest = json.loads((archive / 'manifest.json').read_text())
        row = manifest['audiences']['party']
        assert manifest['complete'] and row['copied'] and row['record_count'] == 1
        assert row['assigned_record_count'] == 1
        assert row['committed_bytes'] == len(expected)
        expire_recording(recording)
        assert not recording.directory.exists()
        assert (archive / row['file']).read_bytes() == expected
    finally:
        close_recording(recording)


def test_failed_pending_write_archives_the_prefix_without_claiming_all_assigned_records(tmp_path):
    async def exercise():
        recording = open_recording(tmp_path / 'reconnect', ('party',), 1_000_000)
        epoch = uuid4()
        try:
            commit_records(recording, {'party': stage_record(recording, 'party', 0, b'initial')})
            spool = recording.audiences['party']
            expected = spool.path.read_bytes()
            # The accepted second record reaches a file that can no longer be written.
            spool.file.close()
            await queue_records(recording, {'party': (1, b'accepted but unwritten')})
            await drain_recording(recording)
            assert recording.failure is not None
            close_recording(recording)

            assert not archive_player_spools(recording, epoch, tmp_path / 'logs')
            archive = tmp_path / 'logs' / str(epoch) / 'players'
            manifest = json.loads((archive / 'manifest.json').read_text())
            row = manifest['audiences']['party']
            assert not manifest['complete'] and row['copied']
            assert row['record_count'] == 1 and row['assigned_record_count'] == 2
            assert row['committed_bytes'] == len(expected)
            expire_recording(recording)
            assert (archive / row['file']).read_bytes() == expected
        finally:
            await drain_recording(recording)
            close_recording(recording)

    asyncio.run(exercise())
