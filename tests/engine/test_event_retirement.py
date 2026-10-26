"""Retained native history keeps absolute cursors and complete causal trees."""

from uuid import uuid4

import pytest

from dnd.core.events import Event, EventPhase, EventQueue, EventType
from dnd.types.event_facts import GroupEntryKind
from dnd.player.game_log import detach_version
from dnd.player.history import HistoryRecord, append_history, history_child_links


@pytest.fixture(autouse=True)
def history():
    EventQueue.reset()
    yield
    EventQueue.reset()


def event(source, target=None, parent=None):
    return Event(source_entity_uuid=source, target_entity_uuid=target,
        event_type=EventType.BASE_ACTION, parent_event=parent)


def test_compaction_preserves_absolute_cursors_and_all_lookup_contracts():
    source, target = uuid4(), uuid4()
    first = event(source, target)
    done = first.phase_to(EventPhase.COMPLETION)
    boundary = EventQueue.event_cursor()
    retained = event(source, target)
    finished = retained.phase_to(EventPhase.COMPLETION)
    end = EventQueue.event_cursor()

    assert EventQueue.retire_before(boundary) == boundary
    assert EventQueue.event_cursor() == end
    assert list(EventQueue.iter_events_since(boundary)) == [(boundary, retained), (boundary + 1, finished)]
    assert EventQueue.get_event_history(finished.uuid) == [retained, finished]
    assert EventQueue.get_events_by_type(EventType.BASE_ACTION) == [retained, finished]
    assert EventQueue.get_events_by_phase(EventPhase.DECLARATION) == [retained]
    assert EventQueue.get_events_by_phase(EventPhase.COMPLETION) == [finished]
    assert EventQueue.get_events_by_source(source) == [retained, finished]
    assert EventQueue.get_events_by_target(target) == [retained, finished]
    for old in (first, done):
        assert EventQueue.get_event_by_uuid(old.uuid) is None
        assert EventQueue.get_event_index(old.uuid) is None
        assert EventQueue.get_event_history(old.uuid) == []
    assert not EventQueue.get_events_by_lineage(first.lineage_uuid)
    with pytest.raises(ValueError, match='precedes retained history'):
        list(EventQueue.iter_events_since(boundary - 1))
    last = event(source).phase_to(EventPhase.COMPLETION)
    assert EventQueue.get_event_index(last.uuid) == end + 1
    assert EventQueue.retire_before(EventQueue.event_cursor()) == end + 2
    assert not EventQueue.get_events_by_source(source)


def test_pending_and_interleaved_parent_child_lineages_are_kept_whole():
    source = uuid4()
    event(source).phase_to(EventPhase.COMPLETION)
    prefix = EventQueue.event_cursor()
    parent = event(source)
    child = event(source, parent=parent.uuid)
    other = event(source).phase_to(EventPhase.COMPLETION)
    child = child.phase_to(EventPhase.COMPLETION)
    assert EventQueue.unfinished_lineages() == ((parent.lineage_uuid, prefix),)
    assert EventQueue.retire_before(EventQueue.event_cursor()) == prefix
    parent = parent.phase_to(EventPhase.COMPLETION)
    assert EventQueue.retire_before(EventQueue.get_event_index(other.uuid) + 1) == prefix
    assert EventQueue.child_links(parent)[0]
    assert EventQueue.retire_before(EventQueue.event_cursor()) == EventQueue.event_cursor()
    assert EventQueue.get_event_by_uuid(child.uuid) is None
    assert EventQueue.get_events_by_lineage(parent.lineage_uuid) == ()
    assert not EventQueue.unfinished_lineages()


def test_retirement_refuses_open_native_work_and_resets_its_generation():
    source = uuid4()
    event(source).phase_to(EventPhase.COMPLETION)
    end = EventQueue.event_cursor()
    with EventQueue.batch_on_event_callbacks():
        with pytest.raises(RuntimeError, match='settled operation'):
            EventQueue.retire_before(end)
    with EventQueue.group(GroupEntryKind.MOVE_STEP):
        with pytest.raises(RuntimeError, match='settled operation'):
            EventQueue.retire_before(end)
    assert EventQueue.retire_before(end) == end
    generation = EventQueue.generation_id()
    EventQueue.reset()
    assert EventQueue.generation_id() != generation
    assert EventQueue.retained_start() == EventQueue.event_cursor() == 0


def test_prepared_parent_can_be_published_after_its_child():
    source = uuid4()
    event(source).phase_to(EventPhase.COMPLETION)
    EventQueue.retire_before(EventQueue.event_cursor())
    parent = Event(source_entity_uuid=source, event_type=EventType.BASE_ACTION,
        phase=EventPhase.EFFECT, use_register=False)
    child = event(source, parent=parent.uuid).phase_to(EventPhase.COMPLETION)
    # Spare the Dying uses an unpublished prepared parent. Retirement must not
    # introduce a blanket rejection of a parent UUID absent from native history.
    assert EventQueue.get_event_by_uuid(child.uuid) is child
    parent = parent.phase_to(EventPhase.COMPLETION)
    assert parent.phase is EventPhase.COMPLETION


def test_recorded_child_index_does_not_resurrect_a_retired_parent():
    source = uuid4()
    parent = event(source).phase_to(EventPhase.COMPLETION)
    saved_parent = detach_version(EventQueue.get_event_index(parent.uuid), parent)
    EventQueue.retire_before(EventQueue.event_cursor())
    child = Event(source_entity_uuid=source, event_type=EventType.BASE_ACTION,
        parent_event=parent.uuid, parent_lineage=parent.lineage_uuid, phase=EventPhase.COMPLETION)
    saved_child = detach_version(EventQueue.get_event_index(child.uuid), child)
    assert saved_child.linked_parent_lineage is None
    # Replay can still hold the older row (e.g. while reading a diagnostic
    # prefix). The recorded child-index evidence must remain the native one.
    recorded = HistoryRecord(EventQueue.generation_id(), end_cursor=saved_parent.index,
        retained_start=saved_parent.index, conditions={}, actor_changes={})
    for row in (saved_parent, saved_child):
        append_history(recorded, row.index, row.event, condition=row.condition,
            actor_change=row.actor_change, linked_parent_lineage=row.linked_parent_lineage)
    assert history_child_links(recorded, saved_parent.event) == EventQueue.child_links(parent)
