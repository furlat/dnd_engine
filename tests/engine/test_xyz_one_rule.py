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
from dnd.spells.conjuration import FogCloud, MistyStep
from dnd.spells.transmutation import FlyEffect, Telekinesis
from dnd.spells.wall_constructions import FrigidAirZone, WallOfIce, WallOfIceZone
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection, MovementMode
from dnd.types.world_placement import BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec
from tests.engine.test_combat_actions import strong_entity
from tests.engine.test_remaining_walls import cast, scene
from tests.engine.test_xyz_supported_transfers import see_through_barrier
from tests.progression.test_direct_character_origins import Species, SpeciesVariant, _resolved, apply_origin
from tests.manual.spell_regression_support import (create_spell_regression_actor, force_save_result,
                                                   reset_spell_regression_arena)


def frigid_air_scene():
    """A Wall of Ice with its first section destroyed: residual cold air 10 ft high over (5..7, 5, 0)."""
    caster = scene(6)
    cast(WallOfIce, caster)
    grid = get_map()
    zone = next(owner for owner in grid.get_spatial_conditions() if isinstance(owner, WallOfIceZone))
    BaseBlock.get(next(iter(zone.sections))).receive_damage(100, DamageType.FIRE, caster.uuid)
    air = next(owner for owner in grid.get_spatial_conditions() if isinstance(owner, FrigidAirZone))
    return grid, air


def fly(grid, start, end):
    flyer = create_spell_regression_actor("Flyer", start, "heroes")
    flyer.add_condition(FlyEffect(source_entity_uuid=flyer.uuid, target_entity_uuid=flyer.uuid))
    return flyer, lambda: Move(source_entity_uuid=flyer.uuid, end_position=end, movement_mode=MovementMode.FLYING)


def lift(grid, start, end):
    grid.set_tile(4, 1, 4)
    target = create_spell_regression_actor("Target", start, "heroes")
    caster = create_spell_regression_actor("Telekinetic caster", (4, 1, 4), "heroes", spell_slots={5: 2})
    return target, lambda: Telekinesis(source_entity_uuid=caster.uuid, target_entity_uuid=target.uuid,
                                       end_position=end)


def teleport(grid, start, end):
    caster = create_spell_regression_actor("Teleporter", start, "heroes", spell_slots={2: 1})
    return caster, lambda: MistyStep(source_entity_uuid=caster.uuid, end_position=end)


@pytest.mark.parametrize("move, start, end, cold", [
    (teleport, (5, 1, 0), (5, 6, 0), 0),  # no path: the air between is never crossed
    (fly, (5, 1, 8), (5, 6, 0), 0),    # carried high over the 10 ft air
    (fly, (5, 1, 0), (5, 6, 0), 20),   # carried at 6 ft, through it
    (lift, (5, 1, 4), (5, 6, 0), 0),   # an allied Telekinesis transfer from 20 ft, over it
], ids=["teleport", "high flight", "low flight", "telekinesis"])
def test_a_transfer_takes_cold_damage_only_where_its_body_passes_the_air(move, start, end, cold):
    grid, air = frigid_air_scene()
    assert end not in air.affected_positions
    grid.set_tile(*start)
    body, action = move(grid, start, end)
    force_save_result(body, "constitution", succeeds=False)
    Entity.update_all_entities_senses(max_distance=20)
    assert grid.transfer_clear(start, [end], body.uuid).tolist() == [True]
    hp, cursor = body.get_hp(), EventQueue.event_cursor()
    with fixed_dice_faces(*([4] * 100)):
        result = action().apply()
    assert result is not None and not result.canceled and body.position == end
    damage = [event.applied_damage for _, event in EventQueue.iter_events_since(cursor)
              if isinstance(event, DamageAppliedEvent) and event.phase is EventPhase.COMPLETION]
    assert (hp - body.get_hp(), sum(damage)) == (cold, cold)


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
    for x in range(16):
        for y in range(18):
            grid.set_tile(x, y, 2)  # each support laid is a world change the observer's settlement reads
    ceiling = caster.senses.spatial_effects[zone.uuid].upper_volume_surfaces
    assert (bool(open_sky), ceiling) == (True, ())


def test_a_roof_over_the_observer_alone_leaves_a_distant_cloud_top_seen():
    """The line to the cloud's top leaves the one roof tile below that tile's height (full scan finding 1)."""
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
    grid.set_tile(0, 8, 2)
    roofed = caster.senses.spatial_effects[zone.uuid].upper_volume_surfaces
    assert bool(open_sky) and roofed == open_sky


def test_doors_on_a_storey_overhead_leave_a_cloud_top_below_them_seen():
    """A line below a door's base passes under it: doors 40 ft up hide no part of a cloud seen over a ground wall
    (full scan, door overhead)."""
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
    for y in range(7, 10):
        for x in (6, 7):
            grid.set_tile(x, y, 8)
        DirectionalDoor(source_entity_uuid=caster.uuid, item_id="test.volume.upper_wall", vertical_extent_steps=2
                        ).place_on_grid((6, y, 8), boundary_direction=CardinalDirection.EAST)
    overhead = caster.senses.spatial_effects[zone.uuid].upper_volume_surfaces
    assert bool(open_sky) and overhead == open_sky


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
    # The prop stands at 10-15 ft (band 2), above the ground support's storey (bands 0 and 1) on both maps.
    assert (one_floor, touched()) == ((False, True), (False, True))


def test_a_naturally_stealthy_hider_is_covered_by_a_larger_creature_on_the_line():
    """Naturally Stealthy reads the cells strictly between on the one 6 ft line (it raised on 3D positions)."""
    reset_engine_runtime()
    get_map().create_rectangle(0, 0, 5, 1, z=0)
    hider = create_spell_regression_actor("Hider", (4, 0, 0), "heroes")
    apply_origin(hider, _resolved(Species.HALFLING, SpeciesVariant.LIGHTFOOT), character_level=1)
    observer = create_spell_regression_actor("Observer", (0, 0, 0), "monsters")
    open_line = hider.is_obscured_by_larger_creature_from(observer, subjective=False)
    create_spell_regression_actor("Bystander", (2, 0, 0), "monsters")
    assert (open_line, hider.is_obscured_by_larger_creature_from(observer, subjective=False)) == (False, True)
