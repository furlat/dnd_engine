"""One line rule through stacked supports: the shared XY route table, each step read in its own height band.

A line runs from a source height to each target's 6 ft sample. Every step of its supercover route is read in
the band the line is in there: the crossing (an edge, or a corner's bridges) at its crossing fraction, the
centre of the cell it leaves at the fraction where the line passes that centre, clamped to the cell. A floor
stops the line where the line reaches its height over it. Heights are whole feet and fractions are integer
ratios, so every band boundary and every cell seam is exact. No angular calculation and no full 3D.
"""

from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np

from dnd.core.elevation import support_reach_squared
from dnd.core.geometry import ROUTE_STEP_SHIFT, STEP_ALONG_Y, supercover_routes
from dnd.core.view import CARDINAL_STEPS, Box, ENTRY_KINDS, ENTRY_STEPS, crossing_layers
from dnd.types.position import WorldPosition

BAND_FEET = 5
SAMPLE_FEET = 6


@dataclass(slots=True)
class BandedGeometry:
    """One group's line inputs over its box: crossing and stop bits packed per band (bit `band - lowest_band`),
    and per support level the supports (targets) and the floors that stop the channel."""
    bounds: Box
    lowest_band: int
    band_count: int
    crossings: np.ndarray
    stops: np.ndarray
    supports: dict[int, np.ndarray]
    slabs: dict[int, np.ndarray]


WORD_TYPES = (np.uint8, np.uint16, np.uint32, np.uint64)


def pack_bands(layers: Sequence[np.ndarray]) -> np.ndarray:
    """Same-shaped bool arrays, one per band, packed along a new last axis in the smallest unsigned word that holds
    them all (several 64-bit words beyond 64 bands): band b is bit b % bits of word b // bits."""
    dtype = np.dtype(next((word for word in WORD_TYPES if np.dtype(word).itemsize * 8 >= len(layers)), np.uint64))
    bits = dtype.itemsize * 8
    words = np.zeros((*layers[0].shape, (len(layers) + bits - 1) // bits), dtype=dtype)
    for band, layer in enumerate(layers):
        words[..., band // bits] |= layer.astype(dtype) << dtype.type(band % bits)
    return words


def prepare_bands(bounds: Box, lowest_band: int, stops: Sequence[np.ndarray], edges: Sequence[np.ndarray],
                  supports: dict[int, np.ndarray], slabs: dict[int, np.ndarray]) -> BandedGeometry:
    """Each band's stops and blocked edges (bit d toward CARDINAL_STEPS[d]) over the bounds, compiled once."""
    crossings = pack_bands([crossing_layers(stop, edge) for stop, edge in zip(stops, edges)])
    return BandedGeometry(bounds, lowest_band, len(stops), crossings, pack_bands(list(stops)), supports, slabs)


def _band_bits(words: np.ndarray, rows: np.ndarray, slots: np.ndarray, count: int) -> np.ndarray:
    """Bit `slots` of word rows `rows`; a band outside the prepared ones holds no owner and reads False."""
    bits = words.dtype.itemsize * 8
    inside = (slots >= 0) & (slots < count)
    safe = np.where(inside, slots, 0)
    values = words[rows, safe // bits]
    return inside & (((values >> (safe % bits).astype(words.dtype)) & words.dtype.type(1)) != 0)


def _frames(data: BandedGeometry, origin: WorldPosition, radius: int) -> tuple[np.ndarray, np.ndarray]:
    """The origin's route frames: per (cell << ROUTE_STEP_SHIFT | kind) the crossing words of the quadrant it is
    entered from, and per cell the stop words; one zero row past the end for padded route steps."""
    bounds, side = data.bounds, 2 * radius + 1
    words, dtype = data.stops.shape[-1], data.stops.dtype
    box = (max(bounds[0], origin[0] - radius), max(bounds[1], origin[1] - radius),
           min(bounds[2], origin[0] + radius), min(bounds[3], origin[1] + radius))
    part = (slice(box[0] - bounds[0], box[2] - bounds[0] + 1), slice(box[1] - bounds[1], box[3] - bounds[1] + 1))
    ix, iy = origin[0] - box[0], origin[1] - box[1]
    width, height = box[2] - box[0] + 1, box[3] - box[1] + 1
    window = (slice(radius - ix, radius - ix + width), slice(radius - iy, radius - iy + height))
    crossing = np.zeros(((side * side + 1) << ROUTE_STEP_SHIFT, words), dtype=dtype)
    patch = crossing[:-(1 << ROUTE_STEP_SHIFT)].reshape(side, side, 1 << ROUTE_STEP_SHIFT, words)[window]
    crossings = data.crossings[:, part[0], part[1]]
    for index, ((sx, sy), kind) in enumerate(zip(ENTRY_STEPS, ENTRY_KINDS)):
        xs = slice(ix + 1, width) if sx > 0 else slice(0, ix) if sx < 0 else slice(0, width)
        ys = slice(iy + 1, height) if sy > 0 else slice(0, iy) if sy < 0 else slice(0, height)
        patch[xs, ys, kind] = crossings[index, xs, ys]
    stop = np.zeros((side * side + 1, words), dtype=dtype)
    stop[:-1].reshape(side, side, words)[window] = data.stops[part[0], part[1]]
    return crossing, stop


def _slab_hits(slab: np.ndarray, ox: int, oy: int, dx: np.ndarray, dy: np.ndarray, num: np.ndarray,
               rise: np.ndarray) -> np.ndarray:
    """Whether the floor cells under the crossing point (dx, dy) * num / rise hold a slab; on a seam, both cells."""
    hits = np.zeros(dx.shape, dtype=bool)
    cells = []
    for delta in (dx, dy):
        # Cell i spans [i - 1/2, i + 1/2]: the crossing coordinate plus 1/2, as a ratio with a positive base.
        top, base = 2 * delta * num + rise, 2 * rise
        top, base = np.where(base < 0, -top, top), np.abs(base)
        cell = np.floor_divide(top, base)
        cells.append((cell, (top % base) == 0))
    (cx, seam_x), (cy, seam_y) = cells
    width, height = slab.shape
    for shift_x, use_x in ((0, True), (1, seam_x)):
        for shift_y, use_y in ((0, True), (1, seam_y)):
            x, y = ox + cx - shift_x, oy + cy - shift_y
            inside = use_x & use_y & (x >= 0) & (x < width) & (y >= 0) & (y < height)
            hits[inside] |= slab[x[inside], y[inside]]
    return hits


def banded_visibility(data: BandedGeometry,
                      requests: Sequence[tuple[WorldPosition, float | None, int]]) -> list[np.ndarray]:
    """For each (origin, planar reach in cells or None, source height in feet), the supports whose 6 ft sample
    the line from the source reaches, as (n, 3) world positions."""
    bounds = data.bounds
    results = []
    for origin, distance, source_feet in requests:
        ox, oy = origin[0] - bounds[0], origin[1] - bounds[1]
        found = []
        for z, supports in data.supports.items():
            if distance is not None and abs(z - origin[2]) > distance:
                continue
            xs, ys = np.nonzero(supports)
            if distance is not None:
                keep = (xs - ox) ** 2 + (ys - oy) ** 2 < support_reach_squared(distance)
                xs, ys = xs[keep], ys[keep]
            found.append((xs, ys, np.full(xs.size, z, dtype=np.int64)))
        if not found:
            results.append(np.empty((0, 3), dtype=np.int64))
            continue
        tx, ty, tz = (np.concatenate(column) for column in zip(*found))
        dx, dy = tx - ox, ty - oy
        # Routes in the frame of the query's own reach: a short query fills a small frame.
        needed = max(1, int(np.abs(dx).max(initial=0)), int(np.abs(dy).max(initial=0)))
        radius = max(needed, math.ceil(distance)) if distance is not None else needed
        routes, lengths = supercover_routes(dx, dy, radius)
        crossing, stop = _frames(data, origin, radius)
        side = 2 * radius + 1
        cell, kind = routes >> ROUTE_STEP_SHIFT, routes & ((1 << ROUTE_STEP_SHIFT) - 1)
        rx, ry = cell // side - radius, cell % side - radius
        steps = np.arange(routes.shape[1])[None, :]
        rise = (BAND_FEET * tz + SAMPLE_FEET - source_feet)[:, None]
        adx, ady = np.abs(dx)[:, None], np.abs(dy)[:, None]
        # The crossing fraction p / q of the step into each route cell (a corner: its x crossing).
        along_y = kind == STEP_ALONG_Y
        p = np.where(along_y, 2 * np.abs(ry) - 1, 2 * np.abs(rx) - 1)
        q = np.maximum(np.where(along_y, 2 * ady, 2 * adx), 1)
        band = np.floor_divide(source_feet * q + rise * p, BAND_FEET * q)
        crossed = (steps >= 1) & (steps < lengths[:, None])
        blocked = (crossed & _band_bits(crossing, routes, band - data.lowest_band, data.band_count)).any(axis=1)
        # The cells strictly between: their centre fraction, clamped to their entry and exit crossings.
        if routes.shape[1] > 2:
            inner = (steps[:, 1:-1] < lengths[:, None] - 1)
            pe, qe, px, qx = p[:, 1:-1], q[:, 1:-1], p[:, 2:], q[:, 2:]
            pc = rx[:, 1:-1] * dx[:, None] + ry[:, 1:-1] * dy[:, None]
            qc = np.maximum(dx * dx + dy * dy, 1)[:, None] + 0 * pc
            low = pc * qe < pe * qc
            pc, qc = np.where(low, pe, pc), np.where(low, qe, qc)
            high = pc * qx > px * qc
            pc, qc = np.where(high, px, pc), np.where(high, qx, qc)
            centre_band = np.floor_divide(source_feet * qc + rise * pc, BAND_FEET * qc)
            blocked |= (inner & _band_bits(stop, cell[:, 1:-1], centre_band - data.lowest_band,
                                           data.band_count)).any(axis=1)
        rise = rise[:, 0]
        low_feet, high_feet = np.minimum(source_feet, source_feet + rise), np.maximum(source_feet, source_feet + rise)
        for level, slab in data.slabs.items():
            crossing_slab = ~blocked & (low_feet < BAND_FEET * level) & (BAND_FEET * level <= high_feet)
            if not crossing_slab.any():
                continue
            chosen = np.flatnonzero(crossing_slab)
            hits = _slab_hits(slab, ox, oy, dx[chosen], dy[chosen],
                              BAND_FEET * level - source_feet + 0 * chosen, rise[chosen])
            blocked[chosen[hits]] = True
        clear = ~blocked
        answer = np.column_stack((tx[clear] + bounds[0], ty[clear] + bounds[1], tz[clear]))
        answer.setflags(write=False)
        results.append(answer)
    return results



def body_bands(start: WorldPosition, end: WorldPosition, arc: bool) -> range:
    """The bands a body moving from start to end occupies: along the ground (walking, pushed, falling, a connector)
    its own bands from the lower support to the higher; on a direct arc (flight, jump) the band of the higher
    endpoint's 6 ft sample, which it is carried in, over anything lower and under anything higher."""
    if arc:
        band = (BAND_FEET * max(start[2], end[2]) + SAMPLE_FEET) // BAND_FEET
        return range(band, band + 1)
    return range(min(start[2], end[2]), max(start[2], end[2]) + 1)


def line_steps(origin: WorldPosition, target: WorldPosition, source_feet: int | None = None,
               ) -> tuple[list[tuple[int, int, int, int, int, int, bool]], list[tuple[int, int, int]]]:
    """One line's exact steps under the rule `banded_visibility` applies to whole fields, for per-pair readers.

    The line runs from `source_feet` (else the origin's 6 ft sample) to the target's 6 ft sample. Returns
    (crossings, centres): each crossing as (x, y, next_x, next_y, band, direction index, corner), in order,
    `corner` marking an exact grid corner (next is then the diagonal cell and `direction` the x step); and
    each cell strictly between as (x, y, band) at the line's clamped centre fraction."""
    s = BAND_FEET * origin[2] + SAMPLE_FEET if source_feet is None else source_feet
    rise = BAND_FEET * target[2] + SAMPLE_FEET - s
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    adx, ady = abs(dx), abs(dy)
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    crossings: list[tuple[int, int, int, int, int, int, bool]] = []
    centres: list[tuple[int, int, int]] = []
    x, y, k, m = origin[0], origin[1], 1, 1
    entry: tuple[int, int] | None = None
    length2 = dx * dx + dy * dy
    while (x, y) != (target[0], target[1]):
        if ady == 0 or (adx and (2 * k - 1) * ady < (2 * m - 1) * adx):
            p, q, step, corner = 2 * k - 1, 2 * adx, (sx, 0), False
        elif adx == 0 or (2 * m - 1) * adx < (2 * k - 1) * ady:
            p, q, step, corner = 2 * m - 1, 2 * ady, (0, sy), False
        else:
            p, q, step, corner = 2 * k - 1, 2 * adx, (sx, sy), True
        if entry is not None:
            pc, qc = (x - origin[0]) * dx + (y - origin[1]) * dy, length2
            if pc * entry[1] < entry[0] * qc:
                pc, qc = entry
            if pc * q > p * qc:
                pc, qc = p, q
            centres.append((x, y, (s * qc + rise * pc) // (BAND_FEET * qc)))
        band = (s * q + rise * p) // (BAND_FEET * q)
        direction = CARDINAL_STEPS.index((step[0], 0) if corner else step)
        crossings.append((x, y, x + step[0], y + step[1], band, direction, corner))
        k += step[0] != 0
        m += step[1] != 0
        x, y, entry = x + step[0], y + step[1], (p, q)
    return crossings, centres


def slab_cells(origin: WorldPosition, target: WorldPosition, levels: Sequence[int],
               source_feet: int | None = None) -> list[tuple[int, int, int]]:
    """The floor cells (x, y, level) under the points where the line reaches each level's height; on a seam,
    every cell touching the point."""
    s = BAND_FEET * origin[2] + SAMPLE_FEET if source_feet is None else source_feet
    rise = BAND_FEET * target[2] + SAMPLE_FEET - s
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    found = []
    for level in levels:
        num = BAND_FEET * level - s
        if not (min(0, rise) < num <= max(0, rise)) or rise == 0:
            continue
        axes = []
        for start, delta in ((origin[0], dx), (origin[1], dy)):
            top, base = 2 * delta * num + rise, 2 * rise
            if base < 0:
                top, base = -top, -base
            cell = top // base
            axes.append((start + cell - 1, start + cell) if top % base == 0 else (start + cell,))
        found.extend((x, y, level) for x in axes[0] for y in axes[1])
    return found
