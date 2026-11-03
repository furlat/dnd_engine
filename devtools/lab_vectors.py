"""Golden lab sidecar lines for the SDKs (agent_docs/plans/LAB_SIDECAR_SCOPE_2026-11-02.md), written from a real
sidecar on `regions_lab`: the request lines, the reply lines the sidecar answered, and the export file. Both SDKs
decode them by their schema (`lab-sidecar-v1.schema.json`) with no engine import.

    OPUS_MAP=dnd/maps/opus/regions_lab.py PYTHONPATH=. python devtools/lab_vectors.py
"""
import json
from pathlib import Path

from server.lab.__main__ import serve
from server.lab.lab import export, open_lab

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / 'sdk/protocol/lab-vectors'


def main() -> None:
    lab = open_lab('battlefield.xyz_test_map')
    DESTINATION.mkdir(exist_ok=True)
    exported = export(lab)
    (DESTINATION / 'export.json').write_text(exported.model_dump_json(indent=1) + '\n', encoding='utf-8')
    door = next(str(row.look.item_uuid) for row in exported.structure.objects if row.state.is_open is False)
    requests = [
        {'op': 'sight', 'probe': {'position': [11, 1, 0], 'sight_range_cells': 6}},
        {'op': 'sight', 'probe': {'position': [4, 5, 2], 'senses': [{'sense_type': 'Darkvision', 'range_feet': 60}]}},
        {'op': 'path', 'probe': {'position': [17, 7, 0]}, 'waypoints': [[16, 7, 2], [14, 4, 2]]},
        {'op': 'path', 'probe': {'position': [11, 1, 0], 'movement': 'fly', 'movement_feet': 30}, 'waypoints': [[11, 4, 0]]},
        {'op': 'object_open', 'item': door, 'open': True},
        {'op': 'item_damage', 'item': door, 'amount': 1},
        {'op': 'item_destroy', 'item': door},
        {'op': 'jump', 'probe': {'position': [11, 1, 0]}, 'to': [11, 3, 0], 'distance_feet': 15},
        {'op': 'door_place', 'position': [1, 2, 0], 'side': 'east'},
        {'op': 'light_add', 'light': 'lantern', 'position': [11, 1, 0], 'bright_feet': 10, 'dim_feet': 20, 'height_feet': 4},
        {'op': 'light_move', 'light': 'lantern', 'position': [12, 1, 0]},
        {'op': 'tile_remove', 'position': [20, 0, 0]},
        {'op': 'object_open', 'item': '00000000-0000-4000-8000-000000000000', 'open': True},   # refused
    ]
    lines = [json.dumps({'id': number, 'request': request}) for number, request in enumerate(requests, start=1)]
    replies = [serve(lab, line).model_dump_json() for line in lines]
    (DESTINATION / 'requests.jsonl').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (DESTINATION / 'replies.jsonl').write_text('\n'.join(replies) + '\n', encoding='utf-8')
    print(f'{len(lines)} request lines and replies, and the export, in {DESTINATION}')


if __name__ == '__main__':
    main()
