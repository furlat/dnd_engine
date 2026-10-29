"""Scalar counts of known owners at an operation boundary; no heap is retained.

This diagnostic deliberately reads concrete owner fields. Counts and shallow
sizes overlap; they must not be summed into a retained-memory estimate.
"""

from collections import Counter
import sys
import tracemalloc

from dnd.core.base_object import BaseObject
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.core.values import ModifiableValue


def container(value):
    return {'entries': len(value), 'container_bytes': sys.getsizeof(value)}


def containers(rows):
    """Aggregate the same field over sparse planes without dropping any floor."""
    entries = size = 0
    for row in rows:
        entries += len(row)
        size += sys.getsizeof(row)
    return {'entries': entries, 'container_bytes': size}


def list_index(value):
    return {**container(value), 'references': sum(len(row) for row in value.values()),
        'row_container_bytes': sum(sys.getsizeof(row) for row in value.values())}


def registry(value):
    counts, sizes = Counter(), Counter()
    for row in value.values():
        name = type(row).__module__ + '.' + type(row).__qualname__
        counts[name] += 1
        sizes[name] += sys.getsizeof(row)
    return {**container(value), 'instance_shallow_bytes': sum(sizes.values()),
        'types': {name: {'count': count, 'instance_shallow_bytes': sizes[name]}
            for name, count in counts.most_common()}}


def event_shells():
    """Event models and their direct containers, excluding referenced payloads."""
    seen, sizes = set(), Counter()
    for event in EventQueue._all_events:
        for name, value in (('models', event), ('model_dicts', event.__dict__),
                ('field_sets', event.__pydantic_fields_set__),
                ('private_dicts', event.__pydantic_private__),
                ('child_lists', event.children_events),
                ('child_lists', event.lineage_children_events),
                ('child_lists', event.children_lineages)):
            if value is not None and id(value) not in seen:
                seen.add(id(value))
                sizes[name] += sys.getsizeof(value)
    return {'unique_direct_objects': len(seen), 'bytes': sum(sizes.values()),
        'by_category': dict(sizes)}


def retired_index_entries():
    """Count references outside the actual retained list, including dangling keys."""
    live = {event.uuid: EventQueue.retained_start() + offset
        for offset, event in enumerate(EventQueue._all_events)}
    lineages = {event.lineage_uuid for event in EventQueue._all_events}
    counts = {
        'uuid': sum(identity not in live for identity in EventQueue._events_by_uuid),
        'indexes': sum(live.get(identity) != index
            for identity, index in EventQueue._event_indexes_by_uuid.items()),
        'missing_uuid': sum(identity not in EventQueue._events_by_uuid for identity in live),
        'missing_indexes': sum(identity not in EventQueue._event_indexes_by_uuid for identity in live),
        'presentations': sum(identity not in live for identity in EventQueue._dispatched_presentations),
        'child_keys': sum(identity not in lineages for identity in EventQueue._lineage_children),
        'children': sum(identity not in live
            for rows in EventQueue._lineage_children.values() for identity in rows),
    }
    for name, index in (('lineage', EventQueue._events_by_lineage), ('type', EventQueue._events_by_type),
            ('phase', EventQueue._events_by_phase), ('source', EventQueue._events_by_source),
            ('target', EventQueue._events_by_target)):
        counts[name] = sum(event.uuid not in live for rows in index.values() for event in rows)
    return counts


def log_owner(writer):
    if writer is None:
        return None
    with writer.batches.mutex:
        queued = len(writer.batches.queue)
        counts = {'queued_batches': queued, 'unfinished_writes': writer.batches.unfinished_tasks,
            'in_flight_writes': writer.batches.unfinished_tasks - queued,
            'queued_versions': sum(batch.version_count for batch in writer.batches.queue),
            'queued_objective_logs': sum(batch.objective_log_count for batch in writer.batches.queue),
            'queued_bytes': sum(len(batch.payload) for batch in writer.batches.queue),
            'queue_capacity': writer.batches.maxsize,
            'queue_container_bytes': sys.getsizeof(writer.batches.queue)}
    with writer.lock:
        counts.update(first_lost_batch=writer.first_lost_batch, failure=writer.failure)
    counts.update(stopping=writer.stopping.is_set(), finished=writer.finished.is_set(),
        disk_bytes=writer.path.stat().st_size if writer.path.exists() else None)
    return counts


def player_state_owners(state):
    """All reference-seat collection owners, including retained knowledge and static content."""
    counts = {name: container(value) for name, value in (
        ('tiles', state.tiles), ('objects', state.objects), ('object_members', state.object_members),
        ('connectors', state.connectors), ('spatial_commit_cursors', state.spatial_commit_cursors),
        ('actors', state.actors), ('spatial_content', state.spatial_content), ('items', state.items),
        ('content', state.content), ('latest_log_batch', state.combat_log_appends),
        ('entity_members', state.entity_members), ('object_contact_members', state.object_contact_members),
        ('effect_members', state.effect_members), ('light_sources', state.light_sources),
        ('remembered_effects', state.remembered_effects),
        ('static.tiles', state.static.tiles), ('static.tile_looks', state.static.tile_looks),
        ('static.residues', state.static.residues), ('static.object_looks', state.static.object_looks),
        ('static.boundary_structures', state.static.boundary_structures),
        ('static.visual_loadouts', state.static.visual_loadouts))}
    if state.senses is not None:
        senses = state.senses
        counts.update((name, container(value)) for name, value in (
            ('senses.entities', senses.entities), ('senses.objects', senses.objects),
            ('senses.sense_modes', senses.sense_modes),
            ('senses.spatial_effects', senses.spatial_effects), ('senses.light_sources', senses.light_sources),
            ('senses.light_source_removals', senses.light_source_removals)))
        counts.update((name, containers(rows)) for name, rows in (
            ('senses.visible_bytes', (p.cells.bits for p in senses.visible)),
            ('senses.seen_bytes', (p.cells.bits for p in senses.seen)),
            ('senses.effective_light_levels', (p.values.values for p in senses.effective_light_levels)),
            ('senses.light_cell_bytes', (p.values.cells.bits for p in senses.effective_light_levels)),
            ('senses.hazardous_cells', (p.values.values for p in senses.hazardous_cells)),
            ('senses.hazard_cell_bytes', (p.values.cells.bits for p in senses.hazardous_cells))))
        counts['senses.planes'] = containers((senses.visible, senses.seen,
            senses.effective_light_levels, senses.hazardous_cells))
    if state.hud_snapshot is not None:
        counts['hud.sheets'] = container(state.hud_snapshot.sheets)
        counts['hud.initiative'] = container(state.hud_snapshot.initiative)
    for name, rows in (
            ('actors.conditions', (actor.conditions for actor in state.actors.values())),
            ('actors.controlled_items', (actor.controlled_items or () for actor in state.actors.values())),
            ('actors.visual_layers', (actor.visual_loadout.layers for actor in state.actors.values())),
            ('items.effects', (item.effects for item in state.items.values())),
            ('remembered_effects.positions', (effect.positions for effect in state.remembered_effects.values()))):
        entries = size = 0
        for row in rows:
            entries += len(row)
            size += sys.getsizeof(row)
        counts[name] = {'entries': entries, 'container_bytes': size}
    return counts


def discovery_owners(session):
    """The current menu and generation counters, including departed-seat residue."""
    cache = session.discovery
    original, compact = cache.original, cache.compact
    live = session.seats.keys() | session.ai_seats.keys()
    return {
        'seat_generations': len(cache.seat_generations),
        'seat_generation_container_bytes': sys.getsizeof(cache.seat_generations),
        'inactive_seat_generations': sum(seat not in live for seat in cache.seat_generations),
        'current_seat': int(cache.seat_id is not None),
        'inactive_current_seat': int(cache.seat_id is not None and cache.seat_id not in live),
        'original_actions': len(original.all_actions) if original is not None else 0,
        'original_targets': sum(len(row.valid_targets) for row in original.all_actions)
            if original is not None else 0,
        'original_owned_actions': len(original._inventory_use_action_sources) + len(original._registered_action_variants)
            if original is not None else 0,
        'original_charge_pools': len(original._item_charge_pools) if original is not None else 0,
        'compact_actions': sum(map(len, (compact.entity_actions, compact.position_actions,
            compact.self_actions, compact.object_actions))) if compact is not None else 0,
        'compact_subjects': len(compact.subjects) if compact is not None else 0,
        'compact_positions': len(compact.positions) if compact is not None else 0,
        'compact_target_sets': len(compact.target_sets) if compact is not None else 0,
        'compact_bindings': sum(map(len, compact.target_sets)) if compact is not None else 0,
        'encoded_bytes': len(cache.compact_json) if cache.compact_json is not None else 0,
        'previews': len(cache.previews),
    }


def owner_census(driver, recording=None):
    """Read scalar diagnostics without retaining native objects or snapshots.

    ``recording`` is an optional host spool. Gallery normally models worker and
    client owners only; the soak also supplies a real delivery spool.
    """
    runtime = driver.runtime
    shared = next(iter(runtime.audiences.values())).session
    capture = next(iter(runtime.audiences.values())).capture
    current, peak = tracemalloc.get_traced_memory()
    seats = {}
    for seat, audience in runtime.audiences.items():
        state = audience.projection
        seats[seat] = {
            'public_versions': container(state.public_versions),
            'public_lineages': container(state.public_lineages),
            'public_cursors': container(state.public_cursors),
            'disclosed_lineages': container(state.disclosed_lineages),
            'disclosed_turns': container(state.disclosed_turns),
            'owned_spatial_effects': container(state.owned_spatial_effects),
            'spatial_content': container(state.static_sent.spatial_content),
            'observed_objects': container(state.observed_objects),
            'actor_births': container(state.static_sent.actor_births),
            'spatial_commit_cursors': container(state.spatial_commit_cursors),
        }
    return {
        'scope': 'Known owner counts and shallow storage, not exclusive retained bytes. '
            'Payloads may be shared by events, registries, folds and clients. '
            'Traced bytes include harness/client state and any supplied host spool. '
            'Tracer overhead is separate; no native snapshots are kept by this census.',
        'traced_live_bytes': current, 'traced_peak_bytes': peak,
        'tracer_overhead_bytes': tracemalloc.get_tracemalloc_memory(),
        'event_shells': event_shells(),
        'event_families': dict(Counter(type(event).__name__ for event in EventQueue._all_events)),
        'queue': {
            'source_cursor': EventQueue.event_cursor(),
            'retained_start': EventQueue.retained_start(),
            'unfinished_lineages': [
                {'lineage': str(identity), 'first_index': index,
                 'last_index': EventQueue.get_event_index(EventQueue._events_by_lineage[identity][-1].uuid),
                 'event_type': EventQueue._events_by_lineage[identity][-1].event_type.value,
                 'phase': EventQueue._events_by_lineage[identity][-1].phase.value,
                 'age_versions': EventQueue.event_cursor() - index}
                for identity, index in EventQueue.unfinished_lineages()],
            'retired_index_entries': retired_index_entries(),
            'events': container(EventQueue._all_events),
            'uuid': container(EventQueue._events_by_uuid),
            'indexes': container(EventQueue._event_indexes_by_uuid),
            'lineage': list_index(EventQueue._events_by_lineage),
            'children': list_index(EventQueue._lineage_children),
            'type': list_index(EventQueue._events_by_type),
            'phase': list_index(EventQueue._events_by_phase),
            'source': list_index(EventQueue._events_by_source),
            'target': list_index(EventQueue._events_by_target),
            'presentations': container(EventQueue._dispatched_presentations),
            'contained_grants': container(EventQueue._contained_grants),
            'handlers': container(EventQueue._event_handlers),
            'handler_order': container(EventQueue._event_handler_order),
            'handler_triggers': list_index(EventQueue._event_handlers_by_trigger),
            'handler_simple_triggers': list_index(EventQueue._event_handlers_by_simple_trigger),
            'handler_sources': list_index(EventQueue._event_handlers_by_source_entity_uuid),
            'spatial_handlers': container(EventQueue._spatial_handlers),
            'spatial_handler_sources': list_index(EventQueue._spatial_handlers_by_source_entity_uuid),
            'handler_positions': container(EventQueue._handler_positions),
            'spatial_handler_positions': {
                'entries': sum(len(positions) for positions in EventQueue._spatial_handlers_by_position.values()),
                'references': sum(len(rows) for positions in EventQueue._spatial_handlers_by_position.values()
                    for rows in positions.values())},
        },
        'registries': {'objects': registry(BaseObject._registry),
            'values': registry(ModifiableValue._registry)},
        'projection_shared': {
            'versions': container(shared.versions), 'lineages': container(shared.lineages),
            'walked': container(shared.walked), 'actors': container(shared.actors),
            'names': container(shared.names), 'loadout_ids': container(shared.loadout_ids),
            'known_hidden': container(shared.known_hidden),
            'condition_origins': container(shared.condition_origins),
            'condition_applications': container(shared.condition_applications),
            'effect_owners': container(shared.effect_owners), 'sheets': container(shared.sheets)},
        'projection_seats': seats,
        'capture': {'cursor': capture.cursor, 'root_of': container(capture.root_of),
            'trees': container(capture.trees), 'pending': container(capture.pending),
            'latest_records': container(capture.latest_records)},
        'ai': {controller.assignment_id: {
            'feedback': container(controller.assignment.feedback),
            **player_state_owners(controller.seat_state())}
            for controller in (*runtime.session.ai_controllers, *runtime.session.orphan_controllers.values())},
        'clients': {seat: player_state_owners(state) for seat, state in driver.clients.states.items()},
        'discovery': discovery_owners(runtime.session),
        'game': {'actors': len(runtime.session.game.entities),
            'active_conditions': sum(len(actor.active_conditions_by_uuid)
                for actor in runtime.session.game.entities.values()),
            'combat_log': container(runtime.session.encounter.combat_log),
            'committed_summon_casts': None if runtime.session.summoning is None
                else container(runtime.session.summoning._committed_casts)},
        'lights': {'active_sources': len(get_map()._light_sources),
            'revisions': len(get_map()._light_source_revisions),
            'native_removals': sum(len(actor.senses.light_source_removals)
                for actor in runtime.session.game.entities.values()),
            'seat_removals': sum(len(senses.light_source_removals)
                for audience in runtime.audiences.values()
                for senses in audience.projection.audience_composition.perception.members.values())},
        'sight_caches': get_map().sight_cache_diagnostics(),
        'host_recording': None if recording is None else {
            seat: {'record_count': spool.record_count,
                'assigned_record_count': spool.assigned_count,
                'assigned_bytes': spool.assigned_bytes,
                'metadata_shallow_bytes': sys.getsizeof(spool) + sys.getsizeof(spool.record_count)
                    + sys.getsizeof(spool.committed_bytes) + sys.getsizeof(spool.assigned_count)
                    + sys.getsizeof(spool.assigned_bytes),
                'disk_bytes': spool.committed_bytes}
            for seat, spool in recording.audiences.items()},
        'host_recording_writer': None if recording is None else {
            'queued_batches': len(recording.pending),
            'outstanding_batches': recording.outstanding_batches,
            'pending_bytes': recording.pending_bytes,
            'queue_container_bytes': sys.getsizeof(recording.pending),
            'writer_active': int(recording.writer is not None and not recording.writer.done()),
            'failure': recording.failure},
        'game_log': log_owner(runtime.game_log),
        'host_archive': {'scope': 'Direct worker harness; no Host or end-game copy task is instantiated.'},
        'harness': {'clients': len(driver.clients.states), 'pending': len(driver.pending),
            'setup_rows': len(driver.setup_rows)},
    }
