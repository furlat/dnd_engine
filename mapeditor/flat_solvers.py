"""Deliberate floor approximations using production 2D routes and entry rules.

Height selects floor/wall bits; an optional projection bounds sight by slabs.
No production engine state.
"""
from dataclasses import dataclass

import numpy as np

from dnd.core.geometry import ROUTE_STEP_SHIFT, ROUTE_TABLE_RADIUS, supercover_route_steps
from dnd.core.view import ENTRY_KINDS, ENTRY_STEPS, crossing_layers
from mapeditor.solvers import EPS, Geometry

CORNER_OFFSETS = np.array([[-1., -1.], [-1., 1.], [1., -1.], [1., 1.]]) * (.5 - 1e-6)


@dataclass(slots=True)
class FlatGeometry:
    geometry: Geometry
    levels: np.ndarray
    target_levels: np.ndarray
    entries: np.ndarray
    slabs: np.ndarray
    edge_tiles: np.ndarray
    crossing_fractions: np.ndarray
    corner_crossings: np.ndarray
    target_xy: np.ndarray
    floor_cells: np.ndarray
    floor_crossings: list[tuple[np.ndarray, np.ndarray, np.ndarray]]


def prepare_flat(geometry: Geometry, eye_height: float) -> FlatGeometry:
    levels = np.array(sorted(geometry.floors), dtype=int)
    count = len(levels)
    dtype = np.uint8 if count <= 4 else np.uint16 if count <= 8 else np.uint32 if count <= 16 else np.uint64
    width, height = next(iter(geometry.floors.values())).shape
    entries = np.zeros((8, width, height), dtype=dtype)
    slabs = np.zeros((width, height), dtype=dtype)
    edges = np.zeros((count, width, height), dtype=bool)
    ox, oy = geometry.offset
    empty = np.zeros((width, height), dtype=bool)
    for index, z in enumerate(levels):
        occupied = geometry.floors[int(z)]
        slabs |= occupied.astype(dtype) << index
        surrounded = np.pad(occupied, 1)
        interior = (surrounded[:-2, 1:-1] & surrounded[2:, 1:-1] &
                    surrounded[1:-1, :-2] & surrounded[1:-1, 2:])
        edges[index] = occupied & ~interior
        walls = np.zeros((width, height), dtype=np.uint8)
        cliffs = np.zeros_like(walls)
        for edge in geometry.edges:
            if not edge['z'] <= z + eye_height <= edge['z'] + edge['height']:
                continue
            if edge['kind'] == 'door' and edge['open']:
                continue
            if edge['kind'] == 'window' and edge['z'] + .5 < z + eye_height < edge['z'] + min(1.8, edge['height']):
                continue
            out = cliffs if edge['kind'] == 'cliff' else walls
            x, y = edge['x'] - ox, edge['y'] - oy
            dx, dy, forward, backward = (1, 0, 1, 2) if edge['side'] == 'east' else (0, 1, 4, 8)
            if 0 <= x < width and 0 <= y < height:
                out[x, y] |= forward
            if 0 <= x + dx < width and 0 <= y + dy < height:
                out[x + dx, y + dy] |= backward
        # Lower bits: architecture only (cross-floor); upper bits: cliffs too (same-floor).
        entries |= crossing_layers(empty, walls).astype(dtype) << index
        entries |= crossing_layers(empty, walls | cliffs).astype(dtype) << (index + count)
    target_levels = np.searchsorted(levels, [position[2] for position in geometry.positions])
    delta_z = levels[None, :, None] - levels[:, None, None]
    fractions = np.divide(levels[None, None, :] - (levels[:, None, None] + eye_height), delta_z,
                          out=np.full((count, count, count), -1.), where=delta_z != 0)
    fractions[(fractions <= EPS) | (fractions >= 1-EPS)] = -1.
    corners = (1-fractions[..., None, None]) * CORNER_OFFSETS
    target_xy = np.array(geometry.targets[:, :2].T, dtype=np.int32, order='C')
    floor_cells = np.stack([geometry.floors[int(z)] for z in levels]).ravel()
    floor_crossings = []
    for source in range(count):
        factors = fractions[source, target_levels, :]
        rows, planes = np.nonzero(factors > 0)
        floor_crossings.append((rows.astype(np.int32), factors[rows, planes],
                                (planes * width * height).astype(np.int32)))
    return FlatGeometry(geometry, levels, target_levels, entries, slabs, edges,
                        fractions, corners, target_xy, floor_cells, floor_crossings)


def floor_blocks(occupied: np.ndarray, hit: np.ndarray, offset: tuple[int, int]) -> np.ndarray:
    # At closed tile seams check both neighbors. Leading axes may hold several
    # source samples; no union until each sample has been tested against all slabs.
    low = np.floor(hit + .5 - EPS).astype(int) - offset
    high = np.floor(hit + .5 + EPS).astype(int) - offset
    blocked = occupied[low[..., 0], low[..., 1]].copy()
    seams = np.any(low != high, axis=-1) & ~blocked
    if np.any(seams):
        lx, ly = low[seams].T
        hx, hy = high[seams].T
        blocked[seams] |= occupied[lx, hy] | occupied[hx, ly] | occupied[hx, hy]
    return blocked


def projected_floor_limits(data: FlatGeometry, visible: np.ndarray, origin: np.ndarray,
                           radius: float, source_level: int, use_table: bool = True) -> np.ndarray:
    """Bound a 2D result by floor-crossing fractions; no wall ray intersections.

    An opening along a bearing at distances(a,b) admits target distances(a/f,b/f).
    Looking up the occupancy at f times target distance implements the same gate
    without constructing the union/intersection of those distance intervals.
    """
    if use_table:
        return batched_floor_limits(data, visible, origin, radius, source_level)
    g = data.geometry
    delta = g.targets - origin
    visible = visible & (np.einsum('ij,ij->i', delta, delta) <= radius*radius + EPS)
    for z in data.levels:
        fraction = np.divide(z-origin[2], delta[:, 2], out=np.full(len(delta), -1.),
                             where=np.abs(delta[:, 2]) >= EPS)
        indexes = np.flatnonzero(visible & (fraction > EPS) & (fraction < 1-EPS))
        if not indexes.size:
            continue
        hit = origin[:2] + fraction[indexes, None] * delta[indexes, :2]
        # Convex interpolation stays inside the occupied-map bounds. At closed
        # tile seams also check the neighboring cell, exactly as the point model.
        blocked = floor_blocks(g.floors[int(z)], hit, g.offset)
        visible[indexes[blocked]] = False
    return visible


def batched_floor_limits(data: FlatGeometry, visible: np.ndarray, origin: np.ndarray,
                         radius: float, source_level: int) -> np.ndarray:
    """Check every relevant slab in one gather, retaining closed seam behavior.

    Prepared rows/factors depend only on heights and receiver identities. The
    origin, range, wall result and actual floor occupancy are queried each time.
    Several crossings may name one receiver; any blocked crossing rejects it.
    """
    g = data.geometry
    dx, dy = data.target_xy[0]-origin[0], data.target_xy[1]-origin[1]
    dz = g.targets[:, 2]-origin[2]
    visible = visible & (dx*dx + dy*dy + dz*dz <= radius*radius + EPS)
    rows, fractions, bases = data.floor_crossings[source_level]
    selected = visible[rows]
    rows, fractions, bases = rows[selected], fractions[selected], bases[selected]
    if not rows.size:
        return visible
    x = origin[0] + fractions*dx[rows] + .5
    y = origin[1] + fractions*dy[rows] + .5
    lx = np.floor(x-EPS).astype(int) - g.offset[0]
    ly = np.floor(y-EPS).astype(int) - g.offset[1]
    hx = np.floor(x+EPS).astype(int) - g.offset[0]
    hy = np.floor(y+EPS).astype(int) - g.offset[1]
    depth = data.slabs.shape[1]
    cells = data.floor_cells
    blocked = cells[bases + lx*depth + ly]
    seams = ((lx != hx) | (ly != hy)) & ~blocked
    if np.any(seams):
        base = bases[seams]
        low_x, high_x = lx[seams]*depth, hx[seams]*depth
        low_y, high_y = ly[seams], hy[seams]
        blocked[seams] |= (cells[base + low_x + high_y] | cells[base + high_x + low_y]
                           | cells[base + high_x + high_y])
    visible[rows[blocked]] = False
    return visible


def corner_floor_limits(data: FlatGeometry, visible: np.ndarray, origin: np.ndarray,
                        radius: float, source_level: int) -> np.ndarray:
    """Try four corner origins only where the centre was blocked by floors.

    Walls still use one centre-based 2D pass. Range is centre-to-centre XYZ;
    corners improve floor visibility without extending the range boundary.
    """
    g = data.geometry
    delta = g.targets - origin
    in_range = np.einsum('ij,ij->i', delta, delta) <= radius*radius + EPS
    result = projected_floor_limits(data, visible, origin, radius, source_level)
    pending = np.flatnonzero(visible & in_range & ~result)
    levels = data.target_levels[pending]
    clear = np.ones((len(pending), 4), dtype=bool)
    for slab, z in enumerate(data.levels):
        fractions = data.crossing_fractions[source_level, levels, slab]
        rows = np.flatnonzero((fractions > EPS) & (fractions < 1-EPS) & np.any(clear, axis=1))
        if not rows.size:
            continue
        centre_hit = origin[:2] + fractions[rows, None] * delta[pending[rows], :2]
        hit = centre_hit[:, None, :] + data.corner_crossings[source_level, levels[rows], slab]
        clear[rows] &= ~floor_blocks(g.floors[int(z)], hit, g.offset)
    result[pending] = np.any(clear, axis=1)
    return result


def flat_visibility(data: FlatGeometry, origin: np.ndarray, radius: float, eye_height: float,
                    policy: str = 'floor_gaps', ledge_distance: float = 2.) -> np.ndarray:
    g = data.geometry
    ox, oy = int(origin[0]), int(origin[1])
    source_z = int(round(origin[2] - eye_height))
    source_level = int(np.searchsorted(data.levels, source_z))
    dx, dy = g.xy[:, 0].astype(int) - ox, g.xy[:, 1].astype(int) - oy
    within = dx*dx + dy*dy <= radius*radius
    selected = np.flatnonzero(within)
    radius_grid = max(ROUTE_TABLE_RADIUS, int(np.max(np.abs(dx[selected]))), int(np.max(np.abs(dy[selected]))))
    side = 2*radius_grid + 1
    count = len(data.levels)
    # Pack floor gaps with wall bits when all three masks fit one machine word.
    height_limits = policy in ('height_limits', 'height_formula', 'height_corners')
    packed_gaps = policy != 'flat_layers' and not height_limits and count <= 21
    bits = count * (3 if packed_gaps else 2)
    dtype = np.uint8 if bits <= 8 else np.uint16 if bits <= 16 else np.uint32 if bits <= 32 else np.uint64
    frame = np.zeros((side*side+1) << ROUTE_STEP_SHIFT, dtype=dtype)
    full_width, full_height = data.slabs.shape
    gx, gy = ox - g.offset[0], oy - g.offset[1]
    reach = int(radius)
    x0, x1 = max(0, gx-reach), min(full_width, gx+reach+1)
    y0, y1 = max(0, gy-reach), min(full_height, gy+reach+1)
    slabs = data.slabs[x0:x1, y0:y1]
    entries = data.entries[:, x0:x1, y0:y1]
    width, height = slabs.shape
    oi, oj = gx-x0, gy-y0
    fx, fy = radius_grid - oi, radius_grid - oj
    patch = frame[:(side*side) << ROUTE_STEP_SHIFT].reshape(side, side, 4)[fx:fx+width, fy:fy+height]
    if packed_gaps:
        patch[:] = (((1 << count)-1) ^ slabs.astype(dtype))[:, :, None] << (2*count)
    for layer, ((sx, sy), kind) in enumerate(zip(ENTRY_STEPS, ENTRY_KINDS)):
        xs = slice(oi+1, width) if sx > 0 else slice(0, oi) if sx < 0 else slice(0, width)
        ys = slice(oj+1, height) if sy > 0 else slice(0, oj) if sy < 0 else slice(0, height)
        patch[xs, ys, kind] |= entries[layer, xs, ys]
    routes, _ = supercover_route_steps(dx[selected], dy[selected], radius_grid)
    blocked = np.zeros(len(g.xy), dtype=dtype)
    blocked[selected] = np.bitwise_or.reduce(frame[routes], axis=1)
    row_blocks = blocked[g.xy_index]
    target_bits = (np.int64(1) << data.target_levels).astype(dtype)
    same_floor = data.target_levels == source_level
    walls_block = (row_blocks & (target_bits | (1 << source_level))) != 0
    all_block = (row_blocks & (target_bits << count)) != 0
    visible = within[g.xy_index] & ~np.where(same_floor, all_block, walls_block)
    if policy == 'flat_layers':
        return visible
    if height_limits:
        if policy == 'height_corners':
            return corner_floor_limits(data, visible, origin, radius, source_level)
        return projected_floor_limits(data, visible, origin, radius, source_level,
                                      use_table=policy == 'height_limits')
    # A height change needs a gap in EACH intervening slab along the projected route.
    low = np.minimum(source_level, data.target_levels)
    high = np.maximum(source_level, data.target_levels)
    between = ((np.int64(1) << (high+1)) - (np.int64(1) << (low+1))).astype(dtype)
    if packed_gaps:
        visible &= ((row_blocks >> (2*count)) & between) == between
    else:
        slab_frame = np.zeros(side*side+1, dtype=data.slabs.dtype)
        slab_frame[-1] = (1 << count) - 1  # Padding is neutral for AND.
        slab_frame[:-1].reshape(side, side)[fx:fx+width, fy:fy+height] = slabs
        continuous = np.zeros(len(g.xy), dtype=data.slabs.dtype)
        continuous[selected] = np.bitwise_and.reduce(slab_frame[routes >> ROUTE_STEP_SHIFT], axis=1)
        visible &= (continuous[g.xy_index] & between) == 0
    if policy == 'ledge_near':
        # Coarse near-drop gate, not a sightline angle. Edge occupants may peek down.
        tx = g.xy[g.xy_index, 0].astype(int) - g.offset[0]
        ty = g.xy[g.xy_index, 1].astype(int) - g.offset[1]
        higher_at_edge = np.where(data.target_levels > source_level,
                                 data.edge_tiles[data.target_levels, tx, ty],
                                 data.edge_tiles[source_level, gx, gy])
        visible &= same_floor | higher_at_edge | ((dx*dx + dy*dy)[g.xy_index] >= ledge_distance*ledge_distance)
    return visible
