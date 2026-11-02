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

Native directions: NORTH is +y, EAST is +x. Heights are in 5 ft steps; a
storey is 2 steps.
"""
from collections.abc import Callable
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
from dnd.types.materials import Material, SurfaceAppearance, TileSurface
from dnd.types.surface_appearance import FaceAppearance
from dnd.core.item_types import DoorSwing
from dnd.types.world import CardinalDirection, LightLevel

NORTH, SOUTH, EAST, WEST = (CardinalDirection.NORTH, CardinalDirection.SOUTH,
                            CardinalDirection.EAST, CardinalDirection.WEST)
DELTA = {NORTH: (0, 1), SOUTH: (0, -1), EAST: (1, 0), WEST: (-1, 0)}
OPPOSITE = {NORTH: SOUTH, SOUTH: NORTH, EAST: WEST, WEST: EAST}
ROTATIONS = (EAST, NORTH, WEST, SOUTH)
MAX_CLIFF = 4   # the tallest cliff column with client art; taller faces draw only the shared 2 steps
# The map stands on rock: every ground edge over the void is faced down to this many steps under the lowest ground
# (the human: no "suspended world"; physical support on every side, straight and tall is fine).
BASE_DEPTH = 2
MATERIALS = {'earth': Material.EARTH, 'stone': Material.STONE, 'wood': Material.WOOD, 'sand': Material.SAND,
             'water': Material.WATER, 'vegetation': Material.VEGETATION, 'metal': Material.METAL,
             'ice': Material.ICE, 'bone': Material.BONE}

Cell = tuple[int, int]
Point = tuple[int, int, int]


def _stack(low: int, top: int) -> tuple[tuple[int, int], ...]:
    """(base, height) faces of at most MAX_CLIFF steps from top down to low, top first."""
    return tuple((max(low, step - MAX_CLIFF), step - max(low, step - MAX_CLIFF)) for step in range(top, low, -MAX_CLIFF))


def _turn(local: Cell, orientation: CardinalDirection) -> Cell:
    """static_architecture's local offset rotation: EAST keeps (x, y)."""
    x, y = local
    return {EAST: (x, y), NORTH: (-y, x), WEST: (-x, -y), SOUTH: (y, -x)}[orientation]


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
        self.pieces: list[tuple[str, Callable[[], object]]] = []
        self.places: dict[str, Point] = {}
        self.flight_only: set[str] = set()
        self.spawns: dict[str, list[Point]] = {}
        self.preview_cells: list[Point] = []

    # Ground and floors -------------------------------------------------
    def fill(self, x0: int, y0: int, x1: int, y1: int, z: int, floor: str = 'earth', face: str = 'cliff') -> None:
        """Ground over the inclusive rectangle at height z."""
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                self.ground[(x, y)] = Ground(z, floor, face)

    def floor(self, x0: int, y0: int, x1: int, y1: int, floor: str) -> None:
        """Repaint existing ground (keeps heights and faces)."""
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                self.ground[(x, y)].floor = floor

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
             holes: tuple[Cell, ...] = ()) -> None:
        """A raised floor over the inclusive rectangle (storey, balcony, roof)."""
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                if (x, y) not in holes:
                    self.decks[(x, y, z)] = floor

    def dig(self, x0: int, y0: int, x1: int, y1: int, z: int, floor: str = 'stone', *, height: int = 2) -> None:
        """A cavern under the ground over the inclusive rectangle: a floor at z, open up to z + height (at most the
        ground, which stays its roof). One cavern per column; decks may stand inside it (stair landings)."""
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                ground = self.ground.get((x, y))
                if ground is None or z + height > ground.z or (x, y) in self.dug:
                    raise ValueError(f'dig at ({x}, {y}): needs undug ground at least {z + height} high')
                self.dug[(x, y)] = (z, height)
                self.decks[(x, y, z)] = floor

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
        for position, surface, cost in roof_slabs(
                cells, eave_z=z, material=Material(material), form=form, openings=openings,
                ridge_axis=None if form == 'flat' else ridge_axis, covering=covering, gable_finish=gable_finish,
                features=tuple(RoofFeature(kind=kind, cell=(x, y), side=side) for kind, x, y, side in features)):
            self.special[position] = (surface, cost)

    def quiet_edge(self, x: int, y: int, side: CardinalDirection) -> None:
        """No derived face on this ground edge (e.g. where a stair flight meets the top)."""
        self.quiet.add((x, y, side))

    # Pieces ------------------------------------------------------------
    def _piece(self, label: str, make: Callable[[], object]) -> None:
        self.pieces.append((label, make))

    def wall(self, x: int, y: int, z: int, side: CardinalDirection, material: str = 'stone', *,
             outside: str | None = None, inside: str | None = None, base: str | None = None,
             kit: str | None = None, at: int | None = None) -> None:
        """outside/inside: authored.wall_lining.<family> on the face toward side / toward the owner cell;
        base: an optional wall base ('none', 'dark-timber', 'redwood', 'gray-stone', 'pale-stone');
        at: the wall's foot when it stands higher than its floor z (an upper storey's wall over a stairwell)."""
        faces = tuple(FaceAppearance(face=face, appearance=SurfaceAppearance(appearance_key=f'authored.wall_lining.{look}'))
                      for face, look in ((side, outside), (OPPOSITE[side], inside)) if look)
        variant = ItemVisualVariantParameters(face_appearances=faces, wall_base=base) if faces or base else None
        def make():
            # Linings draw on the solid kit they were made for (e.g. plaster on
            # environment.wall.fantasy_f8); a plain directional wall has none.
            wall = (build_solid_wall(kit, uuid4(), variant=variant) if kit
                    else build_directional_wall(material=MATERIALS[material], variant=variant))
            wall.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=z if at is None else at)
            return wall.uuid
        self._piece(f'wall_{x}_{y}_{z if at is None else at}_{side.name.lower()}', make)

    def door(self, x: int, y: int, z: int, side: CardinalDirection, item: str | None = None, *,
             open: bool = False, swing: str = 'outward', look: str | None = None) -> None:
        """item: an environment.door.* id (authored assembly) or None for the plain directional door.
        swing: 'outward' opens toward the side's neighbour, 'inward' toward the owner cell."""
        def make():
            variant = ItemVisualVariantParameters(visual_variant_id=look) if look else None
            door = (build_authored_door(item, is_open=open, swing=DoorSwing(swing), variant=variant) if item
                    else build_directional_door(is_open=open))
            door.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=z)
            return door.uuid
        self._piece(f'door_{x}_{y}_{z}', make)

    def window(self, x: int, y: int, z: int, side: CardinalDirection, family: str = 'environment.window.fantasy_g8') -> None:
        def make():
            return place_window(family, (x, y, z), side).wall.uuid
        self._piece(f'window_{x}_{y}_{z}_{side.name.lower()}', make)

    def fence(self, x: int, y: int, z: int, side: CardinalDirection, look: str = 'rail') -> None:
        def make():
            fence = build_wood_fence(variant=ItemVisualVariantParameters(visual_variant_id=look))
            fence.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=z)
            return fence.uuid
        self._piece(f'fence_{x}_{y}_{z}_{side.name.lower()}', make)

    def room(self, x0: int, y0: int, x1: int, y1: int, z: int, *, material: str = 'stone',
             doors: dict | None = None, windows: dict | None = None, open_sides: tuple = (),
             outside: str | None = None, inside: str | None = None, base: str | None = None,
             kit: str | None = None) -> None:
        """Walls on the outer edges of the rectangle at height z. doors/windows map (x, y, side) to
        an item id (None: a plain door / default window); open_sides lists (x, y, side) left open."""
        doors, windows = doors or {}, windows or {}
        xs, ys = range(min(x0, x1), max(x0, x1) + 1), range(min(y0, y1), max(y0, y1) + 1)
        edges = [(x, ys[0], SOUTH) for x in xs] + [(x, ys[-1], NORTH) for x in xs] \
            + [(xs[0], y, WEST) for y in ys] + [(xs[-1], y, EAST) for y in ys]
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
        def make():
            return place_timber_stairs((x, y, z), authored_id=f'connector.opus.stairs{index}', orientation=orientation).uuid
        self._piece(f'stairs_{index}', make)

    def spiral(self, x: int, y: int, z: int, orientation: CardinalDirection = EAST) -> None:
        index = len(self.pieces)
        def make():
            place_spiral_stairs((x, y, z), authored_id=f'connector.opus.spiral{index}', direction='up',
                                orientation=orientation)
            return None
        self._piece(f'spiral_{index}', make)

    def bridge(self, x: int, y: int, z: int, orientation: CardinalDirection, material: str = 'timber') -> None:
        """Abutments on the floor at z (local x 0 and 3), a 4x2 deck at z+2."""
        rotation = ROTATIONS.index(orientation)
        for lx in range(4):
            for ly in range(2):
                dx, dy = _turn((lx, ly), orientation)
                self.special[(x + dx, y + dy, z + 2)] = bridge_deck_surface(material, lx * 2 + ly, rotation)
        def make():
            bodies = place_bridge_abutments((x, y, z), material=material, orientation=orientation)
            return bodies[0].uuid
        self._piece(f'bridge_{x}_{y}', make)

    def prop(self, item: str, x: int, y: int, z: int, facing: CardinalDirection = NORTH, look: str | None = None) -> None:
        def make():
            variant = ItemVisualVariantParameters(visual_variant_id=look) if look else None
            prop = build_world_prop(f'environment.furniture.{item}', defer_behaviors=True, variant=variant)
            prop.place_on_grid((x, y, z), orientation=facing)
            return prop.uuid
        self._piece(f'{item}_{x}_{y}_{z}', make)

    def torch(self, x: int, y: int, z: int) -> None:
        def make():
            torch = build_standing_torch()
            torch.place_on_grid((x, y, z))
            return torch.uuid
        self._piece(f'torch_{x}_{y}_{z}', make)

    def chest(self, x: int, y: int, z: int, name: str, loot: tuple[str, ...],
              facing: CardinalDirection = NORTH) -> None:
        """A closed storage chest holding one of each authored item in loot (repeat an id for more)."""
        def make():
            chest = build_storage_chest(name, include_loot_all_action=True, is_open=False)
            chest.chest_inventory.source_entity_uuid = chest.uuid
            for item_id in loot:
                chest.chest_inventory.add_item(build_authored_item(item_id, chest.uuid))
            chest.place_on_grid((x, y, z), orientation=facing)
            return chest.uuid
        self._piece(f'chest_{x}_{y}_{z}', make)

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

    def _faces(self) -> list[tuple[str, Callable[[], object]]]:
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
                        def make(x=x, y=y, z=cell.z, side=side, piece_base=piece_base, height=height):
                            face = build_cliff_face(height_steps=height)
                            face.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=piece_base)
                            return face.uuid
                        faces.append((f'face_{x}_{y}_{side.name.lower()}_{piece_base}', make))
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
                    def make(x=x, y=y, z=cell.z, side=side, piece_base=piece_base, height=height, bank=bank):
                        face = build_embankment(height_steps=height) if bank else build_cliff_face(height_steps=height)
                        face.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=piece_base)
                        return face.uuid
                    faces.append((f'face_{x}_{y}_{side.name.lower()}_{piece_base}', make))
        return faces

    def build(self, grid) -> tuple[dict[str, Point], dict[str, UUID]]:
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
        # Doors go in after the reachability check: a closed door is a way through.
        doors = [piece for piece in self.pieces if piece[0].startswith('door_')]
        rest = [piece for piece in self.pieces if not piece[0].startswith('door_')]
        def place(pieces):
            for label, make in pieces:
                try:
                    made = make()
                except Exception as error:
                    raise ValueError(f'{label}: {error}') from error
                if made is not None:
                    objects[label] = made
        place(self._faces() + rest)
        self.check(grid)
        place(doors)
        return dict(self.places), objects

    def check(self, grid) -> None:
        start = self.spawns[self.start_zone][0]
        lost = [name for name, point in self.places.items()
                if name not in self.flight_only and point != start and grid.get_path(start, point) is None]
        if lost:
            raise ValueError('Not reachable on foot from the first spawn: ' + ', '.join(sorted(lost)))
        floorless = [cell for cell in self.preview_cells if not grid.has_tile(*cell)]
        if floorless:
            raise ValueError(f'Preview cells without a floor: {floorless}')
