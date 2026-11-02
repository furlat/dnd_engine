"""Strict cold values for object placement and authored boundaries."""

from enum import StrEnum

from dnd.types.position import WorldPosition
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from dnd.types.materials import Material
from dnd.types.physical_access import ContactPassage
from dnd.types.world import CardinalDirection, WorldEdgeChannel


CARDINAL_DELTAS = {
    CardinalDirection.NORTH: (0, 1), CardinalDirection.SOUTH: (0, -1),
    CardinalDirection.EAST: (1, 0), CardinalDirection.WEST: (-1, 0),
}
OPPOSITE_DIRECTION = {
    CardinalDirection.NORTH: CardinalDirection.SOUTH,
    CardinalDirection.SOUTH: CardinalDirection.NORTH,
    CardinalDirection.EAST: CardinalDirection.WEST,
    CardinalDirection.WEST: CardinalDirection.EAST,
}


class WorldPlacementKind(StrEnum):
    """Whether a world object is placed at a Tile center or boundary."""

    CENTER = "center"
    BOUNDARY = "boundary"


class WorldPlacementSpec(BaseModel):
    """Provider-owned placement capability used by GridMap admission."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    kind: WorldPlacementKind
    occupies_bands: bool
    vertical_extent_steps: StrictInt = Field(ge=1)
    footprint_offsets: tuple[tuple[StrictInt, StrictInt], ...] = ((0, 0),)
    removed_local_bands: tuple[tuple[StrictInt, StrictInt, StrictInt], ...] = ()
    # A centre piece standing along one diagonal of its cell, as authored facing east: 1 rising (SW-NE), 2 falling
    # (NW-SE). It blocks the channels its item blocks across that diagonal instead of at the cell's centre.
    cell_diagonal: StrictInt | None = None

    @model_validator(mode="after")
    def validate_footprint(self) -> Self:
        if (0, 0) not in self.footprint_offsets:
            raise ValueError("footprint must include its anchor")
        if len(set(self.footprint_offsets)) != len(self.footprint_offsets):
            raise ValueError("footprint offsets must be unique")
        if len(set(self.removed_local_bands)) != len(self.removed_local_bands):
            raise ValueError("removed local bands must be unique")
        if any((x, y) not in self.footprint_offsets or not 0 <= height < self.vertical_extent_steps
               for x, y, height in self.removed_local_bands):
            raise ValueError("removed local bands must belong to the authored volume")
        if self.cell_diagonal is not None and (self.kind is not WorldPlacementKind.CENTER
                                               or self.cell_diagonal not in (1, 2)
                                               or self.footprint_offsets != ((0, 0),)):
            raise ValueError("a cell diagonal is 1 or 2, on a one-cell centre piece")
        if self.kind is WorldPlacementKind.BOUNDARY:
            offsets = sorted(y for x, y in self.footprint_offsets)
            if any(x != 0 for x, _ in self.footprint_offsets) or offsets != list(range(offsets[0], offsets[-1] + 1)):
                raise ValueError("boundary footprint must be contiguous along local Y")
        return self


class WorldObjectSupport(BaseModel):
    """One existing Tile supporting a committed object footprint."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    position: tuple[StrictInt, StrictInt, StrictInt]
    tile_uuid: UUID


class WorldObjectPlacement(BaseModel):
    """Resolved committed placement of one registered world object."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    object_uuid: UUID
    tile_uuid: UUID
    position: tuple[StrictInt, StrictInt, StrictInt]
    kind: WorldPlacementKind
    occupies_bands: bool
    boundary_direction: CardinalDirection | None = None
    base_height_steps: StrictInt
    top_height_steps: StrictInt
    orientation: CardinalDirection | None = None
    covered_supports: tuple[WorldObjectSupport, ...] = ()
    removed_bands: tuple[tuple[StrictInt, StrictInt, StrictInt], ...] = ()

    @property
    def positions(self) -> tuple[WorldPosition, ...]:
        return tuple(support.position for support in self.covered_supports if self.band_heights(support.position))

    @property
    def material_leaves_storey(self) -> bool:
        """A boundary whose material reaches outside its owner's storey (Z and Z + 1), a tall or hanging face: it
        is observed through samples of its material, not through its owner's floor alone."""
        return self.boundary_direction is not None and (self.base_height_steps != self.position[2]
                                                         or self.top_height_steps > self.position[2] + 2)

    @property
    def hangs_off_its_storey(self) -> bool:
        """Material that misses its owner's sample band (Z + 1): its owner's floor does not show it."""
        return (self.base_height_steps != self.position[2]
                and not self.base_height_steps <= self.position[2] + 1 < self.top_height_steps)

    def band_heights(self, position: WorldPosition) -> tuple[int, ...]:
        return tuple(height for height in range(self.base_height_steps, self.top_height_steps)
                     if (position[0], position[1], height) not in self.removed_bands)

    def fills_band(self, position: WorldPosition, band: int) -> bool:
        """Whether `band` is one of `band_heights(position)`, without building them."""
        return (self.base_height_steps <= band < self.top_height_steps
                and (position[0], position[1], band) not in self.removed_bands)

    @model_validator(mode="after")
    def validate_shape(self) -> Self:
        """Require exact vertical and center/boundary shape semantics."""
        if not self.covered_supports:
            # Older records already carry this exact support identity.
            object.__setattr__(self, "covered_supports", (
                WorldObjectSupport(position=self.position, tile_uuid=self.tile_uuid),
            ))
        if len({support.position for support in self.covered_supports}) != len(self.covered_supports):
            raise ValueError("covered support positions must be unique")
        if WorldObjectSupport(position=self.position, tile_uuid=self.tile_uuid) not in self.covered_supports:
            raise ValueError("covered supports must contain the canonical anchor")
        if any(support.position[2] != self.position[2] for support in self.covered_supports):
            raise ValueError("an object footprint must share its anchor support height")
        if self.top_height_steps <= self.base_height_steps:
            raise ValueError(
                "top_height_steps must be greater than base_height_steps"
            )
        supports = {support.position[:2] for support in self.covered_supports}
        if len(set(self.removed_bands)) != len(self.removed_bands) or any(
                (x, y) not in supports or not self.base_height_steps <= height < self.top_height_steps
                for x, y, height in self.removed_bands):
            raise ValueError("removed bands must be unique cells of this object volume")
        if self.kind is WorldPlacementKind.CENTER:
            if self.boundary_direction is not None:
                raise ValueError(
                    "center placement cannot define boundary_direction"
                )
        elif self.boundary_direction is None:
            raise ValueError("boundary placement requires boundary_direction")
        else:
            axis = 0 if self.boundary_direction in (CardinalDirection.EAST, CardinalDirection.WEST) else 1
            along = sorted(support.position[1 - axis] for support in self.covered_supports)
            if (any(support.position[axis] != self.position[axis] for support in self.covered_supports)
                    or along != list(range(along[0], along[-1] + 1))):
                raise ValueError("boundary supports must form contiguous collinear edges")
        return self


def boundary_sides(placement: WorldObjectPlacement) -> tuple[tuple[CardinalDirection, WorldPosition], ...]:
    """A boundary's two faces, each with the cell it is seen from: the face opposite its direction from its own
    cell, and its direction's face from the opposite incident cell. A center object has none.

    The one rule for a boundary's incident cells: the cells it touches, the faces a seat sees, and whether a seat
    sees it through a cell.
    """
    direction = placement.boundary_direction
    if direction is None:
        return ()
    dx, dy = CARDINAL_DELTAS[direction]
    return tuple(side for support in placement.covered_supports for side in (
        (OPPOSITE_DIRECTION[direction], support.position),
        (direction, (support.position[0] + dx, support.position[1] + dy, support.position[2]))))


def placement_support_cells(placement: WorldObjectPlacement) -> frozenset[WorldPosition]:
    """The cells an object touches: its banded supports and, for a boundary, the opposite incident support
    (its far side's cell in `boundary_sides`).

    The one rule for the world fold's membership index, the seat's entering snapshot, the client's reset of
    entered cells and the seat oracle.
    """
    far = (cell for face, cell in boundary_sides(placement) if face is placement.boundary_direction)
    return frozenset((*placement.positions, *far))


class BoundaryStructureKind(StrEnum):
    """Semantic kind of an authored cardinal boundary structure."""

    CLIFF = "cliff"
    EMBANKMENT = "embankment"
    RETAINING_WALL = "retaining_wall"
    WALL = "wall"
    DOOR = "door"
    FENCE = "fence"


class BoundaryStructure(BaseModel):
    """Computed current structural channels of one boundary provider."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    structure: BoundaryStructureKind
    material: Material
    blocked_channels: tuple[WorldEdgeChannel, ...]
    contact_passage: ContactPassage = ContactPassage.STRUCTURAL

    @model_validator(mode="after")
    def validate_channels(self) -> Self:
        """Require unique channels in canonical order."""
        canonical = tuple(WorldEdgeChannel)
        if len(set(self.blocked_channels)) != len(self.blocked_channels):
            raise ValueError("blocked_channels must not contain duplicates")
        if tuple(
            channel
            for channel in canonical
            if channel in self.blocked_channels
        ) != self.blocked_channels:
            raise ValueError("blocked_channels must use canonical channel order")
        return self


__all__ = [
    "BoundaryStructure",
    "BoundaryStructureKind",
    "WorldObjectPlacement",
    "WorldObjectSupport",
    "WorldPlacementKind",
    "WorldPlacementSpec",
]
