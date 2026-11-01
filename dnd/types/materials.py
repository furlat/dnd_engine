"""Dependency-neutral semantic Tile surface values."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from dnd.types.roof import RoofDefinition


class Material(StrEnum):
    """Authored materials used by world builders and physical content."""

    EARTH = "earth"
    SAND = "sand"
    STONE = "stone"
    WOOD = "wood"
    METAL = "metal"
    FABRIC = "fabric"
    GLASS = "glass"
    WATER = "water"
    ICE = "ice"
    VEGETATION = "vegetation"
    BONE = "bone"


class SurfaceDecoration(BaseModel):
    """A finite authored patch, clipped to this receiver's cell or wall face.

    Neighboring receivers may carry the same patch with a different local
    anchor offset. They expose disjoint fragments, not repeated whole patches.
    Rotation is counterclockwise in quarter turns around the authored contact.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    appearance_key: str = Field(min_length=1)
    anchor_offset: tuple[float, float] = (0.0, 0.0)
    quarter_turns: Literal[0, 1, 2, 3] = 0


class SurfaceAppearance(BaseModel):
    """Passive finish and permanent decoration; no collision or effect owner."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    appearance_key: str | None = Field(default=None, exclude_if=lambda value: value is None)
    quarter_turns: Literal[0, 1, 2, 3] = Field(default=0, exclude_if=lambda value: value == 0)
    decorations: tuple[SurfaceDecoration, ...] = Field(default=(), exclude_if=lambda rows: not rows)


class SurfaceLayer(BaseModel):
    """One ordered semantic layer above a Tile base material.

    Coverage is appearance only: full-cell, a centred 0.6-cell strip, or a
    full-cell covering with a 0.6-cell port at local north. The appearance's
    quarter turns orient the strip/port; neighbours determine edge decoration.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    material: Material
    coverage: Literal["full", "narrow_strip", "threshold"] = Field(
        default="full", exclude_if=lambda value: value == "full")
    description: str = ""
    appearance: SurfaceAppearance | None = Field(default=None, exclude_if=lambda value: value is None)


class TileSurface(BaseModel):
    """Immutable semantic composition of one support Tile.

    Layers are ordered above the base. Permanent decorations in the surface
    appearance are above those layers, clipped to this tile only.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    base_material: Material
    layers: tuple[SurfaceLayer, ...] = ()
    description: str = ""
    appearance: SurfaceAppearance | None = Field(default=None, exclude_if=lambda value: value is None)
    roof: RoofDefinition | None = Field(default=None, exclude_if=lambda value: value is None)


__all__ = ["Material", "SurfaceAppearance", "SurfaceDecoration", "SurfaceLayer", "TileSurface"]


def support_surface_opaque(surface: TileSurface) -> bool:
    """A supported cell may be transparent; full opaque layers close it."""
    transparent = (Material.WATER, Material.GLASS)
    return (surface.base_material not in transparent
            or any(layer.coverage == 'full' and layer.material not in transparent for layer in surface.layers))
