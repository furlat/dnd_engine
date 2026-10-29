"""Repeated gameplay releases disposable values while live owners stay registered."""

from uuid import uuid4

from dnd.actions_functional import execute_available_action, get_available_actions
from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.core.base_block import BaseBlock
from dnd.core.base_object import BaseObject
from dnd.core.creature_types import DamageType
from dnd.core.dice import AttackOutcome, fixed_dice_faces
from dnd.core.events import Damage, Healing
from dnd.core.values import ModifiableValue, parts
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.necromancy import FalseLife
from tests.engine.test_condition_lifecycle import EngineBookModifierCondition, configured_entity, reset_condition_state
from tests.engine.test_held_door import game, occupied_door
from tests.manual.spell_regression_support import create_spell_regression_actor, reset_spell_regression_arena


def test_discarded_door_and_chest_choices_release_actions_but_remain_executable(game):
    door, actor = occupied_door(game)
    chest = build_storage_chest("Nearby chest", include_loot_all_action=False)
    chest.place_on_grid((3, 2, 0))
    actor.update_entity_senses()
    get_available_actions(actor)
    registered = set(BaseObject._registry)
    for _ in range(12):
        menu = get_available_actions(actor)
        assert any(row.source_item_uuid == chest.uuid for row in menu.all_actions)
        assert set(BaseObject._registry) == registered
    row = next(row for row in menu.all_actions if row.source_item_uuid == door.uuid)
    result = execute_available_action(actor, row, row.valid_targets[0])
    assert result is not None and not result.canceled
    assert not door.is_open
    assert BaseBlock.get(door.uuid) is door
    assert BaseBlock.get(chest.uuid) is chest


def test_condition_and_turn_cost_repeats_release_only_their_owned_modifiers():
    reset_condition_state()
    actor = configured_entity("Modifier owner")
    baseline = set(BaseObject._registry)
    bonus = actor.proficiency_bonus.normalized_score
    for _ in range(8):
        condition = EngineBookModifierCondition(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid,
            target_value_uuid=actor.proficiency_bonus.uuid, bonus=5)
        actor.add_condition(condition)
        identities = tuple(identity for group in condition.modifers_uuids.values() for identity in group)
        assert actor.proficiency_bonus.normalized_score == bonus + 5
        assert all(BaseObject.get(identity) is not None for identity in identities)
        actor.action_economy.consume("actions", 1)
        actor.action_economy.consume("bonus_actions", 1)
        actor.action_economy.consume("reactions", 1)
        actor.remove_condition(condition.name)
        actor.action_economy.reset_all_costs()
        assert actor.proficiency_bonus.normalized_score == bonus
        assert all(BaseObject.get(identity) is None for identity in identities)
        assert set(BaseObject._registry) == baseline
    assert ModifiableValue.get(actor.proficiency_bonus.uuid) is actor.proficiency_bonus
    reset_engine_runtime()


def test_packets_keep_live_bonus_values_without_acquiring_registry_ownership():
    reset_engine_runtime()
    source = uuid4()
    bonus = ModifiableValue(source_entity_uuid=source, base=2)
    baseline = set(BaseObject._registry)
    for _ in range(12):
        damage = Damage(source_entity_uuid=source, damage_dice=6, dice_numbers=1,
            damage_bonus=parts(bonus), damage_type=DamageType.FIRE)
        healing = Healing(source_entity_uuid=source, healing_dice=6, dice_numbers=1,
            healing_bonus=parts(bonus))
        with fixed_dice_faces(3, 4):
            assert damage.get_dice(AttackOutcome.HIT).roll.total == 5
            assert healing.get_dice().roll.total == 6
        assert set(BaseObject._registry) == baseline
        assert ModifiableValue.get(bonus.uuid) is bonus
    reset_engine_runtime()


def test_false_life_repeats_do_not_retain_temporary_bonus_values():
    reset_spell_regression_arena(4, 4)
    actor = create_spell_regression_actor("Caster", (1, 1, 0), "heroes", spell_slots={1: 1})
    baseline = set(ModifiableValue._registry)
    for _ in range(8):
        with fixed_dice_faces(3):
            result = FalseLife(source_entity_uuid=actor.uuid, use_register=False).apply()
        assert result is not None and not result.canceled
        assert actor.health.temporary_hit_points.normalized_score == 7
        actor.action_economy.reset_all_costs()
        actor.action_economy.reset_spell_slot_costs()
        assert set(ModifiableValue._registry) == baseline
    reset_engine_runtime()
