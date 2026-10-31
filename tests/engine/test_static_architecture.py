"""Finite architecture keeps native walking, sight and connector contracts."""

from uuid import uuid4

import pytest

from dnd.actions import TraverseConnector
from dnd.blocks.health import HealthConfig, HitDiceConfig
from dnd.content.items.environment_item_builders import build_solid_wall
from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.passive_architecture_builders import PASSIVE_ARCHITECTURE_PROFILES
from dnd.content.items.static_architecture import (
    place_opening,
    place_overhead_beam, place_spiral_stairs,
)
from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.events import EventPhase, EventQueue, WorldInitializedEvent, WorldObjectState
from dnd.core.gridmap import get_map
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.player.capture import capture_interval
from dnd.player.content_composition import ui_content_manifest
from dnd.player.projection import SessionProjection, begin_projection
from dnd.player.recorded import RecordedSequence, project_sequence
from dnd.player.reduction import decode_player_sequence, encode_player_sequence, reduce_initialization
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel
from dnd.world_authoring import project_world_connector, project_world_object, project_world_tile


@pytest.fixture
def arena():
    reset_engine_runtime(grid_size=(12, 10))
    game = Game()
    yield game
    game.close()
    reset_engine_runtime()


def walker(game, position):
    entity = Entity.create(uuid4(), "Architecture walker", config=EntityConfig(position=position,
        health=HealthConfig(hit_dices=[HitDiceConfig(hit_dice_value=8, hit_dice_count=2, mode="maximums")])))
    entity.compose_entity()
    game.deploy_entity(entity, position)
    return entity


@pytest.mark.parametrize("item_id", tuple(PASSIVE_ARCHITECTURE_PROFILES))
def test_passive_architecture_owners_use_the_existing_item_factory_and_ui_inventory(arena, item_id):
    item = build_authored_item(item_id, uuid4())
    profile = PASSIVE_ARCHITECTURE_PROFILES[item_id]
    assert item.item_id == profile.item_id
    assert item_id in ui_content_manifest().item_ids
    assert item.visual_item_name == profile.visual_item_name
    assert not item.is_pickable and not item.is_targetable and item.health is None
    assert get_map().get_object_placement(item.uuid) is None


def test_native_arch_appearance_and_placement_publish_and_replay(arena):
    grid = get_map()
    for x in range(12):
        for y in range(10):
            grid.set_tile_base_light((x, y, 0), LightLevel.BRIGHT_LIGHT)
    arch = place_opening((5, 4, 0), span=2)
    EventQueue.register(WorldInitializedEvent(source_entity_uuid=uuid4(), phase=EventPhase.COMPLETION,
        use_register=False, battlefield_id="test.static_architecture", battlefield_name="Static architecture",
        bounds=grid.bounds, width=grid.width, height=grid.height,
        tiles=tuple(project_world_tile(tile) for tile in grid.get_all_tiles().values()),
        objects=(project_world_object(arch, grid.get_object_placement(arch.uuid)),)))
    actor = walker(arena, (4, 4, 0))
    actor.update_entity_senses(max_distance=12)
    initialization = capture_interval(name="Architecture publication", start_cursor=0,
        end_cursor=EventQueue.event_cursor(), observer_uuid=actor.uuid, battlefield_id="test.static_architecture")
    _, public = begin_projection(SessionProjection(), initialization)
    live = reduce_initialization(public)
    assert live.objects[arch.uuid].item.item_id == arch.item_id
    assert live.objects[arch.uuid].item.visual_item_name == arch.visual_item_name
    assert live.objects[arch.uuid].placement == grid.get_object_placement(arch.uuid)
    saved = RecordedSequence(initialization=initialization, lineages=())
    restored = RecordedSequence.model_validate_json(saved.model_dump_json(), context=PASSIVE_EVENT_REPLAY)
    replay, lineages = decode_player_sequence(encode_player_sequence(project_sequence(restored)))
    assert not lineages and replay == live


@pytest.mark.parametrize("span", (1, 2))
def test_open_arch_has_real_piers_and_an_open_native_route(arena, span):
    grid = get_map()
    arch = place_opening((5, 4, 0), span=span)
    actor = walker(arena, (4, 4, 0))
    for y in range(4, 4 + span):
        assert grid.can_transition((4, y, 0), (5, y, 0), actor.uuid)
        assert grid.can_transition((5, y, 0), (6, y, 0), actor.uuid)
        assert grid.raycast_clear((4, y, 0), (6, y, 0), WorldEdgeChannel.OPTICAL)
        assert grid.raycast_clear((4, y, 0), (6, y, 0), WorldEdgeChannel.PROPAGATION)
    for y in (3, 4 + span):
        assert not grid.can_transition((4, y, 0), (5, y, 0), actor.uuid)
        assert not grid.raycast_clear((4, y, 0), (6, y, 0), WorldEdgeChannel.OPTICAL)
    state = project_world_object(arch, grid.get_object_placement(arch.uuid))
    restored = WorldObjectState.model_validate_json(state.model_dump_json())
    assert restored == state
    assert state.item.visual_item_name.endswith(f"{'one' if span == 1 else 'two'}_cell")
    assert not state.item.is_pickable and not state.item.is_targetable


def test_empty_doorway_has_explicit_two_cell_selection(arena):
    item = place_opening((5, 4, 0), span=2, design="empty_doorway89", orientation=CardinalDirection.NORTH)
    assert item.visual_item_name == "triskelion.empty_doorway89.complete_two_cell"
    assert get_map().can_transition((5, 3, 0), (5, 4, 0))
    assert get_map().can_transition((4, 3, 0), (4, 4, 0))
    with pytest.raises(ValueError, match="two-cell"):
        place_opening((7, 4, 0), span=1, design="empty_doorway89")


@pytest.mark.parametrize("singed", (False, True))
def test_beam_uses_two_real_wall_bearings_without_creating_a_floor(arena, singed):
    grid = get_map()
    walls = []
    for position, side in (((3, 5, 0), CardinalDirection.WEST), ((7, 5, 0), CardinalDirection.EAST)):
        wall = build_solid_wall("environment.wall.fantasy_f8", uuid4(),
            variant=ItemVisualVariantParameters(visual_variant_id="triskelion.wall_lining.damp_dressed_stone"))
        wall.place_on_grid(position, boundary_direction=side)
        walls.append(wall)
    beam = place_overhead_beam((5, 5, 0), (walls[0].uuid, walls[1].uuid), singed=singed)
    placement = grid.get_object_placement(beam.uuid)
    assert placement.base_height_steps == 2
    assert len(placement.covered_supports) == 5
    assert all(grid.get_tile(*support.position).height == 0 for support in placement.covered_supports)
    actor = walker(arena, (5, 4, 0))
    assert grid.can_transition((5, 4, 0), (5, 5, 0), actor.uuid)
    assert grid.raycast_clear((5, 4, 0), (5, 6, 0), WorldEdgeChannel.OPTICAL)
    assert grid.raycast_clear((5, 4, 0), (5, 6, 0), WorldEdgeChannel.PROPAGATION)
    with pytest.raises(ValueError, match="both matching"):
        place_overhead_beam((5, 5, 0), (walls[0].uuid, uuid4()))


@pytest.mark.parametrize("direction", ("up", "down"))
def test_spiral_uses_real_landing_supports_and_normal_traversal(arena, direction):
    grid = get_map()
    lower_height = 0 if direction == "up" else -2
    for x, y in ((4, 4), (5, 4), (4, 5), (5, 5), (6, 4)):
        if lower_height != 0:
            grid.remove_tile(x, y, 0)
        grid.set_tile(x, y, lower_height)
    grid.set_tile(5, 3, lower_height + 2)
    connector = place_spiral_stairs((4, 4, lower_height), authored_id="connector.test.spiral",
        direction=direction, movement_cost_feet=10)
    start, end = (endpoint.position for endpoint in connector.endpoints)
    # No walking off ledges (R9): the stairs are the way down as well as up.
    assert not grid.can_transition(start, end)
    entity = walker(arena, start)
    template = TraverseConnector(source_entity_uuid=entity.uuid, template=True)
    variant, = template.discovery_forms(entity.action_scan(subjective=True))
    before = entity.action_economy.movement_remaining()
    result = variant.apply()
    assert result.phase is EventPhase.COMPLETION and entity.position == end
    assert entity.action_economy.movement_remaining() == before - 10
    state = project_world_connector(connector)
    assert state.presentation_key == f"triskelion.stair_exit.spiral_{direction}_2h.native_v1"
    assert abs(state.endpoint_elevations_feet[0] - state.endpoint_elevations_feet[1]) == 10


def test_down_spiral_rejects_missing_lower_supports(arena):
    with pytest.raises(ValueError, match="walkable support"):
        place_spiral_stairs((4, 4, -2), authored_id="connector.test.spiral", direction="down", movement_cost_feet=10)
    assert not get_map().get_all_connectors()


def test_down_spiral_rejects_an_upper_floor_left_over_the_shaft(arena):
    grid = get_map()
    for x, y in ((4, 4), (5, 4), (4, 5), (5, 5), (6, 4)):
        grid.set_tile(x, y, -2)
    with pytest.raises(ValueError, match="shaft must be open"):
        place_spiral_stairs((4, 4, -2), authored_id="connector.test.covered_spiral",
            direction="down", movement_cost_feet=10)
    assert not grid.get_all_connectors()


@pytest.mark.parametrize("look", [None, "rail", "picket"])
def test_wood_fence_looks_and_a_body_goes_over_it_but_not_through(arena, look):
    """Client request: wood fences are rail (default) or picket. A 5-ft fence stops a walker; sight passes it and a
    flyer goes over it (it is lower than the 6 ft path)."""
    variant = None if look is None else ItemVisualVariantParameters(visual_variant_id=look)
    fence = build_authored_item("environment.wood_fence", uuid4(), variant=variant)
    assert fence.visual_variant_id == (look or "rail") and "environment.wood_fence" in ui_content_manifest().item_ids
    grid = get_map()
    fence.place_on_grid((3, 3, 0), boundary_direction=CardinalDirection.EAST)
    user = walker(arena, (3, 3, 0))
    assert not grid.can_transition((3, 3, 0), (4, 3, 0), user.uuid)
    assert grid.raycast_clear((3, 3, 0), (4, 3, 0), WorldEdgeChannel.OPTICAL)
    assert grid.transfer_clear((3, 3, 0), [(5, 3, 0)], user.uuid)[0]


def test_wood_fence_refuses_an_unknown_look():
    with pytest.raises(ValueError, match="no visual variant"):
        build_authored_item("environment.wood_fence", uuid4(),
                            variant=ItemVisualVariantParameters(visual_variant_id="lattice"))
