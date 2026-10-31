"""Dependency-neutral typed parameters for presentation-only item variants."""

from __future__ import annotations

from collections.abc import Collection

from pydantic import BaseModel, ConfigDict, Field

from dnd.types.surface_appearance import FaceAppearances, WallBase


class ItemVisualVariantParameters(BaseModel):
    """Optional authored label and renderer identity over unchanged mechanics."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    visual_variant_id: str | None = Field(default=None, min_length=1)
    wall_base: WallBase | None = None
    display_name: str | None = Field(default=None, min_length=1)
    face_appearances: FaceAppearances = Field(default=(), exclude_if=lambda rows: not rows)


def checked_item_variant(item_id: str, admitted: Collection[str],
                         variant: ItemVisualVariantParameters | None, *,
                         faces: bool = False, bases: bool = False) -> ItemVisualVariantParameters:
    """Validate a recipe's appearance before any runtime owner is constructed."""
    result = variant or ItemVisualVariantParameters()
    if result.visual_variant_id is not None and result.visual_variant_id not in admitted:
        raise ValueError(f"{item_id} has no visual variant {result.visual_variant_id!r}")
    if result.face_appearances and not faces:
        raise ValueError(f"{item_id} does not admit independently finished boundary faces")
    if result.wall_base is not None and not bases:
        raise ValueError(f"{item_id} does not admit an optional wall base")
    return result
