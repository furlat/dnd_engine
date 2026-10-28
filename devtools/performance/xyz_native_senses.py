"""Fresh native sight on the frozen stacked scene; geometry, preparation and CPU separated.

This is a sensory fixture, not the playable M4 encounter/catalog delivery.
"""
import argparse
import cProfile
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from uuid import uuid4

from dnd.core.gridmap import get_map
from dnd.items.environment import DirectionalDoor, DirectionalWall
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.materials import Material, TileSurface
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel
from dnd.types.world_placement import BoundaryStructureKind

EVIDENCE = Path('agent_docs/research/xyz_evidence_2026-10-28')
DIRECTIONS = {'east': CardinalDirection.EAST, 'south': CardinalDirection.NORTH}
DELTAS = {'east': (1, 0), 'south': (0, 1)}
OPPOSITE = {CardinalDirection.EAST: CardinalDirection.WEST, CardinalDirection.NORTH: CardinalDirection.SOUTH}


def build(document, default_light=LightLevel.BRIGHT_LIGHT):
    reset_engine_runtime()
    grid = get_map()
    grid.disable_events()
    for row in document['floors']:
        grid.set_tile(row['x'], row['y'], row['z'], fire_event=False, default_light=default_light,
                      surface=TileSurface(base_material=Material.WOOD if row['material'] == 'wood' else Material.STONE))
    for row in document['edges']:
        position = row['x'], row['y'], row['z']
        direction = DIRECTIONS[row['side']]
        if not grid.has_tile(*position):
            dx, dy = DELTAS[row['side']]
            position = row['x']+dx, row['y']+dy, row['z']
            direction = OPPOSITE[direction]
        if not grid.has_tile(*position):
            # A cliff is supported by its upper terrain and extends down its face.
            position = row['x'], row['y'], row['z']+row['height']
            direction = DIRECTIONS[row['side']]
        if row['kind'] == 'door':
            provider = DirectionalDoor(source_entity_uuid=uuid4(), item_id='xyz.fixture.door', is_open=row['open'])
        else:
            channels = ((WorldEdgeChannel.MOVEMENT, WorldEdgeChannel.PROPAGATION) if row['kind'] == 'window'
                        else (WorldEdgeChannel.MOVEMENT, WorldEdgeChannel.OPTICAL, WorldEdgeChannel.PROPAGATION))
            provider = DirectionalWall(source_entity_uuid=uuid4(), item_id='xyz.fixture.'+row['kind'],
                structure_kind=BoundaryStructureKind.CLIFF if row['kind'] == 'cliff' else BoundaryStructureKind.WALL,
                blocked_channels=channels)
        provider.place_on_grid(position, boundary_direction=direction, base_height_steps=row['z'])
    grid.enable_events(flush_pending=False)
    return grid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=20)
    args = parser.parse_args()
    document = json.loads((EVIDENCE/'connected-buildings.json').read_text())
    grid = build(document)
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
