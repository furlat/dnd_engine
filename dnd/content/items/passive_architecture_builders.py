"""Finite passive owner definitions admitted by the ordinary item factory."""

from dataclasses import dataclass
from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import WorldItem
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec


@dataclass(frozen=True, slots=True)
class PassiveArchitectureProfile:
    item_id: str
    name: str
    visual_item_name: str | None
    footprint: tuple[tuple[int, int], ...]
    solid: bool = False
    removed: tuple[tuple[int, int, int], ...] = ()
    height: int = 1
    walking_only: bool = False


_PROFILES = (
    PassiveArchitectureProfile("environment.architecture.circular_stone_arch", "Circular stone arch",
        None, ((0, -1), (0, 0), (0, 1)), True, ((0, 0, 0), (0, 0, 1))),
    PassiveArchitectureProfile("authored.entrance.timber_abutment", "Timber bridge abutment",
        "authored.entrance.timber-abutment", ((0, 0),), solid=True),
    PassiveArchitectureProfile("authored.entrance.stone_abutment", "Stone bridge abutment",
        None, ((0, 0),), solid=True),
    PassiveArchitectureProfile("authored.skylight109.opening", "Open skylight with light shaft",
        "authored.skylight109.opening",
        tuple((x, y) for x in range(6) for y in range(6) if x in (0, 5) or y in (0, 5))),
    PassiveArchitectureProfile("authored.door91.frame", "Door91 fixed masonry", "authored.door91.frame",
        ((0, -1), (0, 0), (0, 1), (0, 2)), True,
        ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1))),
    PassiveArchitectureProfile("authored.river110.arch", "River arch", "authored.river110.arch",
        ((0, -1), (0, 0), (0, 1), (0, 2)), True,
        ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1))),
    PassiveArchitectureProfile("authored.waterfall311.ribbon", "Waterfall ribbon",
        "authored.waterfall311.ribbon", ((0, 0),), height=3),
    PassiveArchitectureProfile("authored.auction114.flight", "Wooden stair flight",
        "authored.auction114.flight", tuple((x, y) for x in range(2) for y in range(3)),
        height=2, walking_only=True),
    PassiveArchitectureProfile("authored.open_arch.visual_v2_one_cell", "Open stone arch",
        "authored.open_arch.visual_v2_one_cell", ((0, -1), (0, 0), (0, 1)), True,
        ((0, 0, 0), (0, 0, 1))),
    PassiveArchitectureProfile("authored.open_arch.visual_v2_two_cell", "Open stone arch",
        "authored.open_arch.visual_v2_two_cell", ((0, -1), (0, 0), (0, 1), (0, 2)), True,
        ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1))),
    PassiveArchitectureProfile("authored.empty_doorway89.complete_two_cell", "Open doorway",
        "authored.empty_doorway89.complete_two_cell", ((0, -1), (0, 0), (0, 1), (0, 2)), True,
        ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1))),
    PassiveArchitectureProfile("authored.overhead_beam.clean_hewn_beam", "Overhead beam",
        "authored.overhead_beam.clean_hewn_beam", tuple((x, 0) for x in range(-2, 3))),
    PassiveArchitectureProfile("authored.overhead_beam.singed_hewn_beam_v2", "Singed overhead beam",
        "authored.overhead_beam.singed_hewn_beam_v2", tuple((x, 0) for x in range(-2, 3))),

)
PASSIVE_ARCHITECTURE_PROFILES = MappingProxyType({profile.item_id: profile for profile in _PROFILES})


def build_passive_architecture(item_id: str, *, source_entity_uuid: UUID | None = None,
                               visual_item_name: str | None = None) -> WorldItem:
    """Create an unplaced owner; its recipe admits actual bearings and floors. A recipe may name the cut it shows."""
    profile = PASSIVE_ARCHITECTURE_PROFILES[item_id]
    return WorldItem(source_entity_uuid=source_entity_uuid or uuid4(), item_id=profile.item_id, name=profile.name,
        visual_item_name=visual_item_name or profile.visual_item_name, is_pickable=False, is_usable=False, is_targetable=False,
        include_in_available_object_actions=False, architecture=True,
        blocks_movement=profile.solid or profile.walking_only,
        blocks_optics_field=profile.solid, blocks_propagation_field=profile.solid,
        removed_local_bands=profile.removed,
        world_placement_spec=WorldPlacementSpec(
            kind=WorldPlacementKind.CENTER,
            occupies_bands=profile.solid or profile.walking_only,
            vertical_extent_steps=2 if profile.solid else profile.height,
            footprint_offsets=profile.footprint, removed_local_bands=profile.removed))
