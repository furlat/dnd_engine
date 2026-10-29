"""Fresh native sight on the frozen stacked scene; geometry, preparation and CPU separated.

This is a sensory fixture, not the playable M4 encounter/catalog delivery.
"""
import argparse
import cProfile
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from dnd.core.gridmap import get_map
from dnd.maps.xyz_buildings import build_xyz_buildings, scene_data
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import LightLevel, WorldEdgeChannel


def build(default_light=LightLevel.BRIGHT_LIGHT):
    reset_engine_runtime()
    grid = get_map()
    grid.disable_events()
    build_xyz_buildings(grid, default_light=default_light)
    grid.enable_events(flush_pending=False)
    return grid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=20)
    args = parser.parse_args()
    document = scene_data()
    grid = build()
    rows = []
    for probe in document['probes']:
        origin = tuple(probe['point'])
        requests = [(origin, 30, origin[2]+1.2)]
        grid._layered_geometry.clear()
        cold_start = perf_counter_ns()
        grid._compute_layered_fovs(requests, WorldEdgeChannel.OPTICAL)
        cold_ms = (perf_counter_ns()-cold_start)/1e6
        times = []
        for index in range(args.samples+3):
            wall, cpu = perf_counter_ns(), process_time_ns()
            # Fresh answer, with the native revision-qualified geometry snapshot.
            result = grid._compute_layered_fovs(requests, WorldEdgeChannel.OPTICAL)[0]
            sample = ((perf_counter_ns()-wall)/1e6, (process_time_ns()-cpu)/1e6)
            if index >= 3:
                times.append(sample)
        reached = set(map(tuple, result.tolist()))
        rows.append({'probe': probe, 'cold_prepare_and_solve_ms': cold_ms, 'wall_ms': median(t[0] for t in times),
            'cpu_ms': median(t[1] for t in times), 'samples': times, 'reached': len(reached),
            'retained_geometry': grid.sight_cache_diagnostics(),
            'landmarks': [p['name'] for p in document['probes'] if tuple(p['point']) in reached]})
    profile = cProfile.Profile()
    profile.runcall(grid._compute_layered_fovs, [(tuple(p['point']), 30, p['point'][2]+1.2)
                                             for p in document['probes']], WorldEdgeChannel.OPTICAL)
    profile.create_stats()
    report = {'source': str(Path.cwd()), 'supports': len(grid.get_all_tiles()),
        'edges': len(document['edges']), 'rows': rows,
        'scope': 'Cold preparation+solve and warm fresh-result solve separated; no observer/contact/projection work.',
        'profile': [{'file': file, 'line': line, 'function': name, 'calls': calls, 'self_ms': self_time*1000,
                     'inclusive_ms': total*1000} for (file, line, name), (_, calls, self_time, total, _) in profile.stats.items()]}
    grid.clear()
    report['after_clear'] = grid.sight_cache_diagnostics()
    report['after_reset'] = reset_engine_runtime().sight_cache_diagnostics()
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({'median_wall_ms': median(row['wall_ms'] for row in rows), 'probes': len(rows), 'median_cold_ms': median(row['cold_prepare_and_solve_ms'] for row in rows)}))


if __name__ == '__main__':
    main()
