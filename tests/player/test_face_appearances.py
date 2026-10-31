"""Only observed wall designs reach a seat; cold recording preserves both sides."""

from uuid import uuid4

from pydantic import TypeAdapter
import pytest

from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.concealment_types import Camouflage
from dnd.core.events import EventPhase, WorldInitializedEvent, WorldModifiedEvent
from dnd.player.facts import PlayerInitialization
from dnd.player.game_log import LOG_RECORD, encode_log_record
from dnd.player.projection import SessionProjection, begin_projection
from dnd.player.reduction import reduce_initialization
from dnd.types.materials import Material, SurfaceAppearance, SurfaceDecoration
from dnd.types.surface_appearance import FaceAppearance
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import BoundaryStructure, BoundaryStructureKind
from tests.player.test_game_log_encoding import event_batch
from tests.player.test_projection_local_world import check, initial, item, placed, sensory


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


@pytest.mark.parametrize(("visible", "shown", "hidden"), (
    (((1, 0, 0),), WEST, EAST), (((2, 0, 0),), EAST, WEST),
))
def test_opposite_observers_receive_only_their_wall_face_even_in_first_static_packet(visible, shown, hidden):
    obj = wall()
    start = initial((obj,), visible, {})
    _, public = begin_projection(SessionProjection(), start)
    encoded = PUBLIC.dump_json(public)
    restored = PUBLIC.validate_json(encoded)
    state = reduce_initialization(restored)
    assert views(state, obj.item.item_uuid) == {shown.face: shown.appearance}
    assert shown.appearance.appearance_key.encode() in encoded
    assert hidden.appearance.appearance_key.encode() not in encoded
    for decoration in hidden.appearance.decorations:
        assert decoration.appearance_key.encode() not in encoded
    # A new seat reconstructed from the same recording receives the same permitted facts.
    assert check(start, ())[0] == state


def test_unseen_face_memory_survives_until_that_face_is_observed_again():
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
    assert views(states[0], identity) == {WEST.face: WEST.appearance}
    assert views(states[2], identity) == {WEST.face: WEST.appearance}
    assert views(states[3], identity) == {WEST.face: WEST.appearance, painted.face: painted.appearance}
    assert views(states[4], identity) == {painted.face: painted.appearance}


def test_finished_camouflage_hides_real_design_and_unobserved_fake_side_until_opened():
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
    for hidden in (fake_east, EAST, WEST):
        assert hidden.appearance.appearance_key.encode() not in encoded
    identity = obj.item.item_uuid
    opened = obj.model_copy(update={"item": obj.item.model_copy(update={"is_open": True})})
    changed = WorldModifiedEvent.model_validate(dict(source_entity_uuid=start.observer_uuid, use_register=False,
        phase=EventPhase.COMPLETION, object_uuid=identity, before=obj, after=opened), context=PASSIVE_EVENT_REPLAY)
    before, after = check(start, (changed,))
    assert views(before, identity) == {fake_west.face: fake_west.appearance}
    assert views(after, identity) == {WEST.face: WEST.appearance}
    assert after.objects[identity].item.item_id == "environment.door.secret_stone"
    assert before.objects[identity].item.wall_base == "gray-stone"
    assert after.objects[identity].item.wall_base == "redwood"


def test_objective_log_keeps_both_faces_while_the_seat_replay_filters_them():
    obj = wall(wall_base="pale-stone")
    start = initial((obj,), ((1, 0, 0),), {})
    world = start.admitted[0][1]
    decoded = LOG_RECORD.validate_json(encode_log_record(event_batch(world))).versions[0].event
    assert isinstance(decoded, WorldInitializedEvent)
    assert decoded.objects[0].item.face_appearances == (EAST, WEST)
    assert decoded.objects[0].item.wall_base == "pale-stone"
    assert views(check(start, ())[0], obj.item.item_uuid) == {WEST.face: WEST.appearance}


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
