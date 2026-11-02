"""Authored roof layout shared by its ordinary eave-level Tile surfaces."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from dnd.types.world import CardinalDirection


class RoofFeature(BaseModel):
    """An authored roof feature the client composes: a chimney or a dormer on one covered cell, facing a side."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["chimney", "dormer"]
    cell: tuple[StrictInt, StrictInt]
    side: CardinalDirection


class RoofDefinition(BaseModel):
    """Composition data, not an independent physical owner.

    Actual Tile presence remains authoritative after edits. Coordinates are
    world XY cells; heights use native five-foot steps. Material belongs to the
    containing TileSurface. Ridge direction is visual, never a movement slope.
    The covering (the roof kit's look), the gable finish and the features are
    authoring choices for the client's composition; absent, the client falls
    back to the material.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    footprint: tuple[tuple[StrictInt, StrictInt], ...] = Field(min_length=1)
    eave_z: StrictInt
    openings: tuple[tuple[StrictInt, StrictInt], ...] = ()
    form: Literal["flat", "gable", "hip"] = "flat"
    ridge_axis: Literal["x", "y"] | None = None
    covering: Literal["thatch", "clay", "slate", "plank", "shingle"] | None = Field(
        default=None, exclude_if=lambda value: value is None)
    gable_finish: Literal["timber", "lining"] | None = Field(default=None, exclude_if=lambda value: value is None)
    features: tuple[RoofFeature, ...] = Field(default=(), exclude_if=lambda rows: not rows)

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
        covered = set(self.footprint) - set(self.openings)
        if any(feature.cell not in covered for feature in self.features):
            raise ValueError("A roof feature stands on a covered footprint cell")
        # The client composes one roof per edge-connected footprint; a gable spans a rectangle.
        cells, reached, pending = set(self.footprint), {self.footprint[0]}, [self.footprint[0]]
        while pending:
            x, y = pending.pop()
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if near in cells and near not in reached:
                    reached.add(near)
                    pending.append(near)
        if reached != cells:
            raise ValueError("A roof footprint connects along cell edges; cells meeting at a corner are two roofs")
        xs, ys = {x for x, _ in cells}, {y for _, y in cells}
        if self.form == "gable" and len(cells) != (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1):
            raise ValueError("A gable roof covers a rectangle; a joined footprint takes a hip roof")
        return self
