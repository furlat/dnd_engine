"""Batch acceptance for the finite opening, water and architecture push."""

from uuid import uuid4

import pytest

from dnd.actions import TraverseConnector
from dnd.actions_functional import execute_use_action
from dnd.blocks.base_item import WorldItem
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.cabinet_builders import place_wardrobe_passage
from dnd.content.items.damaged_openings import place_door95
from dnd.content.items.mounted_props import place_wall_pump
from dnd.content.items.static_architecture import place_river_arch, place_timber_stairs, place_waterfall_ribbon
from dnd.content.items.window_builders import place_window, place_window_shards
from dnd.content.triskelion_terrain import dry_trench, platform_deck, river_surface
from dnd.core.creature_types import Size
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, TraversalConnectorChangeEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.traversal_connectors import TraversalConnector
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection, MovementMode, WorldEdgeChannel
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec
from tests.engine.test_static_architecture import arena, walker
from tests.engine.test_windows import passage

__all__ = ['arena']


def test_new_openings_keep_real_retained_pieces_and_size_gates(arena):
    grid = get_map()
    user = walker(arena, (2, 2))
    user.size = Size.SMALL
    hinged = place_window('environment.window.triskelion_98', (3, 2), CardinalDirection.EAST)
    user.move((3, 2))
    user.update_entity_senses()
    assert not passage(user)
    result = execute_use_action(user, hinged.insert.uuid, 'Open Door')
    assert result is not None and not result.canceled
    assert grid.can_optical_transition((3, 2), (4, 2))
    assert grid.can_propagate_transition((3, 2), (4, 2))
    assert passage(user)
    result = execute_use_action(user, hinged.insert.uuid, 'Close Door')
    assert result is not None and not result.canceled and not passage(user)
    hinged.wall.retire()
    for number in (101, 103):
        assembly = place_window(f'environment.window.triskelion_{number}', (3, 2), CardinalDirection.EAST)
        shards = place_window_shards(assembly)
        assert len(shards.affected_positions) == (6 if number == 101 else 1)
        assert not passage(user)
        assert grid.can_reach_between((3, 2), (4, 2), PhysicalAccess.HAND, user.uuid)
        assert grid.can_optical_transition((3, 2), (4, 2))
        assembly.insert.destroy()
        assert assembly.wall.is_active and passage(user)
        assembly.wall.retire()
        assert shards.applied
        shards.deactivate()
    door = place_door95((3, 2), CardinalDirection.EAST)
    assert not passage(user)
    user.size = Size.TINY
    assert passage(user)
    assert grid.can_reach_between((3, 2), (4, 2), PhysicalAccess.HAND, user.uuid)
    door.open()
    user.size = Size.MEDIUM
    assert grid.can_transition((3, 2), (4, 2), user.uuid)


def test_wardrobe_front_and_back_are_independent_real_obstructions(arena):
    grid = get_map()
    assembly = place_wardrobe_passage((4, 4))
    user = walker(arena, (4, 3))
    user.size = Size.SMALL
    user.update_entity_senses()
    assert not grid.can_transition((4, 3), (4, 4), user.uuid)
    result = execute_use_action(user, assembly.body.uuid, 'Open Chest')
    assert result is not None and not result.canceled
    assert not grid.can_transition((4, 3), (4, 4), user.uuid)
    assembly.back.open()
    assert grid.can_transition((4, 3), (4, 4), user.uuid)
    user.move((4, 4))
    assert passage(user)
    result = execute_use_action(user, assembly.body.uuid, 'Close Chest')
    assert result is None or result.canceled
    assert assembly.body.is_open and assembly.back.is_open
    user.move((4, 3))
    result = execute_use_action(user, assembly.body.uuid, 'Close Chest')
    assert result is not None and not result.canceled
    assert not assembly.body.is_open and assembly.back.is_open
    assert not grid.can_transition((4, 3), (4, 4), user.uuid)
    execute_use_action(user, assembly.body.uuid, 'Open Chest')
    user.move((4, 4))
    user.size = Size.LARGE
    assert not passage(user)
    user.size = Size.SMALL
    route, = passage(user)
    result = route.apply()
    assert result is not None and not result.canceled and user.position == (4, 5)
    assembly.body.destroy()
    assert not assembly.back.is_active
    assert grid.can_transition((4, 4), (4, 5), user.uuid)


def test_flight_uses_two_real_landings_and_retires_its_connectors(arena):
    grid = get_map()
    with pytest.raises(ValueError, match='H2'):
        place_timber_stairs((4, 3), authored_id='connector.test.flight')
    assert not grid.get_all_connectors() and not grid.get_objects_at((4, 3))
    for x in (4, 5):
        grid.set_tile(x, 2, height=2)
    # Refusing the second lane must not publish/place the first lane or body.
    def reject_second_lane(event, _source):
        return (event.cancel('Second lane refused')
            if isinstance(event, TraversalConnectorChangeEvent) and event.authored_id.endswith('.lane1') else event)
    veto = EventHandler(source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.TRAVERSAL_CONNECTOR_CHANGED,
            event_phase=EventPhase.DECLARATION)], event_processor=reject_second_lane)
    EventQueue.add_event_handler(veto)
    try:
        with pytest.raises(ValueError, match='registration was refused'):
            place_timber_stairs((4, 3), authored_id='connector.test.refused')
    finally:
        veto.remove()
    assert not grid.get_all_connectors() and not grid.get_objects_at((4, 3))
    body = place_timber_stairs((4, 3), authored_id='connector.test.flight')
    assert len(grid.get_all_connectors()) == 2
    for connector in grid.get_all_connectors():
        assert TraversalConnector.model_validate_json(connector.model_dump_json()) == connector
    user = walker(arena, (4, 6))
    assert not grid.can_transition((4, 6), (4, 5), user.uuid)
    before = user.action_economy.movement_remaining()
    route, = TraverseConnector(source_entity_uuid=user.uuid, template=True).discovery_forms(user.action_scan(subjective=True))
    result = route.apply()
    assert result.phase is EventPhase.COMPLETION and user.position == (4, 2)
    assert user.action_economy.movement_remaining() == before - 25
    assert body.retire() and not grid.get_all_connectors()


def test_water_trench_deck_and_backdrop_keep_distinct_physics(arena):
    grid = get_map()
    for cell in ((3, 3), (3, 4)):
        river_surface(cell)
        assert grid.get_tile(*cell).get_movement_cost(MovementMode.WALKING) == 0
        assert grid.get_tile(*cell).get_movement_cost(MovementMode.SWIMMING) > 0
    arch = place_river_arch((3, 3))
    assert grid.can_optical_transition((2, 3), (3, 3))
    user = walker(arena, (2, 2))
    assert not grid.can_transition((2, 2), (3, 2), user.uuid)
    assert arch.visual_item_name == 'triskelion.river110.arch'
    cells = dry_trench((6, 1))
    assert len(cells) == 8 and all(grid.get_tile(*p).height == -2 for p in cells)
    deck = platform_deck((6, 5))
    assert len(deck) == 16 and all(grid.get_tile(*p).height == 2 for p in deck)
    assert grid.raycast_clear((6, 5), (9, 8), WorldEdgeChannel.OPTICAL)
    grid.set_tile(2, 7, height=-3)
    ribbon = place_waterfall_ribbon((2, 7))
    placement = grid.get_object_placement(ribbon.uuid)
    assert (placement.base_height_steps, placement.top_height_steps) == (-3, 0)
    assert not ribbon.blocks_walking() and not ribbon.blocks_optics_at_center()
    assert grid.get_tile(2, 7).height == -3
    wall = build_authored_item('environment.wall.fantasy_f8', uuid4())
    wall.place_on_grid((1, 5), boundary_direction=CardinalDirection.EAST)
    pump = place_wall_pump(wall.uuid)
    assert pump.supported_by_uuid == wall.uuid and pump.visual_variant_id == 'dripping'
    assert grid.get_object_placement(pump.uuid).orientation is CardinalDirection.SOUTH


def test_remaining_spatial_proofs_record_actual_limits(arena):
    grid = get_map()
    # A physical two-cell rigid leaf cannot own two edges with current boundary data.
    with pytest.raises(ValueError, match='boundary placement has one owner Tile'):
        WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY, occupies_bands=True,
            vertical_extent_steps=2, footprint_offsets=((0, 0), (0, 1)))
    # The source skylight carriers cannot be substituted by upper nonblocking art:
    # ordinary solid center supports still obstruct H2 sight through their XY.
    for x in (5, 6, 7):
        grid.set_tile(x, 4, height=2)
    carrier = WorldItem(item_id='test.skylight.carrier', source_entity_uuid=uuid4(), name='Carrier proof', is_pickable=False,
        blocks_movement=True, blocks_optics_field=True, blocks_propagation_field=True,
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=True, vertical_extent_steps=2))
    carrier.place_on_grid((6, 4), base_height_steps=0)
    assert not grid.raycast_clear((5, 4), (7, 4), WorldEdgeChannel.OPTICAL)
    # Negative placement works, but floor support is not a contact occluder.
    # A real board-owned cover/access transition is still required for cache175.
    chest = build_authored_item('environment.chest.fantasy_a1', uuid4())
    chest.place_on_grid((2, 6), base_height_steps=-1)
    user = walker(arena, (2, 5))
    assert grid.manual_object_contact(user.uuid, chest.uuid) is not None
