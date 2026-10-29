"""Selected mounts retain a real wall, receiving floor and exact display stock."""

from uuid import uuid4

import pytest

from dnd.actions_functional import execute_available_action, execute_use_action, get_available_actions, setup_standard_actions
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_directional_door, build_directional_wall
from dnd.content.items.mounted_props import place_empty_cresset, place_mounted_item, place_wall_rack
from dnd.content.items.world_prop_builders import build_display_prop
from dnd.core.creature_types import DamageType
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, Trigger
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import WorldPlacementKind


@pytest.fixture
def arena():
    reset_engine_runtime(grid_size=(8, 8))
    game = Game()
    yield game
    game.close()
    reset_engine_runtime()


def wall(direction=CardinalDirection.EAST, *, base=0):
    result = build_directional_wall()
    result.place_on_grid((3, 3, 0), boundary_direction=direction, base_height_steps=base)
    return result


@pytest.mark.parametrize('direction,floor,rack_rotation', (
    (CardinalDirection.EAST, (4, 3, 0), CardinalDirection.NORTH),
    (CardinalDirection.NORTH, (3, 4, 0), CardinalDirection.WEST),
    (CardinalDirection.WEST, (2, 3, 0), CardinalDirection.SOUTH),
    (CardinalDirection.SOUTH, (3, 2, 0), CardinalDirection.EAST),
))
@pytest.mark.parametrize('kind', ('rack', 'cresset'))
def test_mount_keeps_exact_wall_and_real_adjacent_floor(arena, direction, floor, rack_rotation, kind):
    receiver = wall(direction)
    item = place_wall_rack(receiver.uuid) if kind == 'rack' else place_empty_cresset(receiver.uuid)
    placement = get_map().get_object_placement(item.uuid)
    assert placement is not None and placement.kind is WorldPlacementKind.CENTER
    assert placement.position == floor and len(placement.covered_supports) == 1
    assert placement.tile_uuid == get_map().get_tile(*floor).uuid
    assert placement.orientation is (rack_rotation if kind == 'rack' else direction)
    assert item.to_item_presentation_state().supported_by_uuid == receiver.uuid
    assert not placement.occupies_bands and not item.blocks_walking()
    item.receive_damage(100, DamageType.BLUDGEONING, uuid4())
    assert item.integrity is ItemIntegrity.DESTROYED and receiver.integrity is ItemIntegrity.INTACT
    assert get_map().get_object_placement(item.uuid).position == floor


def test_mounted_rack_uses_real_loot_and_preserves_depletion(arena):
    receiver = wall()
    rack = place_wall_rack(receiver.uuid, look='swords', capacity=2)
    stock = tuple(build_authored_item('weapon.longsword', rack.uuid) for _ in range(2))
    assert all(rack.chest_inventory.add_item(item) for item in stock)
    operator = Entity.create(uuid4(), 'Rack user', config=EntityConfig(position=(4, 3, 0)))
    setup_standard_actions(operator)
    operator.compose_entity()
    arena.deploy_entity(operator, operator.position)
    assert rack.to_item_presentation_state().visual_variant_id == 'swords_full'
    operator.update_entity_senses()
    take = next(row for row in get_available_actions(operator).all_actions
        if row.template_name.split('__')[0] == 'Loot Longsword')
    result = execute_available_action(operator, take, take.valid_targets[0])
    assert result is not None and not result.canceled
    assert rack.to_item_presentation_state().visual_variant_id == 'swords_partly_empty'
    result = execute_use_action(operator, rack.uuid, 'Loot All')
    assert result is not None and not result.canceled
    assert rack.to_item_presentation_state().visual_variant_id == 'swords_empty'
    assert {item.uuid for item in stock} <= set(operator.inventory.items)
    assert not rack.chest_inventory.items


@pytest.mark.parametrize('destroy_wall', (False, True))
def test_destroyed_mount_spills_exact_stock_on_receiving_floor(arena, destroy_wall):
    receiver = wall()
    rack = place_wall_rack(receiver.uuid, look='swords')
    sword = build_authored_item('weapon.longsword', rack.uuid)
    assert rack.chest_inventory.add_item(sword)
    (receiver if destroy_wall else rack).receive_damage(100, DamageType.BLUDGEONING, uuid4())
    assert rack.integrity is ItemIntegrity.DESTROYED
    assert not rack.chest_inventory.items
    assert get_map().get_object_placement(sword.uuid).position == (4, 3, 0)
    assert get_map().get_object_placement(rack.uuid).position == (4, 3, 0)
    assert sword.is_active


@pytest.mark.parametrize('failure', ('door', 'missing_floor', 'wrong_base', 'veto'))
def test_invalid_or_rejected_mount_preserves_unplaced_display_stock(arena, failure):
    if failure == 'door':
        receiver = build_directional_door()
        receiver.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    else:
        receiver = wall(base=1 if failure == 'wrong_base' else 0)
    if failure == 'missing_floor':
        get_map().remove_tile(4, 3, 0)
    rack = build_display_prop('environment.furniture.wall_rack', supported_by_uuid=receiver.uuid)
    sword = build_authored_item('weapon.longsword', rack.uuid)
    assert rack.chest_inventory.add_item(sword)
    before = get_map().iter_object_placements()

    def reject(event, _source):
        return event.cancel('Mount rejected') if failure == 'veto' else event

    handler = EventHandler(name='Mount admission', source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_PLACED, event_phase=EventPhase.DECLARATION)],
        event_processor=reject)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(ValueError):
            place_mounted_item(rack, receiver.uuid)
    finally:
        EventQueue.remove_event_handler(handler)
    assert get_map().iter_object_placements() == before
    assert rack.chest_inventory.items[sword.uuid] is sword and sword.is_active
    assert rack.tile_uuid is None
