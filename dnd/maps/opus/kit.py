"""Opus map kit: a battlefield written as ground heights plus raised floors.

Ground is one support per column with a height. Where ground stands above its
neighbour (or the map rim) the kit places the face itself: an earth bank for a
1-2 step rise of 'bank' ground, otherwise one cliff face of the full drop. Raised floors (storeys, balconies, roofs,
bridge decks) are decks and get no derived faces. A dug floor is a cavern under
a column's ground (which stays its roof): its rock is the column below its floor
and above its open height, and every edge where one column's rock meets another
column's open space (cavern, void or open air) gets rock faces, so caverns are
lined to their roofs and open where they meet another cavern or the open air at
their own floor (a cave mouth). Pieces (walls, doors,
windows, fences, stairs, bridges, props, lights, chests) are placed after every tile.
build() then checks that every named place is reachable on foot from the
first spawn, and raises with the unreachable names.

Display regions (dnd.types.display_regions) are authored with scopes: inside
`with site.building(id):` and `with site.storey(id):`, a `room` call authors a
room region, and `with site.chamber(id):` a room without walls (a cavern);
decks, floors, dug floors, roofs and architecture pieces (walls, doors,
windows, fences, stairs, bridges) join the innermost open region. Props,
torches and chests never do; outside a scope nothing has a region. A dug floor
brings its cover (the ground over it) and its edges; a derived face is a member
of the region floors it rises beside (a cavern's walls are its rock faces).
build() resolves the recorded pieces to the runtime uuids it already returns.

Native directions: NORTH is +y, EAST is +x. Heights are in 5 ft steps; a
storey is 2 steps.
"""
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import (
    build_authored_door, build_cliff_face, build_directional_door, build_directional_wall, build_embankment,
    build_hearth_fire, build_solid_wall, build_standing_torch, build_storage_chest, build_wood_fence)
from dnd.content.items.static_architecture import (
    bridge_deck_surface, place_bridge_abutments, place_spiral_stairs, place_timber_stairs)
from dnd.content.items.window_builders import place_window
from dnd.content.roofs import roof_slabs
from dnd.types.roof import RoofFeature
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.content.surfaces import FLOOR_FINISHES, build_floor_surface
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.display_regions import PARENT_KINDS, DisplayRegion, DisplayRegionKind, checked_regions
from dnd.types.materials import Material, SurfaceAppearance, TileSurface
from dnd.types.surface_appearance import FaceAppearance
from dnd.core.item_types import DoorSwing
from dnd.types.world import CardinalDirection, LightLevel

NORTH, SOUTH, EAST, WEST = (CardinalDirection.NORTH, CardinalDirection.SOUTH,
                            CardinalDirection.EAST, CardinalDirection.WEST)
DELTA = {NORTH: (0, 1), SOUTH: (0, -1), EAST: (1, 0), WEST: (-1, 0)}
OPPOSITE = {NORTH: SOUTH, SOUTH: NORTH, EAST: WEST, WEST: EAST}
ROTATIONS = (EAST, NORTH, WEST, SOUTH)
STOREY = 2      # a storey's height in steps
MAX_CLIFF = 4   # the tallest cliff column with client art; taller faces draw only the shared 2 steps
# The map stands on rock: every ground edge over the void is faced down to this many steps under the lowest ground
# (the human: no "suspended world"; physical support on every side, straight and tall is fine).
BASE_DEPTH = 2
MATERIALS = {'earth': Material.EARTH, 'stone': Material.STONE, 'wood': Material.WOOD, 'sand': Material.SAND,
             'water': Material.WATER, 'vegetation': Material.VEGETATION, 'metal': Material.METAL,
             'ice': Material.ICE, 'bone': Material.BONE}

Cell = tuple[int, int]
Point = tuple[int, int, int]
Edge = tuple[int, int, int, str]   # the boundary east ('x') or north ('y') of cell (x, y) at height z


def _stack(low: int, top: int) -> tuple[tuple[int, int], ...]:
    """(base, height) faces of at most MAX_CLIFF steps from top down to low, top first."""
    return tuple((max(low, step - MAX_CLIFF), step - max(low, step - MAX_CLIFF)) for step in range(top, low, -MAX_CLIFF))


def _turn(local: Cell, orientation: CardinalDirection) -> Cell:
    """static_architecture's local offset rotation: EAST keeps (x, y)."""
    x, y = local
    return {EAST: (x, y), NORTH: (-y, x), WEST: (-x, -y), SOUTH: (y, -x)}[orientation]


def _edge(x: int, y: int, z: int, side: CardinalDirection) -> Edge:
    """One boundary, named the same from either cell: the east side of (x, y) is the west side of (x + 1, y)."""
    if side in (EAST, WEST):
        return (x if side is EAST else x - 1, y, z, 'x')
    return (x, y if side is NORTH else y - 1, z, 'y')


@dataclass(frozen=True, slots=True)
class Made:
    """What one piece put on the grid: its objects by label, and the authored ids of the ownerless connectors it
    registered (a spiral stair). An owned connector (a timber flight's lanes) follows its body. A derived face
    says what it rises beside: the column it faces and its band (base, top)."""
    objects: tuple[tuple[str, UUID], ...] = ()
    connectors: tuple[str, ...] = ()
    beside: tuple[Cell, int, int] | None = None


@dataclass(slots=True)
class _Region:
    """A display region while it is authored: what was made in its scope, as candidate supports, piece indices
    and (a room) its rectangles' edges, whose boundary pieces it lists whoever made them (a shared wall)."""
    kind: DisplayRegionKind
    parent: str | None
    cells: set[Point] = field(default_factory=set)
    roof_cells: set[Point] = field(default_factory=set)
    openings: set[Point] = field(default_factory=set)
    pieces: list[int] = field(default_factory=list)
    edges: set[Edge] = field(default_factory=set)


class Ground:
    __slots__ = ('z', 'floor', 'face', 'kind', 'axis')

    def __init__(self, z: int, floor: str, face: str, kind: ElevationSurfaceKind = ElevationSurfaceKind.ORDINARY,
                 axis: SlopeAxis | None = None):
        self.z, self.floor, self.face, self.kind, self.axis = z, floor, face, kind, axis


class Site:
    def __init__(self, width: int, height: int, *, light: LightLevel = LightLevel.BRIGHT_LIGHT,
                 rim: bool = True, start_zone: str = 'survey'):
        """light: every tile's own (ambient) light; LightLevel.DARKNESS leaves the lighting to light sources.
        rim: face every ground edge over the void (the map's edge, a cut) down to the map's base, BASE_DEPTH
        steps under its lowest ground, in stacked faces of at most MAX_CLIFF steps.
        start_zone: the zone whose first cell starts the reachability check."""
        self.width, self.height, self.light = width, height, light
        self.rim, self.start_zone = rim, start_zone
        self.ground: dict[Cell, Ground] = {}
        self.dug: dict[Cell, tuple[int, int]] = {}   # column -> (floor height, open height) of its cavern
        self.decks: dict[Point, str] = {}
        self.special: dict[Point, TileSurface] = {}
        self.quiet: set[tuple[int, int, CardinalDirection]] = set()
        self.pieces: list[tuple[str, Callable[[], Made]]] = []
        self.places: dict[str, Point] = {}
        self.flight_only: set[str] = set()
        self.spawns: dict[str, list[Point]] = {}
        self.preview_cells: list[Point] = []
        self.regions: dict[str, _Region] = {}     # authoring order: a parent before its children
        self.scope: list[str] = []                # the open regions, outermost first
        self.edges: dict[int, Edge] = {}          # piece index -> the boundary it stands on
        self.architecture: set[int] = set()       # piece indices of walls, doors, windows, fences, stairs, bridges

    # Display regions ---------------------------------------------------
    def building(self, region_id: str):
        """`with site.building(id):` authors a building region. Opening an existing id again adds to it (a roof
        put on after a prefab built the house)."""
        return self._region(region_id, 'building')

    def storey(self, region_id: str):
        """`with site.storey(id):` inside a building authors one of its storeys."""
        return self._region(region_id, 'storey')

    def chamber(self, region_id: str):
        """`with site.chamber(id):` inside a storey or building authors a room from what is made in it, with no
        walls of its own (a cavern: its dug floors, their rock faces and the doors on their edges)."""
        return self._region(region_id, 'room')

    @contextmanager
    def _region(self, region_id: str, kind: DisplayRegionKind) -> Iterator[str]:
        parent = self.scope[-1] if self.scope else None
        parent_kind = self.regions[parent].kind if parent is not None else None
        fits = parent_kind in PARENT_KINDS[kind] if parent_kind is not None else not PARENT_KINDS[kind]
        if not fits:
            raise ValueError(f'A {kind} region ({region_id}) cannot open in {parent or "no building"}')
        region = self.regions.setdefault(region_id, _Region(kind, parent))
        if (region.kind, region.parent) != (kind, parent):
            raise ValueError(f'Region {region_id} is already a {region.kind} in {region.parent}')
        self.scope.append(region_id)
        try:
            yield region_id
        finally:
            self.scope.pop()

    def _here(self) -> _Region | None:
        """The innermost open region, which what is made now joins."""
        return self.regions[self.scope[-1]] if self.scope else None

    # Ground and floors -------------------------------------------------
    def fill(self, x0: int, y0: int, x1: int, y1: int, z: int, floor: str = 'earth', face: str = 'cliff') -> None:
        """Ground over the inclusive rectangle at height z."""
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                self.ground[(x, y)] = Ground(z, floor, face)

    def floor(self, x0: int, y0: int, x1: int, y1: int, floor: str) -> None:
        """Repaint existing ground (keeps heights and faces). In a region, the ground is its floor."""
        here = self._here()
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                self.ground[(x, y)].floor = floor
                if here is not None:
                    here.cells.add((x, y, self.ground[(x, y)].z))

    def cut(self, x0: int, y0: int, x1: int, y1: int) -> None:
        """Remove ground: the columns become open void (no support)."""
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                self.ground.pop((x, y), None)

    def terrain_stairs(self, x: int, y: int, climb: CardinalDirection, low: int, high: int, *, width: int = 1,
                       floor: str = 'stone', ramp: bool = False) -> None:
        """Progressive stair (or ramp) tiles from low to high, one step per cell along climb."""
        kind = ElevationSurfaceKind.RAMP if ramp else ElevationSurfaceKind.STAIRS
        axis = SlopeAxis.NORTH_SOUTH if climb in (NORTH, SOUTH) else SlopeAxis.EAST_WEST
        dx, dy = DELTA[climb]
        sx, sy = (1, 0) if axis == SlopeAxis.NORTH_SOUTH else (0, 1)
        for step, z in enumerate(range(low, high + 1)):
            for lane in range(width):
                cell = (x + dx * step + sx * lane, y + dy * step + sy * lane)
                face = self.ground[cell].face if cell in self.ground else 'cliff'
                self.ground[cell] = Ground(z, floor, face, kind, axis)

    def deck(self, x0: int, y0: int, x1: int, y1: int, z: int, floor: str = 'wood', *,
             holes: tuple[Cell, ...] = (), roof: bool = False) -> None:
        """A raised floor over the inclusive rectangle (storey, balcony, roof). In a region, the deck is its floor
        and its holes its openings (stairwells, hatches); roof: a flat roof terrace, the region's roof instead."""
        here = self._here()
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                if (x, y) not in holes:
                    self.decks[(x, y, z)] = floor
                if here is not None:
                    (here.openings if (x, y) in holes else here.roof_cells if roof else here.cells).add((x, y, z))

    def dig(self, x0: int, y0: int, x1: int, y1: int, z: int, floor: str = 'stone', *, height: int = 2) -> None:
        """A cavern under the ground over the inclusive rectangle: a floor at z, open up to z + height (at most the
        ground, which stays its roof). One cavern per column; decks may stand inside it (stair landings). In a
        region, the dug floor is its floor, the ground over it its roof, and every piece on the dug cells' edges its
        member (a door between two caverns is both's)."""
        here = self._here()
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                ground = self.ground.get((x, y))
                if ground is None or z + height > ground.z or (x, y) in self.dug:
                    raise ValueError(f'dig at ({x}, {y}): needs undug ground at least {z + height} high')
                self.dug[(x, y)] = (z, height)
                self.decks[(x, y, z)] = floor
                if here is not None:
                    here.cells.add((x, y, z))
                    here.roof_cells.add((x, y, ground.z))
                    here.edges.update(_edge(x, y, z, side) for side in DELTA)

    def roof(self, x0: int, y0: int, x1: int, y1: int, z: int, *, material: str = 'wood',
             form: str = 'gable', ridge_axis: str | None = 'x', covering: str | None = None,
             also: tuple[tuple[int, int, int, int], ...] = (), openings: tuple[Cell, ...] = (),
             features: tuple[tuple[str, int, int, CardinalDirection], ...] = (),
             gable_finish: str | None = None) -> None:
        """A roof over the inclusive rectangle, joined with the rectangles in `also` into one footprint (an L or a
        T takes a hip), its eave at z: the slabs of `roof_slabs`, the one roof path, set like every other tile of a
        cold build (no events). Openings (hatches), features ((kind, x, y, side): chimneys, dormers) and the gable
        finish are layout data the client draws once the Factory's pieces exist. Pitched forms (gable, hip) are drawn by the client from the roof layout; their
        slabs block like a ceiling and are not walkable."""
        cells = sorted({(x, y) for a0, b0, a1, b1 in ((x0, y0, x1, y1), *also)
                        for x in range(min(a0, a1), max(a0, a1) + 1) for y in range(min(b0, b1), max(b0, b1) + 1)})
        here = self._here()
        for position, surface, cost in roof_slabs(
                cells, eave_z=z, material=Material(material), form=form, openings=openings,
                ridge_axis=None if form == 'flat' else ridge_axis, covering=covering, gable_finish=gable_finish,
                features=tuple(RoofFeature(kind=kind, cell=(x, y), side=side) for kind, x, y, side in features)):
            self.special[position] = (surface, cost)
            if here is not None:
                here.roof_cells.add(position)
        if here is not None:
            here.openings.update((x, y, z) for x, y in openings)

    def quiet_edge(self, x: int, y: int, side: CardinalDirection) -> None:
        """No derived face on this ground edge (e.g. where a stair flight meets the top)."""
        self.quiet.add((x, y, side))

    # Pieces ------------------------------------------------------------
    def _piece(self, label: str, make: Callable[[], Made], *, architecture: bool = False,
               edge: Edge | None = None) -> int:
        """architecture: a wall, door, window, fence, stair or bridge, which joins the open region (a prop or a
        torch never does); edge: the boundary it stands on, which a room around that edge lists too."""
        index = len(self.pieces)
        self.pieces.append((label, make))
        here = self._here()
        if architecture:
            self.architecture.add(index)
            if here is not None:
                here.pieces.append(index)
        if edge is not None:
            self.edges[index] = edge
        return index

    def wall(self, x: int, y: int, z: int, side: CardinalDirection, material: str = 'stone', *,
             outside: str | None = None, inside: str | None = None, base: str | None = None,
             kit: str | None = None, at: int | None = None) -> None:
        """outside/inside: authored.wall_lining.<family> on the face toward side / toward the owner cell;
        base: an optional wall base ('none', 'dark-timber', 'redwood', 'gray-stone', 'pale-stone');
        at: the wall's foot when it stands higher than its floor z (an upper storey's wall over a stairwell)."""
        faces = tuple(FaceAppearance(face=face, appearance=SurfaceAppearance(appearance_key=f'authored.wall_lining.{look}'))
                      for face, look in ((side, outside), (OPPOSITE[side], inside)) if look)
        variant = ItemVisualVariantParameters(face_appearances=faces, wall_base=base) if faces or base else None
        foot = z if at is None else at      # a raised wall stands on (and bounds) the storey at its foot
        label = f'wall_{x}_{y}_{foot}_{side.name.lower()}'
        def make():
            # Linings draw on the solid kit they were made for (e.g. plaster on
            # environment.wall.fantasy_f8); a plain directional wall has none.
            wall = (build_solid_wall(kit, uuid4(), variant=variant) if kit
                    else build_directional_wall(material=MATERIALS[material], variant=variant))
            wall.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=foot)
            return Made(((label, wall.uuid),))
        self._piece(label, make, architecture=True, edge=_edge(x, y, foot, side))

    def door(self, x: int, y: int, z: int, side: CardinalDirection, item: str | None = None, *,
             open: bool = False, swing: str = 'outward', look: str | None = None) -> None:
        """item: an environment.door.* id (authored assembly) or None for the plain directional door.
        swing: 'outward' opens toward the side's neighbour, 'inward' toward the owner cell."""
        label = f'door_{x}_{y}_{z}'
        def make():
            variant = ItemVisualVariantParameters(visual_variant_id=look) if look else None
            door = (build_authored_door(item, is_open=open, swing=DoorSwing(swing), variant=variant) if item
                    else build_directional_door(is_open=open))
            door.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=z)
            return Made(((label, door.uuid),))
        self._piece(label, make, architecture=True, edge=_edge(x, y, z, side))

    def window(self, x: int, y: int, z: int, side: CardinalDirection, family: str = 'environment.window.fantasy_g8') -> None:
        """The window wall and, when its family has one, its insert (`<label>_insert`)."""
        label = f'window_{x}_{y}_{z}_{side.name.lower()}'
        def make():
            assembly = place_window(family, (x, y, z), side)
            insert = () if assembly.insert is None else ((f'{label}_insert', assembly.insert.uuid),)
            return Made(((label, assembly.wall.uuid),) + insert)
        self._piece(label, make, architecture=True, edge=_edge(x, y, z, side))

    def fence(self, x: int, y: int, z: int, side: CardinalDirection, look: str = 'rail') -> None:
        label = f'fence_{x}_{y}_{z}_{side.name.lower()}'
        def make():
            fence = build_wood_fence(variant=ItemVisualVariantParameters(visual_variant_id=look))
            fence.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=z)
            return Made(((label, fence.uuid),))
        self._piece(label, make, architecture=True, edge=_edge(x, y, z, side))

    def room(self, x0: int, y0: int, x1: int, y1: int, z: int, *, material: str = 'stone',
             doors: dict | None = None, windows: dict | None = None, open_sides: tuple = (),
             outside: str | None = None, inside: str | None = None, base: str | None = None,
             kit: str | None = None, region: str | None = None) -> None:
        """Walls on the outer edges of the rectangle at height z. doors/windows map (x, y, side) to
        an item id (None: a plain door / default window); open_sides lists (x, y, side) left open.
        In a building, the room is a room region (id: region, by default '<storey>.room_<x0>_<y0>'): its cells are
        the rectangle's supports at z, its members every boundary piece on its edges, so a wall another room put up
        between them is both rooms'. Another room call with the same region id adds a rectangle (an L-shaped room)."""
        doors, windows = doors or {}, windows or {}
        xs, ys = range(min(x0, x1), max(x0, x1) + 1), range(min(y0, y1), max(y0, y1) + 1)
        edges = [(x, ys[0], SOUTH) for x in xs] + [(x, ys[-1], NORTH) for x in xs] \
            + [(xs[0], y, WEST) for y in ys] + [(xs[-1], y, EAST) for y in ys]
        if region is not None and not self.scope:
            raise ValueError(f'Room region {region} needs a building scope')
        scope = (self._region(region or f'{self.scope[-1]}.room_{xs[0]}_{ys[0]}', 'room') if self.scope
                 else nullcontext())
        with scope:
            here = self._here()
            if here is not None:
                here.cells.update((x, y, z) for x in xs for y in ys)
                here.edges.update(_edge(x, y, z, side) for x, y, side in edges)
            for x, y, side in edges:
                key = (x, y, side)
                if key in open_sides:
                    continue
                if key in doors:
                    item, look = doors[key] if isinstance(doors[key], tuple) else (doors[key], None)
                    self.door(x, y, z, side, item, look=look)
                elif key in windows:
                    self.window(x, y, z, side, *((windows[key],) if windows[key] else ()))
                else:
                    self.wall(x, y, z, side, material, outside=outside, inside=inside, base=base, kit=kit)

    def timber_stairs(self, x: int, y: int, z: int, orientation: CardinalDirection) -> None:
        """A 2-lane timber flight on the floor at z up to z+2 (see static_architecture). Its run cells
        must stay open at z+2. A flight climbing a cliff leans on it: the cliff keeps its derived face behind the
        flight (the lanes are connectors between the landings, not crossings of that edge)."""
        index = len(self.pieces)
        label = f'stairs_{index}'
        def make():
            body = place_timber_stairs((x, y, z), authored_id=f'connector.opus.stairs{index}', orientation=orientation)
            return Made(((label, body.uuid),))
        self._piece(label, make, architecture=True)

    def spiral(self, x: int, y: int, z: int, orientation: CardinalDirection = EAST) -> None:
        """A 2x2 spiral stair: no body, one connector, which the piece returns by its authored id."""
        index = len(self.pieces)
        def make():
            connector = place_spiral_stairs((x, y, z), authored_id=f'connector.opus.spiral{index}', direction='up',
                                            orientation=orientation)
            return Made(connectors=(connector.authored_id,))
        self._piece(f'spiral_{index}', make, architecture=True)

    def bridge(self, x: int, y: int, z: int, orientation: CardinalDirection, material: str = 'timber') -> None:
        """Abutments on the floor at z (local x 0 and 3), a 4x2 deck at z+2. Every bank body is returned
        (`<label>_bank_<n>`); in a region the deck is its floor."""
        rotation = ROTATIONS.index(orientation)
        here = self._here()
        for lx in range(4):
            for ly in range(2):
                dx, dy = _turn((lx, ly), orientation)
                self.special[(x + dx, y + dy, z + 2)] = bridge_deck_surface(material, lx * 2 + ly, rotation)
                if here is not None:
                    here.cells.add((x + dx, y + dy, z + 2))
        label = f'bridge_{x}_{y}'
        def make():
            bodies = place_bridge_abutments((x, y, z), material=material, orientation=orientation)
            return Made(tuple((f'{label}_bank_{bank}', body.uuid) for bank, body in enumerate(bodies)))
        self._piece(label, make, architecture=True)

    def prop(self, item: str, x: int, y: int, z: int, facing: CardinalDirection = NORTH, look: str | None = None) -> None:
        label = f'{item}_{x}_{y}_{z}'
        def make():
            variant = ItemVisualVariantParameters(visual_variant_id=look) if look else None
            prop = build_world_prop(f'environment.furniture.{item}', defer_behaviors=True, variant=variant)
            prop.place_on_grid((x, y, z), orientation=facing)
            return Made(((label, prop.uuid),))
        self._piece(label, make)

    def torch(self, x: int, y: int, z: int) -> None:
        label = f'torch_{x}_{y}_{z}'
        def make():
            torch = build_standing_torch()
            torch.place_on_grid((x, y, z))
            return Made(((label, torch.uuid),))
        self._piece(label, make)

    def chest(self, x: int, y: int, z: int, name: str, loot: tuple[str, ...],
              facing: CardinalDirection = NORTH) -> None:
        """A closed storage chest holding one of each authored item in loot (repeat an id for more)."""
        label = f'chest_{x}_{y}_{z}'
        def make():
            chest = build_storage_chest(name, include_loot_all_action=True, is_open=False)
            chest.chest_inventory.source_entity_uuid = chest.uuid
            for item_id in loot:
                chest.chest_inventory.add_item(build_authored_item(item_id, chest.uuid))
            chest.place_on_grid((x, y, z), orientation=facing)
            return Made(((label, chest.uuid),))
        self._piece(label, make)

    # Names -------------------------------------------------------------
    def place(self, name: str, x: int, y: int, z: int, *, flight: bool = False) -> None:
        self.places[name] = (x, y, z)
        if flight:
            self.flight_only.add(name)

    def spawn(self, zone: str, x: int, y: int, z: int) -> None:
        self.spawns.setdefault(zone, []).append((x, y, z))
        self.place(f'{zone}_{len(self.spawns[zone])}', x, y, z)

    def preview(self, zone: str, cells: list[Point]) -> dict[str, list[Point]]:
        """Preview viewers for a zone (the first cell is the zone's own spawn); a cell may not hold another spawn."""
        taken = {cell for other, spawns in self.spawns.items() if other != zone for cell in spawns}
        clash = [cell for cell in cells if cell in taken]
        if clash:
            raise ValueError(f'Preview cells already hold another zone\'s spawn: {clash}')
        self.preview_cells.extend(cells)
        return {zone: list(cells)}

    def deployment(self) -> dict[str, list[Point]]:
        return {zone: list(cells) for zone, cells in self.spawns.items()}

    # Build -------------------------------------------------------------
    def _surface(self, floor: str) -> TileSurface:
        """A base material name ('earth', 'stone', ...), a floor finish key (authored.floor.*), or
        'finish+covering' (e.g. 'authored.floor.red-wood-panelling-0+authored.covering.red_runner')."""
        if '+' in floor:
            finish, covering = floor.split('+', 1)
            return build_floor_surface(finish, covering=covering)
        if floor in FLOOR_FINISHES:
            return build_floor_surface(floor)
        return TileSurface(base_material=MATERIALS[floor])

    def _progressive(self, a: Ground, b: Ground, side: CardinalDirection) -> bool:
        axis = SlopeAxis.NORTH_SOUTH if side in (NORTH, SOUTH) else SlopeAxis.EAST_WEST
        return (a.kind == b.kind and a.kind != ElevationSurfaceKind.ORDINARY
                and abs(a.z - b.z) == 1 and a.axis == axis and b.axis == axis)

    def _rock(self, cell: Cell, base: int) -> set[int]:
        """The solid steps (step s spans s - 1 to s) of one column: from the base up to its ground, less its cavern's
        open steps; none over the void."""
        ground = self.ground.get(cell)
        if ground is None:
            return set()
        solid = set(range(base + 1, ground.z + 1))
        if cell in self.dug:
            z, height = self.dug[cell]
            solid -= set(range(z + 1, z + height + 1))
        return solid

    def _faces(self) -> list[tuple[str, Callable[[], Made]]]:
        faces = []
        # The rock reaches BASE_DEPTH steps under the lowest floor on the ground: the lowest ground or cavern floor.
        base = min((*(cell.z for cell in self.ground.values()), *(z for z, _ in self.dug.values())),
                   default=0) - BASE_DEPTH
        for (x, y), cell in self.ground.items():
            for side, (dx, dy) in DELTA.items():
                below = self.ground.get((x + dx, y + dy))
                low = below.z if below is not None else base
                if below is None and not self.rim:
                    continue
                if (x, y) in self.dug or (x + dx, y + dy) in self.dug:
                    # A cavern on either side: this column's rock facing the other's open steps, in bands stacked
                    # like the rim (no terrace rule: a cavern's walls are underground).
                    if (x, y, side) in self.quiet:
                        continue
                    exposed = sorted(self._rock((x, y), base) - self._rock((x + dx, y + dy), base))
                    bands = [[step - 1, step] for step in exposed[:1]]
                    for step in exposed[1:]:
                        if step == bands[-1][1] + 1:
                            bands[-1][1] = step
                        else:
                            bands.append([step - 1, step])
                    pieces = tuple(piece for lo, hi in bands for piece in _stack(lo, hi))
                    for piece_base, height in pieces:
                        label = f'face_{x}_{y}_{side.name.lower()}_{piece_base}'
                        def make(x=x, y=y, z=cell.z, side=side, piece_base=piece_base, height=height, label=label,
                                 faced=(x + dx, y + dy)):
                            face = build_cliff_face(height_steps=height)
                            face.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=piece_base)
                            return Made(((label, face.uuid),), beside=(faced, piece_base, piece_base + height))
                        faces.append((label, make))
                    continue
                if low >= cell.z or (x, y, side) in self.quiet:
                    continue
                if below is not None and self._progressive(cell, below, side):
                    continue
                drop = cell.z - low
                if below is not None and drop > MAX_CLIFF:
                    raise ValueError(f'cliff at ({x}, {y}) {side.name.lower()} drops {drop} steps: the client has '
                                     f'art up to {MAX_CLIFF}; add a terrace')
                # Over the void, rock down to the base: stacked faces of at most MAX_CLIFF steps, top first.
                pieces = ((low, drop),) if below is not None else _stack(low, cell.z)
                bank = below is not None and cell.face == 'bank' and drop <= 2
                for piece_base, height in pieces:
                    label = f'face_{x}_{y}_{side.name.lower()}_{piece_base}'
                    def make(x=x, y=y, z=cell.z, side=side, piece_base=piece_base, height=height, bank=bank, label=label,
                             faced=(x + dx, y + dy)):
                        face = build_embankment(height_steps=height) if bank else build_cliff_face(height_steps=height)
                        face.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=piece_base)
                        return Made(((label, face.uuid),), beside=(faced, piece_base, piece_base + height))
                    faces.append((label, make))
        return faces

    def build(self, grid) -> tuple[dict[str, Point], dict[str, UUID], tuple[DisplayRegion, ...]]:
        """Set every tile, place every piece (doors last), check reachability. Returns the named places, every
        object by label and the display regions resolved on the built grid."""
        if self.scope:
            raise ValueError(f'Regions still open at build: {self.scope}')
        for (x, y), cell in self.ground.items():
            grid.set_tile(x, y, cell.z, fire_event=False, default_light=self.light, surface=self._surface(cell.floor),
                          elevation_surface_kind=cell.kind, slope_axis=cell.axis)
        for (x, y, z), floor in self.decks.items():
            grid.set_tile(x, y, z, fire_event=False, default_light=self.light, surface=self._surface(floor))
        for (x, y, z), surface in self.special.items():
            if isinstance(surface, tuple):
                roof_surface, cost = surface
                grid.set_tile(x, y, z, fire_event=False, default_light=self.light, surface=roof_surface, name='Roof',
                              walking_cost=cost, flying_cost=cost)
            else:
                grid.set_tile(x, y, z, fire_event=False, default_light=self.light, surface=surface)
        objects: dict[str, UUID] = {}
        made: dict[int, Made] = {}
        beside: dict[Cell, list[tuple[int, int, UUID]]] = {}
        # Doors go in after the reachability check: a closed door is a way through.
        doors = [(index, *piece) for index, piece in enumerate(self.pieces) if piece[0].startswith('door_')]
        rest = [(index, *piece) for index, piece in enumerate(self.pieces) if not piece[0].startswith('door_')]
        def place(pieces):
            for index, label, make in pieces:
                try:
                    result = make()
                except Exception as error:
                    raise ValueError(f'{label}: {error}') from error
                objects.update(result.objects)
                if index is not None:
                    made[index] = result
                if result.beside is not None:
                    column, low, high = result.beside
                    beside.setdefault(column, []).extend((low, high, uuid) for _, uuid in result.objects)
        place([(None, *face) for face in self._faces()] + rest)
        self.check(grid)
        place(doors)
        return dict(self.places), objects, self._regions(grid, made, beside)

    def _regions(self, grid, made: dict[int, Made],
                 beside: dict[Cell, list[tuple[int, int, UUID]]]) -> tuple[DisplayRegion, ...]:
        """Each authored region on the built grid: its candidate cells where a support stands, the objects and
        connectors of its pieces and (a room) of every piece on its edges and its parent's openings within it. A
        parent holds its children. Then a region lists each of the kit's stairs with an end on its supports or
        roof, and the stair's body."""
        order = list(self.regions)
        pieces = {name: set(region.pieces) | {index for index, edge in self.edges.items() if edge in region.edges}
                  for name, region in self.regions.items()}
        cells = {name: {cell for cell in region.cells if grid.has_tile(*cell)} for name, region in self.regions.items()}
        roofs = {name: {cell for cell in region.roof_cells if grid.has_tile(*cell)}
                 for name, region in self.regions.items()}
        # An authored floor cell with no support on the built grid is a hole in that floor (a deck's holes are
        # recorded as it is laid; a well cut through the ground under a room is found here).
        openings = {name: set(region.openings) | {cell for cell in region.cells if not grid.has_tile(*cell)}
                    for name, region in self.regions.items()}
        for name, region in self.regions.items():
            # A room keeps the openings its parent's floors leave inside its rectangles (a stairwell, an atrium).
            if region.kind == 'room' and region.parent is not None:
                openings[name] |= {cell for cell in self.regions[region.parent].openings if cell in region.cells}
        members = {name: {uuid for index in pieces[name] for _, uuid in made[index].objects} for name in order}
        connectors = {name: {authored for index in pieces[name] for authored in made[index].connectors}
                      for name in order}
        def ceiling(x: int, y: int, z: int) -> int | None:
            """The lowest support above z in one column, or its cavern's rock (the top of its open span)."""
            above = [tile.position[2] for tile in grid.supports_at(x, y) if tile.position[2] > z]
            if (x, y) in self.dug:
                floor, height = self.dug[(x, y)]
                above += [floor + height] if floor + height > z else []
            return min(above) if above else None
        # A derived face (a cliff, a bank, a cavern's rock) is a member of each region floor it rises beside: the
        # cell it faces, where its band meets the open space over that floor (up to the column's ceiling, else a
        # storey). A cavern's walls are its rock faces, the rock over a passage's mouth included.
        def rises_beside(low: int, high: int, x: int, y: int, z: int) -> bool:
            over = ceiling(x, y, z)
            return high > z and low < (over if over is not None else z + STOREY)
        for name in order:
            members[name] |= {uuid for x, y, z in cells[name] for low, high, uuid in beside.get((x, y), ())
                              if rises_beside(low, high, x, y, z)}
        for name in reversed(order):
            parent = self.regions[name].parent
            if parent is not None:
                cells[parent] |= cells[name]
                roofs[parent] |= roofs[name]
                openings[parent] |= openings[name]
                members[parent] |= members[name]
                connectors[parent] |= connectors[name]
        # A room's cover: its building's roof slabs over its footprint, above its floor. A roof spanning several
        # rooms is listed by each (partial membership), so a selected room's covering can be cut alone.
        def building_of(name: str) -> str:
            while self.regions[name].kind != 'building':
                name = self.regions[name].parent
            return name
        # A room's or storey's footprint is its authored area, its stairwells and holes included (no floor tile
        # stands there, a roof may); its floor the lowest support it holds.
        def footprint(name: str) -> set[tuple[int, int]]:
            return ({cell[:2] for cell in self.regions[name].cells} | {cell[:2] for cell in cells[name]}
                    | {cell[:2] for cell in openings[name]})
        covers = {}
        for name in order:
            if self.regions[name].kind == 'room' and cells[name]:
                area, floor = footprint(name), min(z for _, _, z in cells[name])
                covers[name] = {cell for cell in roofs[building_of(name)] if cell[:2] in area and cell[2] > floor}

        # A room's or storey's top: its ceiling, the lowest support (or cavern rock) above its floor anywhere over its
        # footprint (the next floor, or the roof of a tall room); open sky keeps one storey.
        def top(name: str, floor: int) -> int:
            above = [over for x, y in footprint(name) if (over := ceiling(x, y, floor)) is not None]
            return min(above) if above else floor + STOREY
        # The kit's stairs: an ownerless one by the id its piece returned, an owned one by its body.
        architecture = {uuid for index in self.architecture for _, uuid in made[index].objects}
        returned = {authored for result in made.values() for authored in result.connectors}
        stairs = [connector for connector in grid.get_all_connectors()
                  if connector.authored_id in returned or connector.owner_uuid in architecture]
        # The ground over a cavern is its cover, not a surface it stands on (it is the street's or the belfry's
        # floor): it neither places the region nor brings it the stairs standing there.
        ground_over = {(x, y, self.ground[(x, y)].z) for x, y in self.dug if (x, y) in self.ground}
        standing = {name: cells[name] | (roofs[name] - ground_over) for name in order}
        tops: dict[str, int] = {}
        for name in reversed(order):        # children first: a storey or building reaches at least its rooms' tops
            if not standing[name]:
                raise ValueError(f'Region {name} has no support or roof on the grid')
            own = (top(name, max(z for _, _, z in cells[name])) if self.regions[name].kind != 'building' and cells[name]
                   else max(z for _, _, z in standing[name]) + STOREY)
            tops[name] = max([own, *(tops[child] for child in order if self.regions[child].parent == name)])
        regions = []
        for name in order:
            region = self.regions[name]
            for connector in stairs:
                if (connector.authored_id in connectors[name]
                        or any(end.position in standing[name] for end in connector.endpoints)):
                    connectors[name].add(connector.authored_id)
                    if connector.owner_uuid is not None:
                        members[name].add(connector.owner_uuid)
            regions.append(DisplayRegion(
                region_id=name, kind=region.kind, parent_id=region.parent, cells=tuple(cells[name]),
                base_height_steps=min(z for _, _, z in standing[name]), top_height_steps=tops[name],
                members=tuple(members[name]), roof_cells=tuple(roofs[name] | covers.get(name, set())),
                openings=tuple(openings[name]),
                connectors=tuple(connectors[name])))
        return checked_regions(regions)

    def check(self, grid) -> None:
        start = self.spawns[self.start_zone][0]
        lost = [name for name, point in self.places.items()
                if name not in self.flight_only and point != start and grid.get_path(start, point) is None]
        if lost:
            raise ValueError('Not reachable on foot from the first spawn: ' + ', '.join(sorted(lost)))
        floorless = [cell for cell in self.preview_cells if not grid.has_tile(*cell)]
        if floorless:
            raise ValueError(f'Preview cells without a floor: {floorless}')
