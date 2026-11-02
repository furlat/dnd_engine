"""Runtime actions and item types for interactive environment objects."""

import random
from dataclasses import replace
from typing import Optional, List, Tuple, cast as type_cast
from uuid import UUID, uuid4
from pydantic import Field, PrivateAttr

from dnd.core.base_actions import (
    cell_occupied,
    BaseAction,
    ActionEvent,
    TargetType,
    Cost,
    ActionDiscoveryDescription,
)
from dnd.core.action_types import ActionSelection
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition
from dnd.core.concealment_types import ConcealedAspect
from dnd.core.events import Event, EventPhase
from dnd.types.abilities import SkillName
from dnd.core.gridmap import get_map
from dnd.core.item_types import ContainerState, ItemDestructionProfile, ItemIntegrity, ItemLocation, ItemPresentationState
from dnd.blocks.base_item import BaseItem, UsableItem
from dnd.blocks.inventory import Inventory
from dnd.entity import Entity
from dnd.items.environment import DirectionalDoor
from dnd.items.environment_controls import control_value, linked_item
from dnd.types.controls import ControlLink as LeverLink
from dnd.items.torches import WallTorch
from dnd.spatial.environmental_conditions import SpikeTrap
from dnd.spatial.portals import Portal
from dnd.spatial.mechanisms import FiniteTrap
from dnd.spatial.jaws import JawTrap
from dnd.spatial.gas_traps import GasVent
from dnd.types.traps import TrapState
from dnd.types.discovery import ActorScan
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec
from dnd.core.base_object import empty_list
from dnd.world_authoring import author_item_change


class OpenDoorAction(BaseAction):
    """Opens a closed door."""

    name: str = Field(default="Open Door", description="Action name for opening a door.")
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Door actions target the source user and resolve through source_item_uuid.",
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description="No-cost action-economy payload for opening a door.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the door item this action opens.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        if self.source_item_uuid is None:
            return "No door linked"
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DoorObject) or not door.is_active:
            return "Door not found"
        if door.is_open:
            return "Door already open"
        if door.is_held_shut():
            return "Locked"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        if self.source_item_uuid is None:
            return execution_event.cancel(status_message="No door linked")
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DoorObject) or not door.is_active:
            return execution_event.cancel(status_message="Door not found")
        old_blocks_movement = door.blocks_movement
        old_blocks_optics = door.blocks_optics_field
        old_blocks_propagation = door.blocks_propagation_field
        door.is_open = True
        door.blocks_movement = False
        door.blocks_optics_field = False
        door.blocks_propagation_field = False
        door._notify_blocking_changed(
            old_blocks_movement,
            old_blocks_optics,
            old_blocks_propagation,
            parent_event=execution_event.uuid,
        )
        effect = execution_event.phase_to(EventPhase.EFFECT, status_message="Door opened")
        return effect.with_updates(status_message="Door opened")


class CloseDoorAction(BaseAction):
    """Closes an open door."""

    name: str = Field(default="Close Door", description="Action name for closing a door.")
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Door actions target the source user and resolve through source_item_uuid.",
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description="No-cost action-economy payload for closing a door.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the door item this action closes.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        if self.source_item_uuid is None:
            return "No door linked"
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DoorObject) or not door.is_active:
            return "Door not found"
        if not door.is_open:
            return "Door already closed"
        grid = get_map()
        door_pos = grid.get_object_position(door.uuid)
        if door_pos and cell_occupied(scan, door_pos):
            return "Can't close door — someone is standing in the doorway"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        if self.source_item_uuid is None:
            return execution_event.cancel(status_message="No door linked")
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DoorObject) or not door.is_active:
            return execution_event.cancel(status_message="Door not found")
        old_blocks_movement = door.blocks_movement
        old_blocks_optics = door.blocks_optics_field
        old_blocks_propagation = door.blocks_propagation_field
        door.is_open = False
        door.blocks_movement = True
        door.blocks_optics_field = True
        door.blocks_propagation_field = True
        door._notify_blocking_changed(
            old_blocks_movement,
            old_blocks_optics,
            old_blocks_propagation,
            parent_event=execution_event.uuid,
        )
        effect = execution_event.phase_to(EventPhase.EFFECT, status_message="Door closed")
        return effect.with_updates(status_message="Door closed")


class DoorObject(UsableItem):
    """Door that surfaces exactly the action valid for its current state."""
    creates = (OpenDoorAction, CloseDoorAction)

    name: str = Field(default="Door", description="Display name for the test door.")
    armor_class: int = Field(default=15, ge=0)
    is_pickable: bool = Field(default=False, description="Doors are fixed environment objects.")
    map_char: str = Field(default="\u03c0", description="Map glyph for the test door.")
    blocks_movement: bool = Field(default=True, description="Closed doors block movement.")
    blocks_optics_field: bool = Field(default=True, description="Closed doors block ordinary optics.")
    blocks_propagation_field: bool = Field(default=True, description="Closed doors block physical propagation.")
    is_open: bool = Field(default=False, description="Whether the door is currently open.")
    world_placement_spec: WorldPlacementSpec | None = Field(
        default_factory=lambda: WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=True,
                                                   vertical_extent_steps=2),
        frozen=True, description="A door fills its storey's two 5-ft bands.")

    is_targetable: bool = True

    def model_post_init(self, __context) -> None:
        super().model_post_init(__context)
        if self.health is None:
            self.health = self.create_item_health(self.uuid, 18)
        if self.destruction_profile is None:
            self.destruction_profile = ItemDestructionProfile(name=f"Broken {self.name}")

    def get_spatial_open_state(self) -> Optional[bool]:
        """Return the door-open state used by spatial event metadata."""
        return self.is_open

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        """Return open or close actions according to the door state."""
        if not self.is_active:
            return []
        if self.is_open:
            grid = get_map()
            door_pos = grid.get_object_position(self.uuid)
            if door_pos and grid.get_entities_at(door_pos):
                return []
            return [
                self.bind_dynamic_use_action(
                    CloseDoorAction(use_register=False,
                        source_entity_uuid=user_entity_uuid,
                        source_item_uuid=self.uuid,
                        template=True,
                    ),
                )
            ]
        return [
            self.bind_dynamic_use_action(
                OpenDoorAction(use_register=False,
                    source_entity_uuid=user_entity_uuid,
                    source_item_uuid=self.uuid,
                    template=True,
                ),
            )
        ]
class PullLeverAction(BaseAction):
    """Set one linked trap's mechanical state without removing its owner."""

    name: str = Field(default="Pull Lever", description="Action name for pulling a trap lever.")
    description: str = Field(default="Changes the linked trap's mechanical state", description="Action description shown for trap levers.")
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Trap levers target the source user and resolve through source_item_uuid.",
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description="No-cost action-economy payload for pulling a trap lever.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the lever item this action pulls.",
    )
    trap_condition_uuid: Optional[UUID] = Field(
        default=None,
        description="Exact installed mechanism UUID controlled by this lever.",
    )
    desired_state: TrapState = TrapState.DEACTIVATED

    def get_semantic_key(self) -> str:
        """Describe the selected trap operation independently of item identity."""
        return f"action.environment.trap_lever.set_{self.desired_state.value}"

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        lever = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if self.source_item_uuid is not None and (not isinstance(lever, TrapLever) or not lever.is_active):
            return "Lever is unavailable"
        if self.trap_condition_uuid is None:
            return "No trap linked"
        condition = BaseCondition.get(self.trap_condition_uuid)
        if not isinstance(condition, (SpikeTrap, Portal, FiniteTrap, JawTrap, GasVent)) or not condition.applied:
            return "Linked trap is unavailable"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        lever = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if self.source_item_uuid is not None and (not isinstance(lever, TrapLever) or not lever.is_active):
            return execution_event.cancel(status_message="Lever is unavailable")
        if self.trap_condition_uuid is None:
            return execution_event.cancel(status_message="No trap linked")
        condition = BaseCondition.get(self.trap_condition_uuid)
        if not isinstance(condition, (SpikeTrap, Portal, FiniteTrap, JawTrap, GasVent)) or not condition.applied:
            return execution_event.cancel(status_message="Linked trap is unavailable")
        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message="Pulling trap lever",
        )
        if effect.canceled:
            return effect
        if isinstance(lever, TrapLever) and not lever.is_active:
            return effect.cancel(status_message="Lever is unavailable")
        if condition.trap_state is not self.desired_state and not condition.set_trap_state(
            self.desired_state, parent_event=effect,
        ):
            return effect.cancel(status_message="Trap state change was rejected")
        lever = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if isinstance(lever, TrapLever) and lever.is_active:
            # The physical handle moves on a pull, independently of the trap's state.
            lever.is_engaged = not lever.is_engaged
            lever.publish_location_state(ItemLocation.FLOOR, parent_event=effect)
        return effect.with_updates(status_message="Lever pulled")


class TrapLever(UsableItem):
    """Fixed trap control; activation capability and charge budget are independent."""

    name: str = Field(default="Trap Lever", description="Display name for the trap lever.")
    is_pickable: bool = Field(default=False, description="Trap levers are fixed environment objects.")
    map_char: str = Field(default="\u03bb", description="Map glyph for the trap lever.")
    is_engaged: bool = False
    allow_activation: bool = False

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        actions = super().get_use_actions(user_entity_uuid)
        if not self.allow_activation:
            return actions
        available: List[BaseAction] = []
        for action in actions:
            if not isinstance(action, PullLeverAction):
                available.append(action)
                continue
            condition = BaseCondition.get(action.trap_condition_uuid) if action.trap_condition_uuid else None
            if not isinstance(condition, (SpikeTrap, Portal, FiniteTrap, JawTrap, GasVent)) or not condition.applied:
                continue
            if isinstance(condition, (FiniteTrap, JawTrap, GasVent)):
                action.desired_state = (TrapState.DEACTIVATED if condition.trap_state is TrapState.READY
                                        else TrapState.READY)
                action.name = {TrapState.READY: "Deactivate Trap", TrapState.ACTIVATED: "Reset Trap",
                               TrapState.DEACTIVATED: "Arm Trap"}[condition.trap_state]
            else:
                action.desired_state = (TrapState.ACTIVATED if self.is_engaged
                                        else TrapState.DEACTIVATED)
                action.name = "Activate Trap" if action.desired_state is TrapState.ACTIVATED else "Deactivate Trap"
            available.append(action)
        return available

    def to_item_presentation_state(
        self,
        *,
        stack_count: Optional[int] = None,
    ) -> ItemPresentationState:
        """Expose the one exact authored mechanism identity."""
        targets = {
            action.trap_condition_uuid
            for action in self.use_action_templates
            if isinstance(action, PullLeverAction)
            and action.trap_condition_uuid is not None
        }
        if len(targets) > 1:
            raise ValueError("Trap Lever has multiple distinct condition targets")
        return super().to_item_presentation_state(
            stack_count=stack_count,
        ).model_copy(update={
            "linked_spatial_condition_uuid": next(iter(targets), None),
            "is_engaged": self.is_engaged,
        })


class ToggleLeverAction(BaseAction):
    """Move the handle after its linked item's requested state is satisfied."""

    name: str = "Toggle Lever"
    target_type: TargetType = TargetType.SELF
    costs: List[Cost] = Field(default_factory=empty_list)

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        lever = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(lever, ControlLever) or not lever.is_active:
            return "Lever not found"
        target = lever.get_linked_item()
        if target is None:
            return "Linked item not found"
        if not lever.container_accessible():
            return "Open the container first"
        desired_value = lever.link.engaged_value if lever.request_only or not lever.is_engaged else not lever.link.engaged_value
        if control_value(target) != desired_value and not target.get_use_actions(self.source_entity_uuid):
            return "Linked item cannot change state"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        lever = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(lever, ControlLever) or not lever.is_active:
            return execution_event.cancel(status_message="Lever not found")
        target = lever.get_linked_item()
        if target is None:
            return execution_event.cancel(status_message="Linked item not found")
        next_engaged = lever.request_only or not lever.is_engaged
        desired_value = lever.link.engaged_value if next_engaged else not lever.link.engaged_value
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if effect.canceled:
            return effect
        if not lever.is_active or not lever.container_accessible():
            return effect.cancel(status_message="Lever is unavailable")
        target = lever.get_linked_item()
        if target is None:
            return effect.cancel(status_message="Linked item not found")
        if control_value(target) != desired_value:
            actions = target.get_use_actions(self.source_entity_uuid)
            if not actions:
                return effect.cancel(status_message="Linked item cannot change state")
            actor = Entity.get(self.source_entity_uuid)
            if actor is None:
                return effect.cancel(status_message="Lever user is absent")
            # The linked item's action, reached through this lever (its selection's controller).
            result = actor.perform(actions[0], replace(actions[0].current_selection(), controller_uuid=lever.uuid),
                                   parent_event=effect)
            if result is None or result.canceled or control_value(target) != desired_value:
                return effect.cancel(status_message="Linked item did not change state")
        if lever.is_active:
            lever.is_engaged = next_engaged
            lever.publish_location_state(ItemLocation.FLOOR, parent_event=effect)
        return effect.with_updates(status_message="Lever engaged" if next_engaged else "Lever disengaged")


class ControlLever(UsableItem):
    """A reusable handle with one private, explicitly typed item connection."""
    creates = (ToggleLeverAction,)

    name: str = "Control Lever"
    is_pickable: bool = False
    is_engaged: bool = False
    link: LeverLink
    request_only: bool = False
    requires_open_container_uuid: UUID | None = None

    def container_accessible(self) -> bool:
        if self.requires_open_container_uuid is None:
            return True
        container = BaseBlock.get(self.requires_open_container_uuid)
        return isinstance(container, StorageChest) and container.is_active and container.is_open

    def get_linked_item(self) -> WallTorch | DirectionalDoor | None:
        return linked_item(self.link)

    def get_item_control_link(self) -> Optional[LeverLink]:
        return self.link if self.get_linked_item() is not None else None

    def to_item_presentation_state(self, *, stack_count: Optional[int] = None) -> ItemPresentationState:
        return super().to_item_presentation_state(stack_count=stack_count).model_copy(
            update={"is_engaged": self.is_engaged},
        )

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        if not self.is_active or not self.container_accessible():
            return []
        return [self.bind_dynamic_use_action(ToggleLeverAction(use_register=False,
            source_entity_uuid=user_entity_uuid,
            source_item_uuid=self.uuid,
            template=True,
        ))]


class OpenChestAction(BaseAction):
    """Open a chest without transferring its private contents."""

    name: str = "Open Chest"
    target_type: TargetType = TargetType.SELF
    costs: List[Cost] = Field(default_factory=empty_list)

    def source_item_error(self, *, subjective: bool = False) -> Optional[str]:
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        return (chest.contact_error(self.source_entity_uuid, subjective=subjective)
            if isinstance(chest, StorageChest) else "Chest not found")

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(chest, StorageChest) or not chest.has_lid or not chest.is_active or chest.is_open:
            return "Chest cannot open"
        if chest.is_held_shut():
            return "Locked"
        return chest.open_error(True)

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(chest, StorageChest) or not chest.is_active:
            return execution_event.cancel(status_message="Chest not found")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if not effect.canceled:
            if not chest.set_open(True, parent_event=effect):
                return effect.cancel(status_message="Container opening was refused")
        return effect


class CloseChestAction(BaseAction):
    """Close a chest independently of its remaining contents."""

    name: str = "Close Chest"
    target_type: TargetType = TargetType.SELF
    costs: List[Cost] = Field(default_factory=empty_list)

    def source_item_error(self, *, subjective: bool = False) -> Optional[str]:
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        return (chest.contact_error(self.source_entity_uuid, subjective=subjective)
            if isinstance(chest, StorageChest) else "Chest not found")

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(chest, StorageChest) or not chest.has_lid or not chest.is_active or not chest.is_open:
            return "Chest cannot close"
        return chest.open_error(False)

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(chest, StorageChest) or not chest.is_active:
            return execution_event.cancel(status_message="Chest not found")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if not effect.canceled:
            if not chest.set_open(False, parent_event=effect):
                return effect.cancel(status_message="Container closure was refused")
        return effect


class LootAllAction(BaseAction):
    """Transfer all items from a container to the entity's inventory."""

    name: str = Field(default="Loot All", description="Action name for looting a chest.")
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Chest looting targets the source user and resolves through source_item_uuid.",
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description="No-cost action-economy payload for looting a chest.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the chest item this action loots.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        if self.source_item_uuid is None:
            return "No chest linked"
        chest = BaseBlock.get(self.source_item_uuid)
        if not isinstance(chest, StorageChest):
            return "Chest not found"
        if chest.is_active and not chest.is_open:
            return "Chest is closed"
        if not chest.chest_inventory.items:
            return "Chest is empty"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity:
            return execution_event.cancel(status_message="Entity not found")
        if self.source_item_uuid is None:
            return execution_event.cancel(status_message="No chest linked")
        chest = BaseBlock.get(self.source_item_uuid)
        if not isinstance(chest, StorageChest):
            return execution_event.cancel(status_message="Chest not found")
        looted = 0
        for item in list(chest.chest_inventory.items.values()):
            if entity.loot_item(item, parent_event=execution_event):
                looted += 1
        effect = execution_event.phase_to(
            EventPhase.EFFECT, status_message=f"Looted {looted} items")
        return effect.with_updates(
            status_message=f"Looted {looted} items from chest")

    def source_item_error(self, *, subjective: bool = False) -> Optional[str]:
        """A broken container still supplies looting, using ordinary hand contact."""
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(chest, StorageChest) or not chest.has_accessible_contents():
            return "Chest contents are unavailable"
        return chest.contact_error(self.source_entity_uuid, subjective=subjective)


class LootItemAction(BaseAction):
    """Transfer one exact child of an accessible chest through native inventory."""

    name: str = "Loot"
    target_type: TargetType = TargetType.SELF
    costs: List[Cost] = Field(default_factory=empty_list)
    loot_item_uuid: UUID

    def describe_discovery(self) -> ActionDiscoveryDescription:
        return ActionDiscoveryDescription(loot_item_uuid=self.loot_item_uuid)

    def source_item_error(self, *, subjective: bool = False) -> Optional[str]:
        chest = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(chest, StorageChest) or not chest.has_accessible_contents():
            return "Chest contents are unavailable"
        child = chest.chest_inventory.items.get(self.loot_item_uuid)
        if (child is None or child.stored_in_uuid != chest.chest_inventory.uuid
                or not child.is_pickable or child.intrinsic_owner_uuid is not None):
            return "Item no longer belongs to this chest"
        entity = Entity.get(self.source_entity_uuid)
        if entity is None or not entity.inventory.can_add(child):
            return "Inventory cannot accept this item"
        if subjective and not chest.contents_visible_to(self.source_entity_uuid):
            return "Chest contents are not visible"
        return chest.contact_error(self.source_entity_uuid, subjective=subjective)

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        error = self.source_item_error()
        if error is not None:
            return execution_event.cancel(status_message=error)
        chest = BaseBlock.get(self.source_item_uuid)
        entity = Entity.get(self.source_entity_uuid)
        assert isinstance(chest, StorageChest) and entity is not None
        child = chest.chest_inventory.items[self.loot_item_uuid]
        name = child.name
        if not entity.loot_item(child, parent_event=execution_event):
            return execution_event.cancel(status_message="Item transfer was rejected")
        return execution_event.phase_to(EventPhase.EFFECT, status_message=f"Looted {name}")


class StorageChest(UsableItem):
    """One container, its actual inventory, and an optional independent lid."""
    creates = (OpenChestAction, CloseChestAction, LootItemAction)

    is_open: bool = False
    has_lid: bool = Field(default=True, frozen=True)
    _storage_announced: bool = PrivateAttr(default=False)
    destruction_profile: Optional[ItemDestructionProfile] = Field(
        default_factory=lambda: ItemDestructionProfile(name="Broken Chest"),
        description="The physical container remains available if a spill is rejected.",
    )

    name: str = Field(default="Chest", description="Display name for the storage chest.")
    is_pickable: bool = Field(default=False, description="Chests are fixed environment objects by default.")
    map_char: str = Field(default="\u03a9", description="Map glyph for the storage chest.")
    is_targetable: bool = Field(default=False, description="Whether attacks can target this chest.")
    chest_inventory: Inventory = Field(
        default_factory=lambda: Inventory(source_entity_uuid=uuid4(), name="Chest Storage"),
        description="Inventory block containing nested chest contents.",
    )
    fill_looks: Tuple[str, str, str] | None = Field(
        default=None, frozen=True,
        description="For a display (a rack, a stand, a wall mount): its art when full, partly emptied and empty.",
    )
    display_capacity: int = Field(default=1, ge=1, description="How many pieces a full display holds.")
    fill_item_ids: frozenset[str] | None = Field(default=None, frozen=True,
        description="When authored, only this stock contributes to the container's fill appearance.")

    def contact_error(self, user_entity_uuid: UUID, *, subjective: bool = False) -> str | None:
        """Recheck inventory ownership or floor contact, including stale inventory commands."""
        entity = Entity.get(user_entity_uuid)
        if entity is None:
            return "User is unavailable"
        if self.stored_in_uuid == entity.inventory.uuid and entity.inventory.items.get(self.uuid) is self:
            return None
        if get_map().get_object_placement(self.uuid) is None:
            return "Container is not in this user's inventory"
        if get_map().manual_object_contact(user_entity_uuid, self.uuid, subjective=subjective) is None:
            return "Container is out of physical reach"
        return None

    def publish_container_state(self, *, parent_event: Event) -> None:
        if self.tile_uuid is not None:
            self.publish_location_state(ItemLocation.FLOOR, parent_event=parent_event)
        elif self.stored_in_uuid is not None:
            self.publish_location_state(ItemLocation.INVENTORY, owner_uuid=self.owner_uuid,
                container_uuid=self.stored_in_uuid, parent_event=parent_event)

    def to_item_presentation_state(self, *, stack_count: Optional[int] = None) -> ItemPresentationState:
        state = super().to_item_presentation_state(stack_count=stack_count)
        if self.contents_gated():
            state = state.model_copy(update={"contents_concealed": True})
        if self.fill_looks is None or not self.is_active:
            return state
        held = sum(1 for item in self.chest_inventory.items.values()
            if self.fill_item_ids is None or item.item_id in self.fill_item_ids)
        full, partly, empty = self.fill_looks
        look = full if held >= self.display_capacity else empty if held == 0 else partly
        return state.model_copy(update={"visual_variant_id": look})

    def on_storage_changed(self, parent_event: Event) -> None:
        """A display shows what is left: republish its look once its contents change."""
        if self.fill_looks is not None:
            self.publish_container_state(parent_event=parent_event)

    def get_spatial_open_state(self) -> bool:
        return self.is_open

    def open_error(self, opened: bool) -> str | None:
        return next((error for condition in self.active_conditions_by_uuid.values()
            if (error := condition.owner_open_error(opened)) is not None), None)

    def set_open(self, is_open: bool, *, parent_event: Event) -> bool:
        if not self.has_lid or not self.is_active or (is_open and self.is_held_shut()) or self.open_error(is_open):
            return False
        if self.is_open == is_open:
            return True
        self.is_open = is_open
        for condition in tuple(self.active_conditions_by_uuid.values()):
            condition.on_owner_open_changed(parent_event)
        self.publish_container_state(parent_event=parent_event)
        if is_open:
            for condition in tuple(self.active_conditions.values()):
                condition.on_owner_opened(parent_event)
        return True

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        if not self.is_active:
            if not self.chest_inventory.items:
                return []
            actions = [self.bind_dynamic_use_action(template.model_copy(deep=True, update={
                "uuid": uuid4(), "source_entity_uuid": user_entity_uuid,
                "source_item_uuid": self.uuid,
                "source_item_presentation": self.to_item_presentation_state(),
            })) for template in self.use_action_templates if isinstance(template, LootAllAction)]
        else:
            lid_action = CloseChestAction if self.is_open else OpenChestAction
            actions = [self.bind_dynamic_use_action(lid_action(use_register=False,
                source_entity_uuid=user_entity_uuid,
                source_item_uuid=self.uuid,
                template=True,
            ))] if self.has_lid else []
            if self.is_open and self.chest_inventory.items and not self.contents_gated():
                actions.extend(super().get_use_actions(user_entity_uuid))
        if self.has_accessible_contents() and self.contents_visible_to(user_entity_uuid):
            actions.extend(self.bind_dynamic_use_action(LootItemAction(use_register=False,
                source_entity_uuid=user_entity_uuid, source_item_uuid=self.uuid,
                loot_item_uuid=child.uuid, name=f"Loot {child.name}", template=True,
            )) for child in self.chest_inventory.items.values() if child.is_pickable)
        return actions

    def contents_visible_to(self, user_entity_uuid: UUID) -> bool:
        entity = Entity.get(user_entity_uuid)
        if (entity is not None and self.stored_in_uuid == entity.inventory.uuid
                and entity.inventory.items.get(self.uuid) is self):
            return True
        contact = entity.senses.objects.get(self.uuid) if entity is not None else None
        return contact is not None and contact.visual

    def has_accessible_contents(self) -> bool:
        return bool(self.chest_inventory.items) and (not self.is_active or self.is_open) and not self.contents_gated()

    def contents_gated(self) -> bool:
        """Whether hidden contents (an unsearched drawer, a false back) are out of reach."""
        return self.is_active and self.concealment_holder(ConcealedAspect.CONTENTS) is not None

    def should_include_in_available_object_actions(self) -> bool:
        return super().should_include_in_available_object_actions() or self.has_accessible_contents()

    def get_storage_block(self) -> BaseBlock:
        """Expose contained items through the canonical item-storage capability."""
        return self.chest_inventory

    def snapshot_container_states(self) -> tuple[ContainerState, ...]:
        children = tuple(sorted(self.chest_inventory.items.values(), key=lambda item: str(item.uuid)))
        return (ContainerState(item=self.to_item_presentation_state(),
            items=tuple(item.to_item_presentation_state() for item in children), owner_uuid=self.owner_uuid),
            *(row for child in children for row in child.snapshot_container_states()))

    def location_container_states(self) -> tuple[ContainerState, ...]:
        return () if self._storage_announced else self.snapshot_container_states()

    def record_container_materialization(self) -> None:
        if not self._storage_announced:
            self._storage_announced = True
            for child in self.chest_inventory.items.values():
                child.record_container_materialization()

    def _on_destroy(self, parent_event: Optional[Event]) -> None:
        """Spill all contents onto the ground at chest's position."""
        pos = self.get_position()
        if pos is None:
            return
        for item_uuid in list(self.chest_inventory.items.keys()):
            item = self.chest_inventory.items[item_uuid]
            grid = get_map()
            prepared = grid.prepare_object_placement(
                item.uuid, pos, parent_event.uuid if parent_event is not None else None,
            )
            if prepared is None:
                continue
            if (self.chest_inventory.items.get(item_uuid) is not item
                    or not grid.validate_prepared_object_placement(prepared)):
                grid.cancel_object_placement(prepared, "Chest contents changed during spill admission")
                continue
            self.chest_inventory.remove_item(item_uuid)
            item.owner_uuid = None
            item.stored_in_uuid = None
            grid.commit_object_placement(prepared)
            item.publish_location_state(ItemLocation.FLOOR, parent_event=parent_event)


class RestAction(BaseAction):
    """Rest at a campfire to heal."""

    name: str = Field(default="Rest", description="Action name for taking a campfire rest.")
    target_type: TargetType = Field(default=TargetType.SELF, description="Campfire rest targets the acting entity.")
    costs: List[Cost] = Field(default_factory=empty_list, description="No-cost action-economy payload for campfire rest.")
    source_item_uuid: Optional[UUID] = Field(default=None, description="UUID of the campfire item used for rest.")

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity:
            return execution_event.cancel(status_message="Entity not found")
        heal_amount = random.randint(1, 6)
        entity.receive_healing(
            heal_amount, entity.uuid,
            source_description="Campfire Rest",
            parent_event=execution_event.uuid
        )
        effect = execution_event.phase_to(
            EventPhase.EFFECT, status_message=f"Healed {heal_amount}")
        return effect.with_updates(
            status_message="Rested at campfire")


class CookAction(BaseAction):
    """Cook at a campfire for temporary HP."""

    name: str = Field(default="Cook", description="Action name for cooking at a campfire.")
    target_type: TargetType = Field(default=TargetType.SELF, description="Campfire cooking targets the acting entity.")
    costs: List[Cost] = Field(default_factory=empty_list, description="No-cost action-economy payload for campfire cooking.")
    source_item_uuid: Optional[UUID] = Field(default=None, description="UUID of the campfire item used for cooking.")

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity:
            return execution_event.cancel(status_message="Entity not found")
        entity.health.add_temporary_hit_points(3, self.source_entity_uuid, parent_event=execution_event.uuid)
        effect = execution_event.phase_to(
            EventPhase.EFFECT, status_message="Gained 3 temp HP")
        return effect.with_updates(
            status_message="Cooked at campfire")


class ActivateDeviceAction(BaseAction):
    """Activate an arcane device. Requires Arcana proficiency (static pre_validate check)."""

    name: str = Field(default="Activate Device", description="Action name for using an arcane device.")
    target_type: TargetType = Field(default=TargetType.SELF, description="Arcane devices target the acting entity.")
    costs: List[Cost] = Field(default_factory=empty_list, description="No-cost action-economy payload for device activation.")
    source_item_uuid: Optional[UUID] = Field(default=None, description="UUID of the arcane device item being used.")
    heal_amount: int = Field(default=5, description="Hit points restored by the arcane device.")

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        """Require Arcana proficiency independently of action affordability."""
        entity = Entity.get(self.source_entity_uuid)
        if entity is None or not entity.skill_set.get_skill(type_cast(SkillName, "arcana")).proficiency:
            return "Activating this device requires Arcana proficiency"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        if not entity:
            return execution_event.cancel(status_message="Entity not found")
        entity.receive_healing(
            self.heal_amount, entity.uuid,
            source_description="Arcane Device",
            parent_event=execution_event.uuid
        )
        effect = execution_event.phase_to(EventPhase.EFFECT,
            status_message=f"Healed {self.heal_amount} HP")
        return effect.with_updates(status_message="Arcane device activated")


class ArcaneDevice(UsableItem):
    """Environment object requiring Arcana proficiency to use."""

    name: str = Field(default="Arcane Device", description="Display name for the arcane device.")
    is_pickable: bool = Field(default=False, description="Arcane devices are fixed environment objects.")


def set_item_open(item: BaseItem, is_open: bool, *, author_uuid: UUID) -> Event:
    """An editor opens or closes a door or a lidded container through its own rule (a held-shut door stays closed),
    as a sensor does, with no creature."""
    if isinstance(item, DirectionalDoor):
        return author_item_change(item, lambda effect: item.request_open(is_open, parent_event=effect),
                                  author_uuid=author_uuid)
    if isinstance(item, StorageChest):
        return author_item_change(item, lambda effect: item.set_open(is_open, parent_event=effect),
                                  author_uuid=author_uuid)
    raise ValueError(f"{item.name} does not open")


def set_item_lit(item: BaseItem, is_lit: bool, *, author_uuid: UUID) -> Event:
    """An editor lights or puts out a wall or standing torch through its own rule, as a sensor does."""
    if not isinstance(item, WallTorch):
        raise ValueError(f"{item.name} is not a torch")
    def change(effect: Event) -> bool:
        if is_lit:
            item.light(parent_event=effect.uuid)
        else:
            item.put_out(parent_event=effect.uuid)
        return item.is_lit is is_lit
    return author_item_change(item, change, author_uuid=author_uuid)
