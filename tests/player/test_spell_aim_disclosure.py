"""A position-aimed cast tells each seat where it is aimed; a creature-aimed cast does not place its target.

Input: a legal cast submitted through the worker (choices -> command).
Boundary: each seat's public operation.
Expected: the cast's SpellFact carries `target_position` (and a wall's `area_geometry` with its anchor) for a
point or wall cast; a cast at a creature carries no `target_position` (the creature's contact places it).
"""
from dataclasses import dataclass

import pytest

from dnd.core.dice import fixed_dice_faces
from dnd.core.presentation_geometry import WallPresentationGeometry, WallSegment
from dnd.player.commands import ActionSelection
from dnd.player.facts import SpellFact
from dnd.spells.conjuration import Daylight
from dnd.spells.evocation import FireBolt
from dnd.spells.walls import WallOfFire
from dnd.types.position import WorldPosition
from tests.player.test_compact_choices import request_choices, rows
from tests.player.test_handoff_discovery_regressions import submit
from tests.player.test_solid_wall_transport import wall_world

AIM = (6, 5, 0)
WALL_END = (6, 9, 0)


@dataclass(frozen=True)
class AimCase:
    name: str
    spell: type
    behavior: str
    facets: tuple[tuple[str, str], ...]
    positions: tuple[WorldPosition, ...]  # free-aim points; () aims at the blue creature at (8, 7, 0)
    target_position: WorldPosition | None
    wall: tuple[WorldPosition, WorldPosition] | None = None  # a disclosed wall's endpoints


CASES = [
    AimCase('Daylight at a point', Daylight, 'spell.daylight', (), (AIM,), AIM),
    AimCase('Wall of Fire between two points', WallOfFire, 'spell.wall_of_fire', (('form', 'segment'),),
        (AIM, WALL_END), AIM, wall=(AIM, WALL_END)),
    AimCase('Fire Bolt at a creature', FireBolt, 'spell.fire_bolt', (), (), None),
]


def cast_facts(case: AimCase) -> dict[str, SpellFact]:
    """Each seat's SpellFact for the cast (not a target's application)."""
    with wall_world(case.spell, displaced=False) as world:
        runtime, seat, publication = world
        actor = runtime.session.game.entities[publication.boundary.input_actor_uuid]
        discovered = request_choices(world).choices
        row = next(row for row in rows(discovered) if row.behavior_id == case.behavior and row.can_afford
            and all(any(facet.key == key and facet.value == value for facet in row.variant_facets)
                    for key, value in case.facets))
        if case.positions:
            selection = ActionSelection(action_index=row.discovery_index, target_indices=(),
                extra_target_positions=case.positions, prefer_safe=False)
        else:
            binding = next(binding for binding in discovered.target_sets[row.target_set]
                if discovered.subjects[binding.subject].uuid == next(entity.uuid
                    for entity in runtime.session.game.entities.values() if entity.position == (8, 7, 0)))
            selection = ActionSelection(action_index=row.discovery_index, target_indices=(binding.index,))
        with fixed_dice_faces(*([10] * 200)):
            records = submit(runtime, seat, actor, discovered, selection, 20)
        facts = {}
        for record in records:
            seat_id = next(key for key, value in runtime.publications.items()
                if value.cursor.audience_id == record.cursor.audience_id)
            casts = [node.fact for group in record.lineages for node in group.events
                     if isinstance(node.fact, SpellFact) and node.fact.behavior_id == case.behavior]
            if casts:
                facts[seat_id] = casts[0]
        return facts


@pytest.mark.parametrize('case', CASES, ids=[case.name for case in CASES])
def test_cast_fact_discloses_its_aim_point_not_a_creature_position(case):
    facts = cast_facts(case)
    assert len(facts) == 2, case.name  # both seats see the caster and the aim
    for seat, fact in facts.items():
        assert fact.target_position == case.target_position, (case.name, seat)
        if case.wall is not None:
            assert fact.aoe_position == case.wall[0], (case.name, seat)
            assert isinstance(fact.area_geometry, WallPresentationGeometry), (case.name, seat)
            assert fact.area_geometry.path == WallSegment(start=case.wall[0][:2], end=case.wall[1][:2])
