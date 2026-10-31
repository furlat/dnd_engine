"""Native perception across supported floors; mutations agree with fresh views and folds."""

from dataclasses import replace
from uuid import uuid4

import numpy as np
import pytest

from dnd.blocks.sensory import capture_senses_snapshot, spatial_senses_system
from dnd.content.items.cresset_builders import place_cresset
from dnd.content.items.environment_item_builders import build_directional_wall, build_wall_torch
from dnd.core.base_tiles import tile_light_contributions
from dnd.core.content.identities import ContentRef, ContentDefinitionKind
from dnd.spatial.area_conditions import AreaCondition
from dnd.core.events import EventPhase, EventQueue, SensoryUpdateEvent
from dnd.core.traversal_connectors import ConnectorProvocationPolicy, TraversalConnectorDefinition, TraversalConnectorKind
from dnd.core.gridmap import get_map
from dnd.core.planes import plane_positions
from dnd.core.sensory_fold import reduce_senses_snapshot
from dnd.entity import EntityConfig
from dnd.items.environment import DirectionalDoor, DirectionalWall
from dnd.player.event_record import decode_event, encode_event
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.conjuration import FogCloudZone
from dnd.types.spatial_effects import SpatialEffectLayer, SpatialEffectOccupancyPolicy
from dnd.types.materials import Material, TileSurface
from dnd.types.senses import SenseMode, SensesType
from dnd.types.world_placement import BoundaryStructureKind
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel
from dnd.world_authoring import place_world_item
from tests.engine.support import create_test_entity
from mapeditor.solvers import prepare, reference


@pytest.fixture(autouse=True)
def fresh():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def actor(name, position):
    return create_test_entity(name=name, config=EntityConfig(position=position, faction=name))


@pytest.mark.parametrize('upper', ['distant', 'ceiling'])
@pytest.mark.parametrize('layered', [False, True], ids=['solid-flat-room', 'layered-room-with-gap'])
def test_explicit_room_blockers_and_layered_gaps_are_stable_when_adding_a_plane(upper, layered):
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 7, z=0)
    wall = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.xyz.flat_parity')
    wall.place_on_grid((4, 3, 0), boundary_direction=CardinalDirection.EAST)
    grid.set_tile(3, 2, 0, blocks_optics=True, blocks_propagation=True)
    if layered:
        grid.set_tile(40, 40, 4)
        grid.remove_tile(5, 4, 0)
    origins = ((1, 1, 0), (7, 3, 0), (4, 5, 0))
    queries = (grid.compute_fov, grid.compute_propagation_fov)
    baseline = {(index, origin): set(query(origin, 8))
                for index, query in enumerate(queries) for origin in origins}
    if upper == 'distant':
        grid.set_tile(100, 100, 2)
    else:
        grid.create_rectangle(0, 0, 9, 7, z=2)
    for index, query in enumerate(queries):
        for origin in origins:
            assert {p for p in query(origin, 8) if p[2] == 0} == baseline[index, origin]


def test_a_ground_gap_stays_solid_when_a_remote_upper_tile_appears():
    grid = get_map()
    grid.create_rectangle(0, 0, 7, 1, z=0)
    grid.remove_tile(3, 0, 0)
    wall = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.xyz.gap_boundary')
    wall.place_on_grid((0, 0, 0), boundary_direction=CardinalDirection.NORTH)
    queries = (grid.compute_fov, grid.compute_propagation_fov)
    for query in queries:
        assert (6, 0, 0) not in query((0, 0, 0), 8)
    supports = set(grid.get_all_tiles())
    grid.set_tile(40, 40, 2)
    # A missing cell is air only above ground: a remote tile does not change local sight (C2).
    for query in queries:
        assert (6, 0, 0) not in query((0, 0, 0), 8)
    assert set(grid.get_all_tiles()) == supports | {(40, 40, 2)}
    assert not grid.has_tile(3, 0, 0)
    grid.set_tile(4, 0, 0, blocks_optics=True, blocks_propagation=True)
    for query in queries:
        assert (6, 0, 0) not in query((0, 0, 0), 8)


def visible(observer):
    return set(plane_positions(capture_senses_snapshot(observer.senses).visible))


def check_refresh_and_fold(observer, before, cursor):
    for _, event in EventQueue.iter_events_since(cursor):
        if (isinstance(event, SensoryUpdateEvent) and event.observer_uuid == observer.uuid
                and event.phase is EventPhase.COMPLETION):
            before = reduce_senses_snapshot(observer.uuid, before, decode_event(encode_event(event)))
    current = capture_senses_snapshot(observer.senses)
    assert replace(before, paths_dirty=False) == replace(current, paths_dirty=False)
    # Discard route/preparation caches and re-solve objective illumination, then
    # rebuild the observer. Neither rebuild may repair the incremental result.
    grid = get_map()
    light_before = {pos: tile.resolved_light_level for pos, tile in grid.get_all_tiles().items()}
    contributions = {pos: tile_light_contributions(tile) for pos, tile in grid.get_all_tiles().items()}
    footprints = {row[0]: grid.get_light_source_affected_positions(row[0]) for row in grid.light_source_rows()}
    slots = {z: grid.light_slot_words(z, layer.box).copy() for z, layer in grid.cell_exists.items()}
    grid.rebuild_sight_and_light()
    assert light_before == {pos: tile.resolved_light_level for pos, tile in grid.get_all_tiles().items()}
    assert contributions == {pos: tile_light_contributions(tile) for pos, tile in grid.get_all_tiles().items()}
    assert footprints == {row[0]: grid.get_light_source_affected_positions(row[0]) for row in grid.light_source_rows()}
    for z, values in slots.items():
        np.testing.assert_array_equal(values, grid.light_slot_words(z, grid.cell_exists[z].box))
    spatial_senses_system.register_observer(observer.uuid, observer.senses)
    observer.update_entity_senses(max_distance=20)
    refreshed = capture_senses_snapshot(observer.senses)
    assert replace(current, paths_dirty=False) == replace(refreshed, paths_dirty=False)
    return refreshed


def test_deck_hole_mutations_settle_both_floors_without_aliasing():
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 3, z=0)
    grid.create_rectangle(0, 0, 9, 3, z=2)
    observer = actor('Below', (1, 1, 0))
    above = actor('Above', (7, 1, 2))
    observer.update_entity_senses(max_distance=20)
    assert above.uuid not in observer.senses.entities
    before = capture_senses_snapshot(observer.senses)
    cursor = EventQueue.event_cursor()
    assert grid.remove_tile(3, 1, 2)
    assert above.uuid in observer.senses.entities
    assert observer.senses.entities[above.uuid].position == (7, 1, 2)
    assert observer.position == observer.senses.position == (1, 1, 0)
    assert (1, 1, 2) not in visible(observer)  # The closed slab directly overhead.
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    grid.set_tile(3, 1, 2)
    assert above.uuid not in observer.senses.entities
    check_refresh_and_fold(observer, before, cursor)


@pytest.mark.parametrize('barrier', ['door', 'glass'])
def test_upper_boundary_and_moving_light_use_the_same_receiver_plane(barrier):
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 3, z=0, default_light=LightLevel.DARKNESS)
    grid.create_rectangle(6, 0, 3, 3, z=2, default_light=LightLevel.DARKNESS)
    observer = actor('Courtyard', (1, 1, 0))
    above = actor('Upper room', (7, 1, 2))
    provider = (DirectionalDoor(source_entity_uuid=uuid4(), item_id='test.layered.door', is_open=False)
                if barrier == 'door' else DirectionalWall(source_entity_uuid=uuid4(), item_id='test.layered.glass',
                    blocked_channels=(WorldEdgeChannel.MOVEMENT, WorldEdgeChannel.PROPAGATION)))
    provider.place_on_grid((6, 1, 2), boundary_direction=CardinalDirection.WEST)
    light = grid.add_light_source(observer.position, bright_radius_feet=60, dim_radius_feet=0,
                                 anchor_uuid=observer.uuid)
    observer.update_entity_senses(max_distance=20)
    assert (above.uuid in observer.senses.entities) == (barrier == 'glass')
    assert (above.position in grid.get_light_source_affected_positions(light)) == (barrier == 'glass')
    before = capture_senses_snapshot(observer.senses)
    cursor = EventQueue.event_cursor()
    if barrier == 'door':
        provider.open()
        assert above.uuid in observer.senses.entities
        assert above.position in grid.get_light_source_affected_positions(light)
        before = check_refresh_and_fold(observer, before, cursor)
        cursor = EventQueue.event_cursor()
    grid.move_light_source(light, (8, 1, 0))
    before = check_refresh_and_fold(observer, before, cursor)
    for active in (False, True):
        cursor = EventQueue.event_cursor()
        grid.toggle_light_source(light, active)
        before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    grid.remove_light_source(light)
    assert above.uuid not in observer.senses.entities
    assert light not in observer.senses.light_sources
    check_refresh_and_fold(observer, before, cursor)


@pytest.mark.parametrize('reach,seen', [(10, False), (30, True)])
def test_special_sense_range_counts_vertical_support_distance(reach, seen):
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 1, z=0, default_light=LightLevel.DARKNESS)
    grid.create_rectangle(2, 0, 1, 1, z=4, default_light=LightLevel.DARKNESS)
    observer = actor('Observer', (0, 0, 0))
    target = actor('Target', (2, 0, 4))
    observer.senses.sense_modes = [SenseMode(sense_type=SensesType.DARKVISION, range_feet=reach)]
    observer.update_entity_senses(max_distance=20)
    assert (target.uuid in observer.senses.entities) == seen


def test_upper_rooms_see_across_unsupported_courtyard_without_flattening():
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 3, z=0)
    grid.create_rectangle(0, 0, 3, 3, z=2)
    grid.create_rectangle(6, 0, 3, 3, z=2)
    first = actor('West upper', (1, 1, 2))
    second = actor('East upper', (7, 1, 2))
    below = actor('West lower', (1, 1, 0))
    first.update_entity_senses(max_distance=20)
    assert second.uuid in first.senses.entities
    assert below.uuid not in first.senses.entities
    assert (4, 1, 2) not in visible(first)  # Light may cross empty space; it is not a Tile.


def test_source_fog_still_blocks_sight_to_another_receiver_plane():
    grid = get_map()
    grid.create_rectangle(0, 0, 22, 1, z=0)
    grid.create_rectangle(21, 0, 1, 1, z=2)
    observer, target = actor('Fog observer', (1, 0, 0)), actor('Upper target', (21, 0, 2))
    fog = FogCloudZone(source_entity_uuid=observer.uuid, position=observer.position,
                       affected_positions={observer.position})
    fog.activate(parent_event=None)
    observer.update_entity_senses(max_distance=20)
    assert target.uuid not in observer.senses.entities
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    fog.deactivate(parent_event=None)
    assert target.uuid in observer.senses.entities
    check_refresh_and_fold(observer, before, cursor)


def test_source_fog_blocks_sight_to_a_target_directly_overhead_through_glass():
    """The line straight up has no cell between; it still starts in the observer's own fogged cell."""
    grid = get_map()
    grid.create_rectangle(0, 0, 2, 1, z=0)
    for x in range(2):
        grid.set_tile(x, 0, 2, surface=TileSurface(base_material=Material.GLASS))
    observer, target = actor('Fog observer', (0, 0, 0)), actor('Overhead target', (0, 0, 2))
    observer.update_entity_senses(max_distance=20)
    assert target.uuid in observer.senses.entities
    fog = FogCloudZone(source_entity_uuid=observer.uuid, position=observer.position,
                       affected_positions={observer.position})
    fog.activate(parent_event=None)
    assert target.uuid not in observer.senses.entities
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    fog.deactivate(parent_event=None)
    assert target.uuid in observer.senses.entities
    check_refresh_and_fold(observer, before, cursor)


@pytest.mark.parametrize('sense', [SensesType.TREMORSENSE, SensesType.BLINDSIGHT])
def test_nonvisual_senses_keep_their_ground_connection_rule(sense):
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 1, z=0, default_light=LightLevel.DARKNESS)
    grid.create_rectangle(2, 0, 1, 1, z=2, default_light=LightLevel.DARKNESS)
    observer, target = actor('Sensing', (1, 0, 0)), actor('Isolated upper', (2, 0, 2))
    observer.senses.sense_modes = [SenseMode(sense_type=sense, range_feet=30)]
    observer.update_entity_senses(max_distance=20)
    assert (target.uuid in observer.senses.entities) == (sense is SensesType.BLINDSIGHT)
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    grid.register_connector(TraversalConnectorDefinition(authored_id='connector.sense.stairs',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=(observer.position, target.position), movement_cost_feet=10,
        bidirectional=True, enabled=True, provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    assert target.uuid in observer.senses.entities
    check_refresh_and_fold(observer, before, cursor)


def test_intermediate_storey_wall_cannot_disappear_from_the_projected_corridor():
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 1, z=0)
    grid.create_rectangle(4, 0, 1, 1, z=2)
    grid.create_rectangle(8, 0, 1, 1, z=4)
    observer, target = actor('Low', (0, 0, 0)), actor('High', (8, 0, 4))
    observer.update_entity_senses(max_distance=20)
    assert target.uuid in observer.senses.entities
    door = DirectionalDoor(source_entity_uuid=observer.uuid, item_id='test.middle.storey', is_open=False)
    door.place_on_grid((4, 0, 2), boundary_direction=CardinalDirection.EAST)
    assert target.uuid not in observer.senses.entities
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    door.open()
    assert target.uuid in observer.senses.entities
    check_refresh_and_fold(observer, before, cursor)


def test_declared_emitter_on_deck_does_not_shine_down_through_its_own_floor():
    grid = get_map()
    grid.create_rectangle(0, 0, 2, 1, z=0, default_light=LightLevel.DARKNESS)
    grid.create_rectangle(0, 0, 2, 1, z=2, default_light=LightLevel.DARKNESS)
    light = grid.add_light_source((0, 0, 2), bright_radius_feet=20, dim_radius_feet=0)
    assert (0, 0, 0) not in grid.get_light_source_affected_positions(light)
    assert (1, 0, 0) not in grid.get_light_source_affected_positions(light)


def test_light_reentry_clears_only_its_own_removal_marker():
    grid = get_map()
    grid.create_rectangle(0, 0, 8, 1, z=0)
    observer = actor('Light observer', (0, 0, 0))
    door = DirectionalDoor(source_entity_uuid=uuid4(), item_id='test.light.door', is_open=True)
    door.place_on_grid((2, 0, 0), boundary_direction=CardinalDirection.EAST)
    near = grid.add_light_source((1, 0, 0), bright_radius_feet=5, dim_radius_feet=0)
    far = grid.add_light_source((5, 0, 0), bright_radius_feet=5, dim_radius_feet=0)
    observer.update_entity_senses(max_distance=20)
    assert {near, far} <= observer.senses.light_sources.keys()
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    grid.remove_light_source(near)
    door.close()
    assert {near, far} <= observer.senses.light_source_removals.keys()
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    door.open()
    assert far in observer.senses.light_sources
    assert far not in observer.senses.light_source_removals
    assert near in observer.senses.light_source_removals
    check_refresh_and_fold(observer, before, cursor)


def test_one_effect_observation_combines_receiver_floors_and_removes_once():
    grid = get_map()
    grid.create_rectangle(0, 0, 7, 1, z=0)
    grid.create_rectangle(4, 0, 3, 1, z=2)
    observer = actor('Effect observer', (1, 0, 0))
    observer.update_entity_senses(max_distance=20)
    cells = {(3, 0, 0), (5, 0, 2)}
    zone = AreaCondition(name='Shared visible field', source_entity_uuid=observer.uuid,
        content_ref=ContentRef(pack_id='test.xyz', definition_kind=ContentDefinitionKind.CONDITION,
            content_id='condition.xyz.visible', content_version=1, definition_contract_hash='0' * 64),
        has_visible_presence=True, position=(3, 0, 0), affected_positions=cells,
        layer=SpatialEffectLayer.FIELD, occupancy_policy=SpatialEffectOccupancyPolicy.OVERLAPPING)
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    zone.activate(parent_event=None)
    assert set(observer.senses.spatial_effects[zone.uuid].positions) == cells
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    zone.deactivate(parent_event=None)
    assert zone.uuid not in observer.senses.spatial_effects
    check_refresh_and_fold(observer, before, cursor)


def test_upper_observer_sees_lower_owned_wall_at_its_physical_height():
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 1, z=0)
    grid.create_rectangle(0, 0, 5, 1, z=2)
    observer = actor('Upper observer', (0, 0, 2))
    wall = DirectionalWall(source_entity_uuid=observer.uuid, item_id='test.raised.wall')
    wall.place_on_grid((2, 0, 0), boundary_direction=CardinalDirection.WEST, base_height_steps=2)
    observer.update_entity_senses(max_distance=20)
    assert (2, 0, 0) not in visible(observer)
    assert wall.uuid in observer.senses.objects
    assert observer.senses.objects[wall.uuid].position == (2, 0, 0)
    assert (3, 0, 2) not in visible(observer)
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    grid.remove_object(wall.uuid)
    assert wall.uuid not in observer.senses.objects
    check_refresh_and_fold(observer, before, cursor)


def test_last_upper_support_removal_retires_plane_and_rejoins_flat_visibility():
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 1, z=0)
    grid.create_rectangle(4, 0, 1, 1, z=2)
    observer = actor('Observer', (0, 0, 0))
    light = grid.add_light_source(observer.position, bright_radius_feet=40, dim_radius_feet=0,
                                 anchor_uuid=observer.uuid)
    observer.update_entity_senses(max_distance=20)
    assert (4, 0, 2) in visible(observer)
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    grid.remove_tile(4, 0, 2)
    assert all(position[2] == 0 for position in visible(observer))
    assert set(grid.cell_exists) == {0}
    assert all(position[2] == 0 for position in grid.get_light_source_affected_positions(light))
    check_refresh_and_fold(observer, before, cursor)


@pytest.mark.parametrize('material,seen', [(Material.WOOD, False), (Material.WATER, True), (Material.GLASS, True)])
def test_support_material_is_distinct_from_slab_opacity(material, seen):
    grid = get_map()
    grid.create_rectangle(0, 0, 2, 1, z=0)
    for x in range(2):
        grid.set_tile(x, 0, 2, surface=TileSurface(base_material=material))
    observer, target = actor('Below slab', (0, 0, 0)), actor('Above slab', (0, 0, 2))
    observer.update_entity_senses(max_distance=20)
    assert (target.uuid in observer.senses.entities) == seen


def test_cliff_face_blocks_below_its_lip_but_allows_cross_level_views():
    grid = get_map()
    grid.create_rectangle(0, 0, 4, 1, z=0)
    grid.set_tile(1, 0, 2)
    face = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.cliff',
                           structure_kind=BoundaryStructureKind.CLIFF)
    face.place_on_grid((1, 0, 0), boundary_direction=CardinalDirection.EAST)
    low = actor('Below cliff', (0, 0, 0))
    high = actor('On cliff edge', (1, 0, 2))
    beyond = actor('Beyond face', (3, 0, 0))
    low.update_entity_senses(max_distance=20)
    high.update_entity_senses(max_distance=20)
    assert beyond.uuid not in low.senses.entities
    assert beyond.uuid in high.senses.entities


def test_height_table_checks_the_actual_opening_and_invalidates_material_edits():
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 1, z=0)
    grid.create_rectangle(0, 0, 9, 1, z=2)
    observer, target = actor('Lower', (1, 0, 0)), actor('Upper', (7, 0, 2))
    observer.update_entity_senses(max_distance=20)
    # The ray meets Z2 at X3.4. A different gap on the projected line is insufficient.
    grid.remove_tile(5, 0, 2)
    assert target.uuid not in observer.senses.entities
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    grid.set_tile(3, 0, 2, surface=TileSurface(base_material=Material.GLASS))
    assert target.uuid in observer.senses.entities
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    grid.set_tile(3, 0, 2, surface=TileSurface(base_material=Material.STONE))
    assert target.uuid not in observer.senses.entities
    check_refresh_and_fold(observer, before, cursor)


@pytest.mark.parametrize('holes', [set(), {(1, 1, 2), (1, 1, 4)}, {(1, 1, 2), (2, 1, 4)}])
def test_native_height_table_matches_independent_finite_floor_faces(holes):
    grid = get_map()
    positions = {(x, y, z) for x in range(4) for y in range(3) for z in (0, 2, 4)} - holes
    for position in sorted(positions):
        grid.set_tile(*position, fire_event=False)
    geometry = prepare({'floors': [dict(zip(('x', 'y', 'z'), p)) for p in sorted(positions)],
                        'edges': [], 'links': []}, 1.2)
    for source in ((0, 1, 0), (0, 1, 2), (3, 1, 4)):
        expected = {position for position, reached in zip(geometry.positions,
            reference(geometry, np.asarray(source)+(0, 0, 1.2), 30)) if reached}
        assert set(grid.compute_fov(source, 30)) == expected


def test_carried_and_placed_lights_both_light_from_six_feet():
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 1, z=0, default_light=LightLevel.DARKNESS)
    grid.create_rectangle(0, 0, 5, 1, z=2, default_light=LightLevel.DARKNESS)
    grid.remove_tile(2, 0, 2)
    source = actor('Carrier', (0, 0, 0))
    carried = grid.add_light_source(source.position, bright_radius_feet=40, dim_radius_feet=0,
                                   anchor_uuid=source.uuid)
    fixed = grid.add_light_source(source.position, bright_radius_feet=40, dim_radius_feet=0)
    # R1: every emitter samples its support's 6 ft, so both light the upper floor through the hole.
    assert (4, 0, 2) in grid.get_light_source_affected_positions(carried)
    assert (4, 0, 2) in grid.get_light_source_affected_positions(fixed)


def dark_floors(hole=None):
    """Ground and a 10-ft floor over x 0-8, both dark; `hole` is a missing square of the upper floor."""
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 3, z=0, default_light=LightLevel.DARKNESS)
    grid.create_rectangle(0, 0, 9, 3, z=2, default_light=LightLevel.DARKNESS)
    if hole is not None:
        assert grid.remove_tile(*hole)
    return grid


def test_a_torch_on_an_upper_floor_leaves_the_floor_below_unlit():
    """G3: lights shine from their own height above their support; a solid floor stops them."""
    grid = dark_floors()
    for height in (1, 4, 6):
        light = grid.add_light_source((4, 1, 2), bright_radius_feet=20, dim_radius_feet=0, height_feet=height)
        assert all(position[2] == 2 for position in grid.get_light_source_affected_positions(light))
        grid.remove_light_source(light)


def test_a_ground_torch_lights_the_upper_floor_through_a_hole():
    """G3: from 4 ft at x 1 the line to 16 ft over x 5 passes the 10-ft floor at x 3, the hole."""
    grid = dark_floors(hole=(3, 1, 2))
    light = grid.add_light_source((1, 1, 0), bright_radius_feet=30, dim_radius_feet=0, height_feet=4)
    lit = grid.get_light_source_affected_positions(light)
    assert (5, 1, 2) in lit and (1, 1, 2) not in lit


def test_a_six_foot_light_lights_through_a_hole_what_it_sees():
    """G3: a light at the 6 ft sample lights exactly the sight field from its square, within its radius."""
    grid = dark_floors(hole=(3, 1, 2))
    light = grid.add_light_source((1, 1, 2), bright_radius_feet=20, dim_radius_feet=0)
    lit = set(grid.get_light_source_affected_positions(light))
    assert any(position[2] == 0 for position in lit)
    assert lit == set(grid.compute_fov((1, 1, 2), 4))


def test_a_cresset_by_a_hole_lights_what_its_flame_sees():
    """G3: a mounted cresset's torch burns at its receiving floor's 6 ft sample, so through a hole it lights exactly
    the sight field from that floor within its radius (bright 20 + dim 20 ft: 8 cells), the floor below included."""
    grid = dark_floors(hole=(3, 1, 2))
    wall = build_directional_wall()
    wall.place_on_grid((1, 1, 2), boundary_direction=CardinalDirection.EAST)
    assembly = place_cresset(wall.uuid, lit=True)
    light, = assembly.torch.get_attached_light_sources()
    lit = set(grid.get_light_source_affected_positions(light))
    receiver = grid.get_object_placement(assembly.torch.uuid).position
    assert any(position[2] == 0 for position in lit)
    assert lit == set(grid.compute_fov(receiver, 8))


def test_lighting_a_wall_torch_by_a_hole_folds_as_a_fresh_rebuild():
    """G3: the wall torch's light change covers every floor it reaches, so the observer's fold equals a rebuild."""
    grid = dark_floors(hole=(3, 1, 2))
    observer = actor('Below', (5, 1, 0))
    torch = build_wall_torch()
    place_world_item(torch, (2, 1, 2), author_uuid=uuid4())
    observer.update_entity_senses(max_distance=20)
    before = capture_senses_snapshot(observer.senses)
    cursor = EventQueue.event_cursor()
    assert torch.light() is not None
    light, = torch.get_attached_light_sources()
    assert any(position[2] == 0 for position in grid.get_light_source_affected_positions(light))
    check_refresh_and_fold(observer, before, cursor)
