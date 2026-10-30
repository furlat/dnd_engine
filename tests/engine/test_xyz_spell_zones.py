"""Ground/zone handlers and wall volumes retain their exact floor ownership."""
import pytest

from dnd.actions import Move, TraverseConnector
from dnd.core.aoe import Sphere
from dnd.core.base_block import BaseBlock
from dnd.core.effect_types import ObjectSectionVolume
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection
from dnd.types.world import WorldEdgeChannel
from dnd.spells.wall_constructions import Forcecage, ForcecageZone, WallOfIce, WallOfIceZone, FrigidAirZone
from dnd.core.base_block import MovementMode
from dnd.core.dice import fixed_dice_faces
from dnd.core.creature_types import DamageType
from dnd.core.gridmap import get_map
from dnd.core.traversal_connectors import (TraversalConnectorDefinition, TraversalConnectorKind, ConnectorProvocationPolicy)
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.transmutation import SpikeGrowthZone
from dnd.spells.illusion import SilenceZone
from dnd.spells.walls import WallOfFire
from dnd.spells.evocation import FireBolt
from dnd.spells.transmutation import Disintegrate
from dnd.spells.conjuration import SpiritGuardians
from dnd.spells.abjuration import GlobeOfInvulnerability
from dnd.spells.divination import SeeInvisibility
from tests.manual.spell_regression_support import create_spell_regression_actor


@pytest.fixture(autouse=True)
def runtime():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def scene():
    grid=get_map()
    for z in (0,2):grid.create_rectangle(0,0,10,5,z=z)
    caster=create_spell_regression_actor('Caster',(0,0,0),'heroes',spell_slots={4:2})
    lower=create_spell_regression_actor('Lower',(2,2,0),'enemies')
    upper=create_spell_regression_actor('Upper',(2,2,2),'enemies')
    Entity.update_all_entities_senses(max_distance=30)
    return grid,caster,lower,upper


def test_ground_entry_damage_and_terrain_do_not_touch_matching_xy_above():
    grid,caster,lower,upper=scene()
    zone=SpikeGrowthZone(source_entity_uuid=caster.uuid,position=(4,2,0),area=Sphere(radius_feet=5))
    result=zone.activate(parent_event=None)
    assert result is not None and not result.canceled and zone.applied
    assert grid.get_tile(3,2,0).get_movement_cost(MovementMode.WALKING)==2
    assert grid.get_tile(3,2,2).get_movement_cost(MovementMode.WALKING)==1
    before=lower.get_normal_hp(),upper.get_normal_hp()
    with fixed_dice_faces(*([2]*40)):
        for actor in (lower,upper):
            result=Move(source_entity_uuid=actor.uuid,end_position=(3,2,actor.position[2])).apply()
            assert result is not None and not result.canceled
    assert lower.get_normal_hp()==before[0]-4
    assert upper.get_normal_hp()==before[1]
    zone.deactivate(parent_event=None)
    assert not zone.applied
    assert grid.get_tile(3,2,0).get_movement_cost(MovementMode.WALKING)==1
    with fixed_dice_faces(*([2]*40)):
        result=Move(source_entity_uuid=lower.uuid,end_position=(4,2,0)).apply()
    assert result is not None and not result.canceled
    assert lower.get_normal_hp()==before[0]-4


def test_silence_entry_exit_between_exact_floors_and_handler_removal():
    _,caster,lower,upper=scene()
    zone=SilenceZone(source_entity_uuid=caster.uuid,position=(2,2,0),area=Sphere(radius_feet=5))
    event=zone.activate(parent_event=None)
    assert event is not None and not event.canceled
    assert ('Deafened' in lower.active_conditions) and not ('Deafened' in upper.active_conditions)
    Entity.update_entity_position(lower,(3,2,2))
    Entity.update_entity_position(upper,(3,2,0))
    assert not ('Deafened' in lower.active_conditions) and ('Deafened' in upper.active_conditions)
    result=FireBolt(source_entity_uuid=upper.uuid,target_entity_uuid=caster.uuid).apply()
    assert result is not None and result.canceled
    zone.deactivate(parent_event=None)
    assert not ('Deafened' in lower.active_conditions) and not ('Deafened' in upper.active_conditions)
    Entity.update_entity_position(lower,(2,2,0))
    Entity.update_entity_position(upper,(2,2,2))
    assert not ('Deafened' in lower.active_conditions) and not ('Deafened' in upper.active_conditions)


def test_wall_path_uses_planar_vertices_with_an_explicit_upper_base():
    grid=get_map()
    grid.create_rectangle(0,0,12,8,z=0)
    grid.create_rectangle(0,0,12,8,z=2)
    caster=create_spell_regression_actor('Upper caster',(2,2,2),'heroes',spell_slots={4:2})
    lower=create_spell_regression_actor('Below',(5,4,0),'enemies')
    upper=create_spell_regression_actor('On wall',(5,4,2),'enemies')
    Entity.update_all_entities_senses(max_distance=30)
    before=lower.get_normal_hp(),upper.get_normal_hp()
    with fixed_dice_faces(*([2]*100)):
        result=WallOfFire(source_entity_uuid=caster.uuid,end_position=(4,4,2),extra_target_positions=[(6,4,2)]).apply()
    assert result is not None and not result.canceled
    assert lower.get_normal_hp()==before[0]
    assert upper.get_normal_hp()<before[1]
    caster.action_economy.reset_all_costs()
    bad=WallOfFire(source_entity_uuid=caster.uuid,end_position=(4,4,2),extra_target_positions=[(6,4,0)]).apply()
    assert bad is not None and bad.canceled


def test_forcecage_cut_leaves_upper_bars_and_contains_only_its_height():
    grid = get_map()
    for z in (0, 2, 4):
        grid.create_rectangle(0, 0, 15, 10, z=z)
    caster = create_spell_regression_actor('Caster', (1, 4, 0), 'heroes', spell_slots={7: 1})
    result = Forcecage(source_entity_uuid=caster.uuid, end_position=(8, 4, 0)).apply()
    assert result is not None and not result.canceled, result
    zone = next(o for o in grid.get_spatial_conditions() if isinstance(o, ForcecageZone))
    assert zone.contains((8, 4, 2)) and not zone.contains((8, 4, 4))
    section = next(BaseBlock.get(identity) for identity, geometry in zone.sections.items()
                   if geometry.path.start[0] == geometry.path.end[0] == 6
                   and min(geometry.path.start[1], geometry.path.end[1]) < 3 < max(geometry.path.start[1], geometry.path.end[1]))
    for z in (0, 2):
        assert not grid.spatial_crossing_allows((5, 3, z), (7, 3, z), WorldEdgeChannel.MOVEMENT)
    assert grid.spatial_crossing_allows((5, 3, 4), (7, 3, 4), WorldEdgeChannel.MOVEMENT)
    assert section.disintegrate_section(ObjectSectionVolume(minimum_position=(5, 3, 0), base_height_steps=0), result)
    assert grid.spatial_crossing_allows((5, 3, 0), (7, 3, 0), WorldEdgeChannel.MOVEMENT)
    assert not grid.spatial_crossing_allows((5, 3, 2), (7, 3, 2), WorldEdgeChannel.MOVEMENT)
    ground_actor = create_spell_regression_actor('Ground attacker', (5, 3, 0), 'heroes')
    # Never the vacated lower panel: from below, reach meets the uncut cage corner beside it (the wall's face
    # where two bars meet). The surviving upper bars stand above the 10-ft floor, which the line from below
    # meets (one line rule).
    for range_feet in (5, 10):
        assert grid.attack_object_contact(ground_actor.uuid, section.uuid, range_feet=range_feet,
                                          access=PhysicalAccess.WEAPON) == (6, 2, 0)
    upper_actor = create_spell_regression_actor('Upper attacker', (5, 3, 2), 'heroes')
    contact = grid.attack_object_contact(upper_actor.uuid, section.uuid, range_feet=5,
                                        access=PhysicalAccess.WEAPON)
    assert contact is not None and contact[2] == 2


def test_destroying_upper_ice_leaves_cold_air_only_on_its_floor():
    grid = get_map()
    for z in (0, 2):
        grid.create_rectangle(0, 0, 12, 8, z=z)
    caster = create_spell_regression_actor('Caster', (1, 1, 2), 'heroes', spell_slots={6: 1})
    result = WallOfIce(source_entity_uuid=caster.uuid, end_position=(5, 4, 2),
                       extra_target_positions=[(9, 4, 2)]).apply()
    assert result is not None and not result.canceled, result
    zone = next(o for o in grid.get_spatial_conditions() if isinstance(o, WallOfIceZone))
    section = BaseBlock.get(next(iter(zone.sections)))
    section.receive_damage(100, DamageType.FIRE, caster.uuid)
    air = next(o for o in grid.get_spatial_conditions() if isinstance(o, FrigidAirZone))
    assert air.affected_positions and {p[2] for p in air.affected_positions} == {2}
    zone.deactivate()
    assert not grid.get_spatial_conditions()


def test_connector_entry_and_exit_move_silence_membership_once():
    grid, caster, lower, upper = scene()
    grid.remove_tile(3, 2, 2)
    connector = grid.register_connector(TraversalConnectorDefinition(authored_id='connector.zone.test',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((3, 2, 0), (4, 2, 2)), movement_cost_feet=5,
        bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    Entity.update_entity_position(lower, (3, 2, 0))
    zone = SilenceZone(source_entity_uuid=caster.uuid, position=(4, 2, 2), area=Sphere(radius_feet=5))
    assert not zone.activate(parent_event=None).canceled
    Entity.update_all_entities_senses(max_distance=30)
    action = TraverseConnector(source_entity_uuid=lower.uuid, template=True).discovery_forms(
        lower.action_scan(subjective=True))[0]
    result = action.apply()
    assert result is not None and not result.canceled, result
    assert lower.position == (4, 2, 2) and 'Deafened' in lower.active_conditions
    lower.action_economy.reset_all_costs()
    Entity.update_all_entities_senses(max_distance=30)
    action = TraverseConnector(source_entity_uuid=lower.uuid, template=True).discovery_forms(
        lower.action_scan(subjective=True))[0]
    assert not action.apply().canceled
    assert lower.position == (3, 2, 0) and 'Deafened' not in lower.active_conditions
    zone.deactivate()
    assert 'Deafened' not in upper.active_conditions


def test_disintegrate_from_upper_floor_cuts_upper_bars_and_preserves_lower_bars():
    grid = get_map()
    for z in (0, 2):
        grid.create_rectangle(0, 0, 15, 10, z=z)
    caster = create_spell_regression_actor('Builder', (1, 4, 0), 'heroes', spell_slots={7: 1})
    upper = create_spell_regression_actor('Upper caster', (4, 3, 2), 'heroes', spell_slots={2: 1, 6: 1})
    result = Forcecage(source_entity_uuid=caster.uuid, end_position=(8, 4, 0)).apply()
    assert result is not None and not result.canceled, result
    zone = next(o for o in grid.get_spatial_conditions() if isinstance(o, ForcecageZone))
    section = next(BaseBlock.get(identity) for identity, geometry in zone.sections.items()
                   if geometry.path.start[0] == geometry.path.end[0] == 6
                   and min(geometry.path.start[1], geometry.path.end[1]) < 3 < max(geometry.path.start[1], geometry.path.end[1]))
    assert not SeeInvisibility(source_entity_uuid=upper.uuid).apply().canceled
    upper.action_economy.reset_all_costs()
    Entity.update_all_entities_senses(max_distance=30)
    result = Disintegrate(source_entity_uuid=upper.uuid, target_entity_uuid=section.uuid).apply()
    assert result is not None and not result.canceled, result.status_message
    assert grid.spatial_crossing_allows((5, 3, 2), (7, 3, 2), WorldEdgeChannel.MOVEMENT)
    assert not grid.spatial_crossing_allows((5, 3, 0), (7, 3, 0), WorldEdgeChannel.MOVEMENT)


def test_tall_wall_still_blocks_upper_transfer_when_no_support_beneath_contact():
    grid = get_map()
    grid.create_rectangle(0, 0, 15, 10, z=0)
    caster = create_spell_regression_actor('Builder', (1, 4, 0), 'heroes', spell_slots={7: 1})
    result = Forcecage(source_entity_uuid=caster.uuid, end_position=(8, 4, 0)).apply()
    assert result is not None and not result.canceled
    grid.set_tile(5, 3, 2)
    grid.set_tile(7, 3, 2)
    assert not grid.has_tile(6, 3, 2)
    assert not grid.spatial_crossing_allows((5, 3, 2), (7, 3, 2), WorldEdgeChannel.MOVEMENT)
    assert grid.spatial_crossing_allows((5, 3, 4), (7, 3, 4), WorldEdgeChannel.MOVEMENT)


def test_manual_contact_candidate_origins_include_adjacent_supported_height():
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 3, z=0)
    grid.set_tile(1, 1, 1)
    actor = create_spell_regression_actor('Operator', (0, 1, 0), 'heroes')
    door = build_authored_item('weapon.dagger', actor.uuid)
    door.place_on_grid((1, 1, 1))
    assert grid.manual_object_contact(actor.uuid, door.uuid) is not None
    assert grid.manual_object_contact_origins(actor.uuid, door.uuid, {actor.position}) == (actor.position,)


@pytest.mark.parametrize('protected, small_landing', [(False, False), (True, False), (False, True), (True, True)])
def test_guardians_follow_stairs_release_old_floor_and_honor_upper_suppression(protected, small_landing):
    grid = get_map()
    grid.create_rectangle(0, 0, 10, 5, z=0)
    if small_landing:
        grid.create_rectangle(4, 1, 2, 3, z=2)
    else:
        grid.create_rectangle(0, 0, 10, 5, z=2)
        grid.remove_tile(3, 2, 2)
    caster = create_spell_regression_actor('Guardians', (3, 2, 0), 'heroes', spell_slots={3: 1})
    lower = create_spell_regression_actor('Lower', (2, 2, 0), 'enemies')
    upper = create_spell_regression_actor('Upper', (5, 2, 2), 'enemies', spell_slots={6: 1})
    grid.register_connector(TraversalConnectorDefinition(authored_id='connector.aura.test',
        kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key='stairs.test',
        endpoint_positions=((3, 2, 0), (4, 2, 2)), movement_cost_feet=5,
        bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT))
    Entity.update_all_entities_senses(max_distance=30)
    with fixed_dice_faces(*([2]*300)):
        if protected:
            result = GlobeOfInvulnerability(source_entity_uuid=upper.uuid).apply()
            assert result is not None and not result.canceled
        result = SpiritGuardians(source_entity_uuid=caster.uuid).apply()
        assert result is not None and not result.canceled
        assert lower.action_economy.current_speed() == 15 and upper.action_economy.current_speed() == 30
        transfer = TraverseConnector(source_entity_uuid=caster.uuid, template=True).discovery_forms(
            caster.action_scan(subjective=True))[0]
        result = transfer.apply()
        assert result is not None and not result.canceled
        assert caster.position == (4, 2, 2)
        assert lower.action_economy.current_speed() == 30

        assert upper.action_economy.current_speed() == (30 if protected else 15)
        lower_hp = lower.get_normal_hp()
        lower.on_turn_start()
        assert lower.get_normal_hp() == lower_hp
        hp = upper.get_normal_hp()
        upper.on_turn_start()
        assert (upper.get_normal_hp() == hp) if protected else (upper.get_normal_hp() < hp)
        for destination in ((4, 1, 2), (4, 2, 2)):
            result = Move(source_entity_uuid=caster.uuid, end_position=destination).apply()
            assert result is not None and not result.canceled
            assert caster.position == destination
            assert upper.action_economy.current_speed() == (30 if protected else 15)
        # Suppression must not end concentration or retire the attached field.
        assert 'Concentrating' in caster.active_conditions
        transfer = TraverseConnector(source_entity_uuid=caster.uuid, template=True).discovery_forms(
            caster.action_scan(subjective=True))[0]
        result = transfer.apply()
        assert result is not None and not result.canceled
        assert caster.position == (3, 2, 0)
        assert lower.action_economy.current_speed() == 15
        assert upper.action_economy.current_speed() == 30
        caster.remove_condition('Concentrating')
        hp = upper.get_normal_hp()
        upper.on_turn_start()
        assert upper.get_normal_hp() == hp and upper.action_economy.current_speed() == 30
        assert lower.action_economy.current_speed() == 30


def test_attached_area_clips_at_flat_map_edge_and_recovers_on_return():
    grid = get_map()
    grid.create_rectangle(0, 0, 7, 7, z=0)
    caster = create_spell_regression_actor('Guardians', (4, 3, 0), 'heroes', spell_slots={3: 1})
    left = create_spell_regression_actor('Left', (0, 3, 0), 'enemies')
    right = create_spell_regression_actor('Right', (6, 3, 0), 'enemies')
    Entity.update_all_entities_senses(max_distance=30)
    with fixed_dice_faces(*([2] * 300)):
        result = SpiritGuardians(source_entity_uuid=caster.uuid).apply()
        assert result is not None and not result.canceled
        assert left.action_economy.current_speed() == 30
        assert right.action_economy.current_speed() == 15
        for position in ((5, 3, 0), (2, 3, 0)):
            result = Move(source_entity_uuid=caster.uuid, end_position=position).apply()
            assert result is not None and not result.canceled
            assert caster.position == position
            assert all(grid.has_tile(*cell) for zone in grid.get_spatial_conditions()
                       for cell in zone.affected_positions)
        assert left.action_economy.current_speed() == 15
        assert right.action_economy.current_speed() == 30
        caster.remove_condition('Concentrating')
        assert left.action_economy.current_speed() == 30
