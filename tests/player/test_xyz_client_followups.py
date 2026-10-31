"""Real attacks and authored bridges retain exact XYZ presentation through replay."""

from pathlib import Path
import os
import json
from uuid import uuid4

import pytest

from dnd.actions import Attack
from dnd.actions_functional import execute_use_action, get_available_actions
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.static_architecture import bridge_deck_surface, place_bridge_abutments
from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.dice import AttackOutcome, fixed_dice_faces
from dnd.core.creature_types import DamageType
from dnd.core.equipment_types import WeaponSet, WeaponSlot
from dnd.core.events import DamageAppliedEvent, EventHandler, EventPhase, EventQueue, EventType, Trigger, WorldInitializedEvent
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.encounter import setup_identity_grants
from dnd.maps.xyz_bridge import build_xyz_bridge
from dnd.player.audience import PlayerAudience
from dnd.player.capture import capture_interval, capture_lineages
from dnd.player.facts import AttackFact
from dnd.player.recorded import RecordedSequence, project_sequence
from dnd.player.reduction import decode_player_sequence, encode_player_sequence, reduce_lineage
from dnd.spells.wall_fields import WindWall
from dnd.spells.transmutation import MagicWeapon
from dnd.types.world import CardinalDirection
from dnd.world_authoring import project_world_tile, project_world_object, set_world_tile
from tests.engine.test_high_level_spell_controls import high_actor, cast
from tests.engine.test_static_architecture import arena, walker
from tests.player.test_recorded_boundary import world
from tests.player.test_triskelion_content_publication import seats, settle

__all__ = ["world", "arena", "seats"]


@pytest.fixture
def observed_world(world):
    with setup_identity_grants():
        yield world


def replay_capture(initial, lineages, name):
    native = RecordedSequence(initialization=initial, lineages=tuple(lineages))
    public = project_sequence(native)
    restored = RecordedSequence.model_validate_json(native.model_dump_json(), context=PASSIVE_EVENT_REPLAY)
    replayed = project_sequence(restored)
    assert encode_player_sequence(replayed) == encode_player_sequence(public)
    decode_player_sequence(encode_player_sequence(replayed))
    if directory := os.environ.get("XYZ_CLIENT_RECORDINGS"):
        destination = Path(directory)
        destination.mkdir(parents=True, exist_ok=True)
        (destination / f"{name}.native.json").write_text(native.model_dump_json())
        (destination / f"{name}.player.json").write_text(public.model_dump_json())
    return public


@pytest.mark.parametrize("level,hidden", [(0, False), (2, False), (2, True)])
def test_wind_wall_contact_retains_its_intercepted_support_in_player_replay(world, level, hidden):
    game, built, _ = world
    for x in range(8, 14):
        for y in range(7, 14):
            set_world_tile((x, y, 2), author_uuid=uuid4())
    caster = high_actor(game, position=(8, 8, level))
    shooter = high_actor(game, "Archer", (10, 8, level), "heroes")
    target = high_actor(game, "Target", (11, 12, level), "foes")
    observer = high_actor(game, "Lower witness", (10, 8, 0)) if hidden else shooter
    bow = build_authored_item("weapon.longbow", shooter.uuid)
    shooter.inventory.add_item(bow)
    assert shooter.equipment.equip(bow, WeaponSlot.RANGED_MAIN)
    cast(WindWall, caster, end_position=(8, 10, level), extra_target_positions=[(12, 10, level)])
    Entity.update_all_entities_senses()
    audience = PlayerAudience(controlled=(shooter.uuid, target.uuid), observers=(observer.uuid,))
    initial = capture_interval(name="XYZ Wind Wall", start_cursor=0,
        end_cursor=EventQueue.event_cursor(), observer_uuid=observer.uuid,
        battlefield_id=built.definition.battlefield_id, audience=audience)
    with fixed_dice_faces(19, 4):
        result = Attack(source_entity_uuid=shooter.uuid, target_entity_uuid=target.uuid,
            weapon_slot=WeaponSlot.RANGED_MAIN).apply()
    assert result is not None and not result.canceled
    assert result.attack_outcome is AttackOutcome.MISS
    assert result.projectile_deflection_position is not None
    assert len(result.projectile_deflection_position) == 3
    assert result.projectile_deflection_position[2] == level
    assert result.projectile_deflection_position[0] == pytest.approx(10.5)
    lineages = capture_lineages((result,), observer_uuid=observer.uuid, audience=audience)
    public = replay_capture(initial, lineages, f"wind-z{level}-{'hidden' if hidden else 'visible'}")
    facts = [node.fact for lineage in public.lineages for node in lineage.events
             if isinstance(node.fact, AttackFact) and node.fact.intercepted_by_condition_uuid is not None]
    assert facts
    assert {fact.projectile_deflection_position for fact in facts} == {
        None if hidden else result.projectile_deflection_position}


@pytest.mark.parametrize("material", ["timber", "stone"])
@pytest.mark.parametrize("orientation", [CardinalDirection.EAST, CardinalDirection.NORTH,
    CardinalDirection.WEST, CardinalDirection.SOUTH])
def test_bridge_appearances_and_stacked_actors_survive_player_replay(arena, material, orientation):
    grid = get_map()
    probes, banks = build_xyz_bridge(grid, material=material, orientation=orientation)
    EventQueue.register(WorldInitializedEvent(source_entity_uuid=uuid4(), phase=EventPhase.COMPLETION,
        use_register=False, battlefield_id="test.xyz_bridge", battlefield_name="XYZ bridge",
        bounds=grid.bounds, width=grid.width, height=grid.height,
        tiles=tuple(project_world_tile(tile) for tile in grid.get_all_tiles().values()),
        objects=tuple(project_world_object(BaseBlock.get(identity), grid.get_object_placement(identity))
            for identity in banks)))
    above = walker(arena, probes["on_deck"])
    below = walker(arena, probes["below_deck"])
    Entity.update_all_entities_senses()
    assert above.position[:2] == below.position[:2] and above.position[2] != below.position[2]
    for actor in (above, below):
        initial = capture_interval(name="XYZ bridge", start_cursor=0,
            end_cursor=EventQueue.event_cursor(), observer_uuid=actor.uuid, battlefield_id="test.xyz_bridge")
        sequence = replay_capture(initial, (), f"bridge-{material}-{orientation.value}-z{actor.position[2]}")
        state, _ = decode_player_sequence(encode_player_sequence(sequence))
        if actor is above:
            appearances = [tile.surface.appearance for p, tile in state.tiles.items() if p[2] == 2]
            assert {a.appearance_key for a in appearances} == {
                f"triskelion.entrance.{material}-bridge-cell-{index}" for index in range(8)}
            assert all(a.quarter_turns == (CardinalDirection.EAST, CardinalDirection.NORTH,
                CardinalDirection.WEST, CardinalDirection.SOUTH).index(orientation) for a in appearances)
        if actor is below:
            visible_banks = [obj for identity, obj in state.objects.items() if identity in banks]
            assert visible_banks
            assert all(obj.item.visual_item_name is not None for obj in visible_banks)
    assert len(banks) == 4


def apply_coating(actor, item):
    actor.action_economy.reset_all_costs()
    Entity.update_all_entities_senses()
    choice = next(row for row in get_available_actions(actor).self_actions
        if row.source_item_uuid == item.uuid and row.template_name.startswith("Coat Main Hand"))
    return execute_use_action(actor, item.uuid, choice.template_name)


@pytest.mark.parametrize("first,second", [("lightning", "fire"), ("fire", "lightning")])
@pytest.mark.parametrize("refuse", [None, EventType.CONDITION_APPLICATION, EventType.CONDITION_REMOVAL])
def test_consumable_coating_replacement_preserves_other_magic_and_refusal(observed_world, first, second, refuse):
    game, built, _ = observed_world
    actor = high_actor(game, position=(8, 8, 0))
    witness = high_actor(game, "Witness", (8, 9, 0))
    target = high_actor(game, "Target", (9, 8, 0), "foes")
    weapon = build_authored_item("weapon.shortsword", actor.uuid)
    assert actor.loot_item(weapon)
    assert actor.equip_item(weapon.uuid, WeaponSlot.MELEE_MAIN)
    actor.equipment.active_weapon_set = WeaponSet.MELEE
    cast(MagicWeapon, actor, actor)
    enchantment = set(weapon.active_conditions_by_uuid)
    first_item = build_authored_item(f"consumable.weapon_coat.{first}", actor.uuid)
    second_item = build_authored_item(f"consumable.weapon_coat.{second}", actor.uuid)
    assert actor.loot_item(first_item)
    assert actor.loot_item(second_item)
    result = apply_coating(actor, first_item)
    assert result is not None and not result.canceled
    old, = set(weapon.active_conditions_by_uuid) - enchantment
    Entity.update_all_entities_senses()
    initial = capture_interval(name="Coating replacement", start_cursor=0,
        end_cursor=EventQueue.event_cursor(), observer_uuid=witness.uuid,
        battlefield_id=built.definition.battlefield_id)
    if refuse is not None:
        veto = EventHandler(name="Refuse coating change", source_entity_uuid=weapon.uuid,
            trigger_conditions=[Trigger(event_type=refuse, event_phase=EventPhase.DECLARATION,
                event_target_entity_uuid=weapon.uuid)],
            event_processor=lambda event, _: event.cancel(status_message="Preserve previous coat"))
        EventQueue.add_event_handler(veto)
    try:
        changed = apply_coating(actor, second_item)
    finally:
        if refuse is not None:
            EventQueue.remove_event_handler(veto)
    assert changed is not None
    assert changed.canceled is (refuse is not None)
    expected = DamageType[(first if refuse is not None else second).upper()]
    assert weapon.extra_damage_type == [expected]
    assert enchantment <= set(weapon.active_conditions_by_uuid)
    assert len(set(weapon.active_conditions_by_uuid) - enchantment) == 1
    assert (old in weapon.active_conditions_by_uuid) is (refuse is not None)
    if refuse is None:
        assert second_item.uuid not in actor.inventory.items
    actor.action_economy.reset_all_costs()
    cursor = EventQueue.event_cursor()
    with fixed_dice_faces(19, 4, 3):
        attack = Attack(source_entity_uuid=actor.uuid, target_entity_uuid=target.uuid,
            weapon_slot=WeaponSlot.MELEE_MAIN).apply()
    assert attack is not None and not attack.canceled and attack.attack_outcome is AttackOutcome.HIT
    packets = [event for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, DamageAppliedEvent) and event.phase is EventPhase.COMPLETION]
    assert expected in {damage.damage_type for packet in packets for damage in packet.damages}
    assert DamageType[(second if refuse is not None else first).upper()] not in {damage.damage_type for packet in packets for damage in packet.damages}
    public = replay_capture(initial, capture_lineages((changed, attack), observer_uuid=witness.uuid),
        f"coating-{first}-to-{second}-{'accepted' if refuse is None else refuse.value}")
    attacks = [node.fact for lineage in public.lineages for node in lineage.events
        if isinstance(node.fact, AttackFact)]
    assert attacks
    assert all({row.damage_type for row in fact.item_effects if row.damage_type is not None} == {expected}
        for fact in attacks)
    state, lineages = decode_player_sequence(encode_player_sequence(public))
    for lineage in lineages:
        state = reduce_lineage(state, lineage)
    item = state.items[weapon.uuid]
    assert {row.damage_type for row in item.effects if row.damage_type is not None} == {expected}
    assert {row.effect_uuid for row in item.effects} == set(weapon.active_conditions_by_uuid)


@pytest.mark.parametrize("material", ["timber", "stone"])
def test_bridge_appearances_reach_worker_journals_reconnect_and_objective_replay(seats, material):
    runtime, states, _, packets = seats
    cursor = EventQueue.event_cursor()
    for x in range(4):
        for y in range(2):
            set_world_tile((9 + x, 10 + y, 2), author_uuid=uuid4(),
                surface=bridge_deck_surface(material, x * 2 + y))
    banks = place_bridge_abutments((9, 10, 0), material=material)
    above = next(actor for actor in runtime.session.game.entities.values() if actor.faction == "party")
    below = next(actor for actor in runtime.session.game.entities.values() if actor.faction == "opponent")
    Entity.update_entity_position(above, (10, 10, 2))
    Entity.update_entity_position(below, (10, 10, 0))
    settle(seats, cursor)
    assert {tile.surface.appearance.appearance_key for p, tile in states["party"].tiles.items() if p[2] == 2} == {
        f"triskelion.entrance.{material}-bridge-cell-{index}" for index in range(8)}
    assert any(body.uuid in states["opponent"].objects for body in banks)
    if directory := os.environ.get("XYZ_CLIENT_RECORDINGS"):
        (Path(directory) / f"bridge-{material}.journal.json").write_text(json.dumps(packets, separators=(",", ":")))


def test_a_descending_arrow_keeps_its_air_contact_with_a_seen_ground_wind_wall(world):
    """Review (Astra): an arrow shot down from a balcony meets a ground Wind Wall in the air (Z 1, no support there).
    The shooter sees the wall's column, so the contact reaches the player replay."""
    game, built, _ = world
    for x in range(9, 12):
        for y in range(7, 9):
            set_world_tile((x, y, 2), author_uuid=uuid4())
    caster = high_actor(game, position=(8, 8, 0))
    shooter = high_actor(game, "Archer", (10, 8, 2), "heroes")
    target = high_actor(game, "Target", (11, 13, 0), "foes")
    bow = build_authored_item("weapon.longbow", shooter.uuid)
    shooter.inventory.add_item(bow)
    assert shooter.equipment.equip(bow, WeaponSlot.RANGED_MAIN)
    cast(WindWall, caster, end_position=(8, 10, 0), extra_target_positions=[(12, 10, 0)])
    Entity.update_all_entities_senses()
    audience = PlayerAudience(controlled=(shooter.uuid, target.uuid), observers=(shooter.uuid,))
    initial = capture_interval(name="XYZ Wind Wall", start_cursor=0,
        end_cursor=EventQueue.event_cursor(), observer_uuid=shooter.uuid,
        battlefield_id=built.definition.battlefield_id, audience=audience)
    with fixed_dice_faces(19, 4):
        result = Attack(source_entity_uuid=shooter.uuid, target_entity_uuid=target.uuid,
            weapon_slot=WeaponSlot.RANGED_MAIN).apply()
    assert result is not None and not result.canceled
    contact = result.projectile_deflection_position
    assert contact is not None and contact[2] == 1 and not get_map().has_tile(round(contact[0]), round(contact[1]), 1)
    lineages = capture_lineages((result,), observer_uuid=shooter.uuid, audience=audience)
    public = replay_capture(initial, lineages, "wind-descending-visible")
    facts = [node.fact for lineage in public.lineages for node in lineage.events
             if isinstance(node.fact, AttackFact) and node.fact.intercepted_by_condition_uuid is not None]
    assert facts and {fact.projectile_deflection_position for fact in facts} == {contact}
