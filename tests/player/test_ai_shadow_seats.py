"""AI shadow seats receive the same operation facts as an external seat.

Boundary: session startup and application capture, plus the worker's publications.
Input: an AI side and an external mirror of its audience, then damage, movement
and turn boundaries. Expected: equal folded facts/HUD/content after every
capture, even before an AI decision; only external packets leave the application.
"""

import random
from uuid import uuid4

import pytest

from dnd.ai.runtime.knowledge_system import assignment_knowledge
from dnd.controller import ControllerExecutionMode
from dnd.core.creature_types import DamageType
from dnd.core.events import EventQueue
from dnd.entity import Entity
from dnd.player.application import capture_application_operation, initialize_audiences, seat_content
from dnd.player.content_composition import ui_content_manifest
from dnd.player.reduction import reduce_initialization, reduce_operation
from dnd.player.session import advance_controller, close_session, create_session, end_player_turn
from dnd.runtime_reset import reset_engine_runtime
from server import worker
from server.worker_protocol import Advance, Start
from tests.player.test_emitted_update_replica import operation_since


@pytest.fixture
def session():
    random_state = random.getstate()
    random.seed(0)
    value = create_session()
    try:
        yield value
    finally:
        close_session(value)
        reset_engine_runtime()
        random.setstate(random_state)


def test_shadow_folds_the_external_seat_facts_before_the_ai_decides(session):
    controller, = session.ai_controllers
    seat, = session.ai_seats
    audience = session.ai_seats[seat]
    assert audience.controlled == tuple(identity for identity in session.encounter.combatants
        if session.encounter.get_controller_for(identity) is controller)
    assert audience.observers == audience.controlled
    session.seats['mirror'] = audience
    catalog = ui_content_manifest()
    runtimes, initializations = initialize_audiences(session, catalog)
    assert set(initializations) == set(session.seats)
    mirror = reduce_initialization(initializations['mirror'], content_additions=seat_content(runtimes['mirror']))
    shadow = runtimes[seat].folded_state
    assert shadow == mirror
    assert shadow.hud_snapshot is not None
    assert tuple(sheet.actor_uuid for sheet in shadow.hud_snapshot.sheets) == audience.controlled

    actor = session.game.entities[audience.controlled[0]]
    original_hp = actor.get_normal_hp()
    start = EventQueue.event_cursor()
    actor.receive_damage(1, DamageType.FORCE, source_entity_uuid=actor.uuid)
    updates = capture_application_operation(runtimes, operation_since(session, start), catalog)
    assert set(updates) == set(session.seats)
    mirror = reduce_operation(mirror, updates['mirror'])
    shadow = runtimes[seat].folded_state
    assert shadow == mirror
    assert shadow.actors[actor.uuid].normal_hp == original_hp - 1

    start = EventQueue.event_cursor()
    Entity.update_entity_position(actor, (14, 11))
    updates = capture_application_operation(runtimes, operation_since(session, start), catalog)
    mirror = reduce_operation(mirror, updates['mirror'])
    shadow = runtimes[seat].folded_state
    assert shadow == mirror
    assert shadow.actors[actor.uuid].last_visual_position == (14, 11)

    # The old knowledge path still owns decisions. In this fully visible scene,
    # its common actor inputs agree; the census lists intentional differences.
    knowledge = assignment_knowledge(session.ai_knowledge, controller.uuid)
    for identity, body in shadow.actors.items():
        old = knowledge.known_entities[str(identity)]
        assert (old.normal_hp, old.temporary_hp, old.max_hp, old.ac, old.faction, old.controlled) == (
            body.normal_hp, body.temporary_hp, body.maximum_hp, body.armor_class, body.faction,
            shadow.viewing_audience.controls(identity))
    assert controller.execution_mode is ControllerExecutionMode.AUTONOMOUS

    # Capture every decision boundary, including external turn endings and the
    # old AI's decisions. The mirror independently folds all resulting updates.
    for _ in range(12):
        operation = advance_controller(session)
        updates = capture_application_operation(runtimes, operation, catalog)
        mirror = reduce_operation(mirror, updates['mirror'])
        assert runtimes[seat].folded_state == mirror
        if operation.boundary is not None and operation.boundary.status == 'waiting_for_human':
            current = session.encounter.get_current_entity()
            assert current is not None
            operation = end_player_turn(session, current.uuid)
            updates = capture_application_operation(runtimes, operation, catalog)
            mirror = reduce_operation(mirror, updates['mirror'])
            assert runtimes[seat].folded_state == mirror


def test_worker_only_publishes_external_seats_with_ai_shadows():
    random_state = random.getstate()
    audience_id = uuid4()
    runtime, reply, records = worker.start(Start(game_id='ai-shadow', game_epoch=uuid4(),
        audience_ids={'party': audience_id}, encounter_id=None, recipe=None, assignments=None, test_seed=0))
    try:
        assert runtime.session.ai_seats
        assert set(runtime.publications) == {'party'}
        assert {row.seat_id for row in reply.publications} == {'party'}
        assert records and all(row.cursor.audience_id == audience_id for row in records)
        for seat in runtime.session.ai_seats:
            assert runtime.audiences[seat].folded_state is not None
        reply, records, response = worker.dispatch(runtime, Advance())
        assert response is None
        assert all(row.seat_id == 'party' for row in reply.publications)
        assert all(row.cursor.audience_id == audience_id for row in records)
    finally:
        close_session(runtime.session)
        reset_engine_runtime()
        random.setstate(random_state)
