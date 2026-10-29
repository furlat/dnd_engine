"""Attack-local penalties affect the roll without retaining modifier owners."""

import pytest

from dnd.actions import Attack
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.core.base_object import BaseObject
from dnd.core.dice import AttackOutcome, fixed_dice_faces
from dnd.core.equipment_types import WeaponSlot
from dnd.core.gridmap import get_map
from dnd.core.modifiers import AdvantageModifier, AdvantageStatus
from dnd.entity import Entity
from dnd.spells.evocation import FireBolt, ShockingGrasp
from dnd.spells.transmutation import Disintegrate
from tests.engine.test_combat_actions import (
    create_goblin, create_goblin_archer, create_skeleton, reset_core_action_state,
)
from tests.manual.test_14_spell_families import create_spell_family_actor, reset_spell_family_state
from tests.manual.spell_regression_support import force_save_result


def registered_advantages():
    return {identity for identity, value in BaseObject._registry.items()
        if isinstance(value, AdvantageModifier)}


@pytest.mark.parametrize("target_distance,threatened", [(17, False), (10, True), (17, True)])
def test_repeated_ranged_attacks_preserve_disadvantage_without_retaining_penalties(target_distance, threatened):
    reset_core_action_state()
    get_map().create_rectangle(0, 0, 30, 10, z=0)
    archer = create_goblin_archer(name="Archer", position=(2, 2, 0), faction="heroes")
    target = create_skeleton(name="Target", position=(2 + target_distance, 2, 0), faction="monsters")
    if threatened:
        create_goblin(name="Adjacent foe", position=(2, 3, 0), faction="monsters")
    Entity.update_all_entities_senses(max_distance=30)
    registered = registered_advantages()
    hp = target.get_hp()
    for round_number in range(1, 5):
        archer.on_turn_start(round_number=round_number)
        with fixed_dice_faces(19, 1):
            event = Attack(source_entity_uuid=archer.uuid, target_entity_uuid=target.uuid,
                weapon_slot=WeaponSlot.RANGED_MAIN).apply()
        assert event is not None and not event.canceled
        assert event.is_long_range is (target_distance > 16)
        assert event.is_threatened is threatened
        assert event.dice_roll.results == [19, 1]
        assert event.dice_roll.advantage_status is AdvantageStatus.DISADVANTAGE
        assert event.attack_outcome is AttackOutcome.CRIT_MISS
        assert target.get_hp() == hp
        archer.on_turn_end()
        assert registered_advantages() == registered


def test_repeated_threatened_spell_attacks_preserve_disadvantage_without_retaining_penalties():
    reset_spell_family_state()
    caster = create_spell_family_actor("Mage", (2, 2, 0), "heroes")
    target = create_spell_family_actor("Adjacent foe", (2, 3, 0), "monsters")
    Entity.update_all_entities_senses(max_distance=30)
    registered = registered_advantages()
    hp = target.get_hp()
    for round_number in range(1, 5):
        caster.on_turn_start(round_number=round_number)
        with fixed_dice_faces(19, 1):
            event = FireBolt(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid).apply()
        assert event is not None and not event.canceled
        assert event.is_threatened
        assert event.dice_roll.results == [19, 1]
        assert event.dice_roll.advantage_status is AdvantageStatus.DISADVANTAGE
        assert event.attack_outcome is AttackOutcome.CRIT_MISS
        assert target.get_hp() == hp
        caster.on_turn_end()
        assert registered_advantages() == registered


def test_repeated_metal_armor_spell_attacks_keep_advantage_without_retaining_rows():
    reset_spell_family_state()
    caster = create_spell_family_actor("Mage", (2, 2, 0), "heroes")
    target = create_spell_family_actor("Armored foe", (2, 3, 0), "monsters", hp_dice=50)
    target.equipment.equip(build_authored_item("armor.chain_mail", target.uuid))
    Entity.update_all_entities_senses(max_distance=30)
    registered = registered_advantages()
    for round_number in range(1, 5):
        caster.on_turn_start(round_number=round_number)
        target.on_turn_start(round_number=round_number)
        hp = target.get_hp()
        with fixed_dice_faces(19, 1, 4):
            event = ShockingGrasp(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid).apply()
        assert event is not None and not event.canceled
        assert event.dice_roll.results == [19, 1]
        assert event.dice_roll.advantage_status is AdvantageStatus.ADVANTAGE
        assert event.attack_outcome is AttackOutcome.HIT
        assert target.get_hp() < hp
        assert target.action_economy.reactions.normalized_score == 0
        assert registered_advantages() == registered
        caster.on_turn_end()
        target.on_turn_end()


def test_repeated_disintegrate_keeps_flat_damage_without_registering_read_rows():
    reset_spell_family_state()
    caster = create_spell_family_actor("Mage", (2, 2, 0), "heroes", spell_slots={6: 3})
    target = create_spell_family_actor("Durable foe", (7, 2, 0), "monsters", hp_dice=50)
    force_save_result(target, "dexterity", succeeds=False)
    Entity.update_all_entities_senses(max_distance=30)
    for round_number in range(1, 4):
        caster.on_turn_start(round_number=round_number)
        hp = target.get_hp()
        with fixed_dice_faces(10, *([4] * 10)):
            event = Disintegrate(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid,
                cast_at_level=6).apply()
        assert event is not None and not event.canceled
        assert event.total_damage == hp - target.get_hp() == 80
        assert all(value.name != "Disintegrate flat damage" for value in BaseObject._registry.values())
        caster.on_turn_end()
