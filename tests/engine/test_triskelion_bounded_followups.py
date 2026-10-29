"""Combined native acceptance for the eight bounded follow-ups."""

from uuid import uuid4

import pytest

from dnd.actions import Attack
from dnd.actions_functional import execute_available_action, execute_use_action
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.floorboard_cache import build_floorboard_cache
from dnd.content.items.paired_doors import place_door92
from dnd.content.items.static_architecture import place_skylight
from dnd.content.items.window_builders import place_window
from dnd.content.triskelion_terrain import platform_deck
from dnd.core.dice import fixed_dice_faces
from dnd.core.equipment_types import WeaponSlot
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, SpatialChangeEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.items.environment_interactables import LootItemAction, OpenChestAction
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import SurfaceAppearance, SurfaceDecoration
from dnd.types.physical_access import PhysicalAccess
from dnd.types.surface_appearance import FaceAppearance
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel
from dnd.types.world_placement import CARDINAL_DELTAS, WorldPlacementKind, WorldPlacementSpec, placement_support_cells
from dnd.world_facts import WorldFacts, apply_world_fact
from tests.engine.test_static_architecture import arena, walker
from tests.engine.test_windows import actor, passage

__all__ = ['arena']


@pytest.mark.parametrize('direction', tuple(CardinalDirection))
def test_wide_door_all_edges_share_actions_damage_contacts_and_retirement(arena, direction):
    grid = get_map()
    door = place_door92((5, 5, 0), direction)
    dx, dy = CARDINAL_DELTAS[direction]
    edges = tuple(((5 - dy*i, 5 + dx*i, 0), (5 - dy*i + dx, 5 + dx*i + dy, 0)) for i in range(4))
    near, far = edges[-1]
    user = walker(arena, near)
    user.update_entity_senses()
    assert grid.manual_object_contact(user.uuid, door.uuid, subjective=True) == near
    for start, end in edges:
        assert not grid.can_transition(start, end, user.uuid)
        assert not grid.can_optical_transition(start, end)
    result = execute_use_action(user, door.uuid, 'Open Door')
    assert result is not None and not result.canceled
    for start, end in edges:
        assert grid.can_transition(start, end, user.uuid)
        assert grid.can_optical_transition(start, end)
    result = execute_use_action(user, door.uuid, 'Close Door')
    assert result is not None and not result.canceled
    assert all(not grid.can_transition(a, b, user.uuid) for a, b in edges)
    door.destroy()
    placement = grid.get_object_placement(door.uuid)
    assert len(placement.covered_supports) == 4
    assert placement_support_cells(placement) == frozenset(cell for edge in edges for cell in edge)
    assert all(grid.can_transition(a, b, user.uuid) for a, b in edges)
    facts = WorldFacts()
    for _, event in EventQueue.iter_events_since(0):
        apply_world_fact(facts, event)
    assert all(door.uuid in facts.boundaries[(a, direction)] for a, _ in edges)
    assert door.retire()
    assert all(door.uuid not in grid.get_boundary_objects_at(a, direction) for a, _ in edges)
    removed = [event for _, event in EventQueue.iter_events_since(0)
        if isinstance(event, SpatialChangeEvent) and event.object_uuid == door.uuid and event.phase is EventPhase.COMPLETION]
    assert removed and placement_support_cells(placement) <= removed[-1].get_affected_positions()


def test_boundary_shape_rejects_gaps_and_normal_depth(arena):
    for offsets in (((0, 0), (0, 2)), ((0, 0), (1, 0))):
        with pytest.raises(ValueError, match='contiguous'):
            WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY, occupies_bands=True,
                vertical_extent_steps=2, footprint_offsets=offsets)


def test_wide_door_merges_visible_and_felt_edges_and_rechecks_receivers(arena):
    grid = get_map()
    for cell in grid.get_all_tiles():
        grid.set_tile_base_light(cell, LightLevel.DARKNESS)
    door = place_door92((5, 5, 0), CardinalDirection.EAST)
    user = walker(arena, (5, 7, 0))
    grid.set_tile_base_light((5, 5, 0), LightLevel.BRIGHT_LIGHT)
    user.update_entity_senses()
    seen = user.senses.objects[door.uuid]
    assert seen.visual and seen.position == (5, 5, 0)
    grid.set_tile_base_light((5, 5, 0), LightLevel.DARKNESS)
    grid.set_tile_base_light((5, 8, 0), LightLevel.BRIGHT_LIGHT)
    user.update_entity_senses()
    seen = user.senses.objects[door.uuid]
    assert seen.visual and seen.position == (5, 8, 0)
    door.retire()
    def change_receiver(event, _source):
        grid.remove_tile(6, 8, 0)
        grid.set_tile(6, 8, 1)
        return event
    handler = EventHandler(source_entity_uuid=uuid4(),
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_PLACED, event_phase=EventPhase.DECLARATION)],
        event_processor=change_receiver)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(ValueError, match='receivers changed'):
            place_door92((5, 5, 0), CardinalDirection.EAST)
    finally:
        handler.remove()
    assert all(not grid.get_boundary_objects_at((5, y, 0), CardinalDirection.EAST) for y in range(5, 9))


def test_high_window_reach_uses_support_height_and_keeps_high_sill(arena):
    grid = get_map()
    window = place_window('environment.window.triskelion_99', (3, 3, 0), CardinalDirection.EAST)
    user = actor(arena, position=(3, 3, 0))
    user.update_entity_senses()
    result = Attack(source_entity_uuid=user.uuid, weapon_slot=WeaponSlot.MELEE_MAIN,
        target_entity_uuid=window.insert.uuid).apply()
    assert result is None or result.canceled
    assert grid.attack_object_contact(user.uuid, window.insert.uuid, range_feet=5, access=PhysicalAccess.HAND) is None
    assert grid.attack_object_contact(user.uuid, window.insert.uuid, range_feet=10, access=PhysicalAccess.PROJECTILE) is not None
    grid.set_tile(2, 3, 1)
    user.move((2, 3, 1))
    assert grid.attack_object_contact(user.uuid, window.insert.uuid, range_feet=5, access=PhysicalAccess.HAND) is not None
    user.update_entity_senses()
    with fixed_dice_faces(19, 12):
        result = Attack(source_entity_uuid=user.uuid, weapon_slot=WeaponSlot.MELEE_MAIN,
            target_entity_uuid=window.insert.uuid).apply()
    assert result is not None and not result.canceled
    window.insert.destroy()
    user.move((3, 3, 0))
    assert not passage(user)
    assert not grid.can_transition((3, 3, 0), (4, 3, 0), user.uuid)
    assert window.insert.get_contact_height_offset_feet() == 0
    window.wall.destroy()
    assert grid.can_transition((3, 3, 0), (4, 3, 0), user.uuid)


def test_floorboard_cover_gates_known_commands_and_retains_actual_loot(arena):
    grid = get_map()
    cache = build_floorboard_cache(discovery_dc=20)
    loot = build_authored_item('treasure.moonstone', uuid4())
    assert cache.chest.chest_inventory.add_item(loot)
    cache.cover.place_on_grid((3, 3, 0))
    user = actor(arena, position=(3, 2, 0))
    user.update_entity_senses()
    stale_open = OpenChestAction(source_entity_uuid=user.uuid, source_item_uuid=cache.chest.uuid)
    result = stale_open.apply()
    assert result is None or result.canceled
    result = Attack(source_entity_uuid=user.uuid, weapon_slot=WeaponSlot.MELEE_MAIN,
        target_entity_uuid=cache.chest.uuid).apply()
    assert result is None or result.canceled
    assert not cache.cover.retire()
    result = execute_use_action(user, cache.cover.uuid, 'Open Chest')
    assert result is not None and not result.canceled
    search = next(row for row in user.get_available_actions().all_actions if row.display_name == 'Search Inside')
    target = next(row for row in search.valid_targets if row.target_uuid == cache.cover.uuid)
    with fixed_dice_faces(20):
        result = execute_available_action(user, search, target)
    assert result is not None and not result.canceled
    choice = next(row for row in user.get_available_actions().all_actions if row.loot_item_uuid == cache.chest.uuid)
    stale_loot = LootItemAction(source_entity_uuid=user.uuid, source_item_uuid=cache.cover.uuid, loot_item_uuid=cache.chest.uuid)
    execute_use_action(user, cache.cover.uuid, 'Close Chest')
    result = stale_loot.apply()
    assert result is None or result.canceled
    assert grid.manual_object_contact(user.uuid, cache.chest.uuid) is None
    execute_use_action(user, cache.cover.uuid, 'Open Chest')
    result = execute_available_action(user, choice, choice.valid_targets[0])
    assert result is not None and not result.canceled
    assert cache.chest.stored_in_uuid == user.inventory.uuid
    assert cache.cover.retire()
    assert cache.chest.chest_inventory.items[loot.uuid] is loot
    result = execute_use_action(user, cache.chest.uuid, 'Open Chest')
    assert result is not None and not result.canceled
    choice = next(row for row in user.get_available_actions().all_actions if row.loot_item_uuid == loot.uuid)
    result = execute_available_action(user, choice, choice.valid_targets[0])
    assert result is not None and not result.canceled and loot.stored_in_uuid == user.inventory.uuid
    second = build_floorboard_cache()
    second.cover.place_on_grid((4, 3, 0))
    second.cover.destroy()
    assert grid.get_object_position(second.chest.uuid) == (4, 3, 0)
    assert second.chest.is_active and second.cover.retire()


def test_passive_architecture_and_wall_decorations_keep_gameplay_supports(arena):
    grid = get_map()
    ring = place_skylight((1, 1, 0), ceiling_height_steps=4)
    assert len(grid.get_object_placement(ring.uuid).covered_supports) == 20
    assert grid.get_object_placement(ring.uuid).base_height_steps == 4
    assert ring.uuid not in grid.get_objects_at((3, 3, 0))
    assert grid.raycast_clear((0, 3, 0), (7, 3, 0), WorldEdgeChannel.OPTICAL)
    assert grid.get_tile(3, 3, 0).height == 0
    assert ring.retire()
    grid.create_rectangle(1, 1, 4, 4, z=1)
    cells = platform_deck((1, 1, 1))
    surfaces = [grid.get_tile(*cell).surface.appearance for cell in cells]
    assert all(grid.get_tile(*cell).height == 3 for cell in cells)
    finishes = [decoration.appearance_key for surface in surfaces for decoration in surface.decorations]
    assert finishes.count('triskelion.platform113.corner_fascia') == 4
    assert finishes.count('triskelion.platform113.edge_fascia') == 8
    for direction, position, motif in ((CardinalDirection.EAST, (7, 5, 0), 'corner_cobweb'),
            (CardinalDirection.NORTH, (8, 4, 0), 'corner_cobweb'),
            (CardinalDirection.WEST, (9, 5, 0), 'bloody_handprint_palm'),
            (CardinalDirection.SOUTH, (8, 6, 0), 'bloody_handprint_drag')):
        wall = build_authored_item('environment.wall.fantasy_f8', uuid4(), variant=ItemVisualVariantParameters(
            face_appearances=(FaceAppearance(face=direction, appearance=SurfaceAppearance(
                decorations=(SurfaceDecoration(appearance_key=f'triskelion.wall_dressing.{motif}'),))),)))
        wall.place_on_grid(position, boundary_direction=direction)
        assert not grid.can_optical_transition(position, (position[0] + CARDINAL_DELTAS[direction][0], position[1] + CARDINAL_DELTAS[direction][1], position[2]))
        assert wall.to_item_presentation_state().face_appearances[0].appearance.decorations
