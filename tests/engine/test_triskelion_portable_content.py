"""Portable containers and low piles conserve ordinary stock through native actions."""

from uuid import uuid4

import pytest

from dnd.actions_functional import execute_available_action, execute_use_action, setup_standard_actions
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.content.items.triskelion_supplies import build_glass_canister, build_supply
from dnd.content.items.world_prop_builders import build_searchable_pile
from dnd.core.base_block import BaseBlock
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, Trigger
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity, EntityConfig
from tests.engine.test_world_prop_debris import game, walking_cost

__all__ = ["game"]


def actor(game, name="Collector", position=(3, 2, 0)):
    entity = Entity.create(uuid4(), name, config=EntityConfig(position=position))
    setup_standard_actions(entity)
    entity.compose_entity()
    game.deploy_entity(entity, position)
    entity.update_entity_senses()
    return entity


def use(entity, item, name):
    result = execute_use_action(entity, item.uuid, name)
    assert result is not None and not result.canceled, result


@pytest.mark.parametrize("kind", ("grain_alcohol", "witch_hazel", "cotton"))
def test_carried_canister_opens_loots_and_rejects_previous_holders_stale_command(game, kind):
    user = actor(game)
    jar = build_glass_canister(kind)
    jar.place_on_grid((3, 3, 0))
    assert user.loot_item(jar)
    user.move((4, 2, 0))
    user.update_entity_senses()
    use(user, jar, "Open Chest")
    stale = next(row for row in user.get_available_actions().all_actions
        if row.source_item_uuid == jar.uuid and row.template_name.startswith("Close Chest"))
    stock = set(jar.chest_inventory.items)
    use(user, jar, "Loot All")
    assert stock <= user.inventory.items.keys() and not jar.chest_inventory.items
    assert jar.to_item_presentation_state().visual_variant_id == "empty" and jar.is_open
    other = actor(game, "Recipient", (5, 2, 0))
    assert user.inventory.transfer_to(jar.uuid, other.inventory)
    result = execute_available_action(user, stale, stale.valid_targets[0])
    assert result is None or result.canceled
    assert jar.is_open
    use(other, jar, "Close Chest")
    assert not jar.is_open


def test_cotton_hides_real_gem_and_looting_cotton_selects_empty_without_erasing_gem(game):
    user = actor(game)
    jar = build_glass_canister("cotton", include_moonstone=True)
    assert user.loot_item(jar)
    use(user, jar, "Open Chest")
    assert not any(row.loot_item_uuid for row in user.get_available_actions().all_actions
        if row.source_item_uuid == jar.uuid)
    search = next(row for row in user.get_available_actions().all_actions if row.display_name == "Search Inside")
    target = next(row for row in search.valid_targets if row.target_uuid == jar.uuid)
    with fixed_dice_faces(20):
        result = execute_available_action(user, search, target)
    assert result is not None and not result.canceled
    cotton = next(item for item in jar.chest_inventory.items.values() if item.item_id == "gear.cotton")
    offered = next(row for row in user.get_available_actions().all_actions if row.loot_item_uuid == cotton.uuid)
    result = execute_available_action(user, offered, offered.valid_targets[0])
    assert result is not None and not result.canceled
    assert jar.to_item_presentation_state().visual_variant_id == "empty"
    gem, = jar.chest_inventory.items.values()
    assert gem.item_id == "treasure.moonstone" and gem.value == 75


def test_nested_carried_break_spills_at_current_carrier_and_preserves_refused_stock(game):
    user = actor(game)
    outer = build_storage_chest("Bag", include_loot_all_action=True, is_pickable=True)
    jar = build_glass_canister("witch_hazel")
    stock, = jar.chest_inventory.items.values()
    assert outer.chest_inventory.add_item(jar)
    assert user.loot_item(outer)
    assert not outer.retire() and not jar.retire()
    assert BaseBlock.get(jar.chest_inventory.uuid) is jar.chest_inventory
    assert stock.stored_in_uuid == jar.chest_inventory.uuid
    user.move((5, 5, 0))
    veto = EventHandler(source_entity_uuid=user.uuid,
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_PLACED, event_phase=EventPhase.EFFECT)],
        event_processor=lambda event, _: event.cancel("Spill refused") if event.object_uuid == stock.uuid else event)
    EventQueue.add_event_handler(veto)
    jar.destroy()
    assert jar.integrity is ItemIntegrity.DESTROYED
    assert stock.uuid in jar.chest_inventory.items
    veto.remove()
    # A second independently authored jar proves accepted placement at the moved carrier.
    second = build_glass_canister("grain_alcohol")
    second_stock, = second.chest_inventory.items.values()
    assert outer.chest_inventory.add_item(second)
    second.destroy()
    assert get_map().get_object_position(second_stock.uuid) == (5, 5, 0)
    assert not second.chest_inventory.items
    assert second.retire()
    assert BaseBlock.get(second.chest_inventory.uuid) is None
    assert stock.uuid in jar.chest_inventory.items


def test_piles_are_passable_and_searchable_nest_has_no_lid_or_invented_fill_states(game):
    user = actor(game)
    for suffix, position in (("rat_nest", (2, 2, 0)), ("garbage_pile", (2, 3, 0)), ("monster_nest", (3, 3, 0))):
        pile = build_authored_item(f"environment.furniture.{suffix}", user.uuid)
        placement = pile.place_on_grid(position)
        assert all(get_map().is_walkable_for(*p) and walking_cost(p) == 1 for p in placement.positions)
        assert len(placement.positions) == (4 if suffix == "monster_nest" else 1)
    nest = build_searchable_pile()
    nest.place_on_grid((5, 5, 0))
    assert nest.chest_inventory.add_item(build_supply("gear.dog_bowls_pair", nest.uuid))
    assert nest.is_open and not nest.has_lid and nest.fill_looks is None
    assert not {"Open Chest", "Close Chest"}.intersection(action.name for action in nest.get_use_actions(user.uuid))
