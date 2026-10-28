"""Selected passive wall designs, independent of structural materials.

Geometry roles (straight, reveal, corner and terminal) are renderer composition.
Painted designs and different motifs remain distinct authoring choices. Dressing
is clipped to its selected face; it neither installs an effect nor changes the
wall's dimensions, blocking, health or material.
"""

from collections.abc import Collection
from types import MappingProxyType

from dnd.items.visual_variants import ItemVisualVariantParameters, checked_item_variant
from dnd.types.materials import SurfaceAppearance


WALL_LININGS = MappingProxyType({
    f"triskelion.wall_lining.{family}": SurfaceAppearance(appearance_key=f"triskelion.wall_lining.{family}")
    for family in (
        "black_red_marble", "blue_green_vertical_stripes", "blue_white_diamonds", "blue_white_stripes",
        "carved_crying_face", "carved_laughing_face", "carved_scowling_face", "clean_white_ceramic",
        "damp_dressed_stone", "dark_wood_panelling", "gray_marble", "gray_marble_v2", "gray_painted_stone",
        "green_wallpaper", "lemon_plaster", "ochre_plaster", "pink_blue_stripe_decor", "red_wallpaper",
        "red_wood_panelling", "painted_red_wood_panelling", "white_plaster",
        "black_triskelion_shield_frieze", "grapevine_frieze", "oak_leaf_frieze", "sailing_ship_frieze",
    )
})

# Friezes can sit above an independently chosen lining on the same face.
WALL_FRIEZES = frozenset(f"triskelion.wall_lining.{family}" for family in (
    "black_triskelion_shield_frieze", "grapevine_frieze", "oak_leaf_frieze", "sailing_ship_frieze"))

WALL_DRESSINGS = frozenset(f"triskelion.wall_dressing.{design}" for design in (
    "old_corner_web", "charcoal_figures", "charcoal_horned_beast", "charcoal_shelter", "charcoal_tallies",
    "charcoal_span", "damp_local_a", "damp_local_b", "damp_local_c", "damp_local_d", "damp_span",
    "former_painting_back", "former_painting_front", "ochre_grime_lower_band", "ochre_grime_streak_and_band",
    "ochre_grime_upper_left", "ochre_grime_upper_right", "ochre_grime_span", "soot_low_fire_front",
    "soot_upper_plume", "soot_side_scorch", "soot_span", "soot_broken_smoke", "old_silk_heavy_two_fans",
    "old_silk_light_one_fan", "white_blood_double_impact", "white_blood_high_impact", "white_blood_low_impact",
    "white_blood_offset_splatter", "white_blood_span", "heavy_cobweb",
    "corner_cobweb", "bloody_handprint_palm", "bloody_handprint_drag",
))

# This elevated silk was fitted to this exact straight source and lining. The
# corner cobweb and handprints are passive face selections on any authored wall.
FITTED_WALL_DRESSINGS = MappingProxyType({
    "triskelion.wall_dressing.heavy_cobweb": (
        "environment.wall.fantasy_f8", "triskelion.wall_lining.painted_red_wood_panelling"),
})


def checked_boundary_variant(item_id: str, admitted: Collection[str],
                             variant: ItemVisualVariantParameters | None) -> ItemVisualVariantParameters:
    """Check selected authored designs before constructing a boundary owner."""
    selected = checked_item_variant(item_id, admitted, variant, faces=True)
    for row in selected.face_appearances:
        appearance = row.appearance
        if appearance.appearance_key is not None and appearance.appearance_key not in WALL_LININGS:
            raise ValueError(f"Unknown wall lining {appearance.appearance_key!r}")
        for decoration in appearance.decorations:
            if decoration.appearance_key not in WALL_DRESSINGS and decoration.appearance_key not in WALL_FRIEZES:
                raise ValueError(f"Unknown wall dressing {decoration.appearance_key!r}")
            fitted = FITTED_WALL_DRESSINGS.get(decoration.appearance_key)
            if fitted is not None and (item_id, appearance.appearance_key) != fitted:
                raise ValueError("This wall dressing requires its exact authored wall and lining")
    return selected
