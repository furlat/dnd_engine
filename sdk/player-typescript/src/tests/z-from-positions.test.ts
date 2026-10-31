import assert from 'node:assert/strict';
import test from 'node:test';
import {decode, ProtocolError} from '../index.js';

const encoder = new TextEncoder();
// Schema 27: a tile's Z is its position, never a changed scalar.
test('a tile field update carries changed scalars', () => {
  const update = {position: [1, 0, 2], changes: {walking_cost: 2}};
  assert.deepEqual(decode('TileFieldUpdate', encoder.encode(JSON.stringify(update))), update);
});
test('a tile field update naming elevation_steps is rejected', () => {
  const update = {position: [1, 0, 2], changes: {elevation_steps: 2}};
  assert.throws(() => decode('TileFieldUpdate', encoder.encode(JSON.stringify(update))), ProtocolError);
});
