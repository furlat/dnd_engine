"""Approved content lifetime: keep perceived/remembered descriptions, resend on entry.

Native fog changes enter through capture and detached player packets. Forgetting
the last observed cells releases the description without revealing hidden expiry.
"""

from contextlib import contextmanager
from uuid import uuid4

from dnd.conditions import Blinded
from dnd.core.aoe import Sphere
from dnd.core.base_actions import ActionEvent
from dnd.core.events import EventPhase, EventQueue
from dnd.player.application import capture_application_operation, initialize_audiences
from dnd.player.content_composition import ui_content_manifest
from dnd.player.facts import PlayerUpdate, SpatialEffectStateFact
from dnd.player.game_replay import replay_game_log
from dnd.player.reduction import reduce_initialization, reduce_operation
from dnd.player.session import _operation, close_session, create_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.conjuration import FogCloudZone
from dnd.types.character_progression import CharacterClass
from dnd.types.spatial_effects import SpatialEffectChangeOperation
from devtools.performance.gallery_crowd import publish as publish_updates
from server import worker
from server.game_log_writer import close_game_log
from server.protocol import InitializationResponse
from server.worker_protocol import Start
from tests.player.test_game_replay import STATE, fold_delivered, state_values
from tests.progression.prepared_class_support import prepared_build


@contextmanager
def scene():
    session = create_session(player_builds=(prepared_build(CharacterClass.WIZARD, 3),))
    try:
        actor = session.game.entities[session.player_uuids[0]]
        catalog = ui_content_manifest()
        audiences, initial = initialize_audiences(session, catalog)
        state = reduce_initialization(initial['party'])

        def publish(action):
            nonlocal state
            cursor = EventQueue.event_cursor()
            action()
            updates = capture_application_operation(audiences, _operation(session, cursor), catalog)
            update = PlayerUpdate.model_validate_json(updates['party'].model_dump_json())
            state = reduce_operation(state, update)
            return state, update

        yield actor, publish
    finally:
        close_session(session)
        reset_engine_runtime()


def activate(zone):
    cause = ActionEvent(source_entity_uuid=zone.source_entity_uuid,
        phase=EventPhase.EXECUTION, name='Observed fog activation')
    result = zone.activate(parent_event=cause)
    assert result is not None and not result.canceled
    cause.phase_to(EventPhase.COMPLETION)


def move(zone, position):
    cause = ActionEvent(source_entity_uuid=zone.source_entity_uuid,
        phase=EventPhase.EXECUTION, name='Fog movement')
    assert zone.move_zone(position, parent_event=cause)
    cause.phase_to(EventPhase.COMPLETION)


def test_witnessed_removal_releases_content_and_reactivation_supplies_it_again():
    with scene() as (actor, publish):
        zone = FogCloudZone(source_entity_uuid=actor.uuid, position=(13, 10, 0))
        state, _ = publish(lambda: activate(zone))
        assert zone.uuid in state.spatial_content and zone.uuid in state.senses.spatial_effects
        state, update = publish(zone.deactivate)
        assert any(isinstance(node.fact, SpatialEffectStateFact)
            and node.fact.operation is SpatialEffectChangeOperation.REMOVED
            and node.phase is EventPhase.COMPLETION
            for lineage in update.lineages for node in lineage.events)
        assert zone.uuid not in state.spatial_content
        assert zone.uuid not in state.senses.spatial_effects
        state, _ = publish(lambda: activate(zone))
        assert zone.uuid in state.spatial_content and zone.uuid in state.senses.spatial_effects


def test_sight_loss_retains_remembered_content_for_the_same_live_effect_on_reentry():
    with scene() as (actor, publish):
        zone = FogCloudZone(source_entity_uuid=actor.uuid, position=(13, 10, 0))
        state, _ = publish(lambda: activate(zone))
        content = state.spatial_content[zone.uuid]
        state, _ = publish(lambda: actor.add_condition(Blinded(
            source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid), check_save_throw=False))
        assert zone.uuid not in state.senses.spatial_effects
        assert zone.uuid in state.remembered_effects
        assert state.spatial_content[zone.uuid] == content
        state, _ = publish(lambda: actor.remove_condition('Blinded'))
        assert zone.uuid in state.senses.spatial_effects
        assert state.spatial_content[zone.uuid] == content


def test_forgotten_live_effect_reentry_resends_its_description():
    with scene() as (actor, publish):
        zone = FogCloudZone(source_entity_uuid=actor.uuid, position=(13, 10, 0), area=Sphere(radius_feet=5))
        state, _ = publish(lambda: activate(zone))
        content = state.spatial_content[zone.uuid]
        state, _ = publish(lambda: move(zone, (0, 0, 0)))
        assert zone.is_active_spatial_condition()
        assert zone.uuid not in state.senses.spatial_effects
        assert zone.uuid not in state.remembered_effects
        assert zone.uuid not in state.spatial_content
        state, _ = publish(lambda: move(zone, (13, 10, 0)))
        assert zone.uuid in state.senses.spatial_effects
        assert state.spatial_content[zone.uuid] == content


def test_hidden_expiry_keeps_memory_until_the_cells_are_seen_empty_then_releases_content():
    with scene() as (actor, publish):
        zone = FogCloudZone(source_entity_uuid=actor.uuid, position=(13, 10, 0))
        state, _ = publish(lambda: activate(zone))
        content = state.spatial_content[zone.uuid]
        publish(lambda: actor.add_condition(Blinded(
            source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid), check_save_throw=False))
        state, update = publish(zone.deactivate)
        assert not any(isinstance(node.fact, SpatialEffectStateFact)
            and node.fact.operation is SpatialEffectChangeOperation.REMOVED
            for lineage in update.lineages for node in lineage.events)
        assert zone.uuid in state.remembered_effects
        assert state.spatial_content[zone.uuid] == content
        state, _ = publish(lambda: actor.remove_condition('Blinded'))
        assert zone.uuid not in state.senses.spatial_effects
        assert zone.uuid not in state.remembered_effects
        assert zone.uuid not in state.spatial_content


def test_same_operation_reactivation_preserves_the_effects_content():
    with scene() as (actor, publish):
        zone = FogCloudZone(source_entity_uuid=actor.uuid, position=(13, 10, 0))
        publish(lambda: activate(zone))
        def reactivate():
            assert zone.deactivate()
            activate(zone)
        state, _ = publish(reactivate)
        assert zone.uuid in state.spatial_content and zone.uuid in state.senses.spatial_effects


def test_description_release_and_reentry_replay_with_the_same_seat_states(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_GAME_LOG_DIRECTORY', str(tmp_path / 'logs'))
    runtime, _, records = worker.start(Start(game_id='replay-content-lifetime', game_epoch=uuid4(),
        audience_ids={'party': uuid4()}, test_seed=0, encounter_id=None, recipe=None, assignments=None,
        player_builds=(prepared_build(CharacterClass.WIZARD, 3),)))
    try:
        value = InitializationResponse.model_validate_json(records[0].model_dump_json())
        clients = {'party': reduce_initialization(value.initialization, content_additions=value.content_additions)}
        expected = [state_values(runtime, clients)]
        actor = runtime.session.game.entities[runtime.session.player_uuids[0]]
        zone = FogCloudZone(source_entity_uuid=actor.uuid, position=(13, 10, 0), area=Sphere(radius_feet=5))

        def settle(action):
            start = EventQueue.event_cursor()
            action()
            operation = _operation(runtime.session, start)
            updates = capture_application_operation(runtime.audiences, operation, runtime.catalog,
                retire_history=False)
            records = publish_updates(runtime, updates)
            worker.record_runtime_operation(runtime, operation,
                tuple(runtime.publications[seat] for seat, _ in records), None)
            fold_delivered(runtime, clients, tuple(record for _, record in records))
            expected.append(state_values(runtime, clients))
            return clients['party']

        settle(lambda: activate(zone))
        state = settle(lambda: move(zone, (0, 0, 0)))
        assert zone.uuid not in state.spatial_content and zone.is_active_spatial_condition()
        state = settle(lambda: move(zone, (13, 10, 0)))
        assert zone.uuid in state.spatial_content
        settle(lambda: actor.add_condition(Blinded(
            source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid), check_save_throw=False))
        state = settle(zone.deactivate)
        assert zone.uuid in state.remembered_effects and zone.uuid in state.spatial_content
        state = settle(lambda: actor.remove_condition('Blinded'))
        assert zone.uuid not in state.spatial_content
        worker.finish_runtime_log(runtime)
        close_game_log(runtime.game_log)
        assert runtime.game_log.failure is None
        path = runtime.game_log.path
    finally:
        close_session(runtime.session)
        reset_engine_runtime()
    actual = [{seat: STATE.dump_python(state, mode='json') for seat, state in frame.states.items()}
        for frame in replay_game_log(path)]
    assert actual == expected
    assert EventQueue.event_cursor() == 0
