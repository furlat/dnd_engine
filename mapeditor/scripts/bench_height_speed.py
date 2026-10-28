"""Paired centre-height optimization against the preserved local pre-change file.

The baseline is mapeditor/artifacts/flat_before_height_speed.py. Both sides use
identical prepared scenes and solve anew; timing never includes result caching.
"""
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from mapeditor.artifacts import flat_before_height_speed as before
from mapeditor import flat_solvers as after
from mapeditor.solvers import prepare


def main():
    root = Path('mapeditor/artifacts')
    scene = json.loads((root/'annotated-fixture.json').read_text())
    geometry = prepare(scene, .8)
    modules = {'before': before, 'after': after}
    prepared = {}
    prep = {name: [] for name in modules}
    for iteration in range(31):
        order = list(modules) if iteration % 2 else list(reversed(modules))
        for name in order:
            start = perf_counter()
            prepared[name] = modules[name].prepare_flat(geometry, .8)
            elapsed = (perf_counter()-start)*1000
            if iteration:
                prep[name].append(elapsed)
    policies = ('floor_gaps', 'height_limits', 'height_corners')
    rows = []
    for index, probe in enumerate(scene['probes']):
        origin = np.array(probe['point'], dtype=float) + [0, 0, .8]
        for policy in policies:
            answers = {name: module.flat_visibility(prepared[name], origin, 30, .8, policy)
                       for name, module in modules.items()}
            assert np.array_equal(answers['before'], answers['after']), (index, policy)
            samples = {name: [] for name in modules}
            for iteration in range(101):
                order = list(modules) if iteration % 2 else list(reversed(modules))
                for name in order:
                    start = perf_counter()
                    modules[name].flat_visibility(prepared[name], origin, 30, .8, policy)
                    elapsed = (perf_counter()-start)*1000
                    if iteration:
                        samples[name].append(elapsed)
            rows.append({'observer': index+1, 'policy': policy,
                         'median_ms': {name: median(values) for name, values in samples.items()}})
    data = prepared['after']
    extra_bytes = data.target_xy.nbytes + data.floor_cells.nbytes
    extra_bytes += sum(sum(array.nbytes for array in plan) for plan in data.floor_crossings)
    result = {'tiles': len(geometry.positions), 'observers': len(scene['probes']),
              'fresh_query_samples_per_method_per_observer': 100,
              'flat_prepare_ms': {name: median(values) for name, values in prep.items()},
              'extra_prepared_bytes': extra_bytes,
              'median_ms': {policy: {name: median(row['median_ms'][name] for row in rows if row['policy'] == policy)
                                    for name in modules} for policy in policies},
              'identical_masks': True, 'rows': rows}
    (root/'height-speed-results.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({key: value for key, value in result.items() if key != 'rows'}, indent=2))


if __name__ == '__main__':
    main()
