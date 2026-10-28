"""Offline source-sampling experiment; does not register or change app solvers.

Run: uv run --no-sync python -m mapeditor.scripts.probe_samples FIXTURE.json
Target points stay at their existing height. This is not full space-to-space
visibility or cover. Samples sit just inside boundaries to avoid endpoint leaks.
"""

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from mapeditor.solvers import EPS, Geometry, prepare, reference, shared_xy

INSET = 1e-5


def origins(point, height, count):
    x, y, z = point
    result = [(x, y, z + height)]
    if count > 1:
        for sample_z in ([z + height] if count == 5 else [z + height, z + INSET]):
            result.extend((x + dx, y + dy, sample_z)
                          for dx in (-.5 + INSET, .5 - INSET)
                          for dy in (-.5 + INSET, .5 - INSET))
    return np.array(result)


def repeated(geometry, sources, radius, solver=shared_xy):
    visible = np.zeros(len(geometry.positions), dtype=bool)
    for source in sources:
        visible |= solver(geometry, source, radius)
    return visible


def batched(geometry: Geometry, sources: np.ndarray, radius: float):
    """Share XY crossings between upper/lower source samples; batch source Z.

    Memory is sources × receivers, not rays × all obstacle tiles. As in the
    current candidate, wall spans and floor levels still have Python loops.
    """
    source_xy, source_index = np.unique(sources[:, :2], axis=0, return_inverse=True)
    delta = geometry.targets[None, :, :] - sources[:, None, :]
    visible = np.einsum('sni,sni->sn', delta, delta) <= radius * radius + EPS
    xy_delta = geometry.xy[None, :, :] - source_xy[:, None, :]
    for (axis, plane), spans in geometry.walls.items():
        denominator = xy_delta[:, :, axis]
        t_xy = np.divide(plane - source_xy[:, axis, None], denominator,
                         out=np.full(denominator.shape, -1.), where=np.abs(denominator) >= EPS)
        transverse = source_xy[:, 1-axis, None] + t_xy * xy_delta[:, :, 1-axis]
        crossing = (t_xy > EPS) & (t_xy < 1 - EPS)
        t = t_xy[source_index[:, None], geometry.xy_index[None, :]]
        hit_z = sources[:, 2, None] + t * delta[:, :, 2]
        for low_a, high_a, low_z, high_z in spans:
            xy_hit = crossing & (transverse >= low_a - EPS) & (transverse <= high_a + EPS)
            visible &= ~(xy_hit[source_index[:, None], geometry.xy_index[None, :]] &
                         (hit_z >= low_z - EPS) & (hit_z <= high_z + EPS))
    for z, occupied in geometry.floors.items():
        t = np.divide(z - sources[:, 2, None], delta[:, :, 2],
                      out=np.full(visible.shape, -1.), where=np.abs(delta[:, :, 2]) >= EPS)
        crossing = (t > EPS) & (t < 1 - EPS)
        hit_xy = sources[:, None, :2] + t[:, :, None] * delta[:, :, :2]
        for dx, dy in ((-EPS, -EPS), (-EPS, EPS), (EPS, -EPS), (EPS, EPS)):
            x = np.floor(hit_xy[:, :, 0] + .5 + dx).astype(int) - geometry.offset[0]
            y = np.floor(hit_xy[:, :, 1] + .5 + dy).astype(int) - geometry.offset[1]
            valid = crossing & (x >= 0) & (x < occupied.shape[0]) & (y >= 0) & (y < occupied.shape[1])
            row, col = np.nonzero(valid)
            visible[row, col] &= ~occupied[x[row, col], y[row, col]]
    return visible.any(axis=0)


def verify_boundaries():
    document = {'floors': [{'x': x, 'y': 0, 'z': 0} for x in (0, 1)],
                'edges': [{'x': 0, 'y': 0, 'z': 0, 'side': 'east', 'kind': 'wall', 'height': 2}], 'links': []}
    geometry = prepare(document, .8)
    for count in (1, 5, 9):
        samples = origins((0, 0, 0), .8, count)
        assert batched(geometry, samples, 30).tolist() == [True, False]
        assert repeated(geometry, samples, 30, reference).tolist() == [True, False]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path)
    args = parser.parse_args()
    document = json.loads(args.fixture.read_text())
    height, radius = .8, 30.
    preparation = []
    for _ in range(9):
        start = perf_counter()
        geometry = prepare(document, height)
        preparation.append((perf_counter()-start)*1000)
    verify_boundaries()
    rows = []
    # Alternate method ordering between iterations; report per-observer medians.
    jobs = [('centre', 1, repeated), ('five_repeated', 5, repeated), ('five_batch', 5, batched),
            ('nine_repeated', 9, repeated), ('nine_batch', 9, batched)]
    for index, probe in enumerate(document['probes']):
        timings = {name: [] for name, _, _ in jobs}
        results = {}
        for iteration in range(10):
            for name, count, solve in jobs[iteration % len(jobs):] + jobs[:iteration % len(jobs)]:
                start = perf_counter()
                visible = solve(geometry, origins(probe['point'], height, count), radius)
                elapsed = (perf_counter()-start)*1000
                results[name] = visible
                if iteration:
                    timings[name].append(elapsed)
        assert np.array_equal(results['five_repeated'], results['five_batch'])
        assert np.array_equal(results['nine_repeated'], results['nine_batch'])
        # Independent scalar oracle at room centre, courtyard and all four cliff lips.
        if index in (0, 6, 21, 22, 23, 24):
            oracle = repeated(geometry, origins(probe['point'], height, 9), radius, reference)
            assert np.array_equal(oracle, results['nine_batch'])
        rows.append({'observer': index+1, 'name': probe['name'], 'point': probe['point'],
                     'median_ms': {k: median(v) for k, v in timings.items()},
                     'visible_counts': {k: int(v.sum()) for k, v in results.items()},
                     'five_extra': [geometry.positions[i] for i in np.flatnonzero(results['five_batch'] & ~results['centre'])],
                     'nine_extra_over_five': [geometry.positions[i] for i in np.flatnonzero(results['nine_batch'] & ~results['five_batch'])]})
    summary = {'surfaces': len(geometry.positions), 'observers': len(rows), 'source_height_ft': height*5,
               'target_height_ft': height*5, 'radius_ft': radius*5, 'prepare_median_ms': median(preparation),
               'checks': 'all observers batch/repeated parity; six observers scalar oracle; closed-boundary no leak',
               'methods': {name: {'median_ms': median(row['median_ms'][name] for row in rows),
                                   'min_ms': min(row['median_ms'][name] for row in rows),
                                   'max_ms': max(row['median_ms'][name] for row in rows)} for name, _, _ in jobs},
               'rows': rows}
    output = args.fixture.parent / 'source-sampling-results.json'
    output.write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != 'rows'}, indent=2))
    for index in (0, 6, 21):
        row = rows[index]
        print(json.dumps({k: v for k, v in row.items() if k not in ('five_extra', 'nine_extra_over_five')}))
    print(f'Saved {output}')


if __name__ == '__main__':
    main()
