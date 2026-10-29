"""Finite terrain selections on explicitly addressed supports, without fluids."""

from dnd.types.position import WorldPosition
from typing import Literal
from uuid import UUID, uuid4

from dnd.content.items.static_architecture import _offset
from dnd.core.gridmap import get_map
from dnd.types.materials import Material, SurfaceAppearance, SurfaceDecoration, TileSurface
from dnd.types.world import CardinalDirection
from dnd.world_authoring import set_world_tile, set_world_tile_elevation


def river_surface(position: WorldPosition, *,
                  quarter_turns: Literal[0, 1, 2, 3] = 0, author_uuid: UUID | None = None):
    """One swimming support. The source points -X; no current or deeper floor."""
    return set_world_tile(position, author_uuid=author_uuid or uuid4(), name="River surface",
        walking_cost=0, swimming_cost=1,
        surface=TileSurface(base_material=Material.WATER, appearance=SurfaceAppearance(
            appearance_key="triskelion.river310.surface", quarter_turns=quarter_turns)))


def dry_trench(position: WorldPosition, *, depth_steps: int = 2,
               orientation: CardinalDirection = CardinalDirection.EAST,
               author_uuid: UUID | None = None) -> tuple[WorldPosition, ...]:
    """Eight 1-cell dry beds; depth is authored, not stated by the adventure."""
    if depth_steps < 1:
        raise ValueError("Dry trench depth must be positive")
    grid = get_map()
    cells = tuple(_offset(position, (x, y), orientation) for y in range(2) for x in range(4))
    tiles = tuple(grid.get_tile(*cell) for cell in cells)
    if any(tile is None for tile in tiles) or len({tile.height for tile in tiles}) != 1:
        raise ValueError("Trench requires eight existing coplanar receivers")
    if any(grid.get_entities_at(cell) or grid.get_objects_at(cell) for cell in cells):
        raise ValueError("Trench receivers must be empty before authoring")
    height = tiles[0].height - depth_steps
    for cell, tile in zip(cells, tiles, strict=True):
        grid.validate_tile_detachment(cell)
        grid.validate_tile_elevation_change(cell, height=height,
            surface_kind=tile.elevation_surface_kind, slope_axis=tile.slope_axis)
    author = author_uuid or uuid4()
    lowered = tuple((x, y, height) for x, y, _z in cells)
    for cell, target, tile in zip(cells, lowered, tiles, strict=True):
        set_world_tile_elevation(cell, height=height, surface_kind=tile.elevation_surface_kind,
            slope_axis=tile.slope_axis, author_uuid=author)
        set_world_tile(target, author_uuid=author, name="Dry trench bed",
            surface=TileSurface(base_material=Material.EARTH, appearance=SurfaceAppearance(
                appearance_key="triskelion.trench312.dry_lower_bed",
                quarter_turns={CardinalDirection.EAST: 0, CardinalDirection.NORTH: 1,
                     CardinalDirection.WEST: 2, CardinalDirection.SOUTH: 3}[orientation])))
    return lowered


def platform_deck(position: WorldPosition, *,
                  author_uuid: UUID | None = None) -> tuple[WorldPosition, ...]:
    """Sixteen upper supports above the retained floor, with perimeter fascia.

    Each deck appearance includes its post/joists, drawn from Tile height minus
    two steps. The source's narrow posts remain passable under the existing
    coarse prop rules; they are not filled five-foot columns. The upper floor
    is an opaque slab. This recipe does not create a functional hatch.
    """
    grid = get_map()
    cells = tuple((position[0] + x, position[1] + y, position[2]) for y in range(4) for x in range(4))
    if any(grid.get_tile(*cell) is None for cell in cells):
        raise ValueError("Platform deck requires sixteen existing lower receivers")
    height = position[2] + 2
    if any(grid.has_tile(x, y, height) for x, y, _z in cells):
        raise ValueError("Platform deck requires free upper support addresses")
    author = author_uuid or uuid4()
    for index, cell in enumerate(cells):
        x, y = cell[0] - position[0], cell[1] - position[1]
        # Source corner fits south+west; each corner replaces both edge strips.
        corner = {(0, 0): 0, (3, 0): 1, (3, 3): 2, (0, 3): 3}.get((x, y))
        finish = ()
        if corner is not None:
            finish = (SurfaceDecoration(appearance_key="triskelion.platform113.corner_fascia", quarter_turns=corner),)
        elif x in (0, 3) or y in (0, 3):
            rotation = 0 if y == 0 else 1 if x == 3 else 2 if y == 3 else 3
            finish = (SurfaceDecoration(appearance_key="triskelion.platform113.edge_fascia", quarter_turns=rotation),)
        set_world_tile((cell[0], cell[1], height), author_uuid=author, name="Raised wooden deck",
            surface=TileSurface(base_material=Material.WOOD, appearance=SurfaceAppearance(
                appearance_key="triskelion.platform113.deck_cell_a" if index % 2 == 0 else "triskelion.platform113.deck_cell_b",
                decorations=finish)))
    return tuple((x, y, height) for x, y, _z in cells)
