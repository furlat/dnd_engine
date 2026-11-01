"""Opus map kit: a battlefield written as ground heights plus raised floors.

Ground is one support per column with a height. Where ground stands above its
neighbour (or the map rim) the kit places the face itself: earth banks for a
1-2 step rise of 'bank' ground, 2-step cliff faces stacked for anything else,
a 1-step bank for an odd remainder. Raised floors (storeys, balconies, roofs,
bridge decks) are decks and get no derived faces. Pieces (walls, doors,
windows, fences, stairs, bridges, props, lights) are placed after every tile.
build() then checks that every named place is reachable on foot from the
first spawn, and raises with the unreachable names.

Native directions: NORTH is +y, EAST is +x. Heights are in 5 ft steps; a
storey is 2 steps.
"""
from collections.abc import Callable
from uuid import UUID

from dnd.content.items.environment_item_builders import (
    build_authored_door, build_cliff_face, build_directional_door, build_directional_wall, build_embankment,
    build_hearth_fire, build_standing_torch, build_wood_fence)
from dnd.content.items.static_architecture import (
    bridge_deck_surface, place_bridge_abutments, place_spiral_stairs, place_timber_stairs)
from dnd.content.items.window_builders import place_window
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import Material, TileSurface
from dnd.types.world import CardinalDirection, LightLevel

NORTH, SOUTH, EAST, WEST = (CardinalDirection.NORTH, CardinalDirection.SOUTH,
                            CardinalDirection.EAST, CardinalDirection.WEST)
DELTA = {NORTH: (0, 1), SOUTH: (0, -1), EAST: (1, 0), WEST: (-1, 0)}
OPPOSITE = {NORTH: SOUTH, SOUTH: NORTH, EAST: WEST, WEST: EAST}
ROTATIONS = (EAST, NORTH, WEST, SOUTH)
MATERIALS = {'earth': Material.EARTH, 'stone': Material.STONE, 'wood': Material.WOOD, 'sand': Material.SAND,
             'water': Material.WATER, 'vegetation': Material.VEGETATION, 'metal': Material.METAL,
             'ice': Material.ICE, 'bone': Material.BONE}

Cell = tuple[int, int]
Point = tuple[int, int, int]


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
    def __init__(self, width: int, height: int, *, light: LightLevel = LightLevel.BRIGHT_LIGHT):
        self.width, self.height, self.light = width, height, light
        self.ground: dict[Cell, Ground] = {}
        self.decks: dict[Point, str] = {}
        self.special: dict[Point, TileSurface] = {}
        self.quiet: set[tuple[int, int, CardinalDirection]] = set()
        self.pieces: list[tuple[str, Callable[[], object]]] = []
        self.places: dict[str, Point] = {}
        self.flight_only: set[str] = set()
        self.spawns: dict[str, list[Point]] = {}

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

    def quiet_edge(self, x: int, y: int, side: CardinalDirection) -> None:
        """No derived face on this ground edge (e.g. where a stair flight meets the top)."""
        self.quiet.add((x, y, side))

    # Pieces ------------------------------------------------------------
    def _piece(self, label: str, make: Callable[[], object]) -> None:
        self.pieces.append((label, make))

    def wall(self, x: int, y: int, z: int, side: CardinalDirection, material: str = 'stone') -> None:
        def make():
            wall = build_directional_wall(material=MATERIALS[material])
            wall.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=z)
            return wall.uuid
        self._piece(f'wall_{x}_{y}_{z}_{side.name.lower()}', make)

    def door(self, x: int, y: int, z: int, side: CardinalDirection, item: str | None = None, *,
             open: bool = False) -> None:
        def make():
            door = build_authored_door(item, is_open=open) if item else build_directional_door(is_open=open)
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
             doors: dict | None = None, windows: dict | None = None, open_sides: tuple = ()) -> None:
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
                self.door(x, y, z, side, doors[key])
            elif key in windows:
                self.window(x, y, z, side, *((windows[key],) if windows[key] else ()))
            else:
                self.wall(x, y, z, side, material)

    def timber_stairs(self, x: int, y: int, z: int, orientation: CardinalDirection) -> None:
        """A 2-lane timber flight on the floor at z up to z+2 (see static_architecture). Its run cells
        must stay open at z+2; the edge from its top step to the upper landing gets no derived face."""
        for lane in range(2):
            top = _turn((lane, 0), orientation)
            landing = _turn((lane, -1), orientation)
            side = next(d for d, delta in DELTA.items() if delta == (top[0] - landing[0], top[1] - landing[1]))
            self.quiet_edge(x + landing[0], y + landing[1], side)
        index = len(self.pieces)
        def make():
            return place_timber_stairs((x, y, z), authored_id=f'connector.opus.stairs{index}', orientation=orientation).uuid
        self._piece(f'stairs_{index}', make)

    def spiral(self, x: int, y: int, z: int, orientation: CardinalDirection = EAST, cost: int = 20) -> None:
        index = len(self.pieces)
        def make():
            place_spiral_stairs((x, y, z), authored_id=f'connector.opus.spiral{index}', direction='up',
                                movement_cost_feet=cost, orientation=orientation)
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

    # Names -------------------------------------------------------------
    def place(self, name: str, x: int, y: int, z: int, *, flight: bool = False) -> None:
        self.places[name] = (x, y, z)
        if flight:
            self.flight_only.add(name)

    def spawn(self, zone: str, x: int, y: int, z: int) -> None:
        self.spawns.setdefault(zone, []).append((x, y, z))
        self.place(f'{zone}_{len(self.spawns[zone])}', x, y, z)

    def deployment(self) -> dict[str, list[Point]]:
        return {zone: list(cells) for zone, cells in self.spawns.items()}

    # Build -------------------------------------------------------------
    def _surface(self, floor: str) -> TileSurface:
        return TileSurface(base_material=MATERIALS[floor])

    def _progressive(self, a: Ground, b: Ground, side: CardinalDirection) -> bool:
        axis = SlopeAxis.NORTH_SOUTH if side in (NORTH, SOUTH) else SlopeAxis.EAST_WEST
        return (a.kind == b.kind and a.kind != ElevationSurfaceKind.ORDINARY
                and abs(a.z - b.z) == 1 and a.axis == axis and b.axis == axis)

    def _faces(self) -> list[tuple[str, Callable[[], object]]]:
        faces = []
        for (x, y), cell in self.ground.items():
            for side, (dx, dy) in DELTA.items():
                below = self.ground.get((x + dx, y + dy))
                low = below.z if below is not None else 0
                if low >= cell.z or (x, y, side) in self.quiet:
                    continue
                if below is not None and self._progressive(cell, below, side):
                    continue
                drop = cell.z - low
                heights = [drop] if cell.face == 'bank' and drop <= 2 else [2] * (drop // 2) + [1] * (drop % 2)
                base = low
                for height in heights:
                    def make(x=x, y=y, z=cell.z, side=side, base=base, height=height):
                        face = build_cliff_face() if height == 2 and cell.face != 'bank' else build_embankment(height_steps=height)
                        face.place_on_grid((x, y, z), boundary_direction=side, base_height_steps=base)
                        return face.uuid
                    faces.append((f'face_{x}_{y}_{side.name.lower()}_{base}', make))
                    base += height
        return faces

    def build(self, grid) -> tuple[dict[str, Point], dict[str, UUID]]:
        for (x, y), cell in self.ground.items():
            grid.set_tile(x, y, cell.z, fire_event=False, default_light=self.light, surface=self._surface(cell.floor),
                          elevation_surface_kind=cell.kind, slope_axis=cell.axis)
        for (x, y, z), floor in self.decks.items():
            grid.set_tile(x, y, z, fire_event=False, default_light=self.light, surface=self._surface(floor))
        for (x, y, z), surface in self.special.items():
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
        start = self.spawns['survey'][0]
        lost = [name for name, point in self.places.items()
                if name not in self.flight_only and point != start and grid.get_path(start, point) is None]
        if lost:
            raise ValueError('Not reachable on foot from the first spawn: ' + ', '.join(sorted(lost)))
