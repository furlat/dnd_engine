"""Dependency-neutral tactical distance between exact XYZ support addresses."""

import math
from dnd.types.position import WorldPosition


def support_distance_feet(first: WorldPosition, second: WorldPosition) -> int:
    """Keep the existing max(planar distance, vertical distance) rule."""
    planar = int(math.sqrt((first[0] - second[0]) ** 2 + (first[1] - second[1]) ** 2))
    vertical = abs(second[2] - first[2])
    return (planar if planar >= vertical else vertical) * 5


def contact_distance_feet(origin: WorldPosition, contact: WorldPosition, height_feet: int) -> int:
    """Apply support range to material whose contact height falls between floors."""
    level = math.ceil(height_feet / 5) if height_feet >= origin[2] * 5 else math.floor(height_feet / 5)
    return support_distance_feet(origin, (contact[0], contact[1], level))


__all__ = ["support_distance_feet", "contact_distance_feet"]
