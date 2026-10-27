import assert from 'node:assert/strict';
import test from 'node:test';
import {decode, ProtocolError, type TileSurface, type ObjectState} from '../index.js';

const encoder = new TextEncoder();
const surface: TileSurface = {
  base_material: 'stone', appearance: {appearance_key: 'triskelion.floor.gray-marble-0', decorations: [
    {appearance_key: 'triskelion.stencil.blood_soak', anchor_offset: [0.2, -0.1], quarter_turns: 1}]},
  layers: [{material: 'fabric', coverage: 'threshold', appearance: {
    appearance_key: 'triskelion.covering.blue', quarter_turns: 2}}],
};
const row: ObjectState = {name: 'Wall', map_char: 'W', face_appearances: [{face: 'west',
  appearance: {appearance_key: 'triskelion.wall_lining.white_plaster'}}]};

test('surface and disclosed face appearances survive SDK admission', () => {
  assert.deepEqual(decode('TileSurface', encoder.encode(JSON.stringify(surface))), surface);
  assert.deepEqual(decode('ObjectState', encoder.encode(JSON.stringify(row))), row);
});
for (const coverage of ['large_strip', 'walkable']) {
  test(`unsupported covering ${coverage} is rejected`, () => {
    assert.throws(() => decode('TileSurface', encoder.encode(JSON.stringify({...surface,
      layers: [{...surface.layers![0], coverage}]}))), ProtocolError);
  });
}
