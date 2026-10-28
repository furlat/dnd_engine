"""Production 2D ground-slice diagnostic in its own process; no engine edits.

Run: uv run --no-sync python -m mapeditor.scripts.baseline_2d FIXTURE.json
Upper floors/rim removed. Ground boundary walls remain. Query result caches are
explicitly cleared outside timing for fresh solves; settled static topology stays.
"""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from dnd.core.gridmap import get_map
from dnd.items.environment import DirectionalWall
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection, WorldEdgeChannel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path)
    args = parser.parse_args()
    document = json.loads(args.fixture.read_text())
    reset_engine_runtime()
    grid = get_map()
    started = perf_counter()
    floors = {(f['x'], f['y']) for f in document['floors'] if f['z'] == 0}
    for x, y in sorted(floors):
        grid.set_tile(x, y)
    walls = []
    for edge in document['edges']:
        if edge['z'] != 0 or edge['kind'] == 'window' or (edge['kind'] == 'door' and edge['open']):
            continue
        x, y = edge['x'], edge['y']
        dx, dy = (1, 0) if edge['side'] == 'east' else (0, 1)
        owner = (x, y)
        direction = CardinalDirection.EAST if dx else CardinalDirection.NORTH
        if owner not in floors:
            owner = (x+dx, y+dy)
            direction = CardinalDirection.WEST if dx else CardinalDirection.SOUTH
        if owner not in floors:
            continue
        wall = DirectionalWall(source_entity_uuid=uuid4(), item_id='sandbox.baseline.wall',
                               blocked_channels=(WorldEdgeChannel.OPTICAL,))
        wall.place_on_grid(owner, boundary_direction=direction)
        walls.append(wall)
    build_ms = (perf_counter()-started)*1000
    observers = [p for p in document['probes'] if p['point'][2] == 0]
    rows = []
    for probe in observers:
        origin = tuple(probe['point'][:2])
        grid._fov_cache.clear()  # Diagnostic cache control, not a production mutation.
        start = perf_counter()
        first = grid.compute_fov_cells([(origin, 30.)])[0]
        first_ms = (perf_counter()-start)*1000
        fresh, cached, public_list = [], [], []
        for _ in range(31):
            grid._fov_cache.clear()
            start = perf_counter()
            result = grid.compute_fov_cells([(origin, 30.)])[0]
            fresh.append((perf_counter()-start)*1000)
            start = perf_counter()
            grid.compute_fov_cells([(origin, 30.)])
            cached.append((perf_counter()-start)*1000)
            grid._fov_cache.clear()
            start = perf_counter()
            grid.compute_fov(origin, 30.)
            public_list.append((perf_counter()-start)*1000)
            assert result.tolist() == first.tolist()
        rows.append({'name': probe['name'], 'origin': origin, 'visible': len(first),
                     'first_ms': first_ms, 'fresh_array_ms': median(fresh[1:]),
                     'fresh_list_ms': median(public_list[1:]), 'cached_ms': median(cached[1:])})
    result = {'tiles': len(floors), 'wall_edges': len(walls), 'radius_ft': 150,
              'build_ms': build_ms, 'observers': len(rows),
              'median_ms': {k: median(r[k] for r in rows)
                            for k in ('fresh_array_ms', 'fresh_list_ms', 'cached_ms')}, 'rows': rows}
    (args.fixture.parent/'production-2d-baseline.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    reset_engine_runtime()


if __name__ == '__main__':
    main()
