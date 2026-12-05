"""New prop content uses real factory, placement and ordinary player actions."""

from uuid import uuid4

import pytest

from dnd.actions_functional import execute_use_action
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_directional_wall
from dnd.content.items.mounted_props import place_wall_candle, place_wall_prop
from dnd.content.items.world_prop_builders import build_display_prop
from dnd.core.base_object import BaseObject
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.items.water_fixtures import build_waterskin
from dnd.types.world import CardinalDirection, LightLevel
from dnd.world_authoring import set_world_tile_base_light
from tests.engine.test_triskelion_hazards_and_traps import act, arena, creature, row

__all__ = ["arena"]


def test_roofed_well_draws_water_but_washstand_and_destroyed_well_do_not(arena):
    actor = creature("Water carrier", (2, 2, 0))
    well = build_authored_item("environment.furniture.roofed_well", uuid4())
    well.place_on_grid((3, 2, 0))
    basin = build_authored_item("environment.furniture.washstand", uuid4())
    basin.place_on_grid((2, 3, 0))
    assert actor.loot_item(build_waterskin(actor.uuid))
    pump = row(actor, "Work Pump")
    assert pump is not None
    assert {option.target_uuid for option in pump.valid_targets} == {well.uuid}
    act(actor, "Work Pump", target=well)
    assert [item.item_id for item in actor.inventory.items.values()] == ["gear.waterskin.full"]
    well.destroy()
    assert row(actor, "Work Pump") is None


def test_mounted_candle_lights_douses_and_goes_out_when_its_wall_breaks(arena):
    actor = creature("Lamplighter", (4, 3, 0))
    wall = build_directional_wall()
    wall.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    candle = place_wall_candle(wall.uuid)
    floor = get_map().get_tile(4, 3, 0)
    set_world_tile_base_light((4, 3, 0), level=LightLevel.DARKNESS, author_uuid=uuid4())
    assert floor.resolved_light_level is LightLevel.DARKNESS
    for action, lit in (("Light Wall Torch", True), ("Extinguish Wall Torch", False),
                        ("Light Wall Torch", True)):
        actor.update_entity_senses()
        result = execute_use_action(actor, candle.uuid, action)
        assert result is not None and not result.canceled
        assert candle.is_lit is lit
        assert (floor.resolved_light_level is not LightLevel.DARKNESS) is lit
    assert candle.to_item_presentation_state().supported_by_uuid == wall.uuid
    wall.destroy()
    assert candle.integrity is ItemIntegrity.DESTROYED and not candle.is_lit
    assert floor.resolved_light_level is LightLevel.DARKNESS


@pytest.mark.parametrize("item_id,variant", (
    ("environment.furniture.hanging_shop_sign", "square_cutout"),
    ("environment.furniture.hanging_banner", "tattered"),
    ("environment.furniture.wall_rack", "compact_tools"),
))
def test_new_wall_dressings_keep_their_receiver_variant_and_destruction(arena, item_id, variant):
    wall = build_directional_wall()
    wall.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    prop = place_wall_prop(item_id, wall.uuid,
        variant=ItemVisualVariantParameters(visual_variant_id=variant))
    assert get_map().get_object_position(prop.uuid) == (4, 3, 0)
    assert prop.to_item_presentation_state().visual_variant_id == variant
    assert prop.to_item_presentation_state().supported_by_uuid == wall.uuid
    assert get_map().is_walkable_for(4, 3, 0)
    wall.destroy()
    assert prop.integrity is ItemIntegrity.DESTROYED


def test_rejected_mount_leaves_no_created_objects_and_static_rack_cannot_invent_fill_states(arena):
    before = set(BaseObject._registry)
    for place in (lambda: place_wall_prop("environment.furniture.hanging_banner", uuid4()),
                  lambda: place_wall_candle(uuid4()),
                  lambda: build_display_prop("environment.furniture.wall_rack", look="compact_tools")):
        with pytest.raises(ValueError):
            place()
        assert set(BaseObject._registry) == before


def test_stone_arch_leaves_its_authored_passage(arena):
    arch = build_authored_item("environment.architecture.circular_stone_arch", uuid4())
    arch.place_on_grid((8, 3, 0))
    grid = get_map()
    assert grid.is_walkable_for(8, 3, 0)
    assert not grid.is_walkable_for(8, 2, 0) and not grid.is_walkable_for(8, 4, 0)


def test_sarcophagus_uses_existing_open_loot_and_close_actions(arena):
    actor = creature("Tomb visitor", (2, 2, 0))
    tomb = build_authored_item("environment.container.stone_sarcophagus", uuid4())
    tomb.place_on_grid((3, 2, 0))
    gem = build_authored_item("treasure.moonstone", tomb.uuid)
    assert tomb.chest_inventory.add_item(gem)
    act(actor, "Open Chest")
    assert tomb.to_item_presentation_state().is_open
    act(actor, "Loot All")
    assert gem.uuid in actor.inventory.items and not tomb.chest_inventory.items
    act(actor, "Close Chest")
    assert not tomb.to_item_presentation_state().is_open


@pytest.mark.parametrize("item_id", (
    "environment.furniture.dartboard",
    "environment.furniture.framed_painting",
    "environment.furniture.mounted_antlers",
    "environment.furniture.mounted_shield",
    "environment.furniture.tapestry",
    "environment.furniture.empty_peg",
    "environment.furniture.key_hook",
    "environment.furniture.notice",
    "environment.furniture.tally_board",
    "environment.furniture.tool_rack",
))
def test_wall_hung_props_mount_on_wall_and_break_with_it(arena, item_id: str):
    wall = build_directional_wall()
    wall.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    prop = place_wall_prop(item_id, wall.uuid)
    assert get_map().get_object_position(prop.uuid) == (4, 3, 0)
    assert prop.to_item_presentation_state().supported_by_uuid == wall.uuid
    assert get_map().is_walkable_for(4, 3, 0)
    wall.destroy()
    assert prop.integrity is ItemIntegrity.DESTROYED


@pytest.mark.parametrize("item_id", (
    "environment.container.chest",
    "environment.container.strongbox",
))
def test_new_kit_containers_open_loot_and_close(arena, item_id: str):
    actor = creature("Looter", (2, 2, 0))
    box = build_authored_item(item_id, uuid4())
    box.place_on_grid((3, 2, 0))
    gem = build_authored_item("treasure.moonstone", box.uuid)
    assert box.chest_inventory.add_item(gem)
    act(actor, "Open Chest")
    assert box.to_item_presentation_state().is_open
    act(actor, "Loot All")
    assert gem.uuid in actor.inventory.items and not box.chest_inventory.items
    act(actor, "Close Chest")
    assert not box.to_item_presentation_state().is_open


def test_kit_well_draws_water_and_kit_alias_variants_build(arena):
    actor = creature("Water carrier", (2, 2, 0))
    well = build_authored_item("environment.furniture.well", uuid4())
    well.place_on_grid((3, 2, 0))
    assert actor.loot_item(build_waterskin(actor.uuid))
    act(actor, "Work Pump", target=well)
    assert [item.item_id for item in actor.inventory.items.values()] == ["gear.waterskin.full"]
    well.destroy()
    assert row(actor, "Work Pump") is None
    for item_id, look in (
        ("environment.furniture.bar_counter", "bar"),
        ("environment.furniture.wooden_bench", "bench"),
        ("environment.furniture.wooden_chair", "chair"),
        ("environment.furniture.writing_desk", "desk"),
        ("environment.furniture.hide_drying_rack", "hide_frame"),
        ("environment.furniture.feed_trough", "manger"),
        ("environment.furniture.clay_oven", "oven"),
        ("environment.furniture.bucket", "pail"),
        ("environment.furniture.sack_bundles", "sacks"),
        ("environment.furniture.storage_shelving", "shelf"),
        ("environment.furniture.work_stool", "stool"),
        ("environment.furniture.timber_pile", "woodpile"),
    ):
        built = build_authored_item(item_id, uuid4(),
            variant=ItemVisualVariantParameters(visual_variant_id=look))
        assert built.visual_variant_id == look
