"""Client-requested remnants and mounts use ordinary content actions and damage."""

from uuid import uuid4

import pytest

from dnd.actions_functional import execute_use_action
from dnd.content.items.environment_item_builders import build_arcane_device, build_directional_wall
from dnd.content.items.mounted_props import place_wall_prop
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.creature_types import DamageType
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.types.world import CardinalDirection
from tests.engine.support import get_hp, set_hp
from tests.engine.test_triskelion_hazards_and_traps import arena
from tests.manual.test_131_inventory_use_actions_legacy_contract import create_caster

__all__ = ["arena"]


def test_dispenser_heals_until_damage_leaves_an_unusable_remnant(arena):
    actor = create_caster((2, 2, 0), arcana_proficient=True)
    device = build_arcane_device(actor.uuid)
    device.place_on_grid((3, 2, 0))
    set_hp(actor, 50)
    actor.update_entity_senses()
    result = execute_use_action(actor, device.uuid, "Activate Device")
    assert result is not None and not result.canceled
    assert get_hp(actor) == 55
    assert device.is_targetable and device.get_hp() == 27
    device.receive_damage(26, DamageType.BLUDGEONING, actor.uuid)
    assert device.is_active and device.get_hp() == 1
    device.receive_damage(1, DamageType.BLUDGEONING, actor.uuid)
    assert device.integrity is ItemIntegrity.DESTROYED
    assert get_map().get_object_position(device.uuid) == (3, 2, 0)
    assert not any(row.source_item_uuid == device.uuid
                   for row in actor.get_available_actions().all_actions)
    with pytest.raises(ValueError, match="not found on item"):
        execute_use_action(actor, device.uuid, "Activate Device")
    assert get_hp(actor) == 55


@pytest.mark.parametrize("break_parent", (False, True))
def test_captured_wall_banner_is_passable_and_breaks_with_its_parent_or_direct_damage(arena, break_parent):
    wall = build_directional_wall()
    wall.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    banner = place_wall_prop("environment.furniture.captured_wall_banner", wall.uuid)
    assert banner.supported_by_uuid == wall.uuid
    assert get_map().get_object_position(banner.uuid) == (4, 3, 0)
    assert get_map().is_walkable_for(4, 3, 0)
    assert not banner.get_world_placement_spec().occupies_bands
    target = wall if break_parent else banner
    target.receive_damage(target.get_hp(), DamageType.SLASHING, uuid4())
    assert banner.integrity is ItemIntegrity.DESTROYED
    assert get_map().get_object_position(banner.uuid) == (4, 3, 0)
    assert get_map().is_walkable_for(4, 3, 0)
    standing = build_world_prop("environment.furniture.tall_red_banner")
    standing.place_on_grid((6, 3, 0))
    assert not get_map().is_walkable_for(6, 3, 0)
