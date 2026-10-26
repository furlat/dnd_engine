"""Scalar counts of known owners at an operation boundary; no heap is retained.

This diagnostic deliberately reads concrete owner fields. Counts and shallow
sizes overlap; they must not be summed into a retained-memory estimate.
"""

from collections import Counter
import sys
import tracemalloc

from dnd.core.base_object import BaseObject
from dnd.core.dice import Dice, DiceRoll
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.core.values import ModifiableValue


def container(value):
    return {'entries': len(value), 'container_bytes': sys.getsizeof(value)}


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
            'handlers': container(EventQueue._event_handlers),
            'spatial_handlers': container(EventQueue._spatial_handlers),
        },
        'registries': {'objects': registry(BaseObject._registry),
            'values': registry(ModifiableValue._registry),
            'dice': registry(Dice._registry), 'rolls': registry(DiceRoll._registry)},
        'projection_shared': {
            'versions': container(shared.versions), 'lineages': container(shared.lineages),
            'walked': container(shared.walked), 'actors': container(shared.actors),
            'names': container(shared.names), 'loadout_ids': container(shared.loadout_ids),
            'known_hidden': container(shared.known_hidden)},
        'projection_seats': seats,
        'capture': {'cursor': capture.cursor, 'root_of': container(capture.root_of),
            'trees': container(capture.trees), 'pending': container(capture.pending)},
        'ai': {str(key): {'source_cursor': knowledge.source_cursor,
            'open_events': container(knowledge.open_events),
            'actors': container(knowledge.actors), 'senses': container(knowledge.senses),
            'known_entities': container(knowledge.known_entities),
            'known_objects': container(knowledge.known_objects),
            'known_tiles': container(knowledge.known_tiles)}
            for key, knowledge in runtime.session.ai_knowledge.knowledge.items()},
        'game': {'actors': len(runtime.session.game.entities),
            'active_conditions': sum(len(actor.active_conditions_by_uuid)
                for actor in runtime.session.game.entities.values()),
            'combat_log': container(runtime.session.encounter.combat_log),
            'births': container(runtime.session.births),
            'committed_summon_casts': None if runtime.session.summoning is None
                else container(runtime.session.summoning._committed_casts)},
        'lights': {'active_sources': len(get_map()._light_sources),
            'revisions': len(get_map()._light_source_revisions),
            'native_removals': sum(len(actor.senses.light_source_removals)
                for actor in runtime.session.game.entities.values()),
            'seat_removals': sum(len(senses.light_source_removals)
                for audience in runtime.audiences.values()
                for senses in audience.projection.audience_composition.perception.members.values()),
            'ai_removals': sum(len(senses.light_source_removals)
                for knowledge in runtime.session.ai_knowledge.knowledge.values()
                for senses in knowledge.senses.values())},
        'host_recording': None if recording is None else {
            seat: {**container(spool.offsets),
                'offset_tuple_bytes': sum(sys.getsizeof(row) for row in spool.offsets),
                'disk_bytes': spool.committed_bytes}
            for seat, spool in recording.audiences.items()},
        'harness': {'clients': len(driver.clients.states), 'pending': len(driver.pending),
            'setup_rows': len(driver.setup_rows),
            'client_log_appends': {seat: container(state.combat_log_appends)
                for seat, state in driver.clients.states.items()}},
    }
