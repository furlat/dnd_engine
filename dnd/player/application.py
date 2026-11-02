"""One capture/projection path for local play, the network owner and headless probes."""

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass, replace

from dnd.core.events import ControllerAssignmentChangedEvent, EventPhase, SensoryUpdateEvent
from dnd.player.capture import (CaptureCheckpoint, Disposition, capture_context, capture_interval, capture_lineages,
    seat_log_entry)
from dnd.player.content import UIContentManifest
from dnd.core.content.descriptors import ContentDescriptor, ContentVisibility
from dnd.player.content_composition import (ContentCatalog, index_content_catalog, observed_content_additions,
    startup_content)
from dnd.player.audience import PlayerAudience, assign_control, perceived_entities, resolve_audience
from dnd.player.facts import CombatLogAppend, PlayerInitialization, PlayerLineage, PlayerState, PlayerUpdate
from dnd.player.projection import (ProjectionState, SeatLogInputs, SessionProjection, begin_projections,
    begin_current_projection, fold_current_sheets, known_connector_uuids, project_hud, project_lineages, project_log_appends)
from dnd.player.session import Operation, Session, advance_controller
from dnd.player.reduction import reduce_initialization, reduce_operation
from dnd.player.retirement import retire_settled_history
from dnd.player.history import HistoryRecord, live_history


@dataclass(slots=True)
class AudienceRuntime:
    """One seat's projection: its knowledge (control, perception, what static content it was sent).

    `capture` is the session's recorded evidence (births, pending trees, initiative) and `session`
    (`SessionProjection`) the folds every seat shares in projection: the world and the actors as of each
    occurrence, the same values for every seat.
    """

    projection: ProjectionState
    capture: CaptureCheckpoint
    session: SessionProjection
    content_catalog: ContentCatalog
    native_session: Session | None = None
    # An AI seat folds here; external seats fold the returned packets at their client.
    folded_state: PlayerState | None = None


def initialize_recorded_audiences(audiences: Mapping[str, PlayerAudience], ai_seats: frozenset[str],
                                  battlefield_id: str, catalog: UIContentManifest, history: HistoryRecord
                                  ) -> tuple[dict[str, AudienceRuntime], dict[str, PlayerInitialization]]:
    """Initialize every seat from one recorded startup, with the same shared folds."""
    runtimes = {}
    initializations = {}
    content_catalog = index_content_catalog(catalog)
    end_cursor = history.end_cursor
    checkpoint = CaptureCheckpoint(history.generation)
    context = capture_context(checkpoint, end_cursor=end_cursor, history=history)
    shared = SessionProjection()
    startups = {seat: capture_interval(name="encounter startup", start_cursor=0,
        end_cursor=end_cursor, observer_uuid=audience.observers[0],
        audience=audience, battlefield_id=battlefield_id,
        context=context) for seat, audience in audiences.items()}
    projected = dict(zip(startups, begin_projections(shared, tuple(startups.values())), strict=True))
    for startup in startups.values():
        fold_current_sheets(shared, (event for _, event in startup.admitted))
    for seat, audience in audiences.items():
        startup = startups[seat]
        projection, initial = projected[seat]
        # The startup publication's projection: the sheets whole, the perceived initiative.
        initial = replace(initial, hud=project_hud(audience, (event for _, event in startup.admitted), None,
            checkpoint.initiative, perceived_entities(audience, projection.audience_composition.view)))
        # Startup content: the public catalog and the observed content the initialization witnesses.
        projection.static_sent.content.update(row.ref.identity_key
            for row in startup_content(content_catalog, initial))
        runtime = AudienceRuntime(projection, checkpoint, shared, content_catalog)
        runtimes[seat] = runtime
        if seat in ai_seats:
            runtime.folded_state = reduce_initialization(initial, content_additions=seat_content(runtime))
        initializations[seat] = initial
    return runtimes, initializations

def initialize_audiences(session: Session, catalog: UIContentManifest
                         ) -> tuple[dict[str, AudienceRuntime], dict[str, PlayerInitialization]]:
    """Compose live controller bindings around the shared recorded startup path."""
    if session.seats.keys() & session.ai_seats.keys():
        raise ValueError("External and AI seats require distinct identities")
    runtimes, initializations = initialize_recorded_audiences(session.seats | session.ai_seats,
        frozenset(session.ai_seats), session.battlefield.definition.battlefield_id, catalog, live_history())
    for runtime in runtimes.values():
        runtime.native_session = session
    for controller in session.ai_controllers:
        runtime = runtimes[controller.assignment_id]
        controller.bind_seat(lambda runtime=runtime: read_ai_seat(runtime))
    return runtimes, {seat: value for seat, value in initializations.items() if seat in session.seats}



def read_ai_seat(runtime: AudienceRuntime) -> PlayerState:
    if runtime.folded_state is None:
        raise RuntimeError("AI seat has not been initialized")
    return runtime.folded_state


@dataclass(frozen=True, slots=True)
class SeatCaptureInputs:
    """What a seat's combat log reads as an operation starts: the names of the bodies it holds (its births sent,
    from the session's names table), the connectors it sees and the content ids it holds. Standalone appends read
    the names as of then; the walk's node entries start from them (`SeatLogInputs`)."""

    names: dict[str, str]
    connectors: frozenset[str]
    content_ids: frozenset[str]


def seat_capture_inputs(runtime: AudienceRuntime) -> SeatCaptureInputs:
    sent = runtime.projection.static_sent
    return SeatCaptureInputs(names={str(identity): runtime.session.names[identity] for identity in sent.actor_births},
        connectors=known_connector_uuids(runtime.session, runtime.projection),
        content_ids=frozenset(runtime.content_catalog.identity_content_ids[key] for key in sent.content))


def capture_recorded_operation(runtimes: dict[str, AudienceRuntime], operation: Operation,
                               catalog: UIContentManifest, *, history: HistoryRecord,
                               ai_seats: Mapping[str, PlayerAudience]
                               ) -> tuple[dict[str, PlayerUpdate], dict[str, PlayerInitialization]]:
    """Capture and project one recorded operation for every seat, including current-state AI admission."""
    checkpoint = next(iter(runtimes.values())).capture
    shared = next(iter(runtimes.values())).session
    if any(runtime.capture is not checkpoint or runtime.session is not shared for runtime in runtimes.values()):
        raise ValueError("Every seat of a session shares its one capture fold and projection")
    order_before = checkpoint.initiative
    context = capture_context(checkpoint, operation.roots, end_cursor=operation.end_cursor, history=history)
    results = {}
    replacement_catalog = None
    # What each seat's client knew before the operation, and each root captured for it.
    known_before = {seat: seat_capture_inputs(runtime) for seat, runtime in runtimes.items()}
    perceived_before = {seat: perceived_entities(runtime.projection.audience, runtime.projection.audience_composition.view)
        for seat, runtime in runtimes.items()}
    natives = {seat: capture_lineages(operation.roots, observer_uuid=runtime.projection.observer_uuid,
            audience=runtime.projection.audience, context=context, omit_foreign_sensory_payloads=True)
        for seat, runtime in runtimes.items()}
    for captured in natives.values():
        for native in captured:
            if any(disposition is not Disposition.NOT_DISCLOSED for _, disposition in native.dispositions):
                raise ValueError(f"Unprojected committed state: {native.dispositions}")
    # Each walk group projected once for every seat, event by event.
    lineages: dict[str, list[PlayerLineage]] = {seat: [] for seat in runtimes}
    log_inputs = tuple(SeatLogInputs(known.connectors, known.content_ids) for known in known_before.values())
    for group in range(len(context.groups)):
        projected = project_lineages(shared, tuple(runtime.projection for runtime in runtimes.values()),
            tuple(captured[group] for captured in natives.values()), log_inputs)
        for seat, lineage in zip(runtimes, projected, strict=True):
            if lineage is not None:
                lineages[seat].append(lineage)
    for seat, runtime in runtimes.items():
        projection = runtime.projection
        audience = projection.audience
        sent = projection.static_sent
        known = known_before[seat]
        known_content_keys = frozenset(sent.content)
        log_audiences = {}
        if operation.original_logs:
            captured = natives[seat]
            before_audience = resolve_audience(projection.observer_uuid, captured[0].audience) if captured else audience
            current = before_audience
            transitions = []
            for native in captured:
                indexes = {row.event_uuid: row.source_index for row in native.objective_rows}
                for event in native.events:
                    if (isinstance(event, ControllerAssignmentChangedEvent) and not event.canceled
                            and event.phase is EventPhase.COMPLETION):
                        after = assign_control(current, event.entity_uuid,
                            event.previous_external_owner_uuid, event.new_external_owner_uuid)
                        if after is not current:
                            transitions.append((indexes[event.uuid], after))
                            current = after
            if transitions:
                cursors = dict(operation.original_log_cursors)
                indexes = [index for index, _ in transitions]
                for index, _ in operation.original_logs:
                    if index not in cursors:
                        raise ValueError("A standalone log spanning an ownership transition requires its native cursor")
                    position = bisect_left(indexes, cursors[index]) - 1
                    log_audiences[index] = transitions[position][1] if position >= 0 else before_audience
        appends = tuple(CombatLogAppend(generation=projection.generation, observer_uuid=projection.observer_uuid,
            encounter_log_index=index, operation_end_cursor=operation.end_cursor, entry=entry)
            for index, original in operation.original_logs if (entry := seat_log_entry(original,
                log_audiences.get(index, audience), known_entity_names=known.names,
                known_content_ids=known.content_ids)) is not None)
        appends = project_log_appends(projection, appends)
        hud = project_hud(audience, (event for native in natives[seat] for event in native.events),
            (order_before, perceived_before[seat]), checkpoint.initiative,
            perceived_entities(audience, projection.audience_composition.view))
        added: dict[str, ContentDescriptor] = {}
        if runtime.content_catalog.source is not catalog:
            # A replacement catalog sends its new public descriptors now, its observed ones as they are witnessed.
            replacement_catalog = replacement_catalog or index_content_catalog(catalog)
            runtime.content_catalog = replacement_catalog
            added.update((key, row) for key, row in replacement_catalog.descriptors.items()
                if row.visibility is ContentVisibility.PUBLIC and key not in known_content_keys)
        added.update((row.ref.identity_key, row) for row in
            observed_content_additions(runtime.content_catalog, known_content_keys, tuple(lineages[seat])))
        additions = tuple(added[key] for key in sorted(added))
        sent.content.update(added)
        # Structure changes of groups that gave the seat no later lineage apply at the operation's settlement.
        trailing = tuple(projection.pending_structure)
        projection.pending_structure.clear()
        update = PlayerUpdate(generation=projection.generation, observer_uuid=projection.observer_uuid,
            lineages=tuple(lineages[seat]), hud=hud,
            combat_log_appends=appends, content_additions=additions, structure_changes=trailing)
        if runtime.folded_state is not None:
            runtime.folded_state = reduce_operation(runtime.folded_state, update)
        results[seat] = update
    objective = sorted((row for root in context.groups for row in context.graphs[root.uuid].indexed),
        key=lambda row: row[0])
    fold_current_sheets(shared, (event for _, event in objective))
    # Only committed, still-live orphan assignments open here, after every
    # operation root (including faction and sheet changes) reached the folds.
    for seat in tuple(runtimes):
        if runtimes[seat].folded_state is not None and seat not in ai_seats:
            del runtimes[seat]
    initializations = {}
    for seat, audience in ai_seats.items():
        if seat in runtimes:
            continue
        observer = audience.observers[0]
        observations = []
        for _, event in objective:
            if (isinstance(event, SensoryUpdateEvent) and event.observer_uuid == observer
                    and event.phase is EventPhase.COMPLETION and not event.canceled):
                if event.initial:
                    observations.clear()
                observations.append(event)
        projection, initial = begin_current_projection(shared, checkpoint.generation,
            audience, tuple(observations), checkpoint.initiative)
        content_catalog = replacement_catalog or index_content_catalog(catalog)
        projection.static_sent.content.update(row.ref.identity_key for row in startup_content(content_catalog, initial))
        runtime = AudienceRuntime(projection, checkpoint, shared, content_catalog)
        runtime.folded_state = reduce_initialization(initial, content_additions=seat_content(runtime))
        runtimes[seat] = runtime
        initializations[seat] = initial
    return results, initializations


def capture_application_operation(runtimes: dict[str, AudienceRuntime], operation: Operation,
                                  catalog: UIContentManifest, *, retire_history: bool = True,
                                  history: HistoryRecord | None = None) -> dict[str, PlayerUpdate]:
    """Apply the recorded path, then bind live orphan controllers and retire native ownership."""
    first = next(iter(runtimes.values()))
    owner = first.native_session
    if owner is None:
        raise ValueError("Live capture requires its composed session owner")
    previous = set(runtimes)
    results, _ = capture_recorded_operation(runtimes, operation, catalog, history=history or live_history(),
        ai_seats=owner.ai_seats)
    for seat in runtimes.keys() - previous:
        runtime = runtimes[seat]
        runtime.native_session = owner
        owner.orphan_controllers[seat].bind_seat(lambda runtime=runtime: read_ai_seat(runtime))
    if retire_history:
        retire_settled_history(owner, first.capture, first.session,
            tuple(runtime.projection for runtime in runtimes.values()))
    return {seat: value for seat, value in results.items() if seat in owner.seats}


def seat_content(runtime: AudienceRuntime) -> tuple[ContentDescriptor, ...]:
    """The content descriptors the seat holds, in identity order (its startup records carry them)."""
    return tuple(runtime.content_catalog.descriptors[key] for key in sorted(runtime.projection.static_sent.content))


def run_controller_turn(session: Session, runtimes: dict[str, AudienceRuntime], catalog: UIContentManifest):
    """Headless whole-turn runner with the same capture boundary as worker Advance."""
    def advance():
        operation = advance_controller(session)
        capture_application_operation(runtimes, operation, catalog)
        return operation.roots
    return session.encounter.run_turn(advance=advance)
