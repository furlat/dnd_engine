"""Roof authoring uses horizontal slabs, real holes and existing landing rules."""

from uuid import uuid4

import pytest

from dnd.content.roofs import place_roof, roof_slabs
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, Trigger, WorldModifiedEvent
from dnd.core.gridmap import get_map
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.materials import Material, TileSurface
from dnd.types.roof import RoofDefinition, RoofFeature
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel
from dnd.world_authoring import set_world_tile_base_light


@pytest.fixture(autouse=True)
def fresh():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


@pytest.mark.parametrize('form,axis', [('flat', None), ('gable', 'x'), ('hip', 'y')])
@pytest.mark.parametrize('open_hole', [False, True])
def test_roof_cover_light_holes_and_landings(form, axis, open_hole):
    grid = get_map()
    grid.create_rectangle(0, 0, 9, 3, z=0, default_light=LightLevel.DARKNESS)
    lower = dict(grid.get_all_tiles())
    footprint = tuple((x, y) for x in range(7) for y in range(3))
    openings = ((3, 1),) if open_hole else ()
    roof = place_roof(footprint, eave_z=2, form=form, ridge_axis=axis, openings=openings)
    assert all(grid.get_tile(*position) is tile for position, tile in lower.items())
    assert set(roof) == {(x, y, 2) for x, y in footprint if (x, y) not in openings}
    assert grid.can_transition((1, 1, 0), (2, 1, 0))
    for cell in roof:
        set_world_tile_base_light(cell, author_uuid=uuid4(), level=LightLevel.DARKNESS)
    start, end = (1, 1, 0), (5, 1, 2)
    for channel in (WorldEdgeChannel.OPTICAL, WorldEdgeChannel.PROPAGATION):
        assert grid.raycast_clear(start, end, channel) == open_hole
        assert grid.raycast_clear(end, start, channel) == open_hole
    light = grid.add_light_source(start, bright_radius_feet=60, dim_radius_feet=0)
    assert (end in grid.get_light_source_affected_positions(light)) == open_hole
    grid.set_tile(8, 1, 2)
    assert bool(grid.transfer_clear((8, 1, 2), [end], None)[0]) == (form == 'flat')
    assert grid.is_walkable_for(*end) == (form == 'flat')


@pytest.mark.parametrize('values', [
    {'footprint': ((0, 0), (0, 0))},
    {'footprint': ((0.5, 0),)},
    {'openings': ((3, 4),)},
    {'openings': ((0, 0),)},
    {'form': 'gable'},
    {'form': 'flat', 'ridge_axis': 'x'},
    {'material': Material.GLASS},
    {'covering': 'tin'},
    {'features': (RoofFeature(kind='chimney', cell=(1, 0), side=CardinalDirection.NORTH),)},   # off the footprint
    {'footprint': ((0, 0), (1, 0)), 'openings': ((1, 0),),                                    # on an opening
     'features': (RoofFeature(kind='dormer', cell=(1, 0), side=CardinalDirection.NORTH),)},
    {'footprint': ((0, 0), (1, 1)), 'form': 'hip', 'ridge_axis': 'x'},     # cells meeting at a corner: two roofs
    {'footprint': ((0, 0), (1, 0), (0, 1)), 'form': 'gable', 'ridge_axis': 'x'},   # an L is a hip, not a gable
])
def test_invalid_layout_is_rejected_without_world_changes(values):
    grid = get_map()
    before = dict(grid.get_all_tiles())
    with pytest.raises(ValueError):
        place_roof(**{'footprint': ((0, 0),), 'eave_z': 2, **values})
    assert grid.get_all_tiles() == before


def test_existing_slab_in_declared_hole_is_not_silently_left_or_removed():
    grid = get_map()
    grid.set_tile(1, 0, 2)
    before = dict(grid.get_all_tiles())
    with pytest.raises(ValueError, match='including openings'):
        place_roof(((0, 0), (1, 0)), eave_z=2, openings=((1, 0),))
    assert grid.get_all_tiles() == before


def test_removing_a_roof_slab_keeps_the_shared_layout_on_the_others():
    grid = get_map()
    cells = place_roof(((0, 0), (1, 0)), eave_z=2)
    surface = grid.get_tile(*cells[0]).surface
    grid.remove_tile(*cells[0])
    assert not grid.has_tile(*cells[0])  # The retained layout does not recreate it.
    assert grid.get_tile(*cells[1]).surface == surface


def test_failed_second_cell_rolls_back_new_roof_without_touching_lower_floor():
    grid = get_map()
    grid.create_rectangle(0, 0, 2, 1, z=0)
    before = dict(grid.get_all_tiles())

    def fail_after_insert(event):
        if (isinstance(event, WorldModifiedEvent) and event.tile_position == (1, 0, 2)
                and grid.get_tile(1, 0, 2) is not None):
            raise RuntimeError('test rejected roof insertion')

    EventQueue.add_pre_completion_callback(fail_after_insert)
    with pytest.raises(RuntimeError, match='rejected roof'):
        place_roof(((0, 0), (1, 0)), eave_z=2)
    assert grid.get_all_tiles() == before


def test_adjacent_roofs_share_no_layout_and_unroofed_serialization_is_unchanged():
    first = place_roof(((1, 0), (0, 0)), eave_z=2)
    second = place_roof(((2, 0), (3, 0)), eave_z=2)
    grid = get_map()
    assert grid.get_tile(*first[0]).surface == grid.get_tile(*first[1]).surface
    assert grid.get_tile(*first[0]).surface != grid.get_tile(*second[0]).surface
    assert RoofDefinition(footprint=((1, 0), (0, 0)), eave_z=2).footprint == ((0, 0), (1, 0))
    assert 'roof' not in TileSurface(base_material=Material.STONE).model_dump()


@pytest.mark.parametrize('event_type,target', [
    (EventType.WORLD_MODIFIED, (0, 0, 2)),
    (EventType.SPATIAL_TILE_CHANGED, (0, 0, 2)),
    (EventType.WORLD_MODIFIED, (1, 0, 2)),
    (EventType.WORLD_MODIFIED, (2, 0, 2)),
])
def test_reentrant_author_cannot_be_overwritten_or_removed_by_roof_cleanup(event_type, target):
    grid = get_map()
    other = []

    def occupy(event, _source):
        if not other:
            # Mark before authoring so this handler does not recurse.
            other.append(None)
            other[0] = grid.set_tile(*target, name='Another author', fire_event=False)
        return event

    handler = EventHandler(name='Another author occupies a roof address', source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=event_type, event_phase=EventPhase.DECLARATION)],
        event_processor=occupy)
    EventQueue.add_event_handler(handler)
    with pytest.raises(ValueError):
        place_roof(((0, 0), (1, 0), (2, 0)), eave_z=2, openings=((2, 0),))
    assert grid.get_all_tiles() == {target: other[0]}


def test_fatal_batch_observer_failure_rolls_back_inserted_roof_cells():
    grid = get_map()
    failed = False

    def fail_once(_events):
        nonlocal failed
        if not failed:
            failed = True
            raise RuntimeError('roof batch observer failed')

    EventQueue.add_on_event_batch_callback(fail_once)
    with pytest.raises(RuntimeError, match='batch observer failed'):
        place_roof(((0, 0), (1, 0)), eave_z=2)
    assert not grid.get_all_tiles()


def test_an_l_footprint_is_one_hip_roof_on_every_cell_from_the_one_roof_path():
    footprint = ((0, 0), (1, 0), (2, 0), (0, 1), (0, 2))
    slabs = roof_slabs(footprint, eave_z=2, material=Material.STONE, form='hip', ridge_axis='x', covering='slate')
    assert {position for position, _, _ in slabs} == {(x, y, 2) for x, y in footprint}
    assert len({surface.roof for _, surface, _ in slabs}) == 1 and {cost for _, _, cost in slabs} == {0}
    placed = place_roof(footprint, eave_z=2, material=Material.STONE, form='hip', ridge_axis='x', covering='slate')
    assert {get_map().get_tile(*cell).surface for cell in placed} == {slabs[0][1]}
