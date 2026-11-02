"""Every opus map the client renders builds whole: every piece placed (the kit raises on a refused piece) and every
named place reachable on foot (the kit's own check). A stair climbing a cliff leans on the cliff's face."""
import importlib
import pkgutil

import pytest

import dnd.maps.opus as opus
from dnd.core.gridmap import get_map
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection

MAPS = sorted(info.name for info in pkgutil.iter_modules(opus.__path__) if info.name not in ('kit', 'prefabs'))


@pytest.fixture(autouse=True)
def fresh():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


@pytest.mark.parametrize('name', MAPS)
def test_every_opus_map_builds_whole(name):
    importlib.import_module(f'dnd.maps.opus.{name}').build(get_map())


def test_saltsteps_quay_stair_leans_on_a_faced_cliff():
    importlib.import_module('dnd.maps.opus.saltstep').build(get_map())
    # The east quay stair climbs the y 5|6 cliff at x 24-25: the cliff is faced behind it as on either side.
    faced = {placement.position[0] for placement in get_map()._object_placements.values()
             if placement.boundary_direction is CardinalDirection.SOUTH and placement.position[1] == 6}
    assert set(range(22, 28)) <= faced
