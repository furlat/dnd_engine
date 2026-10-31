"""Spells transfer between supported floors without inventing air locations."""
import pytest

from dnd.core.dice import fixed_dice_faces
from dnd.actions_functional import (execute_available_action, get_available_actions, get_extra_position_options, preview_available_selection)
from dnd.core.events import (EventPhase, EventQueue, ForcedMovementEvent, EventHandler, EventType, Trigger)
from dnd.core.gridmap import get_map
from dnd.core.creature_types import DamageType
from dnd.core.life_types import LifeState, RemainsDisposition
from dnd.entity import Entity
from dnd.conditions import Prone, Paralyzed
from dnd.core.modifiers import AdvantageStatus, CriticalStatus
from dnd.core.values import ModifiableValue, ValueRead, parts, outgoing_of, read_value
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.conjuration import DimensionDoor,MistyStep
from dnd.spells.transmutation import Telekinesis
from dnd.spells.necromancy import EyebitePanickedEffect
from dnd.classes.divine import Turned
from dnd.core.traversal_connectors import (TraversalConnectorDefinition, TraversalConnectorKind, ConnectorProvocationPolicy)
from tests.manual.spell_regression_support import create_spell_regression_actor,force_save_result


@pytest.fixture(autouse=True)
def runtime():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def scene():
    grid=get_map()
    grid.create_rectangle(0,0,20,3,z=0)
    grid.create_rectangle(7,0,3,3,z=2)
    caster=create_spell_regression_actor('Caster',(0,1,0),'heroes',spell_slots={2:2,4:2,5:2})
    target=create_spell_regression_actor('Target',(3,1,0),'enemies')
    force_save_result(target,'strength',succeeds=False)
    force_save_result(target,'dexterity',succeeds=False)
    Entity.update_all_entities_senses(max_distance=30)
    return grid,caster,target


def test_ordinary_death_and_revival_keep_the_exact_upper_support():
    grid = get_map()
    for z in (0, 2):
        grid.create_rectangle(0, 0, 3, 3, z=z)
    lower = create_spell_regression_actor('Lower', (1, 1, 0), 'heroes')
    upper = create_spell_regression_actor('Upper', (1, 1, 2), 'enemies')
    upper.uses_death_saves = False
    lower_hp = lower.get_normal_hp()
    upper.receive_damage(upper.get_max_hp() + 1, DamageType.FORCE, lower.uuid)
    assert upper.health.life_state is LifeState.DEAD
    assert upper.health.remains_disposition is RemainsDisposition.INTACT
    assert upper.position == (1, 1, 2)
    assert lower.position == (1, 1, 0) and lower.get_normal_hp() == lower_hp
    assert upper.revive()
    assert upper.health.life_state is LifeState.ALIVE and upper.position == (1, 1, 2)


@pytest.mark.parametrize('allied',[False,True])
def test_telekinesis_cast_and_paid_repeat_land_upstairs_then_below(allied):
    grid,caster,target=scene()
    if allied:target.faction=caster.faction
    before=target.get_normal_hp()
    cursor=EventQueue.event_cursor()
    with fixed_dice_faces(*([2]*100)):
        result=Telekinesis(source_entity_uuid=caster.uuid,target_entity_uuid=target.uuid,end_position=(7,1,2)).apply()
    assert result is not None and not result.canceled
    assert target.position==(7,1,2)
    assert caster.action_economy.actions.normalized_score==0
    assert caster.action_economy.spell_slot_5.normalized_score==1
    assert target.get_normal_hp()==before-(0 if allied else 12)
    repeat=caster.get_action_template('Telekinesis: Move')
    assert repeat is not None
    caster.action_economy.reset_all_costs()
    Entity.update_all_entities_senses(max_distance=30)
    with fixed_dice_faces(*([2]*100)):
        # Past the platform's edge: under it (8,1,0) the line meets the platform floor (one line rule, M2).
        moved=repeat.instantiate(target_entity_uuid=target.uuid,end_position=(12,1,0)).apply()
    assert moved is not None and not moved.canceled
    assert target.position==(12,1,0)
    assert caster.action_economy.actions.normalized_score==0
    assert caster.action_economy.spell_slot_5.normalized_score==1
    assert target.get_normal_hp()==before-(0 if allied else 26)
    transfers=[event for _,event in EventQueue.iter_events_since(cursor)
        if isinstance(event,ForcedMovementEvent) and event.phase is EventPhase.COMPLETION]
    assert [(event.start_position,event.end_position) for event in transfers]==[
        ((3,1,0),(7,1,2)),((7,1,2),(12,1,0))]
    assert all(grid.has_tile(*position) for event in transfers for position in (event.start_position,event.end_position))


@pytest.mark.parametrize('destination',[(7,1,4),(19,1,0),(10,1,0)])
def test_telekinesis_rejects_void_range_and_displacement_before_spending(destination):
    _,caster,target=scene()
    before=(caster.action_economy.actions.normalized_score,caster.action_economy.spell_slot_5.normalized_score)
    result=Telekinesis(source_entity_uuid=caster.uuid,target_entity_uuid=target.uuid,end_position=destination).apply()
    assert result is not None and result.canceled
    assert target.position==(3,1,0)
    assert (caster.action_economy.actions.normalized_score,caster.action_economy.spell_slot_5.normalized_score)==before


@pytest.mark.parametrize('spell',[MistyStep,DimensionDoor])
def test_teleport_preserves_the_selected_floor_and_rejects_void(spell):
    grid,caster,_=scene()
    # A nearer landing is visible from the caster's current support.
    grid.set_tile(5,1,2)
    Entity.update_all_entities_senses(max_distance=30)
    fields={'target_entity_uuid':caster.uuid} if spell is DimensionDoor else {}
    result=spell(source_entity_uuid=caster.uuid,end_position=(5,1,2),**fields).apply()
    assert result is not None and not result.canceled
    assert caster.position==(5,1,2)
    caster.action_economy.reset_all_costs()
    result=spell(source_entity_uuid=caster.uuid,end_position=(5,1,3),**fields).apply()
    assert result is not None and result.canceled
    assert caster.position==(5,1,2)


def test_dimension_door_lists_the_seen_upper_support_and_no_air():
    grid,caster,_=scene()
    grid.set_tile(5,1,2)
    Entity.update_all_entities_senses(max_distance=30)
    options=set(DimensionDoor(source_entity_uuid=caster.uuid,target_entity_uuid=caster.uuid).get_valid_positions())
    assert (5,1,2) in options and (5,1,3) not in options and (5,1,1) not in options
    assert all(grid.has_tile(*position) for position in options)


def test_misty_step_rechecks_upper_landing_after_effect_handlers():
    grid, caster, _ = scene()
    grid.set_tile(5, 1, 2)
    Entity.update_all_entities_senses(max_distance=30)
    def remove_landing(event, source):
        grid.remove_tile(5, 1, 2)
    handler = EventHandler(name='Remove landing during transfer', source_entity_uuid=caster.uuid,
        trigger_conditions=[Trigger(event_type=EventType.PORTAL_TRANSFER, event_phase=EventPhase.EFFECT)],
        event_processor=remove_landing)
    EventQueue.add_event_handler(handler)
    result = MistyStep(source_entity_uuid=caster.uuid, end_position=(5, 1, 2)).apply()
    assert result is not None and not result.canceled
    assert 'prevented' in result.status_message
    assert caster.position == (0, 1, 0)
    assert caster.action_economy.spell_slot_2.normalized_score == 1
    assert not grid.has_tile(5, 1, 2)


def test_misty_step_vertical_distance_is_not_zero():
    grid, caster, _ = scene()
    grid.set_tile(0, 1, 1)
    Entity.update_all_entities_senses(max_distance=30)
    result = MistyStep(source_entity_uuid=caster.uuid, end_position=(0, 1, 1)).apply()
    assert result is not None and not result.canceled, result
    assert caster.position == (0, 1, 1)
    assert result.distance_feet == 5


@pytest.mark.parametrize('condition', [Prone, Paralyzed])
def test_nearby_attack_modifiers_use_height_between_overlapping_supports(condition):
    grid, caster, target = scene()
    grid.set_tile(3, 1, 4)
    above = create_spell_regression_actor('Above', (3, 1, 4), 'heroes')
    adjacent = create_spell_regression_actor('Adjacent', (4, 1, 0), 'heroes')
    target.add_condition(condition(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid))
    def read_against(attacker):
        value = ModifiableValue(source_entity_uuid=attacker.uuid, use_register=False)
        return read_value(parts(value), ValueRead(attacker.uuid, target.uuid,
            opponent=outgoing_of(parts(target.equipment.ac_bonus), None)))
    if condition is Prone:
        assert read_against(adjacent).advantage is AdvantageStatus.ADVANTAGE
        assert read_against(above).advantage is AdvantageStatus.DISADVANTAGE
    else:
        assert read_against(adjacent).critical is CriticalStatus.AUTOCRIT
        assert read_against(above).critical is CriticalStatus.NONE
    assert above.uuid not in grid.get_entities_within(target.position, 5)
    assert adjacent.uuid in grid.get_entities_within(target.position, 5)


@pytest.mark.parametrize('condition', [EyebitePanickedEffect, Turned])
@pytest.mark.parametrize('stair_cost, expected', [(0, (2, 0, 2)), (75, (2, 0, 0))])
def test_fleeing_pays_authored_stair_cost_instead_of_repricing_endpoints(condition, stair_cost, expected):
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 1, z=0)
    grid.set_tile(2, 0, 2)
    caster = create_spell_regression_actor('Source', (0, 0, 0), 'heroes')
    target = create_spell_regression_actor('Fleeing', (1, 0, 0), 'enemies')
    grid.register_connector(TraversalConnectorDefinition(authored_id='connector.flee.test',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((1, 0, 0), (2, 0, 2)), movement_cost_feet=stair_cost,
        bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    Entity.update_all_entities_senses(max_distance=80)
    result = target.add_condition(condition(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid))
    assert result is not None and not result.canceled
    target.on_turn_start()
    assert target.position == expected


@pytest.mark.parametrize('change', ['remove', 'occupy'])
def test_public_repeat_rejects_a_stale_landing_without_spending(change):
    grid, caster, target = scene()
    target.faction = caster.faction
    result = Telekinesis(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid,
                         end_position=(7, 1, 2)).apply()
    assert result is not None and not result.canceled
    caster.action_economy.reset_all_costs()
    Entity.update_all_entities_senses(max_distance=30)
    row = next(row for row in get_available_actions(caster).all_actions
               if row.behavior_id == 'action.spell.telekinesis.move')
    selected = next(choice for choice in row.valid_targets if choice.target_uuid == target.uuid)
    destination = (12, 1, 0)  # past the platform's edge; the ground under it is behind its floor (M2)
    assert destination in get_extra_position_options(caster, row, selected)
    assert preview_available_selection(caster, row, (selected,), extra_target_positions=[destination]).can_confirm
    if change == 'remove':
        grid.remove_tile(*destination)
    else:
        create_spell_regression_actor('Occupant', destination, 'heroes')
    result = execute_available_action(caster, row, selected, extra_target_positions=[destination])
    assert result is not None and result.canceled
    assert target.position == (7, 1, 2)
    assert caster.action_economy.actions.normalized_score == 1


def test_telekinesis_rejects_a_supported_destination_above_vertical_displacement_limit():
    grid, caster, target = scene()
    destination = (7, 1, 7)  # 35 feet up; within caster range, beyond the 30-foot transfer.
    grid.set_tile(*destination)
    Entity.update_all_entities_senses(max_distance=30)
    result = Telekinesis(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid,
                         end_position=destination).apply()
    assert result is not None and result.canceled
    assert '30ft' in result.status_message
    assert grid.has_tile(*destination) and target.position == (3, 1, 0)
    assert caster.action_economy.actions.normalized_score == 1
    assert caster.action_economy.spell_slot_5.normalized_score == 2
