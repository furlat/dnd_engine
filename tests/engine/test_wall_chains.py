"""Native chain choices bind one exact body and conserve other restraints."""

from uuid import uuid4

import pytest

from dnd.actions_functional import execute_available_action
from dnd.conditions import Incapacitated, Restrained
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.chain_builders import place_wall_chains
from dnd.core.base_block import BaseBlock
from dnd.core.creature_types import CreatureType, Size
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, Trigger
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.items.wall_chains import ChainBound, fixture_on
from dnd.types.surface_appearance import FaceAppearance, SurfaceAppearance
from dnd.types.world import CardinalDirection
from tests.engine.test_summon_retirement_ownership import release
from tests.engine.test_triskelion_portable_content import actor
from tests.engine.test_world_prop_debris import game

__all__ = ["game"]


def mounted(position=(2, 3, 0)):
    wall = build_authored_item("environment.wall.fantasy_f8", uuid4(),
        variant=ItemVisualVariantParameters(face_appearances=(FaceAppearance(face=CardinalDirection.EAST,
            appearance=SurfaceAppearance(appearance_key="triskelion.wall_lining.painted_red_wood_panelling")),)))
    wall.place_on_grid(position, boundary_direction=CardinalDirection.EAST)
    return wall, place_wall_chains(wall.uuid)


def choose(user, fixture, prefix, target=None):
    user.update_entity_senses()
    row = next(row for row in user.get_available_actions().all_actions
        if row.template_name.startswith(prefix) and (fixture is None or row.source_item_uuid == fixture.uuid))
    selected = next(row for row in row.valid_targets if row.target_uuid == target.uuid) if target else row.valid_targets[0]
    return execute_available_action(user, row, selected)


def source(target):
    return next((row for row in target.active_conditions_by_uuid.values() if isinstance(row, ChainBound)), None)


def test_native_bind_release_escape_and_displacement_preserve_independent_restraint(game):
    user = actor(game)
    target = actor(game, "Monster", (3, 3, 0))
    target.creature_type = CreatureType.MONSTROSITY
    wall, fixture = mounted()
    with fixed_dice_faces(1, 20):
        result = choose(user, fixture, "Bind with chains", target)
    assert result is not None and not result.canceled and source(target) is not None
    assert source(target).snapshot_state().fixture_uuid == fixture.uuid
    assert fixture.to_item_presentation_state().visual_variant_id == "human_bound_reference"
    assert "Restrained" in target.active_conditions and target.can_take_actions()
    assert not any(row.template_name.startswith("Release chains") and row.source_item_uuid == fixture.uuid
        for row in target.get_available_actions().all_actions)
    independent = Restrained(source_entity_uuid=target.uuid, target_entity_uuid=target.uuid)
    target.add_condition(independent)
    user.action_economy.reset_all_costs()
    result = choose(user, fixture, "Release chains")
    assert result is not None and not result.canceled and source(target) is None
    assert independent.uuid in target.active_conditions_by_uuid
    assert fixture.to_item_presentation_state().visual_variant_id == "human_matching_idle"
    target.remove_condition_by_uuid(independent.uuid)
    for finish in ("escape", "displace", "break"):
        user.action_economy.reset_all_costs()
        target.action_economy.reset_all_costs()
        target.move((3, 3, 0))
        with fixed_dice_faces(1, 20):
            choose(user, fixture, "Bind with chains", target)
        bound = source(target)
        assert bound is not None
        if finish == "escape":
            with fixed_dice_faces(20):
                choose(target, None, "Slip chains")
        elif finish == "displace":
            target.move((4, 3, 0))
        else:
            fixture.destroy()
        assert source(target) is None and "Restrained" not in target.active_conditions
        assert BaseBlock.get(bound.uuid) is None
    assert fixture_on(fixture.uuid) is None


def test_tie_and_rejected_restrained_admission_leave_reusable_chains_empty(game):
    user = actor(game)
    target = actor(game, "Prisoner", (3, 3, 0))
    _, fixture = mounted()
    with fixed_dice_faces(10, 10):
        result = choose(user, fixture, "Bind with chains", target)
    assert result is not None and not result.canceled and source(target) is None
    assert not fixture_on(fixture.uuid).linked_conditions
    user.action_economy.reset_all_costs()
    target.add_static_condition_immunity("Restrained")
    with fixed_dice_faces(1, 20):
        result = choose(user, fixture, "Bind with chains", target)
    assert result is not None and source(target) is None
    assert not fixture_on(fixture.uuid).linked_conditions
    assert fixture.to_item_presentation_state().visual_variant_id == "human_matching_idle"


def test_incapacitated_binding_has_no_opposition_and_remote_release_callback_is_rejected(game):
    user = actor(game)
    target = actor(game, "Prisoner", (3, 3, 0))
    _, fixture = mounted()
    target.add_condition(Incapacitated(source_entity_uuid=user.uuid, target_entity_uuid=target.uuid))
    result = choose(user, fixture, "Bind with chains", target)
    assert result is not None and source(target) is not None
    user.action_economy.reset_all_costs()
    def relocate(event, _):
        if event.source_entity_uuid == user.uuid and event.name.startswith("Release chains"):
            user.move((6, 6, 0))
        return event
    handler = EventHandler(source_entity_uuid=user.uuid,
        trigger_conditions=[Trigger(event_type=EventType.BASE_ACTION, event_phase=EventPhase.EFFECT)],
        event_processor=relocate)
    EventQueue.add_event_handler(handler)
    result = choose(user, fixture, "Release chains")
    assert result is not None and result.canceled and source(target) is not None
    handler.remove()


def test_unqualified_wall_receiver_is_rejected_without_a_chain_body(game):
    wall = build_authored_item("environment.wall.fantasy_f1", uuid4())
    wall.place_on_grid((2, 3, 0), boundary_direction=CardinalDirection.EAST)
    with pytest.raises(ValueError, match="redwood"):
        place_wall_chains(wall.uuid)


def test_binding_callbacks_cannot_move_user_or_claim_fixture_twice(game):
    user = actor(game)
    other = actor(game, "Other binder", (4, 3, 0))
    target = actor(game, "Prisoner", (3, 3, 0))
    _, fixture = mounted()
    target.add_condition(Incapacitated(source_entity_uuid=user.uuid, target_entity_uuid=target.uuid))
    attempts = []
    def interrupt(event, _):
        if event.condition.name == "Restrained" and not attempts:
            attempts.append(any(row.template_name.startswith("Bind with chains")
                and row.source_item_uuid == fixture.uuid for row in other.get_available_actions().all_actions))
            user.move((6, 6, 0))
        return event
    handler = EventHandler(source_entity_uuid=other.uuid,
        trigger_conditions=[Trigger(event_type=EventType.CONDITION_APPLICATION, event_phase=EventPhase.EFFECT)],
        event_processor=interrupt)
    EventQueue.add_event_handler(handler)
    try:
        choose(user, fixture, "Bind with chains", target)
        assert attempts == [False]
        assert source(target) is None and "Restrained" not in target.active_conditions
        assert not fixture_on(fixture.uuid).linked_conditions
        assert not any(row.template_name.startswith(("Force chains", "Slip chains"))
            for row in target.get_available_actions().all_actions)
    finally:
        handler.remove()


def test_profiles_are_buildable_and_wrong_size_or_blocked_hand_access_is_unavailable(game):
    user = actor(game)
    target = actor(game, "Oversize", (3, 3, 0))
    _, fixture = mounted()
    target.size = Size.LARGE
    assert not any(row.template_name.startswith("Bind with chains") and row.source_item_uuid == fixture.uuid
        for row in user.get_available_actions().all_actions)
    for profile in ("human", "golem"):
        body = build_authored_item(f"environment.wall_chains.{profile}", user.uuid)
        assert body.visual_variant_id == f"{profile}_matching_idle"
        assert body.retire()
    target.size = Size.MEDIUM
    barrier = build_authored_item("environment.wall.fantasy_f1", user.uuid)
    barrier.place_on_grid((3, 2, 0), boundary_direction=CardinalDirection.NORTH)
    user.update_entity_senses()
    assert not any(row.template_name.startswith("Bind with chains") and row.source_item_uuid == fixture.uuid
        for row in user.get_available_actions().all_actions)


def test_terminal_prisoner_cleanup_and_resized_prisoner_release(game):
    user = actor(game)
    target = actor(game, "Prisoner", (3, 3, 0))
    _, fixture = mounted()
    target.add_condition(Incapacitated(source_entity_uuid=user.uuid, target_entity_uuid=target.uuid))
    for terminal in (False, True):
        user.action_economy.reset_all_costs()
        target.size = Size.MEDIUM
        choose(user, fixture, "Bind with chains", target)
        bound = source(target)
        assert bound is not None
        if terminal:
            prepared = release(game, target)
            assert prepared is not None
            game.commit_entity_retirement(prepared)
        else:
            target.size = Size.LARGE
            user.action_economy.reset_all_costs()
            result = choose(user, fixture, "Release chains")
            assert result is not None and not result.canceled
        assert BaseBlock.get(bound.uuid) is None
        assert not fixture_on(fixture.uuid).linked_conditions
        assert fixture.to_item_presentation_state().visual_variant_id == "human_matching_idle"
