"""The one line rule (sight core design S0-S2).

Named lines of the scalar reference, checked both ways; the engine's sight and effect fields equal to the
reference on those lines, on random flat and multi-floor worlds, on the facing-buildings encounter's real
maps and across a door toggled on an upper floor.
"""

from dataclasses import dataclass
import random
from typing import FrozenSet, Set

import pytest

from dnd.content.items.environment_item_builders import build_directional_door
from dnd.core.elevation import support_distance_feet
from dnd.core.gridmap import get_map
from dnd.core.view import CARDINAL_DIRECTIONS, CARDINAL_STEPS
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from tests.line_oracle import CHANNELS, Edge, Position, Prop, Scene, build, field_of, line_clear, owners, scene_of_map

EAST, WEST = CardinalDirection.EAST, CardinalDirection.WEST


def cells(x0: int, x1: int, y0: int = 0, y1: int = 0, z: int = 0) -> FrozenSet[Position]:
    return frozenset((x, y, z) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1))


@dataclass(frozen=True)
class LineCase:
    name: str
    scene: Scene
    origin: Position
    target: Position
    sight: bool
    effect: bool


STEEP = cells(0, 3) | {(4, 0, 4)}
ROOM = cells(0, 2, 0, 2)
TWO_FLOORS = cells(0, 3) | cells(0, 3, z=2)
# Q1: an upper floor (x0..2, Z 2) resting on a building whose east wall is 10 ft, over open ground.
Q1 = Scene(cells(0, 9, 0, 4) | cells(0, 2, 0, 4, z=2), edges=tuple(Edge((2, y, 0), EAST, 0, 2) for y in range(5)))
# A rim (x-3..0, Z 2) over a basin (x1..6, Z 0) behind a 10-ft cliff face: the human's cliff cases.
CLIFF = Scene(cells(-3, 0, z=2) | cells(1, 6), edges=(Edge((1, 0, 0), WEST, 0, 2),))

CASES = [
    # From 6 ft to 26 ft the first edge is crossed at f = 1/8, 8.5 ft: band 1, not k/len's band 2.
    LineCase("steep line meets the edge in band 1", Scene(STEEP, edges=(Edge((0, 0, 0), EAST, 1, 2),)),
             (0, 0, 0), (4, 0, 4), False, False),
    LineCase("steep line passes an edge in band 2", Scene(STEEP, edges=(Edge((0, 0, 0), EAST, 2, 3),)),
             (0, 0, 0), (4, 0, 4), True, True),
    LineCase("exact corner with one bridge open", Scene(ROOM, walls=frozenset({(1, 0, 0)})),
             (0, 0, 0), (2, 2, 0), True, True),
    LineCase("exact corner with both bridges closed", Scene(ROOM, walls=frozenset({(1, 0, 0), (0, 1, 0)})),
             (0, 0, 0), (2, 2, 0), False, False),
    LineCase("a low prop does not close a bridge at 6 ft",
             Scene(ROOM, walls=frozenset({(1, 0, 0)}), props=(Prop((0, 1, 0), 0, 1),)),
             (0, 0, 0), (2, 2, 0), True, True),
    LineCase("a prop under 5 ft is seen over (C2)", Scene(cells(0, 4), props=(Prop((2, 0, 0), 0, 1),)),
             (0, 0, 0), (4, 0, 0), True, True),
    LineCase("a 10 ft prop blocks", Scene(cells(0, 4), props=(Prop((2, 0, 0), 0, 2),)),
             (0, 0, 0), (4, 0, 0), False, False),
    LineCase("a gap in the ground is solid", Scene(cells(0, 4) - {(2, 0, 0)}),
             (0, 0, 0), (4, 0, 0), False, False),
    LineCase("the floor above blocks a vertical line", Scene(frozenset({(0, 0, 0), (0, 0, 2)})),
             (0, 0, 0), (0, 0, 2), False, False),
    LineCase("a glass floor above lets sight through, not effects",
             Scene(frozenset({(0, 0, 0), (0, 0, 2)}), glass=frozenset({(0, 0, 2)})),
             (0, 0, 0), (0, 0, 2), True, False),
    LineCase("a 20 ft wall from the ground blocks the upper floor in band 3",
             Scene(TWO_FLOORS, edges=(Edge((1, 0, 0), EAST, 0, 4),)), (0, 0, 2), (3, 0, 2), False, False),
    LineCase("a 15 ft wall from the ground stays under the upper floor's line",
             Scene(TWO_FLOORS, edges=(Edge((1, 0, 0), EAST, 0, 3),)), (0, 0, 2), (3, 0, 2), True, True),
    *[LineCase(f"Q1 edge of the upper floor sees ground x{x}", Q1, (2, 2, 2), (x, 2, 0), True, True)
      for x in range(3, 9)],
    LineCase("Q1 a step back, the wall hides ground x3", Q1, (1, 2, 2), (3, 2, 0), False, False),
    *[LineCase(f"Q1 a step back sees ground x{x}", Q1, (1, 2, 2), (x, 2, 0), True, True) for x in range(4, 9)],
    LineCase("the rim sees and hits the cliff's foot", CLIFF, (0, 0, 2), (1, 0, 0), True, True),
    LineCase("the rim sees and hits the far basin", CLIFF, (0, 0, 2), (6, 0, 0), True, True),
    LineCase("two cells back, the rim's own floor hides the foot", CLIFF, (-2, 0, 2), (1, 0, 0), False, False),
    LineCase("at the foot, the face hides the rim", CLIFF, (1, 0, 0), (-3, 0, 2), False, False),
    LineCase("far in the basin, the line clears the rim's top", CLIFF, (6, 0, 0), (-3, 0, 2), True, True),
]


@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
def test_line_rule(case: LineCase) -> None:
    for channel, expected in zip(CHANNELS, (case.sight, case.effect)):
        o = owners(case.scene, channel)
        both_ways = (line_clear(o, case.origin, case.target), line_clear(o, case.target, case.origin))
        assert both_ways == (expected, expected), channel.value


def random_flat_scene(seed: int, size: int = 15) -> Scene:
    """Pillars, gaps, 10 ft props and 10 ft edges on one floor; at least one edge."""
    rng = random.Random(seed)
    ground = sorted((x, y, 0) for x in range(size) for y in range(size))
    floors = frozenset(ground) - set(rng.sample(ground, rng.randrange(0, 8)))
    walls = frozenset(rng.sample(sorted(floors), rng.randrange(0, 10)))
    props = tuple(Prop(p, 0, 2) for p in rng.sample(sorted(floors - walls), rng.randrange(0, 5)))
    edges = {}
    for anchor in rng.sample(sorted(floors), rng.randrange(1, 14)):
        side = rng.choice(list(CardinalDirection))
        x, y, _ = anchor
        dx, dy = CARDINAL_STEPS[CARDINAL_DIRECTIONS.index(side)]
        edges.setdefault(frozenset(((x, y), (x + dx, y + dy))), Edge(anchor, side, 0, 2))
    return Scene(floors, walls=walls, props=props, edges=tuple(edges.values()))


def random_stacked_scene(seed: int, size: int = 12) -> Scene:
    """Ground with gaps; one or two buildings of two or three storeys with holes and glass floors, walls on both
    storeys with door gaps, a ground-anchored wall tall enough to reach the upper band; props of one or two bands."""
    rng = random.Random(seed)
    ground = sorted((x, y, 0) for x in range(size) for y in range(size))
    floors = set(ground) - set(rng.sample(ground, rng.randrange(0, 6)))
    glass: Set[Position] = set()
    edges: dict = {}

    def wall(anchor: Position, side: CardinalDirection, base: int, top: int) -> None:
        x, y, _ = anchor
        dx, dy = CARDINAL_STEPS[CARDINAL_DIRECTIONS.index(side)]
        key = frozenset(((x, y), (x + dx, y + dy)))
        taken = edges.setdefault(key, [])
        if anchor in floors and not any(base < other.top and other.base < top for other in taken):
            taken.append(Edge(anchor, side, base, top))

    for _ in range(rng.randrange(1, 3)):
        x0, y0, w, h = rng.randrange(0, size - 4), rng.randrange(0, size - 4), rng.randrange(2, 5), rng.randrange(2, 5)
        storeys = rng.choice((2, 4))
        for z in range(2, storeys + 1, 2):
            for x in range(x0, x0 + w):
                for y in range(y0, y0 + h):
                    if rng.random() > 0.15:
                        floors.add((x, y, z))
                        if rng.random() < 0.1:
                            glass.add((x, y, z))
        for z in range(0, storeys, 2):
            for x in range(x0, x0 + w):
                for y, side in ((y0, CardinalDirection.SOUTH), (y0 + h - 1, CardinalDirection.NORTH)):
                    if rng.random() > 0.25:
                        wall((x, y, z), side, z, z + 2)
            for y in range(y0, y0 + h):
                for x, side in ((x0, CardinalDirection.WEST), (x0 + w - 1, CardinalDirection.EAST)):
                    if rng.random() > 0.25:
                        wall((x, y, z), side, z, z + 2)
    for anchor in rng.sample(sorted(p for p in floors if p[2] == 0), 2):
        wall(anchor, rng.choice(list(CardinalDirection)), 0, 4)
    props = tuple(Prop(anchor, anchor[2], anchor[2] + rng.choice((1, 2)))
                  for anchor in rng.sample(sorted(floors - glass), rng.randrange(0, 6)))
    return Scene(frozenset(floors), glass=frozenset(glass), props=props,
                 edges=tuple(edge for taken in edges.values() for edge in taken))


@pytest.mark.parametrize("seed", range(10))
def test_random_multi_floor_worlds_are_authored_and_symmetric(seed: int) -> None:
    scene = random_stacked_scene(seed)
    reset_engine_runtime()
    build(scene)
    rng = random.Random(seed)
    cells = sorted(scene.floors)
    for channel in CHANNELS:
        o = owners(scene, channel)
        for _ in range(150):
            a, b = rng.sample(cells, 2)
            assert line_clear(o, a, b) == line_clear(o, b, a), (channel.value, a, b)


def engine_field(channel: WorldEdgeChannel, origin: Position, radius: int) -> Set[Position]:
    grid = get_map()
    rows = (grid.compute_fov_cells([(origin, radius)])[0] if channel is WorldEdgeChannel.OPTICAL
            else grid.compute_propagation_fov_cells(origin, radius))
    return {(int(x), int(y), int(z)) for x, y, z in rows}


@pytest.mark.parametrize("seed", range(30))
def test_flat_ray_kernel_equals_the_line_rule(seed: int) -> None:
    scene = random_flat_scene(seed)
    reset_engine_runtime()
    build(scene)
    rng = random.Random(seed)
    for channel in CHANNELS:
        o = owners(scene, channel)
        for origin in rng.sample(sorted(scene.floors), 4):
            radius = rng.choice((4, 6, 9, 14))
            targets = [p for p in scene.floors if support_distance_feet(origin, p) <= radius * 5]
            engine, oracle = engine_field(channel, origin, radius), field_of(o, origin, targets)
            assert engine == oracle, (channel.value, origin, radius,
                                      "engine only", sorted(engine - oracle), "oracle only", sorted(oracle - engine))


# The exercise map's courtyard tower: walls 0-10 ft all round, an open door west and a glass window east above.
# Units on the upper floors look past it: the line crosses the tower at 10-12 ft, so the ground storey's walls
# are below it; the window's glass stops effects, not sight.
TOWER_ROWS = [
    ("expedition looks down past the tower", (3, 2, 2), (13, 2, 0), True, False),
    ("from the top floor past the tower", (3, 2, 4), (11, 2, 0), True, False),
    ("survey looks up through the window", (14, 2, 0), (8, 2, 2), True, False),
    ("survey looks up past the tower to the jump pad", (14, 2, 0), (6, 2, 2), True, False),
    ("the closed ground room stays hidden", (3, 2, 2), (8, 2, 0), False, False),
]


@pytest.fixture(scope="module")
def exercise_scene() -> Scene:
    reset_engine_runtime()
    build_battlefield("battlefield.xyz_exercise")
    return scene_of_map(get_map())


@pytest.mark.parametrize("name, origin, target, sight, effect", TOWER_ROWS, ids=[row[0] for row in TOWER_ROWS])
def test_tower_lines(exercise_scene: Scene, name: str, origin: Position, target: Position,
                     sight: bool, effect: bool) -> None:
    for channel, expected in zip(CHANNELS, (sight, effect)):
        o = owners(exercise_scene, channel)
        assert (line_clear(o, origin, target), line_clear(o, target, origin)) == (expected, expected), channel.value


def assert_engine_equals_rule(scene: Scene, origins, radius: int = 10) -> None:
    """The engine's fields from each origin equal the rule over every support within `radius` cells (planar)
    and `radius` levels, in both channels."""
    for channel in CHANNELS:
        o = owners(scene, channel)
        for origin in origins:
            targets = [p for p in scene.floors if support_distance_feet(origin, p) <= radius * 5]
            engine, oracle = engine_field(channel, origin, radius), field_of(o, origin, targets)
            assert engine == oracle, (channel.value, origin, "engine only", sorted(engine - oracle)[:8],
                                      "oracle only", sorted(oracle - engine)[:8])


@pytest.mark.parametrize("name", ["battlefield.xyz_buildings", "battlefield.xyz_exercise"])
def test_facing_buildings_engine_equals_the_line_rule(name: str) -> None:
    """Every unit square and named point of the facing-buildings encounter, every floor within 10 cells."""
    reset_engine_runtime()
    built = build_battlefield(name)
    units = [(3, 2, 2), (14, 2, 0), (18, 2, 2), (18, 3, 2)]
    assert_engine_equals_rule(scene_of_map(get_map()), dict.fromkeys(units + sorted(built.notable_positions.values())))


@pytest.mark.parametrize("name", ["battlefield.xyz_buildings", "battlefield.xyz_exercise"])
def test_short_reach_from_every_support_equals_the_line_rule(name: str) -> None:
    """15-ft windows from every support of both maps: open ground holds one plane, near the buildings several; each
    request is answered by the one rule wherever it stands (a remote tile cannot change local sight)."""
    reset_engine_runtime()
    build_battlefield(name)
    scene = scene_of_map(get_map())
    assert_engine_equals_rule(scene, sorted(scene.floors), radius=3)


@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
def test_engine_on_named_lines(case: LineCase) -> None:
    reset_engine_runtime()
    build(case.scene)
    reach = max(abs(case.target[0] - case.origin[0]), abs(case.target[1] - case.origin[1]),
                abs(case.target[2] - case.origin[2])) + 1
    for channel, expected in zip(CHANNELS, (case.sight, case.effect)):
        assert (case.target in engine_field(channel, case.origin, reach)) == expected, channel.value


@pytest.mark.parametrize("seed", range(10))
def test_engine_on_random_multi_floor_worlds(seed: int) -> None:
    scene = random_stacked_scene(seed)
    reset_engine_runtime()
    build(scene)
    rng = random.Random(seed)
    assert_engine_equals_rule(scene, rng.sample(sorted(scene.floors), 6), radius=rng.choice((6, 10)))


def test_a_door_toggled_on_an_upper_floor() -> None:
    """Two floors; a door on the upper floor's edge (bands 2-3). Opening and closing it changes exactly the
    lines that cross it, on both floors."""
    open_scene = Scene(TWO_FLOORS | cells(0, 3, 1, 1) | cells(0, 3, 1, 1, z=2))
    closed_scene = Scene(open_scene.floors, edges=(Edge((1, 0, 2), EAST, 2, 4),))
    reset_engine_runtime()
    build(open_scene)
    door = build_directional_door(is_open=False)
    door.place_on_grid((1, 0, 2), boundary_direction=EAST, base_height_steps=2)
    origins = [(0, 0, 2), (0, 1, 2), (3, 0, 0), (0, 0, 0)]
    assert_engine_equals_rule(closed_scene, origins, radius=6)
    door.open()
    assert_engine_equals_rule(open_scene, origins, radius=6)
    door.close()
    assert_engine_equals_rule(closed_scene, origins, radius=6)


@pytest.mark.parametrize("seed", range(6))
def test_the_engine_follows_a_sequence_of_writes(seed: int) -> None:
    """The fields stay the rule's after each write (doors placed, opened, closed, removed; supports added and
    removed), read after earlier queries: what a write changes is refreshed, nothing else is rebuilt."""
    scene = random_stacked_scene(seed)
    reset_engine_runtime()
    build(scene)
    grid = get_map()
    rng = random.Random(seed)
    origins = rng.sample(sorted(scene.floors), 4)
    assert_engine_equals_rule(scene, origins, radius=6)
    doors = []
    for _ in range(8):
        kind = rng.choice(("door", "toggle", "remove", "support"))
        floors = sorted(position for position in scene_of_map(grid).floors if position not in origins)
        if kind == "door" or not doors and kind in ("toggle", "remove"):
            door = build_directional_door(is_open=False)
            door.place_on_grid(rng.choice(floors), boundary_direction=rng.choice(CARDINAL_DIRECTIONS))
            doors.append(door)
        elif kind == "toggle":
            door = rng.choice(doors)
            door.close() if door.is_open else door.open()
        elif kind == "remove":
            assert grid.remove_object(doors.pop(rng.randrange(len(doors))).uuid)
        else:
            x, y, z = rng.choice(floors)
            target = (x + rng.choice((-1, 1)), y, z)
            if grid.get_tile(*target) is None:
                grid.set_tile(*target)
        assert_engine_equals_rule(scene_of_map(grid), origins, radius=6)
