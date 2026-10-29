"""One mounted fixture owns one physical restraint and its ordinary actions."""

from dnd.types.position import WorldPosition
from dnd.core.elevation import support_distance_feet
from typing import ClassVar
from uuid import UUID

from pydantic import Field

from dnd.actions import entity_action_economy_cost_applier, entity_action_economy_cost_evaluator
from dnd.blocks.base_item import BaseItem
from dnd.core.action_types import ActionSelection
from dnd.core.base_actions import ActionEvent, BaseAction, Cost, TargetType
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition, Duration
from dnd.core.condition_types import ConditionCategory, DurationType
from dnd.core.creature_types import Size
from dnd.core.dice import RollType
from dnd.core.events import Event, EventHandler, EventPhase, EventQueue, EventType, Range, RangeType, SpatialChangeEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemLocation
from dnd.entity import Entity
from dnd.spatial.restraints import EscapeSpatialRestraintAction, SpatialRestraintSource
from dnd.types.actor import ConditionState
from dnd.types.abilities import SkillName
from dnd.types.discovery import ActorScan
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import OccupancyLayer


def fixture_on(identity: UUID | None) -> "ChainFixture | None":
    item = BaseBlock.get(identity) if identity is not None else None
    if item is None or not item.is_active:
        return None
    return next((condition for condition in item.active_conditions_by_uuid.values()
        if isinstance(condition, ChainFixture)), None)


def chain_costs() -> list[Cost]:
    return [Cost(name="Chains action", cost_type="actions", cost=1,
        evaluator=entity_action_economy_cost_evaluator)]


class ForceChains(EscapeSpatialRestraintAction):
    name: str = "Force chains"
    skill_name: SkillName = "athletics"


class SlipChains(EscapeSpatialRestraintAction):
    name: str = "Slip chains"
    skill_name: SkillName = "acrobatics"


class ChainBound(SpatialRestraintSource):
    creates = (*SpatialRestraintSource.creates, ForceChains, SlipChains)
    name: str = "Bound by wall chains"
    condition_category: ConditionCategory = Field(default=ConditionCategory.STATUS, frozen=True)
    description: str = "Physically restrained by one mounted chain fixture."
    fixture_uuid: UUID
    binding_actor_uuid: UUID = Field(exclude=True)
    escape_action_types: ClassVar[tuple[type[EscapeSpatialRestraintAction], ...]] = (ForceChains, SlipChains)
    duration: Duration = Field(default_factory=lambda: Duration(duration=None, duration_type=DurationType.PERMANENT))

    def get_display_name(self) -> str:
        return "Bound by wall chains"

    def snapshot_state(self) -> ConditionState:
        return super().snapshot_state().model_copy(update={"fixture_uuid": self.fixture_uuid})

    def binding_accessible(self, target: Entity) -> bool:
        user = Entity.get(self.binding_actor_uuid)
        if user is None or not user.is_active or user.position is None or target.position is None:
            return False
        grid = get_map()
        return (support_distance_feet(user.position, target.position) <= 5
            and grid.manual_object_contact(user.uuid, self.fixture_uuid, access=PhysicalAccess.HAND) is not None
            and grid.can_reach_between(user.position, target.position, PhysicalAccess.HAND, user.uuid)
            and (user is target or not any(condition.blocks_external_contact and condition.contributions_active()
                for condition in target.active_conditions_by_uuid.values())))

    def _apply(self, event: Event):
        fixture = fixture_on(self.fixture_uuid)
        target = Entity.get(self.target_entity_uuid) if self.target_entity_uuid is not None else None
        if (fixture is None or target is None or fixture.linked_conditions != [(target.uuid, self.uuid)]
                or fixture.target_error(target) is not None or not self.binding_accessible(target)):
            return [], [], [], [], event.cancel(status_message="Chain fixture or target changed")
        modifiers, handlers, children, spatial_handlers, effect = super()._apply(event)
        if effect.canceled:
            return modifiers, handlers, children, spatial_handlers, effect
        if (fixture_on(self.fixture_uuid) is not fixture
                or fixture.linked_conditions != [(target.uuid, self.uuid)]
                or fixture.target_error(target) is not None or not self.binding_accessible(target)):
            return modifiers, handlers, children, spatial_handlers, effect.cancel(status_message="Target moved during binding")

        def displaced(change: Event, _source: UUID) -> None:
            if (isinstance(change, SpatialChangeEvent) and change.entity_uuid == target.uuid
                    and fixture.target_error(target) is not None):
                target.remove_condition_by_uuid(self.uuid, parent_event=change)

        for kind in (EventType.SPATIAL_ENTITY_ENTERED, EventType.SPATIAL_ENTITY_LEFT):
            handler = EventHandler(name="Chain displacement release", source_entity_uuid=self.uuid,
                trigger_conditions=[Trigger(event_type=kind, event_phase=EventPhase.EFFECT)],
                event_processor=displaced)
            EventQueue.add_spatial_handler(handler, {fixture.receiving_cell}, kind, EventPhase.EFFECT)
            spatial_handlers.append(handler.uuid)
        return modifiers, handlers, children, spatial_handlers, effect

    def _release_owned_runtime_state(self, *, parent_event: Event | None = None) -> None:
        super()._release_owned_runtime_state(parent_event=parent_event)
        if not self.applied and self.restraint_manifestation_uuid is not None:
            manifestation = BaseCondition.get(self.restraint_manifestation_uuid)
            target = Entity.get(self.target_entity_uuid) if self.target_entity_uuid is not None else None
            # The shared helper already committed its child before a later callback veto.
            # Retire only a child this rejected binding created and nobody else shares.
            if (target is not None and manifestation is not None and manifestation.parent_condition == self.uuid
                    and not manifestation.additional_parent_conditions):
                if not target.remove_condition_by_uuid(manifestation.uuid, parent_event=parent_event):
                    raise RuntimeError("Rejected chain binding could not release its restraint")



class ChainFixture(BaseCondition):
    """Existing linked-condition ownership is the fixture's sole occupancy record."""
    creates = (ChainBound,)
    name: str = "Wall chain fixture"
    description: str = "One reusable mounted fixture owns one exact physical restraint."
    condition_category: ConditionCategory = ConditionCategory.INTERNAL
    duration: Duration = Field(default_factory=lambda: Duration(duration=None, duration_type=DurationType.PERMANENT))
    receiving_cell: WorldPosition
    receiving_height: int
    allowed_sizes: frozenset[Size]
    profile: str
    escape_dc: int = 15

    def _apply(self, event: Event):
        return [], [], [], [], event.phase_to(EventPhase.EFFECT)

    def target_error(self, target: Entity) -> str | None:
        if not target.is_active or Entity.get(target.uuid) is not target:
            return "Target is unavailable"
        if target.size not in self.allowed_sizes:
            return "These cuffs do not admit this creature's size"
        if (get_map().get_entity_position(target.uuid) != self.receiving_cell
                or target.occupancy_layer is not OccupancyLayer.GROUND
                or (tile := get_map().get_tile(*self.receiving_cell)) is None
                or tile.height != self.receiving_height):
            return "Target must occupy the fixture's receiving floor"
        return None

    def snapshot_item_visual_variant(self) -> str | None:
        occupied = any((condition := BaseCondition.get(identity)) is not None and condition.applied
            for _, identity in self.linked_conditions)
        return f"{self.profile}_{'bound_reference' if occupied else 'matching_idle'}"

    def publish_owner_state(self, parent_event: Event | None) -> None:
        item = BaseBlock.get(self.target_entity_uuid) if self.target_entity_uuid is not None else None
        if isinstance(item, BaseItem) and get_map().get_object_placement(item.uuid) is not None:
            item.publish_location_state(ItemLocation.FLOOR, parent_event=parent_event)

    def unlink_condition(self, condition_uuid: UUID, *, parent_event: Event) -> None:
        super().unlink_condition(condition_uuid, parent_event=parent_event)
        self.publish_owner_state(parent_event)


class BindChains(BaseAction):
    creates = (ChainBound,)
    name: str = "Bind with chains"
    description: str = "Use an action to bind one creature at this fixture."
    target_type: TargetType = TargetType.ENTITY
    valid_target_filter: str = "all"
    include_zero_hp: bool = True
    costs: list[Cost] = Field(default_factory=chain_costs)

    def get_range(self) -> Range:
        return Range(type=RangeType.TOUCH, normal=5)

    def get_physical_access(self) -> PhysicalAccess:
        return PhysicalAccess.HAND

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> str | None:
        fixture = fixture_on(self.source_item_uuid)
        target = Entity.get(selection.target_uuids[0]) if selection.target_uuids else None
        if fixture is None or target is None:
            return "Mounted fixture or target is unavailable"
        if fixture.linked_conditions:
            return "Chains already hold a creature"
        return fixture.target_error(target)

    def _apply_costs(self, event: ActionEvent) -> ActionEvent:
        return entity_action_economy_cost_applier(event, self.source_entity_uuid)

    def _apply(self, event: ActionEvent) -> ActionEvent:
        user = Entity.get(self.source_entity_uuid)
        target = Entity.get(event.target_entity_uuid) if event.target_entity_uuid is not None else None
        fixture = fixture_on(self.source_item_uuid)
        if user is None or target is None or fixture is None:
            return event.cancel(status_message="Mounted fixture or target is unavailable")
        effect = event.phase_to(EventPhase.EFFECT)
        if effect.canceled:
            return effect
        success = True
        if target.can_take_actions():
            skill = "athletics" if target.passive_skill("athletics") >= target.passive_skill("acrobatics") else "acrobatics"
            resistance = target.roll_d20(target.skill_bonus(user.uuid, skill), RollType.CHECK,
                skill_name=skill, parent_event=effect.uuid)
            attempt = user.roll_d20(user.skill_bonus(target.uuid, "athletics"), RollType.CHECK,
                skill_name="athletics", parent_event=effect.uuid)
            success = attempt.total > resistance.total
        if not success:
            return effect.with_updates(status_message="Target resisted binding")
        error = (self.source_item_error() or self.target_access_error(target.uuid)
            or self.rule_error(user.action_scan(subjective=False), self.current_selection()))
        if error is not None or fixture_on(self.source_item_uuid) is not fixture:
            return effect.cancel(status_message=error or "Fixture changed during binding")
        bound = ChainBound(source_entity_uuid=fixture.uuid, target_entity_uuid=target.uuid,
            source_spatial_condition_uuid=fixture.uuid, fixture_uuid=self.source_item_uuid, binding_actor_uuid=user.uuid,
            check_dc=fixture.escape_dc, tags=set())
        # Reserve through the actual ownership link before admission can dispatch another action.
        fixture.add_linked_condition(target.uuid, bound.uuid)
        try:
            result = target.add_condition(bound, parent_event=effect)
        except BaseException:
            if not bound.applied:
                fixture.unlink_condition(bound.uuid, parent_event=effect)
            raise
        if result is None or result.canceled:
            fixture.unlink_condition(bound.uuid, parent_event=effect)
            return effect.with_updates(status_message="Binding was rejected")
        fixture.publish_owner_state(effect)
        return effect.with_updates(status_message=f"{target.name} is bound by the chains")


class ReleaseChains(BaseAction):
    name: str = "Release chains"
    description: str = "Use an action to release the creature held by this fixture."
    target_type: TargetType = TargetType.SELF
    costs: list[Cost] = Field(default_factory=chain_costs)

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> str | None:
        fixture = fixture_on(self.source_item_uuid)
        if fixture is None or not fixture.linked_conditions:
            return "Chains hold no creature"
        if fixture.linked_conditions[0][0] == self.source_entity_uuid:
            return "The bound creature must escape; a helper can release it"
        return None

    def _apply_costs(self, event: ActionEvent) -> ActionEvent:
        return entity_action_economy_cost_applier(event, self.source_entity_uuid)

    def _apply(self, event: ActionEvent) -> ActionEvent:
        fixture = fixture_on(self.source_item_uuid)
        if fixture is None or not fixture.linked_conditions:
            return event.cancel(status_message="Chains hold no creature")
        target_uuid, membership_uuid = fixture.linked_conditions[0]
        target = Entity.get(target_uuid)
        if target is None or target.uuid == self.source_entity_uuid:
            return event.cancel(status_message="An adjacent helper must release the chains")
        effect = event.phase_to(EventPhase.EFFECT)
        if not effect.canceled:
            error = self.source_item_error()
            if (error is not None or fixture_on(self.source_item_uuid) is not fixture
                    or fixture.linked_conditions != [(target_uuid, membership_uuid)]
                    or Entity.get(target_uuid) is not target or not target.is_active):
                return effect.cancel(status_message=error or "Fixture or prisoner changed during release")
            released = target.remove_condition_by_uuid(membership_uuid, parent_event=effect)
            return effect.with_updates(status_message="Chains released" if released else "Release rejected")
        return effect
