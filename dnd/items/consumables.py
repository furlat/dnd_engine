from dnd.core.events import Healing
from dnd.spells.spell_utils import fire_heal_roll_result
"""Canonical Neurodragon consumables and their definition-owned behavior."""

from functools import partial
from types import MappingProxyType
from typing import ClassVar, Optional, Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from dnd.actions import (
    entity_action_economy_cost_applier,
    entity_action_economy_cost_evaluator,
)
from dnd.blocks.base_item import UsableItem
from dnd.blocks.equipment import Weapon
from dnd.conditions import Concentrating, GreaterInvisibilityEffect
from dnd.core.action_types import ActionPresentationKind, ActionSelection
from dnd.types.discovery import ActorScan
from dnd.core.base_actions import (
    ActionEvent,
    ActionSelfSetupProfile,
    ActionSetupDuration,
    ActionSetupMaintenanceFailure,
    ActionSetupMaintenanceProfile,
    ActionSetupMaintenanceTrigger,
    BaseAction,
    Cost,
    TargetType,
)
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition, Duration
from dnd.core.condition_types import (
    ConditionCategory,
    ConditionTag,
    DurationType,
)
from dnd.core.content.descriptors import (
    ContentDescriptorSpec,
    ContentOrdering,
    ContentPresentation,
    ContentVisibility,
)
from dnd.core.content.dependencies import (
    ContentDependency,
    ContentDependencyPhase,
    ContentDependencyRelation,
)
from dnd.core.content.identities import ContentDefinitionKind
from dnd.core.content.provenance import (
    ContentFidelity,
    ContentProvenance,
    ContentProvenanceRelation,
    ContentReviewStatus,
)
from dnd.core.content.registration import (
    behavior_identity,
    get_content_declaration,
)
from dnd.core.content.runtime import (
    RuntimeBehaviorKind,
    bind_runtime_behavior_child,
)
from dnd.core.equipment_types import WeaponSlot
from dnd.core.events import Damage, Event, EventPhase, EventType, EventHandler, Trigger, DamageRollResultEvent
from dnd.core.saving_throw_types import SavingThrowContext, SavingThrowEffectTag
from dnd.core.dice import AttackOutcome
from dnd.core.creature_types import DamageType
from dnd.core.item_types import ItemEffectPresentationState
from dnd.core.values import ModifiableValue, parts
from dnd.entity import Entity
from dnd.spells.divination import TrueSeeingEffect
from dnd.spells.transmutation import HasteEffect
from dnd.core.base_object import empty_list


BASIC_POISON_APPLY_SEMANTIC_KEY = "content.neurodragon:action:action.consumable.weapon_coat.basic_poison.apply@1"
BASIC_POISON_CONDITION_SEMANTIC_KEY = "content.neurodragon:condition:condition.consumable.weapon_coat.basic_poison@1"
ASSASSIN_POISON_APPLY_SEMANTIC_KEY = "content.neurodragon:action:action.consumable.weapon_coat.assassin_poison.apply@1"
ASSASSIN_POISON_CONDITION_SEMANTIC_KEY = "content.neurodragon:condition:condition.consumable.weapon_coat.assassin_poison@1"


HEALING_POTION_DRINK_SEMANTIC_KEY = (
    "content.neurodragon:action:"
    "action.consumable.healing_potion.drink@1"
)
FIRE_WEAPON_COAT_APPLY_SEMANTIC_KEY = (
    "content.neurodragon:action:"
    "action.consumable.weapon_coat.fire.apply@1"
)
LIGHTNING_WEAPON_COAT_APPLY_SEMANTIC_KEY = (
    "content.neurodragon:action:"
    "action.consumable.weapon_coat.lightning.apply@1"
)
CONCENTRATION_FIRE_WEAPON_COAT_APPLY_SEMANTIC_KEY = (
    "content.neurodragon:action:"
    "action.consumable.weapon_coat.concentration_fire.apply@1"
)
TIMED_FIRE_WEAPON_COAT_APPLY_SEMANTIC_KEY = (
    "content.neurodragon:action:"
    "action.consumable.weapon_coat.timed_fire.apply@1"
)
GREATER_INVISIBILITY_POTION_DRINK_SEMANTIC_KEY = (
    "content.neurodragon:action:"
    "action.consumable.potion_greater_invisibility.drink@1"
)
HASTE_POTION_DRINK_SEMANTIC_KEY = (
    "content.neurodragon:action:"
    "action.consumable.potion_haste.drink@1"
)
FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY = (
    "content.neurodragon:condition:"
    "condition.consumable.weapon_coat.fire@1"
)
LIGHTNING_WEAPON_COAT_CONDITION_SEMANTIC_KEY = (
    "content.neurodragon:condition:"
    "condition.consumable.weapon_coat.lightning@1"
)
CONCENTRATION_FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY = (
    "content.neurodragon:condition:"
    "condition.consumable.weapon_coat.concentration_fire@1"
)
TIMED_FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY = (
    "content.neurodragon:condition:"
    "condition.consumable.weapon_coat.timed_fire@1"
)



def append_saved_poison(event: DamageRollResultEvent, *, dc: int,
        die: Literal[4,6,8,10,12,20], name: str, bonus: ModifiableValue,
        cause_id: str, effect_id: str, dice_count: int = 1,
        half_on_save: bool = False) -> DamageRollResultEvent:
    attacker = Entity.get(event.source_entity_uuid) if event.source_entity_uuid else None
    target = Entity.get(event.target_entity_uuid) if event.target_entity_uuid else None
    if attacker is None or target is None or event.canceled:
        return event
    request = attacker.create_saving_throw_request(target.uuid,"constitution",dc,parent_event=event.uuid,
        saving_throw_context=SavingThrowContext(cause_id=cause_id,effect_id=effect_id,
            is_magical=False,effect_tags=(SavingThrowEffectTag.POISON,)))
    _,_,saved = target.saving_throw(request)
    if saved and not half_on_save:
        return event
    damage = Damage(name=name,source_entity_uuid=attacker.uuid,target_entity_uuid=target.uuid,
        damage_dice=die,dice_numbers=dice_count,damage_type=DamageType.POISON,damage_bonus=parts(bonus))
    roll = damage.get_dice(AttackOutcome.HIT).roll
    packet_index = len(event.damage_packets)
    result = event.append_damage_roll(damage, roll, name, "Poison Constitution save")
    if saved:
        return result.replace_roll(packet_index, roll.model_copy(update={"total": roll.total // 2}),
            name, "Successful poison Constitution save halves damage")
    return result


def _provenance(display_name: str) -> ContentProvenance:
    """Return reviewed original-content provenance for one consumable root."""
    return ContentProvenance(
        primary_source_id="neurodragon.original_b2b3930",
        source_anchor=(
            "Neurodragon original content baseline: "
            f"{display_name}"
        ),
        relation=ContentProvenanceRelation.ORIGINAL_CONTENT,
        fidelity=ContentFidelity.COMPLETE,
        review_status=ContentReviewStatus.REVIEWED,
        notes="Original consumable mechanics preserved exactly.",
    )


def _consumable_action_identity(
    *,
    content_id: str,
    display_name: str,
    description: str,
    sort_order: int,
    applied_condition_types: tuple[type[BaseCondition], ...] = (),
    provenance: ContentProvenance | None = None,
):
    """Declare one original action before its providing item factory."""
    return behavior_identity(
        definition_kind=ContentDefinitionKind.ACTION,
        runtime_behavior_kind=RuntimeBehaviorKind.ACTION,
        pack_id="content.neurodragon",
        content_id=content_id,
        version=1,
        descriptor=ContentDescriptorSpec(
            display_name=display_name,
            description=description,
            tags=("action", "consumable"),
            visibility=ContentVisibility.PUBLIC,
            presentation=ContentPresentation(
                icon_key=content_id,
                visual_variant_key=content_id,
                vfx_profile=content_id,
                ui_group="actions.consumable",
            ),
            ordering=ContentOrdering(
                sort_group="actions.consumable",
                sort_order=sort_order,
            ),
        ),
        provenance=provenance or _provenance(display_name),
        dependencies=tuple(
            ContentDependency(
                relation=ContentDependencyRelation.APPLIES_CONDITION,
                target_ref=get_content_declaration(condition_type).ref,
                phase=ContentDependencyPhase.RUNTIME_REFERENCE,
                notes=(
                    "Applied by this exact consumable action through an "
                    "authenticated runtime behavior binding."
                ),
            )
            for condition_type in applied_condition_types
        ),
    )


def _consumable_condition_identity(
    *,
    content_id: str,
    display_name: str,
    description: str,
    sort_order: int,
    provenance: ContentProvenance | None = None,
):
    """Declare one exact player-visible consumable condition."""
    return behavior_identity(
        definition_kind=ContentDefinitionKind.CONDITION,
        runtime_behavior_kind=RuntimeBehaviorKind.CONDITION,
        pack_id="content.neurodragon",
        content_id=content_id,
        version=1,
        descriptor=ContentDescriptorSpec(
            display_name=display_name,
            description=description,
            tags=("condition", "consumable", "weapon_coat"),
            visibility=ContentVisibility.PUBLIC,
            presentation=ContentPresentation(
                icon_key=content_id,
                visual_variant_key=content_id,
                vfx_profile=content_id,
                ui_group="conditions.condition",
            ),
            ordering=ContentOrdering(
                sort_group="conditions.condition",
                sort_order=sort_order,
            ),
        ),
        provenance=provenance or _provenance(display_name),
    )


class _PotionDrinkAction(BaseAction):
    """Shared videogame rule for drinking a potion as a bonus action."""

    costs: list[Cost] = Field(
        default_factory=lambda: [
            Cost(
                name="Drink Potion Cost",
                cost_type="bonus_actions",
                cost=1,
                evaluator=entity_action_economy_cost_evaluator,
            )
        ],
        description="One bonus action consumed by every potion-drinking action.",
    )
    presentation_kind: ActionPresentationKind = Field(
        default=ActionPresentationKind.DRINK,
        description="Tells presentation clients to render a potion-drinking action.",
    )

    def _apply_costs(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        """Commit the potion's bonus-action cost before execution."""
        return entity_action_economy_cost_applier(
            execution_event,
            self.source_entity_uuid,
        )


@_consumable_action_identity(
    content_id="action.item.potion_healing.drink",
    display_name="Drink Healing Potion",
    description="Drink the potion to recover hit points.",
    sort_order=10,
)
class _DrinkHealingPotionAction(_PotionDrinkAction):
    """Drink a potion to heal."""

    name: str = Field(
        default="Drink Potion",
        description="Action name for drinking this potion.",
    )
    description: str = Field(
        default="Drinks a healing potion",
        description="Action description shown for potion use.",
    )
    semantic_key: str = Field(default=HEALING_POTION_DRINK_SEMANTIC_KEY)
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Healing potions target the user.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the potion item this action consumes.",
    )
    heal_amount: int = Field(
        default=7,
        description="Hit points restored by this potion action.",
    )

    healing_dice_count: int = Field(default=0,ge=0)

    def get_fixed_healing(self) -> Optional[int]:
        """Return the potion's deterministic restoration amount."""
        return self.heal_amount if self.healing_dice_count == 0 else None

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity:
            return execution_event.cancel(status_message="Entity not found")
        amount = self.heal_amount
        if self.healing_dice_count:
            healing=Healing(source_entity_uuid=entity.uuid,target_entity_uuid=entity.uuid,healing_dice=4,
                dice_numbers=self.healing_dice_count,healing_bonus=parts(ModifiableValue(use_register=False, source_entity_uuid=entity.uuid,base=self.heal_amount)))
            amount=fire_heal_roll_result(entity.uuid,entity.uuid,healing,execution_event,"Healing Potion").total
        entity.receive_healing(
            amount,
            entity.uuid,
            source_description="Potion of Healing",
            parent_event=execution_event.uuid,
        )
        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message=f"Healed {self.heal_amount} HP",
        )
        return effect.with_updates(
            status_message="Drank healing potion",
        )


class _HealingPotion(UsableItem):
    """Potion of Healing. Single use, consumable. Stacks up to 10."""

    is_magical: bool = True
    name: str = Field(
        default="Potion of Healing",
        description="Display name for the healing potion.",
    )
    is_pickable: bool = Field(
        default=True,
        description="Healing potions can be picked up.",
    )
    map_char: str = Field(
        default="\u03b8",
        description="Map glyph for the healing potion.",
    )
    is_consumable: bool = Field(
        default=True,
        description=(
            "Healing potions are destroyed when their final charge is used."
        ),
    )
    charges: int = Field(
        default=1,
        description="Current charges for the top potion in the stack.",
    )
    max_charges: int = Field(
        default=1,
        description="Maximum charges for each potion in the stack.",
    )
    max_stack: int = Field(
        default=10,
        description="Maximum number of healing potions in one stack.",
    )


def _saved_coat_damage(event: Event, source_entity_uuid: UUID, *, weapon_uuid: UUID,
                       dc: int, die: Literal[4, 6, 8, 10, 12, 20], name: str,
                       bonus: ModifiableValue, cause_id: str, effect_id: str,
                       dice_count: int, half_on_save: bool) -> Event | None:
    if not isinstance(event, DamageRollResultEvent) or event.canceled or event.attack_outcome not in (AttackOutcome.HIT, AttackOutcome.CRIT):
        return None
    if event.attack_kind != "weapon" or event.source_item_uuid != weapon_uuid:
        return None
    return append_saved_poison(event,dc=dc,die=die,name=name,bonus=bonus,
        cause_id=cause_id, effect_id=effect_id, dice_count=dice_count, half_on_save=half_on_save)


class _WeaponCoatCondition(BaseCondition):
    """Shared internal mechanic for authored weapon-coat conditions."""

    replaces_semantic_keys: ClassVar[frozenset[str]] = frozenset({
        "condition.consumable.weapon_coat.basic_poison", "condition.consumable.weapon_coat.assassin_poison",
        "condition.consumable.weapon_coat.fire", "condition.consumable.weapon_coat.lightning",
        "condition.consumable.weapon_coat.concentration_fire", "condition.consumable.weapon_coat.timed_fire",
    })

    name: str = Field(
        default="Weapon Coat",
        description="Internal shared condition name.",
    )
    description: str = Field(
        default=(
            "The coated weapon deals an extra 1d6 damage of the coat's type "
            "on a hit."
        ),
        description="Rules-facing summary for the active weapon coat.",
    )
    condition_category: ConditionCategory = Field(
        default=ConditionCategory.INTERNAL,
        description="The shared implementation base is never player-visible.",
    )
    coated_weapon_uuid: Optional[UUID] = Field(
        default=None,
        description="Weapon UUID that received the extra damage packet.",
    )
    damage_contribution_uuid: Optional[UUID] = None
    last_duration_interval: Optional[tuple[UUID, int]] = None
    coat_damage_die: Literal[4, 6, 8, 10, 12, 20] = 6
    coat_damage_dice_count: int = Field(default=1, ge=1)
    coat_save_dc: int | None = Field(default=None, gt=0)
    coat_half_on_save: bool = False
    coat_poison_effect_id: str = "item.basic_poison.hit"

    @model_validator(mode="after")
    def validate_damage_profile(self) -> Self:
        if self.coat_save_dc is None and (self.coat_damage_die != 6 or self.coat_damage_dice_count != 1 or self.coat_half_on_save):
            raise ValueError("Unconditional coat retains its existing 1d6 packet")
        if self.coat_save_dc is not None and self.coat_damage_type is not DamageType.POISON:
            raise ValueError("Save-gated coat requires poison damage")
        return self


    def snapshot_item_effect(self) -> ItemEffectPresentationState | None:
        if self.damage_contribution_uuid is None:
            return None
        return ItemEffectPresentationState(duration=self.duration.snapshot_summary(),
            effect_uuid=self.uuid, contribution_uuid=self.damage_contribution_uuid,
            behavior_id=self.get_semantic_key(), damage_type=self.coat_damage_type,
            display_name=self.name, description=self.description,
            applied_source_event_cursor=self.applied_source_event_cursor,
        )

    def progress_for_interval(self, interval: Optional[tuple[UUID, int]]) -> bool:
        """Count an existing encounter round once despite changes of holder/location."""
        if interval is not None:
            if self.last_duration_interval == interval:
                return False
            self.last_duration_interval = interval
        return self.progress()

    coat_damage_type: DamageType = Field(
        default=DamageType.FIRE,
        description="Damage type added by the coat.",
    )

    def _apply(
        self,
        declaration_event: Event,
    ) -> tuple[
        list[tuple[UUID, UUID]],
        list[UUID],
        list[UUID],
        list[UUID],
        Optional[Event],
    ]:
        if not self.target_entity_uuid:
            return [], [], [], [], declaration_event.cancel(
                status_message="No target",
            )
        if not self.coated_weapon_uuid:
            return [], [], [], [], declaration_event.cancel(
                status_message="No weapon specified",
            )
        weapon = BaseBlock.get(self.coated_weapon_uuid)
        if not isinstance(weapon, Weapon) or self.target_entity_uuid != weapon.uuid:
            return [], [], [], [], declaration_event.cancel(
                status_message="Weapon not found",
            )

        handlers = []
        bonus_mv = ModifiableValue(source_entity_uuid=weapon.uuid,
            base=0, name=f"{self.name} Bonus")
        self.damage_contribution_uuid = bonus_mv.uuid
        if self.coat_save_dc is None:
            weapon.extra_damage_dices.append(self.coat_damage_die)
            weapon.extra_damage_dices_numbers.append(1)
            weapon.extra_damage_bonus.append(bonus_mv)
            weapon.extra_damage_type.append(self.coat_damage_type)
        else:
            handler = EventHandler(name=self.name, source_entity_uuid=weapon.uuid,
                trigger_conditions=[Trigger(event_type=EventType.DAMAGE_ROLL_RESULT,
                    event_phase=EventPhase.EFFECT, event_source_item_uuid=weapon.uuid)],
                event_processor=partial(_saved_coat_damage, weapon_uuid=weapon.uuid,
                    dc=self.coat_save_dc, die=self.coat_damage_die, name=self.name, bonus=bonus_mv,
                    cause_id=get_content_declaration(type(self)).ref.content_id,
                    effect_id=self.coat_poison_effect_id, dice_count=self.coat_damage_dice_count,
                    half_on_save=self.coat_half_on_save))
            bind_runtime_behavior_child(handler, provider_binding=self.behavior_binding, runtime_owner_uuid=weapon.uuid)
            weapon.add_event_handler(handler)
            handlers.append(handler.uuid)

        effect = declaration_event.phase_to(
            EventPhase.EFFECT,
            update={"condition": self},
            status_message=(
                f"Weapon coated with {self.coat_damage_type.value}"
            ),
        )
        return [], handlers, [], [], effect

    def _release_owned_runtime_state(self, *, parent_event: Optional[Event] = None) -> None:
        """Remove only this packet on ordinary cleanup or provisional rollback."""
        if self.coated_weapon_uuid:
            weapon = BaseBlock.get(self.coated_weapon_uuid)
            if weapon and isinstance(weapon, Weapon):
                for index in range(len(weapon.extra_damage_type) - 1, -1, -1):
                    if (
                        weapon.extra_damage_bonus[index].uuid
                        == self.damage_contribution_uuid
                    ):
                        weapon.extra_damage_dices.pop(index)
                        weapon.extra_damage_dices_numbers.pop(index)
                        bonus = weapon.extra_damage_bonus.pop(index)
                        ModifiableValue.unregister(bonus.uuid)
                        weapon.extra_damage_type.pop(index)
                        break
        if self.coat_save_dc is not None and self.damage_contribution_uuid is not None:
            bonus = ModifiableValue.get(self.damage_contribution_uuid)
            if bonus is not None:
                ModifiableValue.unregister(bonus.uuid)
        self.damage_contribution_uuid = None
        super()._release_owned_runtime_state(parent_event=parent_event)


@_consumable_condition_identity(
    content_id="condition.consumable.weapon_coat.fire",
    display_name="Flaming Coat",
    description=(
        "The coated weapon deals an extra 1d6 fire damage on a hit."
    ),
    sort_order=10,
)
class _FireWeaponCoatCondition(_WeaponCoatCondition):
    """Permanent fire coating applied by the basic flame coat."""

    name: str = Field(default="Flaming Coat")
    description: str = Field(
        default="The coated weapon deals an extra 1d6 fire damage on a hit.",
    )
    condition_category: ConditionCategory = Field(
        default=ConditionCategory.CONDITION,
    )
    coat_damage_type: DamageType = Field(default=DamageType.FIRE)


@_consumable_condition_identity(
    content_id="condition.consumable.weapon_coat.lightning",
    display_name="Lightning Coat",
    description=(
        "The coated weapon deals an extra 1d6 lightning damage on a hit."
    ),
    sort_order=20,
)
class _LightningWeaponCoatCondition(_WeaponCoatCondition):
    """Permanent lightning coating."""

    name: str = Field(default="Lightning Coat")
    description: str = Field(
        default=(
            "The coated weapon deals an extra 1d6 lightning damage on a hit."
        ),
    )
    condition_category: ConditionCategory = Field(
        default=ConditionCategory.CONDITION,
    )
    coat_damage_type: DamageType = Field(default=DamageType.LIGHTNING)


@_consumable_condition_identity(
    content_id="condition.consumable.weapon_coat.concentration_fire",
    display_name="Flaming Coat",
    description=(
        "The coated weapon deals an extra 1d6 fire damage on a hit while "
        "its source maintains concentration."
    ),
    sort_order=30,
)
class _ConcentrationFireWeaponCoatCondition(_WeaponCoatCondition):
    """Fire coating linked to a concentration condition."""

    name: str = Field(default="Flaming Coat")
    description: str = Field(
        default=(
            "The coated weapon deals an extra 1d6 fire damage on a hit while "
            "its source maintains concentration."
        ),
    )
    condition_category: ConditionCategory = Field(
        default=ConditionCategory.CONDITION,
    )
    coat_damage_type: DamageType = Field(default=DamageType.FIRE)


@_consumable_condition_identity(
    content_id="condition.consumable.weapon_coat.timed_fire",
    display_name="Flaming Coat",
    description=(
        "The coated weapon deals an extra 1d6 fire damage on a hit until "
        "the coating's authored duration expires."
    ),
    sort_order=40,
)
class TimedFireWeaponCoatCondition(_WeaponCoatCondition):
    """Round-limited fire coating."""

    name: str = Field(default="Flaming Coat")
    description: str = Field(
        default=(
            "The coated weapon deals an extra 1d6 fire damage on a hit until "
            "the coating's authored duration expires."
        ),
    )
    condition_category: ConditionCategory = Field(
        default=ConditionCategory.CONDITION,
    )
    coat_damage_type: DamageType = Field(default=DamageType.FIRE)


@_consumable_condition_identity(
    content_id="condition.consumable.weapon_coat.basic_poison", display_name="Basic Poison",
    description="DC10 Constitution on hit, 1d4 poison on failure; no Poisoned condition.", sort_order=50)
class _BasicPoisonWeaponCoatCondition(_WeaponCoatCondition):
    name: str = "Basic Poison"
    description: str = "DC10 Constitution on hit, 1d4 poison on failure; no Poisoned condition."
    condition_category: ConditionCategory = ConditionCategory.CONDITION
    coat_damage_type: DamageType = DamageType.POISON
    coat_damage_die: Literal[4, 6, 8, 10, 12, 20] = 4
    coat_save_dc: int | None = Field(default=10, gt=0)


@_consumable_condition_identity(
    content_id="condition.consumable.weapon_coat.assassin_poison",
    display_name="Assassin Poison",
    description="DC15 Constitution on hit, 7d6 poison damage, half on success; no Poisoned condition.",
    sort_order=60,
    provenance=ContentProvenance(
        primary_source_id="wotc.srd_5_1_cc",
        source_anchor="SRD 5.1 (CC-BY-4.0), Appendix MM-B: Assassin weapon poison rider.",
        relation=ContentProvenanceRelation.COMPATIBLE_ADAPTATION,
        adapted_from_source_id="wotc.srd_5_1_cc",
        fidelity=ContentFidelity.PARTIAL,
        review_status=ContentReviewStatus.REVIEWED,
        notes="Exact damage/save payload supplied through a finite weapon-coating dose; kit supply and lifetime are authored separately.",
    ),
)
class _AssassinPoisonWeaponCoatCondition(_WeaponCoatCondition):
    name: str = "Assassin Poison"
    description: str = "DC15 Constitution on hit, 7d6 poison damage, half on success; no Poisoned condition."
    condition_category: ConditionCategory = ConditionCategory.CONDITION
    coat_damage_type: DamageType = DamageType.POISON
    coat_damage_die: Literal[4, 6, 8, 10, 12, 20] = 6
    coat_damage_dice_count: int = 7
    coat_save_dc: int | None = Field(default=15, gt=0)
    coat_half_on_save: bool = True
    coat_poison_effect_id: str = "item.assassin_poison.hit"


_WEAPON_COAT_CONDITION_TYPES_BY_SEMANTIC_KEY = MappingProxyType({
    BASIC_POISON_CONDITION_SEMANTIC_KEY: _BasicPoisonWeaponCoatCondition,
    ASSASSIN_POISON_CONDITION_SEMANTIC_KEY: _AssassinPoisonWeaponCoatCondition,
    FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY:
        _FireWeaponCoatCondition,
    LIGHTNING_WEAPON_COAT_CONDITION_SEMANTIC_KEY:
        _LightningWeaponCoatCondition,
    CONCENTRATION_FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY:
        _ConcentrationFireWeaponCoatCondition,
    TIMED_FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY:
        TimedFireWeaponCoatCondition,
})
if any(
    get_content_declaration(condition_type).ref.identity_key != semantic_key
    for semantic_key, condition_type
    in _WEAPON_COAT_CONDITION_TYPES_BY_SEMANTIC_KEY.items()
):
    raise ValueError("Weapon-coat condition identity map is inconsistent")


@_consumable_action_identity(
    content_id="action.item.weapon_coat.apply",
    display_name="Coat Main Hand",
    description=(
        "Apply the carried weapon coating to the active main-hand weapon."
    ),
    sort_order=20,
    applied_condition_types=tuple(
        _WEAPON_COAT_CONDITION_TYPES_BY_SEMANTIC_KEY.values()
    ),
)
class _ApplyWeaponCoatAction(BaseAction):
    """Apply weapon coat to a specific weapon slot."""
    creates = (Concentrating, _ConcentrationFireWeaponCoatCondition, _BasicPoisonWeaponCoatCondition, _AssassinPoisonWeaponCoatCondition, _LightningWeaponCoatCondition, TimedFireWeaponCoatCondition, _FireWeaponCoatCondition)

    name: str = Field(
        default="Coat Main Hand",
        description="Action name for applying a weapon coat.",
    )
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Weapon coats target the acting entity.",
    )
    costs: list[Cost] = Field(
        default_factory=empty_list,
        description="Authored action-economy cost for coat application.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the coat item being consumed.",
    )
    weapon_slot: str = Field(
        default="MELEE_MAIN",
        description="Equipment weapon slot to coat.",
    )
    coat_duration: Optional[int] = Field(
        default=None,
        description="Duration in rounds; `None` creates a permanent coat.",
    )
    use_concentration: bool = Field(
        default=False,
        description="Whether applying the coat also creates concentration.",
    )
    coat_damage_type: DamageType = Field(
        default=DamageType.FIRE,
        description="Damage type added to the coated weapon.",
    )
    condition_semantic_key: str = Field(
        default=FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY,
        description="Stable definition identity of the applied coat condition.",
    )

    def _apply_costs(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        return entity_action_economy_cost_applier(execution_event, self.source_entity_uuid)

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity:
            return "Entity not found"
        weapon = entity.equipment._get_weapon_by_slot(WeaponSlot(self.weapon_slot))
        if not weapon or not isinstance(weapon, Weapon):
            return "No weapon in slot"
        return None

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity:
            return execution_event.cancel(status_message="Entity not found")
        slot = WeaponSlot(self.weapon_slot)
        weapon = entity.equipment._get_weapon_by_slot(slot)
        if not weapon or not isinstance(weapon, Weapon):
            return execution_event.cancel(status_message="No weapon in slot")

        effect = execution_event.phase_to(EventPhase.EFFECT, status_message="Applying weapon coating")
        if effect.canceled:
            return effect
        if entity.equipment.get_weapon(slot) is not weapon or weapon.owner_uuid != entity.uuid:
            return effect.cancel(status_message="Weapon is no longer held by the applicator")

        if self.coat_duration is not None:
            duration = Duration(
                duration=self.coat_duration,
                duration_type=DurationType.ROUNDS,
                source_entity_uuid=self.source_entity_uuid,
                target_entity_uuid=weapon.uuid,
            )
        else:
            duration = Duration(
                duration_type=DurationType.PERMANENT,
                source_entity_uuid=self.source_entity_uuid,
                target_entity_uuid=weapon.uuid,
            )

        condition_type = (
            _WEAPON_COAT_CONDITION_TYPES_BY_SEMANTIC_KEY.get(
                self.condition_semantic_key,
            )
        )
        if condition_type is None:
            return execution_event.cancel(
                status_message="Unknown weapon-coat condition identity",
            )
        coat = condition_type(
            source_entity_uuid=self.source_entity_uuid,
            target_entity_uuid=weapon.uuid,
            coated_weapon_uuid=weapon.uuid,
            last_duration_interval=entity.turn_duration_interval,
            coat_damage_type=self.coat_damage_type,
            duration=duration,
        )
        bind_runtime_behavior_child(
            coat,
            provider_binding=self.behavior_binding,
            runtime_owner_uuid=weapon.uuid,
        )
        concentration = (
            Concentrating(
                source_entity_uuid=self.source_entity_uuid,
                target_entity_uuid=self.source_entity_uuid,
                spell_name=f"{coat.name} Weapon",
            ) if self.use_concentration else None
        )
        try:
            applied = weapon.add_condition(
                coat, parent_event=effect,
                required_condition=(entity, concentration) if concentration is not None else None,
            )
        finally:
            if concentration is not None and not concentration.applied:
                entity._discard_uncommitted_condition_tree(concentration)
        if applied is None or applied.canceled or not coat.applied:
            return effect.cancel(status_message="Weapon coating could not be applied")
        if concentration is not None:
            concentration.add_linked_condition(weapon.uuid, coat.uuid)

        return effect.with_updates(
            status_message=(
                f"Weapon coated with {self.coat_damage_type.value}"
            ),
        )


class _WeaponCoat(UsableItem):
    """Single-use weapon coat, stackable by exact recipe."""

    name: str = Field(
        default="Weapon Coat of Flame",
        description="Display name for the weapon coat item.",
    )
    is_pickable: bool = Field(
        default=True,
        description="Weapon coats can be picked up.",
    )
    is_consumable: bool = Field(
        default=True,
        description="Weapon coats are consumed when applied.",
    )
    charges: int = Field(
        default=1,
        description="Current charges for the top coat in the stack.",
    )
    max_charges: int = Field(
        default=1,
        description="Maximum charges for each coat item.",
    )
    max_stack: int = Field(
        default=10,
        description="Maximum number of coats in one stack.",
    )


@_consumable_action_identity(
    content_id="action.item.potion_greater_invisibility.drink",
    display_name="Drink Greater Invisibility Potion",
    description="Drink the potion to gain its greater-invisibility effect.",
    sort_order=30,
)
class _DrinkGreaterInvisibilityPotionAction(_PotionDrinkAction):
    """Drink a potion to gain Greater Invisibility."""
    creates = (GreaterInvisibilityEffect,)

    name: str = Field(
        default="Drink Greater Invisibility Potion",
        description="Action name for drinking this potion.",
    )
    description: str = Field(
        default=(
            "Drink to become invisible "
            "(Stealth check to maintain on attack/cast)"
        ),
        description="Action description shown for greater invisibility potions.",
    )
    semantic_key: str = Field(
        default=GREATER_INVISIBILITY_POTION_DRINK_SEMANTIC_KEY,
    )
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Greater invisibility potions target the user.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the potion item being consumed.",
    )

    def get_self_setup_profile(self) -> ActionSelfSetupProfile:
        """Return the typed combat consequences of greater invisibility."""
        actor = Entity.get(self.source_entity_uuid)
        if actor is None:
            return None
        stealth_bonus = actor.skill_bonus(
            target_entity_uuid=None,
            skill_name="stealth",
        )
        return ActionSelfSetupProfile(
            semantic_id="setup.greater_invisibility",
            duration=ActionSetupDuration.UNTIL_REMOVED,
            condition_fact_ids=("actor.condition.invisible",),
            active_condition_semantic_keys=frozenset({
                "dnd.conditions.GreaterInvisibilityEffect",
            }),
            grants_outgoing_attack_advantage=True,
            grants_incoming_attack_disadvantage=True,
            grants_invisibility=True,
            maintenance=ActionSetupMaintenanceProfile(
                trigger=ActionSetupMaintenanceTrigger.REVEALING_ACTION,
                skill_name="stealth",
                initial_dc=15,
                dc_increment_per_success=1,
                check_bonus=stealth_bonus.normalized_score,
                check_advantage=stealth_bonus.advantage,
                failure=ActionSetupMaintenanceFailure.REMOVE_SETUP,
            ),
        )

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity or not isinstance(entity, Entity):
            return execution_event.cancel(status_message="Entity not found")

        invis_effect = GreaterInvisibilityEffect(
            source_entity_uuid=entity.uuid,
            target_entity_uuid=entity.uuid,
            tags={ConditionTag.MAGICAL},
        )
        entity.add_condition(invis_effect, parent_event=execution_event)

        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message=f"{entity.name} becomes invisible",
        )
        return effect.with_updates(
            status_message="Drank Potion of Greater Invisibility",
        )


@_consumable_action_identity(
    content_id="action.item.potion_true_seeing.drink",
    display_name="Drink True Seeing Potion",
    description="Drink the potion to gain truesight for ten rounds.",
    sort_order=35,
    provenance=ContentProvenance(
        primary_source_id="wotc.srd_5_1_cc",
        source_anchor="SRD 5.1 (CC-BY-4.0), True Seeing; recovery potion delivery, 2026-09-12",
        relation=ContentProvenanceRelation.DERIVED_CONTENT,
        fidelity=ContentFidelity.PARTIAL,
        review_status=ContentReviewStatus.REVIEWED,
        notes=("New Neurodragon potion added during recovery, not a baseline item. "
               "Reuses the existing True Seeing effect: truesight 120 feet for ten rounds; "
               "one consumable charge and the established potion bonus-action cost."),
    ),
)
class _DrinkTrueSeeingPotionAction(_PotionDrinkAction):
    """Drink a new recovery potion through the established True Seeing effect."""
    creates = (TrueSeeingEffect,)

    name: str = Field(default="Drink True Seeing Potion", description="Potion action name.")
    description: str = Field(default="Gain truesight 120ft for ten rounds", description="Potion effect.")
    target_type: TargetType = Field(default=TargetType.SELF, description="The drinker receives the effect.")
    source_item_uuid: Optional[UUID] = Field(default=None, description="Consumed potion identity.")

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if entity is None:
            return execution_event.cancel(status_message="Entity not found")
        effect = TrueSeeingEffect(source_entity_uuid=entity.uuid, target_entity_uuid=entity.uuid,
                                  duration=Duration(duration_type=DurationType.ROUNDS, duration=10))
        bind_runtime_behavior_child(effect, provider_binding=self.behavior_binding, runtime_owner_uuid=entity.uuid)
        entity.add_condition(effect, parent_event=execution_event)
        return execution_event.phase_to(EventPhase.EFFECT, status_message="Drank Potion of True Seeing")


class _PotionOfGreaterInvisibility(UsableItem):
    """Potion of Greater Invisibility. Single use, consumable."""

    is_magical: bool = True
    name: str = Field(
        default="Potion of Greater Invisibility",
        description="Display name for the potion.",
    )
    is_pickable: bool = Field(
        default=True,
        description="Greater invisibility potions can be picked up.",
    )
    map_char: str = Field(
        default="\u03b8",
        description="Map glyph for the potion.",
    )
    is_consumable: bool = Field(
        default=True,
        description="The potion is consumed when used.",
    )
    charges: int = Field(
        default=1,
        description="Current charges for the top potion in the stack.",
    )
    max_charges: int = Field(
        default=1,
        description="Maximum charges for each potion.",
    )
    max_stack: int = Field(
        default=5,
        description="Maximum number of potions in one stack.",
    )


@_consumable_action_identity(
    content_id="action.item.potion_haste.drink",
    display_name="Drink Haste Potion",
    description="Drink the potion to gain its haste effect.",
    sort_order=40,
)
class _DrinkHastePotionAction(_PotionDrinkAction):
    """Drink a potion to gain Haste without concentration."""
    creates = (HasteEffect,)

    name: str = Field(
        default="Drink Haste Potion",
        description="Action name for drinking this potion.",
    )
    description: str = Field(
        default=(
            "Drink to gain doubled speed, +2 AC, DEX advantage, and one "
            "restricted Haste action for 10 rounds; suffer lethargy when it ends"
        ),
        description="Action description shown for haste potions.",
    )
    semantic_key: str = Field(default=HASTE_POTION_DRINK_SEMANTIC_KEY)
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Haste potions target the user.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the potion item being consumed.",
    )

    def get_self_setup_profile(self) -> ActionSelfSetupProfile:
        """Return the typed combat consequences of the current Haste effect."""
        actor = Entity.get(self.source_entity_uuid)
        if actor is None:
            return None
        _ = actor
        return ActionSelfSetupProfile(
            semantic_id="setup.haste",
            duration=ActionSetupDuration.UNTIL_REMOVED,
            maximum_duration_rounds=10,
            condition_fact_ids=("actor.condition.haste",),
            active_condition_semantic_keys=frozenset({
                "dnd.spells.transmutation.HasteEffect",
            }),
            armor_class_bonus=2,
            movement_speed_multiplier=2.0,
            extra_actions_per_turn=1,
            incapacitates_on_removal=True,
        )

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity or not isinstance(entity, Entity):
            return execution_event.cancel(status_message="Entity not found")

        haste = HasteEffect(
            source_entity_uuid=entity.uuid,
            target_entity_uuid=entity.uuid,
            caster_uuid=entity.uuid,
            tags={ConditionTag.MAGICAL},
        )
        haste.duration.duration_type = DurationType.ROUNDS
        haste.duration.duration = 10
        entity.add_condition(haste, parent_event=execution_event)

        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message=f"{entity.name} gains Haste",
        )
        return effect.with_updates(
            status_message="Drank Potion of Haste",
        )


class _PotionOfHaste(UsableItem):
    """Potion of Haste. Single use, consumable."""

    is_magical: bool = True
    name: str = Field(
        default="Potion of Haste",
        description="Display name for the potion.",
    )
    is_pickable: bool = Field(
        default=True,
        description="Haste potions can be picked up.",
    )
    map_char: str = Field(
        default="\u03b8",
        description="Map glyph for the potion.",
    )
    is_consumable: bool = Field(
        default=True,
        description="The potion is consumed when used.",
    )
    charges: int = Field(
        default=1,
        description="Current charges for the top potion in the stack.",
    )
    max_charges: int = Field(
        default=1,
        description="Maximum charges for each potion.",
    )
    max_stack: int = Field(
        default=5,
        description="Maximum number of potions in one stack.",
    )


def build_healing_potion(
    source_entity_uuid: UUID,
    *,
    stack_count: int = 1,
    heal_amount: int = 7,
    healing_dice_count: int = 0,
) -> UsableItem:
    """Construct a healing-potion stack directly."""
    if heal_amount < 0:
        raise ValueError("healing potion heal_amount cannot be negative")
    return _HealingPotion(
        source_entity_uuid=source_entity_uuid,
        item_id="consumable.healing_potion",
        use_action_templates=[_DrinkHealingPotionAction(
            source_entity_uuid=uuid4(),
            source_item_uuid=uuid4(),
            heal_amount=heal_amount, healing_dice_count=healing_dice_count,
            template=True,
        )],
        stack_id=f"healing_potion_{heal_amount}_{healing_dice_count}" if healing_dice_count else f"healing_potion_{heal_amount}",
        stack_count=stack_count,
    )


def build_haste_potion(source_entity_uuid: UUID) -> UsableItem:
    """Construct one Haste potion directly."""
    return _PotionOfHaste(
        source_entity_uuid=source_entity_uuid,
        item_id="consumable.potion_haste",
        use_action_templates=[_DrinkHastePotionAction(
            source_entity_uuid=uuid4(),
            source_item_uuid=uuid4(),
            template=True,
        )],
        stack_id="potion_of_haste",
    )


def build_greater_invisibility_potion(
    source_entity_uuid: UUID,
) -> UsableItem:
    """Construct one Greater Invisibility potion directly."""
    return _PotionOfGreaterInvisibility(
        source_entity_uuid=source_entity_uuid,
        item_id="consumable.potion_greater_invisibility",
        use_action_templates=[_DrinkGreaterInvisibilityPotionAction(
            source_entity_uuid=uuid4(),
            source_item_uuid=uuid4(),
            template=True,
        )],
        stack_id="potion_of_greater_invisibility",
    )


def build_true_seeing_potion(source_entity_uuid: UUID) -> UsableItem:
    """Compose the recovery potion from the existing usable-item data."""
    return UsableItem(
        source_entity_uuid=source_entity_uuid, item_id="consumable.potion_true_seeing",
        name="Potion of True Seeing", is_magical=True, is_pickable=True, map_char="\u03b8",
        is_consumable=True, charges=1, max_charges=1, max_stack=5,
        stack_id="potion_of_true_seeing",
        use_action_templates=[_DrinkTrueSeeingPotionAction(
            source_entity_uuid=uuid4(), source_item_uuid=uuid4(), template=True)],
    )


def _build_direct_weapon_coat(
    source_entity_uuid: UUID,
    *,
    item_id: str,
    display_name: str,
    damage_type: DamageType,
    action_id: str,
    condition_id: str,
    stack_id: str,
    include_off_hand: bool = True,
    include_ranged: bool = False,
    duration: Optional[int] = None,
    concentration: bool = False,
    application_cost: int = 0,
) -> UsableItem:
    """Construct one weapon coating from explicit mechanical facts."""
    slots = [("Coat Main Hand", WeaponSlot.MELEE_MAIN)]
    if include_off_hand:
        slots.append(("Coat Off Hand", WeaponSlot.MELEE_OFF))
    if include_ranged:
        slots.append(("Coat Ranged Main Hand", WeaponSlot.RANGED_MAIN))
        if include_off_hand:
            slots.append(("Coat Ranged Off Hand", WeaponSlot.RANGED_OFF))
    actions: list[BaseAction] = []
    for name, slot in slots:
        actions.append(_ApplyWeaponCoatAction(
            source_entity_uuid=uuid4(),
            source_item_uuid=uuid4(),
            name=name,
            costs=[Cost(name="Coating application", cost_type="actions", cost=application_cost, evaluator=entity_action_economy_cost_evaluator)] if application_cost else [],
            semantic_key=action_id,
            condition_semantic_key=condition_id,
            weapon_slot=slot.value,
            coat_damage_type=damage_type,
            coat_duration=duration,
            use_concentration=concentration,
            template=True,
        ))
    return _WeaponCoat(
        source_entity_uuid=source_entity_uuid,
        item_id=item_id,
        name=display_name,
        use_action_templates=actions,
        stack_id=stack_id,
    )


def build_basic_poison_weapon_coat(source_entity_uuid: UUID) -> UsableItem:
    return _build_direct_weapon_coat(source_entity_uuid,
        item_id="consumable.weapon_coat.basic_poison", display_name="Basic Poison",
        damage_type=DamageType.POISON, action_id=BASIC_POISON_APPLY_SEMANTIC_KEY,
        condition_id=BASIC_POISON_CONDITION_SEMANTIC_KEY, stack_id="weapon_coat_basic_poison",
        duration=10, application_cost=1)


def build_assassin_poison_weapon_coat(source_entity_uuid: UUID, *, duration: int | None = 10) -> UsableItem:
    """One finite dose using the current coating duration until a kit selects its lifetime."""
    return _build_direct_weapon_coat(source_entity_uuid,
        item_id="consumable.weapon_coat.assassin_poison", display_name="Assassin Poison",
        damage_type=DamageType.POISON, action_id=ASSASSIN_POISON_APPLY_SEMANTIC_KEY,
        condition_id=ASSASSIN_POISON_CONDITION_SEMANTIC_KEY, stack_id="weapon_coat_assassin_poison",
        duration=duration, application_cost=1, include_ranged=True)


def build_fire_weapon_coat(source_entity_uuid: UUID) -> UsableItem:
    return _build_direct_weapon_coat(
        source_entity_uuid,
        item_id="consumable.weapon_coat.fire",
        display_name="Weapon Coat of Flame",
        damage_type=DamageType.FIRE,
        action_id=FIRE_WEAPON_COAT_APPLY_SEMANTIC_KEY,
        condition_id=FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY,
        stack_id="weapon_coat_fire",
    )


def build_lightning_weapon_coat(source_entity_uuid: UUID) -> UsableItem:
    return _build_direct_weapon_coat(
        source_entity_uuid,
        item_id="consumable.weapon_coat.lightning",
        display_name="Weapon Coat of Lightning",
        damage_type=DamageType.LIGHTNING,
        action_id=LIGHTNING_WEAPON_COAT_APPLY_SEMANTIC_KEY,
        condition_id=LIGHTNING_WEAPON_COAT_CONDITION_SEMANTIC_KEY,
        stack_id="weapon_coat_lightning",
    )


def build_concentration_fire_weapon_coat(
    source_entity_uuid: UUID,
) -> UsableItem:
    return _build_direct_weapon_coat(
        source_entity_uuid,
        item_id="consumable.weapon_coat.concentration_fire",
        display_name="Concentrated Weapon Coat of Flame",
        damage_type=DamageType.FIRE,
        action_id=CONCENTRATION_FIRE_WEAPON_COAT_APPLY_SEMANTIC_KEY,
        condition_id=CONCENTRATION_FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY,
        stack_id="weapon_coat_fire",
        include_off_hand=False,
        concentration=True,
    )


def build_timed_fire_weapon_coat(
    source_entity_uuid: UUID,
    *,
    rounds: int = 3,
) -> UsableItem:
    if rounds < 1:
        raise ValueError("timed fire weapon coat rounds must be positive")
    return _build_direct_weapon_coat(
        source_entity_uuid,
        item_id="consumable.weapon_coat.timed_fire",
        display_name="Timed Weapon Coat of Flame",
        damage_type=DamageType.FIRE,
        action_id=TIMED_FIRE_WEAPON_COAT_APPLY_SEMANTIC_KEY,
        condition_id=TIMED_FIRE_WEAPON_COAT_CONDITION_SEMANTIC_KEY,
        stack_id="weapon_coat_fire",
        include_off_hand=False,
        duration=rounds,
    )
