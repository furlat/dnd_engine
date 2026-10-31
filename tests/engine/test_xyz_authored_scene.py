"""The catalog map preserves the requested geometry and supported exercise stations."""
import json
from pathlib import Path

import pytest

from dnd.core.base_block import BaseBlock
from dnd.core.content.battlefields import BattlefieldDefinition
from dnd.core.content.encounters import EncounterDeploymentSpec, EncounterRecipe
from dnd.core.gridmap import get_map
from dnd.content.items.environment_item_builders import build_directional_door
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield, get_battlefield
from dnd.scenarios.encounter_catalog import encounter_recipe
from dnd.scenarios.encounter_compatibility import check_encounter_compatibility, check_built_encounter_compatibility
from dnd.types.world import WorldEdgeChannel, CardinalDirection
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.types.world_placement import boundary_sides


@pytest.fixture(autouse=True)
def world():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def test_reference_catalog_preserves_frozen_supports_stair_routes_and_boundary_orientation():
    frozen = json.loads(Path('dnd/maps/xyz_buildings.json').read_text())
    built = build_battlefield('battlefield.xyz_buildings')
    grid = get_map()
    assert set(grid.get_all_tiles()) == {(row['x'],row['y'],row['z']) for row in frozen['floors']}
    assert {(c.endpoints[0].position,c.endpoints[1].position,c.movement_cost_feet,c.bidirectional)
            for c in grid.get_all_connectors()} == {
                (tuple(row['a']),tuple(row['b']),row['cost_feet'],True) for row in frozen['links']}
    assert set(built.notable_positions.values()) == {tuple(row['point']) for row in frozen['probes']}
    for index,row in enumerate(frozen['edges']):
        placement = grid.get_object_placement(built.object_uuids[f'boundary_{index}'])
        sides = boundary_sides(placement)
        dx,dy = (1,0) if row['side']=='east' else (0,1)
        assert {position[:2] for side,position in sides} == {
            (row['x'],row['y']), (row['x']+dx,row['y']+dy)}
        assert placement.base_height_steps == row['z']
        assert placement.top_height_steps == row['z'] + row['height']
        if row['kind'] == 'cliff':
            # A cliff edge is anchored at its upper support, above the drop (Phase 4).
            assert placement.position[2] == row['z'] + row['height'] and grid.has_tile(*placement.position)
    preview = get_battlefield('battlefield.xyz_buildings').preview
    assert preview.default_floor_z is None
    assert {cell.position for cell in preview.cells} == set(grid.get_all_tiles())
    assert sum(row.kind == 'stairs' for row in preview.objects) == 6


def test_exercise_has_real_tower_window_holes_and_preserves_every_stair():
    built = build_battlefield('battlefield.xyz_exercise')
    grid = get_map()
    for position in ((8,2,0),(8,2,2),(8,2,4),(5,2,2),(6,2,2),(-2,3,2),(-1,3,0),(0,3,2)):
        assert grid.has_tile(*position), position
    for position in ((-2,3,4),(-1,3,2),(-1,3,4),(9,2,2)):
        assert not grid.has_tile(*position), position
    assert len(grid.get_all_connectors()) == 10
    assert all(grid.connector_supports_are_current(c) for c in grid.get_all_connectors())
    door = BaseBlock.get(built.object_uuids['tower_west_2'])
    assert door.get_spatial_open_state() is True
    frame = BaseBlock.get(built.object_uuids['tower_east_2'])
    glass = BaseBlock.get(built.object_uuids['tower_east_2_insert'])
    assert frame.item_id == 'environment.window.decorative_97.wall'
    assert glass.item_id == 'environment.window.decorative_97.insert'
    assert WorldEdgeChannel.OPTICAL not in glass.boundary_structure.blocked_channels
    assert WorldEdgeChannel.PROPAGATION in glass.boundary_structure.blocked_channels
    assert grid.forced_step_destination((-2,2,4), (0,1)) == (-2,3,2)


@pytest.mark.parametrize('surface', [ElevationSurfaceKind.STAIRS, ElevationSurfaceKind.RAMP])
def test_preflight_accepts_a_closed_door_then_a_progressive_upper_support(surface):
    """An openable door must not hide a legal height change in preflight."""
    grid = get_map()
    grid.set_tile(0, 0, 0)
    for x, z in ((1, 0), (2, 1)):
        grid.set_tile(x, 0, z, elevation_surface_kind=surface, slope_axis=SlopeAxis.EAST_WEST)
    door = build_directional_door(is_open=False)
    door.place_on_grid((0, 0, 0), boundary_direction=CardinalDirection.EAST)
    original = encounter_recipe('encounter.xyz_buildings')
    slots = (original.roster_slots[0], original.roster_slots[1].model_copy(update={'faction_id':'opponents'}))
    positions = ((0, 0, 0), (2, 0, 1))
    deployment = EncounterDeploymentSpec.create(deployment_id='deployment.xyz.preflight', title='Stair preflight',
        battlefield_id=original.battlefield_id, zones=tuple(zone.model_copy(update={'ordered_slots':(position,)})
            for zone, position in zip(original.deployment.zones[:2], positions)))
    recipe = EncounterRecipe.create(encounter_id='encounter.xyz.preflight', title='Stair preflight',
        battlefield_id=original.battlefield_id, roster_slots=slots, deployment=deployment,
        opening_policy=original.opening_policy)
    definition = BattlefieldDefinition(battlefield_id=recipe.battlefield_id, title='Stair preflight', width=3,height=1)
    assert grid.get_path(positions[0], positions[1]) is None
    result = check_built_encounter_compatibility(check_encounter_compatibility(recipe, definition), recipe, grid)
    assert result.admitted, result.issues
    assert door.is_open is False
