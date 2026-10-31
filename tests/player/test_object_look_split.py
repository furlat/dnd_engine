"""A floor item travels as its look (once per uuid) and its state: joining them gives the item back (world codec)."""

from dataclasses import asdict, fields
from uuid import uuid4

from dnd.core.item_types import (DoorMechanism, DoorSwing, ItemConcentrationSlot, ItemEffectPresentationState,
    ItemIntegrity, ItemRemnantState)
from dnd.core.presentation_geometry import SpherePresentationGeometry
from dnd.player.facts import FloorItem
from dnd.player.world_columns import (join_floor_item, pack_object_rows, split_floor_item, structure_id,
    unpack_object_rows)
from dnd.player.facts import ObjectColumns, ObjectLook, ObjectPlacement, ObjectRow, ObjectState, PlacementColumns
from dnd.types.physical_access import ContactPassage
from dnd.types.residues import ObjectResidueState
from dnd.types.spell_suppression import SpellSuppression
from dnd.types.materials import Material, SurfaceAppearance
from dnd.types.surface_appearance import FaceAppearance
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from dnd.types.world_placement import BoundaryStructure, BoundaryStructureKind, WorldObjectSupport


def check(item: FloorItem) -> None:
    look, state = split_floor_item(item)
    structures = ({structure_id(item.boundary_structure): item.boundary_structure}
                  if item.boundary_structure is not None else {})
    assert join_floor_item(look, state, structures) == item


def test_a_named_visual_and_a_boundary_structure_round_trip():
    door = BoundaryStructure(structure=BoundaryStructureKind.DOOR, material=Material.WOOD,
        blocked_channels=(WorldEdgeChannel.MOVEMENT,))
    item = FloorItem(item_uuid=uuid4(), item_id="item.door", name="Door", visual_item_name="Door",
        visual_variant_id=None, map_char="+", boundary_structure=door, is_open=False, is_lit=None)
    state = split_floor_item(item)[1]
    # The visual name equal to the name is left out; the structure travels by its content id.
    assert state.visual_item_name is None and state.boundary_structure == structure_id(door)
    check(item)


def test_a_plain_item_round_trips():
    check(FloorItem(item_uuid=uuid4(), item_id="item.box", name="Box", visual_item_name="box", visual_variant_id=None,
        map_char="b", boundary_structure=None, is_open=None, is_lit=None))


def test_an_item_with_every_field_set_round_trips():
    check(FloorItem(item_uuid=uuid4(), item_id="item.door", name="Door", visual_item_name="door",
        visual_variant_id="oak", wall_base="redwood", map_char="+", boundary_structure=None, is_open=True, is_lit=False,
        very_bright_radius_feet=5, bright_radius_feet=10, dim_radius_feet=20, stack_count=3, is_pickable=False,
        blocks_propagation=True, contact_passage=ContactPassage.STRUCTURAL, supported_by_uuid=uuid4(),
        is_engaged=True, surface_residues=(ObjectResidueState(condition_uuid=uuid4(), residue_id="residue.blood",
            description="Blood", faces=(CardinalDirection.NORTH,)),),
        face_appearances=(FaceAppearance(face=CardinalDirection.WEST,
            appearance=SurfaceAppearance(appearance_key="authored.wall_lining.white_plaster")),),
        current_hit_points=4, maximum_hit_points=9, concentration_capacity=1,
        door_mechanism=next(iter(DoorMechanism)),
        door_swing=next(iter(DoorSwing)), remnant_state=ItemRemnantState(door_open=True),
        integrity=ItemIntegrity.DESTROYED, destruction_outcome="splintered", construction_owner_uuid=uuid4(),
        construction_suppressions=(SpellSuppression(provider_uuid=uuid4(), positions=((1, 2, 0),)),),
        known_to_creator=True))


def test_look_and_state_cover_every_floor_item_field_once():
    look = {row.name for row in fields(ObjectLook)}
    state = {row.name for row in fields(ObjectState)}
    assert not look & state
    assert look | state == {row.name for row in fields(FloorItem)}


def test_object_rows_round_trip_through_their_columns():
    """An update's object rows travel as columns: unpacking the packed rows gives them back, for rows at their
    defaults, rows setting every field, and a mix with and without placements."""
    door = BoundaryStructure(structure=BoundaryStructureKind.DOOR, material=Material.WOOD,
        blocked_channels=(WorldEdgeChannel.MOVEMENT,))
    plain = ObjectState(name="Box", map_char="b")
    full = ObjectState(name="Door", visual_item_name="oak door", map_char="+", boundary_structure=structure_id(door),
        is_open=False, is_lit=True, very_bright_radius_feet=5, bright_radius_feet=10, dim_radius_feet=20,
        stack_count=3, is_pickable=False,
        item_effects=(ItemEffectPresentationState(effect_uuid=uuid4(), behavior_id="effect.glow"),),
        blocks_propagation=True, is_engaged=False,
        surface_residues=(ObjectResidueState(condition_uuid=uuid4(), residue_id="residue.blood", description="Blood",
            faces=(CardinalDirection.NORTH,)),),
        face_appearances=(FaceAppearance(face=CardinalDirection.WEST,
            appearance=SurfaceAppearance(appearance_key="authored.wall_lining.white_plaster")),),
        current_hit_points=0,
        concentration_slots=(ItemConcentrationSlot(slot_uuid=uuid4(), spell_name="Light"),),
        remnant_state=ItemRemnantState(door_open=True), integrity=ItemIntegrity.DESTROYED,
        destruction_outcome="splintered", construction_geometry=SpherePresentationGeometry(center=(1, 2, 0), radius_feet=5),
        construction_suppressions=(SpellSuppression(provider_uuid=uuid4(), positions=((1, 2, 0),)),))
    support = WorldObjectSupport(position=(3, 4, 0), tile_uuid=uuid4())
    placed = ObjectPlacement(position=(1, 2, 0), top_height_steps=3, boundary_direction=CardinalDirection.EAST,
        tile_uuid=uuid4(), covered_supports=(support,), occupies_bands=False, base_height_steps=1,
        orientation=CardinalDirection.SOUTH, removed_bands=((1, 2, 1),))
    defaults = asdict(plain)
    assert all(value != defaults[name] for name, value in asdict(full).items() if name not in {"name", "map_char"})
    rows = (ObjectRow(item_uuid=uuid4(), state=plain),
            ObjectRow(item_uuid=uuid4(), members=3, state=full, placement=placed,
                observed_faces=(CardinalDirection.WEST,)),
            ObjectRow(item_uuid=uuid4(), state=plain, placement=ObjectPlacement(position=(0, 0, 0), top_height_steps=2)))
    for group in (rows, rows[:1], rows[1:2], (rows[2], rows[2])):
        assert unpack_object_rows(pack_object_rows(group)) == group
    assert pack_object_rows(()) is None and unpack_object_rows(None) == ()


def test_the_columns_carry_every_object_row_field():
    """A column per `ObjectState` and `ObjectPlacement` field, plus the row's uuid, members and faces."""
    names = {row.name for row in fields(ObjectColumns)}
    assert names == {row.name for row in fields(ObjectState)} | {"item_uuids", "members", "observed_faces", "placements"}
    assert {row.name for row in fields(PlacementColumns)} == {row.name for row in fields(ObjectPlacement)} | {"rows"}
