"""Recorded XYZ observations authored as exact support positions."""

from dnd.core.cells import values_from_items, values_items as planar_values_items
from dnd.core.view import layer_positions as planar_layer_positions, layer_value as planar_layer_value
from dnd.core.planes import pack_planes, plane_positions, values_on_plane
from dnd.types.cells import PlaneValues, value_at as planar_value_at, no_cells as planar_no_cells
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


def values_items(planes) -> list[tuple[WorldPosition, int]]:
    return [((x, y, plane.z), value) for plane in planes
            for (x, y), value in planar_values_items(plane.values)]


def no_cells(planes) -> bool:
    return all(planar_no_cells(plane.cells) for plane in planes)


def layer_positions(planes) -> list[WorldPosition]:
    return [(x, y, z) for z, layer in planes.items() for x, y in planar_layer_positions(layer)]


def layer_value(planes, position: WorldPosition):
    layer = planes.get(position[2])
    return 0 if layer is None else planar_layer_value(layer, position[:2])
