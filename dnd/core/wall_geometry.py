"""Pure wall-shell and one-sided band rasterization on five-foot cells."""

from functools import lru_cache
from math import ceil, floor, hypot, pi, sin, cos, atan2

import numpy as np
from collections.abc import Iterable

from dnd.core.layered_sight import BAND_FEET, body_bands, sample_feet
from dnd.core.presentation_geometry import WallAssemblyPresentationGeometry, WallDome, WallPolyline, WallPresentationGeometry, WallRing, WallSegment
from dnd.types.position import WorldPosition


def _segment_intersects_cell(path: WallSegment, x: int, y: int, half_width: float) -> bool:
    """Clip the finite centerline against the cell expanded by physical thickness."""
    start, end = path.start, path.end
    lower, upper = 0.0, 1.0
    for coordinate, delta, center in zip(start, (end[0] - start[0], end[1] - start[1]), (x, y)):
        low, high = center - .5 - half_width, center + .5 + half_width
        if delta == 0:
            if not low <= coordinate <= high:
                return False
            continue
        first, last = sorted(((low - coordinate) / delta, (high - coordinate) / delta))
        lower, upper = max(lower, first), min(upper, last)
        if lower > upper:
            return False
    return True


@lru_cache(maxsize=8192)
def wall_shell_cells(geometry: WallPresentationGeometry | WallAssemblyPresentationGeometry) -> frozenset[tuple[int, int]]:
    """Return cells intersected by the physical shell, without map or propagation data (kept per geometry)."""
    path, half_width = geometry.path, geometry.width_feet / 10
    if isinstance(path, WallPolyline):
        return frozenset().union(*(wall_shell_cells(WallAssemblyPresentationGeometry(
            path=WallSegment(start=first, end=second), base_height_steps=geometry.base_height_steps,
            width_feet=geometry.width_feet, height_feet=geometry.height_feet,
        )) for first, second in zip(path.points, path.points[1:])))
    if isinstance(path, WallSegment):
        bounds = (min(path.start[0], path.end[0]), max(path.start[0], path.end[0]),
                  min(path.start[1], path.end[1]), max(path.start[1], path.end[1]))
    else:
        radius = path.radius_feet / 5
        bounds = (path.center[0] - radius, path.center[0] + radius,
                  path.center[1] - radius, path.center[1] + radius)
    clip = geometry.clip_bounds if isinstance(geometry, WallAssemblyPresentationGeometry) else None
    if clip is not None:
        bounds = (max(bounds[0] - half_width, clip[0]), min(bounds[1] + half_width, clip[2]),
                  max(bounds[2] - half_width, clip[1]), min(bounds[3] + half_width, clip[3]))
    positions = set()
    for x in range(floor(bounds[0] - half_width - .5), ceil(bounds[1] + half_width + .5) + 1):
        for y in range(floor(bounds[2] - half_width - .5), ceil(bounds[3] + half_width + .5) + 1):
            if clip is not None and (x + .5 <= clip[0] or x - .5 >= clip[2]
                                     or y + .5 <= clip[1] or y - .5 >= clip[3]):
                continue
            if isinstance(path, WallSegment):
                intersects = _segment_intersects_cell(path, x, y, half_width)
            else:
                dx, dy = abs(x - path.center[0]), abs(y - path.center[1])
                nearest = hypot(max(0, dx - .5), max(0, dy - .5))
                farthest = hypot(dx + .5, dy + .5)
                intersects = nearest <= radius + half_width and farthest >= max(0, radius - half_width)
            if intersects:
                positions.add((x, y))
    if isinstance(geometry, WallAssemblyPresentationGeometry):
        positions = {position for position in positions if not any(
            volume.contains_band(position, geometry.base_height_steps)
            and (volume.base_height_steps + 2) * 5 >= geometry.base_height_steps * 5 + geometry.height_feet
            for volume in geometry.removed_sections)}
    return frozenset(positions)


@lru_cache(maxsize=8192)
def wall_shell_box(geometry: WallPresentationGeometry | WallAssemblyPresentationGeometry
                   ) -> tuple[int, int, int, int] | None:
    """The box of the cells the shell crosses (`wall_shell_cells`), None when it crosses none."""
    cells = wall_shell_cells(geometry)
    if not cells:
        return None
    xs, ys = [x for x, _ in cells], [y for _, y in cells]
    return min(xs), min(ys), max(xs), max(ys)


def wall_near_segment(geometry: WallPresentationGeometry | WallAssemblyPresentationGeometry,
                      start: WorldPosition, end: WorldPosition) -> bool:
    """Whether the shell crosses a cell within the segment's box: no piece of a segment outside it meets the
    wall, so every contact query may skip such a section."""
    box = wall_shell_box(geometry)
    return box is not None and (box[0] <= max(start[0], end[0]) and min(start[0], end[0]) <= box[2]
                                and box[1] <= max(start[1], end[1]) and min(start[1], end[1]) <= box[3])


def wall_support_cells(geometry: WallPresentationGeometry | WallAssemblyPresentationGeometry,
                       levels: Iterable[int] | None = None) -> set[WorldPosition]:
    """Attach the planar shell to its base, or to supplied intersecting levels."""
    planar = wall_shell_cells(geometry)
    base = geometry.base_height_steps
    levels = (base,) if levels is None else levels
    top = base + geometry.height_feet / 5
    cells = {(x, y, z) for z in levels if base <= z < top for x, y in planar}
    if isinstance(geometry, WallAssemblyPresentationGeometry) and geometry.removed_sections:
        cells = {p for p in cells if not any(volume.contains_band(p, p[2])
                                             for volume in geometry.removed_sections)}
    return cells


def wall_side_cells(
    geometry: WallPresentationGeometry, side: str, reach_feet: int,
) -> set[tuple[int, int]]:
    """Return cell centers within a selected side's band, excluding flame cells."""
    shell = wall_shell_cells(geometry)
    if not shell:
        return set()
    reach = reach_feet / 5
    path = geometry.path
    positions = set()
    for x in range(floor(min(p[0] for p in shell) - reach), ceil(max(p[0] for p in shell) + reach) + 1):
        for y in range(floor(min(p[1] for p in shell) - reach), ceil(max(p[1] for p in shell) + reach) + 1):
            if (x, y) in shell:
                continue
            if isinstance(path, WallRing):
                distance = hypot(x - path.center[0], y - path.center[1])
                radius = path.radius_feet / 5
                on_side = distance < radius if side == "inside" else distance > radius
                within_reach = abs(distance - radius) <= reach
            else:
                dx, dy = path.end[0] - path.start[0], path.end[1] - path.start[1]
                rx, ry = x - path.start[0], y - path.start[1]
                projection = max(0.0, min(1.0, (rx * dx + ry * dy) / (dx * dx + dy * dy)))
                distance = hypot(rx - projection * dx, ry - projection * dy)
                cross = dx * ry - dy * rx
                on_side = cross > 0 if side == "left" else cross < 0
                within_reach = distance <= reach
            if on_side and within_reach:
                positions.add((x, y))
    return positions


def wall_crosses_path(geometry: WallAssemblyPresentationGeometry,
                      start: tuple[float, float], end: tuple[float, float]) -> bool:
    """Clip the existing shell by its retained full-height native apertures."""
    volumes = tuple(volume for volume in geometry.removed_sections
        if volume.base_height_steps <= geometry.base_height_steps
        and (volume.base_height_steps + 2) * 5 >= geometry.base_height_steps * 5 + geometry.height_feet)
    if not volumes:
        return _uncut_wall_crosses_path(geometry, start, end)
    delta = end[0] - start[0], end[1] - start[1]
    times = {0., 1.}
    for volume in volumes:
        for axis in (0, 1):
            if delta[axis] == 0:
                continue
            for boundary in (volume.minimum_position[axis] - .5, volume.minimum_position[axis] + 1.5):
                t = (boundary - start[axis]) / delta[axis]
                if 0 < t < 1:
                    times.add(t)
    ordered = sorted(times)
    for low, high in zip(ordered, ordered[1:]):
        midpoint = (start[0] + delta[0] * (low + high) / 2, start[1] + delta[1] * (low + high) / 2)
        if any(volume.contains_point(midpoint) for volume in volumes):
            continue
        first = start[0] + delta[0] * low, start[1] + delta[1] * low
        last = start[0] + delta[0] * high, start[1] + delta[1] * high
        if _uncut_wall_crosses_path(geometry, first, last):
            return True
    return False


def _uncut_wall_crosses_path(geometry: WallAssemblyPresentationGeometry,
                      start: tuple[float, float], end: tuple[float, float]) -> bool:
    """Actual shell intersection; same-side and hollow-interior legs remain clear."""
    if start == end:
        return False
    path = geometry.path
    if isinstance(path, WallPolyline):
        return any(wall_crosses_path(geometry.model_copy(update={
            "path": WallSegment(start=a, end=b)}), start, end)
            for a, b in zip(path.points, path.points[1:]))
    if isinstance(path, (WallRing, WallDome)):
        radius = path.radius_feet / 5
        dx, dy = end[0] - start[0], end[1] - start[1]
        rx, ry = start[0] - path.center[0], start[1] - path.center[1]
        quadratic = dx * dx + dy * dy
        projection = max(0., min(1., -(rx * dx + ry * dy) / quadratic))
        nearest = hypot(rx + projection * dx, ry + projection * dy)
        farthest = max(hypot(rx, ry), hypot(end[0] - path.center[0], end[1] - path.center[1]))
        return nearest <= radius + geometry.width_feet / 10 and farthest >= radius - geometry.width_feet / 10
    dx, dy = path.end[0] - path.start[0], path.end[1] - path.start[1]
    ax, ay = end[0] - start[0], end[1] - start[1]
    denominator = ax * dy - ay * dx
    if abs(denominator) < 1e-9:
        # A leg running along a sheet intersects its thickness, too.
        distance = abs(dx * (start[1] - path.start[1]) - dy * (start[0] - path.start[0])) / hypot(dx, dy)
        projection = ((start[0] - path.start[0]) * dx + (start[1] - path.start[1]) * dy) / (dx * dx + dy * dy)
        end_projection = ((end[0] - path.start[0]) * dx + (end[1] - path.start[1]) * dy) / (dx * dx + dy * dy)
        return distance <= geometry.width_feet / 10 and max(projection, end_projection) >= 0 and min(projection, end_projection) <= 1
    rx, ry = path.start[0] - start[0], path.start[1] - start[1]
    t = (rx * dy - ry * dx) / denominator
    u = (rx * ay - ry * ax) / denominator
    return 0 <= t <= 1 and 0 <= u <= 1


def wall_path_contact(geometry: WallAssemblyPresentationGeometry,
                      start: tuple[float, float], end: tuple[float, float],
                      admitted: set[tuple[int, int]] | None = None, *, exact: bool = True) -> tuple[float, float] | None:
    """First physical intersection in admitted cells, independent of raster endpoints; without `exact`, the start
    of the first piece of the path that meets the wall (enough to know that it does)."""
    if start == end:
        return None
    delta = end[0] - start[0], end[1] - start[1]
    boundaries = {0., 1.}
    for axis in (0, 1):
        if delta[axis] == 0:
            continue
        for cell in range(floor(min(start[axis], end[axis]) - .5),
                          ceil(max(start[axis], end[axis]) - .5) + 1):
            t = (cell + .5 - start[axis]) / delta[axis]
            if 0 < t < 1:
                boundaries.add(t)
    times = sorted(boundaries)
    for low, high in zip(times, times[1:]):
        midpoint = tuple(start[i] + delta[i] * (low + high) / 2 for i in (0, 1))
        cell = floor(midpoint[0] + .5), floor(midpoint[1] + .5)
        # A piece meets the wall only inside a cell its shell crosses.
        if admitted is not None and cell not in admitted or cell not in wall_shell_cells(geometry):
            continue
        first = start[0] + delta[0] * low, start[1] + delta[1] * low
        last = start[0] + delta[0] * high, start[1] + delta[1] * high
        if not wall_crosses_path(geometry, first, last):
            continue
        if not exact:
            return first
        left, right = low, high
        for _ in range(30):
            mid = (left + right) / 2
            point = start[0] + delta[0] * mid, start[1] + delta[1] * mid
            if wall_crosses_path(geometry, first, point):
                right = mid
            else:
                left = mid
        return start[0] + delta[0] * right, start[1] + delta[1] * right
    return None


def wall_support_path_contact(geometry: WallAssemblyPresentationGeometry,
                              start: WorldPosition, end: WorldPosition,
                              admitted: set[WorldPosition] | None = None, *, arc: bool,
                              exact: bool = True) -> tuple[float, float, int] | None:
    """A moving body's first contact with the wall in the bands the body occupies (`body_bands`: along the ground
    its own, on a direct arc the carried band). Z is the band of the contact, never an actor position."""
    carried = body_bands(start, end, arc)
    # A cut is open only in its own bands: each band the body occupies is searched on its own.
    bands = range(max(carried.start, geometry.base_height_steps),
                  min(carried.stop, ceil(geometry.base_height_steps + geometry.height_feet / 5)))
    contacts = []
    for z in bands:
        band_geometry = (geometry.model_copy(update={"base_height_steps": z, "height_feet": 5})
                         if geometry.removed_sections else geometry)
        planar = ({(x, y) for x, y, height in admitted if height == z}
                  if admitted is not None else None)
        if start[:2] == end[:2]:
            if (planar is None or start[:2] in planar) and start[:2] in wall_shell_cells(band_geometry):
                return float(start[0]), float(start[1]), z
        elif (contact := wall_path_contact(band_geometry, start[:2], end[:2], planar, exact=exact)) is not None:
            contacts.append((*contact, z))
    return min(contacts, key=lambda p: (p[0]-start[0])**2 + (p[1]-start[1])**2) if contacts else None


def wall_line_contact(geometry: WallAssemblyPresentationGeometry,
                      start: WorldPosition, end: WorldPosition,
                      admitted: set[WorldPosition] | None = None, *, exact: bool = True) -> tuple[float, float, int] | None:
    """First contact of the 6 ft line from start's sample to end's (the one line rule) with the wall: each
    band the line passes is searched over the part of the line inside it, in order along the line, among the
    admitted cells of that band. Z is the support plane whose sample falls in that band (band - 1)."""
    source, target = sample_feet(start[2]), sample_feet(end[2])
    top = geometry.base_height_steps + geometry.height_feet / 5
    step = 1 if target >= source else -1
    for band in range(source // BAND_FEET, target // BAND_FEET + step, step):
        if not geometry.base_height_steps <= band < top:
            continue
        band_geometry = (geometry.model_copy(update={"base_height_steps": band, "height_feet": 5})
                         if geometry.removed_sections else geometry)
        planar = {(x, y) for x, y, z in admitted if z == band} if admitted is not None else None
        if start[:2] == end[:2]:
            if (planar is None or start[:2] in planar) and start[:2] in wall_shell_cells(band_geometry):
                return float(start[0]), float(start[1]), band - 1
            continue
        low, high = (0., 1.) if source == target else sorted(
            min(1., max(0., (BAND_FEET * edge - source) / (target - source))) for edge in (band, band + 1))
        first = start[0] + (end[0] - start[0]) * low, start[1] + (end[1] - start[1]) * low
        last = start[0] + (end[0] - start[0]) * high, start[1] + (end[1] - start[1]) * high
        if (contact := wall_path_contact(band_geometry, first, last, planar, exact=exact)) is not None:
            return contact[0], contact[1], band - 1
    return None


def placed_wall_geometry(geometry: WallAssemblyPresentationGeometry, position: WorldPosition,
                         quarter_turns: int = 0, *, removed_cells: tuple[WorldPosition, ...] | None = None) -> WallAssemblyPresentationGeometry:
    """Resolve authored local XY and base height once, without introducing support cells."""
    turns = quarter_turns % 4
    def point(p: tuple[float, float]) -> tuple[float, float]:
        x, y = p
        for _ in range(turns):
            x, y = -y, x
        return x + position[0], y + position[1]
    path = geometry.path
    if isinstance(path, WallSegment):
        path = WallSegment(start=point(path.start), end=point(path.end))
    elif isinstance(path, WallRing):
        path = path.model_copy(update={"center": point(path.center)})
    else:
        raise ValueError("Authored finite walls require a segment or clipped ring")
    clip = geometry.clip_bounds
    if clip is not None:
        corners = [point((x, y)) for x in (clip[0], clip[2]) for y in (clip[1], clip[3])]
        clip = (min(p[0] for p in corners), min(p[1] for p in corners),
                max(p[0] for p in corners), max(p[1] for p in corners))
    profile = geometry.height_profile
    if isinstance(path, WallRing):
        profile = tuple((angle + turns * pi / 2, height) for angle, height in profile)
    if removed_cells is None:
        removed_cells = tuple((round(point((x, y))[0]), round(point((x, y))[1]), z + position[2])
                              for x, y, z in geometry.removed_cells)
    return geometry.model_copy(update={"path": path, "clip_bounds": clip, "height_profile": profile,
        "base_height_steps": position[2] + geometry.base_height_steps, "removed_cells": removed_cells})


def _clip_positive(low: np.ndarray, high: np.ndarray, value: np.ndarray, delta: np.ndarray) -> None:
    """Clip ray parameters against value + t * delta >= 0, in place."""
    moving = np.abs(delta) > 1e-12
    crossing = np.divide(-value, delta, out=np.zeros_like(value, dtype=float), where=moving)
    np.maximum(low, crossing, out=low, where=moving & (delta > 0))
    np.minimum(high, crossing, out=high, where=moving & (delta < 0))
    high[~moving & (value < -1e-9)] = -1.


def _circle_interval(rx: np.ndarray, ry: np.ndarray, dx: np.ndarray, dy: np.ndarray,
                     radius: float) -> tuple[np.ndarray, np.ndarray]:
    a, b = dx * dx + dy * dy, rx * dx + ry * dy
    c = rx * rx + ry * ry - radius * radius
    discriminant = b * b - a * c
    moving = a > 1e-12
    root = np.sqrt(np.maximum(0., discriminant))
    low = np.divide(-b - root, a, out=np.full_like(a, -np.inf), where=moving)
    high = np.divide(-b + root, a, out=np.full_like(a, np.inf), where=moving)
    high[(moving & (discriminant < 0)) | (~moving & (c > 0))] = -np.inf
    return low, high


def wall_volume_hits(geometry: WallAssemblyPresentationGeometry, starts: np.ndarray, ends: np.ndarray,
                     body_height: float = 0.) -> np.ndarray:
    """Finite solid intersection, shared by fields and single lines.

    XY is in cells and Z in feet. A nonzero body_height sweeps the existing body
    band's vertical interval; no new creature-height or airborne-position rule.
    Segment tops are linear between knots. Ring tops are linear in angle, tested
    at interval endpoints and every stationary point of height minus top.
    """
    if geometry.removed_cells or geometry.removed_sections:
        cuts = [((x - .5, y - .5, z * 5), (x + .5, y + .5, (z + 1) * 5))
                for x, y, z in geometry.removed_cells]
        cuts.extend(((v.minimum_position[0] - .5, v.minimum_position[1] - .5, v.base_height_steps * 5),
                     (v.minimum_position[0] + 1.5, v.minimum_position[1] + 1.5, (v.base_height_steps + 2) * 5))
                    for v in geometry.removed_sections)
        return _cut_wall_volume_hits(geometry, starts, ends, body_height, cuts)
    delta = ends - starts
    count = len(starts)
    low, high = np.zeros(count), np.ones(count)
    base = geometry.base_height_steps * 5
    clearance = 1e-8 if body_height else 0.
    _clip_positive(low, high, starts[:, 2] + body_height - base - clearance, delta[:, 2])
    _clip_positive(low, high, base + geometry.height_feet - starts[:, 2] - clearance, -delta[:, 2])
    if geometry.clip_bounds is not None:
        for axis in (0, 1):
            _clip_positive(low, high, starts[:, axis] - geometry.clip_bounds[axis], delta[:, axis])
            _clip_positive(low, high, geometry.clip_bounds[axis + 2] - starts[:, axis], -delta[:, axis])
    path = geometry.path
    hits = np.zeros(count, dtype=bool)
    if isinstance(path, WallSegment):
        vx, vy = path.end[0] - path.start[0], path.end[1] - path.start[1]
        length = hypot(vx, vy)
        ux, uy = vx / length, vy / length
        rx, ry = starts[:, 0] - path.start[0], starts[:, 1] - path.start[1]
        along, da = rx * ux + ry * uy, delta[:, 0] * ux + delta[:, 1] * uy
        normal, dn = -rx * uy + ry * ux, -delta[:, 0] * uy + delta[:, 1] * ux
        half = geometry.width_feet / 10
        _clip_positive(low, high, normal + half, dn)
        _clip_positive(low, high, half - normal, -dn)
        knots = np.asarray(geometry.height_profile or ((0., geometry.height_feet), (1., geometry.height_feet)))
        a0, a1 = knots[:-1, 0] * length, knots[1:, 0] * length
        slope = (knots[1:, 1] - knots[:-1, 1]) / (a1 - a0)
        shape = (count, len(a0))
        lo, hi = np.broadcast_to(low[:, None], shape).copy(), np.broadcast_to(high[:, None], shape).copy()
        along_delta = np.broadcast_to(da[:, None], shape)
        _clip_positive(lo, hi, along[:, None] - a0, along_delta)
        _clip_positive(lo, hi, a1 - along[:, None], -along_delta)
        _clip_positive(lo, hi, base + knots[:-1, 1] + slope * (along[:, None] - a0)
                       - starts[:, 2, None] - clearance, slope * da[:, None] - delta[:, 2, None])
        return np.any((lo <= hi + 1e-10) & (hi >= 0) & (lo <= 1), axis=1)
    if not isinstance(path, WallRing):
        raise ValueError("Finite volume intersections require a segment or ring")
    rx, ry = starts[:, 0] - path.center[0], starts[:, 1] - path.center[1]
    dx, dy = delta[:, 0], delta[:, 1]
    outer = (path.radius_feet + geometry.width_feet / 2) / 5
    inner = max(0., (path.radius_feet - geometry.width_feet / 2) / 5)
    outer_low, outer_high = _circle_interval(rx, ry, dx, dy, outer)
    low, high = np.maximum(low, outer_low), np.minimum(high, outer_high)
    inner_low, inner_high = _circle_interval(rx, ry, dx, dy, inner)
    # Rays miss the inner disc, cross it, or stay wholly inside. Each surviving
    # annulus leg retains its own finite parameter interval.
    inner_valid = inner_low <= inner_high
    intervals = ((low, np.where(inner_valid, np.minimum(high, inner_low), high)),
                 (np.maximum(low, inner_high), np.where(inner_valid, high, -np.inf)))
    for entry, exit in intervals:
        if not geometry.height_profile:
            hits |= (entry <= exit + 1e-10) & (exit >= 0) & (entry <= 1)
            continue
        for (a0, h0), (a1, h1) in zip(geometry.height_profile, geometry.height_profile[1:]):
            lo, hi = entry.copy(), exit.copy()
            _clip_positive(lo, hi, cos(a0) * ry - sin(a0) * rx, cos(a0) * dy - sin(a0) * dx)
            _clip_positive(lo, hi, sin(a1) * rx - cos(a1) * ry, sin(a1) * dx - cos(a1) * dy)
            valid = (lo <= hi + 1e-10) & (hi >= 0) & (lo <= 1)
            if not valid.any():
                continue
            slope = (h1 - h0) / (a1 - a0)
            def below_top(t: np.ndarray) -> np.ndarray:
                angle = np.arctan2(ry + t * dy, rx + t * dx)
                angle += 2 * pi * np.rint(((a0 + a1) / 2 - angle) / (2 * pi))
                return starts[:, 2] + t * delta[:, 2] <= base + h0 + slope * (angle - a0) - clearance + 1e-9
            safe_lo, safe_hi = np.where(valid, lo, 0.), np.where(valid, hi, 0.)
            hit = below_top(safe_lo) | below_top(safe_hi)
            # dz * |r(t)|^2 - slope * cross(r,d) = 0 gives all extrema.
            qa = delta[:, 2] * (dx * dx + dy * dy)
            qb = 2 * delta[:, 2] * (rx * dx + ry * dy)
            qc = delta[:, 2] * (rx * rx + ry * ry) - slope * (rx * dy - ry * dx)
            disc = qb * qb - 4 * qa * qc
            for sign in (-1, 1):
                t = np.divide(-qb + sign * np.sqrt(np.maximum(0., disc)), 2 * qa,
                              out=np.full(count, -1.), where=np.abs(qa) > 1e-12)
                hit |= (disc >= 0) & (t >= safe_lo) & (t <= safe_hi) & below_top(t)
            hits |= valid & hit
    return hits


def _cut_wall_volume_hits(geometry: WallAssemblyPresentationGeometry, starts: np.ndarray, ends: np.ndarray,
                          body_height: float, cuts: list[tuple[tuple[float, ...], tuple[float, ...]]]) -> np.ndarray:
    """Test the same solid only on ray intervals outside its committed cut volumes."""
    count = len(starts)
    delta = ends - starts
    intervals = []
    for minimum, maximum in cuts:
        low, high = np.zeros(count), np.ones(count)
        for axis in (0, 1, 2):
            _clip_positive(low, high, starts[:, axis] - minimum[axis], delta[:, axis])
            _clip_positive(low, high, maximum[axis] - starts[:, axis] - (body_height if axis == 2 else 0.),
                           -delta[:, axis])
        intervals.append((low, high))
    boundaries = np.sort(np.column_stack((np.zeros(count), np.ones(count),
        *(np.clip(v, 0., 1.) for pair in intervals for v in pair))), axis=1)
    low, high = boundaries[:, :-1], boundaries[:, 1:]
    mid = (low + high) / 2
    removed = np.zeros(mid.shape, dtype=bool)
    for entry, exit in intervals:
        removed |= (mid >= entry[:, None]) & (mid <= exit[:, None])
    rows, parts = np.nonzero(~removed & (high - low > 1e-10))
    result = np.zeros(count, dtype=bool)
    if len(rows):
        first = starts[rows] + delta[rows] * (low[rows, parts] + 1e-10)[:, None]
        last = starts[rows] + delta[rows] * (high[rows, parts] - 1e-10)[:, None]
        solid = geometry.model_copy(update={"removed_cells": (), "removed_sections": ()})
        np.logical_or.at(result, rows, wall_volume_hits(solid, first, last, body_height))
    return result


@lru_cache(maxsize=2048)
def _wall_top_edges(geometry: WallAssemblyPresentationGeometry) -> tuple[tuple[tuple[float, ...], tuple[float, ...]], ...]:
    """Top edges for the existing volume-surface clip planes, in cell-height units.

    Sight and collision use the analytic solid. Circular top edges alone are
    chorded at <=.004 radians for the renderer's planar clip representation.
    This is below .00006 cells of radial deviation at the selected radii.
    """
    path, width = geometry.path, geometry.width_feet / 10
    edges = []
    base = geometry.base_height_steps
    if isinstance(path, WallSegment):
        dx, dy = path.end[0] - path.start[0], path.end[1] - path.start[1]
        length = hypot(dx, dy)
        nx, ny = -dy * width / length, dx * width / length
        knots = geometry.height_profile or ((0., geometry.height_feet), (1., geometry.height_feet))
        for (t0, h0), (t1, h1) in zip(knots, knots[1:]):
            a, b = (path.start[0] + t0 * dx, path.start[1] + t0 * dy), (path.start[0] + t1 * dx, path.start[1] + t1 * dy)
            points = ((a[0] + nx, a[1] + ny, base + h0 / 5), (b[0] + nx, b[1] + ny, base + h1 / 5),
                      (b[0] - nx, b[1] - ny, base + h1 / 5), (a[0] - nx, a[1] - ny, base + h0 / 5))
            edges.extend(zip(points, (*points[1:], points[0])))
    elif isinstance(path, WallRing) and geometry.clip_bounds is not None:
        x0, y0, x1, y1 = geometry.clip_bounds
        angles = [atan2(y - path.center[1], x - path.center[0]) for x in (x0, x1) for y in (y0, y1)]
        middle = angles[0]
        angles = [a + 2 * pi * round((middle - a) / (2 * pi)) for a in angles]
        first, last = min(angles), max(angles)
        knots = tuple((a + 2*pi*round((middle-a)/(2*pi)), h) for a,h in geometry.height_profile)
        steps = sorted({*np.linspace(first, last, max(2, ceil((last-first)/.004)+1)).tolist(),
                        *(a for a, _ in knots if first < a < last)})
        for radius in (path.radius_feet / 5 - width, path.radius_feet / 5 + width):
            points = [(path.center[0] + radius*cos(a), path.center[1] + radius*sin(a),
                       base + (float(np.interp(a, [k[0] for k in knots], [k[1] for k in knots]))
                               if knots else geometry.height_feet) / 5) for a in steps]
            edges.extend(zip(points, points[1:]))
    clipped = []
    for a, b in edges:
        low, high = 0., 1.
        if geometry.clip_bounds is not None:
            for axis in (0, 1):
                delta = b[axis] - a[axis]
                if abs(delta) < 1e-12:
                    if not geometry.clip_bounds[axis] <= a[axis] <= geometry.clip_bounds[axis+2]:
                        high = -1.
                    continue
                t0, t1 = sorted(((geometry.clip_bounds[axis]-a[axis])/delta,
                                 (geometry.clip_bounds[axis+2]-a[axis])/delta))
                low, high = max(low, t0), min(high, t1)
        if low < high:
            clipped.append((tuple(a[i]+(b[i]-a[i])*low for i in range(3)),
                            tuple(a[i]+(b[i]-a[i])*high for i in range(3))))
    if isinstance(path, WallRing) and geometry.clip_bounds is not None:
        # Cutting an annulus creates real end caps as well as clipped arc edges.
        # Join surviving arc endpoints/corners on each finite clip boundary.
        def top_at(x: float, y: float) -> tuple[float, float, float]:
            angle = atan2(y-path.center[1], x-path.center[0])
            if knots:
                angle += 2*pi*round(((knots[0][0]+knots[-1][0])/2-angle)/(2*pi))
            height = float(np.interp(angle, [k[0] for k in knots], [k[1] for k in knots])) if knots else geometry.height_feet
            return x, y, base + height / 5
        caps = []
        for axis in (0, 1):
            for bound in (geometry.clip_bounds[axis], geometry.clip_bounds[axis+2]):
                points = {p for pair in clipped for p in pair if abs(p[axis]-bound) < 1e-8}
                for other in (geometry.clip_bounds[1-axis], geometry.clip_bounds[3-axis]):
                    x, y = (bound, other) if axis == 0 else (other, bound)
                    if abs(hypot(x-path.center[0], y-path.center[1])-path.radius_feet/5) <= width:
                        points.add(top_at(x,y))
                ordered = sorted(points, key=lambda p: p[1-axis])
                for a, b in zip(ordered, ordered[1:]):
                    mx, my = (a[0]+b[0])/2, (a[1]+b[1])/2
                    if abs(hypot(mx-path.center[0], my-path.center[1])-path.radius_feet/5) <= width + 1e-4:
                        caps.append((a, b))
        clipped.extend(caps)
    return tuple(clipped)


def wall_shadow_planes(geometry: WallAssemblyPresentationGeometry, eye: tuple[float, float, float],
                       target: tuple[int, int]) -> tuple[tuple[float, float, float], ...]:
    """The existing visual lower-plane representation behind a finite wall's top edges.

    These planes only trim volume artwork; authoritative sight/light remains the
    shared analytic line intersection. Raised solids which the eye sees beneath
    do not become an infinite downward shadow.
    """
    if geometry.base_height_steps > eye[2] or geometry.removed_cells or geometry.removed_sections:
        return ()
    planes = set()
    for a, b in _wall_top_edges(geometry):
        ux, uy, uz = (a[i] - eye[i] for i in range(3))
        vx, vy, vz = (b[i] - eye[i] for i in range(3))
        denominator = ux * vy - uy * vx
        if abs(denominator) < 1e-10:
            continue
        slope_x, slope_y = (uz*vy-uy*vz)/denominator, (ux*vz-uz*vx)/denominator
        ex, ey = b[0]-a[0], b[1]-a[1]
        for tx, ty in ((target[0]+dx, target[1]+dy) for dx, dy in ((-.5,-.5),(-.5,.5),(.5,-.5),(.5,.5),(0.,0.))):
            dx, dy = tx-eye[0], ty-eye[1]
            cross = dx*ey-dy*ex
            if abs(cross) < 1e-10:
                continue
            t = ((a[0]-eye[0])*ey-(a[1]-eye[1])*ex)/cross
            u = ((a[0]-eye[0])*dy-(a[1]-eye[1])*dx)/cross
            if 0 < t < 1 and 0 <= u <= 1:
                planes.add((slope_x, slope_y, eye[2]-slope_x*eye[0]-slope_y*eye[1]))
                break
    return tuple(sorted(planes))
