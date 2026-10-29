"""Area membership, Preview and damage share exact support addresses."""
import pytest

from dnd.actions_functional import (execute_available_action, free_aim_target,
    get_available_actions, preview_available_selection, register_spell)
from dnd.core.aoe import Cone, Cube, Cylinder, Line, Sphere, objective_footprint
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import EventPhase, EventQueue, TakeDamageEvent
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.evocation import Fireball
from tests.manual.spell_regression_support import create_spell_regression_actor


@pytest.fixture(autouse=True)
def runtime():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def floors():
    grid = get_map()
    for z in (0, 2, 4):
        grid.create_rectangle(0, 0, 9, 3, z=z)
    return grid


@pytest.mark.parametrize('shape,expected', [
    (Sphere(radius_feet=10, propagation='ignore_barriers'), {2}),
    (Cube(size_feet=10, centered=True, propagation='ignore_barriers'), {2}),
    (Cylinder(radius_feet=5, height_feet=10), {2}),
    (Cone(length_feet=10, propagation='ignore_barriers'), {2}),
    (Line(length_feet=10, propagation='ignore_barriers'), {2}),
])
def test_measured_fallback_keeps_each_shape_on_its_aimed_floor(shape, expected):
    floors()
    origin, aim = (3,1,2), (5,1,2)
    if shape.emanates_from_aim():
        aim = origin
    footprint = objective_footprint(shape, aim, origin)
    assert {cell[2] for cell in footprint} == expected
    planar = {(x,y) for x,y,z in footprint if z == 2}
    for z in expected:
        assert {(x,y) for x,y,level in footprint if level == z} == planar


@pytest.mark.parametrize('propagation', ['line_of_effect','connected'])
def test_area_fallback_does_not_cross_a_deck_or_open_shaft(propagation):
    grid = floors()
    shape = Sphere(radius_feet=30, propagation=propagation)
    origin = (1,1,0)
    before = objective_footprint(shape,origin,origin)
    assert {cell[2] for cell in before} == {0}
    grid.remove_tile(2,1,2)
    grid.remove_tile(2,1,4)
    assert objective_footprint(shape,origin,origin) == before


def test_fireball_preview_matches_own_floor_damage_without_upper_aliasing():
    grid = floors()
    grid.remove_tile(2,1,2)
    source = create_spell_regression_actor('Caster',(0,1,0),'heroes',spell_slots={3:1})
    lower = create_spell_regression_actor('Lower',(3,1,0),'enemies')
    upper = create_spell_regression_actor('Upper',(4,1,2),'enemies')
    covered = create_spell_regression_actor('Covered',(4,1,4),'enemies')
    register_spell(source,Fireball)
    Entity.update_all_entities_senses(max_distance=30)
    row = next(row for row in get_available_actions(source).all_actions if row.behavior_id=='spell.fireball')
    aim = free_aim_target(row,(1,1,0))
    preview = preview_available_selection(source,row,(aim,))
    assert preview.can_confirm, preview.reason
    assert lower.uuid in preview.affected_entity_uuids
    assert upper.uuid not in preview.affected_entity_uuids
    assert covered.uuid not in preview.affected_entity_uuids
    hp = {actor.uuid:actor.get_normal_hp() for actor in (lower,upper,covered)}
    cursor = EventQueue.event_cursor()
    with fixed_dice_faces(*([2]*300)):
        result = execute_available_action(source,row,aim)
    assert result is not None and not result.canceled
    damage = [event for _,event in EventQueue.iter_events_since(cursor)
        if isinstance(event,TakeDamageEvent) and event.phase is EventPhase.COMPLETION]
    for actor in (lower,):
        assert actor.get_normal_hp() < hp[actor.uuid]
        assert sum(event.target_entity_uuid == actor.uuid for event in damage) == 1
    assert upper.get_normal_hp() == hp[upper.uuid]
    assert covered.get_normal_hp() == hp[covered.uuid]
