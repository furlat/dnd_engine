"""The basic policy chooses player selections using only disclosed seat data.

Plain state/menu/preview inputs exercise recovery, useful attacks, friendly-fire
scoring and finite turn memory. Feedback is the same authoritative result used
by registry bindings; no native world or private action epoch is constructed.
"""

from dataclasses import replace
from uuid import UUID

import pytest

from dnd.ai.feedback import NativeAIDecisionFeedback, NativeAIDecisionOutcome
from dnd.ai.instrumentation import AIInstrumentation, AIInstrumentationContext
from dnd.ai.policies.basic import BASIC_POLICY_DESCRIPTOR, BASIC_POLICY_ID
from dnd.ai.registry import PolicyRegistry
from dnd.ai.seat_policy import (
    SeatDecisionInput, preview_selections, register_seat_basic_policy, selection_key,
)
from dnd.core.base_actions import ActionOutcomeProfile, ActionSelfSetupProfile, DamageRollProfile
from dnd.core.action_types import ActionVariantFacet
from dnd.core.equipment_types import WeaponSet
from dnd.core.life_types import LifeState
from dnd.player.audience import PlayerAudience
from dnd.player.choices import (ChoiceSubject, PlayerAction, PlayerChoices, PlayerSelectionPreview,
    PositionBinding, SelfBinding, SubjectBinding, ApproachStep, KnownApproachRoute)
from dnd.player.commands import ActionSelection
from dnd.player.facts import PlayerActor, PlayerState, PlayerWorld, VisualLoadout
from dnd.types.actor import ConditionState
from dnd.types.actor_facts import ConditionMember
from dnd.types.appearance import AppearanceConfig


ACTOR, ENEMY, ALLY = UUID(int=1), UUID(int=2), UUID(int=3)


def actor(identity, faction, position, *, hp=20, conditions=()):
    return PlayerActor(uuid=identity, name=str(identity), character_body_id=None, creature_content_ref=None,
        appearance=AppearanceConfig(), visual_loadout=VisualLoadout(active_weapon_set=WeaponSet.NONE, layers=()),
        normal_hp=hp, maximum_hp=20, temporary_hp=0, life_state=LifeState.ALIVE, armor_class=10,
        faction=faction, last_visual_position=position, conditions=conditions)


def state(*, hp=20, conditions=()):
    return PlayerState(generation=UUID(int=10), observer_uuid=ACTOR,
        world=PlayerWorld(battlefield_id='test.world', battlefield_name='test', bounds=(0, 0, 20, 20), width=20, height=20),
        current_actor_uuid=ACTOR, round_number=1, audience=PlayerAudience((ACTOR,), (ACTOR,)),
        actors={ACTOR: actor(ACTOR, 'heroes', (0, 0, 0), hp=hp, conditions=conditions),
            ENEMY: actor(ENEMY, 'monsters', (5, 0, 0)), ALLY: actor(ALLY, 'heroes', (2, 0, 0))})


def action(index, name, target_set, *, category='ability', target_type='self', **fields):
    return PlayerAction(discovery_index=index, discovery_generation=1, template_name=name,
        semantic_key=f'test.{name}', behavior_id=f'test.{name}', provided_by_id=f'test.{name}',
        display_name=name, action_category=category, target_type=target_type, target_set=target_set,
        availability_status='available', can_afford=True, cost_type='actions', **fields)


def attack(index=0, target_set=0, **fields):
    return action(index, 'attack', target_set, category='attack', target_type='entity', **fields)


def choices(*, entity=(), positions=(), self_actions=(), targets=(), generation=1, cells=(), subjects=()):
    return PlayerChoices(entity_uuid=ACTOR, discovery_generation=generation,
        entity_actions=entity, position_actions=positions, self_actions=self_actions,
        target_sets=targets, positions=cells, subjects=subjects)


def binding():
    registry = PolicyRegistry()
    register_seat_basic_policy(registry)
    return registry.create_binding(BASIC_POLICY_ID, instrumentation=AIInstrumentation(),
        instrumentation_context=AIInstrumentationContext(game_id='test', assignment_id='seat',
            actor_uuid=str(ACTOR), decision_id='test', policy=BASIC_POLICY_DESCRIPTOR))


def decide(policy, world, menu, previews=None):
    value = SeatDecisionInput(world, menu, previews or {})
    policy.reduce_state(value)
    return policy.decide(value)


def feedback(policy, menu, selected, outcome=NativeAIDecisionOutcome.EXECUTED):
    policy.reduce_feedback(NativeAIDecisionFeedback(decision_id='test', actor_uuid=str(menu.entity_uuid),
        epoch_id=None, row_id=selection_key(menu, selected), outcome=outcome))


def enemy_subject():
    return ChoiceSubject(uuid=ENEMY, kind='creature')


def test_recovery_precedes_attack_only_while_hit_points_are_missing():
    heal = action(1, 'healing_item', 1, is_item_use=True, fixed_healing=8, source_item_uuid=UUID(int=20))
    menu = choices(entity=(attack(),), self_actions=(heal,),
        subjects=(enemy_subject(),), targets=((SubjectBinding(kind='subject', index=0, subject=0),),
            (SelfBinding(kind='self', index=0),)))
    policy = binding()
    assert decide(policy, state(hp=2), menu) == ActionSelection(1, (0,))
    assert decide(policy, state(), menu) == ActionSelection(0, (0,))


def test_damage_uses_public_profiles_and_keeps_useful_attacks_repeatable():
    weak = attack(outcome_profile=ActionOutcomeProfile(resolution='automatic',
        damage_rolls=(DamageRollProfile(dice_count=1, die_size=4, damage_type='force'),)))
    strong = attack(1, outcome_profile=ActionOutcomeProfile(resolution='automatic',
        damage_rolls=(DamageRollProfile(dice_count=2, die_size=6, damage_type='force'),)))
    # Different source tokens distinguish otherwise identical attack families.
    strong = strong.model_copy(update={'template_name': 'strong_attack', 'provided_by_id': 'test.strong_attack'})
    menu = choices(entity=(weak, strong), subjects=(enemy_subject(),),
        targets=((SubjectBinding(kind='subject', index=0, subject=0),),))
    policy = binding()
    selected = decide(policy, state(), menu)
    assert selected == ActionSelection(1, (0,))
    feedback(policy, menu, selected)
    assert decide(policy, state(), menu) == selected


def test_area_previews_control_affected_targets_and_friendly_fire_cost():
    area = action(0, 'blast', 0, category='spell', target_type='position_aoe', area_preview='deferred',
        damage_types=['fire'], outcome_profile=ActionOutcomeProfile(resolution='saving_throw',
            damage_rolls=(DamageRollProfile(dice_count=1, die_size=6, damage_type='fire'),)))
    menu = choices(positions=(area,), cells=((4, 0, 0), (5, 0, 0)), targets=((
        PositionBinding(kind='position', index=7, position=0), PositionBinding(kind='position', index=9, position=1)),))
    unsafe, safe = preview_selections(menu)
    previews = {unsafe: PlayerSelectionPreview(can_confirm=True, next_target_set=0,
        affected_entity_uuids=(ENEMY, ALLY), area_preview='computed'),
        safe: PlayerSelectionPreview(can_confirm=True, next_target_set=0,
            affected_entity_uuids=(ENEMY,), area_preview='computed')}
    assert decide(binding(), state(), menu, previews) == safe
    with pytest.raises(ValueError, match='player Preview'):
        decide(binding(), state(), menu)
    previews[safe] = previews[safe].model_copy(update={'can_confirm': False})
    assert decide(binding(), state(), menu, previews) == unsafe


def test_canceled_selection_stays_blocked_after_discovery_renumbering_then_resets_next_turn():
    menu = choices(entity=(attack(),), subjects=(enemy_subject(),),
        targets=((SubjectBinding(kind='subject', index=4, subject=0),),))
    policy, world = binding(), state()
    selected = decide(policy, world, menu)
    assert selected == ActionSelection(0, (4,))
    feedback(policy, menu, selected, NativeAIDecisionOutcome.CANCELED)
    changed = menu.model_copy(update={'discovery_generation': 99,
        'entity_actions': (menu.entity_actions[0].model_copy(update={'discovery_index': 17}),),
        'target_sets': ((SubjectBinding(kind='subject', index=23, subject=0),),)})
    assert selection_key(menu, selected) == selection_key(changed, ActionSelection(17, (23,)))
    assert decide(policy, world, changed) is None
    world.current_turn_execution_id = UUID(int=99)
    assert decide(policy, world, changed) == ActionSelection(17, (23,))


def test_movement_prefers_full_progress_and_does_not_repeat_within_turn():
    move = action(0, 'move', 0, category='movement', target_type='position_path')
    menu = choices(positions=(move,), cells=((0, 0, 0), (1, 0, 0), (4, 0, 0)), targets=((
        PositionBinding(kind='position', index=0, position=1, path=(0, 1), path_cost=5),
        PositionBinding(kind='position', index=1, position=2, path=(0, 1, 2), path_cost=20)),))
    policy, world = binding(), state()
    selected = decide(policy, world, menu)
    assert selected == ActionSelection(0, (1,))
    feedback(policy, menu, selected)
    world.actors[ACTOR] = replace(world.actors[ACTOR], last_visual_position=(4, 0, 0))
    back = menu.model_copy(update={'target_sets': ((PositionBinding(kind='position', index=3,
        position=0, path=(2, 1, 0), path_cost=20),),)})
    assert decide(policy, world, back) is None


def test_setup_is_not_repeated_and_no_value_or_concentration_teardown_ends_turn():
    setup = action(0, 'setup', 0, self_setup_profile=ActionSelfSetupProfile(
        semantic_id='test.setup', duration='current_turn', armor_class_bonus=2))
    zero = action(1, 'zero', 0, self_setup_profile=ActionSelfSetupProfile(
        semantic_id='test.zero', duration='current_turn'))
    drop = action(2, 'drop', 0).model_copy(update={'semantic_key': 'dnd.actions.DropConcentration'})
    menu = choices(self_actions=(setup, zero, drop), targets=((SelfBinding(kind='self', index=0),),))
    policy, world = binding(), state()
    selected = decide(policy, world, menu)
    assert selected == ActionSelection(0, (0,))
    feedback(policy, menu, selected)
    assert decide(policy, world, menu) is None


def test_disclosed_active_condition_suppresses_its_setup():
    condition = ConditionState(condition_uuid=UUID(int=30), name='Already active', category='condition',
        semantic_key='test.active', tags=(), removal_triggers=(), agency_denial='none', outcome_protections=())
    member = ConditionMember(condition_uuid=condition.condition_uuid, name=condition.name,
        category=condition.category, behavior_id=None, state=condition)
    setup = action(0, 'setup', 0, self_setup_profile=ActionSelfSetupProfile(
        semantic_id='test.setup', duration='current_turn', armor_class_bonus=2,
        active_condition_semantic_keys=frozenset({'test.active'})))
    menu = choices(self_actions=(setup,), targets=((SelfBinding(kind='self', index=0),),))
    assert decide(binding(), state(conditions=(member,)), menu) is None


def test_unavailable_rows_and_foreign_turns_do_not_produce_commands():
    row = attack().model_copy(update={'can_afford': False, 'availability_status': 'source_unaffordable'})
    menu = choices(entity=(row,), subjects=(enemy_subject(),),
        targets=((SubjectBinding(kind='subject', index=0, subject=0),),))
    assert decide(binding(), state(), menu) is None
    menu = menu.model_copy(update={'entity_actions': (attack(),)})
    world = state()
    world.current_actor_uuid = ENEMY
    assert decide(binding(), world, menu) is None


def test_rejected_rows_are_bounded_and_actor_removal_drops_its_memory():
    policy, world = binding(), state()
    for index in range(70):
        menu = choices(entity=(attack().model_copy(update={'template_name': f'attack_{index}'}),),
            subjects=(enemy_subject(),), targets=((SubjectBinding(kind='subject', index=0, subject=0),),))
        selected = decide(policy, world, menu)
        assert selected is not None
        feedback(policy, menu, selected, NativeAIDecisionOutcome.REJECTED)
    assert len(policy.memory.actors[str(ACTOR)].blocked_row_ids) == 64
    world.audience = PlayerAudience((ALLY,), (ACTOR, ALLY))
    world.current_actor_uuid = ALLY
    menu = menu.model_copy(update={'entity_uuid': ALLY})
    decide(policy, world, menu)
    assert set(policy.memory.actors) == {str(ALLY)}


@pytest.mark.parametrize('mode', ['walking', 'flying'])
def test_stacked_advice_keeps_free_stairs_and_other_movement_modes_useful(mode):
    destination = (-1, 0, 2) if mode == 'walking' else (4, 0, 2)
    move = action(0,'move',0,category='movement',target_type='position_path',
        variant_facets=(ActionVariantFacet(key='movement',value=mode,label=mode),))
    menu = choices(positions=(move,), cells=((0,0,0), destination), targets=((
        PositionBinding(kind='position',index=0,position=1,path=(0,1),path_cost=0 if mode=='walking' else 20),),))
    advice = (KnownApproachRoute(actor_uuid=ENEMY, steps=(ApproachStep(position=menu.positions.index((0,0,0)),cost_feet=0),
        ApproachStep(position=menu.positions.index(destination),cost_feet=0))),) if mode=='walking' else ()
    menu = menu.model_copy(update={'approach_routes':advice})
    assert decide(binding(),state(),menu) == ActionSelection(0,(0,))


def test_empty_route_advice_keeps_existing_walking_behavior():
    """No hostile route advice is no advice: the walker closes on its contact either way."""
    move = action(0, 'move', 0, category='movement', target_type='position_path',
        variant_facets=(ActionVariantFacet(key='movement', value='walking', label='Walking'),))
    cells = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (4, 0, 0), (2, 0, 0), (3, 0, 0))
    menu = choices(positions=(move,), cells=cells, targets=(tuple(
        PositionBinding(kind='position', index=index, position=index + 1, path=(0, index + 1),
                        path_cost=5 * cells[index + 1][0] or 5) for index in range(5)),))
    expected = ActionSelection(0, (2,))
    assert decide(binding(), state(), menu) == expected
    assert decide(binding(), state(), menu.model_copy(update={'approach_routes': ()})) == expected
