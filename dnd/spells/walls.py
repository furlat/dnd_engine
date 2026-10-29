"""Native wall spells composed from existing spatial, damage and action owners."""

from dnd.core.spell_damage import roll_spell_damage, finalize_spell_damage_roll
from typing import Literal, Optional, Tuple
from math import hypot

from pydantic import Field

from dnd.actions import SpellAction, SpellEvent, entity_action_economy_cost_evaluator
from dnd.core.base_actions import Cost, TargetType
from dnd.core.action_types import ActionSelection, ActionVariantFacet, PositionSelection, PositionPathSelection, SinglePositionSelection, selection_facet
from dnd.core.base_conditions import Duration
from dnd.core.condition_types import ConditionTag, DurationType, HazardFilter
from dnd.core.content.identities import ContentDefinitionKind, ContentRef
from dnd.core.content.registration import behavior_content_ref
from dnd.core.content.runtime import RuntimeBehaviorKind
from dnd.core.creature_types import DamageType
from dnd.core.dice import AttackOutcome
from dnd.core.events import Damage, Event, EventHandler, EventPhase, EventType, Range, RangeType, SpatialChangeEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.planes import cell_visible
from dnd.core.presentation_geometry import WallPresentationGeometry, WallRing, WallSegment
from dnd.core.wall_geometry import wall_support_cells, wall_side_cells
from dnd.core.saving_throw_types import DamageSaveContext
from dnd.entity import Entity
from dnd.spatial.area_conditions import AreaCondition, SpatialCondition
from dnd.spatial.ignition import ignite_surface_contacts
from dnd.types.discovery import ActorScan, ScanRecord
from dnd.types.physical_access import PhysicalAccess
from dnd.types.position import WorldPosition
from dnd.types.senses import PerceivedSpatialEffect
from dnd.types.spatial_effects import SpatialDamageSource, SpatialEffectLayer, SpatialEffectOccupancyPolicy, SpatialEffectTriggerKind
from dnd.types.world import MovementMode, OccupancyLayer, SpatialChannel
from dnd.core.base_object import empty_set


HotSide = Literal["left", "right", "inside", "outside"]

WALL_OF_FIRE_REF = behavior_content_ref(
    definition_kind=ContentDefinitionKind.CONDITION,
    runtime_behavior_kind=RuntimeBehaviorKind.CONDITION,
    pack_id="content.srd_5_1_cc",
    content_id="spatial_effect.spell.wall_of_fire",
    version=1,
)


class WallOfFireZone(AreaCondition):
    """One owner for flame contact, hot-side heat, opacity and retirement."""

    name: str = "Wall of Fire"
    description: str = "Opaque, permeable flames burn on contact and radiate heat to the chosen side."
    content_ref: ContentRef = WALL_OF_FIRE_REF
    layer: SpatialEffectLayer = SpatialEffectLayer.FIELD
    occupancy_policy: SpatialEffectOccupancyPolicy = SpatialEffectOccupancyPolicy.OVERLAPPING
    tags: set[ConditionTag] = Field(default_factory=lambda: {ConditionTag.MAGICAL})
    hazard_filter: HazardFilter = HazardFilter.ALL
    affected_occupancy_layers: frozenset[OccupancyLayer] = frozenset({OccupancyLayer.GROUND, OccupancyLayer.AIR})
    has_visible_presence: bool = True
    blocks_physical_optics: bool = True
    geometry: WallPresentationGeometry
    hot_side: HotSide
    flame_positions: set[WorldPosition] = Field(default_factory=empty_set)
    heat_positions: set[WorldPosition] = Field(default_factory=empty_set)
    damage_dice_count: int = Field(default=5, ge=5)
    spell_dc: int
    duration: Duration = Field(default_factory=lambda: Duration(duration=10, duration_type=DurationType.ROUNDS))
    trigger_kinds: frozenset[SpatialEffectTriggerKind] = frozenset({
        SpatialEffectTriggerKind.APPEAR, SpatialEffectTriggerKind.ENTER, SpatialEffectTriggerKind.TURN_END,
    })
    first_per_turn_trigger_kinds: frozenset[SpatialEffectTriggerKind] = frozenset({SpatialEffectTriggerKind.ENTER})

    def rekey_support_position(self, previous: WorldPosition, current: WorldPosition) -> None:
        super().rekey_support_position(previous, current)
        if previous in self.flame_positions:
            self.flame_positions = (self.flame_positions - {previous}) | {current}
        if previous in self.heat_positions:
            self.heat_positions = (self.heat_positions - {previous}) | {current}

    def resolve_condition_footprint(self) -> set[WorldPosition]:
        grid = get_map()
        self.flame_positions = {p for p in wall_support_cells(self.geometry, grid.cell_exists) if grid.has_tile(*p)}
        heat = {(x,y,self.geometry.base_height_steps) for x,y in wall_side_cells(self.geometry, self.hot_side, 10)
                if (tile := grid.get_tile(x,y,self.geometry.base_height_steps)) is not None}
        # Heat is local exposure from the shell; it cannot travel through a solid
        # provider to a neighbor that happens to lie in the geometric band.
        self.heat_positions = {
            cell for cell in heat if any(self._heat_reaches(flame, cell) for flame in self.flame_positions)
        }
        footprint = self._apply_spell_protection(self.flame_positions | self.heat_positions)
        self.flame_positions.intersection_update(footprint)
        self.heat_positions.intersection_update(footprint)
        self.heat_positions = {cell for cell in self.heat_positions if any(
            self._heat_reaches(flame, cell)
            for flame in self.flame_positions
        )}
        return self.flame_positions | self.heat_positions

    def _heat_reaches(self, flame: WorldPosition, cell: WorldPosition) -> bool:
        return (hypot(flame[0] - cell[0], flame[1] - cell[1]) * 5 <= 10
                and get_map().can_reach_between(flame, cell, PhysicalAccess.PROJECTILE, self.source_entity_uuid))

    def get_trigger_positions(self, kind: SpatialEffectTriggerKind) -> set[WorldPosition]:
        if kind in {SpatialEffectTriggerKind.APPEAR, SpatialEffectTriggerKind.ENTER}:
            return self.flame_positions & self.affected_positions
        return set(self.affected_positions)

    def admits_occupancy_transition(self, event: SpatialChangeEvent) -> bool:
        if not super().admits_occupancy_transition(event):
            return False
        if (event.event_type is EventType.SPATIAL_ENTITY_ENTERED
                and event.old_position in self.get_trigger_positions(SpatialEffectTriggerKind.ENTER)):
            return (event.previous_occupancy_layer is not None
                    and not self.affects_occupancy_layer(event.previous_occupancy_layer))
        return True

    def spatial_channels(self) -> frozenset[SpatialChannel]:
        return super().spatial_channels() | {SpatialChannel.OPTICAL}

    def blocks_physical_optics_at(self, position: WorldPosition) -> bool:
        return position in self.flame_positions and position in self.affected_positions

    def get_spatial_observation(self, positions, *, observer_uuid) -> PerceivedSpatialEffect | None:
        flames = positions & self.flame_positions
        if not flames:
            return None
        observed = SpatialCondition.get_spatial_observation(
            self, flames, observer_uuid=observer_uuid,
        )
        return observed.model_copy(update={"area_geometry": self.geometry,
            "anchor_elevation_steps": self.geometry.base_height_steps}) if observed is not None else None

    def _deal_damage(self, entity: Entity, *, parent_event: Event, appearance: bool = False) -> None:
        caster = Entity.get(self.source_entity_uuid)
        if caster is None:
            return
        success = False
        if appearance:
            request = entity.create_saving_throw_request(
                target_entity_uuid=entity.uuid, ability_name="dexterity", dc=self.spell_dc,
                parent_event=parent_event.uuid,
                saving_throw_context=self.saving_throw_context(effect_id="wall_of_fire.appearance"),
            )
            _, _, success = entity.saving_throw(request)
        damage = Damage(
            source_entity_uuid=self.source_entity_uuid, target_entity_uuid=entity.uuid,
            damage_dice=8, dice_numbers=self.damage_dice_count,
            damage_bonus=caster.get_spell_damage_bonus(), damage_type=DamageType.FIRE,
        )
        roll = roll_spell_damage(damage, parent_event=parent_event, effect_origin=self.effect_origin, attack_outcome=AttackOutcome.HIT, crit_extra_dice=0)
        contact = entity.position if entity.position in self.flame_positions else min(
            (position for position in self.flame_positions if self._heat_reaches(position, entity.position)),
            key=lambda position: (hypot(position[0] - entity.position[0], position[1] - entity.position[1]), position),
            default=None,
        )
        entity.receive_damage(
            roll.total // 2 if success else roll.total, DamageType.FIRE, self.source_entity_uuid,
            damage_rolls=[roll], damages=[damage], parent_event=parent_event.uuid,
            effect_id="wall_of_fire.appearance" if appearance else "wall_of_fire.exposure",
            damage_save=DamageSaveContext(ability="dexterity", success=success, success_fraction=0.5) if appearance else None,
            independent_resolution=not appearance, effect_origin=self.effect_origin,
            spatial_source=SpatialDamageSource(spatial_effect_uuid=self.uuid, position=contact,
                target_position=entity.position, base_height_steps=self.geometry.base_height_steps,
                exposure="contact" if entity.position in self.flame_positions else "radiated_heat")
                if contact is not None else None,
        )

    def _apply_appearance_effect(self, entity: Entity, *, parent_event: Event) -> None:
        self._deal_damage(entity, parent_event=parent_event, appearance=True)

    def _create_zone_entry_handler(self) -> EventHandler:
        def process(event: Event, _source) -> Event | None:
            if isinstance(event, SpatialChangeEvent):
                entity = Entity.get(event.entity_uuid) if event.entity_uuid is not None else None
                if entity is not None:
                    self._deal_damage(entity, parent_event=event)
            return None
        return EventHandler(
            name="Wall of Fire contact", source_entity_uuid=self.source_entity_uuid,
            trigger_conditions=[Trigger(event_type=EventType.SPATIAL_ENTITY_ENTERED, event_phase=EventPhase.EFFECT)],
            event_processor=process,
        )

    def _create_zone_turn_end_handler(self) -> EventHandler:
        def process(event: Event, _source) -> Event | None:
            entity = Entity.get(event.source_entity_uuid) if event.source_entity_uuid is not None else None
            if entity is not None:
                self._deal_damage(entity, parent_event=event)
            return None
        return EventHandler(
            name="Wall of Fire turn-end exposure", source_entity_uuid=self.source_entity_uuid,
            trigger_conditions=[Trigger(event_type=EventType.TURN_END, event_phase=EventPhase.EXECUTION)],
            event_processor=process,
        )


class WallOfFire(SpellAction):
    """Create an opaque, permeable straight or ring wall with one heated side."""
    creates = (*SpellAction.creates, WallOfFireZone)

    name: str = "Wall of Fire"
    description: str = "Create an opaque wall of flame. A straight wall radiates to the left of its ordered endpoints; reverse the endpoints to reverse the hot side. A ring burns inside or outside."
    spell_level: int = 4
    spell_school: str = "evocation"
    spell_damage_type: DamageType = DamageType.FIRE
    harmful: bool = True
    concentration: bool = True
    spell_range: Range = Field(default_factory=lambda: Range(type=RangeType.RANGE, normal=120))
    target_type: TargetType = TargetType.POSITION_LOS
    physical_access: PhysicalAccess = PhysicalAccess.PROJECTILE
    wall_form: Literal["segment", "ring"] = "segment"
    wall_radius_feet: Literal[10] = 10
    hot_side: HotSide = "left"
    costs: list[Cost] = Field(default_factory=lambda: [Cost(
        name="Wall of Fire action", cost_type="actions", cost=1, evaluator=entity_action_economy_cost_evaluator,
    )])

    def wall_geometry(self) -> WallPresentationGeometry | None:
        return self._wall_geometry(self.current_selection())

    def _wall_geometry(self, selection: ActionSelection) -> WallPresentationGeometry | None:
        if not selection.positions:
            return None
        end_position = selection.positions[0]
        if self.wall_form == "ring":
            path = WallRing(center=end_position[:2], radius_feet=self.wall_radius_feet)
            anchor = end_position
        else:
            selected = self._selected_position_path(selection)
            if selected is None or len(selected) != 2 or (selected[0][:2] == selected[1][:2] or selected[0][2] != selected[1][2]):
                return None
            path = WallSegment(start=selected[0][:2], end=selected[1][:2])
            anchor = selected[0]
        support = get_map().get_tile(*anchor)
        if support is None:
            return None
        return WallPresentationGeometry(path=path, height_feet=20, width_feet=1,
            base_height_steps=support.height, hot_side=self.hot_side)

    def get_position_selection(self) -> PositionSelection:
        return PositionPathSelection(max_length_feet=60, max_segments=1,
            allow_origin_start=True, origin_start_offset_cells=1) if self.wall_form == "segment" else SinglePositionSelection()

    def _create_declaration_event(self, parent_event=None, use_register=True) -> Event | None:
        event = super()._create_declaration_event(parent_event, use_register)
        if isinstance(event, SpellEvent):
            return event.with_updates(area_geometry=self.wall_geometry())
        return event

    def facet_domain(self, scan: ActorScan, level: Optional[int],
                     target: Optional[ScanRecord]) -> Tuple[Tuple[ActionVariantFacet, ...], ...]:
        """A straight wall, or a ring heated on its inside or outside."""
        form = lambda value: ActionVariantFacet(key="form", value=value, label=value.title())
        return ((form("segment"),), *((form("ring"), ActionVariantFacet(key="side", value=side, label=f"Heat {side}"))
                                       for side in ("inside", "outside")))

    def _selection_overrides(self, selection: ActionSelection) -> dict:
        wall_form = selection_facet(selection, "form")
        return {**super()._selection_overrides(selection), "wall_form": wall_form,
                "hot_side": "left" if wall_form == "segment" else selection_facet(selection, "side")}

    def get_selection_geometry(self):
        return self.wall_geometry()

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> str | None:
        return self._placement_error(selection, subjective=scan.subjective)

    def _placement_error(self, selection: ActionSelection, *, subjective: bool) -> str | None:
        caster = Entity.get(self.source_entity_uuid)
        geometry = self._wall_geometry(selection)
        if caster is None or geometry is None:
            return "Wall needs a caster and complete placement"
        end_position = selection.positions[0]
        range_error = self.target_position_error(end_position)
        if range_error is not None:
            return range_error
        if not cell_visible(caster.senses.cells, end_position):
            return "Wall origin is not visible"
        allowed_sides = {"left", "right"} if self.wall_form == "segment" else {"inside", "outside"}
        if self.hot_side not in allowed_sides:
            return "Heated side does not match wall form"
        grid = get_map()
        shell = wall_support_cells(geometry)
        for position in shell:
            tile = grid.get_tile(*position)
            if tile is None or tile.get_movement_cost(MovementMode.WALKING) <= 0 or tile.height != geometry.base_height_steps:
                return "Wall requires a continuous solid surface on one level"
            if grid.is_blocking_propagation(*position, observer_uuid=self.source_entity_uuid if subjective else None):
                return "Solid geometry obstructs the wall"
        if isinstance(geometry.path, WallSegment):
            selected = self._selected_position_path(selection)
            if selected is None:
                return "Select wall endpoints"
            if not grid.can_reach_between(selected[0], selected[1],
                    PhysicalAccess.PROJECTILE, self.source_entity_uuid, subjective=subjective):
                return "A solid boundary crosses the wall"
        else:
            for first in shell:
                for dx, dy in ((1, 0), (0, 1)):
                    second = (first[0] + dx, first[1] + dy, first[2])
                    if second in shell and not grid.can_reach_between(first, second,
                            PhysicalAccess.PROJECTILE, self.source_entity_uuid, subjective=subjective):
                        return "A solid boundary crosses the wall"
        return None

    def _apply(self, execution_event: SpellEvent) -> SpellEvent | None:
        caster = Entity.get(self.source_entity_uuid)
        geometry = self.wall_geometry()
        if caster is None or geometry is None or self.end_position is None:
            return execution_event.cancel(status_message="Wall placement is unavailable")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        selected = self.get_selected_position_path()
        anchor = selected[0] if selected is not None else self.end_position
        zone = WallOfFireZone(
            source_entity_uuid=caster.uuid, position=anchor, geometry=geometry,
            hot_side=self.hot_side, spell_dc=caster.spell_save_dc(spellcasting_source_id=self.spellcasting_source_id),
            damage_dice_count=5 + self.cast_at_level - 4, effect_origin=execution_event.to_effect_origin(),
        )
        result = zone.activate(parent_event=effect)
        if result is not None and not result.canceled and zone.applied:
            ignite_surface_contacts(effect, zone.flame_positions & zone.affected_positions)
            concentration = self.ensure_concentration(effect)
            concentration.add_linked_condition(zone.uuid, zone.uuid)
        return effect

    def get_discovery_display_name(self) -> str:
        suffix = "straight" if self.wall_form == "segment" else f"ring, heat {self.hot_side}"
        return f"{super().get_discovery_display_name()} · {suffix}"
