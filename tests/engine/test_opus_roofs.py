"""Saltstep's roofs come from the one roof path (`roof_slabs`): every slab of a roof carries the same layout, as
authored for the client's roof planner, and a pitched roof's slabs are not walkable while a terrace is."""
import pytest

from dnd.core.gridmap import get_map
from dnd.maps.opus import saltstep
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import MovementMode


@pytest.fixture(scope='module')
def town():
    reset_engine_runtime()
    grid = get_map()
    saltstep.build(grid)
    yield grid
    reset_engine_runtime()


# The client's table (CLIENT_TO_BACKEND_ROOF_CONSTRUCTION_2026-11-02, section 6): footprint, form, axis, eave, covering.
ROOFS = (('house B', (19, 24, 8, 12), 'gable', 'x', 8, 'clay'),
         ('temple', (8, 15, 16, 21), 'hip', 'x', 10, 'slate'),
         ('belfry', (23, 26, 18, 21), 'hip', 'x', 10, 'slate'))


@pytest.mark.parametrize('name, box, form, axis, eave, covering', ROOFS)
def test_each_saltstep_roof_is_one_layout_on_every_slab(town, name, box, form, axis, eave, covering):
    x0, x1, y0, y1 = box
    cells = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
    layouts = {town.get_tile(x, y, eave).surface.roof for x, y in cells}
    assert len(layouts) == 1, name
    roof = layouts.pop()
    assert (set(roof.footprint), roof.form, roof.ridge_axis, roof.eave_z, roof.covering) == (
        cells, form, axis, eave, covering), name
    # The client draws the pitch above the slab: nothing stands on a pitched roof.
    assert all(town.get_tile(x, y, eave).get_movement_cost(MovementMode.WALKING) <= 0 for x, y in cells), name


def test_house_a_keeps_its_walkable_terrace(town):
    terrace = town.get_tile(8, 8, 8)   # a deck, not a roof layout: unchanged
    assert terrace.surface.roof is None and terrace.get_movement_cost(MovementMode.WALKING) > 0
