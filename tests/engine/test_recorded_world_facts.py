"""Native world/sensory after-values preserve AI knowledge after runtime reset."""

from uuid import UUID, uuid4

import pytest
from pydantic import TypeAdapter

from dnd.blocks.base_item import UsableItem
from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.blocks.sensory import capture_senses_snapshot
from dnd.core.aoe import Sphere
from dnd.actor_projection import condition_fact
from dnd.core.base_conditions import BaseCondition
from dnd.core.condition_types import HazardFilter
from dnd.core.events import Event, EventPhase, EventQueue, EventType, SensoryUpdateEvent, WorldInitializedEvent
from dnd.core.gridmap import get_map
from dnd.core.world_edges import ElevationSurfaceKind
from dnd.entity import Entity, EntityConfig
from dnd.items.environment import DirectionalDoor
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.spells.transmutation import SpikeGrowthZone
from dnd.types.actor_facts import ConditionFact
from dnd.types.senses import SensesSnapshot
from dnd.types.world import CardinalDirection
from dnd.world_authoring import set_world_tile
from dnd.world_facts import WorldFacts, apply_world_fact
from dnd.player.event_record import RecordedEvent
from dnd.player.capture import _retained_event
from dnd.player.audience import resolve_audience
from dnd.player.world_publication import disclosed_world_object
from tests.engine.support import create_test_entity
from tests.sensory_planes import value_at
from tests.sensory_planes import no_cells
from dnd.core.planes import plane_positions as mask_positions
from dnd.core.sensory_fold import reduce_senses_snapshot


ROWS = TypeAdapter(list[tuple[RecordedEvent, ConditionFact | None]])


def recorded(observer_uuid: UUID) -> bytes:
    audience = resolve_audience(observer_uuid, None)
    return ROWS.dump_json([
        (_retained_event(event, audience), condition_fact(event, source_index=index))
        for index, event in EventQueue.iter_events_since(0)
    ])


def replay(blob: bytes, observer_uuid: UUID) -> tuple[WorldFacts, SensesSnapshot | None]:
    world = WorldFacts()
    senses = None
    for event, condition in ROWS.validate_json(blob):
        if event.phase is not EventPhase.COMPLETION or event.canceled:
            continue
        apply_world_fact(world, event, condition)
        if isinstance(event, SensoryUpdateEvent) and event.observer_uuid == observer_uuid:
            senses = reduce_senses_snapshot(observer_uuid, senses, event)
    return world, senses


def tile_checkpoint(observer_uuid: UUID):
    observer = Entity.get(observer_uuid)
    assert observer is not None
    senses = capture_senses_snapshot(observer.senses)
    expected = {position: get_map().get_tile(*position).to_world_tile_state()
                for position in mask_positions(senses.visible) if get_map().get_tile(*position) is not None}
    return recorded(observer_uuid), expected, senses


def check_saved_tiles(checkpoints, observer_uuid: UUID) -> None:
    reset_engine_runtime()
    for blob, expected, original_senses in checkpoints:
        world, senses = replay(blob, observer_uuid)
        assert senses == original_senses
        assert {position: world.tiles[position] for position in expected} == expected
    assert EventQueue.event_cursor() == 0
    assert not get_map().get_all_tiles()


def test_raw_rectangle_and_live_edits_replay_complete_support_without_a_catalog_seed() -> None:
    reset_engine_runtime(grid_size=(3, 2))
    grid = get_map()
    assert not any(isinstance(event, WorldInitializedEvent) for _, event in EventQueue.iter_events_since(0))
    assert grid.set_tile_elevation((1, 0, 0), height=2, surface_kind=ElevationSurfaceKind.ORDINARY, slope_axis=None)
    assert set_world_tile((2, 0, 0), author_uuid=uuid4(), name="Water", walking_cost=0, swimming_cost=3)
    assert grid.remove_tile(2, 1, 0)
    expected = {position: tile.to_world_tile_state() for position, tile in grid.get_all_tiles().items()}
    observer = uuid4()
    blob = recorded(observer)
    reset_engine_runtime()
    world, senses = replay(blob, observer)
    assert senses is None
    assert world.tiles == expected
    assert world.tiles[(1, 0, 2)].elevation_steps == 2
    assert world.tiles[(2, 0, 0)].swimming_cost == 3
    assert (2, 1, 0) not in world.tiles
    assert EventQueue.event_cursor() == 0


def test_catalog_rectangle_stays_inside_its_existing_world_initialization() -> None:
    reset_engine_runtime()
    build_battlefield("battlefield.open_floor_bright")
    completed = [event for _, event in EventQueue.iter_events_since(0) if event.phase is EventPhase.COMPLETION]
    assert len(completed) == 1 and isinstance(completed[0], WorldInitializedEvent)
    observer = uuid4()
    expected = {position: tile.to_world_tile_state() for position, tile in get_map().get_all_tiles().items()}
    blob = recorded(observer)
    reset_engine_runtime()
    assert replay(blob, observer)[0].tiles == expected


@pytest.mark.parametrize("base_height", (0, 3))
def test_recorded_door_sides_preserve_height_contacts_and_open_close_state(base_height: int) -> None:
    reset_engine_runtime(grid_size=(5, 3))
    observer = create_test_entity(name="Observer", config=EntityConfig(position=(0, 1, 0)))
    door = DirectionalDoor(source_entity_uuid=uuid4(), item_id="test.recorded_world.door")
    door.place_on_grid((1, 1, 0), boundary_direction=CardinalDirection.EAST, base_height_steps=base_height)
    checkpoints = [tile_checkpoint(observer.uuid)]
    door.open()
    checkpoints.append(tile_checkpoint(observer.uuid))
    opened = recorded(observer.uuid)
    door.close()
    checkpoints.append(tile_checkpoint(observer.uuid))
    assert get_map().remove_object(door.uuid)
    checkpoints.append(tile_checkpoint(observer.uuid))
    identity, observer_uuid = door.uuid, observer.uuid
    check_saved_tiles(checkpoints, observer_uuid)
    world, senses = replay(opened, observer_uuid)
    fact = disclosed_world_object(world, senses, identity, frozenset(), frozenset())
    assert fact is not None
    assert fact.item.is_open is True
    assert identity not in replay(checkpoints[-1][0], observer_uuid)[0].objects


def test_tile_condition_and_independent_area_hazards_publish_without_contact_changes() -> None:
    reset_engine_runtime(grid_size=(5, 3))
    observer = create_test_entity(name="Observer", config=EntityConfig(position=(0, 1, 0)))
    tile = get_map().get_tile(2, 1, 0)
    assert tile is not None
    initial = tile_checkpoint(observer.uuid)
    cursor = EventQueue.event_cursor()
    applied = tile.add_condition(BaseCondition(
        name="Exposed trap", source_entity_uuid=uuid4(), target_entity_uuid=tile.uuid,
        hazard_filter=HazardFilter.ALL,
    ))
    assert applied is not None and not applied.canceled
    updates = [event for _, event in EventQueue.iter_events_since(cursor)
               if isinstance(event, SensoryUpdateEvent) and event.observer_uuid == observer.uuid
               and value_at(event.hazardous_cells_changed, (2, 1, 0)) == 1]
    assert updates and all(no_cells(event.visible_cells_added) and no_cells(event.visible_cells_removed)
                           and not event.entity_contacts_changed and not event.object_contacts_changed
                           for event in updates)
    trapped = tile_checkpoint(observer.uuid)
    assert tile.remove_condition("Exposed trap")
    cleared = tile_checkpoint(observer.uuid)
    cause = Event(source_entity_uuid=observer.uuid, event_type=EventType.BASE_ACTION, phase=EventPhase.EFFECT)
    zone = SpikeGrowthZone(source_entity_uuid=uuid4(), position=(2, 1, 0), area=Sphere(radius_feet=0))
    assert zone.activate(parent_event=cause) is not None
    area = tile_checkpoint(observer.uuid)
    assert tile.active_conditions == {}
    assert value_at(capture_senses_snapshot(observer.senses).hazardous_cells, (2, 1, 0)) == 1
    assert zone.remove_from_runtime_owner(parent_event=cause)
    ended = tile_checkpoint(observer.uuid)
    assert value_at(capture_senses_snapshot(observer.senses).hazardous_cells, (2, 1, 0)) == 0
    observer_uuid = observer.uuid
    check_saved_tiles([initial, trapped, cleared, area, ended], observer_uuid)
    area_world, _ = replay(area[0], observer_uuid)
    assert area_world.tiles[(2, 1, 0)].condition_names == ()
    assert area_world.tiles[(2, 1, 0)].walking_cost == 2


def test_nested_container_resources_and_retirement_replay_from_recorded_membership():
    reset_engine_runtime(grid_size=(4, 4))
    observer = create_test_entity(name="Collector", config=EntityConfig(position=(1, 1, 0)))
    chest = build_storage_chest("Resource chest", include_loot_all_action=True)
    inner = build_storage_chest("Small box", include_loot_all_action=True, is_pickable=True)
    resource = UsableItem(source_entity_uuid=observer.uuid, item_id="test.stored_resource",
        charges=2, max_charges=2, is_consumable=True)
    assert inner.chest_inventory.add_item(resource)
    assert chest.chest_inventory.add_item(inner)
    chest.place_on_grid((1, 2, 0))
    parent = Event(event_type=EventType.BASE_ACTION, source_entity_uuid=observer.uuid)
    resource.consume_charge_with_event(1, observer.uuid, parent)
    before = recorded(observer.uuid)
    assert not chest.retire() and not inner.retire()
    resource.consume_charge_with_event(1, observer.uuid, parent)
    spent = recorded(observer.uuid)
    assert inner.retire() and chest.retire()
    ended = recorded(observer.uuid)
    observer_uuid, outer_uuid, inner_uuid = observer.uuid, chest.uuid, inner.uuid
    reset_engine_runtime()
    world, _ = replay(before, observer_uuid)
    assert world.containers[inner_uuid].items[0].charges == 1
    world, _ = replay(spent, observer_uuid)
    assert world.containers[inner_uuid].items == ()
    world, _ = replay(ended, observer_uuid)
    assert outer_uuid not in world.containers and inner_uuid not in world.containers
    assert not world.containers_by_item and not world.containers_by_owner
