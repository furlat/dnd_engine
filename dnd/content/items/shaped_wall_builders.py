"""Shaped wall content: diagonal, curved and broken-top walls that fill their cell on the grid.

Each wall is one cell filled in the bands its height rounds to (at least one); its exact shape is the artwork's,
selected by item id and orientation, never backend geometry.
"""

from dataclasses import dataclass
from math import floor
from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import WorldItem
from dnd.content.items.object_defenses import OBJECT_ARMOR_CLASS_BY_MATERIAL
from dnd.content.items.wall_appearances import WALL_LININGS, checked_boundary_variant
from dnd.core.item_types import ItemDestructionProfile
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import Material
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec


@dataclass(frozen=True, slots=True)
class ShapedWallProfile:
    name: str
    material: Material
    height_feet: float               # the wall's highest top above its base
    lining: str | None = None
    mounting_height_steps: int = 0


# The highest top of each straight wall's source silhouette, in feet (broken tops dip below it in their artwork).
_TOPS = {(family, role): height for family in ("dressed_stone", "redwood") for role, height in (
    ("intact_control", 10.175), ("broken_a", 10.175), ("broken_b", 10.175), ("broken_c", 10.175),
    ("half", 5.0), ("half_broken", 5.0), ("full_to_half", 10.175))}
_LININGS = {"dressed_stone": "authored.wall_lining.damp_dressed_stone",
            "redwood": "authored.wall_lining.painted_red_wood_panelling"}


def _straight(family: str, role: str) -> ShapedWallProfile:
    return ShapedWallProfile(f"{family.replace('_', ' ').title()} {role.replace('_', ' ')}",
        Material.STONE if family == "dressed_stone" else Material.WOOD, _TOPS[(family, role)], _LININGS[family])


def _diagonal(family: str, rising: bool) -> ShapedWallProfile:
    base = _straight(family, "intact_control")
    return ShapedWallProfile(f"{family.replace('_', ' ').title()} diagonal {'rising' if rising else 'falling'}",
        base.material, base.height_feet, base.lining)


def _curve(family: str, cell: int, broken: bool) -> ShapedWallProfile:
    # Highest tops: tower 5 ft (broken 3.94 ft), arena 11.5 ft (broken 10.11 ft); arena stock stands 3 steps up.
    tower = family == "tower"
    height = (3.94 if broken else 5.0) if tower else (10.11 if broken else 11.5)
    return ShapedWallProfile(f"{'Broken ' if broken else ''}{family.title()} curved wall {cell + 1}", Material.STONE,
        height, mounting_height_steps=0 if tower else 3)


SHAPED_WALL_PROFILES = MappingProxyType({
    **{f"environment.wall.{family}_{role}": _straight(family, role)
       for family, role in _TOPS},
    **{f"environment.wall.{family}_diagonal_{heading}": _diagonal(family, heading == "rising")
       for family in ("dressed_stone", "redwood") for heading in ("rising", "falling")},
    **{f"environment.wall.{family}_curve_{cell+1}{'_broken' if broken else ''}": _curve(family, cell, broken)
       for family in ("tower", "arena") for cell in (0, 1) for broken in (False, True)},
})


def build_shaped_wall(item_id: str, source_entity_uuid: UUID, *,
                       variant: ItemVisualVariantParameters | None = None) -> WorldItem:
    """One shaped wall filling its cell: it blocks movement, sight, light and propagation in the bands its height
    rounds to (at least one). Ordinary health and a nonblocking destruction state."""
    profile = SHAPED_WALL_PROFILES[item_id]
    selected = checked_boundary_variant(item_id, WALL_LININGS, variant)
    if selected.face_appearances:
        raise ValueError("Shaped walls use one finish; cardinal face overlays require a cardinal wall")
    identity = uuid4()
    hp = 27 if profile.material is Material.STONE else 18
    return WorldItem(uuid=identity, source_entity_uuid=source_entity_uuid, item_id=item_id,
        name=selected.display_name or profile.name, description=profile.name,
        visual_item_name=profile.name, visual_variant_id=selected.visual_variant_id or profile.lining,
        wall_base=selected.wall_base, tags=["wall", "environment", profile.material.value],
        is_targetable=True, is_pickable=False, is_equippable=False,
        blocks_movement=True, blocks_optics_field=True, blocks_propagation_field=True,
        health=WorldItem.create_item_health(identity, hp), armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[profile.material],
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=True,
            vertical_extent_steps=max(1, floor(profile.height_feet / 5 + .5))),
        destruction_profile=ItemDestructionProfile(name=f"Broken {profile.name.lower()}",
            description="Cleared remains of the wall.", placement_spec=WorldPlacementSpec(
                kind=WorldPlacementKind.CENTER, occupies_bands=False, vertical_extent_steps=1)))
