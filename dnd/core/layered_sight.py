"""One line rule through stacked supports: every line's supercover route, each step read in its own height band.

A line runs from a source height to each target's 6 ft sample. Every step of its supercover route is read in
the band the line is in there: the crossing (an edge, or a corner's bridges) at its crossing fraction, the
centre of the cell it leaves at the fraction where the line passes that centre, clamped to the cell. A floor
stops the line where the line reaches its height over it. Heights are whole feet and fractions are integer
ratios, so every band boundary and every cell seam is exact. No angular calculation and no full 3D.

The blocking facts are a `LineStore` per channel, kept current by the map's writes; the routes' shapes (cell
offsets, step kinds, fractions) are `route_geometry`, kept within a radius. A query only gathers: `lines_clear`.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Optional, Sequence

import numpy as np

from dnd.core.geometry import ROUTE_STEP_SHIFT, ROUTE_TABLE_RADIUS, STEP_ALONG_X, STEP_ALONG_Y, STEP_DIAGONAL, supercover_route_steps
from dnd.core.view import CARDINAL_STEPS, ENTRY_STEPS
from dnd.types.position import WorldPosition

BAND_FEET = 5
SAMPLE_FEET = 6

def sample_feet(z):
    """The height in feet of the 6 ft sample above a support at level z (ints or arrays)."""
    return BAND_FEET * z + SAMPLE_FEET


def storey(z: int) -> tuple[int, int]:
    """The bands of a support's storey: its own and its sample's (Z, Z + 1)."""
    return z, z + 1


# Shifts packing a cell's ENTRY_STEPS entry bits (`crossing_layers`) into one byte.
ENTRY_BITS = np.arange(len(ENTRY_STEPS), dtype=np.uint8)[:, None, None]
ENTRY_BITS.setflags(write=False)

# The entry bit of a step of each kind, per quadrant (2 * west + south) of its line; the origin and the padding
# (STEP_NONE) read none.
_ENTRY_MASK = np.zeros((4, 4), dtype=np.uint8)
for _west in (0, 1):
    for _south in (0, 1):
        _sx, _sy = (-1 if _west else 1), (-1 if _south else 1)
        _ENTRY_MASK[2 * _west + _south, STEP_ALONG_X] = 1 << ENTRY_STEPS.index((_sx, 0))
        _ENTRY_MASK[2 * _west + _south, STEP_ALONG_Y] = 1 << ENTRY_STEPS.index((0, _sy))
        _ENTRY_MASK[2 * _west + _south, STEP_DIAGONAL] = 1 << ENTRY_STEPS.index((_sx, _sy))
_ENTRY_MASK.setflags(write=False)
_ENTRY_MASK_FLAT = _ENTRY_MASK.ravel()


@dataclass(slots=True)
class LineStore:
    """One channel's blocking facts over a box (x0, y0 its first cell), per band from `lowest` (index 0; supports
    below the ground make it negative) up, the last band holding none:
    `entries`, bit k set when a route entering the cell by ENTRY_STEPS[k] is blocked by the crossing (its edge, or a
    corner with no open bridge, `crossing_layers`); `stops`, 1 when the cell's centre stops the channel in that band
    (a blocking centre, or a cell with no ground support in bands 0 and 1)."""
    x0: int
    y0: int
    entries: np.ndarray
    stops: np.ndarray
    lowest: int = 0


@dataclass(frozen=True, slots=True)
class RouteGeometry:
    """Routes to endpoints (dx, dy) with dx, dy >= 0, one row each, per step: the cell offsets, the
    step kind, the crossing fraction p / q (0 / 1 off the crossings), the clamped centre fraction pc / qc and 1 for a
    cell strictly between (0 / 1 and 0 elsewhere); and each route's length. A route in another quadrant is the same
    steps with signed offsets (the stepping rule is symmetric)."""
    off_x: np.ndarray
    off_y: np.ndarray
    kind: np.ndarray
    p: np.ndarray
    q: np.ndarray
    pc: np.ndarray
    qc: np.ndarray
    between: np.ndarray
    lengths: np.ndarray


# Radius in cells of the kept route geometry: the perception reach (`ROUTE_TABLE_RADIUS`). Its rows are filled
# when first asked for, so it holds only the routes queries use (at most 81 x 81 routes of 161 steps, about 15 MB);
# a longer line's route is built for the endpoints asked, by the same stepping rule.
ROUTE_GEOMETRY_RADIUS = ROUTE_TABLE_RADIUS


def _route_geometry(dx: np.ndarray, dy: np.ndarray) -> RouteGeometry:
    """The routes from the origin to the endpoints (dx, dy), all >= 0, row k for endpoint k, with their step
    fractions."""
    radius = max(1, int(dx.max(initial=0)), int(dy.max(initial=0)))
    routes, lengths = supercover_route_steps(dx, dy, radius)
    frame = 2 * radius + 1
    cell, kind = routes >> ROUTE_STEP_SHIFT, routes & ((1 << ROUTE_STEP_SHIFT) - 1)
    steps = np.arange(routes.shape[1])[None, :]
    inside = steps < lengths[:, None]
    off_x, off_y = np.where(inside, cell // frame - radius, 0), np.where(inside, cell % frame - radius, 0)
    dx, dy = dx[:, None], dy[:, None]
    along_y = kind == STEP_ALONG_Y
    crossing = inside & (steps >= 1)
    # The crossing fraction of the step into each cell (a corner: its x crossing).
    p = np.where(crossing, np.where(along_y, 2 * off_y - 1, 2 * off_x - 1), 0)
    q = np.where(crossing, np.maximum(np.where(along_y, 2 * dy, 2 * dx), 1), 1)
    # A cell strictly between: the line passes its centre at (offset . d) / |d|^2, clamped between the crossing
    # entering it and the one leaving it.
    pc = off_x * dx + off_y * dy
    qc = np.broadcast_to(np.maximum(dx * dx + dy * dy, 1), pc.shape).copy()
    px, qx = np.roll(p, -1, axis=1), np.roll(q, -1, axis=1)
    low = pc * q < p * qc
    pc, qc = np.where(low, p, pc), np.where(low, q, qc)
    high = pc * qx > px * qc
    pc, qc = np.where(high, px, pc), np.where(high, qx, qc)
    between = crossing & (steps < lengths[:, None] - 1)
    return RouteGeometry(off_x.astype(np.int16), off_y.astype(np.int16), kind.astype(np.uint8),
                         p.astype(np.int32), q.astype(np.int32), np.where(between, pc, 0).astype(np.int32),
                         np.where(between, qc, 1).astype(np.int32), between.astype(np.uint8), lengths.astype(np.int32))


# Columns of dx built together for the kept geometry: few stepping passes, a small transient peak.
KEPT_GEOMETRY_CHUNK = 9


@lru_cache(maxsize=1)
def _kept_route_geometry() -> RouteGeometry:
    """The kept geometry, row dx * (R + 1) + dy for 0 <= dx, dy <= R (R = ROUTE_GEOMETRY_RADIUS), built whole on
    first use (KEPT_GEOMETRY_CHUNK columns of dx at a time), its padding steps included."""
    side = ROUTE_GEOMETRY_RADIUS + 1
    starts = range(0, side, KEPT_GEOMETRY_CHUNK)
    parts = [_route_geometry(np.repeat(np.arange(start, min(start + KEPT_GEOMETRY_CHUNK, side)), side),
                             np.tile(np.arange(side), min(KEPT_GEOMETRY_CHUNK, side - start))) for start in starts]
    width = 2 * ROUTE_GEOMETRY_RADIUS + 1

    def stacked(columns: list[np.ndarray], dtype: type, pad: int) -> np.ndarray:
        kept = np.full((side * side, width), pad, dtype=dtype)
        for start, values in zip(starts, columns):
            kept[start * side:start * side + values.shape[0], :values.shape[1]] = values
        kept.flags.writeable = False
        return kept

    lengths = np.concatenate([part.lengths for part in parts]).astype(np.int32)
    lengths.flags.writeable = False
    return RouteGeometry(stacked([part.off_x for part in parts], np.int16, 0),
                         stacked([part.off_y for part in parts], np.int16, 0),
                         stacked([part.kind for part in parts], np.uint8, 0),
                         stacked([part.p for part in parts], np.int16, 0),
                         stacked([part.q for part in parts], np.int16, 1),
                         stacked([part.pc for part in parts], np.int16, 0),
                         stacked([part.qc for part in parts], np.int16, 1),
                         stacked([part.between for part in parts], np.uint8, 0), lengths)


def route_geometry(dx: np.ndarray, dy: np.ndarray) -> tuple[RouteGeometry, np.ndarray]:
    """The route geometry holding the routes to the endpoints (dx, dy), all >= 0, and each endpoint's row in it:
    the kept geometry within its radius, else one built for the endpoints asked (each distinct one once)."""
    if int(dx.max(initial=0)) <= ROUTE_GEOMETRY_RADIUS and int(dy.max(initial=0)) <= ROUTE_GEOMETRY_RADIUS:
        return _kept_route_geometry(), dx * (ROUTE_GEOMETRY_RADIUS + 1) + dy
    pairs, rows = np.unique(np.stack((dx, dy)), axis=1, return_inverse=True)
    return _route_geometry(pairs[0], pairs[1]), rows.reshape(-1)


def step_bands(base: np.ndarray, scale: int, lowest: int, source_feet: np.ndarray, target_feet: np.ndarray,
               p_table: np.ndarray, q_table: np.ndarray, rows: np.ndarray, steps: slice) -> np.ndarray:
    """`base` (one row per line, one column per route step) plus `scale` times the band each line is in at those
    steps, counted from `lowest`: its start band, raised (or lowered) past each band boundary (every 5 ft) its
    height has crossed by then, its height there being source plus p / q of its rise (route tables at `rows`,
    `steps`). A pass per boundary moves the steps past it on the lines that cross it; exact integer comparisons,
    so a boundary is never missed."""
    start = (source_feet // BAND_FEET).astype(np.int32)
    end = (target_feet // BAND_FEET).astype(np.int32)
    sign, crossings = np.sign(end - start).astype(np.int32), np.abs(end - start)
    placed = base + ((start - lowest) * scale)[:, None]
    crossing = np.flatnonzero(crossings)
    if crossing.size:
        p, q = p_table[rows[crossing], steps], q_table[rows[crossing], steps]
        sign_c = sign[crossing]
        # sign * height (in 1 / q feet), one more on a rising line: then "crossed" is one strict comparison.
        signed = (sign_c[:, None] * (source_feet[crossing].astype(np.int32)[:, None] * q
                                     + (target_feet - source_feet)[crossing].astype(np.int32)[:, None] * p)
                  + (sign_c > 0)[:, None])
        for passed in range(1, int(crossings.max()) + 1):
            on = crossings[crossing] >= passed
            line = crossing[on]
            # This pass's boundary per line: rising, start + passed; falling, the bottom of the band it leaves.
            boundary = sign_c[on] * BAND_FEET * (start[line] + sign_c[on] * passed + (sign_c[on] < 0))
            placed[line] += (sign_c[on] * scale)[:, None] * (signed[on] > boundary[:, None] * q[on])
    return placed


def lines_clear(store: LineStore, origin_x: np.ndarray, origin_y: np.ndarray, source_feet: np.ndarray,
                target_x: np.ndarray, target_y: np.ndarray, target_feet: np.ndarray,
                slabs: dict[int, tuple[np.ndarray, Optional[np.ndarray], int, int]]) -> np.ndarray:
    """Whether each line, from (origin_x, origin_y) at `source_feet` to (target_x, target_y) at `target_feet` (a
    support's 6 ft sample), is clear: no crossing blocked in its band, no centre strictly between stopping in its
    band, no floor where the line reaches that floor's height (`slabs_clear`). Positions are map coordinates inside
    the store's box, whose bands cover every height the lines pass.

    Per origin, the store's bits around it are laid once into frames, one per band its lines span (`_frames`); a
    step is then one read at its route code (`route_codes`), shifted to the frame of the band it is in
    (`step_bands`)."""
    blocked = np.zeros(len(origin_x), dtype=bool)
    # The lines by origin: one sort of the origins' cell keys, cut where the key changes.
    key = (origin_x.astype(np.int64) << 32) + origin_y.astype(np.int64)
    order = np.argsort(key, kind="stable")
    bounds = np.concatenate(([0], np.flatnonzero(np.diff(key[order])) + 1, [len(order)]))
    for first, last in zip(bounds[:-1], bounds[1:]):
        lines = order[first:last]
        origin = order[first]
        blocked[lines] = _origin_lines_blocked(store, int(origin_x[origin]), int(origin_y[origin]),
                                               source_feet[lines], target_x[lines], target_y[lines],
                                               target_feet[lines])
    rows = np.flatnonzero(~blocked)
    blocked[rows] = ~slabs_clear(origin_x[rows], origin_y[rows], source_feet[rows], target_x[rows], target_y[rows],
                                 target_feet[rows], slabs)
    return ~blocked


def _origin_lines_blocked(store: LineStore, ox: int, oy: int, source_feet: np.ndarray, target_x: np.ndarray,
                          target_y: np.ndarray, target_feet: np.ndarray) -> np.ndarray:
    """`lines_clear`'s crossings and centres for the lines of one origin, by their route codes (`route_codes`):
    step k's code read in the entry frames at the band of its crossing; and, for each cell k strictly between,
    step k + 1's code read in the left-stop frames (the cell that step leaves is cell k) at the band of cell k's
    centre. The origin is never read as left, nor the target (no step leaves it)."""
    dx, dy = target_x - ox, target_y - oy
    routes, rows = route_geometry(np.abs(dx), np.abs(dy))
    reach = max(1, int(np.abs(dx).max(initial=0)), int(np.abs(dy).max(initial=0)))
    radius = ROUTE_GEOMETRY_RADIUS if reach <= ROUTE_GEOMETRY_RADIUS else reach
    span = int(routes.lengths[rows].max(initial=1))
    codes = route_codes(dx, dy, routes, rows, radius, span)
    low = int(min(source_feet.min(), target_feet.min())) // BAND_FEET
    high = int(max(source_feet.max(), target_feet.max())) // BAND_FEET
    entries, left_stops = _frames(store, ox, oy, radius, reach, low, high)
    index = step_bands(codes, entries.shape[1], low, source_feet, target_feet, routes.p, routes.q, rows,
                       slice(0, span))
    blocked = entries.reshape(-1).take(index).any(axis=1)
    if span > 2:
        inner = step_bands(codes[:, 2:span], left_stops.shape[1], low, source_feet, target_feet, routes.pc,
                           routes.qc, rows, slice(1, span - 1))
        blocked |= left_stops.reshape(-1).take(inner).any(axis=1)
    return blocked


def _frames(store: LineStore, ox: int, oy: int, radius: int, reach: int, low: int, high: int
            ) -> tuple[np.ndarray, np.ndarray]:
    """One origin's frames over route codes (frame cell (dx + radius) * (2 radius + 1) + (dy + radius), times
    four, plus the step kind), one row per band from `low` to `high`, each ending in one empty slot: entries,
    whether a route entering the cell by that kind is blocked (the store's bit for the step on the origin's side:
    east of it the east step, and so on); left stops, whether the cell that step leaves stops at its centre. Only
    the cells within `reach` of the origin are laid."""
    side = 2 * radius + 1
    entries = np.zeros((high - low + 1, side * side * 4 + 1), dtype=bool)
    left_stops = np.zeros((high - low + 1, side * side * 4 + 1), dtype=bool)
    bands, width, height = store.entries.shape
    x0, y0 = max(store.x0, ox - reach), max(store.y0, oy - reach)
    x1, y1 = min(store.x0 + width, ox + reach + 1), min(store.y0 + height, oy + reach + 1)
    part = (slice(x0 - store.x0, x1 - store.x0), slice(y0 - store.y0, y1 - store.y0))
    frame = (slice(x0 - ox + radius, x1 - ox + radius), slice(y0 - oy + radius, y1 - oy + radius))
    # The window's cells west / east of the origin's column, south / north of its row, and the cells a step
    # toward them leaves (one back toward the origin).
    sides_x = ((-1, slice(0, ox - x0), slice(1, ox - x0 + 1)),
               (1, slice(ox - x0 + 1, x1 - x0), slice(ox - x0, x1 - x0 - 1)))
    sides_y = ((-1, slice(0, oy - y0), slice(1, oy - y0 + 1)),
               (1, slice(oy - y0 + 1, y1 - y0), slice(oy - y0, y1 - y0 - 1)))
    for row, band in enumerate(range(low, high + 1)):
        layer = band - store.lowest
        if not 0 <= layer < bands:
            continue
        bits = store.entries[layer][part]
        stop = store.stops[layer][part] != 0
        laid = entries[row, :-1].reshape(side, side, 4)[frame]
        left = left_stops[row, :-1].reshape(side, side, 4)[frame]
        for sx, xs, from_xs in sides_x:
            laid[xs, :, STEP_ALONG_X] = (bits[xs, :] >> ENTRY_STEPS.index((sx, 0))) & 1
            left[xs, :, STEP_ALONG_X] = stop[from_xs, :]
            for sy, ys, from_ys in sides_y:
                laid[xs, ys, STEP_DIAGONAL] = (bits[xs, ys] >> ENTRY_STEPS.index((sx, sy))) & 1
                left[xs, ys, STEP_DIAGONAL] = stop[from_xs, from_ys]
        for sy, ys, from_ys in sides_y:
            laid[:, ys, STEP_ALONG_Y] = (bits[:, ys] >> ENTRY_STEPS.index((0, sy))) & 1
            left[:, ys, STEP_ALONG_Y] = stop[:, from_ys]
    return entries, left_stops


def _route_code_rows(dx: np.ndarray, dy: np.ndarray, routes: RouteGeometry, rows: np.ndarray, radius: int
                     ) -> np.ndarray:
    """The routes to (dx, dy) (their quadrant `rows` of `routes`) as codes in a frame of `radius` (`_frames`):
    per step, the cell it enters times four plus its step kind; the frame's empty slot for the origin and the
    padding."""
    side = 2 * radius + 1
    cell = ((np.where(dx < 0, -1, 1)[:, None] * routes.off_x[rows].astype(np.int32) + radius) * side
            + np.where(dy < 0, -1, 1)[:, None] * routes.off_y[rows].astype(np.int32) + radius)
    kind = routes.kind[rows].astype(np.int32)
    return np.where(kind != 0, cell * 4 + kind, side * side * 4)


@lru_cache(maxsize=1)
def _kept_route_codes() -> np.ndarray:
    """The route codes of every (dx, dy) within ROUTE_GEOMETRY_RADIUS, row (dx + R) * (2R + 1) + (dy + R), built
    whole on first use from the kept geometry."""
    side = 2 * ROUTE_GEOMETRY_RADIUS + 1
    offsets = np.arange(side) - ROUTE_GEOMETRY_RADIUS
    dx, dy = np.repeat(offsets, side), np.tile(offsets, side)
    codes = _route_code_rows(dx, dy, _kept_route_geometry(),
                             np.abs(dx) * (ROUTE_GEOMETRY_RADIUS + 1) + np.abs(dy), ROUTE_GEOMETRY_RADIUS)
    codes = codes.astype(np.int32)
    codes.flags.writeable = False
    return codes


def route_codes(dx: np.ndarray, dy: np.ndarray, routes: RouteGeometry, rows: np.ndarray, radius: int, span: int
                ) -> np.ndarray:
    """The codes (`_route_code_rows`) of the first `span` steps of the routes to (dx, dy), whose quadrant rows of
    `routes` are `rows`: kept within ROUTE_GEOMETRY_RADIUS, built for the endpoints beyond it."""
    if radius != ROUTE_GEOMETRY_RADIUS:
        return _route_code_rows(dx, dy, routes, rows, radius)[:, :span]
    side = 2 * ROUTE_GEOMETRY_RADIUS + 1
    return _kept_route_codes()[:, :span][(dx + ROUTE_GEOMETRY_RADIUS) * side + (dy + ROUTE_GEOMETRY_RADIUS)]


def frame_routes(dx: np.ndarray, dy: np.ndarray) -> tuple[np.ndarray, RouteGeometry, np.ndarray]:
    """The routes to (dx, dy), each within ROUTE_GEOMETRY_RADIUS, as the frame cells of that radius their steps
    enter ((dx + R) * (2R + 1) + (dy + R)), one row per route as long as the longest; (2R + 1) ** 2 for the
    origin's step and past a route's end (`route_codes`). With the route geometry and each route's row in it, for
    the steps' bands (`step_bands`)."""
    routes, rows = route_geometry(np.abs(dx), np.abs(dy))
    span = int(routes.lengths[rows].max(initial=1))
    return route_codes(dx, dy, routes, rows, ROUTE_GEOMETRY_RADIUS, span) >> 2, routes, rows


def cells_between(origin_x: np.ndarray, origin_y: np.ndarray, source_feet: np.ndarray, target_x: np.ndarray,
                  target_y: np.ndarray, target_feet: np.ndarray
                  ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Each line's cells strictly between its ends, in order, with the band the line passes each centre in: the
    centres `lines_clear` reads. Returns x, y and band, line after line, and each line's count."""
    dx, dy = target_x - origin_x, target_y - origin_y
    routes, rows = route_geometry(np.abs(dx), np.abs(dy))
    span = int(routes.lengths[rows].max(initial=1))
    if span <= 2:
        none = np.zeros(0, dtype=np.int64)
        return none, none, none, np.zeros(len(dx), dtype=np.int64)
    sign_x = np.where(dx < 0, -1, 1).astype(np.int32)[:, None]
    sign_y = np.where(dy < 0, -1, 1).astype(np.int32)[:, None]
    xs = origin_x.astype(np.int32)[:, None] + sign_x * routes.off_x[rows, 1:span - 1]
    ys = origin_y.astype(np.int32)[:, None] + sign_y * routes.off_y[rows, 1:span - 1]
    band = step_bands(np.zeros(xs.shape, dtype=np.int32), 1, 0, source_feet, target_feet, routes.pc, routes.qc, rows,
                      slice(1, span - 1))
    between = routes.between[rows, 1:span - 1].astype(bool)
    return (xs[between].astype(np.int64), ys[between].astype(np.int64), band[between].astype(np.int64),
            between.sum(axis=1))


def slabs_clear(origin_x: np.ndarray, origin_y: np.ndarray, source_feet: np.ndarray, target_x: np.ndarray,
                target_y: np.ndarray, target_feet: np.ndarray,
                slabs: dict[int, tuple[np.ndarray, Optional[np.ndarray], int, int]]) -> np.ndarray:
    """Whether each line crosses no floor where it reaches that floor's height: per level, its supports, the
    see-through ones among them that let it pass (None: none), and the grids' first cell."""
    clear = np.ones(origin_x.shape, dtype=bool)
    dx, dy = target_x - origin_x, target_y - origin_y
    rise = target_feet - source_feet
    low, high = np.minimum(source_feet, target_feet), np.maximum(source_feet, target_feet)
    for level, (supports, see_through, x0, y0) in slabs.items():
        crossing = clear & (low < BAND_FEET * level) & (BAND_FEET * level <= high)
        if crossing.any():
            chosen = np.flatnonzero(crossing)
            clear[chosen[_slab_hits(supports, see_through, origin_x[chosen] - x0, origin_y[chosen] - y0,
                                    dx[chosen], dy[chosen], BAND_FEET * level - source_feet[chosen],
                                    rise[chosen])]] = False
    return clear


def _slab_points(dx: np.ndarray, dy: np.ndarray, num: np.ndarray, rise: np.ndarray
                 ) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """The floor cells under each line's crossing point (dx, dy) * num / rise, as offsets from its origin: the
    cell holding the point, and on a seam every cell touching it (offset x, offset y, whether it applies)."""
    cells = []
    for delta in (dx, dy):
        # Cell i spans [i - 1/2, i + 1/2]: the crossing coordinate plus 1/2, as a ratio with a positive base.
        top, base = 2 * delta * num + rise, 2 * rise
        top, base = np.where(base < 0, -top, top), np.abs(base)
        cells.append((np.floor_divide(top, base), (top % base) == 0))
    (cx, seam_x), (cy, seam_y) = cells
    return [(cx - shift_x, cy - shift_y, use_x & use_y)
            for shift_x, use_x in ((0, np.ones(cx.shape, dtype=bool)), (1, seam_x))
            for shift_y, use_y in ((0, np.ones(cy.shape, dtype=bool)), (1, seam_y))]


def _slab_hits(supports: np.ndarray, clear: Optional[np.ndarray], ox: np.ndarray, oy: np.ndarray, dx: np.ndarray,
               dy: np.ndarray, num: np.ndarray, rise: np.ndarray) -> np.ndarray:
    """Whether a floor cell under the crossing point (`_slab_points`) is a support that is not see-through."""
    hits = np.zeros(dx.shape, dtype=bool)
    width, height = supports.shape
    for off_x, off_y, use in _slab_points(dx, dy, num, rise):
        x, y = ox + off_x, oy + off_y
        inside = use & (x >= 0) & (x < width) & (y >= 0) & (y < height)
        solid = supports[x[inside], y[inside]]
        if clear is not None:
            solid = solid & ~clear[x[inside], y[inside]]
        hits[inside] |= solid
    return hits


def body_bands(start: WorldPosition, end: WorldPosition, arc: bool) -> range:
    """The bands a body moving from start to end occupies: along the ground (walking, pushed, falling, a connector)
    its own bands from the lower support to the higher; on a direct arc (flight, jump) the band of the higher
    endpoint's 6 ft sample, which it is carried in, over anything lower and under anything higher."""
    if arc:
        band = (BAND_FEET * max(start[2], end[2]) + SAMPLE_FEET) // BAND_FEET
        return range(band, band + 1)
    return range(min(start[2], end[2]), max(start[2], end[2]) + 1)


@lru_cache(maxsize=16384)
def _route_row(dx: int, dy: int) -> tuple[tuple[int, ...], ...]:
    """One route of the route geometry (dx, dy >= 0) as tuples, for per-pair readers: offsets, step kinds, crossing
    and centre fractions."""
    routes, rows = route_geometry(np.array([dx]), np.array([dy]))
    row = int(rows[0])
    length = int(routes.lengths[row])
    return tuple(tuple(array[row, :length].tolist()) for array in (
        routes.off_x, routes.off_y, routes.kind, routes.p, routes.q, routes.pc, routes.qc))


def line_steps(origin: WorldPosition, target: WorldPosition, source_feet: int | None = None,
               ) -> tuple[list[tuple[int, int, int, int, int, int, bool]], list[tuple[int, int, int]]]:
    """One line's steps under the rule `lines_clear` applies to whole fields (the same route geometry and
    fractions), for per-pair readers.

    The line runs from `source_feet` (else the origin's 6 ft sample) to the target's 6 ft sample. Returns
    (crossings, centres): each crossing as (x, y, next_x, next_y, band, direction index, corner), in order,
    `corner` marking an exact grid corner (next is then the diagonal cell and `direction` the x step); and
    each cell strictly between as (x, y, band) at the line's clamped centre fraction."""
    feet = sample_feet(origin[2]) if source_feet is None else source_feet
    rise = sample_feet(target[2]) - feet
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    off_x, off_y, kinds, ps, qs, pcs, qcs = _route_row(abs(dx), abs(dy))
    length = len(off_x)
    sign_x, sign_y = (-1 if dx < 0 else 1), (-1 if dy < 0 else 1)
    xs = [origin[0] + sign_x * offset for offset in off_x]
    ys = [origin[1] + sign_y * offset for offset in off_y]
    crossings: list[tuple[int, int, int, int, int, int, bool]] = []
    centres: list[tuple[int, int, int]] = []
    for k in range(1, length):
        step = (xs[k] - xs[k - 1], ys[k] - ys[k - 1])
        corner = kinds[k] == STEP_DIAGONAL
        direction = CARDINAL_STEPS.index((step[0], 0) if corner else step)
        crossings.append((xs[k - 1], ys[k - 1], xs[k], ys[k], (feet * qs[k] + rise * ps[k]) // (BAND_FEET * qs[k]),
                          direction, corner))
        if k < length - 1:
            centres.append((xs[k], ys[k], (feet * qcs[k] + rise * pcs[k]) // (BAND_FEET * qcs[k])))
    return crossings, centres


def slab_cells(origin: WorldPosition, target: WorldPosition, levels: Sequence[int],
               source_feet: int | None = None) -> list[tuple[int, int, int]]:
    """The floor cells (x, y, level) under the points where the line reaches each level's height (`_slab_points`,
    as `slabs_clear` reads them); on a seam, every cell touching the point."""
    feet = sample_feet(origin[2]) if source_feet is None else source_feet
    rise = sample_feet(target[2]) - feet
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    found = []
    for level in levels:
        num = BAND_FEET * level - feet
        if not (min(feet, feet + rise) < BAND_FEET * level <= max(feet, feet + rise)):
            continue
        for off_x, off_y, use in _slab_points(np.array([dx]), np.array([dy]), np.array([num]), np.array([rise])):
            if use[0]:
                found.append((origin[0] + int(off_x[0]), origin[1] + int(off_y[0]), level))
    return found
