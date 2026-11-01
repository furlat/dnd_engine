"""Authored content reaches actual seats and reproduces from a disk-only log.

Boundary: native content/actions -> worker packets -> client fold -> cold replay.
The emitted packets are also used by the SDK qualification, without live owners.
"""

import json
from uuid import uuid4

import pytest

from devtools.performance.gallery_crowd import publish
from devtools.performance.triskelion_content import recipe
from dnd.content.glass import install_glass_break, place_glass_shards
from dnd.actions_functional import execute_available_action, execute_use_action
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.barred_doors import place_barred_door
from dnd.content.items.cabinet_builders import place_cabinet_passage, place_wardrobe_passage
from dnd.content.items.cresset_builders import place_cresset
from dnd.content.items.mounted_props import place_wall_candle, place_wall_prop
from dnd.content.items.interactive_props import place_cage, place_crossbow_turret, place_ladder
from dnd.content.items.chain_builders import place_wall_chains
from dnd.conditions import Blinded, Incapacitated
from dnd.content.items.environment_item_builders import build_arcane_device, build_directional_wall
from dnd.content.items.paired_doors import place_door91, place_door92
from dnd.content.items.floorboard_cache import build_floorboard_cache
from dnd.content.items.window_builders import place_window
from dnd.content.items.static_architecture import place_timber_stairs, place_skylight, place_waterfall_ribbon
from dnd.content.terrain import river_surface, platform_deck
from dnd.actions import Move, TraverseConnector
from dnd.content.items.world_prop_builders import build_broken_chair, build_world_prop
from dnd.content.items.supplies import build_glass_canister
from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.content.surfaces import build_floor_surface, floor_dressing_surfaces
from dnd.core.base_object import BaseObject
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.effect_types import ObjectSectionVolume
from dnd.core.events import EventPhase, EventQueue, WorldModifiedEvent
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.items.environment import CloseDirectionalDoorAction, OpenDirectionalDoorAction
from dnd.player.application import capture_application_operation
from dnd.player.commands import ActionSelection
from dnd.player.game_replay import replay_game_log
from dnd.player.reduction import reduce_initialization
from dnd.player.session import _operation, close_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.materials import SurfaceAppearance, SurfaceDecoration
from dnd.types.surface_appearance import FaceAppearance
from dnd.types.world import CardinalDirection, LightLevel, MovementMode
from dnd.world_authoring import remove_world_tile
from dnd.world_authoring import project_world_object, project_world_tile, set_world_tile, set_world_tile_base_light
from server import worker
from server.game_log_writer import close_game_log
from server.protocol import ChoicesRequest, CommandRequest, ExecuteSelectionIntent, InitializationResponse, PlayerOperation
from server.recording import close_recording, commit_records, open_recording, read_record, stage_record
from server.worker_protocol import Advance, Choices, Command, Start
from tests.engine.test_cabinet_passages import discover
from tests.player.test_compact_choices import rows
from tests.player.test_game_replay import STATE, fold_delivered, state_values
from tests.player.test_surface_appearances import write_surface


def delivered(context, records):
    runtime, external, expected, packets = context
    packets.extend(json.loads(record.model_dump_json()) for record in records)
    fold_delivered(runtime, external, records)
    expected.append(state_values(runtime, external))


def settle(context, start):
    runtime = context[0]
    for entity in runtime.session.game.entities.values():
        entity.update_entity_senses()
    operation = _operation(runtime.session, start)
    updates = capture_application_operation(runtime.audiences, operation, runtime.catalog, retire_history=False)
    records = publish(runtime, updates)
    worker.record_runtime_operation(runtime, operation,
        tuple(runtime.publications[seat] for seat, _ in records), None)
    delivered(context, tuple(record for _, record in records))


def reconnect_from_spools(context, directory):
    """Resume each real seat after a persisted prefix, using the host's spool reader."""
    runtime, external, _, packets = context
    audience_seats = {str(publication.cursor.audience_id): seat for seat, publication in runtime.publications.items()}
    recording = open_recording(directory, tuple(runtime.publications), 64 * 1024 * 1024)
    counts = {seat: 0 for seat in runtime.publications}
    resumed = {}
    try:
        for packet in packets:
            seat = audience_seats[packet['cursor']['audience_id']]
            sequence = packet['cursor']['sequence']
            commit_records(recording, {seat: stage_record(recording, seat, sequence, json.dumps(packet).encode())})
            counts[seat] += 1
        for seat, count in counts.items():
            first = InitializationResponse.model_validate_json(read_record(recording, seat, 0))
            resumed[seat] = reduce_initialization(first.initialization, content_additions=first.content_additions)
            split = max(1, count // 2)
            for sequence in range(1, split):
                fold_delivered(runtime, resumed, (PlayerOperation.model_validate_json(read_record(recording, seat, sequence)),))
            # Retain the consumer's state, reconnect without a saved file offset,
            # and recover the remaining records from the committed cursor.
            for sequence in range(split, count):
                fold_delivered(runtime, resumed, (PlayerOperation.model_validate_json(read_record(recording, seat, sequence)),))
        assert resumed == external
    finally:
        close_recording(recording)


@pytest.fixture
def seats(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_GAME_LOG_DIRECTORY', str(tmp_path / 'logs'))
    runtime, reply, initial = worker.start(Start(game_id='triskelion-publication', game_epoch=uuid4(),
        audience_ids={seat: uuid4() for seat in ('party', 'opponent')}, test_seed=0,
        encounter_id=None, recipe=recipe(), assignments=None))
    assert reply.rejection is None
    external = {}
    audience_seats = {publication.cursor.audience_id: seat for seat, publication in runtime.publications.items()}
    for record in initial:
        value = InitializationResponse.model_validate_json(record.model_dump_json())
        external[audience_seats[value.cursor.audience_id]] = reduce_initialization(
            value.initialization, content_additions=value.content_additions)
    expected = [state_values(runtime, external)]
    packets = [json.loads(record.model_dump_json()) for record in initial]
    context = runtime, external, expected, packets
    try:
        while worker.needs_advance(runtime.session):
            reply, records, _ = worker.dispatch(runtime, Advance())
            assert reply.rejection is None
            delivered(context, records)
        start = EventQueue.event_cursor()
        for x in range(9, 17):
            for y in range(9, 17):
                set_world_tile_base_light((x, y, 0), level=LightLevel.BRIGHT_LIGHT, author_uuid=uuid4())
        settle(context, start)
        yield context
        reconnect_from_spools(context, tmp_path / 'spools')
        worker.finish_runtime_log(runtime)
        close_game_log(runtime.game_log)
        assert runtime.game_log.failure is None
        path = runtime.game_log.path
        (tmp_path / 'delivered.json').write_text(json.dumps(packets))
    finally:
        close_session(runtime.session)
        reset_engine_runtime()
    registry = dict(BaseObject._registry)
    replayed = [{seat: STATE.dump_python(state, mode='json') for seat, state in frame.states.items()}
        for frame in replay_game_log(path)]
    assert replayed == expected
    assert BaseObject._registry == registry and EventQueue.event_cursor() == 0


def test_completed_prop_profiles_mounts_and_lights_publish_and_cold_replay(seats):
    runtime, external, _, _ = seats
    start = EventQueue.event_cursor()
    bench = build_authored_item("environment.furniture.wooden_bench", uuid4(),
        variant=ItemVisualVariantParameters(visual_variant_id="blue_top"))
    bench.place_on_grid((11, 12, 0))
    wall = build_directional_wall()
    wall.place_on_grid((12, 11, 0), boundary_direction=CardinalDirection.WEST)
    sign = place_wall_prop("environment.furniture.hanging_shop_sign", wall.uuid,
        variant=ItemVisualVariantParameters(visual_variant_id="round_emblem"))
    candle = place_wall_candle(wall.uuid, lit=True)
    settle(seats, start)
    objects = external['party'].objects
    assert objects[bench.uuid].item.visual_variant_id == "blue_top"
    assert objects[sign.uuid].item.visual_variant_id == "round_emblem"
    assert objects[sign.uuid].item.supported_by_uuid == wall.uuid
    assert objects[candle.uuid].item.is_lit
    assert objects[candle.uuid].item.item_id == "environment.wall_candle"
    start = EventQueue.event_cursor()
    bench.destroy()
    wall.destroy()
    settle(seats, start)
    objects = external['party'].objects
    assert objects[bench.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert objects[sign.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert not objects[candle.uuid].item.is_lit


def test_interactive_cage_and_ladder_actions_publish_and_cold_replay(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    set_world_tile((11, 13, 2), author_uuid=uuid4(), default_light=LightLevel.BRIGHT_LIGHT)
    cage = place_cage((13, 13, 0), entrance=CardinalDirection.WEST)
    ladder = place_ladder((12, 13, 0), (11, 13, 2), authored_id="connector.publication.prop_ladder")
    Entity.update_entity_position(actor, (12, 13, 0))
    settle(seats, start)
    assert not external['party'].objects[cage.gate.uuid].item.is_open
    start = EventQueue.event_cursor()
    result = execute_use_action(actor, cage.gate.uuid, "Open Door")
    assert result is not None and not result.canceled
    for target in ((13, 13, 0), (12, 13, 0)):
        result = Move(source_entity_uuid=actor.uuid,
            path=[actor.position, target], end_position=target).apply()
        assert result is not None and not result.canceled and actor.position == target
    settle(seats, start)
    assert external['party'].objects[cage.gate.uuid].item.is_open
    start = EventQueue.event_cursor()
    traversal = TraverseConnector(source_entity_uuid=actor.uuid, template=True)
    variants = traversal.discovery_forms(actor.action_scan(subjective=True))
    assert len(variants) == 1
    result = variants[0].apply()
    assert result is not None and not result.canceled and actor.position == (11, 13, 2)
    settle(seats, start)
    start = EventQueue.event_cursor()
    ladder.destroy()
    cage.gate.destroy()
    settle(seats, start)
    assert get_map().get_connector_by_authored_id("connector.publication.prop_ladder") is None


def test_bounded_followups_publish_to_seats_reconnect_and_replay(seats):
    runtime, external, _, _ = seats
    grid = get_map()
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    door = place_door92((12, 10, 0), CardinalDirection.EAST)
    cache = build_floorboard_cache(discovery_dc=25)
    gem = build_authored_item('treasure.moonstone', uuid4())
    assert cache.chest.chest_inventory.add_item(gem)
    cache.cover.place_on_grid((11, 12, 0))
    sky = place_skylight((8, 8, 0), ceiling_height_steps=5)
    window = place_window('environment.window.decorative_99', (11, 14, 0), CardinalDirection.EAST)
    settle(seats, start)
    state = external['party']
    assert len(state.objects[door.uuid].placement.covered_supports) == 4
    assert state.objects[sky.uuid].placement.base_height_steps == 5
    assert window.insert.uuid in state.objects
    assert str(cache.chest.uuid) not in json.dumps(STATE.dump_python(state, mode='json'))
    start = EventQueue.event_cursor()
    result = execute_use_action(actor, door.uuid, 'Open Door')
    assert result is not None and not result.canceled
    settle(seats, start)
    assert external['party'].objects[door.uuid].item.is_open
    start = EventQueue.event_cursor()
    cache.cover.destroy()
    door.destroy()
    window.insert.destroy()
    settle(seats, start)
    state = external['party']
    assert cache.chest.uuid in state.objects
    assert state.objects[door.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert len(state.objects[door.uuid].placement.covered_supports) == 4
    start = EventQueue.event_cursor()
    sky.retire()
    door.retire()
    window.wall.retire()
    platform_deck((13, 13, 0))
    # The drop belongs to terrain; the visual ribbon's top still follows H0.
    remove_world_tile((10, 14, 0), author_uuid=uuid4())
    river_surface((10, 14, -8))
    ribbon = place_waterfall_ribbon((11, 14, 0))
    settle(seats, start)
    state = external['party']
    assert sky.uuid not in state.objects and door.uuid not in state.objects
    assert state.tiles[13, 13, 2].surface.appearance.decorations[0].appearance_key == 'authored.platform113.corner_fascia'
    assert state.objects[ribbon.uuid].placement.top_height_steps == 0
    # From several tiles back, the floor lip hides the bottom of this deep hole.
    assert (10, 14, -8) not in state.tiles
    start = EventQueue.event_cursor()
    set_world_tile((11, 14, -8), author_uuid=uuid4(), default_light=LightLevel.BRIGHT_LIGHT)
    set_world_tile_base_light((10, 14, -8), author_uuid=uuid4(), level=LightLevel.BRIGHT_LIGHT)
    Entity.update_entity_position(actor, (11, 14, -8))
    settle(seats, start)
    assert external['party'].tiles[10, 14, -8].elevation_steps == -8


def test_extra_static_looks_reach_seats_and_replay_with_ordinary_physics(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    keys = ('metal_tableware', 'coins_and_tokens', 'droppings', 'slime_trail')
    positions = ((11, 11, 0), (12, 11, 0), (13, 11, 0), (13, 12, 0))
    receivers = {p: project_world_tile(get_map().get_tile(*p)) for p in positions}
    for p, key in zip(positions, keys, strict=True):
        surface = floor_dressing_surfaces(receivers, f'authored.floor_dressing.{key}', p)[p]
        write_surface(get_map(), p, surface)
    settle(seats, start)
    for p, key in zip(positions, keys, strict=True):
        assert external['party'].tiles[p].surface.appearance.decorations[0].appearance_key.endswith(key)
    for look in ('iron_skull', 'burned_working'):
        start = EventQueue.event_cursor()
        door = build_authored_item('environment.door.indoor_door_shabby_plain', actor.uuid,
            variant=ItemVisualVariantParameters(visual_variant_id=look))
        door.place_on_grid((12, 12, 0), boundary_direction=CardinalDirection.EAST)
        settle(seats, start)
        assert external['party'].objects[door.uuid].item.visual_variant_id == look
        for action_type, expected in ((OpenDirectionalDoorAction, True), (CloseDirectionalDoorAction, False)):
            start = EventQueue.event_cursor()
            actor.action_economy.reset_all_costs()
            result = action_type(source_entity_uuid=actor.uuid, source_item_uuid=door.uuid).apply()
            assert result is not None and not result.canceled
            settle(seats, start)
            assert external['party'].objects[door.uuid].item.is_open is expected
            assert get_map().can_transition((12, 12, 0), (13, 12, 0), actor.uuid) is expected
        start = EventQueue.event_cursor()
        door.retire()
        settle(seats, start)
    for look in ('resin_smeared', 'feasting_fighting', 'red_green', 'green_nymphs',
                 'snowy_peaks', 'bathing_blue_nymphs', 'dirty_unspecified'):
        start = EventQueue.event_cursor()
        window = place_window('environment.window.decorative_97', (12, 12, 0), CardinalDirection.EAST,
            insert_variant=ItemVisualVariantParameters(visual_variant_id=look))
        settle(seats, start)
        assert external['party'].objects[window.insert.uuid].item.visual_variant_id == look
        assert get_map().can_optical_transition((12, 12, 0), (13, 12, 0))
        assert not get_map().can_propagate_transition((12, 12, 0), (13, 12, 0))
        start = EventQueue.event_cursor()
        window.insert.destroy()
        settle(seats, start)
        assert external['party'].objects[window.insert.uuid].item.integrity is ItemIntegrity.DESTROYED
        assert get_map().can_propagate_transition((12, 12, 0), (13, 12, 0))
        start = EventQueue.event_cursor()
        window.wall.retire()
        settle(seats, start)


def test_extra_furniture_bar_and_fitted_web_publish_under_their_real_owners(seats):
    runtime, external, _, _ = seats
    start = EventQueue.event_cursor()
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    door = place_barred_door((12, 12, 0), CardinalDirection.EAST)
    table = build_authored_item('environment.furniture.plain_long_table', actor.uuid,
        variant=ItemVisualVariantParameters(visual_variant_id='battered'))
    table.place_on_grid((11, 13, 0))
    chair = build_broken_chair()
    chair.place_on_grid((12, 13, 0))
    dresser = build_world_prop('environment.furniture.mirrored_dresser',
        variant=ItemVisualVariantParameters(visual_variant_id='bloody_handprint'))
    dresser.place_on_grid((10, 11, 0))
    web = FaceAppearance(face=CardinalDirection.WEST, appearance=SurfaceAppearance(
        appearance_key='authored.wall_lining.painted_red_wood_panelling', decorations=(
            SurfaceDecoration(appearance_key='authored.wall_dressing.heavy_cobweb'),)))
    with pytest.raises(ValueError, match='exact authored wall'):
        build_authored_item('environment.wall.fantasy_f1', actor.uuid,
            variant=ItemVisualVariantParameters(face_appearances=(web,)))
    wall = build_authored_item('environment.wall.fantasy_f8', actor.uuid,
        variant=ItemVisualVariantParameters(face_appearances=(web,)))
    wall.place_on_grid((12, 11, 0), boundary_direction=CardinalDirection.EAST)
    settle(seats, start)
    state = external['party']
    assert state.objects[door.uuid].item.visual_variant_id == 'barred'
    assert set(state.objects[table.uuid].placement.positions) == {(11, 13, 0), (11, 14, 0)}
    assert state.objects[chair.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert state.objects[dresser.uuid].item.visual_variant_id == 'bloody_handprint'
    assert state.objects[wall.uuid].item.face_appearances == (web,)


@pytest.mark.parametrize("from_break", (False, True))
def test_glass_terrain_publication_and_removal_survive_reconnect_and_cold_replay(seats, from_break):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    if from_break:
        insert = place_window("environment.window.decorative_97", (12, 14, 0), CardinalDirection.NORTH).insert
        install_glass_break(insert, (12, 13, 0))
        settle(seats, start)
        start = EventQueue.event_cursor()
        insert.destroy()
        patch, = get_map().get_spatial_conditions()
    else:
        patch = place_glass_shards((12, 13, 0), source_entity_uuid=actor.uuid)
    settle(seats, start)
    effects = external['party'].senses.spatial_effects
    assert set(effects[patch.uuid].positions) == {(x, y, 0) for x in (11, 12, 13) for y in (12, 13)}
    assert effects[patch.uuid].anchor_position == (12, 13, 0)
    assert effects[patch.uuid].area_geometry is None
    assert external['party'].tiles[12, 13, 0].walking_cost == 2
    start = EventQueue.event_cursor()
    patch.deactivate()
    settle(seats, start)
    assert patch.uuid not in external['party'].senses.spatial_effects
    assert external['party'].tiles[12, 13, 0].walking_cost == 1


def test_glass_edge_observation_keeps_registration_without_disclosing_hidden_terrain(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    for position in ((12, 12, 0), (13, 12, 0)):
        wall = build_directional_wall()
        wall.place_on_grid(position, boundary_direction=CardinalDirection.NORTH)
    settle(seats, start)
    start = EventQueue.event_cursor()
    patch = place_glass_shards((12, 13, 0), source_entity_uuid=actor.uuid)
    settle(seats, start)
    shown = external['party'].senses.spatial_effects[patch.uuid]
    assert shown.positions and not {(12, 13, 0), (13, 13, 0)}.intersection(shown.positions)
    assert shown.anchor_position == (12, 13, 0)
    assert external['party'].tiles[12, 13, 0].walking_cost == 1  # Retained old floor knowledge.
    assert get_map().get_tile(12, 13, 0).get_movement_cost(MovementMode.WALKING) == 2
    start = EventQueue.event_cursor()
    patch.deactivate()
    settle(seats, start)
    assert patch.uuid not in external['party'].senses.spatial_effects


def test_carried_canister_contents_search_and_loot_survive_private_reconnect_and_cold_replay(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    jar = build_glass_canister("cotton", include_moonstone=True)
    assert actor.loot_item(jar)
    settle(seats, start)
    assert jar.uuid in external['party'].actors[actor.uuid].controlled_items
    assert jar.uuid not in external['party'].objects
    assert jar.uuid not in external['party'].container_contents
    start = EventQueue.event_cursor()
    execute_use_action(actor, jar.uuid, "Open Chest")
    settle(seats, start)
    assert jar.uuid not in external['party'].container_contents
    start = EventQueue.event_cursor()
    search = next(row for row in actor.get_available_actions().all_actions if row.display_name == "Search Inside")
    target = next(target for target in search.valid_targets if target.target_uuid == jar.uuid)
    with fixed_dice_faces(20):
        result = execute_available_action(actor, search, target)
    assert result is not None and not result.canceled
    settle(seats, start)
    stock = {item.uuid for item in jar.chest_inventory.items.values()}
    assert {item.item_uuid for item in external['party'].container_contents[jar.uuid]} == stock
    assert jar.uuid not in external['opponent'].container_contents
    start = EventQueue.event_cursor()
    execute_use_action(actor, jar.uuid, "Loot All")
    settle(seats, start)
    assert external['party'].container_contents[jar.uuid] == ()
    assert stock <= set(external['party'].actors[actor.uuid].controlled_items)
    assert external['party'].items[jar.uuid].look.visual_variant_id == "empty"
    cotton = next(item for item in actor.inventory.items.values() if item.item_id == "gear.cotton")
    # Ordinary inventory transfer must update the fill without an Open/Close repair.
    for target, expected in ((jar.chest_inventory, "cotton"), (actor.inventory, "empty")):
        start = EventQueue.event_cursor()
        source = actor.inventory if target is jar.chest_inventory else jar.chest_inventory
        assert source.transfer_to(cotton.uuid, target)
        settle(seats, start)
        assert external['party'].items[jar.uuid].look.visual_variant_id == expected
        assert {item.item_uuid for item in external['party'].container_contents[jar.uuid]} == (
            {cotton.uuid} if expected == "cotton" else set())


def test_open_outer_container_discloses_inner_body_before_inner_stock(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    outer = build_storage_chest("Supplies chest", include_loot_all_action=True)
    inner = build_glass_canister("grain_alcohol")
    child, = inner.chest_inventory.items.values()
    assert outer.chest_inventory.add_item(inner)
    outer.place_on_grid((12, 13, 0))
    settle(seats, start)
    assert outer.uuid not in external['party'].container_contents
    assert inner.uuid not in external['party'].container_contents
    start = EventQueue.event_cursor()
    execute_use_action(actor, outer.uuid, "Open Chest")
    settle(seats, start)
    assert {item.item_uuid for item in external['party'].container_contents[outer.uuid]} == {inner.uuid}
    assert inner.uuid not in external['party'].container_contents
    start = EventQueue.event_cursor()
    execute_use_action(actor, outer.uuid, "Loot All")
    settle(seats, start)
    assert external['party'].container_contents[outer.uuid] == ()
    assert inner.uuid not in external['party'].container_contents
    start = EventQueue.event_cursor()
    execute_use_action(actor, inner.uuid, "Open Chest")
    settle(seats, start)
    assert {item.item_uuid for item in external['party'].container_contents[inner.uuid]} == {child.uuid}


def test_appearance_pair_glass_and_rubble_publish_and_replay(seats):
    runtime, external, _, packets = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    finish = 'authored.floor.gray-marble-0'
    write_surface(get_map(), (12, 11, 0), build_floor_surface(finish, covering='authored.covering.blue'))
    east = FaceAppearance(face=CardinalDirection.EAST,
        appearance=SurfaceAppearance(appearance_key='authored.wall_lining.white_plaster'))
    west = FaceAppearance(face=CardinalDirection.WEST,
        appearance=SurfaceAppearance(appearance_key='authored.wall_lining.red_wallpaper'))
    wall = build_directional_wall(variant=ItemVisualVariantParameters(face_appearances=(east, west)))
    wall.place_on_grid((11, 12, 0), boundary_direction=CardinalDirection.EAST)
    first, second = place_door91((12, 12, 0), CardinalDirection.EAST)
    window = place_window('environment.window.decorative_97', (14, 12, 0), CardinalDirection.EAST)
    fireplace = build_world_prop('environment.furniture.fireplace',
        variant=ItemVisualVariantParameters(visual_variant_id='grand'))
    fireplace.place_on_grid((10, 14, 0))
    settle(seats, start)
    state = external['party']
    assert state.tiles[12, 11, 0].surface.appearance.appearance_key == finish
    assert state.objects[wall.uuid].item.face_appearances == (east,)
    party_id = str(runtime.publications['party'].cursor.audience_id)
    party_packets = [packet for packet in packets if packet['cursor']['audience_id'] == party_id]
    assert west.appearance.appearance_key not in json.dumps(party_packets)
    assert first.uuid in state.objects and second.uuid in state.objects
    masonry = next(row for row in state.objects.values() if row.item.item_id == 'authored.door91.frame')
    # Discover and submit exactly the same single-leaf Open action as a client.
    reply, records, response = worker.dispatch(runtime, Choices(seat_id='party', request=ChoicesRequest(
        actor_uuid=actor.uuid, state_revision=runtime.publications['party'].state_revision,
        force_attack=False, correlation_id=uuid4())))
    assert reply.rejection is None and not records
    discovered = response.choices
    action = next(row for row in rows(discovered)
        if row.source_item_uuid == first.uuid and row.template_name.startswith('Open Door'))
    target, = discovered.target_sets[action.target_set]
    reply, records, _ = worker.dispatch(runtime, Command(seat_id='party', request=CommandRequest(
        command_number=1, actor_uuid=actor.uuid, state_revision=runtime.publications['party'].state_revision,
        intent=ExecuteSelectionIntent(discovery_generation=discovered.discovery_generation,
            selection=ActionSelection(action_index=action.discovery_index, target_indices=(target.index,))))))
    assert reply.rejection is None and records
    delivered(seats, records)
    assert all(external['party'].objects[leaf.uuid].item.is_open for leaf in (first, second))
    start = EventQueue.event_cursor()
    assert window.insert is not None
    window.insert.destroy()
    fireplace.destroy()
    settle(seats, start)
    state = external['party']
    assert state.objects[window.insert.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert state.objects[window.insert.uuid].item.boundary_structure.blocked_channels == ()
    rubble = state.objects[fireplace.uuid]
    assert rubble.item.integrity is ItemIntegrity.DESTROYED
    assert rubble.placement.top_height_steps - rubble.placement.base_height_steps == 2
    assert not rubble.placement.occupies_bands
    start = EventQueue.event_cursor()
    first.destroy()
    second.retire()
    settle(seats, start)
    assert external['party'].objects[masonry.item.item_uuid].placement == masonry.placement


def test_cabinet_discovery_and_cresset_light_removal_publish_and_replay(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    # This trained fighter can pass the recipe's default passive DC. Select a
    # higher authored DC so this fixture exercises actual Search discovery.
    cabinet = place_cabinet_passage((13, 12, 0), discovery_dc=20)
    assert 13 <= actor.get_passive_perception() < 20
    wall = build_directional_wall()
    wall.place_on_grid((11, 11, 0), boundary_direction=CardinalDirection.EAST)
    mounted = place_cresset(wall.uuid)
    settle(seats, start)
    assert cabinet.back.uuid not in external['party'].objects
    assert cabinet.jug.uuid not in external['party'].objects
    assert cabinet.hook.uuid not in external['party'].objects
    assert external['party'].objects[mounted.holder.uuid].item.visual_variant_id == 'holding_unlit'
    assert external['party'].objects[mounted.torch.uuid].item.visual_variant_id == 'cresset_installed_torch'
    start = EventQueue.event_cursor()
    search = next(row for row in actor.get_available_actions().all_actions if row.template_name == 'Search')
    with fixed_dice_faces(20):
        result = execute_available_action(actor, search, search.valid_targets[0])
    assert result is not None and not result.canceled
    settle(seats, start)
    assert cabinet.jug.uuid in external['party'].objects
    for item, role in ((cabinet.back, 'cabinet_false_back'), (cabinet.hook, 'cabinet_hook'), (cabinet.jug, 'cabinet_jug')):
        assert external['party'].objects[item.uuid].item.visual_variant_id == role
    start = EventQueue.event_cursor()
    result = execute_use_action(actor, cabinet.jug.uuid, 'Toggle Lever')
    assert result is not None and not result.canceled
    settle(seats, start)
    assert external['party'].objects[cabinet.body.uuid].item.visual_variant_id == 'white_mermaid_secret_open'
    start = EventQueue.event_cursor()
    cabinet.back.destroy()
    settle(seats, start)
    assert external['party'].objects[cabinet.body.uuid].item.visual_variant_id == 'white_mermaid_secret_removed'
    start = EventQueue.event_cursor()
    assert cabinet.back.retire()
    settle(seats, start)
    assert external['party'].objects[cabinet.body.uuid].item.visual_variant_id == 'white_mermaid_secret_removed'
    for action, expected_variant in (('Light Wall Torch', 'holding_lit'), ('Take Torch', 'empty')):
        start = EventQueue.event_cursor()
        result = execute_use_action(actor, mounted.torch.uuid, action)
        assert result is not None and not result.canceled
        settle(seats, start)
        assert external['party'].objects[mounted.holder.uuid].item.visual_variant_id == expected_variant
    assert mounted.torch.uuid not in external['party'].objects
    start = EventQueue.event_cursor()
    cabinet.body.destroy()
    mounted.holder.destroy()
    settle(seats, start)
    assert external['party'].objects[cabinet.body.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert external['party'].objects[mounted.holder.uuid].item.integrity is ItemIntegrity.DESTROYED


def chain_command(context, actor, prefix, number, target_uuid=None):
    runtime = context[0]
    reply, records, response = worker.dispatch(runtime, Choices(seat_id='party', request=ChoicesRequest(
        actor_uuid=actor.uuid, state_revision=runtime.publications['party'].state_revision,
        force_attack=False, correlation_id=uuid4())))
    assert reply.rejection is None and not records
    discovered = response.choices
    action = next(row for row in rows(discovered) if row.template_name.startswith(prefix))
    options = discovered.target_sets[action.target_set]
    target = next(row for row in options if target_uuid is None
        or discovered.subjects[row.subject].uuid == target_uuid)
    reply, records, _ = worker.dispatch(runtime, Command(seat_id='party', request=CommandRequest(
        command_number=number, actor_uuid=actor.uuid, state_revision=runtime.publications['party'].state_revision,
        intent=ExecuteSelectionIntent(discovery_generation=discovered.discovery_generation,
            selection=ActionSelection(action_index=action.discovery_index, target_indices=(target.index,))))))
    assert reply.rejection is None and records
    delivered(context, records)


def test_chain_commands_attachment_privacy_reacquisition_and_replay(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    other = next(entity for entity in runtime.session.game.entities.values() if entity.uuid != actor.uuid)
    start = EventQueue.event_cursor()
    other.move((13, 12, 0))
    wall = build_authored_item('environment.wall.fantasy_f8', actor.uuid,
        variant=ItemVisualVariantParameters(face_appearances=(FaceAppearance(face=CardinalDirection.EAST,
            appearance=SurfaceAppearance(appearance_key='authored.wall_lining.painted_red_wood_panelling')),)))
    wall.place_on_grid((12, 12, 0), boundary_direction=CardinalDirection.EAST)
    fixture = place_wall_chains(wall.uuid)
    # Put the acting player beside the receiver, on its open side of the wall.
    actor.move((13, 11, 0))
    incap = Incapacitated(source_entity_uuid=actor.uuid, target_entity_uuid=other.uuid)
    other.add_condition(incap)
    settle(seats, start)
    chain_command(seats, actor, 'Bind with chains', 1, other.uuid)
    def attachment(seat, entity):
        return next(row for row in external[seat].actors[entity.uuid].conditions
            if row.name == 'Bound by wall chains')
    assert attachment('party', other).state.fixture_uuid == fixture.uuid
    # The controlled prisoner stays known while blind; its hidden anchor is cleared.
    start = EventQueue.event_cursor()
    blind = Blinded(source_entity_uuid=actor.uuid, target_entity_uuid=other.uuid)
    other.add_condition(blind)
    settle(seats, start)
    assert attachment('opponent', other).state.fixture_uuid is None
    start = EventQueue.event_cursor()
    other.remove_condition_by_uuid(blind.uuid)
    settle(seats, start)
    assert attachment('opponent', other).state.fixture_uuid == fixture.uuid
    start = EventQueue.event_cursor()
    actor.action_economy.reset_all_costs()
    settle(seats, start)
    chain_command(seats, actor, 'Release chains', 2)
    assert not any(row.name == 'Bound by wall chains' for row in external['party'].actors[other.uuid].conditions)
    assert external['party'].objects[fixture.uuid].item.visual_variant_id == 'human_matching_idle'
    # Bind the controlled player, then escape through its actual client command.
    start = EventQueue.event_cursor()
    other.remove_condition_by_uuid(incap.uuid)
    other.move((13, 11, 0))
    actor.move((13, 12, 0))
    actor.action_economy.reset_all_costs()
    other.action_economy.reset_all_costs()
    other.update_entity_senses()
    action = next(row for row in other.get_available_actions().all_actions
        if row.template_name.startswith('Bind with chains'))
    option = next(row for row in action.valid_targets if row.target_uuid == actor.uuid)
    with fixed_dice_faces(1, 20):
        result = execute_available_action(other, action, option)
    assert result is not None and not result.canceled
    settle(seats, start)
    with fixed_dice_faces(20):
        chain_command(seats, actor, 'Force chains', 3)
    assert not any(row.name == 'Bound by wall chains' for row in external['party'].actors[actor.uuid].conditions)


def test_extra_assembly_push_reaches_worker_spool_and_cold_replay(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    window = place_window('environment.window.decorative_98', (13, 12, 0), CardinalDirection.EAST)
    wardrobe = place_wardrobe_passage((14, 14, 0), discovery_dc=20)
    river_surface((11, 14, 0))
    for x in (16, 17):
        get_map().set_tile(x, 9, 2)
    stairs = place_timber_stairs((16, 10, 0), authored_id='connector.publication.flight')
    actor.move((13, 12, 0))
    settle(seats, start)
    secret = next(row for row in get_map().get_all_connectors()
        if row.aperture is not None and row.aperture.frame_uuid == wardrobe.back.uuid)
    assert secret.uuid not in external['party'].connectors
    # A hidden route's state changes must not disclose even a removal UUID.
    start = EventQueue.event_cursor()
    get_map().set_connector_enabled(secret.uuid, False)
    get_map().set_connector_enabled(secret.uuid, True)
    packet_start = len(seats[3])
    settle(seats, start)
    assert str(secret.uuid) not in json.dumps(seats[3][packet_start:])
    chain_command(seats, actor, 'Open Door', 1)
    assert external['party'].objects[window.insert.uuid].item.is_open
    start = EventQueue.event_cursor()
    actor.move((14, 13, 0))
    actor.update_entity_senses()
    result = execute_use_action(actor, wardrobe.body.uuid, 'Open Chest')
    assert result is not None and not result.canceled
    discover(actor)
    actor.action_economy.reset_all_costs()
    result = execute_use_action(actor, wardrobe.hook.uuid, 'Toggle Lever')
    assert result is not None and not result.canceled
    settle(seats, start)
    assert external['party'].connectors[secret.uuid].frame_uuid == wardrobe.back.uuid
    assert external['party'].objects[wardrobe.body.uuid].item.is_open
    assert external['party'].objects[wardrobe.body.uuid].item.visual_variant_id == 'wardrobe116.back_open'
    assert external['party'].tiles[11, 14, 0].walking_cost == 0
    start = EventQueue.event_cursor()
    actor.move((16, 13, 0))
    actor.action_economy.reset_all_costs()
    actor.update_entity_senses()
    route, = TraverseConnector(source_entity_uuid=actor.uuid, template=True).discovery_forms(actor.action_scan(subjective=True))
    result = route.apply()
    assert result is not None and not result.canceled and actor.position == (16, 9, 2)
    settle(seats, start)
    assert external['party'].objects[stairs.uuid].placement.top_height_steps == 2
    # The floor under the open-sided flight stays published: the client draws it beneath the stairs.
    assert all((x, y, 0) in external['party'].tiles for x in (16, 17) for y in (10, 11, 12))


def test_dispenser_and_captured_banner_destruction_publish_and_cold_replay(seats):
    _, external, _, _ = seats
    start = EventQueue.event_cursor()
    wall = build_directional_wall()
    wall.place_on_grid((12, 11, 0), boundary_direction=CardinalDirection.WEST)
    banner = place_wall_prop("environment.furniture.captured_wall_banner", wall.uuid)
    device = build_arcane_device(uuid4())
    device.place_on_grid((11, 12, 0))
    settle(seats, start)
    objects = external['party'].objects
    assert objects[banner.uuid].item.supported_by_uuid == wall.uuid
    assert objects[banner.uuid].item.item_id == "environment.furniture.captured_wall_banner"
    assert objects[device.uuid].item.integrity is ItemIntegrity.INTACT
    start = EventQueue.event_cursor()
    wall.receive_damage(wall.get_hp(), DamageType.BLUDGEONING, uuid4())
    device.receive_damage(device.get_hp(), DamageType.BLUDGEONING, uuid4())
    settle(seats, start)
    objects = external['party'].objects
    assert objects[banner.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert objects[device.uuid].item.integrity is ItemIntegrity.DESTROYED


def test_workshop_half_walls_publish_actual_heights_and_cold_replay(seats):
    _, external, _, _ = seats
    start = EventQueue.event_cursor()
    walls = []
    for x, item_id in ((11, "environment.wall.dressed_stone_half"), (13, "environment.wall.redwood_half")):
        wall = build_authored_item(item_id, uuid4())
        wall.place_on_grid((x, 12, 0), orientation=CardinalDirection.EAST)
        walls.append(wall)
    settle(seats, start)
    for wall in walls:
        shown = external['party'].objects[wall.uuid]
        assert shown.item.item_id == wall.item_id
        assert shown.placement.top_height_steps == 1
    start = EventQueue.event_cursor()
    for wall in walls:
        wall.destroy()
    settle(seats, start)
    assert all(external['party'].objects[wall.uuid].item.integrity is ItemIntegrity.DESTROYED for wall in walls)


def test_census_props_mounts_and_destruction_publish_and_cold_replay(seats):
    runtime, external, _, _ = seats
    start = EventQueue.event_cursor()
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    Entity.update_entity_position(actor, (11, 11, 0))
    tree = build_authored_item("environment.vegetation.broadleaf_tree", uuid4(),
        variant=ItemVisualVariantParameters(visual_variant_id="autumn"))
    tree.place_on_grid((11, 12, 0))
    wall = build_directional_wall()
    wall.place_on_grid((12, 11, 0), boundary_direction=CardinalDirection.WEST)
    shelves = place_wall_prop("environment.furniture.wall_shelves", wall.uuid)
    settle(seats, start)
    objects = external['party'].objects
    assert objects[tree.uuid].item.visual_variant_id == "autumn"
    assert objects[shelves.uuid].item.supported_by_uuid == wall.uuid
    start = EventQueue.event_cursor()
    tree.destroy()
    wall.destroy()
    settle(seats, start)
    objects = external['party'].objects
    assert objects[tree.uuid].item.integrity is ItemIntegrity.DESTROYED
    assert objects[shelves.uuid].item.integrity is ItemIntegrity.DESTROYED


def test_turret_control_firing_and_breakage_publish_and_cold_replay(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    Entity.update_entity_position(actor, (11, 13, 0))
    turret, control = place_crossbow_turret((12, 13, 0), shots=2)
    settle(seats, start)
    objects = external['party'].objects
    assert objects[turret.uuid].item.item_id == "environment.furniture.crossbow_turret"
    assert objects[control.uuid].item.is_engaged is False
    start = EventQueue.event_cursor()
    result = execute_use_action(actor, control.uuid, "Fire Crossbow Turret")
    assert result is not None and not result.canceled
    settle(seats, start)
    assert external['party'].objects[control.uuid].item.is_engaged is True
    start = EventQueue.event_cursor()
    turret.destroy()
    settle(seats, start)
    assert external['party'].objects[turret.uuid].item.integrity is ItemIntegrity.DESTROYED


def test_shaped_walls_exterior_surface_cut_destruction_and_cold_replay(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    Entity.update_entity_position(actor, (14, 14, 0))
    wall = build_authored_item('environment.wall.arena_curve_1_broken', uuid4())
    wall.place_on_grid((12, 12, 0))
    settle(seats, start)
    shown = external['party'].objects[wall.uuid]
    assert shown.item.construction_owner_uuid is None
    assert shown.item.construction_geometry == wall.to_item_presentation_state().construction_geometry
    assert shown.placement.touched_cells == get_map().get_object_placement(wall.uuid).touched_cells
    start = EventQueue.event_cursor()
    cause = WorldModifiedEvent(source_entity_uuid=actor.uuid, object_uuid=wall.uuid,
        before=project_world_object(wall, get_map().get_object_placement(wall.uuid)), phase=EventPhase.EFFECT)
    assert get_map().remove_object_section(wall.uuid,
        ObjectSectionVolume(minimum_position=(12, 12, 0), base_height_steps=1), cause)   # its top band
    cause.phase_to(EventPhase.COMPLETION,
        after=project_world_object(wall, get_map().get_object_placement(wall.uuid)))
    settle(seats, start)
    cut = external['party'].objects[wall.uuid]
    assert cut.item.construction_geometry == wall.to_item_presentation_state().construction_geometry
    assert cut.item.construction_geometry.removed_cells
    assert cut.placement.removed_bands == get_map().get_object_placement(wall.uuid).removed_bands
    start = EventQueue.event_cursor()
    wall.destroy()
    settle(seats, start)
    shown = external['party'].objects[wall.uuid]
    assert shown.item.integrity is ItemIntegrity.DESTROYED
    assert shown.item.construction_geometry is None
    assert not shown.placement.touched_cells
