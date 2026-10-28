"""M1 key prototype: paired XY/XYZ tables and a fresh production planar query.

This is a representation experiment, not whole-game XYZ qualification. The
kernel stays XY; its output addresses the proposed support-keyed table. The
queue row uses the current public registration/lookup/removal API unchanged.
"""

import argparse
from itertools import repeat
import json
from pathlib import Path
import platform
from statistics import median
import sys
from time import perf_counter_ns, process_time_ns
from uuid import UUID

import numpy as np

from dnd.core.events import EventHandler, EventQueue
from dnd.core.view import CellLayer, wall_visibility


def summarize(samples):
    return {'median_ms': median(s['wall_ms'] for s in samples),
            'spread_ms': max(s['wall_ms'] for s in samples) - min(s['wall_ms'] for s in samples),
            'median_cpu_ms': median(s['cpu_ms'] for s in samples), 'samples': samples}


def measure_pair(functions, samples):
    results, timings = {}, {name: [] for name in functions}
    for iteration in range(samples + 10):
        for name in (tuple(functions) if iteration % 2 else tuple(reversed(functions))):
            wall, cpu = perf_counter_ns(), process_time_ns()
            results[name] = functions[name]()
            timing = {'wall_ms': (perf_counter_ns() - wall) / 1e6,
                      'cpu_ms': (process_time_ns() - cpu) / 1e6}
            if iteration >= 10:
                timings[name].append(timing)
    assert results['xy'] == results['xyz'], results
    return {name: summarize(values) for name, values in timings.items()}


def lookup(table, keys):
    return sum(table[key] for key in keys)


def mutate(keys):
    table = dict.fromkeys(keys, 1)
    for key in keys:
        table.pop(key)
    return len(table)


def reindex(keys):
    occupied = set(keys)
    for key in keys[::3]:
        occupied.remove(key)
        occupied.add(key)
    return len(occupied)


def leave_event(event, owner):
    return event


def queue_lookup(keys):
    return sum(len(EventQueue.get_spatial_handlers_at(key)) for key in keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=100)
    args = parser.parse_args()
    coordinates = {'xy': [(x, y) for x in range(40) for y in range(40)],
                   'xyz': [(x, y, 0) for x in range(40) for y in range(40)]}
    # Equal, separately constructed keys include hash/equality work, not identity hits.
    queries = {name: [tuple(list(key)) for key in keys] for name, keys in coordinates.items()}
    tables = {name: dict.fromkeys(keys, 1) for name, keys in coordinates.items()}
    rows = {}
    rows['tile_sense_path_lookup'] = measure_pair({name: lambda n=name: lookup(tables[n], queries[n])
                                                  for name in coordinates}, args.samples)
    rows['insert_remove'] = measure_pair({name: lambda n=name: mutate(queries[n])
                                         for name in coordinates}, args.samples)
    rows['occupancy_remove_insert'] = measure_pair({name: lambda n=name: reindex(queries[n])
                                                    for name in coordinates}, args.samples)
    EventQueue.reset()
    handlers = []
    for name, keys in coordinates.items():
        handler = EventHandler(source_entity_uuid=UUID(int=1), event_processor=leave_event)
        EventQueue.add_spatial_handler(handler, positions=set(keys))
        handlers.append(handler)
    rows['native_zone_lookup'] = measure_pair({name: lambda n=name: queue_lookup(queries[n])
                                               for name in coordinates}, args.samples)
    for handler in handlers:
        EventQueue.remove_spatial_handler(handler.uuid)
    assert all(queue_lookup(keys) == 0 for keys in queries.values())

    stop = np.zeros((40, 40), dtype=bool)
    stop[25, :30] = True
    layers = CellLayer(0, 0, stop), CellLayer(0, 0, np.zeros((40, 40), dtype=np.uint8))
    targets = np.ones((40, 40), dtype=bool)
    solves = [((20, 20), (0, 0, 39, 39), targets)]

    def fresh_xy():
        xs, ys = wall_visibility(*layers, solves)[0]
        return lookup(tables['xy'], zip(xs.tolist(), ys.tolist()))

    def fresh_xyz():
        xs, ys = wall_visibility(*layers, solves)[0]
        return lookup(tables['xyz'], zip(xs.tolist(), ys.tolist(), repeat(0)))

    rows['fresh_visibility_and_support_reads'] = measure_pair({'xy': fresh_xy, 'xyz': fresh_xyz}, args.samples)
    report = {'python': platform.python_version(), 'source': str(Path.cwd()), 'supports': 1600,
              'scope': 'Key prototype, public queue reads and fresh native planar visibility plus support-table reads.',
              'retained_table_and_key_bytes': {name: sys.getsizeof(tables[name]) + sum(map(sys.getsizeof, keys))
                                               for name, keys in coordinates.items()}, 'rows': rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({name: {key: {k: v for k, v in row.items() if k != 'samples'}
                             for key, row in data.items()} for name, data in rows.items()}, indent=2))


if __name__ == '__main__':
    main()
