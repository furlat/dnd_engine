"""Live application composition and commands through existing engine owners.

This module owns no presentation state or clock. Callers capture each returned
operation before executing another command; the renderer never receives this
live session or its discovery templates.
"""

from dnd.types.position import WorldPosition
from dnd.world_facts import light_written

from dataclasses import dataclass, field, replace
from collections import OrderedDict
from uuid import UUID, uuid4

from dnd.action_dispatch import ActionDispatchResult, dispatch_available_action
from dnd.actions_functional import (get_available_actions, get_extra_position_options, is_free_aim, free_aim_target,
    preview_available_selection, secondary_candidates, selection_admission_error)
from dnd.ai.runtime.controller import NativeAIController
from dnd.ai.feedback import NativeAIDecisionOutcome
from dnd.ai.instrumentation import AIExecutionPhase
from dnd.ai.policies.basic import BASIC_POLICY_ID
from dnd.ai.seat_policy import SeatDecisionInput, preview_selections
from dnd.ai.runtime.action_semantics import clear_action_semantics_cache
from dnd.content.characters.premades import (
    FIGHTER_PREMADE_ID, SORCERER_PREMADE_ID, create_premade_character,
)
from dnd.characters.mastery import study_spell_mastery,SpellMasteryStudy
from dnd.content.characters.spellcasting_grants import change_prepared_spells
from dnd.types.character_progression import PreparedSpellSelection
from dnd.content.characters.builds import CharacterBuild, create_character, resolve_character_build
from dnd.content_system.creature_materialization import materialize_creature
from dnd.content_system.runtime import SERVER_CONTENT_SYSTEM_RUNTIME
from dnd.controller import CodexController, ControllerExecutionMode, ControllerStepResult, HumanController
from dnd.core.base_actions import AvailableActionInfo, AvailableActionsResult, AvailableTarget, TargetType
from dnd.core.equipment_types import EquipmentSlot
from dnd.blocks.equipment import EquippableItem
from dnd.actor_sheets import PublishedSheets, forget_actor_sheet, publish_actor_sheets
from dnd.player.audience import PlayerAudience, SeatAssignment, assign_control
from dnd.player.commands import ActionSelection, CommandRejected
from dnd.player.selection import selection_target_pool
from dnd.player.choices import PlayerChoices, PlayerSelectionPreview
from dnd.player.choice_projection import project_choices, project_selection_preview
from dnd.player.navigation import add_known_approach_routes
from dnd.core.combat_log import CombatLogEntry
from typing import Callable
from dnd.core.content.encounters import EncounterRecipe, RosterControllerKind
from dnd.core.content.materialization import CreatureDeploymentRole, CreaturePossessionMode
from dnd.core.events import (ControllerAssignmentChangedEvent, Event, EventPhase, EventQueue, EventType, SpatialChangeEvent,
    SpatialChangeType)
from dnd.encounter import AdvanceResult, Encounter, EncounterState, TurnState
from dnd.entity import Entity
from dnd.game import Game
from dnd.monsters.bestiary_content import BESTIARY_CREATURE_RECIPES_BY_ID
from dnd.reactions import add_opportunity_attack_handler
from dnd.runtime_reset import reset_engine_runtime
from dnd.summoning.system import SummoningSystem, bind_summoning
from dnd.scenarios.battlefield_catalog import BuiltBattlefield, build_battlefield
from dnd.scenarios.encounter_assembler import assemble_encounter_recipe
from dnd.scenarios.encounter_catalog import encounter_recipe


@dataclass(slots=True)
class DiscoveryCache:
    """One application-owned discovery epoch, never exposed to a view."""

    generation: int = 0
    seat_generations: dict[str, int] = field(default_factory=dict)
    cursor: int = -1
    revision: int = 0
    discovery_revision: int = -1
    seat_id: str | None = None
    force_attack: bool = False
    original: AvailableActionsResult | None = None
    compact: PlayerChoices | None = None
    # The compact choices' wire encoding, made at most once per discovery.
    compact_json: bytes | None = None
    rich_complete: bool = False
    # Projected previews by (row, selected indices/coordinates, extra positions,
    # prefer_safe, include_aoe_effects, cast_at_level); frozen and never copied.
    previews: OrderedDict[
        tuple[int, tuple[tuple[int, WorldPosition | None], ...], tuple[WorldPosition, ...], bool, bool, int | None],
        PlayerSelectionPreview] = field(default_factory=OrderedDict)


@dataclass(slots=True)
class LogCapture:
    """One original evidence buffer shared by all authorized audiences."""

    log_appends: list[tuple[int, CombatLogEntry]] = field(default_factory=list)
    log_cursors: list[tuple[int, int]] = field(default_factory=list)
    log_listener: Callable[[Encounter, int, CombatLogEntry, Event], None] | None = None


@dataclass(frozen=True, slots=True)
class Session:
    """One native world with external and AI player seats."""

    game: Game
    encounter: Encounter
    battlefield: BuiltBattlefield
    # Initial external party only. Current authority is held by seats.
    player_uuids: tuple[UUID, ...]
    ai_controllers: tuple[NativeAIController, ...]
    summoning: SummoningSystem | None = None
    # The sheet publisher's record (dnd/actor_sheets.py), published by `publish_sheets` only.
    sheets: PublishedSheets = field(default_factory=PublishedSheets)
    discovery: DiscoveryCache = field(default_factory=DiscoveryCache)
    seats: dict[str, PlayerAudience] = field(default_factory=dict)
    ai_seats: dict[str, PlayerAudience] = field(default_factory=dict)
    orphan_controllers: dict[str, NativeAIController] = field(default_factory=dict)
    logs: LogCapture = field(default_factory=LogCapture)
    control_listener: Callable[[Event], None] | None = None


@dataclass(frozen=True, slots=True)
class Operation:
    """Actual terminal roots, in completion order, ready for immediate capture.

    An operation may complete several independent roots. It does not merge them
    into a synthetic lineage, and retains cancellations for explicit coverage.
    """

    start_cursor: int
    end_cursor: int
    roots: tuple[Event, ...]
    boundary: AdvanceResult | None = None
    original_logs: tuple[tuple[int, CombatLogEntry], ...] = ()
    # A cursor includes exactly the native events stored before the log callback.
    original_log_cursors: tuple[tuple[int, int], ...] = ()
    action_result: ActionDispatchResult | None = None


def publish_sheets(session: Session) -> None:
    """Every controlled actor's sheet, at session startup and the end of every operation."""
    publish_actor_sheets(session.sheets, session.game, tuple(dict.fromkeys(
        identity for seats in (session.seats, session.ai_seats) for audience in seats.values()
        for identity in audience.controlled
        if identity in session.game.entities)))


def _start_session(session: Session,
                   ai_controller_factory: Callable[..., NativeAIController] = NativeAIController.create) -> Session:
    """Bind the session's log capture and publish its first sheets."""
    for controller in session.ai_controllers:
        controlled = tuple(identity for identity, combatant in session.encounter.combatants.items()
            if combatant.controller_uuid == controller.uuid)
        if controlled:
            session.ai_seats[controller.assignment_id] = PlayerAudience(controlled, controlled)
    def capture(encounter: Encounter, index: int, entry: CombatLogEntry, event: Event) -> None:
        if encounter is not session.encounter or (event.context or {}).get("combat_log_origin") != "standalone":
            return
        session.logs.log_appends.append((index, entry.model_copy(deep=True)))
        session.logs.log_cursors.append((index, EventQueue.event_cursor()))
    session.logs.log_listener = capture
    Encounter.add_combat_log_listener(capture)
    # Passive storage notification keeps live admission in step even if a later
    # participant fails after the native assignment has already committed.
    discovery, sheets = session.discovery, session.sheets
    def control_changed(event: Event) -> None:
        if not isinstance(event, ControllerAssignmentChangedEvent):
            return
        changed = False
        # A prepared controller owns no seat until its assignment commits. Canceled
        # preparations are released by summoning without leaving application state.
        for seat, controller in tuple(session.orphan_controllers.items()):
            if (controller.uuid == event.previous_controller_uuid
                    and controller.source_entity_uuid == event.entity_uuid
                    and event.controller_uuid != controller.uuid):
                del session.orphan_controllers[seat]
                del session.ai_seats[seat]
                discovery.seat_generations.pop(seat, None)
                if discovery.seat_id == seat:
                    discovery.seat_id = None
                    discovery.original = discovery.compact = discovery.compact_json = None
                    discovery.rich_complete = False
                    discovery.cursor = discovery.discovery_revision = -1
                changed = True
        for seats in (session.seats, session.ai_seats):
            for seat, audience in seats.items():
                updated = assign_control(audience, event.entity_uuid,
                    event.previous_external_owner_uuid, event.new_external_owner_uuid)
                if updated is not audience:
                    seats[seat] = updated
                    changed = True
        if (event.execution_mode is ControllerExecutionMode.DEFERRED_AUTONOMOUS
                and event.new_external_owner_uuid is None
                and all(controller.uuid != event.controller_uuid for controller in session.ai_controllers)):
            # Deferred assignments in this composition are made by its AI factory.
            controller = NativeAIController.get(event.controller_uuid)
            if controller is None:
                raise RuntimeError("Committed AI assignment has no controller")
            seat = controller.assignment_id
            session.orphan_controllers[seat] = controller
            session.ai_seats[seat] = PlayerAudience((event.entity_uuid,), (event.entity_uuid,))
            changed = True
        if changed:
            if not any(audience.controls(event.entity_uuid)
                    for seats in (session.seats, session.ai_seats) for audience in seats.values()):
                forget_actor_sheet(sheets, event.entity_uuid)
            discovery.revision += 1
            discovery.previews.clear()
    EventQueue.add_on_event_callback(control_changed,
        event_types={EventType.CONTROLLER_ASSIGNMENT_CHANGED}, phases={EventPhase.COMPLETION})
    def spawn_controller(entity: Entity) -> NativeAIController:
        return ai_controller_factory(source_entity_uuid=entity.uuid, game_id=str(session.encounter.uuid),
            assignment_id=f"{session.encounter.uuid}:orphan:{entity.uuid}", policy_id=BASIC_POLICY_ID)
    summoning = bind_summoning(session.game, session.encounter, spawn_controller)
    publish_sheets(session)
    return replace(session, control_listener=control_changed, summoning=summoning)


def create_session(
    *,
    encounter_id: str | None = None,
    battlefield_id: str = "battlefield.open_floor_bright",
    player_positions: tuple[WorldPosition, WorldPosition] = ((10, 10, 0), (10, 12, 0)),
    enemy_positions: tuple[WorldPosition, WorldPosition] = ((14, 10, 0), (14, 12, 0)),
    player_builds: tuple[CharacterBuild, ...] | None = None,
) -> Session:
    """Compose a new encounter, stopping before its first turn or AI decision.

    Content bootstrap belongs to the composition entry. Dice use the live RNG;
    a test or authored replay may supply a seed outside this function.
    """
    SERVER_CONTENT_SYSTEM_RUNTIME.require()
    if player_builds is not None:
        if not 1 <= len(player_builds) <= len(player_positions):
            raise ValueError("Choose one or two player characters")
        for build in player_builds:
            resolve_character_build(build)
        if encounter_id is not None:
            raise ValueError("Custom party deployment requires the skirmish encounter")
    reset_engine_runtime()
    if encounter_id is not None:
        return _create_authored_session(encounter_id)
    battlefield = build_battlefield(battlefield_id)
    game = Game()
    players = (tuple(create_character(build, faction="heroes", position=position)
                     for build, position in zip(player_builds, player_positions))
               if player_builds is not None else
               tuple(create_premade_character(identity, faction="heroes", position=position)
                     for identity, position in zip((FIGHTER_PREMADE_ID, SORCERER_PREMADE_ID), player_positions)))
    enemies = tuple(materialize_creature(
        BESTIARY_CREATURE_RECIPES_BY_ID["goblin"],
        runtime_entity_uuid=uuid4(), display_name=f"Goblin {index + 1}",
        faction="enemies", position=position,
        deployment_role=CreatureDeploymentRole(role_id=f"encounter.enemy_{index + 1}"),
        possession_mode=CreaturePossessionMode.INCLUDE_DEFAULT_POSSESSIONS,
    ) for index, position in enumerate(enemy_positions))
    # Direct characters already publish their complete birth. Creature factories
    # leave that commit to composition, after their canonical loadout is ready.
    for enemy in enemies:
        enemy.compose_entity()
    actors = (*players, *enemies)
    for actor in actors:
        add_opportunity_attack_handler(actor)
        game.deploy_entity(actor, actor.position)
    Entity.update_all_entities_senses()
    encounter = Encounter(name="Goblin skirmish", source_entity_uuid=uuid4())
    enemy_controller = NativeAIController.create(
        source_entity_uuid=enemies[0].uuid,
        game_id=str(encounter.uuid), assignment_id=f"{encounter.uuid}:enemies",
    )
    for player in players:
        encounter.add_combatant(player, HumanController(source_entity_uuid=player.uuid))
    for enemy in enemies:
        encounter.add_combatant(enemy, enemy_controller)
    encounter.start_encounter()
    return _start_session(Session(game, encounter, battlefield, tuple(player.uuid for player in players), (enemy_controller,),
                   seats={"party": PlayerAudience(
                       tuple(player.uuid for player in players), tuple(player.uuid for player in players))}))


def _create_authored_session(encounter_id: str) -> Session:
    return create_authored_session(encounter_recipe(encounter_id))


def create_authored_session(recipe: EncounterRecipe, *,
                            seat_assignments: tuple[SeatAssignment, ...] | None = None,
                            ai_controller_factory: Callable[..., NativeAIController] = NativeAIController.create) -> Session:
    """Resolve existing member controller overrides, then bind external seats."""
    # Seat admission depends only on authored addresses. Reject it before
    # materialization can publish births, deploy objects or consume dice.
    members: set[tuple[str, str]] = set()
    external_addresses: set[tuple[str, str]] = set()
    external_modes: dict[tuple[str, str], RosterControllerKind] = {}
    external_groups: dict[str, list[tuple[str, str]]] = {}
    ai_addresses: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for slot in recipe.roster_slots:
        defaults = slot.controller_defaults
        overrides = {row.member_id: row for row in defaults.member_overrides}
        for member in slot.roster.members:
            address = slot.roster_slot_id, member.member_id
            members.add(address)
            mode = overrides.get(address[1], defaults)
            if mode.controller is RosterControllerKind.AI:
                assert mode.policy_id is not None
                ai_addresses.setdefault((slot.roster_slot_id, mode.policy_id), []).append(address)
            else:
                external_addresses.add(address)
                external_modes[address] = mode.controller
                external_groups.setdefault(defaults.participant_name, []).append(address)
    assignments = seat_assignments if seat_assignments is not None else tuple(
        SeatAssignment(name, tuple(addresses)) for name, addresses in external_groups.items())
    seat_ids: set[str] = set()
    owned: set[tuple[str, str]] = set()
    for seat in assignments:
        if not seat.seat_id or seat.seat_id in seat_ids or not seat.controlled:
            raise ValueError("Each external seat needs a unique identity and controlled members")
        addresses = set(seat.controlled)
        if len(addresses) != len(seat.controlled) or owned & addresses or not addresses <= external_addresses:
            raise ValueError("External members must be uniquely owned; AI members cannot receive a seat")
        observers = seat.observers if seat.observers is not None else seat.controlled
        if not observers or len(set(observers)) != len(observers) or not set(observers) <= members:
            raise ValueError("Seat observers must name distinct existing roster members")
        seat_ids.add(seat.seat_id)
        owned.update(addresses)
    if owned != external_addresses or (not seat_ids and not ai_addresses):
        raise ValueError("Every externally driven member requires exactly one seat")

    game = Game()
    assembled = assemble_encounter_recipe(recipe, game=game, start_encounter=False)
    encounter = assembled.encounter
    external = {address: actor for address, actor in assembled.entities_by_member_address.items()
                if address in external_addresses}
    seats = {seat.seat_id: PlayerAudience(tuple(external[address].uuid for address in seat.controlled),
        tuple(assembled.entities_by_member_address[address].uuid
            for address in (seat.observers if seat.observers is not None else seat.controlled)))
        for seat in assignments}
    controllers = []
    for (slot_id, policy), addresses in ai_addresses.items():
        actors = [assembled.entities_by_member_address[address] for address in addresses]
        controller = ai_controller_factory(source_entity_uuid=actors[0].uuid,
            game_id=str(encounter.uuid), assignment_id=f"{encounter.uuid}:{slot_id}:{policy}",
            policy_id=policy)
        controllers.append(controller)
        for actor in actors:
            encounter.set_controller_for(actor.uuid, controller)
    for address, actor in external.items():
        external_controller = (CodexController(source_entity_uuid=actor.uuid)
            if external_modes[address] is RosterControllerKind.CODEX
            else HumanController(source_entity_uuid=actor.uuid))
        encounter.set_controller_for(actor.uuid, external_controller)
    encounter.start_encounter()
    return _start_session(Session(game, encounter, assembled.battlefield,
        tuple(actor.uuid for actor in external.values()), tuple(controllers), seats=seats), ai_controller_factory)


def _current_player(session: Session, actor_uuid: UUID) -> Entity:
    encounter = session.encounter
    controlled = any(audience.controls(actor_uuid) for seats in (session.seats, session.ai_seats)
        for audience in seats.values())
    if encounter.state is EncounterState.ENDED and controlled:
        actor = session.game.entities.get(actor_uuid)
        if actor is not None and actor.active_encounter_uuid is None:
            return actor
    actor = encounter.get_current_entity()
    controller = encounter.get_current_controller()
    if (encounter.state is not EncounterState.ACTIVE
            or encounter.turn_state is not TurnState.IN_PROGRESS
            or not controlled
            or actor is None or actor.uuid != actor_uuid
            or controller is None
            or controller.execution_mode not in (ControllerExecutionMode.EXTERNAL, ControllerExecutionMode.DEFERRED_AUTONOMOUS)):
        raise CommandRejected("the selected actor does not own the current seat turn")
    return actor


def _player_choices_for_transport(session: Session, actor_uuid: UUID, *, force_attack: bool = False,
                                  seat_id: str | None = None) -> PlayerChoices:
    """Worker-owned snapshot, encoded immediately; public callers use rich copies."""
    actor = _current_player(session, actor_uuid)
    seat_id = seat_id or next(key for seats in (session.seats, session.ai_seats)
        for key, audience in seats.items() if audience.controls(actor_uuid))
    audience = session.seats.get(seat_id) or session.ai_seats.get(seat_id)
    if audience is None or not audience.controls(actor_uuid):
        raise CommandRejected("This actor is not controlled by this seat")
    return _choices_for_authorized_actor(session, actor, seat_id, force_attack=force_attack)


def _choices_for_authorized_actor(session: Session, actor: Entity, seat_id: str, *,
                                  force_attack: bool = False) -> PlayerChoices:
    """Immediate serial query after turn and seat authorization; retains no authorization state."""
    actor_uuid = actor.uuid
    cache = session.discovery
    if (cache.compact is not None and cache.compact.entity_uuid == actor_uuid
            and cache.seat_id == seat_id and cache.force_attack == force_attack
            and cache.discovery_revision == cache.revision and cache.cursor == EventQueue.event_cursor()):
        return cache.compact
    generation = cache.seat_generations.get(seat_id, 0) + 1
    if generation > (1 << 53) - 1:
        raise OverflowError("Discovery counter capacity exhausted")
    original = get_available_actions(actor, target_filter="all" if force_attack else "enemies", include_aoe_preview=False)
    original.discovery_generation = generation
    for index, row in enumerate(original.all_actions):
        row.discovery_generation = generation
        row.discovery_index = index
        row.discovery_runtime = EventQueue.generation_id()
        row.discovery_actor_uuid = actor.uuid
    # Discovery rows are fresh per call and their targets are never mutated
    # afterwards, so the native result itself is retained (plan PD2).
    compact = add_known_approach_routes(actor, project_choices(original, actor.position))
    cache.generation = generation
    cache.seat_generations[seat_id] = generation
    cache.original, cache.compact, cache.compact_json = original, compact, None
    cache.rich_complete = False
    cache.cursor = EventQueue.event_cursor()
    cache.discovery_revision = cache.revision
    cache.seat_id = seat_id
    cache.force_attack = force_attack
    cache.previews.clear()
    return compact


def encoded_player_choices(session: Session, choices: PlayerChoices) -> bytes:
    """The wire encoding of these retained compact choices, encoded once per discovery (plan PD2)."""
    cache = session.discovery
    if cache.compact is not choices:
        raise ValueError("These choices are not the retained discovery")
    if cache.compact_json is None:
        cache.compact_json = choices.model_dump_json().encode()
    return cache.compact_json


def discover_player_actions(session: Session, actor_uuid: UUID, *, force_attack: bool = False,
                            seat_id: str | None = None) -> AvailableActionsResult:
    """Detached rich native values, enriched within the same admission generation."""
    _player_choices_for_transport(session, actor_uuid, force_attack=force_attack, seat_id=seat_id)
    cache = session.discovery
    original = cache.original
    assert original is not None
    if not cache.rich_complete:
        actor = _current_player(session, actor_uuid)
        scan = None
        enriched: dict[int, AvailableTarget] = {}
        for row in original.all_actions:
            if row.target_type == TargetType.POSITION_AOE and row.execution_template is not None:
                targets = []
                for target in row.valid_targets:
                    if target.affected_positions is None:
                        ready = enriched.get(id(target))
                        if ready is None:
                            if scan is None:
                                scan = actor.action_scan(subjective=True)
                            ready = actor.preview_aoe_target(row.execution_template, target,
                                scan=scan, include_dead=row._aoe_include_dead)
                            enriched[id(target)] = ready
                        targets.append(ready)
                    else:
                        targets.append(target)
                row.valid_targets = targets
        cache.rich_complete = True
    return AvailableActionsResult.model_validate(original.model_dump())


def _retained_row(session: Session, action: AvailableActionInfo) -> AvailableActionInfo:
    cache = session.discovery
    if (cache.original is None
            or action.discovery_actor_uuid != cache.original.entity_uuid
            or action.discovery_runtime != EventQueue.generation_id()
            or action.discovery_generation != cache.generation
            or cache.cursor != EventQueue.event_cursor()
            or cache.discovery_revision != cache.revision):
        raise CommandRejected("This selection is stale; choose again")
    if not 0 <= action.discovery_index < len(cache.original.all_actions):
        raise CommandRejected("Selection does not belong to the current discovery")
    return cache.original.all_actions[action.discovery_index]


def selected_player_action(session: Session, seat: str, actor: UUID, generation: int, selection: ActionSelection):
    cache = session.discovery
    choices = cache.original
    if (cache.seat_id != seat or cache.generation != generation or cache.revision != cache.discovery_revision
            or cache.cursor != EventQueue.event_cursor() or choices is None or choices.entity_uuid != actor):
        raise CommandRejected('stale_discovery')
    if not 0 <= selection.action_index < len(choices.all_actions):
        raise CommandRejected('invalid_selection')
    row = choices.all_actions[selection.action_index]
    if row.position_region is not None and not selection.target_indices:
        # A free aim: the first position is the aim, validated when previewed or executed.
        if not selection.extra_target_positions:
            raise CommandRejected('invalid_selection')
        return row, (free_aim_target(row, selection.extra_target_positions[0]),), selection.extra_target_positions[1:]
    pool = {target.index: target for target in selection_target_pool(
        session.game.entities[actor], row, selection.target_indices)}
    if any(index < 0 or index not in pool for index in selection.target_indices):
        raise CommandRejected('invalid_selection')
    return row, tuple(pool[index] for index in selection.target_indices), selection.extra_target_positions



def preview_player_choice(session: Session, seat: str, actor: UUID, generation: int,
                          selection: ActionSelection) -> PlayerSelectionPreview:
    row, selected, positions = selected_player_action(session, seat, actor, generation, selection)
    return preview_player_selection(session, actor, row, selected, positions,
        prefer_safe=selection.prefer_safe, cast_at_level=selection.cast_at_level)


def execute_player_choice(session: Session, seat: str, actor: UUID, generation: int,
                          selection: ActionSelection) -> Operation:
    row, selected, positions = selected_player_action(session, seat, actor, generation, selection)
    if not selected or any(target.target_uuid is None for target in selected[1:]):
        raise CommandRejected('invalid_selection')
    return execute_player_action(session, actor, row, selected[0],
        extra_target_uuids=tuple(target.target_uuid for target in selected[1:]),
        extra_target_positions=positions, prefer_safe=selection.prefer_safe,
        cast_at_level=selection.cast_at_level)


def preview_player_selection(session: Session, actor_uuid: UUID, action: AvailableActionInfo,
                             selected: tuple[AvailableTarget, ...] = (),
                             positions: tuple[WorldPosition, ...] = (), *,
                             prefer_safe: bool = True, include_aoe_effects: bool = True,
                             cast_at_level: int | None = None) -> PlayerSelectionPreview:
    """The projected preview of one ordered selection, cached per discovery as its frozen projection."""
    actor = _current_player(session, actor_uuid)
    original = _retained_row(session, action)
    # Free aims share one synthetic index; their coordinates distinguish them.
    key = (original.discovery_index,
           tuple((target.index, target.position) for target in selected), positions,
           prefer_safe, include_aoe_effects, cast_at_level)
    cache = session.discovery.previews
    projected = cache.get(key)
    if projected is not None:
        cache.move_to_end(key)
        return projected
    primary = next((target for target in original.valid_targets if selected and target.index == selected[0].index),
                   selected[0] if selected and is_free_aim(original, selected[0]) else None)
    # The row's targets, then anything else the actor perceives, by the same
    # numbering preview offers them (secondaries are picked on demand, plan §14.4).
    pool = (secondary_candidates(actor, original, actor.action_scan(subjective=True))
            if selected[1:] else ())
    by_index = {target.index: target for target in pool}
    if any(chosen.index not in by_index for chosen in selected[1:]):
        raise CommandRejected("This allocation is not admitted")
    retained = (() if primary is None else (primary, *tuple(
        by_index[chosen.index] for chosen in selected[1:])))
    if selected and primary is None:
        raise CommandRejected("This target is not admitted")
    if positions and original.position_selection is None:
        raise CommandRejected("This action does not select additional positions")
    projected = project_selection_preview(preview_available_selection(actor, original, retained, positions,
        prefer_safe=prefer_safe, include_aoe_effects=include_aoe_effects, cast_at_level=cast_at_level))
    if len(cache) >= 128:
        cache.popitem(last=False)
    cache[key] = projected
    return projected


def operation_roots(start_cursor: int, end_cursor: int) -> tuple[Event, ...]:
    """An interval's root lineages, each by its terminal version (completed or canceled), in completion order:
    what an operation captures."""
    terminal = {event.lineage_uuid: (index, event)
        for index, event in EventQueue.iter_events_since(start_cursor)
        if index <= end_cursor and event.parent_lineage is None
        and event.phase in (EventPhase.COMPLETION, EventPhase.CANCEL)}
    return tuple(event for _, event in sorted(terminal.values(), key=lambda row: row[0]))


def operation_light(start_cursor: int, end_cursor: int) -> set[WorldPosition]:
    """The cells an interval's completed light facts name (`light_written`): the cells whose objective light an
    operation changed, as the session world's fold reads them."""
    return {position for index, event in EventQueue.iter_events_since(start_cursor)
            if index < end_cursor and isinstance(event, SpatialChangeEvent) and not event.canceled
            and event.phase is EventPhase.COMPLETION and event.change_type is SpatialChangeType.LIGHT_CHANGED
            for position in light_written(event)}


def _operation(session: Session, start_cursor: int, boundary: AdvanceResult | None = None) -> Operation:
    # Outside combat there is no retained turn to spend or end. Each bounded
    # operation closes its ordinary turn budget, without a rest or effect tick.
    if session.encounter.state is EncounterState.ENDED:
        for identity in dict.fromkeys(identity for audience in session.seats.values() for identity in audience.controlled):
            actor = session.game.entities.get(identity)
            if actor is not None:
                actor.action_economy.reset_all_costs()
    publish_sheets(session)
    end_cursor = EventQueue.event_cursor()
    session.discovery.revision += 1
    session.discovery.previews.clear()
    roots = operation_roots(start_cursor, end_cursor)
    originals = tuple(session.logs.log_appends)
    session.logs.log_appends.clear()
    log_cursors = tuple(session.logs.log_cursors)
    session.logs.log_cursors.clear()
    return Operation(start_cursor, end_cursor, roots, boundary, originals, log_cursors)


def execute_player_action(
    session: Session,
    actor_uuid: UUID,
    action: AvailableActionInfo,
    target: AvailableTarget,
    *,
    extra_target_uuids: tuple[UUID, ...] = (),
    extra_target_positions: tuple[WorldPosition, ...] = (),
    prefer_safe: bool = True,
    cast_at_level: int | None = None,
) -> Operation:
    """Submit the current external actor's exact discovered choice to the rules engine."""
    actor = _current_player(session, actor_uuid)
    original = _retained_row(session, action)
    retained = next((candidate for candidate in original.valid_targets if candidate.index == target.index),
                    target if is_free_aim(original, target) else None)
    if retained is None:
        raise CommandRejected("selected target does not belong to the discovered action")
    pool = (secondary_candidates(actor, original, actor.action_scan(subjective=True))
            if extra_target_uuids else ())
    by_uuid = {candidate.target_uuid: candidate for candidate in pool}
    if any(identity not in by_uuid for identity in extra_target_uuids):
        raise CommandRejected("This allocation is not admitted")
    selected = (retained, *(by_uuid[identity] for identity in extra_target_uuids))
    if extra_target_positions and original.position_selection is None:
        raise CommandRejected("This action does not select additional positions")
    # The bare admission of the selection (plan PD2); preview's display work is not repeated.
    reason = selection_admission_error(actor, original, selected, extra_target_positions, cast_at_level=cast_at_level)
    if reason is not None:
        raise CommandRejected(reason)
    start = EventQueue.event_cursor()
    dispatched = dispatch_available_action(
        actor, action_info=original, target=retained,
        extra_target_uuids=tuple(str(identity) for identity in extra_target_uuids),
        extra_target_positions=extra_target_positions,
        prefer_safe=prefer_safe,
        cast_at_level=cast_at_level,
    )
    session.encounter.check_deaths()
    return replace(_operation(session, start), action_result=dispatched)


def player_position_options(
    session: Session, actor_uuid: UUID, action: AvailableActionInfo,
    target: AvailableTarget, selected: tuple[WorldPosition, ...] = (),
) -> tuple[WorldPosition, ...]:
    """Disclose the engine-admitted next vertices for one current external choice."""
    actor = _current_player(session, actor_uuid)
    original = _retained_row(session, action)
    retained = next((candidate for candidate in original.valid_targets if candidate.index == target.index), None)
    if retained is None:
        raise CommandRejected("selected target does not belong to the discovered action")
    if original.position_selection is None or original.position_selection.kind not in ("path", "entity_destination"):
        return ()
    return tuple(get_extra_position_options(actor, original, retained, list(selected)))


def equip_player_item(session: Session, actor_uuid: UUID, item_uuid: UUID,
                      slot: EquipmentSlot | None = None) -> Operation:
    actor = _current_player(session, actor_uuid)
    if not actor.can_take_actions():
        raise CommandRejected("This character cannot change equipment right now")
    item = actor.inventory.items.get(item_uuid)
    if not isinstance(item, EquippableItem) or not actor.is_inventory_item_equippable(item_uuid):
        raise CommandRejected("This inventory item cannot be equipped")
    # This native resolver is pure; malformed slots must be refused before any event.
    try:
        actor.equipment.resolve_equipment_slot(item, slot)
    except ValueError as error:
        raise CommandRejected(str(error)) from error
    start = EventQueue.event_cursor()
    if not actor.equip_item(item_uuid, slot):
        raise CommandRejected("This equipment change is not admitted")
    return _operation(session, start)


def unequip_player_item(session: Session, actor_uuid: UUID, slot: EquipmentSlot,
                        *, allow_ground_fallback: bool = False) -> Operation:
    actor = _current_player(session, actor_uuid)
    if not actor.can_take_actions():
        raise CommandRejected("This character cannot change equipment right now")
    start = EventQueue.event_cursor()
    if actor.unequip_item(slot, allow_ground_fallback=allow_ground_fallback) is None:
        raise CommandRejected("Cannot move this equipment into inventory")
    return _operation(session, start)


def prepare_player_spells(session: Session, actor_uuid: UUID, selection: PreparedSpellSelection) -> Operation:
    actor = session.game.entities.get(actor_uuid)
    if actor is None or not any(audience.controls(actor_uuid) for audience in session.seats.values()):
        raise CommandRejected("This actor is not an admitted player character")
    start = EventQueue.event_cursor()
    try:
        change_prepared_spells(actor, selection)
    except (ValueError, RuntimeError) as error:
        raise CommandRejected("invalid_selection") from error
    return _operation(session, start)


def study_player_spell_mastery(session: Session, actor_uuid: UUID, selection: SpellMasteryStudy) -> Operation:
    actor=session.game.entities.get(actor_uuid)
    if actor is None or not any(audience.controls(actor_uuid) for audience in session.seats.values()):
        raise CommandRejected("This actor is not an admitted player character")
    start=EventQueue.event_cursor()
    try:
        study_spell_mastery(actor,selection)
    except (ValueError,RuntimeError) as error:
        raise CommandRejected("invalid_selection") from error
    return _operation(session,start)


def toggle_player_handler(session: Session, actor_uuid: UUID, handler_uuid: UUID, enabled: bool) -> Operation:
    actor = _current_player(session, actor_uuid)
    if not any(row.uuid == handler_uuid for row in actor.get_player_toggleable_handler_infos()):
        raise CommandRejected("This reaction preference is not admitted")
    start = EventQueue.event_cursor()
    if not actor.set_handler_enabled_by_uuid(handler_uuid, enabled):
        raise CommandRejected("This reaction preference is not available")
    session.discovery.cursor = -1
    session.discovery.previews.clear()
    return _operation(session, start)


def end_player_turn(session: Session, actor_uuid: UUID) -> Operation:
    """End this external turn without starting the next actor's decision."""
    if session.encounter.state is not EncounterState.ACTIVE:
        raise CommandRejected("not_your_turn")
    _current_player(session, actor_uuid)
    start = EventQueue.event_cursor()
    session.encounter.complete_current_turn()
    return _operation(session, start)


def advance_controller(session: Session) -> Operation:
    """Run one engine decision or expose its existing external/end boundary."""
    encounter = session.encounter
    controller = encounter.get_current_controller()
    if (encounter.state is EncounterState.ACTIVE and encounter.turn_state is TurnState.IN_PROGRESS
            and isinstance(controller, NativeAIController)):
        return _advance_ai_seat(session, controller)
    start = EventQueue.event_cursor()
    return _operation(session, start, encounter.advance_one_controller_action_boundary())


def _advance_ai_seat(session: Session, controller: NativeAIController) -> Operation:
    """The turn start has already been captured; choose and use the ordinary seat command."""
    encounter = session.encounter
    actor = encounter.get_current_entity()
    assert actor is not None
    state = controller.seat_state()
    if (state.current_actor_uuid != actor.uuid
            or state.current_turn_execution_id != encounter.current_turn_execution_id):
        raise RuntimeError('Capture the AI turn start before requesting its decision')
    context = controller.assignment.begin_decision(state)
    with controller.instrumentation.measure(context=context, phase=AIExecutionPhase.DECISION_TOTAL):
        with controller.instrumentation.measure(context=context, phase=AIExecutionPhase.STATE_PROJECTION):
            choices = _player_choices_for_transport(session, actor.uuid, seat_id=controller.assignment_id)
            previews = {selection: preview_player_choice(session, controller.assignment_id, actor.uuid,
                choices.discovery_generation, selection) for selection in preview_selections(choices)}
        start = EventQueue.event_cursor()
        try:
            selection = controller.assignment.decide(SeatDecisionInput(state, choices, previews))
            if selection is None:
                controller.assignment.resolve(NativeAIDecisionOutcome.END_TURN)
                return end_player_turn(session, actor.uuid)
            with controller.instrumentation.measure(context=context, phase=AIExecutionPhase.ACTION_EXECUTION):
                operation = execute_player_choice(session, controller.assignment_id, actor.uuid,
                    choices.discovery_generation, selection)
        except CommandRejected as error:
            controller.assignment.resolve(NativeAIDecisionOutcome.REJECTED, error=error)
            return end_player_turn(session, actor.uuid)
        result = operation.action_result
        assert result is not None
        event = result.event
        canceled = result.canceled
        ended = controller.assignment.resolve(NativeAIDecisionOutcome.CANCELED if canceled
            else NativeAIDecisionOutcome.EXECUTED, event_uuid=event.uuid if event is not None else None)
        if (encounter.state is not EncounterState.ACTIVE or encounter.get_current_entity() is not actor
                or encounter.turn_state is not TurnState.IN_PROGRESS):
            return operation
        boundary = encounter.resolve_deferred_controller_step(entity_uuid=actor.uuid,
            controller_uuid=controller.uuid, step=ControllerStepResult(event=event, end_turn=ended))
        if EventQueue.event_cursor() == operation.end_cursor:
            return replace(operation, boundary=boundary)
        tail = _operation(session, operation.end_cursor, boundary)
        return Operation(start, tail.end_cursor, operation.roots + tail.roots, boundary,
            operation.original_logs + tail.original_logs,
            operation.original_log_cursors + tail.original_log_cursors, action_result=result)


def close_session(session: Session) -> None:
    """Release native controller ownership before removing world deployment."""
    if session.control_listener is not None:
        EventQueue.remove_on_event_callback(session.control_listener)
    if session.logs.log_listener is not None:
        Encounter.remove_combat_log_listener(session.logs.log_listener)
    for controller in (*session.ai_controllers, *session.orphan_controllers.values()):
        controller.close()
    session.game.close()
    clear_action_semantics_cache()
