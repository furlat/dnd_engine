"""Ordinary frozen builds consumed by the direct character path."""

from dnd.types.position import WorldPosition, PlanarPosition

from dataclasses import replace
from types import MappingProxyType
from typing import Mapping
from uuid import UUID

from dnd.content.characters.builds import (
    CharacterAppearance,
    CharacterBuild,
    create_character,
)
from dnd.content.items.item_loadouts import CLASS_STARTING_LOADOUTS, ItemLoadoutEntry
from dnd.content.characters.class_definitions import class_level_choices, next_class_level
from dnd.core.equipment_types import BodyPart, WeaponSlot
from dnd.entity import Entity
from dnd.types.character_progression import (
    AppliedClassLevel,
    Background,
    CharacterClass,
    CharacterSubclass,
    ClassChoiceSelection,
    OriginChoiceSelection,
    PreparedSpellSelection,
    Species,
)


BARBARIAN_PREMADE_ID = "hero.barbarian_l5_berserker_torch"
FIGHTER_PREMADE_ID = "hero.fighter_l5_shield_torch"
SORCERER_PREMADE_ID = "hero.sorcerer_l5_standard_torch"
SPELLBLADE_PREMADE_ID = "hero.fighter_2_sorcerer_3_spellblade"
CLERIC_PREMADE_ID = "hero.cleric_l5_life"
PALADIN_PREMADE_ID = "hero.paladin_l5_devotion"
WIZARD_PREMADE_ID = "hero.wizard_l5_evocation"

_HUMAN_ORIGIN = (
    OriginChoiceSelection(
        "species.human.additional_language",
        ("language.draconic",),
    ),
)


def _fighter_levels(
    count: int,
    *,
    style: str,
    equipment: str = "sword_shield",
    asi: str = "strength",
) -> tuple[AppliedClassLevel, ...]:
    rows: list[AppliedClassLevel] = []
    for level in range(1, count + 1):
        choices: list[ClassChoiceSelection] = []
        if level == 1:
            choices.extend((
                ClassChoiceSelection(
                    "class.fighter.first_class.starting_equipment",
                    (f"starting_equipment.fighter.{equipment}",),
                ),
                ClassChoiceSelection(
                    "class.fighter.proficiencies.skills",
                    ("athletics", "perception"),
                ),
                ClassChoiceSelection(
                    "class.fighter.level_1.fighting_style",
                    (style,),
                ),
            ))
        elif level == 3:
            choices.append(ClassChoiceSelection(
                "class.fighter.level_3.subclass",
                (CharacterSubclass.CHAMPION.value,),
            ))
        elif level == 4:
            choices.append(ClassChoiceSelection(
                "class.fighter.level_4.asi_or_feat",
                (f"ability_score.{asi}.2",),
            ))
        rows.append(AppliedClassLevel(
            step_id=f"class.fighter.level_{level}",
            character_level=level,
            class_id=CharacterClass.FIGHTER,
            resulting_class_level=level,
            subclass_id=(CharacterSubclass.CHAMPION if level >= 3 else None),
            choices=tuple(choices),
        ))
    return tuple(rows)


def _barbarian_levels(*, equipment: str = "greataxe") -> tuple[AppliedClassLevel, ...]:
    rows: list[AppliedClassLevel] = []
    for level in range(1, 6):
        choices: list[ClassChoiceSelection] = []
        if level == 1:
            choices.extend((
                ClassChoiceSelection(
                    "class.barbarian.first_class.starting_equipment",
                    (f"starting_equipment.barbarian.{equipment}",),
                ),
                ClassChoiceSelection(
                    "class.barbarian.proficiencies.skills",
                    ("athletics", "perception"),
                ),
            ))
        elif level == 3:
            choices.append(ClassChoiceSelection(
                "class.barbarian.level_3.subclass",
                (CharacterSubclass.BERSERKER.value,),
            ))
        elif level == 4:
            choices.append(ClassChoiceSelection(
                "class.barbarian.level_4.asi_or_feat",
                ("ability_score.strength.2",),
            ))
        rows.append(AppliedClassLevel(
            step_id=f"class.barbarian.level_{level}",
            character_level=level,
            class_id=CharacterClass.BARBARIAN,
            resulting_class_level=level,
            subclass_id=(CharacterSubclass.BERSERKER if level >= 3 else None),
            choices=tuple(choices),
        ))
    return tuple(rows)


def _sorcerer_level(
    *,
    class_level: int,
    character_level: int,
    first_class: bool,
    cantrips: tuple[str, ...] = (),
    spells: tuple[str, ...] = (),
) -> AppliedClassLevel:
    choices: list[ClassChoiceSelection] = []
    if class_level == 1 and first_class:
        choices.extend((
            ClassChoiceSelection(
                "class.sorcerer.first_class.starting_equipment",
                ("starting_equipment.sorcerer.dagger",),
            ),
            ClassChoiceSelection(
                "class.sorcerer.proficiencies.skills",
                ("arcana", "deception"),
            ),
        ))
    if class_level == 1:
        choices.append(ClassChoiceSelection(
            "class.sorcerer.level_1.subclass",
            (CharacterSubclass.DRACONIC_BLOODLINE.value,),
        ))
    if cantrips:
        choices.append(ClassChoiceSelection(
            f"class.sorcerer.level_{class_level}.cantrips",
            cantrips,
        ))
    if spells:
        choices.append(ClassChoiceSelection(
            f"class.sorcerer.level_{class_level}.spell_known",
            spells,
        ))
    if class_level == 3:
        choices.append(ClassChoiceSelection(
            "class.sorcerer.level_3.metamagic",
            (
                "class_feature.sorcerer.metamagic.quickened_spell",
                "class_feature.sorcerer.metamagic.twinned_spell",
            ),
        ))
    if class_level == 4:
        choices.append(ClassChoiceSelection(
            "class.sorcerer.level_4.asi_or_feat",
            ("ability_score.charisma.2",),
        ))
    if class_level == 8:
        choices.append(ClassChoiceSelection(
            "class.sorcerer.level_8.asi_or_feat",
            ("ability_score.dexterity.2",),
        ))
    if class_level == 1:
        choices.append(ClassChoiceSelection(
            "subclass.sorcerer.draconic_bloodline.level_1.ancestry",
            ("class_feature.sorcerer.draconic_ancestry.red",),
        ))
    return AppliedClassLevel(
        step_id=f"class.sorcerer.level_{class_level}",
        character_level=character_level,
        class_id=CharacterClass.SORCERER,
        resulting_class_level=class_level,
        subclass_id=CharacterSubclass.DRACONIC_BLOODLINE,
        choices=tuple(choices),
    )


def _sorcerer_levels(
    *,
    character_level_offset: int = 0,
    spellblade: bool = False,
    scenario_spells: tuple[tuple[str, ...], ...] | None = None,
) -> tuple[AppliedClassLevel, ...]:
    if spellblade:
        cantrips = (
            "spell.fire_bolt",
            "spell.light",
            "spell.ray_of_frost",
            "spell.shocking_grasp",
        )
        spells = (
            ("spell.magic_missile", "spell.shield"),
            ("spell.burning_hands",),
            ("spell.scorching_ray",),
        )
        count = 3
    else:
        cantrips = (
            "spell.acid_splash",
            "spell.chill_touch",
            "spell.fire_bolt",
            "spell.ray_of_frost",
        )
        spells = (
            ("spell.burning_hands", "spell.magic_missile"),
            ("spell.charm_person",),
            ("spell.scorching_ray",),
            ("spell.hold_person",),
            ("spell.fireball",),
        )
        count = 5
    if scenario_spells is not None:
        spells = scenario_spells
        count = len(spells)
    return tuple(
        _sorcerer_level(
            class_level=level,
            character_level=character_level_offset + level,
            first_class=character_level_offset == 0,
            cantrips=(
                cantrips
                if level == 1
                else ("spell.light",)
                if level == 4
                else ()
            ),
            spells=spells[level - 1],
        )
        for level in range(1, count + 1)
    )


_COMMON_SUPPLEMENT = (
    ItemLoadoutEntry("consumable.potion_haste"),
    ItemLoadoutEntry("consumable.healing_potion", quantity=2),
)
_FIGHTER_SUPPLEMENT = (
    ItemLoadoutEntry("apparel.leather_boots.brown", equipment_slot=BodyPart.FEET),
    *_COMMON_SUPPLEMENT,
    ItemLoadoutEntry("apparel.cloth_shoes"),
    ItemLoadoutEntry("apparel.iron_helmet.steel", equipment_slot=BodyPart.HEAD),
    ItemLoadoutEntry("weapon.handaxe"),
    ItemLoadoutEntry("weapon.javelin"),
    ItemLoadoutEntry("weapon.dagger"),
    ItemLoadoutEntry("armor.leather"),
)
_BARBARIAN_SUPPLEMENT = (
    *_COMMON_SUPPLEMENT,
    ItemLoadoutEntry("weapon.handaxe"),
    ItemLoadoutEntry("weapon.javelin"),
    ItemLoadoutEntry("weapon.dagger"),
    ItemLoadoutEntry("weapon.longsword"),
    ItemLoadoutEntry("shield.shield"),
)
_SORCERER_SUPPLEMENT = (
    ItemLoadoutEntry("apparel.robes.red_mage", equipment_slot=BodyPart.BODY),
    ItemLoadoutEntry("apparel.cloth_shoes.red", equipment_slot=BodyPart.FEET),
    *_COMMON_SUPPLEMENT,
    ItemLoadoutEntry("apparel.robes.wizard"),
    ItemLoadoutEntry("apparel.cloth_shoes.blue"),
    ItemLoadoutEntry("apparel.wizard_hat.red", equipment_slot=BodyPart.HEAD),
    ItemLoadoutEntry("weapon.quarterstaff"),
)

_BARBARIAN_APPEARANCE = CharacterAppearance(
    portrait_key="hero.barbarian_l5_berserker_torch.hero",
    skin_tint=0xD4AA78,
    head_category="Head17",
    hair_tint=0xD0BFA1,
)
_FIGHTER_APPEARANCE = CharacterAppearance(
    portrait_key="hero.fighter_l5_shield_torch.hero",
    skin_tint=0xE6BC98,
    head_category="Head10",
    hair_tint=0x993F00,
    has_beard=True,
    beard_tint=0x993F00,
)
_SORCERER_APPEARANCE = CharacterAppearance(
    portrait_key="hero.sorcerer_l5_standard_torch.hero",
    skin_tint=0xE6BC98,
    head_category="Head22",
    hair_tint=0x993F00,
)

_FIGHTER_PACKAGE = (
    ItemLoadoutEntry("armor.chain_mail", equipment_slot=BodyPart.BODY),
    ItemLoadoutEntry("weapon.longsword", equipment_slot=WeaponSlot.MELEE_MAIN),
    ItemLoadoutEntry("shield.shield", equipment_slot=WeaponSlot.MELEE_OFF),
)


def _prepared_levels(class_id: CharacterClass) -> tuple[AppliedClassLevel, ...]:
    """Five authored sample levels, validated by the same ordinary choices."""
    subclass = {CharacterClass.CLERIC:CharacterSubclass.LIFE_DOMAIN,
        CharacterClass.PALADIN:CharacterSubclass.OATH_OF_DEVOTION,
        CharacterClass.WIZARD:CharacterSubclass.SCHOOL_OF_EVOCATION}[class_id]
    stem=class_id.value.rsplit(".",1)[1]
    book=(
        ("spell.magic_missile","spell.shield","spell.mage_armor","spell.grease","spell.burning_hands","spell.sleep"),
        ("spell.false_life","spell.longstrider"),
        ("spell.mirror_image","spell.scorching_ray"),
        ("spell.invisibility","spell.misty_step"),
        ("spell.fireball","spell.haste"),
    )
    levels=()
    for n in range(1,6):
        row=next_class_level(class_id,levels)
        choices={
            "starting_equipment":(f"starting_equipment.{stem}."+{
                CharacterClass.CLERIC:"mace_shield",CharacterClass.PALADIN:"sword_shield",
                CharacterClass.WIZARD:"quarterstaff"}[class_id],),
            "skills":("arcana","investigation") if class_id is CharacterClass.WIZARD else ("insight","religion"),
            "subclass":(subclass.value,),
            "cantrips":(("spell.sacred_flame","spell.guidance","spell.thaumaturgy")
                if class_id is CharacterClass.CLERIC else ("spell.fire_bolt","spell.ray_of_frost","spell.acid_splash"))
                if n==1 else (("spell.resistance",) if class_id is CharacterClass.CLERIC else ("spell.shocking_grasp",)),
            "spellbook":book[n-1],
            "fighting_style":("class_feature.paladin.fighting_style.dueling",),
            "asi_or_feat":("ability_score."+{CharacterClass.CLERIC:"wisdom",
                CharacterClass.PALADIN:"strength",CharacterClass.WIZARD:"intelligence"}[class_id]+".2",),
        }
        row=replace(row,choices=tuple(ClassChoiceSelection(choice.choice_id,
            choices[choice.choice_id.rsplit(".",1)[1]])
            for choice in class_level_choices(row,first_class=n==1)))
        levels=(*levels,row)
    return levels

_STANDARD_CHARACTER_BUILDS: Mapping[str, CharacterBuild] = MappingProxyType({
    CLERIC_PREMADE_ID: CharacterBuild(
        name="Life Cleric",species=Species.HUMAN,background=Background.ADVENTURER,
        base_ability_scores=(("strength",14),("dexterity",10),("constitution",14),
            ("intelligence",8),("wisdom",15),("charisma",10)),
        flexible_ability_bonuses=(("constitution",1),("wisdom",2)),origin_choices=_HUMAN_ORIGIN,
        class_levels=_prepared_levels(CharacterClass.CLERIC),
        prepared_spells=(PreparedSpellSelection("class.cleric.spellcasting",
            ("spell.guiding_bolt","spell.healing_word","spell.spirit_guardians","spell.spiritual_weapon")),),
        item_loadout=(ItemLoadoutEntry("armor.chain_mail",equipment_slot=BodyPart.BODY),
            ItemLoadoutEntry("weapon.mace",equipment_slot=WeaponSlot.MELEE_MAIN),
            ItemLoadoutEntry("shield.shield",equipment_slot=WeaponSlot.MELEE_OFF),*_COMMON_SUPPLEMENT),
        appearance=CharacterAppearance(),
    ),
    PALADIN_PREMADE_ID: CharacterBuild(
        name="Devotion Paladin",species=Species.HUMAN,background=Background.ADVENTURER,
        base_ability_scores=(("strength",15),("dexterity",10),("constitution",14),
            ("intelligence",8),("wisdom",10),("charisma",14)),
        flexible_ability_bonuses=(("strength",2),("charisma",1)),origin_choices=_HUMAN_ORIGIN,
        class_levels=_prepared_levels(CharacterClass.PALADIN),
        prepared_spells=(PreparedSpellSelection("class.paladin.spellcasting",
            ("spell.bless","spell.cure_wounds","spell.aid")),),
        item_loadout=(*_FIGHTER_PACKAGE,*_COMMON_SUPPLEMENT),appearance=CharacterAppearance(),
    ),
    WIZARD_PREMADE_ID: CharacterBuild(
        name="Evocation Wizard",species=Species.HUMAN,background=Background.ADVENTURER,
        base_ability_scores=(("strength",8),("dexterity",14),("constitution",14),
            ("intelligence",15),("wisdom",12),("charisma",8)),
        flexible_ability_bonuses=(("constitution",1),("intelligence",2)),origin_choices=_HUMAN_ORIGIN,
        class_levels=_prepared_levels(CharacterClass.WIZARD),
        prepared_spells=(PreparedSpellSelection("class.wizard.spellcasting",
            ("spell.magic_missile","spell.shield","spell.mage_armor","spell.scorching_ray","spell.fireball","spell.haste")),),
        item_loadout=(ItemLoadoutEntry("weapon.quarterstaff",equipment_slot=WeaponSlot.MELEE_MAIN),
            ItemLoadoutEntry("apparel.robes.wizard",equipment_slot=BodyPart.BODY),*_COMMON_SUPPLEMENT),
        appearance=CharacterAppearance(),
    ),
    BARBARIAN_PREMADE_ID: CharacterBuild(
        name="Berserker",
        species=Species.HUMAN,
        background=Background.ADVENTURER,
        base_ability_scores=(
            ("strength", 15), ("dexterity", 13), ("constitution", 14),
            ("intelligence", 8), ("wisdom", 12), ("charisma", 10),
        ),
        flexible_ability_bonuses=(("strength", 2), ("constitution", 1)),
        origin_choices=_HUMAN_ORIGIN,
        class_levels=_barbarian_levels(),
        item_loadout=(
            ItemLoadoutEntry("weapon.greataxe", equipment_slot=WeaponSlot.MELEE_MAIN),
            *_BARBARIAN_SUPPLEMENT,
            ItemLoadoutEntry(
                "apparel.costume.pit_fighter_wrap",
                equipment_slot=BodyPart.BODY,
            ),
            ItemLoadoutEntry("apparel.leather_boots", equipment_slot=BodyPart.FEET),
            ItemLoadoutEntry("equipment.portable_torch"),
        ),
        appearance=_BARBARIAN_APPEARANCE,
    ),
    FIGHTER_PREMADE_ID: CharacterBuild(
        name="Shield Fighter",
        species=Species.HUMAN,
        background=Background.ADVENTURER,
        base_ability_scores=(
            ("strength", 15), ("dexterity", 14), ("constitution", 13),
            ("intelligence", 10), ("wisdom", 12), ("charisma", 8),
        ),
        flexible_ability_bonuses=(("strength", 2), ("constitution", 1)),
        origin_choices=_HUMAN_ORIGIN,
        class_levels=_fighter_levels(
            5,
            style="class_feature.fighter.fighting_style.dueling",
        ),
        item_loadout=(
            *_FIGHTER_PACKAGE,
            *_FIGHTER_SUPPLEMENT,
            ItemLoadoutEntry("weapon.longbow", equipment_slot=WeaponSlot.RANGED_MAIN),
            ItemLoadoutEntry("equipment.portable_torch"),
        ),
        appearance=_FIGHTER_APPEARANCE,
    ),
    SORCERER_PREMADE_ID: CharacterBuild(
        name="Draconic Sorcerer",
        species=Species.HUMAN,
        background=Background.ADVENTURER,
        base_ability_scores=(
            ("strength", 8), ("dexterity", 14), ("constitution", 13),
            ("intelligence", 10), ("wisdom", 12), ("charisma", 15),
        ),
        flexible_ability_bonuses=(("constitution", 1), ("charisma", 2)),
        origin_choices=_HUMAN_ORIGIN,
        class_levels=_sorcerer_levels(),
        item_loadout=(
            ItemLoadoutEntry("weapon.dagger", equipment_slot=WeaponSlot.MELEE_MAIN),
            *_SORCERER_SUPPLEMENT,
            ItemLoadoutEntry("equipment.portable_torch"),
        ),
        appearance=_SORCERER_APPEARANCE,
    ),
    SPELLBLADE_PREMADE_ID: CharacterBuild(
        name="Draconic Spellblade",
        species=Species.HUMAN,
        background=Background.ADVENTURER,
        base_ability_scores=(
            ("strength", 15), ("dexterity", 13), ("constitution", 13),
            ("intelligence", 8), ("wisdom", 9), ("charisma", 14),
        ),
        flexible_ability_bonuses=(("strength", 2), ("charisma", 1)),
        origin_choices=_HUMAN_ORIGIN,
        class_levels=(
            *_fighter_levels(
                2,
                style="class_feature.fighter.fighting_style.dueling",
            ),
            *_sorcerer_levels(character_level_offset=2, spellblade=True),
        ),
        item_loadout=(
            *_FIGHTER_PACKAGE,
            ItemLoadoutEntry(
                "apparel.leather_boots.brown",
                equipment_slot=BodyPart.FEET,
            ),
            *_COMMON_SUPPLEMENT,
            ItemLoadoutEntry("apparel.cloth_shoes"),
            ItemLoadoutEntry("apparel.iron_helmet.steel"),
            ItemLoadoutEntry("weapon.handaxe"),
            ItemLoadoutEntry("weapon.javelin"),
            ItemLoadoutEntry("weapon.dagger"),
            ItemLoadoutEntry("armor.leather"),
            ItemLoadoutEntry("apparel.spellblade_crown", equipment_slot=BodyPart.HEAD),
            ItemLoadoutEntry("equipment.portable_torch"),
        ),
        appearance=replace(_FIGHTER_APPEARANCE,portrait_key="hero.fighter_2_sorcerer_3_spellblade.hero"),
    ),
})


def _caster_levels(
    class_id: CharacterClass,
    count: int,
    fixed: Mapping[str, tuple[str, ...]],
    per_level: Mapping[str, Mapping[int, tuple[str, ...]]],
) -> tuple[AppliedClassLevel, ...]:
    """Every level of one caster from its class's own ordered choices: per_level[key][class level] for the
    choices taken at several levels (cantrips, spells, metamagic, ASI), fixed[key] for the rest. Optional
    choices (a Sorcerer's spell replacement) are not taken."""
    levels: tuple[AppliedClassLevel, ...] = ()
    for n in range(1, count + 1):
        row = next_class_level(class_id, levels)
        row = replace(row, choices=tuple(
            ClassChoiceSelection(choice.choice_id, per_level[key][n] if key in per_level else fixed[key])
            for choice in class_level_choices(row, first_class=n == 1) if not choice.optional
            for key in (choice.choice_id.rsplit(".", 1)[1],)))
        levels = (*levels, row)
    return levels


def _caster_look(body: str, feet: str, head: str | None) -> tuple[ItemLoadoutEntry, ...]:
    return (
        ItemLoadoutEntry(body, equipment_slot=BodyPart.BODY),
        ItemLoadoutEntry(feet, equipment_slot=BodyPart.FEET),
        *((ItemLoadoutEntry(head, equipment_slot=BodyPart.HEAD),) if head else ()),
        *_COMMON_SUPPLEMENT,
    )


def _roster_sorcerer(
    name: str,
    *,
    ancestry: str,
    metamagic: tuple[str, str, str],
    cantrips: Mapping[int, tuple[str, ...]],
    known: tuple[tuple[str, ...], ...],
    look: tuple[str, str, str | None],
    appearance: CharacterAppearance,
) -> CharacterBuild:
    """A Draconic Sorcerer of the spell roster: known[n - 1] are the spells learned at Sorcerer level n;
    metamagic: the two options taken at level 3, then the one at level 10."""
    return replace(
        _STANDARD_CHARACTER_BUILDS[SORCERER_PREMADE_ID],
        name=name,
        class_levels=_caster_levels(
            CharacterClass.SORCERER, len(known),
            fixed={
                "starting_equipment": ("starting_equipment.sorcerer.dagger",),
                "skills": ("arcana", "deception"),
                "subclass": (CharacterSubclass.DRACONIC_BLOODLINE.value,),
                "ancestry": (f"class_feature.sorcerer.draconic_ancestry.{ancestry}",),
            },
            per_level={
                "cantrips": cantrips,
                "spell_known": dict(enumerate(known, 1)),
                "metamagic": {3: tuple(f"class_feature.sorcerer.metamagic.{option}_spell" for option in metamagic[:2]),
                              10: (f"class_feature.sorcerer.metamagic.{metamagic[2]}_spell",)},
                "asi_or_feat": {4: ("ability_score.charisma.2",),
                                8: ("ability_score.charisma.1", "ability_score.constitution.1"),
                                12: ("ability_score.constitution.2",)},
            },
        ),
        item_loadout=(*CLASS_STARTING_LOADOUTS["starting_equipment.sorcerer.dagger"], *_caster_look(*look)),
        appearance=appearance,
    )


def _roster_wizard(
    name: str,
    *,
    cantrips: Mapping[int, tuple[str, ...]],
    book: tuple[tuple[str, ...], ...],
    scribed: tuple[str, ...] = (),
    prepared: tuple[str, ...],
    look: tuple[str, str, str | None],
    appearance: CharacterAppearance,
) -> CharacterBuild:
    """An Evocation Wizard of the spell roster: book[n - 1] are the spells written at Wizard level n, scribed
    the ones copied in besides; prepared are the spells it can cast."""
    return replace(
        _STANDARD_CHARACTER_BUILDS[WIZARD_PREMADE_ID],
        name=name,
        class_levels=_caster_levels(
            CharacterClass.WIZARD, len(book),
            fixed={
                "starting_equipment": ("starting_equipment.wizard.quarterstaff",),
                "skills": ("arcana", "investigation"),
                "subclass": (CharacterSubclass.SCHOOL_OF_EVOCATION.value,),
            },
            per_level={
                "cantrips": cantrips,
                "spellbook": dict(enumerate(book, 1)),
                "asi_or_feat": {4: ("ability_score.intelligence.2",),
                                8: ("ability_score.intelligence.1", "ability_score.constitution.1"),
                                12: ("ability_score.constitution.2",)},
            },
        ),
        scribed_spell_ids=scribed,
        prepared_spells=(PreparedSpellSelection("class.wizard.spellcasting", prepared),),
        item_loadout=(ItemLoadoutEntry("weapon.quarterstaff", equipment_slot=WeaponSlot.MELEE_MAIN), *_caster_look(*look)),
        appearance=appearance,
    )


def _spells(*names: str) -> tuple[str, ...]:
    return tuple(f"spell.{name}" for name in names)


# The spell roster (Saltstep's spell-testing casters): four Sorcerers and four Wizards whose lists together
# cover single-target attacks, spheres, cones, lines and cubes, buffs and debuffs, summons, walls, teleports,
# concentration and reactions.
SPELL_ROSTER_BUILDS: Mapping[str, CharacterBuild] = MappingProxyType({
    "scenario.sorcerer_l11_storms": _roster_sorcerer(
        "Sorcerer of Storms", ancestry="blue", metamagic=("quickened", "distant", "twinned"),
        cantrips={1: _spells("shocking_grasp", "sorcerous_burst", "ray_of_frost", "true_strike"),
                  4: _spells("light"), 10: _spells("dancing_lights")},
        known=(_spells("thunderwave", "shield"), _spells("chromatic_orb"), _spells("gust_of_wind"),
               _spells("misty_step"), _spells("lightning_bolt"), _spells("sleet_storm"), _spells("ice_storm"),
               _spells("haste"), _spells("telekinesis"), _spells("wind_wall"), _spells("chain_lightning")),
        look=("apparel.robes.wizard", "apparel.cloth_shoes.blue", "apparel.wizard_hat"),
        appearance=replace(_SORCERER_APPEARANCE, portrait_key="sorcerer--dragonborn--male", head_category="Head9", hair_tint=0xC8C8D0),
    ),
    "scenario.sorcerer_l11_embers": _roster_sorcerer(
        "Sorcerer of Embers", ancestry="red", metamagic=("quickened", "twinned", "distant"),
        cantrips={1: _spells("fire_bolt", "chill_touch", "acid_splash", "light"),
                  4: _spells("poison_spray"), 10: _spells("dancing_lights")},
        known=(_spells("burning_hands", "magic_missile"), _spells("false_life"), _spells("scorching_ray"),
               _spells("enlarge_reduce"), _spells("fireball"), _spells("counterspell"), _spells("wall_of_fire"),
               _spells("dimension_door"), _spells("dragons_breath"), _spells("daylight"), _spells("disintegrate")),
        look=("apparel.robes.red_mage", "apparel.cloth_shoes.red", "apparel.wizard_hat.red"),
        appearance=replace(_SORCERER_APPEARANCE, portrait_key="sorcerer--tiefling--female"),
    ),
    "scenario.sorcerer_l11_frost": _roster_sorcerer(
        "Sorcerer of Frost", ancestry="white", metamagic=("twinned", "distant", "quickened"),
        cantrips={1: _spells("ray_of_frost", "sorcerous_burst", "true_strike", "dancing_lights"),
                  4: _spells("light"), 10: _spells("fire_bolt")},
        known=(_spells("ice_knife", "mage_armor"), _spells("fog_cloud"), _spells("blindness_deafness"),
               _spells("mirror_image"), _spells("slow"), _spells("protection_from_energy"),
               _spells("greater_invisibility"), _spells("banishment"), _spells("cone_of_cold"),
               _spells("hold_monster"), _spells("wall_of_ice")),
        look=("apparel.robes", "apparel.cloth_shoes", "apparel.cloth_hood"),
        appearance=replace(_SORCERER_APPEARANCE, portrait_key="sorcerer--elf--female", head_category="Head1", skin_tint=0xF0D0B8, hair_tint=0xF2F2F2),
    ),
    "scenario.sorcerer_l9_venom": _roster_sorcerer(
        "Sorcerer of Venom", ancestry="green", metamagic=("quickened", "twinned", "distant"),
        cantrips={1: _spells("poison_spray", "acid_splash", "chill_touch", "fire_bolt"), 4: _spells("true_strike")},
        known=(_spells("ray_of_sickness", "color_spray"), _spells("shield"), _spells("web"), _spells("hold_person"),
               _spells("stinking_cloud"), _spells("fear"), _spells("vitriolic_sphere"), _spells("blight"),
               _spells("cloudkill")),
        look=("apparel.robes.dark_cultist", "apparel.cloth_shoes.dark", "apparel.cloth_hood"),
        appearance=replace(_SORCERER_APPEARANCE, portrait_key="sorcerer--half-orc--male", head_category="Head16", skin_tint=0xB89070, hair_tint=0x2E4A1E),
    ),
    "scenario.wizard_l11_walls": _roster_wizard(
        "Wizard of Walls",
        cantrips={1: _spells("acid_splash", "light", "true_strike"), 4: _spells("ray_of_frost"),
                  10: _spells("dancing_lights")},
        book=(_spells("grease", "shield", "mage_armor", "fog_cloud", "jump", "longstrider"),
              _spells("expeditious_retreat", "protection_from_evil_and_good"), _spells("web", "acid_arrow"),
              _spells("darkness", "misty_step"), _spells("glyph_of_warding", "fly"),
              _spells("continual_flame", "counterspell"), _spells("resilient_sphere", "wall_of_fire"),
              _spells("stoneskin", "dimension_door"), _spells("wall_of_force", "wall_of_stone"),
              _spells("telekinesis", "cloudkill"), _spells("globe_of_invulnerability", "wall_of_ice")),
        prepared=_spells("grease", "shield", "mage_armor", "web", "acid_arrow", "darkness", "misty_step",
                         "continual_flame", "glyph_of_warding", "fly", "resilient_sphere", "wall_of_fire",
                         "stoneskin", "wall_of_force", "wall_of_stone", "globe_of_invulnerability"),
        look=("apparel.robes.hedge_wizard", "apparel.cloth_shoes.dark", "apparel.wizard_hat"),
        appearance=CharacterAppearance(portrait_key="wizard--dwarf--male", head_category="Head17", hair_tint=0x6B4423, has_beard=True, beard_tint=0x6B4423),
    ),
    "scenario.wizard_l9_wards": _roster_wizard(
        "Wizard of Wards",
        cantrips={1: _spells("light", "true_strike", "ray_of_frost"), 4: _spells("fire_bolt")},
        book=(_spells("shield", "mage_armor", "protection_from_evil_and_good", "longstrider", "jump", "false_life"),
              _spells("expeditious_retreat", "sleep"), _spells("magic_weapon", "enhance_ability"),
              _spells("invisibility", "see_invisibility"), _spells("haste", "protection_from_energy"),
              _spells("counterspell", "remove_curse"), _spells("fire_shield", "stoneskin"),
              _spells("dimension_door", "resilient_sphere"), _spells("hold_monster", "wall_of_force")),
        prepared=_spells("shield", "mage_armor", "protection_from_evil_and_good", "longstrider", "jump",
                         "magic_weapon", "enhance_ability", "invisibility", "see_invisibility", "haste",
                         "protection_from_energy", "counterspell", "remove_curse", "fire_shield"),
        look=("apparel.robes.priest_vestments", "apparel.sandals", None),
        appearance=CharacterAppearance(portrait_key="wizard--human-black--female", head_category="Head22", skin_tint=0x8D5A3C, hair_tint=0x1A1A1A),
    ),
    "scenario.wizard_l13_summons": _roster_wizard(
        "Wizard of Summons",
        cantrips={1: _spells("fire_bolt", "dancing_lights", "poison_spray"), 4: _spells("chill_touch"),
                  10: _spells("shocking_grasp")},
        book=(_spells("shield", "mage_armor", "magic_missile", "ice_knife", "thunderwave", "false_life"),
              _spells("grease", "fog_cloud"), _spells("flaming_sphere", "misty_step"),
              _spells("shatter", "mirror_image"), _spells("vampiric_touch", "fly"), _spells("counterspell", "haste"),
              _spells("dimension_door", "resilient_sphere"), _spells("wall_of_fire", "stoneskin"),
              _spells("conjure_elemental", "summon_dragon"), _spells("wall_of_force", "cone_of_cold"),
              _spells("freezing_sphere", "flesh_to_stone"), _spells("sunbeam", "globe_of_invulnerability"),
              _spells("arcane_sword", "forcecage")),
        scribed=_spells("prismatic_spray", "delayed_blast_fireball"),
        prepared=_spells("shield", "mage_armor", "magic_missile", "flaming_sphere", "misty_step", "shatter",
                         "vampiric_touch", "fly", "dimension_door", "conjure_elemental", "summon_dragon",
                         "freezing_sphere", "flesh_to_stone", "sunbeam", "arcane_sword", "forcecage",
                         "prismatic_spray", "delayed_blast_fireball"),
        look=("apparel.robes.acolyte_vestments", "apparel.sandals.rope", "apparel.wizard_hat.red"),
        appearance=CharacterAppearance(portrait_key="wizard--human-white--male", head_category="Head10", hair_tint=0xD0BFA1, has_beard=True, beard_tint=0xE0E0E0),
    ),
    "scenario.wizard_l9_whispers": _roster_wizard(
        "Wizard of Whispers",
        cantrips={1: _spells("chill_touch", "ray_of_frost", "true_strike"), 4: _spells("light")},
        book=(_spells("sleep", "charm_person", "hideous_laughter", "shield", "mage_armor", "expeditious_retreat"),
              _spells("chromatic_orb", "false_life"), _spells("hold_person", "mirror_image"),
              _spells("invisibility", "enlarge_reduce"), _spells("hypnotic_pattern", "bestow_curse"),
              _spells("slow", "counterspell"), _spells("phantasmal_killer", "charm_monster"),
              _spells("greater_invisibility", "banishment"), _spells("hold_monster", "telekinesis")),
        prepared=_spells("sleep", "charm_person", "hideous_laughter", "shield", "mage_armor", "hold_person",
                         "mirror_image", "hypnotic_pattern", "bestow_curse", "slow", "counterspell",
                         "phantasmal_killer", "charm_monster", "hold_monster"),
        look=("apparel.robes.necromancer", "apparel.cloth_shoes.dark", "apparel.cloth_hood"),
        appearance=CharacterAppearance(portrait_key="wizard--half-elf--female", head_category="Head16", skin_tint=0xC9A88A, hair_tint=0x5A1E5A),
    ),
})


# Map-preview viewers (the client's OPUS_MAP_PREVIEW survey units): each is one of the roster casters in turn,
# with its own Sorcerer or Wizard portrait, so no two units on the map share a face.
_PORTRAIT_FOLKS = ("human-white", "human-black", "human-east-asian", "human-south-asian", "human-west-asian",
                   "elf", "half-elf", "dwarf", "halfling", "gnome", "half-orc", "tiefling", "dragonborn")
_ROSTER_FACES = {build.appearance.portrait_key for build in SPELL_ROSTER_BUILDS.values()}
_VIEWER_FACES = {
    kind: [face for sex in ("female", "male") for folk in _PORTRAIT_FOLKS
           if (face := f"{kind}--{folk}--{sex}") not in _ROSTER_FACES]
    for kind in ("sorcerer", "wizard")
}
def _roster_viewers(count: int) -> dict[str, CharacterBuild]:
    builds = list(SPELL_ROSTER_BUILDS.items())
    faces = {kind: iter(names) for kind, names in _VIEWER_FACES.items()}
    viewers: dict[str, CharacterBuild] = {}
    for index in range(count):
        build_id, build = builds[index % len(builds)]
        face = next(faces["sorcerer" if ".sorcerer_" in build_id else "wizard"])
        viewers[f"scenario.roster_viewer_{index}"] = replace(build, appearance=replace(build.appearance, portrait_key=face))
    return viewers


ROSTER_VIEWER_BUILDS: Mapping[str, CharacterBuild] = MappingProxyType(_roster_viewers(40))

# These are the retired authored scenarios' choices expressed as ordinary builds.
# Scenario setup owns extra spells, equipment and torches; the base build owns
# the selected class package and its curated inventory, without premade extras.
PREMADE_CHARACTER_BUILDS: Mapping[str, CharacterBuild] = MappingProxyType({
    **_STANDARD_CHARACTER_BUILDS,
    **SPELL_ROSTER_BUILDS,
    **ROSTER_VIEWER_BUILDS,
    **{
        f"scenario.fighter_l5_{variant}": replace(
            _STANDARD_CHARACTER_BUILDS[FIGHTER_PREMADE_ID],
            class_levels=_fighter_levels(
                5,
                style=f"class_feature.fighter.fighting_style.{style}",
                equipment=equipment,
                asi=asi,
            ),
            item_loadout=(
                *CLASS_STARTING_LOADOUTS[f"starting_equipment.fighter.{equipment}"],
                *_FIGHTER_SUPPLEMENT,
            ),
        )
        for variant, equipment, style, asi in (
            ("archer", "archery", "archery", "dexterity"),
            ("shield", "sword_shield", "dueling", "strength"),
            ("great_weapon", "greatsword", "great_weapon_fighting", "strength"),
            ("defense", "greatsword", "defense", "strength"),
            ("two_weapon", "dual_wield", "two_weapon_fighting", "strength"),
        )
    },
    **{
        f"scenario.barbarian_l5_{equipment}": replace(
            _STANDARD_CHARACTER_BUILDS[BARBARIAN_PREMADE_ID],
            class_levels=_barbarian_levels(equipment=equipment),
            item_loadout=(
                *CLASS_STARTING_LOADOUTS[f"starting_equipment.barbarian.{equipment}"],
                *_BARBARIAN_SUPPLEMENT,
            ),
        )
        for equipment in ("greataxe", "dual_axes", "sword_shield")
    },
    **{
        f"scenario.sorcerer_{variant}": replace(
            _STANDARD_CHARACTER_BUILDS[SORCERER_PREMADE_ID],
            class_levels=_sorcerer_levels(scenario_spells=spells),
            item_loadout=(
                *CLASS_STARTING_LOADOUTS["starting_equipment.sorcerer.dagger"],
                *_SORCERER_SUPPLEMENT,
            ),
        )
        for variant, spells in (
            ("l5_standard", (
                ("spell.burning_hands", "spell.magic_missile"),
                ("spell.thunderwave",),
                ("spell.scorching_ray",),
                ("spell.hold_person",),
                ("spell.fireball",),
            )),
            ("l9_standard", (
                ("spell.magic_missile", "spell.thunderwave"),
                ("spell.burning_hands",),
                ("spell.scorching_ray",),
                ("spell.hold_person",),
                ("spell.fireball",),
                ("spell.lightning_bolt",),
                ("spell.banishment",),
                ("spell.greater_invisibility",),
                ("spell.cone_of_cold",),
            )),
            ("l5_projectile", (
                ("spell.burning_hands", "spell.magic_missile"),
                ("spell.charm_person",),
                ("spell.scorching_ray",),
                ("spell.blindness_deafness",),
                ("spell.blur",),
            )),
            ("l5_mirror", (
                ("spell.burning_hands", "spell.magic_missile"),
                ("spell.charm_person",),
                ("spell.scorching_ray",),
                ("spell.hold_person",),
                ("spell.haste",),
            )),
            ("l5_control", (
                ("spell.burning_hands", "spell.magic_missile"),
                ("spell.charm_person",),
                ("spell.hold_person",),
                ("spell.web",),
                ("spell.hypnotic_pattern",),
            )),
            ("l7_lock", (
                ("spell.burning_hands", "spell.charm_person"),
                ("spell.color_spray",),
                ("spell.hold_person",),
                ("spell.blindness_deafness",),
                ("spell.fear",),
                ("spell.hypnotic_pattern",),
                ("spell.banishment",),
            )),
        )
    },
})


def create_premade_character(
    premade_id: str,
    *,
    runtime_entity_uuid: UUID | None = None,
    faction: str | None = None,
    position: WorldPosition | None = None,
) -> Entity:
    """Look up one ordinary build and immediately use the public creator."""
    try:
        build = PREMADE_CHARACTER_BUILDS[premade_id]
    except KeyError as exc:
        raise KeyError(f"unknown direct premade {premade_id!r}") from exc
    return create_character(
        build,
        runtime_entity_uuid=runtime_entity_uuid,
        faction=faction,
        position=position,
    )


__all__ = [
    "BARBARIAN_PREMADE_ID",
    "CLERIC_PREMADE_ID",
    "PALADIN_PREMADE_ID",
    "WIZARD_PREMADE_ID",
    "FIGHTER_PREMADE_ID",
    "PREMADE_CHARACTER_BUILDS",
    "SORCERER_PREMADE_ID",
    "SPELLBLADE_PREMADE_ID",
    "create_premade_character",
]
