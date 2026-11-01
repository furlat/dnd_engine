"""Placed props expose useful existing movement, door, lock and loot actions."""

from uuid import uuid4

import pytest

from dnd.actions import TraverseConnector
from dnd.actions_functional import execute_use_action
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_directional_wall
from dnd.content.items.interactive_props import place_cage, place_ladder
from dnd.core.base_object import BaseObject
from dnd.core.events import Event, EventHandler, EventPhase, EventQueue, EventType, Trigger, WorldModifiedEvent
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity
from dnd.items.locks import lock_on
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.world import CardinalDirection
from dnd.world_authoring import set_world_tile
from tests.engine.test_triskelion_hazards_and_traps import act, arena, creature, walk

__all__ = ["arena"]


@pytest.mark.parametrize("retire", (False, True))
def test_ladder_moves_between_real_floors_spends_cost_and_loses_route_with_owner(arena, retire):
    grid = get_map()
    lower, upper = (3, 3, 0), (4, 3, 2)
    set_world_tile(upper, author_uuid=uuid4())
    ladder = place_ladder(lower, upper, authored_id="connector.test.prop_ladder")
    actor = creature("Ladder user", lower)
    traversal = TraverseConnector(source_entity_uuid=actor.uuid, template=True)
    for destination in (upper, lower):
        actor.action_economy.reset_all_costs()
        actor.update_entity_senses()
        variants = traversal.discovery_forms(actor.action_scan(subjective=True))
        assert len(variants) == 1
        before = actor.action_economy.movement_remaining()
        result = variants[0].apply()
        assert result is not None and not result.canceled
        assert actor.position == destination
        assert before - actor.action_economy.movement_remaining() == 20
    blocker = creature("Occupied landing", upper, faction="enemy")
    Entity.update_all_entities_senses()
    offered = traversal.discovery_forms(actor.action_scan(subjective=True))
    before = actor.action_economy.movement_remaining()
    if offered:
        result = offered[0].apply()
        assert actor.position == lower and actor.action_economy.movement_remaining() == before
    Entity.update_entity_position(blocker, (5, 3, 0))
    connector = grid.get_connector_by_authored_id("connector.test.prop_ladder")
    assert connector is not None and connector.owner_uuid == ladder.uuid
    if retire:
        assert ladder.retire()
    else:
        ladder.destroy()
    assert grid.get_connector(connector.uuid) is None
    actor.update_entity_senses()
    assert not traversal.discovery_forms(actor.action_scan(subjective=True))


def test_ladder_rejects_floor_through_shaft_and_veto_leaves_no_owner_or_route(arena):
    upper = (4, 3, 2)
    set_world_tile(upper, author_uuid=uuid4())
    set_world_tile((3, 3, 1), author_uuid=uuid4())
    before = set(BaseObject._registry)
    with pytest.raises(ValueError, match="shaft"):
        place_ladder((3, 3, 0), upper, authored_id="connector.test.floor_blocked")
    assert set(BaseObject._registry) == before
    set_world_tile((7, 3, 2), author_uuid=uuid4())

    def veto(event: Event, _source) -> Event:
        return event.cancel("Reject connector")

    handler = EventHandler(name="Refuse ladder", source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.TRAVERSAL_CONNECTOR_CHANGED,
            event_phase=EventPhase.DECLARATION)], event_processor=veto)
    EventQueue.add_event_handler(handler)
    before = set(BaseObject._registry)
    with pytest.raises(ValueError):
        place_ladder((6, 3, 0), (7, 3, 2), authored_id="connector.test.refused_ladder")
    assert set(BaseObject._registry) == before
    assert get_map().get_connector_by_authored_id("connector.test.refused_ladder") is None
    EventQueue.remove_event_handler(handler)
    handler.remove_from_register()


@pytest.mark.parametrize("material", ("iron", "wooden"))
def test_cage_has_real_interior_and_door_lock_unlock_entry_exit_and_breakage(arena, material):
    actor = creature("Cage visitor", (4, 3, 0))
    key = build_authored_item("tool.key", actor.uuid)
    assert actor.loot_item(key)
    cage = place_cage((3, 3, 0), material=material, key=key)
    gate = cage.gate
    grid = get_map()
    assert grid.is_walkable_for(3, 3, 0)
    assert grid.get_tile(*cage.roof) is not None
    assert not grid.can_transition((4, 3, 0), (3, 3, 0))
    assert (2, 3, 0) in grid.compute_fov((4, 3, 0), 6)
    assert lock_on(gate).locked
    actor.update_entity_senses()
    blocked = execute_use_action(actor, gate.uuid, "Open Door")
    assert blocked is None or blocked.canceled
    act(actor, "Unlock", target=gate)
    result = execute_use_action(actor, gate.uuid, "Open Door")
    assert result is not None and not result.canceled and gate.is_open
    walk(actor, (3, 3, 0))
    result = execute_use_action(actor, gate.uuid, "Close Door")
    assert result is not None and not result.canceled and not gate.is_open
    act(actor, "Lock", target=gate)
    assert all(not grid.can_transition((3, 3, 0), (3 + dx, 3 + dy, 0))
               for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0))
    gate.destroy()
    assert gate.integrity is ItemIntegrity.DESTROYED and not gate.is_open
    assert grid.can_transition((3, 3, 0), (4, 3, 0))
    assert not grid.can_transition((3, 3, 0), (2, 3, 0))
    assert all(grid.get_object_placement(side.uuid) is not None for side in cage.sides)
    walk(actor, (4, 3, 0))


def test_cage_collision_refusal_leaves_no_partial_frame_or_door(arena):
    wall = build_directional_wall()
    wall.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.NORTH)
    before = set(BaseObject._registry)
    with pytest.raises(ValueError):
        place_cage((3, 3, 0), is_open=True)
    assert set(BaseObject._registry) == before
    assert get_map().get_object_placement(wall.uuid) is not None


def test_cage_preserves_existing_roof_and_cleans_a_new_roof_after_publication_error(arena):
    grid = get_map()
    set_world_tile((7, 3, 2), author_uuid=uuid4(), name="Existing ceiling")
    existing = grid.get_tile(7, 3, 2)
    cage = place_cage((7, 3, 0))
    assert grid.get_tile(*cage.roof) is existing

    def fail_after_roof(event: Event) -> None:
        if (isinstance(event, WorldModifiedEvent) and event.tile_position == (3, 3, 2)
                and grid.get_tile(3, 3, 2) is not None):
            raise RuntimeError("Roof completion observer failed")

    # Completion facts do not dispatch EventHandlers. This hook runs after the
    # tile is inserted, immediately before publishing its completion fact.
    EventQueue.add_pre_completion_callback(fail_after_roof)
    before = set(BaseObject._registry)
    with pytest.raises(RuntimeError, match="observer failed"):
        place_cage((3, 3, 0))
    assert grid.get_tile(3, 3, 2) is None
    assert set(BaseObject._registry) == before



@pytest.mark.parametrize("item_id,variant", (
    ("environment.furniture.cargo_boat", None),
    ("environment.furniture.rough_market_stall", "purple_canopy"),
))
def test_cargo_and_market_stock_use_real_loot_then_spill_remaining_stock(arena, item_id, variant):
    actor = creature("Customer", (2, 2, 0))
    prop = build_authored_item(item_id, uuid4(),
        variant=ItemVisualVariantParameters(visual_variant_id=variant))
    prop.place_on_grid((3, 2, 0))
    gem = build_authored_item("treasure.moonstone", prop.uuid)
    assert prop.chest_inventory.add_item(gem)
    act(actor, "Loot All")
    assert gem.uuid in actor.inventory.items
    assert prop.to_item_presentation_state().visual_variant_id == variant
    remaining = build_authored_item("treasure.moonstone", prop.uuid)
    assert prop.chest_inventory.add_item(remaining)
    prop.destroy()
    assert not prop.chest_inventory.items
    assert get_map().get_object_position(remaining.uuid) == (3, 2, 0)
