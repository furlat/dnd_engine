"""Behavioral coverage for the archived Protection fighting-style matrix."""

from dataclasses import dataclass

import pytest

from dnd.core.values import has_static_advantage_row
from dnd.actions import Attack, AttackEvent
from dnd.actions_functional import setup_standard_actions
from dnd.classes.fighter import FightingStyleProtection
from dnd.conditions import Invisible
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.core.equipment_types import WeaponSlot
from dnd.core.modifiers import AdvantageStatus
from dnd.entity import Entity
from dnd.game import Game
from dnd.monsters.bestiary import create_goblin, create_skeleton
from tests.engine.support import reset_combat_state
from dnd.core.gridmap import get_map


@dataclass(frozen=True)
class ProtectionScene:
    protector: Entity
    ally: Entity
    enemy: Entity


def _protection_scene(*, shield: bool = True) -> ProtectionScene:
    reset_combat_state()
    get_map().create_rectangle(0, 0, 14, 10, z=0)
    protector = create_skeleton(
        name="Protection Fighter",
        position=(4, 4, 0),
        faction="heroes",
    )
    ally = create_goblin(
        name="Protection Ally",
        position=(4, 5, 0),
        faction="heroes",
    )
    enemy = create_skeleton(
        name="Protection Enemy",
        position=(4, 6, 0),
        faction="monsters",
    )
    for entity in (protector, ally, enemy):
        entity.compose_entity()
        Game().deploy_entity(entity, entity.position)

    if shield:
        protector.equipment.equip(
            build_authored_item("shield.shield", protector.uuid),
            WeaponSlot.MELEE_OFF,
        )
    protector.add_condition(
        FightingStyleProtection(
            source_entity_uuid=protector.uuid,
            target_entity_uuid=protector.uuid,
        )
    )
    setup_standard_actions(enemy)
    Entity.update_all_entities_senses(max_distance=50)
    return ProtectionScene(protector=protector, ally=ally, enemy=enemy)


def _attack(scene: ProtectionScene, target: Entity | None = None) -> AttackEvent:
    event = Attack(
        source_entity_uuid=scene.enemy.uuid,
        target_entity_uuid=(target or scene.ally).uuid,
        weapon_slot=WeaponSlot.MELEE_MAIN,
    ).apply()
    assert isinstance(event, AttackEvent)
    assert event.attack_bonus is not None
    return event


def _has_protection_modifier(event: AttackEvent) -> bool:
    attack_bonus = event.attack_bonus
    assert attack_bonus is not None
    return has_static_advantage_row(attack_bonus, "Protection")


def test_protection_imposes_disadvantage_once_and_consumes_reaction() -> None:
    """The first eligible attack is protected and a second attack is not."""
    scene = _protection_scene()

    first = _attack(scene)

    assert _has_protection_modifier(first)
    assert first.attack_bonus is not None
    assert first.attack_bonus.advantage is AdvantageStatus.DISADVANTAGE
    assert scene.protector.action_economy.reactions.normalized_score == 0

    scene.enemy.action_economy.reset_all_costs()
    second = _attack(scene)

    assert not _has_protection_modifier(second)
    assert scene.protector.action_economy.reactions.normalized_score == 0


@pytest.mark.parametrize(
    "gate",
    ["no_shield", "target_too_far", "protect_self", "no_reaction", "unseen_attacker"],
)
def test_protection_rejects_each_ineligible_reaction_gate(gate: str) -> None:
    """Every archived eligibility gate leaves the attack unmodified."""
    scene = _protection_scene(shield=gate != "no_shield")
    target = scene.ally

    if gate == "target_too_far":
        Entity.update_entity_position(scene.ally, (4, 8, 0))
        Entity.update_entity_position(scene.enemy, (4, 9, 0))
    elif gate == "protect_self":
        target = scene.protector
        Entity.update_entity_position(scene.enemy, (4, 3, 0))
    elif gate == "no_reaction":
        scene.protector.action_economy.consume("reactions", 1)
    elif gate == "unseen_attacker":
        scene.enemy.add_condition(
            Invisible(
                source_entity_uuid=scene.enemy.uuid,
                target_entity_uuid=scene.enemy.uuid,
            )
        )
    Entity.update_all_entities_senses(max_distance=50)
    reactions_before = scene.protector.action_economy.reactions.normalized_score

    event = _attack(scene, target)

    assert not _has_protection_modifier(event)
    assert scene.protector.action_economy.reactions.normalized_score == reactions_before
