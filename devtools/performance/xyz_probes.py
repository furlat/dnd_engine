"""M0: repeat the frozen playground probes at the decided six-foot eye height.

This records sandbox geometry, not production perception or a game timing gate.
Run with --output to retain complete changed-cell sets and fresh-query samples.
"""

import argparse
import json
from pathlib import Path
import platform
from statistics import median
from time import perf_counter_ns, process_time_ns

import numpy as np

from dnd.content.items.world_prop_builders import WORLD_PROP_PROFILES
from mapeditor.flat_solvers import flat_visibility, prepare_flat
from mapeditor.solvers import prepare
from server.protocol import protocol_identity


EVIDENCE = Path('agent_docs/research/xyz_evidence_2026-10-28')


def measure(document, samples):
    prepared, preparation = {}, {}
    for feet in (4, 6):
        start = perf_counter_ns()
        geometry = prepare(document, feet / 5)
        prepared[feet] = prepare_flat(geometry, feet / 5)
        preparation[str(feet)] = (perf_counter_ns() - start) / 1e6
    rows = []
    for probe in document['probes']:
        answers, timing = {}, {4: [], 6: []}
        for repeat in range(samples + 5):
            for feet in ((4, 6) if repeat % 2 else (6, 4)):
                origin = np.array(probe['point'], dtype=float) + (0, 0, feet / 5)
                wall, cpu = perf_counter_ns(), process_time_ns()
                result = flat_visibility(prepared[feet], origin, 30, feet / 5, 'floor_gaps')
                elapsed = {'wall_ms': (perf_counter_ns() - wall) / 1e6,
                           'cpu_ms': (process_time_ns() - cpu) / 1e6}
                if repeat >= 5:
                    timing[feet].append(elapsed)
                answers[feet] = result
        positions = prepared[6].geometry.positions
        rows.append({'probe': probe, 'samples': timing,
                     'reached': {str(feet): int(mask.sum()) for feet, mask in answers.items()},
                     'added': [positions[i] for i in np.flatnonzero(answers[6] & ~answers[4])],
                     'removed': [positions[i] for i in np.flatnonzero(answers[4] & ~answers[6])],
                     'landmarks': {str(feet): [p['name'] for p in document['probes']
                         if mask[positions.index(tuple(p['point']))]] for feet, mask in answers.items()}})
    return {'surfaces': len(document['floors']), 'preparation_ms': preparation,
            'median_ms': {str(feet): median(median(s['wall_ms'] for s in row['samples'][feet])
                                           for row in rows) for feet in (4, 6)}, 'rows': rows}


def named_cases():
    # Visible outcomes for the chosen approximation, not equality to exact rays.
    cases = []
    for height in (1, 2):
        cases.append((f'cliff-{height * 5}ft', [(0, 0, 0), (1, 0, 0)],
                      [{'x': 0, 'y': 0, 'z': 0, 'side': 'east', 'kind': 'cliff',
                        'height': height, 'open': False}], (0, 0, 0), (1, 0, 0), height == 1))
    for kind, opened, visible in (('wall', False, False), ('window', False, True),
                                  ('door', False, False), ('door', True, True)):
        cases.append((f'{kind}-{opened}', [(0, 0, 0), (1, 0, 0)],
                      [{'x': 0, 'y': 0, 'z': 0, 'side': 'east', 'kind': kind,
                        'height': 2, 'open': opened}], (0, 0, 0), (1, 0, 0), visible))
    layers = [(x, 0, z) for x in range(3) for z in (0, 2, 4)]
    cases.extend([
        ('closed-deck', layers, [], (0, 0, 0), (0, 0, 2), False),
        ('one-hole-shaft-still-closed', [p for p in layers if p != (1, 0, 2)], [],
         (0, 0, 0), (2, 0, 4), False),
        ('aligned-shaft-open', [p for p in layers if p not in ((1, 0, 2), (1, 0, 4))], [],
         (0, 0, 0), (2, 0, 4), True),
        ('cliff-edge-sees-below', [(0, 0, 2), (1, 0, 0)],
         [{'x': 0, 'y': 0, 'z': 0, 'side': 'east', 'kind': 'cliff', 'height': 2, 'open': False}],
         (0, 0, 2), (1, 0, 0), True),
    ])
    results = []
    for name, positions, edges, source, target, expected in cases:
        document = {'floors': [dict(zip(('x', 'y', 'z'), p)) for p in positions], 'edges': edges, 'links': []}
        geometry = prepare(document, 1.2)
        data = prepare_flat(geometry, 1.2)
        answer = flat_visibility(data, np.array(source) + (0, 0, 1.2), 30, 1.2, 'floor_gaps')
        visible = bool(answer[geometry.positions.index(target)])
        results.append({'case': name, 'expected': expected, 'actual': visible, 'passed': visible == expected})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=40)
    args = parser.parse_args()
    report = {'python': platform.python_version(), 'source': str(Path.cwd()),
              'protocol': protocol_identity().model_dump(),
              'scope': 'Sandbox floor-opening visibility only; fresh answers, prepared geometry.',
              'scenes': {name: measure(json.loads(path.read_text()), args.samples)
                         for name, path in (
                             ('no-stairs.json', EVIDENCE / 'no-stairs.json'),
                             ('connected-buildings.json', Path('dnd/maps/xyz_buildings.json')))},
              'cases': named_cases(),
              'props': {'count': len(WORLD_PROP_PROFILES),
                        'optical_blocker_heights': sorted({p.vertical_extent_steps
                            for p in WORLD_PROP_PROFILES.values() if p.blocks_optics}),
                        'one_step_blockers': [key for key, p in WORLD_PROP_PROFILES.items()
                            if p.blocks_optics and p.vertical_extent_steps == 1]}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'scenes': {name: {'median_ms': data['median_ms'],
                        'changed_probes': sum(bool(r['added'] or r['removed']) for r in data['rows'])}
                        for name, data in report['scenes'].items()},
                      'cases': report['cases'], 'props': report['props']}, indent=2))
    if not all(row['passed'] for row in report['cases']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
