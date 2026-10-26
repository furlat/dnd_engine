"""Accepted cursors survive delayed disk writes; failures still end the game.

Boundaries: the exact recording, native command receipt and normal shutdown.
Inputs: real frames/EndTurn with an explicitly stalled or unavailable file.
Outputs: early assigned receipt, eventual exact bytes, bounded backpressure,
cancellable readers, drained close and a failed game on storage failure.
"""

import asyncio
import threading
from uuid import uuid4

import httpx
import pytest

from devtools.player_server_acceptance.fixtures import configuration
from dnd.player.audience import PlayerAudience
from server import host as owner, protocol as wire
from server.app import create_app
from server.config import SeatCredential, ServerConfig
from server.recording import (close_recording, drain_recording, open_recording,
    queue_records, read_record, wait_for_record)
from server.worker_protocol import Publication
from tests.player.test_service_reuse import admit_end_turn, ready


class StalledFile:
    """A real file with controllable external write latency, not a spool mock."""

    def __init__(self, source):
        self.source = source
        self.loop = asyncio.get_running_loop()
        self.entered = asyncio.Event()
        self.release = threading.Event()

    def seek(self, position):
        return self.source.seek(position)

    def write(self, value):
        self.loop.call_soon_threadsafe(self.entered.set)
        self.release.wait()
        return self.source.write(value)

    def flush(self):
        return self.source.flush()

    def close(self):
        return self.source.close()


def test_initialization_waits_for_assigned_bytes_and_http_cancellation_keeps_them(tmp_path):
    async def exercise():
        token = 'delayed-recording-credential'
        app = create_app(ServerConfig(credentials=(SeatCredential(seat_id='party', token=token),),
            spool_directory=tmp_path))
        host = app.state.player_host
        seat = host.seats['party']
        actor = uuid4()
        seat.publication = Publication(seat_id='party', cursor=owner.cursor(host, seat, 0),
            state_revision='initial', audience=PlayerAudience((actor,), (actor,)), content_revision='public',
            boundary=wire.BoundaryState(lifecycle='waiting_for_human', input_actor_uuid=actor, state_revision='initial'))
        attachment = owner.attach(host, seat, wire.AttachmentRequest(acquisition_id=uuid4(), expected_attachment_epoch=None))
        headers = {'Authorization': f'Bearer {token}', 'X-Game-Epoch': str(host.epoch),
            'X-Audience-Id': str(seat.audience_id), 'X-Attachment-Epoch': str(attachment.attachment_epoch)}
        spool = host.recording.audiences['party']
        disk = StalledFile(spool.file)
        spool.file = disk
        payload = b'{"delayed":true}'
        try:
            await queue_records(host.recording, {'party': (0, payload)})
            await asyncio.wait_for(disk.entered.wait(), 5)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                started = asyncio.Event()
                async def request():
                    started.set()
                    return await client.get('/api/v1/games/encounter/initialization', headers=headers)
                cancelled = asyncio.create_task(request())
                await started.wait()
                assert not cancelled.done()
                cancelled.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await cancelled
                delivered = asyncio.create_task(request())
                disk.release.set()
                response = await asyncio.wait_for(delivered, 5)
                assert response.status_code == 200 and response.content == payload
                assert seat.attachment.highest_sent == 0
        finally:
            disk.release.set()
            await owner.shutdown(host)
    asyncio.run(exercise())


def test_pending_readers_cancel_independently_and_full_queue_applies_backpressure(tmp_path):
    async def exercise():
        recording = open_recording(tmp_path / 'frames', ('party',), 10_000)
        spool = recording.audiences['party']
        disk = StalledFile(spool.file)
        spool.file = disk
        try:
            await queue_records(recording, {'party': (0, b'initial')})
            await asyncio.wait_for(disk.entered.wait(), 5)
            await queue_records(recording, {'party': (1, b'operation')})
            queued = asyncio.Event()
            async def third():
                queued.set()
                return await queue_records(recording, {'party': (2, b'last')})
            third_write = asyncio.create_task(third())
            await queued.wait()
            assert not third_write.done() and spool.assigned_count == 2

            entered = asyncio.Event()
            async def reader():
                entered.set()
                await wait_for_record(recording, 'party', 1)
                return read_record(recording, 'party', 1)
            canceled = asyncio.create_task(reader())
            await entered.wait()
            canceled.cancel()
            with pytest.raises(asyncio.CancelledError):
                await canceled
            surviving = asyncio.create_task(reader())
            assert spool.record_count == 0
            disk.release.set()
            await asyncio.wait_for(third_write, 5)
            assert await asyncio.wait_for(surviving, 5) == b'operation'
            await drain_recording(recording)
            assert [read_record(recording, 'party', index) for index in range(3)] == [b'initial', b'operation', b'last']
            assert spool.record_count == spool.assigned_count == 3
        finally:
            disk.release.set()
            await drain_recording(recording)
            close_recording(recording)
    asyncio.run(exercise())


def test_cancelled_retirement_finishes_the_accepted_write_before_closing(tmp_path, monkeypatch):
    monkeypatch.setattr(owner, 'GAME_LOG_DIRECTORY', tmp_path / 'logs')
    async def exercise():
        host = owner.create_host(configuration('two_sides', tmp_path))
        spool = host.recording.audiences['amber']
        disk = StalledFile(spool.file)
        spool.file = disk
        try:
            await queue_records(host.recording, {'amber': (0, b'accepted')})
            await asyncio.wait_for(disk.entered.wait(), 5)
            started = asyncio.Event()
            async def retire():
                started.set()
                await owner.retire_recording(host)
            closing = asyncio.create_task(retire())
            await started.wait()
            closing.cancel()
            assert not disk.source.closed
            disk.release.set()
            with pytest.raises(asyncio.CancelledError):
                await closing
            assert host.retired and host.native_done.is_set() and disk.source.closed
            assert read_record(host.recording, 'amber', 0) == b'accepted'
            assert await host.archive_task
        finally:
            disk.release.set()
            await owner.shutdown(host)
    asyncio.run(exercise())


@pytest.mark.parametrize('disk_failure', (False, True))
def test_real_command_receipt_precedes_disk_commit_and_disk_failure_wakes_owner(tmp_path, monkeypatch, disk_failure):
    monkeypatch.setenv('DND_GAME_LOG_DIRECTORY', str(tmp_path / 'logs'))
    monkeypatch.setattr(owner, 'GAME_LOG_DIRECTORY', tmp_path / 'logs')
    async def exercise():
        app = create_app(configuration('two_sides', tmp_path))
        host = app.state.player_host
        host.task = asyncio.create_task(owner.run(host))
        disk = None
        try:
            await ready(host)
            await drain_recording(host.recording)
            active = next(seat for seat in host.seats.values()
                if seat.publication.boundary.input_actor_uuid is not None)
            spool = host.recording.audiences[active.seat_id]
            previous = spool.record_count
            disk = StalledFile(spool.file)
            spool.file = disk
            seat = admit_end_turn(host)
            await asyncio.wait_for(disk.entered.wait(), 5)
            async with asyncio.timeout(5):
                async with host.changed:
                    await host.changed.wait_for(lambda: seat.receipts[1].receipt.kind != 'pending')
            receipt = seat.receipts[1].receipt
            assert receipt.kind == 'committed'
            assert receipt.cursor.sequence >= previous
            assert spool.record_count == previous and spool.assigned_count > previous
            if disk_failure:
                disk.source.close()
            disk.release.set()
            if disk_failure:
                async with asyncio.timeout(5):
                    async with host.changed:
                        await host.changed.wait_for(lambda: host.failure is not None)
                assert owner.snapshot(host, seat).boundary.lifecycle == 'failed'
                assert spool.record_count == previous
            else:
                await wait_for_record(host.recording, seat.seat_id, receipt.cursor.sequence)
                operation = wire.PlayerOperation.model_validate_json(
                    read_record(host.recording, seat.seat_id, receipt.cursor.sequence))
                assert operation.cursor == receipt.cursor and operation.command_number == 1
                await owner.end_game(host)
                assert host.retired and host.failure is None
                assert all(row.assigned_count == row.record_count for row in host.recording.audiences.values())
        finally:
            if disk is not None:
                disk.release.set()
            await owner.shutdown(host)
    asyncio.run(exercise())


def test_background_disk_failure_ends_an_idle_native_owner(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_GAME_LOG_DIRECTORY', str(tmp_path / 'logs'))
    monkeypatch.setattr(owner, 'GAME_LOG_DIRECTORY', tmp_path / 'logs')
    async def exercise():
        host = owner.create_host(configuration('two_sides', tmp_path))
        spool = host.recording.audiences['amber']
        disk = StalledFile(spool.file)
        spool.file = disk
        host.task = asyncio.create_task(owner.run(host))
        try:
            await ready(host)
            await asyncio.wait_for(disk.entered.wait(), 5)
            assert host.pending is None and not host.needs_advance and not host.queries
            disk.source.close()
            disk.release.set()
            async with asyncio.timeout(5):
                async with host.changed:
                    await host.changed.wait_for(lambda: host.failure is not None)
                await host.native_done.wait()
            assert host.retired and host.process is None
            assert all(owner.snapshot(host, seat).boundary.lifecycle == 'failed' for seat in host.seats.values())
        finally:
            disk.release.set()
            await owner.shutdown(host)
    asyncio.run(exercise())
