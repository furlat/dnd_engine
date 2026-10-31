"""Boundary crossings trigger a wire; air and teleport arrivals do not."""

import pytest

from dnd.actions import Jump, Move, Shove
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import EventQueue, EventPhase, MechanismActivationEvent
from dnd.entity import Entity
from dnd.spatial.mechanisms import materialize_finite_trap, LaneGeometry
from dnd.spatial.triggers import materialize_tripwire
from dnd.spells.conjuration import MistyStep
from dnd.spells.transmutation import Telekinesis
from dnd.types.controls import ActivationLink
from tests.engine.test_pressure_plates import game as game, actor
from tests.manual.spell_regression_support import create_spell_regression_actor, force_save_result


@pytest.mark.parametrize("kind,start,end,expected", (
    ("walk", (1, 1, 0), (2, 1, 0), 1), ("walk", (2, 1, 0), (1, 1, 0), 1),
    ("walk", (1, 2, 0), (2, 2, 0), 0), ("jump", (1, 1, 0), (2, 1, 0), 0),
    ("teleport", (1, 1, 0), (2, 1, 0), 0),
))
def test_only_grounded_physical_edge_crossing_fires(game, kind, start, end, expected):
    traveler = actor(game, start)
    launcher = materialize_finite_trap((7, 3, 0), geometry=LaneGeometry(), direction=(-1, 0))
    materialize_tripwire((1, 1, 0), (2, 1, 0), ActivationLink(target_condition_uuid=launcher.uuid))
    traveler.update_entity_senses()
    command = {"walk": Move, "jump": Jump, "teleport": MistyStep}[kind]
    kwargs = {"prefer_safe": False} if kind == "walk" else {}
    result = command(source_entity_uuid=traveler.uuid, end_position=end, **kwargs).apply()
    assert result is not None and not result.canceled
    shots = [event for _, event in EventQueue.iter_events_since(0)
        if isinstance(event, MechanismActivationEvent) and event.mechanism_uuid == launcher.uuid
        and event.phase is EventPhase.COMPLETION and event.committed]
    assert len(shots) == expected


def shots_at(launcher):
    return [event for _, event in EventQueue.iter_events_since(0)
        if isinstance(event, MechanismActivationEvent) and event.mechanism_uuid == launcher.uuid
        and event.phase is EventPhase.COMPLETION and event.committed]


@pytest.mark.parametrize("kind,end,expected", (("shove", (3, 1, 0), 1), ("telekinesis", (2, 1, 0), 0)))
def test_a_shove_drags_across_the_wire_and_a_telekinetic_throw_passes_over(game, kind, end, expected):
    """Phase 3: the moving event says whether the body slides along the ground. A 10-ft shove drags it across the
    wire; a telekinetic transfer lifts it over."""
    traveler = actor(game, (1, 1, 0))
    launcher = materialize_finite_trap((7, 3, 0), geometry=LaneGeometry(), direction=(-1, 0))
    materialize_tripwire((1, 1, 0), (2, 1, 0), ActivationLink(target_condition_uuid=launcher.uuid))
    mover = create_spell_regression_actor("Mover", (0, 1, 0), "heroes", strength=20, spell_slots={5: 1})
    force_save_result(traveler, "strength", succeeds=False)
    Entity.update_all_entities_senses(max_distance=20)
    # A 19 wins the shove contest against the traveller's passive Athletics (14).
    with fixed_dice_faces(*([19 if kind == "shove" else 2] * 64)):
        result = (Shove(source_entity_uuid=mover.uuid, target_entity_uuid=traveler.uuid) if kind == "shove"
            else Telekinesis(source_entity_uuid=mover.uuid, target_entity_uuid=traveler.uuid,
                             end_position=(2, 1, 0))).apply()
    assert result is not None and not result.canceled
    assert traveler.position == end
    assert len(shots_at(launcher)) == expected
