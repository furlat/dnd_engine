"""Dependency-neutral item presentation and location contracts."""

from dnd.core.condition_types import ConditionDurationSummary

from enum import Enum
from typing import Collection, Optional, Protocol, Tuple, runtime_checkable
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from dnd.core.concealment_types import Camouflage
from dnd.core.presentation_geometry import AoEPresentationGeometry
from dnd.core.creature_types import DamageType
from dnd.core.equipment_types import EquipmentSlot
from dnd.types.world_placement import BoundaryStructure, WorldPlacementSpec
from dnd.types.residues import ObjectResidueState
from dnd.types.surface_appearance import FaceAppearances, WallBase
from dnd.types.traps import TrapState
from dnd.types.physical_access import ContactPassage
from dnd.types.spell_suppression import SpellSuppression

class EquippedSourceRequirement(BaseModel):
    """A usable possession must occupy this slot on the actor using it."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    slot: EquipmentSlot


class ItemResourceChange(str, Enum):
    """Operation in the existing finite-item resource event family."""
    CONSUME = "consume"
    RECHARGE = "recharge"


class ItemReleaseReason(str, Enum):
    """Why an existing container releases one exact item identity."""

    TRANSFERRED = "transferred"
    RETIRED = "retired"
    OWNER_DEPARTED = "owner_departed"


class ItemRarity(str, Enum):
    """Stable rarity labels carried by item definitions and presentation facts."""

    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"
    VERY_RARE = "very_rare"
    LEGENDARY = "legendary"


class EquippedVisualPolicy(str, Enum):
    """Whether equipped gear contributes a separate actor-rendering layer."""

    VISIBLE = "visible"
    HIDDEN = "hidden"


class ItemPresentationKind(str, Enum):
    """Small renderer/UI-facing item family classification."""

    ITEM = "item"
    USABLE = "usable"
    WEAPON = "weapon"
    ARMOR = "armor"
    SHIELD = "shield"


class ItemLocation(str, Enum):
    """Authoritative placement represented by an item location-state fact."""

    FLOOR = "floor"
    INVENTORY = "inventory"
    EQUIPMENT = "equipment"
    MERGED = "merged"
    DESTROYED = "destroyed"


class ItemIntegrity(str, Enum):
    """Physical state, independent of inventory or world placement."""

    INTACT = "intact"
    DESTROYED = "destroyed"


class ItemConcentrationSlot(BaseModel):
    """Public device capacity use, without private effect recipients."""

    model_config = ConfigDict(frozen=True)

    slot_uuid: UUID
    cast_lineage_uuid: UUID | None = None
    spell_id: str | None = None
    spell_name: str


class DoorMechanism(str, Enum):
    SINGLE_HINGED = "single_hinged"
    DOUBLE_HINGED = "double_hinged"
    LIFT = "lift"


class DoorSwing(str, Enum):
    """Outward opens toward the neighbor in placement.boundary_direction; inward
    opens toward the owning support cell. Rotation never changes that convention.
    This is presentation of the leaf, not a swept movement collider.
    """

    INWARD = "inward"
    OUTWARD = "outward"


class ItemRemnantState(BaseModel):
    """Physical configuration at destruction, retained by inert remains."""

    model_config = ConfigDict(frozen=True)

    door_open: bool | None = None
    door_swing: DoorSwing | None = None
    mechanism_state: TrapState | None = None
    intact_supported_items: tuple[UUID, ...] = ()


class ItemDestructionProfile(BaseModel):
    """Authored physical aftermath of the same item, without media identities."""

    model_config = ConfigDict(frozen=True)

    name: str
    description: str | None = None
    outcome: str | None = None
    placement_spec: WorldPlacementSpec | None = None
    boundary_structure: BoundaryStructure | None = None
    contact_passage: ContactPassage = ContactPassage.STRUCTURAL
    blocks_movement: bool = False
    blocks_optics: bool = False
    blocks_propagation: bool = False
    is_pickable: bool = False


class ItemEffectPresentationState(BaseModel):
    """Native item-owned membership; media remains independently authored."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    duration: ConditionDurationSummary | None = None

    effect_uuid: UUID
    contribution_uuid: UUID | None = None
    behavior_id: str
    display_name: str = 'Magical effect'
    description: str = ''
    damage_type: DamageType | None = None
    applied_source_event_cursor: int | None = None


class ItemPresentationState(BaseModel):
    """Immutable item data needed to materialize an equipment/inventory row.

    The model deliberately contains only primitive values and dependency-leaf
    enums. It can therefore be carried by cold event/replay contracts without
    importing concrete items, Entity, runtime registries, or server DTOs.
    Location and equipped-slot membership live on the surrounding event.
    """

    model_config = ConfigDict(frozen=True)

    item_uuid: UUID = Field(description="Stable item instance identity.")
    item_id: str = Field(
        pattern=r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$",
        description="Direct authored item species identity.",
    )
    name: str = Field(description="Human-readable item name.")
    description: Optional[str] = Field(default=None, description="Optional rules/UI description.")
    item_kind: ItemPresentationKind = Field(description="Renderer/UI item family.")
    rarity: ItemRarity = Field(description="Item rarity.")
    weight: float = Field(description="Weight of one represented item in pounds.")
    value: int = Field(default=0, description="Value in gold pieces.")
    tags: Tuple[str, ...] = Field(default=(), description="Stable item query tags.")
    is_pickable: bool = True
    is_equippable: bool = False
    is_usable: bool = False
    is_targetable: bool = False
    architecture: bool = Field(default=False, exclude_if=lambda value: not value,
        description="Static map structure, by its builder; unchanged by integrity.")
    door_mechanism: DoorMechanism | None = None
    door_swing: DoorSwing | None = None
    remnant_state: ItemRemnantState | None = None
    integrity: ItemIntegrity = ItemIntegrity.INTACT
    destruction_outcome: str | None = None
    stack_id: Optional[str] = None
    visual_item_name: str = Field(description="Renderer item-catalog key.")
    visual_variant_id: Optional[str] = Field(default=None, description="Renderer variant key.")
    item_effects: tuple[ItemEffectPresentationState, ...] = ()
    equipped_visual_policy: EquippedVisualPolicy = Field(
        description="Whether the equipped item contributes its own actor layer."
    )
    damage_dice: Optional[str] = Field(default=None, description="Weapon damage dice label.")
    damage_type: Optional[str] = Field(default=None, description="Weapon damage type label.")
    weapon_properties: Tuple[str, ...] = Field(
        default=(),
        description="Weapon properties in definition order.",
    )
    armor_type: Optional[str] = Field(default=None, description="Armor weight category.")
    armor_ac: Optional[int] = Field(default=None, description="Armor base AC.")
    shield_ac_bonus: Optional[int] = Field(default=None, description="Shield AC bonus.")
    charges: Optional[int] = Field(default=None, ge=-1, description="Current charges; -1 is unlimited.")
    max_charges: Optional[int] = Field(default=None, ge=-1, description="Maximum charges; -1 is unlimited.")
    stack_count: int = Field(ge=0, description="Copies represented after the fact.")
    max_stack: int = Field(ge=1, description="Maximum mergeable copies.")
    is_consumable: bool = Field(description="Whether successful use consumes a charge/item.")
    map_char: str = Field(default="φ", description="Text-map presentation glyph.")
    include_in_senses_objects: bool = True
    include_in_adjacent_senses_objects: bool = False
    include_in_available_object_actions: bool = True
    current_hit_points: Optional[int] = Field(default=None, ge=0)
    maximum_hit_points: Optional[int] = Field(default=None, ge=0)
    concentration_capacity: int = Field(default=0, ge=0)
    concentration_slots: tuple[ItemConcentrationSlot, ...] = ()
    boundary_structure: Optional[BoundaryStructure] = None
    construction_owner_uuid: UUID | None = None
    construction_geometry: AoEPresentationGeometry | None = None
    construction_suppressions: tuple[SpellSuppression, ...] = Field(default=(), exclude_if=lambda rows: not rows)
    known_to_creator: bool = False
    supported_by_uuid: Optional[UUID] = None
    contact_passage: ContactPassage = ContactPassage.STRUCTURAL
    surface_residues: tuple[ObjectResidueState, ...] = ()
    wall_base: WallBase | None = Field(default=None, exclude_if=lambda value: value is None)
    face_appearances: FaceAppearances = Field(default=(), exclude_if=lambda rows: not rows)
    linked_spatial_condition_uuid: Optional[UUID] = None
    is_open: Optional[bool] = None
    is_engaged: Optional[bool] = None
    blocks_movement: bool = False
    blocks_optics: bool = False
    blocks_propagation: bool = False
    is_lit: Optional[bool] = None
    very_bright_radius_feet: Optional[int] = Field(default=None, ge=0)
    bright_radius_feet: Optional[int] = Field(default=None, ge=0)
    dim_radius_feet: Optional[int] = Field(default=None, ge=0)
    # Server-side facts the seat publication reads and never copies to a seat (`floor_item`).
    contents_concealed: bool = False  # hidden contents (an unsearched drawer, a false back)
    presence_concealed: bool = False  # a hidden presence: only a seat whose members perceive it sees it
    camouflage: Optional[Camouflage] = None  # what a seat that doesn't know it is shown while closed and intact
    camouflage_holder: Optional[UUID] = None  # the condition whose record a notice names


def camouflaged(item: ItemPresentationState, found: Collection[UUID]) -> bool:
    """Whether a viewer is shown an object's camouflage: it is closed and intact, and the viewer's party hasn't
    found it (`found`: the camouflage holders its knower keys learned)."""
    return (item.camouflage is not None and item.camouflage_holder not in found
            and item.integrity is ItemIntegrity.INTACT and item.is_open is not True)


class ContainerState(BaseModel):
    """One cold container and its direct stock, independent of floor placement."""

    model_config = ConfigDict(frozen=True)
    item: ItemPresentationState
    items: tuple[ItemPresentationState, ...] = ()
    owner_uuid: UUID | None = None


@runtime_checkable
class ItemPresentationProvider(Protocol):
    """Structural leaf surface for capturing cold item presentation state."""

    def to_item_presentation_state(
        self,
        *,
        stack_count: Optional[int] = None,
    ) -> ItemPresentationState:
        """Return the item's immutable presentation snapshot."""
        ...


__all__ = [
    "DoorMechanism",
    "DoorSwing",
    "ItemConcentrationSlot",
    "ItemDestructionProfile",
    "ItemIntegrity",
    "ItemRemnantState",
    "EquippedVisualPolicy",
    "ItemLocation",
    "ItemPresentationKind",
    "ItemPresentationProvider",
    "ItemPresentationState",
    "ItemRarity",
]
