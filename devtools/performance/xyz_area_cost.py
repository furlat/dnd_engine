"""Compare a repeated planar circle + one height-table pass with own-floor areas.

Fresh answers and cold geometry are separate. Existing line-of-effect allowances
come from the first area-review01 calibration; new connected-spread allowances
are written from baseline-only samples before running any candidate. No full
cast/Preview/publication performance is implied by this kernel measurement.
"""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns

from dnd.core.aoe import Sphere, objective_footprint
from dnd.core.geometry import circle_positions
from dnd.core.gridmap import get_map
from dnd.maps.xyz_buildings import build_xyz_buildings
from dnd.runtime_reset import reset_engine_runtime


ORIGINS = {'single_hole': (-2, 3, 2), 'aligned_shaft': (-1, 3, 0),
           'balcony': (3, 4, 4), 'courtyard': (8, 6, 0)}


def layered_sphere(shape: Sphere, origin: tuple[int, int, int]):
    """Keep native own-floor spread; one shared XY/height solve filters other floors.

    There is no recursive solve from each reached cell, stair graph traversal,
    corner ray sampling, or volumetric radius slicing.
    """
    grid = get_map()
    radius = shape.max_radius_tiles()
    xy = circle_positions(origin[:2], radius)
    reached = grid.compute_propagation_fov(origin, radius)
    if shape.propagation == 'connected':
        own = grid.connected_propagation_positions(origin, {(x, y, origin[2]) for x, y in xy})
        return frozenset(own).union((x, y, z) for x, y, z in reached
            if z != origin[2] and abs(z-origin[2]) <= radius and (x, y) in xy)
    return frozenset((x, y, z) for x, y, z in reached
                     if abs(z-origin[2]) <= radius and (x, y) in xy)


def measure(operation, *, cold=False):
    grid = get_map()
    grid._propagation_fov_cache.clear()
    if cold:
        grid._layered_geometry.clear()
    wall, cpu = perf_counter_ns(), process_time_ns()
    result = operation()
    return {'wall_ms': (perf_counter_ns()-wall)/1e6,
            'cpu_ms': (process_time_ns()-cpu)/1e6, 'cells': len(result)}, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allowances', type=Path, required=True,
                        help='First area-review01 calibration.json; never a later larger spread.')
    parser.add_argument('--connected-allowances', type=Path, required=True)
    parser.add_argument('--calibrate-connected-only', action='store_true',
                        help='Create the connected baseline allowance once, without candidate calls.')
    args = parser.parse_args()
    if args.calibrate_connected_only and args.connected_allowances.exists():
        parser.error('Connected allowances already exist; they cannot be recalibrated')
    if not args.calibrate_connected_only and not args.connected_allowances.exists():
        parser.error('Record connected baseline allowances first')
    args.output.mkdir(parents=True, exist_ok=False)
    held = json.loads(args.allowances.read_text())['allowance']
    connected = {} if args.calibrate_connected_only else json.loads(args.connected_allowances.read_text())
    reset_engine_runtime()
    grid = get_map()
    grid.disable_events()
    build_xyz_buildings(grid, exercise=True)
    grid.enable_events(flush_pending=False)
    operations, allowance = {}, {}
    for mode in ('line_of_effect', 'connected'):
        shape = Sphere(radius_feet=20, propagation=mode)
        for name, point in ORIGINS.items():
            key = f'{mode}/{name}'
            pair = (lambda point=point, shape=shape: objective_footprint(shape, point, point),
                    lambda point=point, shape=shape: layered_sphere(shape, point))
            operations[key] = (point, pair)
            # Baseline-only warmup and calibration precede any candidate calls.
            # The line-of-effect baseline already solves layered propagation,
            # then intersects away the other floors.
            for _ in range(3):
                measure(pair[0])
            if mode == 'line_of_effect':
                allowance[key] = held[name]
            elif args.calibrate_connected_only:
                samples = [measure(pair[0])[0] for _ in range(3)]
                connected[key] = {'samples': samples, **{metric:
                    max(r[metric] for r in samples)-min(r[metric] for r in samples)
                    for metric in ('wall_ms', 'cpu_ms')}}
                allowance[key] = connected[key]
            else:
                allowance[key] = connected[key]
    if args.calibrate_connected_only:
        args.connected_allowances.write_text(json.dumps(connected, indent=2)+'\n')
        return
    (args.output/'calibration.json').write_text(json.dumps({
        'prior_allowances': str(args.allowances), 'allowance': allowance}, indent=2)+'\n')
    report = {}
    for key, (origin, pair) in operations.items():
        samples = {'own_floor': [], 'layered': []}
        cold = {'own_floor': [], 'layered': []}
        answers = {}
        for repeat in range(3):
            for index in ((0, 1) if repeat % 2 == 0 else (1, 0)):
                label = ('own_floor', 'layered')[index]
                # Prepare BOTH alternatives after a geometry reset before the
                # fresh-answer row; cold rows below are not mixed into this gate.
                for operation in pair:
                    measure(operation)
                row, answer = measure(pair[index])
                samples[label].append(row)
                answers[label] = answer
                cold[label].append(measure(pair[index], cold=True)[0])
        assert answers['own_floor'] == frozenset(p for p in answers['layered'] if p[2] == origin[2])
        comparisons = {metric: {'delta': median(r[metric] for r in samples['layered'])
                               - median(r[metric] for r in samples['own_floor']),
                               'allowance': allowance[key][metric]} for metric in ('wall_ms', 'cpu_ms')}
        for comparison in comparisons.values():
            comparison['passed'] = comparison['delta'] <= comparison['allowance']
        report[key] = {'origin': origin, 'samples': samples, 'cold_samples': cold,
            'comparisons': comparisons,
            'reached_by_floor': {z: sum(p[2] == z for p in answers['layered']) for z in grid.cell_exists}}
    (args.output/'comparison.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({key: row['comparisons'] for key, row in report.items()}, indent=2))
    reset_engine_runtime()
    if any(not comparison['passed'] for row in report.values() for comparison in row['comparisons'].values()):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
