"""Passive native facts for a body release and persistent tile residue."""

from dnd.types.position import WorldPosition

from dataclasses import dataclass, field
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from dnd.types.world import CardinalDirection, OccupancyLayer
from dnd.types.material_deposits import MaterialDepositSource
from dnd.core.creature_types import DamageType


class ResidueEllipse(BaseModel):
    """An oriented world-space ellipse; tile ownership clips its original basis."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    center: tuple[float, float]
    radius_x: float = Field(gt=0)
    radius_y: float = Field(gt=0)
    angle: float = 0  # Radians, measured from world +X.


class ResidueContribution(BaseModel):
    """Current deposited shape in owning-tile coordinates, without injury history."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ellipses: tuple[ResidueEllipse, ...]
    amount: int = Field(default=1, ge=1)
    deposit_source: MaterialDepositSource | None = None


class BodyReleaseRegion(BaseModel):
    """One common world ellipse and its actual receiving floor pieces (their Z is the release's floor)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ellipse: ResidueEllipse
    positions: tuple[WorldPosition, ...]


class BodyReleaseResult(BaseModel):
    """One injury's release, with an optional actual residue destination."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    release_id: str
    position: WorldPosition
    occupancy_layer: OccupancyLayer
    deposited_position: WorldPosition | None = None
    pattern: Literal["piercing", "slashing", "blunt"] | None = None
    critical_hit: bool = False
    regions: tuple[BodyReleaseRegion, ...] = ()
    primary_damage_type: DamageType | None = None
    secondary_damage_type: DamageType | None = None


class TileResidueState(BaseModel):
    """Observable membership of one persistent residue on its owning tile."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    condition_uuid: UUID
    residue_id: str
    description: str
    amount: int = Field(default=1, ge=1)
    max_amount: int = Field(default=1, ge=1)
    contributions: tuple[ResidueContribution, ...] = ()


@dataclass(slots=True)
class ResidueFieldState:
    """The map's one residue condition for one material (plan §5.9, D15).

    Per-cell after-values live on the tiles; the field records which cells hold
    the material and the one entry handler covering its hazardous cells.
    """

    uuid: UUID
    residue_id: str
    cells: set[WorldPosition] = field(default_factory=set)
    entry_handler_uuid: UUID | None = None


class ObjectResidueState(BaseModel):
    """One inert residue on the contacted world-facing sides of an object."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    condition_uuid: UUID
    residue_id: str
    description: str
    faces: tuple[CardinalDirection, ...]
