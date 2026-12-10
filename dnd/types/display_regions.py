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

from dnd.types.atmosphere import WorldAtmosphereState
from dnd.types.position import WorldPosition

DisplayRegionKind = Literal[
    'building', 'storey', 'room', 'area', 'district', 'courtyard', 'plaza', 'dungeon', 'secret',
]
EnvironmentKind = Literal['outdoor', 'covered_open', 'indoor', 'underground']
AreaSourceMode = Literal['auto', 'manual']

# The kind of region each kind may sit in: a building stands alone (`()` -> root-only in opus Site),
# a storey in a building/dungeon, a room in a storey/building/dungeon, and general areas may stand alone or nest.
PARENT_KINDS: dict[str, tuple[str, ...]] = {
    'building': (),
    'storey': ('building', 'dungeon', 'district', 'area'),
    'room': ('storey', 'building', 'dungeon', 'district', 'area'),
    'area': ('district', 'area'),
    'district': ('district', 'area'),
    'courtyard': ('district', 'building', 'area'),
    'plaza': ('district', 'area'),
    'dungeon': ('district', 'building', 'area'),
    'secret': ('storey', 'building', 'dungeon', 'room', 'district', 'area'),
}


def _unset(value: object) -> bool:
    return value is None


def _no_rows(value: tuple) -> bool:
    return not value


def _is_auto(value: str) -> bool:
    return value == 'auto'


class DisplayRegion(BaseModel):
    """One authored group or named area. cells are its footprint supports; roof_cells the roof slabs (or flat roof
    terrace) covering it; openings the stairwell and hatch cells left open in its floors or roof; members its boundary
    and cover objects (walls, doors, window frames and inserts, fences, stair and bridge bodies); connectors the
    authored ids of the stairs reaching it. Heights are native five-foot steps."""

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
    name: str | None = Field(default=None, exclude_if=_unset)
    environment_kind: EnvironmentKind | None = Field(default=None, exclude_if=_unset)
    acoustic_preset: str | None = Field(default=None, exclude_if=_unset)
    ambience_cue: str | None = Field(default=None, exclude_if=_unset)
    atmosphere_override: WorldAtmosphereState | None = Field(default=None, exclude_if=_unset)
    description_id: str | None = Field(default=None, exclude_if=_unset)
    source_mode: AreaSourceMode = Field(default='auto', exclude_if=_is_auto)
    tags: tuple[str, ...] = Field(default=(), exclude_if=_no_rows)

    @field_validator('cells', 'roof_cells', 'openings', 'members', 'connectors', 'tags')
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
        if self.kind == 'storey' and self.parent_id is None:
            raise ValueError(f'A {self.kind} needs a parent')
        return self


AreaDefinition = DisplayRegion


def index_areas_by_cell(regions: Iterable[DisplayRegion]) -> dict[WorldPosition, tuple[str, ...]]:
    """Build a deterministic cell -> sorted unique region_id tuple lookup across all regions."""
    by_cell: dict[WorldPosition, list[str]] = {}
    for region in regions:
        for cell in region.cells:
            by_cell.setdefault(cell, []).append(region.region_id)
    return {cell: tuple(sorted(dict.fromkeys(ids))) for cell, ids in by_cell.items()}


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
