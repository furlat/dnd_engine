"""Finite passive owner definitions admitted by the ordinary item factory."""

from dataclasses import dataclass
from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import WorldItem
from dnd.types.materials import Material
from dnd.types.world import WorldEdgeChannel
from dnd.types.world_placement import BoundaryStructure, BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec


@dataclass(frozen=True, slots=True)
class PassiveArchitectureProfile:
    item_id: str
    name: str
    visual_item_name: str
    footprint: tuple[tuple[int, int], ...]
    solid: bool = False
    removed: tuple[tuple[int, int, int], ...] = ()
    retained_bank: bool = False


_PROFILES = (
    PassiveArchitectureProfile("triskelion.open_arch.visual_v2_one_cell", "Open stone arch",
        "triskelion.open_arch.visual_v2_one_cell", ((0, -1), (0, 0), (0, 1)), True,
        ((0, 0, 0), (0, 0, 1))),
    PassiveArchitectureProfile("triskelion.open_arch.visual_v2_two_cell", "Open stone arch",
        "triskelion.open_arch.visual_v2_two_cell", ((0, -1), (0, 0), (0, 1), (0, 2)), True,
        ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1))),
    PassiveArchitectureProfile("triskelion.empty_doorway89.complete_two_cell", "Open doorway",
        "triskelion.empty_doorway89.complete_two_cell", ((0, -1), (0, 0), (0, 1), (0, 2)), True,
        ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1))),
    PassiveArchitectureProfile("triskelion.overhead_beam.clean_hewn_beam", "Overhead beam",
        "triskelion.overhead_beam.clean_hewn_beam", tuple((x, 0) for x in range(-2, 3))),
    PassiveArchitectureProfile("triskelion.overhead_beam.singed_hewn_beam_v2", "Singed overhead beam",
        "triskelion.overhead_beam.singed_hewn_beam_v2", tuple((x, 0) for x in range(-2, 3))),
    PassiveArchitectureProfile("triskelion.entrance.stone_assembly_v5_bank_visible", "Stone entrance bridge",
        "triskelion.entrance.stone-assembly-v5-bank-visible", tuple((x, y) for x in range(-1, 3) for y in range(2))),
    PassiveArchitectureProfile("triskelion.entrance.timber_supported_crossing", "Timber entrance bridge",
        "triskelion.entrance.timber-supported-crossing", tuple((x, y) for x in range(-1, 3) for y in range(2))),
    PassiveArchitectureProfile("environment.architecture.bridge_bank", "Retained bridge bank",
        "environment.architecture.bridge_bank", ((0, 0),), retained_bank=True),
)
PASSIVE_ARCHITECTURE_PROFILES = MappingProxyType({profile.item_id: profile for profile in _PROFILES})


def build_passive_architecture(item_id: str, *, source_entity_uuid: UUID | None = None) -> WorldItem:
    """Create an unplaced owner; its recipe admits actual bearings and floors."""
    profile = PASSIVE_ARCHITECTURE_PROFILES[item_id]
    return WorldItem(source_entity_uuid=source_entity_uuid or uuid4(), item_id=profile.item_id, name=profile.name,
        visual_item_name=profile.visual_item_name, is_pickable=False, is_usable=False, is_targetable=False,
        include_in_available_object_actions=False, blocks_movement=profile.solid,
        blocks_optics_field=profile.solid, blocks_propagation_field=profile.solid,
        removed_local_bands=profile.removed,
        world_placement_spec=WorldPlacementSpec(
            kind=WorldPlacementKind.BOUNDARY if profile.retained_bank else WorldPlacementKind.CENTER,
            occupies_bands=profile.solid or profile.retained_bank,
            vertical_extent_steps=2 if profile.solid or profile.retained_bank else 1,
            footprint_offsets=profile.footprint, removed_local_bands=profile.removed),
        boundary_structure=BoundaryStructure(structure=BoundaryStructureKind.RETAINING_WALL,
            material=Material.STONE, blocked_channels=tuple(WorldEdgeChannel)) if profile.retained_bank else None)
