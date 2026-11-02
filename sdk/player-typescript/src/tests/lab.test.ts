import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {decodeLab, validate, ProtocolError, type Lab} from '../index.js';

// Golden lines from a real sidecar on regions_lab (devtools/lab_vectors.py), decoded by the lab's own schema; their
// nested rows are the player API's own.
const vectors = new URL('../../../protocol/lab-vectors/', import.meta.url);
const encoder = new TextEncoder();
const lines = (name: string) => readFileSync(new URL(name, vectors), 'utf8').split('\n').filter((line) => line);

test('every golden line and the export decode', () => {
  const requests = lines('requests.jsonl').map((line) => decodeLab<Lab.Envelope>('Envelope', encoder.encode(line)));
  const replies = lines('replies.jsonl').map((line) => decodeLab<Lab.Reply>('Reply', encoder.encode(line)));
  assert.deepEqual(replies.map((reply) => reply.id), requests.map((request) => request.id));
  const revisions = replies.map((reply) => reply.revision);
  assert.deepEqual(revisions, [...revisions].sort((a, b) => a - b));
  assert.equal(replies.at(-1)?.ok, false);
  for (const reply of replies) {
    if (reply.ok && reply.result && 'structure' in reply.result) validate('StructureRows', reply.result.structure);
  }
  const exported = decodeLab<Lab.MapExport>('MapExport', readFileSync(new URL('export.json', vectors)));
  assert.equal(exported.world.battlefield_name, 'Regions lab');
  assert.ok(exported.structure.tiles && exported.structure.tiles.length > 0);
});

test('a line off the schema is refused', () => {
  assert.throws(() => decodeLab('Envelope', encoder.encode('{"id": 1, "request": {"op": "teleport"}}')), ProtocolError);
  assert.throws(() => decodeLab('Unknown', encoder.encode('{}')), ProtocolError);
});
