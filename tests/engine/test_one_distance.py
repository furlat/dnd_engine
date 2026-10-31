"""One distance (cleanup plan G4, R6, C9): sight radii, area reach and light radii all measure support distance, the
floored planar distance or the height difference, whichever is larger (`support_distance_feet`)."""

import pytest

from dnd.core.aoe import Sphere, line_of_effect_reach
from dnd.core.base_block import LightLevel
from dnd.core.elevation import support_distance_feet
from dnd.core.gridmap import get_map
from dnd.runtime_reset import reset_engine_runtime


@pytest.fixture(autouse=True)
def open_floor():
    reset_engine_runtime()
    get_map().create_rectangle(-10, -10, 21, 21, z=0)
    yield
    reset_engine_runtime()


@pytest.mark.parametrize("cell,inside", [((6, 1, 0), True), ((4, 5, 0), True), ((6, 4, 0), False), ((5, 5, 0), False)],
                         ids=("6.08 floors to 6", "6.40 floors to 6", "7.21", "7.07"))
def test_the_sight_radius_edge_is_the_support_distance(cell, inside):
    assert (support_distance_feet((0, 0, 0), cell) <= 30) is inside
    assert (cell in get_map().compute_fov((0, 0, 0), 6)) is inside
    assert (cell in get_map().compute_propagation_fov((0, 0, 0), 6)) is inside


@pytest.mark.parametrize("radius_feet", [5, 10, 15, 20, 30])
def test_the_area_reach_never_cuts_a_real_sphere(radius_feet):
    """G4: the propagation radius measures support distance, so it reaches every cell of a real sphere on open floor.
    The sphere's own cells keep the plain circle (plan: only the propagation radius moved)."""
    cells = Sphere(radius_feet=radius_feet).positions_from((0, 0, 0), (0, 0, 0))
    assert max(support_distance_feet((0, 0, 0), cell) for cell in cells) <= radius_feet
    assert line_of_effect_reach((0, 0, 0), cells) == cells


@pytest.mark.parametrize("cell,level", [((4, 1, 0), LightLevel.BRIGHT_LIGHT), ((4, 3, 0), LightLevel.DIM_LIGHT),
                                        ((8, 3, 0), LightLevel.DIM_LIGHT), ((9, 0, 0), LightLevel.DARKNESS)],
                         ids=("bright edge 4.12", "dim 5", "dim edge 8.54", "beyond"))
def test_a_torch_lights_its_rings_by_support_distance(cell, level):
    grid = get_map()
    for position in grid.get_all_tiles():
        grid.set_tile_base_light(position, LightLevel.DARKNESS)
    grid.add_light_source((0, 0, 0), bright_radius_feet=20, dim_radius_feet=20)
    tile = grid.get_tile(*cell)
    assert tile is not None and tile.resolved_light_level is level
