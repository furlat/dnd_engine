"""Regressions for authoritative, entity-owned life-state derivation."""

from uuid import uuid4

import pytest

from dnd.actions_functional import setup_standard_actions
from dnd.blocks.abilities import AbilityConfig, AbilityScoresConfig
from dnd.blocks.action_economy import ActionEconomyConfig
from dnd.blocks.equipment import EquipmentConfig
from dnd.blocks.health import HealthConfig, HitDiceConfig
from dnd.core.life_types import LifeState
from dnd.core.base_object import BaseObject
from dnd.core.events import DamageAppliedEvent, EventPhase, EventQueue, LifeStateChangeEvent, TakeDamageEvent
from dnd.core.creature_types import DamageType
from dnd.entity import Entity, EntityConfig
from dnd.core.gridmap import get_map
from tests.engine.test_combat_actions import (
    reset_core_action_state,
    strong_entity,
)


def _raw_configured_entity(name: str, state: LifeState) -> Entity:
    """Create an entity with no action/rules bootstrap calls."""
    config = EntityConfig(
        ability_scores=AbilityScoresConfig(
            strength=AbilityConfig(ability_score=12),
            dexterity=AbilityConfig(ability_score=12),
            constitution=AbilityConfig(ability_score=12),
            intelligence=AbilityConfig(ability_score=10),
            wisdom=AbilityConfig(ability_score=10),
            charisma=AbilityConfig(ability_score=10),
        ),
        health=HealthConfig(
            life_state=state,
            hit_dices=[
                HitDiceConfig(
                    hit_dice_value=8,
                    hit_dice_count=2,
                    mode="maximums",
                )
            ],
        ),
        equipment=EquipmentConfig(),
        action_economy=ActionEconomyConfig(),
        position=(4, 4, 0),
        faction="heroes",
        uses_death_saves=True,
    )
    return Entity.create(source_entity_uuid=uuid4(), name=name, config=config)


def test_raw_entity_lifecycle_never_depends_on_standard_action_setup() -> None:
    """A directly-created entity receives derived dying capabilities."""
    reset_core_action_state()
    source = strong_entity("Source", (3, 4, 0), "monsters", setup_actions=False)
    target = strong_entity(
        "Raw Target",
        (4, 4, 0),
        "heroes",
        uses_death_saves=True,
        setup_actions=False,
    )

    target.receive_damage(
        target.get_normal_hp(),
        DamageType.SLASHING,
        source.uuid,
    )

    assert target.health.life_state is LifeState.DYING
    assert target.action_economy.action_permission.normalized_score == 0
    assert target.action_economy.movement_remaining() == 0
    assert target.senses.visual_access.normalized_score == 0
    assert not target.can_take_actions()
    assert "Dying" not in target.active_conditions

    before = (
        target.action_economy.action_permission.normalized_score,
        target.action_economy.movement_remaining(),
        target.senses.visual_access.normalized_score,
    )
    setup_standard_actions(target)
    assert before == (
        target.action_economy.action_permission.normalized_score,
        target.action_economy.movement_remaining(),
        target.senses.visual_access.normalized_score,
    )


def test_repeated_dying_and_healing_release_the_previous_life_state_modifiers() -> None:
    reset_core_action_state()
    target = _raw_configured_entity("Recovering creature", LifeState.ALIVE)
    registered = set(BaseObject._registry)
    for _ in range(4):
        target.receive_damage(target.get_normal_hp(), DamageType.FORCE, target.uuid)
        assert target.health.life_state is LifeState.DYING
        assert target.action_economy.action_permission.normalized_score == 0
        assert target.senses.visual_access.normalized_score == 0
        dying_owners = set(BaseObject._registry) - registered
        assert dying_owners
        assert target.receive_healing(target.get_max_hp(), target.uuid) > 0
        assert target.health.life_state is LifeState.ALIVE
        assert target.action_economy.action_permission.normalized_score == 1
        assert target.senses.visual_access.normalized_score == 1
        assert set(BaseObject._registry) == registered
        assert dying_owners.isdisjoint(BaseObject._registry)


def test_initial_stable_and_dead_states_are_reconciled_during_creation() -> None:
    """Configured non-alive states start at zero HP with correct capabilities."""
    reset_core_action_state()
    stable = _raw_configured_entity("Initially Stable", LifeState.STABLE)
    dead = _raw_configured_entity("Initially Dead", LifeState.DEAD)

    assert stable.get_normal_hp() == 0
    assert stable.action_economy.action_permission.normalized_score == 0
    assert stable.senses.visual_access.normalized_score == 0
    assert stable.blocks_walking() is True

    assert dead.get_normal_hp() == 0
    assert dead.action_economy.action_permission.normalized_score == 0
    assert dead.senses.visual_access.normalized_score == 0
    assert dead.blocks_walking() is False
    stable.update_entity_senses()
    assert dead.uuid not in stable.senses.entities


@pytest.mark.parametrize("state", (LifeState.DYING, LifeState.STABLE))
@pytest.mark.parametrize(("amount", "temporary_hp", "critical", "failures", "outcome"), (
    (1, 0, False, 1, LifeState.DYING),
    (1, 0, True, 2, LifeState.DYING),
    (18, 0, False, 3, LifeState.DEAD),
    (2, 3, False, 0, None),
))
def test_damage_while_down_records_zero_hp_without_losing_damage_or_failures(
    state: LifeState, amount: int, temporary_hp: int, critical: bool,
    failures: int, outcome: LifeState | None,
) -> None:
    reset_core_action_state()
    target = _raw_configured_entity("Downed recipient", state)
    assert target.get_max_hp() == 18
    if temporary_hp:
        target.health.add_temporary_hit_points(temporary_hp, target.uuid)
    cursor = EventQueue.event_cursor()
    actual = target.receive_damage(amount, DamageType.FIRE, target.uuid, critical_hit=critical)
    completed = [event for _, event in EventQueue.iter_events_since(cursor)
                 if event.phase is EventPhase.COMPLETION]
    injury, = (event for event in completed if isinstance(event, DamageAppliedEvent))
    taken, = (event for event in completed if isinstance(event, TakeDamageEvent))
    assert injury.resulting_normal_hp == target.get_normal_hp() == 0
    assert injury.applied_damage == amount
    assert injury.normal_hit_point_damage == actual == max(0, amount - temporary_hp)
    assert injury.temporary_hit_point_damage == min(amount, temporary_hp)
    assert injury.resulting_temporary_hp == max(0, temporary_hp - amount)
    assert injury.resolution is not None and injury.resolution.normal_hit_point_damage == actual
    assert injury.resolution.effective_normal_hit_point_damage == 0
    assert injury.resolution.overkill_damage == actual
    assert injury.parent_lineage == taken.lineage_uuid
    assert completed.index(injury) < completed.index(taken)
    assert taken.resulting_hp == 0 and taken.final_damage == amount
    assert target.health.life_state is (outcome or state)
    assert target.death_save_failures == failures
    if state is LifeState.DYING and outcome is not LifeState.DEAD:
        assert not any(isinstance(event, LifeStateChangeEvent) for event in completed)


def test_dead_rejects_ordinary_healing_and_revive_restores_normal_hp_only() -> None:
    """Only explicit revival crosses DEAD to ALIVE, independent of temp HP."""
    reset_core_action_state()
    target = strong_entity("Revival Target", (4, 4, 0), "heroes", setup_actions=False)
    target.receive_instant_death(target.uuid, source_description="test")
    target.health.add_temporary_hit_points(7, target.uuid)

    healed = target.receive_healing(5, target.uuid)

    assert healed == 0
    assert target.health.life_state is LifeState.DEAD
    assert target.get_normal_hp() == 0
    assert target.senses.visual_access.normalized_score == 0

    assert target.revive(hit_points=2)
    assert target.health.life_state is LifeState.ALIVE
    assert target.get_normal_hp() == 2
    assert target.health.temporary_hit_points.normalized_score == 7
    assert target.action_economy.action_permission.normalized_score == 1
    assert target.senses.visual_access.normalized_score == 1


def test_death_suppresses_lights_reversibly_and_preserves_other_owners() -> None:
    """Death owns one composable light-suppression token, not the light source."""
    reset_core_action_state()
    target = strong_entity("Light Bearer", (4, 4, 0), "heroes", setup_actions=False)
    grid = get_map()
    light_uuid = grid.add_light_source(
        target.position,
        bright_radius_feet=10,
        dim_radius_feet=10,
        anchor_uuid=target.uuid,
    )
    assert grid._light_sources[light_uuid].affected_tiles

    grid.set_block_light_suppressed(target.uuid, "other.effect", True)
    target.receive_instant_death(target.uuid, source_description="test")

    source = grid._light_sources[light_uuid]
    assert source.is_active
    assert source.affected_tiles == {}
    assert light_uuid in target.get_attached_light_sources()

    assert target.revive()
    assert source.affected_tiles == {}

    grid.set_block_light_suppressed(target.uuid, "other.effect", False)
    assert source.affected_tiles


def test_light_desired_state_and_nonblocking_survive_death_and_revival() -> None:
    """Revival does not overwrite independent light or collision state."""
    reset_core_action_state()
    target = strong_entity("Independent State", (4, 4, 0), "heroes", setup_actions=False)
    target.non_blocking = True
    grid = get_map()
    inactive_uuid = grid.add_light_source(
        target.position,
        bright_radius_feet=5,
        dim_radius_feet=5,
        anchor_uuid=target.uuid,
    )
    grid.toggle_light_source(inactive_uuid, False)

    target.receive_instant_death(target.uuid, source_description="test")
    added_while_dead = grid.add_light_source(
        target.position,
        bright_radius_feet=5,
        dim_radius_feet=5,
        anchor_uuid=target.uuid,
    )
    assert grid._light_sources[added_while_dead].affected_tiles == {}

    assert target.revive()
    assert target.non_blocking is True
    assert grid._light_sources[inactive_uuid].is_active is False
    assert grid._light_sources[inactive_uuid].affected_tiles == {}
    assert grid._light_sources[added_while_dead].affected_tiles


def test_revival_reintroduces_entity_to_incremental_senses() -> None:
    """Dead removal and revival re-addition both use perceivability events."""
    reset_core_action_state()
    observer = strong_entity("Observer", (3, 4, 0), "heroes", setup_actions=False)
    target = strong_entity("Observed", (4, 4, 0), "monsters", setup_actions=False)
    Entity.update_all_entities_senses(max_distance=20)
    assert target.uuid in observer.senses.entities

    target.receive_instant_death(target.uuid, source_description="test")
    assert target.uuid not in observer.senses.entities

    assert target.revive()
    assert target.uuid in observer.senses.entities
