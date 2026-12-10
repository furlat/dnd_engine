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

from dnd.core.geometry import (BAND_FEET, ROUTE_STEP_SHIFT, ROUTE_TABLE_RADIUS, STEP_ALONG_X, STEP_ALONG_Y, STEP_DIAGONAL,
    supercover_route_steps)
from dnd.core.view import CARDINAL_STEPS, DIAGONAL_CROSSINGS, ENTRY_STEPS
from dnd.types.position import WorldPosition

SAMPLE_FEET = 6

def sample_feet(z):
    """The height in feet of the 6 ft sample above a support at level z (ints or arrays)."""
    return BAND_FEET * z + SAMPLE_FEET


def storey(z: int) -> tuple[int, int]:
    """The bands of a support's storey: its own and its sample's (Z, Z + 1)."""
    return z, z + 1


# A store cell's read slots: one per ENTRY_STEPS step, then NO_READ, always False (the origin's step and padding).
READ_SLOTS = len(ENTRY_STEPS) + 1
NO_READ = len(ENTRY_STEPS)

# The read slot of a step of each kind, per quadrant (2 * west + south) of its line; STEP_NONE reads NO_READ.
_STEP_SLOT = np.full((4, 4), NO_READ, dtype=np.int32)
for _west in (0, 1):
    for _south in (0, 1):
        _sx, _sy = (-1 if _west else 1), (-1 if _south else 1)
        _STEP_SLOT[2 * _west + _south, STEP_ALONG_X] = ENTRY_STEPS.index((_sx, 0))
        _STEP_SLOT[2 * _west + _south, STEP_ALONG_Y] = ENTRY_STEPS.index((0, _sy))
        _STEP_SLOT[2 * _west + _south, STEP_DIAGONAL] = ENTRY_STEPS.index((_sx, _sy))
_STEP_SLOT.setflags(write=False)

# A store cell's slots, three groups of READ_SLOTS: both reads at once (entry or left stop), the entry read alone,
# the left-stop read alone.
CELL_SLOTS = 3 * READ_SLOTS
ENTRY_SLOTS = READ_SLOTS
LEFT_SLOTS = 2 * READ_SLOTS
# Packed uint32 word layout per cell:
#   bits  0..7 : BOTH   (entry | left, ENTRY_STEPS[0..7])
#   bits  9..16: ENTRY  (ENTRY_SLOTS + k)
#   bits 18..25: LEFT   (LEFT_SLOTS + k)
#   bit  27    : STOP_WORD_BIT (centre stop)
#   bits 28..29: DIAG_WORD_SHIFT (DIAG_RISING=1, DIAG_FALLING=2)
STOP_WORD_BIT = np.uint32(1 << 27)
DIAG_WORD_SHIFT = 28
DIAG_WORD_MASK = np.uint32(0b11 << DIAG_WORD_SHIFT)
BOTH_BITS_MASK = np.uint32((1 << NO_READ) - 1)
ENTRY_BITS_MASK = np.uint32(((1 << NO_READ) - 1) << ENTRY_SLOTS)
LEFT_BITS_MASK = np.uint32(((1 << NO_READ) - 1) << LEFT_SLOTS)

_STEP_MASK = np.where(_STEP_SLOT < NO_READ, np.uint32(1) << _STEP_SLOT.astype(np.uint32), np.uint32(0)).astype(np.uint32)
_STEP_MASK.setflags(write=False)

# Row strides are multiples of this many cells, so stores of nearby heights share a code table.
STRIDE_STEP = 32
FRAME_SIDE = 2 * ROUTE_TABLE_RADIUS + 1


@dataclass(slots=True)
class LineStore:
    """One channel's blocking facts over a box (x0, y0 its first cell, `width` x `height` cells), per band from
    `lowest` (index 0; supports below the ground make it negative) up, the last band holding none; cell (x, y) of
    band index b uses slab `band_slot[b]` (0 is the shared empty zero-slab) at row x, column y of `stride`
    (`line_store_stride`; a code table is kept per stride).
    `words`, uint32 bitmask per cell: bits 0..7 BOTH (entry | left for ENTRY_STEPS[k]), bits 9..16 ENTRY alone,
    bits 18..25 LEFT alone, bit 27 centre STOP (`STOP_WORD_BIT`), bits 28..29 diagonal blockers (`DIAG_RISING`,
    `DIAG_FALLING`); `has_diagonals` whether any was ever written; `diagonal_index`, once read until the next write,
    where they are (`_diagonal_index`)."""
    x0: int
    y0: int
    width: int
    height: int
    stride: int
    band_count: int
    band_slot: np.ndarray
    words: np.ndarray
    lowest: int = 0
    slab_count: int = 1
    has_diagonals: bool = False
    diagonal_index: Optional[tuple[np.ndarray, Optional[tuple[int, int, int, int]]]] = None


def line_store_stride(height: int) -> int:
    """The row stride of a store `height` cells tall: the height rounded up to a multiple of STRIDE_STEP."""
    return max(STRIDE_STEP, -(-height // STRIDE_STEP) * STRIDE_STEP)


def new_line_store(x0: int, y0: int, width: int, height: int, bands: int, lowest: int = 0,
                   *, slab_capacity: int = 16) -> LineStore:
    """An empty store over the box, `bands` bands from `lowest` (the last holding none)."""
    stride = line_store_stride(height)
    cap = max(2, min(max(bands, 2), slab_capacity))
    return LineStore(
        x0, y0, width, height, stride, bands,
        np.zeros(bands, dtype=np.int32),
        np.zeros((cap, width, stride), dtype=np.uint32),
        lowest,
    )


def ensure_band_slab(store: LineStore, layer: int) -> int:
    """Return the active uint32 slab index for band `layer`, allocating on first write."""
    slot = int(store.band_slot[layer])
    if slot != 0:
        return slot
    slot = store.slab_count
    cap = store.words.shape[0]
    if slot >= cap:
        new_cap = min(max(store.band_count, slot + 1), max(cap + 16, slot + 1))
        grown = np.zeros((new_cap, store.width, store.stride), dtype=np.uint32)
        grown[:slot] = store.words[:slot]
        store.words = grown
    store.band_slot[layer] = slot
    store.slab_count = slot + 1
    return slot


def _diagonal_index(store: LineStore) -> tuple[np.ndarray, Optional[tuple[int, int, int, int]]]:
    """The cells holding a diagonal in any band: their count over each box from the store's first cell to (x, y)
    exclusive (a summed area table, (width + 1) x (height + 1)), and the map box around them (None: none)."""
    if store.diagonal_index is None:
        if store.slab_count <= 1:
            held = np.zeros((store.width, store.height), dtype=bool)
        else:
            held = ((store.words[1:store.slab_count, :, :store.height] & DIAG_WORD_MASK) != 0).any(axis=0)
        counts = np.zeros((store.width + 1, store.height + 1), dtype=np.int32)
        counts[1:, 1:] = held.cumsum(axis=0).cumsum(axis=1)
        xs, ys = np.nonzero(held)
        box = ((int(xs.min()) + store.x0, int(ys.min()) + store.y0, int(xs.max()) + store.x0, int(ys.max()) + store.y0)
               if xs.size else None)
        store.diagonal_index = (counts, box)
    return store.diagonal_index


def _near_diagonal_lines(store: LineStore, origin_x: np.ndarray, origin_y: np.ndarray, target_x: np.ndarray,
                         target_y: np.ndarray) -> np.ndarray:
    """The lines whose box (of their two cells, which holds every cell they pass) holds a diagonal: none when the
    batch's box misses the diagonals' box, else each line's box read in the summed table (`_diagonal_index`)."""
    counts, box = _diagonal_index(store)
    xs, ys = np.concatenate((origin_x, target_x)), np.concatenate((origin_y, target_y))
    if box is None or xs.max() < box[0] or xs.min() > box[2] or ys.max() < box[1] or ys.min() > box[3]:
        return np.zeros(0, dtype=np.intp)
    x_lo = np.minimum(origin_x, target_x) - store.x0
    x_hi = np.maximum(origin_x, target_x) - store.x0 + 1
    y_lo = np.minimum(origin_y, target_y) - store.y0
    y_hi = np.maximum(origin_y, target_y) - store.y0 + 1
    return np.flatnonzero(counts[x_hi, y_hi] - counts[x_lo, y_hi] - counts[x_hi, y_lo] + counts[x_lo, y_lo])


def write_line_store(store: LineStore, layer: int, box: tuple[int, int, int, int], entries: np.ndarray,
                     stops: np.ndarray, diags: np.ndarray) -> None:
    """Write a box of one band (index `layer`): its entry bits (one layer per ENTRY_STEPS step, `crossing_layers`),
    centre stops and diagonal blockers; then the left stops of the box and of the ring around it, which read those
    stops."""
    xs = slice(box[0] - store.x0, box[2] - store.x0 + 1)
    ys = slice(box[1] - store.y0, box[3] - store.y0 + 1)
    if xs.start >= xs.stop or ys.start >= ys.stop:
        return
    has_diag = bool(diags.any())
    if store.band_slot[layer] == 0 and not entries.any() and not stops.any() and not has_diag:
        return
    slot = ensure_band_slab(store, layer)
    slab = store.words[slot]
    entry_u8 = np.packbits(entries, axis=0, bitorder="little")[0]
    written_bits = (
        (entry_u8.astype(np.uint32) << ENTRY_SLOTS)
        | np.where(stops, STOP_WORD_BIT, np.uint32(0))
        | ((diags.astype(np.uint32) & np.uint32(0b11)) << DIAG_WORD_SHIFT)
    )
    keep_mask = ~(ENTRY_BITS_MASK | STOP_WORD_BIT | DIAG_WORD_MASK)
    slab[xs, ys] = (slab[xs, ys] & keep_mask) | written_bits
    store.has_diagonals |= has_diag
    store.diagonal_index = None
    ring = (max(xs.start - 1, 0), min(xs.stop + 1, store.width), max(ys.start - 1, 0), min(ys.stop + 1, store.height))
    rw, rh = ring[1] - ring[0], ring[3] - ring[2]
    left_mask = np.zeros((rw, rh), dtype=np.uint32)
    for entry_slot, (step_x, step_y) in enumerate(ENTRY_STEPS):
        # A cell of the ring whose left cell (one step back) lies in the store.
        x_lo, x_hi = max(ring[0], step_x), min(ring[1], store.width + step_x)
        y_lo, y_hi = max(ring[2], step_y), min(ring[3], store.height + step_y)
        if x_lo < x_hi and y_lo < y_hi:
            neighbor_stops = (slab[x_lo - step_x:x_hi - step_x, y_lo - step_y:y_hi - step_y] & STOP_WORD_BIT) != 0
            left_mask[x_lo - ring[0]:x_hi - ring[0], y_lo - ring[2]:y_hi - ring[2]] |= np.where(
                neighbor_stops, np.uint32(1 << (LEFT_SLOTS + entry_slot)), np.uint32(0)
            )
    near = slab[ring[0]:ring[1], ring[2]:ring[3]]
    both = ((near >> ENTRY_SLOTS) & BOTH_BITS_MASK) | (left_mask >> LEFT_SLOTS)
    near[...] = (near & ~(LEFT_BITS_MASK | BOTH_BITS_MASK)) | left_mask | both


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


@lru_cache(maxsize=1)
def _kept_route_rows() -> tuple[RouteGeometry, np.ndarray]:
    """The kept geometry, row dx * (R + 1) + dy for 0 <= dx, dy <= R (R = ROUTE_GEOMETRY_RADIUS), allocated as
    padding (`_kept_route_geometry` fills it), and the radius it is filled to (every route with max(dx, dy) up to
    it; -1 for none)."""
    rows, steps = (ROUTE_GEOMETRY_RADIUS + 1) ** 2, 2 * ROUTE_GEOMETRY_RADIUS + 1
    # Zeroed memory is touched only where rows are filled; the fractions' denominators pad with 1 (q, qc).
    return RouteGeometry(*(np.zeros((rows, steps), dtype=dtype) if pad == 0 else np.full((rows, steps), pad, dtype)
                           for dtype, pad in ((np.int16, 0), (np.int16, 0), (np.uint8, 0), (np.int16, 0),
                                              (np.int16, 1), (np.int16, 0), (np.int16, 1), (np.uint8, 0))),
                         np.zeros(rows, dtype=np.int32)), np.full(1, -1, dtype=np.int64)


def _grown_pairs(filled: int, radius: int) -> tuple[np.ndarray, np.ndarray]:
    """The endpoints (dx, dy), 0 <= dx, dy <= radius, with max(dx, dy) above `filled`: the band a kept table
    grows by."""
    dx, dy = np.divmod(np.arange((radius + 1) ** 2), radius + 1)
    grown = np.maximum(dx, dy) > filled
    return dx[grown], dy[grown]


def _kept_route_geometry(radius: int) -> RouteGeometry:
    """The kept geometry (`_kept_route_rows`), filled to at least `radius` (one band of radii at a time, so first
    use costs what the reach asked needs)."""
    kept, filled = _kept_route_rows()
    if filled[0] < radius:
        dx, dy = _grown_pairs(int(filled[0]), radius)
        built, rows = _route_geometry(dx, dy), dx * (ROUTE_GEOMETRY_RADIUS + 1) + dy
        span = built.off_x.shape[1]
        kept.off_x[rows, :span], kept.off_y[rows, :span], kept.kind[rows, :span] = built.off_x, built.off_y, built.kind
        kept.p[rows, :span], kept.q[rows, :span], kept.pc[rows, :span] = built.p, built.q, built.pc
        kept.qc[rows, :span], kept.between[rows, :span] = built.qc, built.between
        kept.lengths[rows] = built.lengths
        filled[0] = radius
    return kept


def route_geometry(dx: np.ndarray, dy: np.ndarray) -> tuple[RouteGeometry, np.ndarray]:
    """The route geometry holding the routes to the endpoints (dx, dy), all >= 0, and each endpoint's row in it:
    the kept geometry within its radius, else one built for the endpoints asked (each distinct one once)."""
    reach = max(int(dx.max(initial=0)), int(dy.max(initial=0)))
    if reach <= ROUTE_GEOMETRY_RADIUS:
        return _kept_route_geometry(reach), dx * (ROUTE_GEOMETRY_RADIUS + 1) + dy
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
        # The crossing lines, most boundaries first: the lines a pass moves are a leading slice.
        crossing = crossing[np.argsort(-crossings[crossing], kind="stable")]
        counts = crossings[crossing]
        p, q = p_table[rows[crossing], steps].astype(np.int32), q_table[rows[crossing], steps].astype(np.int32)
        sign_c, start_c = sign[crossing], start[crossing]
        # sign * height (in 1 / q feet), one more on a rising line: then "crossed" is one strict comparison.
        signed = (sign_c[:, None] * (source_feet[crossing].astype(np.int32)[:, None] * q
                                     + (target_feet - source_feet)[crossing].astype(np.int32)[:, None] * p)
                  + (sign_c > 0)[:, None])
        moved = np.zeros(signed.shape, dtype=np.int32)
        for passed in range(1, int(counts[0]) + 1):
            lines = int(np.searchsorted(-counts, -passed, side="right"))
            # This pass's boundary per line: rising, start + passed; falling, the bottom of the band it leaves.
            boundary = (sign_c[:lines] * BAND_FEET
                        * (start_c[:lines] + sign_c[:lines] * passed + (sign_c[:lines] < 0)))
            moved[:lines] += signed[:lines] > boundary[:, None] * q[:lines]
        placed[crossing] += (sign_c[:, None] * moved) * scale
    return placed


def lines_clear(store: LineStore, origin_x: np.ndarray, origin_y: np.ndarray, source_feet: np.ndarray,
                target_x: np.ndarray, target_y: np.ndarray, target_feet: np.ndarray,
                slabs: dict[int, tuple[np.ndarray, Optional[np.ndarray], int, int]]) -> np.ndarray:
    """Whether each line, from (origin_x, origin_y) at `source_feet` to (target_x, target_y) at `target_feet` (a
    support's 6 ft sample), is clear: no crossing blocked in its band, no centre strictly between stopping in its
    band, no floor where the line reaches that floor's height (`slabs_clear`). Positions are map coordinates inside
    the store's box, whose bands cover every height the lines pass.

    Every line of every origin at once: step k reads the store at its origin's cell plus its route offset
    (`store_codes`) at the band of its crossing via `band_slot`, masking its entry/both bit in the packed `uint32`
    word; for each cell k strictly between, when a band boundary parts cell k's centre from step k + 1's crossing,
    the left-stop bit is read at cell k's band and step k + 1 reads its entry bit alone."""
    dx, dy = target_x - origin_x, target_y - origin_y
    routes, rows = route_geometry(np.abs(dx), np.abs(dy))
    span = int(routes.lengths[rows].max(initial=1))
    cell_offsets, masks = store_codes(dx, dy, routes, rows, store.stride, span)
    plane_stride = store.width * store.stride
    origin_flat = ((origin_x - store.x0) * store.stride + (origin_y - store.y0)).astype(np.int32)
    cells = cell_offsets + origin_flat[:, None]
    start = (source_feet // BAND_FEET).astype(np.int32)
    end = (target_feet // BAND_FEET).astype(np.int32)
    sign, crossings = np.sign(end - start).astype(np.int32), np.abs(end - start)
    band_idx = np.broadcast_to((start - store.lowest)[:, None], cells.shape).copy()
    band_slot = store.band_slot
    words = store.words.reshape(-1)
    blocked = np.zeros(len(cells), dtype=bool)
    crossing = np.flatnonzero(crossings)
    if crossing.size:
        # The lines crossing band boundaries, most first: a boundary's pass moves a leading slice of them. Each
        # step moves past the boundaries its crossing has passed; a centre whose band is lower (rising) than the
        # next step's crossing is read apart, at its own band, and that step reads its entry alone.
        crossing = crossing[np.argsort(-crossings[crossing], kind="stable")]
        counts = crossings[crossing]
        sign_c, start_c = sign[crossing], start[crossing]
        source_c = source_feet[crossing].astype(np.int32)[:, None]
        rise_c = (target_feet - source_feet)[crossing].astype(np.int32)[:, None]
        q, qc = routes.q[rows[crossing], :span].astype(np.int32), routes.qc[rows[crossing], :span].astype(np.int32)
        # sign * height (in 1 / q feet), one more on a rising line: then "crossed" is one strict comparison.
        signed = sign_c[:, None] * (source_c * q + rise_c * routes.p[rows[crossing], :span]) + (sign_c > 0)[:, None]
        signed_c = (sign_c[:, None] * (source_c * qc + rise_c * routes.pc[rows[crossing], :span])
                    + (sign_c > 0)[:, None])
        moved = np.zeros(signed.shape, dtype=np.int32)
        moved_c = np.zeros(signed.shape, dtype=np.int32)
        for passed in range(1, int(counts[0]) + 1):
            lines = int(np.searchsorted(-counts, -passed, side="right"))
            # This pass's boundary per line: rising, start + passed; falling, the bottom of the band it leaves.
            boundary = (sign_c[:lines] * BAND_FEET
                        * (start_c[:lines] + sign_c[:lines] * passed + (sign_c[:lines] < 0)))[:, None]
            moved[:lines] += signed[:lines] > boundary * q[:lines]
            moved_c[:lines] += signed_c[:lines] > boundary * qc[:lines]
        band_idx[crossing] += sign_c[:, None] * moved
        if span > 2:
            # Cell k's centre (step k's centre fraction) against step k + 1's crossing.
            apart = moved[:, 2:span] - moved_c[:, 1:span - 1]
            line, step = np.nonzero(apart)
            if line.size:
                owner, step = crossing[line], step + 2
                both_mask = masks[owner, step] & BOTH_BITS_MASK
                masks[owner, step] = both_mask << ENTRY_SLOTS
                left_band = band_idx[owner, step] - sign_c[line] * apart[line, step - 2]
                left_words = words.take(band_slot[left_band] * plane_stride + cells[owner, step])
                blocked[owner[(left_words & (both_mask << LEFT_SLOTS)) != 0]] = True
    near = (_near_diagonal_lines(store, origin_x, origin_y, target_x, target_y) if store.has_diagonals and span > 2
            else np.zeros(0, dtype=np.intp))
    if near.size:
        # A cell strictly between holding a diagonal in its centre's band (as `_walk_line` reads it): the line crosses
        # it when the step entering it and the next one enter and leave on its two sides (`DIAGONAL_CROSSINGS`).
        diag_band = band_idx[near, 1:span - 1].copy()
        if crossing.size:
            # A line crossing band boundaries reads a centre at the bands its crossing has not passed yet.
            at = np.full(len(cells), -1, dtype=np.intp)
            at[crossing] = np.arange(crossing.size)
            at = at[near]
            moving = np.flatnonzero(at >= 0)
            if moving.size:
                lines_m = at[moving]
                diag_band[moving] += sign_c[lines_m, None] * (moved_c[lines_m, 1:span - 1] - moved[lines_m, 1:span - 1])
        held = (words.take(band_slot[diag_band] * plane_stride + cells[near, 1:span - 1])
                >> DIAG_WORD_SHIFT) & np.uint32(0b11)
        near_rows = rows[near]
        steps = _STEP_SLOT.reshape(-1).take((8 * (dx[near] < 0) + 4 * (dy[near] < 0)).astype(np.int32)[:, None]
                                            + routes.kind[near_rows, :span].astype(np.int32))
        crossed = DIAGONAL_CROSSINGS[steps[:, 1:span - 1], steps[:, 2:span]]
        blocked[near] |= ((held & crossed) != 0).any(axis=1, where=routes.between[near_rows, 1:span - 1] != 0)
    blocked |= ((words.take(band_slot[band_idx] * plane_stride + cells) & masks) != 0).any(axis=1)
    # A line within one column passes that column's centre in every band strictly between its ends' bands.
    upright = np.flatnonzero((dx == 0) & (dy == 0) & (np.abs(end - start) > 1) & ~blocked)
    for line in upright.tolist():
        low, high = sorted((int(start[line]), int(end[line])))
        x, y = int(origin_x[line]) - store.x0, int(origin_y[line]) - store.y0
        # It passes the centre, on both diagonals: a diagonal blocker there stops it too.
        slots = band_slot[low + 1 - store.lowest:high - store.lowest]
        blocked[line] = bool((store.words[slots, x, y] & (STOP_WORD_BIT | DIAG_WORD_MASK)).any())
    rows = np.flatnonzero(~blocked)
    blocked[rows] = ~slabs_clear(origin_x[rows], origin_y[rows], source_feet[rows], target_x[rows], target_y[rows],
                                 target_feet[rows], slabs)
    return ~blocked


def _store_code_rows(dx: np.ndarray, dy: np.ndarray, routes: RouteGeometry, rows: np.ndarray, stride: int
                     ) -> tuple[np.ndarray, np.ndarray]:
    """The routes to (dx, dy) (their quadrant `rows` of `routes`) as cell offsets for a row stride and bitmasks:
    per step, the offset of the cell it enters from the origin's cell (x times `stride`, plus y), and the uint32
    read bitmask (`_STEP_MASK`): in the entry group for step 1, in the both group after (`lines_clear`); 0 for the
    origin's step and the padding."""
    sign_x = np.where(dx < 0, -1, 1).astype(np.int32)[:, None]
    sign_y = np.where(dy < 0, -1, 1).astype(np.int32)[:, None]
    kind = routes.kind[rows].astype(np.int32)
    base_mask = _STEP_MASK.reshape(-1).take((8 * (dx < 0) + 4 * (dy < 0)).astype(np.int32)[:, None] + kind)
    # Step 1 leaves the origin, whose stop is never read: its entry bit alone; every later step both at once.
    step1 = np.arange(kind.shape[1]) == 1
    masks = np.where(kind != 0, np.where(step1[None, :], base_mask << ENTRY_SLOTS, base_mask), np.uint32(0))
    offsets = np.where(
        kind != 0,
        sign_x * routes.off_x[rows].astype(np.int32) * stride + sign_y * routes.off_y[rows].astype(np.int32),
        0,
    ).astype(np.int32)
    return offsets, masks


@lru_cache(maxsize=4)
def _kept_store_rows(stride: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The cell offsets and bitmasks of every (dx, dy) within ROUTE_GEOMETRY_RADIUS for a row stride, row
    (dx + R) * FRAME_SIDE + (dy + R); and the radius filled to (`_kept_store_codes` fills it)."""
    return (np.zeros((FRAME_SIDE * FRAME_SIDE, FRAME_SIDE), dtype=np.int32),
            np.zeros((FRAME_SIDE * FRAME_SIDE, FRAME_SIDE), dtype=np.uint32),
            np.full(1, -1, dtype=np.int64))


def _kept_store_codes(stride: int, radius: int) -> tuple[np.ndarray, np.ndarray]:
    """The kept cell offsets and bitmasks of a stride (`_kept_store_rows`), filled to at least `radius`, in all
    four quadrants, from the kept geometry (one band of radii at a time)."""
    offsets, masks, filled = _kept_store_rows(stride)
    if filled[0] < radius:
        size_x, size_y = _grown_pairs(int(filled[0]), radius)
        dx = np.concatenate((size_x, -size_x, size_x, -size_x))
        dy = np.concatenate((size_y, size_y, -size_y, -size_y))
        built_off, built_mask = _store_code_rows(dx, dy, _kept_route_geometry(radius),
                                                 np.abs(dx) * (ROUTE_GEOMETRY_RADIUS + 1) + np.abs(dy), stride)
        row_ids = (dx + ROUTE_GEOMETRY_RADIUS) * FRAME_SIDE + (dy + ROUTE_GEOMETRY_RADIUS)
        span = 2 * radius + 1
        offsets[row_ids, :span] = built_off[:, :span]
        masks[row_ids, :span] = built_mask[:, :span]
        filled[0] = radius
    return offsets, masks


def store_codes(dx: np.ndarray, dy: np.ndarray, routes: RouteGeometry, rows: np.ndarray, stride: int, span: int
                ) -> tuple[np.ndarray, np.ndarray]:
    """The cell offsets and bitmasks (`_store_code_rows`) of the first `span` steps of the routes to (dx, dy),
    whose quadrant rows of `routes` are `rows`, as fresh arrays: kept within ROUTE_GEOMETRY_RADIUS, built beyond it."""
    reach = max(int(np.abs(dx).max(initial=0)), int(np.abs(dy).max(initial=0)))
    if reach > ROUTE_GEOMETRY_RADIUS:
        off, msk = _store_code_rows(dx, dy, routes, rows, stride)
        return off[:, :span], msk[:, :span]
    off, msk = _kept_store_codes(stride, reach)
    idx = (dx + ROUTE_GEOMETRY_RADIUS) * FRAME_SIDE + (dy + ROUTE_GEOMETRY_RADIUS)
    return off[:, :span][idx], msk[:, :span][idx]


@lru_cache(maxsize=1)
def _kept_frame_rows() -> tuple[np.ndarray, np.ndarray]:
    """The frame cells of every route within ROUTE_GEOMETRY_RADIUS, less FRAME_SIDE ** 2 (so the padding is zero and
    zeroed memory is touched only where rows are filled), row (dx + R) * FRAME_SIDE + (dy + R); and the radius it is
    filled to (`_kept_frame_cells` fills it)."""
    return np.zeros((FRAME_SIDE * FRAME_SIDE, FRAME_SIDE), dtype=np.int32), np.full(1, -1, dtype=np.int64)


def _kept_frame_cells(radius: int) -> np.ndarray:
    """The kept frame cells (`_kept_frame_rows`), filled to at least `radius` in all four quadrants from the kept
    geometry (one band of radii at a time)."""
    cells, filled = _kept_frame_rows()
    if filled[0] < radius:
        size_x, size_y = _grown_pairs(int(filled[0]), radius)
        dx = np.concatenate((size_x, -size_x, size_x, -size_x))
        dy = np.concatenate((size_y, size_y, -size_y, -size_y))
        routes = _kept_route_geometry(radius)
        rows = np.abs(dx) * (ROUTE_GEOMETRY_RADIUS + 1) + np.abs(dy)
        built = ((np.where(dx < 0, -1, 1)[:, None] * routes.off_x[rows].astype(np.int32) + ROUTE_GEOMETRY_RADIUS)
                 * FRAME_SIDE + np.where(dy < 0, -1, 1)[:, None] * routes.off_y[rows].astype(np.int32)
                 + ROUTE_GEOMETRY_RADIUS)
        built = np.where(routes.kind[rows] != 0, built - FRAME_SIDE * FRAME_SIDE, 0)
        cells[(dx + ROUTE_GEOMETRY_RADIUS) * FRAME_SIDE + (dy + ROUTE_GEOMETRY_RADIUS), :2 * radius + 1] = (
            built[:, :2 * radius + 1])
        filled[0] = radius
    return cells


def keep_frame_routes(radius: int) -> None:
    """Grow the kept frame cells `frame_routes` reads to `radius`, so the lines of a field this far are a gather
    when an operation first reads them."""
    _kept_frame_cells(min(radius, ROUTE_GEOMETRY_RADIUS))


def frame_routes(dx: np.ndarray, dy: np.ndarray) -> tuple[np.ndarray, RouteGeometry, np.ndarray]:
    """The routes to (dx, dy), each within ROUTE_GEOMETRY_RADIUS, as the frame cells of that radius their steps
    enter ((dx + R) * FRAME_SIDE + (dy + R)), one row per route as long as the longest; FRAME_SIDE ** 2 for the
    origin's step and past a route's end (the kept frame cells, `_kept_frame_cells`). With the route geometry and
    each route's row in it, for the steps' bands (`step_bands`)."""
    routes, rows = route_geometry(np.abs(dx), np.abs(dy))
    span = int(routes.lengths[rows].max(initial=1))
    reach = max(int(np.abs(dx).max(initial=0)), int(np.abs(dy).max(initial=0)))
    cells = _kept_frame_cells(reach)[:, :span][(dx + ROUTE_GEOMETRY_RADIUS) * FRAME_SIDE + (dy + ROUTE_GEOMETRY_RADIUS)]
    return cells + FRAME_SIDE * FRAME_SIDE, routes, rows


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


def body_band_bounds(start_z, end_z, arc: bool):
    """The lowest and highest band a body moving between supports at these levels occupies (numbers or arrays):
    along the ground (walking, pushed, falling, a connector) its own bands from the lower support to the higher; on
    a direct arc (flight, jump) the band of the higher endpoint's 6 ft sample, which it is carried in, over
    anything lower and under anything higher."""
    high = np.maximum(start_z, end_z)
    if arc:
        band = (BAND_FEET * high + SAMPLE_FEET) // BAND_FEET
        return band, band
    return np.minimum(start_z, end_z), high


def body_bands(start: WorldPosition, end: WorldPosition, arc: bool) -> range:
    """The bands a body moving from start to end occupies (`body_band_bounds`)."""
    low, high = body_band_bounds(start[2], end[2], arc)
    return range(int(low), int(high) + 1)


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
    if dx == 0 and dy == 0:
        # A line within one column passes that column's centre in every band strictly between its ends' bands.
        low, high = sorted((feet // BAND_FEET, (feet + rise) // BAND_FEET))
        centres = [(origin[0], origin[1], band) for band in range(low + 1, high)]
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
