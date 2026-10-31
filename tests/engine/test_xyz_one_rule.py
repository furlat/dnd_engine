"""One rule per XYZ question: consumers that ask the same question get the same answer (independent review,
agent_docs/XYZ_ONE_PATH_REVIEW_2026-10-31.md, findings 1, 2, 3 and 5)."""
from uuid import uuid4

import pytest

from dnd.actions import Move
from dnd.blocks.base_item import WorldItem
from dnd.content.items.environment_item_builders import build_directional_door
from dnd.core.base_block import BaseBlock
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import DamageAppliedEvent, EventPhase, EventQueue
from dnd.core.creature_types import DamageType
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.items.environment import DirectionalDoor
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.conjuration import FogCloud
from dnd.spells.transmutation import FlyEffect
from dnd.spells.wall_constructions import FrigidAirZone, WallOfIce, WallOfIceZone
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection, MovementMode
from dnd.types.world_placement import BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec
from tests.engine.test_combat_actions import strong_entity
from tests.engine.test_remaining_walls import cast, scene
from tests.engine.test_xyz_supported_transfers import see_through_barrier
from tests.manual.spell_regression_support import (create_spell_regression_actor, force_save_result,
                                                   reset_spell_regression_arena)


@pytest.mark.xfail(strict=True, reason="plan step 2: hazard entry reads the body band transfer admission reads")
def test_a_flight_admitted_over_frigid_air_does_not_enter_it():
    caster = scene(6)
    cast(WallOfIce, caster)
    grid = get_map()
    zone = next(owner for owner in grid.get_spatial_conditions() if isinstance(owner, WallOfIceZone))
    BaseBlock.get(next(iter(zone.sections))).receive_damage(100, DamageType.FIRE, caster.uuid)
    air = next(owner for owner in grid.get_spatial_conditions() if isinstance(owner, FrigidAirZone))
    start, end = (5, 1, 8), (5, 6, 0)
    assert end not in air.affected_positions
    grid.set_tile(*start)
    flyer = create_spell_regression_actor("Flyer", start, "heroes")
    flyer.add_condition(FlyEffect(source_entity_uuid=flyer.uuid, target_entity_uuid=flyer.uuid))
    force_save_result(flyer, "constitution", succeeds=False)
    Entity.update_all_entities_senses(max_distance=20)
    assert grid.transfer_clear(start, [end], flyer.uuid).tolist() == [True]
    hp, cursor = flyer.get_hp(), EventQueue.event_cursor()
    with fixed_dice_faces(*([4] * 100)):
        result = Move(source_entity_uuid=flyer.uuid, end_position=end, movement_mode=MovementMode.FLYING).apply()
    assert result is not None and not result.canceled and flyer.position == end
    damage = [event.applied_damage for _, event in EventQueue.iter_events_since(cursor)
              if isinstance(event, DamageAppliedEvent) and event.phase is EventPhase.COMPLETION]
    assert (hp - flyer.get_hp(), damage) == (0, [])


@pytest.mark.xfail(strict=True, reason="plan step 3: transfers pass a corner by the line rule's bridges")
def test_a_body_passes_a_corner_by_one_rule_for_reach_and_transfer():
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 3, z=0)
    actor = strong_entity("Probe", (0, 0, 0), "heroes", setup_actions=False)
    end = (2, 2, 0)
    see_through_barrier((0, 0, 0), CardinalDirection.EAST, 4, BoundaryStructureKind.WALL)
    one_side = (grid.raycast_clear(actor.position, end),
                grid.can_reach_between(actor.position, end, PhysicalAccess.BODY, actor.uuid),
                grid.transfer_clear(actor.position, [end], actor.uuid).tolist())
    see_through_barrier((0, 0, 0), CardinalDirection.NORTH, 4, BoundaryStructureKind.WALL)
    both_sides = (grid.can_reach_between(actor.position, end, PhysicalAccess.BODY, actor.uuid),
                  grid.transfer_clear(actor.position, [end], actor.uuid).tolist())
    assert (one_side, both_sides) == ((True, True, [True]), (False, [False]))


@pytest.mark.xfail(strict=True, reason="plan step 5: volume surfaces read the line rule's slabs")
def test_a_ceiling_hides_the_top_of_a_cloud_behind_a_wall():
    reset_spell_regression_arena(15, 17)
    grid = get_map()
    caster = create_spell_regression_actor("Observer", (0, 8, 0), "heroes", spell_slots={1: 2})
    for y in range(7, 10):
        DirectionalDoor(source_entity_uuid=caster.uuid, item_id="test.volume.wall", vertical_extent_steps=2
                        ).place_on_grid((6, y, 0), boundary_direction=CardinalDirection.EAST)
    result = FogCloud(source_entity_uuid=caster.uuid, end_position=(5, 8, 0)).apply()
    assert result is not None and not result.canceled
    zone, = grid.get_spatial_conditions()
    open_sky = caster.senses.spatial_effects[zone.uuid].upper_volume_surfaces
    grid.create_rectangle(0, 0, 15, 17, z=2)
    Entity.update_all_entities_senses()
    ceiling = caster.senses.spatial_effects[zone.uuid].upper_volume_surfaces
    assert (bool(open_sky), ceiling) == (True, ())


@pytest.mark.xfail(strict=True, reason="plan step 4: a blast's contacts depend on its column, not the floor count")
def test_a_blast_touches_the_same_objects_whatever_floors_exist_elsewhere():
    reset_engine_runtime()
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 1, z=0)
    prop = WorldItem(source_entity_uuid=uuid4(), item_id="test.raised", name="Raised object",
                     world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=True,
                                                             vertical_extent_steps=1))
    prop.place_on_grid((1, 0, 0), base_height_steps=2)
    door = build_directional_door()
    door.place_on_grid((2, 0, 0), boundary_direction=CardinalDirection.WEST)
    reached = {(0, 0, 0), (1, 0, 0)}

    def touched():
        contacts = grid.area_object_contacts(reached, geometric_positions=reached | {(2, 0, 0)}, origin=(0, 0, 0))
        return prop.uuid in contacts, door.uuid in contacts

    one_floor = touched()
    grid.set_tile(50, 50, 4)
    assert (one_floor, touched()) == ((True, True), (True, True))
