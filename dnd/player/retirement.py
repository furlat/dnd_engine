"""One operation boundary releases history after its current consumers have finished."""

from dataclasses import dataclass
from uuid import UUID

from dnd.blocks.sensory import native_light_revisions, prune_native_light_revisions
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.player.audience import audience_light_revisions, prune_audience_light_revisions
from dnd.player.capture import CaptureCheckpoint
from dnd.player.projection import ProjectionState, SessionProjection, prune_projection_history
from dnd.player.session import Session


@dataclass(frozen=True, slots=True)
class HistoryRetirement:
    retained_start: int
    retired_versions: int
    # Unfinished lineages are reported with their first retained source index.
    pending: tuple[tuple[UUID, int], ...]


def retire_settled_history(session: Session, checkpoint: CaptureCheckpoint,
                           projection: SessionProjection, seats: tuple[ProjectionState, ...], *,
                           handed_off_cursor: int | None = None) -> HistoryRetirement:
    """Retire only captured, handed-off history outside pending roots and the current turn.

    The optional handoff cursor belongs to the objective-log owner. A failed log
    still advances it after recording the gap; durable writes are not a game wait.
    """
    if checkpoint.generation != EventQueue.generation_id():
        raise ValueError("Retirement checkpoint belongs to another event generation")
    start, end = EventQueue.retained_start(), EventQueue.event_cursor()
    handed_off = end if handed_off_cursor is None else handed_off_cursor
    if not start <= handed_off <= end:
        raise ValueError("Log handoff cursor is outside retained history")
    floor = min(checkpoint.cursor, handed_off)
    for root in checkpoint.trees:
        versions = EventQueue.get_events_by_lineage(root)
        if not versions:
            raise RuntimeError("A pending capture root has no retained history")
        index = EventQueue.get_event_index(versions[0].uuid)
        assert index is not None
        floor = min(floor, index)
    encounter = session.encounter
    if encounter.current_turn_execution_id is not None:
        turn = encounter.current_turn_started_source_event_cursor
        if turn is not None:
            floor = min(floor, max(start, turn - 1))
    floor = EventQueue.retire_before(floor)
    prune_projection_history(projection, seats, floor)
    if checkpoint.cursor == end and handed_off == end:
        encounter.retire_combat_log_before(encounter.combat_log_cursor)
    if session.summoning is not None:
        session.summoning._committed_casts.intersection_update(
            identity for identity in session.summoning._committed_casts
            if EventQueue.get_events_by_lineage(identity))
    native = tuple(entity.senses for entity in session.game.entities.values())
    compositions = tuple(seat.audience_composition for seat in seats)
    native_held, native_removed = native_light_revisions(native)
    seat_held, seat_removed = audience_light_revisions(compositions)
    retired_lights = get_map().retire_light_source_revisions(native_held | seat_held, native_removed | seat_removed)
    prune_native_light_revisions(native, retired_lights)
    prune_audience_light_revisions(compositions, retired_lights)
    return HistoryRetirement(floor, floor - start, EventQueue.unfinished_lineages())
