"""Passive game-log replay through the live capture, projection and player reducers."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from dnd.analytics.game_summary import reduce_game_summary
from dnd.analytics.models import GameSummaryEvidenceV1, GameSummaryV2, TerminalCursorV1
from dnd.core.events import EventPhase, EventType, TurnEvent
from dnd.player.application import (capture_recorded_operation, initialize_recorded_audiences,
    seat_content)
from dnd.player.facts import PlayerInitialization, PlayerState, PlayerUpdate
from dnd.player.game_log import LogBatch, LogEnd, LogGap, LogHeader, read_game_log
from dnd.player.history import HistoryRecord, append_history, prune_recorded_history
from dnd.player.projection import prune_projection_history
from dnd.player.reduction import copy_target, reduce_initialization, reduce_operation
from dnd.player.session import Operation


@dataclass(frozen=True, slots=True)
class ReplayFrame:
    """One logged operation's regenerated packets and the states its seats hold."""

    batch: int
    source_cursor: int
    turn_boundary: bool
    initializations: dict[str, PlayerInitialization]
    updates: dict[str, PlayerUpdate]
    states: dict[str, PlayerState]


def _validate_end(end: LogEnd, event_cursor: int, log_cursor: int, allow_incomplete: bool) -> bool:
    if not end.complete or end.first_lost_batch is not None:
        if allow_incomplete:
            return False
        raise ValueError('Incomplete game log end record')
    terminal = end.evidence.terminal_cursor
    if end.final_cursor != event_cursor or terminal.event_cursor != event_cursor or terminal.combat_log_cursor != log_cursor:
        raise ValueError('Game log end cursor does not match recorded history')
    return True


def replay_game_log(path: Path, *, allow_incomplete: bool = False) -> Iterator[ReplayFrame]:
    """Stream operations without executing rules or populating any native registry.

    The iterator must be exhausted to confirm the end record. Diagnostic mode
    yields only the contiguous usable prefix and makes no completeness claim.
    """
    header = None
    history = None
    catalog = None
    runtimes = {}
    states = {}
    expected_batch = 0
    ended = False
    turn_start = None
    log_cursor = 0
    for record in read_game_log(path):
        if ended:
            raise ValueError('Game log contains records after its end')
        if isinstance(record, LogHeader):
            if header is not None or expected_batch:
                raise ValueError('Game log requires exactly one initial header')
            header = record
            catalog = record.catalog
            history = HistoryRecord(record.generation, conditions={}, actor_changes={})
            continue
        if header is None or history is None:
            raise ValueError('Game log has no initial header')
        if isinstance(record, LogGap):
            if allow_incomplete:
                return
            raise ValueError(f'Incomplete game log: {record.reason}')
        if isinstance(record, LogEnd):
            if not _validate_end(record, history.end_cursor, log_cursor, allow_incomplete):
                return
            if not runtimes:
                raise ValueError('Game log end precedes startup')
            ended = True
            continue
        if record.batch != expected_batch:
            if allow_incomplete:
                return
            raise ValueError('Game log has a missing operation batch')
        expected_batch += 1
        if record.boundary.start_cursor != history.end_cursor:
            raise ValueError('Game log operation does not start at the previous boundary')
        if any(not row.coded for row in record.versions):
            if allow_incomplete:
                return
            raise ValueError('Incomplete game log contains an uncoded event')
        for row in record.versions:
            append_history(history, row.index, row.event, condition=row.condition, actor_change=row.actor_change,
                linked_parent_lineage=row.linked_parent_lineage)
            if isinstance(row.event, TurnEvent) and row.event.phase is EventPhase.COMPLETION and not row.event.canceled:
                turn_start = row.index if row.event.event_type is EventType.TURN_START else None
        boundary = record.boundary
        for index, _ in boundary.objective_logs:
            if index != log_cursor:
                raise ValueError('Game log has a missing objective log entry')
            log_cursor += 1
        if boundary.end_cursor != history.end_cursor:
            raise ValueError('Game log operation does not end at its final event')
        seats = boundary.seats or header.seats
        if len({seat.seat_id for seat in seats}) != len(seats):
            raise ValueError('Game log repeats a seat identity')
        ai_seats = {seat.seat_id: seat.audience for seat in seats if seat.ai}
        if boundary.catalog is not None:
            catalog = boundary.catalog
        if record.startup:
            if runtimes or record.batch != 0:
                raise ValueError('Game log startup must be its first batch')
            runtimes, initials = initialize_recorded_audiences(
                {seat.seat_id: seat.audience for seat in seats}, frozenset(ai_seats),
                header.battlefield_id, catalog, history)
            states = {seat: reduce_initialization(initial, content_additions=seat_content(runtimes[seat]))
                for seat, initial in initials.items()}
            updates = {}
        else:
            if not runtimes:
                raise ValueError('Game log operation precedes startup')
            if any(not history.retained_start <= index < history.end_cursor for index in boundary.roots):
                raise ValueError('Game log root is outside retained history')
            roots = tuple(history.events[index - history.retained_start] for index in boundary.roots)
            operation = Operation(boundary.start_cursor, boundary.end_cursor, roots,
                original_logs=boundary.original_logs, original_log_cursors=boundary.original_log_cursors)
            updates, initials = capture_recorded_operation(runtimes, operation, catalog, history=history, ai_seats=ai_seats)
            published = {row.seat_id for row in boundary.publications}
            for seat, runtime in runtimes.items():
                if runtime.folded_state is not None:
                    states[seat] = runtime.folded_state
                elif seat in published:
                    states[seat] = reduce_operation(states[seat], updates[seat])
            states = {seat: state for seat, state in states.items() if seat in runtimes}
        first = next(iter(runtimes.values()))
        floor = min(first.capture.cursor, turn_start if turn_start is not None else history.end_cursor)
        for root in first.capture.trees:
            floor = min(floor, history.indexes[history.lineages[root][0].uuid])
        floor = prune_recorded_history(history, floor)
        prune_projection_history(first.session, tuple(runtime.projection for runtime in runtimes.values()), floor)
        yield ReplayFrame(record.batch, boundary.end_cursor,
            any(isinstance(row.event, TurnEvent) and row.event.phase is EventPhase.COMPLETION
                for row in record.versions), initials, updates,
            {seat: copy_target(state) for seat, state in states.items()})
    if not ended and not allow_incomplete:
        raise ValueError('Incomplete game log: missing end record')


def summarize_game_log(path: Path, *, allow_incomplete: bool = False) -> GameSummaryV2:
    """Reduce the objective log with the existing summary reducer and recorded semantics."""
    header = end = None
    events = []
    logs = []
    semantics = {}
    complete = True
    expected_batch = 0
    for record in read_game_log(path):
        if end is not None:
            raise ValueError('Game log contains records after its end')
        if header is None and not isinstance(record, LogHeader):
            raise ValueError('Game log has no initial header')
        if isinstance(record, LogHeader):
            if header is not None:
                raise ValueError('Game log repeats its header')
            header = record
        elif isinstance(record, LogGap):
            complete = False
            break
        elif isinstance(record, LogEnd):
            end = record
            complete = _validate_end(record, len(events), len(logs), allow_incomplete)
            if complete and not expected_batch:
                raise ValueError('Game log end precedes startup')
        elif isinstance(record, LogBatch):
            if record.batch != expected_batch or any(not row.coded for row in record.versions):
                complete = False
                break
            if record.startup != (record.batch == 0):
                raise ValueError('Game log startup must be its first batch')
            expected_batch += 1
            for row in record.versions:
                if row.index != len(events):
                    raise ValueError('Game log summary requires contiguous event history')
                events.append(row.event)
                if row.condition_semantic is not None:
                    semantics[row.event.uuid] = row.condition_semantic
            for index, entry in record.boundary.objective_logs:
                if index != len(logs):
                    raise ValueError('Game log summary requires contiguous objective logs')
                logs.append(entry)
    complete = complete and end is not None
    if not complete and not allow_incomplete:
        raise ValueError('Incomplete game log cannot produce a complete game summary')
    if header is None:
        raise ValueError('Game log has no initial header')
    evidence = (end.evidence if end is not None else GameSummaryEvidenceV1(
        terminal_cursor=TerminalCursorV1(event_cursor=len(events), combat_log_cursor=len(logs)),
        final_snapshot_complete=False))
    if not complete:
        evidence = evidence.model_copy(update={'event_history_complete': False, 'combat_log_complete': False})
    return reduce_game_summary(game_id=header.game_id, encounter_uuid=header.encounter_uuid,
        initial_entities=header.initial_entities, final_entities=() if end is None else end.final_entities,
        event_history=events, combat_logs=logs, evidence=evidence, condition_semantics=semantics)
