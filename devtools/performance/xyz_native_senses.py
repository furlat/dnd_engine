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
from dnd.core.navigation import route_destinations
from dnd.maps import xyz_buildings
from dnd.maps.xyz_buildings import build_xyz_buildings, scene_data
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import LightLevel, MovementMode, WorldEdgeChannel


def build(default_light=LightLevel.BRIGHT_LIGHT, *, scene_path=None):
    reset_engine_runtime()
    grid = get_map()
    grid.disable_events()
    # Select the frozen input document for this offline fixture, retaining the
    # same native authoring function and restoring its normal source afterward.
    previous = xyz_buildings.SOURCE
    try:
        if scene_path is not None:
            xyz_buildings.SOURCE = scene_path
        build_xyz_buildings(grid, default_light=default_light)
    finally:
        xyz_buildings.SOURCE = previous
    grid.enable_events(flush_pending=False)
    return grid


def stairs_comparison(samples):
    plain = Path('agent_docs/research/xyz_evidence_2026-10-28/no-stairs.json')
    probes = json.loads(plain.read_text())['probes']
    rows = []
    for name, path in [('without-stairs', plain), ('with-stairs', xyz_buildings.SOURCE)]:
        grid = build(scene_path=path)
        for probe in probes:
            origin = tuple(probe['point'])
            assert grid.has_tile(*origin)
            for operation, radius in [('sight', 30), ('walking', 30), ('walking', 60)]:
                times = []
                for index in range(samples + 2):
                    if operation == 'sight':
                        grid._fov_cache.clear()
                    else:
                        grid._path_cache.clear()
                    wall, cpu = perf_counter_ns(), process_time_ns()
                    result = (grid.compute_fov_cells([(origin, radius)])[0] if operation == 'sight'
                              else grid.compute_paths(origin, max_distance=radius))
                    sample = [(perf_counter_ns()-wall)/1e6, (process_time_ns()-cpu)/1e6]
                    if index >= 2:
                        times.append(sample)
                reached = len(result) if operation == 'sight' else len(route_destinations(result))
                rows.append({'layout': name, 'supports': len(grid.get_all_tiles()), 'probe': probe,
                             'operation': operation, 'budget_ft': radius*5, 'reached': reached,
                             'wall_ms': median(t[0] for t in times), 'cpu_ms': median(t[1] for t in times),
                             'samples_wall_cpu_ms': times})
        grid.clear()
    return rows


def scaling(samples):
    """Bounded support-count/level and movement-budget comparisons, no actors.

    Rectangular floors deliberately have no connectors or holes: these rows
    isolate kernel scaling. The exact connected scene below exercises transfers.
    Fresh-result caches are cleared outside measured spans; prepared geometry is
    retained for warm queries. A cache-hit row is measured separately.
    """
    rows = []
    layouts = [('flat-256', 16, 16, 1), ('stacked-768', 16, 16, 3),
               ('stacked-1536', 16, 16, 6), ('flat-1536', 48, 32, 1),
               ('three-level-1536', 32, 16, 3), ('exact-buildings', 0, 0, 0)]
    for name, width, height, levels in layouts:
        started = perf_counter_ns()
        if name == 'exact-buildings':
            grid = build()
            origin = (8, 2, 0)  # Courtyard: open takeoff toward buildings/rim.
        else:
            grid = reset_engine_runtime()
            grid.disable_events()
            for z in range(0, levels * 2, 2):
                for x in range(width):
                    for y in range(height):
                        grid.set_tile(x, y, z)
            grid.enable_events(flush_pending=False)
            origin = (0, 0, 0)
        build_ms = (perf_counter_ns() - started) / 1e6
        supports = set(grid.get_all_tiles())
        assert origin in supports
        for operation, budget in [('sight', 300), *[(mode, feet)
                for mode in ('walking', 'flying') for feet in (30, 60, 120)]]:
            if operation == 'sight':
                query = lambda: grid.compute_fov_cells([(origin, budget / 5)])[0]
                cache = grid._fov_cache
            else:
                mode = MovementMode.WALKING if operation == 'walking' else MovementMode.FLYING
                query = lambda: grid.compute_paths(origin, max_distance=budget / 5, movement_mode=mode)
                cache = grid._path_cache
            cache.clear()
            grid._layered_geometry.clear()
            wall, cpu = perf_counter_ns(), process_time_ns()
            result = query()
            cold = [(perf_counter_ns()-wall)/1e6, (process_time_ns()-cpu)/1e6]
            times, hits = [], []
            for index in range(samples + 2):
                cache.clear()
                wall, cpu = perf_counter_ns(), process_time_ns()
                result = query()
                fresh = [(perf_counter_ns()-wall)/1e6, (process_time_ns()-cpu)/1e6]
                wall, cpu = perf_counter_ns(), process_time_ns()
                query()
                hit = [(perf_counter_ns()-wall)/1e6, (process_time_ns()-cpu)/1e6]
                if index >= 2:
                    times.append(fresh)
                    hits.append(hit)
            reached = (set(map(tuple, result.tolist())) if operation == 'sight'
                       else set(route_destinations(result)))
            returned_cells = len(reached)
            if operation == 'sight':
                # The legacy shadowcast includes the opaque padding perimeter;
                # count real receiver supports separately from raw kernel cells.
                reached &= supports
            else:
                assert reached <= supports, (name, operation, reached-supports)
            row = {'layout': name, 'supports': len(supports), 'levels': len({p[2] for p in supports}),
                   'origin': origin, 'operation': operation, 'budget_ft': budget,
                   'build_ms': build_ms, 'cold_wall_cpu_ms': cold, 'fresh_wall_cpu_ms': times,
                   'cache_hit_wall_cpu_ms': hits, 'wall_ms': median(t[0] for t in times),
                   'cpu_ms': median(t[1] for t in times), 'reached': len(reached), 'returned_cells': returned_cells,
                   'reached_by_z': {z: sum(p[2] == z for p in reached) for z in sorted({p[2] for p in supports})},
                   'retained_geometry': grid.sight_cache_diagnostics()}
            rows.append(row)
            print(json.dumps({k: row[k] for k in ('layout', 'operation', 'budget_ft', 'wall_ms', 'reached')}), flush=True)
        grid.clear()
        assert not grid.sight_cache_diagnostics()['fov_entries']
    reset_engine_runtime()
    return {'source': str(Path.cwd()), 'scope': 'Native fresh and cached kernels only; wall/CPU milliseconds. '
            'Equal support counts use different XY bounds. No actors, publication or logging. '
            'Flat flight follows the new supported-transfer rule and is not an old-XY parity claim.', 'rows': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=20)
    parser.add_argument('--scaling', action='store_true')
    parser.add_argument('--stairs-comparison', action='store_true')
    args = parser.parse_args()
    if args.scaling:
        args.output.write_text(json.dumps(scaling(args.samples), indent=2)+'\n')
        return
    if args.stairs_comparison:
        args.output.write_text(json.dumps(stairs_comparison(args.samples), indent=2)+'\n')
        return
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
