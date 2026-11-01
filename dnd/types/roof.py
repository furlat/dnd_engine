"""Authored roof layout shared by its ordinary eave-level Tile surfaces."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator


class RoofDefinition(BaseModel):
    """Composition data, not an independent physical owner.

    Actual Tile presence remains authoritative after edits. Coordinates are
    world XY cells; heights use native five-foot steps. Material belongs to the
    containing TileSurface. Ridge direction is visual, never a movement slope.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    footprint: tuple[tuple[StrictInt, StrictInt], ...] = Field(min_length=1)
    eave_z: StrictInt
    openings: tuple[tuple[StrictInt, StrictInt], ...] = ()
    form: Literal["flat", "gable", "hip"] = "flat"
    ridge_axis: Literal["x", "y"] | None = None

    @field_validator("footprint", "openings")
    @classmethod
    def canonical_cells(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("Roof cells must be unique")
        return tuple(sorted(value))

    @model_validator(mode="after")
    def check_layout(self):
        if not set(self.openings) < set(self.footprint):
            raise ValueError("Roof openings must be within the footprint and leave at least one covered cell")
        if (self.form == "flat") != (self.ridge_axis is None):
            raise ValueError("A pitched roof requires a ridge axis; a flat roof has none")
        return self
