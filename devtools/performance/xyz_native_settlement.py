"""Attribute full native sensory mutation costs on the frozen 29-probe scene.

This is an M3 domain diagnostic, not an SDK match or the M4 playable catalog.
Setup, first refresh, and repeated mutations are reported separately. All 29
observers remain registered for every measured mutation.
"""
import argparse
import gc
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
import weakref

from devtools.performance.xyz_native_senses import EVIDENCE, build
from dnd.entity import Entity, EntityConfig
from dnd.items.environment import DirectionalDoor
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.materials import Material, TileSurface
from dnd.types.world import CardinalDirection, LightLevel
from tests.engine.support import create_test_entity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=5)
    args = parser.parse_args()
    document = json.loads((EVIDENCE/'connected-buildings.json').read_text())
    started = perf_counter_ns()
    grid = build(document, default_light=LightLevel.DARKNESS)
    actors = [create_test_entity(name=probe['name'], config=EntityConfig(
        position=tuple(probe['point']), faction='observers')) for probe in document['probes']]
    mover = actors[6]
    light = grid.add_light_source(mover.position, bright_radius_feet=60, dim_radius_feet=30,
                                 anchor_uuid=mover.uuid)
    door = DirectionalDoor(source_entity_uuid=mover.uuid, item_id='xyz.diagnostic.door', is_open=True)
    door.place_on_grid((3, 3, 2), boundary_direction=CardinalDirection.EAST)
    setup_ms = (perf_counter_ns()-started)/1e6
    rows = []

    def measure(name, operation):
        wall, cpu = perf_counter_ns(), process_time_ns()
        operation()
        rows.append({'name': name, 'wall_ms': (perf_counter_ns()-wall)/1e6,
                     'cpu_ms': (process_time_ns()-cpu)/1e6})

    measure('first_all_observers', lambda: Entity.update_all_entities_senses(max_distance=30))
    for sample in range(args.samples):
        measure('unchanged_all_observers' if sample == 0 else 'after_floor_edit_all_observers',
                lambda: Entity.update_all_entities_senses(max_distance=30))
        measure('actor_out', lambda: Entity.update_entity_position(mover, (9, 2, 0)))
        measure('actor_return', lambda: Entity.update_entity_position(mover, (8, 2, 0)))
        measure('emitter_out', lambda: grid.move_light_source(light, (9, 3, 0)))
        measure('emitter_return', lambda: grid.move_light_source(light, (8, 2, 0)))
        measure('door_close', door.close)
        measure('door_open', door.open)
        measure('floor_remove', lambda: grid.remove_tile(-2, 3, 4))
        measure('floor_restore', lambda: grid.set_tile(-2, 3, 4, default_light=LightLevel.DARKNESS,
                                                     surface=TileSurface(base_material=Material.WOOD)))
    retained = grid.sight_cache_diagnostics()
    old_grid = weakref.ref(grid)
    fresh = reset_engine_runtime()
    del grid
    gc.collect()
    result = {'scope': __doc__, 'setup_ms': setup_ms, 'supports': len(document['floors']),
              'observers': len(actors), 'rows': rows, 'retained': retained,
              'old_grid_released': old_grid() is None, 'after_reset': fresh.sight_cache_diagnostics(),
              'medians': {name: {key: median(row[key] for row in rows if row['name'] == name)
                                for key in ('wall_ms', 'cpu_ms')} for name in dict.fromkeys(row['name'] for row in rows)}}
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result['medians'], indent=2))


if __name__ == '__main__':
    main()
