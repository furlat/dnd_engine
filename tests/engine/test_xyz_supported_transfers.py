"""Supported transfers preserve one landing and never skip an occupied floor."""

import pytest
from uuid import uuid4
from dataclasses import replace

from dnd.actions import Jump, Move, Shove, commit_forced_movement
from dnd.actions_functional import get_available_actions, preview_available_selection, execute_available_action
from dnd.conditions import Stunned
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import (EventPhase, EventQueue, ForcedMovementEvent, EventHandler, EventType,
    Trigger, StepMovementEvent, SpatialChangeEvent, SpatialChangeType, SpatialHandler)
from dnd.core.gridmap import get_map
from dnd.core.elevation import support_distance_feet
from dnd.core.navigation import route, route_cost, route_items
from dnd.core.base_block import LightLevel
from dnd.core.planes import cell_seen, cell_visible
from dnd.entity import Entity
from dnd.blocks.base_item import WorldItem
from dnd.items.environment import DirectionalWall, DirectionalDoor
from dnd.runtime_reset import reset_engine_runtime
from dnd.core.view import NO_CELLS, cells_layer
from dnd.reactions import add_opportunity_attack_handler
from tests.engine.support import force_attack_hit, remove_attack_modifier
from dnd.spells.transmutation import FlyEffect
from dnd.spells.divination import SeeInvisibilityEffect
from dnd.spells.wall_constructions import WallOfForce
from dnd.types.event_facts import LandingKind
from dnd.types.materials import Material
from dnd.types.world import CardinalDirection, MovementMode, OccupancyLayer, WorldEdgeChannel
from dnd.types.world_placement import BoundaryStructure, BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec
from dnd.types.physical_access import PhysicalAccess
from tests.engine.test_combat_actions import strong_entity
from tests.engine.test_remaining_walls import cast
from tests.manual.spell_regression_support import create_spell_regression_actor


@pytest.fixture(autouse=True)
def fresh_world():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


@pytest.mark.parametrize('landing', ['clear', 'occupied', 'missing'])
@pytest.mark.parametrize('dy', [0, 1])
def test_shove_lands_on_first_support_below_or_stays_at_takeoff(landing, dy):
    grid = get_map()
    grid.create_rectangle(0, 0, 2, 1 + dy, z=4)
    if landing != 'missing':
        grid.create_rectangle(2, 2 * dy, 1, 1, z=0)
        grid.create_rectangle(2, 2 * dy, 1, 1, z=2)
    caster = strong_entity('Pusher', (0, 0, 4), 'heroes', setup_actions=False)
    target = strong_entity('Target', (1, dy, 4), 'heroes', setup_actions=False)
    if landing == 'occupied':
        strong_entity('First landing occupant', (2, 2 * dy, 2), 'heroes', setup_actions=False)
    Entity.update_all_entities_senses(max_distance=20)
    expected = (2, 2 * dy, 2) if landing == 'clear' else (1, dy, 4)
    preview = Shove.calculate_final_position(target.position, (1, dy), 20, target.uuid)
    assert preview[0] == expected
    health, cursor = target.get_normal_hp(), EventQueue.event_cursor()
    with fixed_dice_faces(*([2] * 64)):
        result = Shove(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid).apply()
    assert result is not None and not result.canceled
    assert target.position == expected
    assert health - target.get_normal_hp() == (2 if landing == 'clear' else 0)
    assert ('Prone' in target.active_conditions) == (landing == 'clear')
    completed = [event for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, ForcedMovementEvent) and event.phase is EventPhase.COMPLETION]
    if landing == 'clear':
        assert len(completed) == 1
        assert completed[0].drop_feet == 10
        assert completed[0].landing_kind is LandingKind.FALL
        assert completed[0].disclosed_path == ((1, dy, 4), (2, 2 * dy, 2))
    else:
        assert completed == []
    assert all(grid.get_tile(*position) is not None for event in completed for position in event.disclosed_path)


def transfer_scene():
    grid = get_map()
    # Open ground under the flight: a missing cell at Z 0 would be solid ground up to 10 ft.
    grid.create_rectangle(0, 0, 3, 1, z=0)
    grid.create_rectangle(3, 0, 1, 1, z=2)
    actor = strong_entity('Flyer', (0, 0, 0), 'heroes', setup_actions=False)
    flight = FlyEffect(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid, flying_speed=30)
    actor.add_condition(flight)
    assert actor.action_economy.movement_remaining(MovementMode.FLYING) == 30
    return grid, actor, flight.uuid


def test_flight_queries_real_supports_and_commits_one_landing_at_support_distance():
    grid, actor, _ = transfer_scene()
    destination = (3, 0, 2)
    paths = grid.compute_paths(actor.position, max_distance=6, requesting_entity_uuid=actor.uuid,
                              movement_mode=MovementMode.FLYING)
    assert route(paths, destination) == [actor.position, destination]
    assert route_cost(paths, destination) == 15
    before, cursor = actor.action_economy.movement_remaining(MovementMode.FLYING), EventQueue.event_cursor()
    result = Move(source_entity_uuid=actor.uuid, end_position=destination,
                  movement_mode=MovementMode.FLYING).apply()
    assert result is not None and not result.canceled
    assert actor.position == destination
    assert actor.action_economy.movement_remaining(MovementMode.FLYING) == before - 15
    arrivals = [event for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, SpatialChangeEvent) and event.phase is EventPhase.COMPLETION
        and event.change_type is SpatialChangeType.ENTITY_ENTERED and event.entity_uuid == actor.uuid]
    assert [(event.position, event.occupancy_layer) for event in arrivals] == [(destination, OccupancyLayer.GROUND)]


def see_through_barrier(anchor, side, steps, kind=BoundaryStructureKind.FENCE):
    """A body-blocking barrier that sight passes: a railing (one step) or a glass wall (several)."""
    barrier = WorldItem(source_entity_uuid=uuid4(), item_id="test.transfer.see_through", name="Barrier",
        boundary_structure=BoundaryStructure(structure=kind, material=Material.WOOD,
                                             blocked_channels=(WorldEdgeChannel.MOVEMENT,)),
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY, occupies_bands=True,
                                                vertical_extent_steps=steps))
    barrier.place_on_grid(anchor, boundary_direction=side)
    return barrier


@pytest.mark.parametrize('change', ['veto', 'flight_loss', 'landing_occupied', 'landing_removed', 'transparent_barrier'])
def test_flight_revalidates_after_takeoff_and_spends_nothing_on_interruption(change):
    grid, actor, owner = transfer_scene()
    destination, start = (3, 0, 2), actor.position
    takeoffs = []
    def interrupt(event, _source):
        takeoffs.append((event.from_position, event.to_position))
        if change == 'veto':
            return event.cancel('Takeoff veto')
        if change == 'flight_loss':
            actor.remove_condition('Fly')
        elif change == 'landing_occupied':
            strong_entity('Occupant', destination, 'heroes', setup_actions=False)
        elif change == 'landing_removed':
            grid.remove_tile(*destination)
        else:
            grid.create_rectangle(1, 0, 1, 1, z=0)
            # Floor-to-ceiling glass on the take-off edge: 20 ft, above the 16 ft path to the 10-ft balcony.
            see_through_barrier((0, 0, 0), CardinalDirection.EAST, steps=4, kind=BoundaryStructureKind.WALL)
        return event
    handler = EventHandler(name='Change at takeoff', source_entity_uuid=owner,
        trigger_conditions=[Trigger(event_type=EventType.STEP_MOVEMENT, event_phase=EventPhase.EFFECT,
                                    event_source_entity_uuid=actor.uuid)], event_processor=interrupt)
    EventQueue.add_event_handler(handler)
    cursor = EventQueue.event_cursor()
    try:
        result = Move(source_entity_uuid=actor.uuid, end_position=destination,
                      movement_mode=MovementMode.FLYING).apply()
    finally:
        EventQueue.remove_event_handler(handler)
    assert result is not None
    assert takeoffs == [(start, destination)]
    assert actor.position == start
    assert actor.action_economy.movement_remaining() == 30
    assert not any(isinstance(event, SpatialChangeEvent)
                   and event.change_type is SpatialChangeType.ENTITY_ENTERED
                   and event.phase is EventPhase.COMPLETION and event.entity_uuid == actor.uuid
                   for _, event in EventQueue.iter_events_since(cursor))


@pytest.mark.parametrize('barrier,allowed', [('empty', True), ('glass', False), ('closed_door', False), ('open_door', True)])
def test_support_transfer_uses_body_channel_on_existing_owner_bands(barrier, allowed):
    grid, actor, _ = transfer_scene()
    # Floor-to-ceiling (20 ft) on the take-off edge: above the 16 ft path to the 10-ft balcony, so a body cannot go
    # over it (a lower see-through barrier is flown over).
    if barrier == 'glass':
        see_through_barrier((0, 0, 0), CardinalDirection.EAST, steps=4, kind=BoundaryStructureKind.WALL)
    elif barrier != 'empty':
        provider = DirectionalDoor(source_entity_uuid=uuid4(), item_id='test.transfer.door',
                                   is_open=barrier == 'open_door', vertical_extent_steps=4)
        provider.place_on_grid((0, 0, 0), boundary_direction=CardinalDirection.EAST)
    assert bool(grid.transfer_clear(actor.position, [(3, 0, 2)], actor.uuid)[0]) is allowed
    paths = grid.compute_paths(actor.position, max_distance=6, requesting_entity_uuid=actor.uuid,
                              movement_mode=MovementMode.FLYING)
    assert (route_cost(paths, (3, 0, 2)) is not None) is allowed
    if barrier in ('closed_door', 'open_door'):
        provider.close() if allowed else provider.open()
        changed = grid.compute_paths(actor.position, max_distance=6, requesting_entity_uuid=actor.uuid,
                                     movement_mode=MovementMode.FLYING)
        assert (route_cost(changed, (3, 0, 2)) is not None) is not allowed


def test_vertical_transfer_cannot_pass_through_its_landing_slab():
    grid, actor, _ = transfer_scene()
    grid.create_rectangle(0, 0, 1, 1, z=2)
    assert not grid.transfer_clear(actor.position, [(0, 0, 2)], actor.uuid)[0]


def test_flight_reuses_visibility_even_when_ordinary_body_corridor_rejects_a_low_slab():
    grid, actor, _ = transfer_scene()
    destination = (3, 0, 2)
    grid.create_rectangle(1, 0, 1, 1, z=1)
    actor.register_action(Move(source_entity_uuid=actor.uuid, template=True, movement_mode=MovementMode.FLYING))
    Entity.update_all_entities_senses(max_distance=20)
    assert cell_visible(actor.senses.cells, destination)
    # One transfer check (M2): what flight admits, a jump or a throw admits.
    assert grid.transfer_clear(actor.position, [destination], actor.uuid)[0]
    row = flight_choices(actor)
    selected = next(target for target in row.valid_targets if target.position == destination)
    assert preview_available_selection(actor, row, (selected,)).can_confirm
    result = execute_available_action(actor, row, selected)
    assert not result.canceled and actor.position == destination
    assert actor.action_economy.movement_spent() == 15


@pytest.mark.parametrize('sees_wall', [False, True])
def test_force_wall_blocks_flight_without_disclosing_an_unseen_barrier(sees_wall):
    grid = get_map()
    grid.create_rectangle(-4, -4, 9, 9, z=0)
    caster = create_spell_regression_actor('Caster', (-3, -3, 0), 'heroes', spell_slots={5: 1})
    actor = strong_entity('Flyer', (0, -2, 0), 'heroes', setup_actions=False)
    actor.add_condition(FlyEffect(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid, flying_speed=30))
    if sees_wall:
        actor.add_condition(SeeInvisibilityEffect(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid))
    actor.register_action(Move(source_entity_uuid=actor.uuid, template=True, movement_mode=MovementMode.FLYING))
    cast(WallOfForce, caster, start=(-2, 0, 0), end=(2, 0, 0))
    Entity.update_all_entities_senses(max_distance=20)
    destination = (0, 2, 0)
    assert cell_visible(actor.senses.cells, destination)
    assert not grid.transfer_clear(actor.position, [destination], actor.uuid)[0]
    assert (destination in {target.position for target in flight_choices(actor).valid_targets}) is not sees_wall
    result = Move(source_entity_uuid=actor.uuid, end_position=destination, movement_mode=MovementMode.FLYING).apply()
    assert result.canceled and actor.position == (0, -2, 0)
    wall, = grid.get_spatial_conditions()
    assert wall.deactivate()
    Entity.update_all_entities_senses(max_distance=20)
    # A landing that failed this turn (the unseen wall: a bump) is not offered again this turn (R8, M3) ...
    assert (destination in {target.position for target in flight_choices(actor).valid_targets}) is sees_wall
    # ... and returns when the next turn starts (Encounter._refresh_turn_start_senses).
    actor.senses.collision_blocked = {}
    row = flight_choices(actor)
    target = next(target for target in row.valid_targets if target.position == destination)
    result = execute_available_action(actor, row, target)
    assert not result.canceled and actor.position == destination


# Admitted exactly when the 6 ft line reaches the landing (M2): from 6 ft at x 0 to 26 ft at x 6 it passes the 10-ft
# floor at x 1.2 and the 20-ft floor at x 4.2, so only those holes let it through.
@pytest.mark.parametrize('middle_holes,upper_holes,clear', [({1}, {5}, False), ({2, 3}, {5}, False), ({1}, {4}, True)])
def test_transfer_must_clear_the_intermediate_slabs_on_its_projected_corridor(middle_holes, upper_holes, clear):
    grid = get_map()
    grid.create_rectangle(0, 0, 7, 1, z=0)  # ground along the row: a missing ground cell is solid (R2)
    for z, holes in ((2, middle_holes), (4, upper_holes)):
        for x in range(7):
            if x not in holes:
                grid.create_rectangle(x, 0, 1, 1, z=z)
    actor = strong_entity('Traveler', (0, 0, 0), 'heroes', setup_actions=False)
    assert bool(grid.transfer_clear(actor.position, [(6, 0, 4)], actor.uuid)[0]) is clear
    assert grid.raycast_clear(actor.position, (6, 0, 4)) is clear


def test_landing_consequence_and_later_flight_loss_do_not_rewind_the_transfer():
    grid, actor, owner = transfer_scene()
    landings = []
    def landing(event, _source):
        landings.append(actor.position)
        actor.add_condition(Stunned(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid))
        return event
    handler = SpatialHandler(name='Landing consequence', source_entity_uuid=owner,
        positions={(3, 0, 2)}, event_processor=landing)
    EventQueue.add_spatial_handler(handler)
    try:
        result = Move(source_entity_uuid=actor.uuid, end_position=(3, 0, 2), movement_mode=MovementMode.FLYING).apply()
    finally:
        EventQueue.remove_spatial_handler(handler.uuid)
    assert result is not None and actor.position == (3, 0, 2)
    assert landings == [(3, 0, 2)]
    assert 'Stunned' in actor.active_conditions
    actor.remove_condition('Fly')
    assert actor.position == (3, 0, 2)
    assert actor.action_economy.movement_spent() == 15


@pytest.mark.parametrize('distance,expected', [(15, (3, 0, 2)), (5, (0, 0, 0))])
def test_forced_finite_transfer_never_commits_air_or_an_intermediate_position(distance, expected):
    grid, actor, _ = transfer_scene()
    event = ForcedMovementEvent(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid,
        start_position=actor.position, end_position=(3, 0, 2), direction=(1, 0),
        intended_distance=15, actual_distance=distance, landing_kind=LandingKind.CONTROLLED,
        phase=EventPhase.EFFECT)
    cursor = EventQueue.event_cursor()
    result = commit_forced_movement(actor, event, parent_event=event)
    assert actor.position == expected
    assert result.canceled is (distance < 15)
    arrivals = [event for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, SpatialChangeEvent) and event.phase is EventPhase.COMPLETION
        and event.change_type is SpatialChangeType.ENTITY_ENTERED and event.entity_uuid == actor.uuid]
    assert all(event.occupancy_layer is OccupancyLayer.GROUND for event in arrivals)
    assert [event.position for event in arrivals] == ([expected] if distance == 15 else [])


# A 15-ft ledge 5 ft away is not jumped onto: the line from 6 ft meets its underside, so its top is not seen (M2).
@pytest.mark.parametrize('height,allowed', [(2, True), (3, False), (4, False)])
def test_jump_command_checks_vertical_allowance_and_pays_one_supported_transfer(height, allowed):
    grid = get_map()
    grid.create_rectangle(0, 0, 1, 1, z=0)
    grid.create_rectangle(1, 0, 1, 1, z=height)
    actor = strong_entity('Jumper', (0, 0, 0), 'heroes', strength=10, setup_actions=False)
    target = (1, 0, height)
    Entity.update_all_entities_senses()
    cursor = EventQueue.event_cursor()
    result = Jump(source_entity_uuid=actor.uuid, end_position=target).apply()
    assert result is not None and result.canceled is not allowed
    assert actor.position == (target if allowed else (0, 0, 0))
    assert actor.action_economy.movement_spent() == (height * 5 if allowed else 0)
    assert actor.action_economy.bonus_actions.normalized_score == (0 if allowed else 1)
    steps = [event for _, event in EventQueue.iter_events_since(cursor)
             if isinstance(event, StepMovementEvent) and event.phase is EventPhase.COMPLETION and event.committed]
    assert [(step.from_position, step.to_position) for step in steps] == ([((0, 0, 0), target)] if allowed else [])


def test_jump_takeoff_interruption_keeps_origin_and_paid_bonus_but_no_movement():
    grid = get_map()
    grid.create_rectangle(0, 0, 1, 1, z=0)
    grid.create_rectangle(1, 0, 1, 1, z=2)
    actor = strong_entity('Jumper', (0, 0, 0), 'heroes', strength=10, setup_actions=False)
    Entity.update_all_entities_senses()
    takeoffs = []
    def interrupt(event, _source):
        takeoffs.append((event.from_position, event.to_position))
        return event.cancel('Stop at takeoff')
    handler = EventHandler(name='Interrupt jump', source_entity_uuid=actor.uuid,
        trigger_conditions=[Trigger(event_type=EventType.STEP_MOVEMENT, event_phase=EventPhase.EFFECT,
                                    event_source_entity_uuid=actor.uuid)], event_processor=interrupt)
    EventQueue.add_event_handler(handler)
    try:
        result = Jump(source_entity_uuid=actor.uuid, end_position=(1, 0, 2)).apply()
    finally:
        EventQueue.remove_event_handler(handler)
    assert result is not None and result.canceled
    assert takeoffs == [((0, 0, 0), (1, 0, 2))]
    assert actor.position == (0, 0, 0)
    assert actor.action_economy.bonus_actions.normalized_score == 0
    assert actor.action_economy.movement_spent() == 0


# C3: a creature on a 5 ft slab directly above is in reach (the 6 ft line from below clears the 5 ft slab).
@pytest.mark.parametrize('target,allowed', [((1, 0, 1), True), ((0, 0, 1), True)])
def test_weapon_reach_across_open_edge_and_up_onto_a_low_slab(target, allowed):
    grid = get_map()
    grid.create_rectangle(0, 0, 1, 1, z=0)
    grid.create_rectangle(target[0], target[1], 1, 1, z=target[2])
    actor = strong_entity('Watcher', (0, 0, 0), 'heroes', setup_actions=False)
    other = strong_entity('Target', target, 'monsters', setup_actions=False)
    Entity.update_all_entities_senses()
    assert grid.can_reach_between(actor.position, other.position, PhysicalAccess.WEAPON, actor.uuid) is allowed
    assert (target in actor.senses.get_threathened_positions()) is allowed


def test_flight_takeoff_executes_real_opportunity_attack_before_supported_commit():
    grid, actor, _ = transfer_scene()
    grid.create_rectangle(0, 1, 1, 1, z=0)
    watcher = strong_entity('Watcher', (0, 1, 0), 'monsters', setup_actions=False)
    add_opportunity_attack_handler(watcher)
    Entity.update_all_entities_senses(max_distance=20)
    health, cursor = actor.get_hp(), EventQueue.event_cursor()
    hit = force_attack_hit(watcher)
    try:
        with fixed_dice_faces(*([10, 4] * 64)):
            result = Move(source_entity_uuid=actor.uuid, end_position=(3, 0, 2), movement_mode=MovementMode.FLYING).apply()
    finally:
        remove_attack_modifier(watcher, hit)
    assert result is not None and actor.position == (3, 0, 2)
    assert actor.get_hp() < health
    assert watcher.action_economy.reactions.normalized_score == 0
    events = list(EventQueue.iter_events_since(cursor))
    attacks = [(index, event) for index, event in events if event.event_type is EventType.ATTACK
               and event.phase is EventPhase.COMPLETION and event.name == 'Opportunity Attack']
    arrivals = [(index, event) for index, event in events if isinstance(event, SpatialChangeEvent)
                and event.phase is EventPhase.COMPLETION and event.change_type is SpatialChangeType.ENTITY_ENTERED
                and event.entity_uuid == actor.uuid]
    assert len(attacks) == len(arrivals) == 1
    assert attacks[0][0] < arrivals[0][0]


@pytest.mark.parametrize('landing', ['clear', 'occupied', 'missing', 'deeper'])
def test_walking_never_steps_off_a_ledge(landing):
    """No walking off ledges (R9): whatever lies below, a walk neither routes nor steps down a ledge."""
    grid = get_map()
    start, first, deeper = (0, 0, 4), (1, 0, 2), (1, 0, 0)
    grid.create_rectangle(0, 0, 1, 1, z=4)
    if landing != 'missing':
        grid.create_rectangle(1, 0, 1, 1, z=2)
        grid.create_rectangle(1, 0, 1, 1, z=0)
    actor = strong_entity('Dropper', start, 'heroes', setup_actions=False)
    if landing == 'occupied':
        strong_entity('First landing occupant', first, 'heroes', setup_actions=False)
    target = deeper if landing == 'deeper' else first
    routes = grid.compute_paths(start, max_distance=6, requesting_entity_uuid=actor.uuid)
    assert route_cost(routes, target) is None
    before, cursor = actor.get_hp(), EventQueue.event_cursor()
    action = Move(source_entity_uuid=actor.uuid, end_position=target,
                  path=[start, target] if landing != 'missing' else None)
    with fixed_dice_faces(*([2] * 64)):
        action.apply()
    assert actor.position == start and actor.get_hp() == before
    assert actor.action_economy.movement_spent() == 0 and 'Prone' not in actor.active_conditions
    arrivals = [event for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, SpatialChangeEvent) and event.phase is EventPhase.COMPLETION
        and event.change_type is SpatialChangeType.ENTITY_ENTERED and event.entity_uuid == actor.uuid]
    assert not arrivals


def test_flight_choices_and_preview_charge_the_full_supported_hop():
    grid, actor, _ = transfer_scene()
    actor.register_action(Move(source_entity_uuid=actor.uuid, template=True, movement_mode=MovementMode.FLYING))
    row = next(row for row in get_available_actions(actor).position_actions
        if row.behavior_id == 'action.move' and any(f.value=='flying' for f in row.variant_facets))
    target = next(target for target in row.valid_targets if target.position == (3,0,2))
    assert target.path_cost == 15
    preview = preview_available_selection(actor, row, (target,))
    assert preview.selected_route.cost_feet == 15
    before = actor.action_economy.movement_remaining(MovementMode.FLYING)
    result = execute_available_action(actor,row,target)
    assert not result.canceled and actor.position == (3,0,2)
    assert before - actor.action_economy.movement_remaining(MovementMode.FLYING) == 15


def flight_choices(actor):
    return next(row for row in get_available_actions(actor).position_actions
        if row.behavior_id == 'action.move' and any(f.value == 'flying' for f in row.variant_facets))


def test_flight_does_not_search_a_detour_around_a_visible_body_barrier():
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 3, z=0)
    actor = strong_entity('Flyer', (0, 1, 0), 'heroes', setup_actions=False)
    actor.add_condition(FlyEffect(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid, flying_speed=30))
    actor.register_action(Move(source_entity_uuid=actor.uuid, template=True, movement_mode=MovementMode.FLYING))
    glass = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.flight.glass',
        blocked_channels=(WorldEdgeChannel.MOVEMENT,))
    glass.place_on_grid((1, 1, 0), boundary_direction=CardinalDirection.EAST)
    Entity.update_all_entities_senses(max_distance=20)
    destination = (3, 1, 0)
    assert cell_visible(actor.senses.cells, destination)
    detour = [actor.position, (0, 2, 0), (3, 2, 0), destination]
    assert sum(support_distance_feet(a, b) for a, b in zip(detour, detour[1:])) <= 30
    assert all(grid.transfer_clear(a, [b], actor.uuid)[0] for a, b in zip(detour, detour[1:]))
    assert destination not in {target.position for target in flight_choices(actor).valid_targets}
    paths = grid.compute_paths(actor.position, max_distance=6, requesting_entity_uuid=actor.uuid,
                              movement_mode=MovementMode.FLYING)
    assert route(paths, destination) is None
    assert all(path == [actor.position] if point == actor.position else path == [actor.position, point]
               for point, path in route_items(paths))
    assert Move.path_error(detour, destination, actor.uuid, MovementMode.FLYING) == 'Flight requires one direct landing'
    grid.remove_object(glass.uuid)
    Entity.update_all_entities_senses(max_distance=20)
    target = next(target for target in flight_choices(actor).valid_targets if target.position == destination)
    assert target.path_cost == 15


def test_flight_choices_offer_known_landings_in_range_and_never_unseen_ones():
    """M3: knowledge picks landings (visible, or seen before), the objective line admits them. Real light, dark map:
    a lamp shows `near` and the occupied cell; a second lamp shows `remembered`, then goes out."""
    grid = get_map()
    grid.create_rectangle(0, 0, 10, 5, z=0)
    for position in grid.get_all_tiles():
        grid.set_tile_base_light(position, LightLevel.DARKNESS)
    grid.set_tile_base_light((0, 1, 0), LightLevel.BRIGHT_LIGHT)  # the flyer stands in light
    actor = strong_entity('Flyer', (0, 1, 0), 'heroes', setup_actions=False)
    actor.add_condition(FlyEffect(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid, flying_speed=30))
    actor.register_action(Move(source_entity_uuid=actor.uuid, template=True, movement_mode=MovementMode.FLYING))
    near, remembered, unknown, far, occupied = (3, 1, 0), (5, 1, 0), (4, 3, 0), (7, 1, 0), (3, 2, 0)
    strong_entity('Occupant', occupied, 'heroes', setup_actions=False)
    grid.add_light_source(near, bright_radius_feet=5, dim_radius_feet=0)
    lamp = grid.add_light_source((6, 1, 0), bright_radius_feet=5, dim_radius_feet=0)
    Entity.update_all_entities_senses(max_distance=20)
    assert cell_visible(actor.senses.cells, remembered) and cell_visible(actor.senses.cells, far)
    grid.remove_light_source(lamp)
    Entity.update_all_entities_senses(max_distance=20)
    assert not cell_visible(actor.senses.cells, remembered) and not cell_visible(actor.senses.cells, unknown)
    row = flight_choices(actor)
    offered = {target.position for target in row.valid_targets}
    assert {near, remembered} <= offered and not offered & {unknown, far, occupied}
    assert all(cell_visible(actor.senses.cells, position) or cell_seen(actor.senses.seen, position) for position in offered)
    assert Move.path_error([actor.position, unknown], unknown, actor.uuid, MovementMode.FLYING) == 'Flight landing is not known'
    selected = next(target for target in row.valid_targets if target.position == remembered)
    assert selected.path_cost == support_distance_feet(actor.position, remembered) == 25
    result = execute_available_action(actor, row, selected)
    assert not result.canceled and actor.position == remembered
    assert actor.action_economy.movement_remaining(MovementMode.FLYING) == 5


def test_jump_listing_and_execution_recheck_transparent_body_barrier_changes():
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 3, z=0)
    actor = strong_entity('Jumper', (0, 1, 0), 'heroes', setup_actions=False)
    actor.register_action(Jump(source_entity_uuid=actor.uuid, template=True))
    Entity.update_all_entities_senses(max_distance=20)

    def offered():
        return next(row for row in get_available_actions(actor).position_actions
                    if row.behavior_id == 'action.jump')

    clear = offered()
    destinations = {(2, 1, 0), (3, 1, 0)}
    assert destinations <= {target.position for target in clear.valid_targets}
    selected = next(target for target in clear.valid_targets if target.position == (3, 1, 0))
    glass = DirectionalWall(source_entity_uuid=uuid4(), item_id='test.jump.glass',
        blocked_channels=(WorldEdgeChannel.MOVEMENT,))
    glass.place_on_grid((1, 1, 0), boundary_direction=CardinalDirection.EAST)
    Entity.update_all_entities_senses(max_distance=20)
    assert all(cell_visible(actor.senses.cells, position) for position in destinations)
    assert not preview_available_selection(actor, clear, (selected,)).can_confirm
    assert destinations.isdisjoint(target.position for target in offered().valid_targets)
    assert (0, 2, 0) in {target.position for target in offered().valid_targets}
    result = Jump(source_entity_uuid=actor.uuid, end_position=selected.position).apply()
    assert result.canceled and actor.position == (0, 1, 0)
    assert actor.action_economy.movement_spent() == 0
    assert actor.action_economy.bonus_actions.normalized_score == 1
    grid.remove_object(glass.uuid)
    Entity.update_all_entities_senses(max_distance=20)
    assert destinations <= {target.position for target in offered().valid_targets}


def test_a_failed_jump_landing_is_remembered_and_leaves_jump_choices_this_turn():
    """R8 for Jump: a landing believed clear that the objective check refuses cancels at take-off, bumps, and is
    not offered again this turn. The jumper cannot see the Wall of Force between it and the landing."""
    grid = get_map()
    grid.create_rectangle(-4, -4, 9, 9, z=0)
    caster = create_spell_regression_actor('Caster', (-3, -3, 0), 'heroes', spell_slots={5: 1})
    actor = strong_entity('Jumper', (0, -1, 0), 'heroes', setup_actions=False)
    actor.register_action(Jump(source_entity_uuid=actor.uuid, template=True))
    cast(WallOfForce, caster, start=(-2, 0, 0), end=(2, 0, 0))
    Entity.update_all_entities_senses(max_distance=20)
    landing = (0, 1, 0)
    row = next(row for row in get_available_actions(actor).position_actions if row.behavior_id == 'action.jump')
    assert landing in {target.position for target in row.valid_targets}
    cursor = EventQueue.event_cursor()
    result = Jump(source_entity_uuid=actor.uuid, end_position=landing).apply()
    assert result is not None and actor.position == (0, -1, 0) and actor.action_economy.movement_spent() == 0
    bumps = [event for _, event in EventQueue.iter_events_since(cursor)
             if isinstance(event, SpatialChangeEvent) and event.change_type is SpatialChangeType.MOVEMENT_COLLISION
             and event.phase is EventPhase.COMPLETION]
    assert [event.position for event in bumps] == [landing]
    row = next(row for row in get_available_actions(actor).position_actions if row.behavior_id == 'action.jump')
    assert landing not in {target.position for target in row.valid_targets}
