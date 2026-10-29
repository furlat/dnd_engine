"""SRD monster trait and factory parity tests."""

from collections.abc import Iterable
from uuid import uuid4

from dnd.actions import Attack, AttackEvent
from dnd.content_system.creature_materialization import materialize_creature
from dnd.core.base_actions import ActionEvent
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition
from dnd.core.base_object import BaseObject
from dnd.core.dice import fixed_dice_faces
from dnd.core.equipment_types import WeaponSlot
from dnd.core.events import (
    DamageRollResultEvent,
    EventPhase,
    EventQueue,
    EventType,
    RollModificationOperation,
)
from dnd.core.gridmap import GridMap, get_map
from dnd.core.creature_types import DamageType
from dnd.core.modifiers import AdvantageStatus
from dnd.core.content.materialization import (
    CreatureDeploymentRole,
    CreaturePossessionMode,
)
from dnd.core.values import ModifiableValue, ValueRead, read_value, parts
from dnd.entity import Entity
from dnd.game import Game
from dnd.monsters.srd_roster import (
    SRD_CREATURE_DECLARATIONS_BY_ID,
    SRD_CREATURE_RECIPES_BY_ID,
)


_srd_game: Game | None = None


def reset_srd_trait_state(width: int = 12, height: int = 12) -> None:
    """Clear global engine registries for isolated SRD trait tests."""
    global _srd_game
    EventQueue.reset()
    EventQueue.set_combat_log_callback(None)
    BaseObject._registry.clear()
    BaseBlock._registry.clear()
    BaseCondition._registry.clear()
    ModifiableValue._registry.clear()
    Entity._entity_registry.clear()
    GridMap.reset()
    get_map().create_rectangle(0, 0, width, height, z=0)
    _srd_game = Game()


def registered_action_names(entity: Entity) -> set[str]:
    """Return registered action template names."""
    return {action.name or "" for action in entity.registered_actions}


def assert_conditions(entity: Entity, names: Iterable[str]) -> None:
    """Assert that feature-marker conditions are active on an entity."""
    for name in names:
        assert name in entity.active_conditions


def latest_damage_roll_result() -> DamageRollResultEvent:
    """Return the latest completed damage-roll event."""
    return next(
        event
        for event in reversed(
            EventQueue.get_events_by_type(EventType.DAMAGE_ROLL_RESULT)
        )
        if (
            isinstance(event, DamageRollResultEvent)
            and event.phase is EventPhase.COMPLETION
        )
    )


def _materialize_srd_fixture(
    creature_id: str,
    *,
    position: tuple[int, int],
    faction: str,
) -> Entity:
    declaration = SRD_CREATURE_DECLARATIONS_BY_ID[creature_id]
    role_suffix = f"{creature_id}_{position[0]}_{position[1]}"
    entity = materialize_creature(
        SRD_CREATURE_RECIPES_BY_ID[creature_id],
        runtime_entity_uuid=uuid4(),
        display_name=declaration.descriptor.display_name,
        faction=faction,
        position=position,
        deployment_role=CreatureDeploymentRole(
            role_id=f"tests.srd_traits.{role_suffix}",
        ),
        possession_mode=CreaturePossessionMode.INCLUDE_DEFAULT_POSSESSIONS,
    )
    if _srd_game is None:
        raise RuntimeError("reset_srd_trait_state must precede materialization")
    entity.compose_entity()
    _srd_game.deploy_entity(entity, position)
    return entity


def test_factory_trait_packages_are_installed() -> None:
    """Factories should install the trait package advertised by their SRD row."""
    expected_conditions = {
        "cultist": {"Dark Devotion"},
        "tribal_warrior": {"Pack Tactics"},
        "kobold": {"Pack Tactics", "Sunlight Sensitivity"},
        "zombie": {"Undead Fortitude"},
        "wolf": {"Keen Hearing and Smell", "Pack Tactics", "Bite Prone Rider"},
        "thug": {"Pack Tactics"},
        "hobgoblin": {"Martial Advantage"},
        "spy": {"Sneak Attack"},
        "bugbear": {"Brute", "Surprise Attack"},
        "dire_wolf": {"Keen Hearing and Smell", "Pack Tactics", "Bite Prone Rider"},
        "ghoul": {"Ghoul Claws Paralysis"},
        "gnoll": {"Rampage"},
        "bandit_captain": {"Parry"},
        "cult_fanatic": {"Dark Devotion"},
        "knight": {"Brave", "Parry"},
        "ogre_zombie": {"Undead Fortitude"},
    }
    expected_actions = {
        "scout": {"Multiattack: 2 x main hand", "Multiattack: 2 x ranged"},
        "thug": {"Multiattack: 2 x main hand"},
        "orc": {"Aggressive"},
        "gnoll": {"Bite"},
        "spy": {"Cunning Action: Dash", "Cunning Action: Disengage", "Cunning Action: Hide", "Multiattack: 2 x main hand"},
        "berserker": {"Reckless"},
        "bandit_captain": {"Multiattack: 2 x main hand, 1 x off hand", "Multiattack: 2 x ranged"},
        "cult_fanatic": {"Multiattack: 2 x main hand"},
        "priest": {"Divine Eminence"},
        "knight": {"Leadership", "Multiattack: 2 x main hand"},
        "veteran": {"Multiattack: 2 x main hand, 1 x off hand", "Multiattack: 2 x ranged"},
    }

    for monster_id, condition_names in expected_conditions.items():
        reset_srd_trait_state()
        monster = _materialize_srd_fixture(monster_id, position=(2, 2, 0), faction="monsters")
        assert_conditions(monster, condition_names)

    for monster_id, action_names in expected_actions.items():
        reset_srd_trait_state()
        monster = _materialize_srd_fixture(monster_id, position=(2, 2, 0), faction="monsters")
        assert action_names <= registered_action_names(monster)


def test_gnoll_keeps_shield_and_gets_natural_bite_action() -> None:
    """Gnoll Bite should be a natural attack, not an off-hand weapon hack."""
    reset_srd_trait_state()
    gnoll = _materialize_srd_fixture("gnoll", position=(1, 1, 0), faction="monsters")
    target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    offhand = gnoll.equipment._get_weapon_by_slot(WeaponSlot.MELEE_OFF)
    assert offhand is not None
    assert offhand.name == "Shield"
    assert "Bite" in registered_action_names(gnoll)

    bite = gnoll.get_action_template("Bite")
    assert bite is not None
    with fixed_dice_faces(15, 1):
        event = bite.instantiate(target_entity_uuid=target.uuid).apply()

    assert isinstance(event, AttackEvent)
    assert event.weapon_name == "Bite"
    assert event.damage_rolls is not None


def test_natural_bite_discloses_natural_attack_outcome_profile() -> None:
    """Natural attacks should not inherit the equipped weapon's AI profile."""
    reset_srd_trait_state()
    gnoll = _materialize_srd_fixture("gnoll", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    bite = gnoll.get_action_template("Bite")
    assert bite is not None
    profile = bite.get_outcome_profile()

    assert profile is not None
    assert profile.effect_id == "natural_attack.bite"
    assert len(profile.damage_rolls) == 1
    assert profile.damage_rolls[0].dice_count == 1
    assert profile.damage_rolls[0].die_size == 4
    assert profile.damage_rolls[0].damage_type == DamageType.PIERCING.value
    assert gnoll.equipment._get_weapon_by_slot(WeaponSlot.MELEE_MAIN) is not None


def test_pack_tactics_sunlight_and_keen_senses_use_contextual_values() -> None:
    """Contextual SRD advantage traits should participate in value evaluation."""
    reset_srd_trait_state()
    kobold = _materialize_srd_fixture("kobold", position=(1, 1, 0), faction="monsters")
    ally = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="monsters")
    target = _materialize_srd_fixture("commoner", position=(3, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    attack_bonus = kobold.attack_bonus(WeaponSlot.MELEE_MAIN, target.uuid)
    assert attack_bonus.advantage == AdvantageStatus.ADVANTAGE

    def attack_in(entity, context):
        value, _ = entity.weapon_attack_value(ValueRead(entity.uuid, target.uuid), WeaponSlot.MELEE_MAIN)
        return read_value(value, ValueRead(entity.uuid, target.uuid, context))

    assert attack_in(ally, {"sunlight": True}).advantage == AdvantageStatus.NONE
    assert attack_in(kobold, {"sunlight": True}).advantage == AdvantageStatus.NONE

    wolf = _materialize_srd_fixture("wolf", position=(5, 5, 0), faction="monsters")
    perception = read_value(parts(wolf.skill_set.perception.skill_bonus), ValueRead(wolf.uuid, context={"sense": "hearing"}))
    assert perception.advantage == AdvantageStatus.ADVANTAGE


def test_uniform_multiattack_discloses_repeated_attack_profile() -> None:
    """Uniform Multiattack rows should advertise their repeated applications."""
    reset_srd_trait_state()
    scout = _materialize_srd_fixture("scout", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(6, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=60)

    longbow = next(
        row
        for row in scout.get_available_actions().entity_actions
        if row.template_name == "Multiattack: 2 x ranged"
    )

    assert longbow.display_name == "Multiattack: 2 × Longbow"
    assert longbow.outcome_profile is not None
    assert longbow.outcome_profile.effect_id == "multiattack.multiattack_2_x_ranged"
    assert longbow.outcome_profile.applications == 2
    assert longbow.outcome_profile.damage_rolls[0].die_size == 8
    assert longbow.outcome_profile.damage_rolls[0].damage_type == DamageType.PIERCING.value


def test_off_hand_multiattack_children_use_parent_cost_after_bonus_is_spent() -> None:
    """Stat-block off-hand attacks are not player two-weapon bonus actions."""
    for monster_id, action_name in (
        ("bandit_captain", "Multiattack: 2 x main hand, 1 x off hand"),
        ("veteran", "Multiattack: 2 x main hand, 1 x off hand"),
    ):
        reset_srd_trait_state()
        actor = _materialize_srd_fixture(
            monster_id,
            position=(1, 1, 0),
            faction="monsters",
        )
        target = _materialize_srd_fixture(
            "commoner",
            position=(2, 1, 0),
            faction="heroes",
        )
        Entity.update_all_entities_senses(max_distance=30)
        actor.action_economy.consume(
            "bonus_actions",
            1,
            "Pre-spent bonus action",
        )
        bonus_actions_before = (
            actor.action_economy.bonus_actions.normalized_score
        )

        multiattack = actor.get_action_template(action_name)
        assert multiattack is not None
        with fixed_dice_faces(1, 1, 1):
            result = multiattack.instantiate(
                target_entity_uuid=target.uuid,
            ).apply()

        assert result is not None and not result.canceled
        completed_attacks = [
            event
            for event in EventQueue.get_events_by_type(EventType.ATTACK)
            if event.phase == EventPhase.COMPLETION
        ]
        assert len(completed_attacks) == 3
        assert [
            event.weapon_slot
            for event in completed_attacks
            if isinstance(event, AttackEvent)
        ] == [
            WeaponSlot.MELEE_MAIN,
            WeaponSlot.MELEE_MAIN,
            WeaponSlot.MELEE_OFF,
        ]
        assert (
            actor.action_economy.bonus_actions.normalized_score
            == bonus_actions_before
            == 0
        )


def test_actor_known_bonus_damage_reaches_attack_outcome_profiles() -> None:
    """Always-on or active actor-owned bonus dice should be visible to policy."""
    reset_srd_trait_state()
    bugbear = _materialize_srd_fixture("bugbear", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    bugbear_attack = next(
        row
        for row in bugbear.get_available_actions().entity_actions
        if row.weapon_name == "Morningstar"
    )

    assert bugbear_attack.outcome_profile is not None
    assert [roll.die_size for roll in bugbear_attack.outcome_profile.damage_rolls].count(8) == 2
    assert bugbear_attack.outcome_profile.damage_rolls[-1].flat_bonus == 0
    assert bugbear_attack.outcome_profile.damage_rolls[-1].damage_type == DamageType.PIERCING.value

    reset_srd_trait_state()
    priest = _materialize_srd_fixture("priest", position=(1, 1, 0), faction="monsters")
    _foe = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)
    divine = priest.get_action_template("Divine Eminence")
    assert divine is not None

    divine.instantiate().apply()
    priest_attack = next(
        row
        for row in priest.get_available_actions().entity_actions
        if row.weapon_name == "Mace"
    )

    assert priest_attack.outcome_profile is not None
    assert any(
        roll.dice_count == 3
        and roll.die_size == 6
        and roll.damage_type == DamageType.RADIANT.value
        for roll in priest_attack.outcome_profile.damage_rolls
    )


def test_undead_fortitude_survives_non_radiant_lethal_damage_only() -> None:
    """Undead Fortitude should cap qualifying lethal damage at 1 HP."""
    reset_srd_trait_state()
    zombie = _materialize_srd_fixture("zombie", position=(1, 1, 0), faction="monsters")
    zombie._set_normal_hp(1)

    with fixed_dice_faces(20):
        dealt = zombie.receive_damage(1, DamageType.BLUDGEONING, source_entity_uuid=zombie.uuid)

    assert dealt == 0
    assert zombie.get_hp() == 1

    reset_srd_trait_state()
    radiant_zombie = _materialize_srd_fixture("zombie", position=(1, 1, 0), faction="monsters")
    radiant_zombie._set_normal_hp(1)

    radiant_zombie.receive_damage(1, DamageType.RADIANT, source_entity_uuid=radiant_zombie.uuid)

    assert radiant_zombie.get_hp() <= 0


def test_wolf_bite_and_ghoul_claws_apply_failed_save_riders() -> None:
    """Named hit riders should fire through attack events and saving throws."""
    reset_srd_trait_state()
    wolf = _materialize_srd_fixture("wolf", position=(1, 1, 0), faction="monsters")
    target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    wolf_bite = next(row for row in wolf.get_available_actions().entity_actions if row.weapon_name == "Bite")
    assert wolf_bite.target_effect_profile is not None
    assert wolf_bite.target_effect_profile.semantic_id == "attack.hit_rider.prone"
    assert wolf_bite.target_effect_profile.branches[0].save_dc == 11
    assert wolf_bite.target_effect_profile.branches[0].condition_semantic_keys == frozenset({"dnd.conditions.Prone"})

    with fixed_dice_faces(15, 1, 1, 1):
        Attack(source_entity_uuid=wolf.uuid, target_entity_uuid=target.uuid, weapon_slot=WeaponSlot.MELEE_MAIN).apply()

    assert "Prone" in target.active_conditions

    reset_srd_trait_state()
    ghoul = _materialize_srd_fixture("ghoul", position=(1, 1, 0), faction="monsters")
    victim = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    claws = next(row for row in ghoul.get_available_actions().entity_actions if row.weapon_name == "Claws")
    assert claws.target_effect_profile is not None
    assert claws.target_effect_profile.semantic_id == "attack.hit_rider.ghoul_paralysis"
    assert claws.target_effect_profile.branches[0].excluded_creature_types == frozenset({"undead"})
    assert claws.target_effect_profile.branches[0].condition_semantic_keys == frozenset({
        "dnd.monsters.traits.GhoulParalysisEffect",
        "dnd.conditions.Paralyzed",
    })

    with fixed_dice_faces(15, 1, 1, 1):
        Attack(source_entity_uuid=ghoul.uuid, target_entity_uuid=victim.uuid, weapon_slot=WeaponSlot.MELEE_MAIN).apply()

    assert "Ghoul Paralysis" in victim.active_conditions
    assert "Paralyzed" in victim.active_conditions


def test_large_srd_monster_size_damage_has_explicit_bonus() -> None:
    """Large SRD attackers should roll size damage without nullable bonuses."""
    reset_srd_trait_state()
    ogre_zombie = _materialize_srd_fixture("ogre_zombie", position=(1, 1, 0), faction="monsters")
    target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    with fixed_dice_faces(15, 1, 1, 1):
        event = Attack(source_entity_uuid=ogre_zombie.uuid, target_entity_uuid=target.uuid, weapon_slot=WeaponSlot.MELEE_MAIN).apply()

    assert event is not None
    assert event.damage_rolls is not None
    assert len(event.damage_rolls) == 2
    assert all(damage.damage_bonus is not None for damage in event.damages or [])


def test_brute_surprise_attack_and_martial_advantage_add_damage_dice() -> None:
    """Bonus-damage traits should inject extra damage rolls only when eligible."""
    reset_srd_trait_state()
    bugbear = _materialize_srd_fixture("bugbear", position=(1, 1, 0), faction="monsters")
    target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)
    target.senses.entities.pop(bugbear.uuid, None)

    with fixed_dice_faces(15, 1, 1, 1, 1):
        event = Attack(source_entity_uuid=bugbear.uuid, target_entity_uuid=target.uuid, weapon_slot=WeaponSlot.MELEE_MAIN).apply()

    assert event is not None
    assert event.damage_rolls is not None
    assert len(event.damage_rolls) == 3
    assert all(damage.damage_bonus is not None for damage in event.damages or [])
    bugbear_damage = latest_damage_roll_result()
    assert len(bugbear_damage.damage_packets) == 3
    assert all(
        modification.operation is RollModificationOperation.APPEND
        for modification in bugbear_damage.roll_modifications
    )

    reset_srd_trait_state()
    hobgoblin = _materialize_srd_fixture("hobgoblin", position=(1, 1, 0), faction="monsters")
    ally = _materialize_srd_fixture("commoner", position=(2, 2, 0), faction="monsters")
    foe = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)
    assert ally.get_hp() > 0

    with fixed_dice_faces(15, 1, 1, 1):
        event = Attack(source_entity_uuid=hobgoblin.uuid, target_entity_uuid=foe.uuid, weapon_slot=WeaponSlot.MELEE_MAIN).apply()

    assert event is not None
    assert event.damage_rolls is not None
    assert len(event.damage_rolls) == 2
    assert all(damage.damage_bonus is not None for damage in event.damages or [])
    hobgoblin_damage = latest_damage_roll_result()
    assert len(hobgoblin_damage.damage_packets) == 2
    assert hobgoblin_damage.roll_modifications[-1].operation is (
        RollModificationOperation.APPEND
    )


def test_active_monster_actions_apply_their_marker_conditions() -> None:
    """Resource/actions traits should execute through normal action templates."""
    reset_srd_trait_state()
    priest = _materialize_srd_fixture("priest", position=(1, 1, 0), faction="monsters")
    action = priest.get_action_template("Divine Eminence")
    assert action is not None
    setup = action.get_self_setup_profile()
    assert setup is not None
    assert setup.semantic_id == "setup.divine_eminence"
    assert setup.increases_weapon_damage is True
    slot_level = priest.get_lowest_spell_slot(1)
    assert slot_level is not None
    slot_value = getattr(priest.action_economy, f"spell_slot_{slot_level}")
    slots_before = slot_value.normalized_score
    bonus_actions_before = priest.action_economy.bonus_actions.normalized_score

    event = action.instantiate().apply()

    assert isinstance(event, ActionEvent)
    assert [
        (cost.cost_type, cost.cost)
        for cost in event.costs
    ] == [
        ("bonus_actions", 1),
        (f"spell_slot_{slot_level}", 1),
    ]
    assert slot_value.normalized_score == slots_before - 1
    assert (
        priest.action_economy.bonus_actions.normalized_score
        == bonus_actions_before - 1
    )
    assert "Divine Eminence Active" in priest.active_conditions

    reset_srd_trait_state()
    knight = _materialize_srd_fixture("knight", position=(1, 1, 0), faction="monsters")
    leadership = knight.get_action_template("Leadership")
    assert leadership is not None
    setup = leadership.get_self_setup_profile()
    assert setup is not None
    assert setup.semantic_id == "support.leadership"
    assert setup.maximum_duration_rounds == 10

    event = leadership.instantiate().apply()

    assert event is not None
    assert any(
        condition.name == "Leadership Aura"
        for condition in get_map().get_spatial_conditions()
    )
    assert knight.action_economy.get_resource_current("leadership") == 0
