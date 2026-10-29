"""A real cresset's commands, breakage and recorded facts follow its actual torch."""

from uuid import uuid4

import pytest

from dnd.actions_functional import execute_available_action
from dnd.actions import PickUp
from dnd.blocks.base_item import ItemLocationStateEvent
from dnd.content.items.cresset_builders import place_cresset
from dnd.content.items.environment_item_builders import build_directional_wall
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition, ConditionRemovalEvent
from dnd.core.creature_types import DamageType
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, SpatialChangeEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity
from dnd.items.torches import Torch, WallTorch
from dnd.player.game_log import LOG_RECORD, encode_log_record
from dnd.types.world import CardinalDirection, LightLevel
from dnd.world_facts import WorldFacts, apply_world_fact
from tests.engine.test_triskelion_hazards_and_traps import act, arena, creature, row
from tests.player.test_game_log_encoding import event_batch

__all__ = ["arena"]


def assembly(*, lit=False):
    wall = build_directional_wall()
    wall.place_on_grid((2, 2, 0), boundary_direction=CardinalDirection.EAST)
    return wall, place_cresset(wall.uuid, lit=lit)


def look(holder):
    return holder.to_item_presentation_state().visual_variant_id


def floor_torches():
    return [item for placement in get_map().iter_object_placements()
        if isinstance(item := BaseBlock.get(placement.object_uuid), Torch)]


def recorded_facts():
    # Record the committed passive item facts, then reconstruct them without
    # calling the assembly or running any torch behavior again.
    events = tuple(event for _, event in EventQueue.iter_events_since(0)
        if isinstance(event, ItemLocationStateEvent) and event.phase is EventPhase.COMPLETION)
    restored = LOG_RECORD.validate_json(encode_log_record(event_batch(*events)))
    facts = WorldFacts()
    for version in restored.versions:
        apply_world_fact(facts, version.event)
    return facts


def reject_spatial(owner, event_type, phase, item_uuid=None):
    def reject(event, _source):
        return (event.cancel(status_message="Fixture transition rejected")
            if isinstance(event, SpatialChangeEvent) and (item_uuid is None or event.object_uuid == item_uuid)
            else event)
    handler = EventHandler(name="Reject fixture transition", source_entity_uuid=owner.uuid,
        runs_while_owner_inactive=True,
        trigger_conditions=[Trigger(event_type=event_type, event_phase=phase)], event_processor=reject)
    EventQueue.add_event_handler(handler)
    return handler


def test_light_extinguish_and_take_publish_the_actual_holder_state(arena):
    _, mounted = assembly()
    actor = creature("Torch taker", (3, 2, 0))
    assert look(mounted.holder) == "holding_unlit"
    assert not mounted.torch.get_attached_light_sources()
    act(actor, "Light Wall Torch")
    assert mounted.torch.is_lit and look(mounted.holder) == "holding_lit"
    assert len(mounted.torch.get_attached_light_sources()) == 1
    assert recorded_facts().objects[mounted.holder.uuid].item.visual_variant_id == "holding_lit"
    act(actor, "Extinguish Wall Torch")
    assert not mounted.torch.is_lit and look(mounted.holder) == "holding_unlit"
    assert not mounted.torch.get_attached_light_sources()
    act(actor, "Light Wall Torch")
    act(actor, "Take Torch")
    carried = [item for item in actor.inventory.items.values() if isinstance(item, Torch)]
    assert len(carried) == 1 and carried[0].is_lit
    assert len(actor.get_attached_light_sources()) == 1
    assert not mounted.torch.get_attached_light_sources()
    assert BaseBlock.get(mounted.torch.uuid) is None and look(mounted.holder) == "empty"
    assert row(actor, "Take Torch") is None and not floor_torches()
    facts = recorded_facts()
    assert facts.objects[mounted.holder.uuid].item.visual_variant_id == "empty"
    assert mounted.torch.uuid not in facts.objects and carried[0].uuid not in facts.objects


@pytest.mark.parametrize("lit", (False, True))
@pytest.mark.parametrize("cause", ("holder_damage", "wall_damage", "direct"))
def test_breakage_drops_one_portable_torch_with_current_light(arena, lit, cause):
    wall, mounted = assembly(lit=not lit)
    mounted.torch.light() if lit else mounted.torch.put_out()
    if cause == "direct":
        mounted.holder.destroy()
    else:
        (wall if cause == "wall_damage" else mounted.holder).receive_damage(100, DamageType.BLUDGEONING, uuid4())
    assert mounted.holder.integrity is ItemIntegrity.DESTROYED
    assert get_map().get_object_position(mounted.holder.uuid) == (3, 2, 0)
    dropped, = floor_torches()
    assert dropped.is_lit is lit and get_map().get_object_position(dropped.uuid) == (3, 2, 0)
    assert dropped.is_pickable and len(dropped.get_attached_light_sources()) == int(lit)
    assert BaseBlock.get(mounted.torch.uuid) is None and not mounted.torch.get_attached_light_sources()
    facts = recorded_facts()
    assert facts.objects[dropped.uuid].item.is_lit is lit
    assert facts.objects[mounted.holder.uuid].item.integrity is ItemIntegrity.DESTROYED
    mounted.holder.receive_damage(100, DamageType.BLUDGEONING, uuid4())
    assert floor_torches() == [dropped]


@pytest.mark.parametrize("phase", (EventPhase.DECLARATION, EventPhase.EXECUTION, EventPhase.EFFECT))
def test_rejected_fixture_retirement_keeps_take_atomic(arena, phase):
    _, mounted = assembly(lit=True)
    actor = creature("Torch taker", (3, 2, 0))
    before = mounted.torch.get_attached_light_sources().copy()
    handler = reject_spatial(actor, EventType.SPATIAL_OBJECT_REMOVED, phase, mounted.torch.uuid)
    try:
        choice = row(actor, "Take Torch")
        assert choice is not None
        result = execute_available_action(actor, choice, choice.valid_targets[0])
        assert result is not None and result.canceled
        assert not [item for item in actor.inventory.items.values() if isinstance(item, Torch)]
        assert get_map().get_object_position(mounted.torch.uuid) == (3, 2, 0)
        assert look(mounted.holder) == "holding_lit" and mounted.torch.is_lit
        assert mounted.torch.get_attached_light_sources() == before
    finally:
        EventQueue.remove_event_handler(handler)
    act(actor, "Take Torch")
    assert look(mounted.holder) == "empty"


def test_full_inventory_keeps_installed_torch_and_can_retry(arena):
    _, mounted = assembly(lit=True)
    actor = creature("Torch taker", (3, 2, 0))
    actor.inventory.max_slots = 0
    choice = row(actor, "Take Torch")
    assert choice is not None
    result = execute_available_action(actor, choice, choice.valid_targets[0])
    assert result is not None and result.canceled
    assert look(mounted.holder) == "holding_lit" and mounted.torch.is_lit
    assert len(mounted.torch.get_attached_light_sources()) == 1 and not actor.inventory.items
    actor.inventory.max_slots = 1
    act(actor, "Take Torch")
    assert look(mounted.holder) == "empty"


@pytest.mark.parametrize("rejection", ("destination", "fixture"))
@pytest.mark.parametrize("phase", (EventPhase.DECLARATION, EventPhase.EXECUTION, EventPhase.EFFECT))
def test_accepted_breakage_drops_on_its_existing_receiver_despite_spatial_veto(arena, rejection, phase):
    _, mounted = assembly(lit=True)
    handler = reject_spatial(mounted.holder,
        EventType.SPATIAL_OBJECT_PLACED if rejection == "destination" else EventType.SPATIAL_OBJECT_REMOVED,
        phase, None if rejection == "destination" else mounted.torch.uuid)
    try:
        mounted.holder.receive_damage(100, DamageType.BLUDGEONING, uuid4())
        assert mounted.holder.integrity is ItemIntegrity.DESTROYED
        assert BaseBlock.get(mounted.torch.uuid) is None
        dropped, = floor_torches()
        assert dropped.is_lit and len(dropped.get_attached_light_sources()) == 1
        assert get_map().get_object_position(dropped.uuid) == (3, 2, 0)
    finally:
        EventQueue.remove_event_handler(handler)


def test_second_component_rejection_leaves_no_holder_even_if_removal_is_forbidden(arena):
    wall = build_directional_wall()
    wall.place_on_grid((2, 2, 0), boundary_direction=CardinalDirection.EAST)
    before = get_map().iter_object_placements()
    attempted = []

    def reject(event, _source):
        if event.event_type is EventType.SPATIAL_OBJECT_REMOVED:
            return event.cancel("Removal forbidden")
        attempted.append(event.object_uuid)
        return event.cancel("Second component refused") if len(attempted) == 2 else event

    handler = EventHandler(name="Reject second cresset component", source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=kind, event_phase=EventPhase.DECLARATION)
            for kind in (EventType.SPATIAL_OBJECT_PLACED, EventType.SPATIAL_OBJECT_REMOVED)], event_processor=reject)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(ValueError, match="torch placement was refused"):
            place_cresset(wall.uuid)
    finally:
        EventQueue.remove_event_handler(handler)
    assert get_map().iter_object_placements() == before
    assert len(attempted) == 2 and all(BaseBlock.get(identity) is None for identity in attempted)


def test_dropped_lit_torch_pickup_movement_and_extinguish_have_one_light_owner(arena):
    grid = get_map()
    grid.create_rectangle(0, 0, 40, 5, z=0, default_light=LightLevel.DARKNESS)
    _, mounted = assembly(lit=True)
    mounted.holder.destroy()
    dropped, = floor_torches()
    actor = creature("Torch taker", (3, 2, 0))
    result = PickUp(source_entity_uuid=actor.uuid, target_entity_uuid=dropped.uuid).apply()
    assert result is not None and not result.canceled
    assert actor.inventory.items[dropped.uuid] is dropped and dropped.is_lit
    assert not dropped.get_attached_light_sources() and not mounted.torch.get_attached_light_sources()
    assert len(actor.get_attached_light_sources()) == 1
    Entity.update_entity_position(actor, (30, 2, 0))
    assert grid.get_tile(3, 2, 0).resolved_light_level is LightLevel.DARKNESS
    assert grid.get_tile(30, 2, 0).resolved_light_level is LightLevel.VERY_BRIGHT
    act(actor, "Extinguish Torch")
    assert not dropped.is_lit and not actor.get_attached_light_sources()
    assert grid.get_tile(30, 2, 0).resolved_light_level is LightLevel.DARKNESS
    assert dropped.retire() and not actor.inventory.items


def test_committed_take_keeps_lit_transfer_and_both_facts_when_observer_raises(arena):
    grid = get_map()
    grid.create_rectangle(0, 0, 40, 5, z=0, default_light=LightLevel.DARKNESS)
    _, mounted = assembly(lit=True)
    actor = creature("Torch taker", (4, 2, 0))
    assert grid.get_tile(12, 2, 0).resolved_light_level is LightLevel.DARKNESS
    cursor = EventQueue.event_cursor()

    def fail_on_light(event, _source):
        carried, = [item for item in actor.inventory.items.values() if isinstance(item, Torch)]
        assert carried.is_lit and len(actor.get_attached_light_sources()) == 1
        assert BaseBlock.get(mounted.torch.uuid) is None
        raise RuntimeError("Fixture observer failed")

    handler = EventHandler(name="Observe committed torch light", source_entity_uuid=actor.uuid,
        trigger_conditions=[Trigger(event_type=kind, event_phase=EventPhase.EFFECT)
            for kind in (EventType.SPATIAL_LIGHT_CHANGED, EventType.SPATIAL_LIGHT_SOURCES_CHANGED)],
        event_processor=fail_on_light)
    EventQueue.add_event_handler(handler)
    try:
        choice = row(actor, "Take Torch")
        assert choice is not None
        with pytest.raises(BaseExceptionGroup, match="Torch release publication failed"):
            execute_available_action(actor, choice, choice.valid_targets[0])
    finally:
        EventQueue.remove_event_handler(handler)
    carried, = [item for item in actor.inventory.items.values() if isinstance(item, Torch)]
    assert carried.is_lit and BaseBlock.get(mounted.torch.uuid) is None
    assert recorded_facts().objects[mounted.holder.uuid].item.visual_variant_id == "empty"
    assert any(isinstance(event, ItemLocationStateEvent) and event.phase is EventPhase.COMPLETION
        and event.item_state.item_uuid == carried.uuid and event.owner_uuid == actor.uuid
        for _, event in EventQueue.iter_events_since(0))
    light_facts = [event for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, SpatialChangeEvent) and event.phase is EventPhase.COMPLETION
        and event.event_type is EventType.SPATIAL_LIGHT_CHANGED]
    assert light_facts and grid.get_tile(12, 2, 0).resolved_light_level is LightLevel.DIM_LIGHT
    assert light_facts[-1].light_level_map["12,2,0"] == LightLevel.DIM_LIGHT.value


def test_arbitrary_condition_cleanup_refusal_is_explicit_and_retains_the_original_torch(arena):
    """Committed physical drop does not invent mandatory condition-removal policy."""
    _, mounted = assembly(lit=True)
    condition = BaseCondition(name="External fixture effect", source_entity_uuid=mounted.torch.uuid)
    mounted.torch.add_condition(condition)
    handler = EventHandler(name="External condition refuses removal", source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.CONDITION_REMOVAL, event_phase=EventPhase.DECLARATION)],
        event_processor=lambda event, _: event.cancel("Removal refused")
            if isinstance(event, ConditionRemovalEvent) and event.condition.uuid == condition.uuid else event)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(RuntimeError, match="condition cleanup refused"):
            mounted.holder.destroy()
        assert mounted.holder.integrity is ItemIntegrity.DESTROYED
        assert BaseBlock.get(mounted.torch.uuid) is mounted.torch and mounted.torch.is_lit
        assert condition.applied and len(mounted.torch.get_attached_light_sources()) == 1
        assert not floor_torches()
    finally:
        EventQueue.remove_event_handler(handler)


def test_initial_light_observer_failure_keeps_committed_lit_assembly_and_facts(arena):
    grid = get_map()
    grid.create_rectangle(0, 0, 16, 8, z=0, default_light=LightLevel.DARKNESS)
    wall = build_directional_wall()
    wall.place_on_grid((2, 2, 0), boundary_direction=CardinalDirection.EAST)

    def fail(event, _source):
        torch, = [item for placement in grid.iter_object_placements()
            if isinstance(item := BaseBlock.get(placement.object_uuid), WallTorch)]
        assert torch.is_lit and len(torch.get_attached_light_sources()) == 1
        assert look(BaseBlock.get(torch.holder_uuid)) == "holding_lit"
        raise RuntimeError("Initial light observer failed")

    handler = EventHandler(name="Observe initial torch light", source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_LIGHT_CHANGED, event_phase=EventPhase.EFFECT)],
        event_processor=fail)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(BaseExceptionGroup, match="Cresset placement publication failed"):
            place_cresset(wall.uuid, lit=True)
    finally:
        EventQueue.remove_event_handler(handler)
    torch, = [item for placement in grid.iter_object_placements()
        if isinstance(item := BaseBlock.get(placement.object_uuid), WallTorch)]
    assert torch.is_lit and len(torch.get_attached_light_sources()) == 1
    facts = recorded_facts()
    assert facts.objects[torch.uuid].item.is_lit
    assert facts.objects[torch.holder_uuid].item.visual_variant_id == "holding_lit"
    assert any(isinstance(event, SpatialChangeEvent) and event.phase is EventPhase.COMPLETION
        and event.event_type is EventType.SPATIAL_LIGHT_CHANGED
        and event.light_level_map.get("3,2,0") == LightLevel.VERY_BRIGHT.value
        for _, event in EventQueue.iter_events_since(0))


@pytest.mark.parametrize("retire_wall", (False, True))
def test_retiring_assembly_cleans_exact_fixture_and_light(arena, retire_wall):
    wall, mounted = assembly(lit=True)
    assert (wall if retire_wall else mounted.holder).retire()
    assert BaseBlock.get(mounted.holder.uuid) is None and BaseBlock.get(mounted.torch.uuid) is None
    assert get_map().get_object_position(mounted.torch.uuid) is None
    assert not mounted.torch.get_attached_light_sources() and not floor_torches()
