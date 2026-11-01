"""Finite wall content; geometry is native authoring data, never sprite metadata."""

from dataclasses import dataclass
from math import floor
from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import WorldItem
from dnd.content.items.object_defenses import OBJECT_ARMOR_CLASS_BY_MATERIAL
from dnd.content.items.wall_appearances import WALL_LININGS, checked_boundary_variant
from dnd.core.item_types import ItemDestructionProfile
from dnd.core.presentation_geometry import WallAssemblyPresentationGeometry, WallRing, WallSegment
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import Material
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec


@dataclass(frozen=True, slots=True)
class ShapedWallProfile:
    name: str
    material: Material
    geometry: WallAssemblyPresentationGeometry
    lining: str | None = None
    mounting_height_steps: int = 0


# Heights are feet; segment abscissae are normalized from the source's local Y.
_TOPS = {
    ('dressed_stone', 'intact_control'): ((0.0, 10.175), (1.0, 10.175)),
    ('dressed_stone', 'broken_a'): ((0.0, 10.1750000418), (0.125, 10.1750000418), (0.135, 8.5), (0.265, 8.5), (0.275, 7.35), (0.415, 7.35), (0.425, 6.1), (0.595, 6.1), (0.605, 7.35), (0.785, 7.35), (0.795, 8.5), (0.895, 8.5), (0.905, 10.1750000418), (1.0, 10.1750000418)),
    ('dressed_stone', 'broken_b'): ((0.0, 10.1750000418), (0.105, 10.1750000418), (0.115, 7.35), (0.265, 7.35), (0.275, 4.8), (0.525, 4.8), (0.535, 6.1), (0.715, 6.1), (0.725, 7.35), (0.875, 7.35), (0.885, 10.1750000418), (1.0, 10.1750000418)),
    ('dressed_stone', 'broken_c'): ((0.0, 10.1750000418), (0.155, 10.1750000418), (0.165, 8.5), (0.365, 8.5), (0.375, 7.35), (0.575, 7.35), (0.585, 8.5), (0.805, 8.5), (0.815, 10.1750000418), (1.0, 10.1750000418)),
    ('dressed_stone', 'half'): ((0.0, 5.0), (1.0, 5.0)),
    ('dressed_stone', 'half_broken'): ((0.0, 5.0), (0.135, 5.0), (0.145, 4.7), (0.335, 4.7), (0.345, 3.5), (0.575, 3.5), (0.585, 4.7), (0.845, 4.7), (0.855, 5.0), (1.0, 5.0)),
    ('dressed_stone', 'full_to_half'): ((0.0, 10.1750000418), (0.155, 10.1750000418), (0.165, 8.5), (0.395, 8.5), (0.405, 7.35), (0.655, 7.35), (0.665, 6.1), (0.815, 6.1), (0.825, 5.0), (1.0, 5.0)),
    ('redwood', 'intact_control'): ((0.0, 10.175), (1.0, 10.175)),
    ('redwood', 'broken_a'): ((0.0, 10.1750000418), (0.13, 10.1750000418), (0.22, 7.9), (0.36, 7.0), (0.5, 8.2), (0.68, 6.2), (0.8, 7.75), (0.89, 10.1750000418), (1.0, 10.1750000418)),
    ('redwood', 'broken_b'): ((0.0, 10.1750000418), (0.16, 10.1750000418), (0.28, 8.25), (0.44, 5.85), (0.62, 6.6), (0.76, 5.6), (0.86, 9.0), (0.93, 10.1750000418), (1.0, 10.1750000418)),
    ('redwood', 'broken_c'): ((0.0, 10.1750000418), (0.07, 10.1750000418), (0.19, 7.1), (0.38, 8.45), (0.54, 7.4), (0.69, 8.65), (0.84, 7.8), (0.93, 10.1750000418), (1.0, 10.1750000418)),
    ('redwood', 'half'): ((0.0, 5.0), (1.0, 5.0)),
    ('redwood', 'half_broken'): ((0.0, 5.0), (0.13, 5.0), (0.28, 3.85), (0.42, 4.75), (0.58, 3.3), (0.75, 4.25), (0.89, 5.0), (1.0, 5.0)),
    ('redwood', 'full_to_half'): ((0.0, 10.1750000418), (0.12, 10.1750000418), (0.23, 9.4), (0.38, 8.25), (0.54, 8.7), (0.7, 6.15), (0.84, 5.0), (1.0, 5.0)),
}


def _straight(family: str, role: str) -> ShapedWallProfile:
    stone = family == "dressed_stone"
    low = role in ("half", "half_broken")
    x = (.36325 if low else .36328125) if stone else .36875
    width = (.3511 if low else .3990625) if stone else (.32718 if low else .3475)
    knots = _TOPS[(family, role)]
    return ShapedWallProfile(f"{family.replace('_', ' ').title()} {role.replace('_', ' ')}", 
        Material.STONE if stone else Material.WOOD,
        WallAssemblyPresentationGeometry(path=WallSegment(start=(x, -.5), end=(x, .5)),
            base_height_steps=0, width_feet=width * 5, height_feet=max(h for _, h in knots), height_profile=knots),
        "authored.wall_lining.damp_dressed_stone" if stone else "authored.wall_lining.painted_red_wood_panelling")


def _diagonal(family: str, rising: bool) -> ShapedWallProfile:
    base = _straight(family, "intact_control")
    path = WallSegment(start=(-.5, -.5), end=(.5, .5)) if rising else WallSegment(start=(-.5, .5), end=(.5, -.5))
    return ShapedWallProfile(f"{family.replace('_', ' ').title()} diagonal {'rising' if rising else 'falling'}",
        base.material, base.geometry.model_copy(update={"path": path}), base.lining)


_TOWER_TOP = ((.236605304454, .436947791165), (.262894782727, .788755020080),
    (.289184261000, .409829317269), (.315473739273, .571074297189), (.341763217545, .554949799197),
    (.368052695818, .574738955823), (.394342174091, .279367469880))
_ARENA_TOP = ((.687223392973, 1.997582329317), (.693359316124, 1.547558232932),
    (.699495239276, 1.829469879518), (.705631162427, 1.618682730924), (.711767085579, 1.886369477912),
    (.717903008730, 1.957493975904), (.724038931882, 1.993056224900), (.730174855034, 1.495831325301),
    (.736310778185, 1.616742971888), (.742446701337, 1.878610441767), (.748582624488, 1.596698795181),
    (.754718547640, 1.805546184739), (.760854470791, 2.022799196787))


def _curve(family: str, cell: int, broken: bool) -> ShapedWallProfile:
    tower = family == "tower"
    center = (-15.5, -4.5 - cell) if tower else (-19.5, -16.5 - cell)
    profile = tuple((a, h * 5) for a, h in (_TOWER_TOP if tower else _ARENA_TOP)) if broken else ()
    return ShapedWallProfile(f"{'Broken ' if broken else ''}{family.title()} curved wall {cell + 1}", Material.STONE,
        WallAssemblyPresentationGeometry(path=WallRing(center=center, radius_feet=(16.375 if tower else 26.15) * 5),
            base_height_steps=0, width_feet=(.75 if tower else .3) * 5, height_feet=(1 if tower else 2.3) * 5,
            height_profile=profile, clip_bounds=(-.5, -.5, .5, .5)), mounting_height_steps=0 if tower else 3)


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
    rounds to (at least one); its exact shape is presentation only. Ordinary health and a nonblocking destruction
    state."""
    profile = SHAPED_WALL_PROFILES[item_id]
    selected = checked_boundary_variant(item_id, WALL_LININGS, variant)
    if selected.face_appearances:
        raise ValueError("Finite shaped walls use one finish; cardinal face overlays require a cardinal wall")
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
            vertical_extent_steps=max(1, floor(profile.geometry.height_feet / 5 + .5))),
        local_wall_geometry=profile.geometry,
        destruction_profile=ItemDestructionProfile(name=f"Broken {profile.name.lower()}",
            description="Cleared remains of the wall.", placement_spec=WorldPlacementSpec(
                kind=WorldPlacementKind.CENTER, occupies_bands=False, vertical_extent_steps=1)))
