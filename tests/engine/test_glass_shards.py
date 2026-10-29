"""Authored glass terrain has one visible, removable lifetime and no injury rule."""

from uuid import uuid4

import pytest

from dnd.actions import Move
from dnd.actions_functional import setup_standard_actions
from dnd.content.glass import glass_patch_cells, install_glass_break, place_glass_shards
from dnd.content.items.window_builders import place_window
from dnd.core.creature_types import DamageType
from dnd.core.events import Event, EventHandler, EventPhase, EventQueue, EventType, Trigger
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity, EntityConfig
from dnd.types.world import CardinalDirection
from dnd.core.base_tiles import Tile
from tests.engine.test_world_prop_debris import game, walking_cost

__all__ = ["game"]


def cause():
    return Event(source_entity_uuid=uuid4(), name="Authored mirror glass", event_type=EventType.BASE_ACTION)


@pytest.mark.parametrize("quarter", range(4))
def test_glass_uses_rotated_authored_cells_without_penalizing_sparse_edges(game, quarter):
    event = cause()
    patch = place_glass_shards((3, 3, 0), quarter_turns=quarter, parent_event=event)
    event.phase_to(EventPhase.COMPLETION)
    receivers, terrain = glass_patch_cells((3, 3, 0), quarter)
    assert len(receivers) == 6 and len(terrain) == 2
    assert patch.affected_positions == receivers and patch.position == (3, 3, 0)
    assert all(walking_cost(p) == (2 if p in terrain else 1) for p in receivers)
    assert patch.area is None and not patch.trigger_kinds
    assert patch.deactivate(parent_event=event)
    assert all(walking_cost(p) == 1 for p in receivers)
    assert not get_map().get_spatial_conditions()
    assert patch.model_dump(mode="json")["area"] is None  # Removed state remains cold-serializable.


def test_walking_on_overlapping_glass_costs_once_without_damage_and_cleanup_restores_floor(game):
    event = cause()
    first = place_glass_shards((3, 3, 0), parent_event=event)
    second = place_glass_shards((3, 3, 0), parent_event=event)
    event.phase_to(EventPhase.COMPLETION)
    actor = Entity.create(uuid4(), "Walker", config=EntityConfig(position=(3, 2, 0)))
    setup_standard_actions(actor)
    actor.compose_entity()
    game.deploy_entity(actor, (3, 2, 0))
    actor.update_entity_senses()
    budget, hp = actor.action_economy.movement_remaining(), actor.get_hp()
    result = Move(source_entity_uuid=actor.uuid, path=[(3, 2, 0), (3, 3, 0)], end_position=(3, 3, 0)).apply()
    assert result is not None and not result.canceled, result.status_message
    assert actor.action_economy.movement_remaining() == budget - 10 and actor.get_hp() == hp
    assert first.deactivate(parent_event=event) and walking_cost((3, 3, 0)) == 2
    assert second.change_footprint({(4, 3, 0)}, parent_event=event)
    assert walking_cost((3, 3, 0)) == 1 and walking_cost((4, 3, 0)) == 2
    assert second.deactivate(parent_event=event)
    assert walking_cost((4, 3, 0)) == 1
    assert not get_map().get_spatial_conditions()


def test_glass_refuses_missing_source_receivers_and_shape_movement_without_mutation(game):
    event = cause()
    with pytest.raises(ValueError, match="receiving floor"):
        place_glass_shards((0, 0, 0), parent_event=event)
    assert not get_map().get_spatial_conditions()
    patch = place_glass_shards((3, 3, 0), parent_event=event)
    with pytest.raises(ValueError, match="moving shape"):
        patch.move_zone((4, 4, 0), parent_event=event)
    assert patch.position == (3, 3, 0) and patch.affected_positions == glass_patch_cells((3, 3, 0))[0]


def test_selected_break_deposits_once_and_rejected_damage_leaves_no_shards(game):
    insert = place_window("environment.window.triskelion_97", (3, 3, 0), CardinalDirection.NORTH).insert
    assert insert is not None
    install_glass_break(insert, (3, 3, 0))
    veto = EventHandler(source_entity_uuid=insert.uuid,
        trigger_conditions=[Trigger(event_type=EventType.TAKE_DAMAGE, event_phase=EventPhase.EXECUTION,
            event_target_entity_uuid=insert.uuid)],
        event_processor=lambda event, _: event.cancel("Damage refused"))
    EventQueue.add_event_handler(veto)
    insert.receive_damage(100, DamageType.BLUDGEONING, insert.uuid)
    assert insert.integrity is ItemIntegrity.INTACT and not get_map().get_spatial_conditions()
    veto.remove()
    insert.receive_damage(100, DamageType.BLUDGEONING, insert.uuid)
    assert insert.integrity is ItemIntegrity.DESTROYED
    patch, = get_map().get_spatial_conditions()
    assert patch.position == (3, 3, 0) and walking_cost((3, 3, 0)) == 2
    insert.destroy()
    insert.retire()
    assert tuple(get_map().get_spatial_conditions()) == (patch,)
    patch.deactivate()
    assert not get_map().get_spatial_conditions() and walking_cost((3, 3, 0)) == 1


@pytest.mark.parametrize("refusal", ("floor", "condition"))
def test_refused_glass_does_not_undo_an_accepted_break_or_retry(game, refusal):
    insert = place_window("environment.window.triskelion_97", (3, 3, 0), CardinalDirection.NORTH).insert
    install_glass_break(insert, (3, 3, 0))
    if refusal == "floor":
        get_map().set_tile(2, 2, 0, tile=Tile.create((2, 2, 0), walking_cost=0))
    else:
        EventQueue.add_event_handler(EventHandler(source_entity_uuid=insert.uuid, runs_while_owner_inactive=True,
            trigger_conditions=[Trigger(event_type=EventType.CONDITION_APPLICATION,
                event_phase=EventPhase.EXECUTION)],
            event_processor=lambda event, _: event.cancel("Deposit refused")))
    insert.destroy()
    assert insert.integrity is ItemIntegrity.DESTROYED and not get_map().get_spatial_conditions()
    insert.destroy()
    assert not get_map().get_spatial_conditions()
