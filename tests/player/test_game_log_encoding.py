"""Objective JSON preserves native evidence across encoder implementations.

Input: passive versions, private observation grants, nested logs and legacy records.
Boundary: encode_log_record bytes admitted by the objective log reader schema.
Expected: every recorded value survives, without duplicate keys or stale later batches.
"""

import json
from uuid import uuid4

import pytest

from dnd.core.base_actions import ActionEvent
from dnd.actions import MovementEvent
from dnd.core.combat_log import CombatLogEntry, CombatLogEntryType, EmptyLogData
from dnd.core.condition_types import ConditionCategory
from dnd.core.content.runtime import EffectiveHandlerPresentation, HandlerDispatchOutcome
from dnd.core.effect_types import ApplicationMembership
from dnd.core.events import EventPhase, SensesUpdateHint, SpatialChangeEvent, WindExposureEvent
from dnd.player.event_record import decode_event, encode_event
from dnd.player.game_log import (
    LOG_RECORD, LogBatch, NativeVersion, OperationBoundary, encode_log_record,
)
from dnd.types.actor_facts import ActorFactChange, ConditionFact
from dnd.types.event_facts import SpatialChangeType
from dnd.types.world import WorldEdgeChannel


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        assert key not in result, f'duplicate recorded JSON key: {key}'
        result[key] = value
    return result


def encode_and_read(record):
    payload = encode_log_record(record)
    values = json.loads(payload, object_pairs_hook=unique_object)
    restored = LOG_RECORD.validate_json(payload)
    return values, restored


def comparable_observation_grants(value):
    """Only observation-grant membership is unordered after decoding."""
    if isinstance(value, dict):
        return {name: ({identity: frozenset(observers) for identity, observers in child.items()}
            if name in ('identified_entity_observer_uuids', 'located_entity_observer_uuids',
                        'located_position_observer_uuids') else comparable_observation_grants(child))
            for name, child in value.items()}
    if isinstance(value, list):
        return [comparable_observation_grants(child) for child in value]
    return value


def event_batch(*events):
    versions = tuple(NativeVersion(index=index,
        native_type=f'{type(event).__module__}.{type(event).__qualname__}', event=event)
        for index, event in enumerate(events))
    return LogBatch(batch=0, versions=versions,
        boundary=OperationBoundary(start_cursor=0, end_cursor=len(versions), roots=()))


def test_objective_encoding_preserves_private_evidence_and_record_metadata():
    actor, observer, other, parent = uuid4(), uuid4(), uuid4(), uuid4()
    grants = {str(actor): frozenset((str(observer), str(other)))}
    child = CombatLogEntry(entry_type=CombatLogEntryType.ACTION, source_name='Actor',
        source_uuid=str(actor), compact='child "torch" \\ é\nline', verbose='before',
        detailed='before', data=EmptyLogData(), perceiver_uuids={str(observer)},
        revealed_entity_uuids={str(actor)}, identified_entity_observer_uuids=grants,
        located_entity_observer_uuids={str(actor): frozenset((str(other),))},
        located_position_observer_uuids={'1,2': frozenset((str(observer),))})
    log = child.model_copy(update={'compact': 'parent', 'sub_entries': [child]})
    event = ActionEvent(source_entity_uuid=actor, phase=EventPhase.COMPLETION,
        use_register=False, combat_log=log, identified_entity_observer_uuids=grants,
        located_entity_observer_uuids={str(actor): frozenset((str(observer),))},
        located_position_observer_uuids={'1,2': frozenset((str(other),))})
    event._effective_handler_presentations = (EffectiveHandlerPresentation(
        dispatch_index=2, handler_name='Recorded reaction', behavior_id='reaction.recorded',
        provided_by_id='condition.recorded', origin_root_id=None, source_entity_uuid=actor,
        triggering_event_uuid=event.uuid, triggering_lineage_uuid=event.lineage_uuid,
        emitted_lineage_uuids=(uuid4(),), outcome=HandlerDispatchOutcome.EMITTED_EVENTS),)
    condition = ConditionFact(event_uuid=event.uuid, condition_uuid=uuid4(), name='Blinded',
        category=ConditionCategory.CONDITION, behavior_id='condition.blinded',
        resulting_max_hp=None, resulting_ac=13)
    change = ActorFactChange(owner_uuid=actor, values={'normal_hp': 8})
    version = NativeVersion(index=7, native_type='dnd.core.base_actions.ActionEvent',
        event=event, linked_parent_lineage=parent, condition=condition, actor_change=change,
        condition_semantic='blinded')
    record = LogBatch(batch=3, versions=(version,), boundary=OperationBoundary(
        start_cursor=7, end_cursor=8, roots=(7,), command_number=4, command_seat='party',
        objective_logs=((9, log),), original_logs=((7, log),), original_log_cursors=((7, 9),)))
    values, restored = encode_and_read(record)

    assert set(values) == {'kind', 'batch', 'startup', 'versions', 'boundary'}
    row, = values['versions']
    assert set(row) == {'index', 'native_type', 'event', 'linked_parent_lineage',
                       'condition', 'actor_change', 'condition_semantic', 'coded'}
    assert row['event'] == encode_event(event)
    assert row['linked_parent_lineage'] == str(parent)
    assert row['condition']['condition_uuid'] == str(condition.condition_uuid)
    assert row['actor_change']['values'] == {'normal_hp': 8}
    assert row['event']['effective_handler_presentations'][0]['outcome'] == 'emitted_events'
    assert set(values['boundary']) == {'start_cursor', 'end_cursor', 'roots',
        'command_number', 'command_seat', 'publications', 'seats', 'objective_logs',
        'original_logs', 'original_log_cursors', 'catalog'}
    assert values['boundary']['original_log_cursors'] == [[7, 9]]
    assert values['boundary']['objective_logs'][0][0] == 9
    assert values['boundary']['original_logs'][0][0] == 7
    for logged in (row['event']['combat_log'], values['boundary']['objective_logs'][0][1],
                   values['boundary']['original_logs'][0][1]):
        nested, = logged['sub_entries']
        assert nested['compact'] == child.compact
        assert nested['perceiver_uuids'] == [str(observer)]
        assert nested['revealed_entity_uuids'] == [str(actor)]
        assert set(nested['identified_entity_observer_uuids'][str(actor)]) == {str(observer), str(other)}
        assert nested['located_entity_observer_uuids'] == {str(actor): [str(other)]}
        assert nested['located_position_observer_uuids'] == {'1,2': [str(observer)]}
    assert restored.versions[0].condition == condition
    assert restored.versions[0].actor_change == change
    assert comparable_observation_grants(encode_event(restored.versions[0].event)) == \
        comparable_observation_grants(row['event'])


@pytest.mark.parametrize('family', ['spatial_hint', 'wind'])
def test_objective_encoding_keeps_json_field_serializers(family):
    positions = {(7, 2, 0), (1, 4, 0), (1, 1, 0)}
    if family == 'spatial_hint':
        event = SpatialChangeEvent(source_entity_uuid=uuid4(), use_register=False,
            change_type=SpatialChangeType.TILE_CHANGED, position=(1, 1, 0),
            senses_hint=SensesUpdateHint(light_changed_positions=positions,
                directional_positions=positions, directional_neighbors=positions,
                directional_channels_changed={WorldEdgeChannel.PROPAGATION, WorldEdgeChannel.MOVEMENT}))
    else:
        event = WindExposureEvent(source_entity_uuid=uuid4(), use_register=False,
            positions=positions, wind_speed_mph=20)
    values, restored = encode_and_read(event_batch(event))
    encoded = values['versions'][0]['event']
    assert encoded == encode_event(event)
    if family == 'spatial_hint':
        for name in ('light_changed_positions', 'directional_positions', 'directional_neighbors'):
            assert encoded['senses_hint'][name] == [[1, 1, 0], [1, 4, 0], [7, 2, 0]]
        assert encoded['senses_hint']['directional_channels_changed'] == ['movement', 'propagation']
    else:
        assert encoded['positions'] == [[1, 1, 0], [1, 4, 0], [7, 2, 0]]
    assert encode_event(restored.versions[0].event) == encoded


@pytest.mark.parametrize('legacy_application', [False, True])
def test_objective_encoding_preserves_legacy_omissions_without_inventing_facts(legacy_application):
    owner, application = uuid4(), uuid4()
    current = ActionEvent(source_entity_uuid=uuid4(), phase=EventPhase.COMPLETION,
        use_register=False, parent_lineage=owner,
        application=ApplicationMembership(lineage_uuid=owner, application_id=application, index=2))
    archived = encode_event(current)
    archived.pop('resolution_ref')
    archived.pop('action_economy_spent')
    if legacy_application:
        archived.pop('application')
        archived['application_id'] = str(application)
        archived['application_index'] = 2
    legacy = decode_event(archived)
    values, restored = encode_and_read(event_batch(legacy))
    encoded = values['versions'][0]['event']
    assert encoded == archived
    assert 'resolution_ref' not in encoded and 'action_economy_spent' not in encoded
    assert restored.versions[0].event.application == current.application
    assert encode_event(restored.versions[0].event) == archived


def test_successive_encodes_observe_changed_grants_logs_and_event_children():
    actor, first_observer, next_observer = uuid4(), uuid4(), uuid4()
    child = CombatLogEntry(entry_type=CombatLogEntryType.ACTION, source_name='Actor',
        source_uuid=str(actor), compact='before', verbose='before', detailed='before', data=EmptyLogData())
    log = child.model_copy(update={'sub_entries': [child]})
    event = ActionEvent(source_entity_uuid=actor, use_register=False, combat_log=log,
        identified_entity_observer_uuids={str(actor): frozenset((str(first_observer),))},
        located_entity_observer_uuids={str(actor): frozenset((str(first_observer),))},
        located_position_observer_uuids={'1,2': frozenset((str(first_observer),))})
    batch = event_batch(event, event.model_copy(update={'uuid': uuid4()}))
    before, _ = encode_and_read(batch)
    event.identified_entity_observer_uuids[str(actor)] = frozenset((str(next_observer),))
    event.located_entity_observer_uuids.clear()
    event.located_position_observer_uuids['1,2'] = frozenset((str(next_observer),))
    child.compact = 'after'
    log.sub_entries.append(child.model_copy(update={'compact': 'new child'}))
    child_uuid = uuid4()
    event.children_events.append(child_uuid)
    after, restored = encode_and_read(batch)
    for old, new in zip(before['versions'], after['versions'], strict=True):
        assert old['event']['identified_entity_observer_uuids'] == {str(actor): [str(first_observer)]}
        assert old['event']['combat_log']['sub_entries'][0]['compact'] == 'before'
        assert old['event']['children_events'] == []
        assert new['event']['identified_entity_observer_uuids'] == {str(actor): [str(next_observer)]}
        assert new['event']['located_entity_observer_uuids'] == {}
        assert new['event']['located_position_observer_uuids'] == {'1,2': [str(next_observer)]}
        assert [entry['compact'] for entry in new['event']['combat_log']['sub_entries']] == ['after', 'new child']
        assert new['event']['children_events'] == [str(child_uuid)]
    assert encode_event(restored.versions[0].event) == after['versions'][0]['event']


@pytest.mark.parametrize('malformed', [[], False])
def test_objective_encoding_rejects_malformed_empty_observation_grants(malformed):
    event = ActionEvent(source_entity_uuid=uuid4(), use_register=False)
    batch = event_batch(event)
    # Native assignment is not revalidated; encoding must not silently turn an
    # invalid empty value into a valid empty grant map.
    event.identified_entity_observer_uuids = malformed
    with pytest.raises(ValueError):
        encode_log_record(batch)


def test_objective_encoding_keeps_reference_null_grants_distinct_from_empty_maps():
    event = ActionEvent(source_entity_uuid=uuid4(), use_register=False)
    batch = event_batch(event)
    event.identified_entity_observer_uuids = None
    values = json.loads(encode_log_record(batch), object_pairs_hook=unique_object)
    # Pydantic's existing serializer admits null here. This preserves that byte
    # contract without claiming the native decoder admits a null grant map.
    assert values['versions'][0]['event'] == encode_event(event)
    assert values['versions'][0]['event']['identified_entity_observer_uuids'] is None


def test_cyclic_log_is_an_encoding_failure():
    actor = uuid4()
    log = CombatLogEntry(entry_type=CombatLogEntryType.ACTION, source_name='Actor',
        source_uuid=str(actor), compact='cycle', verbose='cycle', detailed='cycle', data=EmptyLogData())
    log.sub_entries.append(log)
    event = ActionEvent(source_entity_uuid=actor, use_register=False, combat_log=log)
    with pytest.raises(ValueError):
        encode_log_record(event_batch(event))


def test_objective_move_without_stair_legs_round_trips_native_xyz():
    event = MovementEvent(source_entity_uuid=uuid4(), use_register=False,
        start_position=(1,2,2), end_position=(6,2,2), path=[(1,2,2),(6,2,2)])
    _, restored = encode_and_read(event_batch(event))
    movement = restored.versions[0].event
    assert movement.start_position == (1,2,2) and movement.end_position == (6,2,2)
    assert movement.connector_legs == {}
