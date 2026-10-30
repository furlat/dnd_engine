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
from dnd.types.physical_access import PhysicalAccess
from tests.engine.test_line_oracle import cells, random_stacked_scene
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
def test_reach_straight_up(above: int, reachable: bool) -> None:
    """A creature on a 5 ft slab directly above is in reach; one on the floor above is behind that floor."""
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 1, z=0)
    grid.set_tile(1, 0, above)
    source = create_spell_regression_actor("Below", (1, 0, 0), "heroes")
    for access in (PhysicalAccess.HAND, PhysicalAccess.WEAPON, PhysicalAccess.PROJECTILE):
        assert grid.can_reach_between((1, 0, 0), (1, 0, above), access, source.uuid) is reachable, access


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
