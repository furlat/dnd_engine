"""Shaped wall content.

Each piece stands in the bands its height rounds to (at least one), on the grid shape its footprint fits best (its
centreline and thickness, clipped to its cell, scored against every border, corner and diagonal on the lines
between cell centres): straight pieces on their orientation's border, diagonal pieces and the arena's second curve on
a diagonal, the tower's thick curves over their whole cell; the arena's first curve only clips a corner and blocks
nothing. The exact shape is the artwork's, selected by item id and orientation.
"""

from dataclasses import dataclass
from enum import StrEnum
from math import floor
from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import WorldItem
from dnd.content.items.object_defenses import OBJECT_ARMOR_CLASS_BY_MATERIAL
from dnd.content.items.wall_appearances import WALL_LININGS, checked_boundary_variant
from dnd.core.item_types import ItemDestructionProfile
from dnd.items.environment import DirectionalWall
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import Material
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec


class ShapedWallFit(StrEnum):
    """How a piece's footprint sits on the grid, facing east."""
    BORDER = "border"     # an ordinary border wall on its orientation's border; its cell stays open
    RISING = "rising"     # on its cell's SW-NE diagonal: lines across it stop, the cell is closed to movement
    FALLING = "falling"   # on its NW-SE diagonal, likewise
    CELL = "cell"         # over its whole cell
    OPEN = "open"         # a corner clip: blocks nothing


@dataclass(frozen=True, slots=True)
class ShapedWallProfile:
    name: str
    material: Material
    height_feet: float               # the wall's highest top above its base
    lining: str | None = None
    mounting_height_steps: int = 0
    fit: ShapedWallFit = ShapedWallFit.BORDER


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
        base.material, base.height_feet, base.lining, fit=ShapedWallFit.RISING if rising else ShapedWallFit.FALLING)


def _curve(family: str, cell: int, broken: bool) -> ShapedWallProfile:
    # Highest tops: tower 5 ft (broken 3.94 ft), arena 11.5 ft (broken 10.11 ft); arena stock stands 3 steps up.
    # The tower's curves are 0.75 cells thick and cover 65% and 76% of their cells; the arena's (0.3 thick) first curve
    # covers 6% of its cell at a corner, its second runs along the falling diagonal (the first's corner ends it).
    tower = family == "tower"
    height = (3.94 if broken else 5.0) if tower else (10.11 if broken else 11.5)
    return ShapedWallProfile(f"{'Broken ' if broken else ''}{family.title()} curved wall {cell + 1}", Material.STONE,
        height, mounting_height_steps=0 if tower else 3,
        fit=ShapedWallFit.CELL if tower else ShapedWallFit.OPEN if cell == 0 else ShapedWallFit.FALLING)


SHAPED_WALL_PROFILES = MappingProxyType({
    **{f"environment.wall.{family}_{role}": _straight(family, role)
       for family, role in _TOPS},
    **{f"environment.wall.{family}_diagonal_{heading}": _diagonal(family, heading == "rising")
       for family in ("dressed_stone", "redwood") for heading in ("rising", "falling")},
    **{f"environment.wall.{family}_curve_{cell+1}{'_broken' if broken else ''}": _curve(family, cell, broken)
       for family in ("tower", "arena") for cell in (0, 1) for broken in (False, True)},
})


def build_shaped_wall(item_id: str, source_entity_uuid: UUID, *,
                       variant: ItemVisualVariantParameters | None = None) -> WorldItem | DirectionalWall:
    """One shaped wall in the bands its height rounds to (at least one), with ordinary health, on its fit: a border
    piece is an ordinary border wall; any other is a centre piece of its cell."""
    profile = SHAPED_WALL_PROFILES[item_id]
    selected = checked_boundary_variant(item_id, WALL_LININGS, variant)
    bands = max(1, floor(profile.height_feet / 5 + .5))
    if profile.fit is ShapedWallFit.BORDER:
        return DirectionalWall(source_entity_uuid=source_entity_uuid, item_id=item_id,
            name=selected.display_name or profile.name, description=profile.name, material=profile.material,
            visual_item_name=profile.name, visual_variant_id=selected.visual_variant_id or profile.lining,
            wall_base=selected.wall_base, face_appearances=selected.face_appearances,
            tags=["wall", "environment", profile.material.value],
            armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[profile.material], vertical_extent_steps=bands,
            architecture=True)
    if selected.face_appearances:
        raise ValueError("Diagonal and curved walls use one finish; cardinal face overlays require a cardinal wall")
    blocks = profile.fit is not ShapedWallFit.OPEN
    identity = uuid4()
    hp = 27 if profile.material is Material.STONE else 18
    return WorldItem(uuid=identity, source_entity_uuid=source_entity_uuid, item_id=item_id,
        name=selected.display_name or profile.name, description=profile.name,
        visual_item_name=profile.name, visual_variant_id=selected.visual_variant_id or profile.lining,
        wall_base=selected.wall_base, tags=["wall", "environment", profile.material.value],
        is_targetable=True, is_pickable=False, is_equippable=False, architecture=True,
        blocks_movement=blocks, blocks_optics_field=blocks, blocks_propagation_field=blocks,
        health=WorldItem.create_item_health(identity, hp), armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[profile.material],
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=blocks,
            vertical_extent_steps=bands, cell_diagonal={ShapedWallFit.RISING: 1, ShapedWallFit.FALLING: 2}.get(profile.fit)),
        destruction_profile=ItemDestructionProfile(name=f"Broken {profile.name.lower()}",
            description="Cleared remains of the wall.", placement_spec=WorldPlacementSpec(
                kind=WorldPlacementKind.CENTER, occupies_bands=False, vertical_extent_steps=1)))
