"""A discovered cabinet mechanism uses ordinary actions and real hand contact."""

from uuid import UUID, uuid4

import pytest

from dnd.actions_functional import execute_available_action, execute_use_action, setup_standard_actions
from dnd.content.items.cabinet_builders import place_cabinet_passage
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.base_actions import ActionEvent
from dnd.core.base_block import BaseBlock
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import Event, EventHandler, EventPhase, EventQueue, EventType, SpatialChangeEvent, Trigger, WorldInitializedEvent
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.player.capture import capture_interval
from dnd.player.projection import SessionProjection, begin_projection
from dnd.player.reduction import reduce_initialization
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel
from dnd.world_authoring import project_world_object, project_world_tile


@pytest.fixture
def cabinet_world():
    reset_engine_runtime(grid_size=(8, 7))
    game = Game()
    for x in range(8):
        for y in range(7):
            get_map().set_tile_base_light((x, y, 0), LightLevel.BRIGHT_LIGHT)
    assembly = place_cabinet_passage((3, 3, 0))
    grid = get_map()
    EventQueue.register(WorldInitializedEvent(source_entity_uuid=uuid4(), phase=EventPhase.COMPLETION,
        use_register=False, battlefield_id="test.cabinet", battlefield_name="Cabinet passage",
        bounds=grid.bounds, width=grid.width, height=grid.height,
        tiles=tuple(project_world_tile(tile) for tile in grid.get_all_tiles().values()),
        objects=tuple(project_world_object(item, grid.get_object_placement(item.uuid))
            for item in (assembly.body, assembly.back, assembly.hook, assembly.jug))))
    actor = Entity.create(uuid4(), "Cabinet explorer", config=EntityConfig(position=(2, 3, 0)))
    actor.compose_entity()
    setup_standard_actions(actor)
    game.deploy_entity(actor, actor.position)
    actor.update_entity_senses(max_distance=10)
    yield game, actor, assembly
    game.close()
    reset_engine_runtime()


def available(actor, item):
    actor.update_entity_senses(max_distance=10)
    return {row.template_name.split("__")[0] for row in actor.get_available_actions().all_actions
            if row.source_item_uuid == item.uuid}


def use(actor, item, name):
    assert name in available(actor, item)
    result = execute_use_action(actor, item.uuid, name)
    assert result is not None and not result.canceled, result
    return result


def discover(actor):
    actor.action_economy.reset_all_costs()
    actor.update_entity_senses(max_distance=10)
    row = next(row for row in actor.get_available_actions().all_actions if row.template_name == "Search")
    with fixed_dice_faces(20):
        result = execute_available_action(actor, row, row.valid_targets[0])
    assert result is not None and not result.canceled


def seat(actor):
    initial = capture_interval(name="Cabinet seat", start_cursor=0, end_cursor=EventQueue.event_cursor(),
        observer_uuid=actor.uuid, battlefield_id="test.cabinet")
    _, public = begin_projection(SessionProjection(), initial)
    return reduce_initialization(public)


def check_passage(actor, opened):
    grid = get_map()
    assert (grid.can_transition((2, 3, 0), (3, 3, 0), actor.uuid)
            and grid.can_transition((3, 3, 0), (4, 3, 0), actor.uuid)) is opened
    assert (grid.can_transition((4, 3, 0), (3, 3, 0), actor.uuid)
            and grid.can_transition((3, 3, 0), (2, 3, 0), actor.uuid)) is opened
    for channel in (WorldEdgeChannel.OPTICAL, WorldEdgeChannel.PROPAGATION):
        assert grid.raycast_clear((2, 3, 0), (4, 3, 0), channel) is opened


def test_discovered_jug_opens_back_but_front_still_gates_passage(cabinet_world):
    _, actor, cabinet = cabinet_world
    check_passage(actor, False)
    assert "Toggle Lever" not in available(actor, cabinet.jug)
    assert "Toggle Lever" not in available(actor, cabinet.hook)
    before = seat(actor)
    assert cabinet.body.uuid in before.objects
    assert cabinet.jug.uuid not in before.objects and cabinet.hook.uuid not in before.objects
    assert cabinet.back.uuid not in before.objects
    discover(actor)
    found = seat(actor)
    assert cabinet.jug.uuid in found.objects and cabinet.hook.uuid in found.objects
    assert get_map().manual_object_contact(actor.uuid, cabinet.jug.uuid) is not None
    use(actor, cabinet.jug, "Toggle Lever")
    assert cabinet.back.is_open
    check_passage(actor, False)
    use(actor, cabinet.body, "Open Chest")
    check_passage(actor, True)
    assert cabinet.back.is_open and cabinet.body.is_open
    assert cabinet.body.to_item_presentation_state().visual_variant_id == "white_mermaid_secret_open"
    assert get_map().get_object_placement(cabinet.body.uuid).top_height_steps == 2
    # The actuator is an open request, including after its first activation.
    use(actor, cabinet.jug, "Toggle Lever")
    assert cabinet.back.is_open
    Entity.update_entity_position(actor, (4, 3, 0))
    discover(actor)
    use(actor, cabinet.back, "Close Door")
    check_passage(actor, False)
    assert cabinet.body.to_item_presentation_state().visual_variant_id == "white_mermaid"
    Entity.update_entity_position(actor, (2, 3, 0))
    use(actor, cabinet.jug, "Toggle Lever")
    check_passage(actor, True)


def test_hook_needs_open_lid_and_actual_hand_access(cabinet_world):
    _, actor, cabinet = cabinet_world
    discover(actor)
    assert "Toggle Lever" not in available(actor, cabinet.hook)
    assert get_map().manual_object_contact(actor.uuid, cabinet.hook.uuid) is None
    use(actor, cabinet.body, "Open Chest")
    check_passage(actor, False)
    assert get_map().manual_object_contact(actor.uuid, cabinet.hook.uuid) is not None
    use(actor, cabinet.hook, "Toggle Lever")
    check_passage(actor, True)
    assert cabinet.body.is_open
    use(actor, cabinet.body, "Close Chest")
    check_passage(actor, False)
    assert cabinet.back.is_open


def test_lid_closed_during_hook_admission_cancels_activation(cabinet_world):
    _, actor, cabinet = cabinet_world
    discover(actor)
    use(actor, cabinet.body, "Open Chest")

    def close_lid(event: Event, _source: UUID) -> Event:
        if isinstance(event, ActionEvent) and event.source_item_uuid == cabinet.hook.uuid:
            cabinet.body.set_open(False, parent_event=event)
        return event

    EventQueue.add_event_handler(EventHandler(name="Lid closes during hook action", source_entity_uuid=actor.uuid,
        trigger_conditions=[Trigger(event_type=EventType.BASE_ACTION, event_phase=EventPhase.EFFECT)],
        event_processor=close_lid))
    result = execute_use_action(actor, cabinet.hook.uuid, "Toggle Lever")
    assert result is not None and result.canceled
    assert not cabinet.back.is_open and not cabinet.hook.is_engaged
    check_passage(actor, False)


def test_closing_back_rejects_occupied_passage_then_succeeds(cabinet_world):
    game, actor, cabinet = cabinet_world
    discover(actor)
    use(actor, cabinet.jug, "Toggle Lever")
    use(actor, cabinet.body, "Open Chest")
    Entity.update_entity_position(actor, (4, 3, 0))
    discover(actor)
    occupant = Entity.create(uuid4(), "Passage occupant", config=EntityConfig(position=(3, 3, 0)))
    occupant.compose_entity()
    game.deploy_entity(occupant, occupant.position)
    result = execute_use_action(actor, cabinet.back.uuid, "Close Door")
    assert result is not None and result.canceled
    assert cabinet.back.is_open
    assert not cabinet.body.blocks_walking()
    Entity.update_entity_position(occupant, (3, 4, 0))
    use(actor, cabinet.back, "Close Door")
    check_passage(actor, False)


def test_closing_back_rejects_a_real_ground_prop_without_partial_commit(cabinet_world):
    _, actor, cabinet = cabinet_world
    discover(actor)
    use(actor, cabinet.jug, "Toggle Lever")
    use(actor, cabinet.body, "Open Chest")
    Entity.update_entity_position(actor, (4, 3, 0))
    discover(actor)
    stool = build_world_prop("environment.furniture.work_stool")
    stool.place_on_grid((3, 3, 0))
    result = execute_use_action(actor, cabinet.back.uuid, "Close Door")
    assert result is not None and result.canceled
    assert cabinet.back.is_open and not cabinet.body.blocks_walking()
    assert cabinet.body.to_item_presentation_state().visual_variant_id == "white_mermaid_secret_open"
    assert stool.retire()
    use(actor, cabinet.back, "Close Door")
    check_passage(actor, False)


def test_late_occupant_during_back_admission_prevents_partial_close(cabinet_world):
    _, actor, cabinet = cabinet_world
    discover(actor)
    use(actor, cabinet.jug, "Toggle Lever")
    use(actor, cabinet.body, "Open Chest")
    Entity.update_entity_position(actor, (4, 3, 0))
    discover(actor)
    stool = build_world_prop("environment.furniture.work_stool")

    def place_stool(event: SpatialChangeEvent, _source: UUID) -> Event:
        if event.object_is_open is False and get_map().get_object_placement(stool.uuid) is None:
            stool.place_on_grid((3, 3, 0))
        return event

    EventQueue.add_event_handler(EventHandler(name="Stool enters during back admission", source_entity_uuid=actor.uuid,
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_CHANGED,
            event_phase=EventPhase.EXECUTION, event_source_entity_uuid=cabinet.back.uuid)],
        event_processor=place_stool))
    result = execute_use_action(actor, cabinet.back.uuid, "Close Door")
    assert result is not None and result.canceled
    assert cabinet.back.is_open and not cabinet.body.blocks_walking()
    assert get_map().get_object_position(stool.uuid) == (3, 3, 0)


def test_back_effect_observers_see_already_committed_body_geometry(cabinet_world):
    _, actor, _ = cabinet_world
    observations = []
    cabinet = None

    def inspect_body(event: SpatialChangeEvent, _source: UUID) -> Event:
        if cabinet is None or event.object_uuid != cabinet.back.uuid:
            return event
        placement = get_map().get_object_placement(cabinet.body.uuid)
        observations.append((event.object_is_open, cabinet.body.blocks_walking(), placement.removed_bands))
        return event

    # Register first: this observer runs before the assembly's own EFFECT handler.
    EventQueue.add_event_handler(EventHandler(name="Observe committed cabinet route", source_entity_uuid=actor.uuid,
        trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_CHANGED, event_phase=EventPhase.EFFECT)],
        event_processor=inspect_body))
    cabinet = place_cabinet_passage((6, 3, 0))
    Entity.update_entity_position(actor, (5, 3, 0))
    discover(actor)
    use(actor, cabinet.body, "Open Chest")
    use(actor, cabinet.jug, "Toggle Lever")
    Entity.update_entity_position(actor, (7, 3, 0))
    discover(actor)
    use(actor, cabinet.back, "Close Door")
    assert observations == [(True, False, ((6, 3, 0),)), (False, True, ())]


@pytest.mark.parametrize("part", ("body", "back", "retire_back"))
def test_destruction_clears_native_passage(cabinet_world, part):
    _, actor, cabinet = cabinet_world
    body = cabinet.body if part == "body" else cabinet.back
    if part == "retire_back":
        assert cabinet.back.retire()
    else:
        body.destroy()
        assert cabinet.back.integrity is ItemIntegrity.DESTROYED
    check_passage(actor, part == "body")
    if part != "body":
        use(actor, cabinet.body, "Open Chest")
        check_passage(actor, True)
        assert cabinet.body.to_item_presentation_state().visual_variant_id == "white_mermaid_secret_removed"
        actor.update_entity_senses()
        assert seat(actor).objects[cabinet.body.uuid].item.visual_variant_id == "white_mermaid_secret_removed"


def test_retiring_body_cleans_exact_private_components(cabinet_world):
    _, _, cabinet = cabinet_world
    assert cabinet.body.retire()
    for item in (cabinet.body, cabinet.back, cabinet.hook, cabinet.jug):
        assert BaseBlock.get(item.uuid) is None
        assert get_map().get_object_placement(item.uuid) is None


def test_child_moved_after_retirement_admission_keeps_all_components(cabinet_world):
    _, _, cabinet = cabinet_world
    prepared = cabinet.body.prepare_retirement()
    assert prepared is not None
    get_map().move_object(cabinet.jug.uuid, (1, 3, 0))
    with pytest.raises(RuntimeError, match="Prepared condition removal no longer matches"):
        cabinet.body.commit_retirement(prepared)
    for item in (cabinet.body, cabinet.back, cabinet.hook, cabinet.jug):
        assert BaseBlock.get(item.uuid) is item
        assert get_map().get_object_placement(item.uuid) is not None
    assert get_map().get_object_position(cabinet.jug.uuid) == (1, 3, 0)
    cabinet.body.cancel_retirement(prepared)
    assert cabinet.body.retire()


def test_child_publication_failure_does_not_skip_remaining_child_retirements(cabinet_world):
    _, actor, cabinet = cabinet_world
    grid = get_map()
    light = grid.add_light_source((3, 3, 0), bright_radius_feet=5, dim_radius_feet=0,
        very_bright_radius_feet=5, anchor_uuid=cabinet.back.uuid)

    def fail_after_light_removal(event: Event, _source: UUID) -> Event:
        if grid.get_object_placement(cabinet.back.uuid) is None:
            raise RuntimeError("Child light publication failed")
        return event

    handler = EventHandler(name="Observe retired child's light", source_entity_uuid=actor.uuid,
        trigger_conditions=[Trigger(event_type=kind, event_phase=EventPhase.EFFECT)
            for kind in (EventType.SPATIAL_LIGHT_CHANGED, EventType.SPATIAL_LIGHT_SOURCES_CHANGED)],
        event_processor=fail_after_light_removal)
    EventQueue.add_event_handler(handler)
    try:
        with pytest.raises(BaseExceptionGroup):
            cabinet.body.retire()
    finally:
        EventQueue.remove_event_handler(handler)
    for child in (cabinet.back, cabinet.hook, cabinet.jug):
        assert BaseBlock.get(child.uuid) is None
        assert grid.get_object_placement(child.uuid) is None
    assert grid.get_light_source_position(light) is None
    assert cabinet.body.retire()
    assert BaseBlock.get(cabinet.body.uuid) is None


def test_rotated_cabinet_preserves_front_contact_and_far_back(cabinet_world):
    game, _, _ = cabinet_world
    cabinet = place_cabinet_passage((6, 3, 0), back_direction=CardinalDirection.NORTH)
    actor = Entity.create(uuid4(), "North-facing explorer", config=EntityConfig(position=(6, 2, 0)))
    actor.compose_entity()
    setup_standard_actions(actor)
    game.deploy_entity(actor, actor.position)
    discover(actor)
    use(actor, cabinet.jug, "Toggle Lever")
    use(actor, cabinet.body, "Open Chest")
    assert get_map().can_transition((6, 2, 0), (6, 3, 0), actor.uuid)
    assert get_map().can_transition((6, 3, 0), (6, 4, 0), actor.uuid)
