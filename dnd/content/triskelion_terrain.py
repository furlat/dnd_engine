"""Finite terrain selections: one real support per XY, without hidden fluids."""

from typing import Literal
from uuid import UUID, uuid4

from dnd.content.items.static_architecture import _offset
from dnd.core.gridmap import get_map
from dnd.types.materials import Material, SurfaceAppearance, SurfaceDecoration, TileSurface
from dnd.types.world import CardinalDirection
from dnd.world_authoring import set_world_tile


def river_surface(position: tuple[int, int], *, height: int = 0,
                  quarter_turns: Literal[0, 1, 2, 3] = 0, author_uuid: UUID | None = None):
    """One swimming support. The source points -X; no current or deeper floor."""
    return set_world_tile(position, author_uuid=author_uuid or uuid4(), name="River surface",
        height=height, walking_cost=0, swimming_cost=1,
        surface=TileSurface(base_material=Material.WATER, appearance=SurfaceAppearance(
            appearance_key="triskelion.river310.surface", quarter_turns=quarter_turns)))


def dry_trench(position: tuple[int, int], *, depth_steps: int = 2,
               orientation: CardinalDirection = CardinalDirection.EAST,
               author_uuid: UUID | None = None) -> tuple[tuple[int, int], ...]:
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
    for cell in cells:
        grid.validate_tile_detachment(cell)
    author = author_uuid or uuid4()
    height = tiles[0].height - depth_steps
    for cell in cells:
        set_world_tile(cell, author_uuid=author, name="Dry trench bed", height=height,
            surface=TileSurface(base_material=Material.EARTH, appearance=SurfaceAppearance(
                appearance_key="triskelion.trench312.dry_lower_bed",
                quarter_turns={CardinalDirection.EAST: 0, CardinalDirection.NORTH: 1,
                     CardinalDirection.WEST: 2, CardinalDirection.SOUTH: 3}[orientation])))
    return cells


def platform_deck(position: tuple[int, int], *, base_height: int = 0,
                  author_uuid: UUID | None = None) -> tuple[tuple[int, int], ...]:
    """Sixteen raised supports with complete deck bodies and perimeter fascia.

    Each deck appearance includes its post/joists, drawn from Tile height minus
    two steps. Fascia is a separate finish at that same datum; the upper support
    supplies gameplay. There is no simultaneous undercroft or functional hatch.
    """
    grid = get_map()
    cells = tuple((position[0] + x, position[1] + y) for y in range(4) for x in range(4))
    if any(grid.get_tile(*cell) is None or grid.get_entities_at(cell) or grid.get_objects_at(cell) for cell in cells):
        raise ValueError("Platform deck requires sixteen empty existing receivers")
    for cell in cells:
        grid.validate_tile_detachment(cell)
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
        set_world_tile(cell, author_uuid=author, name="Raised wooden deck", height=base_height + 2,
            surface=TileSurface(base_material=Material.WOOD, appearance=SurfaceAppearance(
                appearance_key="triskelion.platform113.deck_cell_a" if index % 2 == 0 else "triskelion.platform113.deck_cell_b",
                decorations=finish)))
    return cells
