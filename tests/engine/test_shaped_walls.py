"""Shaped content walls fill their cell on the one grid path: sight, light, movement and reach agree, in the
bands the wall's height rounds to. The exact shape is presentation only."""
from uuid import uuid4

import pytest

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.shaped_wall_builders import SHAPED_WALL_PROFILES
from dnd.content.items.static_architecture import place_shaped_wall, place_workshop_wall_run, place_workshop_opening_bay
from dnd.core.creature_types import DamageType
from dnd.core.effect_types import ObjectSectionVolume
from dnd.core.events import Event, EventPhase, EventType
from dnd.core.gridmap import get_map
from dnd.core.navigation import has_route
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from tests.engine.test_triskelion_hazards_and_traps import arena, creature

__all__ = ['arena']


# Bands filled: the wall's highest top rounded to whole five-foot bands, at least one, from its mounting.
BANDS = (('environment.wall.dressed_stone_intact_control', (0, 1)), ('environment.wall.redwood_broken_a', (0, 1)),
         ('environment.wall.dressed_stone_half', (0,)), ('environment.wall.redwood_half_broken', (0,)),
         ('environment.wall.dressed_stone_diagonal_falling', (0, 1)), ('environment.wall.tower_curve_1', (0,)),
         ('environment.wall.tower_curve_2_broken', (0,)), ('environment.wall.arena_curve_1', (3, 4)))


@pytest.mark.parametrize('item_id, bands', BANDS)
def test_a_shaped_wall_fills_its_cell_in_its_rounded_bands(arena, item_id, bands):
    wall = place_shaped_wall(item_id, (4, 4, 0))
    placement = get_map().get_object_placement(wall.uuid)
    assert placement.band_heights(placement.position) == bands, item_id
    assert get_map().is_walkable_for(4, 4, 0) is (0 not in bands), item_id


def test_broken_notch_sight_movement_reach_damage_and_cached_fields_agree(arena):
    grid = get_map()
    actor = creature('Observer', (2, 3, 0))
    item = build_authored_item('environment.wall.dressed_stone_broken_b', actor.uuid)
    item.place_on_grid((3, 3, 0))
    # The 4.8 ft notch opens no whole band: the cell blocks six-foot sight, projectiles and bodies.
    assert not grid.raycast_clear((2, 3, 0), (5, 3, 0))
    assert (5, 3, 0) not in grid.compute_fov((2, 3, 0), 10)
    assert not grid.is_walkable_for(3, 3, 0)
    assert not grid.can_reach_between((2, 3, 0), (5, 3, 0), PhysicalAccess.PROJECTILE, actor.uuid)
    item.receive_damage(item.get_hp(), DamageType.BLUDGEONING, actor.uuid)
    assert grid.raycast_clear((2, 3, 0), (5, 3, 0))
    assert grid.is_walkable_for(3, 3, 0)
    assert has_route(grid.compute_paths((2, 3, 0), max_distance=2), (4, 3, 0))


def test_diagonal_thickness_overhang_and_terminal_surface_do_not_fill_neighbors(arena):
    grid = get_map()
    item = build_authored_item('environment.wall.dressed_stone_diagonal_rising', uuid4())
    item.place_on_grid((4, 4, 0))
    assert item.to_item_presentation_state().construction_geometry is None   # its artwork draws the diagonal
    assert grid.is_walkable_for(5, 4, 0)
    assert not grid.is_walkable_for(4, 4, 0)
    assert not grid.raycast_clear((2, 4, 0), (6, 4, 0))
    assert grid.raycast_clear((2, 4, 0), (4, 4, 0))  # see the wall's near face
    assert (4, 4, 0) in grid.compute_fov((2, 4, 0), 10)
    assert grid.can_transition((2, 4, 0), (3, 4, 0))
    item.destroy()
    assert grid.raycast_clear((2, 4, 0), (6, 4, 0))
    assert (6, 4, 0) in grid.compute_fov((2, 4, 0), 10)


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
    assert not grid.is_walkable_for(3, 3, 0)
    assert grid.is_walkable_for(3, 3, 1)
    assert grid.can_transition((3, 3, 1), (4, 3, 1))
    assert has_route(grid.compute_paths((3, 3, 1), max_distance=1), (4, 3, 1))


def test_partial_cut_clears_the_upper_band_and_retains_the_stump(arena):
    grid = get_map()
    wall = build_authored_item('environment.wall.dressed_stone_intact_control', uuid4())
    wall.place_on_grid((3, 3, 0))
    assert not grid.raycast_clear((2, 3, 0), (5, 3, 0))
    cause = Event(name='Admitted wall cut', source_entity_uuid=uuid4(), event_type=EventType.BASE_ACTION,
                  phase=EventPhase.EFFECT)
    assert grid.remove_object_section(wall.uuid,
        ObjectSectionVolume(minimum_position=(3, 3, 0), base_height_steps=1), cause)
    assert grid.raycast_clear((2, 3, 0), (5, 3, 0))         # six-foot sight passes over the stump
    assert not grid.is_walkable_for(3, 3, 0)                # the ground band stands
    assert not grid.remove_object_section(wall.uuid,        # the last band is the owner's to retire
        ObjectSectionVolume(minimum_position=(3, 3, 0), base_height_steps=0), cause)
    grid.move_object(wall.uuid, (7, 3, 0), orientation=CardinalDirection.NORTH)
    assert grid.is_walkable_for(3, 3, 0) and not grid.is_walkable_for(7, 3, 0)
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


def test_lights_refresh_on_shape_place_move_retire(arena):
    grid = get_map()
    light = grid.add_light_source((2, 3, 0), bright_radius_feet=60, dim_radius_feet=0)
    target = (6, 3, 0)
    assert target in grid.get_light_source_affected_positions(light)
    wall = build_authored_item('environment.wall.dressed_stone_intact_control', uuid4())
    wall.place_on_grid((3, 3, 0))
    assert target not in grid.get_light_source_affected_positions(light)
    assert target not in grid.compute_fov((2, 3, 0), 12)
    grid.orient_object(wall.uuid, CardinalDirection.NORTH)   # turning only redraws a cell-filling wall
    assert target not in grid.get_light_source_affected_positions(light)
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
    assert get_map().get_object_placement(arena_wall.uuid).base_height_steps == 3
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
    flanks = [part for part in parts if part.item_id in SHAPED_WALL_PROFILES]
    assert flanks and not any(grid.is_walkable_for(*grid.get_object_position(part.uuid)) for part in flanks)
    if design == 'redwood_door':
        assert grid.can_transition((5, 4, 0), (6, 4, 0))



def test_vertical_ray_does_not_skip_an_entire_target_column(arena):
    grid = get_map()
    # A line within one column reads that column's centres between its ends, as every line reads the cells it passes.
    item = build_authored_item('environment.wall.dressed_stone_diagonal_rising', uuid4())
    item.place_on_grid((4, 4, 0), base_height_steps=2)
    assert not grid.raycast_clear((4, 4, 0), (4, 4, 5))
    item.retire()
    assert grid.raycast_clear((4, 4, 0), (4, 4, 5))
