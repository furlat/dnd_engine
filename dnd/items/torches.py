"""Portable and fixed torch items with canonical portable-item content."""

from __future__ import annotations

from dnd.types.position import WorldPosition
from dnd.types.senses import LightAppearance

from typing import List, Optional, Tuple
from uuid import UUID

from pydantic import Field

from dnd.blocks.base_item import BaseItem, PreparedItemRetirement, UsableItem
from dnd.core.action_types import ActionSelection
from dnd.core.base_actions import ActionEvent, BaseAction, Cost, TargetType
from dnd.core.base_block import BaseBlock
from dnd.core.content.descriptors import (
    ContentDescriptorSpec,
    ContentOrdering,
    ContentPresentation,
    ContentVisibility,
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
)
from dnd.core.content.runtime import RuntimeBehaviorKind
from dnd.core.events import Event, EventPhase, EventQueue, ExposedFlameEvent, ItemDestructionEvent, SpatialChangeEvent
from dnd.types.discovery import ActorScan
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemLocation, ItemPresentationState
from dnd.entity import Entity
from dnd.core.base_object import empty_list


def _publish_torch_light(change: SpatialChangeEvent | None) -> None:
    """Finish the already committed light fact even when an EFFECT observer fails."""
    if change is None:
        return
    try:
        get_map().publish_committed_spatial_event(change)
    except BaseException as failure:
        versions = EventQueue.get_events_by_lineage(change.lineage_uuid)
        if versions and versions[-1].phase is not EventPhase.COMPLETION:
            try:
                versions[-1].phase_to(EventPhase.COMPLETION)
            except BaseException as completion_failure:
                raise BaseExceptionGroup("Torch light publication failed",
                    [failure, completion_failure]) from failure
        raise


def _torch_action_identity(
    *,
    content_id: str,
    display_name: str,
    description: str,
    sort_order: int,
):
    """Declare one exact portable-torch action beside its providing item."""
    return behavior_identity(
        definition_kind=ContentDefinitionKind.ACTION,
        runtime_behavior_kind=RuntimeBehaviorKind.ACTION,
        pack_id="content.neurodragon",
        content_id=content_id,
        version=1,
        descriptor=ContentDescriptorSpec(
            display_name=display_name,
            description=description,
            tags=("action", "item", "torch"),
            visibility=ContentVisibility.PUBLIC,
            presentation=ContentPresentation(
                icon_key=content_id,
                visual_variant_key=content_id,
                vfx_profile=content_id,
                ui_group="actions.item",
            ),
            ordering=ContentOrdering(
                sort_group="actions.item",
                sort_order=sort_order,
            ),
        ),
        provenance=ContentProvenance(
            primary_source_id="neurodragon.original_b2b3930",
            source_anchor=(
                "Neurodragon original content baseline: "
                f"{display_name}"
            ),
            relation=ContentProvenanceRelation.ORIGINAL_CONTENT,
            fidelity=ContentFidelity.COMPLETE,
            review_status=ContentReviewStatus.REVIEWED,
            notes="Existing portable-torch action preserved exactly.",
        ),
    )


@_torch_action_identity(
    content_id="action.item.torch.ignite",
    display_name="Ignite Torch",
    description="Ignite a carried torch.",
    sort_order=10,
)
class IgniteTorchAction(BaseAction):
    """Ignite a portable torch and anchor its light to the carrier."""

    name: str = Field(
        default="Ignite Torch",
        description="Action name for lighting a torch.",
    )
    description: str = Field(
        default="Light the torch",
        description="Action description shown for torch ignition.",
    )
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description=(
            "Torch actions target the source user and resolve through "
            "source_item_uuid."
        ),
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description="No-cost action-economy payload for igniting a torch.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the torch item this action ignites.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        if self.source_item_uuid is None:
            return "No torch linked"
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, Torch):
            return "Torch not found"
        if torch.is_lit:
            return "Torch already lit"
        return None

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        if self.source_item_uuid is None:
            return execution_event.cancel(status_message="No torch linked")
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, Torch):
            return execution_event.cancel(status_message="Torch not found")
        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message="Ignite torch admitted",
        )
        if effect.canceled:
            return effect
        torch.ignite(
            self.source_entity_uuid,
            parent_event=effect.uuid,
        )
        return effect.with_updates(
            status_message="Torch ignited",
        )


@_torch_action_identity(
    content_id="action.item.torch.extinguish",
    display_name="Extinguish Torch",
    description="Extinguish a carried torch.",
    sort_order=20,
)
class ExtinguishTorchAction(BaseAction):
    """Extinguish a portable torch and remove its anchored light."""

    name: str = Field(
        default="Extinguish Torch",
        description="Action name for putting out a torch.",
    )
    description: str = Field(
        default="Put out the torch",
        description="Action description shown for torch extinguishing.",
    )
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description=(
            "Torch actions target the source user and resolve through "
            "source_item_uuid."
        ),
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description="No-cost action-economy payload for extinguishing a torch.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the torch item this action extinguishes.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        if self.source_item_uuid is None:
            return "No torch linked"
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, Torch):
            return "Torch not found"
        if not torch.is_lit:
            return "Torch not lit"
        return None

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        if self.source_item_uuid is None:
            return execution_event.cancel(status_message="No torch linked")
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, Torch):
            return execution_event.cancel(status_message="Torch not found")
        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message="Extinguish torch admitted",
        )
        if effect.canceled:
            return effect
        torch.extinguish(parent_event=effect.uuid)
        return effect.with_updates(
            status_message="Torch extinguished",
        )


class Torch(UsableItem):
    """A portable torch whose temporary light follows its carrier."""
    creates = (IgniteTorchAction, ExtinguishTorchAction)

    name: str = Field(
        default="Torch",
        description="Display name for the torch.",
    )
    description: str = Field(
        default=(
            "A torch that provides very bright light in 10ft, bright light "
            "in 10ft, and dim light in 20ft"
        ),
        description="Item description shown for the torch.",
    )
    is_equippable: bool = Field(
        default=False,
        description="Portable torches are carried and used, not equipped.",
    )
    is_pickable: bool = Field(
        default=True,
        description="Portable torches can be picked up.",
    )
    map_char: str = Field(
        default="\u2666",
        description="Map glyph for the torch.",
    )

    very_bright_radius_feet: int = Field(
        default=10,
        description="Very-bright light radius emitted while lit.",
    )
    held_height_feet: int = Field(default=4, ge=0, description="Flame height above the floor while carried.")
    lying_height_feet: int = Field(default=1, ge=0, description="Flame height above the floor while lying on it.")
    bright_radius_feet: int = Field(
        default=20,
        description="Bright light radius emitted while lit.",
    )
    dim_radius_feet: int = Field(
        default=20,
        description="Dim light radius emitted while lit.",
    )
    is_lit: bool = Field(
        default=False,
        description="Whether the torch currently has an attached light source.",
    )
    _light_source_uuid: Optional[UUID] = None

    def to_item_presentation_state(
        self,
        *,
        stack_count: Optional[int] = None,
    ) -> ItemPresentationState:
        """Add portable-torch light mechanics to the item fact."""
        return super().to_item_presentation_state(
            stack_count=stack_count,
        ).model_copy(update={
            "is_lit": self.is_lit,
            "very_bright_radius_feet": self.very_bright_radius_feet,
            "bright_radius_feet": self.bright_radius_feet,
            "dim_radius_feet": self.dim_radius_feet,
        })

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        """Return the ignite or extinguish action according to lit state."""
        if not self.is_lit:
            return [
                self.bind_dynamic_use_action(
                    IgniteTorchAction(
                        source_entity_uuid=user_entity_uuid,
                        source_item_uuid=self.uuid,
                        use_register=False,
                    ),
                )
            ]
        return [
            self.bind_dynamic_use_action(
                ExtinguishTorchAction(
                    source_entity_uuid=user_entity_uuid,
                    source_item_uuid=self.uuid,
                    use_register=False,
                ),
            )
        ]

    def ignite(
        self,
        carrier_entity_uuid: UUID,
        parent_event: Optional[UUID] = None,
        *, publish_event: bool = True,
    ) -> None:
        """Light this torch at its accepted carrier or its own floor placement."""
        if self.is_lit:
            return
        grid = get_map()
        placement = grid.get_object_placement(self.uuid)
        entity = Entity.get(carrier_entity_uuid) if placement is None else None
        if placement is None and entity is None:
            return
        position = placement.position if placement is not None else entity.position
        anchor = self.uuid if placement is not None else entity.uuid
        publish_event = publish_event and (placement is not None or entity.creation_committed)
        self.is_lit = True
        self._light_source_uuid = grid.add_light_source(
            position=position,
            very_bright_radius_feet=self.very_bright_radius_feet,
            bright_radius_feet=self.bright_radius_feet,
            dim_radius_feet=self.dim_radius_feet,
            appearance="torch", anchor_uuid=anchor,
            height_feet=self.lying_height_feet if placement is not None else self.held_height_feet,
            parent_event=parent_event, publish_event=publish_event,
        )
        if not publish_event:
            return
        flame_event = ExposedFlameEvent(
            source_entity_uuid=carrier_entity_uuid, target_entity_uuid=self.uuid,
            item_uuid=self.uuid, position=position, parent_event=parent_event,
            phase=EventPhase.DECLARATION,
        )
        effect = flame_event.phase_to(EventPhase.EFFECT)
        self.publish_location_state(
            ItemLocation.FLOOR if placement is not None else ItemLocation.INVENTORY,
            owner_uuid=None if placement is not None else carrier_entity_uuid,
            container_uuid=self.stored_in_uuid, world_placement=placement, parent_event=effect,
        )
        effect.phase_to(EventPhase.COMPLETION)

    def extinguish(self, parent_event: Optional[UUID] = None) -> None:
        """Remove this torch's exact light at its carrier or floor placement."""
        if not self.is_lit:
            return
        self.is_lit = False
        grid = get_map()
        if self._light_source_uuid is not None:
            grid.remove_light_source(self._light_source_uuid, parent_event=parent_event)
            self._light_source_uuid = None
        placement = grid.get_object_placement(self.uuid)
        owner = Entity.get(self.owner_uuid) if self.owner_uuid is not None else None
        if placement is not None or owner is not None and owner.creation_committed:
            self.publish_location_state(
                ItemLocation.FLOOR if placement is not None else ItemLocation.INVENTORY,
                owner_uuid=self.owner_uuid, container_uuid=self.stored_in_uuid,
                world_placement=placement,
                parent_event=EventQueue.get_event_by_uuid(parent_event) if parent_event is not None else None,
            )

    def is_exposed_flame(self) -> bool:
        """Return whether the torch is currently burning."""
        return self.is_lit

    def douse_exposed_flame(
        self,
        parent_event: Optional[UUID] = None,
    ) -> bool:
        """Douse this torch through the shared exposed-flame surface."""
        if not self.is_lit:
            return False
        self.extinguish(parent_event=parent_event)
        return True

    def _on_destroy(self, parent_event: Optional[Event]) -> None:
        """Extinguish before destruction."""
        self.extinguish(
            parent_event=parent_event.uuid if parent_event is not None else None,
        )

    def _on_loot(self, entity_uuid: UUID, inventory_uuid: UUID) -> None:
        """Move a burning torch's exact light contribution to its accepted carrier."""
        if not self.is_lit:
            return
        carrier = Entity.get(entity_uuid)
        if carrier is None:
            self.extinguish()
            return
        if self._light_source_uuid in carrier.get_attached_light_sources():
            return
        grid = get_map()
        if self._light_source_uuid is not None:
            grid.remove_light_source(self._light_source_uuid)
        self._light_source_uuid = grid.add_light_source(
            position=carrier.position,
            very_bright_radius_feet=self.very_bright_radius_feet,
            bright_radius_feet=self.bright_radius_feet,
            dim_radius_feet=self.dim_radius_feet,
            appearance="torch",
            anchor_uuid=entity_uuid,
            height_feet=self.held_height_feet,
            publish_event=carrier.creation_committed,
        )

    def _on_drop(
        self,
        entity_uuid: UUID,
        position: WorldPosition,
    ) -> None:
        """Auto-extinguish when dropped."""
        self.extinguish()
        super()._on_drop(entity_uuid, position)


def build_torch(source_entity_uuid: UUID) -> Torch:
    """Construct one unlit portable torch directly."""
    return Torch(
        source_entity_uuid=source_entity_uuid,
        item_id="equipment.portable_torch",
    )


class IgniteWallTorchAction(BaseAction):
    """Light a fixed wall torch."""

    name: str = Field(
        default="Light Wall Torch",
        description="Action name for lighting a wall torch.",
    )
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Wall torch actions target the user.",
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description="No-cost action-economy payload for lighting a wall torch.",
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the wall torch item being lit.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        if self.source_item_uuid is None:
            return "No wall torch linked"
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, WallTorch) or not torch.is_active or torch.is_lit:
            return "Cannot light"
        return None

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        if self.source_item_uuid is None:
            return execution_event.cancel(
                status_message="No wall torch linked",
            )
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, WallTorch) or not torch.is_active:
            return execution_event.cancel(
                status_message="Wall torch not found",
            )
        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message="Light wall torch admitted",
        )
        if effect.canceled:
            return effect
        torch.light(parent_event=effect.uuid)
        return effect.with_updates(
            status_message="Wall torch lit",
        )


class ExtinguishWallTorchAction(BaseAction):
    """Put out a fixed wall torch."""

    name: str = Field(
        default="Extinguish Wall Torch",
        description="Action name for putting out a wall torch.",
    )
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Wall torch actions target the user.",
    )
    costs: List[Cost] = Field(
        default_factory=empty_list,
        description=(
            "No-cost action-economy payload for extinguishing a wall torch."
        ),
    )
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the wall torch item being extinguished.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        if self.source_item_uuid is None:
            return "No wall torch linked"
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, WallTorch) or not torch.is_active or not torch.is_lit:
            return "Cannot extinguish"
        return None

    def _apply(
        self,
        execution_event: ActionEvent,
    ) -> Optional[ActionEvent]:
        if self.source_item_uuid is None:
            return execution_event.cancel(
                status_message="No wall torch linked",
            )
        torch = BaseBlock.get(self.source_item_uuid)
        if not isinstance(torch, WallTorch) or not torch.is_active:
            return execution_event.cancel(
                status_message="Wall torch not found",
            )
        effect = execution_event.phase_to(
            EventPhase.EFFECT,
            status_message="Extinguish wall torch admitted",
        )
        if effect.canceled:
            return effect
        torch.put_out(parent_event=effect.uuid)
        return effect.with_updates(
            status_message="Wall torch extinguished",
        )


class TakeWallTorchAction(BaseAction):
    """Lift a removable torch out of its holder: it becomes a carried torch, still burning if it was."""
    creates = (Torch,)

    name: str = Field(default="Take Torch", description="Action name for taking a torch from its holder.")
    target_type: TargetType = Field(default=TargetType.SELF, description="Wall torch actions target the user.")
    costs: List[Cost] = Field(default_factory=empty_list, description="Taking a torch costs nothing.")
    source_item_uuid: Optional[UUID] = Field(default=None, description="UUID of the wall torch being taken.")

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        torch = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(torch, WallTorch) or not torch.is_active or not torch.removable:
            return "Cannot take"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        entity = Entity.get(self.source_entity_uuid)
        fixture = BaseBlock.get(self.source_item_uuid) if self.source_item_uuid else None
        if not isinstance(entity, Entity) or not isinstance(fixture, WallTorch) or not fixture.removable:
            return execution_event.cancel(status_message="Wall torch not found")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if effect.canceled:
            return effect
        carried = fixture.release_torch(carrier=entity, parent_event=effect)
        if carried is None:
            return effect.cancel(status_message="Torch transfer was refused")
        return effect.with_updates(status_message=f"{entity.name} takes the torch")


class WallTorch(UsableItem):
    """A fixed wall-mounted torch; an authored removable one can be taken as a carried torch."""
    creates = (IgniteWallTorchAction, ExtinguishWallTorchAction, TakeWallTorchAction, Torch)

    name: str = Field(
        default="Wall Torch",
        description="Display name for the wall torch.",
    )
    is_pickable: bool = Field(
        default=False,
        description="Wall torches are fixed environment objects.",
    )
    is_equippable: bool = Field(
        default=False,
        description="Wall torches cannot be equipped.",
    )
    map_char: str = Field(
        default="\u2666",
        description="Map glyph for the wall torch.",
    )

    very_bright_radius_feet: int = Field(
        default=5,
        description="Very-bright light radius emitted while lit.",
    )
    bright_radius_feet: int = Field(
        default=10,
        description="Bright light radius emitted while lit.",
    )
    dim_radius_feet: int = Field(
        default=10,
        description="Dim light radius emitted while lit.",
    )
    flame_height_feet: int = Field(default=6, ge=0, description="Flame height above the floor: a wall sconce.")
    appearance: LightAppearance = Field(default="torch", description="Typed light preset emitted while lit.")
    color_hex: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$",
        description="Optional #rrggbb presentation tint override emitted while lit.")
    intensity: Optional[float] = Field(default=None, gt=0.0,
        description="Optional presentation intensity multiplier emitted while lit.")
    is_lit: bool = Field(
        default=False,
        description="Whether the wall torch currently has a light source.",
    )
    removable: bool = Field(default=False, description="Whether a creature can lift it out as a carried torch.")
    holder_uuid: UUID | None = Field(default=None,
        description="Exact composed holder to republish after this torch changes.")
    _light_source_uuid: Optional[UUID] = None

    def to_item_presentation_state(
        self,
        *,
        stack_count: Optional[int] = None,
    ) -> ItemPresentationState:
        """Add fixed-torch light mechanics to the item fact."""
        return super().to_item_presentation_state(
            stack_count=stack_count,
        ).model_copy(update={
            "is_lit": self.is_lit,
            "very_bright_radius_feet": self.very_bright_radius_feet,
            "bright_radius_feet": self.bright_radius_feet,
            "dim_radius_feet": self.dim_radius_feet,
        })

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        """Return the light or extinguish action according to lit state."""
        if not self.is_active:
            return []
        light_action = IgniteWallTorchAction if not self.is_lit else ExtinguishWallTorchAction
        actions = [self.bind_dynamic_use_action(light_action(
            source_entity_uuid=user_entity_uuid, source_item_uuid=self.uuid, use_register=False))]
        if self.removable:
            actions.append(self.bind_dynamic_use_action(TakeWallTorchAction(
                source_entity_uuid=user_entity_uuid, source_item_uuid=self.uuid, use_register=False)))
        return actions

    def release_torch(self, *, parent_event: Event, carrier: Entity | None = None,
                      position: WorldPosition | None = None,
                      destroyed_holder: ItemDestructionEvent | None = None) -> Torch | None:
        """Admit the destination and this fixture's retirement, then transfer once."""
        if (carrier is None) == (position is None):
            raise ValueError("A released torch needs exactly one carrier or floor destination")
        grid = get_map()
        if not self.is_active or grid.get_object_placement(self.uuid) is None:
            return None
        portable = build_torch(carrier.uuid if carrier is not None else self.source_entity_uuid)
        drop = None
        retirement = None
        admitted = False
        try:
            if carrier is not None and not carrier.inventory.can_add(portable):
                return None
            if destroyed_holder is not None:
                if carrier is not None or self.holder_uuid != destroyed_holder.item_uuid:
                    raise ValueError("Committed drop requires this torch's destroyed holder")
                drop, removals = grid.prepare_destruction_replacement(self.uuid, portable.uuid, destroyed_holder)
                blocks = self.owned_block_tree()
                conditions = BaseBlock.prepare_owned_condition_removals(blocks, parent_event=parent_event)
                if conditions is None:
                    raise RuntimeError("Cresset torch condition cleanup refused after holder destruction")
                retirement = PreparedItemRetirement(self, parent_event, conditions, blocks, (), removals)
            elif position is not None:
                drop = grid.prepare_object_placement(portable.uuid, position, parent_event.uuid)
                if drop is None:
                    return None
            if retirement is None:
                retirement = self.prepare_retirement(parent_event)
            if retirement is None:
                return None
            if (not self.is_active or grid.get_object_placement(self.uuid) is None
                    or any(grid.get_object_placement(item.uuid) != previous
                        for item, previous, _ in retirement.floor_removals)
                    or not BaseBlock.validate_prepared_condition_removals(retirement.conditions.entries)
                    or carrier is not None and not carrier.inventory.can_add(portable)
                    or drop is not None and not grid.validate_prepared_object_placement(drop)):
                return None
            burning = self.is_lit
            old_light_positions = (grid.get_light_source_affected_positions(self._light_source_uuid)
                if self._light_source_uuid is not None else frozenset())
            destination = carrier.position if carrier is not None else position
            assert destination is not None
            radius = max((portable.bright_radius_feet + portable.dim_radius_feet) // 5, 1)
            affected = old_light_positions | {tile.position
                for x in range(destination[0] - radius, destination[0] + radius + 1)
                for y in range(destination[1] - radius, destination[1] + radius + 1)
                for tile in grid.supports_at(x, y)
                if abs(tile.position[2] - destination[2]) <= radius} if burning else frozenset()
            previous_light = {point: tile.resolved_light_level for point in affected
                if (tile := grid.get_tile(*point)) is not None}
            # An unplaced, unowned portable item has no prior-location admission.
            # Commit its canonical inventory membership before publishing either side.
            addition = carrier.inventory.add_item_with_result(portable, parent_event=parent_event.uuid) if carrier else None
            if addition is not None and not addition.succeeded:
                return None
            admitted = True
            self.commit_retirement(retirement, publish=False)
            self.is_lit = False
            self._light_source_uuid = None
            if drop is not None:
                grid.commit_object_sections((drop,), publish=False)
                portable.synchronize_floor_placement(drop.placement)
            else:
                portable.loot(carrier.uuid, carrier.inventory.uuid)
            if burning:
                portable.ignite(carrier.uuid if carrier is not None else self.source_entity_uuid,
                    parent_event=parent_event.uuid, publish_event=False)
            assert retirement.publication is not None
            retirement.publication.light_changes = ()
            light_change = grid.snapshot_light_change([point for point, before in previous_light.items()
                if (tile := grid.get_tile(*point)) is not None and tile.resolved_light_level != before],
                parent_event=parent_event.uuid,
                source_positions=set(old_light_positions | (grid.get_light_source_affected_positions(
                    portable._light_source_uuid) if portable._light_source_uuid is not None else frozenset())))
            # Both physical owners and the final light field are settled before
            # callbacks. One failed observer cannot suppress the other facts.
            errors = []
            for publish in (
                lambda: self.publish_retirement(retirement),
                lambda: grid.publish_object_sections((drop,)) if drop is not None else None,
                lambda: _publish_torch_light(light_change),
                lambda: self._publish_holder(parent_event),
                lambda: carrier._publish_inventory_add_result(portable, addition, parent_event=parent_event)
                    if carrier is not None else portable.publish_location_state(ItemLocation.FLOOR, parent_event=parent_event),
            ):
                try:
                    publish()
                except BaseException as error:
                    errors.append(error)
            if errors:
                raise BaseExceptionGroup("Torch release publication failed", errors)
            return portable
        finally:
            if not admitted:
                if retirement is not None:
                    self.cancel_retirement(retirement)
                if drop is not None:
                    grid.cancel_object_placement(drop, "Torch release was refused")
                portable.release_runtime_ownership()

    def _publish_holder(self, parent_event: Event | None = None) -> None:
        holder = BaseBlock.get(self.holder_uuid) if self.holder_uuid is not None else None
        if isinstance(holder, BaseItem) and get_map().get_object_placement(holder.uuid) is not None:
            holder.publish_location_state(ItemLocation.FLOOR, parent_event=parent_event)

    def light(
        self,
        parent_event: Optional[UUID] = None,
    ) -> Optional[ExposedFlameEvent]:
        """Create this fixture's fixed light source."""
        if not self.is_active or self.is_lit:
            return None
        placement = get_map().get_object_placement(self.uuid)
        if placement is None:
            return None
        position = placement.position
        current = EventQueue.publish_declaration(ExposedFlameEvent(
            source_entity_uuid=self.source_entity_uuid,
            target_entity_uuid=self.uuid,
            item_uuid=self.uuid,
            position=position,
            parent_event=parent_event,
            phase=EventPhase.DECLARATION,
            use_register=False,
        ))
        if current.canceled:
            return current
        current = current.phase_to(EventPhase.EXECUTION)
        if current.canceled:
            return current
        if not self.is_active:
            return current.cancel(status_message="Torch is destroyed")
        grid = get_map()
        radius = max((self.bright_radius_feet + self.dim_radius_feet) // 5, 1)
        # Light reaches other floors (through holes, past edges): the same 3D box as a portable torch.
        previous_light = {tile.position: tile.resolved_light_level
            for x in range(position[0] - radius, position[0] + radius + 1)
            for y in range(position[1] - radius, position[1] + radius + 1)
            for tile in grid.supports_at(x, y)
            if abs(tile.position[2] - position[2]) <= radius}
        self._light_source_uuid = grid.add_light_source(
            position=position,
            very_bright_radius_feet=self.very_bright_radius_feet,
            bright_radius_feet=self.bright_radius_feet,
            dim_radius_feet=self.dim_radius_feet,
            appearance=self.appearance,
            color_hex=self.color_hex,
            intensity=self.intensity,
            anchor_uuid=self.uuid,
            height_feet=self.flame_height_feet,
            parent_event=current.uuid,
            publish_event=False,
        )
        self.is_lit = True
        change = grid.snapshot_light_change([point for point, before in previous_light.items()
            if (tile := grid.get_tile(*point)) is not None and tile.resolved_light_level != before],
            parent_event=current.uuid, source_positions=set(grid.get_light_source_affected_positions(self._light_source_uuid)))
        errors = []
        try:
            _publish_torch_light(change)
        except BaseException as error:
            errors.append(error)
        try:
            current = current.phase_to(EventPhase.EFFECT)
            if current.canceled:
                self.put_out(parent_event=current.uuid)
                return current
        except BaseException as error:
            errors.append(error)
        for publish in (lambda: self.publish_location_state(ItemLocation.FLOOR,
                            world_placement=placement, parent_event=current),
                        lambda: self._publish_holder(current)):
            try:
                publish()
            except BaseException as error:
                errors.append(error)
        completion = current.phase_to(EventPhase.COMPLETION)
        if errors:
            raise BaseExceptionGroup("Wall torch light publication failed", errors)
        return completion

    def put_out(self, parent_event: Optional[UUID] = None) -> None:
        """Remove this fixture's fixed light source."""
        if not self.is_lit:
            return
        self.is_lit = False
        if self._light_source_uuid is not None:
            get_map().remove_light_source(
                self._light_source_uuid,
                parent_event=parent_event,
            )
            self._light_source_uuid = None
        self.publish_location_state(
            ItemLocation.FLOOR,
            parent_event=(
                EventQueue.get_event_by_uuid(parent_event)
                if parent_event is not None else None
            ),
        )
        self._publish_holder(EventQueue.get_event_by_uuid(parent_event) if parent_event is not None else None)

    def _on_destroy(self, parent_event: Optional[Event]) -> None:
        self.put_out(parent_event=parent_event.uuid if parent_event is not None else None)
        super()._on_destroy(parent_event)

    def is_exposed_flame(self) -> bool:
        """Return whether the wall torch is currently burning."""
        return self.is_lit

    def douse_exposed_flame(
        self,
        parent_event: Optional[UUID] = None,
    ) -> bool:
        """Douse this wall torch through the exposed-flame surface."""
        if not self.is_lit:
            return False
        self.put_out(parent_event=parent_event)
        return True

    def mount(
        self,
        position: WorldPosition,
        *,
        lit: bool = True,
    ) -> None:
        """Place an already identity-bound fixture and apply its light state."""
        self.place_on_grid(position)
        if lit:
            self.light()


class StandingTorch(WallTorch):
    """A fixed freestanding torch using the ordinary fixture lifecycle."""

    name: str = Field(
        default="Standing Torch",
        description="Display name for the freestanding fixed torch.",
    )
    flame_height_feet: int = Field(default=5, ge=0, description="Flame height above the floor: a torch on a pole.")


__all__ = [
    "TakeWallTorchAction",
    "ExtinguishTorchAction",
    "ExtinguishWallTorchAction",
    "IgniteTorchAction",
    "IgniteWallTorchAction",
    "StandingTorch",
    "Torch",
    "build_torch",
    "WallTorch",
]
