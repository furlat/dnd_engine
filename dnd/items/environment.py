"""Tile-owned boundary environment items."""

from typing import Any, List, Optional
from uuid import UUID, uuid4

from pydantic import Field

from dnd.core.concealment_types import SEEN_WHEN_OPEN, with_plain_view
from dnd.blocks.base_item import BaseItem, UsableItem
from dnd.core.action_types import ActionSelection
from dnd.core.base_actions import BaseAction, ActionEvent, Cost, TargetType
from dnd.core.base_block import BaseBlock
from dnd.core.item_types import DoorMechanism, DoorSwing, ItemDestructionProfile, ItemIntegrity, ItemLocation
from dnd.core.events import Event, EventPhase, EventType, SpatialChangeEvent
from dnd.core.gridmap import get_map
from dnd.types.discovery import ActorScan
from dnd.types.materials import Material
from dnd.types.physical_access import ContactPassage
from dnd.types.world import WorldEdgeChannel
from dnd.core.base_object import empty_list
from dnd.types.world_placement import (
    BoundaryStructure,
    BoundaryStructureKind,
    WorldPlacementKind,
    WorldPlacementSpec,
)

DIRECTIONAL_CHANNELS: tuple[WorldEdgeChannel, ...] = (
    WorldEdgeChannel.MOVEMENT,
    WorldEdgeChannel.OPTICAL,
    WorldEdgeChannel.PROPAGATION,
)


def _validate_channels(channels: tuple[WorldEdgeChannel, ...]) -> None:
    """Validate directional blocking channel names.

    Args:
        channels: Directional channel names to validate.

    Raises:
        ValueError: If any channel is outside the supported channel set.
    """
    for channel in channels:
        if channel not in DIRECTIONAL_CHANNELS:
            raise ValueError(f"Unsupported directional blocking channel: {channel}")


WALL_MAP_CHAR = "W"


_WALL_PLACEMENT_SPEC_CACHE: dict[tuple[bool, int], WorldPlacementSpec] = {}
_WALL_BOUNDARY_STRUCTURE_CACHE: dict[tuple[BoundaryStructureKind, Material, tuple[WorldEdgeChannel, ...], ContactPassage], BoundaryStructure] = {}
_WALL_DESTRUCTION_PROFILE_CACHE: dict[tuple[str, Material], ItemDestructionProfile] = {}


def _cached_wall_placement_spec(occupies_bands: bool, vertical_extent_steps: int) -> WorldPlacementSpec:
    key = (occupies_bands, vertical_extent_steps)
    spec = _WALL_PLACEMENT_SPEC_CACHE.get(key)
    if spec is None:
        spec = _WALL_PLACEMENT_SPEC_CACHE[key] = WorldPlacementSpec(
            kind=WorldPlacementKind.BOUNDARY,
            occupies_bands=occupies_bands,
            vertical_extent_steps=vertical_extent_steps,
        )
    return spec


def _cached_wall_boundary_structure(
    structure: BoundaryStructureKind,
    material: Material,
    blocked_channels: tuple[WorldEdgeChannel, ...],
    contact_passage: ContactPassage = ContactPassage.STRUCTURAL,
) -> BoundaryStructure:
    key = (structure, material, blocked_channels, contact_passage)
    bs = _WALL_BOUNDARY_STRUCTURE_CACHE.get(key)
    if bs is None:
        bs = _WALL_BOUNDARY_STRUCTURE_CACHE[key] = BoundaryStructure(
            structure=structure,
            material=material,
            blocked_channels=blocked_channels,
            contact_passage=contact_passage,
        )
    return bs


def _cached_wall_destruction_profile(name: str, material: Material) -> ItemDestructionProfile:
    key = (name, material)
    prof = _WALL_DESTRUCTION_PROFILE_CACHE.get(key)
    if prof is None:
        prof = _WALL_DESTRUCTION_PROFILE_CACHE[key] = ItemDestructionProfile(
            name=f"Broken {name}",
            outcome="clear",
            placement_spec=_cached_wall_placement_spec(False, 1),
            boundary_structure=_cached_wall_boundary_structure(
                BoundaryStructureKind.WALL,
                material,
                (),
                ContactPassage.CLEAR,
            ),
        )
    return prof


def wall_structure(material: Material, blocked_channels: tuple[WorldEdgeChannel, ...]) -> BoundaryStructure:
    """An intact wall's structural contribution: what it blocks, of what it is made."""
    return _cached_wall_boundary_structure(BoundaryStructureKind.WALL, material, blocked_channels)


class DirectionalWall(BaseItem):
    """One boundary-side structural wall.

    Attributes:
        name: Display name for the wall object.
        is_pickable: Whether the wall can be looted into inventory.
        is_usable: Whether the wall exposes use actions.
        is_targetable: Whether the wall can be directly targeted.
        blocks_movement: Global movement blocker flag.
        blocks_optics_field: Global optical blocker flag.
        include_in_senses_objects: Whether senses expose the wall as an object.
        include_in_available_object_actions: Whether object action discovery
            includes the wall.
        blocked_channels: Spatial channels blocked at the wall's placement side.
    """

    name: str = Field(default="Directional Wall", description="Display name for the wall object.")
    armor_class: int = Field(default=17, ge=0)
    is_pickable: bool = Field(default=False, description="Whether the wall can be looted into inventory.")
    is_usable: bool = Field(default=False, description="Whether the wall exposes use actions.")
    is_targetable: bool = Field(default=True, description="Whether the wall can be directly targeted.")
    blocks_movement: bool = Field(default=False, description="Global movement blocker flag for the wall.")
    blocks_optics_field: bool = Field(default=False, description="Global optical blocker flag for the wall.")
    map_char: str = Field(default=WALL_MAP_CHAR, description="Map-editor glyph for the wall.")
    include_in_senses_objects: bool = Field(
        default=True,
        description="Whether senses expose the wall as a visible object.",
    )
    include_in_adjacent_senses_objects: bool = True
    include_in_available_object_actions: bool = Field(
        default=True,
        description="Whether object action discovery includes the wall.",
    )

    blocked_channels: tuple[WorldEdgeChannel, ...] = Field(
        default_factory=lambda: DIRECTIONAL_CHANNELS,
        description="Spatial channels blocked at the placed boundary side.",
    )
    structure_kind: BoundaryStructureKind = BoundaryStructureKind.WALL
    # Every boundary wall is architecture, however it is built (the static map's membership).
    architecture: bool = Field(default=True, frozen=True)
    material: Material = Field(
        default=Material.STONE,
        description="Physical material of this authored wall.",
    )
    vertical_extent_steps: int = Field(default=2, ge=1, frozen=True)

    def model_post_init(self, __context) -> None:
        """Validate the provider's structural channels."""
        super().model_post_init(__context)
        _validate_channels(self.blocked_channels)
        if self.is_targetable:
            if self.health is None:
                self.health = self.create_item_health(self.uuid, 18 if self.material is Material.WOOD else 27)
            if self.destruction_profile is None:
                self.destruction_profile = _cached_wall_destruction_profile(self.name, self.material)

    def get_world_placement_spec(self) -> WorldPlacementSpec:
        """Require one explicit owner-Tile boundary side."""
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            profile = self.destruction_profile.placement_spec
            if profile is not None:
                return profile
        return _cached_wall_placement_spec(True, self.vertical_extent_steps)

    def get_boundary_structure(self) -> BoundaryStructure:
        """Return the wall's current structural contribution."""
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            structure = self.destruction_profile.boundary_structure
            if structure is not None:
                return structure
        return _cached_wall_boundary_structure(self.structure_kind, self.material, self.blocked_channels)

    @classmethod
    def _create_bulk_wall(
        cls,
        *,
        item_id: str = "environment.directional_wall",
        name: str = "Directional Wall",
        structure_kind: BoundaryStructureKind = BoundaryStructureKind.WALL,
        material: Material = Material.STONE,
        armor_class: int | None = None,
        vertical_extent_steps: int = 2,
        blocked_channels: tuple[WorldEdgeChannel, ...] = DIRECTIONAL_CHANNELS,
        is_targetable: bool = True,
        include_in_senses_objects: bool = True,
        include_in_adjacent_senses_objects: bool = True,
        include_in_available_object_actions: bool = True,
        visual_item_name: str | None = None,
        visual_variant_id: str | None = None,
        wall_base: Any = None,
        face_appearances: tuple[Any, ...] = (),
    ) -> "DirectionalWall":
        """Fast validated-template DirectionalWall creation for bulk map loading."""
        global _BULK_WALL_TEMPLATE_DICT
        if _BULK_WALL_TEMPLATE_DICT is None:
            probe_uuid = uuid4()
            sample = cls(source_entity_uuid=probe_uuid, is_targetable=False, item_id="environment.directional_wall")
            BaseBlock._registry.pop(sample.uuid, None)
            _BULK_WALL_TEMPLATE_DICT = dict(sample.__dict__)
        obj_uuid = uuid4()
        src_uuid = uuid4()
        wall = _OBJECT_NEW(cls)
        d = _BULK_WALL_TEMPLATE_DICT.copy()
        blocks: dict[UUID, BaseBlock] = {}
        d["uuid"] = obj_uuid
        d["source_entity_uuid"] = src_uuid
        d["blocks"] = blocks
        d["active_conditions"] = {}
        d["active_conditions_by_uuid"] = {}
        d["condition_immunities"] = []
        d["contextual_condition_immunities"] = {}
        d["active_conditions_by_source"] = {}
        d["event_handlers"] = {}
        d["tags"] = []
        d["item_id"] = item_id
        d["name"] = name
        d["structure_kind"] = structure_kind
        d["material"] = material
        d["armor_class"] = armor_class if armor_class is not None else (15 if material is Material.WOOD else 17)
        d["vertical_extent_steps"] = vertical_extent_steps
        d["blocked_channels"] = blocked_channels
        d["is_targetable"] = is_targetable
        d["include_in_senses_objects"] = include_in_senses_objects
        d["include_in_adjacent_senses_objects"] = include_in_adjacent_senses_objects
        d["include_in_available_object_actions"] = include_in_available_object_actions
        d["visual_item_name"] = visual_item_name
        d["visual_variant_id"] = visual_variant_id
        d["wall_base"] = wall_base
        d["face_appearances"] = face_appearances
        d["architecture"] = True
        if is_targetable:
            health = cls.create_item_health(src_uuid, 18 if material is Material.WOOD else 27)
            blocks[health.uuid] = health
            d["health"] = health
            d["destruction_profile"] = _cached_wall_destruction_profile(name, material)
        else:
            d["health"] = None
            d["destruction_profile"] = None
        _OBJECT_SETATTR(wall, "__dict__", d)
        _OBJECT_SETATTR(wall, "__pydantic_extra__", None)
        _OBJECT_SETATTR(wall, "__pydantic_fields_set__", set(_BULK_WALL_FIELDS_SET))
        _OBJECT_SETATTR(wall, "__pydantic_private__", {
            "_attached_light_sources": set(),
            "_concealment_holders": (),
            "_destruction_in_progress": False,
            "_destruction_lineage_uuid": None,
        })
        BaseBlock._registry[obj_uuid] = wall
        return wall


_OBJECT_NEW = object.__new__
_OBJECT_SETATTR = object.__setattr__
_BULK_WALL_TEMPLATE_DICT: Optional[dict[str, Any]] = None
_BULK_WALL_FIELDS_SET = frozenset({"is_targetable", "item_id", "source_entity_uuid", "name", "material", "vertical_extent_steps", "structure_kind"})


class OpenDirectionalDoorAction(BaseAction):
    """Open a closed directional door."""

    name: str = Field(default="Open Door", description="Action discovery and combat-log label.")
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Door actions target the acting entity and use source item state.",
    )
    costs: List[Cost] = Field(default_factory=empty_list, description="Open Door has no action economy cost.")
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the directional door opened by this action.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        """The linked door exists and is closed."""
        if self.source_item_uuid is None:
            return "No door linked"
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DirectionalDoor) or not door.is_active:
            return "Door not found"
        if door.is_open:
            return "Door already open"
        if any(leaf.is_held_shut() for leaf in door.action_leaves()):
            return "Locked"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        """Open the linked door and complete the action.

        Args:
            execution_event: Validated execution event.

        Returns:
            Completion event after opening the door, otherwise a canceled event.
        """
        if self.source_item_uuid is None:
            return execution_event.cancel(status_message="No door linked")
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DirectionalDoor) or not door.is_active:
            return execution_event.cancel(status_message="Door not found")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if effect.canceled:
            return effect
        if not door._set_open(True, effect.uuid, leaves=door.action_leaves()):
            return effect.cancel(status_message="Door opening rejected")
        return effect.with_updates(status_message="Door opened")


class CloseDirectionalDoorAction(BaseAction):
    """Close an open directional door."""

    name: str = Field(default="Close Door", description="Action discovery and combat-log label.")
    target_type: TargetType = Field(
        default=TargetType.SELF,
        description="Door actions target the acting entity and use source item state.",
    )
    costs: List[Cost] = Field(default_factory=empty_list, description="Close Door has no action economy cost.")
    source_item_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the directional door closed by this action.",
    )

    def rule_error(self, scan: ActorScan, selection: ActionSelection) -> Optional[str]:
        """The linked door exists and is open."""
        if self.source_item_uuid is None:
            return "No door linked"
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DirectionalDoor) or not door.is_active:
            return "Door not found"
        if not door.is_open:
            return "Door already closed"
        return None

    def _apply(self, execution_event: ActionEvent) -> Optional[ActionEvent]:
        """Close the linked door and complete the action.

        Args:
            execution_event: Validated execution event.

        Returns:
            Completion event after closing the door, otherwise a canceled event.
        """
        if self.source_item_uuid is None:
            return execution_event.cancel(status_message="No door linked")
        door = BaseBlock.get(self.source_item_uuid)
        if not isinstance(door, DirectionalDoor) or not door.is_active:
            return execution_event.cancel(status_message="Door not found")
        effect = execution_event.phase_to(EventPhase.EFFECT)
        if effect.canceled:
            return effect
        if not door._set_open(False, effect.uuid, leaves=door.action_leaves()):
            return effect.cancel(status_message="Door closing rejected")
        return effect.with_updates(status_message="Door closed")


class DirectionalDoor(UsableItem):
    """One boundary-side door whose current structure follows its open state.

    Attributes:
        name: Display name for the door object.
        is_pickable: Whether the door can be looted into inventory.
        is_targetable: Whether the door can be directly targeted.
        blocks_movement: Global movement blocker flag.
        blocks_optics_field: Global optical blocker flag.
        include_in_senses_objects: Whether senses expose the door as an object.
        include_in_adjacent_senses_objects: Whether adjacent senses expose the
            door as an object.
        include_in_available_object_actions: Whether object action discovery
            includes the door.
        is_open: Current door state.
        blocked_channels: Spatial channels blocked while closed.
    """
    creates = (OpenDirectionalDoorAction, CloseDirectionalDoorAction)

    name: str = Field(default="Directional Door", description="Display name for the door object.")
    armor_class: int = Field(default=15, ge=0)
    is_pickable: bool = Field(default=False, description="Whether the door can be looted into inventory.")
    is_targetable: bool = Field(default=True, description="Whether the door can be directly targeted.")
    blocks_movement: bool = Field(default=False, description="Global movement blocker flag for the door.")
    blocks_optics_field: bool = Field(default=False, description="Global optical blocker flag for the door.")
    map_char: str = Field(default="D", description="Map-editor glyph for the door.")
    include_in_senses_objects: bool = Field(
        default=True,
        description="Whether senses expose the door as a visible object.",
    )
    include_in_adjacent_senses_objects: bool = Field(
        default=True,
        description="Whether adjacent senses expose the door as a visible object.",
    )
    include_in_available_object_actions: bool = Field(
        default=True,
        description="Whether object action discovery includes the door.",
    )

    is_open: bool = Field(default=False, description="Current open or closed state of the door.")
    material: Material = Material.WOOD
    vertical_extent_steps: int = Field(default=2, ge=1, frozen=True)
    # Every boundary door is architecture, however it is built (the static map's membership).
    architecture: bool = Field(default=True, frozen=True)
    mechanism: DoorMechanism = DoorMechanism.SINGLE_HINGED
    swing: DoorSwing = DoorSwing.OUTWARD
    paired_door_uuid: Optional[UUID] = Field(default=None, exclude=True, repr=False,
        description="Exact other ordinary leaf operated by this door's Open/Close actions.")
    closure_clearance_uuid: Optional[UUID] = Field(default=None, exclude=True, repr=False,
        description="Exact assembly body whose restored volume must be clear before closing.")
    open_blocked_channels: tuple[WorldEdgeChannel, ...] = ()
    closed_contact_passage: ContactPassage = ContactPassage.STRUCTURAL
    blocked_channels: tuple[WorldEdgeChannel, ...] = Field(
        default_factory=lambda: DIRECTIONAL_CHANNELS,
        description="Spatial channels blocked at the placed boundary side while closed.",
    )

    def model_post_init(self, __context) -> None:
        """Validate the provider's structural channels."""
        super().model_post_init(__context)
        _validate_channels(self.blocked_channels)
        _validate_channels(self.open_blocked_channels)
        if self.health is None:
            self.health = self.create_item_health(self.uuid, 18)
        if self.destruction_profile is None:
            self.destruction_profile = ItemDestructionProfile(
                name=f"Broken {self.name}", outcome="clear",
                placement_spec=self.get_world_placement_spec(),
                boundary_structure=BoundaryStructure(
                    structure=BoundaryStructureKind.DOOR, material=self.material, blocked_channels=()),
            )

    def get_spatial_open_state(self) -> Optional[bool]:
        """Return the door state used by spatial serialization.

        Returns:
            True when open, False when closed.
        """
        return self.is_open

    def get_manual_contact_range(self) -> int:
        """Boundary handles belong to the two incident supports."""
        return 0

    def get_door_mechanism(self) -> DoorMechanism:
        return self.mechanism

    def get_door_swing(self) -> DoorSwing:
        return self.swing

    def get_world_placement_spec(self) -> WorldPlacementSpec:
        """Require one explicit owner-Tile boundary side."""
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            profile = self.destruction_profile.placement_spec
            if profile is not None:
                return profile
        if self.world_placement_spec is not None:
            return self.world_placement_spec
        return WorldPlacementSpec(
            kind=WorldPlacementKind.BOUNDARY,
            occupies_bands=True,
            vertical_extent_steps=self.vertical_extent_steps,
        )

    def get_boundary_structure(self) -> BoundaryStructure:
        """Return an empty open-door or blocked closed-door contribution."""
        if self.integrity is ItemIntegrity.DESTROYED and self.destruction_profile is not None:
            structure = self.destruction_profile.boundary_structure
            if structure is not None:
                return structure
        return BoundaryStructure(
            structure=BoundaryStructureKind.DOOR,
            material=self.material,
            blocked_channels=self.open_blocked_channels if self.is_open else self.blocked_channels,
            contact_passage=ContactPassage.CLEAR if self.is_open and self.closed_contact_passage is not ContactPassage.STRUCTURAL else self.closed_contact_passage,
        )

    def action_leaves(self) -> tuple["DirectionalDoor", ...]:
        """Resolve only the authored pair; destroyed or retired leaves stay untouched."""
        if self.paired_door_uuid is not None:
            other = BaseBlock.get(self.paired_door_uuid)
            if isinstance(other, DirectionalDoor) and other.is_active:
                return self, other
        return (self,)

    def get_use_actions(self, user_entity_uuid: UUID) -> List[BaseAction]:
        """Build use-action templates available from the door's current state.

        Args:
            user_entity_uuid: Entity UUID that would execute the action.

        Returns:
            The close action template when it is open, the open one when it is closed.
        """
        if not self.is_active:
            return []
        if self.is_open:
            return [
                self.bind_dynamic_use_action(
                    CloseDirectionalDoorAction(use_register=False,
                        source_entity_uuid=user_entity_uuid,
                        source_item_uuid=self.uuid,
                        template=True,
                    ),
                )
            ]
        return [
            self.bind_dynamic_use_action(
                OpenDirectionalDoorAction(use_register=False,
                    source_entity_uuid=user_entity_uuid,
                    source_item_uuid=self.uuid,
                    template=True,
                ),
            )
        ]

    def request_open(self, value: bool, *, parent_event: Event) -> bool:
        """Open or close it; who stands beside a door on an edge never blocks it. False: a held-shut door
        stays closed."""
        return self._request_open(value, parent_event.uuid)

    def _request_open(self, value: bool, parent_event: UUID | None) -> bool:
        if not self.is_active:
            return False
        if self.is_open == value:
            return True
        if value and self.is_held_shut():
            return False
        return self._set_open(value, parent_event)

    def open(self, parent_event: Optional[UUID] = None) -> None:
        """Explicitly open the door."""
        self._request_open(True, parent_event)

    def close(self, parent_event: Optional[UUID] = None) -> None:
        """Explicitly close the door."""
        self._request_open(False, parent_event)

    def on_world_placement_committed(self, event: Event) -> None:
        super().on_world_placement_committed(event)
        if (event.event_type is not EventType.SPATIAL_OBJECT_REMOVED
                or self.closure_clearance_uuid is None or get_map().get_object_placement(self.uuid) is not None):
            return
        body = BaseBlock.get(self.closure_clearance_uuid)
        if isinstance(body, BaseItem) and body.is_active and get_map().get_object_placement(body.uuid) is not None:
            body.on_world_placement_committed(event)
            body.publish_location_state(ItemLocation.FLOOR, parent_event=event)

    def closure_is_clear(self) -> bool:
        """Check one composed body's real occupants after all admission callbacks."""
        identity = self.closure_clearance_uuid
        if identity is None:
            return True
        grid = get_map()
        placement = grid.get_object_placement(identity)
        if placement is None or any(grid.get_entities_at(cell) for cell in placement.positions):
            return False
        for x, y, height in placement.removed_bands:
            tile = grid.get_tile(x, y, placement.position[2])
            if tile is None:
                return False
            band = dict(tile.get_center_object_bands()).get(height)
            if band is not None and band.occupant_uuid not in (None, identity):
                return False
        return True

    def _set_open(self, value: bool, parent_event: UUID | None, *,
                  leaves: tuple["DirectionalDoor", ...] | None = None) -> bool:
        """Admit the selected native leaves, commit both, then publish their facts."""
        if not self.is_active:
            return False
        selected = leaves or (self,)
        if value and any(leaf.is_held_shut() for leaf in selected if leaf.is_active):
            return False
        grid = get_map()
        changes = tuple((leaf, leaf.is_open, leaf.get_boundary_structure(), grid.get_object_placement(leaf.uuid))
            for leaf in selected if leaf.is_active and leaf.is_open is not value)
        admitted: list[SpatialChangeEvent] = []
        accepted = False
        try:
            for leaf, _, structure, placement in changes:
                if placement is None:
                    continue
                proposed = structure.model_copy(update={
                    "blocked_channels": leaf.open_blocked_channels if value else leaf.blocked_channels,
                    "contact_passage": ContactPassage.CLEAR if value and leaf.closed_contact_passage is not ContactPassage.STRUCTURAL else leaf.closed_contact_passage})
                event = grid.prepare_object_boundary_structure(leaf.uuid, proposed,
                    is_open=value, parent_event=parent_event)
                if event is None:
                    return False
                admitted.append(event)
            # Admission handlers can change another leaf or its receiver.
            if any(not leaf.is_active or leaf.is_open is not previous
                    or leaf.get_boundary_structure() != structure
                    or grid.get_object_placement(leaf.uuid) != placement
                    or (value and leaf.is_held_shut())
                    or (not value and not leaf.closure_is_clear())
                    for leaf, previous, structure, placement in changes):
                return False
            accepted = True
        finally:
            if not accepted:
                for event in admitted:
                    event.cancel(status_message="Door change admission failed")
        for leaf, _, _, _ in changes:
            leaf.is_open = value
            hidden = tuple((holder, holder.concealment) for holder in leaf.concealment_holders()
                if holder.concealment is not None and holder.concealment.aspect in SEEN_WHEN_OPEN)
            if hidden:
                grid.record_concealment(tuple((holder, with_plain_view(record, value)) for holder, record in hidden))
        for event in admitted:
            grid.commit_object_boundary_structure(event)
        # Publication failures retain committed state and do not suppress the
        # other leaf's fact. A callback cannot turn a committed pair into rollback.
        errors: list[BaseException] = []
        for event in admitted:
            leaf = BaseBlock.get(event.object_uuid)
            body = (BaseBlock.get(leaf.closure_clearance_uuid)
                if isinstance(leaf, DirectionalDoor) and leaf.closure_clearance_uuid is not None else None)
            if body is not None:
                try:
                    body.on_world_placement_committed(event)
                except BaseException as error:
                    errors.append(error)
        for event in admitted:
            try:
                grid.publish_object_boundary_structure(event)
            except BaseException as error:
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("Committed door publication failed", errors)
        return True
