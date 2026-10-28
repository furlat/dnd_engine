"""Packed XYZ support sets assembled from the existing planar cell codec."""

from collections.abc import Iterable
from itertools import repeat

import numpy as np

from dnd.core.view import (CellLayer, PerceivedCells, layer_value,
    cell_light as planar_cell_light, visible_box as planar_visible_box)
from dnd.types.world import LightLevel
from dnd.core.cells import mask_from_positions, mask_positions, mask_union, mask_difference, mask_intersection, update_cells
from dnd.types.cells import PlaneMask, PlaneValues, CellMask, CellValues, EMPTY_CELLS, EMPTY_VALUES, cell_in
from dnd.types.position import PlanarPosition, WorldPosition


def pack_planes(positions: Iterable[WorldPosition]) -> tuple[PlaneMask, ...]:
    """Unique nonempty planes in Z order, with the usual planar bit order."""
    planes = split_planes(positions)
    return tuple(PlaneMask(z, mask_from_positions(planes[z])) for z in sorted(planes))


def split_planes(positions: Iterable[WorldPosition]) -> dict[int, list[PlanarPosition]]:
    """Select the support plane before handing coordinates to planar kernels."""
    planes: dict[int, list[PlanarPosition]] = {}
    for x, y, z in positions:
        planes.setdefault(z, []).append((x, y))
    return planes


def plane_positions(planes: Iterable[PlaneMask]) -> list[WorldPosition]:
    """Decode in transmitted plane/cell order; empty input is unambiguous."""
    return [(x, y, plane.z) for plane in planes for x, y in mask_positions(plane.cells)]


NO_WORLD_POSITIONS = np.zeros((0, 3), dtype=np.int64)
NO_WORLD_POSITIONS.flags.writeable = False


def world_positions_list(cells: np.ndarray) -> list[WorldPosition]:
    """Exact world positions in the array's existing row order."""
    return list(zip(cells[:, 0].tolist(), cells[:, 1].tolist(), cells[:, 2].tolist()))


def cell_visible(planes: dict[int, PerceivedCells], position: WorldPosition) -> bool:
    cells = planes.get(position[2])
    return cells is not None and bool(layer_value(cells.visible, position[:2]))


def cell_light(planes: dict[int, PerceivedCells], position: WorldPosition) -> LightLevel | None:
    cells = planes.get(position[2])
    return planar_cell_light(cells, position[:2]) if cells is not None else None


def visible_positions(planes: dict[int, PerceivedCells]) -> list[WorldPosition]:
    positions: list[WorldPosition] = []
    for z, cells in sorted(planes.items()):
        layer = cells.visible
        xs, ys = np.nonzero(layer.values)
        positions.extend(zip((xs + layer.x0).tolist(), (ys + layer.y0).tolist(), repeat(z)))
    return positions


def visible_count(planes: dict[int, PerceivedCells]) -> int:
    return sum(int(np.count_nonzero(cells.visible.values)) for cells in planes.values())


def cell_seen(planes: dict[int, CellLayer], position: WorldPosition) -> bool:
    layer = planes.get(position[2])
    return layer is not None and bool(layer_value(layer, position[:2]))


def visible_box(planes: dict[int, PerceivedCells]) -> tuple[int, int, int, int] | None:
    boxes = [box for cells in planes.values() if (box := planar_visible_box(cells)) is not None]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
            max(b[3] for b in boxes)) if boxes else None



def union_planes(first: tuple[PlaneMask, ...], second: tuple[PlaneMask, ...]) -> tuple[PlaneMask, ...]:
    if not second:
        return first
    if not first:
        return second
    left = {plane.z: plane.cells for plane in first}
    for plane in second:
        left[plane.z] = mask_union(left.get(plane.z, EMPTY_CELLS), plane.cells)
    return tuple(PlaneMask(z, left[z]) for z in sorted(left))


def update_plane_cells(visible: tuple[PlaneMask, ...], light: tuple[PlaneValues, ...],
                       hazards: tuple[PlaneValues, ...], removed: tuple[PlaneMask, ...],
                       added: tuple[PlaneMask, ...], light_changes: tuple[PlaneValues, ...],
                       hazard_changes: tuple[PlaneValues, ...],
                       ) -> tuple[tuple[PlaneMask, ...], tuple[PlaneValues, ...], tuple[PlaneValues, ...]]:
    """Apply each planar mask delta once; untouched planes keep their packed values."""
    if not (removed or added or light_changes or hazard_changes):
        return visible, light, hazards
    level = None
    for rows in (visible, light, hazards, removed, added, light_changes, hazard_changes):
        if rows:
            if len(rows) != 1 or (level is not None and rows[0].z != level):
                break
            level = rows[0].z
    else:
        assert level is not None
        mask, lit, danger = update_cells(visible[0].cells if visible else EMPTY_CELLS,
            light[0].values if light else EMPTY_VALUES, hazards[0].values if hazards else EMPTY_VALUES,
            removed[0].cells if removed else EMPTY_CELLS, added[0].cells if added else EMPTY_CELLS,
            light_changes[0].values if light_changes else EMPTY_VALUES,
            hazard_changes[0].values if hazard_changes else EMPTY_VALUES)
        if not mask.width:
            return (), (), ()
        return (visible if visible and mask is visible[0].cells else (PlaneMask(level, mask),),
            light if light and lit is light[0].values else (PlaneValues(level, lit),),
            hazards if hazards and danger is hazards[0].values else (PlaneValues(level, danger),))
    visible_of = {p.z: p.cells for p in visible}
    light_of = {p.z: p.values for p in light}
    hazard_of = {p.z: p.values for p in hazards}
    remove_of = {p.z: p.cells for p in removed}
    add_of = {p.z: p.cells for p in added}
    changed_light = {p.z: p.values for p in light_changes}
    changed_hazard = {p.z: p.values for p in hazard_changes}
    for z in remove_of.keys() | add_of.keys() | changed_light.keys() | changed_hazard.keys():
        mask, values, danger = update_cells(visible_of.get(z, EMPTY_CELLS), light_of.get(z, EMPTY_VALUES),
            hazard_of.get(z, EMPTY_VALUES), remove_of.get(z, EMPTY_CELLS), add_of.get(z, EMPTY_CELLS),
            changed_light.get(z, EMPTY_VALUES), changed_hazard.get(z, EMPTY_VALUES))
        if mask.width:
            visible_of[z], light_of[z], hazard_of[z] = mask, values, danger
        else:
            visible_of.pop(z, None)
            light_of.pop(z, None)
            hazard_of.pop(z, None)
    return (tuple(PlaneMask(z, visible_of[z]) for z in sorted(visible_of)),
            tuple(PlaneValues(z, light_of[z]) for z in sorted(light_of)),
            tuple(PlaneValues(z, hazard_of[z]) for z in sorted(hazard_of)))


def mask_on_plane(planes: Iterable[PlaneMask], z: int) -> CellMask:
    for plane in planes:
        if plane.z == z:
            return plane.cells
    return EMPTY_CELLS


def values_on_plane(planes: Iterable[PlaneValues], z: int) -> CellValues:
    for plane in planes:
        if plane.z == z:
            return plane.values
    return EMPTY_VALUES


def plane_contains(planes: Iterable[PlaneMask], position: WorldPosition) -> bool:
    for plane in planes:
        if plane.z == position[2]:
            return cell_in(plane.cells, position[:2])
    return False


def difference_planes(first: tuple[PlaneMask, ...], second: tuple[PlaneMask, ...]) -> tuple[PlaneMask, ...]:
    return tuple(PlaneMask(plane.z, cells) for plane in first
        if (cells := mask_difference(plane.cells, mask_on_plane(second, plane.z))).width)


def intersection_planes(first: tuple[PlaneMask, ...], second: tuple[PlaneMask, ...]) -> tuple[PlaneMask, ...]:
    return tuple(PlaneMask(plane.z, cells) for plane in first
        if (cells := mask_intersection(plane.cells, mask_on_plane(second, plane.z))).width)
