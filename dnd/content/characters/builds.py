"""One direct authored build and composition path for player characters."""

from dnd.types.position import WorldPosition, PlanarPosition

from dataclasses import dataclass
from typing import cast
from uuid import UUID, uuid4

from dnd.characters.preparation import preparation_error
from dnd.content.characters.spellcasting_grants import shared_slot_capacities, reconcile_prepared_spell_entitlements
from dnd.types.class_spells import WIZARD_SPELL_RANKS
from dnd.actions_functional import setup_standard_actions, update_weapon_templates
from dnd.body_responses import BLOOD_BODY_RESPONSE, install_body_response
from dnd.blocks.abilities import AbilityConfig, AbilityScoresConfig
from dnd.blocks.creature_proficiencies import CreatureProficienciesConfig
from dnd.blocks.health import HealthConfig
from dnd.content.characters.class_definitions import (
    resolve_barbarian_level,
    resolve_fighter_level,
    resolve_sorcerer_level, resolve_prepared_class_level,
)
from dnd.content.characters.origin_definitions import ResolvedOrigin, resolve_origin
from dnd.content.characters.origin_grants import apply_origin
from dnd.content.characters.progression import apply_initial_class_levels
from dnd.content.items.authored_item_builders import (
    DIRECT_ITEM_BUILDERS,
    build_authored_item,
)
from dnd.core.progression import point_buy_cost
from dnd.entity import Entity, EntityConfig
from dnd.items.torches import Torch
from dnd.types.abilities import AbilityName
from dnd.types.character_progression import (
    AppliedClassLevel,
    AppliedOriginState,
    CharacterClass,
)


from dnd.content.characters.build_types import (
    CHARACTER_BODY_ID as CHARACTER_BODY_ID,
    CharacterAppearance as CharacterAppearance,
    CharacterBuild as CharacterBuild,
)
SUPPORTED_FEATURE_TOGGLE_IDS = frozenset({
    "class_feature.fighter.fighting_style.great_weapon_fighting",
    "class_feature.fighter.fighting_style.protection",
    "class_feature.fighter.indomitable",
    "class_feature.barbarian.retaliation",
    "class_feature.paladin.fighting_style.great_weapon_fighting",
    "class_feature.paladin.fighting_style.protection",
    "class_feature.paladin.divine_smite",
    "class_feature.cleric.divine_strike",
    "class_feature.wizard.overchannel",
    "feat.lucky",
})


@dataclass(frozen=True, slots=True)
class ResolvedCharacterBuild:
    """Pure validated values consumed by the single composition function."""

    build: CharacterBuild
    origin: ResolvedOrigin
    known_spell_ids: tuple[str, ...]


def _multiclass_prerequisite(
    class_id: CharacterClass,
    abilities: dict[AbilityName, int],
) -> bool:
    if class_id is CharacterClass.BARBARIAN:
        return abilities["strength"] >= 13
    if class_id is CharacterClass.FIGHTER:
        return abilities["strength"] >= 13 or abilities["dexterity"] >= 13
    if class_id is CharacterClass.CLERIC:return abilities["wisdom"]>=13
    if class_id is CharacterClass.WIZARD:return abilities["intelligence"]>=13
    if class_id is CharacterClass.PALADIN:return abilities["strength"]>=13 and abilities["charisma"]>=13
    return abilities["charisma"] >= 13


def _known_spells(levels: tuple[AppliedClassLevel, ...]) -> tuple[str, ...]:
    known: list[str] = []
    for level in levels:
        if level.class_id is not CharacterClass.SORCERER:
            continue
        for choice in level.choices:
            if choice.choice_id.endswith((".cantrips", ".spell_known")):
                known.extend(choice.values)
            elif choice.choice_id.endswith(".spell_replacement"):
                old_spell, new_spell = choice.values
                known.remove(old_spell)
                known.append(new_spell)
    return tuple(known)


def resolve_character_build(build: CharacterBuild) -> ResolvedCharacterBuild:
    """Validate one complete build without creating any runtime owner."""
    if not build.name.strip():
        raise ValueError("character name cannot be empty")
    if build.character_body_id != CHARACTER_BODY_ID:
        raise ValueError("unsupported direct character body")
    if not build.class_levels:
        raise ValueError("a character build requires at least one class level")
    if len(build.class_levels) > 20:
        raise ValueError("total character level cannot exceed 20")

    point_buy_total = sum(
        point_buy_cost(score)
        for _ability, score in build.base_ability_scores
    )
    if point_buy_total != 27:
        raise ValueError(
            f"base ability scores must spend exactly 27 points, got {point_buy_total}",
        )

    state = AppliedOriginState(
        base_ability_scores=build.base_ability_scores,
        flexible_ability_bonuses=build.flexible_ability_bonuses,
        choices=build.origin_choices,
    )
    origin = resolve_origin(
        species=build.species,
        species_variant=build.species_variant,
        background=build.background,
        state=state,
    )
    abilities = dict(build.base_ability_scores)
    for ability, amount in build.flexible_ability_bonuses:
        abilities[ability] += amount

    applied: tuple[AppliedClassLevel, ...] = ()
    class_ids: set[CharacterClass] = set()
    owned_features: set[str] = set()
    for index, level in enumerate(build.class_levels):
        if class_ids and level.class_id not in class_ids:
            for class_id in (*tuple(class_ids), level.class_id):
                if not _multiclass_prerequisite(class_id, abilities):
                    raise ValueError(
                        f"multiclass prerequisite is not met for {class_id.value}",
                    )
        if level.class_id is CharacterClass.FIGHTER:
            resolved_level = resolve_fighter_level(
                level,
                applied,
                initial_first_class=index == 0,
            )
        elif level.class_id is CharacterClass.BARBARIAN:
            resolved_level = resolve_barbarian_level(
                level,
                applied,
                initial_first_class=index == 0,
            )
        elif level.class_id is CharacterClass.SORCERER:
            resolved_level = resolve_sorcerer_level(
                level,
                applied,
                initial_first_class=index == 0,
            )
        else:
            resolved_level=resolve_prepared_class_level(level,applied,initial_first_class=index==0, scribed_spell_ids=build.scribed_spell_ids)
        for ability, amount in resolved_level.ability_increases:
            abilities[ability] += amount
            if abilities[ability] > 20:
                raise ValueError(f"ASI would raise {ability} above 20")
        owned_features.update(resolved_level.feature_ids)
        applied = (*applied, level)
        class_ids.add(level.class_id)

    if len(set(build.scribed_spell_ids)) != len(build.scribed_spell_ids) or any(spell not in WIZARD_SPELL_RANKS for spell in build.scribed_spell_ids):
        raise ValueError("Scribed spell identities must be unique implemented Wizard spells")
    if len(set(build.permanent_feature_uses)) != len(build.permanent_feature_uses) or any(value != "class_feature.cleric.divine_intervention" for value in build.permanent_feature_uses):
        raise ValueError("Unsupported permanent feature use")
    source_ids = tuple(row.source_id for row in build.prepared_spells)
    if len(set(source_ids)) != len(source_ids):
        raise ValueError("prepared spell sources must be unique")
    known_spell_ids = _known_spells(build.class_levels)
    known_spells = set(known_spell_ids)
    for row in build.prepared_spells:
        if row.source_id != "class.sorcerer.spellcasting":
            class_sources = {class_id.value+".spellcasting": class_id for class_id in (CharacterClass.CLERIC, CharacterClass.PALADIN, CharacterClass.WIZARD)}
            class_id = class_sources.get(row.source_id)
            if class_id is None:
                raise ValueError(f"unsupported prepared spell source {row.source_id!r}")
            ability = {CharacterClass.CLERIC: "wisdom", CharacterClass.PALADIN: "charisma", CharacterClass.WIZARD: "intelligence"}[class_id]
            error = preparation_error(class_id, build.class_levels, build.scribed_spell_ids, row.spell_ids,
                (abilities[ability]-10)//2, max(shared_slot_capacities(build.class_levels), default=0))
            if error:
                raise ValueError(error)
            continue
        unknown = set(row.spell_ids) - known_spells
        if unknown:
            raise ValueError(
                "prepared spells must already be known: "
                f"{', '.join(sorted(unknown))}",
            )

    toggle_ids = tuple(row.feature_id for row in build.feature_toggles)
    if len(set(toggle_ids)) != len(toggle_ids):
        raise ValueError("feature toggle IDs must be unique")
    unsupported = set(toggle_ids) - SUPPORTED_FEATURE_TOGGLE_IDS
    if unsupported:
        raise ValueError(
            f"unsupported feature toggle {min(unsupported)!r}",
        )
    for toggle in build.feature_toggles:
        if toggle.enabled and toggle.feature_id not in owned_features:
            raise ValueError(
                f"enabled feature toggle {toggle.feature_id!r} is not owned",
            )

    occupied_slots = tuple(
        row.equipment_slot
        for row in build.item_loadout
        if row.equipment_slot is not None
    )
    if len(set(occupied_slots)) != len(occupied_slots):
        raise ValueError("character loadout repeats an equipment slot")
    for row in build.item_loadout:
        if row.item_id not in DIRECT_ITEM_BUILDERS:
            raise ValueError(f"unknown direct character item {row.item_id!r}")
        # These builders create independent world owners. Reject them before
        # allocating objects that cannot belong to this character's loadout.
        if row.item_id in {
            "environment.directional_wall",
            "environment.cliff_face",
            "environment.wood_fence",
            "environment.embankment",
            "environment.directional_door",
            "environment.wall_torch",
            "environment.trap_lever",
            "environment.storage_chest",
            "environment.fireball_cannon",
        }:
            raise ValueError(f"world-owned item cannot be a character item: {row.item_id!r}")

    build.appearance.config()
    return ResolvedCharacterBuild(
        build=build,
        origin=origin,
        known_spell_ids=known_spell_ids,
    )


def _ability_config(
    scores: tuple[tuple[AbilityName, int], ...],
) -> AbilityScoresConfig:
    values = dict(scores)
    return AbilityScoresConfig(
        strength=AbilityConfig(ability_score=values["strength"]),
        dexterity=AbilityConfig(ability_score=values["dexterity"]),
        constitution=AbilityConfig(ability_score=values["constitution"]),
        intelligence=AbilityConfig(ability_score=values["intelligence"]),
        wisdom=AbilityConfig(ability_score=values["wisdom"]),
        charisma=AbilityConfig(ability_score=values["charisma"]),
    )


def prepare_character(
    build: CharacterBuild,
    *,
    runtime_entity_uuid: UUID | None = None,
    faction: str | None = None,
    position: WorldPosition | None = None,
) -> Entity:
    """Build a direct character before its caller commits composition."""
    resolved = resolve_character_build(build)
    entity_uuid = runtime_entity_uuid or uuid4()
    entity = Entity.create(
        entity_uuid,
        name=build.name,
        description=build.description,
        config=EntityConfig(
            ability_scores=_ability_config(build.base_ability_scores),
            health=HealthConfig(hit_dices=[]),
            creature_proficiencies=CreatureProficienciesConfig(
                base_simple_weapons=False,
                base_martial_weapons=False,
                base_weapon_ids=(),
                base_armor_types=(),
                base_shields=False,
            ),
            proficiency_bonus=2,
            position=position if position is not None else build.position,
            faction=faction if faction is not None else build.faction,
            appearance=build.appearance.config(),
            weight=build.weight,
            uses_death_saves=True,
        ),
    )
    try:
        entity.set_character_body_identity(build.character_body_id)
        install_body_response(entity, BLOOD_BODY_RESPONSE)
        entity.prepared_spell_selections = ()
        entity.scribed_spell_ids = build.scribed_spell_ids
        entity.permanent_feature_uses = build.permanent_feature_uses
        entity.feature_toggle_selections = build.feature_toggles
        setup_standard_actions(entity)
        apply_origin(
            entity,
            resolved.origin,
            character_level=len(build.class_levels),
        )
        apply_initial_class_levels(entity, build.class_levels)
        entity.prepared_spell_selections = build.prepared_spells
        reconcile_prepared_spell_entitlements(entity)
        for handler in entity.event_handlers.values():
            if not handler.player_toggleable or handler.behavior_binding is None:
                continue
            selection = next((row for row in build.feature_toggles
                if row.feature_id == handler.behavior_binding.provided_by_id), None)
            if selection is not None:
                entity.set_handler_enabled_by_uuid(handler.uuid, selection.enabled)

        placements = tuple(
            (
                build_authored_item(
                    row.item_id,
                    entity.uuid,
                    quantity=row.quantity,
                ),
                row.equipment_slot,
            )
            for row in build.item_loadout
        )
        entity.install_initial_items(placements)
        update_weapon_templates(entity)
        for row, (item, _slot) in zip(build.item_loadout, placements):
            if row.item_id == "equipment.portable_torch":
                cast(Torch, item).ignite(entity.uuid)
        return entity
    except BaseException:
        if Entity.get(entity.uuid) is entity and not entity.creation_committed:
            entity.discard_uncommitted()
        raise


def create_character(
    build: CharacterBuild,
    *,
    runtime_entity_uuid: UUID | None = None,
    faction: str | None = None,
    position: WorldPosition | None = None,
) -> Entity:
    """Compose one direct character and publish its sole birth fact."""
    entity = prepare_character(
        build,
        runtime_entity_uuid=runtime_entity_uuid,
        faction=faction,
        position=position,
    )
    try:
        entity.compose_entity()
    except BaseException:
        if Entity.get(entity.uuid) is entity and not entity.creation_committed:
            entity.discard_uncommitted()
        raise
    return entity


__all__ = [
    "CHARACTER_BODY_ID",
    "SUPPORTED_FEATURE_TOGGLE_IDS",
    "CharacterAppearance",
    "CharacterBuild",
    "ResolvedCharacterBuild",
    "create_character",
    "prepare_character",
    "resolve_character_build",
]
