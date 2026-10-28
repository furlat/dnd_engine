"""Finite native context for fear of a residue and its paid entry retreat."""

from dnd.types.position import WorldPosition

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ResidueFearOrigin(BaseModel):
    """The actual tile condition and entry direction that frightened an actor."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tile_uuid: UUID
    condition_uuid: UUID
    residue_id: str
    position: WorldPosition
    retreat_position: WorldPosition | None
    entry_event_uuid: UUID


class PaidEntryRetreat(BaseModel):
    """An applied condition's request to stop entry and attempt ordinary movement."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    destination: WorldPosition | None
