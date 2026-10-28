"""An occupied height edit is rejected before changing support or actor state.

Boundary: public GridMap edit and event admission. Inputs include an actor
arriving during admission; outputs are unchanged support and exact membership.
"""

import pytest

from dnd.actions import Move
from dnd.core.dice import fixed_dice_faces
from dnd.core.base_conditions import SpellProtectionRegistry
from dnd.core.content.identities import ContentRef, ContentDefinitionKind
from dnd.core.events import Event, EventHandler, EventPhase, EventQueue, EventType, Trigger
from dnd.core.gridmap import get_map
from dnd.core.world_edges import ElevationSurfaceKind
from dnd.entity import Entity, EntityConfig
from dnd.runtime_reset import reset_engine_runtime
from dnd.residues import CORROSIVE_RESIDUE, deposit_residue, remove_tile_residue
from dnd.spatial.area_conditions import AreaCondition
from dnd.spells.abjuration import GlobeZone
from dnd.types.spatial_effects import SpatialEffectLayer, SpatialEffectOccupancyPolicy
from dnd.types.world import LightLevel, MovementMode
from dnd.world_facts import WorldFacts, apply_world_fact
from tests.engine.test_combat_actions import strong_entity
from tests.engine.support import create_test_entity


@pytest.fixture
def world():
    reset_engine_runtime()
    get_map().create_rectangle(0, 0, 4, 3, z=0)
    actor = create_test_entity(name="Resident", config=EntityConfig(position=(1, 1, 0), faction="heroes"))
    yield get_map(), actor
    reset_engine_runtime()


def edit(grid, position, height):
    return grid.set_tile_elevation(position, height=height,
                                   surface_kind=ElevationSurfaceKind.ORDINARY, slope_axis=None)


def test_occupied_edit_rejects_without_events_or_relocation(world):
    grid, actor = world
    cursor = EventQueue.event_cursor()
    with pytest.raises(ValueError, match='creature occupies'):
        edit(grid, actor.position, 2)
    assert grid.get_tile(*actor.position).height == 0
    assert actor.position == grid.get_entity_position(actor.uuid) == (1, 1, 0)
    assert EventQueue.event_cursor() == cursor
    assert edit(grid, actor.position, 0) is False


def test_resident_arriving_during_edit_admission_keeps_its_support(world):
    grid, actor = world

    def arrive(event, owner):
        Entity.update_entity_position(actor, (2, 1, 0))
        return event

    handler = EventHandler(source_entity_uuid=actor.uuid, event_processor=arrive,
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_TILE_CHANGED,
                                    event_phase=EventPhase.DECLARATION)])
    EventQueue.add_event_handler(handler)
    assert edit(grid, (2, 1, 0), 2) is False
    assert grid.get_tile(2, 1, 0).height == 0
    assert actor.position == grid.get_entity_position(actor.uuid) == (2, 1, 0)


def test_height_rekey_preserves_terrain_residue_and_entry_ownership(world):
    grid, owner = world
    previous, current = (2, 1, 0), (2, 1, 2)
    tile = grid.get_tile(*previous)
    zone = AreaCondition(name='Retained mud', source_entity_uuid=owner.uuid,
        content_ref=ContentRef(pack_id='test.xyz', definition_kind=ContentDefinitionKind.CONDITION,
            content_id='condition.xyz.mud', content_version=1, definition_contract_hash='0' * 64),
        position=previous, affected_positions={previous}, adds_difficult_terrain=True,
        layer=SpatialEffectLayer.GROUND_SURFACE, occupancy_policy=SpatialEffectOccupancyPolicy.OVERLAPPING)
    cause = Event(name='Support edit fixture', event_type=EventType.BASE_ACTION,
                  source_entity_uuid=owner.uuid, phase=EventPhase.EFFECT)
    assert zone.activate(parent_event=cause) is not None
    residue = deposit_residue(tile, CORROSIVE_RESIDUE, parent_event=cause)
    field = grid.residue_field(CORROSIVE_RESIDUE.residue_id)
    field_identity, modifier_ids = field.uuid, dict(zone.modifers_uuids)
    assert edit(grid, previous, 2)
    assert grid.get_tile(*current) is tile
    assert grid.get_spatial_conditions_at(previous) == []
    assert zone in grid.get_spatial_conditions_at(current)
    assert zone.position == current and zone.affected_positions == {current}
    assert zone.modifers_uuids == modifier_ids
    assert tile.get_movement_cost(MovementMode.WALKING) == 2
    assert grid.residue_field(CORROSIVE_RESIDUE.residue_id).uuid == field_identity
    assert field.cells == {current} and tile.residue_state(CORROSIVE_RESIDUE.residue_id) == residue
    grid.create_rectangle(2, 0, 1, 1, z=2)
    visitor = strong_entity('Visitor', (2, 0, 2), 'heroes', setup_actions=False)
    visitor.update_entity_senses(max_distance=20)
    health = visitor.get_hp()
    with fixed_dice_faces(*([2] * 64)):
        result = Move(source_entity_uuid=visitor.uuid, end_position=current).apply()
    assert result is not None and not result.canceled, result.status_message if result else None
    assert visitor.position == current and health - visitor.get_hp() == 2
    assert zone.deactivate(parent_event=cause)
    assert tile.get_movement_cost(MovementMode.WALKING) == 1
    assert remove_tile_residue(tile, CORROSIVE_RESIDUE.residue_id, parent_event=cause)
    assert field.cells == set() and tile.residue_states() == ()


@pytest.mark.parametrize('attached', [False, True])
@pytest.mark.parametrize('events', [False, True])
def test_height_rekey_keeps_light_receiver_cleanup_and_recorded_after_values(world, attached, events):
    grid, _ = world
    grid.create_rectangle(5, 0, 2, 1, z=0, default_light=LightLevel.DARKNESS)
    grid.create_rectangle(6, 0, 1, 1, z=2, default_light=LightLevel.DARKNESS)
    previous, current = (5, 0, 0), (5, 0, 2)
    tile = grid.get_tile(*previous)
    light = grid.add_light_source(previous if attached else (6, 0, 0),
        bright_radius_feet=10, dim_radius_feet=0, anchor_uuid=tile.uuid if attached else None)
    assert tile.resolved_light_level is LightLevel.BRIGHT_LIGHT
    state = WorldFacts(tiles={position: cell.to_world_tile_state() for position, cell in grid.get_all_tiles().items()})
    cursor = EventQueue.event_cursor()
    if not events:
        grid.disable_events()
    assert edit(grid, previous, 2)
    if events:
        for _, event in EventQueue.iter_events_since(cursor):
            apply_world_fact(state, event)
        assert previous not in state.tiles and state.tiles[current] == tile.to_world_tile_state()
    if attached:
        assert grid.get_light_source_position(light) == current
        assert tile.resolved_light_level is LightLevel.BRIGHT_LIGHT
    else:
        assert tile.resolved_light_level is LightLevel.DARKNESS
    grid.remove_light_source(light)
    assert tile.resolved_light_level is LightLevel.DARKNESS
    assert grid.get_light_source_affected_positions(light) == frozenset()


def test_height_rekey_keeps_globe_protection_and_releases_it_with_the_zone(world):
    grid, owner = world
    previous, current = (2, 1, 0), (2, 1, 2)
    zone = GlobeZone(source_entity_uuid=owner.uuid, position=previous,
                     affected_positions={previous})
    cause = Event(name='Support edit fixture', event_type=EventType.BASE_ACTION,
                  source_entity_uuid=owner.uuid, phase=EventPhase.EFFECT)
    assert zone.activate(parent_event=cause) is not None
    assert SpellProtectionRegistry.is_protected(previous, owner.position, 5)
    assert edit(grid, previous, 2)
    assert not SpellProtectionRegistry.is_protected(previous, owner.position, 5)
    assert SpellProtectionRegistry.is_protected(current, owner.position, 5)
    assert zone.deactivate(parent_event=cause)
    assert not SpellProtectionRegistry.is_protected(current, owner.position, 5)
