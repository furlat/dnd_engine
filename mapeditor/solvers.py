"""Experimental point visibility, shared-XY visibility and floor connectivity.

One coordinate unit is five feet. These pure functions have no engine globals.
Floors are opaque horizontal surfaces; edges have finite vertical extent. Sight
is a segment between points above supports, not creature visibility or cover.
"""

from collections import defaultdict
from dataclasses import dataclass
from math import floor, sqrt
from heapq import heappop, heappush

import numpy as np

EPS = 1e-8


@dataclass(slots=True)
class Geometry:
    positions: list[tuple[int, int, int]]
    targets: np.ndarray
    xy: np.ndarray
    xy_index: np.ndarray
    faces: list[tuple[int, float, float, float, float, float]]
    walls: dict[tuple[int, float], np.ndarray]
    floors: dict[int, np.ndarray]
    offset: tuple[int, int]
    edges: list[dict]
    links: list[dict]


def prepare(document: dict, eye_height: float) -> Geometry:
    positions = [(p['x'], p['y'], p['z']) for p in document['floors']]
    targets = np.array(positions, dtype=np.float64).reshape(-1, 3)
    targets[:, 2] += eye_height
    xy, xy_index = np.unique(targets[:, :2], axis=0, return_inverse=True)
    faces = []
    walls = defaultdict(list)
    for edge in document['edges']:
        if edge['kind'] == 'door' and edge['open']:
            continue
        axis = 0 if edge['side'] == 'east' else 1
        plane = edge['x' if axis == 0 else 'y'] + .5
        transverse = edge['y' if axis == 0 else 'x']
        lo, hi = edge['z'], edge['z'] + edge['height']
        intervals = [(lo, hi)]
        if edge['kind'] == 'window':
            intervals = [(lo, lo + .5), (lo + min(1.8, edge['height']), hi)]
        for bottom, top in intervals:
            if top <= bottom:
                continue
            face = (axis, plane, transverse - .5, transverse + .5, bottom, top)
            faces.append(face)
            walls[(axis, plane)].append(face[2:])
    min_x = min(p[0] for p in positions)
    min_y = min(p[1] for p in positions)
    width = max(p[0] for p in positions) - min_x + 1
    depth = max(p[1] for p in positions) - min_y + 1
    floors = {}
    for x, y, z in positions:
        faces.append((2, z, x - .5, x + .5, y - .5, y + .5))
        if z not in floors:
            floors[z] = np.zeros((width, depth), dtype=bool)
        floors[z][x - min_x, y - min_y] = True
    return Geometry(positions, targets, xy, xy_index, faces,
                    {k: np.array(v) for k, v in walls.items()}, floors,
                    (min_x, min_y), document['edges'], document['links'])


def reference(geometry: Geometry, origin: np.ndarray, radius: float) -> np.ndarray:
    """Deliberately simple independent segment / finite-face reference."""
    result = np.zeros(len(geometry.positions), dtype=bool)
    for index, target in enumerate(geometry.targets):
        delta = target - origin
        if float(delta @ delta) > radius * radius + EPS:
            continue
        blocked = False
        for axis, plane, low_a, high_a, low_b, high_b in geometry.faces:
            if abs(delta[axis]) < EPS:
                continue
            t = (plane - origin[axis]) / delta[axis]
            if not EPS < t < 1 - EPS:
                continue
            a, b = ((1, 2) if axis == 0 else (0, 2) if axis == 1 else (0, 1))
            hit_a, hit_b = origin[a] + t * delta[a], origin[b] + t * delta[b]
            if low_a - EPS <= hit_a <= high_a + EPS and low_b - EPS <= hit_b <= high_b + EPS:
                blocked = True
                break
        result[index] = not blocked
    return result


def shared_xy(geometry: Geometry, origin: np.ndarray, radius: float) -> np.ndarray:
    """Reuse XY intersections for stacked receivers, then batch height checks.

    Vertical faces are grouped by their XY plane. Horizontal support occupancy
    is indexed once per Z, avoiding a receiver × floor-tile intersection tensor.
    No voxel volume, flattened floor choice or per-receiver Python ray walk.
    """
    delta = geometry.targets - origin
    visible = np.einsum('ij,ij->i', delta, delta) <= radius * radius + EPS
    xy_delta = geometry.xy - origin[:2]
    for (axis, plane), spans in geometry.walls.items():
        denominator = xy_delta[:, axis]
        t_xy = np.divide(plane - origin[axis], denominator,
                         out=np.full(len(denominator), -1.), where=np.abs(denominator) >= EPS)
        transverse = origin[1 - axis] + t_xy * xy_delta[:, 1 - axis]
        crossing = (t_xy > EPS) & (t_xy < 1 - EPS)
        # Each XY crossing is shared by all receiver heights at that XY.
        t = t_xy[geometry.xy_index]
        hit_z = origin[2] + t * delta[:, 2]
        for low_a, high_a, low_z, high_z in spans:
            xy_hit = crossing & (transverse >= low_a - EPS) & (transverse <= high_a + EPS)
            visible &= ~(xy_hit[geometry.xy_index] & (hit_z >= low_z - EPS) & (hit_z <= high_z + EPS))
    for z, occupied in geometry.floors.items():
        t = np.divide(z - origin[2], delta[:, 2], out=np.full(len(delta), -1.),
                      where=np.abs(delta[:, 2]) >= EPS)
        crossing = (t > EPS) & (t < 1 - EPS)
        hit_xy = origin[:2] + t[:, None] * delta[:, :2]
        # Closed face edges: a ray exactly on a tile seam touches either tile.
        for dx, dy in ((-EPS, -EPS), (-EPS, EPS), (EPS, -EPS), (EPS, EPS)):
            x = np.floor(hit_xy[:, 0] + .5 + dx).astype(int) - geometry.offset[0]
            y = np.floor(hit_xy[:, 1] + .5 + dy).astype(int) - geometry.offset[1]
            valid = crossing & (x >= 0) & (x < occupied.shape[0]) & (y >= 0) & (y < occupied.shape[1])
            indexes = np.flatnonzero(valid)
            visible[indexes] &= ~occupied[x[indexes], y[indexes]]
    return visible


@dataclass(slots=True)
class MovementGraph:
    positions: list[tuple[int, int, int]]
    indexes: dict[tuple[int, int, int], int]
    neighbors: list[list[tuple[int, float]]]


def connector_blocked(a: tuple[int, int, int], b: tuple[int, int, int], edges: list[dict]) -> bool:
    """Authored stair transfers still cannot cross closed boundaries.

    Use the existing movement sample half a height-step above support. Windows
    block walking across their whole face, regardless of their optical opening.
    Floor shafts are authored with the connector, not inferred from this segment.
    """
    for edge in edges:
        if edge['kind'] == 'door' and edge['open']:
            continue
        axis = 0 if edge['side'] == 'east' else 1
        delta = b[axis]-a[axis]
        if not delta:
            continue
        fraction = (edge['x' if axis == 0 else 'y']+.5-a[axis])/delta
        if not 0 < fraction < 1:
            continue
        across = a[1-axis] + fraction*(b[1-axis]-a[1-axis])
        z = a[2]+.5 + fraction*(b[2]-a[2])
        centre = edge['y' if axis == 0 else 'x']
        if centre-.5-EPS <= across <= centre+.5+EPS and edge['z'] <= z < edge['z']+edge['height']:
            return True
    return False


def prepare_movement(geometry: Geometry) -> MovementGraph:
    indexes = {p: i for i, p in enumerate(geometry.positions)}
    neighbors = [[] for _ in geometry.positions]
    blocked = set()
    for edge in geometry.edges:
        if edge['kind'] == 'door' and edge['open']:
            continue
        x, y = edge['x'], edge['y']
        for z in geometry.floors:
            if edge['z'] <= z+.5 < edge['z']+edge['height']:
                a, b = (x, y, z), (x+(edge['side'] == 'east'), y+(edge['side'] == 'south'), z)
                blocked.add((a, b))
    for a, i in indexes.items():
        x, y, z = a
        for b in ((x+1, y, z), (x, y+1, z)):
            if b in indexes and (a, b) not in blocked:
                j = indexes[b]
                neighbors[i].append((j, 1.))
                neighbors[j].append((i, 1.))
    for link in geometry.links:
        a, b = tuple(link['a']), tuple(link['b'])
        if a == b or a not in indexes or b not in indexes or connector_blocked(a, b, geometry.edges):
            continue
        cost = link.get('cost_feet')
        cost = cost/5 if cost is not None else sqrt(sum((u-v)**2 for u, v in zip(a, b)))
        i, j = indexes[a], indexes[b]
        neighbors[i].append((j, cost))
        neighbors[j].append((i, cost))
    return MovementGraph(geometry.positions, indexes, neighbors)


def movement(graph: MovementGraph, start: tuple[int, int, int], radius: float,
             destination: tuple[int, int, int] | None = None) -> tuple[np.ndarray, list, float | None]:
    """Weighted shortest routes over distinct support nodes, with a range budget."""
    source = graph.indexes[start]
    distances = [float('inf')]*len(graph.positions)
    previous = [-1]*len(graph.positions)
    distances[source] = 0.
    queue = [(0., source)]
    while queue:
        cost, a = heappop(queue)
        if cost > distances[a]:
            continue
        for b, step in graph.neighbors[a]:
            candidate = cost+step
            if candidate <= radius+EPS and candidate < distances[b]:
                distances[b] = candidate
                previous[b] = a
                heappush(queue, (candidate, b))
    reached = np.isfinite(distances)
    route, route_cost = [], None
    target = graph.indexes.get(destination) if destination is not None else None
    if target is not None and reached[target]:
        route_cost = distances[target]*5
        while target != -1:
            route.append(graph.positions[target])
            target = previous[target]
        route.reverse()
    return reached, route, route_cost


SOLVERS = {'shared_xy': shared_xy, 'reference': reference}
