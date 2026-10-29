"""Compare the real XYZ SDK recordings with every objective-log publication."""
import argparse
import json
from pathlib import Path
import struct

from pydantic import TypeAdapter

from dnd.player.facts import PlayerState
from dnd.player.game_log import LogBatch, LogEnd, read_game_log
from dnd.player.game_replay import replay_game_log
from dnd.player.reduction import reduce_initialization, reduce_operation
from server.protocol import InitializationResponse, PlayerOperation


STATE = TypeAdapter(PlayerState)


def check(directory: Path, objective: Path) -> dict:
    end = None
    for record in read_game_log(objective):
        end = record
    assert isinstance(end, LogEnd) and end.complete, 'Objective log did not finish completely'
    archive = objective.parent / 'players'
    manifest = json.loads((archive / 'manifest.json').read_text())
    assert manifest['complete'], manifest
    for seat, entry in manifest['audiences'].items():
        assert entry['copied'] and entry['record_count'] == entry['assigned_record_count']
        with (archive / entry['file']).open('rb') as source:
            for sequence in range(entry['record_count']):
                length, = struct.unpack('!I', source.read(4))
                raw = source.read(length)
                assert raw == (directory / seat / f'{sequence:06}.json').read_bytes(), (seat, sequence)
            assert source.tell() == entry['committed_bytes'] and not source.read(1)
    publication_batches = {record.batch: record.boundary.publications
        for record in read_game_log(objective) if isinstance(record, LogBatch)}
    # Recorded seat receipts suffice; offline evidence must not carry server credentials.
    external_seats = {path.parent.name for path in directory.glob('*/result.json')}
    assert external_seats, 'No independently recorded player seats'
    states = {}
    counts = {}
    last_sequences = {}
    events = {}
    for frame in replay_game_log(objective):
        for publication in publication_batches[frame.batch]:
            seat = publication.seat_id
            if seat not in external_seats:
                continue
            path = directory / seat / f'{publication.sequence:06}.json'
            raw = path.read_bytes()
            if publication.sequence == 0:
                packet = InitializationResponse.model_validate_json(raw)
                states[seat] = reduce_initialization(packet.initialization, content_additions=packet.content_additions)
                events[seat] = []
            else:
                packet = PlayerOperation.model_validate_json(raw)
                states[seat] = reduce_operation(states[seat], packet)
                for lineage in packet.lineages:
                    for node in lineage.events:
                        if node.fact is not None:
                            events[seat].append(TypeAdapter(type(node.fact)).dump_python(node.fact, mode='json'))
            live, replay = STATE.dump_python(states[seat], mode='json'), STATE.dump_python(frame.states[seat], mode='json')
            assert live == replay, (seat, publication.sequence,
                [key for key in live if live[key] != replay[key]])
            counts[seat] = counts.get(seat,0) + 1
            last_sequences[seat] = publication.sequence
    for seat, state in states.items():
        receipt = json.loads((directory / seat / 'result.json').read_text())
        assert counts[seat] == receipt['records']
        assert last_sequences[seat] == receipt['final_cursor']['sequence']
    return dict(publications=counts, complete=True, player_archives_verified=True, seats={seat:dict(
        tiles=len(state.tiles), levels=sorted({p[2] for p in state.tiles}),
        actors=[dict(name=actor.name,position=actor.last_visual_position,hp=actor.normal_hp)
                for actor in state.actors.values()],
        committed_steps=[row for row in events[seat] if row['kind']=='step' and row['committed']])
        for seat,state in states.items()})


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('recording',type=Path)
    parser.add_argument('objective',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=check(args.recording,args.objective)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(result['publications'])
