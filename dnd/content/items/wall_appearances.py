"""Selected passive wall designs, independent of structural materials.

Geometry roles (straight, reveal, corner and terminal) are renderer composition.
Painted designs and different motifs remain distinct authoring choices. Dressing
is clipped to its selected face; it neither installs an effect nor changes the
wall's dimensions, blocking, health or material.
"""

from collections.abc import Collection
from dataclasses import dataclass
from types import MappingProxyType

from dnd.items.visual_variants import ItemVisualVariantParameters, checked_item_variant
from dnd.types.materials import SurfaceAppearance


WALL_LININGS = MappingProxyType({
    f"authored.wall_lining.{family}": SurfaceAppearance(appearance_key=f"authored.wall_lining.{family}")
    for family in (
        "black_red_marble", "blue_green_vertical_stripes", "blue_white_diamonds", "blue_white_stripes",
        "carved_crying_face", "carved_laughing_face", "carved_scowling_face", "clean_white_ceramic",
        "damp_dressed_stone", "dark_wood_panelling", "gray_marble", "gray_marble_v2", "gray_painted_stone", "gray_painted_stone_faceted",
        "green_wallpaper", "lemon_plaster", "ochre_plaster", "pink_blue_stripe_decor", "red_wallpaper",
        "red_wood_panelling", "painted_red_wood_panelling", "white_plaster",
        "black_emblem_shield_frieze", "grapevine_frieze", "oak_leaf_frieze", "sailing_ship_frieze",
    )
})

# Friezes can sit above an independently chosen lining on the same face.
WALL_FRIEZES = frozenset(f"authored.wall_lining.{family}" for family in (
    "black_emblem_shield_frieze", "grapevine_frieze", "oak_leaf_frieze", "sailing_ship_frieze"))

@dataclass(frozen=True, slots=True)
class WallDressingProfile:
    description: str
    # New films are fitted to their receiver; old spans retain planar offsets.
    fixed_transform: bool = False


WALL_DRESSINGS = MappingProxyType({
    "authored.wall_dressing.bloody_handprint_drag": WallDressingProfile(
        "A blood handprint drawn into a dragging smear on the wall."),
    "authored.wall_dressing.bloody_handprint_palm": WallDressingProfile(
        "A localized palm-shaped blood handprint on the wall."),
    "authored.wall_dressing.charcoal_figures": WallDressingProfile(
        "Charcoal figure drawings, with the existing local/corner source roles."),
    "authored.wall_dressing.charcoal_horned_beast": WallDressingProfile(
        "A horned-beast charcoal drawing on the wall."),
    "authored.wall_dressing.charcoal_shelter": WallDressingProfile(
        "A shelter-shaped charcoal drawing on the wall."),
    "authored.wall_dressing.charcoal_span": WallDressingProfile(
        "A finite multi-cell charcoal composition using left, middle and right source fragments."),
    "authored.wall_dressing.charcoal_tallies": WallDressingProfile(
        "A charcoal tally-mark drawing on the wall."),
    "authored.wall_dressing.corner_cobweb": WallDressingProfile(
        "The existing authored corner cobweb, using its separately received wall-face fragments."),
    "authored.wall_dressing.damp_local_a": WallDressingProfile(
        "Localized damp mark A, retaining its authored local/corner profiles."),
    "authored.wall_dressing.damp_local_b": WallDressingProfile(
        "Localized damp mark B; distinct source layout, not a colour alias of A."),
    "authored.wall_dressing.damp_local_c": WallDressingProfile(
        "Localized damp mark C; retain its authored coverage and anchor."),
    "authored.wall_dressing.damp_local_d": WallDressingProfile(
        "Localized damp mark D; retain its authored coverage and anchor."),
    "authored.wall_dressing.damp_span": WallDressingProfile(
        "Finite multi-cell damp composition using left, middle and right fragments."),
    "authored.wall_dressing.former_painting_back": WallDressingProfile(
        "Former-painting back-side surface mark, using its authored face selection."),
    "authored.wall_dressing.former_painting_front": WallDressingProfile(
        "Former-painting front-side surface mark, using its distinct authored source."),
    "authored.wall_dressing.heavy_cobweb": WallDressingProfile(
        "Elevated fitted silk on the exact Fantasy F8 painted-red-wood wall/lining pair."),
    "authored.wall_dressing.ochre_grime_lower_band": WallDressingProfile(
        "Ochre grime concentrated in a lower wall band, with a matching corner profile."),
    "authored.wall_dressing.ochre_grime_span": WallDressingProfile(
        "Finite ochre-grime span using left, middle and right fragments."),
    "authored.wall_dressing.ochre_grime_streak_and_band": WallDressingProfile(
        "Ochre grime combining a downward streak with a lower band."),
    "authored.wall_dressing.ochre_grime_upper_left": WallDressingProfile(
        "An upper-left ochre grime mark in its authored face coordinates."),
    "authored.wall_dressing.ochre_grime_upper_right": WallDressingProfile(
        "An upper-right ochre grime mark in its authored face coordinates."),
    "authored.wall_dressing.old_corner_web": WallDressingProfile(
        "The existing old-corner-web wall dressing; retain its own receiver/profile mapping."),
    "authored.wall_dressing.old_silk_heavy_two_fans": WallDressingProfile(
        "Old silk with two heavier web fans."),
    "authored.wall_dressing.old_silk_light_one_fan": WallDressingProfile(
        "Old silk with one lighter web fan."),
    "authored.wall_dressing.soot_broken_smoke": WallDressingProfile(
        "A broken, discontinuous smoke-soot stain."),
    "authored.wall_dressing.soot_low_fire_front": WallDressingProfile(
        "Low fire-front soot stain, with its existing local and corner source roles."),
    "authored.wall_dressing.soot_side_scorch": WallDressingProfile(
        "A side-positioned scorch stain on the wall surface."),
    "authored.wall_dressing.soot_span": WallDressingProfile(
        "Finite soot span using left, middle and right source fragments."),
    "authored.wall_dressing.soot_upper_plume": WallDressingProfile(
        "An upper smoke-plume soot stain."),
    "authored.wall_dressing.white_blood_double_impact": WallDressingProfile(
        "Two localized blood-impact marks from the white-wall source set."),
    "authored.wall_dressing.white_blood_high_impact": WallDressingProfile(
        "High-positioned blood impact, with the matching authored corner profile."),
    "authored.wall_dressing.white_blood_low_impact": WallDressingProfile(
        "Low-positioned blood-impact wall stain."),
    "authored.wall_dressing.white_blood_offset_splatter": WallDressingProfile(
        "An offset blood-splatter wall layout."),
    "authored.wall_dressing.white_blood_span": WallDressingProfile(
        "Finite blood-splatter span using left, middle and right fragments."),
    "authored.decal.candle-soot": WallDressingProfile(
        "Local soot discolouration associated with a candle position.", fixed_transform=True),
    "authored.decal.damp-streaks": WallDressingProfile(
        "Damp streaking on the wall.", fixed_transform=True),
    "authored.decal.wall-crack": WallDressingProfile(
        "Visible surface crack mark; no structural damage effect.", fixed_transform=True),
    "authored.decal.watermark": WallDressingProfile(
        "Water-stain mark on the wall.", fixed_transform=True),
    "authored.stencil.candle-soot": WallDressingProfile(
        "Local soot discolouration associated with a candle position.", fixed_transform=True),
    "authored.stencil.chalk-ward": WallDressingProfile(
        "Worn chalk ward; pigment only, no spell behavior.", fixed_transform=True),
    "authored.stencil.claw-scores": WallDressingProfile(
        "Superficial claw scoring; not structural damage.", fixed_transform=True),
    "authored.stencil.faded-frieze": WallDressingProfile(
        "Worn decorative painted frieze remnants.", fixed_transform=True),
    "authored.stencil.ivy-climber": WallDressingProfile(
        "Surface-clinging climbing foliage.", fixed_transform=True),
    "authored.stencil.lichen-islands": WallDressingProfile(
        "Scattered crusty lichen colonies.", fixed_transform=True),
    "authored.stencil.mineral-bloom": WallDressingProfile(
        "Broken chalky salt/mineral deposits on the surface.", fixed_transform=True),
    "authored.stencil.moss-footing": WallDressingProfile(
        "Local creeping moss at the wall foot.", fixed_transform=True),
    "authored.stencil.prison-tallies": WallDressingProfile(
        "Groups of superficial scratched tallies.", fixed_transform=True),
    "authored.stencil.rain-runnels": WallDressingProfile(
        "Uneven downward weathering trails.", fixed_transform=True),
    "authored.stencil.rust-weeping": WallDressingProfile(
        "Local rust-coloured trails below a fitting.", fixed_transform=True),
    "authored.stencil.surface-web-curtain": WallDressingProfile(
        "Surface-bound web strands; not a blocking web volume.", fixed_transform=True),
    "authored.stencil.surface-web-fan": WallDressingProfile(
        "Flat web fan projected onto the receiver surface.", fixed_transform=True),
    "authored.stencil.torn-notice": WallDressingProfile(
        "Torn notice and paper remnants on the wall.", fixed_transform=True),
    "authored.wall_dressing.blood_rune": WallDressingProfile(
        "A freshly inscribed bleeding ritual rune carved across the wall panel.", fixed_transform=True),
})

# This elevated silk was fitted to this exact straight source and lining. The
# corner cobweb and handprints are passive face selections on any authored wall.
FITTED_WALL_DRESSINGS = MappingProxyType({
    "authored.wall_dressing.heavy_cobweb": (
        "environment.wall.fantasy_f8", "authored.wall_lining.painted_red_wood_panelling"),
})


def checked_boundary_variant(item_id: str, admitted: Collection[str],
                             variant: ItemVisualVariantParameters | None, *,
                             bases: bool = True) -> ItemVisualVariantParameters:
    """Check selected authored designs before constructing a boundary owner."""
    selected = checked_item_variant(item_id, admitted, variant, faces=True, bases=bases)
    for row in selected.face_appearances:
        appearance = row.appearance
        if appearance.appearance_key is not None and appearance.appearance_key not in WALL_LININGS:
            raise ValueError(f"Unknown wall lining {appearance.appearance_key!r}")
        for decoration in appearance.decorations:
            if decoration.appearance_key not in WALL_DRESSINGS and decoration.appearance_key not in WALL_FRIEZES:
                raise ValueError(f"Unknown wall dressing {decoration.appearance_key!r}")
            profile = WALL_DRESSINGS.get(decoration.appearance_key)
            if profile is not None and profile.fixed_transform and (
                    appearance.quarter_turns != 0 or decoration.anchor_offset != (0, 0) or decoration.quarter_turns != 0):
                raise ValueError(f"{decoration.appearance_key} requires zero offset and turn on its wall face")
            fitted = FITTED_WALL_DRESSINGS.get(decoration.appearance_key)
            if fitted is not None and (item_id, appearance.appearance_key) != fitted:
                raise ValueError("This wall dressing requires its exact authored wall and lining")
    return selected
