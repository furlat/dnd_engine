"""Fireplace rubble and Window97 use the existing damage, terrain and passage owners."""

from uuid import uuid4

import pytest

from dnd.actions import Attack
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.content.items.window_builders import place_window
from dnd.core.creature_types import DamageType, Size
from dnd.core.dice import fixed_dice_faces
from dnd.core.equipment_types import WeaponSlot
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import Material
from dnd.types.physical_access import ContactPassage
from dnd.types.world import CardinalDirection, MovementMode, WorldEdgeChannel
from dnd.world_facts import WorldFacts, apply_world_fact
from tests.engine.test_windows import actor, arena, passage

__all__ = ["arena"]


@pytest.mark.parametrize(("design", "cold"), (
    ("large", False), ("huge", False), ("ornate", False), ("grand", False), ("grand", True),
))
def test_fireplace_remains_reach_two_steps_without_blocking_or_replacing_floor(arena, design, cold):
    grid = get_map()
    supports = {point: grid.get_tile(*point) for point in ((3, 3, 0), (4, 3, 0))}
    fireplace = build_world_prop("environment.furniture.fireplace",
        variant=ItemVisualVariantParameters(visual_variant_id=design),
        integrity=ItemIntegrity.DESTROYED if cold else ItemIntegrity.INTACT)
    fireplace.place_on_grid((3, 3, 0))
    if not cold:
        assert all(not grid.is_walkable_for(*point) for point in supports)
        fireplace.receive_damage(fireplace.get_hp(), DamageType.BLUDGEONING, uuid4())
    placement = grid.get_object_placement(fireplace.uuid)
    assert placement is not None and set(placement.positions) == set(supports)
    assert placement.top_height_steps - placement.base_height_steps == 2 and not placement.occupies_bands
    for point, tile in supports.items():
        assert tile is not None and grid.get_tile(*point) is tile
        assert grid.is_walkable_for(*point) and tile.get_movement_cost(MovementMode.WALKING) == 2
    assert not fireplace.blocks_optics_at_center() and not fireplace.blocks_propagation()
    facts = WorldFacts()
    for _, event in EventQueue.iter_events_since(0):
        apply_world_fact(facts, event)
    fact = facts.objects[fireplace.uuid]
    assert fact.placement == placement
    assert fact.item.integrity is ItemIntegrity.DESTROYED and fact.item.visual_variant_id == design


@pytest.mark.parametrize("side", ((2, 2, 0), (3, 2, 0)))
@pytest.mark.parametrize("look", (None, "resin_smeared", "feasting_fighting", "red_green",
    "green_nymphs", "snowy_peaks", "bathing_blue_nymphs", "dirty_unspecified"))
def test_window97_is_transparent_then_one_attack_clears_the_whole_insert(arena, side, look):
    grid = get_map()
    assembly = place_window("environment.window.decorative_97", (2, 2, 0), CardinalDirection.EAST,
        insert_variant=ItemVisualVariantParameters(visual_variant_id=look))
    insert = assembly.insert
    assert insert is not None
    facts = insert.to_item_presentation_state()
    assert facts.visual_variant_id == look
    assert insert.armor_class == 13 and insert.get_hp() == 12
    assert facts.boundary_structure is not None and facts.boundary_structure.material is Material.GLASS
    assert set(facts.boundary_structure.blocked_channels) == {WorldEdgeChannel.MOVEMENT, WorldEdgeChannel.PROPAGATION}
    assert facts.supported_by_uuid == assembly.wall.uuid
    assert grid.can_optical_transition((2, 2, 0), (3, 2, 0))
    assert not grid.can_propagate_transition((2, 2, 0), (3, 2, 0))
    entity = actor(arena, position=side, size=Size.SMALL)
    assert not passage(entity)
    hp = assembly.wall.get_hp()
    with fixed_dice_faces(19, 12):
        entity.update_entity_senses()
        hit = Attack(weapon_slot=WeaponSlot.MELEE_MAIN, source_entity_uuid=entity.uuid,
            target_entity_uuid=insert.uuid).apply()
    assert hit is not None and not hit.canceled
    assert insert.integrity is ItemIntegrity.DESTROYED and assembly.wall.get_hp() == hp
    broken = insert.to_item_presentation_state()
    assert broken.boundary_structure is not None and broken.boundary_structure.blocked_channels == ()
    assert broken.contact_passage is ContactPassage.CLEAR
    assert grid.can_propagate_transition((2, 2, 0), (3, 2, 0))
    assert grid.can_optical_transition((2, 2, 0), (3, 2, 0))
    assert not grid.can_transition((2, 2, 0), (3, 2, 0), entity.uuid)  # The masonry sill still requires a climb.
    crossing, = passage(entity)
    result = crossing.apply()
    assert result is not None and not result.canceled
    assert entity.position == ((3, 2, 0) if side == (2, 2, 0) else (2, 2, 0))


def test_window97_keeps_its_small_aperture_until_the_parent_wall_is_destroyed(arena):
    grid = get_map()
    assembly = place_window("environment.window.decorative_97", (2, 2, 0), CardinalDirection.EAST,
        insert_destroyed=True)
    entity = actor(arena, size=Size.MEDIUM)
    assert not passage(entity) and not grid.can_transition((2, 2, 0), (3, 2, 0), entity.uuid)
    assembly.wall.receive_damage(100, DamageType.BLUDGEONING, entity.uuid)
    assert assembly.insert is not None and assembly.insert.integrity is ItemIntegrity.DESTROYED
    assert grid.can_transition((2, 2, 0), (3, 2, 0), entity.uuid)
    assert not grid.get_connectors_at((2, 2, 0))
