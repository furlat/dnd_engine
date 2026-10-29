"""Repeated contextual reads preserve rules without retaining their scalar results."""

import pytest

from dnd.conditions import Charmed, Frightened, Invisible, Underwater
from dnd.core.base_object import BaseObject
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.modifiers import AdvantageStatus, AutoHitStatus
from dnd.core.values import ValueRead, outgoing_of, parts, read_value
from dnd.entity import Entity
from dnd.spells.illusion import WeirdEffect
from dnd.spells.enchantment import HideousLaughterEffect
from dnd.spells.necromancy import InactionCurseEffect
from tests.engine.test_residue_fear import actor, game, pool, walk


def owned_modifiers(condition):
    return {identity for identities in condition.modifers_uuids.values() for identity in identities}


@pytest.mark.parametrize("condition_type,kwargs,speed", [
    (Frightened, {}, 0),
    (WeirdEffect, {"spell_dc": 15}, 30),
])
def test_repeated_fear_reads_keep_one_live_condition_and_no_result_owners(
    game, condition_type, kwargs, speed,
):
    frightener = actor(game, (1, 1, 0), faction="foes")
    victim = actor(game, (2, 1, 0))
    Entity.update_all_entities_senses()
    condition = condition_type(source_entity_uuid=frightener.uuid,
        target_entity_uuid=victim.uuid, **kwargs)
    victim.add_condition(condition)
    installed = owned_modifiers(condition)
    assert installed

    for hidden in (False, True, False):
        frightener.set_invisible(hidden)
        Entity.update_all_entities_senses()
        registered = set(BaseObject._registry)
        expected = AdvantageStatus.NONE if hidden else AdvantageStatus.DISADVANTAGE
        for _ in range(32):
            assert victim.equipment.attack_bonus.advantage is expected
            assert read_value(parts(victim.skill_set.athletics.skill_bonus),
                ValueRead(victim.uuid)).advantage is expected
            assert victim.action_economy.current_speed() == (30 if hidden else speed)
            assert set(BaseObject._registry) == registered
        assert installed <= registered
        assert condition.uuid in victim.active_conditions_by_uuid

    victim.remove_condition_by_uuid(condition.uuid)
    assert installed.isdisjoint(BaseObject._registry)
    assert victim.equipment.attack_bonus.advantage is AdvantageStatus.NONE
    assert victim.action_economy.current_speed() == 30


def test_repeated_residue_fear_reads_release_results_then_condition_on_exit(game):
    victim = actor(game, (0, 1, 0), movement=5)
    pool()
    with fixed_dice_faces(1):
        result = walk(victim, [(0, 1, 0), (1, 1, 0)])
    assert not result.canceled and victim.position == (1, 1, 0)
    condition = victim.active_conditions["Frightened"]
    installed = owned_modifiers(condition)
    registered = set(BaseObject._registry)
    for _ in range(32):
        assert victim.skill_set.athletics.skill_bonus.advantage is AdvantageStatus.DISADVANTAGE
        assert victim.equipment.attack_bonus.advantage is AdvantageStatus.DISADVANTAGE
        assert victim.action_economy.movement_remaining() == 0
        assert set(BaseObject._registry) == registered
    assert installed <= registered
    victim.on_turn_end()
    victim.on_turn_start(round_number=2)
    result = walk(victim, [(1, 1, 0), (0, 1, 0)])
    assert not result.canceled and victim.position == (0, 1, 0)
    assert "Frightened" not in victim.active_conditions
    assert installed.isdisjoint(BaseObject._registry)
    assert victim.skill_set.athletics.skill_bonus.advantage is AdvantageStatus.NONE


def test_charm_reads_preserve_attack_block_and_social_advantage_without_owners(game):
    charmer = actor(game, (1, 1, 0))
    victim = actor(game, (2, 1, 0), faction="foes")
    victim.add_condition(Charmed(source_entity_uuid=charmer.uuid, target_entity_uuid=victim.uuid))
    registered = set(BaseObject._registry)
    for _ in range(32):
        assert read_value(parts(victim.equipment.attack_bonus),
            ValueRead(victim.uuid, charmer.uuid)).auto_hit is AutoHitStatus.AUTOMISS
        assert charmer.skill_bonus(victim.uuid, "persuasion").advantage is AdvantageStatus.ADVANTAGE
        assert set(BaseObject._registry) == registered


def test_invisible_attack_reads_do_not_retain_results(game):
    unseen = actor(game, (1, 1, 0))
    opponent = actor(game, (2, 1, 0), faction="foes")
    unseen.add_condition(Invisible(source_entity_uuid=unseen.uuid, target_entity_uuid=unseen.uuid))
    Entity.update_all_entities_senses()
    registered = set(BaseObject._registry)
    for _ in range(32):
        assert read_value(parts(unseen.equipment.attack_bonus),
            ValueRead(unseen.uuid, opponent.uuid)).advantage is AdvantageStatus.ADVANTAGE
        assert read_value(parts(opponent.equipment.attack_bonus),
            ValueRead(opponent.uuid, unseen.uuid,
                opponent=outgoing_of(parts(unseen.equipment.ac_bonus), None))).advantage is AdvantageStatus.DISADVANTAGE
        assert set(BaseObject._registry) == registered


def test_underwater_attack_reads_do_not_retain_penalties(game):
    swimmer = actor(game, (1, 1, 0))
    swimmer.add_condition(Underwater(source_entity_uuid=swimmer.uuid, target_entity_uuid=swimmer.uuid))
    registered = set(BaseObject._registry)
    for _ in range(32):
        reading = read_value(parts(swimmer.equipment.attack_bonus), ValueRead(swimmer.uuid,
            context={"range_type": "range", "weapon_name": "longbow", "is_long_range": True}))
        assert reading.advantage is AdvantageStatus.DISADVANTAGE
        assert reading.auto_hit is AutoHitStatus.AUTOMISS
        assert set(BaseObject._registry) == registered


def test_laughter_damage_saves_release_their_temporary_advantage(game):
    caster = actor(game, (1, 1, 0))
    victim = actor(game, (2, 1, 0), faction="foes")
    condition = HideousLaughterEffect(source_entity_uuid=caster.uuid,
        target_entity_uuid=victim.uuid, spell_dc=15)
    victim.add_condition(condition)
    # The first damage also installs the ordinary turn's damage marker.
    with fixed_dice_faces(1, 1):
        victim.receive_damage(1, DamageType.FORCE, caster.uuid)
    registered = set(BaseObject._registry)
    for _ in range(8):
        with fixed_dice_faces(1, 1):
            victim.receive_damage(1, DamageType.FORCE, caster.uuid)
        assert condition.uuid in victim.active_conditions_by_uuid
        assert victim.action_economy.actions.normalized_score == 0
        assert victim.saving_throws.get_saving_throw("wisdom").bonus.advantage is AdvantageStatus.NONE
        assert set(BaseObject._registry) == registered
    with fixed_dice_faces(1, 20):
        victim.receive_damage(1, DamageType.FORCE, caster.uuid)
    assert condition.uuid not in victim.active_conditions_by_uuid
    assert victim.action_economy.actions.normalized_score == 1


@pytest.mark.parametrize("remove_during_turn", (False, True))
def test_inaction_curse_releases_each_turn_constraint(game, remove_during_turn):
    caster = actor(game, (1, 1, 0))
    victim = actor(game, (2, 1, 0), faction="foes")
    condition = InactionCurseEffect(source_entity_uuid=caster.uuid,
        target_entity_uuid=victim.uuid, caster_uuid=caster.uuid, spell_dc=15)
    victim.add_condition(condition)
    registered = set(BaseObject._registry)
    for round_number in range(1, 5):
        with fixed_dice_faces(1):
            victim.on_turn_start(round_number=round_number)
        assert victim.action_economy.actions.normalized_score == 0
        if remove_during_turn:
            victim.remove_condition_by_uuid(condition.uuid)
        else:
            victim.on_turn_end()
        assert victim.action_economy.actions.normalized_score == 1
        assert set(BaseObject._registry) <= registered
        if remove_during_turn:
            break
