"""Controlled and orphan summons attack through their actual session seats."""

from contextlib import contextmanager
from uuid import uuid4
import random

from dnd.actions import AttackEvent, DropConcentration, Move
from dnd.ai.policies.basic import BASIC_POLICY_ID
from dnd.content.characters.premades import FIGHTER_PREMADE_ID, SORCERER_PREMADE_ID
from dnd.core.content.encounters import (EncounterDeploymentSpec, EncounterDeploymentZone,
    EncounterRecipe, EncounterRosterMember, EncounterRosterRecipe, EncounterRosterSlot,
    FixedRosterOpeningPolicy, PremadeCharacterRosterSource, RosterControllerDefaults, RosterControllerKind)
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import EventPhase, EventQueue
from dnd.player import session as sessions
from dnd.player.application import capture_application_operation, initialize_audiences
from dnd.player.content_composition import ui_content_manifest
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.summoning import ConjureAnimals, ConjureFey


def recipe(ai_caster, enemy_position):
    battlefield = 'battlefield.open_floor_bright'
    slots = []
    for side, premade in (('caster', SORCERER_PREMADE_ID), ('enemy', FIGHTER_PREMADE_ID)):
        roster = EncounterRosterRecipe.create(roster_id=f'roster.summon_ai.{side}', title=side,
            members=(EncounterRosterMember(member_id='owner', display_name=side, deployment_role=side,
                source=PremadeCharacterRosterSource(premade_id=premade)),))
        autonomous = ai_caster and side == 'caster'
        slots.append(EncounterRosterSlot(roster_slot_id=side, roster=roster, faction_id=side,
            deployment_zone_id=side, controller_defaults=RosterControllerDefaults(
                controller=RosterControllerKind.AI if autonomous else RosterControllerKind.HUMAN,
                participant_name=side, policy_id=BASIC_POLICY_ID if autonomous else None)))
    deployment = EncounterDeploymentSpec.create(deployment_id='deployment.summon_ai', title='Summon AI',
        battlefield_id=battlefield, zones=(EncounterDeploymentZone(zone_id='caster',
            ordered_slots=((3, 2, 0) if ai_caster else (2, 2, 0),)),
            EncounterDeploymentZone(zone_id='enemy', ordered_slots=(enemy_position,))))
    return EncounterRecipe.create(encounter_id='encounter.summon_ai', title='Summon AI', battlefield_id=battlefield,
        roster_slots=tuple(slots), deployment=deployment, opening_policy=FixedRosterOpeningPolicy(roster_slot_id='caster'))


@contextmanager
def battle(*, ai_caster=False, enemy_position=(12, 2, 0)):
    reset_engine_runtime()
    random_state = random.getstate()
    random.seed(0)
    session = sessions.create_authored_session(recipe(ai_caster, enemy_position))
    try:
        caster, enemy = (next(actor for actor in session.game.entities.values() if actor.name == name)
            for name in ('caster', 'enemy'))
        caster.action_economy.set_normal_spell_slot_capacity(uuid4(), {1: 3, 2: 3, 3: 3, 4: 3, 5: 3, 6: 3})
        sessions.publish_sheets(session)
        catalog = ui_content_manifest()
        audiences, _ = initialize_audiences(session, catalog)

        def capture(operation):
            capture_application_operation(audiences, operation, catalog)

        capture(sessions.advance_controller(session))
        assert session.encounter.get_current_entity() is caster
        yield session, capture, caster, enemy
    finally:
        sessions.close_session(session)
        reset_engine_runtime()
        random.setstate(random_state)


def apply(session, capture, action):
    cursor = EventQueue.event_cursor()
    event = action.apply()
    assert event is not None and not event.canceled
    capture(sessions._operation(session, cursor))
    return event


def cast_one(session, capture, caster, spell=ConjureAnimals, level=3):
    apply(session, capture, spell(source_entity_uuid=caster.uuid, form_id='wolf',
        cast_at_level=level, end_position=(4, 2, 0), use_register=False))
    return next(iter(session.summoning.memberships.values()))


def summon_turn(session, capture, caster, member):
    capture(sessions.end_player_turn(session, caster.uuid))
    capture(sessions.advance_controller(session))
    assert session.encounter.get_current_entity() is member.entity


def autonomous_attack(session, capture, actor_uuid):
    """Capture every decision before the next one can read its player state."""
    cursor = EventQueue.event_cursor()
    for _ in range(4):
        current = session.encounter.get_current_entity()
        assert current is not None and current.uuid == actor_uuid
        with fixed_dice_faces(15, *([1] * 30)):
            operation = sessions.advance_controller(session)
        capture(operation)
        attacks = [event for _, event in EventQueue.iter_events_since(cursor)
            if isinstance(event, AttackEvent) and event.phase is EventPhase.COMPLETION
            and event.source_entity_uuid == actor_uuid and not event.canceled]
        if attacks:
            return attacks[0]
    raise AssertionError('Summon did not attack within four captured decisions')


def test_allied_summon_autonomously_attacks_enemy_and_preserves_nearby_caster():
    with battle(ai_caster=True, enemy_position=(5, 2, 0)) as (session, capture, caster, enemy):
        member = cast_one(session, capture, caster)
        caster_hp, enemy_hp = caster.get_hp(), enemy.get_hp()
        summon_turn(session, capture, caster, member)
        assert member.controller is session.encounter.get_controller_for(caster.uuid)
        assert member.controller.seat_state().viewing_audience.controls(member.entity.uuid)
        context = session.encounter.build_current_turn_context()
        assert caster.uuid in context.visible_allies
        assert enemy.uuid in context.visible_enemies
        attack = autonomous_attack(session, capture, member.entity.uuid)
        assert attack.target_entity_uuid == enemy.uuid
        assert enemy.get_hp() < enemy_hp
        assert caster.get_hp() == caster_hp
        assert member.entity.action_economy.actions.normalized_score == 0


def test_released_fey_keeps_spent_movement_and_autonomously_attacks_former_caster():
    with battle() as (session, capture, caster, enemy):
        member = cast_one(session, capture, caster, ConjureFey, 6)
        entity = member.entity
        summon_turn(session, capture, caster, member)
        initial_movement = entity.action_economy.movement_remaining()
        apply(session, capture, Move(source_entity_uuid=entity.uuid, end_position=(3, 2, 0), use_register=False))
        before = session.encounter.build_current_turn_context()
        assert before.movement_remaining == initial_movement - 5
        duration = member.existence.duration.duration
        caster_hp, enemy_hp = caster.get_hp(), enemy.get_hp()
        apply(session, capture, DropConcentration(source_entity_uuid=caster.uuid, use_register=False))
        after = session.encounter.build_current_turn_context()
        assert after.turn_execution_id == before.turn_execution_id
        assert (after.actions_remaining, after.bonus_actions_remaining, after.reactions_remaining, after.movement_remaining) == (
            before.actions_remaining, before.bonus_actions_remaining, before.reactions_remaining, before.movement_remaining)
        assert session.encounter.get_current_controller() is member.controller
        assert session.game.get_entity(entity.uuid) is entity
        assert session.summoning.memberships[entity.uuid] is member
        assert member.existence.duration.duration == duration
        assert caster.uuid in after.visible_enemies and caster.uuid not in after.visible_allies
        assert member.controller.seat_state().viewing_audience.controlled == (entity.uuid,)
        attack = autonomous_attack(session, capture, entity.uuid)
        assert attack.target_entity_uuid == caster.uuid
        assert caster.get_hp() < caster_hp
        assert enemy.get_hp() == enemy_hp
        assert entity.action_economy.actions.normalized_score == 0
        assert entity.action_economy.movement_remaining() <= before.movement_remaining
