"""The bundled policy over the same state, choices and previews as a player.

The session supplies these values and executes the returned selection. This
module neither discovers actions nor reads native actors or event history.
"""

from dataclasses import dataclass

from dnd.ai.contracts.semantics import ActionSemantics, ActionTag, EffectOperation
from dnd.ai.policies.basic import (
    BASIC_POLICY_DESCRIPTOR, BasicPolicy, BasicPolicyMemory, _BasicRowFact,
    _MOVEMENT_TAGS, _NONREPEATABLE_TAGS, _defense_value,
    _has_positive_policy_utility, _remember_bounded, reduce_basic_feedback,
)
from dnd.ai.registry import PolicyRegistry
from dnd.ai.runtime.action_semantics import action_semantics_for_available_action
from dnd.ai.specification import PolicyCandidate, PolicyMetric, PolicyMetricValue
from dnd.core.elevation import support_distance_feet
from dnd.core.life_types import LifeState
from dnd.core.traversal_connectors import TraversalConnectorKind
from dnd.player.choices import ChoiceBinding, PlayerAction, PlayerChoices, PlayerSelectionPreview
from dnd.player.commands import ActionSelection
from dnd.player.facts import PlayerActor, PlayerState


@dataclass(frozen=True, slots=True)
class SeatDecisionInput:
    state: PlayerState
    choices: PlayerChoices
    previews: dict[ActionSelection, PlayerSelectionPreview]


def register_seat_basic_policy(registry: PolicyRegistry[SeatDecisionInput, ActionSelection | None]) -> None:
    """Keep the existing registry, specification, instrumentation and feedback."""
    registry.register(descriptor=BASIC_POLICY_DESCRIPTOR,
        policy_factory=lambda: BasicPolicy(candidate_provider=build_seat_candidates,
            end_turn_factory=lambda _input: None),
        memory_factory=BasicPolicyMemory, reduce_state=reduce_seat_state,
        reduce_feedback=reduce_basic_feedback)


def _actions(choices: PlayerChoices):
    for bucket, actions in (('entity', choices.entity_actions), ('position', choices.position_actions),
            ('self', choices.self_actions), ('object', choices.object_actions)):
        for action in actions:
            yield bucket, action


def _available(action: PlayerAction) -> bool:
    return action.can_afford and action.availability_status == 'available'


def preview_selections(choices: PlayerChoices) -> tuple[ActionSelection, ...]:
    """Existing area bindings whose affected creatures need a player Preview."""
    return tuple(ActionSelection(action.discovery_index, (target.index,))
        for _, action in _actions(choices) if _available(action) and action.area_preview == 'deferred'
        for target in choices.target_sets[action.target_set])


def _position(choices: PlayerChoices, target: ChoiceBinding) -> tuple[int, int, int] | None:
    return (choices.positions[target.position]
        if target.kind != 'self' and target.position is not None else None)


def _key(bucket: str, action: PlayerAction, target: ChoiceBinding, choices: PlayerChoices) -> str:
    if target.kind == 'subject':
        destination = f'uuid={choices.subjects[target.subject].uuid}'
    elif target.kind == 'position':
        x, y, z = choices.positions[target.position]
        destination = f'pos={x},{y},{z}'
    else:
        destination = 'self'
    # Identity fields survive response-local renumbering and generation changes.
    return (f'{bucket}|{action.template_name}|{destination}|provider={action.provided_by_id}'
        f'|origin={action.origin_root_id}|item={action.source_item_uuid}'
        f'|spell_source={action.spellcasting_source_id}|level={action.cast_at_level}')


def selection_key(choices: PlayerChoices, selection: ActionSelection) -> str | None:
    """Correlate a basic-policy candidate, without admitting or rejecting commands."""
    for bucket, action in _actions(choices):
        if action.discovery_index == selection.action_index:
            for target in choices.target_sets[action.target_set]:
                if selection.target_indices == (target.index,):
                    return _key(bucket, action, target, choices)
    return None


def reduce_seat_state(memory: BasicPolicyMemory, value: SeatDecisionInput) -> None:
    """Retain only controlled actors and bounded facts of their current turns."""
    state, choices = value.state, value.choices
    controlled = state.viewing_audience.controlled_ids
    for identity in tuple(memory.actors):
        if identity not in controlled:
            del memory.actors[identity]
    if (state.current_actor_uuid != choices.entity_uuid
            or not state.viewing_audience.controls(choices.entity_uuid)):
        return
    actor_memory = memory.actor(str(choices.entity_uuid))
    turn = state.current_turn_execution_id
    turn_key = str(turn) if turn is not None else (state.round_number, 0)
    if actor_memory.turn_key != turn_key:
        actor_memory.reset_for_turn(turn_key)
    actor = state.actors.get(choices.entity_uuid)
    if actor is not None and actor.last_visual_position is not None:
        actor_memory.visited_positions = _remember_bounded(actor_memory.visited_positions,
            actor.last_visual_position)
    current = {}
    for bucket, action in _actions(choices):
        if not _available(action):
            continue
        semantics = action_semantics_for_available_action(action)
        for target in choices.target_sets[action.target_set]:
            position = _position(choices, target)
            current[_key(bucket, action, target, choices)] = _BasicRowFact(
                semantics.semantic_id, semantics.tags, () if position is None else (position,))
    actor_memory.current_rows = current


def build_seat_candidates(value: SeatDecisionInput, memory: BasicPolicyMemory
                          ) -> tuple[PolicyCandidate[ActionSelection | None], ...]:
    state, choices = value.state, value.choices
    if (state.current_actor_uuid != choices.entity_uuid
            or not state.viewing_audience.controls(choices.entity_uuid)):
        return ()
    actor = state.actors.get(choices.entity_uuid)
    actor_memory = memory.known_actor(str(choices.entity_uuid))
    route_progress = None
    if choices.approach_routes is not None:
        route_progress = {}
        for approach in choices.approach_routes:
            other = state.actors.get(approach.actor_uuid)
            if other is not None and _hostile(state, actor, other):
                for index, step in enumerate(approach.steps):
                    # Free connector legs still make progress along a route.
                    position = choices.positions[step.position]
                    route_progress[position] = max(route_progress.get(position, 0), step.cost_feet / 5 + index * .001)
        route_progress = route_progress or None
    condition_keys = frozenset(condition.state.semantic_key for condition in actor.conditions
        if condition.state is not None) if actor is not None else frozenset()
    candidates, seen = [], set()
    for bucket, action in _actions(choices):
        if not _available(action):
            continue
        semantics = action_semantics_for_available_action(action)
        tags = semantics.tags
        walking_progress = None
        if route_progress is not None and ((action.connector_traversal is not None
                and action.connector_traversal.kind is TraversalConnectorKind.VERTICAL_STAIRS
                and action.connector_traversal.action_cost_type is None) or any(
                facet.key == 'movement' and facet.value == 'walking' for facet in action.variant_facets)):
            walking_progress = route_progress
        if (tags & {ActionTag.CAPABILITY_TRANSFORM, ActionTag.DEFENSE_SELF, ActionTag.SETUP_SELF}
                and _defense_value(semantics) <= 0):
            continue
        if semantics.self_setup is not None and semantics.self_setup.active_condition_semantic_keys & condition_keys:
            continue
        for target in choices.target_sets[action.target_set]:
            selection = ActionSelection(action.discovery_index, (target.index,))
            preview = value.previews.get(selection)
            if action.area_preview == 'deferred' and preview is None:
                raise ValueError('An area candidate requires its player Preview before scoring')
            if preview is not None and not preview.can_confirm:
                continue
            key = _key(bucket, action, target, choices)
            if key in seen:
                continue
            seen.add(key)
            position = _position(choices, target)
            if (walking_progress is not None and ActionTag.MOVEMENT_VOLUNTARY in tags
                    and walking_progress.get(position, 0) <= 0):
                continue
            if actor_memory is not None:
                if key in actor_memory.blocked_row_ids:
                    continue
                if tags & _NONREPEATABLE_TAGS and semantics.semantic_id in actor_memory.completed_nonrepeatable_semantic_ids:
                    continue
                if tags & _MOVEMENT_TAGS and (
                        semantics.semantic_id in actor_memory.completed_movement_semantic_ids
                        or position is not None and position in actor_memory.visited_positions):
                    continue
            metrics = _metrics(state, choices, actor, action, target, preview, semantics, walking_progress)
            if not _has_positive_policy_utility(tags, metrics):
                continue
            candidates.append(PolicyCandidate(candidate_id=key, decision=selection,
                semantic_tags=tags, metrics=metrics,
                replay_key=(semantics.semantic_id, action.semantic_key, key)))
    return tuple(candidates)


def _ally(state: PlayerState, actor: PlayerActor | None, other: PlayerActor) -> bool:
    return (state.viewing_audience.controls(other.uuid)
        or actor is not None and actor.faction is not None and other.faction == actor.faction)


def _hostile(state: PlayerState, actor: PlayerActor | None, other: PlayerActor) -> bool:
    return (not state.viewing_audience.controls(other.uuid) and other.life_state is not LifeState.DEAD
        and (actor is None or actor.faction is None or other.faction != actor.faction))


def _missing_hp(actor: PlayerActor | None) -> float:
    if actor is None or actor.maximum_hp <= 0 or actor.life_state is LifeState.DEAD:
        return 0.0
    return max(0.0, min(1.0, (actor.maximum_hp - actor.normal_hp) / actor.maximum_hp))


def _resource_cost(action: PlayerAction) -> float:
    slot, resources = 0, 0
    if action.costs:
        for cost in action.costs:
            if cost.cost_type.startswith('spell_slot_'):
                slot = int(cost.cost_type.removeprefix('spell_slot_'))
            if cost.resource_name is not None and cost.resource_name != 'extra_attacks' and cost.resource_cost > 0:
                resources += cost.resource_cost
    elif action.cost_type.startswith('spell_slot_'):
        slot = int(action.cost_type.removeprefix('spell_slot_'))
    charges = action.item_charge_cost if action.source_item_uuid is not None else 0
    return float(slot + resources + charges)


def _metrics(state: PlayerState, choices: PlayerChoices, actor: PlayerActor | None,
             action: PlayerAction, target: ChoiceBinding, preview: PlayerSelectionPreview | None,
             semantics: ActionSemantics, route_progress: dict | None) -> tuple[PolicyMetricValue, ...]:
    tags = semantics.tags
    identities = ((choices.subjects[target.subject].uuid,) if target.kind == 'subject' else ())
    if preview is not None:
        identities = (*identities, *preview.affected_entity_uuids)
    recipients = tuple(state.actors[identity] for identity in dict.fromkeys(identities)
        if identity in state.actors)
    allies = tuple(other for other in recipients if _ally(state, actor, other))
    hostiles = tuple(other for other in recipients if _hostile(state, actor, other))
    urgency = healing = damage = 0.0
    if ActionTag.SUPPORT_HEAL in tags:
        healed = (*allies, actor) if actor is not None and any(
            effect.fact_id == 'actor.hp' for effect in semantics.guaranteed_effects) else allies
        urgency = max((_missing_hp(other) for other in healed), default=0.0)
    elif tags & {ActionTag.SUPPORT_BUFF, ActionTag.DEFENSE_SELF, ActionTag.SETUP_SELF}:
        urgency = _missing_hp(actor)
    if action.fixed_healing is not None:
        for effect in semantics.guaranteed_effects:
            if effect.fact_id in {'actor.hp', 'selected_target.hp'} and effect.operation is EffectOperation.INCREASE:
                healed = actor if effect.fact_id == 'actor.hp' else allies[0] if allies else None
                if healed is not None:
                    healing = float(min(action.fixed_healing, max(0, healed.maximum_hp - healed.normal_hp)))
                break
    if tags & {ActionTag.DAMAGE_SINGLE_TARGET, ActionTag.DAMAGE_MULTI_TARGET, ActionTag.DAMAGE_AREA} and hostiles:
        profile = action.outcome_profile
        if profile is None:
            damage = float(len(hostiles))
        else:
            per_application = sum(roll.dice_count * (roll.die_size + 1) / 2 + roll.flat_bonus
                for roll in profile.damage_rolls)
            damage = max(0.0, per_application * profile.applications * (
                len(hostiles) if ActionTag.DAMAGE_AREA in tags else 1))
    control = len(hostiles) * (2.0 if ActionTag.CONTROL_HARD in tags else 1.0 if ActionTag.CONTROL_SOFT in tags else 0.0)
    progress = _progress(state, actor, _position(choices, target), tags, route_progress)
    information = 0.0
    if tags & {ActionTag.INFORMATION_REVEAL, ActionTag.INFORMATION_EXPLORE}:
        information = float(max(1, len(target.safe_path or target.path or ()), target.safe_path_cost or target.path_cost or 0))
    risk = float(len(allies)) * 100.0 if tags & {ActionTag.DAMAGE_SINGLE_TARGET,
        ActionTag.DAMAGE_MULTI_TARGET, ActionTag.DAMAGE_AREA, ActionTag.CONTROL_HARD, ActionTag.CONTROL_SOFT} else 0.0
    if target.safe_path:
        risk += len(target.safe_path_opportunity_attack_exposures) * 5.0
    else:
        risk += len(target.opportunity_attack_exposures) * 5.0 + (5.0 if target.is_path_hazardous else 0.0)
    return tuple(PolicyMetricValue(metric=metric, value=amount) for metric, amount in (
        (PolicyMetric.URGENCY, urgency), (PolicyMetric.EXPECTED_DAMAGE, damage),
        (PolicyMetric.EXPECTED_HEALING, healing), (PolicyMetric.CONTROL_VALUE, control),
        (PolicyMetric.DEFENSE_VALUE, _defense_value(semantics)), (PolicyMetric.PROGRESS, progress),
        (PolicyMetric.INFORMATION_VALUE, information), (PolicyMetric.RESOURCE_COST, _resource_cost(action)),
        (PolicyMetric.RISK, risk)))


def _progress(state: PlayerState, actor: PlayerActor | None, destination: tuple[int, int, int] | None,
              tags: frozenset[ActionTag], route_progress: dict | None) -> float:
    if ActionTag.INTERACTION_DOOR_OPEN in tags:
        return 1.0
    if (ActionTag.MOVEMENT_VOLUNTARY not in tags or actor is None
            or actor.last_visual_position is None or destination is None):
        return 0.0
    if route_progress is not None:
        return float(route_progress.get(destination, 0))
    contacts = tuple(other.last_visual_position for other in state.actors.values()
        if other.last_visual_position is not None and _hostile(state, actor, other))
    if not contacts:
        return 0.0
    before = min(support_distance_feet(actor.last_visual_position, position) // 5 for position in contacts)
    after = min(support_distance_feet(destination, position) // 5 for position in contacts)
    return float(max(0, before - after))
