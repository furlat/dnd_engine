"""Real worker exchanges, delivery-spool share, and reconnect read/fold cost.

Instrumentation records the background batch writer including thread scheduling,
write and flush. Exchanges await no disk write; saturation backpressure remains
in their elapsed time. No write is bypassed; reconnect waits for the final prefix
outside its read/decode/fold clock.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from devtools.player_server_acceptance.fixtures import configuration
from dnd.player.reduction import reduce_initialization, reduce_operation
from server import connection, recording as recording_io
from server.protocol import CommandRequest, EndTurnIntent, InitializationResponse, PlayerOperation
from server.recording import close_recording, drain_recording, open_recording, read_record
from server.worker_protocol import Advance, Command, EndGame, Start


async def measure(output: Path, block_limit: int, repeats: int, mode: str) -> dict:
    config = configuration(mode, output)
    seats = tuple(row.seat_id for row in config.assignments)
    recording = open_recording(output / 'spool', seats, config.spool_limit_bytes)
    process = await connection.launch()
    publications = {}
    game_epoch = uuid4()
    rows = []
    blocks = []
    actor_labels = {}
    background_writes = []
    original_to_thread = asyncio.to_thread

    async def timed_to_thread(function, *args, **kwargs):
        started = perf_counter()
        try:
            return await original_to_thread(function, *args, **kwargs)
        finally:
            if function is recording_io._write_batch:
                background_writes.append({'ms': (perf_counter() - started) * 1000,
                    'sequences': {seat: sequence for seat, (sequence, _) in args[1].items()}})

    async def exchange(request):
        started = perf_counter()
        reply, staged, _ = await connection.exchange(process, request, recording)
        elapsed = (perf_counter() - started) * 1000
        if reply.rejection or reply.query_error:
            raise AssertionError(reply.rejection or reply.query_error)
        publications.update((row.seat_id, row) for row in reply.publications)
        rows.append({'kind': request.kind, 'exchange_ms': elapsed,
                     'awaited_disk_ms': 0.0, 'awaited_disk_writes': 0,
                     'payload_bytes': sum(size for _, size in staged.values())})
        return reply

    asyncio.to_thread = timed_to_thread
    try:
        reply = await exchange(Start(game_id='spool-timing', game_epoch=game_epoch,
            audience_ids={seat: uuid4() for seat in seats}, encounter_id=None,
            recipe=config.recipe, assignments=config.assignments, test_seed=2))
        def input_boundary():
            result = {}
            for seat, publication in publications.items():
                identity = publication.boundary.input_actor_uuid
                if identity is not None:
                    if identity not in actor_labels:
                        actor_labels[identity] = len(actor_labels)
                    result[seat] = actor_labels[identity]
            return {'inputs': result, 'lifecycles': {seat: p.boundary.lifecycle
                for seat, p in publications.items()}}

        startup_rows = len(rows)
        while reply.needs_advance:
            reply = await exchange(Advance())
            if len(rows) - startup_rows >= 10000:
                raise RuntimeError('Startup did not reach external input')
        startup_automatic_rows = len(rows) - startup_rows
        startup_automatic = {'signature': input_boundary(), 'exchanges': startup_automatic_rows,
            'exchange_ms': sum(row['exchange_ms'] for row in rows[startup_rows:])}
        for number in range(1, block_limit + 1):
            before = input_boundary()
            first = len(rows)
            active = next((row for row in publications.values()
                           if row.boundary.input_actor_uuid is not None), None)
            if active is None:
                break
            reply = await exchange(Command(seat_id=active.seat_id, request=CommandRequest(
                command_number=number, actor_uuid=active.boundary.input_actor_uuid,
                state_revision=active.state_revision, intent=EndTurnIntent())))
            while reply.needs_advance:
                reply = await exchange(Advance())
                if len(rows) - first >= 10000:
                    raise RuntimeError('Automatic play did not return to external input')
            blocks.append({'signature': {'before': before, 'after': input_boundary()},
                'first_row': first, 'exchanges': len(rows) - first,
                'automatic_advances': len(rows) - first - 1,
                'exchange_ms': sum(row['exchange_ms'] for row in rows[first:])})
        await drain_recording(recording)
        reconnect = []
        for _ in range(repeats):
            started = perf_counter()
            count = size = 0
            for seat in seats:
                raw = read_record(recording, seat, 0)
                initial = InitializationResponse.model_validate_json(raw)
                state = reduce_initialization(initial.initialization, content_additions=initial.content_additions)
                count += 1
                size += len(raw)
                position = len(raw) + 4
                for sequence in range(1, publications[seat].cursor.sequence + 1):
                    raw = read_record(recording, seat, sequence, position=position)
                    state = reduce_operation(state, PlayerOperation.model_validate_json(raw))
                    count += 1
                    size += len(raw)
                    position += len(raw) + 4
            reconnect.append({'ms': (perf_counter() - started) * 1000, 'records': count, 'bytes': size})
        # Finish the native diagnostic after all measured work. Closing stdin
        # alone is an abort, and cannot provide a complete objective log.
        ended, staged, _ = await connection.exchange(process, EndGame(game_epoch=game_epoch), recording)
        if ended.ended_epoch != game_epoch:
            raise AssertionError('Worker did not finish the measured game')
        summaries = {}
        for kind in sorted({row['kind'] for row in rows}):
            samples = [row for row in rows if row['kind'] == kind]
            summaries[kind] = {field: {'median': median(row[field] for row in samples),
                'spread': max(row[field] for row in samples) - min(row[field] for row in samples)}
                for field in ('exchange_ms', 'awaited_disk_ms')}
        return {'rows': rows, 'summary': summaries, 'reconnect': reconnect,
                'semantic_blocks': blocks, 'requested_semantic_blocks': block_limit,
                'startup_automatic': startup_automatic,
                'semantic_scope': 'Each EndTurn plus all automatic advances until the next external input or terminal boundary',
                'background_spool_batches': background_writes,
                'spool_clock': 'No disk writes are awaited by exchange; background thread scheduling/write/flush is reported separately. Queue saturation is included in exchange_ms.',
                'source': str(Path(__file__).resolve().parents[2]), 'load': os.getloadavg(),
                'configuration': mode, 'measured_exchanges': len(rows) - 1,
                'ended_epoch': str(game_epoch), 'workload': 'Four goblins; real EndTurn/Advance exchanges, no spell commands', 'reconnect_scope': 'Disk read, decode and reference fold; route correctness is checked separately'}
    finally:
        asyncio.to_thread = original_to_thread
        await connection.close(process)
        await drain_recording(recording)
        close_recording(recording)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--blocks', type=int, default=100, help='Maximum complete EndTurn-to-next-input blocks')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--configuration', choices=('mixed', 'two_sides'), default='two_sides')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    result = asyncio.run(measure(args.output, args.blocks, args.repeats, args.configuration))
    (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'summary': result['summary'], 'reconnect': result['reconnect']}))


if __name__ == '__main__':
    main()
