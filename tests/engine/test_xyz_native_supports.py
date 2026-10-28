"""Exact support identity at the public map, traversal and recorded-fact boundaries.

Two floors share XY. Mutations, navigation and event folds must keep them apart;
height edits retain UUID and reject collisions before publishing any event.
"""

import pytest

from dnd.core.events import EventQueue, EventPhase, SensoryUpdateEvent
from dnd.core.gridmap import get_map
from dnd.core.navigation import route_destinations, route, route_cost, route_connector_commands
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy, TraversalConnectorDefinition, TraversalConnectorKind,
)
from dnd.core.world_edges import ElevationSurfaceKind
from dnd.runtime_reset import reset_engine_runtime
from dnd.world_facts import WorldFacts, apply_world_fact
from dnd.entity import Entity, EntityConfig
from tests.engine.support import create_test_entity
from dnd.blocks.sensory import capture_senses_snapshot, spatial_senses_system
from dnd.core.planes import visible_positions, plane_positions
from dnd.core.sensory_fold import reduce_senses_snapshot
from dnd.types.world import LightLevel
from dnd.core.aoe import Sphere, objective_footprint


@pytest.fixture
def grid():
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 3, z=0)
    grid.create_rectangle(0, 0, 3, 3, z=2)
    yield grid
    reset_engine_runtime()


def test_stacked_supports_are_independent_and_uuid_lookup_survives_rekey(grid):
    lower, upper = grid.get_tile(1, 1, 0), grid.get_tile(1, 1, 2)
    assert lower.uuid != upper.uuid
    assert grid.remove_tile(1, 1, 0)
    assert grid.get_tile(1, 1, 2) is upper
    assert grid.get_tile_by_uuid(lower.uuid) is None
    assert grid.set_tile_elevation((1, 1, 2), height=4,
        surface_kind=ElevationSurfaceKind.ORDINARY, slope_axis=None)
    assert grid.get_tile(1, 1, 2) is None
    assert grid.get_tile_by_uuid(upper.uuid) is grid.get_tile(1, 1, 4) is upper
    assert upper.position == (1, 1, 4) and upper.height == 4
    with pytest.raises(AttributeError):
        upper.height = 8


def test_height_collision_rejects_before_events(grid):
    cursor = EventQueue.event_cursor()
    lower, upper = grid.get_tile(1, 1, 0), grid.get_tile(1, 1, 2)
    with pytest.raises(ValueError, match='support already exists'):
        grid.set_tile_elevation((1, 1, 0), height=2,
            surface_kind=ElevationSurfaceKind.ORDINARY, slope_axis=None)
    assert grid.get_tile(1, 1, 0) is lower
    assert grid.get_tile(1, 1, 2) is upper
    assert EventQueue.event_cursor() == cursor


def test_flat_routes_and_propagation_keep_the_selected_support_plane(grid):
    destinations = route_destinations(grid.compute_paths((1, 1, 2)))
    assert set(destinations) == {(x, y, 2) for x in range(3) for y in range(3)}
    assert grid.get_path((1, 1, 2), (2, 2, 2)) == [(1, 1, 2), (2, 2, 2)]
    assert grid.get_path((1, 1, 2), (2, 2, 0)) is None
    assert set(grid.compute_propagation_fov((1, 1, 2), 5)) == set(destinations)
    assert not grid.raycast_clear((1, 1, 2), (1, 1, 0))


def test_connector_anchors_select_exact_supports(grid):
    definition = TraversalConnectorDefinition(authored_id='connector.xyz.test',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((1, 1, 0), (2, 1, 2)), movement_cost_feet=10,
        bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
    connector = grid.register_connector(definition)
    assert connector.endpoints[0].support_tile_uuid == grid.get_tile(1, 1, 0).uuid
    assert connector.endpoints[1].support_tile_uuid == grid.get_tile(2, 1, 2).uuid
    assert grid.get_connectors_at((1, 1, 2)) == ()
    assert grid.get_connectors_at((1, 1, 0)) == (connector,)


def test_connected_area_reaches_neighbors_on_its_own_floor(grid):
    shape = Sphere(radius_feet=10, propagation='connected')
    reached = objective_footprint(shape, (1, 1, 2), (1, 1, 2))
    assert reached == {(x, y, 2) for x in range(3) for y in range(3)}


@pytest.mark.parametrize('cost', [0, 3, 7, 10])
def test_stair_route_preserves_connector_identity_and_exact_cost(grid, cost):
    connector = grid.register_connector(TraversalConnectorDefinition(authored_id='connector.xyz.route',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((1, 1, 0), (2, 1, 2)), movement_cost_feet=cost,
        bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    routes = grid.compute_paths((1, 1, 0), max_distance=cost / 5)
    assert route(routes, (2, 1, 2)) == [(1, 1, 0), (2, 1, 2)]
    assert route_cost(routes, (2, 1, 2)) == cost
    assert route_connector_commands(routes, (2, 1, 2))[1].connector_uuid == connector.uuid
    assert route_cost(routes, (1, 1, 0)) == 0
    grid.set_connector_enabled(connector.uuid, False)
    assert route(grid.compute_paths((1, 1, 0), max_distance=cost / 5), (2, 1, 2)) is None


@pytest.mark.parametrize('feet', [7, 11])
def test_chained_stairs_keep_every_foot_at_the_budget_limit(grid, feet):
    endpoints = ((1, 1, 0), (2, 1, 2), (1, 1, 4), (2, 1, 6))
    for x, y, z in endpoints[2:]:
        grid.create_rectangle(x, y, 1, 1, z=z)
    for source, destination in zip(endpoints, endpoints[1:]):
        z = source[2]
        grid.register_connector(TraversalConnectorDefinition(authored_id=f'connector.xyz.chain.{z}',
            kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
            endpoint_positions=(source, destination), movement_cost_feet=feet,
            bidirectional=True, enabled=True,
            provocation_policy=ConnectorProvocationPolicy.DOES_NOT_PROVOKE))
    assert route_cost(grid.compute_paths(endpoints[0], max_distance=3 * feet / 5), endpoints[-1]) == 3 * feet
    assert route_cost(grid.compute_paths(endpoints[0], max_distance=(3 * feet - 1) / 5), endpoints[-1]) is None



def test_height_event_fold_retires_only_old_coordinate(grid):
    world = WorldFacts(tiles={p: t.to_world_tile_state() for p, t in grid.get_all_tiles().items()})
    original = grid.get_tile(1, 1, 2)
    cursor = EventQueue.event_cursor()
    assert grid.set_tile_elevation((1, 1, 2), height=4,
        surface_kind=ElevationSurfaceKind.ORDINARY, slope_axis=None)
    for _, event in EventQueue.iter_events_since(cursor):
        if event.phase is EventPhase.COMPLETION:
            apply_world_fact(world, event)
    assert (1, 1, 2) not in world.tiles
    assert world.tiles[(1, 1, 4)].tile_uuid == original.uuid
    assert world.tiles[(1, 1, 4)].position == (1, 1, 4)
    assert world.tiles[(1, 1, 0)].tile_uuid == grid.get_tile(1, 1, 0).uuid


def test_same_xy_observers_and_floor_transfer_publish_exact_plane_deltas(grid):
    cursor = EventQueue.event_cursor()
    upper = create_test_entity(name='Upstairs', config=EntityConfig(position=(1, 1, 2)))
    lower = create_test_entity(name='Downstairs', config=EntityConfig(position=(1, 1, 0)))
    assert upper.uuid not in lower.senses.entities and lower.uuid not in upper.senses.entities
    assert {p[2] for p in visible_positions(upper.senses.cells)} == {2}
    assert spatial_senses_system.observers_granted(((1, 1, 2),)) == {upper.uuid}
    assert spatial_senses_system.observers_granted(((1, 1, 0),)) == {lower.uuid}
    Entity.update_entity_position(upper, (2, 1, 0))
    assert upper.position == grid.get_entity_position(upper.uuid) == (2, 1, 0)
    assert lower.position == grid.get_entity_position(lower.uuid) == (1, 1, 0)
    assert upper.senses.entities[lower.uuid].position == (1, 1, 0)
    assert lower.senses.entities[upper.uuid].position == (2, 1, 0)
    assert set(upper.senses.seen) == {0, 2}
    folded = None
    for _, event in EventQueue.iter_events_since(cursor):
        if isinstance(event, SensoryUpdateEvent) and event.observer_uuid == upper.uuid:
            folded = reduce_senses_snapshot(upper.uuid, folded, event)
    assert folded == capture_senses_snapshot(upper.senses)
    assert {p[2] for p in plane_positions(folded.visible)} == {0}
    assert {p[2] for p in plane_positions(folded.seen)} == {0, 2}


def test_light_edit_does_not_overwrite_same_xy_on_other_floor(grid):
    upper = create_test_entity(name='Upstairs', config=EntityConfig(position=(1, 1, 2)))
    lower = create_test_entity(name='Downstairs', config=EntityConfig(position=(1, 1, 0)))
    before_upper = capture_senses_snapshot(upper.senses)
    assert grid.set_tile_base_light((2, 1, 0), LightLevel.DARKNESS)
    assert capture_senses_snapshot(upper.senses) == before_upper
    assert (2, 1, 0) not in visible_positions(lower.senses.cells)
    assert (2, 1, 2) in visible_positions(upper.senses.cells)
