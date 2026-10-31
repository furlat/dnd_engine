"""Passive finish and dressing values on independently observed object faces."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from dnd.types.materials import SurfaceAppearance
from dnd.types.world import CardinalDirection


# Optional trim belongs to the boundary owner, independent of either face.
WallBase = Literal["none", "dark-timber", "redwood", "gray-stone", "pale-stone"]


class FaceAppearance(BaseModel):
    """The authored appearance of one cardinal face, clipped to that face."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    face: CardinalDirection
    appearance: SurfaceAppearance


def _unique_faces(rows: tuple[FaceAppearance, ...]) -> tuple[FaceAppearance, ...]:
    if len({row.face for row in rows}) != len(rows):
        raise ValueError("An object has at most one appearance per face")
    return tuple(sorted(rows, key=lambda row: row.face.value))


FaceAppearances = Annotated[tuple[FaceAppearance, ...], AfterValidator(_unique_faces)]
