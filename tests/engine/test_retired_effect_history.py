"""Live gameplay owners work after the queue releases their completed origins."""

import pytest

from dnd.actions import Move
from dnd.blocks.base_item import BaseItem
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.core.base_block import BaseBlock
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.equipment_types import WeaponSlot
from dnd.core.events import EventPhase, EventQueue, EventType, MechanismActivationEvent
from dnd.core.life_types import LifeState
from dnd.items.spell_payloads import SpellPayloadItem
from dnd.monsters.traits import MultiattackAction
from dnd.spatial.mechanisms import LaneGeometry, materialize_finite_trap
from dnd.spatial.triggers import materialize_tripwire
from dnd.spells.evocation import DelayedBlastFireball
from dnd.spells.necromancy import SpareTheDying
from dnd.types.controls import ActivationLink
from tests.engine.test_high_level_spell_controls import cast, game, high_actor
from tests.manual.spell_regression_support import force_save_result


def release(enabled):
    if enabled:
        end = EventQueue.event_cursor()
        assert EventQueue.retire_before(end) == end, EventQueue.unfinished_lineages()
        assert not tuple(EventQueue.iter_events_since(end))


@pytest.mark.parametrize('retire', (False, True))
def test_delayed_blast_grows_and_releases_after_cast_history_leaves(game, retire):
    caster = high_actor(game)
    victim = high_actor(game, 'Victim', (9, 2, 0), 'foes')
    force_save_result(victim, 'dexterity', succeeds=False)
    cast(DelayedBlastFireball, caster, end_position=(8, 2, 0))
    item = next(item for item in BaseItem.get_all_items() if isinstance(item, SpellPayloadItem))
    release(retire)
    caster.on_turn_end()
    assert item.dice_count == 13
    release(retire)
    hp = victim.get_hp()
    with fixed_dice_faces(*([2] * 200)):
        assert caster.remove_condition('Concentrating')
    assert victim.get_hp() == hp - 26
    assert BaseBlock.get(item.uuid) is None
    release(retire)
    caster.on_turn_end()
    assert victim.get_hp() == hp - 26


@pytest.mark.parametrize('retire', (False, True))
def test_spare_the_dying_keeps_its_prepared_parent_order_after_retirement(game, retire):
    caster = high_actor(game)
    target = high_actor(game, 'Dying', (3, 2, 0))
    target.uses_death_saves = True
    target.receive_damage(target.get_hp(), DamageType.FORCE, caster.uuid)
    assert target.health.life_state is LifeState.DYING
    release(retire)
    cast(SpareTheDying, caster, target)
    assert target.health.life_state is LifeState.STABLE
    assert target.get_hp() == 0


@pytest.mark.parametrize('retire', (False, True))
def test_multiattack_keeps_current_parent_graph_after_old_history_leaves(game, retire):
    owner = high_actor(game)
    target = high_actor(game, 'Target', (3, 2, 0), 'foes')
    weapon = build_authored_item('weapon.longsword', owner.uuid)
    assert owner.loot_item(weapon) and owner.equip_item(weapon.uuid, WeaponSlot.MELEE_MAIN)
    release(retire)
    start = EventQueue.event_cursor()
    hp = target.get_hp()
    action = MultiattackAction(source_entity_uuid=owner.uuid, target_entity_uuid=target.uuid,
        attack_sequence=((WeaponSlot.MELEE_MAIN, 2),))
    with fixed_dice_faces(15, 2, 15, 2):
        result = action.apply()
    assert result is not None and not result.canceled
    attacks = [event for _, event in EventQueue.iter_events_since(start)
        if event.event_type is EventType.ATTACK and event.phase is EventPhase.DECLARATION]
    assert len(attacks) == 2
    assert target.get_hp() < hp and owner.action_economy.actions.normalized_score == 0


@pytest.mark.parametrize('retire', (False, True))
def test_installed_tripwire_fires_after_installation_history_leaves(game, retire):
    traveler = high_actor(game, position=(1, 1, 0))
    launcher = materialize_finite_trap((7, 3, 0), geometry=LaneGeometry(), direction=(-1, 0))
    materialize_tripwire((1, 1, 0), (2, 1, 0), ActivationLink(target_condition_uuid=launcher.uuid))
    traveler.update_entity_senses()
    release(retire)
    start = EventQueue.event_cursor()
    result = Move(source_entity_uuid=traveler.uuid, end_position=(2, 1, 0), prefer_safe=False).apply()
    assert result is not None and not result.canceled
    shots = [event for _, event in EventQueue.iter_events_since(start)
        if isinstance(event, MechanismActivationEvent) and event.mechanism_uuid == launcher.uuid
        and event.phase is EventPhase.COMPLETION and event.committed]
    assert len(shots) == 1
