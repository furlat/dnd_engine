"""Native above/below bridge regression scene, separate from facing buildings."""

from typing import Literal
from uuid import UUID

from dnd.content.items.static_architecture import bridge_deck_surface, place_bridge_abutments
from dnd.core.gridmap import GridMap
from dnd.types.world import CardinalDirection
from dnd.types.position import WorldPosition


def build_xyz_bridge(grid: GridMap, *, material: Literal["timber", "stone"] = "timber",
                     orientation: CardinalDirection = CardinalDirection.EAST
                     ) -> tuple[dict[str, WorldPosition], tuple[UUID, ...]]:
    """The playground's 4×2 crossing, with real filled H0–H2 bank bodies.

    Deck cells and bank tops are independent supports over the original ground.
    Its fractional internal members remain source artwork, not filled prisms.
    """
    if material not in ("timber", "stone"):
        raise ValueError("Unknown finite bridge material")
    turns = (CardinalDirection.EAST, CardinalDirection.NORTH,
             CardinalDirection.WEST, CardinalDirection.SOUTH).index(orientation)

    def rotate(x: int, y: int, z: int) -> WorldPosition:
        for _ in range(turns):
            x, y = -y, x
        return x, y, z

    for x in range(-2, 8):
        for y in range(-3, 6):
            grid.set_tile(*rotate(x, y, 0))
    for x in range(4):
        for y in range(2):
            grid.set_tile(*rotate(x, y, 2), surface=bridge_deck_surface(material, x * 2 + y, turns))
    bodies = place_bridge_abutments((0, 0, 0), material=material, orientation=orientation)
    return {"below_deck": rotate(1, 0, 0), "on_deck": rotate(1, 0, 2), "outside": rotate(5, 0, 0)}, tuple(
        body.uuid for body in bodies)
