"""Packed XYZ support sets assembled from the existing planar cell codec."""

from collections.abc import Iterable

from dnd.core.cells import mask_from_positions, mask_positions
from dnd.types.cells import PlaneMask
from dnd.types.position import PlanarPosition, WorldPosition


def pack_planes(positions: Iterable[WorldPosition]) -> tuple[PlaneMask, ...]:
    """Unique nonempty planes in Z order, with the usual planar bit order."""
    planes: dict[int, list[PlanarPosition]] = {}
    for x, y, z in positions:
        planes.setdefault(z, []).append((x, y))
    return tuple(PlaneMask(z, mask_from_positions(planes[z])) for z in sorted(planes))


def plane_positions(planes: Iterable[PlaneMask]) -> list[WorldPosition]:
    """Decode in transmitted plane/cell order; empty input is unambiguous."""
    return [(x, y, plane.z) for plane in planes for x, y in mask_positions(plane.cells)]
