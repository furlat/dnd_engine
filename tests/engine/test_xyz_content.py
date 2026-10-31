"""Existing content addresses exact supports; bridges and decks retain underpasses."""

from uuid import uuid4

import pytest

from dnd.actions import Move, weapon_reach
from dnd.content.glass import place_glass_shards
from dnd.content.items.cabinet_builders import place_cabinet_passage
from dnd.content.items.cresset_builders import place_cresset
from dnd.content.items.environment_item_builders import build_directional_wall, build_storage_chest
from dnd.content.items.paired_doors import place_door92
from dnd.content.items.passive_architecture_builders import PASSIVE_ARCHITECTURE_PROFILES
from dnd.content.items.window_builders import place_window
from dnd.content.items.static_architecture import place_bridge_abutments
from dnd.content.triskelion_terrain import platform_deck
from dnd.core.gridmap import get_map
from dnd.core.attack_types import NaturalWeaponSpec
from dnd.core.creature_types import DamageType
from dnd.core.effect_types import ObjectSectionVolume
from dnd.core.equipment_types import WeaponSlot
from dnd.core.events import Event, EventHandler, EventPhase, EventQueue, EventType, Range, RangeType, Trigger
from dnd.core.planes import cell_visible
from dnd.maps.xyz_bridge import build_xyz_bridge
from dnd.spatial.portals import PORTAL_HATCH_CONTENT_REF, materialize_portal
from dnd.types.traps import TrapState
from dnd.types.physical_access import PhysicalAccess
from dnd.types.world import CardinalDirection, MovementMode, WorldEdgeChannel
from dnd.world_authoring import remove_world_tile, set_world_tile
from tests.engine.test_cresset_composition import floor_torches
from tests.engine.test_static_architecture import arena, walker

__all__ = ["arena"]


@pytest.mark.parametrize("material", ("timber", "stone"))
def test_native_bridge_has_independent_passages_and_filled_banks(arena, material):
    grid = get_map()
    probes, banks = build_xyz_bridge(grid, material=material)
    below = walker(arena, probes["below_deck"])
    above = walker(arena, probes["on_deck"])
    for actor, end in ((below, (1, 2, 0)), (above, (3, 0, 2))):
        actor.update_entity_senses()
        result = Move(source_entity_uuid=actor.uuid, end_position=end).apply()
        assert result is not None and not result.canceled and actor.position == end
    assert not grid.can_transition((1, 0, 0), (0, 0, 0), below.uuid)
    assert grid.can_transition((1, 0, 2), (0, 0, 2), above.uuid)
    assert not grid.raycast_clear((-1, 0, 0), (1, 0, 0), WorldEdgeChannel.OPTICAL)
    assert grid.raycast_clear((0, 0, 2), (3, 0, 2), WorldEdgeChannel.OPTICAL)
    assert grid.raycast_clear((1, -1, 0), (1, 2, 0), WorldEdgeChannel.OPTICAL)
    assert not grid.raycast_clear((1, 0, 0), (1, 0, 2), WorldEdgeChannel.OPTICAL)
    assert len(banks) == 4
    assert {grid.get_object_placement(identity).orientation for identity in banks} == (
        {CardinalDirection.EAST, CardinalDirection.WEST} if material == "timber" else {CardinalDirection.EAST})


@pytest.mark.parametrize("orientation,xs,ys,banks", (
    (CardinalDirection.EAST, range(5, 9), range(4, 6), {(5,4,0), (5,5,0), (8,4,0), (8,5,0)}),
    (CardinalDirection.NORTH, range(4, 6), range(4, 8), {(4,4,0), (5,4,0), (4,7,0), (5,7,0)}),
    (CardinalDirection.WEST, range(2, 6), range(3, 5), {(2,3,0), (2,4,0), (5,3,0), (5,4,0)}),
    (CardinalDirection.SOUTH, range(5, 7), range(1, 5), {(5,1,0), (6,1,0), (5,4,0), (6,4,0)}),
))
def test_bridge_rotates_its_receivers_and_rejects_a_missing_landing(arena, orientation, xs, ys, banks):
    grid = get_map()
    origin = (5, 4, 0)
    uppers = tuple((x, y, 2) for x in xs for y in ys)
    for p in uppers[:-1]:
        grid.set_tile(*p)
    before = grid.iter_object_placements()
    with pytest.raises(ValueError, match="walkable support"):
        place_bridge_abutments(origin, material="timber", orientation=orientation)
    assert grid.iter_object_placements() == before
    grid.set_tile(*uppers[-1])
    placed = place_bridge_abutments(origin, material="timber", orientation=orientation)
    assert {grid.get_object_position(body.uuid) for body in placed} == banks


@pytest.mark.parametrize("material", ["timber", "stone"])
def test_bridge_banks_are_built_with_their_exact_cuts(arena, material):
    """Phase 4: the stone banks show the source's bank cuts 0, 1, 6 and 7; the timber banks share their one cut."""
    grid = get_map()
    for x in range(5, 9):
        for y in range(4, 6):
            grid.set_tile(x, y, 2)
    placed = place_bridge_abutments((5, 4, 0), material=material)
    shared = PASSIVE_ARCHITECTURE_PROFILES[f"triskelion.entrance.{material}_abutment"].visual_item_name
    assert [body.visual_item_name for body in placed] == (
        [f"triskelion.entrance.stone-cell-{cell}" for cell in (0, 1, 6, 7)] if material == "stone" else [shared] * 4)


def test_platform_adds_an_upper_floor_without_erasing_the_actor_below(arena):
    grid = get_map()
    lower_tiles = {p: grid.get_tile(*p) for p in ((x, y, 0) for x in range(2, 6) for y in range(2, 6))}
    below = walker(arena, (3, 3, 0))
    cells = platform_deck((2, 2, 0))
    assert len(cells) == 16 and {p[2] for p in cells} == {2}
    assert all(grid.get_tile(*p) is tile for p, tile in lower_tiles.items())
    above = walker(arena, (3, 3, 2))
    for actor in (below, above):
        actor.update_entity_senses()
        assert not cell_visible(actor.senses.cells, (3, 3, 2 - actor.position[2]))
        end = (4, 3, actor.position[2])
        result = Move(source_entity_uuid=actor.uuid, end_position=end).apply()
        assert result is not None and not result.canceled and actor.position == end
    with pytest.raises(ValueError, match="free upper"):
        platform_deck((2, 2, 0))


def test_upper_glass_cabinet_and_cresset_leave_lower_receivers_alone(arena):
    grid = get_map()
    grid.create_rectangle(0, 0, 12, 10, z=2)
    glass = place_glass_shards((3, 3, 2))
    assert {p[2] for p in glass.affected_positions} == {2}
    assert any(grid.get_tile(*p).get_movement_cost(MovementMode.WALKING) == 2 for p in glass.affected_positions)
    assert all(grid.get_tile(p[0], p[1], 0).get_movement_cost(MovementMode.WALKING) == 1 for p in glass.affected_positions)
    cabinet = place_cabinet_passage((7, 4, 2))
    assert not grid.can_transition((7, 4, 2), (8, 4, 2))
    assert grid.can_transition((7, 4, 0), (8, 4, 0))
    cabinet.body.destroy()
    assert grid.can_transition((7, 4, 2), (8, 4, 2))
    wall = build_directional_wall()
    wall.place_on_grid((2, 7, 2), boundary_direction=CardinalDirection.EAST)
    cresset = place_cresset(wall.uuid, lit=True)
    cresset.holder.destroy()
    torch, = floor_torches()
    assert torch.is_lit and grid.get_object_position(torch.uuid) == (3, 7, 2)
    assert not grid.get_objects_at((3, 7, 0))


def test_native_magical_hatch_transfers_to_same_xy_on_lower_support(arena):
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 3, z=2)
    traveler = walker(arena, (0, 1, 2))
    hatch = materialize_portal({(1, 1, 2)}, (1, 1, 0),
        content_ref=PORTAL_HATCH_CONTENT_REF, trap_state=TrapState.READY)
    traveler.update_entity_senses()
    result = Move(source_entity_uuid=traveler.uuid, end_position=(1, 1, 2)).apply()
    assert result is not None and not result.canceled and traveler.position == (1, 1, 0)
    assert hatch.trap_state is TrapState.ACTIVATED


def test_authoring_addresses_one_support_and_rejects_ambiguous_xy(arena):
    grid = get_map()
    lower = grid.get_tile(2, 2, 0)
    event = set_world_tile((2, 2, 2), name="Upper wood", author_uuid=uuid4())
    assert event.after.position == (2, 2, 2) and event.after.elevation_steps == 2
    assert grid.get_tile(2, 2, 0) is lower
    with pytest.raises(TypeError, match="three exact integers"):
        set_world_tile((2, 2), author_uuid=uuid4())
    remove_world_tile((2, 2, 2), author_uuid=uuid4())
    assert grid.get_tile(2, 2, 2) is None and grid.get_tile(2, 2, 0) is lower


@pytest.mark.parametrize("change", ("remove_deck", "occupy_bank"))
def test_bridge_rechecks_deck_and_other_floor_occupants_after_admission(arena, change):
    grid = get_map()
    grid.create_rectangle(4, 4, 4, 2, z=2)
    entered = []

    def edit(event, _source):
        if not entered:
            entered.append(True)
            if change == "remove_deck":
                grid.remove_tile(6, 5, 2)
            else:
                grid.set_tile(4, 4, 1)
                walker(arena, (4, 4, 1))
        return event

    handler = EventHandler(source_entity_uuid=uuid4(), trigger_conditions=[Trigger(
        event_type=EventType.SPATIAL_OBJECT_PLACED, event_phase=EventPhase.DECLARATION)], event_processor=edit)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(ValueError, match="changed during admission"):
            place_bridge_abutments((4, 4, 0), material="timber")
    finally:
        handler.remove()
    assert entered and not grid.iter_object_placements()


def test_mount_uses_the_elevated_wall_band_even_with_a_lower_owner(arena):
    grid = get_map()
    grid.set_tile(3, 2, 2)
    wall = build_directional_wall()
    wall.place_on_grid((2, 2, 0), boundary_direction=CardinalDirection.EAST, base_height_steps=2)
    assembly = place_cresset(wall.uuid)
    assert grid.get_object_position(assembly.holder.uuid) == (3, 2, 2)
    assert grid.get_object_position(assembly.torch.uuid) == (3, 2, 2)


def test_removed_wide_door_panels_are_not_reachable_phantom_contacts(arena):
    grid = get_map()
    door = place_door92((4, 2, 0), CardinalDirection.EAST)
    actor = walker(arena, (5, 2, 0))
    cause = Event(name="Removed panels", source_entity_uuid=actor.uuid,
                  event_type=EventType.BASE_ACTION, phase=EventPhase.EFFECT)
    assert grid.remove_object_section(door.uuid,
        ObjectSectionVolume(minimum_position=(4, 2, 0), base_height_steps=0), cause)
    assert grid.attack_object_contact(actor.uuid, door.uuid, range_feet=5,
        access=PhysicalAccess.WEAPON) is None


def test_discovery_keeps_a_raised_wall_reachable_from_its_own_level(arena):
    grid = get_map()
    grid.set_tile(3, 2, 2)
    actor = walker(arena, (3, 2, 2))
    wall = build_directional_wall()
    wall.place_on_grid((2, 2, 0), boundary_direction=CardinalDirection.EAST, base_height_steps=2)
    assert not grid.object_contact_beyond(wall.uuid, actor.position, 5)
    assert grid.manual_object_contact(actor.uuid, wall.uuid) == actor.position


def test_high_window_range_classification_uses_its_material_height(arena):
    window = place_window('environment.window.triskelion_99', (4, 2, 0), CardinalDirection.EAST)
    actor = walker(arena, (4, 1, 0))
    actor.update_entity_senses()
    shot = NaturalWeaponSpec(name="Short shot", dice_numbers=1, damage_dice=4,
        damage_type=DamageType.PIERCING, range=Range(type=RangeType.RANGE, normal=5, long=15))
    error, _, _, long_range, contact = weapon_reach(actor, WeaponSlot.RANGED_MAIN,
        shot, window.insert.uuid, shot.name)
    assert error is None and long_range and contact.position is not None


def test_raised_center_object_discovery_uses_material_not_owner_floor(arena):
    grid = get_map()
    grid.set_tile(6, 5, 2)
    actor = walker(arena, (6, 5, 2))
    chest = build_storage_chest("Raised chest", include_loot_all_action=False)
    chest.place_on_grid((5, 5, 0), base_height_steps=2)
    assert grid.manual_object_contact(actor.uuid, chest.uuid) is not None
    assert grid.manual_object_contact_origins(actor.uuid, chest.uuid, {actor.position}) == (actor.position,)
