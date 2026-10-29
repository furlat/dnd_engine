"""Native above/below bridge regression scene, separate from facing buildings."""

from typing import Literal
from uuid import UUID

from dnd.content.items.static_architecture import place_bridge_abutments
from dnd.core.gridmap import GridMap
from dnd.types.materials import Material, TileSurface
from dnd.types.position import WorldPosition


def build_xyz_bridge(grid: GridMap, *, material: Literal["timber", "stone"] = "timber"
                     ) -> tuple[dict[str, WorldPosition], tuple[UUID, ...]]:
    """The playground's 4×2 crossing, with real filled H0–H2 bank bodies.

    Deck cells and bank tops are independent supports over the original ground.
    Its fractional internal members remain source artwork, not filled prisms.
    """
    if material not in ("timber", "stone"):
        raise ValueError("Unknown finite bridge material")
    grid.create_rectangle(-2, -3, 10, 9, z=0)
    for x in range(4):
        for y in range(2):
            grid.set_tile(x, y, 2, surface=TileSurface(
                base_material=Material.WOOD if material == "timber" else Material.STONE))
    bodies = place_bridge_abutments((0, 0, 0), material=material)
    return {"below_deck": (1, 0, 0), "on_deck": (1, 0, 2), "outside": (5, 0, 0)}, tuple(
        body.uuid for body in bodies)
