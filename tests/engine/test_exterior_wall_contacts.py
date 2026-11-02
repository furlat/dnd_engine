"""An upper storey's wall over open air is seen through its material from below, like a tall cliff face.

Without it a ground observer never learns the wall (its owner floor is out of sight), so its own reach check
passes through it while the engine's does not: an attack offered at a creature behind it is cancelled at
declaration (Monty-vs-AI log, F6).
"""

import pytest

from dnd.blocks.sensory import capture_senses_snapshot
from dnd.content.items.environment_item_builders import build_directional_wall
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.entity import EntityConfig
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection, LightLevel
from tests.engine.support import create_test_entity
from tests.engine.test_xyz_layered_senses import check_refresh_and_fold


@pytest.fixture(autouse=True)
def fresh():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def tower(origin=(6, 3, 0)):
    """Ground 9 x 7; one upper floor at (3, 3, 2) whose east wall faces open air; an observer east on the ground."""
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 7, z=0, default_light=LightLevel.BRIGHT_LIGHT)
    grid.set_tile(3, 3, 2, default_light=LightLevel.BRIGHT_LIGHT)
    wall = build_directional_wall()
    wall.place_on_grid((3, 3, 2), boundary_direction=CardinalDirection.EAST)
    observer = create_test_entity(name='Observer', config=EntityConfig(position=origin, faction='party'))
    observer.update_entity_senses(max_distance=20)
    return grid, observer, wall


def test_ground_observer_sees_an_upper_wall_over_air_through_its_material():
    grid, observer, wall = tower()
    assert wall.uuid in grid.boundary_surface_ids()
    assert observer.senses.objects[wall.uuid].visual
    snapshot = capture_senses_snapshot(observer.senses)
    check_refresh_and_fold(observer, snapshot, EventQueue.event_cursor())


def test_a_floor_beyond_the_wall_ends_its_hanging_over_air_and_its_removal_restores_it():
    grid, _, wall = tower()
    grid.set_tile(4, 3, 2, default_light=LightLevel.BRIGHT_LIGHT)
    assert wall.uuid not in grid.boundary_surface_ids()
    grid.remove_tile(4, 3, 2)
    assert wall.uuid in grid.boundary_surface_ids()


def test_the_observers_own_reach_check_agrees_with_the_engines_behind_that_wall():
    grid, observer, _ = tower()
    behind = (3, 3, 2)
    for access in (PhysicalAccess.PROJECTILE, PhysicalAccess.WEAPON):
        subjective = grid.can_reach_between((6, 3, 0), behind, access, observer.uuid, subjective=True)
        assert subjective is False
        assert subjective == grid.can_reach_between((6, 3, 0), behind, access, observer.uuid)
