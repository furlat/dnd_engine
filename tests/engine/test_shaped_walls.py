"""Shaped content walls on the one grid path, each on the grid shape its footprint fits best.

Straight pieces (intact, broken-top, half) are ordinary border walls on their orientation's border, in the bands
their height rounds to. Diagonal pieces and the arena's second curve stand on their cell's diagonal: a line across it
stops, a line through one triangle passes, the cell is closed to movement and to a spreading effect. The tower's thick
curves fill their cell; the arena's first curve clips a corner and blocks nothing. Sight, light, reach and movement
agree; the exact shape is the artwork's."""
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
from dnd.types.materials import Material, TileSurface
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection
from tests.engine.test_triskelion_hazards_and_traps import arena, creature

__all__ = ['arena']

EAST, NORTH = CardinalDirection.EAST, CardinalDirection.NORTH
RISING = 'environment.wall.dressed_stone_diagonal_rising'


def check_lines(cases):
    """Each (origin, target, clear): sight (FOV and raycast, the vector reader) and a projectile's reach (the
    one-line reader) give the same answer."""
    grid = get_map()
    actor = creature('Observer', (15, 7, 0))
    for origin, target, clear in cases:
        seen = (target in grid.compute_fov(origin, 20), grid.raycast_clear(origin, target),
                grid.can_reach_between(origin, target, PhysicalAccess.PROJECTILE, actor.uuid))
        assert seen == (clear,) * 3, (origin, target, seen)


# Bands: the wall's highest top rounded to whole five-foot bands, at least one, from its mounting.
STRAIGHT = (('environment.wall.dressed_stone_intact_control', (0, 1)), ('environment.wall.redwood_broken_a', (0, 1)),
            ('environment.wall.dressed_stone_full_to_half', (0, 1)), ('environment.wall.dressed_stone_half', (0,)),
            ('environment.wall.redwood_half_broken', (0,)))


@pytest.mark.parametrize('item_id, bands', STRAIGHT)
@pytest.mark.parametrize('orientation, beyond', ((EAST, (5, 4, 0)), (NORTH, (4, 5, 0))))
def test_a_straight_piece_is_a_border_wall_of_its_height(arena, item_id, bands, orientation, beyond):
    grid = get_map()
    wall = place_shaped_wall(item_id, (4, 4, 0), orientation=orientation)
    placement = grid.get_object_placement(wall.uuid)
    assert placement.boundary_direction is orientation
    assert placement.band_heights(placement.position) == bands
    assert grid.is_walkable_for(4, 4, 0) and grid.is_walkable_for(*beyond)
    assert not grid.can_transition((4, 4, 0), beyond)
    side = (3, 4, 0) if orientation is EAST else (4, 3, 0)
    assert grid.can_transition((4, 4, 0), side)
    far = (beyond[0] + 2 * (beyond[0] - 4), beyond[1] + 2 * (beyond[1] - 4), 0)
    # Six-foot sight passes over a half wall, not over a full one.
    check_lines(((side, far, bands == (0,)),))


DIAGONAL = (('environment.wall.dressed_stone_diagonal_rising', EAST, 'rising'),
            ('environment.wall.redwood_diagonal_falling', EAST, 'falling'),
            ('environment.wall.dressed_stone_diagonal_rising', NORTH, 'falling'),
            ('environment.wall.redwood_diagonal_falling', NORTH, 'rising'),
            ('environment.wall.arena_curve_2', EAST, 'falling'))


@pytest.mark.parametrize('item_id, orientation, world', DIAGONAL)
def test_a_diagonal_piece_stops_lines_across_its_diagonal_and_closes_its_cell(arena, item_id, orientation, world):
    grid = get_map()
    item = build_authored_item(item_id, uuid4())
    item.place_on_grid((4, 4, 0), orientation=orientation, base_height_steps=0)
    assert not grid.is_walkable_for(4, 4, 0)
    assert all(grid.is_walkable_for(x, y, 0) for x, y in ((3, 4), (5, 4), (4, 3), (4, 5)))
    check_lines((
        ((1, 4, 0), (7, 4, 0), False), ((4, 1, 0), (4, 7, 0), False),    # across, west-east and south-north
        ((1, 1, 0), (7, 7, 0), False), ((1, 7, 0), (7, 1, 0), False),    # through the centre, on both diagonals
        ((1, 4, 0), (4, 4, 0), True),                                     # the wall's own cell is seen
        # Entering west and leaving north: one triangle of a rising diagonal, across a falling one.
        ((2, 3, 0), (6, 6, 0), world == 'rising'),
    ))
    item.destroy()
    check_lines((((1, 4, 0), (7, 4, 0), True),))


def test_a_chain_of_diagonal_pieces_is_closed_at_its_joints(arena):
    grid = get_map()
    for step in range(7):
        build_authored_item(RISING, uuid4()).place_on_grid((step, step, 0))
    # A line through the corner two pieces share crosses the wall; past the chain's end corner it passes.
    check_lines((((2, 3, 0), (3, 2, 0), False), ((1, 4, 0), (4, 1, 0), False), ((4, 7, 0), (7, 4, 0), False),
                 ((6, 7, 0), (7, 6, 0), True)))
    # Across its square the chain parts a spreading effect; its cells are reached, not passed.
    square = {(x, y, 0) for x in range(7) for y in range(7)}
    spread = grid.connected_propagation_positions((0, 6, 0), square)
    assert (3, 3, 0) in spread and (6, 0, 0) not in spread
    # A body cannot step diagonally through a joint (both cells beside it are closed), nor walk across.
    walker = creature('Walker', (1, 2, 0))
    assert not grid.can_transition((1, 2, 0), (2, 1, 0), walker.uuid)
    assert not has_route(grid.compute_paths((1, 2, 0), max_distance=4, requesting_entity_uuid=walker.uuid), (3, 1, 0))


def test_thick_tower_curves_fill_their_cell_and_a_corner_clip_blocks_nothing(arena):
    grid = get_map()
    tower = build_authored_item('environment.wall.tower_curve_2', uuid4())
    tower.place_on_grid((4, 4, 0), base_height_steps=1)        # raised into six-foot sight
    check_lines((((1, 4, 0), (7, 4, 0), False), ((1, 1, 0), (7, 7, 0), False), ((2, 3, 0), (6, 6, 0), False)))
    tower.retire()
    clip = build_authored_item('environment.wall.arena_curve_1', uuid4())
    clip.place_on_grid((4, 4, 0), base_height_steps=0)
    check_lines((((1, 4, 0), (7, 4, 0), True), ((2, 3, 0), (6, 6, 0), True)))
    assert grid.is_walkable_for(4, 4, 0) and clip.get_hp() > 0


def test_a_line_within_a_diagonal_pieces_column_passes_its_centre(arena):
    grid = get_map()
    grid.set_tile(4, 4, 4, surface=TileSurface(base_material=Material.GLASS))   # seen through from below
    actor = creature('Observer', (15, 7, 0))

    def seen():   # the vector reader (FOV) and the one-line reader (raycast) agree
        both = ((4, 4, 4) in grid.compute_fov((4, 4, 0), 20), grid.raycast_clear((4, 4, 0), (4, 4, 4)))
        assert both[0] == both[1], both
        return both[0]
    assert seen()
    item = build_authored_item(RISING, uuid4())
    item.place_on_grid((4, 4, 0), base_height_steps=2)
    assert not seen()
    assert not grid.can_reach_between((4, 4, 0), (4, 4, 4), PhysicalAccess.PROJECTILE, actor.uuid)
    item.retire()
    assert seen()


def test_low_curves_stay_below_sight_and_close_their_cell(arena):
    grid = get_map()
    item = build_authored_item('environment.wall.tower_curve_1', uuid4())
    item.place_on_grid((4, 4, 0), orientation=NORTH)
    check_lines((((2, 4, 0), (6, 4, 0), True),))   # five-foot wall below six-foot sight
    assert not grid.is_walkable_for(4, 4, 0)
    assert grid.can_transition((2, 4, 0), (3, 4, 0))
    assert not grid.has_tile(4, 4, 1)
    assert len(grid.get_object_placement(item.uuid).covered_supports) == 1


def test_all_selected_wall_profiles_build_and_retire_with_optional_base(arena):
    for item_id in SHAPED_WALL_PROFILES:
        item = build_authored_item(item_id, uuid4(), variant=ItemVisualVariantParameters(wall_base='none'))
        assert item.retire()


def test_broken_notch_stops_sight_reach_and_bodies_until_destroyed(arena):
    grid = get_map()
    actor = creature('Observer', (2, 3, 0))
    item = build_authored_item('environment.wall.dressed_stone_broken_b', actor.uuid)
    item.place_on_grid((3, 3, 0), boundary_direction=EAST)
    # The 4.8 ft notch opens no whole band: the border blocks six-foot sight, projectiles and bodies.
    check_lines((((2, 3, 0), (5, 3, 0), False),))
    assert not grid.can_transition((3, 3, 0), (4, 3, 0))
    item.receive_damage(item.get_hp(), DamageType.BLUDGEONING, actor.uuid)
    check_lines((((2, 3, 0), (5, 3, 0), True),))
    assert has_route(grid.compute_paths((2, 3, 0), max_distance=2), (4, 3, 0))


def test_body_band_borders_allow_below_and_above_but_not_inside(arena):
    grid = get_map()
    raised = build_authored_item('environment.wall.dressed_stone_intact_control', uuid4())
    raised.place_on_grid((3, 3, 0), boundary_direction=EAST, base_height_steps=1)
    assert grid.can_transition((3, 3, 0), (4, 3, 0))
    raised.retire()
    low = build_authored_item('environment.wall.dressed_stone_half', uuid4())
    low.place_on_grid((3, 3, 0), boundary_direction=EAST)
    grid.set_tile(3, 3, 1)
    grid.set_tile(4, 3, 1)
    assert not grid.can_transition((3, 3, 0), (4, 3, 0))
    assert grid.can_transition((3, 3, 1), (4, 3, 1))
    assert has_route(grid.compute_paths((3, 3, 1), max_distance=1), (4, 3, 1))


def test_partial_cut_clears_the_upper_band_and_retains_the_stump(arena):
    grid = get_map()
    wall = build_authored_item('environment.wall.dressed_stone_intact_control', uuid4())
    wall.place_on_grid((3, 3, 0), boundary_direction=EAST)
    check_lines((((2, 3, 0), (5, 3, 0), False),))
    cause = Event(name='Admitted wall cut', source_entity_uuid=uuid4(), event_type=EventType.BASE_ACTION,
                  phase=EventPhase.EFFECT)
    assert grid.remove_object_section(wall.uuid,
        ObjectSectionVolume(minimum_position=(3, 3, 0), base_height_steps=1), cause)
    check_lines((((2, 3, 0), (5, 3, 0), True),))            # six-foot sight passes over the stump
    assert not grid.can_transition((3, 3, 0), (4, 3, 0))    # the ground band stands
    assert not grid.remove_object_section(wall.uuid,        # the last band is the owner's to retire
        ObjectSectionVolume(minimum_position=(3, 3, 0), base_height_steps=0), cause)


def test_exterior_views_see_offset_and_hollow_wall_surfaces(arena):
    grid = get_map()
    for item_id, side in (('environment.wall.dressed_stone_intact_control', EAST),
                          ('environment.wall.arena_curve_1', None)):
        wall = build_authored_item(item_id, uuid4())
        wall.place_on_grid((4, 4, 0), boundary_direction=side)
        check_lines((((6, 6, 0), (4, 4, 0), True),))
        assert grid.can_optical_transition((5, 5, 0), (4, 4, 0))
        wall.retire()


def test_lights_refresh_as_a_diagonal_piece_is_placed_turned_moved_and_retired(arena):
    grid = get_map()
    light = grid.add_light_source((2, 3, 0), bright_radius_feet=60, dim_radius_feet=0)
    target = (6, 6, 0)   # its line from the light passes the north-west triangle of (4, 4)
    wall = build_authored_item(RISING, uuid4())
    wall.place_on_grid((4, 4, 0))
    assert target in grid.get_light_source_affected_positions(light)
    grid.orient_object(wall.uuid, NORTH)                    # a quarter turn: the falling diagonal
    assert target not in grid.get_light_source_affected_positions(light)
    grid.orient_object(wall.uuid, EAST)
    assert target in grid.get_light_source_affected_positions(light)
    grid.move_object(wall.uuid, (5, 5, 0), orientation=NORTH)   # on the line, across it
    assert target not in grid.get_light_source_affected_positions(light)
    wall.retire()
    assert target in grid.get_light_source_affected_positions(light)


def test_selected_run_and_arena_mount_use_real_independent_owners(arena):
    grid = get_map()
    walls = place_workshop_wall_run((4, 4, 0), family='redwood', design='full_to_half', orientation=NORTH)
    assert [grid.get_object_position(wall.uuid) for wall in walls] == [(5, 4, 0), (4, 4, 0), (3, 4, 0)]
    assert all(grid.get_object_placement(wall.uuid).boundary_direction is NORTH for wall in walls)
    assert walls[-1].item_id == 'environment.wall.redwood_half'
    assert not grid.can_transition((4, 4, 0), (4, 5, 0))
    walls[1].destroy()
    assert walls[0].get_hp() > 0 and walls[2].get_hp() > 0
    assert grid.can_transition((4, 4, 0), (4, 5, 0))
    arena_wall = place_shaped_wall('environment.wall.arena_curve_1', (8, 4, 0))
    assert grid.get_object_placement(arena_wall.uuid).base_height_steps == 3
    assert grid.can_transition((8, 4, 0), (9, 4, 0))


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
    assert [grid.get_object_position(part.uuid) for part in flanks] == [(5, 3, 0), (5, 5, 0)]
    for flank in flanks:
        cell = grid.get_object_position(flank.uuid)
        assert grid.get_object_placement(flank.uuid).boundary_direction is EAST
        assert not grid.can_transition(cell, (6, cell[1], 0))
    if design == 'redwood_door':
        assert grid.can_transition((5, 4, 0), (6, 4, 0))
