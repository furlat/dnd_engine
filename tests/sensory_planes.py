"""Recorded XYZ observations authored as exact support positions."""

from dnd.core.cells import values_from_items
from dnd.core.planes import pack_planes, plane_positions, values_on_plane
from dnd.types.cells import PlaneValues, value_at as planar_value_at
from dnd.types.position import WorldPosition


def packed_cells(values: dict) -> dict:
    result = dict(values)
    for key in ('visible_cells_added', 'visible_cells_removed', 'seen_cells_added'):
        if key in result:
            result[key] = pack_planes(result[key])
    for key in ('effective_light_levels_changed', 'hazardous_cells_changed'):
        if key in result:
            planes = {}
            for (x, y, z), value in result[key].items():
                planes.setdefault(z, {})[x, y] = int(value)
            result[key] = tuple(PlaneValues(z, values_from_items(planes[z])) for z in sorted(planes))
    return result


def cells(planes) -> set[WorldPosition]:
    return set(plane_positions(planes))


def value_at(planes, position: WorldPosition) -> int | None:
    return planar_value_at(values_on_plane(planes, position[2]), position[:2])
