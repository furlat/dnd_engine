"""Pure wall-shell and one-sided band rasterization on five-foot cells."""

from functools import lru_cache
from math import ceil, floor, hypot, pi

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
