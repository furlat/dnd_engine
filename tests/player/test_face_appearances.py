"""A seat receives every face's authored look of a wall it receives (camouflage shows its disguise's);
cold recording preserves both sides."""

from dataclasses import replace
from uuid import uuid4

from pydantic import TypeAdapter
import pytest

from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.concealment_types import Camouflage
from dnd.core.events import EventPhase, WorldInitializedEvent, WorldModifiedEvent
from dnd.player.capture import WorldInterval
from dnd.player.facts import PlayerInitialization
from dnd.player.game_log import LOG_RECORD, encode_log_record
from dnd.player.projection import SessionProjection, begin_projection
from dnd.player.reduction import reduce_initialization
from dnd.types.materials import Material, SurfaceAppearance, SurfaceDecoration
from dnd.types.surface_appearance import FaceAppearance
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import (
    BoundaryStructure, BoundaryStructureKind, CARDINAL_DELTAS, OPPOSITE_DIRECTION, WorldObjectPlacement,
)
from tests.player.test_game_log_encoding import event_batch
from tests.player.test_projection_local_world import check, initial, item, objective, placed, sensory


PUBLIC = TypeAdapter(PlayerInitialization)
WEST = FaceAppearance(face=CardinalDirection.WEST, appearance=SurfaceAppearance(
    appearance_key="authored.wall_lining.white_plaster", decorations=(SurfaceDecoration(
        appearance_key="authored.wall_dressing.white_blood_high_impact", anchor_offset=(0.2, 0.7)),)))
EAST = FaceAppearance(face=CardinalDirection.EAST, appearance=SurfaceAppearance(
    appearance_key="authored.wall_lining.red_wallpaper"))


def wall(**values):
    return placed(item("Wall").model_copy(update={"boundary_structure": BoundaryStructure(
        structure=BoundaryStructureKind.WALL, material=Material.STONE, blocked_channels=()),
        "face_appearances": (EAST, WEST), **values}), (1, 0, 0), direction=CardinalDirection.EAST)


def views(state, identity):
    return {row.face: row.appearance for row in state.objects[identity].item.face_appearances}


@pytest.mark.parametrize("visible", (((1, 0, 0),), ((2, 0, 0),)))
def test_an_observer_on_either_side_receives_every_face_even_in_first_static_packet(visible):
    obj = wall()
    start = initial((obj,), visible, {})
    _, public = begin_projection(SessionProjection(), start)
    encoded = PUBLIC.dump_json(public)
    restored = PUBLIC.validate_json(encoded)
    state = reduce_initialization(restored)
    assert views(state, obj.item.item_uuid) == {EAST.face: EAST.appearance, WEST.face: WEST.appearance}
    for decoration in WEST.appearance.decorations:
        assert decoration.appearance_key.encode() in encoded
    # A new seat reconstructed from the same recording receives the same permitted facts.
    assert check(start, ())[0] == state


def test_a_repaint_reaches_the_seat_when_it_next_sees_the_wall():
    obj = wall()
    identity = obj.item.item_uuid
    start = initial((obj,), ((1, 0, 0),), {})
    painted = FaceAppearance(face=CardinalDirection.EAST, appearance=SurfaceAppearance(
        appearance_key="authored.wall_lining.gray_painted_stone"))
    after = obj.model_copy(update={"item": obj.item.model_copy(update={"face_appearances": (painted,)})})
    changed = WorldModifiedEvent.model_validate(dict(source_entity_uuid=start.observer_uuid, use_register=False,
        phase=EventPhase.COMPLETION, object_uuid=identity, before=obj, after=after), context=PASSIVE_EVENT_REPLAY)
    states = check(start, (
        sensory(start.observer_uuid, visible_cells_removed=[(1, 0, 0)]), changed,
        sensory(start.observer_uuid, visible_cells_added=[(2, 0, 0)]),
        sensory(start.observer_uuid, visible_cells_added=[(1, 0, 0)]),
    ))
    assert views(states[0], identity) == {WEST.face: WEST.appearance, EAST.face: EAST.appearance}
    assert views(states[2], identity) == {WEST.face: WEST.appearance, EAST.face: EAST.appearance}   # out of sight
    assert views(states[3], identity) == {painted.face: painted.appearance}
    assert views(states[4], identity) == {painted.face: painted.appearance}


def test_finished_camouflage_shows_every_fake_face_and_hides_the_real_design_until_opened():
    fake_west = FaceAppearance(face=CardinalDirection.WEST, appearance=SurfaceAppearance(
        appearance_key="authored.wall_lining.gray_marble"))
    fake_east = FaceAppearance(face=CardinalDirection.EAST, appearance=SurfaceAppearance(
        appearance_key="authored.wall_lining.green_wallpaper"))
    obj = wall(item_id="environment.door.secret_stone", name="Secret stone door", is_open=False, wall_base="redwood",
        camouflage_holder=uuid4(), camouflage=Camouflage(item_id="environment.wall.fantasy_a1", name="Wall",
            map_char="W", wall_base="gray-stone", face_appearances=(fake_east, fake_west)))
    start = initial((obj,), ((1, 0, 0),), {})
    _, public = begin_projection(SessionProjection(), start)
    encoded = PUBLIC.dump_json(public)
    assert b"secret_stone" not in encoded and b"redwood" not in encoded
    assert reduce_initialization(PUBLIC.validate_json(encoded)).objects[obj.item.item_uuid].item.wall_base == "gray-stone"
    for hidden in (EAST, WEST):
        assert hidden.appearance.appearance_key.encode() not in encoded
    assert fake_east.appearance.appearance_key.encode() in encoded
    identity = obj.item.item_uuid
    opened = obj.model_copy(update={"item": obj.item.model_copy(update={"is_open": True})})
    changed = WorldModifiedEvent.model_validate(dict(source_entity_uuid=start.observer_uuid, use_register=False,
        phase=EventPhase.COMPLETION, object_uuid=identity, before=obj, after=opened), context=PASSIVE_EVENT_REPLAY)
    before, after = check(start, (changed,))
    assert views(before, identity) == {fake_west.face: fake_west.appearance, fake_east.face: fake_east.appearance}
    assert views(after, identity) == {WEST.face: WEST.appearance, EAST.face: EAST.appearance}
    assert after.objects[identity].item.item_id == "environment.door.secret_stone"
    assert before.objects[identity].item.wall_base == "gray-stone"
    assert after.objects[identity].item.wall_base == "redwood"


def test_objective_log_and_seat_replay_both_keep_every_face():
    obj = wall(wall_base="pale-stone")
    start = initial((obj,), ((1, 0, 0),), {})
    world = start.admitted[0][1]
    decoded = LOG_RECORD.validate_json(encode_log_record(event_batch(world))).versions[0].event
    assert isinstance(decoded, WorldInitializedEvent)
    assert decoded.objects[0].item.face_appearances == (EAST, WEST)
    assert decoded.objects[0].item.wall_base == "pale-stone"
    assert views(check(start, ())[0], obj.item.item_uuid) == {WEST.face: WEST.appearance, EAST.face: EAST.appearance}


def test_ordinary_objects_keep_the_empty_appearance_field_off_the_wire():
    obj = wall(face_appearances=())
    _, public = begin_projection(SessionProjection(), initial((obj,), ((1, 0, 0),), {}))
    assert b"face_appearances" not in PUBLIC.dump_json(public)
    assert b"wall_base" not in PUBLIC.dump_json(public)


@pytest.mark.parametrize("replacement", ("none", None, "pale-stone"))
def test_base_replacement_is_observed_owner_data_and_survives_cold_replay(replacement):
    obj = wall(wall_base="redwood")
    identity = obj.item.item_uuid
    start = initial((obj,), ((1, 0, 0),), {})
    after = obj.model_copy(update={"item": obj.item.model_copy(update={"wall_base": replacement})})
    changed = WorldModifiedEvent.model_validate(dict(source_entity_uuid=start.observer_uuid, use_register=False,
        phase=EventPhase.COMPLETION, object_uuid=identity, before=obj, after=after), context=PASSIVE_EVENT_REPLAY)
    visible = check(start, (changed,))
    assert visible[0].objects[identity].item.wall_base == "redwood"
    assert visible[1].objects[identity].item.wall_base == replacement
    hidden = check(start, (sensory(start.observer_uuid, visible_cells_removed=[(1, 0, 0)]), changed,
        sensory(start.observer_uuid, visible_cells_added=[(1, 0, 0)])))
    assert [state.objects[identity].item.wall_base for state in hidden] == ["redwood"] * 3 + [replacement]


def elevated_wall_start(*, direction=CardinalDirection.EAST, opposite_height=None,
                        visible=True, **item_values):
    """Recorded upper storey with a visible owning floor and optional far support."""
    owner = (1, 0, 6)
    dx, dy = CARDINAL_DELTAS[direction]
    beyond = (owner[0] + dx, owner[1] + dy, 6)
    inner = WEST.model_copy(update={"face": OPPOSITE_DIRECTION[direction]})
    outer = EAST.model_copy(update={"face": direction})
    obj = wall(**{"face_appearances": (inner, outer), **item_values})
    placement = WorldObjectPlacement.model_validate({**obj.placement.model_dump(),
        "position": owner, "covered_supports": (), "boundary_direction": direction,
        "base_height_steps": 6, "top_height_steps": 8})
    obj = obj.model_copy(update={"placement": placement})
    start = initial((obj,), (owner,) if visible else (), {})
    world, sense = (event for _, event in start.admitted)
    template = world.tiles[1]
    own_floor = template.model_copy(update={"position": owner,
        "tile_uuid": placement.tile_uuid, "elevation_steps": 6})
    tiles = (*world.tiles, own_floor)
    if opposite_height is not None and opposite_height != 0:
        tiles += (template.model_copy(update={"tile_uuid": uuid4(),
            "position": (*beyond[:2], opposite_height), "elevation_steps": opposite_height}),)
    world = world.model_copy(update={"tiles": tiles})
    events = ((0, world), (1, sense))
    return replace(start, admitted=events, world_interval=WorldInterval(events=events),
        objective_rows=tuple(objective(index, event) for index, event in events)), obj, beyond


@pytest.mark.parametrize("direction", tuple(CardinalDirection))
@pytest.mark.parametrize("opposite_height", (None, 4, 6, 8))
def test_upper_wall_publishes_every_face_whatever_the_far_support(direction, opposite_height):
    start, obj, beyond = elevated_wall_start(direction=direction, opposite_height=opposite_height)
    _, public = begin_projection(SessionProjection(), start)
    wire = PUBLIC.dump_json(public)
    state = reduce_initialization(PUBLIC.validate_json(wire))
    assert views(state, obj.item.item_uuid) == {row.face: row.appearance for row in obj.item.face_appearances}
    # Air is not published as an extra tile or invented support.
    assert beyond not in state.tiles
    assert check(start, ())[0] == state


def test_air_edge_wall_stays_hidden_without_visible_own_support():
    start, obj, _ = elevated_wall_start(visible=False)
    _, public = begin_projection(SessionProjection(), start)
    wire = PUBLIC.dump_json(public)
    assert obj.item.item_uuid not in reduce_initialization(PUBLIC.validate_json(wire)).objects
    assert EAST.appearance.appearance_key.encode() not in wire
    assert WEST.appearance.appearance_key.encode() not in wire


def test_air_edge_camouflage_discloses_only_the_two_fake_faces():
    fake = (EAST.model_copy(update={"appearance": SurfaceAppearance(
        appearance_key="authored.wall_lining.gray_marble")}),
        WEST.model_copy(update={"appearance": SurfaceAppearance(
            appearance_key="authored.wall_lining.green_wallpaper")}))
    start, obj, _ = elevated_wall_start(item_id="environment.door.secret_stone",
        camouflage_holder=uuid4(), camouflage=Camouflage(item_id="environment.wall.fantasy_a1",
            name="Wall", map_char="W", face_appearances=fake))
    _, public = begin_projection(SessionProjection(), start)
    wire = PUBLIC.dump_json(public)
    assert views(reduce_initialization(PUBLIC.validate_json(wire)), obj.item.item_uuid) == {
        row.face: row.appearance for row in fake}
    for hidden in (b"secret_stone", EAST.appearance.appearance_key.encode(), WEST.appearance.appearance_key.encode()):
        assert hidden not in wire


def test_a_repaint_of_the_far_face_reaches_the_seat_at_once_whatever_the_far_support():
    start, obj, beyond = elevated_wall_start(opposite_height=6)
    identity = obj.item.item_uuid
    world = start.admitted[0][1]
    far = next(tile for tile in world.tiles if tile.position == beyond)

    def change(**values):
        return WorldModifiedEvent.model_validate(dict(source_entity_uuid=start.observer_uuid,
            use_register=False, phase=EventPhase.COMPLETION, **values), context=PASSIVE_EVENT_REPLAY)

    remove = change(tile_position=beyond, before=far, after=None)
    restore = change(tile_position=beyond, before=None, after=far)
    painted = EAST.model_copy(update={"appearance": SurfaceAppearance(
        appearance_key="authored.wall_lining.gray_painted_stone")})
    after = obj.model_copy(update={"item": obj.item.model_copy(update={"face_appearances": (WEST, painted)})})
    repaint = change(object_uuid=identity, before=obj, after=after)
    states = check(start, (remove, restore, repaint,
        sensory(start.observer_uuid, visible_cells_added=[beyond])))
    for state in states[:3]:
        assert views(state, identity) == {WEST.face: WEST.appearance, EAST.face: EAST.appearance}
    for state in states[3:]:
        assert views(state, identity) == {WEST.face: WEST.appearance, painted.face: painted.appearance}


def test_air_edge_unseen_repaint_is_sent_on_reentry_and_clearing_removes_old_finish():
    start, obj, _ = elevated_wall_start()
    identity = obj.item.item_uuid
    painted = EAST.model_copy(update={"appearance": SurfaceAppearance(
        appearance_key="authored.wall_lining.gray_painted_stone")})
    after = obj.model_copy(update={"item": obj.item.model_copy(update={"face_appearances": (WEST, painted)})})
    changed = WorldModifiedEvent.model_validate(dict(source_entity_uuid=start.observer_uuid, use_register=False,
        phase=EventPhase.COMPLETION, object_uuid=identity, before=obj, after=after), context=PASSIVE_EVENT_REPLAY)
    cleared = after.model_copy(update={"item": after.item.model_copy(update={"face_appearances": (WEST,)})})
    clear = WorldModifiedEvent.model_validate(dict(source_entity_uuid=start.observer_uuid, use_register=False,
        phase=EventPhase.COMPLETION, object_uuid=identity, before=after, after=cleared), context=PASSIVE_EVENT_REPLAY)
    states = check(start, (sensory(start.observer_uuid, visible_cells_removed=[obj.placement.position]),
        changed, sensory(start.observer_uuid, visible_cells_added=[obj.placement.position]), clear))
    assert views(states[2], identity) == {WEST.face: WEST.appearance, EAST.face: EAST.appearance}
    assert views(states[3], identity) == {WEST.face: WEST.appearance, painted.face: painted.appearance}
    assert views(states[4], identity) == {WEST.face: WEST.appearance}


@pytest.mark.parametrize(("visible", "published"), ((((8, 0, 0),), True), (((7, 0, 0),), False)))
def test_a_rim_face_over_the_void_arrives_with_the_top_tile_it_hangs_from(visible, published):
    # A face hanging from the map's last floor down to the base over a column with no support: no floor beside it
    # can show it, so the top tile it is anchored on does, with its outer face observed.
    obj = wall()
    placement = WorldObjectPlacement.model_validate({**obj.placement.model_dump(), "position": (8, 0, 0),
        "covered_supports": (), "boundary_direction": CardinalDirection.EAST, "base_height_steps": -2,
        "top_height_steps": 0})
    obj = obj.model_copy(update={"placement": placement})
    assert placement.hangs_off_its_storey
    start = initial((obj,), visible, {})
    _, public = begin_projection(SessionProjection(), start)
    state = reduce_initialization(PUBLIC.validate_json(PUBLIC.dump_json(public)))
    assert (obj.item.item_uuid in state.objects) is published
