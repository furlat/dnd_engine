"""Permeable wall fields composed from geometry, area triggers and damage facts."""

from dnd.types.position import WorldPosition

from dnd.core.spell_damage import roll_spell_damage, finalize_spell_damage_roll
from typing import ClassVar, Literal, Optional, Tuple
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from dnd.actions import SpellAction, SpellEvent, entity_action_economy_cost_evaluator
from dnd.core.action_types import ActionSelection, ActionVariantFacet, PositionPathSelection, PositionSelection, SinglePositionSelection, selection_facet
from dnd.core.base_actions import Cost, TargetType
from dnd.core.base_conditions import Duration
from dnd.core.condition_types import ConditionTag, DurationType, HazardFilter
from dnd.core.content.identities import ContentDefinitionKind, ContentRef
from dnd.core.content.registration import behavior_content_ref
from dnd.core.content.runtime import RuntimeBehaviorKind
from dnd.core.creature_types import DamageType, Size
from dnd.core.dice import AttackOutcome
from dnd.core.events import Damage, Event, EventHandler, EventPhase, EventQueue, EventType, SpatialEffectChangeEvent, SpatialEffectInteractionEvent, Range, RangeType, SpatialChangeEvent, Trigger
from dnd.core.gridmap import CrossingChannel, get_map
from dnd.core.presentation_geometry import WallAssemblyPresentationGeometry, WallPolyline, WallRing, WallSegment
from dnd.core.wall_geometry import wall_line_contact, wall_support_path_contact, wall_support_cells
from dnd.core.layered_sight import body_bands
from dnd.core.saving_throw_types import DamageSaveContext
from dnd.entity import Entity
from dnd.spatial.area_conditions import AreaCondition, SpatialCondition
from dnd.spatial.ignition import resolve_interaction
from dnd.types.abilities import AbilityName
from dnd.types.discovery import ActorScan, ScanRecord
from dnd.types.physical_access import PhysicalAccess
from dnd.types.senses import PerceivedSpatialEffect
from dnd.types.spatial_effects import SpatialDamageSource, SpatialEffectChangeOperation, SpatialEffectInteractionIntensity, SpatialEffectInteractionOperation, SpatialEffectLayer, SpatialEffectOccupancyPolicy, SpatialEffectTriggerKind
from dnd.types.world import MovementMode, OccupancyLayer, WorldEdgeChannel


def wall_condition_ref(identity: str) -> ContentRef:
    return behavior_content_ref(definition_kind=ContentDefinitionKind.CONDITION,
        runtime_behavior_kind=RuntimeBehaviorKind.CONDITION, pack_id="content.srd_5_1_cc",
        content_id=identity, version=1)


# Bodies cross in their own bands; every other channel is the 6 ft line between the supports' samples.
BODY_CHANNELS: frozenset[CrossingChannel] = frozenset({WorldEdgeChannel.MOVEMENT, PhysicalAccess.BODY})


def wall_contact(geometry: WallAssemblyPresentationGeometry, start: WorldPosition, end: WorldPosition,
                 admitted: set[WorldPosition], channel: CrossingChannel, arc: bool, *,
                 exact: bool = True) -> tuple[float, float, int] | None:
    """The channel's contact with the wall: a body's in the bands it occupies (`body_bands`), a line's where the
    line meets it; without `exact`, where the first piece that meets it starts (enough to know that it does)."""
    if channel in BODY_CHANNELS:
        return wall_support_path_contact(geometry, start, end, admitted, arc=arc, exact=exact)
    return wall_line_contact(geometry, start, end, admitted, exact=exact)


def wall_crossing_cells(zone: SpatialCondition, start: WorldPosition, end: WorldPosition,
                        channel: CrossingChannel, arc: bool) -> set[WorldPosition]:
    """Admit physical wall bands separately from the supports that own the field: each band the channel's
    crossing occupies (a body's `body_bands`, a line's sample bands Z + 1), in a column the field still
    contributes at, where the field owns that cell or the cell is air (no support)."""
    grid = get_map()
    # The contacts read only the cells the segment passes (a point on it rounded to its cell), so only the columns
    # within its box, one cell wider, are asked whether the field contributes there.
    x0, x1 = min(start[0], end[0]) - 1, max(start[0], end[0]) + 1
    y0, y1 = min(start[1], end[1]) - 1, max(start[1], end[1]) + 1
    owned = {cell for cell in zone.affected_positions
             if x0 <= cell[0] <= x1 and y0 <= cell[1] <= y1 and zone.allows_contribution_at(cell)}
    bands = (body_bands(start, end, arc) if channel in BODY_CHANNELS
             else range(min(start[2], end[2]) + 1, max(start[2], end[2]) + 2))
    return {(x, y, z) for x, y, _ in owned for z in bands if (x, y, z) in owned or not grid.has_tile(x, y, z)}


class WallDamageSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    dice_count: int = Field(ge=1)
    die: Literal[6, 8, 10]
    damage_type: DamageType
    save_ability: AbilityName
    effect_id: str


def apply_wall_damage(zone: AreaCondition, entity: Entity, spec: WallDamageSpec,
                      dc: int, parent_event: Event, base_height_steps: int,
                      contact_position: WorldPosition | None = None, *, formation: bool = False) -> None:
    caster = Entity.get(zone.source_entity_uuid)
    if caster is None:
        return
    request = entity.create_saving_throw_request(target_entity_uuid=entity.uuid,
        ability_name=spec.save_ability, dc=dc, parent_event=parent_event.uuid,
        saving_throw_context=zone.saving_throw_context(effect_id=spec.effect_id))
    _, _, success = entity.saving_throw(request)
    damage = Damage(source_entity_uuid=caster.uuid, target_entity_uuid=entity.uuid,
        damage_dice=spec.die, dice_numbers=spec.dice_count,
        damage_bonus=caster.get_spell_damage_bonus(), damage_type=spec.damage_type)
    roll = roll_spell_damage(damage, parent_event=parent_event, effect_origin=zone.effect_origin, attack_outcome=AttackOutcome.HIT, crit_extra_dice=0)
    entity.receive_damage(roll.total // 2 if success else roll.total, spec.damage_type, caster.uuid,
        damage_rolls=[roll], damages=[damage], parent_event=parent_event.uuid, effect_id=spec.effect_id,
        independent_resolution=not formation, effect_origin=zone.effect_origin,
        damage_save=DamageSaveContext(ability=spec.save_ability, success=success, success_fraction=0.5),
        spatial_source=SpatialDamageSource(spatial_effect_uuid=zone.uuid, position=contact_position or entity.position,
            target_position=entity.position, base_height_steps=base_height_steps, exposure="contact"))


class WallFieldZone(AreaCondition):
    """Data-authored appearance/contact packets over one permeable wall footprint."""

    layer: SpatialEffectLayer = SpatialEffectLayer.FIELD
    occupancy_policy: SpatialEffectOccupancyPolicy = SpatialEffectOccupancyPolicy.OVERLAPPING
    geometry: WallAssemblyPresentationGeometry
    spell_dc: int
    formation_damage: WallDamageSpec | None = None
    contact_damage: WallDamageSpec | None = None
    has_visible_presence: bool = True
    hazard_filter: HazardFilter = HazardFilter.ALL
    tags: set[ConditionTag] = Field(default_factory=lambda: {ConditionTag.MAGICAL})
    affected_occupancy_layers: frozenset[OccupancyLayer] = frozenset({OccupancyLayer.GROUND, OccupancyLayer.AIR})

    def resolve_condition_footprint(self) -> set[WorldPosition]:
        return self._apply_spell_protection({p for p in wall_support_cells(self.geometry, get_map().cell_exists) if get_map().has_tile(*p)})

    def get_spatial_observation(self, positions: set[WorldPosition], *, observer_uuid) -> PerceivedSpatialEffect | None:
        observed = SpatialCondition.get_spatial_observation(self, positions,
            observer_uuid=observer_uuid)
        return observed.model_copy(update={"area_geometry": self.geometry}) if observed is not None else None

    def _apply_appearance_effect(self, entity: Entity, *, parent_event: Event) -> None:
        if self.formation_damage is not None:
            apply_wall_damage(self, entity, self.formation_damage, self.spell_dc,
                parent_event, self.geometry.base_height_steps, formation=True)

    def admits_occupancy_transition(self, event: SpatialChangeEvent) -> bool:
        if not super().admits_occupancy_transition(event):
            return False
        return not (event.event_type is EventType.SPATIAL_ENTITY_ENTERED
                    and event.old_position in self.affected_positions
                    and (event.previous_occupancy_layer is None
                         or self.affects_occupancy_layer(event.previous_occupancy_layer)))

    def _create_zone_entry_handler(self) -> EventHandler:
        def process(event: Event, _source) -> Event | None:
            if isinstance(event, SpatialChangeEvent) and event.entity_uuid is not None:
                entity = Entity.get(event.entity_uuid)
                if entity is not None and self.contact_damage is not None:
                    apply_wall_damage(self, entity, self.contact_damage, self.spell_dc,
                        event, self.geometry.base_height_steps,
                        contact_position=self.damage_contact_position(event, entity))
            return None
        return EventHandler(name=f"{self.name} passage", source_entity_uuid=self.source_entity_uuid,
            trigger_conditions=[Trigger(event_type=EventType.SPATIAL_ENTITY_ENTERED, event_phase=EventPhase.EFFECT)],
            event_processor=process)

    def damage_contact_position(self, event: SpatialChangeEvent, entity: Entity) -> WorldPosition:
        return entity.position

    def _create_zone_turn_end_handler(self) -> EventHandler:
        def process(event: Event, _source) -> Event | None:
            entity = Entity.get(event.source_entity_uuid) if event.source_entity_uuid is not None else None
            if entity is not None and self.contact_damage is not None:
                apply_wall_damage(self, entity, self.contact_damage, self.spell_dc,
                    event, self.geometry.base_height_steps)
            return None
        return EventHandler(name=f"{self.name} turn end", source_entity_uuid=self.source_entity_uuid,
            trigger_conditions=[Trigger(event_type=EventType.TURN_END, event_phase=EventPhase.EXECUTION)],
            event_processor=process)


class WallOfThornsZone(WallFieldZone):
    name: str = "Wall of Thorns"
    description: str = "Opaque thorns require four feet of movement per foot and cut passing creatures."
    content_ref: ContentRef = wall_condition_ref("spatial_effect.spell.wall_of_thorns")
    blocks_physical_optics: bool = True
    movement_expenditure_extra: float = 3
    duration: Duration = Field(default_factory=lambda: Duration(duration=100, duration_type=DurationType.ROUNDS))
    trigger_kinds: frozenset[SpatialEffectTriggerKind] = frozenset({SpatialEffectTriggerKind.APPEAR,
        SpatialEffectTriggerKind.ENTER, SpatialEffectTriggerKind.TURN_END})
    first_per_turn_trigger_kinds: frozenset[SpatialEffectTriggerKind] = frozenset({SpatialEffectTriggerKind.ENTER})


class WindWallZone(WallFieldZone):

    crossing_channels: ClassVar[frozenset[CrossingChannel] | None] = frozenset({WorldEdgeChannel.MOVEMENT})
    name: str = "Wind Wall"
    description: str = "Transparent wind keeps gas and small flying bodies back and deflects ordinary missiles."
    content_ref: ContentRef = wall_condition_ref("spatial_effect.spell.wind_wall")
    duration: Duration = Field(default_factory=lambda: Duration(duration=10, duration_type=DurationType.ROUNDS))
    trigger_kinds: frozenset[SpatialEffectTriggerKind] = frozenset({SpatialEffectTriggerKind.APPEAR})


    def blocks_crossing_between(self, start, end, channel, requester_uuid, mode, terminal_provider_uuids=frozenset(),
                                arc=False) -> bool:
        if channel is not WorldEdgeChannel.MOVEMENT or wall_support_path_contact(self.geometry, start, end,
                wall_crossing_cells(self, start, end, channel, arc), arc=arc, exact=False) is None:
            return False
        actor = Entity.get(requester_uuid) if requester_uuid is not None else None
        return actor is not None and (actor.gaseous_body
            or mode is MovementMode.FLYING and actor.size in {Size.TINY, Size.SMALL})

    # Read uncached when a ranged attack resolves, so it adds no spatial channel.
    def missile_deflection_contact(self, start, end, missile_size) -> tuple[float, float, int] | None:
        return wall_line_contact(self.geometry, start, end, wall_crossing_cells(
                self, start, end, PhysicalAccess.PROJECTILE, False)) if missile_size == "ordinary" else None

    def _emit_wind_exposure(self, parent_event: Event) -> None:
        interaction = EventQueue.publish_declaration(SpatialEffectInteractionEvent(
            source_entity_uuid=self.source_entity_uuid, operation=SpatialEffectInteractionOperation.DISPERSE,
            positions=tuple(sorted(cell for cell in self.affected_positions if self.allows_contribution_at(cell))), intensity=SpatialEffectInteractionIntensity.STRONG,
            parent_event=parent_event.uuid, phase=EventPhase.DECLARATION, use_register=False))
        resolve_interaction(interaction)

    def _apply(self, execution_event: Event):
        modifiers, handlers, children, spatial_handlers, effect = super()._apply(execution_event)
        def process(event: Event, _source) -> Event | None:
            if isinstance(event, SpatialEffectChangeEvent):
                if (event.spatial_effect_uuid == self.uuid or event.layer is not SpatialEffectLayer.CLOUD
                        or event.operation not in {SpatialEffectChangeOperation.CREATED,
                                                  SpatialEffectChangeOperation.FOOTPRINT_CHANGED}):
                    return None
                if not self.affected_positions.intersection(event.affected_positions):
                    return None
            self._emit_wind_exposure(event)
            return None
        handler = EventHandler(name="Maintained Wind Wall gas exposure", source_entity_uuid=self.source_entity_uuid,
            trigger_conditions=[Trigger(event_type=EventType.TURN_START, event_phase=EventPhase.EFFECT,
                                        event_source_entity_uuid=self.source_entity_uuid),
                                Trigger(event_type=EventType.SPATIAL_EFFECT_CHANGED, event_phase=EventPhase.COMPLETION)],
            event_processor=process)
        EventQueue.add_event_handler(handler)
        handlers.append(handler.uuid)
        self._emit_wind_exposure(effect)
        return modifiers, handlers, children, spatial_handlers, effect


def field_geometry(action: SpellAction, *, form: str, height: int, width: int) -> WallAssemblyPresentationGeometry | None:
    return selection_field_geometry(action, action.current_selection(), form=form, height=height, width=width)


def selection_field_geometry(action: SpellAction, selection: ActionSelection, *, form: str, height: int,
                             width: int) -> WallAssemblyPresentationGeometry | None:
    """The field wall one selection places: a ring at its point, or a segment or path through its vertices."""
    if not selection.positions:
        return None
    end_position = selection.positions[0]
    points = action._selected_position_path(selection)
    if points is not None and any(a[:2] == b[:2] or a[2] != b[2] for a, b in zip(points, points[1:])):
        return None
    if form == "ring":
        path = WallRing(center=end_position[:2], radius_feet=10)
        anchor = end_position
    elif points is not None and len(points) >= 2:
        path = WallPolyline(points=tuple(point[:2] for point in points)) if form == "path" else WallSegment(start=points[0][:2], end=points[-1][:2])
        anchor = points[0]
    else:
        return None
    tile = get_map().get_tile(*anchor)
    return WallAssemblyPresentationGeometry(path=path, base_height_steps=tile.height,
        height_feet=height, width_feet=width) if tile is not None else None


def wall_support_error(action: SpellAction, geometry: WallAssemblyPresentationGeometry | None,
                       *, subjective: bool) -> str | None:
    return selection_wall_support_error(action, action.current_selection(), geometry, subjective=subjective)


def selection_wall_support_error(action: SpellAction, selection: ActionSelection,
                                 geometry: WallAssemblyPresentationGeometry | None, *, subjective: bool) -> str | None:
    """Range, one-level support and unbroken propagation of the wall one selection places."""
    caster = Entity.get(action.source_entity_uuid)
    if caster is None or geometry is None or not selection.positions:
        return "Select complete wall placement"
    error = action.target_position_error(selection.positions[0])
    if error is not None:
        return error
    grid = get_map()
    for position in wall_support_cells(geometry):
        tile = grid.get_tile(*position)
        if tile is None or tile.height != geometry.base_height_steps or tile.get_movement_cost(MovementMode.WALKING) <= 0:
            return "Wall requires a supported footprint on one level"
        if grid.is_blocking_propagation(*position, observer_uuid=caster.uuid if subjective else None):
            return "Existing solid geometry obstructs the wall"
    points = action._selected_position_path(selection)
    if not isinstance(geometry.path, WallRing) and points is not None:
        for first, second in zip(points, points[1:]):
            if not grid.can_reach_between(first, second, PhysicalAccess.PROJECTILE,
                                           caster.uuid, subjective=subjective):
                return "A solid boundary crosses the wall"
    elif isinstance(geometry.path, WallRing):
        shell = wall_support_cells(geometry)
        for x, y, z in shell:
            for dx, dy in ((1, 0), (0, 1)):
                neighbor = x + dx, y + dy, z
                if (neighbor in shell and not grid.can_reach_between((x, y, z), neighbor,
                        PhysicalAccess.PROJECTILE, caster.uuid, subjective=subjective)):
                    return "A solid boundary crosses the wall"
    return None


class WallOfThorns(SpellAction):
    creates = (*SpellAction.creates, WallOfThornsZone)
    name: str = "Wall of Thorns"
    description: str = "Create an opaque, permeable straight or circular wall of cutting thorns."
    spell_level: int = 6
    spell_school: str = "conjuration"
    harmful: bool = True
    concentration: bool = True
    spell_damage_type: DamageType = DamageType.PIERCING
    spell_range: Range = Field(default_factory=lambda: Range(type=RangeType.RANGE, normal=120))
    target_type: TargetType = TargetType.POSITION_LOS
    physical_access: PhysicalAccess = PhysicalAccess.PROJECTILE
    wall_form: Literal["segment", "ring"] = "segment"
    costs: list[Cost] = Field(default_factory=lambda: [Cost(name="Wall of Thorns action", cost_type="actions",
        cost=1, evaluator=entity_action_economy_cost_evaluator)])

    def wall_geometry(self) -> WallAssemblyPresentationGeometry | None:
        return self._wall_geometry(self.current_selection())

    def _wall_geometry(self, selection: ActionSelection) -> WallAssemblyPresentationGeometry | None:
        return selection_field_geometry(self, selection, form=self.wall_form, height=10, width=5)

    def get_position_selection(self) -> PositionSelection:
        return (SinglePositionSelection() if self.wall_form == "ring" else PositionPathSelection(
            max_length_feet=60, max_segments=1, allow_origin_start=True, origin_start_offset_cells=1))

    def _create_declaration_event(self, parent_event=None, use_register=True) -> Event | None:
        event = super()._create_declaration_event(parent_event, use_register)
        return event.with_updates(area_geometry=self.wall_geometry()) if isinstance(event, SpellEvent) else event

    def facet_domain(self, scan: ActorScan, level: Optional[int],
                     target: Optional[ScanRecord]) -> Tuple[Tuple[ActionVariantFacet, ...], ...]:
        return tuple((ActionVariantFacet(key="form", value=form, label=form.title()),) for form in ("segment", "ring"))

    def _selection_overrides(self, selection: ActionSelection) -> dict:
        return {**super()._selection_overrides(selection), "wall_form": selection_facet(selection, "form")}

    def get_selection_geometry(self):
        return self.wall_geometry()

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> str | None:
        return self._placement_error(selection, subjective=scan.subjective)

    def _placement_error(self, selection: ActionSelection, *, subjective: bool) -> str | None:
        return selection_wall_support_error(self, selection, self._wall_geometry(selection), subjective=subjective)

    def _apply(self, execution_event: SpellEvent) -> SpellEvent | None:
        caster = Entity.get(self.source_entity_uuid)
        geometry = self.wall_geometry()
        if caster is None or geometry is None or self.end_position is None:
            return execution_event.cancel(status_message="Wall placement unavailable")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if effect.canceled:
            return effect
        count = 7 + self.cast_at_level - 6
        points = self.get_selected_position_path()
        zone = WallOfThornsZone(source_entity_uuid=caster.uuid,
            position=points[0] if self.wall_form != "ring" and points is not None else self.end_position,
            geometry=geometry, spell_dc=caster.spell_save_dc(spellcasting_source_id=self.spellcasting_source_id),
            formation_damage=WallDamageSpec(dice_count=count, die=8, damage_type=DamageType.PIERCING,
                save_ability="dexterity", effect_id="wall_of_thorns.appearance"),
            contact_damage=WallDamageSpec(dice_count=count, die=8, damage_type=DamageType.SLASHING,
                save_ability="dexterity", effect_id="wall_of_thorns.exposure"),
            effect_origin=execution_event.to_effect_origin())
        result = zone.activate(parent_event=effect)
        if result is not None and not result.canceled and zone.applied:
            self.ensure_concentration(effect).add_linked_condition(zone.uuid, zone.uuid)
            return effect
        return effect.cancel(status_message="Thorn wall creation was canceled")


class WindWall(SpellAction):
    creates = (*SpellAction.creates, WindWallZone)
    name: str = "Wind Wall"
    description: str = "Create a continuous ground path of wind, up to fifty feet long."
    spell_level: int = 3
    spell_school: str = "evocation"
    harmful: bool = True
    concentration: bool = True
    spell_damage_type: DamageType = DamageType.BLUDGEONING
    spell_range: Range = Field(default_factory=lambda: Range(type=RangeType.RANGE, normal=120))
    target_type: TargetType = TargetType.POSITION_LOS
    physical_access: PhysicalAccess = PhysicalAccess.PROJECTILE
    costs: list[Cost] = Field(default_factory=lambda: [Cost(name="Wind Wall action", cost_type="actions",
        cost=1, evaluator=entity_action_economy_cost_evaluator)])

    def wall_geometry(self) -> WallAssemblyPresentationGeometry | None:
        return self._wall_geometry(self.current_selection())

    def _wall_geometry(self, selection: ActionSelection) -> WallAssemblyPresentationGeometry | None:
        return selection_field_geometry(self, selection, form="path", height=15, width=1)

    def get_position_selection(self) -> PositionSelection:
        return PositionPathSelection(max_length_feet=50, max_segments=10,
            allow_origin_start=True, origin_start_offset_cells=1)

    def _create_declaration_event(self, parent_event=None, use_register=True) -> Event | None:
        event = super()._create_declaration_event(parent_event, use_register)
        return event.with_updates(area_geometry=self.wall_geometry()) if isinstance(event, SpellEvent) else event

    def get_selection_geometry(self):
        return self.wall_geometry()

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> str | None:
        return self._placement_error(selection, subjective=scan.subjective)

    def _placement_error(self, selection: ActionSelection, *, subjective: bool) -> str | None:
        return selection_wall_support_error(self, selection, self._wall_geometry(selection), subjective=subjective)

    def _apply(self, execution_event: SpellEvent) -> SpellEvent | None:
        caster = Entity.get(self.source_entity_uuid)
        geometry = self.wall_geometry()
        points = self.get_selected_position_path()
        if caster is None or geometry is None or points is None:
            return execution_event.cancel(status_message="Wind path unavailable")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if effect.canceled:
            return effect
        zone = WindWallZone(source_entity_uuid=caster.uuid, position=points[0], geometry=geometry,
            spell_dc=caster.spell_save_dc(spellcasting_source_id=self.spellcasting_source_id),
            formation_damage=WallDamageSpec(dice_count=3, die=8, damage_type=DamageType.BLUDGEONING,
                save_ability="strength", effect_id="wind_wall.appearance"),
            effect_origin=execution_event.to_effect_origin())
        result = zone.activate(parent_event=effect)
        if result is not None and not result.canceled and zone.applied:
            self.ensure_concentration(effect).add_linked_condition(zone.uuid, zone.uuid)
            return effect
        return effect.cancel(status_message="Wind wall creation was canceled")


class BladeBarrierZone(WallFieldZone):
    defer_formation: bool = False
    _formation_contacts: list[tuple[UUID,Event]] = PrivateAttr(default=[])
    def _apply_appearance_effect(self,entity,*,parent_event):
        if self.defer_formation: self._formation_contacts.append((entity.uuid,parent_event))
        else: super()._apply_appearance_effect(entity,parent_event=parent_event)
    def release_formation(self):
        self.defer_formation=False
        contacts,self._formation_contacts=self._formation_contacts,[]
        for identity,event in contacts:
            target=Entity.get(identity)
            if target is not None and self.applied:super()._apply_appearance_effect(target,parent_event=event)

    name: str = "Blade Barrier"
    description: str = "Permeable difficult terrain; 6d10 slashing on formation, entry or turn start, once per recipient turn."
    content_ref: ContentRef = wall_condition_ref("spatial_effect.spell.blade_barrier")
    adds_difficult_terrain: bool = True
    duration: Duration = Field(default_factory=lambda: Duration(duration=60, duration_type=DurationType.ROUNDS))
    trigger_kinds: frozenset[SpatialEffectTriggerKind] = frozenset({SpatialEffectTriggerKind.APPEAR,
        SpatialEffectTriggerKind.ENTER, SpatialEffectTriggerKind.TURN_START})
    first_per_turn_trigger_kinds: frozenset[SpatialEffectTriggerKind] = frozenset({SpatialEffectTriggerKind.APPEAR,
        SpatialEffectTriggerKind.ENTER, SpatialEffectTriggerKind.TURN_START})

    def _create_zone_turn_start_handler(self) -> EventHandler:
        def process(event: Event, _source):
            entity = Entity.get(event.source_entity_uuid)
            if entity is not None and self.contact_damage is not None:
                apply_wall_damage(self, entity, self.contact_damage, self.spell_dc, event, self.geometry.base_height_steps)
            return None
        return EventHandler(name="Blade Barrier start-turn contact", source_entity_uuid=self.source_entity_uuid,
            trigger_conditions=[Trigger(event_type=EventType.TURN_START, event_phase=EventPhase.EXECUTION)], event_processor=process)
