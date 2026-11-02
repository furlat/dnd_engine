"""Shared spell utility functions.

Contains helpers used across multiple spell school modules to avoid
cross-spell-file imports.
"""

from dnd.types.position import WorldPosition
from dnd.core.spell_damage import roll_spell_damage, finalize_spell_damage_roll
from dnd.core.events import SavingThrowEvent
from dnd.types.abilities import AbilityName
from dnd.core.values import ModifiableValue, parts
from collections.abc import Sequence
from typing import Literal
from dnd.core.creature_types import DamageType
from dnd.core.saving_throw_types import DamageSaveContext, SavingThrowEffectTag

from typing import Optional, Callable
from dnd.core.base_conditions import BaseCondition
from dnd.core.life_types import LifeState
from dnd.core.events import EventHandler, EventType, Trigger
from uuid import UUID

from dnd.core.dice import DiceRoll
from dnd.core.events import EventPhase, Healing, HealRollResultEvent, Event
from dnd.entity import Entity
from dnd.actions import SpellAction, SpellEvent, PreparedSpellConcentration
from dnd.core.base_actions import BaseAction, ActionTargetEffectProfile, ActionTargetEffectBranchProfile, OutcomeResolution, TargetEffectDisposition
from dnd.core.content.registration import get_content_declaration
from dnd.core.gridmap import get_map
from dnd.blocks.base_item import BaseItem
from dnd.core.events import Damage, DamageRollPacket, DamageRollResultEvent
from dnd.core.dice import AttackOutcome
from dnd.core.base_block import BaseBlock
from dnd.core.damage import DamageResolution
from dnd.core.action_types import ActionSelection
from dnd.types.discovery import ActorScan


def line_of_sight_error(scan: ActorScan, target_uuid: Optional[UUID]) -> Optional[str]:
    """A creature target the actor sees (the line-of-sight rule)."""
    if target_uuid is None:
        return "Target entity uuid not present"
    if Entity.get(target_uuid) is None:
        return "Target entity not found"
    record = scan.creatures.get(target_uuid)
    if record is None or not record.visual:
        return "Target entity not in line of sight"
    return None


def selected_cast_level(action: SpellAction, selection: ActionSelection) -> int:
    """The slot level a selection casts at; an executable instance carries its own."""
    return selection.cast_at_level if selection.cast_at_level is not None else action.cast_at_level


def target_count_error(action: BaseAction, selection: ActionSelection, limit: int) -> Optional[str]:
    """A selection naming more creatures than the action admits."""
    return f"{action.name} can target at most {limit} creatures" if len(selection.target_uuids) > limit else None


def seen_recipients_error(action: BaseAction, scan: ActorScan, targets: Sequence[UUID]) -> Optional[str]:
    """Every named creature is seen (or is the caster, when allowed) and within range."""
    if not targets:
        return "Recipient absent"
    for identity in dict.fromkeys(targets):
        target = Entity.get(identity)
        if target is None:
            return "Target entity not found"
        if identity == scan.actor_uuid:
            if not action.include_self:
                return "Self targeting is not allowed"
        elif (record := scan.creatures.get(identity)) is None or not record.visual:
            return f"{target.name} not in line of sight"
        if (error := action.target_position_error(target.position)) is not None:
            return error
    return None


def living_recipients_error(action: BaseAction, scan: ActorScan, targets: Sequence[UUID]) -> Optional[str]:
    """Named recipients pass the relationship filter, are not dead, are seen and are in range."""
    if not targets:
        return "Recipient absent"
    if (error := action._target_filter_error(scan, list(targets))) is not None:
        return error
    if any((target := Entity.get(identity)) is not None and target.health.life_state is LifeState.DEAD
           for identity in targets):
        return "Living recipient required"
    return seen_recipients_error(action, scan, targets)


def seen_point_error(action: BaseAction, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
    """The selected point is within range and seen by the actor."""
    if not selection.positions:
        return "No target position specified"
    position = selection.positions[0]
    if (error := action.target_position_error(position)) is not None:
        return error
    return None if position in scan.visible else f"Target position {position} not in line of sight"


def placement_error(action: BaseAction, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
    """The selected placement is an existing tile in range that the actor sees or stands on."""
    position = selection.positions[0] if selection.positions else None
    if position is None or not get_map().has_tile(*position):
        return "Choose an existing spell placement"
    if (error := action.target_position_error(position)) is not None:
        return error
    if position != scan.position and position not in scan.visible:
        return "Choose a visible spell placement"
    return None


def fire_heal_roll_result(
    caster_uuid: UUID,
    target_uuid: UUID,
    healing: Healing,
    parent_event: Event,
    spell_name: str = "",
) -> DiceRoll:
    """Roll healing dice and fire HEAL_ROLL_RESULT event for handler interception.

    Mirrors the DAMAGE_ROLL_RESULT pattern. Handlers (e.g., Beacon of Hope)
    can maximize or replace healing dice via event.replace_roll().

    Returns the final_roll (possibly modified by handlers).
    """
    original_roll = healing.get_dice().roll
    caster = Entity.get(caster_uuid)
    target = Entity.get(target_uuid)

    heal_roll_event = HealRollResultEvent(
        source_entity_uuid=caster_uuid,
        target_entity_uuid=target_uuid,
        source_entity_name=caster.name if isinstance(caster, Entity) else None,
        target_entity_name=target.name if isinstance(target, Entity) else None,
        spell_name=spell_name,
        effect_origin=parent_event.get_effect_origin(),
        original_roll=original_roll,
        final_roll=original_roll.model_copy(deep=True),
        parent_event=parent_event.uuid,
        phase=EventPhase.DECLARATION,
    )

    heal_roll_event = heal_roll_event.phase_to(
        EventPhase.EFFECT,
        status_message=f"Healing dice rolled for {spell_name}",
    )
    heal_roll_event = heal_roll_event.phase_to(
        EventPhase.COMPLETION,
        status_message=f"Healing dice finalized for {spell_name}",
    )

    return heal_roll_event.final_roll


def source_turn_expiry_handler(owner: BaseCondition, application: Event, *,
                                at_end: bool, expire: Callable[[Event], None]) -> EventHandler:
    """Source-turn deadlines, using native source turns and world rounds.

    A departed or dead source has no next turn; retain the effect until the
    next world round boundary instead of tying it to a recipient's initiative.
    """
    armed = False
    application_turn = application.turn_execution_id

    def processor(event: Event, _source_uuid: UUID) -> Optional[Event]:
        nonlocal armed
        if not owner.applied:
            return None
        if event.event_type is EventType.ROUND_END:
            source = Entity.get(owner.source_entity_uuid)
            if source is None or not source.is_deployed or source.health.life_state is LifeState.DEAD:
                expire(event)
        elif event.source_entity_uuid == owner.source_entity_uuid:
            if application_turn is not None and event.turn_execution_id == application_turn:
                return None
            if event.event_type is EventType.TURN_START:
                armed = True
                if not at_end:
                    expire(event)
            elif armed:
                expire(event)
        return None

    return EventHandler(name=f"{owner.name} source-turn expiry", source_entity_uuid=owner.source_entity_uuid,
        runs_while_owner_inactive=True,
        trigger_conditions=[
            Trigger(event_type=EventType.TURN_START, event_phase=EventPhase.EFFECT,
                event_source_entity_uuid=owner.source_entity_uuid),
            Trigger(event_type=EventType.TURN_END, event_phase=EventPhase.EFFECT,
                event_source_entity_uuid=owner.source_entity_uuid),
            Trigger(event_type=EventType.ROUND_END, event_phase=EventPhase.EFFECT),
        ], event_processor=processor)



def deliver_spell_damage(event: SpellEvent,target: BaseBlock,damage: Damage,roll: DiceRoll,
                         *,amount: int | None=None, damage_save: DamageSaveContext | None=None,
                         on_resolved: Callable[[DamageResolution],None] | None=None) -> SpellEvent:
    """Deliver a native spell component with its retained origin and exact critical."""
    if event.canceled:
        return event
    total=roll.total if amount is None else amount
    damage.effect_origin=event.get_effect_origin()
    damages=[damage]
    rolls=[roll]
    outcome=event.attack_outcome
    if outcome is AttackOutcome.HIT or outcome is AttackOutcome.CRIT:
        finalized=DamageRollResultEvent(source_entity_uuid=event.source_entity_uuid,
            target_entity_uuid=target.uuid,attack_kind="spell",weapon_slot=None,
            attack_outcome=outcome,parent_event=event.uuid,
            damage_packets=[DamageRollPacket(damage=damage,original_roll=roll,final_roll=roll)])
        finalized=finalized.phase_to(EventPhase.EFFECT)
        if finalized.canceled:
            return event.cancel(status_message="Spell attack damage interrupted")
        finalized=finalized.phase_to(EventPhase.COMPLETION)
        damages=[packet.damage for packet in finalized.damage_packets]
        rolls=[packet.final_roll for packet in finalized.damage_packets]
        total=sum(packet.total for packet in rolls)
    if isinstance(target,BaseItem):
        target.receive_damage(total,damage.damage_type,damage.source_entity_uuid,
            parent_event=event,damages=damages,damage_rolls=rolls)
    elif isinstance(target,Entity):
        target.receive_damage(total,damage.damage_type,damage.source_entity_uuid,
            parent_event=event.uuid,damages=damages,damage_rolls=rolls,
            critical_hit=event.attack_outcome is AttackOutcome.CRIT,effect_origin=event.get_effect_origin(),
            damage_save=damage_save,
            on_resolved=on_resolved)
    return event.with_updates(damages=damages,damage_rolls=rolls,total_damage=total)


def spell_valid_positions(action: BaseAction):
    """The spell placement region: the visible region in order, then the caster's own tile."""
    positions=BaseAction.get_valid_positions(action)
    caster=Entity.get(action.source_entity_uuid)
    if caster is not None and _own_tile_placement(action, caster.position):
        positions.append(caster.position)
    return positions


def in_spell_placement_region(action: BaseAction, position: WorldPosition) -> bool:
    """The rule `spell_valid_positions` enumerates, for one point."""
    return action.in_visible_region(position) or _own_tile_placement(action, position)


def _own_tile_placement(action: BaseAction, position: WorldPosition) -> bool:
    """The caster's own tile, when it is a map tile in range."""
    caster=Entity.get(action.source_entity_uuid)
    return (caster is not None and position==caster.position and get_map().has_tile(*position)
        and action.target_position_error(position) is None)


def target_turn_expiry_handler(owner: BaseCondition,*,turn_ends: int) -> EventHandler:
    """Short target-turn effects expire after actual completed recipient turns."""
    remaining=turn_ends
    if owner.target_entity_uuid is None:
        raise ValueError("A target-turn deadline requires a recipient")
    def expire(event: Event,_: UUID):
        nonlocal remaining
        remaining-=1
        target=BaseBlock.get(owner.target_entity_uuid) if owner.target_entity_uuid else None
        if remaining<=0 and target is not None:
            target.remove_condition_by_uuid(owner.uuid,parent_event=event)
        return None
    return EventHandler(name=f"{owner.get_display_name()} turn deadline",source_entity_uuid=owner.target_entity_uuid,
        runs_while_owner_inactive=True,trigger_conditions=[Trigger(event_type=EventType.TURN_END,event_phase=EventPhase.EFFECT,
            event_source_entity_uuid=owner.target_entity_uuid)],event_processor=expire)


def condition_content_keys(*conditions: type[BaseCondition]) -> frozenset[str]:
    """The semantic keys these declared conditions carry once applied: their content ids, which a seat's fold shows
    (`condition.paralyzed`), so a profile's keys compare with a target's conditions. Legacy class paths never match."""
    return frozenset(get_content_declaration(condition).ref.content_id for condition in conditions)


def spell_condition_profile(action,caster: Entity,*,key: str,condition_type: type[BaseCondition],
        beneficial: bool=False,save_ability: str | None=None,fact: str | None=None,
        included: frozenset[str]=frozenset(),excluded: frozenset[str]=frozenset()):
    resolution=OutcomeResolution.SAVING_THROW if save_ability else OutcomeResolution.AUTOMATIC
    return ActionTargetEffectProfile(semantic_id=f"spell.{key}",branches=(ActionTargetEffectBranchProfile(
        effect_id=f"spell.{key}.condition",disposition=TargetEffectDisposition.BENEFICIAL if beneficial else TargetEffectDisposition.HARMFUL,
        resolution=resolution,save_dc=caster.spell_save_dc(spellcasting_source_id=action.spellcasting_source_id) if save_ability else None,
        save_ability=save_ability,included_creature_types=included,excluded_creature_types=excluded,
        condition_fact_ids=(fact or f"selected_target.condition.{key}",),
        condition_semantic_keys=condition_content_keys(condition_type)),))


def condition_save(owner: BaseCondition, target: Entity, boundary: Event,
                   ability: AbilityName, dc: int, effect_id: str,
                   effect_tags: tuple[SavingThrowEffectTag, ...] = ()) -> bool:
    """Roll a retained condition save without requiring its caster to survive."""
    request = SavingThrowEvent(source_entity_uuid=owner.source_entity_uuid or target.uuid,
        target_entity_uuid=target.uuid, ability_name=ability, dc=dc, parent_event=boundary.uuid,
        saving_throw_context=owner.saving_throw_context(effect_id=effect_id, effect_tags=effect_tags))
    return target.saving_throw(request)[2]


def condition_damage(owner: BaseCondition, target: Entity, boundary: Event, *,
                     count: int, die: Literal[4,6,8,10,12,20], damage_type: DamageType) -> None:
    """Deliver one source-owned periodic packet through native damage resolution."""
    source = owner.source_entity_uuid or target.uuid
    damage = Damage(name=owner.get_display_name(), source_entity_uuid=source,
        target_entity_uuid=target.uuid, dice_numbers=count, damage_dice=die, damage_type=damage_type,
        damage_bonus=parts(ModifiableValue(use_register=False, source_entity_uuid=source, base=0)),
        effect_origin=owner.effect_origin)
    roll = roll_spell_damage(damage, parent_event=boundary, effect_origin=owner.effect_origin, attack_outcome=AttackOutcome.HIT, crit_extra_dice=0)
    target.receive_damage(roll.total, damage_type, source, damages=[damage], damage_rolls=[roll],
        parent_event=boundary.uuid, effect_origin=owner.effect_origin,
        independent_resolution=True, source_condition_uuid=owner.uuid)


def apply_concentrating_zone(action, event: SpellEvent, zone) -> SpellEvent:
    """Admit concentration replacement before publishing a new spatial owner."""
    if event.canceled:
        zone.discard_from_runtime_owner()
        return event
    with BaseBlock.condition_removal_scope():
        prepared=action.prepare_concentration(event)
        if not isinstance(prepared,PreparedSpellConcentration):
            zone.discard_from_runtime_owner()
            return event.cancel(status_message="Concentration was not admitted")
        try:
            result=zone.activate(parent_event=event)
            if result is None or result.canceled or not zone.applied:
                return event.cancel(status_message="Spatial effect was not admitted")
            action.commit_prepared_concentration(prepared,zone,zone)
            action.publish_prepared_concentration(prepared)
            return event
        finally:
            if prepared.application is not None and not prepared.application.committed:
                prepared.owner.cancel_condition_application(prepared.application,"Spatial cast was rejected")
