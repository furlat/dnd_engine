"""The indexed event record shared by live capture and passive replay."""

from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from uuid import UUID

from dnd.core.events import Event, EventPhase, EventQueue
from dnd.types.actor_facts import ActorFactChange, ConditionFact


@dataclass(slots=True)
class HistoryRecord:
    """Live containers are borrowed; replay owns the same shape and recorded facts."""

    generation: UUID
    end_cursor: int = 0
    retained_start: int = 0
    events: list[Event] = field(default_factory=list)
    by_uuid: dict[UUID, Event] = field(default_factory=dict)
    indexes: dict[UUID, int] = field(default_factory=dict)
    lineages: dict[UUID, list[Event]] = field(default_factory=dict)
    children: dict[UUID, list[UUID]] = field(default_factory=dict)
    # None means the live event still owns these committed values. Replay
    # supplies complete maps, including explicit None for versions with no fact.
    conditions: dict[UUID, ConditionFact | None] | None = None
    actor_changes: dict[UUID, ActorFactChange | None] | None = None


def live_history() -> HistoryRecord:
    """Borrow the queue's existing indexes for this synchronous capture boundary."""
    return HistoryRecord(EventQueue.generation_id(), EventQueue.event_cursor(), EventQueue.retained_start(),
        EventQueue._all_events, EventQueue._events_by_uuid, EventQueue._event_indexes_by_uuid,
        EventQueue._events_by_lineage, EventQueue._lineage_children)


def history_since(history: HistoryRecord, since: int) -> Iterator[tuple[int, Event]]:
    if since < history.retained_start:
        raise ValueError(f'Event cursor {since} precedes retained history {history.retained_start}')
    for offset in range(since - history.retained_start, history.end_cursor - history.retained_start):
        yield history.retained_start + offset, history.events[offset]


def history_child_links(history: HistoryRecord, event: Event, *, end_cursor: int | None = None
                        ) -> tuple[list[UUID], list[UUID]]:
    """The carried links and later children of this lineage within the recorded interval."""
    position = history.indexes.get(event.uuid)
    later = history.children.get(event.lineage_uuid)
    if position is None or not later:
        return event.children_events, event.lineage_children_events
    start = bisect_right(later, position, key=history.indexes.__getitem__)
    end = (len(later) if end_cursor is None else
        bisect_left(later, end_cursor, lo=start, key=history.indexes.__getitem__))
    if start == end:
        return event.children_events, event.lineage_children_events
    tail = later[start:end]
    return event.children_events + tail, event.lineage_children_events + tail


def append_history(history: HistoryRecord, index: int, event: Event, *,
                   condition: ConditionFact | None, actor_change: ActorFactChange | None,
                   linked_parent_lineage: UUID | None) -> None:
    """Append one logged value to replay-owned indexes without executing native registration."""
    if history.conditions is None or history.actor_changes is None:
        raise ValueError('Only replay-owned history accepts logged facts')
    if index != history.end_cursor or event.uuid in history.by_uuid:
        raise ValueError('Recorded history must be contiguous with unique version identities')
    history.events.append(event)
    history.by_uuid[event.uuid] = event
    history.indexes[event.uuid] = index
    history.lineages.setdefault(event.lineage_uuid, []).append(event)
    if linked_parent_lineage is not None:
        history.children.setdefault(linked_parent_lineage, []).append(event.uuid)
    history.conditions[event.uuid] = condition
    history.actor_changes[event.uuid] = actor_change
    history.end_cursor += 1


def prune_recorded_history(history: HistoryRecord, before: int) -> int:
    """Release completed replay prefixes while keeping whole interleaved causal trees."""
    if history.conditions is None or history.actor_changes is None:
        raise ValueError('Live history is retired by its native owner')
    if not history.retained_start <= before <= history.end_cursor:
        raise ValueError('Recorded history retirement cursor is outside its retained range')
    spans = {identity: (history.indexes[rows[0].uuid], history.indexes[rows[-1].uuid] + 1)
        for identity, rows in history.lineages.items()}
    floor = min(before, min((spans[identity][0] for identity, rows in history.lineages.items()
        if rows[-1].phase not in (EventPhase.COMPLETION, EventPhase.CANCEL)), default=before))
    intervals = list(spans.values())
    for parent, children in history.children.items():
        if parent in spans:
            for identity in children:
                own, origin = spans[history.by_uuid[identity].lineage_uuid], spans[parent]
                intervals.append((min(own[0], origin[0]), max(own[1], origin[1])))
    left = right = history.retained_start
    for start, end in sorted(intervals):
        if start < right:
            right = max(right, end)
        else:
            if left < floor < right:
                floor = left
                break
            left, right = start, end
    if left < floor < right:
        floor = left
    if floor == history.retained_start:
        return floor
    retired = history.events[:floor - history.retained_start]
    for event in retired:
        history.by_uuid.pop(event.uuid)
        history.indexes.pop(event.uuid)
        history.conditions.pop(event.uuid)
        history.actor_changes.pop(event.uuid)
    history.lineages = {identity: rows for identity, rows in history.lineages.items() if rows[0].uuid in history.indexes}
    history.children = {identity: [child for child in children if child in history.indexes]
        for identity, children in history.children.items() if identity in history.lineages}
    del history.events[:floor - history.retained_start]
    history.retained_start = floor
    return floor
