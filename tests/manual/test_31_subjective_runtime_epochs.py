"""Native discovery metadata and action semantics consumed by player seats."""

import pytest

from dnd.ai.runtime.action_semantics import action_semantics_for_available_action
from dnd.ai.contracts.semantics import ActionTag, MovementKind, OutcomeKind, TopologyOperation, TruthValue, evaluate_fact_expression

from dnd.actions_functional import execute_by_index, register_spell, free_aim_target, preview_available_selection

from dnd.core.base_object import BaseObject

from dnd.core.base_actions import OutcomeResolution

from dnd.core.equipment_types import WeaponSlot
from dnd.classes.fighter import ExtraAttack
from dnd.classes.rage import FrenziedStrike

from dnd.core.aoe import Cone, Cube, Line, Sphere
from dnd.core.gridmap import get_map
from dnd.core.values import ModifiableValue
from dnd.entity import Entity
from dnd.items.environment_interactables import TrapLever
from tests.manual.authored_encounter_support import (
    assemble_authored_encounter,
    reset_authored_encounter_state,
)
from dnd.spells.abjuration import (
    Aid,
    DeathWard,
    FreedomOfMovement,
    MageArmor,
    ProtectionFromEnergy,
    ProtectionFromPoison,
    Resistance,
    Stoneskin,
)
from dnd.spells.enchantment import Sleep
from dnd.spells.illusion import Blur, GreaterInvisibility, MirrorImage
from dnd.spells.necromancy import BestowCurse, EyebiteStrike
from tests.manual.test_53_srd_monster_traits import _materialize_srd_fixture, reset_srd_trait_state

from dnd.core.navigation import has_route, route_count


@pytest.fixture(autouse=True)
def fresh_engine_runtime() -> None:
    """Each case builds its own world on an empty runtime."""
    reset_authored_encounter_state()


def test_spell_outcome_profiles_reach_choices_without_registry_growth() -> None:
    """Rule-owned stochastic profiles are pure and reach discovery rows."""
    arena = assemble_authored_encounter("line_aoe_corridor")
    mage = next(monster for monster in arena.monsters if "Mage" in monster.name)
    fire_template = next(action for action in mage.registered_actions if action.name == "Fire Bolt")
    missile_template = next(action for action in mage.registered_actions if action.name == "Magic Missile")
    root_registry_before = set(BaseObject._registry)
    value_registry_before = set(ModifiableValue._registry)

    fire_profile = fire_template.get_outcome_profile()
    missile_profile = missile_template.get_outcome_profile()

    assert set(BaseObject._registry) == root_registry_before
    assert set(ModifiableValue._registry) == value_registry_before
    assert fire_profile is not None
    assert fire_profile.resolution is OutcomeResolution.ATTACK_ROLL
    assert fire_profile.attack_bonus == mage.spell_attack_outcome_baseline().attack_bonus
    assert fire_profile.damage_rolls[0].dice_count == 2
    assert fire_profile.damage_rolls[0].die_size == 10
    assert missile_profile is not None
    assert missile_profile.resolution is OutcomeResolution.AUTOMATIC
    assert missile_profile.applications == 3

    actions = mage.get_available_actions()
    direct = actions
    direct_fire = next(row for row in direct.entity_actions if row.template_name == "Fire Bolt")
    direct_missile = next(
        row for row in direct.entity_actions if row.template_name == "Magic Missile__slot_1"
    )

    assert direct_fire.outcome_profile is not None
    assert direct_missile.outcome_profile is not None
    assert direct_fire.outcome_profile.model_dump(mode="json") == fire_profile.model_dump(mode="json")
    assert direct_missile.outcome_profile.model_dump(mode="json") == missile_profile.model_dump(mode="json")


def test_eldritch_blast_outcome_profile_reaches_discovery_metadata() -> None:
    """A Warlock's ranged fallback remains quantified after legal rows expire."""
    arena = assemble_authored_encounter("skeleton_anti_aoe_split")
    warlock = next(monster for monster in arena.monsters if "Warlock" in monster.name)
    blast_template = next(
        action
        for action in warlock.registered_actions
        if action.name == "Eldritch Blast"
    )
    expected_profile = blast_template.get_outcome_profile()
    before = warlock.get_available_actions()

    blast_row = next(
        row
        for row in before.entity_actions
        if row.template_name == "Eldritch Blast"
    )
    assert blast_row.valid_targets

    result = execute_by_index(warlock, "Eldritch Blast", 0, available=before)

    assert result is not None
    assert result.canceled is False
    assert warlock.action_economy.actions.normalized_score == 0
    after = warlock.get_available_actions()
    choices = after

    eldritch_blast = next(
        row
        for row in choices.all_actions
        if row.semantic_key.endswith("EldritchBlast")
    )
    assert blast_template.get_range().normal == 120
    assert expected_profile is not None
    assert eldritch_blast.outcome_profile is not None
    assert eldritch_blast.outcome_profile.model_dump(mode="json") == expected_profile.model_dump(mode="json")
    assert eldritch_blast.outcome_profile.resolution.value == "attack_roll"
    assert eldritch_blast.outcome_profile.damage_rolls[0].die_size == 10
    assert eldritch_blast.outcome_profile.damage_rolls[0].damage_type == "Force"


def test_execution_honest_necromancy_profiles_reach_discovery_metadata() -> None:
    """Discovery rows expose modeled necromancy damage profiles."""
    arena = assemble_authored_encounter("necrotic_anti_healing_duel")
    necromancer = next(
        monster
        for monster in arena.monsters
        if monster.name == "Validation Necromancer"
    )

    metadata = {
        row.semantic_key: row
        for row in necromancer.get_available_actions().all_actions
    }

    chill = metadata["dnd.spells.necromancy.ChillTouch"].outcome_profile
    finger = metadata["dnd.spells.necromancy.FingerOfDeath"].outcome_profile
    assert chill is not None
    assert chill.resolution.value == "attack_roll"
    assert finger is not None
    assert finger.resolution.value == "saving_throw"
    blight = metadata["dnd.spells.necromancy.Blight"].outcome_profile
    harm = metadata["dnd.spells.necromancy.Harm"].outcome_profile
    assert blight is not None
    assert blight.resolution.value == "saving_throw"
    assert blight.damage_rolls[0].dice_count >= 8
    assert blight.damage_rolls[0].die_size == 8
    assert blight.half_damage_on_save is True
    assert harm is not None
    assert harm.resolution.value == "saving_throw"
    assert harm.damage_rolls[0].dice_count == 14
    assert harm.damage_rolls[0].die_size == 6
    assert harm.half_damage_on_save is True


def test_srd_inflict_wounds_choices_expose_melee_spell_attack_profile() -> None:
    """SRD caster melee spell attacks should carry actor-baseline damage."""
    reset_srd_trait_state()
    fanatic = _materialize_srd_fixture("cult_fanatic", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    choices = fanatic.get_available_actions()
    inflict = next(row for row in choices.entity_actions if row.semantic_key == "dnd.spells.necromancy.InflictWounds")

    assert inflict.outcome_profile is not None
    assert inflict.outcome_profile.resolution.value == "attack_roll"
    assert inflict.outcome_profile.damage_rolls[0].dice_count == 3
    assert inflict.outcome_profile.damage_rolls[0].die_size == 10
    assert inflict.outcome_profile.damage_rolls[0].damage_type == "Necrotic"


def test_srd_command_choices_expose_save_control_target_effect() -> None:
    """SRD Command should disclose its save-based control branch."""
    reset_srd_trait_state()
    fanatic = _materialize_srd_fixture("cult_fanatic", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(4, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=60)

    choices = fanatic.get_available_actions()
    command = next(row for row in choices.entity_actions if row.semantic_key == "dnd.spells.enchantment.Command")
    semantics = action_semantics_for_available_action(command)

    assert semantics.semantic_id == "control.command.grovel"
    assert ActionTag.CONTROL_SOFT in semantics.tags
    assert semantics.target_effects
    assert semantics.target_effects[0].save_ability == "wisdom"
    assert semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.enchantment.CommandGrovelEffect",
        "dnd.conditions.Prone",
    })


def test_condition_lock_control_spells_expose_target_effects() -> None:
    """Disabling arena spells should reach discovery as typed target effects."""
    arena = assemble_authored_encounter("condition_lock_sanctum")
    controller = next(monster for monster in arena.monsters if "Controller" in monster.name)
    controller.update_entity_senses(max_distance=60)

    choices = controller.get_available_actions()
    hold_person = next(
        row
        for row in choices.entity_actions
        if row.semantic_key == "spell.hold_person"
    )
    fear = next(
        row
        for row in choices.position_actions
        if row.semantic_key == "spell.fear"
    )
    hypnotic_pattern = next(
        row
        for row in choices.position_actions
        if row.semantic_key == "spell.hypnotic_pattern"
    )

    hold_semantics = action_semantics_for_available_action(hold_person)
    fear_semantics = action_semantics_for_available_action(fear)
    hypnotic_semantics = action_semantics_for_available_action(hypnotic_pattern)

    assert hold_semantics.semantic_id == "control.hold_person"
    assert ActionTag.CONTROL_HARD in hold_semantics.tags
    assert hold_semantics.target_effects
    assert hold_semantics.target_effects[0].save_ability == "wisdom"
    assert hold_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.enchantment.HoldPersonEffect",
        "dnd.conditions.Paralyzed",
    })

    assert fear_semantics.semantic_id == "control.fear"
    assert ActionTag.CONTROL_SOFT in fear_semantics.tags
    assert fear_semantics.target_effects
    assert fear_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.illusion.FearEffect",
        "dnd.conditions.Frightened",
    })

    assert hypnotic_semantics.semantic_id == "control.hypnotic_pattern"
    assert ActionTag.CONTROL_HARD in hypnotic_semantics.tags
    assert hypnotic_semantics.target_effects
    assert hypnotic_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.illusion.HypnoticPatternEffect",
        "dnd.conditions.Charmed",
    })


def test_sleep_choices_expose_hp_pool_agency_denial() -> None:
    """Sleep should disclose automatic unconsciousness and undead exclusion."""
    arena = assemble_authored_encounter("condition_lock_sanctum")
    support = next(monster for monster in arena.monsters if "Support" in monster.name)
    register_spell(support, Sleep, caster_level=5)
    support.update_entity_senses(max_distance=60)

    choices = support.get_available_actions()
    sleep = next(
        row
        for row in choices.position_actions
        if row.semantic_key == "dnd.spells.enchantment.Sleep"
    )
    semantics = action_semantics_for_available_action(sleep)

    assert semantics.semantic_id == "control.sleep"
    assert ActionTag.CONTROL_HARD in semantics.tags
    assert semantics.target_effects
    sleep_effect = semantics.target_effects[0]
    assert sleep_effect.outcome_kind is OutcomeKind.GUARANTEED
    assert sleep_effect.condition_semantic_keys == frozenset({
        "dnd.spells.enchantment.SleepEffect",
    })
    assert evaluate_fact_expression(
        sleep_effect.applicability,
        {"selected_target.creature_type": "undead"},
    ) is TruthValue.FALSE


def test_condition_lock_support_spells_expose_target_buffs() -> None:
    """Support rows should disclose the concrete buff/debuff they apply."""
    arena = assemble_authored_encounter("condition_lock_sanctum")
    support = next(monster for monster in arena.monsters if "Support" in monster.name)
    support.update_entity_senses(max_distance=60)

    choices = support.get_available_actions()
    bless = next(
        row
        for row in choices.entity_actions
        if row.semantic_key == "dnd.spells.enchantment.Bless"
    )
    bane = next(
        row
        for row in choices.entity_actions
        if row.semantic_key == "dnd.spells.enchantment.Bane"
    )
    shield = next(
        row
        for row in choices.entity_actions
        if row.semantic_key == "dnd.spells.abjuration.ShieldOfFaith"
    )
    sanctuary = next(
        row
        for row in choices.entity_actions
        if row.semantic_key == "dnd.spells.abjuration.Sanctuary"
    )

    bless_semantics = action_semantics_for_available_action(bless)
    bane_semantics = action_semantics_for_available_action(bane)
    shield_semantics = action_semantics_for_available_action(shield)
    sanctuary_semantics = action_semantics_for_available_action(sanctuary)

    assert bless_semantics.semantic_id == "support.bless"
    assert ActionTag.SUPPORT_BUFF in bless_semantics.tags
    assert bless_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.enchantment.BlessEffect",
    })

    assert bane_semantics.semantic_id == "control.bane"
    assert ActionTag.CONTROL_SOFT in bane_semantics.tags
    assert bane_semantics.target_effects[0].save_ability == "charisma"
    assert bane_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.enchantment.BaneEffect",
    })

    assert shield_semantics.semantic_id == "support.shield_of_faith"
    assert shield_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.abjuration.ShieldOfFaithEffect",
    })
    assert sanctuary_semantics.semantic_id == "support.sanctuary"
    assert sanctuary_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.abjuration.SanctuaryEffect",
    })


def test_zone_and_removal_control_spells_expose_profiles() -> None:
    """Zone/removal spell rows should not collapse to generic spell damage."""
    arena = assemble_authored_encounter("condition_lock_sanctum")
    controller = next(monster for monster in arena.monsters if "Controller" in monster.name)
    controller.update_entity_senses(max_distance=80)
    controller_choices = controller.get_available_actions()
    banishment = next(
        row
        for row in controller_choices.entity_actions
        if row.semantic_key == "spell.banishment"
    )
    slow = next(
        row
        for row in controller_choices.position_actions
        if row.semantic_key == "dnd.spells.transmutation.Slow"
    )

    banishment_semantics = action_semantics_for_available_action(banishment)
    slow_semantics = action_semantics_for_available_action(slow)

    assert banishment_semantics.semantic_id == "control.banishment"
    assert ActionTag.CONTROL_HARD in banishment_semantics.tags
    assert banishment_semantics.target_effects[0].save_ability == "charisma"
    assert banishment_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.abjuration.BanishedCondition",
    })

    assert slow_semantics.semantic_id == "control.slow"
    assert ActionTag.CONTROL_SOFT in slow_semantics.tags
    assert slow_semantics.target_effects[0].save_ability == "wisdom"
    assert slow_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.transmutation.SlowedEffect",
    })

    reset_authored_encounter_state()
    zone_arena = assemble_authored_encounter("zone_control_web_gauntlet")
    mage = next(monster for monster in zone_arena.monsters if "Web Mage" in monster.name)
    mage.update_entity_senses(max_distance=80)
    zone_choices = mage.get_available_actions()
    # Free-aim regions keep their row metadata even before a selected
    # aim becomes an executable selection.
    semantics = {}
    for name, key in (
        ("Grease", "dnd.spells.conjuration.Grease"),
        ("Web", "dnd.spells.conjuration.Web"),
        ("Spike Growth", "dnd.spells.transmutation.SpikeGrowth"),
        ("Invisibility", "dnd.spells.illusion.Invisibility"),
    ):
        row = next(row for row in zone_choices.all_actions
                          if row.semantic_key == key)
        semantics[name] = action_semantics_for_available_action(row)
    grease_semantics = semantics["Grease"]
    web_semantics = semantics["Web"]
    spike_semantics = semantics["Spike Growth"]
    invisibility_semantics = semantics["Invisibility"]

    assert grease_semantics.semantic_id == "control.grease"
    assert grease_semantics.target_effects[0].condition_semantic_keys == frozenset({"dnd.conditions.Prone"})
    assert web_semantics.semantic_id == "control.web"
    assert web_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.conjuration.WebRestrained",
        "dnd.conditions.Restrained",
    })

    assert spike_semantics.semantic_id == "control.spike_growth"
    assert ActionTag.DAMAGE_AREA in spike_semantics.tags
    assert ActionTag.ZONE_PERSISTENT in spike_semantics.tags
    assert spike_semantics.topology_effects[0].operation is TopologyOperation.CREATE_HAZARD

    assert invisibility_semantics.semantic_id == "defense.invisibility"
    assert invisibility_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.conditions.InvisibilityEffect",
    })


def test_defensive_spell_profile_hooks_are_valid_contracts() -> None:
    """Defensive spells outside the starting arenas should still declare facts."""
    reset_srd_trait_state()
    caster = _materialize_srd_fixture("priest", position=(1, 1, 0), faction="monsters")
    expected = (
        (Aid, "support.aid", "dnd.spells.abjuration.AidEffect"),
        (DeathWard, "support.death_ward", "dnd.spells.abjuration.DeathWardEffect"),
        (FreedomOfMovement, "support.freedom_of_movement", "dnd.spells.abjuration.FreedomOfMovementEffect"),
        (MageArmor, "support.mage_armor", "dnd.spells.abjuration.MageArmorCondition"),
        (ProtectionFromEnergy, "support.protection_from_energy.fire", "dnd.spells.abjuration.ProtectionFromEnergyEffect"),
        (ProtectionFromPoison, "support.protection_from_poison", "dnd.spells.abjuration.ProtectionFromPoisonEffect"),
        (Resistance, "support.resistance", "dnd.spells.abjuration.ResistanceEffect"),
        (Stoneskin, "support.stoneskin", "dnd.spells.abjuration.StoneskinEffect"),
        (Blur, "defense.blur", "dnd.spells.illusion.BlurEffect"),
        (GreaterInvisibility, "defense.greater_invisibility", "dnd.conditions.GreaterInvisibilityEffect"),
        (MirrorImage, "defense.mirror_image", "dnd.spells.illusion.MirrorImageEffect"),
    )

    for spell_cls, semantic_id, condition_key in expected:
        spell = spell_cls(source_entity_uuid=caster.uuid, template=True)
        profile = spell.get_target_effect_profile()

        assert profile is not None
        assert profile.semantic_id == semantic_id
        assert condition_key in profile.branches[0].condition_semantic_keys
        assert profile.branches[0].disposition.value == "beneficial"


def test_blindness_deafness_choices_expose_save_control_target_effect() -> None:
    """Blindness/Deafness should disclose its save-based condition branch."""
    arena = assemble_authored_encounter("necrotic_anti_healing_duel")
    necromancer = next(
        monster
        for monster in arena.monsters
        if monster.name == "Validation Necromancer"
    )
    necromancer.update_entity_senses(max_distance=30)

    choices = necromancer.get_available_actions()
    blindness = next(row for row in choices.entity_actions if row.semantic_key == "dnd.spells.necromancy.BlindnessDeafness")
    semantics = action_semantics_for_available_action(blindness)

    assert semantics.semantic_id == "control.blindness_deafness.blinded"
    assert ActionTag.CONTROL_SOFT in semantics.tags
    assert semantics.target_effects
    assert semantics.target_effects[0].save_ability == "constitution"
    assert semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.necromancy.BlindnessDeafnessEffect",
        "dnd.conditions.Blinded",
    })


def test_bestow_curse_and_eyebite_strike_expose_selected_condition_branches() -> None:
    """Complex necromancy control actions should disclose the selected branch."""
    reset_srd_trait_state()
    caster = _materialize_srd_fixture("priest", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    caster.register_action(BestowCurse(
        source_entity_uuid=caster.uuid,
        template=True,
        curse_option=3,
    ))
    caster.register_action(EyebiteStrike(
        source_entity_uuid=caster.uuid,
        template=True,
        spell_dc=15,
        effect_choice="asleep",
    ))
    Entity.update_all_entities_senses(max_distance=30)

    actions = caster.get_available_actions()
    selected_curse = next(row for row in actions.entity_actions
        if any(facet.key == "form" and facet.value == "inaction" for facet in row.variant_facets))
    choices = actions
    bestow = next(row for row in choices.entity_actions
        if row.template_name == selected_curse.template_name)
    bestow_semantics = action_semantics_for_available_action(bestow)
    eyebite_profile = EyebiteStrike(
        source_entity_uuid=caster.uuid,
        template=True,
        spell_dc=15,
        effect_choice="asleep",
    ).get_target_effect_profile()

    assert bestow_semantics.semantic_id == "control.bestow_curse.option_3"
    assert bestow_semantics.target_effects
    assert bestow_semantics.target_effects[0].save_ability == "wisdom"
    assert bestow_semantics.target_effects[0].condition_semantic_keys == frozenset({
        "dnd.spells.necromancy.InactionCurseEffect",
    })

    assert eyebite_profile is not None
    assert eyebite_profile.semantic_id == "control.eyebite.asleep"
    assert eyebite_profile.branches[0].save_dc == 15
    assert eyebite_profile.branches[0].condition_semantic_keys == frozenset({
        "dnd.spells.necromancy.EyebiteAsleepEffect",
    })


def test_weapon_attack_wrappers_share_one_stochastic_profile() -> None:
    """Normal, granted, and frenzy attacks publish the same weapon outcome."""
    arena = assemble_authored_encounter("caster_crossfire")
    barbarian = arena.hero
    normal = next(
        action
        for action in barbarian.registered_actions
        if action.name == "Attack_MELEE_MAIN"
    )
    extra = ExtraAttack(
        source_entity_uuid=barbarian.uuid,
        weapon_slot=WeaponSlot.MELEE_MAIN,
        template=True,
    )
    frenzy = FrenziedStrike(
        source_entity_uuid=barbarian.uuid,
        weapon_slot=WeaponSlot.MELEE_MAIN,
        template=True,
    )
    root_registry_before = set(BaseObject._registry)
    value_registry_before = set(ModifiableValue._registry)

    normal_profile = normal.get_outcome_profile()
    extra_profile = extra.get_outcome_profile()
    frenzy_profile = frenzy.get_outcome_profile()

    assert set(BaseObject._registry) == root_registry_before
    assert set(ModifiableValue._registry) == value_registry_before
    assert normal_profile is not None
    assert extra_profile == normal_profile
    assert frenzy_profile == normal_profile


def test_environment_interaction_discovery_requires_legal_range() -> None:
    """A distant lever offers no command; its adjacent user receives typed meaning."""
    arena = assemble_authored_encounter("trap_lever_killzone")
    assert arena.environment is not None
    lever = arena.environment.trap_lever
    assert isinstance(lever, TrapLever)
    hero = arena.hero
    hero.update_entity_senses(max_distance=20)

    distant = hero.get_available_actions()
    assert all(row.source_item_uuid != lever.uuid for row in distant.all_actions)

    lever_guard = next(
        monster
        for monster in arena.monsters
        if monster.name == "Validation Lever Guard"
    )
    lever_guard.update_entity_senses(max_distance=20)
    adjacent = lever_guard.get_available_actions()
    legal_row = next(
        row
        for row in adjacent.all_actions
        if row.source_item_uuid == lever.uuid
    )

    assert legal_row.valid_targets
    assert action_semantics_for_available_action(legal_row).semantic_id == "interaction.trap.deactivate"


def test_sorcerer_choices_carry_metamagic_transforms_and_base_spell_levels() -> None:
    """Real discovery exposes transform contracts plus intrinsic spell-level inputs."""
    arena = assemble_authored_encounter("standard_skeleton_doors")
    sorcerer = arena.hero
    sorcerer.update_entity_senses(max_distance=20)

    choices = sorcerer.get_available_actions()

    quickened = next(
        row for row in choices.self_actions
        if row.semantic_key == "action.class.sorcerer.quickened_spell"
    )
    twinned = next(
        row for row in choices.self_actions
        if row.semantic_key == "action.class.sorcerer.twinned_spell"
    )
    assert action_semantics_for_available_action(quickened).capability_transformations
    assert action_semantics_for_available_action(twinned).capability_transformations
    spell_levels = {
        row.semantic_key: row.spell_level
        for row in choices.all_actions
        if row.action_category == "spell"
    }
    assert spell_levels["spell.fire_bolt"] == 0
    assert spell_levels["spell.magic_missile"] == 1
    unknown_metadata = {
        row.semantic_key
        for row in choices.all_actions
        if action_semantics_for_available_action(row).semantic_id
        == "action.unknown"
    }
    assert unknown_metadata == set()


def test_srd_natural_attack_choices_use_natural_damage_profile() -> None:
    """Natural weapon rows should carry natural damage, not equipped proxy damage."""
    reset_srd_trait_state()
    gnoll = _materialize_srd_fixture("gnoll", position=(1, 1, 0), faction="monsters")
    target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    choices = gnoll.get_available_actions()
    bite = next(row for row in choices.entity_actions if row.template_name == "Bite")

    assert target.uuid in {target.target_uuid for target in bite.valid_targets}
    assert bite.outcome_profile is not None
    assert bite.outcome_profile.effect_id == "natural_attack.bite"
    assert bite.outcome_profile.damage_rolls[0].die_size == 4
    assert bite.outcome_profile.damage_rolls[0].damage_type == "Piercing"
    semantics = action_semantics_for_available_action(bite)
    assert ActionTag.ATTACK_WEAPON in semantics.tags
    assert ActionTag.DAMAGE_SINGLE_TARGET in semantics.tags


def test_srd_attack_riders_compose_damage_and_control_semantics() -> None:
    """Hit riders should add target effects without replacing attack damage."""
    reset_srd_trait_state()
    wolf = _materialize_srd_fixture("wolf", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    choices = wolf.get_available_actions()
    bite = next(row for row in choices.entity_actions if row.weapon_name == "Bite")
    semantics = action_semantics_for_available_action(bite)

    assert semantics.semantic_id == "attack.hit_rider.prone"
    assert ActionTag.ATTACK_WEAPON in semantics.tags
    assert ActionTag.DAMAGE_SINGLE_TARGET in semantics.tags
    assert ActionTag.CONTROL_SOFT in semantics.tags
    assert semantics.target_effects
    assert semantics.target_effects[0].save_dc == 11
    assert semantics.target_effects[0].save_ability == "strength"
    assert semantics.target_effects[0].condition_semantic_keys == frozenset({"dnd.conditions.Prone"})


def test_srd_uniform_multiattack_choices_expose_repeated_profile() -> None:
    """Uniform Multiattack rows should reach discovery as repeated applications."""
    reset_srd_trait_state()
    scout = _materialize_srd_fixture("scout", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(6, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=60)

    choices = scout.get_available_actions()
    longbow = next(row for row in choices.entity_actions if row.template_name == "Multiattack: 2 x ranged")
    semantics = action_semantics_for_available_action(longbow)

    assert longbow.outcome_profile is not None
    assert longbow.outcome_profile.effect_id == "multiattack.multiattack_2_x_ranged"
    assert longbow.outcome_profile.applications == 2
    assert longbow.outcome_profile.damage_rolls[0].die_size == 8
    assert ActionTag.ATTACK_WEAPON in semantics.tags
    assert ActionTag.DAMAGE_SINGLE_TARGET in semantics.tags


def test_srd_actor_known_bonus_damage_reaches_choices_profiles() -> None:
    """Actor-baseline bonus damage should be present in controller choices."""
    reset_srd_trait_state()
    bugbear = _materialize_srd_fixture("bugbear", position=(1, 1, 0), faction="monsters")
    _target = _materialize_srd_fixture("commoner", position=(2, 1, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=30)

    choices = bugbear.get_available_actions()
    morningstar = next(row for row in choices.entity_actions if row.weapon_name == "Morningstar")

    assert morningstar.outcome_profile is not None
    assert len(morningstar.outcome_profile.damage_rolls) == 2
    assert morningstar.outcome_profile.damage_rolls[1].die_size == 8
    assert morningstar.outcome_profile.damage_rolls[1].flat_bonus == 0
    assert morningstar.outcome_profile.damage_rolls[1].damage_type == "Piercing"


def test_srd_active_monster_actions_reach_setup_semantics() -> None:
    """Active SRD monster traits should be typed setup rows in discovery."""
    reset_srd_trait_state()
    priest = _materialize_srd_fixture("priest", position=(1, 1, 0), faction="monsters")
    Entity.update_all_entities_senses(max_distance=30)
    priest_choices = priest.get_available_actions()
    divine_eminence = next(row for row in priest_choices.self_actions if row.template_name == "Divine Eminence")
    divine_semantics = action_semantics_for_available_action(divine_eminence)

    assert divine_semantics.semantic_id == "setup.divine_eminence"
    assert ActionTag.SETUP_SELF in divine_semantics.tags
    assert ActionTag.SUPPORT_BUFF in divine_semantics.tags
    assert divine_semantics.self_setup is not None
    assert divine_semantics.self_setup.increases_weapon_damage is True

    reset_srd_trait_state()
    knight = _materialize_srd_fixture("knight", position=(1, 1, 0), faction="monsters")
    Entity.update_all_entities_senses(max_distance=30)
    knight_choices = knight.get_available_actions()
    leadership = next(row for row in knight_choices.self_actions if row.template_name == "Leadership")
    leadership_semantics = action_semantics_for_available_action(leadership)

    assert leadership_semantics.semantic_id == "support.leadership"
    assert ActionTag.SETUP_SELF in leadership_semantics.tags
    assert ActionTag.SUPPORT_BUFF in leadership_semantics.tags
    assert leadership_semantics.self_setup is not None
    assert leadership_semantics.self_setup.maximum_duration_rounds == 10


def test_aoe_discovery_covers_complete_shape_definition() -> None:
    """Distinct cone angles retain distinct actual cells, without cache keys."""
    source, aim = (5, 5, 0), (10, 5, 0)
    narrow = Cone(length_feet=30, angle_degrees=30)
    wide = Cone(length_feet=30, angle_degrees=90)
    narrow_cells = narrow.geometric_positions(aim, source)
    wide_cells = wide.geometric_positions(aim, source)
    assert narrow_cells < wide_cells
    assert (9, 8, 0) in wide_cells and (9, 8, 0) not in narrow_cells


def test_directional_aoe_footprints_match_geometry_equivalence() -> None:
    """Directional shapes follow rays while centered shapes follow their aim."""
    source = (5, 5, 0)
    for shape in (Cone(length_feet=30), Line(length_feet=30),
                  Cube(size_feet=15, centered=False)):
        assert shape.geometric_positions((6, 6, 0), source) == shape.geometric_positions((9, 9, 0), source)
    for shape in (Sphere(radius_feet=20), Cube(size_feet=15, centered=True)):
        assert shape.geometric_positions((6, 6, 0), source) != shape.geometric_positions((9, 9, 0), source)


def test_aoe_occupancy_resolution_uses_only_subjective_entity_positions(monkeypatch) -> None:
    """A selected preview reads perceived contacts rather than objective occupancy."""
    arena = assemble_authored_encounter("high_level_spell_resource_duel")
    archmage = next(monster for monster in arena.monsters if "Archmage" in monster.name)
    archmage.update_entity_senses(max_distance=20)
    contact = next(iter(archmage.senses.entities.values()))
    actions = archmage.get_available_actions(include_aoe_preview=False)
    fireball = next(row for row in actions.position_actions if row.base_template_name == "Fireball")
    aim = free_aim_target(fireball, contact.position)
    def reject_objective_lookup(_position):
        raise AssertionError("subjective preview consulted objective occupancy")
    monkeypatch.setattr(get_map(), "get_entities_at", reject_objective_lookup)
    preview = preview_available_selection(archmage, fireball, (aim,))
    assert preview.can_confirm
    assert set(preview.affected_entity_uuids) <= set(archmage.senses.entities) | {archmage.uuid}
    assert preview.affected_entity_uuids


def test_move_discovery_preserves_subjective_paths_and_budget() -> None:
    """Repeated discovery preserves paths; spending movement bounds its choices."""
    arena = assemble_authored_encounter("high_level_spell_resource_duel")
    archmage = next(monster for monster in arena.monsters if "Archmage" in monster.name)
    archmage.update_entity_senses(max_distance=20)
    first = next(row for row in archmage.get_available_actions().position_actions if row.template_name == "Move")
    second = next(row for row in archmage.get_available_actions().position_actions if row.template_name == "Move")
    assert first.valid_targets == second.valid_targets
    assert route_count(archmage.senses.paths)
    archmage.action_economy.consume("movement", 5)
    remaining = archmage.action_economy.movement_remaining()
    reduced = next(row for row in archmage.get_available_actions().position_actions if row.template_name == "Move")
    assert reduced.valid_targets
    assert all(target.path_cost is not None and target.path_cost <= remaining for target in reduced.valid_targets)
    assert {target.position for target in reduced.valid_targets} <= {target.position for target in first.valid_targets}


def test_position_spell_rows_preserve_variants_costs_and_semantics() -> None:
    """Plain position spells retain spell metadata through discovery."""
    arena = assemble_authored_encounter("high_level_spell_resource_duel")
    archmage = next(monster for monster in arena.monsters if "Archmage" in monster.name)
    archmage.update_entity_senses(max_distance=20)

    actions = archmage.get_available_actions()
    cloudkill_rows = [
        row
        for row in actions.position_actions
        if row.template_name.startswith("Cloudkill")
    ]
    dimension_door_rows = [
        row
        for row in actions.entity_actions
        if row.template_name.startswith("Dimension Door")
    ]

    assert [row.template_name for row in cloudkill_rows] == ["Cloudkill__slot_5"]
    assert [row.template_name for row in dimension_door_rows] == ["Dimension Door__slot_4"]
    assert dimension_door_rows[0].cast_levels == (4, 5)
    assert all(row.action_category.value == "spell" for row in cloudkill_rows)
    assert all(row.action_category.value == "spell" for row in dimension_door_rows)
    assert any(cost.cost_type == "spell_slot_5" for cost in cloudkill_rows[0].costs)
    assert any(cost.cost_type == "spell_slot_4" for cost in dimension_door_rows[0].costs)

    choices = actions
    dimension_door = next(
        row
        for row in choices.entity_actions
        if row.template_name == "Dimension Door__slot_4"
    )
    dimension_semantics = action_semantics_for_available_action(dimension_door)
    assert dimension_semantics.semantic_id == "movement.teleport.dimension_door"
    assert ActionTag.MOVEMENT_TELEPORT in dimension_semantics.tags
    assert dimension_semantics.spatial is not None
    assert dimension_semantics.spatial.movement_kind is MovementKind.TELEPORT
    assert dimension_semantics.spatial.ignores_intermediate_cells is True


def test_teleport_escape_rows_expose_mobility_semantics() -> None:
    """Short-range teleport rows should be visible as escape/reposition tools."""
    arena = assemble_authored_encounter("teleport_escape_skirmish")
    mage = next(monster for monster in arena.monsters if "Escape Mage" in monster.name)
    mage.update_entity_senses(max_distance=80)

    choices = mage.get_available_actions()
    misty_step = next(row for row in choices.all_actions
                      if row.semantic_key == "dnd.spells.conjuration.MistyStep")
    semantics = action_semantics_for_available_action(misty_step)
    assert semantics.semantic_id == "movement.teleport.misty_step"
    assert ActionTag.MOVEMENT_TELEPORT in semantics.tags
    assert semantics.spatial is not None
    assert semantics.spatial.movement_kind is MovementKind.TELEPORT
    assert semantics.spatial.ignores_intermediate_cells is True


def test_position_spell_discovery_does_not_leak_unseen_occupancy() -> None:
    """Dimension Door keeps unseen occupied destinations in its selection region."""
    arena = assemble_authored_encounter("high_level_spell_resource_duel")
    archmage = next(monster for monster in arena.monsters if "Archmage" in monster.name)
    hidden = arena.hero
    hidden.set_stealth_dc(100)
    archmage.update_entity_senses(max_distance=20)
    assert hidden.uuid not in archmage.senses.entities
    actions = archmage.get_available_actions()
    door = next(row for row in actions.entity_actions if row.base_template_name == "Dimension Door")
    alone = next(target for target in door.valid_targets if target.target_uuid == archmage.uuid)
    preview = preview_available_selection(archmage, door, (alone,))
    assert preview.next_positions is not None
    assert hidden.position in preview.next_positions


def test_visible_position_spell_targets_are_not_limited_to_walkable_paths() -> None:
    """Ground-zone spells can target visible occupied cells with no move path."""
    arena = assemble_authored_encounter("zone_control_web_gauntlet")
    mage = next(monster for monster in arena.monsters if "Mage" in monster.name)
    mage.update_entity_senses(max_distance=20)
    occupied_positions = {contact.position for contact in mage.senses.entities.values()}

    assert occupied_positions
    assert all(not has_route(mage.senses.paths, position) for position in occupied_positions)
    actions = mage.get_available_actions()
    web = next(
        row
        for row in actions.position_actions
        if row.template_name == "Web__slot_2"
    )

    assert web.position_region is not None
    for position in occupied_positions:
        aim = free_aim_target(web, position)
        preview = preview_available_selection(mage, web, (aim,))
        assert preview.can_confirm
        assert aim.position == position


def test_position_spell_variants_reuse_subjective_target_projection(
    monkeypatch,
) -> None:
    """Equivalent position variants share one subjective destination scan: the second discovery stores no new
    destination projection (counted at the projection cache)."""
    arena = assemble_authored_encounter("high_level_spell_resource_duel")
    archmage = next(monster for monster in arena.monsters if "Archmage" in monster.name)
    archmage.update_entity_senses(max_distance=20)

    class CountingCache(dict):
        stores = 0

        def __setitem__(self, key, value):
            CountingCache.stores += 1
            super().__setitem__(key, value)

    monkeypatch.setattr(archmage, "_position_preview_cache", CountingCache())
    archmage.get_available_actions()
    first_stores = CountingCache.stores
    archmage.get_available_actions()

    assert first_stores > 0
    assert CountingCache.stores == first_stores


def test_jump_discovery_exposes_subjective_distance_and_movement_cost() -> None:
    """Jump candidates carry the same distance bound used by action economy."""
    arena = assemble_authored_encounter("high_level_spell_resource_duel")
    archmage = next(monster for monster in arena.monsters if "Archmage" in monster.name)
    archmage.update_entity_senses(max_distance=20)

    actions = archmage.get_available_actions()
    jump = next(row for row in actions.position_actions if row.template_name == "Jump")
    remaining_movement = archmage.action_economy.movement_remaining()

    assert jump.valid_targets
    assert all(
        target.distance is not None and target.distance <= remaining_movement
        for target in jump.valid_targets
    )
    assert all(target.path_cost == target.distance for target in jump.valid_targets)
