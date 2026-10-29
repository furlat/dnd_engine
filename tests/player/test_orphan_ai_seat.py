"""A released summon starts one current-perception seat and releases it on departure."""

import random

import pytest

from dnd.blocks.sensory import capture_senses_snapshot
from dnd.conditions import Blinded, Invisible
from dnd.controller import Controller
from dnd.core.base_conditions import ConditionRemovalEvent
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, Trigger
from dnd.player.application import capture_application_operation, initialize_audiences
from dnd.player.audience import AudiencePerception, composed_view
from dnd.player.content_composition import ui_content_manifest
from dnd.player.session import _operation, advance_controller, close_session, create_session, discover_player_actions
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.summoning import ConjureFey
from dnd.types.character_progression import CharacterClass
from tests.progression.prepared_class_support import prepared_build
from tests.sensory_planes import cells


@pytest.fixture
def orphan_game():
    before = random.getstate()
    random.seed(0)
    session = create_session(player_builds=(prepared_build(CharacterClass.WIZARD, 13),))
    caster = session.game.entities[session.player_uuids[0]]
    encounter = session.encounter
    encounter.current_turn_index = encounter.initiative_order.index(caster.uuid)
    encounter.start_turn()
    catalog = ui_content_manifest()
    runtimes, _ = initialize_audiences(session, catalog)

    def capture(start):
        operation = _operation(session, start)
        return capture_application_operation(runtimes, operation, catalog)

    start = EventQueue.event_cursor()
    result = ConjureFey(source_entity_uuid=caster.uuid, form_id='wolf', cast_at_level=6,
        end_position=(12, 10, 0)).apply()
    assert result is not None and not result.canceled
    capture(start)
    member, = session.summoning.memberships.values()
    try:
        yield session, caster, member, runtimes, capture, catalog
    finally:
        close_session(session)
        reset_engine_runtime()
        random.setstate(before)


def check_orphan_current_turn_and_departure(orphan_game):
    session, caster, member, runtimes, capture, catalog = orphan_game
    actor = member.entity
    assert actor.uuid in session.seats['party'].controlled
    assert member.owned_ai is None
    before_controllers = {controller.uuid for controller in Controller.get_all()}

    start = EventQueue.event_cursor()
    session.encounter.next_turn()
    assert session.encounter.get_current_entity() is actor
    assert not actor.add_condition(Blinded(source_entity_uuid=caster.uuid, target_entity_uuid=actor.uuid)).canceled
    capture(start)
    assert EventQueue.retained_start() > 0
    assert not EventQueue.get_events_by_lineage(member.existence.origin.cast_lineage_uuid)
    # The caster still sees bodies the blind summon cannot see. Its seat must not
    # donate those actors, previous sightings or explored cells to the orphan.
    old_view = runtimes['party'].projection.audience_composition.view
    assert old_view is not None
    start = EventQueue.event_cursor()
    assert caster.remove_condition('Concentrating')
    updates = capture(start)
    assert set(updates) == set(session.seats)
    controller = member.owned_ai
    assert controller is not None
    state = controller.seat_state()
    own = capture_senses_snapshot(actor.senses)
    expected = composed_view(AudiencePerception({actor.uuid: own}), actor.uuid)
    assert expected is not None and state.senses is not None
    assert state.viewing_audience.controlled == state.viewing_audience.observers == (actor.uuid,)
    assert state.senses.entities == expected.entities
    assert state.senses.objects == expected.objects
    assert cells(state.senses.visible) == cells(expected.visible)
    assert cells(state.senses.seen) == cells(expected.visible)
    assert set(state.actors) == {actor.uuid, *expected.entities}
    assert set(old_view.entities) - set(state.actors)
    assert state.actors[actor.uuid].faction == f'uncontrolled_summon:{actor.uuid}'
    assert all(state.actors[actor.uuid].faction != entity.faction
        for entity in session.game.entities.values() if entity is not actor)
    assert not state.combat_log_appends
    assert state.current_actor_uuid == actor.uuid
    assert state.current_turn_execution_id == session.encounter.current_turn_execution_id
    assert state.hud_snapshot is not None
    sheet, = state.hud_snapshot.sheets
    assert sheet.actor_uuid == actor.uuid
    assert {row.key: row.current for row in sheet.resources}['actions'] == actor.action_economy.actions.normalized_score
    assert {controller.uuid for controller in Controller.get_all()} - before_controllers == {controller.uuid}
    operation = advance_controller(session)
    capture_application_operation(runtimes, operation, catalog)

    seat = controller.assignment_id
    assert session.discovery.seat_generations[seat] > 0
    assert session.discovery.seat_id == seat and session.discovery.original is not None
    start = EventQueue.event_cursor()
    assert actor.remove_condition_by_uuid(member.existence.uuid)
    capture(start)
    assert seat not in session.ai_seats and seat not in session.orphan_controllers and seat not in runtimes
    assert Controller.get(controller.uuid) is None
    assert seat not in session.discovery.seat_generations
    assert session.discovery.seat_id is None
    assert session.discovery.original is None and session.discovery.compact is None
    assert session.discovery.compact_json is None and not session.discovery.previews


def test_repeated_orphans_start_from_current_perception_and_release_discovery_on_departure(orphan_game):
    session, caster, _, runtimes, capture, catalog = orphan_game
    discover_player_actions(session, caster.uuid, seat_id='party')
    generations = dict(session.discovery.seat_generations)
    check_orphan_current_turn_and_departure(orphan_game)
    assert session.discovery.seat_generations == generations
    # Start another caster turn with its remaining seventh-level slot; neither
    # spell slots nor hit points are restored between the two native lifetimes.
    start = EventQueue.event_cursor()
    session.encounter.current_turn_index = session.encounter.initiative_order.index(caster.uuid)
    session.encounter.start_turn()
    capture(start)
    start = EventQueue.event_cursor()
    result = ConjureFey(source_entity_uuid=caster.uuid, form_id='wolf', cast_at_level=7,
        end_position=(12, 10, 0)).apply()
    assert result is not None and not result.canceled
    capture(start)
    member, = session.summoning.memberships.values()
    check_orphan_current_turn_and_departure((session, caster, member, runtimes, capture, catalog))
    assert session.discovery.seat_generations == generations


def test_vetoed_control_loss_does_not_open_a_seat(orphan_game):
    session, caster, member, runtimes, capture, _ = orphan_game
    start = EventQueue.event_cursor()
    invisible = Invisible(source_entity_uuid=caster.uuid, target_entity_uuid=caster.uuid)
    assert not caster.add_condition(invisible).canceled
    caster.active_conditions['Concentrating'].add_linked_condition(caster.uuid, invisible.uuid)
    capture(start)
    before = set(runtimes), set(session.ai_seats), {controller.uuid for controller in Controller.get_all()}

    def veto(event, _):
        if isinstance(event, ConditionRemovalEvent) and event.condition.uuid == invisible.uuid:
            return event.cancel(status_message='Keep the linked effect')
        return None

    handler = EventHandler(source_entity_uuid=caster.uuid, event_processor=veto,
        trigger_conditions=[Trigger(event_type=EventType.CONDITION_REMOVAL, event_phase=EventPhase.EFFECT)])
    EventQueue.add_event_handler(handler)
    try:
        start = EventQueue.event_cursor()
        assert not caster.remove_condition('Concentrating')
        capture(start)
        assert member.control.applied
        assert not session.orphan_controllers
        assert before == (set(runtimes), set(session.ai_seats), {controller.uuid for controller in Controller.get_all()})
    finally:
        handler.remove()
        handler.remove_from_register()


def test_orphan_departing_in_the_same_operation_never_opens_a_seat(orphan_game):
    session, caster, member, runtimes, capture, _ = orphan_game
    before = set(runtimes), set(session.ai_seats)
    start = EventQueue.event_cursor()
    assert caster.remove_condition('Concentrating')
    controller = member.owned_ai
    assert controller is not None
    assert member.entity.remove_condition_by_uuid(member.existence.uuid)
    capture(start)
    assert before == (set(runtimes), set(session.ai_seats))
    assert not session.orphan_controllers
    assert Controller.get(controller.uuid) is None
