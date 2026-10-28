"""Passive physical source geometry shared by retained ground materials."""

from dnd.types.position import WorldPosition

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MaterialDepositSource(BaseModel):
    """One discharge's original frame; current owners retain actual coverage."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    deposit_uuid: UUID
    origin: WorldPosition
    radius_cells: int = Field(ge=0)
