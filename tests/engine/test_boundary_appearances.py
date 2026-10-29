"""Authored designs reach real items without changing their physical behavior."""

from uuid import uuid4

import pytest

from dnd.content.items.authored_item_builders import build_authored_item
from dnd.content.items.environment_item_builders import build_secret_door
from dnd.content.items.wall_appearances import WALL_LININGS
from dnd.content.items.window_builders import place_window
from dnd.core.creature_types import DamageType
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity, ItemPresentationState
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import SurfaceAppearance, SurfaceDecoration
from dnd.types.surface_appearance import FaceAppearance
from dnd.types.world import CardinalDirection
from tests.engine.test_triskelion_hazards_and_traps import act, arena, creature

__all__ = ["arena"]


def faces():
    return (
        FaceAppearance(face=CardinalDirection.EAST,
            appearance=SurfaceAppearance(appearance_key="triskelion.wall_lining.red_wallpaper")),
        FaceAppearance(face=CardinalDirection.WEST,
            appearance=SurfaceAppearance(appearance_key="triskelion.wall_lining.white_plaster", decorations=(
                SurfaceDecoration(appearance_key="triskelion.wall_dressing.white_blood_high_impact",
                    anchor_offset=(0.2, 0.7)),))),
    )


@pytest.mark.parametrize(("item_id", "design"), (
    ("environment.furniture.couch", "dark_green"),
    ("environment.furniture.mounted_antlers", "deer_head"),
    ("environment.door.alcove_curtain", "concealed_green_bulging"),
    ("environment.wall.fantasy_a1", "triskelion.wall_lining.gray_marble"),
))
def test_factory_designs_preserve_the_original_body_and_survive_destruction(arena, item_id, design):
    ordinary = build_authored_item(item_id, uuid4())
    selected = build_authored_item(item_id, uuid4(), variant=ItemVisualVariantParameters(
        visual_variant_id=design, display_name="Authored design"))
    assert (selected.get_hp(), selected.armor_class, selected.get_world_placement_spec(), selected.get_boundary_structure()) == (
        ordinary.get_hp(), ordinary.armor_class, ordinary.get_world_placement_spec(), ordinary.get_boundary_structure())
    fact = selected.to_item_presentation_state()
    assert fact.name == "Authored design" and fact.visual_variant_id == design
    selected.place_on_grid((4, 3, 0), boundary_direction=(
        CardinalDirection.EAST if fact.boundary_structure is not None else None))
    selected.receive_damage(selected.get_hp(), DamageType.BLUDGEONING, selected.uuid)
    cold = ItemPresentationState.model_validate_json(selected.to_item_presentation_state().model_dump_json())
    assert cold.item_uuid == selected.uuid and cold.visual_variant_id == design
    assert cold.integrity is ItemIntegrity.DESTROYED


@pytest.mark.parametrize("item_id", (
    "environment.wall.fantasy_a1", "environment.directional_wall", "environment.directional_door",
    "environment.door.secret_stone", "environment.window.fantasy_g9.wall",
    "environment.window.fantasy_g9.insert",
))
def test_factory_faces_reach_cold_facts_without_effects_or_material_changes(arena, item_id):
    ordinary = build_authored_item(item_id, uuid4())
    selected = build_authored_item(item_id, uuid4(), variant=ItemVisualVariantParameters(face_appearances=faces()))
    fact = ItemPresentationState.model_validate_json(selected.to_item_presentation_state().model_dump_json())
    assert fact.face_appearances == faces()
    assert fact.surface_residues == () and fact.item_effects == ()
    assert (selected.get_boundary_structure(), selected.get_hp(), selected.armor_class) == (
        ordinary.get_boundary_structure(), ordinary.get_hp(), ordinary.armor_class)


def test_window_assembly_forwards_separate_parent_and_insert_appearances(arena):
    assembly = place_window("environment.window.fantasy_g9", (4, 3, 0), CardinalDirection.EAST,
        wall_variant=ItemVisualVariantParameters(face_appearances=faces()),
        insert_variant=ItemVisualVariantParameters(display_name="Shutter beside the painted wall"))
    assert assembly.wall.to_item_presentation_state().face_appearances == faces()
    assert assembly.insert is not None
    assert assembly.insert.name == "Shutter beside the painted wall"
    assert assembly.insert.to_item_presentation_state().face_appearances == ()
    assert assembly.insert.supported_by_uuid == assembly.wall.uuid
    assembly.wall.receive_damage(assembly.wall.get_hp(), DamageType.BLUDGEONING, assembly.wall.uuid)
    assert assembly.wall.to_item_presentation_state().face_appearances == faces()


def test_unknown_or_inapplicable_designs_are_rejected_by_the_real_factory(arena):
    with pytest.raises(ValueError, match="no visual variant"):
        build_authored_item("environment.furniture.mounted_antlers", uuid4(),
            variant=ItemVisualVariantParameters(visual_variant_id="invented"))
    with pytest.raises(ValueError, match="does not admit"):
        build_authored_item("weapon.longsword", uuid4(), variant=ItemVisualVariantParameters(display_name="Renamed"))
    with pytest.raises(ValueError, match="boundary faces"):
        build_authored_item("environment.furniture.couch", uuid4(),
            variant=ItemVisualVariantParameters(face_appearances=faces()))
    with pytest.raises(ValueError, match="Unknown wall lining"):
        build_authored_item("environment.wall.fantasy_a1", uuid4(), variant=ItemVisualVariantParameters(
            face_appearances=(FaceAppearance(face=CardinalDirection.WEST,
                appearance=SurfaceAppearance(appearance_key="invented")),)))
    with pytest.raises(ValueError, match="at most one appearance"):
        ItemVisualVariantParameters(face_appearances=(faces()[0], faces()[0]))
    with pytest.raises(ValueError):
        SurfaceDecoration(appearance_key="triskelion.wall_dressing.damp_local_a", anchor_offset=(float("inf"), 0))


def test_selected_wall_designs_and_frieze_remain_independent_passive_choices(arena):
    for appearance in WALL_LININGS.values():
        wall = build_authored_item("environment.wall.fantasy_a1", uuid4(), variant=ItemVisualVariantParameters(
            face_appearances=(FaceAppearance(face=CardinalDirection.WEST, appearance=appearance.model_copy(update={
                "decorations": (SurfaceDecoration(appearance_key="triskelion.wall_lining.sailing_ship_frieze"),)})),)))
        fact = wall.to_item_presentation_state()
        assert fact.face_appearances[0].appearance.appearance_key == appearance.appearance_key
        assert fact.surface_residues == () and fact.item_effects == ()
    assert WALL_LININGS["triskelion.wall_lining.red_wood_panelling"] != WALL_LININGS[
        "triskelion.wall_lining.painted_red_wood_panelling"]


def test_finished_secret_door_keeps_its_own_and_its_camouflage_designs_separate(arena):
    door = build_secret_door(variant=ItemVisualVariantParameters(face_appearances=faces()),
        camouflage_variant=ItemVisualVariantParameters(face_appearances=(FaceAppearance(
            face=CardinalDirection.WEST, appearance=WALL_LININGS["triskelion.wall_lining.gray_marble"]),)))
    fact = door.to_item_presentation_state()
    assert fact.face_appearances == faces() and fact.camouflage is not None
    assert fact.camouflage.face_appearances[0].appearance.appearance_key == "triskelion.wall_lining.gray_marble"


def test_green_curtain_reveals_the_real_manikin_with_unchanged_passability(arena):
    curtain = build_authored_item("environment.door.alcove_curtain", uuid4(),
        variant=ItemVisualVariantParameters(visual_variant_id="concealed_green_bulging"))
    curtain.place_on_grid((3, 2, 0), boundary_direction=CardinalDirection.EAST)
    manikin = build_authored_item("environment.furniture.manikin", uuid4())
    manikin.place_on_grid((5, 2, 0))
    looker = creature("Looker", (3, 2, 0))
    assert manikin.uuid not in looker.senses.objects
    assert get_map().can_transition((3, 2, 0), (4, 2, 0))
    act(looker, "Open Door")
    looker.update_entity_senses()
    assert manikin.uuid in looker.senses.objects
    assert get_map().can_transition((3, 2, 0), (4, 2, 0))
    assert curtain.to_item_presentation_state().visual_variant_id == "concealed_green_bulging"


@pytest.mark.parametrize("item_id", ("environment.directional_door", "environment.directional_wall",
    "environment.wall.fantasy_a1", "environment.door.indoor_door_elegant"))
def test_default_boundary_keeps_its_resulting_broken_label(arena, item_id):
    item = build_authored_item(item_id, uuid4())
    item.place_on_grid((4, 3, 0), boundary_direction=CardinalDirection.EAST)
    item.receive_damage(item.get_hp(), DamageType.BLUDGEONING, item.uuid)
    state = item.to_item_presentation_state()
    assert state.integrity is ItemIntegrity.DESTROYED
    assert state.visual_item_name == state.name
