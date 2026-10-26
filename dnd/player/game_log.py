"""Detached objective game records and their streaming on-disk format.

The game loop detaches values. A server-owned thread encodes and writes them.
Replay reads these records without registering or executing native objects.
"""

from collections.abc import Iterator, Mapping
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Annotated, BinaryIO, Literal
from uuid import UUID
import zlib

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, TypeAdapter

from dnd.actions import AttackEvent, ShoveEvent, SpellEvent
from dnd.actor_projection import actor_fact_owner
from dnd.analytics.models import EntitySnapshotV1, GameSummaryEvidenceV1
from dnd.core.base_actions import ActionEvent, BaseCost
from dnd.core.base_conditions import ConditionApplicationEvent, ConditionRemovalEvent
from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.combat_log import CombatLogEntry
from dnd.core.events import (D20Event, D20RollResultEvent, DiceRollResultEvent, DamageAppliedEvent, DamageRollResultEvent,
    Event, EventPhase, EventQueue, SpellDamageRollResultEvent,
    TakeDamageEvent, TraversalConnectorChangeEvent)
from dnd.origins.dragonborn import DragonbornBreathWeaponEvent
from dnd.player.audience import PlayerAudience
from dnd.player.capture import _condition_fact
from dnd.player.compatibility import recorded_combat_log
from dnd.player.content import UIContentManifest
from dnd.player.event_record import EVENT_MODELS, RecordedEvent, encode_recorded_log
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


# One entry per supported recording schema. These are field rules, not a
# registry scan or a fallback that treats an unknown native class as supported.
EVENT_DETACHMENT = {wire: EventDetachment(model) for wire, model in EVENT_MODELS.items()}
for _wire, _model in EVENT_MODELS.items():
    if issubclass(_model, D20Event):
        EVENT_DETACHMENT[_wire] = EventDetachment(_model, ('dice', 'bonus'), scalar_dc=True)
    elif issubclass(_model, D20RollResultEvent):
        EVENT_DETACHMENT[_wire] = EventDetachment(_model, ('bonus',))
for _model, _clear, _empty in (
    (AttackEvent, ('attack_bonus', 'ac', 'damages'), ('additional_damages',)),
    (SpellEvent, ('attack_bonus', 'ac', 'damages'), ()),
    (TakeDamageEvent, (), ('damages',)),
    (DamageAppliedEvent, (), ('damages',)),
    (DragonbornBreathWeaponEvent, (), ('damages',)),
    (ShoveEvent, ('shover_athletics',), ()),
    (TraversalConnectorChangeEvent, ('old_connector', 'new_connector'), ()),
):
    EVENT_DETACHMENT[f'{_model.__module__}.{_model.__qualname__}'] = EventDetachment(_model, _clear, _empty)
for _model in (ConditionApplicationEvent, ConditionRemovalEvent):
    EVENT_DETACHMENT[f'{_model.__module__}.{_model.__qualname__}'] = EventDetachment(Event)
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
    schema_version: Literal[1] = 1
    game_id: str
    game_epoch: UUID
    encounter_uuid: UUID
    generation: UUID
    code_commit: str
    battlefield_id: str
    catalog: UIContentManifest
    seats: tuple[SeatRecord, ...]
    initial_entities: tuple[EntitySnapshotV1, ...]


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


def detach_version(index: int, event: Event, *, actor_change: ActorFactChange | None = None,
                   copies: dict[int, object] | None = None) -> NativeVersion:
    """Read native expression values once, preserving no executable owner graph."""
    native_type = NATIVE_WIRE_TYPES.get(type(event), f'{type(event).__module__}.{type(event).__qualname__}')
    rule = EVENT_DETACHMENT.get(native_type)
    coded = rule is not None
    if rule is None:
        rule = EventDetachment(Event)
    updates = {'use_register': False, 'context': None,
        'children_events': list(event.children_events),
        'lineage_children_events': list(event.lineage_children_events),
        'children_lineages': list(event.children_lineages)}
    updates.update((name, None) for name in rule.clear)
    updates.update((name, []) for name in rule.empty)
    if rule.scalar_dc:
        updates['dc'] = event.get_dc()
    if isinstance(event, DiceRollResultEvent):
        updates['context'] = {}
    if isinstance(event, DamageRollResultEvent):
        updates['damage_packets'] = [packet.model_copy(update={'damage': packet.damage.model_copy(update={
            'use_register': False, 'context': None, 'damage_bonus': None})}) for packet in event.damage_packets]
    if isinstance(event, SpellDamageRollResultEvent):
        updates['damage'] = event.damage.model_copy(update={
            'use_register': False, 'context': None, 'damage_bonus': None})
    if isinstance(event, ActionEvent):
        updates['costs'] = [BaseCost.model_validate({name: cost.__dict__[name]
            for name in BaseCost.model_fields}) for cost in event.costs]
    if rule.model is type(event):
        body = event.model_copy(update=updates)
    else:
        body = rule.model.model_validate({name: value for name, value in event.__dict__.items()
            if name in rule.model.model_fields} | updates, context=PASSIVE_EVENT_REPLAY)
    body._effective_handler_presentations = event.effective_handler_presentations
    condition = _condition_fact(event)
    semantic = (event.condition.get_semantic_key()
        if isinstance(event, (ConditionApplicationEvent, ConditionRemovalEvent)) else None)
    parent_index = EventQueue.get_event_index(event.parent_event)
    linked_parent = (EventQueue.get_event_by_uuid(event.parent_event).lineage_uuid
        if parent_index is not None and parent_index < index else None)
    # Only this detached value crosses threads. Native containers and log entries
    # may still be extended later in their operation; none are shared with it.
    return NativeVersion(index=index, native_type=native_type, event=deepcopy(body, copies),
        linked_parent_lineage=linked_parent,
        condition=deepcopy(condition, copies), actor_change=deepcopy(actor_change, copies),
        condition_semantic=semantic, coded=coded)


def detach_interval(start_cursor: int, end_cursor: int,
                    recorded_changes: Mapping[UUID, ActorFactChange | None], *,
                    copies: dict[int, object] | None = None) -> tuple[NativeVersion, ...]:
    # Versions of an operation share immutable snapshots and log subtrees. Copy
    # each owner once within this handoff, without retaining a cross-batch cache.
    copies = {} if copies is None else copies
    versions = []
    for index, event in EventQueue.iter_events_since(start_cursor):
        if index >= end_cursor:
            break
        change = recorded_changes.get(event.uuid)
        if (event.phase is EventPhase.COMPLETION and not event.canceled
                and actor_fact_owner(event) is not None and change is None):
            raise ValueError(f'Objective event {event.uuid} lacks its capture-owned actor change')
        versions.append(detach_version(index, event, actor_change=change, copies=copies))
    return tuple(versions)


def write_log_record(destination: BinaryIO, record: LogRecord) -> None:
    """Called only by the writer; JSON and compression stay off the game loop."""
    payload = zlib.compress(LOG_RECORD.dump_json(record), level=1)
    if len(payload) > MAX_LOG_FRAME_BYTES:
        raise ValueError('Game log batch exceeds its framing limit')
    destination.write(struct.pack('!I', len(payload)))
    destination.write(payload)
    destination.flush()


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
