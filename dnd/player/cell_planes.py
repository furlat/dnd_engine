"""The wire's explicit Z batches around the existing planar codecs.

Row references concatenate planes in increasing Z. Shared identities are never
repeated per plane. Both producer and reference fold use these pure codecs.
"""
from collections.abc import Mapping, Sequence

import numpy as np

from dnd.core.cells import (CellRows, bit_rows, row_bits, shared_cells, shared_values, zeros_left_out,
    mask_rows, layer_rows, selected_mask, selected_values, mask_positions, values_items, values_from_items,
    mask_from_positions)
from dnd.core.planes import mask_on_plane, values_on_plane, split_planes
from dnd.types.cells import PlaneMask, PlaneValues, RowBits, NO_ROWS
from dnd.types.position import WorldPosition
from dnd.types.event_facts import WorldTileState
from dnd.player.facts import SensoryCellPlane, WorldCellPlane
from dnd.player.world_columns import pack_tile_columns


def world_cell_planes(entered: tuple[PlaneMask, ...], unchanged: set[WorldPosition],
                      tiles: Mapping[WorldPosition, WorldTileState], light: Mapping[WorldPosition, int],
                      ) -> tuple[WorldCellPlane, ...]:
    enter = {plane.z: plane.cells for plane in entered}
    held = split_planes(unchanged)
    tile_planes = {}
    for (x, y, z), tile in tiles.items():
        tile_planes.setdefault(z, {})[x, y] = tile
    light_planes = {}
    for (x, y, z), value in light.items():
        light_planes.setdefault(z, {})[x, y] = value
    return tuple(WorldCellPlane(z=z, entered=mask_on_plane(entered, z),
        tiles_unchanged=mask_from_positions(held.get(z, ())), tile_columns=pack_tile_columns(tile_planes.get(z, {})),
        resolved_light=values_from_items(light_planes.get(z, {})))
        for z in sorted(enter.keys() | held.keys() | tile_planes.keys() | light_planes.keys()))


def entered_positions(planes: Sequence[WorldCellPlane]) -> set[WorldPosition]:
    return {(x, y, plane.z) for plane in planes for x, y in mask_positions(plane.entered)}


def unchanged_positions(planes: Sequence[WorldCellPlane]) -> set[WorldPosition]:
    return {(x, y, plane.z) for plane in planes for x, y in mask_positions(plane.tiles_unchanged)}


def whole_tile_positions(planes: Sequence[WorldCellPlane]) -> set[WorldPosition]:
    return {(x, y, plane.z) for plane in planes if plane.tile_columns is not None
        for x, y in mask_positions(plane.tile_columns.cells)}


def world_light_items(planes: Sequence[WorldCellPlane]) -> list[tuple[WorldPosition, int]]:
    return [((x, y, plane.z), value) for plane in planes for (x, y), value in values_items(plane.resolved_light)]


def _joined_bits(parts: list[tuple[int, int, list[RowBits]]], count: int) -> list[RowBits]:
    if len(parts) == 1:
        return parts[0][2]
    return [row_bits(np.concatenate([bit_rows(bits[index], size) + offset for offset, size, bits in parts]))
        if parts else NO_ROWS for index in range(count)]


def shared_sensory_planes(added: Sequence[tuple[PlaneMask, ...]], removed: Sequence[tuple[PlaneMask, ...]],
                          light: Sequence[tuple[PlaneValues, ...]], hazard: Sequence[tuple[PlaneValues, ...]],
                          ) -> tuple[tuple[SensoryCellPlane, ...], list[RowBits], list[RowBits], list[RowBits]]:
    planes, cell_parts, light_parts, hazard_parts = [], [], [], []
    cell_offset = light_offset = hazard_offset = 0
    levels = {p.z for fields in (added, removed, light, hazard) for row in fields for p in row}
    for z in sorted(levels):
        cells, cell_bits = shared_cells([mask_on_plane(row, z) for pair in zip(added, removed) for row in pair])
        lights, light_bits = shared_values([zeros_left_out(values_on_plane(row, z), mask_on_plane(new, z))
            for row, new in zip(light, added)])
        hazards, hazard_bits = shared_values([zeros_left_out(values_on_plane(row, z), mask_on_plane(new, z))
            for row, new in zip(hazard, added)])
        if not cells.width and not lights and not hazards:
            continue
        planes.append(SensoryCellPlane(z=z, cells=cells, light_levels=lights, hazards=hazards))
        count = sum(byte.bit_count() for byte in cells.bits)
        light_count = sum(len(row.values) for row in lights)
        hazard_count = sum(len(row.values) for row in hazards)
        cell_parts.append((cell_offset, count, cell_bits))
        light_parts.append((light_offset, light_count, light_bits))
        hazard_parts.append((hazard_offset, hazard_count, hazard_bits))
        cell_offset += count; light_offset += light_count; hazard_offset += hazard_count
    return (tuple(planes), _joined_bits(cell_parts, 2 * len(added)),
        _joined_bits(light_parts, len(added)), _joined_bits(hazard_parts, len(added)))


def sensory_plane_rows(planes: Sequence[SensoryCellPlane]
                       ) -> tuple[tuple[tuple[int, CellRows], ...], tuple[tuple[int, CellRows], ...], tuple[tuple[int, CellRows], ...]]:
    return (tuple((p.z, mask_rows(p.cells)) for p in planes),
        tuple((p.z, layer_rows(p.light_levels)) for p in planes),
        tuple((p.z, layer_rows(p.hazards)) for p in planes))


def _local_rows(planes: tuple[tuple[int, CellRows], ...], bits: RowBits):
    if len(planes) == 1:
        z, rows = planes[0]
        yield z, rows, bits
        return
    indexes = bit_rows(bits, sum(rows.xs.size for _, rows in planes))
    offset = 0
    for z, rows in planes:
        end = offset + rows.xs.size
        local = indexes[(indexes >= offset) & (indexes < end)] - offset
        if local.size:
            yield z, rows, row_bits(local)
        offset = end


def selected_planes(planes: tuple[tuple[int, CellRows], ...], bits: RowBits) -> tuple[PlaneMask, ...]:
    return tuple(PlaneMask(z, mask) for z, rows, local in _local_rows(planes, bits)
        if (mask := selected_mask(rows, local)).width)


def selected_value_planes(planes: tuple[tuple[int, CellRows], ...], bits: RowBits) -> tuple[PlaneValues, ...]:
    return tuple(PlaneValues(z, values) for z, rows, local in _local_rows(planes, bits)
        if (values := selected_values(rows, local)).cells.width)
