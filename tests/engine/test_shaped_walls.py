"""Finite content walls are physical solids, with the same facts for fields and contacts."""
from uuid import uuid4

import numpy as np
import pytest

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.shaped_wall_builders import SHAPED_WALL_PROFILES
from dnd.content.items.static_architecture import place_shaped_wall, place_workshop_wall_run, place_workshop_opening_bay
from dnd.core.creature_types import DamageType
from dnd.core.effect_types import ObjectSectionVolume
from dnd.core.events import Event, EventPhase, EventType
from dnd.core.gridmap import get_map
from dnd.core.navigation import has_route
from dnd.core.presentation_geometry import WallAssemblyPresentationGeometry, WallRing, WallSegment
from dnd.core.wall_geometry import placed_wall_geometry, wall_volume_hits
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from tests.engine.test_triskelion_hazards_and_traps import arena, creature

__all__ = ['arena']


def test_height_knots_are_not_rounded_to_whole_five_foot_bands():
    shape = WallAssemblyPresentationGeometry(path=WallSegment(start=(0., -.5), end=(0., .5)),
        base_height_steps=0, width_feet=1., height_feet=10.,
        height_profile=((0., 10.), (.25, 7.), (.75, 7.), (1., 10.)))
    starts = np.array([[-1., 0., 6.], [-1., 0., 8.], [-1., .49, 8.]])
    ends = starts + [2., 0., 0.]
    assert wall_volume_hits(shape, starts, ends).tolist() == [True, False, True]


def test_broken_notch_sight_movement_reach_damage_and_cached_fields_agree(arena):
    grid = get_map()
    actor = creature('Observer', (2, 3, 0))
    item = build_authored_item('environment.wall.dressed_stone_broken_b', actor.uuid)
    item.place_on_grid((3, 3, 0))
    assert grid.raycast_clear((2, 3, 0), (5, 3, 0))  # 4.8ft notch, six-foot sight
    assert (5, 3, 0) in grid.compute_fov((2, 3, 0), 10)
    assert not grid.can_transition((3, 3, 0), (4, 3, 0))
    assert grid.can_reach_between((2, 3, 0), (5, 3, 0), PhysicalAccess.PROJECTILE, actor.uuid)
    before = grid.compute_paths((3, 3, 0), max_distance=1)
    assert not has_route(before, (4, 3, 0))
    item.receive_damage(item.get_hp(), DamageType.BLUDGEONING, actor.uuid)
    assert grid.can_transition((3, 3, 0), (4, 3, 0))
    after = grid.compute_paths((3, 3, 0), max_distance=1)
    assert has_route(after, (4, 3, 0))
    assert item.to_item_presentation_state().construction_geometry is None
    assert not grid.get_object_placement(item.uuid).touched_cells


def test_diagonal_thickness_overhang_and_terminal_surface_do_not_fill_neighbors(arena):
    grid = get_map()
    item = build_authored_item('environment.wall.dressed_stone_diagonal_rising', uuid4())
    item.place_on_grid((4, 4, 0))
    geometry = item.to_item_presentation_state().construction_geometry
    assert geometry is not None
    # End-cap/thickness outside the nominal cell, and a nearby line outside it.
    starts = np.array([[4.6, 4., 6.], [4.8, 4., 6.]])
    ends = np.array([[4.6, 4.5, 6.], [4.8, 4.5, 6.]])
    assert wall_volume_hits(geometry, starts, ends).tolist() == [True, False]
    assert (5, 4, 0) in grid.get_object_placement(item.uuid).touched_cells
    assert grid.is_walkable_for(5, 4, 0)
    assert not grid.is_walkable_for(4, 4, 0)
    assert not grid.raycast_clear((2, 4, 0), (6, 4, 0))
    assert grid.raycast_clear((2, 4, 0), (4, 4, 0))  # see the wall's near face
    assert (4, 4, 0) in grid.compute_fov((2, 4, 0), 10)
    assert grid.can_transition((2, 4, 0), (3, 4, 0))
    item.destroy()
    assert grid.raycast_clear((2, 4, 0), (6, 4, 0))
    assert (6, 4, 0) in grid.compute_fov((2, 4, 0), 10)


@pytest.mark.parametrize('turns', range(4))
def test_selected_curves_are_finite_clips_and_broken_top_rotates_with_them(turns):
    shape = SHAPED_WALL_PROFILES['environment.wall.tower_curve_1_broken'].geometry
    def rotate(points):
        result = points.copy()
        for _ in range(turns):
            result[:, 0], result[:, 1] = -result[:, 1].copy(), result[:, 0].copy()
        return result
    starts = np.array([[-1., 0., 1.], [-1., 0., 4.5], [-1., 1.2, 1.]])
    ends = starts + [2., 0., 0.]
    expected = wall_volume_hits(shape, starts, ends)
    assert expected.tolist() == [True, False, False]
    actual = placed_wall_geometry(shape, (0, 0, 0), turns)
    assert wall_volume_hits(actual, rotate(starts), rotate(ends)).tolist() == expected.tolist()


def test_curves_do_not_create_a_full_ring_or_walkable_top(arena):
    grid = get_map()
    item = build_authored_item('environment.wall.tower_curve_1', uuid4())
    item.place_on_grid((4, 4, 0), orientation=CardinalDirection.NORTH)
    assert grid.raycast_clear((2, 4, 0), (6, 4, 0))  # five-foot wall below sight
    assert not grid.is_walkable_for(4, 4, 0)
    assert grid.can_transition((2, 4, 0), (3, 4, 0))
    assert not grid.has_tile(4, 4, 1)
    assert len(grid.get_object_placement(item.uuid).covered_supports) == 1


def test_all_selected_wall_profiles_build_and_retire_with_optional_base(arena):
    for item_id in SHAPED_WALL_PROFILES:
        item = build_authored_item(item_id, uuid4(), variant=ItemVisualVariantParameters(wall_base='none'))
        assert item.get_local_wall_geometry() is not None
        assert item.retire()


def test_body_band_boundaries_allow_below_and_above_but_not_inside(arena):
    grid = get_map()
    raised = build_authored_item('environment.wall.dressed_stone_intact_control', uuid4())
    raised.place_on_grid((3, 3, 0), base_height_steps=1)
    assert grid.can_transition((3, 3, 0), (4, 3, 0))
    assert has_route(grid.compute_paths((3, 3, 0), max_distance=1), (4, 3, 0))
    raised.retire()
    low = build_authored_item('environment.wall.dressed_stone_half', uuid4())
    low.place_on_grid((3, 3, 0))
    grid.set_tile(3, 3, 1)
    grid.set_tile(4, 3, 1)
    assert not grid.can_transition((3, 3, 0), (4, 3, 0))
    assert grid.can_transition((3, 3, 1), (4, 3, 1))
    assert has_route(grid.compute_paths((3, 3, 1), max_distance=1), (4, 3, 1))


def test_partial_cut_clears_real_material_and_retains_the_upper_cap(arena):
    grid = get_map()
    wall = build_authored_item('environment.wall.dressed_stone_intact_control', uuid4())
    wall.place_on_grid((3, 3, 0))
    assert not grid.raycast_clear((2, 3, 0), (5, 3, 0))
    cause = Event(name='Admitted wall cut', source_entity_uuid=uuid4(), event_type=EventType.BASE_ACTION,
                  phase=EventPhase.EFFECT)
    assert grid.remove_object_section(wall.uuid,
        ObjectSectionVolume(minimum_position=(3, 3, 0), base_height_steps=0), cause)
    assert grid.raycast_clear((2, 3, 0), (5, 3, 0))
    assert grid.can_transition((3, 3, 0), (4, 3, 0))
    geometry = wall.to_item_presentation_state().construction_geometry
    assert geometry is not None and (4, 3, 0) in geometry.removed_cells  # coping overhang was cut too
    starts = np.array([[2., 3., 6.], [2., 3., 10.1]])
    assert wall_volume_hits(geometry, starts, starts + [3., 0., 0.]).tolist() == [False, True]
    grid.move_object(wall.uuid, (7, 3, 0), orientation=CardinalDirection.NORTH)
    assert grid.raycast_clear((7, 2, 0), (7, 5, 0))


def test_exterior_views_see_offset_and_hollow_wall_surfaces(arena):
    grid = get_map()
    for item_id in ('environment.wall.dressed_stone_intact_control', 'environment.wall.arena_curve_1'):
        wall = build_authored_item(item_id, uuid4())
        wall.place_on_grid((4, 4, 0))
        assert grid.raycast_clear((6, 6, 0), (4, 4, 0))
        assert (4, 4, 0) in grid.compute_fov((6, 6, 0), 10)
        assert grid.can_optical_transition((5, 5, 0), (4, 4, 0))
        wall.retire()


def test_lights_refresh_on_shape_place_move_retire_and_top_surface_is_clipped(arena):
    grid = get_map()
    light = grid.add_light_source((2, 3, 0), bright_radius_feet=60, dim_radius_feet=0)
    target = (6, 3, 0)
    assert target in grid.get_light_source_affected_positions(light)
    wall = build_authored_item('environment.wall.dressed_stone_intact_control', uuid4())
    wall.place_on_grid((3, 3, 0))
    assert target not in grid.get_light_source_affected_positions(light)
    assert target not in grid.compute_fov((2, 3, 0), 12)
    shown, _ = grid.volume_surface_sight((2, 3, 0), [(6, 3)], (6, 3, 0), 30)
    assert shown[target]  # the visible sphere top has lower clipping planes
    grid.orient_object(wall.uuid, CardinalDirection.NORTH)
    assert target in grid.get_light_source_affected_positions(light)
    grid.orient_object(wall.uuid, CardinalDirection.EAST)
    assert target not in grid.get_light_source_affected_positions(light)
    grid.move_object(wall.uuid, (3, 6, 0))
    assert target in grid.get_light_source_affected_positions(light)
    grid.move_object(wall.uuid, (3, 3, 0))
    assert target not in grid.get_light_source_affected_positions(light)
    wall.retire()
    assert target in grid.get_light_source_affected_positions(light)


def test_selected_run_and_arena_mount_use_real_independent_owners(arena):
    walls = place_workshop_wall_run((4, 4, 0), family='redwood', design='full_to_half',
                                    orientation=CardinalDirection.NORTH)
    assert [get_map().get_object_position(wall.uuid) for wall in walls] == [(5, 4, 0), (4, 4, 0), (3, 4, 0)]
    assert walls[-1].item_id == 'environment.wall.redwood_half'
    walls[1].destroy()
    assert walls[0].get_hp() > 0 and walls[2].get_hp() > 0
    arena_wall = place_shaped_wall('environment.wall.arena_curve_1', (8, 4, 0))
    assert arena_wall.to_item_presentation_state().construction_geometry.base_height_steps == 3
    assert get_map().can_transition((8, 4, 0), (9, 4, 0))


@pytest.mark.parametrize('design', ('stone_window', 'redwood_door'))
def test_selected_opening_bays_keep_existing_open_close_and_separate_flanks(arena, design):
    grid = get_map()
    parts = place_workshop_opening_bay((5, 4, 0), design=design)
    assert len(parts) == (4 if design == 'stone_window' else 3)
    assert all(part.get_hp() > 0 for part in parts)
    middle = parts[2] if design == 'stone_window' else parts[1]
    assert middle.get_spatial_open_state() is False
    middle.open()
    assert middle.get_spatial_open_state() is True
    assert not grid.can_transition((5, 3, 0), (6, 3, 0))
    assert not grid.can_transition((5, 5, 0), (6, 5, 0))
    if design == 'redwood_door':
        assert grid.can_transition((5, 4, 0), (6, 4, 0))


def test_vertical_ray_does_not_skip_an_entire_target_column(arena):
    grid = get_map()
    # End has no intervening slab: raycast is also used to query native geometry.
    item = build_authored_item('environment.wall.dressed_stone_diagonal_rising', uuid4())
    item.place_on_grid((4, 4, 0), base_height_steps=2)
    assert not grid.raycast_clear((4, 4, 0), (4, 4, 5))
    item.retire()
    assert grid.raycast_clear((4, 4, 0), (4, 4, 5))
