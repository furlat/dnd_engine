"""A kept sight answer patched after world changes equals a fresh solve.

A write marks the kept answers whose read box holds a changed cell, and a later query re-solves only the lines whose
box meets the change (`GridMap.compute_fov_cells`). That is exact only if every change reports every cell whose
facts it changed. One case plays long random sequences of public changes (doors opened and closed, walls placed and
retired, upper-floor tiles laid and lifted) on a two-floor map, querying some observers between changes so their
answers are patched again and again; the other plays the many-cell changes (spell walls cast, broken and ended, a
cage, a sight-blocking barricade placed, broken and retired, a floor patch laid and lifted). After the changes, every
observer's kept answer must equal the answer after a cold rebuild (`rebuild_sight_and_light`).
"""

import random
from uuid import uuid4

import pytest

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_directional_door, build_directional_wall
from dnd.core.base_block import BaseBlock
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.gridmap import FOV_CACHE_ORIGINS, get_map
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.wall_constructions import Forcecage, WallOfIce, WallOfIceZone, WallOfStone, WallOfStoneZone
from dnd.types.world import CardinalDirection
from tests.engine.test_remaining_walls import cast
from tests.manual.spell_regression_support import create_spell_regression_actor, reset_spell_regression_arena

SIDE = 14
DIRECTIONS = (CardinalDirection.EAST, CardinalDirection.NORTH, CardinalDirection.WEST, CardinalDirection.SOUTH)


def two_floors(rng: random.Random):
    """Ground over SIDE x SIDE and a 10-ft upper floor over its west half with a few holes; doors on the ground."""
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, SIDE, SIDE, z=0)
    grid.create_rectangle(0, 0, SIDE // 2, SIDE, z=2)
    for _ in range(4):
        grid.remove_tile(rng.randrange(SIDE // 2), rng.randrange(SIDE), 2)
    doors, sides = [], set()
    while len(doors) < 5:
        side = ((rng.randrange(1, SIDE - 1), rng.randrange(1, SIDE - 1), 0), rng.choice(DIRECTIONS))
        if side in sides:
            continue
        door = build_directional_door()
        door.place_on_grid(side[0], boundary_direction=side[1])
        doors.append(door)
        sides.add(side)
    return grid, doors, sides


def observers(grid, rng: random.Random):
    """Some supports on both floors, each with a reach (None: unbounded)."""
    supports = sorted(grid.get_all_tiles())
    return [(position, rng.choice((None, 4, 8))) for position in rng.sample(supports, 12)]


def check(seed: int, changes: int = 60, every: int = 4) -> None:
    rng = random.Random(seed)
    grid, doors, sides = two_floors(rng)
    asked = observers(grid, rng)
    grid.compute_fov_cells(asked)
    walls = []
    for step in range(1, changes + 1):
        kind = rng.choice(("door", "door", "wall", "unwall", "tile", "untile"))
        if kind == "door":
            door = rng.choice(doors)
            door.close() if door.is_open else door.open()
        elif kind == "wall":
            side = ((rng.randrange(SIDE), rng.randrange(SIDE), rng.choice((0, 2))), rng.choice(DIRECTIONS))
            if side[0] in grid.get_all_tiles() and side not in sides:
                wall = build_directional_wall()
                wall.place_on_grid(side[0], boundary_direction=side[1])
                walls.append((wall, side))
                sides.add(side)
        elif kind == "unwall" and walls:
            wall, side = walls.pop(rng.randrange(len(walls)))
            assert wall.retire()
            sides.discard(side)
        elif kind == "tile":
            grid.set_tile(rng.randrange(SIDE // 2), rng.randrange(SIDE), 2)
        elif kind == "untile":
            position = (rng.randrange(SIDE // 2), rng.randrange(SIDE), 2)
            if not any(side[0] == position for side in sides):
                grid.remove_tile(*position)
        # Some answers are patched between checks, so patches pile on patches.
        grid.compute_fov_cells(rng.sample(asked, 4))
        if step % every == 0:
            assert_kept_equals_fresh(grid, asked, f"seed {seed}, step {step} ({kind})")


def assert_kept_equals_fresh(grid, asked, label: str) -> None:
    """Every observer's kept (patched) answer equals its answer after a cold rebuild."""
    kept = [sorted(map(tuple, cells.tolist())) for cells in grid.compute_fov_cells(asked)]
    grid.rebuild_sight_and_light()
    fresh = [sorted(map(tuple, cells.tolist())) for cells in grid.compute_fov_cells(asked)]
    for (origin, reach), patched, cold in zip(asked, kept, fresh):
        assert patched == cold, (f"{label}: {origin} reach {reach}: kept-only {sorted(set(patched) - set(cold))[:5]}, "
                                 f"fresh-only {sorted(set(cold) - set(patched))[:5]}")


@pytest.mark.parametrize("seed", (1, 2, 3, 4, 5, 6))
def test_patched_sight_equals_a_fresh_solve_after_random_changes(seed):
    check(seed)


def zone(kind):
    return next(owner for owner in get_map().get_spatial_conditions() if isinstance(owner, kind))


def test_patched_sight_equals_a_fresh_solve_across_many_cell_changes():
    reset_spell_regression_arena(24, 24)
    grid = get_map()
    grid.create_rectangle(12, 12, 6, 6, z=2)
    # One caster per spell: each spends its own action.
    stone, ice, cage = (create_spell_regression_actor(name, position, "heroes", spell_slots={5: 1, 6: 1, 7: 1})
                        for name, position in (("Stone caster", (1, 1, 0)), ("Ice caster", (1, 3, 0)),
                                               ("Cage caster", (1, 5, 0))))
    asked = [(position, reach) for position, reach in zip(
        ((1, 1, 0), (7, 2, 0), (7, 8, 0), (3, 12, 0), (15, 6, 0), (20, 20, 0), (12, 3, 0), (14, 14, 2),
         (16, 13, 2), (6, 20, 0)), (None, 8, None, 6, None, None, 10, None, 8, None))]
    barricade = build_authored_item("environment.blocker.barricade", uuid4())

    def section(kind):
        return BaseBlock.get(sorted(zone(kind).sections, key=str)[0])

    def cage_cast():
        with fixed_dice_faces(*([4] * 50)):
            result = Forcecage(source_entity_uuid=cage.uuid, end_position=(15, 6, 0)).apply()
        assert result is not None and not result.canceled

    changes = (
        ("stone cast", lambda: cast(WallOfStone, stone)),
        ("stone section broken", lambda: section(WallOfStoneZone).receive_damage(500, DamageType.FORCE, stone.uuid)),
        ("stone ended", lambda: stone.remove_condition("Concentrating")),
        ("ice cast", lambda: cast(WallOfIce, ice, start=(5, 9, 0), end=(9, 9, 0))),
        ("ice section broken", lambda: section(WallOfIceZone).receive_damage(500, DamageType.FIRE, ice.uuid)),
        ("ice ended", lambda: ice.remove_condition("Concentrating")),
        ("cage cast", cage_cast),
        ("barricade placed", lambda: barricade.place_on_grid((3, 8, 0))),
        ("barricade broken", lambda: barricade.receive_damage(100, DamageType.FORCE, stone.uuid)),
        ("barricade retired", lambda: barricade.retire()),
        ("floor patch laid", lambda: grid.create_rectangle(4, 14, 4, 3, z=2)),
        ("floor patch lifted", lambda: [grid.remove_tile(x, y, 2) for x in range(4, 8) for y in range(14, 17)]),
    )
    grid.compute_fov_cells(asked)
    for label, change in changes:
        change()
        assert_kept_equals_fresh(grid, asked, label)


def test_a_stale_answer_requested_after_a_full_cache_of_new_origins_is_merged():
    """A batch whose new answers evict a stale entry before its turn still merges that entry's kept answer."""
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, 20, 20, z=0)
    stale = ((5, 5, 0), None)
    grid.compute_fov_cells([stale])
    build_directional_door().place_on_grid((6, 5, 0), boundary_direction=CardinalDirection.EAST)
    others = [((x, y, 0), None) for x in range(20) for y in range(20) if (x, y, 0) != stale[0]][:FOV_CACHE_ORIGINS]
    asked = others + [stale]
    grid.compute_fov_cells(asked)
    assert_kept_equals_fresh(grid, [stale], "stale after a full cache")
