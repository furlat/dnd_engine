"""Authored display regions reach the cold world as the map's author grouped them: the regions lab's two buildings,
their storeys and rooms, built the way the client gets an opus map (battlefield.xyz_test_map with OPUS_MAP).
Client request: NDClientGodot FULL_MAP_AND_DISPLAY_REGIONS_BACKEND_SCOPE_2026-11-02, section 3."""
from pathlib import Path

import pytest
from pydantic import TypeAdapter

import dnd.maps.opus as opus
from dnd.core.base_block import BaseBlock
from dnd.core.events import EventQueue, SpatialChangeEvent, WorldInitializedEvent
from dnd.core.gridmap import get_map
from dnd.core.traversal_connectors import TraversalConnector
from dnd.items.environment import DirectionalDoor
from dnd.maps.opus.kit import Site
from dnd.player.event_record import RecordedEvent
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.types.world import CardinalDirection

LAB = Path(opus.__path__[0]) / 'regions_lab.py'
EAST, WEST, NORTH, SOUTH = (CardinalDirection.EAST, CardinalDirection.WEST, CardinalDirection.NORTH,
                            CardinalDirection.SOUTH)
DELTA = {NORTH: (0, 1), SOUTH: (0, -1), EAST: (1, 0), WEST: (-1, 0)}
OPPOSITE = {NORTH: SOUTH, SOUTH: NORTH, EAST: WEST, WEST: EAST}


@pytest.fixture
def lab(monkeypatch):
    reset_engine_runtime()
    monkeypatch.setenv('OPUS_MAP', str(LAB))
    built = build_battlefield('battlefield.xyz_test_map')
    world, = (event for _, event in EventQueue.iter_events_since(0) if isinstance(event, WorldInitializedEvent))
    yield built, world, {region.region_id: region for region in world.regions}
    reset_engine_runtime()


def stair(authored: str) -> TraversalConnector:
    connector = get_map().get_connector_by_authored_id(authored)
    assert connector is not None, authored
    return connector


def boundary_objects(x0: int, y0: int, x1: int, y1: int, z: int) -> set:
    """Every object standing on the rectangle's outer edges at z, placed from either side of the edge."""
    edges = {((x, y0), SOUTH) for x in range(x0, x1 + 1)} | {((x, y1), NORTH) for x in range(x0, x1 + 1)} \
        | {((x0, y), WEST) for y in range(y0, y1 + 1)} | {((x1, y), EAST) for y in range(y0, y1 + 1)}
    edges |= {((x + DELTA[side][0], y + DELTA[side][1]), OPPOSITE[side]) for (x, y), side in edges}
    return {placement.object_uuid for placement in get_map().iter_object_placements()
            if placement.position[2] == z and (placement.position[:2], placement.boundary_direction) in edges}


def test_the_labs_regions_are_its_buildings_storeys_and_rooms(lab):
    _, world, regions = lab
    assert {name: (region.kind, region.parent_id) for name, region in regions.items()} == {
        'west': ('building', None),
        'west.ground': ('storey', 'west'),
        'west.ground.hall': ('room', 'west.ground'), 'west.ground.kitchen': ('room', 'west.ground'),
        'west.upper': ('storey', 'west'), 'west.upper.loft': ('room', 'west.upper'),
        'east': ('building', None),
        'east.ground': ('storey', 'east'), 'east.ground.room': ('room', 'east.ground'),
        'east.upper': ('storey', 'east'), 'east.upper.room': ('room', 'east.upper')}
    # The paving outside is outdoors: no region holds it.
    assert not any((11, 1, 0) in region.cells for region in world.regions)


def test_a_rooms_cells_are_its_floor_supports(lab):
    _, _, regions = lab
    grid = get_map()
    hall, kitchen, loft = regions['west.ground.hall'], regions['west.ground.kitchen'], regions['west.upper.loft']
    assert set(hall.cells) == {(x, y, 0) for x in range(2, 6) for y in range(3, 9)}
    assert set(kitchen.cells) == {(x, y, 0) for x in range(6, 10) for y in range(3, 9)}
    well = {(x, y, 2) for x in (7, 8) for y in (5, 6, 7)}
    assert set(loft.cells) == {(x, y, 2) for x in range(2, 10) for y in range(3, 9)} - well
    assert set(loft.openings) == well and not any(grid.has_tile(*cell) for cell in well)
    assert all(grid.has_tile(*cell) for region in regions.values() for cell in region.cells)
    assert set(regions['west.ground'].cells) == set(hall.cells) | set(kitchen.cells)
    assert (hall.base_height_steps, hall.top_height_steps) == (0, 2)
    assert (loft.base_height_steps, loft.top_height_steps) == (2, 4)


def test_a_stairs_connector_belongs_to_both_storeys(lab):
    _, _, regions = lab
    for lower, upper in (('west.ground', 'west.upper'), ('east.ground', 'east.upper')):
        shared = set(regions[lower].connectors) & set(regions[upper].connectors)
        assert shared, (lower, upper)
        for authored in shared:
            ends = {end.position for end in stair(authored).endpoints}
            assert len(ends & set(regions[lower].cells)) == len(ends & set(regions[upper].cells)) == 1, authored
    # The timber flight's body stands in both west storeys.
    lanes = set(regions['west.ground'].connectors)
    body, = {stair(authored).owner_uuid for authored in lanes}
    assert body in regions['west.ground'].members and body in regions['west.upper'].members
    # The east flight leaves the upper storey through the hatch and lands on the roof terrace.
    flight = set(regions['east.upper'].connectors) - set(regions['east.ground'].connectors)
    assert flight
    for authored in flight:
        ends = {end.position for end in stair(authored).endpoints}
        assert ends & set(regions['east.upper'].cells) and ends & set(regions['east'].roof_cells)


def test_a_rooms_members_are_its_boundary_objects_and_a_shared_wall_is_both_rooms(lab):
    _, _, regions = lab
    hall, kitchen = regions['west.ground.hall'], regions['west.ground.kitchen']
    seam = boundary_objects(5, 3, 5, 8, 0) & boundary_objects(6, 3, 6, 8, 0)
    assert len(seam) == 6                                     # five walls and the door between the rooms
    assert set(hall.members) & set(kitchen.members) == seam
    # Window frames and their inserts included; the hall has no stair, the kitchen also lists its flight's body.
    assert set(hall.members) == boundary_objects(2, 3, 5, 8, 0)
    flight = {stair(authored).owner_uuid for authored in kitchen.connectors}
    assert set(kitchen.members) == boundary_objects(6, 3, 9, 8, 0) | flight


def test_the_roof_cells_are_the_buildings(lab):
    _, _, regions = lab
    grid = get_map()
    west, east = regions['west'], regions['east']
    assert set(west.roof_cells) == {(x, y, 4) for x in range(2, 10) for y in range(3, 9)}
    assert all(tile is not None and tile.surface.roof is not None
               for tile in (grid.get_tile(*cell) for cell in west.roof_cells))   # its gable's slabs
    hatch = {(x, y, 4) for x in (17, 18) for y in (4, 5, 6)}
    assert set(east.roof_cells) == {(x, y, 4) for x in range(13, 19) for y in range(3, 9)} - hatch   # the terrace
    assert hatch <= set(east.openings)
    # A room lists its building's roof over its footprint (a roof spanning rooms is in each); a storey none.
    building_of = {'west': west, 'east': east}
    for region in regions.values():
        if region.kind == 'storey':
            assert not region.roof_cells, region.region_id
        if region.kind == 'room':
            building = building_of[region.region_id.split('.')[0]]
            # Its authored area: floor supports and the stairwells left open in it (a roof stands above them too).
            footprint = {cell[:2] for cell in (*region.cells, *region.openings)}
            floor = min(z for _, _, z in region.cells)
            assert set(region.roof_cells) == {cell for cell in building.roof_cells
                                              if cell[:2] in footprint and cell[2] > floor}, region.region_id
    shared = [set(region.roof_cells) for region in regions.values()
              if region.kind == 'room' and region.region_id.startswith('west')]
    assert any(a & b for i, a in enumerate(shared) for b in shared[i + 1:])     # one slab over two rooms
    assert (west.base_height_steps, west.top_height_steps) == (0, 6)


def test_the_world_initialized_fact_carries_the_regions_through_the_catalog_and_the_record(lab):
    built, world, _ = lab
    assert world.regions == built.regions and len(world.regions) == 11
    blob = TypeAdapter(RecordedEvent).dump_json(world)
    reset_engine_runtime()
    assert TypeAdapter(RecordedEvent).validate_json(blob).regions == built.regions


def test_other_builders_give_no_regions():
    reset_engine_runtime()
    built = build_battlefield('battlefield.open_floor_bright')
    world, = (event for _, event in EventQueue.iter_events_since(0) if isinstance(event, WorldInitializedEvent))
    assert built.regions == world.regions == ()
    reset_engine_runtime()


def test_regions_keep_their_identity_when_a_member_door_opens(lab):
    built, _, regions = lab
    door_uuid, = {uuid for uuid in boundary_objects(5, 5, 5, 5, 0) & boundary_objects(6, 5, 6, 5, 0)
                  if isinstance(BaseBlock.get(uuid), DirectionalDoor)}
    assert door_uuid in regions['west.ground.hall'].members and door_uuid in regions['west.ground.kitchen'].members
    placed = get_map().get_object_placement(door_uuid)
    cursor = EventQueue.event_cursor()
    door = DirectionalDoor.get(door_uuid)
    assert isinstance(door, DirectionalDoor) and placed is not None
    door.open()
    assert door.is_open
    # The edit addresses the member itself, which stands where it stood; the regions are the same records.
    assert any(isinstance(event, SpatialChangeEvent) and event.object_uuid == door_uuid
               for _, event in EventQueue.iter_events_since(cursor))
    after = get_map().get_object_placement(door_uuid)
    assert after is not None and after.position == placed.position
    assert {region.region_id: region for region in built.regions} == regions


def test_the_loft_covers_its_stairwell_and_a_tall_room_reaches_its_roof(lab):
    _, _, regions = lab
    loft, west = regions['west.upper.loft'], regions['west']
    # The six roof slabs over the loft's stairwell are its cover too (Astra's review).
    well = {(x, y) for x, y, _ in loft.openings}
    assert well and {cell for cell in west.roof_cells if cell[:2] in well} <= set(loft.roof_cells)
    # Each room and storey ends at its ceiling: the hall at the loft's floor, the loft at the roof.
    assert regions['west.ground.hall'].top_height_steps == 2 and loft.top_height_steps == 4


def test_a_room_with_no_floor_above_reaches_its_roof():
    reset_engine_runtime()
    site = Site(12, 10, rim=False)
    site.fill(0, 0, 11, 9, 0, 'stone')
    with site.building('tall'):
        with site.storey('tall.ground'):
            site.room(2, 2, 5, 5, 0, material='stone', doors={(3, 2, SOUTH): None}, region='tall.ground.hall')
        site.roof(2, 2, 5, 5, 4, material='stone', form='hip', ridge_axis='x', covering='slate')
    site.spawn('survey', 0, 0, 0)
    _, _, built = site.build(get_map())
    regions = {region.region_id: region for region in built}
    assert regions['tall.ground.hall'].top_height_steps == 4 and regions['tall.ground'].top_height_steps == 4
    reset_engine_runtime()


def test_a_well_cut_through_a_ground_floor_is_its_rooms_opening():
    """Saltstep's belfry: the crypt stair's well opens through a ground floor, which has no deck to hold holes."""
    reset_engine_runtime()
    site = Site(12, 10, rim=False)
    site.fill(0, 0, 11, 9, 2, 'stone')
    with site.building('tower'):
        with site.storey('tower.ground'):
            site.room(2, 2, 7, 7, 2, material='stone', doors={(3, 2, SOUTH): None}, region='tower.ground.hall')
    site.cut(4, 4, 5, 5)
    site.deck(4, 4, 5, 5, 0, 'stone')                  # the well's foot
    site.spawn('survey', 0, 0, 2)
    _, _, built = site.build(get_map())
    hall = {region.region_id: region for region in built}['tower.ground.hall']
    well = {(x, y, 2) for x in (4, 5) for y in (4, 5)}
    assert well <= set(hall.openings) and not well & set(hall.cells)
    reset_engine_runtime()


def test_a_cavern_room_is_its_dug_floor_under_its_cover_walled_by_its_rock():
    """Saltstep's crypt: a chamber's floor is dug under the ground, which is its cover; its rock faces are its walls
    (the rock over a passage's mouth included) and its rock its ceiling; a door between two caverns is both rooms';
    a storey reaches its tallest room."""
    reset_engine_runtime()
    site = Site(12, 10, rim=False)
    site.fill(0, 0, 11, 9, 6, 'stone')
    with site.building('crypt'), site.storey('crypt.level'):
        with site.chamber('crypt.level.hall'):
            site.dig(2, 2, 5, 5, 0, height=4)
        with site.chamber('crypt.level.passage'):
            site.dig(6, 3, 6, 3, 0)
        with site.chamber('crypt.level.vault'):
            site.dig(7, 2, 9, 4, 0, height=4)
            site.door(6, 3, 0, EAST)
    site.spawn('survey', 0, 0, 6)
    _, objects, built = site.build(get_map())
    regions = {region.region_id: region for region in built}
    hall, passage, vault = (regions[f'crypt.level.{name}'] for name in ('hall', 'passage', 'vault'))
    assert set(hall.cells) == {(x, y, 0) for x in range(2, 6) for y in range(2, 6)}
    assert set(hall.roof_cells) == {(x, y, 6) for x in range(2, 6) for y in range(2, 6)}
    assert (hall.base_height_steps, hall.top_height_steps, passage.top_height_steps) == (0, 4, 2)
    assert regions['crypt.level'].top_height_steps == 4
    # The rock over the passage's mouth (steps 2 to 4 on its west side) is the hall's wall, not the passage's.
    lintel = objects['face_6_3_west_2']
    assert lintel in hall.members and lintel not in passage.members
    assert objects['door_6_3_0'] in passage.members and objects['door_6_3_0'] in vault.members
    reset_engine_runtime()
