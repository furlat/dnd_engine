"""One `kernel.*` sample per process: sight, effect, door, flight, light and spell-wall calls on catalog maps.

Run by path against either tree (PYTHONPATH selects the engine), like the Gallery wrapper, so it
uses public engine calls only. Each case builds its battlefield cold and times only the named calls.
"""
import argparse
import json
from pathlib import Path
import time
import tracemalloc
from typing import cast

from dnd.content_system.bootstrap import bootstrap_content_system
from dnd.content_system.runtime import SERVER_CONTENT_SYSTEM_RUNTIME
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import GridMap, get_map
from dnd.entity import Entity
from dnd.items.environment import DirectionalDoor
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.spells.wall_constructions import WallOfForce, WallOfStone
from dnd.spells.walls import WallOfFire
from dnd.types.world import MovementMode
from tests.manual.spell_regression_support import create_spell_regression_actor

MAPS = {'crypt': 'battlefield.lantern_crypt', 'gallery': 'battlefield.lantern_gallery',
        'open_floor': 'battlefield.open_floor_bright', 'workshop': 'battlefield.environment_workshop',
        'buildings': 'battlefield.xyz_buildings', 'exercise': 'battlefield.xyz_exercise'}
RADIUS = 10                       # Entity.update_entity_senses' default max_distance
DOOR = (14, 4, 2)                 # upper_b_door: the stacked map's labelled door is in the exercise variant


def build(name):
    reset_engine_runtime()
    return get_map(), build_battlefield(MAPS[name])


def origins(grid: GridMap):
    found = []
    for z, layer in sorted(grid.cell_exists.items()):
        for i, j in zip(*layer.values.nonzero()):
            x, y = layer.x0 + int(i), layer.y0 + int(j)
            if grid.is_walkable(x, y, z):
                found.append((x, y, z))
    return sorted(found)


def field(grid: GridMap, kind, origin):
    if kind == 'sight':
        return grid.compute_fov_cells([(origin, RADIUS)])[0]
    return grid.compute_propagation_fov_cells(origin, RADIUS)


def fields(grid, kind, points):
    """Each origin once, cold: total ms and the summed field size."""
    start, seen = time.perf_counter_ns(), 0
    for origin in points:
        seen += len(field(grid, kind, origin))
    return (time.perf_counter_ns() - start) / 1e6, seen


def kernel(kind, name):
    grid, _ = build(name)
    points = origins(grid)
    total, seen = fields(grid, kind, points)
    return {'total_ms': total, 'per_origin_ms': total / len(points)}, {'origins': len(points), 'cells_seen': seen}


def door_cycle(grid, door, near):
    start = time.perf_counter_ns()
    door.open()
    opened = time.perf_counter_ns()
    _, seen_open = fields(grid, 'sight', near)
    reopened = time.perf_counter_ns()
    door.close()
    closed = time.perf_counter_ns()
    _, seen_closed = fields(grid, 'sight', near)
    end = time.perf_counter_ns()
    timing = {'open_ms': (opened - start) / 1e6, 'queries_after_open_ms': (reopened - opened) / 1e6,
              'close_ms': (closed - reopened) / 1e6, 'queries_after_close_ms': (end - closed) / 1e6,
              'cycle_ms': (end - start) / 1e6}
    return timing, {'cells_seen_open': seen_open, 'cells_seen_closed': seen_closed}


def door():
    grid, built = build('exercise')
    provider = cast(DirectionalDoor, BaseBlock.get(built.object_uuids['upper_b_door']))
    near = [p for p in origins(grid) if abs(p[0] - DOOR[0]) + abs(p[1] - DOOR[1]) <= 8]
    fields(grid, 'sight', near)
    timing, workload = door_cycle(grid, provider, near)
    # Allocations are a second cycle under tracemalloc, kept out of the timed one.
    tracemalloc.start()
    before, _ = tracemalloc.get_traced_memory()
    door_cycle(grid, provider, near)
    after, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    timing.update(peak_kib=(peak - before) / 1024, retained_kib=(after - before) / 1024)
    return timing, {**workload, 'origins': len(near)}


def flight(feet):
    grid, _ = build('buildings')
    starts = origins(grid)[::7]
    start, landings = time.perf_counter_ns(), 0
    for position in starts:
        landings += len(grid.compute_paths(position, feet // 5, movement_mode=MovementMode.FLYING).destinations)
    total = (time.perf_counter_ns() - start) / 1e6
    return {'total_ms': total, 'per_start_ms': total / len(starts)}, {'starts': len(starts), 'landings': landings}


def light(name):
    grid, _ = build(name)
    places = origins(grid)[::11]
    add = move = remove = 0
    for here, there in zip(places, places[1:]):
        start = time.perf_counter_ns()
        torch = grid.add_light_source(here, 20, 40, appearance='torch')
        added = time.perf_counter_ns()
        grid.move_light_source(torch, there)
        moved = time.perf_counter_ns()
        grid.remove_light_source(torch)
        add, move, remove = add + added - start, move + moved - added, remove + time.perf_counter_ns() - moved
    count = len(places) - 1
    return ({'add_ms': add / 1e6 / count, 'move_ms': move / 1e6 / count, 'remove_ms': remove / 1e6 / count},
            {'torches': count})


def paths(grid, starts):
    start, reached = time.perf_counter_ns(), 0
    for position in starts:
        reached += len(grid.compute_paths(position, 6).destinations)
    return (time.perf_counter_ns() - start) / 1e6, reached


# Stone blocks sight, effects and walking (crossing owner and opaque cells; it needs stone floor), Force blocks
# effects and walking but is see-through (crossing owner), Fire blocks sight only (opaque cells).
WALLS = {'stone': WallOfStone, 'force': WallOfForce, 'fire': WallOfFire}


def spell_wall(kind, name):
    """A 4-cell wall 3 cells from a caster: the cast, then sight, effect and walking near it."""
    grid, _ = build(name)
    points = origins(grid)
    walkable = set(points)
    centre = points[len(points) // 2]
    middle = min((p for p in points if all((p[0] + 3, p[1] + k, p[2]) in walkable for k in range(-2, 3))),
                 key=lambda p: (abs(p[0] - centre[0]) + abs(p[1] - centre[1]), p))
    caster = create_spell_regression_actor('Caster', middle, 'heroes', spell_slots={4: 1, 5: 1, 6: 1})
    Entity.update_all_entities_senses(max_distance=RADIUS)
    near = [p for p in points if abs(p[0] - middle[0]) + abs(p[1] - middle[1]) <= 8]
    walkers = near[::3]
    fields(grid, 'sight', near)
    fields(grid, 'effect', near)
    paths(grid, walkers)
    x, y, z = middle
    start = time.perf_counter_ns()
    result = WALLS[kind](source_entity_uuid=caster.uuid, end_position=(x + 3, y - 2, z),
                         extra_target_positions=[(x + 3, y + 2, z)]).apply()
    cast = (time.perf_counter_ns() - start) / 1e6
    if result is None or result.canceled:
        raise RuntimeError(f'{kind} wall was not cast at {middle} on {name}')
    sight, seen = fields(grid, 'sight', near)
    effect, reached_effect = fields(grid, 'effect', near)
    walking, reached = paths(grid, walkers)
    return ({'cast_ms': cast, 'sight_after_ms': sight, 'effect_after_ms': effect, 'paths_after_ms': walking},
            {'origins': len(near), 'cells_seen': seen, 'effect_cells': reached_effect, 'walkers': len(walkers),
             'reached': reached})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    SERVER_CONTENT_SYSTEM_RUNTIME.install(bootstrap_content_system())
    family, name = args.case.split('.', 1)
    wall, cpu = time.perf_counter_ns(), time.process_time_ns()
    if family in ('sight', 'effect'):
        timing, workload = kernel(family, name)
    elif family == 'door':
        timing, workload = door()
    elif family == 'flight':
        timing, workload = flight(int(name))
    elif family == 'spell':
        timing, workload = spell_wall(*name.split('.'))
    elif family == 'light':
        timing, workload = light(name)
    else:
        raise ValueError(f'unknown kernel case {args.case}')
    whole = {'wall_ms': (time.perf_counter_ns() - wall) / 1e6, 'process_cpu_ms': (time.process_time_ns() - cpu) / 1e6}
    args.output.write_text(json.dumps({'status': 'passed', 'metrics': timing, 'workload': workload,
                                       'whole': whole}, indent=2) + '\n')


if __name__ == '__main__':
    main()
