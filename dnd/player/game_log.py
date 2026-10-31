"""Detached objective game records and their streaming on-disk format.

The game loop prepares passive values and encodes them before play resumes.
A server-owned thread compresses and writes the frozen bytes.
Replay reads these records without registering or executing native objects.
"""

from collections.abc import Iterator, Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path
import struct
from typing import Annotated, BinaryIO, Literal
from uuid import UUID
import zlib

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, TypeAdapter, model_validator

from dnd.actions import AttackEvent, ShoveEvent, SpellEvent
from dnd.actor_projection import actor_fact_owner
from dnd.analytics.models import EntitySnapshotV1, GameSummaryEvidenceV1
from dnd.core.base_actions import ActionEvent, BaseCost
from dnd.core.base_conditions import ConditionApplicationEvent, ConditionRemovalEvent
from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.combat_log import CombatLogEntry
from dnd.core.events import (D20Event, D20RollResultEvent, DiceRollResultEvent, DamageAppliedEvent, DamageRollResultEvent,
    Event, EventPhase, EventQueue, SpellDamageRollResultEvent,
    TakeDamageEvent)
from dnd.origins.dragonborn import DragonbornBreathWeaponEvent
from dnd.player.audience import PlayerAudience
from dnd.player.capture import _condition_fact
from dnd.player.compatibility import recorded_combat_log
from dnd.player.content import UIContentManifest
from dnd.player.event_record import (EVENT_MODELS, EventJSONFragments, RecordedEvent,
    encode_event_json, encode_recorded_log, encode_recorded_log_json)
from dnd.types.actor_facts import ActorFactChange, ConditionFact


MAGIC = b'DNDGAME\x01'
MAX_LOG_FRAME_BYTES = 256 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class EventDetachment:
    """The passive shape and native expression fields replaced before handoff."""

    model: type[Event]
    clear: tuple[str, ...] = ()
    empty: tuple[str, ...] = ()
    scalar_dc: bool = False
    empty_context: bool = False
    damage_shape: Literal['packets', 'single'] | None = None
    plain_costs: bool = False
    condition_semantic: bool = False


# One entry per supported recording schema. These are field rules, not a
# registry scan or a fallback that treats an unknown native class as supported.
EVENT_DETACHMENT = {wire: EventDetachment(model,
    empty_context=issubclass(model, DiceRollResultEvent),
    damage_shape=('packets' if issubclass(model, DamageRollResultEvent)
        else 'single' if issubclass(model, SpellDamageRollResultEvent) else None),
    plain_costs=issubclass(model, ActionEvent)) for wire, model in EVENT_MODELS.items()}
for _wire, _model in EVENT_MODELS.items():
    if issubclass(_model, D20Event):
        EVENT_DETACHMENT[_wire] = replace(EVENT_DETACHMENT[_wire], clear=('dice', 'bonus'), scalar_dc=True)
    elif issubclass(_model, D20RollResultEvent):
        EVENT_DETACHMENT[_wire] = replace(EVENT_DETACHMENT[_wire], clear=('bonus',))
for _model, _clear, _empty in (
    (AttackEvent, ('attack_bonus', 'ac', 'damages'), ('additional_damages',)),
    (SpellEvent, ('attack_bonus', 'ac', 'damages'), ()),
    (TakeDamageEvent, (), ('damages',)),
    (DamageAppliedEvent, (), ('damages',)),
    (DragonbornBreathWeaponEvent, (), ('damages',)),
    (ShoveEvent, ('shover_athletics',), ()),
):
    _wire = f'{_model.__module__}.{_model.__qualname__}'
    EVENT_DETACHMENT[_wire] = replace(EVENT_DETACHMENT[_wire], clear=_clear, empty=_empty)
for _model in (ConditionApplicationEvent, ConditionRemovalEvent):
    EVENT_DETACHMENT[f'{_model.__module__}.{_model.__qualname__}'] = EventDetachment(Event, condition_semantic=True)
NATIVE_WIRE_TYPES = {model: wire for wire, model in EVENT_MODELS.items()}

def decode_objective_log(value):
    return value if isinstance(value, CombatLogEntry) else recorded_combat_log(value)


ObjectiveLog = Annotated[CombatLogEntry, BeforeValidator(decode_objective_log),
                         PlainSerializer(encode_recorded_log, return_type=dict)]


class SeatRecord(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    seat_id: str
    audience: PlayerAudience
    ai: bool


class SeatCursor(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    seat_id: str
    sequence: int
    source_cursor: int


class NativeVersion(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    index: int
    native_type: str
    event: RecordedEvent
    linked_parent_lineage: UUID | None = None
    condition: ConditionFact | None = None
    actor_change: ActorFactChange | None = None
    condition_semantic: str | None = None
    coded: bool = True


class OperationBoundary(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    start_cursor: int
    end_cursor: int
    roots: tuple[int, ...]
    command_number: int | None = None
    command_seat: str | None = None
    publications: tuple[SeatCursor, ...] = ()
    seats: tuple[SeatRecord, ...] = ()
    objective_logs: tuple[tuple[int, ObjectiveLog], ...] = ()
    original_logs: tuple[tuple[int, ObjectiveLog], ...] = ()
    original_log_cursors: tuple[tuple[int, int], ...] = ()
    catalog: UIContentManifest | None = None


class LogHeader(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    kind: Literal['header'] = 'header'
    schema_version: Literal[4] = 4
    game_id: str
    game_epoch: UUID
    encounter_uuid: UUID
    generation: UUID
    code_commit: str
    battlefield_id: str
    catalog: UIContentManifest
    seats: tuple[SeatRecord, ...]
    initial_entities: tuple[EntitySnapshotV1, ...]

    @model_validator(mode='before')
    @classmethod
    def require_current_log_version(cls, value):
        # Older logs lack XYZ supports or the intercepted missile contact band, or repeat an area's anchor Z.
        # Model instances are already admitted; ordinary construction may omit
        # the version and use this schema's default.
        if isinstance(value, Mapping) and value.get('schema_version', 4) != 4:
            revision = value.get('code_commit', 'the recorded code_commit')
            raise ValueError(f'Unsupported objective log schema {value["schema_version"]}; '
                             f'expected 4 (Z read from positions). Replay with code revision {revision} '
                             'and its matching dependencies.')
        return value


class LogBatch(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    kind: Literal['batch'] = 'batch'
    batch: int
    startup: bool = False
    versions: tuple[NativeVersion, ...]
    boundary: OperationBoundary


class LogGap(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    kind: Literal['gap'] = 'gap'
    first_lost_batch: int
    reason: str


class LogEnd(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    kind: Literal['end'] = 'end'
    final_cursor: int
    complete: bool
    first_lost_batch: int | None = None
    final_entities: tuple[EntitySnapshotV1, ...]
    evidence: GameSummaryEvidenceV1


LogRecord = Annotated[LogHeader | LogBatch | LogGap | LogEnd, Field(discriminator='kind')]
LOG_RECORD = TypeAdapter(LogRecord)


def prepare_version(index: int, event: Event, *, actor_change: ActorFactChange | None = None) -> NativeVersion:
    """Normalize executable fields while borrowing passive native containers.

    The result is valid only until the next native mutation. Encode it
    synchronously before play resumes; retaining callers use detach_version.
    """
    native_type = NATIVE_WIRE_TYPES.get(type(event), f'{type(event).__module__}.{type(event).__qualname__}')
    rule = EVENT_DETACHMENT.get(native_type)
    coded = rule is not None
    if rule is None:
        rule = EventDetachment(Event)
    updates = {'use_register': False, 'context': None}
    updates.update((name, None) for name in rule.clear)
    updates.update((name, []) for name in rule.empty)
    if rule.scalar_dc:
        updates['dc'] = event.get_dc()
    if rule.empty_context:
        updates['context'] = {}
    if rule.damage_shape == 'packets':
        updates['damage_packets'] = [packet.model_copy(update={'damage': packet.damage.model_copy(update={
            'use_register': False, 'context': None, 'damage_bonus': None})}) for packet in event.damage_packets]
    elif rule.damage_shape == 'single':
        updates['damage'] = event.damage.model_copy(update={
            'use_register': False, 'context': None, 'damage_bonus': None})
    if rule.plain_costs:
        updates['costs'] = [BaseCost.model_validate({name: cost.__dict__[name]
            for name in BaseCost.model_fields}) for cost in event.costs]
    if rule.model is type(event):
        body = event.model_copy(update=updates)
    else:
        fields = rule.model.model_fields
        body = rule.model.model_validate({name: value for name, value in event.__dict__.items()
            if name in fields} | updates, context=PASSIVE_EVENT_REPLAY)
    body._effective_handler_presentations = event.effective_handler_presentations
    condition = _condition_fact(event)
    semantic = event.condition.get_semantic_key() if rule.condition_semantic else None
    parent_index = EventQueue.get_event_index(event.parent_event)
    linked_parent = (EventQueue.get_event_by_uuid(event.parent_event).lineage_uuid
        if parent_index is not None and parent_index < index else None)
    return NativeVersion(index=index, native_type=native_type, event=body,
        linked_parent_lineage=linked_parent, condition=condition, actor_change=actor_change,
        condition_semantic=semantic, coded=coded)


def prepare_interval(start_cursor: int, end_cursor: int,
                     recorded_changes: Mapping[UUID, ActorFactChange | None]) -> tuple[NativeVersion, ...]:
    """Borrow normalized versions for synchronous encoding before any native mutation."""
    versions = []
    for index, event in EventQueue.iter_events_since(start_cursor):
        if index >= end_cursor:
            break
        change = recorded_changes.get(event.uuid)
        if (event.phase is EventPhase.COMPLETION and not event.canceled
                and actor_fact_owner(event) is not None and change is None):
            raise ValueError(f'Objective event {event.uuid} lacks its capture-owned actor change')
        versions.append(prepare_version(index, event, actor_change=change))
    return tuple(versions)


def detach_version(index: int, event: Event, *, actor_change: ActorFactChange | None = None,
                   copies: dict[int, object] | None = None) -> NativeVersion:
    """Take an independent snapshot for a caller that retains the prepared values."""
    return deepcopy(prepare_version(index, event, actor_change=actor_change), copies)


def detach_interval(start_cursor: int, end_cursor: int,
                    recorded_changes: Mapping[UUID, ActorFactChange | None], *,
                    copies: dict[int, object] | None = None) -> tuple[NativeVersion, ...]:
    """Snapshot an interval, sharing copied subtrees only within this handoff."""
    return deepcopy(prepare_interval(start_cursor, end_cursor, recorded_changes), copies)


def encode_log_record(record: LogRecord) -> bytes:
    """Freeze borrowed values with one final batch join and fragments owned by this call."""
    if not isinstance(record, LogBatch):
        return record.model_dump_json().encode('utf-8')
    fragments = EventJSONFragments()
    try:
        body = record.model_dump_json(exclude={'versions', 'boundary'}).encode('utf-8')
        pieces = [body[:-1], b',"versions":[']
        separator = b''
        for version in record.versions:
            metadata = version.model_dump_json(exclude={'event'}).encode('utf-8')
            pieces.extend((separator, metadata[:-1], b',"event":',
                encode_event_json(version.event, fragments), b'}'))
            separator = b','
        boundary = record.boundary
        metadata = boundary.model_dump_json(exclude={'objective_logs', 'original_logs'}).encode('utf-8')
        pieces.extend((b'],"boundary":', metadata[:-1]))
        for field, rows in ((b',"objective_logs":[', boundary.objective_logs),
                            (b',"original_logs":[', boundary.original_logs)):
            pieces.append(field)
            separator = b''
            for index, entry in rows:
                pieces.extend((separator, b'[', str(index).encode('ascii'), b',',
                    encode_recorded_log_json(entry, fragments), b']'))
                separator = b','
            pieces.append(b']')
        pieces.append(b'}}')
        return b''.join(pieces)
    except RecursionError as exc:
        # Keep malformed recursive logs in the writer's encoding-failure path.
        raise ValueError('Recursive objective log data') from exc


def write_log_bytes(destination: BinaryIO, payload: bytes) -> None:
    """Compress and frame already encoded bytes without consulting native state."""
    payload = zlib.compress(payload, level=1)
    if len(payload) > MAX_LOG_FRAME_BYTES:
        raise ValueError('Game log batch exceeds its framing limit')
    destination.write(struct.pack('!I', len(payload)))
    destination.write(payload)
    destination.flush()


def write_log_record(destination: BinaryIO, record: LogRecord) -> None:
    """Encode and write one record synchronously, including replay fixture edits."""
    write_log_bytes(destination, encode_log_record(record))


def read_game_log(path: Path) -> Iterator[LogRecord]:
    """Read forward; a missing end or a torn final frame is never a complete log."""
    batch = -1
    with path.open('rb') as source:
        if source.read(len(MAGIC)) != MAGIC:
            raise ValueError('Unsupported game log header')
        while prefix := source.read(4):
            if len(prefix) != 4:
                yield LogGap(first_lost_batch=batch + 1, reason='truncated_frame')
                return
            length, = struct.unpack('!I', prefix)
            if length > MAX_LOG_FRAME_BYTES:
                raise ValueError('Game log frame exceeds its framing limit')
            payload = source.read(length)
            if len(payload) != length:
                yield LogGap(first_lost_batch=batch + 1, reason='truncated_frame')
                return
            record = LOG_RECORD.validate_json(zlib.decompress(payload))
            if isinstance(record, LogBatch):
                batch = record.batch
            yield record
