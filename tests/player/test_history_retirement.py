"""History leaves only after capture/log admission and live observation use."""

from uuid import uuid4

import pytest

from dnd.blocks.sensory import (capture_senses_snapshot, native_light_revisions,
    prune_native_light_revisions, spatial_senses_system)
from dnd.blocks.base_item import BaseItem
from dnd.core.base_block import LightLevel
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import EventPhase, EventQueue, EventType
from dnd.core.gridmap import get_map
from dnd.encounter import Encounter
from dnd.items.spell_payloads import SpellPayloadItem
from dnd.player.application import capture_application_operation, initialize_audiences
from dnd.player.audience import (AudienceComposition, AudiencePerception, audience_light_revisions,
    composed_view, prune_audience_light_revisions)
from dnd.player.content_composition import ui_content_manifest
from dnd.player.retirement import retire_settled_history
from dnd.player.session import _operation, close_session, create_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.evocation import DelayedBlastFireball
from dnd.types.character_progression import CharacterClass
from tests.engine.test_event_lifecycle import LoggableEvent
from tests.engine.test_senses_light_stealth import create_skeleton, reset_senses_state
from tests.progression.prepared_class_support import prepared_build


def test_log_handoff_limits_retirement_after_capture():
    session = create_session()
    try:
        session.encounter.start_turn()
        catalog = ui_content_manifest()
        runtimes, _ = initialize_audiences(session, catalog)
        before = EventQueue.event_cursor()
        capture_application_operation(runtimes, _operation(session, before), catalog, retire_history=False)
        runtime = next(iter(runtimes.values()))
        states = tuple(runtime.projection for runtime in runtimes.values())
        held = retire_settled_history(session, runtime.capture, runtime.session, states, handed_off_cursor=0)
        assert held.retained_start == 0 and held.retired_versions == 0
        released = retire_settled_history(session, runtime.capture, runtime.session, states)
        assert released.retained_start > 0
        assert EventQueue.event_cursor() > released.retained_start  # the active turn witnesses remain
        with pytest.raises(ValueError, match='precedes retained history'):
            list(EventQueue.iter_events_since(0))
    finally:
        close_session(session)
        reset_engine_runtime()


def test_delayed_blast_releases_cast_history_after_its_prepared_placement_resolves_parent():
    session = create_session(player_builds=(prepared_build(CharacterClass.WIZARD, 17),))
    try:
        caster = session.game.entities[session.player_uuids[0]]
        encounter = session.encounter
        encounter.current_turn_index = encounter.initiative_order.index(caster.uuid)
        encounter.start_turn()
        catalog = ui_content_manifest()
        runtimes, _ = initialize_audiences(session, catalog)
        start = EventQueue.event_cursor()
        cast = DelayedBlastFireball(source_entity_uuid=caster.uuid, end_position=(13, 10, 0)).apply()
        assert cast is not None and not cast.canceled
        capture_application_operation(runtimes, _operation(session, start), catalog)
        item = next(item for item in BaseItem.get_all_items() if isinstance(item, SpellPayloadItem))
        start = EventQueue.event_cursor()
        encounter.next_turn()
        capture_application_operation(runtimes, _operation(session, start), catalog)
        assert item.dice_count == 13
        assert not EventQueue.get_events_by_lineage(cast.lineage_uuid)
        # The authored Wizard protects allies with Sculpt Spells.
        victim = next(actor for actor in session.game.entities.values() if actor.faction == 'enemies')
        before = victim.get_hp()
        start = EventQueue.event_cursor()
        with fixed_dice_faces(*([2] * 200)):
            assert caster.remove_condition('Concentrating')
        capture_application_operation(runtimes, _operation(session, start), catalog)
        assert item not in BaseItem.get_all_items() and victim.get_hp() < before
    finally:
        close_session(session)
        reset_engine_runtime()


def test_retired_light_waits_for_suspended_observer_and_recorded_member():
    reset_senses_state(width=10, height=3, default_light=LightLevel.DARKNESS)
    try:
        grid = get_map()
        active = create_skeleton(name='Active', position=(2, 1, 0), darkvision=False)
        suspended = create_skeleton(name='Suspended', position=(3, 1, 0), darkvision=False)
        identity = grid.add_light_source((2, 1, 0), bright_radius_feet=10, dim_radius_feet=10)
        active.update_entity_senses()
        suspended.update_entity_senses()
        snapshot = capture_senses_snapshot(suspended.senses)
        assert identity in snapshot.light_sources
        perception = AudiencePerception({suspended.uuid: snapshot})
        composition = AudienceComposition(perception=perception, view=composed_view(perception, suspended.uuid))
        spatial_senses_system.unregister_observer(suspended.uuid)
        grid.remove_light_source(identity)
        observers = (active.senses, suspended.senses)
        compositions = (composition,)

        def retire():
            native_held, native_removed = native_light_revisions(observers)
            seat_held, seat_removed = audience_light_revisions(compositions)
            retired = grid.retire_light_source_revisions(native_held | seat_held, native_removed | seat_removed)
            prune_native_light_revisions(observers, retired)
            prune_audience_light_revisions(compositions, retired)
            return retired

        assert identity not in retire()
        assert grid.light_source_revision(identity) > 0
        spatial_senses_system.register_observer(suspended.uuid, suspended.senses)
        suspended.update_entity_senses()
        assert identity not in suspended.senses.light_sources
        assert identity not in retire()  # the seat still owns its older recorded row
        current = capture_senses_snapshot(suspended.senses)
        composition.perception.members[suspended.uuid] = current
        composition.view = composed_view(composition.perception, suspended.uuid)
        assert identity in retire()
        assert grid.light_source_revision(identity) == 0
        assert all(identity not in senses.light_source_removals for senses in observers)
        assert identity not in current.light_source_removals
        assert identity not in composition.view.light_source_removals
    finally:
        reset_engine_runtime()


def test_combat_log_indices_remain_absolute_after_handoff():
    reset_engine_runtime()
    try:
        encounter = Encounter(source_entity_uuid=uuid4())
        first = LoggableEvent(source_entity_uuid=uuid4(), name='first', event_type=EventType.BASE_ACTION).phase_to(EventPhase.COMPLETION)
        assert encounter.add_event_to_combat_log(first) == 0
        generation = EventQueue.generation_id()
        encounter.retire_combat_log_before(1)
        assert encounter.combat_log_cursor == 1 and not encounter.combat_log
        second = LoggableEvent(source_entity_uuid=uuid4(), name='second', event_type=EventType.BASE_ACTION).phase_to(EventPhase.COMPLETION)
        assert encounter.add_event_to_combat_log(second) == 1
        assert encounter.combat_log_cursor == 2
        assert encounter.get_combat_log(requested_generation=generation, since=1) == [second.combat_log]
        with pytest.raises(ValueError, match='precedes retained history'):
            encounter.get_combat_log(requested_generation=generation, since=0)
        with pytest.raises(ValueError, match='stored range'):
            encounter.project_combat_log_range(requested_generation=generation, since=0,
                controlled_entity_uuids=frozenset(), observer_entity_uuids=frozenset())
    finally:
        reset_engine_runtime()
