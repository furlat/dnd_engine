"""Several approved effects coexist through actual native encounter turns."""
from uuid import uuid4

from dnd.actions import DropConcentration
from dnd.controller import HumanController
from dnd.core.base_block import BaseBlock
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.gridmap import get_map
from dnd.core.modifiers import NumericalModifier
from dnd.encounter import Encounter
from dnd.entity import Entity
from dnd.items.created_items import GoodberryItem
from dnd.spells.enchantment import Hex, HideousLaughter
from dnd.spells.evocation import Moonbeam, MoveMoonbeam, FireBolt
from dnd.spells.summoning import SpiritualWeapon
from dnd.spells.transmutation import Goodberry
from dnd.summoning.actions import DismissSummon
from tests.engine.test_bg3_rank_one_two_spells import combatant
from tests.engine.test_summoning_autonomous_turns import autonomous_attack
from dnd.ai.runtime.controller import NativeAIController
from dnd.controller import ControllerExecutionMode
from dnd.encounter import TurnState
from dnd.core.events import EventQueue
from dnd.player import session as sessions
from dnd.player.application import capture_application_operation, initialize_audiences
from dnd.player.audience import PlayerAudience
from dnd.player.content_composition import ui_content_manifest
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.runtime_reset import reset_engine_runtime
from dnd.game import Game
from tests.manual.spell_regression_support import force_save_result
from dnd.core.values import Channel, Kind, add_modifier


def advance_to_caster(session, capture, caster):
    encounter = session.encounter
    if encounter.get_current_entity() is caster:
        capture(sessions.end_player_turn(session, caster.uuid))
    for _ in range(32):
        current = encounter.get_current_entity()
        if current is caster and encounter.turn_state is TurnState.IN_PROGRESS:
            return
        if (encounter.turn_state is TurnState.IN_PROGRESS
                and encounter.get_current_controller().execution_mode is ControllerExecutionMode.EXTERNAL):
            operation = sessions.end_player_turn(session, current.uuid)
        else:
            with fixed_dice_faces(15, *([2] * 80)):
                operation = sessions.advance_controller(session)
        capture(operation)
    raise AssertionError('No next caster input boundary')


def test_items_rider_field_control_and_autonomous_summon_share_native_turns():
    reset_engine_runtime()
    battlefield = build_battlefield("battlefield.open_floor_bright")
    game = Game()
    caster=combatant(game)
    enemy=combatant(game,'Quarry',(5,2, 0),'foes')
    controlled=combatant(game,'Control recipient',(7,5, 0),'foes')
    add_modifier(caster.max_concentration_slots, Channel.SELF_STATIC, Kind.VALUE, NumericalModifier(
        name='Existing three-slot concentration capability',value=2,source_entity_uuid=caster.uuid))
    caster.receive_damage(20,DamageType.FORCE,enemy.uuid)
    for target,ability in ((enemy,'constitution'),(controlled,'wisdom')):
        force_save_result(target,ability,succeeds=False)
    encounter=Encounter(source_entity_uuid=uuid4(),name='Mixed spell encounter')
    ai = NativeAIController.create(source_entity_uuid=caster.uuid, game_id=str(encounter.uuid),
        assignment_id="mixed-spell-caster")
    encounter.add_combatant(caster, ai)
    for actor in (enemy, controlled):
        encounter.add_combatant(actor, HumanController(source_entity_uuid=actor.uuid))
    encounter.initiative_order = [caster.uuid, enemy.uuid, controlled.uuid]
    encounter.start_encounter()
    session = sessions._start_session(sessions.Session(game, encounter, battlefield,
        (enemy.uuid, controlled.uuid), (ai,), seats={"targets": PlayerAudience(
            (enemy.uuid, controlled.uuid), (enemy.uuid, controlled.uuid))}))
    system = session.summoning
    catalog = ui_content_manifest()
    audiences, _ = initialize_audiences(session, catalog)

    def capture(operation):
        capture_application_operation(audiences, operation, catalog)

    def accepted(action):
        cursor = EventQueue.event_cursor()
        result = action.apply()
        assert result is not None and not result.canceled, result
        capture(sessions._operation(session, cursor))
        return result

    capture(sessions.advance_controller(session))
    try:
        accepted(Goodberry(source_entity_uuid=caster.uuid,target_entity_uuid=caster.uuid))
        berries=[item for item in caster.inventory.items.values() if isinstance(item,GoodberryItem)]
        assert len(berries)==4
        accepted(SpiritualWeapon(source_entity_uuid=caster.uuid,cast_at_level=2,end_position=(4,2, 0)))
        member=next(iter(system.memberships.values()))
        assert caster.action_economy.actions.normalized_score==0
        assert caster.action_economy.bonus_actions.normalized_score==0
        capture(sessions.end_player_turn(session, caster.uuid))
        capture(sessions.advance_controller(session))
        hp = enemy.get_hp()
        autonomous_attack(session, capture, member.entity.uuid)
        assert enemy.get_hp() < hp
        advance_to_caster(session, capture, caster)
        cursor = EventQueue.event_cursor()
        Entity.update_entity_position(enemy, (9, 2, 0))
        Entity.update_all_entities_senses()
        capture(sessions._operation(session, cursor))
        accepted(Hex(source_entity_uuid=caster.uuid,target_entity_uuid=enemy.uuid))
        hp=enemy.get_hp()
        with fixed_dice_faces(10,2,2):accepted(Moonbeam(source_entity_uuid=caster.uuid,end_position=enemy.position))
        assert enemy.get_hp()==hp-4
        assert caster.action_economy.actions.normalized_score==0 and caster.action_economy.bonus_actions.normalized_score==0
        advance_to_caster(session, capture, caster)
        with fixed_dice_faces(10):accepted(HideousLaughter(source_entity_uuid=caster.uuid,target_entity_uuid=controlled.uuid))
        assert not controlled.can_take_actions()
        advance_to_caster(session, capture, caster)
        move=next(action for action in caster.registered_actions if isinstance(action,MoveMoonbeam))
        accepted(move.instantiate(end_position=(9,3, 0)))
        hp=caster.get_hp()
        with fixed_dice_faces(3):accepted(berries[0].get_use_actions(caster.uuid)[0].instantiate())
        assert caster.get_hp()==hp+3
        assert BaseBlock.get(berries[0].uuid) is None
        assert caster.action_economy.actions.normalized_score==0 and caster.action_economy.bonus_actions.normalized_score==0
        advance_to_caster(session, capture, caster)
        hp=enemy.get_hp()
        with fixed_dice_faces(15,2,2):hit=accepted(FireBolt(source_entity_uuid=caster.uuid,target_entity_uuid=enemy.uuid))
        assert len(hit.damages)==2 and enemy.get_hp()==hp-4
        advance_to_caster(session, capture, caster)
        accepted(DropConcentration(source_entity_uuid=caster.uuid))
        assert controlled.can_take_actions()
        assert not any(field.get_display_name()=='Moonbeam' for field in get_map().get_spatial_conditions())
        assert not any(isinstance(action,MoveMoonbeam) for action in caster.registered_actions)
        accepted(DismissSummon(source_entity_uuid=caster.uuid,target_entity_uuid=member.entity.uuid))
        assert not system.memberships and game.get_entity(member.entity.uuid) is None
        caster.on_long_rest()
        assert all(BaseBlock.get(item.uuid) is None for item in berries)
    finally:
        sessions.close_session(session)
        reset_engine_runtime()
