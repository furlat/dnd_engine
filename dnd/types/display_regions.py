"""Authored display regions: the buildings, storeys and rooms a map's author grouped while building it.

Layout metadata for the client's floor selection and room cuts; no gameplay rule reads a region. A region
references what already exists instead of copying it: supports and roof slabs by exact XYZ (a storey is a local
grouping, not every tile at one global Z), objects by uuid, connectors by authored id. One member may be listed
by several regions (a wall between two rooms, a stair between two storeys): that is partial membership. An
outdoor support belongs to no region. A door opening or a wall breaking edits the member, never the region.
"""
from collections.abc import Iterable
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from dnd.types.position import WorldPosition

DisplayRegionKind = Literal['building', 'storey', 'room']
# The kind of region each kind may sit in: a building stands alone, a storey in a building, a room in either.
PARENT_KINDS: dict[str, tuple[str, ...]] = {'building': (), 'storey': ('building',), 'room': ('storey', 'building')}


class DisplayRegion(BaseModel):
    """One authored group. cells are its footprint supports; roof_cells the roof slabs (or flat roof terrace)
    covering it; openings the stairwell and hatch cells left open in its floors or roof; members its boundary and
    cover objects (walls, doors, window frames and inserts, fences, stair and bridge bodies); connectors the
    authored ids of the stairs reaching it. Heights are native five-foot steps."""

    # A cavern's roof cells are the ground over it, and its members include its rock faces. (A comment, not the
    # docstring: the docstring is the published schema's description, part of protocol 33's digest.)

    model_config = ConfigDict(extra='forbid', frozen=True)

    region_id: str = Field(min_length=1)
    kind: DisplayRegionKind
    parent_id: str | None = None
    cells: tuple[WorldPosition, ...] = ()
    base_height_steps: StrictInt
    top_height_steps: StrictInt
    members: tuple[UUID, ...] = ()
    roof_cells: tuple[WorldPosition, ...] = ()
    openings: tuple[WorldPosition, ...] = ()
    connectors: tuple[str, ...] = ()

    @field_validator('cells', 'roof_cells', 'openings', 'members', 'connectors')
    @classmethod
    def canonical_rows(cls, value):
        if len(value) != len(set(value)):
            raise ValueError('Region references must be unique')
        return tuple(sorted(value))

    @model_validator(mode='after')
    def check_extent(self):
        if not self.cells and not self.roof_cells:
            raise ValueError(f'Region {self.region_id} has neither supports nor roof')
        if self.top_height_steps <= self.base_height_steps:
            raise ValueError(f'Region {self.region_id} needs a positive vertical extent')
        if (self.parent_id is None) != (self.kind == 'building'):
            raise ValueError(f'A building has no parent; a {self.kind} needs one')
        return self


def checked_regions(regions: Iterable[DisplayRegion]) -> tuple[DisplayRegion, ...]:
    """One map's regions, refused unless every id is unique and every parent is an existing region of a kind
    that may hold it (PARENT_KINDS)."""
    rows = tuple(regions)
    kinds: dict[str, str] = {}
    for region in rows:
        if region.region_id in kinds:
            raise ValueError(f'Duplicate display region id: {region.region_id}')
        kinds[region.region_id] = region.kind
    for region in rows:
        if region.parent_id is None:
            continue
        if region.parent_id not in kinds:
            raise ValueError(f'Region {region.region_id} names a missing parent {region.parent_id}')
        if kinds[region.parent_id] not in PARENT_KINDS[region.kind]:
            raise ValueError(f'A {region.kind} cannot sit in a {kinds[region.parent_id]} ({region.region_id})')
    return rows
