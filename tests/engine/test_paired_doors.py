"""Door91 uses two ordinary leaves and one existing Open/Close operation."""

from uuid import uuid4

import pytest

from dnd.actions import Move
from dnd.actions_functional import execute_use_action, setup_standard_actions
from dnd.content.items.environment_item_builders import build_directional_door, build_directional_wall
from dnd.content.items.paired_doors import place_door91
from dnd.core.base_block import BaseBlock
from dnd.core.creature_types import DamageType
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, SpatialChangeEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorMechanism, ItemIntegrity
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.items.locks import install_lock
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection
from dnd.world_facts import WorldFacts, apply_world_fact


@pytest.fixture
def arena():
    reset_engine_runtime(grid_size=(8, 8))
    game = Game()
    yield game
    game.close()
    reset_engine_runtime()


def actor(game, position):
    result = Entity.create(uuid4(), 'Door operator', config=EntityConfig(position=position))
    setup_standard_actions(result)
    result.compose_entity()
    game.deploy_entity(result, position)
    return result


def operate(operator, leaf, name):
    operator.update_entity_senses()
    result = execute_use_action(operator, leaf.uuid, name)
    assert result is not None
    return result


def fixed_masonry():
    return next(BaseBlock.get(row.object_uuid) for row in get_map().iter_object_placements()
        if BaseBlock.get(row.object_uuid).item_id == 'triskelion.door91.frame')


def changes_since(cursor, leaves):
    identities = {leaf.uuid for leaf in leaves}
    return [event for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, SpatialChangeEvent) and event.phase is EventPhase.COMPLETION
        and event.event_type is EventType.SPATIAL_OBJECT_CHANGED and event.object_uuid in identities]


@pytest.mark.parametrize('direction,second,across', (
    (CardinalDirection.EAST, (3, 4, 0), (1, 0)),
    (CardinalDirection.NORTH, (2, 3, 0), (0, 1)),
    (CardinalDirection.WEST, (3, 2, 0), (-1, 0)),
    (CardinalDirection.SOUTH, (4, 3, 0), (0, -1)),
))
@pytest.mark.parametrize('operating_leaf,from_across', ((0, False), (1, True)))
def test_existing_actions_change_both_native_edges_and_publish_each_leaf(
        arena, direction, second, across, operating_leaf, from_across):
    leaves = place_door91((3, 3, 0), direction)
    frame = fixed_masonry()
    frame_placement = get_map().get_object_placement(frame.uuid)
    anchors = ((3, 3, 0), second)
    destinations = tuple((x + across[0], y + across[1], z) for x, y, z in anchors)
    operator = actor(arena, (destinations if from_across else anchors)[operating_leaf])
    assert tuple(leaf.position for leaf in leaves) == anchors
    assert leaves[0].health is not leaves[1].health
    assert tuple(leaf.get_hp() for leaf in leaves) == (18, 18)
    for leaf, variant in zip(leaves, ('triskelion_91_left', 'triskelion_91_right'), strict=True):
        state = leaf.to_item_presentation_state()
        assert state.door_mechanism is DoorMechanism.SINGLE_HINGED
        assert state.visual_variant_id == variant
        assert state.item_id == 'environment.door.indoor_door_elegant'
    for name, opened in (('Open Door', True), ('Close Door', False)):
        cursor = EventQueue.event_cursor()
        result = operate(operator, leaves[operating_leaf], name)
        assert not result.canceled
        assert tuple(leaf.is_open for leaf in leaves) == (opened, opened)
        assert get_map().get_object_placement(frame.uuid) == frame_placement
        for pier in (frame_placement.positions[0], frame_placement.positions[-1]):
            if pier not in anchors:
                assert not get_map().is_walkable_for(*pier, operator.uuid)
        assert all(get_map().can_transition(start, end) is opened
            for start, end in zip(anchors, destinations, strict=True))
        changes = changes_since(cursor, leaves)
        assert {event.object_uuid for event in changes} == {leaf.uuid for leaf in leaves}
        assert len(changes) == 2
        assert all(event.object_state.is_open is opened for event in changes)
        if opened:
            destination = anchors[operating_leaf] if from_across else destinations[operating_leaf]
            crossing = Move(source_entity_uuid=operator.uuid, end_position=destination,
                path=[operator.position, destination], prefer_safe=False).apply()
            assert crossing is not None and not crossing.canceled
            assert operator.position == destination
    facts = WorldFacts()
    for _, event in EventQueue.iter_events_since(0):
        apply_world_fact(facts, event)
    assert all(facts.objects[leaf.uuid].item.is_open is False for leaf in leaves)


@pytest.mark.parametrize('locked_leaf', (0, 1))
def test_held_leaf_rejects_open_without_changing_either_leaf(arena, locked_leaf):
    leaves = place_door91((3, 3, 0), CardinalDirection.EAST)
    operator = actor(arena, (3, 3, 0))
    install_lock(leaves[locked_leaf])
    cursor = EventQueue.event_cursor()
    result = operate(operator, leaves[0], 'Open Door')
    assert result.canceled
    assert not any(leaf.is_open for leaf in leaves)
    assert changes_since(cursor, leaves) == []
    assert not get_map().can_transition((3, 3, 0), (4, 3, 0))
    assert not get_map().can_transition((3, 4, 0), (4, 4, 0))


@pytest.mark.parametrize('broken_leaf', (0, 1))
@pytest.mark.parametrize('initially_open', (False, True))
def test_remaining_leaf_operates_without_restoring_destroyed_leaf(arena, broken_leaf, initially_open):
    leaves = place_door91((3, 3, 0), CardinalDirection.EAST, is_open=initially_open)
    frame = fixed_masonry()
    fixed = get_map().get_object_placement(frame.uuid)
    broken, survivor = leaves[broken_leaf], leaves[1 - broken_leaf]
    operator = actor(arena, survivor.position)
    assert broken.receive_damage(18, DamageType.BLUDGEONING, operator.uuid) == 18
    assert broken.integrity is ItemIntegrity.DESTROYED and survivor.get_hp() == 18
    remnant = broken.to_item_presentation_state()
    placement = get_map().get_object_placement(broken.uuid)
    names = ('Close Door', 'Open Door') if initially_open else ('Open Door', 'Close Door')
    for name in names:
        cursor = EventQueue.event_cursor()
        result = operate(operator, survivor, name)
        assert not result.canceled
        assert survivor.is_open is (name == 'Open Door')
        assert broken.to_item_presentation_state() == remnant
        assert get_map().get_object_placement(broken.uuid) == placement
        assert [event.object_uuid for event in changes_since(cursor, leaves)] == [survivor.uuid]
        assert get_map().can_transition(broken.position, (broken.position[0] + 1, broken.position[1], 0))
        assert frame.is_active and get_map().get_object_placement(frame.uuid) == fixed
    assert broken.retire()
    assert get_map().get_object_placement(frame.uuid) == fixed


@pytest.mark.parametrize('failure', ('missing_support', 'missing_pier', 'occupied_pier', 'occupied_second_edge', 'second_admission'))
def test_rejected_pair_placement_leaves_no_first_leaf(arena, failure):
    grid = get_map()
    if failure == 'missing_support':
        grid.remove_tile(3, 4, 0)
    elif failure == 'missing_pier':
        grid.remove_tile(3, 2, 0)
    elif failure == 'occupied_pier':
        actor(arena, (3, 5, 0))
    elif failure == 'occupied_second_edge':
        wall = build_directional_wall()
        wall.place_on_grid((3, 4, 0), boundary_direction=CardinalDirection.EAST)
    before = grid.iter_object_placements()
    placed = 0

    def reject(event, _source_uuid):
        nonlocal placed
        if event.event_type is EventType.SPATIAL_OBJECT_REMOVED:
            return event.cancel('Removal forbidden')
        if event.object_boundary_structure is not None:
            placed += 1
        return event.cancel('Second leaf rejected') if failure == 'second_admission' and placed == 2 else event

    handler = EventHandler(name='Reject pair admission', source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_PLACED, event_phase=EventPhase.DECLARATION),
            Trigger(event_type=EventType.SPATIAL_OBJECT_REMOVED, event_phase=EventPhase.DECLARATION)],
        event_processor=reject)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(ValueError):
            place_door91((3, 3, 0), CardinalDirection.EAST)
    finally:
        EventQueue.remove_event_handler(handler)
    assert grid.iter_object_placements() == before


@pytest.mark.parametrize('initially_open', (False, True))
@pytest.mark.parametrize('rejection', ('action_effect', 'second_declaration', 'second_execution'))
def test_action_or_either_boundary_admission_rejects_before_pair_mutation(arena, initially_open, rejection):
    leaves = place_door91((3, 3, 0), CardinalDirection.EAST, is_open=initially_open)
    operator = actor(arena, (3, 3, 0))
    cursor = EventQueue.event_cursor()
    event_type, phase = ((EventType.BASE_ACTION, EventPhase.EFFECT) if rejection == 'action_effect'
        else (EventType.SPATIAL_OBJECT_CHANGED,
            EventPhase.DECLARATION if rejection == 'second_declaration' else EventPhase.EXECUTION))

    def reject(event, _source):
        if event_type is EventType.BASE_ACTION or event.object_uuid == leaves[1].uuid:
            assert tuple(leaf.is_open for leaf in leaves) == (initially_open, initially_open)
            return event.cancel('Door change vetoed')
        return event

    handler = EventHandler(name='Reject before changing doors', source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=event_type, event_phase=phase)], event_processor=reject)
    EventQueue.add_event_handler(handler)
    try:
        result = operate(operator, leaves[0], 'Close Door' if initially_open else 'Open Door')
    finally:
        EventQueue.remove_event_handler(handler)
    assert result.canceled
    assert tuple(leaf.is_open for leaf in leaves) == (initially_open, initially_open)
    assert changes_since(cursor, leaves) == []
    assert all(get_map().can_transition((3, y, 0), (4, y, 0)) is initially_open for y in (3, 4))


@pytest.mark.parametrize('observer_failure', (False, True))
def test_boundary_effect_observers_see_both_committed_leaves_and_cannot_roll_them_back(arena, observer_failure):
    leaves = place_door91((3, 3, 0), CardinalDirection.EAST)
    operator = actor(arena, (3, 3, 0))
    cursor = EventQueue.event_cursor()
    observed = []

    def observe(event, _source):
        observed.append(event.object_uuid)
        assert all(leaf.is_open for leaf in leaves)
        assert all(get_map().can_transition((3, y, 0), (4, y, 0)) for y in (3, 4))
        if observer_failure:
            raise RuntimeError('Observer failed after commit')
        return event.cancel('Too late to veto a committed effect')

    handler = EventHandler(name='Observe committed doors', source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_CHANGED, event_phase=EventPhase.EFFECT)],
        event_processor=observe)
    EventQueue.add_event_handler(handler)
    try:
        if observer_failure:
            with pytest.raises(BaseExceptionGroup, match='Committed door publication failed'):
                operate(operator, leaves[0], 'Open Door')
        else:
            assert not operate(operator, leaves[0], 'Open Door').canceled
    finally:
        EventQueue.remove_event_handler(handler)
    assert set(observed) == {leaf.uuid for leaf in leaves}
    assert all(leaf.is_open for leaf in leaves)
    assert {event.object_uuid for event in changes_since(cursor, leaves)} == {leaf.uuid for leaf in leaves}


def test_single_door_keeps_the_same_boundary_admission_contract(arena):
    door = build_directional_door()
    door.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    operator = actor(arena, (3, 3, 0))

    def reject(event, _source):
        return event.cancel('Single door rejected')

    handler = EventHandler(name='Single door admission', source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_CHANGED, event_phase=EventPhase.DECLARATION)],
        event_processor=reject)
    EventQueue.add_event_handler(handler)
    try:
        assert operate(operator, door, 'Open Door').canceled
        assert not door.is_open and not get_map().can_transition((3, 3, 0), (4, 3, 0))
    finally:
        EventQueue.remove_event_handler(handler)
    assert not operate(operator, door, 'Open Door').canceled
    assert door.is_open and get_map().can_transition((3, 3, 0), (4, 3, 0))
