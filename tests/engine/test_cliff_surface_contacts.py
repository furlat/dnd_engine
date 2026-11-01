"""Tall boundary observation follows material, not its remote support address."""

from uuid import uuid4

import pytest

from dnd.blocks.sensory import capture_senses_snapshot
from dnd.content.items.environment_item_builders import build_cliff_face
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.entity import EntityConfig
from dnd.items.environment import DirectionalWall
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.conjuration import FogCloudZone
from dnd.types.senses import SenseMode, SensesType
from dnd.types.world import CardinalDirection, LightLevel
from tests.engine.support import create_test_entity
from tests.engine.test_xyz_layered_senses import check_refresh_and_fold


@pytest.fixture(autouse=True)
def fresh():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def scene(origin=(6, 3, 0), light=LightLevel.BRIGHT_LIGHT, base=0, height=8,
          direction=CardinalDirection.EAST):
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 7, z=0, default_light=light)
    grid.set_tile(3, 3, max(8, base + height), default_light=LightLevel.BRIGHT_LIGHT)
    if origin[2]:
        grid.set_tile(*origin, default_light=light)
    face = build_cliff_face(height_steps=height)
    face.place_on_grid((3, 3, max(8, base + height)), boundary_direction=direction, base_height_steps=base)
    observer = create_test_entity(name='Observer', config=EntityConfig(position=origin, faction='party'))
    observer.update_entity_senses(max_distance=20)
    return grid, observer, face


@pytest.mark.parametrize('direction,origin', [
    (CardinalDirection.EAST, (6, 3, 0)), (CardinalDirection.WEST, (0, 3, 0)),
    (CardinalDirection.NORTH, (3, 6, 0)), (CardinalDirection.SOUTH, (3, 0, 0))])
def test_lower_observer_sees_material_on_every_cardinal_face_without_air_tiles(direction, origin):
    grid, observer, face = scene(origin=origin, direction=direction)
    supports = set(grid.get_all_tiles())
    assert observer.senses.objects[face.uuid].visual
    snapshot = capture_senses_snapshot(observer.senses)
    check_refresh_and_fold(observer, snapshot, EventQueue.event_cursor())
    assert set(grid.get_all_tiles()) == supports


@pytest.mark.parametrize('origin,base,height,expected', [
    ((6, 3, 0), 4, 4, True),
    ((6, 3, 0), 30, 2, False),
    ((8, 3, 4), 0, 2, True),
])
def test_surface_range_and_downward_sight(origin, base, height, expected):
    _, observer, face = scene(origin=origin, base=base, height=height)
    assert (face.uuid in observer.senses.objects and observer.senses.objects[face.uuid].visual) == expected


@pytest.mark.parametrize('darkvision,seen', [(0, False), (10, False), (60, True)])
def test_remote_bright_support_does_not_light_a_dark_cliff(darkvision, seen):
    _, observer, face = scene(light=LightLevel.DARKNESS, base=4, height=4)
    observer.senses.sense_modes = ([SenseMode(sense_type=SensesType.DARKVISION, range_feet=darkvision)]
                                  if darkvision else [])
    observer.update_entity_senses(max_distance=20)
    assert (face.uuid in observer.senses.objects and observer.senses.objects[face.uuid].visual) == seen


def test_upper_only_blocker_changes_surface_contact_without_a_floor_change():
    grid, observer, face = scene(base=4, height=4)
    assert observer.senses.objects[face.uuid].visual
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    # Same incident face, another owner at a different anchor. Its entire
    # material span hides this piece, while leaving ground sight unchanged.
    grid.set_tile(4, 3, 4)
    wall = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.front_wall', vertical_extent_steps=4)
    wall.place_on_grid((4, 3, 4), boundary_direction=CardinalDirection.WEST)
    assert face.uuid not in observer.senses.objects
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    grid.remove_object(wall.uuid)
    assert observer.senses.objects[face.uuid].visual
    check_refresh_and_fold(observer, before, cursor)


def test_intervening_wall_hides_all_bands_then_removal_reveals_them():
    grid, observer, face = scene()
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    walls = []
    for y in range(7):
        wall = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.front_wall', vertical_extent_steps=10)
        wall.place_on_grid((5, y, 0), boundary_direction=CardinalDirection.EAST)
        walls.append(wall)
    assert face.uuid not in observer.senses.objects
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    for wall in walls:
        grid.remove_object(wall.uuid)
    assert observer.senses.objects[face.uuid].visual
    check_refresh_and_fold(observer, before, cursor)


def test_roof_slab_blocks_upward_surface_and_removal_reveals_it():
    grid, observer, face = scene(base=4, height=4)
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    for x in range(4, 9):
        for y in range(7):
            grid.set_tile(x, y, 2, default_light=LightLevel.BRIGHT_LIGHT)
    assert face.uuid not in observer.senses.objects
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    for x in range(4, 9):
        for y in range(7):
            grid.remove_tile(x, y, 2)
    assert observer.senses.objects[face.uuid].visual
    check_refresh_and_fold(observer, before, cursor)


def test_adjacent_tall_wall_keeps_blindsight_contact_in_darkness():
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 5, z=0, default_light=LightLevel.DARKNESS)
    wall = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.front_wall', vertical_extent_steps=8)
    wall.place_on_grid((2, 2, 0), boundary_direction=CardinalDirection.EAST)
    observer = create_test_entity(name='Blind observer', config=EntityConfig(position=(3, 2, 0)))
    observer.senses.sense_modes = [SenseMode(sense_type=SensesType.BLINDSIGHT, range_feet=10)]
    observer.update_entity_senses(max_distance=20)
    assert wall.uuid in observer.senses.objects
    assert SensesType.BLINDSIGHT in observer.senses.objects[wall.uuid].special_senses


def test_source_fog_hides_material_above_it_and_releases_on_removal():
    _, observer, face = scene(base=4, height=4)
    before, cursor = capture_senses_snapshot(observer.senses), EventQueue.event_cursor()
    fog = FogCloudZone(source_entity_uuid=observer.uuid, position=observer.position,
                      affected_positions={observer.position})
    fog.activate(parent_event=None)
    assert face.uuid not in observer.senses.objects
    before = check_refresh_and_fold(observer, before, cursor)
    cursor = EventQueue.event_cursor()
    fog.deactivate(parent_event=None)
    assert observer.senses.objects[face.uuid].visual
    check_refresh_and_fold(observer, before, cursor)
