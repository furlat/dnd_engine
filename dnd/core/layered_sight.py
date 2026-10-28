"""Planar sight through stacked supports, using one XY route table per source.

Walls use the shared XY pass. A small coefficient table locates each crossed
slab on that route; occupancy gathers apply the chosen centre height bounds.
No angular calculations, full 3D ray tracing or corner samples.
"""

from dataclasses import dataclass
import math
from typing import Mapping, Sequence

import numpy as np

from dnd.core.geometry import ROUTE_STEP_SHIFT, ROUTE_TABLE_RADIUS, supercover_routes
from dnd.core.view import (Box, CellLayer, ENTRY_KINDS, ENTRY_STEPS, covering_box,
                           embed, entry_layers)
from dnd.types.position import WorldPosition


def _entry_frame(origin: WorldPosition, box: Box, radius: int, stop: np.ndarray,
                 blocked: np.ndarray, entries: np.ndarray) -> np.ndarray:
    """Existing entry rules in the origin's quadrants; the origin may emit."""
    width, height = stop.shape
    ox, oy = origin[0] - box[0], origin[1] - box[1]
    side = 2 * radius + 1
    frame = np.zeros((side * side + 1) << ROUTE_STEP_SHIFT, dtype=bool)
    patch = frame[:-4].reshape(side, side, 4)[radius-ox:radius-ox+width, radius-oy:radius-oy+height]
    for index, ((dx, dy), kind) in enumerate(zip(ENTRY_STEPS, ENTRY_KINDS)):
        xs = slice(ox+1, width) if dx > 0 else slice(0, ox) if dx < 0 else slice(0, width)
        ys = slice(oy+1, height) if dy > 0 else slice(0, oy) if dy < 0 else slice(0, height)
        patch[xs, ys, kind] = entries[index, xs, ys]
    if stop[ox, oy]:
        x0, y0 = max(0, ox-1), max(0, oy-1)
        local = stop[x0:ox+2, y0:oy+2].copy()
        local[ox-x0, oy-y0] = False
        near = entry_layers(local, blocked[x0:ox+2, y0:oy+2])
        for index, ((dx, dy), kind) in enumerate(zip(ENTRY_STEPS, ENTRY_KINDS)):
            if 0 <= ox+dx < width and 0 <= oy+dy < height:
                patch[ox+dx, oy+dy, kind] = near[index, ox+dx-x0, oy+dy-y0]
    return frame


@dataclass(slots=True)
class LayeredGeometry:
    """One derived geometry snapshot, replaced on the native topology revision."""
    bounds: Box
    planes: dict[int, np.ndarray]
    bands: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]]
    cliffs: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]]
    union: np.ndarray
    target_x: np.ndarray
    target_y: np.ndarray
    entries: np.ndarray
    band_bits: dict[int, tuple[int, np.uint8]]
    cliff_bits: dict[int, tuple[int, np.uint8]]
    slabs: dict[int, np.ndarray]
    limits: dict[tuple[float, int], tuple[tuple[int, float], ...]]


def height_limits(slabs: Mapping[int, np.ndarray], levels: Mapping[int, np.ndarray],
                  heights: Sequence[float]) -> dict[tuple[float, int], tuple[tuple[int, float], ...]]:
    """Small height coefficients only; no receiver-expanded crossing lists."""
    return {(height, z): tuple((slab, (slab-height)/(z+1.2-height))
                    for slab in slabs if min(height, z+1.2) < slab <= max(height, z+1.2))
            for height in heights for z in levels}


def prepare_layered(floors: Mapping[int, CellLayer],
                    obstacles: Mapping[int, tuple[CellLayer, CellLayer]], bounds: Box,
                    opaque_floors: Mapping[int, CellLayer], cliff_edges: Mapping[int, CellLayer],
                    heights: Sequence[float]) -> LayeredGeometry:
    """Compile native owner arrays once for a bounded query window."""
    planes = {z: embed(layer, bounds, np.dtype(bool)) for z, layer in floors.items()}
    bands = {}
    for band, (stop, edge) in obstacles.items():
        stops, edges = embed(stop, bounds, np.dtype(bool)), embed(edge, bounds, np.dtype(np.uint8))
        bands[band] = stops, edges, entry_layers(stops, edges)
    cliffs = {}
    for band, edge in cliff_edges.items():
        edges = embed(edge, bounds, np.dtype(np.uint8))
        stops = np.zeros(edges.shape, dtype=bool)
        cliffs[band] = stops, edges, entry_layers(stops, edges)
    union = np.logical_or.reduce(tuple(planes.values()))
    slabs = {z: embed(layer, bounds, np.dtype(bool)) for z, layer in opaque_floors.items()}
    # Pack only derived channel bits, with as many bytes as the actual query needs.
    # This is not a world-level numbering scheme or a limit on supported floors.
    words = (len(bands)+len(cliffs)+7)//8
    entries = np.zeros((len(ENTRY_STEPS), *union.shape, words), dtype=np.uint8)
    bit_maps = []
    slot = 0
    for group in (bands, cliffs):
        bits = {}
        for band, (_, _, values) in group.items():
            word, bit = slot//8, np.uint8(1 << (slot % 8))
            entries[:, :, :, word] |= values.astype(np.uint8)*bit
            bits[band] = word, bit
            slot += 1
        bit_maps.append(bits)
    xs, ys = np.nonzero(union)
    return LayeredGeometry(bounds, planes, bands, cliffs, union, xs, ys, entries,
                           bit_maps[0], bit_maps[1], slabs, height_limits(slabs, planes, heights))


def layered_visibility(data: LayeredGeometry,
                       requests: Sequence[tuple[WorldPosition, float | None, float]]) -> list[np.ndarray]:
    """Fresh XYZ receivers using shared 2D routes and prepared height coefficients."""
    bounds, planes, bands, cliffs = data.bounds, data.planes, data.bands, data.cliffs
    union, slabs, limits = data.union, data.slabs, data.limits
    results = []
    for origin, distance, source_height in requests:
        ox, oy = origin[0]-bounds[0], origin[1]-bounds[1]
        width, height = union.shape
        xs, ys = data.target_x, data.target_y
        dx, dy = xs-ox, ys-oy
        if distance is not None:
            within = dx*dx + dy*dy <= distance*distance
            xs, ys, dx, dy = xs[within], ys[within], dx[within], dy[within]
        radius = max(ROUTE_TABLE_RADIUS, int(np.abs(dx).max(initial=0)), int(np.abs(dy).max(initial=0)))
        box = (max(bounds[0], origin[0]-radius), max(bounds[1], origin[1]-radius),
               min(bounds[2], origin[0]+radius), min(bounds[3], origin[1]+radius))
        part = (slice(box[0]-bounds[0], box[2]-bounds[0]+1), slice(box[1]-bounds[1], box[3]-bounds[1]+1))

        def source_frame(values):
            stop, edges, entries = values
            return _entry_frame(origin, box, radius, stop[part], edges[part], entries[:, part[0], part[1]])

        routes, _ = supercover_routes(dx, dy, radius)
        side, words = 2*radius+1, data.entries.shape[3]
        frame = np.zeros(((side*side+1) << ROUTE_STEP_SHIFT, words), dtype=np.uint8)
        ix, iy = origin[0]-box[0], origin[1]-box[1]
        width_here, height_here = box[2]-box[0]+1, box[3]-box[1]+1
        patch = frame[:-(1 << ROUTE_STEP_SHIFT)].reshape(side, side, 1 << ROUTE_STEP_SHIFT, words)[
            radius-ix:radius-ix+width_here, radius-iy:radius-iy+height_here]
        entries = data.entries[:, part[0], part[1]]
        for index, ((sx, sy), kind) in enumerate(zip(ENTRY_STEPS, ENTRY_KINDS)):
            xx = slice(ix+1, width_here) if sx > 0 else slice(0, ix) if sx < 0 else slice(0, width_here)
            yy = slice(iy+1, height_here) if sy > 0 else slice(0, iy) if sy < 0 else slice(0, height_here)
            patch[xx, yy, kind] = entries[index, xx, yy]
        # Preserve the existing rule allowing an opaque origin to emit.
        for band, values in bands.items():
            if values[0][ox, oy]:
                word, bit = data.band_bits[band]
                frame[:, word] = (frame[:, word] & ~bit) | (source_frame(values)*bit)
        blocked = np.bitwise_or.reduce(frame[routes], axis=1)
        walls = {band: (blocked[:, word] & bit) != 0 for band, (word, bit) in data.band_bits.items()}
        source_band = math.floor(source_height)
        source_walls = walls[source_band]
        cliff_wall = None
        if source_band in data.cliff_bits:
            word, bit = data.cliff_bits[source_band]
            cliff_wall = (blocked[:, word] & bit) != 0
        reached = []
        for z, cells in planes.items():
            if distance is not None and abs(z-origin[2]) > distance:
                continue
            target_height = z+1.2
            clear = cells[xs, ys] & ~source_walls & ~walls[math.floor(target_height)]
            if z == origin[2] and cliff_wall is not None:
                clear &= ~cliff_wall
            low, high = sorted((source_height, target_height))
            for band, blocked in walls.items():
                if low < band+1 and band < high:
                    clear &= ~blocked
            for slab, fraction in limits[source_height, z]:
                selected = np.flatnonzero(clear)
                if not selected.size:
                    break
                x = ox + fraction*dx[selected] + .5
                y = oy + fraction*dy[selected] + .5
                lx, ly = np.floor(x-1e-9).astype(int), np.floor(y-1e-9).astype(int)
                hx, hy = np.floor(x+1e-9).astype(int), np.floor(y+1e-9).astype(int)
                cells_at_slab = slabs[slab]
                blocked = (cells_at_slab[lx, ly] | cells_at_slab[lx, hy]
                           | cells_at_slab[hx, ly] | cells_at_slab[hx, hy])
                clear[selected[blocked]] = False
            reached.append(np.column_stack((xs[clear]+bounds[0], ys[clear]+bounds[1],
                                             np.full(np.count_nonzero(clear), z, dtype=np.int64))))
        answer = np.concatenate(reached) if reached else np.empty((0, 3), dtype=np.int64)
        answer.setflags(write=False)
        results.append(answer)
    return results


def query_bounds(floors: Mapping[int, CellLayer],
                 requests: Sequence[tuple[WorldPosition, float | None, float]]) -> Box:
    """Clip preparation to the requested XY windows before allocating arrays."""
    whole = covering_box([layer.box for layer in floors.values()])
    windows = [whole if reach is None or not math.isfinite(reach) else
               (max(whole[0], math.floor(origin[0]-reach)), max(whole[1], math.floor(origin[1]-reach)),
                min(whole[2], math.ceil(origin[0]+reach)), min(whole[3], math.ceil(origin[1]+reach)))
               for origin, reach, _ in requests]
    return covering_box(windows)
