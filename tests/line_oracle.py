"""Scalar reference for the one line rule: sample to sample, crossings derived from the endpoints.

Test-only (sight core design S0). A `Scene` is a world as data: `build` makes a map from it through the
public authoring calls, and `scene_of_map` reads one from a built map through public queries (supports,
objects at each support, their placements and their own blocking). The oracle reads only the scene; it
never reads the route table, the transit words or any band selection of the engine kernels.

The rule:
- Each endpoint is sampled at its support Z + 6/5 steps (6 ft). A step is one 5-ft band.
- A cell boundary crossed at fraction f is tested in band floor(s + (t - s) * f).
- A blocking centre stops the line when the line leaves that cell (never the origin's, never the
  target's), tested at the band where the line passes the cell's centre, clamped to the cell.
- An exact corner passes if either bridge (leg, bridge cell, leg) is open.
- A floor (support) at height H stops the line where the line crosses H over that cell; glass
  floors do not stop sight.
- A missing cell at Z 0 is solid ground from band 0 up to the next support above it (at most 2
  bands); missing cells above ground are air. Supports below Z 0 are refused: trench Z is an open
  question for the human.
"""

from dataclasses import dataclass, field
from fractions import Fraction
import math
from typing import Dict, FrozenSet, Iterable, Set, Tuple
from uuid import uuid4

from dnd.blocks.base_item import WorldItem
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import GridMap, get_map
from dnd.core.view import CARDINAL_DIRECTIONS, CARDINAL_STEPS
from dnd.types.materials import Material, TileSurface, support_surface_opaque
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from dnd.types.world_placement import (
    BoundaryStructure, BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec,
)
from dnd.world_authoring import set_world_tile

SAMPLE = Fraction(6, 5)
Cell = Tuple[int, int]
Position = Tuple[int, int, int]
CHANNELS = (WorldEdgeChannel.OPTICAL, WorldEdgeChannel.PROPAGATION)


@dataclass(frozen=True)
class Prop:
    """A centre owner blocking `channels` in bands [base, top) except `gaps` (cut openings)."""
    anchor: Position
    base: int
    top: int
    channels: Tuple[WorldEdgeChannel, ...] = CHANNELS
    gaps: FrozenSet[int] = frozenset()


@dataclass(frozen=True)
class Edge:
    """A boundary owner on one side of its anchor, blocking `channels` in bands [base, top) except `gaps`."""
    anchor: Position
    side: CardinalDirection
    base: int
    top: int
    channels: Tuple[WorldEdgeChannel, ...] = CHANNELS
    gaps: FrozenSet[int] = frozenset()


@dataclass(frozen=True)
class Scene:
    floors: FrozenSet[Position]                # every support
    walls: FrozenSet[Position] = frozenset()   # supports that are wall tiles: a full storey, both channels
    glass: FrozenSet[Position] = frozenset()   # supports with a glass surface
    props: Tuple[Prop, ...] = ()
    edges: Tuple[Edge, ...] = ()


def build(scene: Scene) -> None:
    """Author the scene on the current (freshly reset) map."""
    grid = get_map()
    for x, y, z in sorted(scene.floors - scene.glass):
        wall = (x, y, z) in scene.walls
        grid.create_rectangle(x, y, 1, 1, z=z, blocks_optics=wall, blocks_propagation=wall)
    for position in sorted(scene.glass):
        set_world_tile(position, author_uuid=uuid4(), surface=TileSurface(base_material=Material.GLASS))
    for prop in scene.props:
        WorldItem(source_entity_uuid=uuid4(), item_id="test.line.prop", name="Prop",
                  blocks_optics_field=WorldEdgeChannel.OPTICAL in prop.channels,
                  blocks_propagation_field=WorldEdgeChannel.PROPAGATION in prop.channels,
                  world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=True,
                                                          vertical_extent_steps=prop.top - prop.base),
                  ).place_on_grid(prop.anchor, base_height_steps=prop.base)
    for edge in scene.edges:
        WorldItem(source_entity_uuid=uuid4(), item_id="test.line.edge", name="Edge",
                  boundary_structure=BoundaryStructure(structure=BoundaryStructureKind.WALL, material=Material.STONE,
                                                       blocked_channels=edge.channels),
                  world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY, occupies_bands=True,
                                                          vertical_extent_steps=edge.top - edge.base),
                  ).place_on_grid(edge.anchor, boundary_direction=edge.side, base_height_steps=edge.base)


def scene_of_map(grid: GridMap) -> Scene:
    """The scene of a built map, from public queries: every support, and every object placed on one."""
    floors, walls, glass, props, edges, seen = set(), set(), set(), [], [], set()
    for z, layer in grid.cell_exists.items():
        for i, j in zip(*layer.values.nonzero()):
            position = (layer.x0 + int(i), layer.y0 + int(j), z)
            tile = grid.get_tile(*position)
            if tile is None:
                continue
            floors.add(position)
            if tile.blocks_optics_at_center() or tile.blocks_propagation():
                walls.add(position)
            if not support_surface_opaque(tile.surface):
                glass.add(position)
            seen.update(grid.get_objects_at(position))
    for uuid in sorted(seen, key=str):
        placement, provider = grid.get_object_placement(uuid), BaseBlock.get(uuid)
        if placement is None or provider is None:
            continue
        boundary = placement.kind is WorldPlacementKind.BOUNDARY
        structure = provider.get_boundary_structure() if boundary else None
        if boundary:
            channels = tuple(c for c in CHANNELS if structure is not None and c in structure.blocked_channels)
        else:
            channels = tuple(c for c, blocks in zip(CHANNELS, (provider.blocks_optics_at_center(),
                                                                provider.blocks_propagation())) if blocks)
        if not channels:
            continue
        for position in placement.positions:
            base, top = placement.base_height_steps, placement.top_height_steps
            gaps = frozenset(range(base, top)) - set(placement.band_heights(position))
            if boundary and placement.boundary_direction is not None:
                edges.append(Edge(position, placement.boundary_direction, base, top, channels, gaps))
            elif not boundary:
                props.append(Prop(position, base, top, channels, gaps))
    return Scene(frozenset(floors), walls=frozenset(walls), glass=frozenset(glass), props=tuple(props), edges=tuple(edges))


@dataclass
class Owners:
    """The scene's blockers for one channel, by occupied band."""
    supports: Dict[Cell, Set[int]] = field(default_factory=dict)          # XY -> support Z values
    slabs: Dict[int, Set[Cell]] = field(default_factory=dict)             # height -> XY of floors that stop the channel
    centres: Dict[Cell, Set[int]] = field(default_factory=dict)           # XY -> blocking bands
    edges: Dict[FrozenSet[Cell], Set[int]] = field(default_factory=dict)  # unordered edge -> blocking bands


def owners(scene: Scene, channel: WorldEdgeChannel) -> Owners:
    if any(z < 0 for _, _, z in scene.floors):
        raise ValueError("supports below Z 0 wait for the human's trench Z decision")
    result = Owners()
    for x, y, z in scene.floors:
        result.supports.setdefault((x, y), set()).add(z)
        if channel is WorldEdgeChannel.PROPAGATION or (x, y, z) not in scene.glass:
            result.slabs.setdefault(z, set()).add((x, y))
    for x, y, z in scene.walls:
        result.centres.setdefault((x, y), set()).update((z, z + 1))
    for prop in scene.props:
        if channel in prop.channels:
            x, y, _ = prop.anchor
            result.centres.setdefault((x, y), set()).update(set(range(prop.base, prop.top)) - prop.gaps)
    for edge in scene.edges:
        if channel in edge.channels:
            x, y, _ = edge.anchor
            dx, dy = CARDINAL_STEPS[CARDINAL_DIRECTIONS.index(edge.side)]
            result.edges.setdefault(frozenset(((x, y), (x + dx, y + dy))), set()).update(
                set(range(edge.base, edge.top)) - edge.gaps)
    return result


def _ground_void(o: Owners, cell: Cell, band: int) -> bool:
    supports = o.supports.get(cell, set())
    if 0 in supports:
        return False
    above = [z for z in supports if z > 0]
    return band < min(min(above) if above else 2, 2)


def _stops(o: Owners, cell: Cell, band: int) -> bool:
    return band in o.centres.get(cell, ()) or _ground_void(o, cell, band)


def _edge(o: Owners, a: Cell, b: Cell, band: int) -> bool:
    return band in o.edges.get(frozenset((a, b)), ())


def _band(s: Fraction, t: Fraction, f: Fraction) -> int:
    return math.floor(s + (t - s) * f)


def _cells_at(coordinate: Fraction) -> Tuple[int, ...]:
    """The cell or cells (on a seam, both) containing a coordinate; cell i spans [i-1/2, i+1/2]."""
    shifted = coordinate + Fraction(1, 2)
    if shifted.denominator == 1:
        return (int(shifted) - 1, int(shifted))
    return (math.floor(shifted),)


def line_clear(o: Owners, origin: Position, target: Position) -> bool:
    """Whether the line from origin's sample to target's sample is clear."""
    if origin == target:
        return True
    (ox, oy, oz), (tx, ty, tz) = origin, target
    s, t = oz + SAMPLE, tz + SAMPLE
    dx, dy = tx - ox, ty - oy
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    crossings: Dict[Fraction, Set[str]] = {}
    for k in range(1, abs(dx) + 1):
        crossings.setdefault(Fraction(2 * k - 1, 2 * abs(dx)), set()).add("x")
    for k in range(1, abs(dy) + 1):
        crossings.setdefault(Fraction(2 * k - 1, 2 * abs(dy)), set()).add("y")
    length2 = dx * dx + dy * dy
    cell, entered = (ox, oy), Fraction(0)
    for f in sorted(crossings):
        if cell != (ox, oy):
            centre = Fraction((cell[0] - ox) * dx + (cell[1] - oy) * dy, length2)
            if _stops(o, cell, _band(s, t, min(max(centre, entered), f))):
                return False
        band = _band(s, t, f)
        if crossings[f] == {"x", "y"}:
            bx, by = (cell[0] + sx, cell[1]), (cell[0], cell[1] + sy)
            nxt = (cell[0] + sx, cell[1] + sy)
            through_x = _edge(o, cell, bx, band) or _stops(o, bx, band) or _edge(o, bx, nxt, band)
            through_y = _edge(o, cell, by, band) or _stops(o, by, band) or _edge(o, by, nxt, band)
            if through_x and through_y:
                return False
        else:
            nxt = (cell[0] + sx, cell[1]) if "x" in crossings[f] else (cell[0], cell[1] + sy)
            if _edge(o, cell, nxt, band):
                return False
        cell, entered = nxt, f
    if s != t:
        low, high = min(s, t), max(s, t)
        for height, cells in o.slabs.items():
            if not low < height <= high:
                continue
            f = (height - s) / (t - s)
            px, py = ox + f * dx, oy + f * dy
            if any((cx, cy) in cells for cx in _cells_at(px) for cy in _cells_at(py)):
                return False
    return True


def field_of(o: Owners, origin: Position, targets: Iterable[Position]) -> Set[Position]:
    return {target for target in targets if line_clear(o, origin, target)}
