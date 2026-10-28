"""Dependency-neutral tactical distance between exact XYZ support addresses."""

import math
from dnd.types.position import WorldPosition


def support_distance_feet(first: WorldPosition, second: WorldPosition) -> int:
    """Keep the existing max(planar distance, vertical distance) rule."""
    planar = int(math.sqrt((first[0] - second[0]) ** 2 + (first[1] - second[1]) ** 2))
    vertical = abs(second[2] - first[2])
    return (planar if planar >= vertical else vertical) * 5


__all__ = ["support_distance_feet"]
