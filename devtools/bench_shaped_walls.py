"""Repeatable wall field timings; run the same script on baseline and candidate checkouts."""
import argparse
import json
from statistics import median
from time import perf_counter_ns
from uuid import uuid4

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.static_architecture import place_shaped_wall
from dnd.core.gridmap import get_map
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection
from tests.manual.spell_regression_support import reset_spell_regression_arena


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shaped', action='store_true')
    args = parser.parse_args()
    start = perf_counter_ns()
    reset_spell_regression_arena(24, 16)
    grid = get_map()
    kinds = ('dressed_stone_intact_control', 'redwood_broken_a', 'dressed_stone_diagonal_rising',
             'arena_curve_1', 'redwood_full_to_half', 'dressed_stone_broken_b')
    for index, y in enumerate(range(2, 14, 2)):
        if args.shaped:   # each piece on its own grid fit (border, diagonal, cell, open)
            place_shaped_wall('environment.wall.' + kinds[index], (12, y, 0), base_height_steps=0)
        else:
            item = build_authored_item('environment.wall.fantasy_f8', uuid4())
            item.place_on_grid((12, y, 0), boundary_direction=CardinalDirection.EAST)
    prepared = (perf_counter_ns() - start) / 1e6
    start = perf_counter_ns()
    grid.compute_fov((1, 1, 0), 12)
    first = (perf_counter_ns() - start) / 1e6
    origins = [(x, y, 0) for x in range(2, 10) for y in range(16)]
    rounds = []
    for _ in range(5):
        start = perf_counter_ns()
        for origin in origins:  # >64 origins, so no final FOV-result cache hits
            grid.compute_fov(origin, 12)
        rounds.append((perf_counter_ns() - start) / len(origins) / 1e6)
    print(json.dumps({'scene': 'six_shaped' if args.shaped else 'six_legacy',
        'prepare_ms': prepared, 'first_fov_ms': first, 'warm_field_ms': rounds,
        'median_ms': median(rounds)}, indent=2))
    reset_engine_runtime()


if __name__ == '__main__':
    main()
