"""Dependency-neutral tactical distance between exact XYZ support addresses."""

import math

import numpy as np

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


def support_distances_feet(origin: WorldPosition, positions: np.ndarray) -> np.ndarray:
    """`support_distance_feet` from one origin to each of (n, 3) positions, as int64 feet."""
    delta = np.asarray(positions, dtype=np.int64).reshape(-1, 3) - np.asarray(origin, dtype=np.int64)
    planar = np.floor(np.sqrt(delta[:, 0] ** 2 + delta[:, 1] ** 2)).astype(np.int64)
    return np.maximum(planar, np.abs(delta[:, 2])) * 5


def support_reach_squared(radius: float) -> int:
    """The planar squared distances within a support distance of `radius` cells are those below this: the
    floored planar distance is at most `radius` exactly when the squared distance is below (floor + 1)^2."""
    return (math.floor(radius) + 1) ** 2


__all__ = ["support_distance_feet", "support_distances_feet", "support_reach_squared", "contact_distance_feet"]
