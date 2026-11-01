"""Base item classes for the D&D engine items system.

BaseItem extends BaseBlock for floor objects, inventory items, and breakable objects.
EquippableItem adds equip/unequip lifecycle hooks.
UsableItem provides actions via get_use_actions() with charge tracking.
"""

from dnd.types.position import WorldPosition

from typing import Optional, List, Literal, Tuple, cast
from dataclasses import dataclass
from uuid import UUID, uuid4
from pydantic import Field, PrivateAttr, model_validator

from dnd.core.base_block import BaseBlock, MovementMode, PreparedConditionRemovals
from dnd.core.base_object import BaseObject
from dnd.core.effect_types import ObjectSectionVolume
from dnd.core.presentation_geometry import WallAssemblyPresentationGeometry
from dnd.core.wall_geometry import placed_wall_geometry
from dnd.core.life_types import RemainsDisposition
from dnd.core.item_properties import ItemProperty
from dnd.items.property_composition import ItemPropertyContribution, install_item_properties, release_item_properties
from dnd.core.creature_types import DamageType
from dnd.core.dice import DiceRoll
from dnd.core.gridmap import CommittedObjectRemovals, PreparedObjectPlacement, get_map
from dnd.core.concealment_types import ConcealedAspect, knows
from dnd.core.events import (
    Damage,
    Event,
    EventPhase,
    EventQueue,
    EventType,
    ItemDestructionEvent,
    SpatialChangeEvent,
    TakeDamageEvent,
)
from dnd.core.equipment_types import EquipmentSlot
from dnd.types.world import CardinalDirection, SpatialChannel
from dnd.types.physical_access import ContactPassage, PhysicalAccess
from dnd.types.world_placement import BoundaryStructure, WorldObjectPlacement, WorldPlacementSpec
from dnd.types.surface_appearance import FaceAppearances, WallBase
from dnd.core.item_types import (
    EquippedVisualPolicy,
    EquippedSourceRequirement,
    ItemDestructionProfile,
    ItemIntegrity,
    ItemRemnantState,
    camouflaged,
    DoorMechanism,
    DoorSwing,
    ItemLocation,
    ItemPresentationKind,
    ItemPresentationState,
    ContainerState,
    ItemRarity,
    ItemResourceChange,
    ItemReleaseReason,
)
from dnd.types.summoning import TerminalOwnerRelease
from dnd.blocks.health import Health, HealthConfig, HitDiceConfig
from dnd.core.base_actions import BaseAction
from dnd.core.content.identities import validate_namespaced_id
from dnd.core.content.runtime import (
    RuntimeBehaviorKind,
    bind_runtime_behavior_child,
)


@dataclass
class PreparedItemRetirement:
    item: 'BaseItem'
    parent_event: Event | None
    conditions: PreparedConditionRemovals
    blocks: tuple[BaseBlock, ...]
    supported: tuple['PreparedItemRetirement', ...]
    floor_removals: list[tuple[BaseBlock, WorldObjectPlacement, Event | None]]
    committed: bool = False
    publication: 'ItemRetirementPublication | None' = None
    canceled: bool = False


@dataclass
class ItemRetirementPublication:
    floor: CommittedObjectRemovals | None
    location: 'ItemLocationStateEvent | None'
    light_changes: tuple[SpatialChangeEvent, ...] = ()
    published: bool = False


class ItemHoldingsReleasedEvent(Event):
    """Committed removal from the former owner's holdings, without a recipient."""

    name: str = "Item Holdings Released"
    event_type: EventType = EventType.ITEM_HOLDINGS_RELEASED
    item_uuid: UUID
    previous_container_uuid: UUID


class ItemLocationStateEvent(Event):
    """Post-commit, idempotent item placement and presentation fact."""

    name: str = Field(default="Item Location State", description="Item location-state fact label.")
    event_type: EventType = Field(
        default=EventType.ITEM_LOCATION_STATE,
        description="Event category for authoritative item location snapshots.",
    )
    item_state: ItemPresentationState = Field(
        description="Cold item presentation/state required to materialize this item."
    )
    location: ItemLocation = Field(description="Authoritative item placement after the mutation.")
    container_states: tuple[ContainerState, ...] = ()
    owner_uuid: Optional[UUID] = Field(
        default=None,
        description="Owning entity or container item UUID after the mutation.",
    )
    container_uuid: Optional[UUID] = Field(
        default=None,
        description="Inventory or equipment block UUID after the mutation.",
    )
    tile_uuid: Optional[UUID] = Field(default=None, description="Floor tile UUID after the mutation.")
    position: Optional[WorldPosition] = Field(
        default=None,
        description="Floor position after the mutation.",
    )
    world_placement: Optional[WorldObjectPlacement] = Field(
        default=None,
        description="Exact center/boundary floor placement after the mutation.",
    )
    equipment_slot: Optional[EquipmentSlot] = Field(
        default=None,
        description="Occupied equipment slot when location is equipment.",
    )
    merged_into_item_uuid: Optional[UUID] = Field(
        default=None,
        description="Surviving stack UUID when this item was fully merged.",
    )
    replacement_item_uuid: Optional[UUID] = Field(
        default=None,
        description="New floor remnant created by this item's destruction.",
    )
    entity_armor_class_after: Optional[int] = Field(
        default=None,
        ge=0,
        description="Exact aggregate owner AC after an entity-owned mutation.",
    )

    @model_validator(mode="after")
    def validate_floor_placement(self) -> "ItemLocationStateEvent":
        if self.location is ItemLocation.FLOOR:
            if self.world_placement is None:
                raise ValueError("floor item facts require world_placement")
            if self.world_placement.object_uuid != self.item_state.item_uuid:
                raise ValueError("world placement must identify the item")
            if (
                self.tile_uuid != self.world_placement.tile_uuid
                or self.position != self.world_placement.position
            ):
                raise ValueError("floor item coordinates must match world_placement")
        elif self.world_placement is not None:
            raise ValueError("non-floor item facts cannot define world_placement")
        return self


class BaseItem(BaseBlock):
    """Base class for all items in the game.

    Items are BaseBlocks that can exist on the grid (floor items), in inventories,
    or equipped on entities. They support conditions, spatial blocking, and breakability
    via optional Health composition.
    """

    allow_events_conditions: bool = Field(
        default=True,
        description="Whether this item can own event handlers and active conditions.",
    )
    name: str = Field(default="Item", description="Display name for this item.")
    item_id: str = Field(
        frozen=True,
        description="Direct authored item species identity.",
    )
    content_kind: RuntimeBehaviorKind = Field(
        default=RuntimeBehaviorKind.ITEM,
        description="Rules-content family represented by this item.",
    )
    description: Optional[str] = Field(
        default=None,
        description="Optional rules or UI description for this item.",
    )
    weight: float = Field(default=0.0, description="Weight in pounds")
    value: int = Field(default=0, description="Value in gold pieces")
    rarity: ItemRarity = Field(
        default=ItemRarity.COMMON,
        description="Rarity category for this item.",
    )
    intrinsic_owner_uuid: Optional[UUID] = Field(
        default=None, frozen=True, description="Stable owner of attached anatomy; never inventory loot.",
    )
    is_pickable: bool = Field(default=True, description="Can be picked up by entities")
    is_equippable: bool = Field(default=False, description="Can be equipped")






    def on_long_rest(self, actor_uuid: UUID) -> None:
        """Default possessions have no item-owned rest resource."""
        return None

    is_usable: bool = Field(default=False, description="Can be used (activate effect)")
    is_consumable: bool = Field(default=False, description="Destroyed on use")
    is_magical: bool = Field(default=False, description="Rules-facing magic-item protection, independent of artwork.")
    removed_local_bands: tuple[tuple[int, int, int], ...] = ()

    @classmethod
    def get_all_items(cls) -> tuple['BaseItem', ...]:
        """Read existing live block identities, including temporarily absent creations."""
        return tuple(block for block in BaseBlock._registry.values() if isinstance(block, BaseItem))


    def contributions_active(self) -> bool:
        return BaseBlock.get(self.uuid) is self

    def allows_contribution_at(self, position: WorldPosition | None) -> bool:
        return self.contributions_active()

    known_to_creator: bool = Field(default=False, description="Creator retains knowledge of this authored construction.")
    stack_count: int = Field(
        default=1,
        ge=1,
        description="Number of copies represented by this item stack.",
    )
    max_stack: int = Field(
        default=1,
        ge=1,
        description="Maximum copies that can be merged into this stack.",
    )
    stack_id: Optional[str] = Field(
        default=None,
        description="Items with same stack_id merge into one stack. None = never stacks.",
    )
    map_char: str = Field(default="\u03c6", description="Character to display on the map grid")
    visual_item_name: Optional[str] = Field(
        default=None,
        description="Renderer item catalog key. Defaults to name when omitted.",
    )
    visual_variant_id: Optional[str] = Field(
        default=None,
        description="Renderer sub-item variant id under visual_item_name.",
    )
    wall_base: WallBase | None = Field(default=None, exclude_if=lambda value: value is None)
    face_appearances: FaceAppearances = Field(default=(), exclude_if=lambda rows: not rows)
    equipped_visual_policy: EquippedVisualPolicy = Field(
        default=EquippedVisualPolicy.VISIBLE,
        description="Whether this item renders as a separate equipment layer while equipped.",
    )
    tags: List[str] = Field(
        default_factory=list,
        description="Free-form tags used by item queries and filtering.",
    )
    include_in_senses_objects: bool = Field(default=True, description="Whether entity senses should list this floor object")
    include_in_adjacent_senses_objects: bool = Field(default=False, description="Whether adjacent entities can sense this floor object without cell visibility")
    include_in_available_object_actions: bool = Field(default=True, description="Whether object/use action discovery should consider this floor object")
    blocks_movement: bool = Field(default=False, description="Blocks entity movement when on grid")
    blocks_optics_field: bool = Field(default=False, description="Blocks ordinary optics when on grid")
    blocks_propagation_field: bool = Field(default=False, description="Blocks physical propagation when on grid")
    is_targetable: bool = Field(default=False, description="Can be targeted by attacks")
    armor_class: int = Field(default=10, ge=0,
        description="Native structural defense against attacks; authored independently of wearable armor.")
    health: Optional[Health] = Field(default=None, description="Health block for breakable items")
    concentration_capacity: int = Field(default=0, ge=0,
        description="Independent sustained spell slots; zero leaves concentration with the item user.")
    destruction_profile: Optional[ItemDestructionProfile] = Field(
        default=None,
        description="Persistent physical aftermath on this same item; absent for terminal breakage.",
    )
    integrity: ItemIntegrity = ItemIntegrity.INTACT
    contact_passage: ContactPassage = ContactPassage.STRUCTURAL
    supported_by_uuid: Optional[UUID] = Field(default=None, frozen=True,
        description="Physical parent of an attached world item; independent of inventory ownership.")
    _destruction_in_progress: bool = PrivateAttr(default=False)
    _destruction_lineage_uuid: Optional[UUID] = PrivateAttr(default=None)
    perception_condition_uuid: UUID | None = Field(default=None, exclude=True,
        description="Exact existing spatial discovery owner of this physical hardware.")
    remnant_state: ItemRemnantState | None = None
    contact_height_offset_feet: int = Field(default=0, ge=0, frozen=True)
    is_equipped: bool = Field(default=False, description="Whether this item is currently equipped")
    equipped_slot: Optional[str] = Field(default=None, description="Slot this item is equipped in")
    owner_uuid: Optional[UUID] = Field(default=None, description="UUID of the entity or item (e.g. chest) that owns this item")
    stored_in_uuid: Optional[UUID] = Field(default=None, description="UUID of the container block (Inventory, Equipment) holding this item")
    tile_uuid: Optional[UUID] = Field(default=None, description="UUID of tile at this item's grid position (set when on floor)")

    @model_validator(mode="after")
    def validate_item_id(self) -> "BaseItem":
        validate_namespaced_id(self.item_id, "item_id")
        BaseObject.register(self)
        seen = {self.uuid}
        parent_uuid = self.supported_by_uuid
        while parent_uuid is not None:
            if parent_uuid in seen:
                raise ValueError("physical attachments cannot be cyclic or self-supporting")
            seen.add(parent_uuid)
            parent = BaseBlock.get(parent_uuid)
            if not isinstance(parent, BaseItem):
                raise ValueError("physical attachment requires a registered parent item")
            parent_uuid = parent.supported_by_uuid
        return self

    @model_validator(mode="after")
    def initialize_integrity(self) -> "BaseItem":
        """An authored initial wreck starts inert, without a past break event."""
        if self.integrity is ItemIntegrity.DESTROYED:
            if self.destruction_profile is None:
                raise ValueError("Initially destroyed items require persistent aftermath")
            self._set_destroyed_properties()
        return self

    def _set_destroyed_properties(self) -> None:
        """Resolve the same authored after-state at construction and breakage."""
        self.integrity = ItemIntegrity.DESTROYED
        if self.health is not None:
            self.health.add_damage(max(0, self.get_hp()))
        profile = self.destruction_profile
        if profile is None:
            return
        self.name = profile.name
        self.description = profile.description or profile.name
        self.is_usable = False
        self.is_targetable = False
        self.is_equippable = False
        self.is_pickable = profile.is_pickable
        self.include_in_available_object_actions = profile.is_pickable
        self.perception_condition_uuid = None

    def to_item_presentation_state(
        self,
        *,
        stack_count: Optional[int] = None,
    ) -> ItemPresentationState:
        """Return a cold presentation/state payload owned by this item.

        Concrete item families extend this common payload with their own
        weapon, armor, shield, or finite-use facts. No transport/server model
        participates in this engine contract.
        """
        camouflaged = self.concealment_holder(ConcealedAspect.CAMOUFLAGE)
        visual_variant = self.visual_variant_id
        for condition in self.active_conditions.values():
            if (derived := condition.snapshot_item_visual_variant()) is not None:
                visual_variant = derived
        return ItemPresentationState(
            item_uuid=self.uuid,
            item_id=self.item_id,
            name=self.name,
            description=self.description,
            item_kind=ItemPresentationKind.ITEM,
            rarity=self.rarity,
            weight=self.weight,
            value=self.value,
            tags=tuple(self.tags),
            is_pickable=self.is_pickable,
            is_equippable=self.is_equippable,
            is_usable=self.is_usable,
            is_targetable=self.is_targetable,
            stack_id=self.stack_id,
            visual_item_name=self.visual_item_name or self.name,
            visual_variant_id=visual_variant,
            wall_base=self.wall_base, face_appearances=self.face_appearances,
            item_effects=tuple(effect for condition in self.active_conditions_by_uuid.values()
                if (effect := condition.snapshot_item_effect()) is not None),
            equipped_visual_policy=self.equipped_visual_policy,
            stack_count=self.stack_count if stack_count is None else stack_count,
            max_stack=self.max_stack,
            is_consumable=self.is_consumable,
            map_char=self.map_char,
            include_in_senses_objects=self.include_in_senses_objects,
            include_in_adjacent_senses_objects=(
                self.include_in_adjacent_senses_objects
            ),
            include_in_available_object_actions=(
                self.include_in_available_object_actions
            ),
            current_hit_points=(
                max(0, self.get_hp()) if self.health is not None else None
            ),
            maximum_hit_points=(
                self.get_max_hp() if self.health is not None else None
            ),
            concentration_capacity=self.concentration_capacity,
            concentration_slots=tuple(slot for condition in self.active_conditions.values()
                for slot in condition.snapshot_concentration_slots()),
            boundary_structure=self.get_boundary_structure(),
            contact_passage=self.get_contact_passage(),
            supported_by_uuid=self.supported_by_uuid,
            door_mechanism=self.get_door_mechanism(),
            door_swing=self.get_door_swing(),
            remnant_state=self.remnant_state,
            construction_geometry=self.placed_wall_geometry(),
            integrity=self.integrity,
            destruction_outcome=(self.destruction_profile.outcome
                if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None else None),
            surface_residues=tuple(
                residue for condition in self.active_conditions.values()
                if (residue := condition.snapshot_object_residue()) is not None
            ),
            is_open=self.get_spatial_open_state(),
            blocks_movement=self.blocks_walking(),
            blocks_optics=self.blocks_optics_at_center(),
            blocks_propagation=self.blocks_propagation(),
            presence_concealed=self.concealment_holder(ConcealedAspect.PRESENCE) is not None,
            camouflage=camouflaged.concealment.shows if camouflaged is not None and camouflaged.concealment else None,
            camouflage_holder=camouflaged.uuid if camouflaged is not None else None,
        )

    def placed_wall_geometry(self) -> WallAssemblyPresentationGeometry | None:
        geometry = self.get_local_wall_geometry()
        placement = get_map().get_object_placement(self.uuid) if geometry is not None else None
        if placement is None:
            return None
        turns = {CardinalDirection.EAST: 0, CardinalDirection.NORTH: 1,
                 CardinalDirection.WEST: 2, CardinalDirection.SOUTH: 3}.get(placement.orientation, 0)
        return placed_wall_geometry(geometry, (*placement.position[:2], placement.base_height_steps), turns,
                                    removed_cells=placement.removed_bands)

    def snapshot_item_state(self) -> ItemPresentationState:
        """Capture committed item condition membership without inventory contents."""
        return self.to_item_presentation_state()

    def publish_holdings_release(
        self, previous_owner_uuid: UUID, previous_container_uuid: UUID,
        *, parent_event: Optional[UUID] = None,
    ) -> ItemHoldingsReleasedEvent:
        """Record an accepted source removal without disclosing its destination."""
        declaration = ItemHoldingsReleasedEvent(
            source_entity_uuid=previous_owner_uuid,
            item_uuid=self.uuid,
            previous_container_uuid=previous_container_uuid,
            parent_event=parent_event,
            use_register=False,
        )
        completion = declaration.phase_to(EventPhase.EXECUTION).phase_to(
            EventPhase.EFFECT,
        ).phase_to(EventPhase.COMPLETION, use_register=True)
        owner = BaseBlock.get(previous_owner_uuid)
        if owner is not None:
            owner.on_storage_changed(completion)
        return completion

    def publish_location_state(
        self,
        location: ItemLocation,
        *,
        owner_uuid: Optional[UUID] = None,
        container_uuid: Optional[UUID] = None,
        tile_uuid: Optional[UUID] = None,
        position: Optional[WorldPosition] = None,
        world_placement: Optional[WorldObjectPlacement] = None,
        equipment_slot: Optional[EquipmentSlot] = None,
        merged_into_item_uuid: Optional[UUID] = None,
        replacement_item_uuid: Optional[UUID] = None,
        entity_armor_class_after: Optional[int] = None,
        stack_count: Optional[int] = None,
        source_entity_uuid: Optional[UUID] = None,
        parent_event: Optional[Event] = None,
    ) -> ItemLocationStateEvent:
        """Publish one non-vetoable completion fact after location has committed."""
        if BaseBlock.get(self.uuid) is not self and location not in (ItemLocation.MERGED,ItemLocation.DESTROYED):
            location=ItemLocation.DESTROYED
            owner_uuid=container_uuid=tile_uuid=None
            position=world_placement=equipment_slot=None
            stack_count=0
        source_uuid = source_entity_uuid or owner_uuid or self.source_entity_uuid
        if location is ItemLocation.FLOOR and world_placement is None:
            world_placement = get_map().get_object_placement(self.uuid)
        if world_placement is not None:
            tile_uuid = world_placement.tile_uuid
            position = world_placement.position
        declaration = ItemLocationStateEvent(
            source_entity_uuid=source_uuid,
            target_entity_uuid=owner_uuid,
            parent_event=parent_event.uuid if parent_event is not None else None,
            item_state=self.to_item_presentation_state(stack_count=stack_count),
            container_states=self.location_container_states(),
            location=location,
            owner_uuid=owner_uuid,
            container_uuid=container_uuid,
            tile_uuid=tile_uuid,
            position=position,
            world_placement=world_placement,
            equipment_slot=equipment_slot,
            merged_into_item_uuid=merged_into_item_uuid,
            replacement_item_uuid=replacement_item_uuid,
            entity_armor_class_after=entity_armor_class_after,
            use_register=False,
        )
        execution = declaration.phase_to(EventPhase.EXECUTION)
        effect = execution.phase_to(EventPhase.EFFECT)
        self.on_world_placement_committed(effect)
        if BaseBlock.get(self.uuid) is not self and location not in (ItemLocation.MERGED,ItemLocation.DESTROYED):
            effect=effect.with_updates(item_state=self.to_item_presentation_state(stack_count=0),
                location=ItemLocation.DESTROYED,owner_uuid=None,container_uuid=None,tile_uuid=None,
                position=None,world_placement=None,equipment_slot=None)
        completion = effect.phase_to(EventPhase.COMPLETION, use_register=False)
        try:
            return EventQueue.register(completion.model_copy(update={"use_register": True}))
        finally:
            committed = EventQueue.get_event_by_uuid(completion.uuid)
            if committed is not None:
                self.record_container_materialization()
                owner = BaseBlock.get(owner_uuid) if owner_uuid is not None else None
                if owner is not None:
                    owner.on_storage_changed(committed)
                for condition in tuple(self.active_conditions_by_uuid.values()):
                    condition.record_committed_publication(committed)

    def blocks_walking(self, requesting_entity_uuid: Optional[UUID] = None,
                       mode: MovementMode = MovementMode.WALKING) -> bool:
        """Whether this item blocks walking through its grid position."""
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return self.destruction_profile.blocks_movement
        return self.blocks_movement

    def blocks_optics_at_center(self) -> bool:
        """Whether this item blocks ordinary optics through its grid position."""
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return self.destruction_profile.blocks_optics
        return self.blocks_optics_field

    def blocks_propagation(self) -> bool:
        """Whether this item blocks physical propagation through its grid position."""
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return self.destruction_profile.blocks_propagation
        return self.blocks_propagation_field

    def get_contact_height_offset_feet(self) -> int:
        return 0 if self.integrity is ItemIntegrity.DESTROYED else self.contact_height_offset_feet

    def get_world_placement_spec(self) -> WorldPlacementSpec:
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return self.destruction_profile.placement_spec or super().get_world_placement_spec()
        return super().get_world_placement_spec().model_copy(update={"removed_local_bands": self.removed_local_bands})

    def get_contact_passage(self) -> ContactPassage:
        structure = self.get_boundary_structure()
        if structure is not None:
            return structure.contact_passage
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return self.destruction_profile.contact_passage
        return self.contact_passage

    def get_supporting_object_uuid(self) -> Optional[UUID]:
        return self.supported_by_uuid

    def supported_items(self) -> tuple["BaseItem", ...]:
        """Return authored attachments, including ones not placed yet (the registry's attachment index)."""
        return tuple(item for item in BaseBlock.attachments_of(self.uuid) if isinstance(item, BaseItem))

    def get_boundary_structure(self) -> BoundaryStructure | None:
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return self.destruction_profile.boundary_structure
        return super().get_boundary_structure()

    def get_map_char(self) -> Optional[str]:
        """Return the glyph used to render this item on text maps."""
        return self.map_char

    def should_include_in_senses_objects(self) -> bool:
        """Return whether senses should list this floor object."""
        return self.include_in_senses_objects

    def name_seen_by(self, faction: Optional[str], uuid: UUID) -> str:
        """Its name, or its camouflage's to a creature whose party hasn't found it (`camouflaged`)."""
        holder = self.concealment_holder(ConcealedAspect.CAMOUFLAGE)
        if holder is None:
            return self.name
        state = self.to_item_presentation_state()
        shows = state.camouflage
        found = frozenset() if not knows(holder.concealment, faction, uuid) else frozenset({holder.uuid})
        return shows.name if shows is not None and camouflaged(state, found) else self.name

    def is_observable_to(self, observer_uuid: UUID) -> bool:
        """A hidden object (`Concealed` presence) is seen by those who know it, and a trap's hidden hardware by
        those who know its mechanism."""
        observer = BaseBlock.get(observer_uuid)
        hidden = self.concealment_holder(ConcealedAspect.PRESENCE)
        if hidden is not None and (observer is None or not knows(hidden.concealment, observer.faction, observer.uuid)):
            return False
        if self.perception_condition_uuid is None:
            return True
        condition = get_map().get_spatial_condition(self.perception_condition_uuid)
        return (condition is not None and observer is not None
                and knows(condition.concealment, observer.faction, observer.uuid)
                and condition.get_spatial_observation({self.position}, observer_uuid=observer_uuid) is not None)

    def observability_reads_the_world(self) -> bool:
        """Who knows a hidden object, or a perception condition's observation, decides this item's observability."""
        return self.perception_condition_uuid is not None or self.concealment_holder(ConcealedAspect.PRESENCE) is not None

    def get_door_mechanism(self) -> DoorMechanism | None:
        return None

    def get_door_swing(self) -> DoorSwing | None:
        return None

    def should_include_in_adjacent_senses_objects(self) -> bool:
        """Return whether adjacent-object sensing may include this item."""
        return self.include_in_adjacent_senses_objects

    def should_include_in_available_object_actions(self) -> bool:
        """Return whether object/action discovery may expose this item."""
        return self.include_in_available_object_actions

    def get_storage_block(self) -> Optional[BaseBlock]:
        """Return this item's canonical contained-item storage, when present."""
        return None

    def location_container_states(self) -> tuple[ContainerState, ...]:
        return ()

    def record_container_materialization(self) -> None:
        pass

    def is_exposed_flame(self) -> bool:
        """Return whether this item currently presents an exposed flame."""
        return False

    def is_held_shut(self) -> bool:
        """Whether a condition on this item, such as a lock or a bar, keeps it from opening."""
        return any(condition.holds_owner_shut() for condition in self.active_conditions.values())

    def douse_exposed_flame(self, parent_event: Optional[UUID] = None) -> bool:
        """Douse this item's exposed flame, if any.

        Args:
            parent_event: Optional parent event UUID for light-removal lineage.

        Returns:
            True if a flame was doused.
        """
        return False

    def _notify_blocking_changed(
        self,
        old_blocks_movement: bool,
        old_blocks_optics: bool,
        old_blocks_propagation: bool,
        parent_event: Optional[UUID] = None,
    ) -> None:
        """Fire SPATIAL_OBJECT_CHANGED if blocking state changed while on grid.

        Called after modifying center movement, optical, or propagation policy
        that is placed on the grid. Fires an event with hint indicating which
        senses layers are affected, replacing brute-force update_all_entities_senses().

        Light recomputation is handled by GridMap after the committed optical
        change event.
        """
        grid = get_map()
        placement = grid.get_object_placement(self.uuid)
        if placement is None:
            return
        position = placement.position
        optics_changed = self.blocks_optics_field != old_blocks_optics
        propagation_changed = (
            self.blocks_propagation_field != old_blocks_propagation
        )
        walking_changed = self.blocks_movement != old_blocks_movement
        revision_channels: set[SpatialChannel] = set()
        if optics_changed:
            revision_channels.add(SpatialChannel.OPTICAL)
        if propagation_changed:
            revision_channels.add(SpatialChannel.PROPAGATION)
        if walking_changed:
            revision_channels.add(SpatialChannel.MOVEMENT)
        if optics_changed or propagation_changed or walking_changed:
            event = SpatialChangeEvent.object_changed(
                position, self.uuid,
                blocks_optics_changed=optics_changed,
                blocks_propagation_changed=propagation_changed,
                blocks_walking_changed=walking_changed,
                parent_event=parent_event,
                object_name=self.name,
                object_map_char=self.get_map_char(),
                object_blocks_movement=self.blocks_movement,
                object_blocks_optics=self.blocks_optics_field,
                object_blocks_propagation=self.blocks_propagation_field,
                object_is_open=self.get_spatial_open_state(),
            )
            grid.commit_object_blocking(event, frozenset(revision_channels), placement.positions)

    def get_position(self) -> Optional[WorldPosition]:
        """Get effective position of this item.

        Owned items defer to the owner's position. Floor items use their own
        position only while `tile_uuid` is set. Unplaced items return `None`.
        """
        if self.owner_uuid is not None:
            owner = BaseBlock.get(self.owner_uuid)
            return owner.get_position() if owner else None
        if self.tile_uuid is not None:
            return self.position
        return None

    def place_on_grid(
        self,
        position: WorldPosition,
        *,
        boundary_direction: Optional[CardinalDirection] = None,
        base_height_steps: Optional[int] = None,
        orientation: Optional[CardinalDirection] = None,
        parent_event: Optional[UUID] = None,
    ) -> WorldObjectPlacement:
        """Place this item through GridMap's exact placement contract."""
        placement = get_map().place_object(
            self.uuid,
            position,
            parent_event=parent_event,
            boundary_direction=boundary_direction,
            base_height_steps=base_height_steps,
            orientation=orientation,
        )
        self.synchronize_floor_placement(placement)
        return placement

    def synchronize_floor_placement(
        self,
        placement: Optional[WorldObjectPlacement],
    ) -> None:
        """Mirror one already-committed GridMap placement or its absence."""
        if placement is None:
            self.tile_uuid = None
            return
        self.position = placement.position
        self.tile_uuid = placement.tile_uuid
        local = []
        for x, y, height in placement.removed_bands:
            dx, dy = x - placement.position[0], y - placement.position[1]
            if placement.orientation is CardinalDirection.SOUTH:
                dx, dy = -dy, dx
            elif placement.orientation is CardinalDirection.WEST:
                dx, dy = -dx, -dy
            elif placement.orientation is CardinalDirection.NORTH:
                dx, dy = dy, -dx
            local.append((dx, dy, height - placement.base_height_steps))
        self.removed_local_bands = tuple(local)

    def on_grid_object_placed(self, placement: WorldObjectPlacement) -> None:
        """Make location snapshots agree with the committed spatial indexes."""
        self.synchronize_floor_placement(placement)

    def on_grid_object_removed(self, position: WorldPosition, clear_location: bool = True, parent_event: Optional[Event] = None) -> None:
        """Synchronize floor-location fields after GridMap removes this item.

        Args:
            position: Grid position the item occupied before removal.
            clear_location: Whether the grid removal should clear item floor
                authority. Internal object reindexing passes `False`.
        """
        if clear_location and self.tile_uuid is not None:
            self.tile_uuid = None
            for item in self.supported_items():
                item.retire(parent_event=parent_event)

    def loot(self, entity_uuid: UUID, inventory_uuid: UUID) -> None:
        """Called when item is picked up by an entity. Taken from where it was tucked away, a hidden object is
        hidden no more: dropped again, it is seen like any other.

        Args:
            entity_uuid: UUID of the entity picking up the item.
            inventory_uuid: UUID of the inventory receiving the item.
        """
        hidden = self.concealment_holder(ConcealedAspect.PRESENCE)
        if hidden is not None:
            self.remove_condition_by_uuid(hidden.uuid)
        self._on_loot(entity_uuid, inventory_uuid)

    def _on_loot(self, entity_uuid: UUID, inventory_uuid: UUID) -> None:
        """Subclass override hook for pickup behavior."""
        pass

    def drop(self, entity_uuid: UUID, position: WorldPosition) -> None:
        """Called when item is dropped from inventory.

        Args:
            entity_uuid: UUID of the entity dropping the item.
            position: Grid position where the item was dropped.
        """
        self._on_drop(entity_uuid, position)

    def _on_drop(self, entity_uuid: UUID, position: WorldPosition) -> None:
        """Subclass override hook for drop behavior."""
        pass

    def has_mergeable_stack_state(self) -> bool:
        """Live condition or handler ownership prevents consuming this identity."""
        return (not self.active_conditions and not self.event_handlers
                and self.health is None and self.integrity is ItemIntegrity.INTACT
                and self.remnant_state is None and self.supported_by_uuid is None)

    def destroy(self, parent_event: Optional[Event] = None) -> None:
        """Apply physical breakage once; authored scenery keeps its identity."""
        if (self._destruction_in_progress or self.integrity is ItemIntegrity.DESTROYED
                or BaseBlock.get(self.uuid) is None):
            return
        self._destruction_in_progress = True
        try:
            event = EventQueue.publish_preflighted(ItemDestructionEvent(
                source_entity_uuid=parent_event.source_entity_uuid if parent_event is not None else self.source_entity_uuid,
                target_entity_uuid=self.uuid, item_uuid=self.uuid,
                previous_state=self.to_item_presentation_state(),
                previous_placement=get_map().get_object_placement(self.uuid),
                parent_event=parent_event.uuid if parent_event is not None else None,
                damage_types=tuple(damage.damage_type for damage in parent_event.damages)
                    if isinstance(parent_event, TakeDamageEvent) else (),
                use_register=False,
            ))
            self._destruction_lineage_uuid = event.lineage_uuid
            for phase in (EventPhase.EXECUTION, EventPhase.EFFECT):
                event = EventQueue.publish_committed_phase(
                    event.model_copy(update={"use_register": False}).phase_to(phase))
            self._apply_destruction(event)
            event.phase_to(EventPhase.COMPLETION, resulting_state=self.to_item_presentation_state())
        finally:
            self._destruction_in_progress = False

    @property
    def destruction_lineage_uuid(self) -> Optional[UUID]:
        """The lineage of this item's accepted breakage, once it broke."""
        return self._destruction_lineage_uuid

    def _apply_destruction(self, parent_event: ItemDestructionEvent) -> None:
        """Commit the transition and cascade its ordinary native consequences."""
        previous = parent_event.previous_state
        mechanism = (get_map().get_spatial_condition(self.perception_condition_uuid)
                     if self.perception_condition_uuid is not None else None)
        self.remnant_state = ItemRemnantState(
            intact_supported_items=tuple(item.uuid for item in self.supported_items() if item.is_active),
            door_open=self.get_spatial_open_state(), door_swing=self.get_door_swing(),
            mechanism_state=mechanism.snapshot_mechanism_state() if mechanism is not None else None)
        self._set_destroyed_properties()
        get_map().remove_object_connectors(self.uuid, parent_event.uuid)
        for item in self.supported_items():
            item.destroy(parent_event)
        profile = self.destruction_profile
        if profile is None:
            self._on_destroy(parent_event)
            self.retire(parent_event)
            return

        # The inert body has its own ordinary physical visibility. The old
        # mechanism's retired discovery owner must not hide an observed wreck.
        grid = get_map()
        if self.tile_uuid is not None:
            grid.refresh_object_state(previous, self.to_item_presentation_state(),
                parent_event=parent_event.uuid if parent_event is not None else None)
        self._on_destroy(parent_event)
        grid.cleanup_block_light_sources(self.uuid,
            parent_event=parent_event.uuid if parent_event is not None else None)
        for condition in tuple(self.active_conditions.values()):
            if condition.requires_intact_item:
                self.remove_condition_by_uuid(condition.uuid, parent_event=parent_event)
        if self.tile_uuid is not None:
            self.publish_location_state(ItemLocation.FLOOR, parent_event=parent_event)
        elif self.stored_in_uuid is not None:
            self.publish_location_state(ItemLocation.INVENTORY, owner_uuid=self.owner_uuid,
                container_uuid=self.stored_in_uuid, parent_event=parent_event)

    def permits_terminal_retirement(self, release: TerminalOwnerRelease) -> bool:
        return self.intrinsic_owner_uuid == release.entity_uuid

    def prepare_retirement(self, parent_event: Event | None = None, *,
                           terminal_release: TerminalOwnerRelease | None = None,
                           releasing_contents: frozenset[UUID] = frozenset()
                           ) -> PreparedItemRetirement | None:
        """Admit exact owned cleanup before changing item or container membership."""
        if BaseBlock.get(self.uuid) is not self:
            return None
        if terminal_release is not None and not self.permits_terminal_retirement(terminal_release):
            raise ValueError("Terminal item retirement requires its exact native owner")
        storage = self.get_storage_block()
        if storage is not None and any(identity not in releasing_contents for identity in storage.contained_item_uuids()):
            return None
        blocks = self.owned_block_tree()
        conditions = BaseBlock.prepare_owned_condition_removals(blocks,
            parent_event=parent_event, terminal_release=terminal_release)
        if conditions is None:
            return None
        prepared = PreparedItemRetirement(self, parent_event, conditions, blocks, (), [])
        try:
            for item in self.supported_items():
                child = item.prepare_retirement(parent_event)
                if child is None:
                    self.cancel_retirement(prepared)
                    return None
                prepared.supported = (*prepared.supported, child)
            grid = get_map()
            if grid.get_object_position(self.uuid) is not None:
                admitted = grid.prepare_object_removals((self.uuid,),
                    parent_event.uuid if parent_event is not None else None, clear_object_location=False,
                    terminal_release=terminal_release)
                if admitted is None:
                    self.cancel_retirement(prepared)
                    return None
                prepared.floor_removals = admitted
        except BaseException as failure:
            try:
                self.cancel_retirement(prepared)
            except BaseException as cleanup:
                raise BaseExceptionGroup("Item retirement admission and cancellation failed", [failure, cleanup]) from failure
            raise
        return prepared

    def cancel_retirement(self, prepared: PreparedItemRetirement) -> None:
        if prepared.item is not self or prepared.committed:
            raise ValueError("Invalid item retirement cancellation")
        if prepared.canceled:
            return
        prepared.canceled = True
        errors: list[BaseException] = []
        try:
            BaseBlock.cancel_owned_condition_removals(prepared.conditions, "Item retirement canceled")
        except BaseException as error:
            errors.append(error)
        try:
            get_map().cancel_object_removals(prepared.floor_removals, "Item retirement canceled")
        except BaseException as error:
            errors.append(error)
        for child in prepared.supported:
            try:
                child.item.cancel_retirement(child)
            except BaseException as error:
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("Item retirement cancellation failed", errors)

    def commit_retirement(self, prepared: PreparedItemRetirement, *, publish: bool = True) -> None:
        """Consume an admitted item without physical breakage or silently ignoring veto."""
        if prepared.item is not self:
            raise ValueError("Item retirement token belongs to another item")
        if prepared.canceled:
            raise ValueError("Canceled item retirement cannot commit")
        if prepared.committed:
            return
        if BaseBlock.get(self.uuid) is not self:
            raise RuntimeError("Admitted item disappeared before retirement")
        if not publish and (self.owner_uuid is not None or self.stored_in_uuid is not None):
            raise ValueError("Unpublished item retirement supports unowned world objects only")
        storage = self.get_storage_block()
        if storage is not None and storage.contained_item_uuids():
            raise RuntimeError("Container contents must leave before its admitted retirement")
        parent_event = prepared.parent_event
        previous_owner_uuid = self.owner_uuid
        previous_owner = BaseBlock.get(previous_owner_uuid) if previous_owner_uuid is not None else None
        errors: list[BaseException] = []
        publication = ItemRetirementPublication(None, None)
        prepared.publication = publication
        with BaseBlock.condition_removal_scope(terminal_release=prepared.conditions.terminal_release):
            BaseBlock.commit_owned_condition_removals(prepared.conditions)
            prepared.committed = True
            grid = get_map()
            if prepared.floor_removals:
                try:
                    publication.floor = grid.commit_object_removals(prepared.floor_removals,
                        clear_object_location=False, publish=publish,
                        parent_event=parent_event.uuid if parent_event is not None else None)
                except BaseException as error:
                    errors.append(error)
            for child in prepared.supported:
                try:
                    child.item.commit_retirement(child, publish=publish)
                except BaseException as error:
                    errors.append(error)
            if self.stored_in_uuid is not None:
                container = BaseBlock.get(self.stored_in_uuid)
                if container is not None:
                    try:
                        container.remove_contained_item(self.uuid, parent_event=parent_event,
                            reason=ItemReleaseReason.RETIRED)
                    except BaseException as error:
                        errors.append(error)
            self.owner_uuid = None
            self.stored_in_uuid = None
            self.tile_uuid = None
            self.is_equipped = False
            self.equipped_slot = None
            if publish:
                try:
                    owner_published = (previous_owner.on_owned_item_destroyed(self, parent_event=parent_event)
                        if previous_owner is not None else False)
                    if not owner_published:
                        self.publish_location_state(ItemLocation.DESTROYED, owner_uuid=previous_owner_uuid,
                            stack_count=0, parent_event=parent_event)
                except BaseException as error:
                    errors.append(error)
            else:
                publication.location = ItemLocationStateEvent(source_entity_uuid=self.source_entity_uuid,
                    parent_event=parent_event.uuid if parent_event is not None else None,
                    item_state=self.to_item_presentation_state(stack_count=0), location=ItemLocation.DESTROYED,
                    phase=EventPhase.COMPLETION, use_register=False)
            light_changes: list[SpatialChangeEvent] = []
            for block in prepared.blocks:
                previous_light = ({position: tile.resolved_light_level for position, tile in grid.get_all_tiles().items()}
                    if not publish and block.get_attached_light_sources() else {})
                try:
                    grid.cleanup_block_light_sources(block.uuid,
                        publish_event=publish,
                        parent_event=parent_event.uuid if parent_event is not None else None)
                except BaseException as error:
                    errors.append(error)
                if previous_light:
                    changed = [position for position, before in previous_light.items()
                        if (tile := grid.get_tile(*position)) is not None and tile.resolved_light_level != before]
                    light = grid.snapshot_light_change(changed,
                        parent_event=parent_event.uuid if parent_event is not None else None)
                    if light is not None:
                        light_changes.append(light)
                block.release_runtime_ownership()
            publication.light_changes = tuple(light_changes)
            if publish:
                try:
                    self.publish_retirement(prepared)
                except BaseException as error:
                    errors.append(error)
        if errors:
            raise BaseExceptionGroup("Item retirement publication failed after commitment", errors)

    def publish_retirement(self, prepared: PreparedItemRetirement) -> None:
        """Deliver already committed world-item cleanup without re-entering mechanics."""
        publication = prepared.publication
        if prepared.item is not self or not prepared.committed or publication is None:
            raise ValueError("Item retirement must commit before publication")
        if publication.published:
            return
        publication.published = True
        errors: list[BaseException] = []
        try:
            BaseBlock.publish_owned_condition_removals(prepared.conditions)
        except BaseException as error:
            errors.append(error)
        if publication.floor is not None:
            try:
                get_map().publish_object_removals(publication.floor)
            except BaseException as error:
                errors.append(error)
        for child in prepared.supported:
            try:
                child.item.publish_retirement(child)
            except BaseException as error:
                errors.append(error)
        for change in publication.light_changes:
            try:
                get_map().publish_committed_spatial_event(change)
            except BaseException as error:
                errors.append(error)
        if publication.location is not None:
            try:
                EventQueue.register(publication.location)
            except BaseException as error:
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("Committed item retirement publication failed", errors)

    def retire(self, parent_event: Event | None = None) -> bool:
        """Return whether exact consumption/despawn committed; never trigger breakage."""
        if BaseBlock.get(self.uuid) is None:
            return True
        with BaseBlock.condition_removal_scope():
            prepared = self.prepare_retirement(parent_event)
            if prepared is None:
                return False
            self.commit_retirement(prepared)
        return True

    def _on_destroy(self, parent_event: Optional[Event]) -> None:
        """Subclass override hook with the accepted destruction cause."""
        pass

    def is_breakable(self) -> bool:
        """Whether this item can be damaged and destroyed."""
        return self.is_active and self.is_targetable and self.health is not None

    def is_object_known_to(self, observer_uuid: UUID) -> bool:
        return self.known_to_creator and self.source_entity_uuid == observer_uuid

    def commit_disintegration(self, prepared: PreparedItemRetirement, *,
            preserved_contents: tuple[tuple["BaseItem", PreparedObjectPlacement], ...] = ()) -> ItemDestructionEvent:
        """Publish dust from an already admitted ordinary item retirement."""
        parent = prepared.parent_event
        event = EventQueue.publish_preflighted(ItemDestructionEvent(
            source_entity_uuid=parent.source_entity_uuid if parent is not None else self.source_entity_uuid,
            target_entity_uuid=self.uuid, item_uuid=self.uuid,
            previous_state=self.to_item_presentation_state(),
            previous_placement=get_map().get_object_placement(self.uuid),
            parent_event=parent.uuid if parent is not None else None,
            remains_disposition=RemainsDisposition.DISINTEGRATED,
            destroyed_item_uuids=(self.uuid,),
            preserved_item_uuids=tuple(item.uuid for item, _ in preserved_contents),
            use_register=False,
        ))
        for phase in (EventPhase.EXECUTION, EventPhase.EFFECT):
            event = EventQueue.publish_committed_phase(
                event.model_copy(update={"use_register": False}).phase_to(phase))
        for item, drop in preserved_contents:
            container = BaseBlock.get(item.stored_in_uuid) if item.stored_in_uuid is not None else None
            if container is not None:
                container.remove_contained_item(item.uuid, parent_event=event, reason=ItemReleaseReason.OWNER_DEPARTED)
            item.owner_uuid = None
            item.stored_in_uuid = None
            get_map().commit_object_placement(drop)
            item.publish_location_state(ItemLocation.FLOOR, parent_event=event)
        prepared.parent_event = event
        # Dust has no authored broken furniture remnant or repairable body.
        self.integrity = ItemIntegrity.DESTROYED
        self.commit_retirement(prepared)
        return event.phase_to(EventPhase.COMPLETION, resulting_state=None)

    def disintegrate_section(self, volume: ObjectSectionVolume, parent_event: Event) -> bool:
        event = ItemDestructionEvent(source_entity_uuid=parent_event.source_entity_uuid,
            target_entity_uuid=self.uuid, item_uuid=self.uuid,
            previous_state=self.to_item_presentation_state(),
            previous_placement=get_map().get_object_placement(self.uuid), affected_volume=volume,
            remains_disposition=RemainsDisposition.DISINTEGRATED, parent_event=parent_event.uuid)
        event = event.phase_to(EventPhase.EXECUTION)
        if not event.canceled:
            event = event.phase_to(EventPhase.EFFECT)
        if event.canceled:
            return False
        if not get_map().remove_object_section(self.uuid, volume, event):
            event.cancel(status_message="Object section removal was refused")
            return False
        event.phase_to(EventPhase.COMPLETION, resulting_state=self.to_item_presentation_state(),
            resulting_placement=get_map().get_object_placement(self.uuid))
        return True

    def disintegration_error(self) -> str | None:
        if self.is_magical:
            return "Magic items are unaffected by Disintegrate"
        if get_map().get_object_placement(self.uuid) is None:
            return "Disintegrate requires a placed object"
        return None

    def disintegration_volume(self, parent_event: Event) -> ObjectSectionVolume | None:
        placement = get_map().get_object_placement(self.uuid)
        if placement is None:
            return None
        xs, ys, _ = zip(*placement.positions)
        heights = tuple(height for position in placement.positions for height in placement.band_heights(position))
        if (max(xs) - min(xs) <= 1 and max(ys) - min(ys) <= 1
                and max(heights) - min(heights) <= 1):
            return None
        contact = get_map().attack_object_contact(parent_event.source_entity_uuid, self.uuid,
            range_feet=60, access=PhysicalAccess.PROJECTILE)
        if contact is None:
            return None
        minimum = (max(min(xs), min(contact[0], max(xs) - 1)),
                   max(min(ys), min(contact[1], max(ys) - 1)))
        owner = min(placement.positions, key=lambda p: (p[0]-contact[0])**2 + (p[1]-contact[1])**2)
        height = min(placement.band_heights(owner), key=lambda z: abs(z-contact[2]),
                     default=placement.base_height_steps)
        return ObjectSectionVolume(minimum_position=(*minimum, height), base_height_steps=height)

    def disintegrate(self, parent_event: Event) -> bool:
        if self.disintegration_error() is not None:
            return False
        if get_map().attack_object_contact(parent_event.source_entity_uuid, self.uuid,
                range_feet=60, access=PhysicalAccess.PROJECTILE) is None:
            return False
        volume = self.disintegration_volume(parent_event)
        if volume is not None:
            return self.disintegrate_section(volume, parent_event)
        # A targeted container is the object hit, not every object stored inside it.
        # Admit its ordinary contents spill before retiring its storage block.
        contents: list[tuple[BaseItem, PreparedObjectPlacement]] = []
        storage = self.get_storage_block()
        prepared = None
        accepted = False
        try:
            for identity in storage.contained_item_uuids() if storage is not None else ():
                item = BaseBlock.get(identity)
                if not isinstance(item, BaseItem):
                    raise ValueError("Container stock must identify a live item")
                drop = get_map().prepare_object_placement(item.uuid, self.get_position(), parent_event.uuid)
                if drop is None:
                    return False
                contents.append((item, drop))
            prepared = self.prepare_retirement(parent_event,
                releasing_contents=frozenset(item.uuid for item, _ in contents))
            if prepared is None or not all(get_map().validate_prepared_object_placement(drop) for _, drop in contents):
                return False
            accepted = True
            self.commit_disintegration(prepared, preserved_contents=tuple(contents))
        finally:
            if not accepted:
                if prepared is not None:
                    self.cancel_retirement(prepared)
                for _, drop in contents:
                    get_map().cancel_object_placement(drop, "Disintegration container removal was refused")
        return BaseBlock.get(self.uuid) is None

    @property
    def has_hp(self) -> bool:
        """Whether this item is intact. Non-breakable items always have HP."""
        if self.health is None:
            return True
        return self.get_hp() > 0

    @property
    def is_active(self) -> bool:
        """Item is active if intact (non-breakable = always active)."""
        return self.integrity is ItemIntegrity.INTACT and self.has_hp

    def get_hp(self) -> int:
        """Get current hit points (0 constitution modifier for items)."""
        if self.health is None:
            return 0
        return self.health.get_total_hit_points(0)

    def get_max_hp(self) -> int:
        """Get maximum hit points (0 constitution modifier for items)."""
        if self.health is None:
            return 0
        return self.health.get_max_hit_dices_points(0) + self.health.max_hit_points_bonus.score

    def receive_damage(
        self,
        amount: int,
        damage_type: DamageType,
        source_uuid: UUID,
        parent_event: Optional[Event] = None,
        *,
        damage_rolls: Optional[List[DiceRoll]] = None,
        damages: Optional[List[Damage]] = None,
        effect_id: Optional[str] = None,
    ) -> int:
        """Apply item damage through the existing damage-event lifecycle."""
        if self.health is None or not self.is_active:
            return 0

        source = BaseBlock.get(source_uuid)
        damage_event = TakeDamageEvent(
            source_entity_uuid=source_uuid,
            source_entity_name=source.name if source is not None else None,
            target_entity_uuid=self.uuid,
            target_entity_name=self.name,
            total_damage=amount,
            damage_rolls=damage_rolls or [],
            effect_id=effect_id,
            damages=damages if damages else [
                Damage(
                    damage_type=damage_type,
                    dice_numbers=0,
                    damage_dice=4,
                    source_entity_uuid=source_uuid,
                    target_entity_uuid=self.uuid,
                ),
            ],
            parent_event=parent_event.uuid if parent_event is not None else None,
            phase=EventPhase.DECLARATION,
        )
        damage_event = damage_event.phase_to(EventPhase.EXECUTION)
        if damage_event.canceled:
            return 0
        damage_event = damage_event.phase_to(EventPhase.EFFECT)
        if damage_event.canceled:
            return 0

        preview = self.health.preview_damage_event(
            damage_event,
            normal_hit_points_available=max(0, self.get_hp()),
        )
        actual = self.health.apply_damage_preview(preview, source_uuid)
        camouflage = self.concealment_holder(ConcealedAspect.CAMOUFLAGE) if actual > 0 else None
        if camouflage is not None:  # hit, a camouflaged object is what it is from then on, for everyone
            self.remove_condition_by_uuid(camouflage.uuid, parent_event=damage_event)
        if not self.has_hp:
            self.destroy(parent_event=damage_event)
        elif self.tile_uuid is not None:
            self.publish_location_state(ItemLocation.FLOOR, parent_event=damage_event)
        damage_event.phase_to(
            EventPhase.COMPLETION,
            final_damage=actual,
            resulting_hp=max(0, self.get_hp()),
            resolution=preview,
        )
        return actual

    @staticmethod
    def create_item_health(
        source_uuid: UUID,
        hp: int,
        hit_dice_value: int = 8,
        immunities: Optional[List[DamageType]] = None,
        resistances: Optional[List[DamageType]] = None,
        vulnerabilities: Optional[List[DamageType]] = None
    ) -> Health:
        """Create a Health block for a breakable item.

        Args:
            source_uuid: UUID to assign as the health block source.
            hp: Desired item hit point total.
            hit_dice_value: Die size used for maximum-mode hit dice.
            immunities: Optional damage immunities. Defaults to poison and psychic.
            resistances: Optional damage resistances.
            vulnerabilities: Optional damage vulnerabilities.

        Returns:
            Health block configured with maximum-mode hit dice.
        """
        if immunities is None:
            immunities = [DamageType.POISON, DamageType.PSYCHIC]
        hit_dice_count = max(1, hp // hit_dice_value)
        dice_val = cast(Literal[4, 6, 8, 10, 12], hit_dice_value)
        config = HealthConfig(
            hit_dices=[HitDiceConfig(
                hit_dice_value=dice_val,
                hit_dice_count=hit_dice_count,
                mode="maximums"
            )],
            max_hit_points_bonus=hp - hit_dice_count * hit_dice_value,
            immunities=immunities,
            resistances=resistances or [],
            vulnerabilities=vulnerabilities or [],
        )
        return Health.create(source_entity_uuid=source_uuid, config=config)


class WorldItem(BaseItem):
    """Item with an explicitly authored world-placement capability."""

    world_placement_spec: WorldPlacementSpec = Field(frozen=True)
    local_wall_geometry: WallAssemblyPresentationGeometry | None = Field(default=None, frozen=True)

    def get_local_wall_geometry(self) -> WallAssemblyPresentationGeometry | None:
        return (self.local_wall_geometry.model_copy(update={"removed_cells": self.removed_local_bands})
                if self.local_wall_geometry is not None and self.integrity is not ItemIntegrity.DESTROYED else None)

    boundary_structure: BoundaryStructure | None = Field(default=None, frozen=True)

    def get_world_placement_spec(self) -> WorldPlacementSpec:
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return super().get_world_placement_spec()
        return self.world_placement_spec.model_copy(update={"removed_local_bands": tuple(
            row for row in self.removed_local_bands if row[:2] in self.world_placement_spec.footprint_offsets)})

    def get_boundary_structure(self) -> BoundaryStructure | None:
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            return super().get_boundary_structure()
        return self.boundary_structure


class EquippableItem(BaseItem):
    """Base class for equippable items.

    Concrete gear declares its compatible and default slots here.  The
    :class:`Equipment` aggregate consumes that policy to validate and execute
    slot transactions; callers never need to identify concrete item classes.
    """

    is_equippable: bool = Field(default=True, description="Whether this item can be equipped.")
    is_pickable: bool = Field(default=True, description="Whether this item can be picked up.")

    item_properties: Tuple[ItemProperty, ...] = Field(default=(), frozen=True)
    _property_contributions: List[ItemPropertyContribution] = PrivateAttr(default=[])

    def compatible_equipment_slots(self) -> Tuple[EquipmentSlot, ...]:
        """Return every slot this concrete item may occupy.

        Equippable subclasses must make the policy explicit.  An empty default
        is deliberately invalid for equipment assignment rather than silently
        accepting an arbitrary slot.
        """
        return ()

    def default_equipment_slot(self) -> Optional[EquipmentSlot]:
        """Return the unambiguous slot selected when a caller omits one."""
        return None

    def occupied_equipment_slots(
        self,
        selected_slot: EquipmentSlot,
    ) -> frozenset[EquipmentSlot]:
        """Declare the physical slot footprint for conflict resolution.

        Most gear occupies only its selected storage slot.  Concrete gear may
        widen the footprint (for example a two-handed melee weapon) while the
        Equipment aggregate remains responsible for resolving conflicts.
        """
        return frozenset((selected_slot,))

    def equipment_event_type(self, *, equipping: bool) -> EventType:
        """Return the public event category for this concrete gear family.

        Concrete equippable families own this classification alongside their
        slot policy, keeping the Equipment aggregate free of type switching.
        """
        raise NotImplementedError(
            f"{type(self).__name__} must declare its equipment event type"
        )

    def incompatible_equipment_slot_message(self, slot: EquipmentSlot) -> str:
        """Describe why ``slot`` is outside this item's declared policy."""
        compatible = ", ".join(candidate.value for candidate in self.compatible_equipment_slots())
        return (
            f"{self.name} cannot be equipped in {slot.value}; "
            f"compatible slots: {compatible or 'none'}"
        )

    def equip(self, slot: EquipmentSlot, entity_uuid: UUID) -> None:
        """Called by Equipment.equip() after slot assignment.

        Equipment admits and removes any floor placement before this commit hook.
        """
        if get_map().get_object_position(self.uuid) is not None:
            raise RuntimeError("equipment commit requires an admitted floor removal")
        self.is_equipped = True
        self.equipped_slot = slot.value
        release_item_properties(self._property_contributions)
        self._property_contributions = install_item_properties(
            self.uuid, self.item_id, self.name, entity_uuid, self.item_properties)
        self._on_equip(slot, entity_uuid)

    def _on_equip(self, slot: EquipmentSlot, entity_uuid: UUID) -> None:
        """Override in subclasses for equip behavior.

        Subclasses commonly install direct modifiers, register actions, or add
        a condition with its own cleanup tree.
        """
        pass

    def unequip(self, slot: EquipmentSlot, entity_uuid: UUID) -> None:
        """Called by Equipment.unequip() before slot is cleared.

        Calls the subclass hook then clears equipped tracking fields.
        stored_in_uuid is NOT cleared — the caller decides where the item goes next.
        """
        self._on_unequip(slot, entity_uuid)
        release_item_properties(self._property_contributions)
        self.is_equipped = False
        self.equipped_slot = None

    def _on_unequip(self, slot: EquipmentSlot, entity_uuid: UUID) -> None:
        """Override in subclasses. Clean up everything _on_equip set up."""
        pass


class UsableItem(BaseItem):
    """Items that provide actions via get_use_actions().

    The default pattern stores action templates on `use_action_templates`.
    Subclasses can override `get_use_actions()` for state-dependent behavior.
    Charges use `-1` for unlimited and `0` for depleted.
    """

    world_placement_spec: WorldPlacementSpec | None = Field(default=None, frozen=True)

    def get_world_placement_spec(self) -> WorldPlacementSpec:
        if self.world_placement_spec is None or (self.integrity is ItemIntegrity.DESTROYED
                and self.destruction_profile is not None):
            return super().get_world_placement_spec()
        return self.world_placement_spec.model_copy(update={"removed_local_bands": self.removed_local_bands})

    is_usable: bool = Field(default=True, description="Whether this item exposes use actions.")
    charges: int = Field(default=-1, description="Number of uses remaining (-1 = unlimited, 0 = depleted)")
    max_charges: int = Field(default=-1, description="Maximum charges (-1 = unlimited)")
    use_action_templates: List[BaseAction] = Field(
        default_factory=list,
        description="Action templates cloned and rebound when this item is used.",
    )

    recharge_on_long_rest: bool = False
    use_requirement: EquippedSourceRequirement | None = None
    _resource_revision: int = PrivateAttr(default=0)

    def release_runtime_ownership(self) -> None:
        super().release_runtime_ownership()
        for action in self.use_action_templates:
            action.remove_from_register()

    def use_admission_error(self, actor_uuid: UUID) -> Optional[str]:
        actor = BaseBlock.get(actor_uuid)
        if self.is_magical and actor is not None and any(condition.blocks_magic_item_activation
                and condition.contributions_active() for condition in actor.active_conditions_by_uuid.values()):
            return "Magic item activation is prevented by an active condition"
        requirement = self.use_requirement
        if requirement is not None and (not self.is_equipped or self.owner_uuid != actor_uuid
                or self.equipped_slot != requirement.slot.value):
            return f"Source item must be equipped in {requirement.slot.value} by its user"
        return None




    def on_long_rest(self, actor_uuid: UUID) -> None:
        if not self.is_active or not self.recharge_on_long_rest or self.charges >= self.max_charges:
            return
        before = self.charges
        event = ItemResourceChangeEvent(source_entity_uuid=actor_uuid,target_entity_uuid=self.uuid,
            item_uuid=self.uuid,item_id=self.item_id,item_name=self.name,amount=self.max_charges-before,
            resource_change=ItemResourceChange.RECHARGE,name="Item Charge Recharge",
            charges_before=before,charges_after=before,stack_count_before=self.stack_count,
            stack_count_after=self.stack_count, use_register=False)
        event = EventQueue.publish_declaration(event)
        if event.canceled:
            return
        event = event.phase_to(EventPhase.EXECUTION)
        if event.canceled:
            return
        event = event.phase_to(EventPhase.EFFECT)
        if event.canceled:
            return
        self.charges = self.max_charges
        self._resource_revision += 1
        event.phase_to(EventPhase.COMPLETION,charges_after=self.charges,status_message="Item recharged on long rest")

    def bind_dynamic_use_action(self, action: BaseAction) -> BaseAction:
        """Bind one state-dependent action through this exact item provider.

        Static ``use_action_templates`` bind during canonical item
        materialization. Overrides of ``get_use_actions`` use this narrow
        admission method before returning actions constructed on demand.
        """
        bind_runtime_behavior_child(
            action,
            provided_by_id=self.item_id,
            origin_root_id=self.item_id,
            runtime_owner_uuid=self.uuid,
        )
        return action

    def to_item_presentation_state(
        self,
        *,
        stack_count: Optional[int] = None,
    ) -> ItemPresentationState:
        """Add finite-use state to the common cold item presentation."""
        state = super().to_item_presentation_state(stack_count=stack_count)
        return state.model_copy(update={
            "item_kind": ItemPresentationKind.USABLE,
            "charges": self.charges,
            "max_charges": self.max_charges,
        })

    def has_mergeable_stack_state(self) -> bool:
        return (super().has_mergeable_stack_state()
                and (self.charges == -1 or self.charges == self.max_charges))

    def remaining_finite_uses(self) -> Optional[int]:
        """Return total currently available uses represented by this stack.

        Returns:
            Remaining uses across the active item and stacked copies, or
            ``None`` when the item has unlimited charges.
        """
        if self.charges == -1:
            return None
        reserve_uses = (
            max(0, self.stack_count - 1) * max(0, self.max_charges)
            if self.stack_id is not None
            else 0
        )
        return self.charges + reserve_uses

    def maximum_finite_uses(self) -> Optional[int]:
        """Return the configured finite capacity represented by a full stack.

        Returns:
            Maximum uses for ``max_stack`` copies, or ``None`` for an
            unlimited-charge item.
        """
        if self.max_charges == -1:
            return None
        stack_capacity = self.max_stack if self.stack_id is not None else 1
        return stack_capacity * max(0, self.max_charges)

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        """Return action templates this item provides.

        Default: returns stored templates with source_entity_uuid and
        source_item_uuid injected. Returns [] if charges == 0.
        Override in subclasses for adaptive behavior.
        """
        if not self.is_active or self.charges == 0 or self.use_admission_error(user_entity_uuid) is not None:
            return []
        result = []
        source_item_presentation = self.to_item_presentation_state()
        for template in self.use_action_templates:
            if self.charges != -1 and self.charges < template.charge_cost:
                continue
            action = template.model_copy(deep=True, update={
                'uuid': uuid4(),
                'source_entity_uuid': user_entity_uuid,
                'source_item_uuid': self.uuid,
                'source_item_presentation': source_item_presentation,
            })
            if action.behavior_binding is None:
                self.bind_dynamic_use_action(action)
            result.append(action)
        return result

    def consume_charge(
        self,
        amount: int = 1,
        parent_event: Optional[Event] = None,
    ) -> bool:
        """Consume charges. Returns False if not enough charges remain.

        Stack-aware: when stack_count > 1 and charges deplete, pops one from
        the stack (decrement count, reset charges) instead of destroying.
        Override for custom charge logic (e.g., recharge on rest).
        """
        if not self.is_active:
            return False
        if self.charges == -1:
            return True
        if self.charges < amount:
            return False
        self.charges -= amount
        self._resource_revision += 1
        if self.charges == 0 and self.is_consumable:
            if self.stack_count > 1:
                self.stack_count -= 1
                self.charges = self.max_charges
            else:
                self.retire(parent_event=parent_event)
        return True

    def consume_charge_with_event(
        self,
        amount: int,
        source_entity_uuid: UUID,
        parent_event: Event,
    ) -> "ItemResourceChangeEvent":
        """Consume a finite charge through a child event lifecycle.

        Args:
            amount: Number of charges to consume.
            source_entity_uuid: Entity whose action spends the item resource.
            parent_event: Stored action declaration that owns the pre-execution
                charge commitment.

        Returns:
            Completed or canceled item-charge event.

        Raises:
            RuntimeError: If the item cannot pay a charge already validated by
                action discovery and execution.
        """
        prepared = self.prepare_charge_consumption(amount, source_entity_uuid, parent_event)
        return self.commit_prepared_charge(prepared)

    def prepare_charge_consumption(self, amount: int, source_entity_uuid: UUID, parent_event: Event) -> Event:
        """Dispatch vetoable resource admission without changing charges."""
        declaration = ItemResourceChangeEvent(
            source_entity_uuid=source_entity_uuid,
            target_entity_uuid=self.uuid,
            parent_event=parent_event.uuid,
            item_uuid=self.uuid,
            item_id=self.item_id,
            item_name=self.name,
            amount=amount,
            charges_before=self.charges,
            charges_after=self.charges,
            stack_count_before=self.stack_count,
            stack_count_after=self.stack_count,
            use_register=False,
        )
        declaration._resource_revision = self._resource_revision
        declaration = EventQueue.publish_declaration(declaration)
        if declaration.canceled:
            return declaration
        execution = declaration.phase_to(
            EventPhase.EXECUTION,
            status_message="Finite item resource validated",
        )
        if execution.canceled:
            return execution
        effect = execution.phase_to(
            EventPhase.EFFECT,
            status_message="Finite item resource ready for consumption",
        )
        return effect

    def commit_prepared_charge(self, prepared: Event) -> "ItemResourceChangeEvent":
        """Commit once per admitted lineage; recharge cannot revive stale preparation."""
        if not isinstance(prepared, ItemResourceChangeEvent):
            raise TypeError("Expected a prepared finite-item resource operation")
        history = EventQueue.get_event_history(prepared.uuid)
        if not history:
            raise ValueError("Resource preparation is not in the current event history")
        terminal = next((event for event in history
            if event.phase in (EventPhase.COMPLETION, EventPhase.CANCEL)), None)
        if terminal is not None:
            return cast(ItemResourceChangeEvent, terminal)
        effect = cast(ItemResourceChangeEvent, history[-1])
        changed_since_admission = self._resource_revision != effect._resource_revision
        if (effect.phase is not EventPhase.EFFECT
                or effect.resource_change is not ItemResourceChange.CONSUME
                or effect.item_uuid != self.uuid or not self.is_active
                or changed_since_admission or self.charges != effect.charges_before
                or self.stack_count != effect.stack_count_before):
            return cast(ItemResourceChangeEvent, effect.cancel(
                status_message="Finite item resource changed after admission"))
        amount = effect.amount
        if not self.consume_charge(amount, parent_event=effect):
            effect.cancel(status_message="Finite item resource changed after validation")
            raise RuntimeError(
                f"Item {self.uuid} could not consume {amount} charge after successful action"
            )
        return effect.phase_to(
            EventPhase.COMPLETION,
            status_message="Finite item resource consumption completed",
            charges_after=max(0, self.charges),
            stack_count_after=self.stack_count,
            item_destroyed=BaseBlock.get(self.uuid) is None,
        )


class ItemResourceChangeEvent(Event):
    """One committed consumption or recharge; historical event identity is unchanged."""

    _resource_revision: int | None = PrivateAttr(default=None)

    name: str = Field(
        default="Item Charge Consumption",
        description="Human-readable item-resource event label.",
    )
    event_type: EventType = Field(
        default=EventType.ITEM_CHARGE_CONSUMPTION,
        description="Event category for finite item-resource consumption.",
    )
    item_uuid: UUID = Field(description="Usable item whose finite resource changes.")
    item_id: str = Field(
        description="Direct authored identity of the consumed item.",
    )
    item_name: str = Field(default="Item", description="Human-readable consumed item name.")
    resource_change: ItemResourceChange = ItemResourceChange.CONSUME
    amount: int = Field(default=1, ge=1, description="Number of charges changed.")
    charges_before: int = Field(ge=0, description="Active-item charges before consumption.")
    charges_after: int = Field(ge=0, description="Active-item charges after consumption.")
    stack_count_before: int = Field(ge=1, description="Represented item copies before consumption.")
    stack_count_after: int = Field(ge=1, description="Represented item copies after consumption.")
    item_destroyed: bool = Field(
        default=False,
        description="Whether consumption removed the final item from engine registries.",
    )
