"""The lab sidecar's lines and export decode by its own schema (`lab-sidecar-v1.schema.json`): golden lines from a
real sidecar on regions_lab (devtools/lab_vectors.py), with no engine import. Their nested rows are the player
API's own, and decode as such."""
from pathlib import Path

import pytest

from dnd_player.choices import ProtocolError
from dnd_player.transport import decode_lab, validate

VECTORS = Path(__file__).resolve().parents[2] / 'protocol' / 'lab-vectors'


def test_every_golden_line_and_the_export_decode():
    requests = [decode_lab('Envelope', line) for line in (VECTORS / 'requests.jsonl').read_bytes().splitlines()]
    replies = [decode_lab('Reply', line) for line in (VECTORS / 'replies.jsonl').read_bytes().splitlines()]
    assert [reply['id'] for reply in replies] == [request['id'] for request in requests]
    assert [reply['request']['op'] for reply in replies] == [request['request']['op'] for request in requests]
    revisions = [reply['revision'] for reply in replies]
    assert revisions == sorted(revisions) and not replies[-1]['ok']
    for reply in replies:
        if reply['ok'] and 'structure' in reply['result']:
            validate('StructureRows', reply['result']['structure'])
    export = decode_lab('MapExport', (VECTORS / 'export.json').read_bytes())
    assert export['world']['battlefield_name'] == 'Regions lab' and export['structure']['tiles']
    validate('StructureRows', export['structure'])


def test_a_line_off_the_schema_is_refused():
    with pytest.raises(ProtocolError):
        decode_lab('Envelope', b'{"id": 1, "request": {"op": "teleport"}}')
    with pytest.raises(ProtocolError):
        decode_lab('Unknown', b'{}')
