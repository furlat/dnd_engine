import assert from 'node:assert/strict';
import test from 'node:test';
import {decode, ProtocolError, type TileSurface, type ObjectState} from '../index.js';

const encoder = new TextEncoder();
const surface: TileSurface = {
  base_material: 'stone', appearance: {appearance_key: 'authored.floor.gray-marble-0', decorations: [
    {appearance_key: 'authored.stencil.blood_soak', anchor_offset: [0.2, -0.1], quarter_turns: 1}]},
  layers: [{material: 'fabric', coverage: 'threshold', appearance: {
    appearance_key: 'authored.covering.blue', quarter_turns: 2}}],
};
const row: ObjectState = {name: 'Wall', map_char: 'W', face_appearances: [{face: 'west',
  appearance: {appearance_key: 'authored.wall_lining.white_plaster'}}]};

test('surface and disclosed face appearances survive SDK admission', () => {
  assert.deepEqual(decode('TileSurface', encoder.encode(JSON.stringify(surface))), surface);
  assert.deepEqual(decode('ObjectState', encoder.encode(JSON.stringify(row))), row);
});

test('roof layout survives SDK admission without artwork fields', () => {
  const roof: TileSurface = {base_material: 'wood', roof: {
    footprint: [[0, 0], [1, 0]], eave_z: 4, openings: [[1, 0]], form: 'gable', ridge_axis: 'x'}};
  assert.deepEqual(decode('TileSurface', encoder.encode(JSON.stringify(roof))), roof);
  assert.throws(() => decode('TileSurface', encoder.encode(JSON.stringify({...roof,
    roof: {...roof.roof, form: 'vendor_a1'}}))), ProtocolError);
});
for (const coverage of ['large_strip', 'walkable']) {
  test(`unsupported covering ${coverage} is rejected`, () => {
    assert.throws(() => decode('TileSurface', encoder.encode(JSON.stringify({...surface,
      layers: [{...surface.layers![0], coverage}]}))), ProtocolError);
  });
}

for (const wall_base of [null, 'none', 'dark-timber', 'redwood', 'gray-stone', 'pale-stone']) {
  test(`owner wall base ${wall_base} survives SDK admission`, () => {
    const look = {item_uuid: '00000000-0000-0000-0000-0000000000c1',
      item_id: 'environment.wall.fantasy_a1', wall_base};
    assert.deepEqual(decode('ObjectLook', encoder.encode(JSON.stringify(look))), look);
    assert.throws(() => decode('ObjectLook', encoder.encode(JSON.stringify({...look,
      wall_base: 'invented'}))), ProtocolError);
    assert.throws(() => decode('ObjectState', encoder.encode(JSON.stringify({...row,
      wall_base}))), ProtocolError);
  });
}
