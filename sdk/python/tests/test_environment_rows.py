"""Environment state a client reads from existing rows: a locked container and a found trap."""
import json

import pytest

from dnd_player.transport import ProtocolError, decode

LOCK_EFFECT = {
    'effect_uuid': '00000000-0000-0000-0000-0000000000a1',
    'behavior_id': 'condition.environment.lock', 'display_name': 'Locked', 'description': 'Locked.',
}
LOCKED_CHEST = {'name': 'Iron-bound chest', 'map_char': 'Ω', 'item_effects': [LOCK_EFFECT]}
FOUND_NEEDLE = {
    'positions': [{'z': 0, 'cells': {'x0': 3, 'y0': 2, 'width': 1, 'height': 1, 'bits': 'AQ=='}}], 'trap_state': 'ready',
    'anchor_item_uuid': '00000000-0000-0000-0000-0000000000c1',
}


def test_a_locked_container_reads_as_one_locked_effect_row():
    assert decode('ObjectState', json.dumps(LOCKED_CHEST).encode()) == LOCKED_CHEST


def test_a_lock_row_cannot_carry_its_dc_or_key():
    with pytest.raises(ProtocolError):
        decode('ItemEffectPresentationState', json.dumps({**LOCK_EFFECT, 'lock_dc': 15}).encode())


def test_a_found_container_trap_reads_as_a_sighting_on_its_container():
    assert decode('SpatialEffectSighting', json.dumps(FOUND_NEEDLE).encode()) == FOUND_NEEDLE


def test_surface_and_disclosed_face_appearances_survive_sdk_admission():
    appearance = {'appearance_key': 'authored.floor.gray-marble-0', 'decorations': [
        {'appearance_key': 'authored.stencil.blood_soak', 'anchor_offset': [0.2, -0.1], 'quarter_turns': 1}]}
    surface = {'base_material': 'stone', 'appearance': appearance, 'layers': [
        {'material': 'fabric', 'coverage': 'threshold', 'appearance': {
            'appearance_key': 'authored.covering.blue', 'quarter_turns': 2}}]}
    assert decode('TileSurface', json.dumps(surface).encode()) == surface
    row = {**LOCKED_CHEST, 'face_appearances': [{'face': 'west', 'appearance': {
        'appearance_key': 'authored.wall_lining.white_plaster'}}]}
    assert decode('ObjectState', json.dumps(row).encode()) == row
    for invalid in ('large_strip', 'walkable'):
        wrong = {**surface, 'layers': [{**surface['layers'][0], 'coverage': invalid}]}
        with pytest.raises(ProtocolError):
            decode('TileSurface', json.dumps(wrong).encode())


def test_roof_layout_survives_sdk_admission_without_artwork_fields():
    surface = {'base_material': 'wood', 'roof': {'footprint': [[0, 0], [1, 0]],
        'eave_z': 4, 'openings': [[1, 0]], 'form': 'gable', 'ridge_axis': 'x'}}
    assert decode('TileSurface', json.dumps(surface).encode()) == surface
    with pytest.raises(ProtocolError):
        decode('TileSurface', json.dumps({**surface,
            'roof': {**surface['roof'], 'form': 'vendor_a1'}}).encode())


@pytest.mark.parametrize("base", (None, "none", "dark-timber", "redwood", "gray-stone", "pale-stone"))
def test_optional_wall_base_is_an_owner_look_selection(base):
    row = {"item_uuid": "00000000-0000-0000-0000-0000000000c1", "item_id": "environment.wall.fantasy_a1", "wall_base": base}
    assert decode("ObjectLook", json.dumps(row).encode()) == row
    with pytest.raises(ProtocolError):
        decode("ObjectLook", json.dumps({**row, "wall_base": "invented"}).encode())
    with pytest.raises(ProtocolError):
        decode("ObjectState", json.dumps({**LOCKED_CHEST, "wall_base": base}).encode())
