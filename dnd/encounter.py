"""Turn-based encounter management.

An encounter owns initiative order, round and turn boundaries, controller
coordination, combat-log capture, and end-of-combat detection.
"""

from typing import Any, FrozenSet, Optional, Dict, List, ClassVar, Set, Tuple, Callable

__all__ = [
    "EncounterState",
    "TurnState",
    "AdvanceResult",
    "Encounter",
]
from uuid import UUID
from datetime import UTC, datetime
from pydantic import Field, PrivateAttr, computed_field
from enum import Enum
from dataclasses import dataclass, field
from contextlib import contextmanager
from collections.abc import Iterable, Iterator
import logging

from dnd.types.position import WorldPosition
from dnd.core.base_object import BaseObject
from dnd.core.condition_types import ConditionRemovalTrigger
from dnd.core.dice import Dice, RollType
from dnd.core.values import ValueRead, read_value, parts
from dnd.types.event_facts import GroupEntryKind
from dnd.core.events import (
    Event, EventPhase, EventQueue, ControllerAssignmentChangedEvent,
    EncounterStartEvent, EncounterEndEvent, InitiativeOrderChangedEvent,
    RoundStartEvent, RoundEndEvent,
    TurnStartEvent, TurnEndEvent,
    DeathEvent,
)
from dnd.core.combat_log import CombatLogEntry, CombatLogEntryType
from dnd.core.gridmap import get_map
from dnd.core.navigation import NO_CELLS_LAYER, NO_SIDES_LAYER
from dnd.core.life_types import LifeState, LifeStateChangeReason
from dnd.subjective_combat_log import project_combat_log
from dnd.entity import Entity
from dnd.blocks.sensory import published_senses, spatial_senses_system
from dnd.spatial.area_conditions import SpatialCondition
from dnd.controller import (
    Controller,
    ControllerExecutionMode,
    ControllerStepResult,
    TurnContext,
)
from dnd.actions_functional import execute_by_index

logger = logging.getLogger(__name__)


def _scan_logs_for_reveals(logs: List[CombatLogEntry], revealed: Set[str]) -> None:
    """Recursively scan condition-owned perceivability removals."""
    for log in logs:
        if log.entry_type == CombatLogEntryType.CONDITION_REMOVED:
            if log.data.kind == "condition_removed" and log.data.reveals_target and log.target_uuid:
                target = Entity.get(UUID(log.target_uuid))
                if target and not target.stealth_dc and not target.is_invisible:
                    revealed.add(log.target_uuid)
        _scan_logs_for_reveals(log.sub_entries, revealed)


def _compute_revealed_entities(event: Event, child_logs: List[CombatLogEntry]) -> Set[str]:
    """Return entities revealed during an event chain.

    The scan checks condition-removal combat-log entries and then verifies the
    current entity state, so an entity is only marked revealed when it is no
    longer hidden or invisible after the event chain resolves.
    """
    revealed: Set[str] = set()
    _scan_logs_for_reveals(child_logs, revealed)
    return revealed


_ID_STRINGS: Dict[UUID, str] = {}
"""Owned by the Encounter system, whose event computers are this module's functions: one string per
entity id (observers and participants), so event-time grants and log perceivers share their
strings instead of stringifying an id per version. Cleared whenever the encounter installs or
removes its computers; bounded by the encounter's entities. A pure UUID-to-text table. The
SpatialSensesSystem keeps the same text for its registered observers (`_id_texts`), for the identity
grants it builds."""


def _id_string(identity: UUID) -> str:
    text = _ID_STRINGS.get(identity)
    if text is None:
        text = _ID_STRINGS[identity] = str(identity)
    return text


Located = Tuple[Tuple[UUID, Optional[WorldPosition]], ...]


@dataclass
class _IdentityCarry:
    """Owned by the Encounter system with `_ID_STRINGS`: per lineage, the participants and positions
    its last stored version's identity grants were computed at, and those grants, all read at one
    identity epoch (`SpatialSensesSystem.identity_epoch`). Cleared whenever the epoch differs from the one
    held (it advances with every identity-grant clear; a reset, or the content loader's rollback of the
    senses system, can set it back) and when the encounter installs or removes its computers; bounded by
    the lineages stored between two epochs. An entry is only used for a version whose carried grants
    are the entry's own mapping. `lineages` holds frozen rows: the located participants and the grants
    mapping the version stored (never edited)."""

    epoch: int = -1
    lineages: Dict[UUID, Tuple[Located, Dict[str, FrozenSet[str]]]] = field(default_factory=dict)


_IDENTITY_CARRY = _IdentityCarry()


def _clear_identity_carry() -> None:
    _IDENTITY_CARRY.epoch = -1
    _IDENTITY_CARRY.lineages.clear()


def _compute_perceivers(event: Event) -> Set[str]:
    """Return observer UUIDs that should receive an event log (a fresh set of shared id strings)."""
    grid = get_map()

    positions: Set[WorldPosition] = event.get_affected_positions()

    participant_uuids = event.get_participant_entity_uuids()
    for uuid in participant_uuids:
        if uuid:
            pos = grid.get_entity_position(uuid)
            if pos:
                positions.add(pos)

    perceivers = spatial_senses_system.observers_granted(positions)
    perceivers.update(uuid for uuid in participant_uuids if uuid)
    return {_id_string(uuid) for uuid in perceivers}


def _compute_identified_entity_observers(
    event: Event, previous: Dict[str, FrozenSet[str]],
) -> Dict[str, FrozenSet[str]]:
    """Capture which observers identify each entity participating in an event.

    A participant identifies itself; an observer subscribed to its cell
    identifies it when the participant is among that observer's contacts.
    `previous` is the grants mapping the version carries from its predecessor:
    the grants are computed for each version (unless the carry below holds), and
    when every participant's grant is unchanged the carried mapping is returned
    itself (grants are shared frozen values), so versions share one mapping while
    it holds.

    A version whose predecessor's grants are `previous` and were computed at the same
    identity epoch, for the same participants at the same positions, reads the same
    identity grants (they change only when the epoch advances): it carries `previous`
    without reading them again (`_IDENTITY_CARRY`).
    """
    grid = get_map()
    participant_uuids = {
        entity_uuid
        for entity_uuid in event.get_participant_entity_uuids()
        if Entity.get(entity_uuid) is not None
    }
    located: Located = tuple((participant_uuid, grid.get_entity_position(participant_uuid))
                             for participant_uuid in participant_uuids)
    carry = _IDENTITY_CARRY
    if carry.epoch != spatial_senses_system.identity_epoch:
        carry.lineages.clear()
        carry.epoch = spatial_senses_system.identity_epoch
    held = carry.lineages.get(event.lineage_uuid)
    if held is not None and held[1] is previous and held[0] == located:
        return previous
    rows: List[Tuple[str, FrozenSet[str]]] = []
    for participant_uuid, position in located:
        key = _id_string(participant_uuid)
        rows.append((key, frozenset((key,)) if position is None
            else spatial_senses_system.identifying_observers(participant_uuid, position)))
    if len(rows) == len(previous) and all(
            held_key == key and (held_grants is observers or held_grants == observers)
            for (held_key, held_grants), (key, observers) in zip(previous.items(), rows)):
        grants = previous
    else:
        grants = dict(rows)
    carry.lineages[event.lineage_uuid] = (located, grants)
    return grants


@contextmanager
def setup_identity_grants() -> Iterator[None]:
    """Event identity and location grants for setup applied before any encounter starts.

    `start_encounter` installs the grants for the encounter's lifetime. Roster setup
    (starting damage and conditions) runs earlier, after deployment, while observers
    already hold their contacts: its facts are granted by the same rule.
    """
    if Encounter.get_active() is not None:
        raise ValueError("an active encounter already grants its events")
    EventQueue.set_identified_entity_observer_computer(_compute_identified_entity_observers)
    try:
        yield
    finally:
        EventQueue.set_identified_entity_observer_computer(None)


class EncounterState(str, Enum):
    """Current state of the encounter."""
    NOT_STARTED = "not_started"
    ACTIVE = "active"
    PAUSED = "paused"
    ENDED = "ended"


class TurnState(str, Enum):
    """Current state of a turn."""
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    ENDED = "ended"


class AdvanceResult(BaseObject):
    """Result of advancing automated turns until external input is needed.

    Attributes:
        status: Result status for the advancement attempt.
        entity_uuid: UUID of the entity waiting for input, when applicable.
        entity_name: Name of the entity waiting for input, when applicable.
        round_number: Current encounter round number.
        turn_index: Current initiative-order index.
        log_start_index: Combat-log index before automated turns ran.
        use_register: Transient advancement result; register only when explicitly requested.
    """

    use_register: bool = Field(default=False,
        description="Transient advancement result; register only when explicitly requested.")

    status: str = Field(description="Result status for the advancement attempt.")
    entity_uuid: Optional[UUID] = Field(
        default=None,
        description="UUID of the entity waiting for input, when applicable.",
    )
    entity_name: Optional[str] = Field(
        default=None,
        description="Name of the entity waiting for input, when applicable.",
    )
    round_number: int = Field(default=0, description="Current encounter round number.")
    turn_index: int = Field(default=0, description="Current initiative-order index.")
    log_start_index: int = Field(
        default=0,
        description="Combat-log index before automated turns ran.",
    )


class CombatantState(BaseObject):
    """Per-entity state within an encounter.

    Attributes:
        entity_uuid: UUID of the entity in the encounter.
        joined_after_uuid: Existing combatant anchoring a newly joined creature, when any.
        controller_uuid: UUID of the controller assigned to the entity.
        external_owner_uuid: Actual caster whose external controller this summon borrows, if any.
        initiative_roll: Natural d20 result used for initiative.
        initiative_bonus: Modifier added to the initiative roll.
        initiative_total: Final initiative total.
        has_acted_this_round: Whether the entity has taken this round's turn.
        turn_count: Number of turns this entity has taken in the encounter.
        has_started_turn: Whether this combatant's first encounter turn has begun.
        surprised: Whether the entity is surprised during round one.
        delaying: Whether the entity is currently delaying.
        is_dead: Computed view of the entity's authoritative life state.
    """

    entity_uuid: UUID = Field(description="UUID of the entity in the encounter.")
    joined_after_uuid: UUID | None = Field(default=None,
        description="Existing combatant anchoring this creature's insertion, when any.")
    controller_uuid: UUID | None = Field(description="UUID of the controller assigned to the entity.")
    external_owner_uuid: UUID | None = Field(default=None,
        description="Actual caster whose external controller this summon borrows; ordinary party assignments have none.")
    initiative_roll: int = Field(default=0, description="Natural d20 result used for initiative.")
    initiative_bonus: int = Field(default=0, description="Modifier added to the initiative roll.")
    initiative_total: int = Field(default=0, description="Final initiative total.")
    has_acted_this_round: bool = Field(
        default=False,
        description="Whether the entity has taken this round's turn.",
    )
    turn_count: int = Field(
        default=0,
        description="Number of turns this entity has taken in the encounter.",
    )
    has_started_turn: bool = Field(default=False, description="Whether this combatant has started its first encounter turn.")
    surprised: bool = Field(default=False, description="Whether the entity is surprised during round one.")
    delaying: bool = Field(default=False, description="Whether the entity is currently delaying.")

    @property
    def entity(self) -> Optional[Entity]:
        """Get the entity for this combatant."""
        return Entity.get(self.entity_uuid)

    @property
    def controller(self) -> Optional[Controller]:
        """Get the controller for this combatant."""
        return Controller.get(self.controller_uuid) if self.controller_uuid is not None else None

    @computed_field
    @property
    def is_dead(self) -> bool:
        """Return whether the entity's authoritative life state is DEAD."""
        entity = self.entity
        return entity is None or entity.health.life_state is LifeState.DEAD

    @property
    def is_alive(self) -> bool:
        """Check if combatant is alive (not dead and has HP > 0)."""
        entity = self.entity
        if entity is None:
            return False
        return entity.is_encounter_alive


def conscious_factions(combatants: Iterable[CombatantState]) -> set[str]:
    """Factions still able to fight; conscious action denial does not defeat them."""
    factions = set()
    for combatant in combatants:
        entity = combatant.entity
        if entity is not None and entity.health.life_state is LifeState.ALIVE and not any(
            condition.denies_consciousness and condition.contributions_active()
            for condition in entity.active_conditions_by_uuid.values()
        ):
            factions.add(entity.faction if entity.faction else str(entity.uuid))
    return factions


@dataclass(frozen=True, slots=True)
class OpeningTurnFacts:
    """A combatant's opening-turn facts, read live from its encounter.

    Attributes:
        has_started_turn: Whether the combatant's first encounter turn has begun.
        in_first_turn: Whether the combatant's first encounter turn is the turn in progress.
        is_surprised: Whether the combatant is still within its surprised first turn.
    """

    has_started_turn: bool
    in_first_turn: bool
    is_surprised: bool


@dataclass(slots=True)
class PreparedCombatantJoin:
    encounter: 'Encounter'
    entity: Entity
    controller: Controller
    combatant: CombatantState
    after_uuid: UUID | None
    promote_companion: bool = True
    parent_event: Event | None = None
    committed: bool = False
    published: bool = False
    previous_order: tuple[UUID, ...] = ()


class Encounter(BaseObject):
    """Manage tactical combat turn flow and combat-log capture.

    Attributes:
        name: Display name of the encounter.
        combatants: Combatant state mapped by entity UUID.
        initiative_order: Entity UUIDs sorted in initiative order.
        current_turn_index: Index into the initiative order.
        round_number: Current one-indexed round number while active.
        state: Current encounter lifecycle state.
        turn_state: Current turn lifecycle state.
        started_at: Wall-clock timestamp when the encounter started.
        ended_at: Wall-clock timestamp when the encounter ended.
        combat_log: Unified combat-log entries captured for the encounter.
        combat_log_generation_uuid: EventQueue generation owning every log index.
        current_turn_started_source_event_cursor: Objective cursor of turn start.
        current_turn_execution_id: Opaque causal identity of the active turn.
    """

    _encounter_registry: ClassVar[Dict[UUID, 'Encounter']] = {}
    _active_encounter: ClassVar[Optional['Encounter']] = None
    _combat_log_listeners: ClassVar[List[Callable[['Encounter', int, CombatLogEntry, Event], None]]] = []
    _pending_leaves: Dict[UUID, Event | None] = PrivateAttr(default={})
    _membership_execution_depth: int = PrivateAttr(default=0)
    _departed_turn_successor: bool = PrivateAttr(default=False)

    name: str = Field(default="Encounter", description="Display name of the encounter.")
    combatants: Dict[UUID, CombatantState] = Field(
        default_factory=dict,
        description="Combatant state mapped by entity UUID.",
    )
    initiative_order: List[UUID] = Field(
        default_factory=list,
        description="Entity UUIDs sorted in initiative order.",
    )
    current_turn_index: int = Field(default=0, description="Index into the initiative order.")
    round_number: int = Field(default=0, description="Current one-indexed round number while active.")
    state: EncounterState = Field(
        default=EncounterState.NOT_STARTED,
        description="Current encounter lifecycle state.",
    )
    turn_state: TurnState = Field(
        default=TurnState.NOT_STARTED,
        description="Current turn lifecycle state.",
    )
    started_at: Optional[datetime] = Field(
        default=None,
        description="Wall-clock timestamp when the encounter started.",
    )
    ended_at: Optional[datetime] = Field(
        default=None,
        description="Wall-clock timestamp when the encounter ended.",
    )
    combat_log: List[CombatLogEntry] = Field(
        default_factory=list,
        description="Unified combat-log entries captured for the encounter.",
    )
    _combat_log_retained_start: int = PrivateAttr(default=0)
    combat_log_generation_uuid: Optional[UUID] = Field(
        default=None,
        description="EventQueue generation owning every combat-log index.",
    )
    current_turn_started_source_event_cursor: Optional[int] = Field(
        default=None,
        ge=0,
        description="Objective event cursor of the current turn-start completion.",
    )
    current_turn_execution_id: Optional[UUID] = Field(
        default=None,
        description="Opaque causal identity of the currently active actual turn.",
    )

    def model_post_init(self, __context: Any) -> None:
        super().model_post_init(__context)
        self.__class__._encounter_registry[self.uuid] = self

    @classmethod
    def get(cls, uuid: UUID) -> Optional['Encounter']:
        """Get an encounter by UUID."""
        return cls._encounter_registry.get(uuid)

    def opening_turn_facts(self, entity_uuid: UUID) -> OpeningTurnFacts | None:
        """Return live first-turn and surprise facts from this encounter's owner."""
        combatant = self.combatants.get(entity_uuid)
        if self.state is not EncounterState.ACTIVE or combatant is None:
            return None
        entity = combatant.entity
        if entity is None or entity.active_encounter_uuid != self.uuid:
            return None
        return OpeningTurnFacts(
            has_started_turn=combatant.has_started_turn,
            in_first_turn=(combatant.has_started_turn and combatant.turn_count == 0
                and self.turn_state is TurnState.IN_PROGRESS and self.get_current_combatant() is combatant),
            is_surprised=(combatant.surprised and self.round_number == 1
                and combatant.turn_count == 0 and not entity.prevents_surprise()),
        )

    @classmethod
    def get_active(cls) -> Optional['Encounter']:
        """Get the currently active encounter (if any)."""
        return cls._active_encounter

    @classmethod
    def clear_registry(cls) -> None:
        """Clear the encounter registry."""
        cls._encounter_registry.clear()
        cls._active_encounter = None

    @classmethod
    def add_combat_log_listener(
        cls,
        callback: Callable[['Encounter', int, CombatLogEntry, Event], None],
    ) -> None:
        """Register a passive listener for appended combat log entries."""
        if callback not in cls._combat_log_listeners:
            cls._combat_log_listeners.append(callback)

    @classmethod
    def remove_combat_log_listener(
        cls,
        callback: Callable[['Encounter', int, CombatLogEntry, Event], None],
    ) -> None:
        """Remove a combat log append listener."""
        if callback in cls._combat_log_listeners:
            cls._combat_log_listeners.remove(callback)

    def add_combatant(
        self,
        entity: Entity,
        controller: Controller,
        surprised: bool = False
    ) -> CombatantState:
        """
        Add an entity to the encounter.

        Args:
            entity: The entity to add
            controller: The controller that will manage this entity
            surprised: Whether this entity is surprised (can't act round 1)

        Returns:
            The created CombatantState
        """
        if entity.uuid in self.combatants:
            raise ValueError(f"Entity {entity.uuid} already in encounter")

        init_bonus = entity.initiative.normalized_score

        combatant = CombatantState(
            source_entity_uuid=entity.uuid,
            entity_uuid=entity.uuid,
            controller_uuid=controller.uuid,
            initiative_bonus=init_bonus,
            surprised=surprised
        )

        self.combatants[entity.uuid] = combatant
        if self.state == EncounterState.ACTIVE:
            entity.active_encounter_uuid = self.uuid
        if controller.execution_mode is ControllerExecutionMode.EXTERNAL:
            entity.is_player_companion=True
        return combatant

    def get_controller_for(self, entity_uuid: UUID) -> Optional[Controller]:
        """Get the controller for an entity in this encounter."""
        combatant = self.combatants.get(entity_uuid)
        return combatant.controller if combatant else None

    def prepare_combatant_join(self, entity: Entity, controller: Controller, *,
                               after_uuid: UUID | None, external_owner_uuid: UUID | None = None,
                               promote_companion: bool = True,
                               parent_event: Event | None = None) -> PreparedCombatantJoin:
        """Admit one live join without rerolling or publishing initiative."""
        if (self.state is not EncounterState.ACTIVE or (after_uuid is not None and after_uuid not in self.combatants)
                or after_uuid in self._pending_leaves or entity.uuid in self.combatants):
            raise ValueError("Live join requires a present anchor and a new combatant")
        anchor = self.combatants[after_uuid] if after_uuid is not None else None
        combatant = CombatantState(source_entity_uuid=entity.uuid, entity_uuid=entity.uuid,
            controller_uuid=controller.uuid, external_owner_uuid=external_owner_uuid,
            initiative_bonus=entity.initiative.normalized_score,
            initiative_total=anchor.initiative_total if anchor is not None else 0, joined_after_uuid=after_uuid)
        if anchor is None:
            self._roll_combatant_initiative(combatant)
        return PreparedCombatantJoin(self, entity, controller, combatant, after_uuid,
            promote_companion=promote_companion, parent_event=parent_event)

    def validate_combatant_join(self, prepared: PreparedCombatantJoin) -> None:
        if prepared.encounter is not self:
            raise ValueError("Combatant join belongs to another encounter")
        if prepared.committed:
            return
        if (self.state is not EncounterState.ACTIVE
                or (prepared.after_uuid is not None and prepared.after_uuid not in self.initiative_order)
                or prepared.after_uuid in self._pending_leaves
                or prepared.entity.uuid in self.combatants
                or Entity.get(prepared.entity.uuid) is not prepared.entity
                or Controller.get(prepared.controller.uuid) is not prepared.controller):
            raise ValueError("Admitted combatant join is no longer available")

    def commit_combatant_join(self, prepared: PreparedCombatantJoin, *, publish: bool = True) -> None:
        self.validate_combatant_join(prepared)
        if prepared.committed:
            return
        if not prepared.entity.creation_committed or not prepared.entity.is_deployed:
            raise ValueError("Live combatant must have committed birth and presence")
        active_uuid = (self.initiative_order[self.current_turn_index]
                       if self.initiative_order else None)
        previous_order = tuple(self.initiative_order)
        if prepared.after_uuid is None:
            incoming_order = (prepared.combatant.initiative_total, prepared.combatant.initiative_bonus)
            index = next((index for index, identity in enumerate(self.initiative_order)
                if (self.combatants[identity].initiative_total, self.combatants[identity].initiative_bonus)
                < incoming_order), len(self.initiative_order))
        else:
            index = self.initiative_order.index(prepared.after_uuid) + 1
            while (index < len(self.initiative_order)
                   and self.combatants[self.initiative_order[index]].joined_after_uuid == prepared.after_uuid):
                index += 1
        self.combatants[prepared.entity.uuid] = prepared.combatant
        prepared.entity.active_encounter_uuid = self.uuid
        if prepared.promote_companion and prepared.controller.execution_mode is ControllerExecutionMode.EXTERNAL:
            prepared.entity.is_player_companion=True
        self.initiative_order.insert(index, prepared.entity.uuid)
        if active_uuid is not None:
            self.current_turn_index = self.initiative_order.index(active_uuid)
        prepared.committed = True
        prepared.previous_order = previous_order
        if publish:
            self.publish_combatant_join(prepared)

    def publish_combatant_join(self, prepared: PreparedCombatantJoin, *, initialize_observer: bool = False) -> None:
        """Publish admitted authority before the new body's birth and observer evidence."""
        if prepared.encounter is not self or not prepared.committed:
            raise ValueError("Only a committed combatant join may be published")
        if prepared.published:
            return
        prepared.published = True
        errors: list[BaseException] = []
        try:
            assignment = publish_controller_assignment(prepared.entity.uuid, None, prepared.controller, None,
                prepared.combatant.external_owner_uuid, prepared.parent_event)
            if initialize_observer:
                spatial_senses_system.publish_observer_refresh(prepared.entity.uuid,
                    published_senses(prepared.entity.senses), initial=True, parent_event=assignment)
        except BaseException as error:
            errors.append(error)
        try:
            publish_initiative_order(self, prepared.previous_order)
        except BaseException as error:
            errors.append(error)
        if errors:
            raise BaseExceptionGroup("Committed combatant join publication failed", errors)

    def cancel_combatant_join(self, prepared: PreparedCombatantJoin) -> None:
        if prepared.encounter is not self or prepared.committed:
            raise ValueError("Only an uncommitted combatant join may be canceled")
        prepared.combatant.remove_from_register()

    def release_inactive_combatant(self, entity_uuid: UUID, *, parent_event: Event | None = None) -> None:
        """Release an ended encounter's reference without retiring its living actor."""
        if self.state is EncounterState.ACTIVE:
            raise ValueError("Active combatants must leave at an execution boundary")
        errors: list[BaseException] = []
        if entity_uuid in self.combatants:
            try:
                self.set_controller_for(entity_uuid, None, parent_event=parent_event)
            except BaseException as error:
                errors.append(error)
        combatant = self.combatants.pop(entity_uuid, None)
        if combatant is not None:
            combatant.remove_from_register()
        previous_order = tuple(self.initiative_order)
        self.initiative_order = [identity for identity in previous_order if identity != entity_uuid]
        try:
            publish_initiative_order(self, previous_order)
        except BaseException as error:
            errors.append(error)
        if errors:
            raise BaseExceptionGroup("Committed inactive combatant release failed to publish", errors)

    def request_combatant_leave(self, entity_uuid: UUID, *, parent_event: Event | None = None) -> None:
        """Revoke departing agency now; edit initiative at the next native boundary."""
        if entity_uuid not in self.combatants or entity_uuid in self._pending_leaves:
            return
        self._pending_leaves[entity_uuid] = parent_event
        entity = Entity.get(entity_uuid)
        if entity is not None:
            entity.revoke_runtime_agency()
        self.set_controller_for(entity_uuid, None, parent_event=parent_event)

    @contextmanager
    def membership_execution(self) -> Iterator[None]:
        """Keep initiative stable through one native action or turn callback."""
        self._membership_execution_depth += 1
        try:
            yield
        finally:
            self._membership_execution_depth -= 1
            self.finish_combatant_leaves()

    def finish_combatant_leaves(self) -> None:
        if self._membership_execution_depth or not self._pending_leaves:
            return
        pending = self._pending_leaves
        self._pending_leaves = {}
        previous_order = tuple(self.initiative_order)
        active_uuid = (previous_order[self.current_turn_index]
                       if previous_order and self.current_turn_index < len(previous_order) else None)
        errors: list[BaseException] = []
        if active_uuid is not None and active_uuid in pending and self.turn_state is TurnState.IN_PROGRESS:
            parent = pending[active_uuid]
            try:
                TurnEndEvent(source_entity_uuid=active_uuid, entity_uuid=active_uuid,
                    source_entity_name=self.combatants[active_uuid].entity.name
                        if self.combatants[active_uuid].entity is not None else None,
                    identified_entity_observer_uuids={str(active_uuid): self._turn_identity_observers(active_uuid)},
                    encounter_uuid=self.uuid, round_number=self.round_number,
                    turn_index=self.current_turn_index, phase=EventPhase.COMPLETION,
                    parent_event=parent.uuid if parent is not None else None)
            except BaseException as error:
                errors.append(error)
            finally:
                self.turn_state = TurnState.ENDED
                self._end_turn_execution()
        for entity_uuid in pending:
            entity = Entity.get(entity_uuid)
            if entity is not None and entity.active_encounter_uuid == self.uuid:
                entity.active_encounter_uuid = None
            combatant = self.combatants.pop(entity_uuid, None)
            if combatant is not None:
                combatant.remove_from_register()
        self.initiative_order = [uuid for uuid in previous_order if uuid not in pending]
        publish_initiative_order(self, previous_order)
        if active_uuid is not None and active_uuid in self.initiative_order:
            self.current_turn_index = self.initiative_order.index(active_uuid)
        elif active_uuid is not None:
            self.current_turn_index = sum(uuid not in pending
                for uuid in previous_order[:previous_order.index(active_uuid)])
            self._departed_turn_successor = True
        if self.state is EncounterState.ACTIVE:
            self._check_encounter_end()
        if errors:
            raise BaseExceptionGroup("Departed turn publication failed", errors)

    def set_controller_for(self, entity_uuid: UUID, controller: Controller | None, *,
                           external_owner_uuid: UUID | None = None,
                           promote_companion: bool = True,
                           parent_event: Event | None = None) -> UUID | None:
        """Replace the controller assigned to one combatant.

        Args:
            entity_uuid: UUID of the combatant whose controller should change.
            controller: New controller for the combatant.

        Returns:
            UUID of the previous controller.

        Raises:
            ValueError: If the entity is not part of this encounter.
        """
        combatant = self.combatants.get(entity_uuid)
        if combatant is None:
            raise ValueError(f"Entity {entity_uuid} is not in this encounter")
        if external_owner_uuid is not None and controller is None:
            raise ValueError("Borrowed control requires a controller")
        previous_controller_uuid = combatant.controller_uuid
        previous_controller = combatant.controller
        previous_owner = combatant.external_owner_uuid
        incoming_uuid = controller.uuid if controller is not None else None
        if incoming_uuid == previous_controller_uuid and external_owner_uuid == previous_owner:
            return previous_controller_uuid
        combatant.controller_uuid = incoming_uuid
        combatant.external_owner_uuid = external_owner_uuid
        entity=Entity.get(entity_uuid)
        if (entity is not None and promote_companion and controller is not None
                and controller.execution_mode is ControllerExecutionMode.EXTERNAL):
            entity.is_player_companion=True
        assignment = publish_controller_assignment(entity_uuid, previous_controller, controller, previous_owner,
            external_owner_uuid, parent_event)
        if controller is not None and entity is not None and entity.is_deployed:
            spatial_senses_system.publish_observer_refresh(entity_uuid,
                published_senses(entity.senses), initial=True, parent_event=assignment)
        return previous_controller_uuid

    @staticmethod
    def _roll_combatant_initiative(combatant: CombatantState) -> None:
        entity = combatant.entity
        if entity is None:
            return
        roll = Dice(count=1, value=20, bonus=read_value(parts(entity.initiative), ValueRead(entity.uuid)), roll_type=RollType.CHECK).roll
        combatant.initiative_roll = roll.results if isinstance(roll.results, int) else roll.results[0]
        combatant.initiative_total = roll.total

    def roll_initiative(self) -> None:
        """
        Roll initiative for all combatants and establish turn order.

        Ties are broken by:
        1. Higher DEX modifier
        2. Random (the earlier roll wins)
        """
        for combatant in self.combatants.values():
            self._roll_combatant_initiative(combatant)

        sorted_combatants = sorted(
            self.combatants.values(),
            key=lambda c: (c.initiative_total, c.initiative_bonus),
            reverse=True
        )

        self.initiative_order = [c.entity_uuid for c in sorted_combatants]

    def get_current_entity(self) -> Optional[Entity]:
        """Get the entity whose turn it is."""
        if (not self.initiative_order or self.state != EncounterState.ACTIVE
                or self.current_turn_index >= len(self.initiative_order)):
            return None
        entity_uuid = self.initiative_order[self.current_turn_index]
        return Entity.get(entity_uuid)

    def get_current_combatant(self) -> Optional[CombatantState]:
        """Get the combatant state for current turn."""
        if (not self.initiative_order or self.state != EncounterState.ACTIVE
                or self.current_turn_index >= len(self.initiative_order)):
            return None
        entity_uuid = self.initiative_order[self.current_turn_index]
        return self.combatants.get(entity_uuid)

    def get_current_controller(self) -> Optional[Controller]:
        """Get the controller for the current turn."""
        combatant = self.get_current_combatant()
        return combatant.controller if combatant else None

    def start_encounter(self) -> EncounterStartEvent:
        """
        Start the encounter.

        Rolls initiative if not already done, notifies controllers,
        and fires EncounterStartEvent.
        """
        if self.state != EncounterState.NOT_STARTED:
            raise ValueError(f"Cannot start encounter in state {self.state}")

        if not self.combatants:
            raise ValueError("Cannot start encounter with no combatants")

        if not self.initiative_order:
            self.roll_initiative()

        self.state = EncounterState.ACTIVE
        self.started_at = datetime.now(UTC)
        self.round_number = 1

        Encounter._active_encounter = self
        for entity_uuid, combatant in self.combatants.items():
            combatant.has_started_turn = False
            combatant.turn_count = 0
            entity = Entity.get(entity_uuid)
            if entity is not None:
                entity.active_encounter_uuid = self.uuid

        EventQueue.set_combat_log_callback(self._on_event_combat_log)
        _ID_STRINGS.clear()
        _clear_identity_carry()
        EventQueue.set_perceiver_computer(_compute_perceivers)
        EventQueue.set_revealed_computer(_compute_revealed_entities)
        EventQueue.set_identified_entity_observer_computer(_compute_identified_entity_observers)

        self._apply_surprise_reaction_lockouts()

        self._notify_controllers_encounter_start()

        event = EncounterStartEvent(
            source_entity_uuid=self.uuid,
            encounter_uuid=self.uuid,
            combatant_uuids=list(self.combatants.keys()),
            initiative_order=self.initiative_order.copy(),
            phase=EventPhase.COMPLETION
        )

        self._fire_round_start()

        return event

    def end_encounter(self, reason: str = "Combat ended") -> EncounterEndEvent:
        """
        End the encounter.

        Args:
            reason: Why the encounter ended

        Returns:
            EncounterEndEvent
        """
        if self.state == EncounterState.ENDED:
            raise ValueError("Encounter already ended")

        if self.turn_state == TurnState.IN_PROGRESS:
            self.end_turn()

        self.state = EncounterState.ENDED
        for entity_uuid in self.combatants:
            entity = Entity.get(entity_uuid)
            if entity is not None and entity.active_encounter_uuid == self.uuid:
                for condition in tuple(entity.active_conditions_by_uuid.values()):
                    if ConditionRemovalTrigger.ENCOUNTER_END in condition.removal_triggers:
                        entity.remove_condition_by_uuid(condition.uuid)
                entity.active_encounter_uuid = None
                entity.action_economy.reset_all_costs()
        self.ended_at = datetime.now(UTC)

        if Encounter._active_encounter is self:
            Encounter._active_encounter = None

        EventQueue.set_combat_log_callback(None)
        EventQueue.set_perceiver_computer(None)
        EventQueue.set_revealed_computer(None)
        EventQueue.set_identified_entity_observer_computer(None)
        _ID_STRINGS.clear()
        _clear_identity_carry()

        self._notify_controllers_encounter_end()

        event = EncounterEndEvent(
            source_entity_uuid=self.uuid,
            encounter_uuid=self.uuid,
            combatant_uuids=list(self.combatants.keys()),
            reason=reason,
            phase=EventPhase.COMPLETION
        )

        return event

    def _fire_round_start(self) -> RoundStartEvent:
        """Fire round start event."""
        event = RoundStartEvent(
            source_entity_uuid=self.uuid,
            encounter_uuid=self.uuid,
            round_number=self.round_number,
            phase=EventPhase.COMPLETION
        )
        return event

    def _fire_round_end(self) -> RoundEndEvent:
        """Resolve round-end rules, then publish one completed boundary.

        Every world-owned tick of the round is one instant: observers settle once.
        """
        event = RoundEndEvent(
            source_entity_uuid=self.uuid,
            encounter_uuid=self.uuid,
            round_number=self.round_number,
            phase=EventPhase.DECLARATION
        )
        event = event.phase_to(EventPhase.EXECUTION)
        event = event.phase_to(EventPhase.EFFECT)
        with EventQueue.group(GroupEntryKind.ROUND_STEP, root=event, shares_damage_rolls=True):
            self._environment_step(parent_event=event)
        event = event.phase_to(EventPhase.COMPLETION)
        return event

    def _environment_step(self, *, parent_event: Event | None = None) -> None:
        """Advance each world-owned condition once at the round boundary."""
        grid = get_map()
        for condition in list(grid.get_spatial_conditions()):
            if isinstance(condition, SpatialCondition):
                condition.progress_spatial_duration(parent_event=parent_event)
        for tile in grid.get_tiles_with_conditions():
            for cond_name in list(tile.active_conditions.keys()):
                tile.advance_duration(cond_name, parent_event=parent_event)
        for item_block in grid.get_objects_with_conditions():
            for cond_name in list(item_block.active_conditions.keys()):
                item_block.advance_duration(cond_name, interval=(self.uuid, self.round_number), parent_event=parent_event)

    def _advance_round(self) -> None:
        """Advance to the next round."""
        self._fire_round_end()

        self.round_number += 1
        self.current_turn_index = 0

        for combatant in self.combatants.values():
            combatant.has_acted_this_round = False

        self._fire_round_start()

    def _apply_surprise_reaction_lockouts(self) -> None:
        """Spend initial reactions for surprised combatants until their first turn ends."""
        for combatant in self.combatants.values():
            if not combatant.surprised:
                continue
            entity = combatant.entity
            if entity is None or entity.prevents_surprise():
                continue
            available_reactions = entity.action_economy.reactions.normalized_score
            if available_reactions > 0:
                entity.action_economy.consume("reactions", available_reactions, "Surprised")

    def _skip_surprised_turn(
        self,
        entity: Entity,
        combatant: CombatantState,
        controller: Optional[Controller],
    ) -> Optional[TurnStartEvent]:
        """Run turn boundary hooks for a surprised combatant without allowing actions."""
        combatant.has_started_turn = True
        self.turn_state = TurnState.IN_PROGRESS
        self._begin_turn_execution()

        try:
            with self.membership_execution():
                entity.on_turn_start(
                    encounter_uuid=self.uuid,
                    round_number=self.round_number,
                    turn_index=self.current_turn_index,
                )
                if entity.uuid in self._pending_leaves:
                    return None
                self.current_turn_started_source_event_cursor = EventQueue.event_cursor()
                self._refresh_turn_start_senses(entity)

                if controller:
                    controller.on_turn_start(entity, self._build_turn_context(entity))

                entity.on_turn_end(
                    encounter_uuid=self.uuid,
                    round_number=self.round_number,
                    turn_index=self.current_turn_index,
                )

                if controller and entity.uuid not in self._pending_leaves:
                    controller.on_turn_end(entity, self._build_turn_context(entity))

                combatant.has_acted_this_round = True
                combatant.turn_count += 1
                self.turn_state = TurnState.ENDED
        finally:
            self._end_turn_execution()
        return self._skip_to_next_turn()

    def _begin_turn_execution(self) -> UUID:
        """Open the one causal identity shared by every event in this turn."""
        if self.current_turn_execution_id is not None:
            raise RuntimeError("Encounter turn execution is already active")
        execution_id = EventQueue.begin_turn_execution()
        self.current_turn_execution_id = execution_id
        return execution_id

    def _end_turn_execution(self) -> None:
        """Close the active causal turn identity, if this encounter owns one."""
        execution_id = self.current_turn_execution_id
        if execution_id is None:
            return
        EventQueue.end_turn_execution(execution_id)
        self.current_turn_execution_id = None

    def start_turn(self) -> Optional[TurnStartEvent]:
        """
        Start the current entity's turn.

        1. Call entity.on_turn_start() which handles:
           - TurnStartEvent firing through phases (handlers can respond)
           - Condition duration advancement
           - Action economy reset and resource recharge
        2. Update senses
        3. Notify controller
        """
        if self.state != EncounterState.ACTIVE:
            return None

        self.finish_combatant_leaves()
        if self.state is not EncounterState.ACTIVE:
            return None
        if self._departed_turn_successor:
            self._advance_turn_slot()

        if self.turn_state == TurnState.IN_PROGRESS:
            raise ValueError("Turn already in progress, call end_turn first")

        entity = self.get_current_entity()
        combatant = self.get_current_combatant()
        controller = self.get_current_controller()

        if not entity or not combatant:
            return None

        if combatant.surprised and self.round_number == 1 and not entity.prevents_surprise():
            return self._skip_surprised_turn(entity, combatant, controller)

        if combatant.is_dead or not combatant.is_alive:
            combatant.has_acted_this_round = True
            return self._skip_to_next_turn()

        combatant.has_started_turn = True
        self.turn_state = TurnState.IN_PROGRESS
        self._begin_turn_execution()

        try:
            with self.membership_execution():
                event = entity.on_turn_start(
                    encounter_uuid=self.uuid,
                    round_number=self.round_number,
                    turn_index=self.current_turn_index
                )
                if entity.uuid in self._pending_leaves:
                    return None
                self.current_turn_started_source_event_cursor = EventQueue.event_cursor()

                self._refresh_turn_start_senses(entity)

                if controller:
                    context = self._build_turn_context(entity)
                    controller.on_turn_start(entity, context)
        except Exception:
            self._end_turn_execution()
            self.turn_state = TurnState.NOT_STARTED
            raise

        return event

    def _refresh_turn_start_senses(
        self,
        entity: Entity,
    ) -> None:
        """Materialize turn-start navigation from the pre-completion projection.

        Args:
            entity: Actor whose turn is starting.
        """
        entity.senses.collision_blocked = {}
        entity.senses.directional_collision_blocked = {}
        entity.materialize_navigation(max_distance=20)

    def end_turn(self) -> Optional[TurnEndEvent]:
        """
        End the current entity's turn.

        1. Entity handles turn-end logic via on_turn_end():
           - Fires TurnEndEvent through phases (handlers can respond at EXECUTION)
        2. Notify controller
        3. Update combatant state
        """
        self.finish_combatant_leaves()
        if self.state != EncounterState.ACTIVE:
            return None

        if self.turn_state != TurnState.IN_PROGRESS:
            return None

        entity = self.get_current_entity()
        combatant = self.get_current_combatant()
        controller = self.get_current_controller()

        if not entity or not combatant:
            return None

        try:
            with self.membership_execution():
                event = entity.on_turn_end(
                    encounter_uuid=self.uuid,
                    round_number=self.round_number,
                    turn_index=self.current_turn_index,
                    identified_by=self._turn_identity_observers(entity.uuid),
                )

                if controller and entity.uuid not in self._pending_leaves:
                    context = self._build_turn_context(entity)
                    controller.on_turn_end(entity, context)

                combatant.has_acted_this_round = True
                combatant.turn_count += 1
                self.turn_state = TurnState.ENDED
        finally:
            self._end_turn_execution()

        return event

    def _turn_identity_observers(self, entity_uuid: UUID) -> Set[str]:
        """Carry witnessed identity to turn closure, without carrying location.

        Death can remove the actor from live senses before its turn closes.
        The existing turn record remains evidence of who acted, including actors
        first revealed by a reaction during the turn.
        """
        cursor = self.current_turn_started_source_event_cursor
        if cursor is None:
            return set()
        key, turn = str(entity_uuid), self.current_turn_execution_id
        witnesses: Set[str] = set()
        for _, event in EventQueue.iter_events_since(max(0, cursor - 1)):
            if event.turn_execution_id == turn:
                witnesses.update(event.identified_entity_observer_uuids.get(key, ()))
        return witnesses

    def next_turn(self) -> Optional[TurnStartEvent]:
        """
        Advance to the next turn.

        Ends current turn if in progress, then starts the next one.
        May advance to next round if all entities have acted.
        """
        if self.state != EncounterState.ACTIVE:
            return None

        if self.turn_state == TurnState.IN_PROGRESS:
            self.end_turn()

        self._advance_turn_slot()
        return self.start_turn()

    def _skip_to_next_turn(self) -> Optional[TurnStartEvent]:
        """Skip to next turn without ending current (for surprised entities)."""
        self._advance_turn_slot()
        return self.start_turn()

    def _advance_turn_slot(self) -> None:
        """Commit the next initiative slot without starting its turn."""
        if self.state is not EncounterState.ACTIVE:
            return
        if self._departed_turn_successor:
            self._departed_turn_successor = False
        else:
            self.current_turn_index += 1

        if self.current_turn_index >= len(self.initiative_order):
            self._advance_round()

        self.turn_state = TurnState.NOT_STARTED

    def can_continue_turn(self) -> bool:
        """
        Check if the current entity can still act.

        Returns True if entity has any action economy remaining.
        """
        entity = self.get_current_entity()
        if not entity or not entity.can_take_actions():
            return False

        ae = entity.action_economy

        has_action = ae.can_afford("actions", 1)
        has_bonus = ae.can_afford("bonus_actions", 1)
        has_five_feet_movement = ae.can_afford("movement", 5)

        return has_action or has_bonus or has_five_feet_movement

    def _build_turn_context(self, entity: Entity) -> TurnContext:
        """Build a TurnContext for the current turn state."""
        ae = entity.action_economy
        return TurnContext(
            source_entity_uuid=entity.uuid,
            entity_uuid=entity.uuid,
            round_number=self.round_number,
            turn_index=self.current_turn_index,
            turn_execution_id=self.current_turn_execution_id,
            actions_remaining=ae.actions.normalized_score,
            bonus_actions_remaining=ae.bonus_actions.normalized_score,
            reactions_remaining=ae.reactions.normalized_score,
            movement_remaining=ae.movement_remaining(),
            visible_enemies=entity.get_visible_enemies(),
            visible_allies=entity.get_visible_allies(),
            encounter_uuid=self.uuid,
            encounter_name=self.name,
            encounter_state=self.state.value,
            initiative_order=self.initiative_order.copy(),
            initiative_totals={
                entity_uuid: combatant.initiative_total
                for entity_uuid, combatant in self.combatants.items()
            },
            turn_started_source_event_cursor=(
                self.current_turn_started_source_event_cursor
            ),
        )

    def _on_event_combat_log(self, event: Event) -> None:
        """Callback for auto-capturing event combat logs.

        Called by EventQueue when a top-level event (parent_event=None)
        completes with a combat_log. The combat_log already includes
        nested sub_entries from child events.
        """
        self.add_event_to_combat_log(event)

    def add_event_to_combat_log(self, event: Event) -> Optional[int]:
        """
        Add event's combat_log entry to encounter log.

        Uses event.combat_log if available (auto-generated at COMPLETION phase).

        Args:
            event: The event containing the combat log entry.

        Returns:
            Log entry index if successful, None if no log entry was created.
        """
        if event is None or event.combat_log is None:
            return None

        generation_uuid = EventQueue.generation_id()
        if self.combat_log_generation_uuid is None:
            if self.combat_log:
                raise RuntimeError(
                    "nonempty combat log has no owning EventQueue generation"
                )
            self.combat_log_generation_uuid = generation_uuid
        elif self.combat_log_generation_uuid != generation_uuid:
            raise RuntimeError(
                "encounter combat log belongs to a stale EventQueue generation"
            )
        index = self.combat_log_cursor
        self.combat_log.append(event.combat_log)
        for listener in list(self.__class__._combat_log_listeners):
            listener(self, index, event.combat_log, event)
        return index

    @property
    def combat_log_cursor(self) -> int:
        """Absolute index of the next objective log entry."""
        return self._combat_log_retained_start + len(self.combat_log)

    def retire_combat_log_before(self, before: int) -> None:
        """Release the captured and handed-off prefix; old range reads then fail."""
        if not self._combat_log_retained_start <= before <= self.combat_log_cursor:
            raise ValueError("Combat-log retirement cursor is outside retained history")
        count = before - self._combat_log_retained_start
        del self.combat_log[:count]
        self._combat_log_retained_start = before

    def get_combat_log(
        self,
        *,
        requested_generation: UUID,
        since: int = 0,
    ) -> List[CombatLogEntry]:
        """
        Get retained combat log entries since an absolute index.

        Args:
            requested_generation: EventQueue generation owning the indexes.
            since: Return entries with index >= since (for polling).

        Returns:
            List of CombatLogEntry
        """
        if type(since) is not int or since < 0:
            raise ValueError("combat-log start index must be nonnegative")
        generation_uuid = EventQueue.generation_id()
        owned_generation = self.combat_log_generation_uuid
        if owned_generation is None:
            if self.combat_log or requested_generation != generation_uuid:
                raise RuntimeError("combat-log generation does not match")
            return []
        if (
            requested_generation != owned_generation
            or generation_uuid != owned_generation
        ):
            raise RuntimeError("combat-log generation does not match")
        if since < self._combat_log_retained_start:
            raise ValueError("Combat-log cursor precedes retained history")
        selected = self.combat_log[since - self._combat_log_retained_start:]
        if (
            EventQueue.generation_id() != requested_generation
            or self.combat_log_generation_uuid != owned_generation
        ):
            raise RuntimeError("EventQueue reset during combat-log read")
        return selected

    def project_combat_log_range(
        self,
        *,
        requested_generation: UUID,
        since: int,
        through: Optional[int] = None,
        controlled_entity_uuids: frozenset[str],
        observer_entity_uuids: frozenset[str],
    ) -> Tuple[UUID, Tuple[Tuple[int, Optional[CombatLogEntry]], ...]]:
        """Project one immutable, generation-qualified objective log range."""
        if type(since) is not int or since < 0:
            raise ValueError("combat-log start index must be nonnegative")
        generation_uuid = EventQueue.generation_id()
        owned_generation = self.combat_log_generation_uuid
        if owned_generation is None:
            if self.combat_log or requested_generation != generation_uuid:
                raise RuntimeError("combat-log generation does not match")
        elif (
            requested_generation != owned_generation
            or generation_uuid != owned_generation
        ):
            raise RuntimeError("combat-log generation does not match")

        if through is None:
            through = self.combat_log_cursor
        if (
            type(through) is not int
            or through < since
            or through > self.combat_log_cursor
            or since < self._combat_log_retained_start
        ):
            raise ValueError("combat-log end index is outside the stored range")

        selected = tuple(enumerate(
            self.combat_log[since - self._combat_log_retained_start:through - self._combat_log_retained_start],
            start=since,
        ))
        projected = tuple(
            (
                index,
                project_combat_log(
                    log,
                    controlled_entity_uuids=controlled_entity_uuids,
                    observer_entity_uuids=observer_entity_uuids,
                ),
            )
            for index, log in selected
        )
        if (
            EventQueue.generation_id() != requested_generation
            or self.combat_log_generation_uuid != owned_generation
        ):
            raise RuntimeError("EventQueue reset during combat-log projection")
        return requested_generation, projected

    def check_deaths(self) -> List[DeathEvent]:
        """
        Check all combatants for death and handle any that died.

        Called after actions to detect and handle deaths.
        Note: Death is now primarily handled by Entity.receive_damage(), which
        commits LifeState.DEAD and fires DeathEvent. This method handles
        deaths that occur outside of receive_damage (e.g., HP set directly).

        Returns:
            List of DeathEvent for any combatants that died
        """
        death_events = []
        for combatant in tuple(self.combatants.values()):
            entity = combatant.entity
            if entity is None:
                continue

            if entity.health.life_state is LifeState.DEAD:
                continue

            if not entity.has_hp:
                if entity.uses_death_saves:
                    if entity.health.life_state is LifeState.ALIVE:
                        entity.enter_dying_state()
                    continue
                event = self._handle_death(combatant)
                if event:
                    death_events.append(event)

        if self.state is EncounterState.ACTIVE:
            self._check_encounter_end()

        return death_events

    def _handle_death(self, combatant: CombatantState) -> Optional[DeathEvent]:
        """Emit the standard death lifecycle for an unhandled zero-HP entity."""
        entity = combatant.entity
        if entity is None:
            return None
        if entity.health.life_state is LifeState.DEAD:
            return None
        return entity._fire_death_event(
            source_entity_uuid=entity.uuid,
            encounter_uuid=self.uuid,
            reason=LifeStateChangeReason.DIRECT_STATE_CHECK,
        )

    def _check_encounter_end(self) -> bool:
        """
        End when at most one faction has conscious combatants.

        Uses faction-based detection: entities with same faction are allies.
        Entities with faction=None are treated as their own faction (enemy to all).
        Downed bodies retain their life state; conscious summons still count.
        Active condition data distinguishes unconsciousness from conscious action denial.

        Returns:
            True if encounter ended
        """
        if len(conscious_factions(self.combatants.values())) <= 1:
            self.end_encounter()
            return True

        return False

    def get_alive_combatants(self) -> List[CombatantState]:
        """Get list of combatants that are still alive."""
        return [c for c in self.combatants.values() if c.is_alive]

    def get_dead_combatants(self) -> List[CombatantState]:
        """Get list of combatants that are dead."""
        return [c for c in self.combatants.values() if c.is_dead]

    def _notify_controllers_encounter_start(self) -> None:
        """Notify all controllers that encounter is starting."""
        controller_entities: Dict[UUID, List[Entity]] = {}
        for combatant in self.combatants.values():
            controller_uuid = combatant.controller_uuid
            if controller_uuid is None:
                continue
            if controller_uuid not in controller_entities:
                controller_entities[controller_uuid] = []
            entity = combatant.entity
            if entity:
                controller_entities[controller_uuid].append(entity)

        for controller_uuid, entities in controller_entities.items():
            controller = Controller.get(controller_uuid)
            if controller:
                controller.on_encounter_start(entities)

    def _notify_controllers_encounter_end(self) -> None:
        """Notify all controllers that encounter is ending."""
        controller_entities: Dict[UUID, List[Entity]] = {}
        for combatant in self.combatants.values():
            controller_uuid = combatant.controller_uuid
            if controller_uuid is None:
                continue
            if controller_uuid not in controller_entities:
                controller_entities[controller_uuid] = []
            entity = combatant.entity
            if entity:
                controller_entities[controller_uuid].append(entity)

        for controller_uuid, entities in controller_entities.items():
            controller = Controller.get(controller_uuid)
            if controller:
                controller.on_encounter_end(entities)

    def run_turn(self, *, advance: Callable[[], tuple[Event, ...]] | None = None) -> Optional[TurnEndEvent]:
        """
        Execute a complete turn for the current entity.

        This is the main loop that:
        1. Starts the turn
        2. Repeatedly asks controller for actions
        3. Executes actions until turn ends
        4. Ends the turn

        Returns:
            TurnEndEvent when turn is complete
        """
        if self.state != EncounterState.ACTIVE:
            raise ValueError(f"Cannot run turn in state {self.state}")

        controller = self.get_current_controller()
        if controller is not None and controller.execution_mode is ControllerExecutionMode.DEFERRED_AUTONOMOUS:
            if advance is None:
                raise RuntimeError('Deferred turns require the session operation-and-capture driver')
            actor = self.get_current_entity()
            while self.state is EncounterState.ACTIVE and self.get_current_entity() is actor:
                roots = advance()
                for event in roots:
                    if isinstance(event, TurnEndEvent) and event.entity_uuid == actor.uuid:
                        return event
            return None

        if self.turn_state != TurnState.IN_PROGRESS:
            turn_start = self.start_turn()
            if turn_start is None:
                return None

        entity = self.get_current_entity()
        controller = self.get_current_controller()

        if not entity or not controller:
            return self.end_turn()

        while self.can_continue_turn():
            context = self._build_turn_context(entity)

            if not controller.can_continue_turn(entity, context):
                break

            with self.membership_execution():
                step = controller.execute_next_action(entity, context)
            if self.get_current_entity() is not entity:
                return None
            if step.end_turn:
                break
            _event = step.event

            deaths = self.check_deaths()

            if deaths and self.state != EncounterState.ACTIVE:
                return None

        return self.complete_current_turn()

    def complete_current_turn(self) -> Optional[TurnEndEvent]:
        """End the active turn and prepare the next initiative slot.

        This is the engine-owned boundary for external controllers.  It does
        not start or execute the next turn; callers may schedule that work
        synchronously or asynchronously after the index transition commits.
        """
        end_event = self.end_turn()
        self._advance_turn_slot()
        return end_event

    def advance_until_player(self) -> AdvanceResult:
        """
        Run AI turns until human/codex turn or encounter ends.

        This method runs through the turn order, executing AI turns
        automatically and stopping when it reaches a player-controlled
        entity (human or codex) or when the encounter ends.

        Combat log entries are auto-captured during AI turns via run_turn().

        Returns:
            AdvanceResult with status and context for the caller
        """
        log_start = self.combat_log_cursor

        while True:
            result = self.advance_one_controller_boundary()
            if result.status == "advanced_autonomous":
                continue
            return result.model_copy(update={"log_start_index": log_start})

    def advance_one_controller_boundary(self) -> AdvanceResult:
        """Advance one complete synchronous controller turn.

        Server coordinators use :meth:`advance_one_controller_action_boundary`
        instead so they can yield between decisions without changing the
        encounter's deterministic turn semantics.
        """
        log_start = self.combat_log_cursor
        while True:
            result = self.advance_one_controller_action_boundary()
            if result.status != "autonomous_action_completed":
                return result.model_copy(update={"log_start_index": log_start})

    def advance_one_controller_action_boundary(self) -> AdvanceResult:
        """Execute one decision as one passive replication transaction.

        A turn boundary may emit many lifecycle events even when the
        controller elects only to end its turn.  Player replication observes
        the committed decision boundary, not every intermediate event write,
        so retain those events in one causal batch and project the world once.
        Nested action batches naturally join this outer transaction.
        """
        with EventQueue.batch_on_event_callbacks():
            return self._advance_one_controller_action_boundary()

    def _advance_one_controller_action_boundary(self) -> AdvanceResult:
        """Implement one autonomous decision or expose a wait boundary.

        Turn-start effects (including death saves) have already run when a human turn is reached: a
        recovered actor keeps the decision; an incapacitated one completes its lifecycle without waiting
        for a meaningless click.
        """
        log_start = self.combat_log_cursor
        self.finish_combatant_leaves()
        if self.state is EncounterState.ACTIVE and self._departed_turn_successor:
            self._advance_turn_slot()
        if self.state is EncounterState.ENDED:
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status="encounter_ended",
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )
        if self.state is not EncounterState.ACTIVE:
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status="error",
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )

        entity = self.get_current_entity()
        combatant = self.get_current_combatant()
        controller = self.get_current_controller()
        if entity is None or combatant is None or controller is None:
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status="error",
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )

        if combatant.is_dead or not combatant.is_alive:
            combatant.has_acted_this_round = True
            self._advance_turn_slot()
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status="advanced_autonomous",
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )

        if controller.execution_mode in {
            ControllerExecutionMode.EXTERNAL,
            ControllerExecutionMode.DEFERRED_AUTONOMOUS,
        }:
            actor_uuid = entity.uuid
            if self.turn_state is not TurnState.IN_PROGRESS:
                self.start_turn()
            current_entity = self.get_current_entity()
            if self.state is EncounterState.ENDED:
                status = "encounter_ended"
            elif (
                current_entity is None
                or current_entity.uuid != actor_uuid
            ):
                status = "advanced_autonomous"
            elif not current_entity.can_take_actions():
                self.complete_current_turn()
                self.check_deaths()
                status = ("encounter_ended" if self.state is EncounterState.ENDED
                          else "advanced_autonomous")
            else:
                status = controller.external_boundary_status or "waiting_for_external"
            current = self.get_current_entity()
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status=status,
                entity_uuid=current.uuid if current else None,
                entity_name=current.name if current else None,
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )

        actor_uuid = entity.uuid
        if self.turn_state is not TurnState.IN_PROGRESS:
            self.start_turn()
            if self.state is EncounterState.ENDED:
                return AdvanceResult(
                    source_entity_uuid=self.uuid,
                    status="encounter_ended",
                    round_number=self.round_number,
                    turn_index=self.current_turn_index,
                    log_start_index=log_start,
                )
            entity = self.get_current_entity()
            combatant = self.get_current_combatant()
            controller = self.get_current_controller()
            if (
                entity is None
                or combatant is None
                or controller is None
                or entity.uuid != actor_uuid
            ):
                return AdvanceResult(
                    source_entity_uuid=self.uuid,
                    status="advanced_autonomous",
                    round_number=self.round_number,
                    turn_index=self.current_turn_index,
                    log_start_index=log_start,
                )

        context = self._build_turn_context(entity)
        if (
            not self.can_continue_turn()
            or not controller.can_continue_turn(entity, context)
        ):
            self.complete_current_turn()
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status=(
                    "encounter_ended"
                    if self.state is EncounterState.ENDED
                    else "advanced_autonomous"
                ),
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )

        with self.membership_execution():
            step = controller.execute_next_action(entity, context)
        if step.event is not None:
            deaths = self.check_deaths()
            if deaths and self.state is not EncounterState.ACTIVE:
                return AdvanceResult(
                    source_entity_uuid=self.uuid,
                    status="encounter_ended",
                    round_number=self.round_number,
                    turn_index=self.current_turn_index,
                    log_start_index=log_start,
                )
        current = self.get_current_entity()
        current_controller = self.get_current_controller()
        should_end = (
            step.end_turn
            or current is None
            or current.uuid != actor_uuid
            or current_controller is None
            or current_controller.uuid != controller.uuid
            or not self.can_continue_turn()
            or not controller.can_continue_turn(
                entity,
                self._build_turn_context(entity),
            )
        )
        if should_end:
            if (
                self.state is EncounterState.ACTIVE
                and self.turn_state is TurnState.IN_PROGRESS
                and current is not None
                and current.uuid == actor_uuid
            ):
                self.complete_current_turn()
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status=(
                    "encounter_ended"
                    if self.state is EncounterState.ENDED
                    else "advanced_autonomous"
                ),
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )
        return AdvanceResult(
            source_entity_uuid=self.uuid,
            status="autonomous_action_completed",
            entity_uuid=entity.uuid,
            entity_name=entity.name,
            round_number=self.round_number,
            turn_index=self.current_turn_index,
            log_start_index=log_start,
        )

    def build_current_turn_context(self) -> TurnContext:
        """Return the exact live context for the current in-progress actor."""
        if self.state is not EncounterState.ACTIVE:
            raise ValueError("encounter is not active")
        if self.turn_state is not TurnState.IN_PROGRESS:
            raise ValueError("encounter turn is not in progress")
        entity = self.get_current_entity()
        if entity is None:
            raise ValueError("encounter has no current actor")
        return self._build_turn_context(entity)

    def resolve_deferred_controller_step(
        self,
        *,
        entity_uuid: UUID,
        controller_uuid: UUID,
        step: ControllerStepResult,
    ) -> AdvanceResult:
        """Commit one already-executed deferred AI step against exact ownership."""
        log_start = self.combat_log_cursor
        entity = self.get_current_entity()
        controller = self.get_current_controller()
        if self.state is not EncounterState.ACTIVE:
            raise ValueError("encounter is not active")
        if self.turn_state is not TurnState.IN_PROGRESS:
            raise ValueError("deferred controller turn is not in progress")
        if entity is None or entity.uuid != entity_uuid:
            raise ValueError("deferred controller actor fence changed")
        if controller is None or controller.uuid != controller_uuid:
            raise ValueError("deferred controller ownership fence changed")
        if (
            controller.execution_mode
            is not ControllerExecutionMode.DEFERRED_AUTONOMOUS
        ):
            raise ValueError("controller is not deferred autonomous")

        if step.event is not None:
            deaths = self.check_deaths()
            if deaths and self.state is not EncounterState.ACTIVE:
                return AdvanceResult(
                    source_entity_uuid=self.uuid,
                    status="encounter_ended",
                    round_number=self.round_number,
                    turn_index=self.current_turn_index,
                    log_start_index=log_start,
                )

        context = self._build_turn_context(entity)
        should_end = (
            step.end_turn
            or not self.can_continue_turn()
            or not controller.can_continue_turn(entity, context)
        )
        if should_end:
            self.complete_current_turn()
            return AdvanceResult(
                source_entity_uuid=self.uuid,
                status=(
                    "encounter_ended"
                    if self.state is EncounterState.ENDED
                    else "advanced_autonomous"
                ),
                round_number=self.round_number,
                turn_index=self.current_turn_index,
                log_start_index=log_start,
            )
        return AdvanceResult(
            source_entity_uuid=self.uuid,
            status="deferred_action_completed",
            entity_uuid=entity.uuid,
            entity_name=entity.name,
            round_number=self.round_number,
            turn_index=self.current_turn_index,
            log_start_index=log_start,
        )

    def execute_action(
        self,
        entity_uuid: UUID,
        template_name: str,
        target_index: Optional[int] = None
    ) -> Optional[Event]:
        """
        Execute action for HTTP-based players.

        Uses template + index pattern for discovery/validation.
        Auto-captures to combat log.
        Checks for deaths after execution.

        Args:
            entity_uuid: UUID of the entity executing the action
            template_name: Name of the action template to execute
            target_index: Optional target index (required for ENTITY/POSITION actions)

        Returns:
            The resulting event, or None if action failed

        Raises:
            ValueError: If entity not found or action fails
        """
        entity = Entity.get(entity_uuid)
        if not entity:
            raise ValueError(f"Entity {entity_uuid} not found")

        with self.membership_execution():
            event = execute_by_index(entity, template_name, target_index or 0)
            _ = self.check_deaths()

        return event


def publish_controller_assignment(entity_uuid: UUID, previous: Controller | None, controller: Controller | None,
                                  previous_owner: UUID | None, owner: UUID | None,
                                  parent_event: Event | None) -> ControllerAssignmentChangedEvent:
    """Publish an already committed relationship, without executable controller handles."""
    changed = ControllerAssignmentChangedEvent(
        source_entity_uuid=entity_uuid, target_entity_uuid=entity_uuid, entity_uuid=entity_uuid,
        previous_controller_uuid=previous.uuid if previous is not None else None,
        controller_uuid=controller.uuid if controller is not None else None,
        previous_execution_mode=previous.execution_mode if previous is not None else None,
        execution_mode=controller.execution_mode if controller is not None else None,
        previous_external_owner_uuid=previous_owner, new_external_owner_uuid=owner,
        parent_event=parent_event.uuid if parent_event is not None else None,
        phase=EventPhase.COMPLETION, use_register=False)
    EventQueue.publish_completed_fact(changed)
    return changed


def publish_initiative_order(encounter: Encounter, previous: tuple[UUID, ...]) -> None:
    """The order's one publication after a join or a leave: its after-value, when it changed.

    The start order travels in `EncounterStartEvent`; this is the order's only other writer-side fact.
    """
    order = tuple(encounter.initiative_order)
    if order != previous:
        InitiativeOrderChangedEvent(source_entity_uuid=encounter.uuid, encounter_uuid=encounter.uuid,
                                    initiative_order=order, phase=EventPhase.COMPLETION)
