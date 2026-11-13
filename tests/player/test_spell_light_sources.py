"""A spell that sheds light discloses its emitter to the seat: a `light_sources` row while it lasts, removed when it ends."""

from dataclasses import dataclass, fields, is_dataclass
from typing import Any, Callable
from uuid import uuid4

import pytest

from dnd.actions import SpellEvent
from dnd.blocks.action_economy import ActionEconomyConfig
from dnd.core.events import Event, EventQueue
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.player.facts import LightRow, SensoryFact, SensoryRows
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.spells.conjuration import Daylight
from dnd.spells.evocation import Light, Moonbeam, MoveMoonbeam
from dnd.types.position import WorldPosition
from dnd.types.senses import SenseMode, SensesType
from tests.player.test_optical_light_observations import advance, roots_since, start


@pytest.fixture
def dark_room():
    reset_engine_runtime()
    built = build_battlefield('battlefield.open_floor_dark')
    game = Game()
    actors = []
    for name, position in (('Caster', (5, 5, 0)), ('Witness', (6, 5, 0))):
        actor = Entity.create(uuid4(), name, config=EntityConfig(position=position,
            action_economy=ActionEconomyConfig(spell_slots={2: 1, 3: 1})))
        actor.senses.sense_modes = [SenseMode(sense_type=SensesType.DARKVISION, range_feet=60)]
        actor.compose_entity()
        game.deploy_entity(actor, position)
        actors.append(actor)
    try:
        yield built, actors
    finally:
        game.close()
        reset_engine_runtime()


@dataclass(frozen=True)
class LitCast:
    name: str
    cast: Callable[[Entity], Event | None]
    position: WorldPosition  # where the seat is shown the emitter
    radii: tuple[int, int, int]  # very bright, bright, dim (feet)


POINT = (8, 5, 0)
CASES = [
    LitCast('Light on the caster', lambda caster: Light(source_entity_uuid=caster.uuid,
        target_entity_uuid=caster.uuid, template=False).apply(), (5, 5, 0), (0, 20, 20)),
    LitCast('Daylight at a point', lambda caster: Daylight(source_entity_uuid=caster.uuid,
        end_position=POINT, template=False).apply(), POINT, (60, 60, 60)),
    LitCast('Moonbeam at a point', lambda caster: Moonbeam(source_entity_uuid=caster.uuid,
        end_position=POINT, template=False).apply(), POINT, (0, 0, 5)),
]


def sensory(packets: Any, found: list[Any]) -> list[Any]:
    """Every sensory fact and sensory row table the packets carry."""
    if isinstance(packets, (SensoryFact, SensoryRows)):
        found.append(packets)
    if is_dataclass(packets):
        for field in fields(packets):
            sensory(getattr(packets, field.name), found)
    elif isinstance(packets, (list, tuple)):
        for value in packets:
            sensory(value, found)
    elif isinstance(packets, dict):
        for value in packets.values():
            sensory(value, found)
    return found


def added_rows(packets: Any) -> list[LightRow]:
    """The light rows a `light_sources_added` fact names."""
    found = sensory(packets, [])
    added = [fact for fact in found if isinstance(fact, SensoryFact) and fact.light_sources_added]
    tables = [rows for rows in found if isinstance(rows, SensoryRows) and rows.light_sources]
    assert len(added) == len(tables)
    return [table.light_sources[index] for fact, table in zip(added, tables) for index in fact.light_sources_added]


def removed(packets: Any) -> bool:
    return any(isinstance(fact, SensoryFact) and fact.light_sources_removed for fact in sensory(packets, []))


def emitters(state) -> list[tuple[WorldPosition, tuple[int, int, int]]]:
    return [(source.position, (source.very_bright_radius_feet, source.bright_radius_feet, source.dim_radius_feet))
            for source in state.light_sources.values()]


@pytest.mark.parametrize('case', CASES, ids=[case.name for case in CASES])
def test_spell_light_is_a_disclosed_source_for_its_duration(dark_room, case):
    built, (caster, witness) = dark_room
    _, seat, state = start(built, witness)
    assert not state.light_sources
    cursor = EventQueue.event_cursor()
    result = case.cast(caster)
    assert isinstance(result, SpellEvent) and not result.canceled, case.name
    state, _, packets = advance(seat, state, roots_since(cursor), witness)
    assert [(row.position, (row.very_bright_radius_feet, row.bright_radius_feet, row.dim_radius_feet))
            for row in added_rows(packets)] == [(case.position, case.radii)], case.name
    assert emitters(state) == [(case.position, case.radii)], case.name
    cursor = EventQueue.event_cursor()
    caster.remove_condition('Concentrating')
    state, _, packets = advance(seat, state, roots_since(cursor), witness)
    assert removed(packets) and not state.light_sources, case.name


def test_moved_moonbeam_moves_its_light(dark_room):
    built, (caster, witness) = dark_room
    _, seat, state = start(built, witness)
    cursor = EventQueue.event_cursor()
    assert not Moonbeam(source_entity_uuid=caster.uuid, end_position=POINT, template=False).apply().canceled
    state, _, _ = advance(seat, state, roots_since(cursor), witness)
    assert emitters(state) == [(POINT, (0, 0, 5))]
    move = next(action for action in caster.registered_actions if isinstance(action, MoveMoonbeam))
    caster.action_economy.reset_all_costs()
    cursor = EventQueue.event_cursor()
    moved = move.instantiate(end_position=(9, 6, 0)).apply()
    assert moved is not None and not moved.canceled
    state, _, _ = advance(seat, state, roots_since(cursor), witness)
    assert emitters(state) == [((9, 6, 0), (0, 0, 5))]
