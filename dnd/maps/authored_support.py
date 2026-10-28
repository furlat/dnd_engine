"""Explicit conversion of legacy single-support authored map coordinates.

Only old authored builders use this boundary. Native commands require XYZ; a
stacked column is deliberately ambiguous and cannot use this conversion.
"""
from dnd.core.gridmap import GridMap
from dnd.types.position import PlanarPosition, WorldPosition


def authored_support(grid: GridMap, position: PlanarPosition) -> WorldPosition:
    supports = grid.supports_at(*position)
    if len(supports) != 1:
        raise ValueError(f"Legacy authored coordinate requires exactly one support: {position}")
    return supports[0].position
