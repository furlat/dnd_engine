"""Per-pair lines on the one rule (sight core design S3a, cleanup plan G5).

`raycast_clear` equals the line oracle across floors; reach, projectiles and spells walk the same 6 ft line,
each step in its own band, with one corner rule.
"""

import random

import pytest

from dnd.core.dice import fixed_dice_faces
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.spells.evocation import FireBolt
from dnd.spells.wall_constructions import WallOfForce, WallOfStone
from dnd.spells.wall_fields import WindWall
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import WorldEdgeChannel
from tests.engine.test_line_oracle import cells, random_stacked_scene
from tests.engine.test_remaining_walls import cast
from tests.line_oracle import CHANNELS, Scene, build, line_clear, owners
from tests.manual.spell_regression_support import create_spell_regression_actor


@pytest.mark.parametrize("seed", range(8))
def test_raycast_equals_the_line_rule_across_floors(seed: int) -> None:
    scene = random_stacked_scene(seed)
    reset_engine_runtime()
    build(scene)
    grid = get_map()
    rng = random.Random(seed)
    supports = sorted(scene.floors)
    for channel in CHANNELS:
        o = owners(scene, channel)
        for _ in range(120):
            a, b = rng.sample(supports, 2)
            assert grid.raycast_clear(a, b, channel) == line_clear(o, a, b), (channel.value, a, b)


def test_fire_bolt_from_the_rim_hits_a_seen_basin_target() -> None:
    reset_engine_runtime()
    build_battlefield("battlefield.xyz_buildings")
    caster = create_spell_regression_actor("Rim caster", (-12, 7, 2), "heroes")
    target = create_spell_regression_actor("Basin target", (-6, 7, 0), "monsters")
    Entity.update_all_entities_senses(max_distance=20)
    assert target.uuid in caster.senses.entities
    hp = target.get_hp()
    with fixed_dice_faces(20, 6, 6):
        result = FireBolt(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid).apply()
    assert result is not None and not result.canceled and target.get_hp() < hp


@pytest.mark.parametrize("above,reachable", [(1, True), (2, False)], ids=("5-ft slab", "upper floor"))
def test_reach_straight_up_and_down(above: int, reachable: bool) -> None:
    """A creature on a 5 ft slab directly above is in reach and sight, and reaches back down (C3: the 6 ft lines
    pass over the slab's 5 ft plane); one on the floor above is behind that floor, both ways."""
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 1, z=0)
    grid.set_tile(1, 0, above)
    low, high = (1, 0, 0), (1, 0, above)
    below = create_spell_regression_actor("Below", low, "heroes")
    on_top = create_spell_regression_actor("Above", high, "monsters")
    for access in (PhysicalAccess.HAND, PhysicalAccess.WEAPON, PhysicalAccess.PROJECTILE):
        assert grid.can_reach_between(low, high, access, below.uuid) is reachable, access
        assert grid.can_reach_between(high, low, access, on_top.uuid) is reachable, access
    assert grid.raycast_clear(low, high) is grid.raycast_clear(high, low) is reachable


@pytest.mark.parametrize("pillars,clear", [({(1, 0, 0)}, True), ({(1, 0, 0), (0, 1, 0)}, False)],
                         ids=("one bridge open", "both bridges closed"))
def test_one_corner_rule_for_sight_and_projectiles(pillars, clear: bool) -> None:
    scene = Scene(cells(0, 2, 0, 2), walls=frozenset(pillars))
    reset_engine_runtime()
    build(scene)
    grid = get_map()
    source = create_spell_regression_actor("Archer", (0, 0, 0), "heroes")
    assert grid.raycast_clear((0, 0, 0), (2, 2, 0)) is clear
    assert grid.can_reach_between((0, 0, 0), (2, 2, 0), PhysicalAccess.PROJECTILE, source.uuid) is clear


def wall_scene(spell, wall_z: int, *, flat: bool = False, path=((0, -4), (0, 4))):
    """Ground from x -6 to 6; unless flat, 5-ft slabs at (-3, 2) and (3, 2) and a 10-ft bridge along x 0. The wall
    follows `path`, by default along x 0 on the ground or on the bridge, so a ground line (row y 0) and a slab line
    (row y 2) cross it."""
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(-6, -6, 13, 13, z=0)
    if not flat:
        grid.set_tile(-3, 2, 1)
        grid.set_tile(3, 2, 1)
        grid.create_rectangle(0, -6, 1, 13, z=2)
    caster = create_spell_regression_actor("Caster", (0, -6, wall_z) if wall_z else (-6, -6, 0), "heroes",
                                           spell_slots={5: 1})
    with fixed_dice_faces(*([4] * 300)):
        result = spell(source_entity_uuid=caster.uuid, end_position=(*path[0], wall_z),
                       extra_target_positions=[(*point, wall_z) for point in path[1:]]).apply()
    assert result is not None and not result.canceled, result
    return grid, caster


# A spell wall stands in its own bands (S3c). A 10-ft wall on the ground stops the 6 ft line and lets the 11 ft line
# over it; the same wall on the 10-ft bridge lets the 6 ft line under it and stops the 11 ft one. Force stops only
# effects and shots.
@pytest.mark.parametrize("spell,wall_z,flat,line,sight,effects", [
    (WallOfStone, 0, True, ((-3, 0, 0), (3, 0, 0)), False, False),
    (WallOfForce, 0, True, ((-3, 0, 0), (3, 0, 0)), True, False),
    (WallOfStone, 0, False, ((-3, 0, 0), (3, 0, 0)), False, False),
    (WallOfStone, 0, False, ((-3, 2, 1), (3, 2, 1)), True, True),
    (WallOfStone, 2, False, ((-3, 0, 0), (3, 0, 0)), True, True),
    (WallOfStone, 2, False, ((-3, 2, 1), (3, 2, 1)), False, False),
    (WallOfForce, 0, False, ((-3, 2, 1), (3, 2, 1)), True, True),
    (WallOfForce, 2, False, ((-3, 2, 1), (3, 2, 1)), True, False),
], ids=("flat stone", "flat force", "ground stone, 6 ft", "ground stone, 11 ft over", "bridge stone, 6 ft under",
        "bridge stone, 11 ft", "ground force, 11 ft over", "bridge force, 11 ft"))
def test_spell_walls_stop_lines_in_their_own_bands(spell, wall_z, flat, line, sight: bool, effects: bool) -> None:
    grid, caster = wall_scene(spell, wall_z, flat=flat)
    a, b = line
    for there, back in ((a, b), (b, a)):
        assert grid.raycast_clear(there, back, WorldEdgeChannel.OPTICAL) is sight
        assert (back in grid.compute_fov(there, 8)) is sight
        assert grid.raycast_clear(there, back, WorldEdgeChannel.PROPAGATION) is effects
        assert (back in grid.compute_propagation_fov(there, 8)) is effects
        assert grid.can_reach_between(there, back, PhysicalAccess.PROJECTILE, caster.uuid) is effects


# A 15-ft Wind Wall on the ground deflects a missile where the 6 ft line crosses it, and not one passing over its top
# from a 20-ft tower. The contact's Z is the support plane whose 6 ft sample is in the band crossed (band - 1).
@pytest.mark.parametrize("start,end,plane", [
    ((-3, 0, 0), (3, 0, 0), 0),
    ((-6, 0, 4), (2, 0, 0), 1),
    ((-6, 0, 4), (6, 0, 0), None),
], ids=("ground", "plunging, crosses at 11 ft", "from the tower, over the top"))
def test_wind_wall_deflects_where_the_missile_crosses(start, end, plane) -> None:
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(-7, -6, 15, 13, z=0)
    for x in (-6, 6):
        grid.set_tile(x, 0, 4)
    caster = create_spell_regression_actor("Caster", (-6, -6, 0), "heroes", spell_slots={3: 1})
    cast(WindWall, caster, start=(0, -4, 0), end=(0, 4, 0))
    hit = grid.missile_interceptor(start, end, "ordinary")
    assert (hit[1][2] if hit is not None else None) == plane


# What a line can see past, it can shoot past (human): spell walls are read one way by every line. Panels meet in
# joint cells along every wall (stone panels follow the grid and may bend; Force is one slanted plane); from each
# origin beside the wall, to every support within 30 ft, a shot passes exactly when effects do, and, for opaque
# stone, exactly when sight does.
STRAIGHT, BENT = ((0, -4), (0, 4)), ((-4, 0), (0, 0), (0, 4))
@pytest.mark.parametrize("flat", [True, False], ids=("flat", "stacked"))
@pytest.mark.parametrize("spell,path", [
    (WallOfStone, STRAIGHT), (WallOfStone, BENT), (WallOfForce, STRAIGHT),
    (WallOfForce, ((-3, -4), (3, 4))), (WallOfForce, ((-4, -3), (4, 3))),
], ids=("stone straight", "stone bent", "force straight", "force steep", "force shallow"))
def test_spell_walls_stop_shots_exactly_where_they_stop_lines(spell, path, flat) -> None:
    grid, caster = wall_scene(spell, 0, flat=flat, path=path)
    zone, = grid.get_spatial_conditions()
    walled = {(x, y) for x, y, _ in zone.affected_positions}
    supports = sorted(grid.get_all_tiles())
    origins = [p for p in supports if p[:2] not in walled and abs(p[0]) + abs(p[1]) <= 5][::3]
    for origin in origins:
        effects = set(grid.compute_propagation_fov(origin, 6))
        sight = set(grid.compute_fov(origin, 6))
        for target in supports:
            if target == origin or (target[0] - origin[0]) ** 2 + (target[1] - origin[1]) ** 2 > 36:
                continue
            shot = grid.can_reach_between(origin, target, PhysicalAccess.PROJECTILE, caster.uuid)
            assert shot is grid.raycast_clear(origin, target, WorldEdgeChannel.PROPAGATION) is (target in effects), \
                (origin, target)
            if spell is WallOfStone:
                assert (target in sight) is (target in effects), (origin, target)
