"""Authored passive floor finishes, coverings and finite permanent dressing.

Keys identify designs, not new physical materials or active hazards. The selected
source inventory is recorded in the 27 October Triskelion backend plan.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import ceil, floor, isclose, isfinite
from types import MappingProxyType
from typing import Literal

from dnd.core.item_types import ItemIntegrity
from dnd.core.events import WorldObjectState
from dnd.types.event_facts import WorldTileState
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import BoundaryStructureKind
from dnd.types.materials import Material, SurfaceAppearance, SurfaceDecoration, SurfaceLayer, TileSurface


FLOOR_FINISHES = MappingProxyType({
    'authored.carved_floor.crying-face-0': Material.STONE,
    'authored.carved_floor.laughing-face-0': Material.STONE,
    'authored.carved_floor.scowling-face-0': Material.STONE,
    'authored.floor.damp-dressed-stone-0': Material.STONE,
    'authored.floor.damp-dressed-stone-1': Material.STONE,
    'authored.floor.gray-marble-0': Material.STONE,
    'authored.floor.gray-marble-1': Material.STONE,
    'authored.floor.gray-tile-drain-0': Material.STONE,
    'authored.floor.gray-tile-drain-1': Material.STONE,
    'authored.floor.red-black-checker-0': Material.STONE,
    'authored.floor.red-black-checker-1': Material.STONE,
    'authored.floor.red-white-checker-0': Material.STONE,
    'authored.floor.red-white-checker-1': Material.STONE,
    'authored.floor.red-wood-panelling-0': Material.WOOD,
    'authored.floor.red-wood-panelling-1': Material.WOOD,
    'authored.floor.white-chipped-tile-0': Material.STONE,
    'authored.floor.white-chipped-tile-1': Material.STONE,
    'authored.floor.yellow-wood-metal-channels-0': Material.WOOD,
    'authored.floor.yellow-wood-metal-channels-1': Material.WOOD,
    'authored.newfloor.black-red-marble-0': Material.STONE,
    'authored.newfloor.black-red-marble-1': Material.STONE,
    'authored.newfloor.clean-white-tile-0': Material.STONE,
    'authored.newfloor.clean-white-tile-1': Material.STONE,
    'authored.newfloor.gray-painted-stone-0': Material.STONE,
    'authored.newfloor.gray-painted-stone-1': Material.STONE,
    'authored.newfloor.slate-0': Material.STONE,
    'authored.newfloor.slate-1': Material.STONE,
    'authored.painted.floor.red-wood-panelling-0': Material.WOOD,
    'authored.painted.floor.red-wood-panelling-1': Material.WOOD,
})

FLOOR_COVERINGS = frozenset(f"authored.covering.{palette}" for palette in (
    "blue", "light_blue", "light_gray", "red_lush", "red_runner"))

# These original receiving surfaces are existing, nonblocking surface layers.
ENTRANCE_LAYERS = MappingProxyType({
    "authored.entrance.reuse.cobbles": Material.STONE,
    "authored.entrance.reuse.leaves": Material.VEGETATION,
    "authored.entrance.reuse.pebbles": Material.STONE,
    "authored.entrance.reuse.trash_timber": Material.WOOD,
})


@dataclass(frozen=True, slots=True)
class FloorDressingProfile:
    width: float
    depth: float
    receiver_finish: str | None = None
    allowed_finishes: tuple[str, ...] = ()
    # Source contacts relative to its centre; an author aligns these to real
    # wall feet when placing the old-web designs.
    wall_contacts: tuple[tuple[float, float], ...] = ()
    description: str = ""


FLOOR_DRESSINGS = MappingProxyType({
    "authored.water313.pump_puddle": FloorDressingProfile(1, 1, description="Existing one-cell pump-puddle surface selection; animated water remains shader-owned."),
    "authored.floor_dressing.damp_mould": FloorDressingProfile(2.2, 1.2, allowed_finishes=(
        "authored.floor.damp-dressed-stone-0", "authored.floor.damp-dressed-stone-1"), description="Damp mould patch qualified for the two damp-dressed-stone floor finishes."),
    "authored.floor_dressing.old_web_edge": FloorDressingProfile(2.4, 1.6,
        allowed_finishes=("authored.floor.red-wood-panelling-0", "authored.floor.red-wood-panelling-1"),
        wall_contacts=((-1.2, -0.8), (1.2, -0.8)), description="Old floor web patch along a continuous real wall foot on the red-wood-panelling receiver."),
    "authored.floor_dressing.old_web_corner": FloorDressingProfile(2.1, 2.1,
        allowed_finishes=("authored.floor.red-wood-panelling-0", "authored.floor.red-wood-panelling-1"),
        wall_contacts=((-1.05, -1.05),), description="Old floor web patch fitted to a real wall corner on the red-wood-panelling receiver."),
    "authored.fungal_joints.ceramic_bound.purple-fungus-joints-0": FloorDressingProfile(1, 1,
        receiver_finish="authored.newfloor.clean-white-tile-0", description="Purple fungal growth following the joints of clean-white-tile variant 0."),
    "authored.fungal_joints.ceramic_bound.purple-fungus-joints-1": FloorDressingProfile(1, 1,
        receiver_finish="authored.newfloor.clean-white-tile-1", description="Purple fungal growth following the joints of clean-white-tile variant 1."),
    "authored.ground_gore.dried-gore-0": FloorDressingProfile(1, 1, description="Dried gore floor pigment, authored layout 0."),
    "authored.ground_gore.dried-gore-1": FloorDressingProfile(1, 1, description="Dried gore floor pigment, authored layout 1."),
    "authored.stencil.blood_scattered": FloorDressingProfile(1.45, 1.45, description="Scattered blood pigment covering a finite 1.45 by 1.45-cell floor patch."),
    "authored.stencil.blood_soak": FloorDressingProfile(1, 1, description="A concentrated one-cell blood-soak floor mark."),
    "authored.stencil.mud_tracked": FloorDressingProfile(1.1, 1.9, description="Tracked mud along an elongated 1.1 by 1.9-cell floor patch."),
    "authored.entrance.bone-scatter": FloorDressingProfile(0.8, 0.8, description="Local scatter of bones, using the existing 0.8 by 0.8-cell patch profile."),
    "authored.floor_dressing.metal_tableware": FloorDressingProfile(1, 1, description="Metal tableware scattered as floor dressing, without pickup or collision owners."),
    "authored.floor_dressing.coins_and_tokens": FloorDressingProfile(1, 1, description="Scattered coins and tokens as floor dressing, not spawned inventory items."),
    "authored.floor_dressing.droppings": FloorDressingProfile(1, 1, description="Local animal-dropping marks on the floor."),
    "authored.floor_dressing.slime_trail": FloorDressingProfile(1, 1, description="A surface slime trail; this passive dressing adds no slippery or hazardous condition."),
    "authored.floor_dressing.dog_accessories": FloorDressingProfile(1, 1, description="Dog-accessory floor dressing; existing selector, producer/client mapping unresolved in this inventory."),
    "authored.decal.dirt-scuff": FloorDressingProfile(0.8, 0.6,
        description="Local dirt scuff on the floor."),
    "authored.decal.moss-damp": FloorDressingProfile(0.8, 0.8,
        description="Damp moss-like floor discolouration."),
    "authored.decal.plaster-chips": FloorDressingProfile(0.8, 0.8,
        description="Surface scatter of plaster chips."),
    "authored.decal.shoe-scuffs": FloorDressingProfile(0.7, 0.5,
        description="Shoe scuff marks on the floor."),
    "authored.decal.soot": FloorDressingProfile(1, 1,
        description="Soot pigment on the floor."),
    "authored.decal.straw": FloorDressingProfile(0.8, 0.8,
        description="Local straw scatter on the floor."),
    "authored.decal.wax-drips": FloorDressingProfile(0.4, 0.6,
        description="Dried wax drips on the floor."),
    "authored.decal.wine-spill": FloorDressingProfile(0.7, 0.7,
        description="Wine spill pigment on the floor."),
    "authored.stencil.autumn-leaves": FloorDressingProfile(1, 1,
        description="Local scatter of fallen leaves."),
    "authored.stencil.candle-wax-pools": FloorDressingProfile(1, 1,
        description="Irregular pooled wax marks on the floor."),
    "authored.stencil.cart-ruts": FloorDressingProfile(1, 1,
        description="Surface wheel tracks; no terrain depression or movement penalty."),
    "authored.stencil.cold-ash": FloorDressingProfile(1, 1,
        description="Localized cold ash patch; no fire or heat owner."),
    "authored.stencil.drag-scuffs": FloorDressingProfile(1, 1,
        description="Dragged-object scuff marks on the floor surface."),
    "authored.stencil.faded-floor-sigil": FloorDressingProfile(1, 1,
        description="Worn painted/chalk floor sigil; no magic effect."),
    "authored.stencil.mud-bootprints": FloorDressingProfile(1, 1,
        description="Tracked muddy footprints on the floor surface."),
    "authored.stencil.spilled-grain": FloorDressingProfile(1, 1,
        description="Grain scattered around a spill."),
    "authored.stencil.straw-chaff": FloorDressingProfile(1, 1,
        description="Local scatter of straw and chaff."),
    "authored.stencil.wine-ring-spill": FloorDressingProfile(1, 1,
        description="Wine rings and spill marks."),
    "authored.floor_dressing.blood_pool": FloorDressingProfile(1, 1,
        description="A dark pool of fresh blood collected along the foot of a wall."),
})


def build_floor_surface(appearance_key: str, *, quarter_turns: Literal[0, 1, 2, 3] = 0,
                        covering: str | None = None) -> TileSurface:
    """Compose an authored physical floor and optional woven covering."""
    appearance = SurfaceAppearance(appearance_key=appearance_key, quarter_turns=quarter_turns)
    surface = TileSurface(base_material=FLOOR_FINISHES[appearance_key], appearance=appearance)
    return surface if covering is None else with_floor_layer(surface, covering)


def with_floor_layer(surface: TileSurface, appearance_key: str, *,
                     coverage: Literal["full", "narrow_strip", "threshold"] = "full",
                     quarter_turns: Literal[0, 1, 2, 3] = 0) -> TileSurface:
    """Add a covering/dressing layer without changing support or base material."""
    if coverage != "full" and appearance_key not in FLOOR_COVERINGS:
        raise ValueError("Only fitted coverings have strip or threshold coverage")
    material = Material.FABRIC if appearance_key in FLOOR_COVERINGS else ENTRANCE_LAYERS[appearance_key]
    layer = SurfaceLayer(material=material, coverage=coverage,
        appearance=SurfaceAppearance(appearance_key=appearance_key, quarter_turns=quarter_turns))
    return surface.model_copy(update={"layers": (*surface.layers, layer)})


def _wall_feet(walls: Sequence[WorldObjectState], height: int) -> list[tuple[int, float, float, float]]:
    """Finite horizontal floor contacts of the supplied real boundary walls."""
    feet = []
    for wall in walls:
        placement, structure = wall.placement, wall.item.boundary_structure
        direction = placement.boundary_direction
        if (structure is None or structure.structure is not BoundaryStructureKind.WALL
                or wall.item.integrity is not ItemIntegrity.INTACT
                or not placement.base_height_steps <= height < placement.top_height_steps):
            continue
        if direction in (CardinalDirection.EAST, CardinalDirection.WEST):
            axis, offset = 0, .5 if direction is CardinalDirection.EAST else -.5
        elif direction in (CardinalDirection.NORTH, CardinalDirection.SOUTH):
            axis, offset = 1, .5 if direction is CardinalDirection.NORTH else -.5
        else:
            continue
        for position in placement.positions:
            if height in placement.band_heights(position):
                feet.append((axis, position[axis] + offset,
                    position[1 - axis] - .5, position[1 - axis] + .5))
    return feet


def _check_wall_contacts(profile: FloorDressingProfile, anchor: tuple[float, float], quarter_turns: int,
                         walls: Sequence[WorldObjectState], height: int) -> None:
    if not profile.wall_contacts:
        return
    contacts = []
    for x, y in profile.wall_contacts:
        for _ in range(quarter_turns):
            x, y = -y, x
        contacts.append((anchor[0] + x, anchor[1] + y))
    feet = _wall_feet(walls, height)
    if len(contacts) == 1:
        point, = contacts
        if not all(any(axis == required and isclose(edge, point[axis], abs_tol=1e-8)
                       and start - 1e-8 <= point[1 - axis] <= end + 1e-8
                       for axis, edge, start, end in feet) for required in (0, 1)):
            raise ValueError("Old corner web requires two actual wall feet at its authored contact")
        return
    first, last = contacts
    axis = 0 if isclose(first[0], last[0], abs_tol=1e-8) else 1
    low, high = sorted((first[1 - axis], last[1 - axis]))
    spans = sorted((start, end) for wall_axis, edge, start, end in feet
                   if wall_axis == axis and isclose(edge, first[axis], abs_tol=1e-8))
    reached = low
    for start, end in spans:
        if start <= reached + 1e-8:
            reached = max(reached, end)
    if reached < high - 1e-8:
        raise ValueError("Old edge web requires continuous actual wall feet along its authored contact")


def floor_dressing_surfaces(receivers: Mapping[tuple[int, int, int], WorldTileState], appearance_key: str,
                           anchor: tuple[float, float, int], *,
                           quarter_turns: Literal[0, 1, 2, 3] = 0,
                           walls: Sequence[WorldObjectState] = ()) -> dict[tuple[int, int, int], TileSurface]:
    """Compose a finite patch on existing coplanar supports, before world authoring.

    Each result covers only its recipient cell. Apply those surfaces through
    set_world_tile before placing occupants/objects, retaining each support's
    physical parameters. No surrounding world or visibility state is changed.
    """
    profile = FLOOR_DRESSINGS[appearance_key]
    # Validate the public value before geometry uses its rotation or floats.
    if len(anchor) != 3 or type(anchor[2]) is not int:
        raise ValueError("A dressing anchor requires an exact support Z")
    SurfaceDecoration(appearance_key=appearance_key, anchor_offset=anchor[:2], quarter_turns=quarter_turns)
    if not all(isfinite(coordinate) for coordinate in anchor):
        raise ValueError("A dressing anchor must be finite")
    width, depth = (profile.width, profile.depth) if quarter_turns % 2 == 0 else (profile.depth, profile.width)
    xs = range(floor(anchor[0] - width / 2 + .5), ceil(anchor[0] + width / 2 + .5))
    ys = range(floor(anchor[1] - depth / 2 + .5), ceil(anchor[1] + depth / 2 + .5))
    positions = tuple((x, y, anchor[2]) for x in xs for y in ys)
    if any(position not in receivers for position in positions):
        raise ValueError("Permanent floor dressing requires every receiving floor cell")
    if len({receivers[position].elevation_steps for position in positions}) != 1:
        raise ValueError("Permanent floor dressing requires coplanar receiving floors")
    _check_wall_contacts(profile, anchor[:2], quarter_turns, walls, receivers[positions[0]].elevation_steps)
    result = {}
    for position in positions:
        surface = receivers[position].surface
        current = surface.appearance or SurfaceAppearance()
        if profile.allowed_finishes and current.appearance_key not in profile.allowed_finishes:
            raise ValueError("This floor dressing requires its authored receiving finish")
        if profile.receiver_finish is not None and (surface.layers or current.appearance_key != profile.receiver_finish
                or current.quarter_turns != quarter_turns or anchor != position):
            raise ValueError("Fungal joints require the matching ceramic tile, cell and rotation")
        decoration = SurfaceDecoration(appearance_key=appearance_key,
            anchor_offset=(anchor[0] - position[0], anchor[1] - position[1]), quarter_turns=quarter_turns)
        decorations = current.decorations if decoration in current.decorations else (*current.decorations, decoration)
        result[position] = surface.model_copy(update={"appearance": current.model_copy(
            update={"decorations": decorations})})
    return result
