"""The omitted prop families have real bodies and useful existing interactions."""

from uuid import uuid4

import pytest

from dnd.core.base_object import BaseObject
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, Trigger

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_directional_wall
from dnd.content.items.mounted_props import place_wall_prop
from dnd.content.items.interactive_props import place_crossbow_turret
from dnd.actions_functional import execute_use_action
from dnd.core.dice import fixed_dice_faces
from dnd.core.creature_types import DamageType
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.items.water_fixtures import build_waterskin
from dnd.types.world import CardinalDirection, MovementMode, WorldEdgeChannel
from tests.engine.test_triskelion_hazards_and_traps import act, arena, creature, row

__all__ = ["arena"]


def test_forest_body_blocks_until_cut_and_leaves_passable_debris(arena):
    grid = get_map()
    tree = build_authored_item("environment.vegetation.broadleaf_tree", uuid4(),
        variant=ItemVisualVariantParameters(visual_variant_id="autumn"))
    tree.place_on_grid((4, 3, 0))
    assert not grid.is_walkable_for(4, 3, 0)
    assert not grid.raycast_clear((3, 3, 0), (5, 3, 0), WorldEdgeChannel.OPTICAL)
    tree.receive_damage(tree.get_hp(), DamageType.SLASHING, uuid4())
    assert tree.integrity is ItemIntegrity.DESTROYED
    assert grid.is_walkable_for(4, 3, 0)
    assert grid.get_tile(4, 3, 0).get_movement_cost(MovementMode.WALKING) == 2
    assert grid.raycast_clear((3, 3, 0), (5, 3, 0), WorldEdgeChannel.OPTICAL)
    cover = build_authored_item("environment.vegetation.groundcover", uuid4(),
        variant=ItemVisualVariantParameters(visual_variant_id="patch_7"))
    cover.place_on_grid((5, 3, 0))
    assert grid.is_walkable_for(5, 3, 0)
    assert grid.get_tile(5, 3, 0).get_movement_cost(MovementMode.WALKING) == 1


def test_open_well_fills_inventory_but_red_basin_is_not_drinkable(arena):
    actor = creature("Water carrier", (2, 2, 0))
    well = build_authored_item("environment.furniture.open_stone_well", uuid4())
    well.place_on_grid((3, 2, 0))
    basin = build_authored_item("environment.furniture.stone_basin", uuid4(),
        variant=ItemVisualVariantParameters(visual_variant_id="red_liquid"))
    basin.place_on_grid((2, 3, 0))
    assert actor.loot_item(build_waterskin(actor.uuid))
    assert {target.target_uuid for target in row(actor, "Work Pump").valid_targets} == {well.uuid}
    act(actor, "Work Pump", target=well)
    assert any(item.item_id == "gear.waterskin.full" for item in actor.inventory.items.values())
    well.destroy()
    assert row(actor, "Work Pump") is None


def test_wall_shelves_loot_and_spill_while_loose_props_use_inventory_only(arena):
    actor = creature("Collector", (4, 3, 0))
    wall = build_directional_wall()
    wall.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    shelves = place_wall_prop("environment.furniture.wall_shelves", wall.uuid)
    utensils = place_wall_prop("environment.furniture.hanging_utensils", wall.uuid)
    gem = build_authored_item("treasure.moonstone", shelves.uuid)
    assert shelves.chest_inventory.add_item(gem)
    act(actor, "Loot All")
    assert gem.uuid in actor.inventory.items
    stock = build_authored_item("gear.waterskin.empty", shelves.uuid)
    assert shelves.chest_inventory.add_item(stock)
    wall.destroy()
    assert shelves.integrity is ItemIntegrity.DESTROYED and utensils.integrity is ItemIntegrity.DESTROYED
    assert get_map().get_object_position(stock.uuid) == (4, 3, 0)
    for item_id in ("environment.furniture.papers_and_ink", "environment.furniture.tableware", "environment.furniture.wash_basin"):
        item = build_authored_item(item_id, uuid4())
        item.place_on_grid((4, 4, 0))
        act(actor, "Pick Up", target=item)
        assert item.uuid in actor.inventory.items
        assert get_map().get_object_position(item.uuid) is None


def test_crossbow_turret_fires_first_target_and_loses_its_mechanism_when_destroyed(arena):
    actor = creature("Gunner", (2, 3, 0))
    target = creature("Target", (5, 3, 0), faction="enemy")
    beyond = creature("Behind target", (6, 3, 0), faction="enemy")
    body, control = place_crossbow_turret((3, 3, 0), shots=2)
    before, behind = target.get_hp(), beyond.get_hp()
    actor.update_entity_senses()
    with fixed_dice_faces(1, 4):
        result = execute_use_action(actor, control.uuid, "Fire Crossbow Turret")
    assert result is not None and not result.canceled
    assert target.get_hp() == before - 4 and beyond.get_hp() == behind
    assert control.charges == 1
    body.destroy()
    assert get_map().get_spatial_condition(body.perception_condition_uuid) is None
    assert row(actor, "Fire Crossbow Turret") is None


@pytest.mark.parametrize("raises", (False, True))
def test_rejected_turret_installation_releases_its_body_control_and_mechanism(arena, raises):
    def reject(event, _owner):
        if event.name == "Install crossbow turret":
            if raises:
                raise ValueError("Refused turret")
            return event.cancel("Refused turret")
        return event
    handler = EventHandler(name="Refuse turret", source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.BASE_ACTION, event_phase=EventPhase.DECLARATION)],
        event_processor=reject)
    EventQueue.add_event_handler(handler)
    before = set(BaseObject._registry)
    with pytest.raises(ValueError):
        place_crossbow_turret((3, 3, 0))
    assert set(BaseObject._registry) == before, [(type(obj).__name__, str(obj)[:200]) for key, obj in BaseObject._registry.items() if key not in before]
    EventQueue.remove_event_handler(handler)
    handler.remove_from_register()
