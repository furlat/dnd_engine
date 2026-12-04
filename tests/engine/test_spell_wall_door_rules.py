"""Feature contracts for Phase A/B/C spell propagation across walls, doors, glass, and curved/diagonal barriers."""

from __future__ import annotations

from uuid import uuid4

import pytest

from dnd.actions import SpellEvent
from dnd.actions_functional import (
    free_aim_target,
    get_available_actions,
    preview_available_selection,
    register_spell,
)
from dnd.blocks.base_item import BaseItem
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import (
    build_authored_door,
    build_directional_door,
    build_directional_wall,
)
from dnd.content.items.window_builders import place_window
from dnd.core.aoe import Cylinder, objective_footprint
from dnd.core.base_block import LightLevel
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import (
    AreaReachEvent,
    EventPhase,
    EventQueue,
    ItemDestructionEvent,
    SensoryUpdateEvent,
    SpatialEffectChangeEvent,
    SpatialEffectChangeOperation,
)
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemDestructionProfile, ItemIntegrity
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from dnd.spatial.area_conditions import AreaCondition
from dnd.spells.conjuration import Cloudkill, Darkness, FogCloud
from dnd.spells.evocation import (
    BurningHands,
    Fireball,
    LightningBolt,
    Shatter,
    Thunderwave,
)
from dnd.spells.illusion import Silence
from dnd.types.world import CardinalDirection
from tests.manual.spell_regression_support import (
    create_spell_regression_actor,
    force_save_result,
    reset_spell_regression_arena,
)


@pytest.fixture(autouse=True)
def arena():
    reset_spell_regression_arena(20, 17)
    yield
    reset_engine_runtime()


def _completed(events, event_type):
    return [
        event for event in events
        if isinstance(event, event_type) and event.phase is EventPhase.COMPLETION
    ]


def _wall_column(x: int, y_range: range, *, gap_y: int | None = None) -> None:
    for y in y_range:
        if gap_y is not None and y == gap_y:
            continue
        build_directional_wall().place_on_grid((x, y, 0), boundary_direction=CardinalDirection.EAST)


@pytest.mark.parametrize(
    "mode,expect_through,expect_stages",
    [
        ("solid", False, 1),
        ("open_door", True, 1),
        ("broken_door", True, 2),
    ],
)
def test_fireball_solid_wall_open_door_and_door_breach(mode, expect_through, expect_stages):
    caster = create_spell_regression_actor("Caster", (2, 8, 0), "heroes", spell_slots={3: 1})
    in_room = create_spell_regression_actor("InRoom", (4, 8, 0), "enemies", hit_die_count=8)
    through_door = create_spell_regression_actor("ThroughDoor", (8, 8, 0), "enemies", hit_die_count=8)
    corner_cover = create_spell_regression_actor("CornerCover", (7, 10, 0), "enemies", hit_die_count=8)
    for actor in (in_room, through_door, corner_cover):
        force_save_result(actor, "dexterity", succeeds=False)

    _wall_column(6, range(2, 15), gap_y=None if mode == "solid" else 8)
    door = None
    if mode == "broken_door":
        door = build_authored_door("environment.door.desert_c7", hit_points=6)
        door.place_on_grid((6, 8, 0), boundary_direction=CardinalDirection.EAST)
    elif mode == "open_door":
        build_directional_door(is_open=True).place_on_grid((6, 8, 0), boundary_direction=CardinalDirection.EAST)

    Entity.update_all_entities_senses(max_distance=120)
    before = (in_room.get_hp(), through_door.get_hp(), corner_cover.get_hp())
    cursor = EventQueue.event_cursor()
    # Low rolls (8 dmg) keep 27 HP stone walls intact while shattering the 6 HP wooden door.
    with fixed_dice_faces(*([1] * 240)):
        result = Fireball(source_entity_uuid=caster.uuid, end_position=(5, 8, 0)).apply()
    assert isinstance(result, SpellEvent) and not result.canceled
    events = [event for _, event in EventQueue.iter_events_since(cursor)]
    stages = _completed(events, AreaReachEvent)
    assert len(stages) == expect_stages
    assert in_room.get_hp() < before[0]
    assert (through_door.get_hp() < before[1]) is expect_through
    # Straight-line line_of_effect never wraps backwards around the wall to hit corner cover.
    assert corner_cover.get_hp() == before[2]
    assert (7, 10, 0) not in set(result.resolved_area_positions or ())
    if mode == "broken_door":
        assert door is not None and door.integrity is ItemIntegrity.DESTROYED
        breaks = _completed(events, ItemDestructionEvent)
        door_break = next(b for b in breaks if b.target_entity_uuid == door.uuid)
        assert stages[1].prerequisite_destruction_lineages == (door_break.lineage_uuid,)


def test_fireball_off_axis_doorway_does_not_u_turn_behind_wall():
    caster = create_spell_regression_actor("Caster", (1, 2, 0), "heroes", spell_slots={3: 1})
    _wall_column(4, range(0, 10), gap_y=4)
    Entity.update_all_entities_senses(max_distance=120)
    with fixed_dice_faces(*([1] * 200)):
        result = Fireball(source_entity_uuid=caster.uuid, end_position=(3, 2, 0)).apply()
    assert isinstance(result, SpellEvent) and not result.canceled
    reached = set(result.resolved_area_positions or ())
    assert (5, 4, 0) in reached
    assert (5, 0, 0) not in reached and (5, 1, 0) not in reached and (5, 2, 0) not in reached


def test_fireball_bead_stops_on_near_side_of_unbreakable_glass_in_preview_and_execution():
    grid = get_map()
    for y in range(2, 10):
        grid.set_tile(7, y, 0, blocks_optics=False, blocks_propagation=True, name="Glass")
    caster = create_spell_regression_actor("Caster", (1, 5, 0), "heroes", spell_slots={3: 1})
    near = create_spell_regression_actor("Near", (5, 5, 0), "enemies", hit_die_count=6)
    behind = create_spell_regression_actor("Behind", (8, 5, 0), "enemies", hit_die_count=6)
    register_spell(caster, Fireball)
    Entity.update_all_entities_senses(max_distance=120)

    row = next(r for r in get_available_actions(caster).position_actions if r.behavior_id == "spell.fireball")
    preview = preview_available_selection(caster, row, (free_aim_target(row, (9, 5, 0)),))
    assert preview.geometry is not None and preview.geometry.center == (6, 5, 0)
    assert set(preview.affected_entity_uuids) == {near.uuid}

    near_hp, behind_hp = near.get_hp(), behind.get_hp()
    with fixed_dice_faces(*([2] * 120)):
        result = Fireball(source_entity_uuid=caster.uuid, end_position=(9, 5, 0)).apply()
    assert isinstance(result, SpellEvent) and not result.canceled
    assert result.aoe_position == (6, 5, 0)
    assert near.get_hp() < near_hp
    assert behind.get_hp() == behind_hp


def test_fireball_bead_shatters_breakable_glass_window_and_blasts_through():
    caster = create_spell_regression_actor("Caster", (2, 5, 0), "heroes", spell_slots={3: 1})
    behind = create_spell_regression_actor("Behind", (8, 5, 0), "enemies", hit_die_count=8)
    force_save_result(behind, "dexterity", succeeds=False)
    for y in range(1, 11):
        if y != 5:
            build_directional_wall().place_on_grid((6, y, 0), boundary_direction=CardinalDirection.EAST)
    assembly = place_window("environment.window.decorative_98", (7, 5, 0), CardinalDirection.WEST)
    assert assembly.insert is not None
    assembly.insert.health = BaseItem.create_item_health(assembly.insert.uuid, 6)
    Entity.update_all_entities_senses(max_distance=120)

    before = behind.get_hp()
    cursor = EventQueue.event_cursor()
    with fixed_dice_faces(*([2] * 240)):
        result = Fireball(source_entity_uuid=caster.uuid, end_position=(9, 5, 0)).apply()
    assert isinstance(result, SpellEvent) and not result.canceled
    assert result.aoe_position == (6, 5, 0)
    assert assembly.insert.integrity is ItemIntegrity.DESTROYED
    assert behind.get_hp() < before
    stages = _completed([e for _, e in EventQueue.iter_events_since(cursor)], AreaReachEvent)
    assert len(stages) >= 2
    assert (8, 5, 0) in stages[1].newly_reached_positions


def test_cloud_path_budget_caps_u_turn_while_curling_around_open_door():
    caster = create_spell_regression_actor("Caster", (1, 2, 0), "heroes", spell_slots={1: 1})
    _wall_column(4, range(0, 10), gap_y=4)
    Entity.update_all_entities_senses(max_distance=120)
    result = FogCloud(source_entity_uuid=caster.uuid, end_position=(3, 2, 0)).apply()
    assert isinstance(result, SpellEvent) and not result.canceled
    zone, = (c for c in get_map().get_spatial_conditions() if isinstance(c, AreaCondition))
    reached = zone.affected_positions
    assert {(5, 4, 0), (5, 5, 0), (5, 3, 0)} <= reached
    assert (5, 2, 0) not in reached and (5, 1, 0) not in reached and (5, 0, 0) not in reached


@pytest.mark.parametrize("spell_type,slot", [(FogCloud, 1), (Cloudkill, 5)])
@pytest.mark.parametrize("breach_kind", ["open", "destroy"])
def test_gas_cloud_expands_on_door_open_or_destroy_and_keeps_trapped_gas_on_close(spell_type, slot, breach_kind):
    caster = create_spell_regression_actor("Caster", (1, 8, 0), "heroes", spell_slots={slot: 1})
    _wall_column(6, range(0, 17), gap_y=8)
    door = build_directional_door(is_open=False)
    door.place_on_grid((6, 8, 0), boundary_direction=CardinalDirection.EAST)
    Entity.update_all_entities_senses(max_distance=120)

    result = spell_type(source_entity_uuid=caster.uuid, end_position=(5, 8, 0)).apply()
    assert isinstance(result, SpellEvent) and not result.canceled
    zone, = (c for c in get_map().get_spatial_conditions() if isinstance(c, AreaCondition))
    assert all(x <= 6 for x, _, _ in zone.affected_positions)

    if breach_kind == "open":
        door.open()
    else:
        door.destroy()
    assert {(7, 8, 0), (7, 9, 0), (7, 10, 0)} <= zone.affected_positions

    if breach_kind == "open":
        spilled = set(zone.affected_positions)
        door.close()
        assert zone.affected_positions == spilled


def test_darkness_and_silence_expand_on_open_and_cutoff_on_close():
    caster = create_spell_regression_actor("Caster", (1, 8, 0), "heroes", spell_slots={2: 2})
    victim = create_spell_regression_actor("Listener", (7, 8, 0), "enemies")
    _wall_column(6, range(0, 17), gap_y=8)
    door = build_directional_door(is_open=False)
    door.place_on_grid((6, 8, 0), boundary_direction=CardinalDirection.EAST)
    Entity.update_all_entities_senses(max_distance=120)

    dark_cast = Darkness(source_entity_uuid=caster.uuid, end_position=(5, 8, 0)).apply()
    assert isinstance(dark_cast, SpellEvent) and not dark_cast.canceled
    dark_zone, = (c for c in get_map().get_spatial_conditions() if isinstance(c, AreaCondition))
    tile_behind = get_map().get_tile(7, 8, 0)
    assert tile_behind is not None
    lit_before = tile_behind.resolved_light_level
    assert (7, 8, 0) not in dark_zone.affected_positions

    door.open()
    assert (7, 8, 0) in dark_zone.affected_positions
    assert tile_behind.resolved_light_level is LightLevel.DARKNESS

    door.close()
    assert (7, 8, 0) not in dark_zone.affected_positions
    assert tile_behind.resolved_light_level is lit_before

    # Replace Darkness with Silence on the next turn (casting drops previous concentration).
    caster.on_turn_start(round_number=2, turn_index=0)
    silence_cast = Silence(source_entity_uuid=caster.uuid, end_position=(5, 8, 0)).apply()
    assert isinstance(silence_cast, SpellEvent) and not silence_cast.canceled
    silence_zone, = (c for c in get_map().get_spatial_conditions() if isinstance(c, AreaCondition))
    assert (7, 8, 0) not in silence_zone.affected_positions
    assert not any("deafen" in (c.name or "").lower() or "silence" in (c.name or "").lower()
                   for c in victim.active_conditions.values())

    door.open()
    assert (7, 8, 0) in silence_zone.affected_positions
    assert any("deafen" in (c.name or "").lower() or "silence" in (c.name or "").lower()
               for c in victim.active_conditions.values())

    door.close()
    assert (7, 8, 0) not in silence_zone.affected_positions
    assert not any("deafen" in (c.name or "").lower() or "silence" in (c.name or "").lower()
                   for c in victim.active_conditions.values())


@pytest.mark.parametrize(
    "spell_type,slot,caster_pos,aim_pos,victim_pos,dice_face",
    [
        (LightningBolt, 3, (3, 8, 0), (10, 8, 0), (8, 8, 0), 2),
        (Thunderwave, 1, (5, 8, 0), (6, 8, 0), (7, 8, 0), 6),
        (Shatter, 2, (2, 8, 0), (6, 8, 0), (7, 8, 0), 4),
    ],
)
def test_barrier_only_staged_breach_spares_ambient_furniture(
    spell_type, slot, caster_pos, aim_pos, victim_pos, dice_face,
):
    caster = create_spell_regression_actor("Caster", caster_pos, "heroes", spell_slots={slot: 1})
    victim = create_spell_regression_actor("Sheltered", victim_pos, "enemies", hit_die_count=8)
    _wall_column(6, range(2, 15), gap_y=8)
    door = build_authored_door("environment.door.desert_c7", hit_points=6)
    door.place_on_grid((6, 8, 0), boundary_direction=CardinalDirection.EAST)
    chair = BaseItem(
        source_entity_uuid=uuid4(),
        item_id="test.ambient_chair",
        name="Wooden Chair",
        is_targetable=True,
        blocks_propagation_field=False,
        health=BaseItem.create_item_health(caster.uuid, 4),
        destruction_profile=ItemDestructionProfile(name="Splinters"),
    )
    chair.place_on_grid((6, 8, 0))
    Entity.update_all_entities_senses(max_distance=120)

    before_hp = victim.get_hp()
    cursor = EventQueue.event_cursor()
    with fixed_dice_faces(*([dice_face] * 240)):
        result = spell_type(source_entity_uuid=caster.uuid, end_position=aim_pos).apply()
    assert isinstance(result, SpellEvent) and not result.canceled
    assert door.integrity is ItemIntegrity.DESTROYED
    assert victim.get_hp() < before_hp
    # Ambient non-barrier prop stays completely untouched (no furniture destruction storm!).
    assert chair.integrity is ItemIntegrity.INTACT and chair.get_hp() == 4
    events = [e for _, e in EventQueue.iter_events_since(cursor)]
    stages = _completed(events, AreaReachEvent)
    assert len(stages) >= 2
    door_break = next(b for b in _completed(events, ItemDestructionEvent) if b.target_entity_uuid == door.uuid)
    assert door_break.lineage_uuid in stages[1].prerequisite_destruction_lineages


def test_burning_hands_cardinal_cone_is_triangular_fan_and_stops_at_wall():
    caster = create_spell_regression_actor("Caster", (4, 8, 0), "heroes", spell_slots={1: 2})
    Entity.update_all_entities_senses(max_distance=120)
    with fixed_dice_faces(*([2] * 40)):
        open_cast = BurningHands(source_entity_uuid=caster.uuid, end_position=(9, 8, 0)).apply()
    assert isinstance(open_cast, SpellEvent) and not open_cast.canceled
    assert set(open_cast.resolved_area_positions or ()) == {
        (5, 8, 0), (6, 7, 0), (6, 8, 0), (6, 9, 0), (7, 8, 0),
    }
    _wall_column(5, range(5, 12))
    caster.on_turn_start(round_number=2, turn_index=0)
    Entity.update_all_entities_senses(max_distance=120)
    with fixed_dice_faces(*([2] * 40)):
        blocked_cast = BurningHands(source_entity_uuid=caster.uuid, end_position=(9, 8, 0)).apply()
    assert isinstance(blocked_cast, SpellEvent) and not blocked_cast.canceled
    assert set(blocked_cast.resolved_area_positions or ()) == {(5, 8, 0)}


def test_cylinder_respects_indoor_ceiling_and_outdoor_overhang_shelter():
    grid = get_map()
    shape = Cylinder(radius_feet=15, height_feet=40)
    # Outdoor origin at (5, 5, 0) with overhang roof (z=2) covering x >= 7.
    grid.create_rectangle(7, 2, 12, 9, z=2)
    outdoor_fp = objective_footprint(shape, (5, 5, 0), (5, 5, 0))
    assert (5, 5, 0) in outdoor_fp and (6, 5, 0) in outdoor_fp
    assert (7, 5, 0) not in outdoor_fp and (8, 5, 0) not in outdoor_fp

    # Extend roof over the origin -> indoor cylinder uses lateral line_of_effect.
    grid.create_rectangle(2, 2, 6, 9, z=2)
    _wall_column(6, range(1, 11))
    indoor_fp = objective_footprint(shape, (5, 5, 0), (5, 5, 0))
    assert (5, 5, 0) in indoor_fp and (6, 5, 0) in indoor_fp
    assert (7, 5, 0) not in indoor_fp


def test_diagonal_and_curved_walls_clip_fireball_lightning_and_fog_cloud():
    grid = get_map()
    # 1. Diagonal rising wall chain along (s, s, 0) for s in 2..9.
    diag_pieces = {}
    for s in range(2, 10):
        piece = build_authored_item("environment.wall.dressed_stone_diagonal_rising", uuid4())
        piece.health = BaseItem.create_item_health(piece.uuid, 60)
        piece.place_on_grid((s, s, 0), orientation=CardinalDirection.EAST, base_height_steps=0)
        diag_pieces[s] = piece

    caster = create_spell_regression_actor("Caster", (2, 7, 0), "heroes", spell_slots={1: 1, 3: 2})
    sheltered = create_spell_regression_actor("Sheltered", (6, 3, 0), "enemies", hit_die_count=8)
    Entity.update_all_entities_senses(max_distance=120)

    # Bead aimed across the diagonal wall snaps onto the NW side.
    impact = grid.resolve_propagation_impact((2, 7, 0), (7, 2, 0))
    assert impact[1] > impact[0], f"Expected impact on NW side of diagonal, got {impact}"

    before_hp = sheltered.get_hp()
    with fixed_dice_faces(*([1] * 240)):
        fb = Fireball(source_entity_uuid=caster.uuid, end_position=(3, 6, 0)).apply()
    assert isinstance(fb, SpellEvent) and not fb.canceled
    assert (6, 3, 0) not in set(fb.resolved_area_positions or ())
    assert sheltered.get_hp() == before_hp

    # FogCloud cannot seep across closed diagonal wall joints.
    caster.on_turn_start(round_number=2, turn_index=0)
    fog = FogCloud(source_entity_uuid=caster.uuid, end_position=(3, 6, 0)).apply()
    assert isinstance(fog, SpellEvent) and not fog.canceled
    fog_zone, = (c for c in grid.get_spatial_conditions() if isinstance(c, AreaCondition))
    assert (6, 3, 0) not in fog_zone.affected_positions

    # Weakening the diagonal piece along the ray (2, 7) -> (7, 2)? Aim straight through (4, 4) from (2, 6).
    # First confirm a bolt through the intact corner joint (2,7)->(6,3) is stopped cleanly.
    caster.on_turn_start(round_number=3, turn_index=0)
    with fixed_dice_faces(*([1] * 120)):
        blocked_lb = LightningBolt(source_entity_uuid=caster.uuid, end_position=(6, 3, 0)).apply()
    assert isinstance(blocked_lb, SpellEvent) and not blocked_lb.canceled
    assert (6, 3, 0) not in set(blocked_lb.resolved_area_positions or ())

    # Now fire directly into a weakened diagonal piece (4, 4, 0): Stage 0 shatters it and Stage 1 hits (6, 2, 0)!
    direct_caster = create_spell_regression_actor("DirectCaster", (2, 6, 0), "heroes", spell_slots={3: 1})
    direct_victim = create_spell_regression_actor("DirectVictim", (6, 2, 0), "enemies", hit_die_count=8)
    diag_pieces[4].health = BaseItem.create_item_health(diag_pieces[4].uuid, 6)
    Entity.update_all_entities_senses(max_distance=120)
    direct_before = direct_victim.get_hp()
    with fixed_dice_faces(*([2] * 240)):
        lb = LightningBolt(source_entity_uuid=direct_caster.uuid, end_position=(6, 2, 0)).apply()
    assert isinstance(lb, SpellEvent) and not lb.canceled
    assert diag_pieces[4].integrity is ItemIntegrity.DESTROYED
    assert direct_victim.get_hp() < direct_before

    # 2. Curved circular tower bastion shields behind its thick arc while corner-clip passes through.
    reset_spell_regression_arena(18, 15)
    grid = get_map()
    arc_cells = ((7, 5, 0), (8, 6, 0), (8, 7, 0), (8, 8, 0), (7, 9, 0))
    for cell in arc_cells:
        tower = build_authored_item("environment.wall.tower_curve_2", uuid4())
        tower.health = BaseItem.create_item_health(tower.uuid, 80)
        tower.place_on_grid(cell, base_height_steps=1)
    # Also place a thin corner-clip on the open west side: must NOT block Fireball.
    clip = build_authored_item("environment.wall.arena_curve_1", uuid4())
    clip.place_on_grid((5, 7, 0), base_height_steps=0)

    caster2 = create_spell_regression_actor("Caster2", (3, 7, 0), "heroes", spell_slots={3: 1})
    behind_curve = create_spell_regression_actor("BehindCurve", (9, 7, 0), "enemies", hit_die_count=8)
    in_front = create_spell_regression_actor("InFront", (6, 7, 0), "enemies", hit_die_count=8)
    Entity.update_all_entities_senses(max_distance=120)

    assert grid.resolve_propagation_impact((3, 7, 0), (6, 7, 0)) == (6, 7, 0)
    with fixed_dice_faces(*([1] * 240)):
        fb2 = Fireball(source_entity_uuid=caster2.uuid, end_position=(6, 7, 0)).apply()
    assert isinstance(fb2, SpellEvent) and not fb2.canceled
    assert in_front.get_hp() < in_front.get_max_hp()
    assert behind_curve.get_hp() == behind_curve.get_max_hp()
    assert (9, 7, 0) not in set(fb2.resolved_area_positions or ())


def test_twelve_observers_door_open_settles_once_and_ignores_far_unchanged_observers():
    reset_spell_regression_arena(30, 17)
    caster = create_spell_regression_actor("Caster", (12, 8, 0), "heroes", spell_slots={2: 1, 3: 1})
    # Wall separating room A (x<=14) and room B (x>=15), door at (14, 8)|E.
    _wall_column(14, range(0, 17), gap_y=8)
    door = build_directional_door(is_open=False)
    door.place_on_grid((14, 8, 0), boundary_direction=CardinalDirection.EAST)
    near_observers = [
        create_spell_regression_actor(f"Near{i}", (15, 6 + i, 0), "enemies")
        for i in range(6)
    ]
    far_observers = [
        create_spell_regression_actor(f"Far{i}", (1, 5 + i, 0), "heroes")
        for i in range(6)
    ]
    Entity.update_all_entities_senses(max_distance=20)
    # Far observers have 8-tile sight covering the unchanged west edge of the cloud (x=6..9),
    # without reaching the door or newly spilled cells at x>=14.
    for observer in far_observers:
        observer.update_entity_senses(max_distance=8)
    for observer in near_observers:
        observer.update_entity_senses(max_distance=8)

    # Level-2 FogCloud (r=8 -> x=6..14 west of closed door).
    cast = FogCloud(source_entity_uuid=caster.uuid, end_position=(14, 8, 0), cast_at_level=2).apply()
    assert isinstance(cast, SpellEvent) and not cast.canceled
    zone, = (c for c in get_map().get_spatial_conditions() if isinstance(c, AreaCondition))
    assert all(x <= 14 for x, _, _ in zone.affected_positions)

    sensory_system = next(iter(EventQueue._pre_completion_systems.values()))
    settle_calls: list[int] = []
    original_settle = sensory_system._settle

    def tracked_settle(observers, events, *, shared):
        settle_calls.append(len(observers))
        return original_settle(observers, events, shared=shared)

    sensory_system._settle = tracked_settle
    open_cursor = EventQueue.event_cursor()
    try:
        door.open()
    finally:
        sensory_system._settle = original_settle

    assert (15, 8, 0) in zone.affected_positions
    assert len(settle_calls) == 1, f"Expected exactly 1 _settle() pass, got {settle_calls}"
    sensory_events = [
        e for _, e in EventQueue.iter_events_since(open_cursor)
        if isinstance(e, SensoryUpdateEvent)
    ]
    settlement_ids = {e.settlement for e in sensory_events}
    assert len(settlement_ids) == 1, f"Expected 1 batched settlement, got {settlement_ids}"
    woken = {e.observer_uuid for e in sensory_events}
    assert {o.uuid for o in near_observers} & woken
    assert not (woken & {o.uuid for o in far_observers}), "Observers watching only unchanged cloud edge must not wake up"

    # Coalescing check: Fireball destroying two closed doors in Stage 0 refreshes FogCloud once.
    reset_spell_regression_arena(20, 17)
    caster2 = create_spell_regression_actor("Caster2", (2, 8, 0), "heroes", spell_slots={1: 1, 3: 1})
    for y in range(0, 17):
        if y not in (7, 9):
            build_directional_wall().place_on_grid((6, y, 0), boundary_direction=CardinalDirection.EAST)
    d1 = build_authored_door("environment.door.desert_c7", hit_points=6)
    d2 = build_authored_door("environment.door.desert_c7", hit_points=6)
    d1.place_on_grid((6, 7, 0), boundary_direction=CardinalDirection.EAST)
    d2.place_on_grid((6, 9, 0), boundary_direction=CardinalDirection.EAST)
    blaster = create_spell_regression_actor("Blaster", (10, 8, 0), "enemies", spell_slots={3: 1})
    Entity.update_all_entities_senses(max_distance=120)
    FogCloud(source_entity_uuid=caster2.uuid, end_position=(5, 8, 0)).apply()
    fog2, = (c for c in get_map().get_spatial_conditions() if isinstance(c, AreaCondition))
    assert all(x <= 6 for x, _, _ in fog2.affected_positions)

    # Enemy blaster in the clear east room blows open both closed doors in Stage 0;
    # the west room's FogCloud must coalesce both openings into one footprint change.
    cursor = EventQueue.event_cursor()
    with fixed_dice_faces(*([1] * 240)):
        fb = Fireball(source_entity_uuid=blaster.uuid, end_position=(7, 8, 0)).apply()
    assert isinstance(fb, SpellEvent) and not fb.canceled
    assert d1.integrity is ItemIntegrity.DESTROYED and d2.integrity is ItemIntegrity.DESTROYED
    assert {(7, 7, 0), (7, 9, 0)} <= fog2.affected_positions
    footprint_changes = [
        e for _, e in EventQueue.iter_events_since(cursor)
        if isinstance(e, SpatialEffectChangeEvent)
        and e.phase is EventPhase.COMPLETION
        and e.spatial_effect_uuid == fog2.uuid
        and e.operation is SpatialEffectChangeOperation.FOOTPRINT_CHANGED
    ]
    assert len(footprint_changes) == 1, f"Expected 1 coalesced cloud refresh, got {len(footprint_changes)}"


def test_all_cone_position_aoe_spells_record_clipped_resolved_area_positions():
    """ConeOfCold, Fear, and ColorSpray inherit BaseAction._resolve_execution_targets and must emit clipped footprints."""
    from dnd.spells.evocation import ConeOfCold
    from dnd.spells.illusion import ColorSpray, Fear

    # 1. Solid wall blocks ConeOfCold in Room A (x <= 6); Room B cells excluded from resolved_area_positions.
    reset_spell_regression_arena(22, 15)
    caster = create_spell_regression_actor("Caster", (4, 7, 0), "heroes", spell_slots={1: 2, 3: 2, 5: 2})
    near_foe = create_spell_regression_actor("NearFoe", (6, 7, 0), "enemies")
    far_foe = create_spell_regression_actor("FarFoe", (8, 7, 0), "enemies")
    _wall_column(6, range(0, 15))
    Entity.update_all_entities_senses(max_distance=120)
    with fixed_dice_faces(*([1] * 60)):
        solid_coc = ConeOfCold(source_entity_uuid=caster.uuid, end_position=(10, 7, 0)).apply()
    assert isinstance(solid_coc, SpellEvent) and not solid_coc.canceled
    solid_cells = set(solid_coc.resolved_area_positions or ())
    assert solid_cells and all(x <= 6 for x, _, _ in solid_cells)
    assert near_foe.get_hp() < near_foe.get_max_hp()
    assert far_foe.get_hp() == far_foe.get_max_hp()

    # 2. Open 1-tile doorway at (6, 7)|E pinches ConeOfCold (32 cells) & Fear (12 cells), shielding jamb corner (7, 8, 0).
    reset_spell_regression_arena(22, 15)
    caster_b = create_spell_regression_actor("CasterB", (4, 7, 0), "heroes", spell_slots={1: 2, 3: 2, 5: 2})
    caster_f = create_spell_regression_actor("CasterF", (5, 7, 0), "heroes", spell_slots={3: 2})
    caster_c = create_spell_regression_actor("CasterC", (6, 7, 0), "heroes", spell_slots={1: 2})
    _wall_column(6, range(0, 15), gap_y=7)
    door = build_directional_door(is_open=True)
    door.place_on_grid((6, 7, 0), boundary_direction=CardinalDirection.EAST)
    corner_safe = create_spell_regression_actor("CornerSafe", (7, 8, 0), "enemies")
    beyond = create_spell_regression_actor("Beyond", (9, 7, 0), "enemies")
    Entity.update_all_entities_senses(max_distance=120)

    with fixed_dice_faces(*([1] * 60)):
        open_coc = ConeOfCold(source_entity_uuid=caster_b.uuid, end_position=(10, 7, 0)).apply()
    coc_cells = set(open_coc.resolved_area_positions or ())
    assert len(coc_cells) == 32
    assert (7, 7, 0) in coc_cells and (9, 7, 0) in coc_cells
    assert (7, 8, 0) not in coc_cells and (7, 6, 0) not in coc_cells
    assert corner_safe.get_hp() == corner_safe.get_max_hp()
    assert beyond.get_hp() < beyond.get_max_hp()

    fear_cast = Fear(source_entity_uuid=caster_f.uuid, end_position=(9, 7, 0)).apply()
    fear_cells = set(fear_cast.resolved_area_positions or ())
    assert len(fear_cells) == 12
    assert (7, 7, 0) in fear_cells and (7, 8, 0) not in fear_cells

    # 3. ColorSpray overrides get_all_targets() (HP pool), yet still records its exact 5-tile threshold cone footprint.
    cs_cast = ColorSpray(source_entity_uuid=caster_c.uuid, end_position=(9, 7, 0)).apply()
    cs_cells = set(cs_cast.resolved_area_positions or ())
    assert cs_cells == {(7, 7, 0), (8, 6, 0), (8, 7, 0), (8, 8, 0), (9, 7, 0)}
