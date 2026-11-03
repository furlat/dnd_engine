"""The lab sidecar (agent_docs/plans/LAB_SIDECAR_SCOPE_2026-11-02.md): one built map answering requests with play's
own code, for an audience with no creature and probes with no body.

Boundary: requests in (`answer`, and the process's JSON lines), replies out. Maps: `regions_lab` (bright, two
buildings, a spiral and a timber stair) and Saltstep (dark, lit by its torches).
"""
import json
import os
import subprocess
import sys
from pathlib import Path as FilePath
from uuid import uuid4

import pytest

from dnd.core.gridmap import get_map
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.player.facts import StructureStore
from dnd.player.reduction import apply_structure_rows
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.senses import PERCEPTION_REACH_CELLS, SenseMode, SensesType
from dnd.core.item_types import ItemIntegrity
from dnd.types.world import CardinalDirection, LightLevel
from server.lab.lab import Lab, answer, open_lab
from server.lab.model import (
    Changed, DoorPlace, Export, ItemDamage, ItemDestroy, ItemRemove, Jump, LightAdd, LightMove, LightRemove, MapExport,
    ObjectLight, ObjectOpen, Path, Probe, Route, Seen, Sight, TileRemove, TileSet, WallPlace, WindowPlace)

ROOT = FilePath(__file__).resolve().parents[2]
MAPS = ROOT / 'dnd' / 'maps' / 'opus'
DARKVISION = (SenseMode(sense_type=SensesType.DARKVISION, range_feet=60),)
EAST = CardinalDirection.EAST


@pytest.fixture
def lab_on(monkeypatch):
    def open_map(name: str) -> Lab:
        monkeypatch.setenv('OPUS_MAP', str(MAPS / f'{name}.py'))
        return open_lab('battlefield.xyz_test_map')
    yield open_map
    reset_engine_runtime()


def exported(lab: Lab) -> MapExport:
    reply = answer(lab, Export())
    assert isinstance(reply, MapExport)
    return reply


def changed(lab: Lab, request) -> Changed:
    reply = answer(lab, request)
    assert isinstance(reply, Changed)
    # The light a reply reports is the engine's own tile light after the change.
    for cell in reply.light:
        tile = get_map().get_tile(*cell.position)
        assert tile is not None and tile.resolved_light_level == cell.light, cell
    return reply


def seen(lab: Lab, probe: Probe) -> dict:
    reply = answer(lab, Sight(probe=probe))
    assert isinstance(reply, Seen)
    return {cell.position: cell.light for cell in reply.cells}


def fold(store: StructureStore, reply: Changed) -> None:
    """A client's store after a reply's after-values: rows replace, removals drop."""
    apply_structure_rows(store, reply.structure)
    for position in reply.tiles_removed:
        store.tiles.pop(position, None)
    for identity in reply.objects_removed:
        store.objects.pop(identity, None)
    for identity in reply.connectors_removed:
        store.connectors.pop(identity, None)


def test_the_export_is_the_whole_map_with_its_objects_lights_and_tile_light(lab_on):
    lab = lab_on('saltstep')
    export = exported(lab)
    assert {row.position for row in export.structure.tiles} == {tuple(cell) for cell in get_map().get_all_tiles()}
    assert export.structure.regions
    # Every placed object once: architecture in the structure, everything else among the objects with its state.
    structure = {row.look.item_uuid for row in export.structure.objects}
    others = {row.look.item_uuid: row for row in export.objects}
    assert not structure & others.keys()
    # Each light hangs on a lit object (Saltstep's torches), at the object's height; each lit object has one.
    lit = {identity for identity, row in others.items() if row.state.is_lit}
    assert lit and {light.anchor for light in export.lights} == lit
    assert all(light.lit and light.height_feet > 0 for light in export.lights)
    assert {row.position for row in export.tile_light} == {row.position for row in export.structure.tiles}
    assert any(row.resolved_light is LightLevel.DARKNESS for row in export.tile_light)


def test_edits_reply_with_after_values_that_rebuild_the_structure(lab_on):
    lab = lab_on('regions_lab')
    store = StructureStore()
    apply_structure_rows(store, exported(lab).structure)
    wall = changed(lab, WallPlace(position=(1, 1, 0), side=EAST))
    door = changed(lab, DoorPlace(position=(1, 2, 0), side=EAST))
    window = changed(lab, WindowPlace(position=(1, 3, 0), side=EAST))
    (door_uuid,), (wall_uuid,) = door.placed, wall.placed
    assert window.placed and {row.look.item_uuid for row in window.structure.objects} == set(window.placed)
    opened = changed(lab, ObjectOpen(item=door_uuid, open=True))
    closed = changed(lab, ObjectOpen(item=door_uuid, open=False))
    assert [row.state.is_open for reply in (opened, closed) for row in reply.structure.objects] == [True, False]
    replies = [wall, door, window, opened, closed, changed(lab, ItemDestroy(item=door_uuid)),
               changed(lab, ItemRemove(item=wall_uuid)), changed(lab, TileRemove(position=(20, 0, 0))),
               changed(lab, TileSet(position=(21, 12, 1)))]
    for reply in replies:
        assert reply.cells or reply.objects_removed
        fold(store, reply)
    expected = exported(lab).structure
    assert store.objects == {row.look.item_uuid: row for row in expected.objects}
    assert store.tiles == {row.position: row for row in expected.tiles}
    assert (20, 0, 0) not in store.tiles and (21, 12, 1) in store.tiles and wall_uuid not in store.objects
    # A wall does not open: the request is refused and the revision counts only accepted changes.
    revision = lab.revision
    with pytest.raises(ValueError, match='does not open'):
        answer(lab, ObjectOpen(item=next(iter(store.objects)), open=True))
    assert lab.revision == revision


def test_a_probe_sees_what_a_creature_there_publishes(lab_on):
    lab = lab_on('saltstep')
    creature = Entity.create(uuid4(), 'Watcher', config=EntityConfig())
    creature.senses.sense_modes.append(DARKVISION[0])
    creature.compose_entity()
    Game().deploy_entity(creature, (3, 7, 4))
    for cell in ((3, 7, 4), (16, 16, 6), (24, 19, -2), (11, 9, 8)):
        Entity.update_entity_position(creature, cell)
        creature.update_entity_senses(max_distance=PERCEPTION_REACH_CELLS)   # an encounter's reach
        published = {tuple(int(value) for value in key.split(',')): LightLevel(level)
                     for key, level in creature.senses.get_effective_light_levels(creature.uuid).items()}
        assert seen(lab, Probe(position=cell, senses=DARKVISION)) == published, cell


def test_darkvision_sees_into_the_dark(lab_on):
    lab = lab_on('saltstep')
    dark = {row.position for row in exported(lab).tile_light if row.resolved_light is LightLevel.DARKNESS}
    stand = min(dark)
    plain, sighted = seen(lab, Probe(position=stand)), seen(lab, Probe(position=stand, senses=DARKVISION))
    assert plain.keys() < sighted.keys()
    assert not dark & plain.keys() and dark & sighted.keys()


def test_a_torch_carried_past_a_probe_lights_what_it_sees(lab_on):
    lab = lab_on('saltstep')
    tiles = {row.position: row.resolved_light for row in exported(lab).tile_light}
    # A probe without darkvision on a dark cell whose row holds ten more cells to carry the torch along.
    stand = next(position for position, light in sorted(tiles.items()) if light is LightLevel.DARKNESS
                 and all((position[0] + dx, position[1], position[2]) in tiles for dx in range(-5, 6)))
    x, y, z = stand
    probe = Probe(position=stand)
    before = seen(lab, probe)
    assert changed(lab, LightAdd(light='carried', position=(x - 5, y, z), bright_feet=20, dim_feet=40)).light
    counts = []
    for dx in range(-4, 6):
        changed(lab, LightMove(light='carried', position=(x + dx, y, z)))
        counts.append(len(seen(lab, probe)))
    assert max(counts) > len(before)
    assert changed(lab, LightRemove(light='carried')).light
    assert seen(lab, probe) == before


def test_chests_open_and_torches_go_out_by_their_own_rules(lab_on):
    lab = lab_on('saltstep')
    objects = exported(lab).objects
    chest = next(row.look.item_uuid for row in objects if row.state.name == 'Crypt hoard')
    torch = next(row for row in objects if row.state.is_lit)
    assert [row.state.is_open for row in changed(lab, ObjectOpen(item=chest, open=True)).objects] == [True]
    assert [row.state.is_open for row in changed(lab, ObjectOpen(item=chest, open=False)).objects] == [False]
    out = changed(lab, ObjectLight(item=torch.look.item_uuid, lit=False))
    assert [row.state.is_lit for row in out.objects] == [False] and out.light
    assert torch.look.item_uuid not in {light.anchor for light in exported(lab).lights}
    relit = changed(lab, ObjectLight(item=torch.look.item_uuid, lit=True))
    assert [row.state.is_lit for row in relit.objects] == [True] and relit.light
    with pytest.raises(ValueError, match='is not a torch'):
        answer(lab, ObjectLight(item=chest, lit=True))


def test_a_path_climbs_the_spiral_through_its_waypoints_and_a_flight_lands_directly(lab_on):
    lab = lab_on('regions_lab')
    # From inside the east house (its door is closed: a walk does not open it) up its spiral, then across the
    # upper storey.
    walk = answer(lab, Path(probe=Probe(position=(17, 7, 0)), waypoints=((16, 7, 2), (14, 4, 2))))
    assert isinstance(walk, Route) and walk.reachable
    positions = [step.position for step in walk.steps]
    assert positions[0] == (17, 7, 0) and (16, 7, 2) in positions and positions[-1] == (14, 4, 2)
    assert any(step.connector_id is not None and step.connector_id.startswith('connector.opus.spiral')
               for step in walk.steps)
    flight = answer(lab, Path(probe=Probe(position=(11, 1, 0), movement='fly', movement_feet=30), waypoints=((11, 4, 0),)))
    assert isinstance(flight, Route) and [step.position for step in flight.steps] == [(11, 1, 0), (11, 4, 0)]
    nowhere = answer(lab, Path(probe=Probe(position=(11, 1, 0)), waypoints=((99, 99, 0),)))
    assert isinstance(nowhere, Route) and not nowhere.reachable


def test_the_process_answers_json_lines_naming_their_inputs():
    lines = [json.dumps({'id': 1, 'request': {'op': 'export'}}),
             json.dumps({'id': 2, 'request': {'op': 'sight', 'probe': {'position': [11, 1, 0]}}}),
             'not a request',
             json.dumps({'id': 3, 'request': {'op': 'tile_remove', 'position': [20, 0, 0]}}),
             json.dumps({'id': 4, 'request': {'op': 'object_open', 'item': str(uuid4()), 'open': True}})]
    environment = {**os.environ, 'OPUS_MAP': str(MAPS / 'regions_lab.py')}
    done = subprocess.run([sys.executable, '-m', 'server.lab', '--battlefield', 'battlefield.xyz_test_map'],
                          input='\n'.join(lines) + '\n', capture_output=True, text=True, cwd=ROOT, env=environment,
                          timeout=600, check=True)
    replies = [json.loads(line) for line in done.stdout.splitlines()]
    assert [(reply['id'], reply['ok'], reply['revision']) for reply in replies] == [
        (1, True, 0), (2, True, 0), (None, False, 0), (3, True, 1), (4, False, 1)]
    assert all(reply['map'] == 'battlefield.xyz_test_map: Regions lab' for reply in replies)
    assert replies[1]['request'] == {'op': 'sight', 'probe': {'position': [11, 1, 0], 'senses': [],
        'sight_range_cells': PERCEPTION_REACH_CELLS, 'ordinary_sight': True, 'movement': 'walk', 'movement_feet': None}}
    assert replies[0]['result']['world']['battlefield_name'] == 'Regions lab' and replies[1]['result']['cells']
    assert 'is not an item' in replies[4]['error']


def test_the_clients_saltstep_fixtures(lab_on):
    """The client's destruction request (NDClientGodot-refactor CLIENT_TO_BACKEND_LAB_DESTRUCTION_2026-11-03): on
    Saltstep, with the export's ids, each edit is accepted with its cascade, and the walk through the belfry door
    follows the door."""
    lab = lab_on('saltstep')
    export = exported(lab)
    rows = (*export.structure.objects, *export.objects)
    def at(position, kind, side=None):
        return next(row for row in rows if row.placement.position == position and kind in (row.look.item_id or '')
                    and (side is None or row.placement.boundary_direction is side))
    door, wall = at((23, 19, 6), 'door', CardinalDirection.WEST), at((8, 12, 6), 'wall', CardinalDirection.WEST)
    log, torch = at((22, 22, 6), 'felled_log'), at((19, 19, 6), 'torch')
    def walk():
        reply = answer(lab, Path(probe=Probe(position=(17, 15, 6)), waypoints=((24, 20, 4),)))
        assert isinstance(reply, Route)
        return reply.reachable
    assert not walk()                                        # a closed door blocks a walk
    opened = changed(lab, ObjectOpen(item=door.look.item_uuid, open=True))
    assert [row.state.is_open for row in opened.structure.objects] == [True] and walk()
    broken = changed(lab, ItemDestroy(item=wall.look.item_uuid))
    assert [row.state.integrity for row in broken.structure.objects] == [ItemIntegrity.DESTROYED]
    wreck = changed(lab, ItemDestroy(item=log.look.item_uuid))
    assert [row.state.integrity for row in wreck.objects] == [ItemIntegrity.DESTROYED]
    out = changed(lab, ObjectLight(item=torch.look.item_uuid, lit=False))
    assert out.light and [light.anchor for light in export.lights if light.source in out.lights_removed] == [torch.look.item_uuid]
    roof = next(row.position for row in export.structure.tiles if row.position[2] >= 8 and not get_map().get_objects_at(row.position)
                and any(look.look_id == row.look and look.name == 'Roof' for look in export.structure.tile_looks))
    assert changed(lab, TileRemove(position=roof)).tiles_removed == (roof,)
    assert seen(lab, Probe(position=(20, 20, 6)))
    # Refusals name their rule: an empty cell, a tile something stands on, a second destruction.
    with pytest.raises(ValueError, match='no tile'):
        answer(lab, TileRemove(position=(9, 10, 8)))
    with pytest.raises(ValueError, match='Wood Fence'):
        answer(lab, TileRemove(position=(8, 11, 8)))
    with pytest.raises(ValueError, match='already destroyed'):
        answer(lab, ItemDestroy(item=wall.look.item_uuid))


def test_damage_runs_the_items_hit_points_and_a_jump_its_landing_rule(lab_on):
    lab = lab_on('saltstep')
    wall = next(row for row in exported(lab).structure.objects if 'wall.fantasy' in (row.look.item_id or ''))
    hurt = changed(lab, ItemDamage(item=wall.look.item_uuid, amount=1))
    (row,) = hurt.objects
    assert row.state.current_hit_points is not None and row.state.current_hit_points < (wall.look.maximum_hit_points or 0)
    assert row.state.integrity is ItemIntegrity.INTACT
    landing = answer(lab, Jump(probe=Probe(position=(17, 15, 6)), to=(19, 17, 6), distance_feet=15))
    assert isinstance(landing, Route) and landing.reachable and [step.position for step in landing.steps] == [(17, 15, 6), (19, 17, 6)]
    bench = answer(lab, Jump(probe=Probe(position=(17, 15, 6)), to=(19, 15, 6), distance_feet=15))   # a stone bench there
    far = answer(lab, Jump(probe=Probe(position=(17, 15, 6)), to=(24, 15, 6), distance_feet=15))
    assert isinstance(bench, Route) and not bench.reachable and isinstance(far, Route) and 'beyond' in (far.reason or '')
    air = answer(lab, Path(probe=Probe(position=(17, 15, 6), movement='fly', movement_feet=600), waypoints=((17, 15, 7),)))
    assert isinstance(air, Route) and not air.reachable and 'no support' in (air.reason or '')

