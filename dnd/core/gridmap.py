"""Central spatial registry for tiles, entities, objects, light, and paths."""

import gc
import heapq
import math
from contextlib import contextmanager, nullcontext
import time
from bisect import bisect_left
from dnd.core.condition_types import ConditionDurationSummary

from typing import Literal, AbstractSet, Callable, Collection, Any, Dict, FrozenSet, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Set, DefaultDict, Protocol, Union, cast
from uuid import UUID, uuid4
from collections import OrderedDict, defaultdict, deque
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, Field

from dnd.core.planes import split_planes, world_positions_list, NO_WORLD_POSITIONS
from dnd.types.position import PlanarPosition, WorldPosition
from dnd.types.senses import LightAppearance
from dnd.types.event_facts import GroupEntryKind, LandingKind, KeyedResidueChange, KeyedTileChange, KeyedTileFields, MovementTrajectory
from dnd.core.geometry import grid_distance_feet, supercover_line
from dnd.core.view import (CARDINAL_DIRECTIONS, CARDINAL_STEPS, EDGE_SHIFTS, OPPOSITE_CARDINAL, Box, CellLayer, boxes_cover, boxes_intersect, cells_layer, compact_window_groups, covering_box, crossing_layers, DIAG_BOTH, diagonal_crossed, embed, entered_by, layer_value, layer_window)
from dnd.core.planes import cell_seen, cell_visible
from dnd.core.elevation import contact_distance_feet, support_distance_feet, support_distances_feet, support_reach_squared
from dnd.core.effect_types import ObjectSectionVolume
from dnd.core.layered_sight import BAND_FEET, SAMPLE_FEET, LineStore, body_band_bounds, cells_between, ensure_band_slab, line_steps, lines_clear, new_line_store, sample_feet, slab_cells, slabs_clear, storey, write_line_store
from dnd.core.navigation import (CARDINAL_COUNT, DIAGONAL_EPSILON, NO_CELLS_LAYER, NO_SIDES_LAYER, STEP_BITS,
    STEP_INDEX, STEPS, PathQuery, PathSearch, PathTree, Routes, flat_offsets, frozen_array, layer_key, lone_search, padded,
    path_tree, reached_routes, remembered_cells, route, search_box, side_bit)
from dnd.core.base_block import BaseBlock, MovementMode, LightLevel
from dnd.core.base_object import BaseObject
from dnd.core.condition_types import HazardFilter
from dnd.core.concealment_types import ConcealedAspect, Concealment, knows
from dnd.core.creature_types import Size
from dnd.core.item_types import ItemIntegrity, ItemPresentationProvider, ItemPresentationState
from dnd.core.positioning import PositionCommitError
from dnd.core.base_tiles import (
    release_tile_owned_movement_graph,
    resolve_tile_light_level,
    Tile,
    TileObjectBand,
    tile_light_contributions,
    tile_light_dimmers,
    validate_elevation_surface_tuple,
    validate_tile_owned_movement_graph,
    validate_tile_creation_inputs,
)
from dnd.core.events import AreaEnteredEvent, AreaLeftEvent, Event, ItemDestructionEvent, SpatialChangeEvent, SpatialChangeType, EventPhase, EventQueue, EventType, SensesUpdateHint, TileElevationChangeEvent, TraversalConnectorChangeEvent
from dnd.types.atmosphere import WorldAtmosphereState
from dnd.types.display_regions import DisplayRegion, checked_regions, index_areas_by_cell
from dnd.core.traversal_connectors import (
    TraversalConnectorCommand,
    TraversalConnectorKind,
    TraversalConnector,
    walkable_stair,
    TraversalConnectorChangeOperation,
    TraversalConnectorDefinition,
    TraversalConnectorEndpoint,
)
from dnd.core.world_edges import (
    AdjacentEdgeKey,
    ElevationSurfaceKind,
    SlopeAxis,
    WorldEdgeStructuralContribution,
    WorldEdgeView,
    progressive_elevation_transition,
    transition_axis,
    world_edge_contribution_allows,
)
from dnd.types.world import (
    cell_key,
    CardinalDirection,
    OccupancyLayer,
    SpatialChannel,
    WorldEdgeChannel,
    edge_revision_channels,
)
from dnd.types.senses import OBSCUREMENT_BITS, OpticalObscurement, PerceivedSpatialEffect, SensesView
from dnd.types.spell_suppression import SpellSuppression
from dnd.types.residues import ResidueFieldState
from dnd.types.spatial_effects import (
    SpatialEffectAnchorKind,
    SpatialEffectLayer,
    SpatialEffectOccupancyPolicy,
)
from dnd.types.materials import TileSurface, support_surface_opaque
from dnd.types.traps import TrapState
from dnd.types.physical_access import PhysicalAccess, contact_passage_allows
from dnd.types.summoning import TerminalOwnerRelease
from dnd.types.world_placement import (
    BoundaryStructure,
    BoundaryStructureKind,
    boundary_sides,
    placement_support_cells,
    WorldObjectPlacement,
    WorldObjectSupport,
    WorldPlacementKind,
)
from dnd.action_timing import action_timing_enabled, record_action_count, record_action_timing

SPATIAL_CHUNK_SIZE = 16
# Cell grids grow by this margin past a new tile, so a map built tile by tile reallocates rarely.
CELL_GRID_MARGIN = 16
FOV_CACHE_ORIGINS = 64
PATH_CACHE_QUERIES = 128

# Inclusive (min_x, min_y, max_x, max_y) cell box; None stands for an unbounded read.
CellBox = Tuple[int, int, int, int]


def contact_providers_allow(identities: Iterable[UUID], requester_uuid: UUID | None,
                            access: PhysicalAccess, known_objects: AbstractSet[UUID] | None,
                            terminal_provider_uuid: UUID | None, *, boundary: bool) -> bool:
    mode = MovementMode.FLYING if access is PhysicalAccess.BODY else MovementMode.WALKING
    for identity in identities:
        if identity == terminal_provider_uuid or (known_objects is not None and identity not in known_objects):
            continue
        provider = BaseBlock.get(identity)
        if provider is None:
            continue
        structure = provider.get_boundary_structure() if boundary else None
        if structure is not None:
            if not boundary_structure_allows(structure, access):
                return False
            continue
        if access is PhysicalAccess.PROJECTILE:
            if provider.blocks_propagation():
                return False
            continue
        if not contact_passage_allows(provider.get_contact_passage(), access,
                                      blocks_movement=provider.blocks_walking(requester_uuid, mode)):
            return False
    return True


def boundary_structure_allows(structure: BoundaryStructure, access: PhysicalAccess) -> bool:
    """Whether a boundary of this structure lets this access through: a projectile unless it blocks propagation,
    else by its contact passage and whether it blocks movement."""
    if access is PhysicalAccess.PROJECTILE:
        return WorldEdgeChannel.PROPAGATION not in structure.blocked_channels
    return contact_passage_allows(structure.contact_passage, access,
                                  blocks_movement=WorldEdgeChannel.MOVEMENT in structure.blocked_channels)


def _shadow_planes(origin: WorldPosition, eye: float, target: PlanarPosition, near: AbstractSet[PlanarPosition],
                   tops: Mapping[Tuple[int, int, int], int]) -> Tuple[Tuple[float, float, float], ...]:
    """The lower visible planes (heights in steps: a * x + b * y + c) behind each optical edge of the `near` cells
    with a top (`GridMap._edge_tops`) that a line from the eye to the target cell (its corners or centre) crosses:
    the plane through the eye and the edge's top."""
    planes: Set[Tuple[float, float, float]] = set()
    for cell in near:
        for direction, (step_x, step_y) in enumerate(CARDINAL_STEPS):
            edge_top = tops.get((cell[0], cell[1], direction))
            if edge_top is None:
                continue
            axis = 0 if step_x else 1
            boundary = cell[axis] + .5 * (step_x or step_y)
            distance = boundary - origin[axis]
            if distance == 0:
                continue
            for dx, dy in ((-.5, -.5), (-.5, .5), (.5, -.5), (.5, .5), (0., 0.)):
                end = target[0] + dx, target[1] + dy
                delta = end[axis] - origin[axis]
                if delta == 0:
                    continue
                t = distance / delta
                if 0 < t <= 1 and abs(origin[1 - axis] + t * (end[1 - axis] - origin[1 - axis]) - cell[1 - axis]) <= .500001:
                    slope = (edge_top - eye) / distance
                    planes.add((slope if axis == 0 else 0., slope if axis == 1 else 0., eye - slope * origin[axis]))
                    break
    return tuple(sorted(planes))


# A transition between adjacent cells reads cells within this distance of its first cell:
# its diagonal bridges and every crossing candidate next to the legs (`spatial_crossing_allows`).
TRANSITION_READ_REACH = 2
# One channel's transit grid (`GridMap._transit`), per 5-ft height band, per cell, for each outgoing
# cardinal edge d (CARDINAL_STEPS order): bit d "its predicate's answer in this band is settled",
# bit 4 + d "it blocks" (the answer), bit 8 + d "it is structured" (a boundary object occupies this
# band on one of its sides, or an end holds a local crossing owner of the channel: only then can it
# block); then bit 12 "a centre stops the channel in this band" (an owner occupying it). A band word
# does not depend on which floor its owners stand on; a line from a support at Z samples band Z + 1.
ALL_EDGES = 0xF
EDGES_SETTLED = ALL_EDGES
EDGE_BLOCKED_SHIFT = 4
EDGE_STRUCTURED_SHIFT = 8
STRUCTURED_EDGES = ALL_EDGES << EDGE_STRUCTURED_SHIFT
CENTER_BLOCKS = 1 << 12
# Bits 13 and 14: a diagonal blocker of the cell stops the channel across its SW-NE (13) or NW-SE (14) diagonal in
# this band (`view.DIAG_RISING`, `DIAG_FALLING` shifted).
DIAGONAL_SHIFT = 13
DIAGONAL_BITS = 3 << DIAGONAL_SHIFT
UNSETTLE_EDGES = np.uint16(0xFFFF ^ EDGES_SETTLED)
# Targets per batch of `lines_clear`: bounds its step arrays.
LINE_BATCH = 16384
NO_TRANSIT = CellLayer(0, 0, np.zeros((0, 0), dtype=np.uint16))
TRANSIT_CHANNELS = (WorldEdgeChannel.OPTICAL, WorldEdgeChannel.PROPAGATION)
CARDINAL_INDEX = {direction: index for index, direction in enumerate(CARDINAL_DIRECTIONS)}
CARDINAL_STEP_X = np.array([step[0] for step in CARDINAL_STEPS])
CARDINAL_STEP_Y = np.array([step[1] for step in CARDINAL_STEPS])
CARDINAL_STEP_X.setflags(write=False)
CARDINAL_STEP_Y.setflags(write=False)
_READ_OFFSETS = np.array([(dx, dy) for dx in range(-TRANSITION_READ_REACH, TRANSITION_READ_REACH + 1)
                          for dy in range(-TRANSITION_READ_REACH, TRANSITION_READ_REACH + 1)], dtype=np.int64)


def object_contact_height_feet(placement: WorldObjectPlacement, origin: WorldPosition,
                               position: WorldPosition, target_height_feet: int) -> int:
    """Height of material reached through one surviving support contact."""
    height = position[2] * 5
    if placement.removed_bands:
        x, y = position[:2]
        if placement.boundary_direction is not None:
            dx, dy = CARDINAL_STEPS[CARDINAL_INDEX[placement.boundary_direction]]
            if (dx and x != placement.position[0]) or (dy and y != placement.position[1]):
                x, y = x - dx, y - dy
        bands = placement.band_heights((x, y, placement.position[2]))
        height = max(height, min(bands, key=lambda z: abs(z - origin[2])) * 5)
    return max(height, target_height_feet)


def cells_and_neighbors(positions: Collection[WorldPosition]) -> Set[WorldPosition]:
    """The cells and their cardinal neighbors."""
    return {(x + dx, y + dy, z) for x, y, z in positions for dx, dy in ((0, 0), *CARDINAL_STEPS)}


def sight_read_box(origin: WorldPosition, radius: Optional[float]) -> Optional[CellBox]:
    """Every cell an optical/propagation solve from ``origin`` within ``radius`` can read.

    The line solvers only visit cells in the radius' bounding box (its targets and
    the edges between them); each visited transition reads up to
    ``TRANSITION_READ_REACH`` cells further out.
    """
    if radius is None or radius == math.inf:
        return None
    return (math.floor(origin[0] - radius) - TRANSITION_READ_REACH,
            math.floor(origin[1] - radius) - TRANSITION_READ_REACH,
            math.ceil(origin[0] + radius) + TRANSITION_READ_REACH,
            math.ceil(origin[1] + radius) + TRANSITION_READ_REACH)


def path_read_box(start: WorldPosition, max_distance: Optional[int]) -> Optional[CellBox]:
    """Every cell a path search from ``start`` within ``max_distance`` units can read.

    Every admitted step costs at least one unit, so an expanded cell lies within
    ``floor(max_distance)`` steps; its neighbours and their transitions read up
    to ``TRANSITION_READ_REACH`` cells further out.
    """
    if max_distance is None:
        return None
    reach = math.floor(max_distance) + TRANSITION_READ_REACH
    return (start[0] - reach, start[1] - reach, start[0] + reach, start[1] + reach)


def union_box(first: CellBox, second: Optional[CellBox]) -> CellBox:
    """The smallest box holding both boxes (the second may be absent)."""
    if second is None:
        return first
    return (min(first[0], second[0]), min(first[1], second[1]), max(first[2], second[2]), max(first[3], second[3]))


def cells_box(positions: Iterable[WorldPosition]) -> Optional[CellBox]:
    """The bounding box of some cells; None for no cell."""
    xs, ys = [], []
    for x, y, z in positions:
        xs.append(x)
        ys.append(y)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def box_reads_any(box: Optional[CellBox], changed: CellBox, positions: Collection[WorldPosition]) -> bool:
    """Whether a read box (None: unbounded) holds one of the changed cells bounded by ``changed``."""
    if box is None:
        return True
    min_x, min_y, max_x, max_y = box
    if min_x > changed[2] or max_x < changed[0] or min_y > changed[3] or max_y < changed[1]:
        return False
    return any(min_x <= x <= max_x and min_y <= y <= max_y for x, y, z in positions)


class SightEntry(NamedTuple):
    """One kept sight answer, the cells its solve can read, and the box of the cells written since inside them
    (None: none): only the lines whose box meets it can have changed (`GridMap.compute_fov_cells`)."""

    box: Optional[CellBox]
    distance: Optional[float]
    cells: np.ndarray        # (n, 3) int64 support positions in answer order, read-only
    stale: Optional[CellBox] = None


class PropagationEntry(NamedTuple):
    """One kept line-of-effect answer and the cells its solve can read."""

    box: Optional[CellBox]
    cells: np.ndarray        # (n, 2) int64 map positions, x-major, read-only


def sight_reaches(held: Optional[float], wanted: Optional[float]) -> bool:
    """Whether a sight answer solved within ``held`` cells (None: unbounded) answers one within ``wanted``."""
    return held is None or (wanted is not None and held >= wanted)


def sight_within(entry: SightEntry, origin: WorldPosition, max_distance: Optional[float]) -> np.ndarray:
    """A kept sight answer cut to ``max_distance`` (which it reaches: `sight_reaches`), read-only."""
    if max_distance == entry.distance:
        return entry.cells
    assert max_distance is not None
    return frozen_array(entry.cells[support_distances_feet(origin, entry.cells) <= math.floor(max_distance) * 5])


class PathEntry(NamedTuple):
    """One kept path search and the cells it can read."""

    box: Optional[CellBox]
    search: PathSearch


def drop_reading_entries(cache: Union[Dict[Any, SightEntry], Dict[Any, PropagationEntry], Dict[Any, PathEntry]],
                         positions: Collection[WorldPosition], counter: str) -> None:
    """Drop the cache entries whose read box holds a changed cell."""
    changed = cells_box(positions)
    if changed is None:
        return
    stale = [key for key, entry in cache.items() if box_reads_any(entry.box, changed, positions)]
    for key in stale:
        del cache[key]
    if stale:
        record_action_count(counter, len(stale))


def stale_reading_entries(cache: Dict[Any, SightEntry], positions: Collection[WorldPosition]) -> None:
    """Mark the sight entries whose read box holds a changed cell with the changed cells' box (a line reads only
    cells inside the box of its ends, so the others keep their answers)."""
    changed = cells_box(positions)
    if changed is None:
        return
    stale = [key for key, entry in cache.items() if box_reads_any(entry.box, changed, positions)]
    for key in stale:
        entry = cache[key]
        cache[key] = entry._replace(stale=union_box(changed, entry.stale))
    if stale:
        record_action_count("cache.stale.fov", len(stale))


def lines_meet(origin: WorldPosition, xs: np.ndarray, ys: np.ndarray, box: CellBox) -> np.ndarray:
    """Whether the box of each line's ends (origin to (xs, ys)) meets the box: the lines that can read its cells."""
    return ((np.minimum(xs, origin[0]) <= box[2]) & (np.maximum(xs, origin[0]) >= box[0])
            & (np.minimum(ys, origin[1]) <= box[3]) & (np.maximum(ys, origin[1]) >= box[1]))


def _shifted(values: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """values[i + dx, j + dy] at each (i, j), zero (False) past the array's edge."""
    out = np.zeros_like(values)
    width, height = values.shape
    out[max(0, -dx):width - max(0, dx), max(0, -dy):height - max(0, dy)] = \
        values[max(0, dx):width + min(0, dx), max(0, dy):height + min(0, dy)]
    return out


DIRECTIONS: Tuple[str, ...] = ("north", "south", "east", "west")
# A crossing query asks one structural channel or one physical contact access.
CrossingChannel = WorldEdgeChannel | PhysicalAccess
ENTITY_WORLD_PRESENCE_LIGHT_SUPPRESSION_TOKEN = "entity.world_presence.absent"
OBJECT_WORLD_PRESENCE_LIGHT_SUPPRESSION_TOKEN = "object.world_presence.absent"


@dataclass(frozen=True, slots=True)
class PreparedObjectPlacement:
    """One exact admitted placement awaiting its location commit."""

    obj: BaseBlock
    placement: WorldObjectPlacement
    effect: Optional[Event]


@dataclass
class CommittedObjectRemovals:
    """Exact object completions retained after the placements have gone."""

    effects: tuple[Event, ...]
    light_changes: tuple[SpatialChangeEvent, ...] = ()
    published: bool = False


class ConcealmentHolder(Protocol):
    """A condition that hides something: its record, and the block it is held on (a spatial condition
    is its own owner)."""

    concealment: Optional[Concealment]

    @property
    def uuid(self) -> UUID: ...

    @property
    def target_entity_uuid(self) -> Optional[UUID]: ...


_DIAGONAL_PROPAGATION_BRIDGES = (
    (1, 1, CARDINAL_STEPS.index((1, 0)), CARDINAL_STEPS.index((0, 1))),
    (1, -1, CARDINAL_STEPS.index((1, 0)), CARDINAL_STEPS.index((0, -1))),
    (-1, 1, CARDINAL_STEPS.index((-1, 0)), CARDINAL_STEPS.index((0, 1))),
    (-1, -1, CARDINAL_STEPS.index((-1, 0)), CARDINAL_STEPS.index((0, -1))),
)


class SpatialConditionOwner(Protocol):
    """Existing spatial-owner surface consumed by the map, perception and searches."""

    @property
    def uuid(self) -> UUID: ...

    @property
    def name(self) -> Optional[str]: ...

    @property
    def anchor_uuid(self) -> Optional[UUID]: ...

    @property
    def anchor_kind(self) -> SpatialEffectAnchorKind: ...

    @property
    def hazard_filter(self) -> Optional[HazardFilter]: ...

    @property
    def spatial_suppressions(self) -> Tuple[SpellSuppression, ...]: ...

    @property
    def blocks_sound(self) -> bool: ...

    @property
    def observation_revision(self) -> int: ...

    concealment: Optional[Concealment]

    @property
    def target_entity_uuid(self) -> Optional[UUID]: ...

    def snapshot_duration(self) -> ConditionDurationSummary: ...

    def is_hazardous_for(
        self, entity_uuid: Optional[UUID] = None, *,
        occupancy_layer: OccupancyLayer = OccupancyLayer.GROUND,
    ) -> bool: ...

    def blocks_walking_at(
        self, position: WorldPosition,
        requesting_entity_uuid: Optional[UUID] = None,
        mode: MovementMode = MovementMode.WALKING,
    ) -> bool: ...

    def optical_obscurement_value(self) -> Optional[OpticalObscurement]: ...

    def contributions_active(self) -> bool: ...

    def blocks_physical_optics_at(self, position: WorldPosition) -> bool: ...

    def blocks_physical_propagation_at(self, position: WorldPosition) -> bool: ...

    def get_spatial_observation(
        self, positions: Set[WorldPosition], *, observer_uuid: UUID,
    ) -> Optional[PerceivedSpatialEffect]: ...

    def movement_extra_cost_at(self, position: WorldPosition, mode: MovementMode) -> float: ...

    def blocks_crossing_between(self, start: WorldPosition, end: WorldPosition,
                                channel: CrossingChannel, requester_uuid: Optional[UUID],
                                mode: MovementMode, terminal_provider_uuids: AbstractSet[UUID] = frozenset(),
                                arc: bool = False) -> bool: ...

    def crossing_provider_uuids(self) -> Tuple[UUID, ...]: ...

    def missile_deflection_contact(self, start: WorldPosition, end: WorldPosition, missile_size: str) -> Optional[Tuple[float, float, int]]: ...

    def spatial_channels(self) -> frozenset[SpatialChannel]: ...

    @property
    def crossing_channels(self) -> frozenset[CrossingChannel]: ...

    def snapshot_mechanism_state(self) -> Optional[TrapState]: ...

    def rekey_support_position(self, previous: WorldPosition, current: WorldPosition) -> None: ...

    def has_dynamic_propagation_boundary(self) -> bool: ...

    def sync_propagation_boundary(
        self,
        changed_positions: AbstractSet[WorldPosition],
        *,
        parent_event: Event,
    ) -> Optional[Event]: ...


class LightSourceData(BaseModel):
    """Tracks a light source and its affected tiles."""

    uuid: UUID = Field(default_factory=uuid4, description="Light source identity.")
    position: WorldPosition = Field(description="Current position of the light source")
    revision: int = 0
    base_height_steps: int = 0
    height_feet: int = Field(default=SAMPLE_FEET, ge=0,
        description="Emitting height above the source's support, in feet: each light object declares its own.")
    appearance: LightAppearance = "neutral"
    color_hex: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$",
        description="Optional #rrggbb presentation tint override (never affects mechanical LightLevel).")
    intensity: Optional[float] = Field(default=None, gt=0.0,
        description="Optional presentation intensity multiplier (never affects mechanical LightLevel).")
    very_bright_radius_feet: int = Field(default=0, description="Radius of very bright light in feet (innermost zone)")
    bright_radius_feet: int = Field(description="Radius of bright light in feet (extends beyond very bright)")
    dim_radius_feet: int = Field(description="Radius of dim light in feet (extends beyond bright)")
    anchor_uuid: Optional[UUID] = Field(default=None, description="BaseBlock this light is attached to (follows its movement)")
    affected_tiles: Dict[WorldPosition, LightLevel] = Field(default_factory=dict, description="pos -> level applied")
    is_active: bool = Field(default=True, description="Whether this light currently illuminates tiles.")
    sunlight: bool = Field(default=False, description="Whether this source's illumination counts as sunlight.")
    contribution_owner_uuid: Optional[UUID] = Field(default=None, description="Optional condition owner gating this light's contribution.")


# Facts that settle as one step with what follows from them: an arrival is one creature's move step.
SETTLES_AS_STEP: Dict[EventType, GroupEntryKind] = {EventType.SPATIAL_ENTITY_ENTERED: GroupEntryKind.MOVE_STEP}


def world_cell_diagonal(local: Optional[int], orientation: Optional[CardinalDirection]) -> Optional[int]:
    """A diagonal piece's world diagonal (`WorldPlacementSpec.cell_diagonal`, authored facing east): a quarter turn
    swaps rising and falling."""
    if local is None:
        return None
    return 3 - local if orientation in (CardinalDirection.NORTH, CardinalDirection.SOUTH) else local


class GridMap:
    """Singleton-like manager for grid state and spatial queries.

    The map owns Tile storage, Tile-backed occupancy, object placement, event-backed
    spatial changes, the objective cell grids, light sources, FOV, and pathfinding.
    """

    _instance: Optional['GridMap'] = None

    def __init__(self):
        self._tiles: Dict[WorldPosition, Tile] = {}
        self._tiles_by_uuid: Dict[UUID, WorldPosition] = {}
        self._support_columns: Dict[PlanarPosition, List[WorldPosition]] = {}

        self._min_x: int = 0
        self._max_x: int = 0
        self._min_y: int = 0
        self._max_y: int = 0
        self._bounds_dirty: bool = True

        self._object_placements: Dict[UUID, WorldObjectPlacement] = {}
        self._boundary_placements_by_position: DefaultDict[WorldPosition, Set[UUID]] = defaultdict(set)
        self._objects_by_declared_source: DefaultDict[UUID, Set[UUID]] = defaultdict(set)
        self._declared_source_by_object: Dict[UUID, Tuple[UUID, int]] = {}
        self._next_object_placement_order = 0
        self._spatial_conditions: Dict[UUID, SpatialConditionOwner] = {}
        self._dynamic_boundary_conditions: Set[UUID] = set()
        self._deferred_boundary_sync_depth: int = 0
        self._deferred_boundary_positions: Set[WorldPosition] = set()
        self._residue_fields: Dict[str, ResidueFieldState] = {}  # one per material (plan §5.9)
        self._local_crossing_owners: DefaultDict[CrossingChannel, Set[UUID]] = defaultdict(set)
        self._spatial_condition_positions: Dict[
            UUID,
            Set[WorldPosition],
        ] = {}
        self._spatial_condition_layers: Dict[
            UUID,
            SpatialEffectLayer,
        ] = {}
        self._connectors_by_uuid: Dict[UUID, TraversalConnector] = {}
        self._connector_uuid_by_authored_id: Dict[str, UUID] = {}
        self._connector_uuids_by_endpoint: DefaultDict[
            WorldPosition,
            List[UUID],
        ] = defaultdict(list)

        self._optical_candidate_cells: DefaultDict[PlanarPosition, Set[WorldPosition]] = defaultdict(set)
        self._boundary_candidate_cells: DefaultDict[
            PlanarPosition, Dict[WorldPosition, Dict[CardinalDirection, Tuple[UUID, ...]]]
        ] = defaultdict(dict)
        self._boundary_surface_uuids: Set[UUID] = set()
        # Placed diagonal pieces and the diagonal of their cell each stands along (`WorldPlacementSpec.cell_diagonal`
        # turned by the placement's orientation).
        self._cell_diagonals: Dict[UUID, int] = {}
        # The surfaces there only because their outer side hangs over air (not tall): sampled from that side alone.
        self._open_air_surface_uuids: Set[UUID] = set()
        # Per (surface, side position, outward): its bands no front wall on its own edge hides, valid until the
        # next optical change (`boundary_surface_sight`).
        self._surface_bands: Dict[Tuple[UUID, WorldPosition, bool], Tuple[int, ...]] = {}
        self._surface_bands_revision = -1
        self._contact_candidate_cells: DefaultDict[
            PlanarPosition, Dict[WorldPosition, Tuple[Tuple[UUID, ...], Tuple[UUID, ...]]]
        ] = defaultdict(dict)

        self._light_sources: Dict[UUID, LightSourceData] = {}
        self._light_source_revisions: Dict[UUID, int] = {}
        self._block_light_suppressions: DefaultDict[UUID, Set[str]] = defaultdict(set)
        self._regions: Tuple[DisplayRegion, ...] = ()
        self._regions_by_id: Dict[str, DisplayRegion] = {}
        self._areas_by_cell: Dict[WorldPosition, Tuple[str, ...]] = {}
        self._atmosphere: Optional[WorldAtmosphereState] = None
        self._roof_shells: Dict[WorldPosition, Dict[str, Any]] = {}
        # Cell grids over a box covering every Tile (plan §6b "World grids"), written at
        # their commits: Tile presence, resolved objective light, and each emitter's lit
        # cells as one bit of a slot word.
        self._cell_exists: Dict[int, CellLayer] = {}
        self._cell_light: Dict[int, CellLayer] = {}
        self._cell_light_slots: Dict[int, CellLayer] = {}
        self._light_slot_of: Dict[UUID, int] = {}
        # Each optical obscurement owner's cells as OBSCUREMENT_BITS, written at its
        # membership commit, and the combined bits of the active owners derived in the
        # same write. Activity is the owner graph's live rule (`contributions_active`):
        # the activity each owner was last derived with is kept, and a flip re-derives
        # that owner's box (`settle_obscurement_activity`).
        self._obscurement_layers: Dict[UUID, Dict[int, CellLayer]] = {}
        self._obscurement_active: Dict[UUID, bool] = {}
        self._cell_obscurement: Dict[int, CellLayer] = {}
        # Supports whose surface lets sight through (glass, water), per level: a floor that does not
        # stop the OPTICAL channel where a line crosses its height. Written with Tile presence.
        self._cell_clear: Dict[int, CellLayer] = {}
        # The objective transit facts the wall FOV reads (plan §6b), per channel and height band, over
        # the planes' union box (layout at EDGES_SETTLED). A write of the channel over some cells
        # rewrites their columns' center bits in every band and unsettles every edge answer reading
        # them (`_write_transits`); the boundary and crossing-owner writers rewrite the structured
        # bits (`_write_structured_edges`).
        # Edge answers are settled when a solve or a scalar reader first reads them
        # (`_settled_edge`): the predicates price wall geometry, and most written edges are
        # never read on the channel that wrote them.
        self._transit: Dict[WorldEdgeChannel, Dict[int, CellLayer]] = {
            channel: {} for channel in TRANSIT_CHANNELS}
        # Advanced by every write that changes the Tile/obscurement or light grid; a settlement keyed
        # on them reads this map (perception forgets its fields when the map is replaced).
        self._sight_grid_revision = 0
        self._light_grid_revision = 0
        # Each spatial condition's committed footprint as a bool layer and as cell
        # coordinates (same commit as its cells).
        self._condition_footprints: Dict[UUID, Dict[int, CellLayer]] = {}
        self._condition_footprint_cells: Dict[UUID, Dict[int, Tuple[np.ndarray, np.ndarray]]] = {}

        self._events_enabled: bool = True
        self._pending_events: List['SpatialChangeEvent'] = []
        self._pending_committed_events: List['SpatialChangeEvent'] = []

        # Monotonic per-channel world revisions (diagnostics: no cache keys on them).
        self._optical_revision: int = 0
        self._movement_revision: int = 0
        self._connector_revision: int = 0
        self._occupancy_revision: int = 0
        self._light_revision: int = 0
        self._propagation_revision: int = 0
        # Query caches (plan P5). Every entry keeps the box of cells its solve
        # can read; a write drops exactly the entries whose box holds a changed
        # cell (`_bump_spatial_revisions`, `invalidate_occupancy_paths`).
        self._fov_cache: OrderedDict[WorldPosition, SightEntry] = OrderedDict()
        # Per channel, the blocking facts every line reads (`_line_store`), and the boxes written since its last
        # refresh: a query refreshes them first, so writes cost only the cells they change.
        self._line_stores: Dict[WorldEdgeChannel, LineStore] = {}
        # Each written box with the bands already refreshed there: a query refreshes only the bands its lines pass.
        self._line_dirty: DefaultDict[WorldEdgeChannel, List[Tuple[Box, Set[int]]]] = defaultdict(list)
        self._propagation_fov_cache: OrderedDict[
            Tuple[WorldPosition, Optional[float]], PropagationEntry,
        ] = OrderedDict()
        # Monotonic traversal (movement topology and occupancy) counters per spatial chunk,
        # never reset (`traversal_stamp`).
        self._traversal_chunk_revisions: DefaultDict[PlanarPosition, int] = defaultdict(int)
        self._pending_light_positions: Set[WorldPosition] = set()
        self._pending_light_sources: Set[WorldPosition] = set()
        self._pending_light_parent: Optional[UUID] = None
        self._path_cache: OrderedDict[Tuple[Any, ...], PathEntry] = OrderedDict()
        self._bulk_load_depth: int = 0
        self._bulk_loading: bool = False
        self._dirty_support_chunks: Set[PlanarPosition] = set()
        EventQueue.add_on_event_callback(
            self._on_perceivability_changed,
            event_types={EventType.SPATIAL_PERCEIVABILITY_CHANGED},
            phases={EventPhase.DECLARATION},
        )

    @classmethod
    def get_instance(cls) -> 'GridMap':
        """Get the singleton GridMap instance."""
        if cls._instance is None:
            cls._instance = GridMap()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset the GridMap (for testing)."""
        cls._instance = None

    @classmethod
    @contextmanager
    def active_instance(cls, grid: 'GridMap') -> Iterator['GridMap']:
        """Temporarily bind `grid` as the global `get_map()` instance, restoring the previous one on exit."""
        previous = cls._instance
        cls._instance = grid
        try:
            yield grid
        finally:
            cls._instance = previous

    def publish_spatial_event(self, event: 'SpatialChangeEvent') -> Optional['SpatialChangeEvent']:
        """Fire a spatial change event through the full phase lifecycle.

        Progresses: DECLARATION -> EXECUTION -> EFFECT -> COMPLETION

        Returns `None` if event was cancelled, otherwise returns completed event.
        If events are disabled (batch mode), queues for later and returns None.
        """
        if not self._events_enabled:
            self._pending_events.append(event)
            return None

        current_event = cast(SpatialChangeEvent, EventQueue.register(event))
        if current_event.canceled:
            return None

        current_event = current_event.phase_to(EventPhase.EXECUTION)
        current_event = cast(SpatialChangeEvent, EventQueue.register(current_event))
        if current_event.canceled:
            return None

        current_event = current_event.phase_to(EventPhase.EFFECT)
        has_dynamic = (
            bool(self._dynamic_boundary_conditions)
            and self._event_changes_propagation(current_event)
            and self._deferred_boundary_sync_depth == 0
        )
        opens_group = has_dynamic and EventQueue.open_group() is None
        pending_zone_changes: List[Event] = []
        with EventQueue.group(GroupEntryKind.ZONE_MOVE, root=current_event) if opens_group else nullcontext() as group:
            if opens_group and group is not None:
                group.completes_after.add(current_event.lineage_uuid)
            current_event = cast(SpatialChangeEvent, EventQueue.register(current_event))
            if current_event.canceled:
                return None
            pending_zone_changes = self._sync_dynamic_conditions_before_spatial_completion(current_event)
            self._recompute_lights_before_spatial_completion(current_event)
            self._record_group_completions(
                group if opens_group else EventQueue.open_group(),
                (current_event,),
                pending_zone_changes,
                opened_here=opens_group,
            )
        for change in pending_zone_changes:
            change.phase_to(EventPhase.COMPLETION)

        current_event = current_event.phase_to(
            EventPhase.COMPLETION, **self._spatial_world_after_values(current_event),
        )
        current_event = cast(SpatialChangeEvent, EventQueue.register(current_event))

        return current_event

    def publish_committed_spatial_event(
        self,
        event: 'SpatialChangeEvent',
    ) -> Optional['SpatialChangeEvent']:
        """Publish one non-vetoable fact for already committed spatial state.

        A fact that settles as a step (`SETTLES_AS_STEP`, an arrival) opens, outside any group,
        one group rooted at its effect: what follows from it (the zones and lights that move
        with it) settles with it, once, before it completes."""
        if not self._events_enabled:
            self._pending_committed_events.append(event)
            return None
        # Membership is already committed before any callback can move it again.
        # Name this existing publication version, not a later closing phase.
        event = event.model_copy(update={"commit_event_uuid": event.uuid})
        current_event = cast(
            SpatialChangeEvent,
            EventQueue.publish_preflighted(event),
        )
        current_event = cast(
            SpatialChangeEvent,
            EventQueue.publish_committed_phase(
                current_event.model_copy(
                    update={"use_register": False},
                ).phase_to(EventPhase.EXECUTION)
            ),
        )
        effect = current_event.model_copy(update={"use_register": False}).phase_to(EventPhase.EFFECT)
        step = SETTLES_AS_STEP.get(event.event_type)
        has_dynamic = (
            bool(self._dynamic_boundary_conditions)
            and self._event_changes_propagation(effect)
            and self._deferred_boundary_sync_depth == 0
        )
        group_kind = step if step is not None else (GroupEntryKind.ZONE_MOVE if has_dynamic else None)
        # A step opened here is rooted at the fact's open effect; inside an open group it joins it
        # (and a step already open settles first: never across steps).
        opens_step = group_kind is not None and EventQueue.open_group() is None
        pending_zone_changes: List[Event] = []
        with EventQueue.group(group_kind, root=effect) if group_kind is not None else nullcontext() as group:
            if opens_step and group is not None:
                group.completes_after.add(effect.lineage_uuid)
            current_event = cast(SpatialChangeEvent, EventQueue.publish_committed_phase(effect))
            self._settle_entity_presence_before_completion(current_event)
            self._settle_object_presence_before_completion(current_event)
            pending_zone_changes = self._sync_dynamic_conditions_before_spatial_completion(current_event)
            self._recompute_lights_before_spatial_completion(current_event)
            self._record_group_completions(
                group if opens_step else EventQueue.open_group(),
                (current_event,),
                pending_zone_changes,
                opened_here=opens_step,
            )
        for change in pending_zone_changes:
            change.phase_to(EventPhase.COMPLETION)
        return cast(
            SpatialChangeEvent,
            current_event.phase_to(
                EventPhase.COMPLETION, **self._spatial_world_after_values(current_event),
            ),
        )

    def enable_events(self, *, flush_pending: bool = True) -> None:
        """Enable firing, optionally discarding buffered construction noise."""
        self._events_enabled = True
        pending = self._pending_events.copy()
        pending_committed = self._pending_committed_events.copy()
        self._pending_events.clear()
        self._pending_committed_events.clear()
        if not flush_pending:
            return
        for event in pending:
            self.publish_spatial_event(event)
        for event in pending_committed:
            self.publish_committed_spatial_event(event)

    def disable_events(self) -> None:
        """Disable event firing (for batch operations)."""
        self._events_enabled = False

    @contextmanager
    def bulk_load(self) -> Iterator[None]:
        """Defer per-write derived grid rebuilds across bulk world construction and rebuild once on exit."""
        prev_events = self._events_enabled
        was_gc = gc.isenabled() if self._bulk_load_depth == 0 else False
        if was_gc:
            gc.disable()
        self._bulk_load_depth += 1
        self._bulk_loading = True
        self.disable_events()
        try:
            yield
        finally:
            self._bulk_load_depth -= 1
            try:
                if self._bulk_load_depth == 0:
                    self._bulk_loading = False
                    self._end_bulk_load()
                    if prev_events:
                        self.enable_events(flush_pending=False)
            finally:
                if was_gc:
                    gc.enable()

    def _end_bulk_load(self) -> None:
        """One-pass vectorized rebuild of support sorting, cell grids, transit bitfields, and candidate caches."""
        for key in self._dirty_support_chunks:
            column = self._support_columns.get(key)
            if column:
                column[:] = sorted(set(column))
        self._dirty_support_chunks.clear()
        self._update_bounds()

        prev_light_slots = self._cell_light_slots
        prev_obscurement = self._cell_obscurement
        self._cell_exists = {}
        self._cell_light = {}
        self._cell_obscurement = {}
        self._cell_clear = {}
        self._cell_light_slots = {}
        self._contact_candidate_cells.clear()
        self._optical_candidate_cells.clear()
        self._boundary_candidate_cells.clear()
        self._boundary_surface_uuids.clear()
        self._open_air_surface_uuids.clear()
        for channel in TRANSIT_CHANNELS:
            self._transit[channel].clear()
        self._line_stores.clear()
        self._line_dirty.clear()
        self._fov_cache.clear()
        self._propagation_fov_cache.clear()
        self._path_cache.clear()
        self._surface_bands.clear()
        self._surface_bands_revision = -1

        if not self._tiles:
            self._bump_sight_grids()
            self._bump_light_grid()
            self._optical_revision += 1
            self._movement_revision += 1
            self._light_revision += 1
            self._propagation_revision += 1
            return

        per_z: Dict[int, Tuple[List[int], List[int], List[int], List[bool]]] = {}
        opaque_cache: Dict[int, bool] = {}
        intrinsic_opt: List[Tuple[int, int, int]] = []
        intrinsic_prop: List[Tuple[int, int, int]] = []
        active_chunks: Set[PlanarPosition] = set()

        for pos, tile in self._tiles.items():
            x, y, z = pos
            chunk = (x // SPATIAL_CHUNK_SIZE, y // SPATIAL_CHUNK_SIZE)
            active_chunks.add(chunk)
            bucket = per_z.get(z)
            if bucket is None:
                bucket = per_z[z] = ([], [], [], [])
            bucket[0].append(x)
            bucket[1].append(y)
            bucket[2].append(tile.resolved_light_level.value)
            surf = tile.surface
            surf_id = id(surf)
            is_clear = opaque_cache.get(surf_id)
            if is_clear is None:
                is_clear = opaque_cache[surf_id] = not support_surface_opaque(surf)
            bucket[3].append(is_clear)
            if tile.blocks_optics:
                intrinsic_opt.append(pos)
            if tile.blocks_propagation_field:
                intrinsic_prop.append(pos)
            if tile._entity_uuids or tile._center_object_bands:
                self._contact_candidate_cells[chunk][pos] = (
                    tuple(sorted(tile._entity_uuids, key=str)),
                    tuple(sorted(tile.get_center_object_uuids(), key=str)),
                )
            if tile._spatial_condition_uuids:
                self._optical_candidate_cells[chunk].add(pos)

        min_words = (max(self._light_slot_of.values()) // 64 + 1) if self._light_slot_of else 1
        transit_boxes: List[Box] = []
        for z in sorted(per_z):
            z_xs, z_ys, z_lights, z_clears = per_z[z]
            xs_arr = np.asarray(z_xs, dtype=np.int64)
            ys_arr = np.asarray(z_ys, dtype=np.int64)
            box_x0 = int(xs_arr.min()) - CELL_GRID_MARGIN
            box_y0 = int(ys_arr.min()) - CELL_GRID_MARGIN
            box_x1 = int(xs_arr.max()) + CELL_GRID_MARGIN
            box_y1 = int(ys_arr.max()) + CELL_GRID_MARGIN
            target = (box_x0, box_y0, box_x1, box_y1)
            transit_boxes.append(target)
            w, h = box_x1 - box_x0 + 1, box_y1 - box_y0 + 1
            lx, ly = xs_arr - box_x0, ys_arr - box_y0

            exists_arr = np.zeros((w, h), dtype=bool)
            exists_arr[lx, ly] = True
            light_arr = np.zeros((w, h), dtype=np.uint8)
            light_arr[lx, ly] = np.asarray(z_lights, dtype=np.uint8)
            clear_arr = np.zeros((w, h), dtype=bool)
            clear_arr[lx, ly] = np.asarray(z_clears, dtype=bool)

            self._cell_exists[z] = CellLayer(box_x0, box_y0, exists_arr)
            self._cell_light[z] = CellLayer(box_x0, box_y0, light_arr)
            self._cell_clear[z] = CellLayer(box_x0, box_y0, clear_arr)

            old_obs = prev_obscurement.get(z)
            obs_arr = (
                embed(old_obs, target, np.dtype(np.uint8))
                if old_obs is not None and old_obs.values.size
                else np.zeros((w, h), dtype=np.uint8)
            )
            self._cell_obscurement[z] = CellLayer(box_x0, box_y0, obs_arr)

            old_slots = prev_light_slots.get(z)
            n_words = max(min_words, old_slots.values.shape[2] if old_slots is not None and old_slots.values.size else 1)
            slots_arr = np.zeros((w, h, n_words), dtype=np.uint64)
            if old_slots is not None and old_slots.values.size:
                sx0, sy0, sx1, sy1 = old_slots.box
                ix0, iy0 = max(box_x0, sx0), max(box_y0, sy0)
                ix1, iy1 = min(box_x1, sx1), min(box_y1, sy1)
                if ix0 <= ix1 and iy0 <= iy1:
                    slots_arr[
                        ix0 - box_x0:ix1 - box_x0 + 1,
                        iy0 - box_y0:iy1 - box_y0 + 1,
                        :old_slots.values.shape[2],
                    ] = old_slots.values[ix0 - sx0:ix1 - sx0 + 1, iy0 - sy0:iy1 - sy0 + 1]
            self._cell_light_slots[z] = CellLayer(box_x0, box_y0, slots_arr)

        for identity, planes in self._obscurement_layers.items():
            if self._obscurement_active.get(identity):
                for z, layer in planes.items():
                    if z in self._cell_obscurement:
                        self._derive_obscurement(z, layer.box)

        for pos in self._boundary_placements_by_position:
            tile = self._tiles.get(pos)
            if tile is None:
                continue
            sides = tile.snapshot_boundary_object_uuids()
            if any(sides.values()):
                self._boundary_candidate_cells[self._spatial_chunk(pos)][pos] = sides

        union = transit_boxes[0]
        for b in transit_boxes[1:]:
            union = union_box(union, b)
        tx0, ty0, tx1, ty1 = union
        tw, th = tx1 - tx0 + 1, ty1 - ty0 + 1

        base_bands: Set[int] = set()
        for z in self._cell_exists:
            base_bands.add(z)
            base_bands.add(z + 1)

        opt_writes: Dict[int, Tuple[List[int], List[int], List[int]]] = {}
        prop_writes: Dict[int, Tuple[List[int], List[int], List[int]]] = {}
        per_chan_writes: Dict[WorldEdgeChannel, Dict[int, Tuple[List[int], List[int], List[int]]]] = {
            WorldEdgeChannel.OPTICAL: opt_writes,
            WorldEdgeChannel.PROPAGATION: prop_writes,
        }

        for x, y, z in intrinsic_opt:
            ix, iy = x - tx0, y - ty0
            if 0 <= ix < tw and 0 <= iy < th:
                for b in (z, z + 1):
                    entry = opt_writes.get(b)
                    if entry is None:
                        entry = opt_writes[b] = ([], [], [])
                    entry[0].append(ix)
                    entry[1].append(iy)
                    entry[2].append(CENTER_BLOCKS)
        for x, y, z in intrinsic_prop:
            ix, iy = x - tx0, y - ty0
            if 0 <= ix < tw and 0 <= iy < th:
                for b in (z, z + 1):
                    entry = prop_writes.get(b)
                    if entry is None:
                        entry = prop_writes[b] = ([], [], [])
                    entry[0].append(ix)
                    entry[1].append(iy)
                    entry[2].append(CENTER_BLOCKS)

        if self._spatial_condition_positions:
            for cond_uuid, positions in self._spatial_condition_positions.items():
                cond = self._spatial_conditions.get(cond_uuid)
                if cond is None:
                    continue
                for pos in positions:
                    cx, cy, cz = pos
                    ix, iy = cx - tx0, cy - ty0
                    if not (0 <= ix < tw and 0 <= iy < th):
                        continue
                    if cond.blocks_physical_optics_at(pos):
                        for b in (cz, cz + 1):
                            entry = opt_writes.get(b)
                            if entry is None:
                                entry = opt_writes[b] = ([], [], [])
                            entry[0].append(ix)
                            entry[1].append(iy)
                            entry[2].append(CENTER_BLOCKS)
                    if cond.blocks_physical_propagation_at(pos):
                        for b in (cz, cz + 1):
                            entry = prop_writes.get(b)
                            if entry is None:
                                entry = prop_writes[b] = ([], [], [])
                            entry[0].append(ix)
                            entry[1].append(iy)
                            entry[2].append(CENTER_BLOCKS)

        tiles_map = self._tiles
        bnd_surfaces = self._boundary_surface_uuids
        air_surfaces = self._open_air_surface_uuids
        cell_diags = self._cell_diagonals
        blocks_reg = BaseBlock._registry

        for obj_uuid, placement in self._object_placements.items():
            if placement.kind is WorldPlacementKind.BOUNDARY:
                bdir = placement.boundary_direction
                ppos = placement.position
                tall = placement.material_leaves_storey
                if not tall and bdir is not None and ppos[2] != 0:
                    bdx, bdy = CARDINAL_STEPS[CARDINAL_INDEX[bdir]]
                    open_air = (ppos[0] + bdx, ppos[1] + bdy, ppos[2]) not in tiles_map
                else:
                    open_air = False
                if tall or open_air:
                    bnd_surfaces.add(obj_uuid)
                if open_air:
                    air_surfaces.add(obj_uuid)
                if bdir is None:
                    continue
                direction = CARDINAL_INDEX[bdir]
                opp = OPPOSITE_CARDINAL[direction]
                sdx, sdy = CARDINAL_STEPS[direction]
                own_bit = 1 << (EDGE_STRUCTURED_SHIFT + direction)
                opp_bit = 1 << (EDGE_STRUCTURED_SHIFT + opp)
                has_rem = bool(placement.removed_bands)
                b_lo = placement.base_height_steps
                b_hi = placement.top_height_steps
                for support in placement.covered_supports:
                    spos = support.position
                    sx, sy = spos[0], spos[1]
                    ix, iy = sx - tx0, sy - ty0
                    nix, niy = ix + sdx, iy + sdy
                    in_s = 0 <= ix < tw and 0 <= iy < th
                    in_n = 0 <= nix < tw and 0 <= niy < th
                    if not (in_s or in_n):
                        continue
                    bands_iter = placement.band_heights(spos) if has_rem else range(b_lo, b_hi)
                    for band in bands_iter:
                        if in_s:
                            eo = opt_writes.get(band)
                            if eo is None:
                                eo = opt_writes[band] = ([], [], [])
                            eo[0].append(ix)
                            eo[1].append(iy)
                            eo[2].append(own_bit)
                            ep = prop_writes.get(band)
                            if ep is None:
                                ep = prop_writes[band] = ([], [], [])
                            ep[0].append(ix)
                            ep[1].append(iy)
                            ep[2].append(own_bit)
                        if in_n:
                            eo = opt_writes.get(band)
                            if eo is None:
                                eo = opt_writes[band] = ([], [], [])
                            eo[0].append(nix)
                            eo[1].append(niy)
                            eo[2].append(opp_bit)
                            ep = prop_writes.get(band)
                            if ep is None:
                                ep = prop_writes[band] = ([], [], [])
                            ep[0].append(nix)
                            ep[1].append(niy)
                            ep[2].append(opp_bit)
            else:
                block = blocks_reg.get(obj_uuid)
                if block is None:
                    continue
                b_opt = block.blocks_optics_at_center()
                b_prop = block.blocks_propagation()
                if not (b_opt or b_prop):
                    continue
                diag = cell_diags.get(obj_uuid)
                mask = (diag << DIAGONAL_SHIFT) if diag is not None else CENTER_BLOCKS
                has_rem = bool(placement.removed_bands)
                b_lo = placement.base_height_steps
                b_hi = placement.top_height_steps
                for support in placement.covered_supports:
                    spos = support.position
                    ix, iy = spos[0] - tx0, spos[1] - ty0
                    if not (0 <= ix < tw and 0 <= iy < th):
                        continue
                    bands_iter = placement.band_heights(spos) if has_rem else range(b_lo, b_hi)
                    for band in bands_iter:
                        if b_opt:
                            eo = opt_writes.get(band)
                            if eo is None:
                                eo = opt_writes[band] = ([], [], [])
                            eo[0].append(ix)
                            eo[1].append(iy)
                            eo[2].append(mask)
                        if b_prop:
                            ep = prop_writes.get(band)
                            if ep is None:
                                ep = prop_writes[band] = ([], [], [])
                            ep[0].append(ix)
                            ep[1].append(iy)
                            ep[2].append(mask)

        for chan in TRANSIT_CHANNELS:
            chan_bands = base_bands | per_chan_writes[chan].keys()
            local_owners = self._local_crossing_owners.get(chan, set())
            owner_cols: Set[PlanarPosition] = set()
            if local_owners:
                for cond_uuid in local_owners:
                    for px, py, _ in self._spatial_condition_positions.get(cond_uuid, ()):
                        owner_cols.add((px, py))
            layers = self._transit[chan]
            for band in sorted(chan_bands):
                arr = np.zeros((tw, th), dtype=np.uint16)
                wdata = per_chan_writes[chan].get(band)
                if wdata is not None:
                    np.bitwise_or.at(
                        arr,
                        (np.asarray(wdata[0], dtype=np.intp), np.asarray(wdata[1], dtype=np.intp)),
                        np.asarray(wdata[2], dtype=np.uint16),
                    )
                if owner_cols:
                    for ox, oy in owner_cols:
                        ix, iy = ox - tx0, oy - ty0
                        if 0 <= ix < tw and 0 <= iy < th:
                            arr[ix, iy] |= STRUCTURED_EDGES
                        for d_idx, (sdx, sdy) in enumerate(CARDINAL_STEPS):
                            nx, ny = ox + sdx - tx0, oy + sdy - ty0
                            if 0 <= nx < tw and 0 <= ny < th:
                                arr[nx, ny] |= np.uint16(1 << (EDGE_STRUCTURED_SHIFT + OPPOSITE_CARDINAL[d_idx]))
                layers[band] = CellLayer(tx0, ty0, arr)

        self._bump_sight_grids()
        self._bump_light_grid()
        self._optical_revision += 1
        self._movement_revision += 1
        self._light_revision += 1
        self._propagation_revision += 1
        for chunk in active_chunks:
            self._traversal_chunk_revisions[chunk] += 1

        if self._light_sources:
            existing_lights = [
                src for src in self._light_sources.values()
                if self._is_light_effectively_active(src) and src.revision > 0
            ]
            if existing_lights:
                self.recompute_lights_at_positions(set(self._tiles), publish=False)
            deferred = [
                src for src in self._light_sources.values()
                if self._is_light_effectively_active(src) and src.revision == 0
            ]
            if deferred:
                self._apply_lights_batch(deferred)

    @staticmethod
    def _spatial_chunk(position: WorldPosition) -> PlanarPosition:
        return position[0] // SPATIAL_CHUNK_SIZE, position[1] // SPATIAL_CHUNK_SIZE

    # ------------------------------------------------------------ cell grids (plan §6b)

    def _cover_cells(self, z: int, box: Box) -> None:
        """Grow the cell grids to cover an inclusive box (never shrinks)."""
        if z not in self._cell_exists:
            self._cell_exists[z] = CellLayer(0, 0, np.zeros((0, 0), dtype=bool))
            self._cell_light[z] = CellLayer(0, 0, np.zeros((0, 0), dtype=np.uint8))
            self._cell_obscurement[z] = CellLayer(0, 0, np.zeros((0, 0), dtype=np.uint8))
            self._cell_clear[z] = CellLayer(0, 0, np.zeros((0, 0), dtype=bool))
            self._cell_light_slots[z] = CellLayer(0, 0, np.zeros((0, 0, 1), dtype=np.uint64))
        current = self._cell_exists[z]
        if current.values.size and all(current.box[i] <= box[i] for i in (0, 1)) and all(
                current.box[i] >= box[i] for i in (2, 3)):
            return
        target = box if not current.values.size else union_box(current.box, box)
        target = (target[0] - CELL_GRID_MARGIN, target[1] - CELL_GRID_MARGIN,
                  target[2] + CELL_GRID_MARGIN, target[3] + CELL_GRID_MARGIN)
        self._cell_exists[z] = CellLayer(target[0], target[1], embed(current, target, np.dtype(bool)))
        self._cell_light[z] = CellLayer(target[0], target[1], embed(self._cell_light[z], target, np.dtype(np.uint8)))
        self._cell_obscurement[z] = CellLayer(target[0], target[1],
                                           embed(self._cell_obscurement[z], target, np.dtype(np.uint8)))
        self._cell_clear[z] = CellLayer(target[0], target[1], embed(self._cell_clear[z], target, np.dtype(bool)))
        self._cover_bands(storey(z))
        self._bump_sight_grids()
        self._bump_light_grid()
        slots = self._cell_light_slots[z]
        words = np.zeros((target[2] - target[0] + 1, target[3] - target[1] + 1, slots.values.shape[2]), dtype=np.uint64)
        if slots.values.size:
            sx0, sy0, sx1, sy1 = slots.box
            words[sx0 - target[0]:sx1 - target[0] + 1, sy0 - target[1]:sy1 - target[1] + 1] = slots.values
        self._cell_light_slots[z] = CellLayer(target[0], target[1], words)

    def _write_cells(self, positions: Iterable[WorldPosition]) -> None:
        """Write exact Tile presence/light/clear surface into its existing planar arrays."""
        exists_changed = light_changed = False
        for z, cells in split_planes(positions).items():
            if z not in self._cell_exists:
                continue
            exists, light, clear = self._cell_exists[z], self._cell_light[z], self._cell_clear[z]
            width, height = exists.values.shape
            for x, y in cells:
                tile = self._tiles.get((x, y, z))
                i, j = x - exists.x0, y - exists.y0
                if not (0 <= i < width and 0 <= j < height):
                    continue
                present = tile is not None
                level = tile.resolved_light_level.value if tile is not None else 0
                clear.values[i, j] = tile is not None and not support_surface_opaque(tile.surface)
                if exists.values[i, j] != present:
                    exists.values[i, j] = present
                    exists_changed = True
                if light.values[i, j] != level:
                    light.values[i, j] = level
                    light_changed = True
        if exists_changed:
            self._bump_sight_grids()
        if light_changed:
            self._bump_light_grid()

    def _retire_empty_planes(self, levels: Iterable[int]) -> None:
        """Drop arrays once the last real support leaves a level."""
        for z in levels:
            exists = self._cell_exists.get(z)
            if exists is None or exists.values.any():
                continue
            for layers in (self._cell_exists, self._cell_light, self._cell_obscurement, self._cell_light_slots,
                           self._cell_clear):
                layers.pop(z, None)

    def _bump_sight_grids(self) -> None:
        self._sight_grid_revision += 1

    def _bump_light_grid(self) -> None:
        self._light_grid_revision += 1

    @property
    def sight_grid_revision(self) -> int:
        """Advances with every write that changes the Tile presence or the obscurement grid."""
        return self._sight_grid_revision

    @property
    def light_grid_revision(self) -> int:
        """Advances with every write that changes the light grid."""
        return self._light_grid_revision

    @property
    def cell_exists(self) -> Dict[int, CellLayer]:
        """Tile presence over the cell box (read-only: GridMap writes it at Tile commits)."""
        return self._cell_exists

    @property
    def cell_light(self) -> Dict[int, CellLayer]:
        """Resolved objective LightLevel over the cell box (written at every illumination commit)."""
        return self._cell_light

    def _set_light_footprint(self, source: LightSourceData, affected: Dict[WorldPosition, LightLevel]) -> None:
        """One emitter slot, written only to the receiver planes it lights."""
        slot = self._light_slot_of.get(source.uuid)
        if slot is None:
            used = set(self._light_slot_of.values())
            slot = next(index for index in range(len(used) + 1) if index not in used)
            self._light_slot_of[source.uuid] = slot
        word, bit = slot // 64, np.uint64(1) << np.uint64(slot % 64)
        for added, changed in ((False, source.affected_tiles.keys() - affected.keys()),
                               (True, affected.keys() - source.affected_tiles.keys())):
            for z, cells in split_planes(changed).items():
                slots = self._cell_light_slots.get(z)
                if slots is None:
                    continue  # A removed plane has no remaining light receivers.
                if word >= slots.values.shape[2]:
                    grown = np.zeros(slots.values.shape[:2] + (word + 1,), dtype=np.uint64)
                    grown[:, :, :slots.values.shape[2]] = slots.values
                    slots = self._cell_light_slots[z] = CellLayer(slots.x0, slots.y0, grown)
                for x, y in cells:
                    if added:
                        slots.values[x - slots.x0, y - slots.y0, word] |= bit
                    else:
                        slots.values[x - slots.x0, y - slots.y0, word] &= ~bit
        source.affected_tiles = affected

    def _release_light_slot(self, source: LightSourceData) -> None:
        self._set_light_footprint(source, {})
        self._light_slot_of.pop(source.uuid, None)

    def light_slot_words(self, z: int, box: Box) -> np.ndarray:
        """The lit-slot words of a non-empty box inside the cell box, (width, height, words) uint64, as a
        read-only view: bit `slot % 64` of word `slot // 64` is set where that emitter lights the cell
        (no words while no emitter holds a slot)."""
        slots = self._cell_light_slots[z]
        if not self._light_slot_of:
            return np.zeros((box[2] - box[0] + 1, box[3] - box[1] + 1, 0), dtype=np.uint64)
        words = slots.values[box[0] - slots.x0:box[2] - slots.x0 + 1, box[1] - slots.y0:box[3] - slots.y0 + 1].view()
        words.flags.writeable = False
        return words

    def contact_cells_in_box(self, box: Box) -> List[Tuple[WorldPosition, Tuple[Tuple[UUID, ...], Tuple[UUID, ...]]]]:
        """Occupied cells in an inclusive box with their str-ordered entities and center objects."""
        min_x, min_y, max_x, max_y = box
        return [(position, row)
                for cx in range(min_x // SPATIAL_CHUNK_SIZE, max_x // SPATIAL_CHUNK_SIZE + 1)
                for cy in range(min_y // SPATIAL_CHUNK_SIZE, max_y // SPATIAL_CHUNK_SIZE + 1)
                for position, row in self._contact_candidate_cells.get((cx, cy), {}).items()
                if min_x <= position[0] <= max_x and min_y <= position[1] <= max_y]

    def boundary_sides_in_box(self, box: Box) -> List[Tuple[WorldPosition, CardinalDirection, Tuple[UUID, ...]]]:
        """Occupied boundary sides owned by Tiles in an inclusive box, with their str-ordered objects."""
        min_x, min_y, max_x, max_y = box
        return [(position, direction, identities)
                for cx in range(min_x // SPATIAL_CHUNK_SIZE, max_x // SPATIAL_CHUNK_SIZE + 1)
                for cy in range(min_y // SPATIAL_CHUNK_SIZE, max_y // SPATIAL_CHUNK_SIZE + 1)
                for position, sides in self._boundary_candidate_cells.get((cx, cy), {}).items()
                if min_x <= position[0] <= max_x and min_y <= position[1] <= max_y
                for direction, identities in sides.items() if identities]

    def contact_cells_at(self, positions: Iterable[WorldPosition],
                         ) -> List[Tuple[WorldPosition, Tuple[Tuple[UUID, ...], Tuple[UUID, ...]]]]:
        """Those of these cells that are occupied, with their str-ordered entities and center objects."""
        cells = self._contact_candidate_cells
        return [(position, row) for position in positions
                if (row := cells.get(self._spatial_chunk(position), {}).get(position)) is not None]

    def boundary_sides_at(self, positions: Iterable[WorldPosition],
                          ) -> List[Tuple[WorldPosition, CardinalDirection, Tuple[UUID, ...]]]:
        """The occupied boundary sides owned by these cells, with their str-ordered objects."""
        boundaries = self._boundary_candidate_cells
        return [(position, direction, identities) for position in positions
                for direction, identities in boundaries.get(self._spatial_chunk(position), {}).get(position, {}).items()
                if identities]

    def boundary_side_objects(self, position: WorldPosition, direction: CardinalDirection) -> Tuple[UUID, ...]:
        """The str-ordered objects on one owner Tile's side."""
        sides = self._boundary_candidate_cells.get(self._spatial_chunk(position), {}).get(position)
        return sides.get(direction, ()) if sides is not None else ()

    @property
    def optical_revision(self) -> int:
        """Return the shared ordinary-light/ordinary-sight topology revision."""
        return self._optical_revision

    @property
    def occupancy_revision(self) -> int:
        """Return the current authoritative Entity-membership revision."""
        return self._occupancy_revision

    @property
    def movement_revision(self) -> int:
        """Return the current movement-topology revision."""
        return self._movement_revision

    @property
    def connector_revision(self) -> int:
        """Return the current connector-topology revision."""
        return self._connector_revision

    @property
    def illumination_revision(self) -> int:
        """Return the current objective illumination revision."""
        return self._light_revision

    @property
    def propagation_revision(self) -> int:
        """Return the current physical-propagation topology revision."""
        return self._propagation_revision

    def commit_entity_presence(
        self,
        entity_uuid: UUID,
        old_position: Optional[WorldPosition],
        new_position: Optional[WorldPosition],
    ) -> None:
        """Commit one Entity's suspension (new is None) or restoration (old is None).

        Membership invalidates occupancy at the anchor cell. A spatial condition
        anchored to the Entity contributes only while it is present
        (`AreaCondition.contributions_active`), and that is the only way a
        presence change reaches beyond the anchor, so each such condition's own
        channels are invalidated over its footprint. Its lit-area effect is not
        re-lit here: no Entity-anchored condition blocks physical optics, which
        `SpatialCondition.validate_spatial_identity` rejects at construction.
        """
        self.commit_entity_membership(entity_uuid, old_position, new_position)
        for condition in tuple(self._spatial_conditions.values()):
            if condition.anchor_uuid == entity_uuid:
                footprint = set(self._spatial_condition_positions.get(condition.uuid, set()))
                self._refresh_optical_candidate_cells(footprint)
                self._bump_spatial_revisions(condition.spatial_channels(), footprint)

    def spatial_condition_changed(self, condition: SpatialConditionOwner) -> None:
        """Invalidate a condition's own channels after a state change that kept its footprint."""
        positions = set(self._spatial_condition_positions.get(condition.uuid, set()))
        self._write_condition_obscurement(condition, positions)
        self._bump_spatial_revisions(condition.spatial_channels(), positions)

    def commit_object_blocking(
        self,
        event: 'SpatialChangeEvent',
        channels: frozenset[SpatialChannel],
        positions: Collection[WorldPosition],
    ) -> Optional['SpatialChangeEvent']:
        """Invalidate an object's changed blocking channels, then publish its change."""
        self._bump_spatial_revisions(channels, set(positions))
        return self.publish_spatial_event(event)

    def traversal_stamp(self, box: CellBox) -> int:
        """A value that changes whenever movement topology or occupancy changes at a cell of ``box``.

        It sums the monotonic traversal counters of the chunks covering the box,
        so an equal stamp means no traversal write touched those chunks since.
        """
        counters = self._traversal_chunk_revisions
        return sum(counters.get((chunk_x, chunk_y), 0)
                   for chunk_x in range(box[0] // SPATIAL_CHUNK_SIZE, box[2] // SPATIAL_CHUNK_SIZE + 1)
                   for chunk_y in range(box[1] // SPATIAL_CHUNK_SIZE, box[3] // SPATIAL_CHUNK_SIZE + 1))

    def _advance_traversal(self, positions: Collection[WorldPosition]) -> None:
        for chunk in {self._spatial_chunk(position) for position in positions}:
            self._traversal_chunk_revisions[chunk] += 1

    def record_concealment(self, writes: Sequence[Tuple[ConcealmentHolder, Concealment]]) -> None:
        """Replace concealing conditions' records (who knows them) and invalidate, once, the paths reading
        their cells: a known hazard changes which routes avoid it. The one writer of `concealment`."""
        cells: Set[WorldPosition] = set()
        for holder, record in writes:
            learned = holder.concealment is None or record.known_by != holder.concealment.known_by
            holder.concealment = record
            if not learned or record.aspect is not ConcealedAspect.HAZARD:
                continue  # a missed search, a change of plain view or a found object moves no route
            footprint = self._spatial_condition_positions.get(holder.uuid)
            if footprint is not None:
                cells |= footprint
                continue
            block_uuid = holder.target_entity_uuid
            position = self._tiles_by_uuid.get(block_uuid) if block_uuid is not None else None
            placement = self._object_placements.get(block_uuid) if block_uuid is not None else None
            if position is not None:
                cells.add(position)
            elif placement is not None:
                cells.update(placement.positions)
        if cells:
            self._advance_traversal(cells)
            drop_reading_entries(self._path_cache, cells, "cache.drop.path")

    def invalidate_occupancy_paths(self, positions: Collection[WorldPosition]) -> None:
        """Invalidate the paths and observers reading cells whose entity blocking changed."""
        if not positions:
            return
        self._occupancy_revision += 1
        self._advance_traversal(positions)
        drop_reading_entries(self._path_cache, positions, "cache.drop.path")

    def invalidate_allegiance(self, position: Optional[WorldPosition]) -> None:
        """One creature changed faction.

        Its own searches key its faction; other searches read it at its cell
        and through every hazard it is the source of (enemy-only zones, tile and
        object conditions), which can lie anywhere, so every kept search goes.
        """
        if self._path_cache:
            record_action_count("cache.drop.path", len(self._path_cache))
            self._path_cache.clear()
        if position is not None:
            self.invalidate_occupancy_paths({position})

    def _on_perceivability_changed(self, event: Event) -> None:
        """Invalidate subjective occupancy paths when a blocker can appear or vanish.

        Perceivability is observer-relative, so a Hidden or Invisible transition
        can change which occupied cells a subjective path query may traverse
        even though authoritative occupancy did not move. The map consumes the
        spatial fact emitted by the block rather than making lower-level blocks
        import the spatial registry.
        """
        if (
            event.event_type == EventType.SPATIAL_PERCEIVABILITY_CHANGED
            and event.phase == EventPhase.DECLARATION
        ):
            self.invalidate_occupancy_paths(event.get_affected_positions())

    def _bump_spatial_revisions(
        self, channels: frozenset[SpatialChannel], positions: Collection[WorldPosition],
    ) -> None:
        """Advance channel revisions and drop the cached queries that read the changed cells.

        Every input of a cached solve is a cell-local fact (tile, center
        objects, boundary sides, spatial conditions and crossings at that cell),
        and every writer of such a fact bumps its channel over the cells it
        changed. An entry whose read box holds none of them would recompute to
        the same value, so only the others are dropped.
        """
        if self._bulk_loading or not channels or not positions:
            return
        if SpatialChannel.OPTICAL in channels:
            self._optical_revision += 1
            self._write_transits(WorldEdgeChannel.OPTICAL, positions)
            stale_reading_entries(self._fov_cache, positions)
        if SpatialChannel.MOVEMENT in channels:
            self._movement_revision += 1
            self._advance_traversal(positions)
            drop_reading_entries(self._path_cache, positions, "cache.drop.path")
        if SpatialChannel.ILLUMINATION in channels:
            self._light_revision += 1
            # The resolved light of every committed illumination change is written here.
            self._write_cells(self._tiles if positions is None else positions)
        if SpatialChannel.PROPAGATION in channels:
            self._propagation_revision += 1
            self._write_transits(WorldEdgeChannel.PROPAGATION, positions)
            drop_reading_entries(self._propagation_fov_cache, positions, "cache.drop.propagation")

    def _cover_bands(self, bands: Iterable[int]) -> None:
        """Give both transit channels a layer for these bands, every layer over the planes' union box
        (never shrinks)."""
        boxes = [layer.box for layer in self._cell_exists.values() if layer.values.size]
        if not boxes:
            return
        box = boxes[0]
        for other in boxes[1:]:
            box = union_box(box, other)
        for channel in TRANSIT_CHANNELS:
            layers = self._transit[channel]
            for band in set(bands) | layers.keys():
                current = layers.get(band)
                if current is None or current.box != box:
                    layers[band] = CellLayer(box[0], box[1],
                                             embed(current if current is not None else NO_TRANSIT, box, np.dtype(np.uint16)))

    def _index_cell_diagonal(self, placement: WorldObjectPlacement, add: bool) -> None:
        provider = BaseBlock.get(placement.object_uuid) if add else None
        world = world_cell_diagonal(provider.get_world_placement_spec().cell_diagonal if provider is not None else None,
                                    placement.orientation)
        if world is None:
            self._cell_diagonals.pop(placement.object_uuid, None)
        else:
            self._cell_diagonals[placement.object_uuid] = world

    def _column_band_diagonals(self, channel: WorldEdgeChannel, column: PlanarPosition) -> Dict[int, int]:
        """Per band, the diagonals across which a diagonal piece of this column stops the channel."""
        found: Dict[int, int] = {}
        if not self._cell_diagonals:
            return found
        optical = channel is WorldEdgeChannel.OPTICAL
        for z in self._cell_exists:
            tile = self._tiles.get((column[0], column[1], z))
            if tile is None:
                continue
            for height, members in tile.get_center_object_bands():
                for identity in members.object_uuids:
                    kind = self._cell_diagonals.get(identity)
                    block = BaseBlock.get(identity) if kind else None
                    if block is not None and (block.blocks_optics_at_center() if optical else block.blocks_propagation()):
                        found[height] = found.get(height, 0) | kind
        return found

    def _column_band_blocks(self, channel: WorldEdgeChannel, column: PlanarPosition) -> Set[int]:
        """The bands in which a centre stops the channel in this column: a wall Tile fills its storey,
        an object the bands it occupies on a support's centre, a spatial condition that physically blocks the
        channel there (an opaque wall for sight, a solid wall for effects) its storey."""
        optical = channel is WorldEdgeChannel.OPTICAL
        bands: Set[int] = set()
        for z in self._cell_exists:
            position = (column[0], column[1], z)
            tile = self._tiles.get(position)
            if tile is None:
                continue
            if tile.blocks_optics_at_center() if optical else tile.blocks_propagation():
                bands.update(storey(z))
            for height, members in tile.get_center_object_bands():
                # A diagonal piece stops the channel across its diagonal (`_column_band_diagonals`), not here.
                if any(identity not in self._cell_diagonals and (block := BaseBlock.get(identity)) is not None
                       and (block.blocks_optics_at_center() if optical else block.blocks_propagation())
                       for identity in members.object_uuids):
                    bands.add(height)
            if any(condition.blocks_physical_optics_at(position) if optical
                   else condition.blocks_physical_propagation_at(position)
                   for condition in self.get_spatial_conditions_at(position)):
                bands.update(storey(z))
        return bands

    def _mark_line_dirty(self, channel: WorldEdgeChannel, written: Box) -> None:
        """Note a written box for the channel's line store: none while the store does not exist (its first query
        builds from the current data); none when an untouched box already covers it; and the boxes it covers are
        dropped. A fixed world's notes are then at most its distinct written boxes, whatever the activity."""
        if channel not in self._line_stores:
            return
        notes = self._line_dirty[channel]
        if any(not done and boxes_cover(box, written) for box, done in notes):
            return
        notes[:] = [(box, done) for box, done in notes if not boxes_cover(written, box)]
        notes.append((written, set()))

    def _write_transits(self, channel: WorldEdgeChannel, positions: Collection[WorldPosition]) -> None:
        """Rewrite the centre bits of these positions' columns in every band, and unsettle the edges
        near them."""
        columns = sorted({(x, y) for x, y, _ in positions})
        if not columns:
            return
        self._mark_line_dirty(channel, (min(x for x, _ in columns), min(y for _, y in columns),
                                        max(x for x, _ in columns), max(y for _, y in columns)))
        blocked = [self._column_band_blocks(channel, column) for column in columns]
        diagonals = [self._column_band_diagonals(channel, column) for column in columns]
        self._cover_bands(set().union(*blocked, *diagonals))
        layers = self._transit[channel]
        if not layers:
            return
        # `_cover_bands` leaves every layer over one box: the cells and their neighbourhood index it once.
        first = next(iter(layers.values()))
        width, height = first.values.shape
        cells = np.array(columns, dtype=np.int64).reshape(-1, 2) - (first.x0, first.y0)
        own = [(i, j, bands, crossed) for (i, j), bands, crossed in zip(cells.tolist(), blocked, diagonals)
               if 0 <= i < width and 0 <= j < height]
        near = (cells[:, None, :] + _READ_OFFSETS[None, :, :]).reshape(-1, 2)
        near = near[(near[:, 0] >= 0) & (near[:, 0] < width) & (near[:, 1] >= 0) & (near[:, 1] < height)]
        near_i, near_j = near[:, 0], near[:, 1]
        for band, layer in layers.items():
            values = layer.values
            for i, j, bands, crossed in own:
                values[i, j] = ((int(values[i, j]) & ~(CENTER_BLOCKS | DIAGONAL_BITS))
                                | (CENTER_BLOCKS if band in bands else 0) | (crossed.get(band, 0) << DIAGONAL_SHIFT))
            values[near_i, near_j] &= UNSETTLE_EDGES

    def _column_sides(self, column: PlanarPosition) -> Dict[int, int]:
        """Per band, the directions (bits in CARDINAL_STEPS order) in which a boundary object occupies
        that band on this column's side, over every support of the column."""
        sides: Dict[int, int] = {}
        for z in self._cell_exists:
            position = (column[0], column[1], z)
            tile = self._tiles.get(position)
            # Only the indexed cells hold boundary objects (`_refresh_boundary_candidate_cell`).
            if tile is None or position not in self._boundary_candidate_cells.get(self._spatial_chunk(position), ()):
                continue
            for direction, side in enumerate(CARDINAL_DIRECTIONS):
                for height, members in tile.get_boundary_object_bands(side):
                    if members.object_uuids:
                        sides[height] = sides.get(height, 0) | (1 << direction)
        return sides

    def _write_structured_edges(self, cells: Collection[WorldPosition]) -> None:
        """Rewrite, in every band, the structured bits of these cells' columns, in both channels: an
        edge is structured in a band when a boundary object occupies that band on either of its sides,
        or an end holds a local crossing owner of the channel (only then can it block). A change of a
        column's sides or owners changes its own edges and its neighbors' edges toward it."""
        columns = sorted({(x, y) for x, y, _ in cells})
        read = {(x + dx, y + dy) for x, y in columns for dx, dy in ((0, 0), *CARDINAL_STEPS)}
        if read:
            written = (min(x for x, _ in read), min(y for _, y in read), max(x for x, _ in read), max(y for _, y in read))
            for channel in TRANSIT_CHANNELS:
                self._mark_line_dirty(channel, written)
        sides = {column: self._column_sides(column) for column in read}
        self._cover_bands({band for per_band in sides.values() for band in per_band})
        for channel in TRANSIT_CHANNELS:
            local = self._local_crossing_owners.get(channel, set())
            owners = {column for column in read if local and any(
                (tile := self._tiles.get((column[0], column[1], z))) is not None
                and tile.get_spatial_condition_uuids() & local for z in self._cell_exists)}
            for band, layer in self._transit[channel].items():
                width, height = layer.values.shape
                for column in columns:
                    i, j = column[0] - layer.x0, column[1] - layer.y0
                    if not (0 <= i < width and 0 <= j < height):
                        continue
                    structured = 0
                    for direction, (dx, dy) in enumerate(CARDINAL_STEPS):
                        neighbor = (column[0] + dx, column[1] + dy)
                        if (sides[column].get(band, 0) & (1 << direction)
                                or sides[neighbor].get(band, 0) & (1 << OPPOSITE_CARDINAL[direction])
                                or column in owners or neighbor in owners):
                            structured |= 1 << (EDGE_STRUCTURED_SHIFT + direction)
                    layer.values[i, j] = (int(layer.values[i, j]) & ~STRUCTURED_EDGES) | structured

    def _write_crossing_owner(self, condition_uuid: UUID, crossing_channels: frozenset[CrossingChannel],
                              footprint: Collection[WorldPosition]) -> None:
        """Record which channels a condition's crossing predicate can block: only segments touching its footprint
        (frozenset() for none, and for removal). Runs after the condition's Tile references over ``footprint`` (its
        previous and new cells) are written; an owner of a transit channel, before or after, rewrites the
        structured edges touching its footprint."""
        was_local = any(condition_uuid in self._local_crossing_owners.get(channel, set())
                        for channel in TRANSIT_CHANNELS)
        for owners in self._local_crossing_owners.values():
            owners.discard(condition_uuid)
        for channel in crossing_channels:
            self._local_crossing_owners[channel].add(condition_uuid)
        if (was_local or any(channel in crossing_channels for channel in TRANSIT_CHANNELS)) and not self._bulk_loading:
            self._write_structured_edges(cells_and_neighbors(footprint))

    def _bump_all_spatial_revisions(self, positions: Collection[WorldPosition]) -> None:
        """Advance every spatial channel revision over these cells and drop the queries reading them."""
        self._bump_spatial_revisions(frozenset({
            SpatialChannel.MOVEMENT, SpatialChannel.OPTICAL,
            SpatialChannel.ILLUMINATION, SpatialChannel.PROPAGATION,
        }), positions)

    def _path_requester_signature(
        self,
        requester_uuid: Optional[UUID],
        subjective: bool,
    ) -> Tuple[Any, ...]:
        """Every requester input a path search reads, so a kept search never outlives one.

        The requester's own traversal rules (allegiance, size
        and origin traversal, crossing rules) and, for a subjective search, the
        blockers and crossings it perceives.
        """
        requester = BaseBlock.get(requester_uuid) if requester_uuid is not None else None
        if requester is None:
            return ()
        senses = requester.get_senses() if subjective else None
        if senses is None:
            return requester.traversal_rule_inputs()
        return (
            requester.traversal_rule_inputs(),
            tuple(sorted(senses.entities, key=str)),
            tuple(sorted(senses.objects, key=str)),
            tuple(sorted(senses.spatial_effects, key=str)),
            senses.known_connectors,
        )

    @staticmethod
    def _tile_movement_costs(tile: Tile) -> Tuple[int, int, int, int]:
        """Return all four effective intrinsic traversal after-values."""
        return (
            tile.get_movement_cost(MovementMode.WALKING),
            tile.get_movement_cost(MovementMode.FLYING),
            tile.get_movement_cost(MovementMode.SWIMMING),
            tile.get_movement_cost(MovementMode.BURROWING),
        )

    def bulk_set_tiles(
        self,
        tiles_data: Iterable[Tuple[int, int, int, int, int, LightLevel, Optional[TileSurface]]],
    ) -> int:
        """Create and register a batch of tiles inside `bulk_load()` (or falls back per-tile)."""
        if not self._bulk_loading:
            count = 0
            for x, y, z, walk_cost, swim_cost, light, surface in tiles_data:
                self.set_tile(
                    x, y, z,
                    fire_event=False,
                    default_light=light,
                    walking_cost=walk_cost,
                    swimming_cost=swim_cost,
                    surface=surface,
                )
                count += 1
            return count

        count = Tile._bulk_populate_grid_tiles(
            tiles_data,
            self._tiles,
            self._tiles_by_uuid,
            self._support_columns,
            self._dirty_support_chunks,
            SPATIAL_CHUNK_SIZE,
            self.set_tile,
        )
        if count:
            self._bounds_dirty = True
        return count

    def set_tile(
        self,
        x: int,
        y: int,
        z: int,
        *,
        blocks_optics: bool = False,
        blocks_propagation: bool = False,
        name: str = "Floor",
        sprite_name: Optional[str] = None,
        surface: Optional[TileSurface] = None,
        walking_cost: int = 1,
        flying_cost: int = 1,
        swimming_cost: int = 0,
        burrowing_cost: int = 0,
        elevation_surface_kind: ElevationSurfaceKind = ElevationSurfaceKind.ORDINARY,
        slope_axis: Optional[SlopeAxis] = None,
        default_light: LightLevel = LightLevel.BRIGHT_LIGHT,
        fire_event: bool = True,
        tile: Optional[Tile] = None,
        parent_event: Optional[UUID] = None,
        require_empty: bool = False,
    ) -> Tile:
        """Set or replace a tile at a position.

        `require_empty`: the caller creates only into an empty address; a Tile authored there while this change
        was admitted (a nested author) cancels it instead of being replaced. By default a nested edit stands and
        this change commits after it.

        If tile parameter is provided, uses that tile directly (updating its position if needed).
        Otherwise creates a new Tile object with the given parameters.
        Returns the stored tile.
        """
        position = (x, y, z)
        if tile is None:
            validate_tile_creation_inputs(
                position,
                blocks_optics=blocks_optics,
                blocks_propagation=blocks_propagation,
                name=name,
                sprite_name=sprite_name,
                surface=surface,
                walking_cost=walking_cost,
                flying_cost=flying_cost,
                swimming_cost=swimming_cost,
                burrowing_cost=burrowing_cost,
                elevation_surface_kind=elevation_surface_kind,
                slope_axis=slope_axis,
                default_light=default_light,
            )
        old_tile = self._tiles.get(position)
        need_diff = old_tile is not None or (fire_event and self._events_enabled) or not self._bulk_loading
        if old_tile is not None and tile is not old_tile:
            self.validate_tile_detachment(position)
        old_illuminations, old_caps = tile_light_contributions(old_tile) if old_tile is not None else ({}, {})
        old_dimmers = tile_light_dimmers(old_tile) if old_tile is not None else frozenset()
        effect: Optional[Event] = None
        movement_changed = optics_changed = propagation_changed = illumination_changed = False
        if need_diff:
            old_costs = self._tile_movement_costs(old_tile) if old_tile else None
            old_light = old_tile.resolved_light_level if old_tile else None
            old_support = (
                (
                    old_tile.height,
                    old_tile.elevation_surface_kind,
                    old_tile.slope_axis,
                )
                if old_tile is not None
                else None
            )
            if tile is None:
                new_costs = (
                    walking_cost,
                    flying_cost,
                    swimming_cost,
                    burrowing_cost,
                )
                new_blocks_optics = blocks_optics
                new_blocks_propagation = blocks_propagation
                new_light = (
                    resolve_tile_light_level(old_tile, default_light)
                    if old_tile is not None
                    else default_light
                )
                new_support = (
                    z,
                    elevation_surface_kind,
                    slope_axis,
                )
            else:
                new_costs = self._tile_movement_costs(tile)
                new_blocks_optics = tile.blocks_optics
                new_blocks_propagation = tile.blocks_propagation_field
                new_light = (
                    resolve_tile_light_level(old_tile, tile.default_light)
                    if old_tile is not None
                    else tile.resolved_light_level
                )
                new_support = (
                    tile.height,
                    tile.elevation_surface_kind,
                    tile.slope_axis,
                )

            support_changed = old_support is None or old_support != new_support
            movement_changed = (
                old_costs is None
                or old_costs != new_costs
                or support_changed
            )
            optics_changed = (
                old_tile is None
                or old_tile.blocks_optics != new_blocks_optics
                or support_surface_opaque(old_tile.surface) != (
                    support_surface_opaque(tile.surface) if tile is not None else
                    support_surface_opaque(surface) if surface is not None else True)
            )
            propagation_changed = (
                old_tile is None
                or old_tile.blocks_propagation_field != new_blocks_propagation
            )
            illumination_changed = old_light is None or old_light != new_light
            mechanical_change = (
                movement_changed
                or optics_changed
                or propagation_changed
                or illumination_changed
            )

            if fire_event and self._events_enabled and mechanical_change:
                hint = SensesUpdateHint(
                    requires_fov=optics_changed,
                    requires_paths=movement_changed,
                    light_changed_positions=(
                        {position} if illumination_changed else None
                    ),
                    requires_light_recompute=optics_changed,
                    requires_propagation_recompute=propagation_changed,
                )
                declaration = SpatialChangeEvent.tile_changed(
                    position,
                    tile_walking_cost=new_costs[0],
                    tile_flying_cost=new_costs[1],
                    tile_swimming_cost=new_costs[2],
                    tile_burrowing_cost=new_costs[3],
                    tile_blocks_optics=new_blocks_optics,
                    tile_blocks_propagation=new_blocks_propagation,
                    new_light_level=new_light.value,
                    senses_hint=hint,
                    parent_event=parent_event,
                )
                effect = self._accept_event_effect(declaration)
                if effect is None:
                    raise ValueError("tile change was canceled")

        if require_empty and position in self._tiles:
            if effect is not None:
                effect.cancel("Tile address became occupied during admission")
            raise ValueError("Tile address became occupied during admission")
        if tile is None:
            if self._bulk_loading:
                tile = Tile._create_bulk(
                    position=position,
                    blocks_optics=blocks_optics,
                    blocks_propagation=blocks_propagation,
                    name=name,
                    sprite_name=sprite_name,
                    surface=surface,
                    walking_cost=walking_cost,
                    flying_cost=flying_cost,
                    swimming_cost=swimming_cost,
                    burrowing_cost=burrowing_cost,
                    elevation_surface_kind=elevation_surface_kind,
                    slope_axis=slope_axis,
                    default_light=default_light,
                    validate=False,
                )
            else:
                tile = Tile.create(
                    position=position,
                    blocks_optics=blocks_optics,
                    blocks_propagation=blocks_propagation,
                    name=name,
                    sprite_name=sprite_name,
                    surface=surface,
                    walking_cost=walking_cost,
                    flying_cost=flying_cost,
                    swimming_cost=swimming_cost,
                    burrowing_cost=burrowing_cost,
                    elevation_surface_kind=elevation_surface_kind,
                    slope_axis=slope_axis,
                    default_light=default_light,
                )
        else:
            tile.position = position
        if old_tile is not None:
            self._tiles_by_uuid.pop(old_tile.uuid, None)
            if old_tile is not tile:
                self._seed_replacement_tile_light(tile, old_illuminations, old_caps, old_dimmers)
        self._tiles[position] = tile
        self._tiles_by_uuid[tile.uuid] = position
        if self._bulk_loading:
            if old_tile is None:
                self._index_support_position(position)
            self._bounds_dirty = True
            if old_tile is not None and old_tile is not tile:
                release_tile_owned_movement_graph(old_tile)
            return tile
        self._cover_cells(z, (x, y, x, y))
        self._write_cells((position,))
        self._index_support_position(position)
        self._refresh_optical_candidate_cells({position})
        self._refresh_boundary_candidate_cell(position)
        self._refresh_contact_candidate_cell(position)
        self._refresh_open_air_surfaces(position)
        if tile.get_spatial_condition_uuids():
            # A detached Tile holds no references; one supplied with references brings its owners.
            self._write_structured_edges(cells_and_neighbors((position,)))
        self._bounds_dirty = True

        revision_channels: Set[SpatialChannel] = set()
        if movement_changed:
            revision_channels.add(SpatialChannel.MOVEMENT)
        if optics_changed:
            revision_channels.add(SpatialChannel.OPTICAL)
        if propagation_changed:
            revision_channels.add(SpatialChannel.PROPAGATION)
        if illumination_changed:
            revision_channels.add(SpatialChannel.ILLUMINATION)
        self._bump_spatial_revisions(frozenset(revision_channels), {position})

        if effect is not None:
            self._complete_event_effect(effect)
        elif old_tile is not tile:
            self.recompute_lights_at_position(
                position,
                parent_event=parent_event,
            )

        if old_tile is not None and old_tile is not tile:
            release_tile_owned_movement_graph(old_tile)

        return tile

    def validate_tile_detachment(self, position: WorldPosition) -> Tile:
        """Reject detachment while another live owner references the Tile."""
        tile = self._tiles.get(position)
        if tile is None:
            raise ValueError(f"Tile not found at {position}")
        if tile.get_entity_uuids():
            raise ValueError(
                f"cannot detach Tile {position} while entity occupancy is present"
            )
        if tile.active_conditions_by_uuid:
            raise ValueError(
                f"cannot detach Tile {position} while direct conditions are active"
            )
        if tile.get_spatial_condition_uuids():
            raise ValueError(
                f"cannot detach Tile {position} while spatial conditions cover it"
            )
        if tile.event_handlers:
            raise ValueError(
                f"cannot detach Tile {position} while event handlers are attached"
            )
        if tile.get_attached_light_sources():
            raise ValueError(
                f"cannot detach Tile {position} while light sources are attached"
            )
        try:
            validate_tile_owned_movement_graph(tile)
        except ValueError as error:
            raise ValueError(
                f"cannot detach Tile {position}: {error}"
            ) from error
        if any(
            any(support.tile_uuid == tile.uuid for support in placement.covered_supports)
            for placement in self._object_placements.values()
        ):
            raise ValueError(
                f"cannot detach Tile {position} while world objects are placed"
            )
        if any(
            endpoint.support_tile_uuid == tile.uuid
            for connector in self._connectors_by_uuid.values()
            for endpoint in connector.endpoints
        ):
            raise ValueError(
                f"cannot detach Tile {position} while connectors are anchored"
            )
        return tile

    @staticmethod
    def _seed_replacement_tile_light(
        tile: Tile,
        illuminations: Dict[UUID, LightLevel],
        caps: Dict[UUID, LightLevel],
        dimmers: AbstractSet[UUID],
    ) -> None:
        """Reapply detached GridMap-owned light facts to replacement support."""
        for source_uuid, level in illuminations.items():
            tile._add_illumination(source_uuid, level)
        for source_uuid, level in caps.items():
            tile._add_illumination_cap(source_uuid, level)
        for source_uuid in dimmers:
            tile._add_illumination_dimmer(source_uuid)

    def set_tile_directional_border(self, *args: Any, **kwargs: Any) -> bool:
        """Reject retired scalar side state; place a boundary structure instead."""
        raise ValueError(
            "Directional boundaries require placed boundary structures"
        )

    def _neighbor_for_direction(self, position: WorldPosition, direction: str) -> List[WorldPosition]:
        delta = {
            "north": (0, 1),
            "south": (0, -1),
            "east": (1, 0),
            "west": (-1, 0),
        }.get(direction)
        if delta is None:
            return []
        return [(position[0] + delta[0], position[1] + delta[1], position[2])]

    def remove_tile(
        self,
        x: int,
        y: int,
        z: int,
        fire_event: bool = True,
        parent_event: Optional[UUID] = None,
    ) -> bool:
        """Remove a free Tile after its detailed change is accepted."""
        position = (x, y, z)
        tile = self._tiles.get(position)
        if tile is None:
            return False
        self.validate_tile_detachment(position)

        effect: Optional[Event] = None
        if fire_event and self._events_enabled:
            declaration = SpatialChangeEvent(
                source_entity_uuid=tile.uuid,
                event_type=EventType.SPATIAL_TILE_CHANGED,
                change_type=SpatialChangeType.TILE_REMOVED,
                position=position,
                senses_hint=SensesUpdateHint(
                    requires_fov=True,
                    requires_light_recompute=True,
                    requires_paths=True,
                    requires_propagation_recompute=True,
                ),
                parent_event=parent_event,
                phase=EventPhase.DECLARATION,
                use_register=False,
            )
            effect = self._accept_event_effect(declaration)
            if effect is None:
                return False

        self._tiles_by_uuid.pop(tile.uuid, None)
        del self._tiles[position]
        support_key = (x, y // SPATIAL_CHUNK_SIZE)
        support = self._support_columns[support_key]
        support.remove(position)
        if not support:
            del self._support_columns[support_key]
            self._dirty_support_chunks.discard(support_key)
        if not self._bulk_loading:
            self._write_cells((position,))
            self._refresh_optical_candidate_cells({position})
            self._refresh_boundary_candidate_cell(position)
            self._refresh_contact_candidate_cell(position)
            self._refresh_open_air_surfaces(position)
            self._bump_all_spatial_revisions({position})
            self._retire_empty_planes((z,))
        self._bounds_dirty = True
        if effect is not None:
            self._complete_event_effect(effect)
        release_tile_owned_movement_graph(tile)
        return True

    def get_tile(self, x: int, y: int, z: int) -> Optional[Tile]:
        """Get tile at position, or None if no tile exists."""
        return self._tiles.get((x, y, z))

    def supports_at(self, x: int, y: int) -> Tuple[Tile, ...]:
        """Existing supports in one XY column, ordered by their exact Z."""
        key = (x, y // SPATIAL_CHUNK_SIZE)
        column = self._support_columns.get(key)
        if not column:
            return ()
        if key in self._dirty_support_chunks:
            column[:] = sorted(set(column))
            self._dirty_support_chunks.discard(key)
        start, end = bisect_left(column, (x, y)), bisect_left(column, (x, y + 1))
        return tuple(self._tiles[position] for position in column[start:end])

    def _index_support_position(self, position: WorldPosition) -> None:
        """Index committed support in bounded, ordered column segments."""
        key = (position[0], position[1] // SPATIAL_CHUNK_SIZE)
        support = self._support_columns.setdefault(key, [])
        if self._bulk_loading:
            support.append(position)
            self._dirty_support_chunks.add(key)
            return
        index = bisect_left(support, position)
        # A native acceptance callback can change support before the caller
        # commits. Membership follows this assignment, not its preflight state.
        if index == len(support) or support[index] != position:
            support.insert(index, position)

    def get_tile_by_uuid(self, tile_uuid: UUID) -> Optional[Tile]:
        """Get tile by UUID, or None if not found."""
        position = self._tiles_by_uuid.get(tile_uuid)
        if position:
            return self._tiles.get(position)
        return None

    def get_support_elevation_feet(
        self,
        position: WorldPosition,
    ) -> int:
        """Return the exact support elevation at one live Tile position."""
        tile = self._tiles.get(position)
        if tile is None:
            raise ValueError(f"support Tile not found at {position}")
        return position[2] * 5

    def _build_connector(
        self,
        definition: TraversalConnectorDefinition,
        *,
        connector_uuid: Optional[UUID] = None,
        revision: int = 1,
    ) -> TraversalConnector:
        """Resolve authored connector endpoints against exact live supports."""
        endpoints: List[TraversalConnectorEndpoint] = []
        for position in definition.endpoint_positions:
            tile = self._tiles.get(position)
            if tile is None:
                raise ValueError(
                    f"connector endpoint has no support Tile at {position}"
                )
            endpoints.append(
                TraversalConnectorEndpoint(
                    position=position,
                    support_tile_uuid=tile.uuid,
                    elevation_feet=tile.height * 5,
                )
            )
        return TraversalConnector.create(
            definition,
            (endpoints[0], endpoints[1]),
            connector_uuid=connector_uuid,
            revision=revision,
        )

    def validate_connector_candidate(
        self,
        definition: TraversalConnectorDefinition,
        *,
        connector_uuid: Optional[UUID] = None,
        revision: int = 1,
    ) -> TraversalConnector:
        """Return one detached connector candidate against current supports."""
        if not isinstance(definition, TraversalConnectorDefinition):
            raise TypeError("definition must be a TraversalConnectorDefinition")
        if connector_uuid is not None and type(connector_uuid) is not UUID:
            raise TypeError("connector_uuid must be a UUID or None")
        if type(revision) is not int or revision < 1:
            raise ValueError("connector revision must be a positive exact integer")
        return self._build_connector(
            definition,
            connector_uuid=connector_uuid,
            revision=revision,
        )

    def connector_supports_are_current(
        self,
        connector: TraversalConnector,
    ) -> bool:
        """Return whether both frozen support anchors still match the map."""
        return all(
            (tile := self._tiles.get(endpoint.position)) is not None
            and tile.uuid == endpoint.support_tile_uuid
            and tile.height * 5 == endpoint.elevation_feet
            and self._tiles_by_uuid.get(tile.uuid) == endpoint.position
            for endpoint in connector.endpoints
        )

    def _index_connector(self, connector: TraversalConnector) -> None:
        self._connectors_by_uuid[connector.uuid] = connector
        self._connector_uuid_by_authored_id[
            connector.authored_id
        ] = connector.uuid
        for endpoint in connector.endpoints:
            indexed = self._connector_uuids_by_endpoint[endpoint.position]
            if connector.uuid not in indexed:
                indexed.append(connector.uuid)
            indexed.sort(
                key=lambda connector_uuid: (
                    self._connectors_by_uuid[connector_uuid].authored_id,
                    str(connector_uuid),
                )
            )

    def _unindex_connector(self, connector: TraversalConnector) -> None:
        self._connectors_by_uuid.pop(connector.uuid, None)
        if (
            self._connector_uuid_by_authored_id.get(connector.authored_id)
            == connector.uuid
        ):
            self._connector_uuid_by_authored_id.pop(
                connector.authored_id,
                None,
            )
        for endpoint in connector.endpoints:
            indexed = self._connector_uuids_by_endpoint.get(endpoint.position)
            if indexed is None:
                continue
            remaining = [
                connector_uuid
                for connector_uuid in indexed
                if connector_uuid != connector.uuid
            ]
            if remaining:
                self._connector_uuids_by_endpoint[
                    endpoint.position
                ] = remaining
            else:
                self._connector_uuids_by_endpoint.pop(endpoint.position, None)

    def _connector_change_effect(
        self,
        operation: TraversalConnectorChangeOperation,
        *,
        connector_uuid: UUID,
        authored_id: str,
        old_connector: Optional[TraversalConnector],
        new_connector: Optional[TraversalConnector],
        parent_event: Optional[UUID],
    ) -> Optional[TraversalConnectorChangeEvent]:
        declaration = TraversalConnectorChangeEvent(
            source_entity_uuid=connector_uuid,
            operation=operation,
            connector_uuid=connector_uuid,
            authored_id=authored_id,
            old_connector=old_connector,
            new_connector=new_connector,
            parent_event=parent_event,
            phase=EventPhase.DECLARATION,
            use_register=False,
        )
        accepted = self._accept_event_effect(declaration)
        return cast(Optional[TraversalConnectorChangeEvent], accepted)

    def register_connector(
        self,
        definition: TraversalConnectorDefinition,
        *,
        connector_uuid: Optional[UUID] = None,
        parent_event: Optional[UUID] = None,
    ) -> Optional[TraversalConnector]:
        """Register one unique authored connector after event acceptance."""
        if definition.authored_id in self._connector_uuid_by_authored_id:
            raise ValueError(
                f"duplicate connector authored_id {definition.authored_id}"
            )
        connector = self._build_connector(
            definition,
            connector_uuid=connector_uuid,
        )
        if connector.uuid in self._connectors_by_uuid:
            raise ValueError(f"duplicate connector UUID {connector.uuid}")
        effect = (
            self._connector_change_effect(
                TraversalConnectorChangeOperation.REGISTER,
                connector_uuid=connector.uuid,
                authored_id=connector.authored_id,
                old_connector=None,
                new_connector=connector,
                parent_event=parent_event,
            )
            if self._events_enabled
            else None
        )
        if self._events_enabled and effect is None:
            return None
        if not self.connector_supports_are_current(connector):
            if effect is not None:
                effect.cancel("Connector supports changed before commit")
            return None
        self._index_connector(connector)
        self._connector_revision += 1
        if effect is not None:
            self._complete_event_effect(effect)
        return connector

    def replace_connector(
        self,
        connector_uuid: UUID,
        definition: TraversalConnectorDefinition,
        *,
        parent_event: Optional[UUID] = None,
    ) -> Optional[TraversalConnector]:
        """Replace connector mechanics while preserving runtime identity."""
        previous = self._connectors_by_uuid.get(connector_uuid)
        if previous is None:
            raise ValueError(f"unknown connector {connector_uuid}")
        if definition.authored_id != previous.authored_id:
            raise ValueError("connector replacement must preserve authored_id")
        replacement = self._build_connector(
            definition,
            connector_uuid=connector_uuid,
            revision=previous.revision + 1,
        )
        effect = self._connector_change_effect(
            TraversalConnectorChangeOperation.REPLACE,
            connector_uuid=connector_uuid,
            authored_id=previous.authored_id,
            old_connector=previous,
            new_connector=replacement,
            parent_event=parent_event,
        )
        if effect is None:
            return None
        if (
            self._connectors_by_uuid.get(connector_uuid) is not previous
            or not self.connector_supports_are_current(replacement)
        ):
            effect.cancel("Connector changed before replacement commit")
            return None
        self._unindex_connector(previous)
        self._index_connector(replacement)
        self._connector_revision += 1
        self._complete_event_effect(effect)
        return replacement

    def set_connector_enabled(
        self,
        connector_uuid: UUID,
        enabled: bool,
        *,
        parent_event: Optional[UUID] = None,
    ) -> Optional[TraversalConnector]:
        """Enable or disable one connector through its replacement boundary."""
        if type(enabled) is not bool:
            raise TypeError("enabled must be an exact bool")
        previous = self._connectors_by_uuid.get(connector_uuid)
        if previous is None:
            raise ValueError(f"unknown connector {connector_uuid}")
        if previous.enabled is enabled:
            return previous
        definition = previous.definition().model_copy(
            update={"enabled": enabled}
        )
        operation = (
            TraversalConnectorChangeOperation.ENABLE
            if enabled
            else TraversalConnectorChangeOperation.DISABLE
        )
        replacement = self._build_connector(
            definition,
            connector_uuid=connector_uuid,
            revision=previous.revision + 1,
        )
        effect = self._connector_change_effect(
            operation,
            connector_uuid=connector_uuid,
            authored_id=previous.authored_id,
            old_connector=previous,
            new_connector=replacement,
            parent_event=parent_event,
        )
        if effect is None:
            return None
        if (
            self._connectors_by_uuid.get(connector_uuid) is not previous
            or not self.connector_supports_are_current(replacement)
        ):
            effect.cancel("Connector changed before state commit")
            return None
        self._unindex_connector(previous)
        self._index_connector(replacement)
        self._connector_revision += 1
        self._complete_event_effect(effect)
        return replacement

    def remove_connector(
        self,
        connector_uuid: UUID,
        *,
        parent_event: Optional[UUID] = None,
    ) -> bool:
        """Remove one connector after its accepted typed lifecycle."""
        previous = self._connectors_by_uuid.get(connector_uuid)
        if previous is None:
            return False
        effect = self._connector_change_effect(
            TraversalConnectorChangeOperation.REMOVE,
            connector_uuid=connector_uuid,
            authored_id=previous.authored_id,
            old_connector=previous,
            new_connector=None,
            parent_event=parent_event,
        )
        if effect is None:
            return False
        if self._connectors_by_uuid.get(connector_uuid) is not previous:
            effect.cancel("Connector changed before removal commit")
            return False
        self._unindex_connector(previous)
        self._connector_revision += 1
        self._complete_event_effect(effect)
        return True

    def get_connector(
        self,
        connector_uuid: UUID,
    ) -> Optional[TraversalConnector]:
        return self._connectors_by_uuid.get(connector_uuid)

    def get_connector_by_authored_id(
        self,
        authored_id: str,
    ) -> Optional[TraversalConnector]:
        connector_uuid = self._connector_uuid_by_authored_id.get(authored_id)
        return (
            self._connectors_by_uuid.get(connector_uuid)
            if connector_uuid is not None
            else None
        )

    def get_connectors_at(
        self,
        position: WorldPosition,
    ) -> Tuple[TraversalConnector, ...]:
        return tuple(
            self._connectors_by_uuid[connector_uuid]
            for connector_uuid in self._connector_uuids_by_endpoint.get(
                position,
                (),
            )
            if connector_uuid in self._connectors_by_uuid
        )

    def get_all_connectors(self) -> Tuple[TraversalConnector, ...]:
        return tuple(
            sorted(
                self._connectors_by_uuid.values(),
                key=lambda connector: (
                    connector.authored_id,
                    str(connector.uuid),
                ),
            )
        )

    def connector_movement_cost(
        self, connector: TraversalConnector, source: WorldPosition,
        requester_uuid: UUID, size: Size, *, subjective: bool = False,
        ignore_difficult_terrain: bool = False,
    ) -> Optional[int]:
        """Resolve an aperture's actual admission and ordinary terrain cost."""
        if subjective:
            observer = BaseBlock.get(requester_uuid)
            knowledge = observer.get_senses() if observer is not None else None
            if knowledge is None or (connector.uuid, connector.revision) not in knowledge.known_connectors:
                return None
        if connector.owner_uuid is not None:
            owner = BaseBlock.get(connector.owner_uuid)
            if owner is None or not owner.is_active or self.get_object_placement(owner.uuid) is None:
                return None
        aperture = connector.aperture
        if aperture is None:
            return connector.movement_cost_feet
        first, second = connector.endpoints
        if source == first.position:
            destination = second.position
        elif source == second.position and connector.bidirectional:
            destination = first.position
        else:
            return None
        frame = BaseBlock.get(aperture.frame_uuid)
        placement = self.get_object_placement(aperture.frame_uuid)
        if (frame is None or not frame.is_active or placement is None
                or (aperture.requires_open and frame.get_spatial_open_state() is not True)
                or tuple(Size).index(size) > tuple(Size).index(aperture.maximum_size)
                or not self.connector_supports_are_current(connector)):
            return None
        requester = BaseBlock.get(requester_uuid)
        senses = requester.get_senses() if requester is not None else None
        if subjective and (senses is None or frame.uuid not in senses.objects):
            return None
        edge = self.get_world_edge(source, destination)
        if not any(c.provider_uuid == frame.uuid for c in
                   (*edge.exit_contributions, *edge.entry_contributions)):
            return None
        if (not self._elevation_transition_allows(source, destination, MovementMode.WALKING)
                or not self._world_edge_channel_allows(
                    edge, WorldEdgeChannel.MOVEMENT, requester_uuid=requester_uuid,
                    subjective=subjective, ignored_provider_uuids=frozenset({frame.uuid}))):
            return None
        cost = self.movement_edge_cost_units(source, destination, MovementMode.WALKING,
            ignore_difficult_terrain=ignore_difficult_terrain)
        return math.ceil(cost * 5 * aperture.movement_cost_multiplier) if cost > 0 else None

    def remove_object_connectors(self, object_uuid: UUID, parent_event: Optional[UUID] = None) -> None:
        """An absent or destroyed frame cannot leave an active passage behind."""
        for connector in self.get_all_connectors():
            if connector.owner_uuid == object_uuid or (connector.aperture is not None and connector.aperture.frame_uuid == object_uuid):
                self.remove_connector(connector.uuid, parent_event=parent_event)

    def set_tile_elevation(
        self,
        position: WorldPosition,
        *,
        height: int,
        surface_kind: ElevationSurfaceKind,
        slope_axis: Optional[SlopeAxis],
        parent_event: Optional[UUID] = None,
    ) -> bool:
        """Commit one validated support tuple through its typed lifecycle."""
        tile = self.validate_tile_elevation_change(
            position,
            height=height,
            surface_kind=surface_kind,
            slope_axis=slope_axis,
        )
        previous = (
            tile.height,
            tile.elevation_surface_kind,
            tile.slope_axis,
        )
        candidate = (height, surface_kind, slope_axis)
        if previous == candidate:
            return False
        effect: Optional[Event] = None
        if self._events_enabled:
            declaration = TileElevationChangeEvent(
                source_entity_uuid=tile.uuid,
                target_entity_uuid=tile.uuid,
                position=position,
                tile_uuid=tile.uuid,
                old_height_steps=tile.height,
                new_height_steps=height,
                old_surface_kind=tile.elevation_surface_kind,
                new_surface_kind=surface_kind,
                old_slope_axis=tile.slope_axis,
                new_slope_axis=slope_axis,
                parent_event=parent_event,
                phase=EventPhase.DECLARATION,
                use_register=False,
            )
            effect = self._accept_event_effect(declaration)
            if effect is None:
                return False
        if (
            self._tiles.get(position) is not tile
            or self._tiles_by_uuid.get(tile.uuid) != position
            or (
                tile.height,
                tile.elevation_surface_kind,
                tile.slope_axis,
            )
            != previous
        ):
            if effect is not None:
                effect.cancel(
                    "Tile support changed before elevation could commit"
                )
            return False
        # An admission handler can move a creature or attach geometry while the
        # edit is being considered. Recheck the support immediately before commit.
        try:
            self.validate_tile_elevation_change(
                position, height=height, surface_kind=surface_kind, slope_axis=slope_axis)
        except ValueError as error:
            if effect is not None:
                effect.cancel(str(error))
            return False
        destination = (position[0], position[1], height)
        if destination != position:
            del self._tiles[position]
            self._tiles[destination] = tile
            self._tiles_by_uuid[tile.uuid] = destination
            tile.position = destination
            column = self._support_columns[(position[0], position[1] // SPATIAL_CHUNK_SIZE)]
            column.remove(position)
            self._index_support_position(destination)
            self._rekey_tile_dependents(tile, position, destination)
            if not self._bulk_loading:
                self._cover_cells(height, (*position[:2], *position[:2]))
                self._write_cells((position, destination))
                self._refresh_optical_candidate_cells({position, destination})
                for changed in (position, destination):
                    self._refresh_boundary_candidate_cell(changed)
                    self._refresh_contact_candidate_cell(changed)
                    self._refresh_open_air_surfaces(changed)
        tile.elevation_surface_kind = surface_kind
        tile.slope_axis = slope_axis
        if self._bulk_loading:
            self._bounds_dirty = True
            return True
        self._bump_all_spatial_revisions({position, destination})
        self._retire_empty_planes((position[2],))
        if destination != position:
            for source in tuple(self._light_sources.values()):
                if source.position == position:
                    self.move_light_source(source.uuid, destination,
                        parent_event=effect.uuid if effect is not None else parent_event)
        if effect is not None:
            self._complete_event_effect(effect)
        else:
            self.recompute_lights_at_positions({position, destination}, publish=False)
        return True

    def validate_tile_elevation_change(
        self,
        position: WorldPosition,
        *,
        height: int,
        surface_kind: ElevationSurfaceKind,
        slope_axis: Optional[SlopeAxis],
    ) -> Tile:
        """Validate one support edit before its authoring root is declared."""
        validate_elevation_surface_tuple(height, surface_kind, slope_axis)
        tile = self._tiles.get(position)
        if tile is None:
            raise ValueError(f"cannot set elevation on missing Tile {position}")
        destination = (position[0], position[1], height)
        if destination != position and destination in self._tiles:
            raise ValueError(f"support already exists at {destination}")
        if height != tile.height and tile.get_entity_uuids():
            raise ValueError("cannot change support height while a creature occupies it")
        if height != tile.height and any(
            any(support.tile_uuid == tile.uuid for support in placement.covered_supports)
            for placement in self._object_placements.values()
        ):
            raise ValueError(
                "cannot change support height while objects are placed"
            )
        if height != tile.height and self._connector_uuids_by_endpoint.get(
            position
        ):
            raise ValueError(
                "cannot change support height while a connector is anchored"
            )
        return tile

    def _rekey_tile_dependents(self, tile: Tile, previous: WorldPosition, current: WorldPosition) -> None:
        """Rename retained ownership after admission; never remove/reapply its mechanics."""
        for condition in tile.active_conditions_by_uuid.values():
            condition.rekey_support_position(previous, current)
        for condition in self._spatial_conditions.values():
            condition.rekey_support_position(previous, current)
            positions = self._spatial_condition_positions[condition.uuid]
            if previous in positions:
                positions = (positions - {previous}) | {current}
                self._spatial_condition_positions[condition.uuid] = positions
                self._write_condition_footprint(condition, positions, {previous, current}, condition.crossing_channels)
        for field in self._residue_fields.values():
            if previous in field.cells:
                field.cells = (field.cells - {previous}) | {current}
        EventQueue.rekey_spatial_position(previous, current)
        # The Tile carries its current illumination. Rename the receiver in
        # each emitter before recomputation so that contribution can be removed.
        for source in self._light_sources.values():
            if previous in source.affected_tiles:
                affected = dict(source.affected_tiles)
                affected[current] = affected.pop(previous)
                self._set_light_footprint(source, affected)

    def has_tile(self, x: int, y: int, z: int) -> bool:
        """Check if a tile exists at position."""
        return (x, y, z) in self._tiles

    def is_walkable(self, x: int, y: int, z: int, mode: MovementMode = MovementMode.WALKING) -> bool:
        """
        Check if position is walkable based on tile movement cost.

        Uses the new movement cost system - a tile is walkable if its
        movement cost for the given mode is > 0.

        Does NOT consider entity occupancy - use is_walkable_for() for that.
        """
        tile = self._tiles.get((x, y, z))
        if tile is None:
            return False
        return not tile.blocks_walking(mode=mode)

    def set_spatial_condition_positions(
        self,
        *,
        condition: SpatialConditionOwner,
        layer: SpatialEffectLayer,
        occupancy_policy: SpatialEffectOccupancyPolicy,
        positions: Set[WorldPosition],
        crossing_channels: frozenset[CrossingChannel] = frozenset(),
    ) -> None:
        """Commit one independent condition's complete Tile footprint.

        The condition's declared spatial channels are invalidated over the
        previous and the new cells.
        """
        normalized = set(positions)
        self.validate_spatial_condition_positions(
            condition=condition,
            layer=layer,
            occupancy_policy=occupancy_policy,
            positions=normalized,
        )
        previous_layer = self._spatial_condition_layers.get(condition.uuid)
        previous_positions = self._spatial_condition_positions.get(
            condition.uuid,
            set(),
        )
        if previous_layer is not None:
            for position in previous_positions - normalized:
                self._tiles[position].remove_spatial_condition_reference(
                    condition.uuid,
                    previous_layer,
                )
            if previous_layer is not layer:
                for position in previous_positions & normalized:
                    self._tiles[position].remove_spatial_condition_reference(
                        condition.uuid,
                        previous_layer,
                    )
        self._spatial_conditions[condition.uuid] = condition
        if condition.has_dynamic_propagation_boundary():
            self._dynamic_boundary_conditions.add(condition.uuid)
        else:
            self._dynamic_boundary_conditions.discard(condition.uuid)
        self._spatial_condition_layers[condition.uuid] = layer
        self._spatial_condition_positions[condition.uuid] = normalized
        for position in normalized:
            self._tiles[position].add_spatial_condition_reference(
                condition.uuid,
                layer,
            )
        self._write_condition_footprint(condition, normalized, previous_positions | normalized, crossing_channels)
        channels = condition.spatial_channels()
        self._bump_spatial_revisions(channels, previous_positions | normalized)
        if SpatialChannel.OPTICAL in channels and not self._bulk_loading:
            # Footprint commits run inside their install/move group, which publishes light.
            self.recompute_lights_at_positions(previous_positions | normalized)

    def _write_condition_footprint(self, condition: SpatialConditionOwner, normalized: Set[WorldPosition],
                                   changed: Set[WorldPosition], crossing_channels: frozenset[CrossingChannel]) -> None:
        if not self._bulk_loading:
            self._refresh_optical_candidate_cells(changed)
        self._write_crossing_owner(condition.uuid, crossing_channels, changed)
        footprints = self._condition_footprints[condition.uuid] = {
            z: cells_layer(cells, True) for z, cells in split_planes(normalized).items()}
        footprint_cells = self._condition_footprint_cells[condition.uuid] = {}
        for z, footprint in footprints.items():
            cell_xs, cell_ys = np.nonzero(footprint.values)
            footprint_cells[z] = (cell_xs + footprint.x0, cell_ys + footprint.y0)
        self._write_condition_obscurement(condition, normalized)

    def residue_field(self, residue_id: str) -> Optional[ResidueFieldState]:
        """This map's one field for a material, if any of it was deposited."""
        return self._residue_fields.get(residue_id)

    def install_residue_field(self, field: ResidueFieldState) -> None:
        """Own a material's field for the lifetime of this map's tiles."""
        if field.residue_id in self._residue_fields:
            raise ValueError(f"Residue field {field.residue_id} already exists")
        self._residue_fields[field.residue_id] = field

    def publish_tiles_state_changed(
        self, changes: Collection[KeyedTileChange], *, source_entity_uuid: UUID,
        parent_event: Optional[UUID] = None,
    ) -> Optional[SpatialChangeEvent]:
        """One inert keyed fact for many tiles, without invalidating traversal."""
        changed = self._existing_keyed_changes(changes)
        if not changed:
            return None
        return self.publish_committed_spatial_event(SpatialChangeEvent.tiles_changed(
            changed, source_entity_uuid=source_entity_uuid, parent_event=parent_event, inert=True))

    def commit_tile_mechanics(
        self,
        changes: Collection[KeyedTileChange],
        *,
        source_entity_uuid: UUID,
        parent_event: Optional[UUID] = None,
        publish: bool = True,
    ) -> Optional[SpatialChangeEvent]:
        """Invalidate traversal at the write and return one keyed fact for every changed Tile.

        Owners of Tile movement contributions call this once per batch, right
        after their writes, with the keys they changed. With ``publish=False``
        the caller publishes the returned fact later (removal publications keep
        their committed order).
        """
        changed = self._existing_keyed_changes(changes)
        if not changed:
            return None
        self._bump_spatial_revisions(frozenset({SpatialChannel.MOVEMENT}), {change.position for change in changed})
        fact = SpatialChangeEvent.tiles_changed(changed, source_entity_uuid=source_entity_uuid,
            parent_event=parent_event)
        return self.publish_committed_spatial_event(fact) if publish else fact

    def _existing_keyed_changes(self, changes: Collection[KeyedTileChange]) -> Tuple[KeyedTileChange, ...]:
        """One writer's keyed changes on existing tiles, in cell order."""
        return tuple(sorted((change for change in changes if change.position in self._tiles),
                            key=lambda change: change.position))

    def _keyed_tile_change_after(self, change: KeyedTileChange) -> KeyedTileChange:
        """The same keys, with the tile's after-values read now (plan Q4 (W))."""
        if change.fields.keys() - {"walking_cost", "condition_names"}:
            raise ValueError(f"No completion reader for tile fields {sorted(change.fields)}")
        tile = self._tiles[change.position]
        fields: KeyedTileFields = {}
        if "walking_cost" in change.fields:
            fields["walking_cost"] = tile.get_movement_cost(MovementMode.WALKING)
        if "condition_names" in change.fields:
            fields["condition_names"] = tile.condition_names()
        return KeyedTileChange(position=change.position, fields=fields, residues=tuple(
            KeyedResidueChange(residue_id=row.residue_id, contribution_index=row.contribution_index,
                               state=tile.residue_state(row.residue_id)) for row in change.residues))

    def validate_spatial_condition_positions(
        self,
        *,
        condition: SpatialConditionOwner,
        layer: SpatialEffectLayer,
        occupancy_policy: SpatialEffectOccupancyPolicy,
        positions: Set[WorldPosition],
    ) -> None:
        """Validate a complete independent footprint without mutation."""
        normalized = set(positions)
        if not normalized and not (condition.anchor_uuid is not None
                and self._spatial_conditions.get(condition.uuid) is condition):
            raise ValueError("Spatial condition footprint cannot be empty")
        if any(position not in self._tiles for position in normalized):
            raise ValueError(
                "Spatial condition positions must identify existing tiles"
            )
        existing = self._spatial_conditions.get(condition.uuid)
        if existing is not None and existing is not condition:
            raise ValueError(
                f"Spatial condition UUID {condition.uuid} is already active"
            )
        if occupancy_policy is SpatialEffectOccupancyPolicy.EXCLUSIVE_TRANSFORMING:
            for position in normalized:
                occupants = self._tiles[position].get_spatial_condition_uuids(
                    layer,
                ) - {condition.uuid}
                if occupants:
                    raise ValueError(
                        f"{layer.value} cell {position} already has a condition"
                    )

    def remove_spatial_condition(self, condition_uuid: UUID, *, parent_event: Optional[UUID] = None,
                                 publish_light: bool = True) -> Optional[SpatialChangeEvent]:
        """Remove one condition from GridMap and every Tile, invalidating its channels there.

        A condition that blocked physical optics shadowed light: the sources whose
        lit-area solve read its cells are re-lit here, as at its commit. Their
        light fact is published (or held by the open group); with
        ``publish_light=False`` it is returned for the caller's own publication.
        """
        layer = self._spatial_condition_layers.pop(condition_uuid, None)
        positions = self._spatial_condition_positions.pop(
            condition_uuid,
            set(),
        )
        if layer is not None:
            for position in positions:
                tile = self._tiles.get(position)
                if tile is not None:
                    tile.remove_spatial_condition_reference(
                        condition_uuid,
                        layer,
                    )
        condition = self._spatial_conditions.pop(condition_uuid, None)
        self._dynamic_boundary_conditions.discard(condition_uuid)
        obscurement = self._obscurement_layers.pop(condition_uuid, None)
        self._obscurement_active.pop(condition_uuid, None)
        if obscurement is not None:
            for z, layer in obscurement.items():
                self._derive_obscurement(z, layer.box)
        self._condition_footprints.pop(condition_uuid, None)
        self._condition_footprint_cells.pop(condition_uuid, None)
        if not self._bulk_loading:
            self._refresh_optical_candidate_cells(positions)
        self._write_crossing_owner(condition_uuid, frozenset(), positions)
        if condition is None:
            return None
        channels = condition.spatial_channels()
        self._bump_spatial_revisions(channels, positions)
        if SpatialChannel.OPTICAL not in channels or self._bulk_loading:
            return None
        if publish_light:
            self.recompute_lights_at_positions(positions, parent_event=parent_event)
            return None
        changed = self.recompute_lights_at_positions(positions, parent_event=parent_event, publish=False)
        return self.snapshot_light_change(sorted(changed), parent_event=parent_event)

    def get_spatial_condition_positions(
        self,
        condition_uuid: UUID,
    ) -> Set[WorldPosition]:
        """Return the authoritative footprint for one condition."""
        return set(self._spatial_condition_positions.get(condition_uuid, set()))

    def has_spatial_condition(self, condition_uuid: UUID) -> bool:
        """Return whether the exact condition is active on this map."""
        return condition_uuid in self._spatial_conditions

    def get_spatial_condition(
        self,
        condition_uuid: UUID,
    ) -> Optional[SpatialConditionOwner]:
        """Return one exact active independent condition."""
        return self._spatial_conditions.get(condition_uuid)

    def get_spatial_condition_uuids_at(
        self,
        position: WorldPosition,
        *,
        layer: Optional[SpatialEffectLayer] = None,
    ) -> Set[UUID]:
        """Return active independent-condition UUIDs at one Tile."""
        # The committed candidate union includes every spatial condition, not
        # just optical contributors. Empty cells need no Tile set reconstruction.
        if position not in self._optical_candidate_cells.get(self._spatial_chunk(position), ()):
            return set()
        tile = self._tiles.get(position)
        if tile is None:
            return set()
        return tile.get_spatial_condition_uuids(layer)

    def get_spatial_conditions_at(
        self,
        position: WorldPosition,
        *,
        layer: Optional[SpatialEffectLayer] = None,
    ) -> List[SpatialConditionOwner]:
        """Resolve active independent conditions at one Tile."""
        conditions: List[SpatialConditionOwner] = []
        for condition_uuid in sorted(
            self.get_spatial_condition_uuids_at(position, layer=layer),
            key=str,
        ):
            condition = self._spatial_conditions.get(condition_uuid)
            if condition is None:
                raise RuntimeError(
                    "Tile references a spatial condition missing from GridMap: "
                    f"{condition_uuid}",
                )
            conditions.append(condition)
        return conditions

    def get_spatial_conditions(self) -> List[SpatialConditionOwner]:
        """Return every active independent condition once."""
        return [
            self._spatial_conditions[condition_uuid]
            for condition_uuid in sorted(self._spatial_conditions, key=str)
        ]

    def is_position_hazardous_for(self, x: int, y: int, z: int,
                                  entity_uuid: Optional[UUID] = None, *,
                                  occupancy_layer: OccupancyLayer = OccupancyLayer.GROUND) -> bool:
        """Return whether tile or placed-object hazards affect an entity."""
        tile = self.get_tile(x, y, z)
        if tile is not None and tile.is_hazardous_for(entity_uuid, occupancy_layer=occupancy_layer):
            return True

        for obj_uuid in self.get_objects_at((x, y, z)):
            obj = BaseBlock.get(obj_uuid)
            if obj is not None and obj.is_hazardous_for(entity_uuid, occupancy_layer=occupancy_layer):
                return True

        # A spatial condition's hazard rule is objective; a hidden one threatens only those who know it.
        requester = BaseBlock.get(entity_uuid) if entity_uuid is not None else None
        for condition in self.get_spatial_conditions_at((x, y, z)):
            if condition.is_hazardous_for(entity_uuid, occupancy_layer=occupancy_layer) and (
                    requester is None or knows(condition.concealment, requester.faction, requester.uuid)):
                return True

        return False

    def has_any_hazards(self) -> bool:
        """Return whether any tile or placed object currently declares a hazard."""
        # Independent area conditions are checked once below; resolving them
        # through every covered tile would repeatedly rebuild the same maps.
        for tile in self._tiles.values():
            if any(condition.hazard_filter is not None for condition in tile.active_conditions.values()):
                return True
        for obj in self.get_objects_with_conditions():
            if any(condition.hazard_filter is not None for condition in obj.active_conditions.values()):
                return True
        for condition in self.get_spatial_conditions():
            if condition.hazard_filter is not None:
                return True
        # A hazardous material's field carries its one entry handler.
        return any(field.entry_handler_uuid is not None for field in self._residue_fields.values())

    def is_walkable_for(self, x: int, y: int, z: int, requesting_entity_uuid: Optional[UUID] = None,
                        mode: MovementMode = MovementMode.WALKING,
                        walk_in_danger: bool = True,
                        subjective: bool = False,
                        collision_blocked: CellLayer = NO_CELLS_LAYER) -> bool:
        """Check whether a position is walkable for a specific entity.

        Considers:
        1. Tile must exist and be walkable for the given movement mode
        2. Position must not be occupied by another blocking entity
        3. If walk_in_danger=False, hazardous positions are treated as unwalkable

        Uses polymorphic dispatch: BaseBlock.get(uuid).blocks_walking() routes
        to Entity, Tile, or future item overrides. GridMap stays type-unaware.
        """
        if not self.is_walkable(x, y, z, mode):
            return False

        for entity_uuid in self.get_entities_at((x, y, z)):
            block = BaseBlock.get(entity_uuid)
            if block is not None and block.blocks_walking(requesting_entity_uuid, mode):
                if subjective and requesting_entity_uuid is not None:
                    requester = BaseBlock.get(requesting_entity_uuid)
                    senses = requester.get_senses() if requester is not None else None
                    if senses is not None and entity_uuid not in senses.entities:
                        continue
                return False

        # A centre object stops a body standing here only in the body's band (`body_bands`): one raised above
        # it, such as a mounted wall, is passed under.
        for obj_uuid in self.get_center_objects_at((x, y, z), z):
            block = BaseBlock.get(obj_uuid)
            if block is not None and block.blocks_walking(requesting_entity_uuid, mode):
                if subjective and requesting_entity_uuid is not None:
                    requester = BaseBlock.get(requesting_entity_uuid)
                    senses = requester.get_senses() if requester is not None else None
                    if senses is not None and obj_uuid not in senses.objects:
                        continue
                return False

        for condition in self.get_spatial_conditions_at((x, y, z)):
            if condition.blocks_walking_at(
                (x, y, z),
                requesting_entity_uuid,
                mode,
            ):
                return False

        if not walk_in_danger:
            if self.is_position_hazardous_for(x, y, z, requesting_entity_uuid):
                return False

        if layer_value(collision_blocked, (x, y, z)):
            return False

        return True

    def is_blocking_optics(self, x: int, y: int, z: int) -> bool:
        """Return whether a Tile center blocks ordinary light and sight.

        Every input (tile, center objects, conditions at this cell) changes only
        with an optical bump over this cell, which rewrites the kept answer.
        """
        return self._center_blocks_at(WorldEdgeChannel.OPTICAL, (x, y, z))

    def _center_blocks_at(self, channel: WorldEdgeChannel, position: WorldPosition) -> bool:
        """Whether a centre stops the channel in a support's cell (a per-cell reader, not a line): a cell
        without a Tile blocks, else a centre owner in either band of the support's storey (Z, Z + 1), a diagonal
        piece included (a line reads its diagonal; a cell's spread cannot pass half of it)."""
        exists = self._cell_exists.get(position[2])
        if exists is None:
            return True
        i, j = position[0] - exists.x0, position[1] - exists.y0
        width, height = exists.values.shape
        if not (0 <= i < width and 0 <= j < height) or not exists.values[i, j]:
            return True
        for band in storey(position[2]):
            layer = self._transit[channel].get(band)
            if layer is None:
                continue
            i, j = position[0] - layer.x0, position[1] - layer.y0
            width, height = layer.values.shape
            if 0 <= i < width and 0 <= j < height and layer.values[i, j] & (CENTER_BLOCKS | DIAGONAL_BITS):
                return True
        return False

    def _settled_edge(self, channel: WorldEdgeChannel, start: Tuple[int, int, int], direction: int) -> bool:
        """Whether the channel's crossing of the edge from column (start[0], start[1]) toward
        CARDINAL_STEPS[direction] blocks in band start[2]: the settled answer, else its predicate's,
        settled in that band's transit layer."""
        layer = self._transit[channel][start[2]]
        i, j = start[0] - layer.x0, start[1] - layer.y0
        width, height = layer.values.shape
        if not (0 <= i < width and 0 <= j < height):
            raise ValueError(f"transit edge start {start} lies outside the cell box")
        bits = int(layer.values[i, j])
        blocked_bit = 1 << (EDGE_BLOCKED_SHIFT + direction)
        if bits & (1 << direction):
            return bool(bits & blocked_bit)
        blocked = self._band_edge_blocks(channel, start, direction)
        layer.values[i, j] = (bits & ~blocked_bit) | (1 << direction) | (blocked_bit if blocked else 0)
        return blocked

    def _entered_sections(self, channel: CrossingChannel, cell: PlanarPosition,
                          band: Optional[int] = None) -> frozenset[UUID]:
        """The sections of local crossing owners of the channel standing at the centre of the cell (in `band`,
        else in any band), over every support of its column: a step into the cell reaches their face (all
        of them where two panels meet), so they are that step's terminal providers."""
        local = self._local_crossing_owners.get(channel)
        if not local:
            return frozenset()
        return frozenset(identity for tile in self.supports_at(*cell)
                         for owner in tile.get_spatial_condition_uuids() & local
                         for identity in self._spatial_conditions[owner].crossing_provider_uuids()
                         if identity in tile.get_center_object_uuids(band))

    def _storey_edge_blocks(self, channel: WorldEdgeChannel, position: WorldPosition, direction: int) -> bool:
        """Whether the edge from a support's cell blocks the channel in either band of the support's storey (a
        per-cell reader, not a line: a spread over the floor meets any owner standing in its storey)."""
        return any(self._settled_edge(channel, (position[0], position[1], band), direction)
                   for band in storey(position[2]))

    def _band_crossing_blocks(self, channel: CrossingChannel, cell: PlanarPosition, direction: int, band: int,
                              requester_uuid: Optional[UUID] = None, *, subjective: bool = False,
                              terminal_provider_uuids: AbstractSet[UUID] = frozenset()) -> bool:
        """Whether a crossing owner (a spell wall) stops the line's step from `cell` toward
        CARDINAL_STEPS[direction] in `band`: the owner is asked between the two cells of the support plane
        whose sample falls in that band (Z = band - 1), a body on that line as carried in its band (`arc`). The
        sections in the entered cell that the left cell
        does not hold are the step's terminal providers: the step reaches their face, so their shell does not
        stop it; a step leaving a section's cell, or running along it into another of its cells, is stopped.
        Every line reads spell walls this way: sight, effects, light, reach and shots."""
        step_x, step_y = CARDINAL_STEPS[direction]
        entered = (cell[0] + step_x, cell[1] + step_y)
        faces = self._entered_sections(channel, entered, band) - self._entered_sections(channel, cell, band)
        return not self.spatial_crossing_allows(
            (cell[0], cell[1], band - 1), (*entered, band - 1), channel, requester_uuid, subjective=subjective,
            terminal_provider_uuids=terminal_provider_uuids | faces, arc=True)

    def _band_edge_blocks(self, channel: WorldEdgeChannel, start: Tuple[int, int, int], direction: int) -> bool:
        """The edge predicate in one band: a boundary object occupying that band on either side, over
        every support of both columns, whose structure blocks the channel; else a crossing owner in that
        band (`_band_crossing_blocks`)."""
        x, y, band = start
        step_x, step_y = CARDINAL_STEPS[direction]
        sides = ((x, y, CARDINAL_DIRECTIONS[direction]),
                 (x + step_x, y + step_y, CARDINAL_DIRECTIONS[OPPOSITE_CARDINAL[direction]]))
        for column_x, column_y, side in sides:
            for z in self._cell_exists:
                tile = self._tiles.get((column_x, column_y, z))
                if tile is None:
                    continue
                for identity in tile.get_boundary_object_uuids(side, band):
                    provider = BaseBlock.get(identity)
                    structure = provider.get_boundary_structure() if provider is not None else None
                    if structure is not None and channel in structure.blocked_channels:
                        return True
        return self._band_crossing_blocks(channel, (x, y), direction, band)

    def get_directional_block_map(self, position: WorldPosition) -> Dict[WorldEdgeChannel, Dict[str, bool]]:
        """Derive canonical side blockers from live ordered world edges."""
        result: Dict[WorldEdgeChannel, Dict[str, bool]] = {
            channel: {direction: False for direction in DIRECTIONS}
            for channel in WorldEdgeChannel
        }
        if position not in self._tiles:
            return result
        deltas = {
            "north": (0, 1),
            "south": (0, -1),
            "east": (1, 0),
            "west": (-1, 0),
        }
        for direction, delta in deltas.items():
            neighbor = (position[0] + delta[0], position[1] + delta[1], position[2])
            if neighbor not in self._tiles:
                for channel in WorldEdgeChannel:
                    result[channel][direction] = True
                continue
            edge = self.get_world_edge(position, neighbor)
            for channel in WorldEdgeChannel:
                result[channel][direction] = not (
                    self._world_edge_channel_allows(edge, channel)
                )
        return result

    def get_subjective_directional_block_map(
        self,
        position: WorldPosition,
        requesting_entity_uuid: UUID,
        movement_mode: MovementMode = MovementMode.WALKING,
    ) -> Dict[WorldEdgeChannel, Dict[str, bool]]:
        """Derive observer-known movement sides and physical optical sides."""
        if BaseBlock.get(requesting_entity_uuid) is None:
            raise ValueError("subjective directional projection requires a known observer")
        result = self.get_directional_block_map(position)
        deltas = {
            "north": (0, 1),
            "south": (0, -1),
            "east": (1, 0),
            "west": (-1, 0),
        }
        for direction, delta in deltas.items():
            neighbor = (position[0] + delta[0], position[1] + delta[1], position[2])
            if neighbor not in self._tiles:
                continue
            result[WorldEdgeChannel.MOVEMENT][direction] = not self._world_edge_channel_allows(
                self.get_world_edge(position, neighbor),
                WorldEdgeChannel.MOVEMENT,
                movement_mode=movement_mode,
                requester_uuid=requesting_entity_uuid,
                subjective=True,
            )
        return result

    def _remembered_transition_allows(self, from_pos: WorldPosition, to_pos: WorldPosition,
                                      blocked: CellLayer) -> bool:
        """Whether no directional collision is remembered on the sides of `from_pos` this step crosses
        (`side_bit` of each side in the layer)."""
        if not blocked.values.any():
            return True
        tile = self._tiles.get(from_pos)
        if tile is None:
            return False
        directions = tile.directions_toward(to_pos)
        if not directions:
            return True
        sides = layer_value(blocked, from_pos)
        return all(not sides & side_bit(CardinalDirection(direction)) for direction in directions)

    def _transition_cell_allows(self, position: WorldPosition, channel: WorldEdgeChannel,
                                requester_uuid: Optional[UUID] = None,
                                movement_mode: MovementMode = MovementMode.WALKING,
                                walk_in_danger: bool = True,
                                subjective: bool = False,
                                collision_blocked: CellLayer = NO_CELLS_LAYER,
                                movement_cell_cache: Optional[Dict[WorldPosition, bool]] = None) -> bool:
        if channel is WorldEdgeChannel.MOVEMENT:
            if movement_cell_cache is not None:
                cached = movement_cell_cache.get(position)
                if cached is not None:
                    return cached
            if requester_uuid is None:
                result = self.is_walkable(*position, movement_mode)
            else:
                result = self.is_walkable_for(
                    *position, requester_uuid, movement_mode,
                    walk_in_danger, subjective, collision_blocked,
                )
            if movement_cell_cache is not None:
                movement_cell_cache[position] = result
            return result
        if channel is WorldEdgeChannel.PROPAGATION:
            return not self.is_blocking_propagation(*position)
        if channel is WorldEdgeChannel.OPTICAL:
            return not self.is_blocking_optics(*position)
        raise ValueError(f"Unsupported transition channel: {channel}")

    def _cardinal_transition_sides_allow(self, from_pos: WorldPosition, to_pos: WorldPosition,
                                         channel: WorldEdgeChannel,
                                         requester_uuid: Optional[UUID] = None,
                                         movement_mode: MovementMode = MovementMode.WALKING,
                                         subjective: bool = False,
                                         directional_collision_blocked: CellLayer = NO_SIDES_LAYER,
                                         side_cache: Optional[Dict[Tuple[WorldPosition, WorldPosition], bool]] = None) -> bool:
        dx = abs(to_pos[0] - from_pos[0])
        dy = abs(to_pos[1] - from_pos[1])
        if dx + dy != 1:
            return False
        if from_pos not in self._tiles or to_pos not in self._tiles:
            return False
        if (channel is WorldEdgeChannel.MOVEMENT
                and not self._remembered_transition_allows(from_pos, to_pos, directional_collision_blocked)):
            return False
        key = (from_pos, to_pos)
        if side_cache is not None and key in side_cache:
            return side_cache[key]
        exit_direction = self._transition_direction(from_pos, to_pos)
        entry_direction = self._opposite_direction(exit_direction)
        # Sight and effects reach the face of a crossing owner's section in the entered cell (the line rule's
        # terminal provider, as in `_band_edge_blocks`); movement keeps every crossing.
        terminal = (self._entered_sections(channel, to_pos[:2]) if channel in TRANSIT_CHANNELS
                    else frozenset[UUID]())
        if (not self.has_boundary_objects_at(from_pos, exit_direction)
                and not self.has_boundary_objects_at(to_pos, entry_direction)):
            result = self.spatial_crossing_allows(from_pos, to_pos, channel,
                requester_uuid, movement_mode, subjective=subjective, terminal_provider_uuids=terminal)
        else:
            result = self._world_edge_channel_allows(
                self.get_world_edge(from_pos, to_pos),
                channel,
                movement_mode=movement_mode,
                requester_uuid=requester_uuid,
                subjective=subjective,
                ignored_provider_uuids=terminal,
            )
        if side_cache is not None:
            side_cache[key] = result
        return result

    def _world_edge_channel_allows(
        self,
        edge: WorldEdgeView,
        channel: WorldEdgeChannel,
        *,
        movement_mode: MovementMode = MovementMode.WALKING,
        requester_uuid: Optional[UUID] = None,
        subjective: bool = False,
        ignored_provider_uuids: AbstractSet[UUID] = frozenset(),
    ) -> bool:
        """Require both ordered Tile-side layers to transmit one channel."""
        if not self.spatial_crossing_allows(edge.source_position, edge.destination_position,
                channel, requester_uuid, movement_mode, subjective=subjective,
                terminal_provider_uuids=ignored_provider_uuids):
            return False
        for contribution in (*edge.exit_contributions, *edge.entry_contributions):
            if contribution.provider_uuid in ignored_provider_uuids:
                continue
            if (
                channel is WorldEdgeChannel.MOVEMENT
                and subjective
                and requester_uuid is not None
            ):
                requester = BaseBlock.get(requester_uuid)
                senses = requester.get_senses() if requester is not None else None
                if senses is not None and contribution.provider_uuid not in senses.objects:
                    continue
            if not world_edge_contribution_allows(
                contribution,
                channel,
                source_height=edge.source_height_steps,
                destination_height=edge.destination_height_steps,
                movement_mode=movement_mode,
            ):
                return False
        return True

    def _elevation_transition_allows(
        self,
        from_pos: WorldPosition,
        to_pos: WorldPosition,
        movement_mode: MovementMode,
    ) -> bool:
        """Apply the 2D support-height rule to one cardinal movement leg."""
        from_tile = self._tiles.get(from_pos)
        to_tile = self._tiles.get(to_pos)
        if from_tile is None or to_tile is None:
            return False
        if from_tile.height == to_tile.height:
            return True
        if movement_mode is MovementMode.FLYING:
            return True
        if movement_mode is not MovementMode.WALKING:
            return False
        return progressive_elevation_transition(
            from_tile.height,
            from_tile.elevation_surface_kind,
            from_tile.slope_axis,
            to_tile.height,
            to_tile.elevation_surface_kind,
            to_tile.slope_axis,
            transition_axis(from_pos, to_pos),
        )

    def spatial_crossing_allows(self, start: WorldPosition, end: WorldPosition,
                                channel: CrossingChannel, requester_uuid: Optional[UUID] = None,
                                mode: MovementMode = MovementMode.WALKING, *,
                                subjective: bool = False, terminal_provider_uuids: AbstractSet[UUID] = frozenset(),
                                arc: bool = False) -> bool:
        """Whether every spell wall (crossing owner) near the segment lets the channel cross it. A subjective query
        reads only the walls the requester knows (G6): the effect is perceived, or one of its sections is. A body on
        a direct arc (`arc`: a flight or a jump) is asked about in the band `body_bands` carries it in."""
        requester = BaseBlock.get(requester_uuid) if requester_uuid is not None else None
        senses = requester.get_senses() if requester is not None else None
        candidates: Set[UUID] = set()
        local_owners = self._local_crossing_owners.get(channel)
        if local_owners:
            # Include corner-touching cells as well as the native ray cells.
            # Crossing predicates remain authoritative for admitted owners.
            planar = {(nx, ny) for x, y in supercover_line(start[:2], end[:2])
                for nx, ny in ((x, y), (x-1, y), (x+1, y), (x, y-1), (x, y+1))}
            for x, y in planar:
                for tile in self.supports_at(x, y):
                    candidates.update(tile.get_spatial_condition_uuids() & local_owners)
        for identity in sorted(candidates, key=str):
            owner = self._spatial_conditions[identity]
            if (subjective and senses is not None and owner.uuid not in senses.spatial_effects
                    and not any(provider in senses.objects for provider in owner.crossing_provider_uuids())):
                continue
            if owner.blocks_crossing_between(start, end, channel, requester_uuid, mode, terminal_provider_uuids, arc):
                return False
        return True

    def missile_interceptor(self, start: WorldPosition, end: WorldPosition, missile_size: str) -> Optional[Tuple[UUID, Tuple[float, float, int]]]:
        """The first owner deflecting the missile on the one line, decided as sight reads spell walls: each step
        of the 6 ft line asked in its band (the support plane whose sample falls in it, Z = band - 1); an exact
        corner deflects only when both bridges do. The contact shown is where the whole line meets that owner,
        else the step's."""
        owners = self.get_spatial_conditions()

        def contact(a: PlanarPosition, b: PlanarPosition, band: int) -> Optional[Tuple[UUID, Tuple[float, float, int]]]:
            hits = [(owner.uuid, hit) for owner in owners
                    if (hit := owner.missile_deflection_contact((*a, band - 1), (*b, band - 1), missile_size)) is not None]
            return min(hits, key=lambda row: ((row[1][0] - a[0]) ** 2 + (row[1][1] - a[1]) ** 2,
                                              str(row[0]))) if hits else None

        def shown(hit: Tuple[UUID, Tuple[float, float, int]]) -> Tuple[UUID, Tuple[float, float, int]]:
            exact = self._spatial_conditions[hit[0]].missile_deflection_contact(start, end, missile_size)
            return (hit[0], exact) if exact is not None else hit

        if not owners:
            return None
        for x, y, next_x, next_y, band, _direction, corner in line_steps(start, end)[0]:
            if not corner:
                if (hit := contact((x, y), (next_x, next_y), band)) is not None:
                    return shown(hit)
                continue
            bridges = [next((hit for a, b in legs if (hit := contact(a, b, band)) is not None), None)
                       for legs in ((((x, y), (next_x, y)), ((next_x, y), (next_x, next_y))),
                                    (((x, y), (x, next_y)), ((x, next_y), (next_x, next_y))))]
            if bridges[0] is not None and bridges[1] is not None:
                return shown(bridges[0])
        return None

    @staticmethod
    def _terrain_units(tile: Tile, movement_mode: MovementMode, ignore_difficult_terrain: bool) -> int:
        """A Tile's own cost of entering it in a mode: 0 or less blocks; difficult terrain ignored costs at most 1."""
        terrain = tile.get_movement_cost(movement_mode)
        if terrain > 0 and movement_mode is MovementMode.WALKING and ignore_difficult_terrain:
            return min(terrain, 1)
        return terrain

    def movement_cell_cost_units(self, position: WorldPosition, movement_mode: MovementMode,
                                 *, ignore_difficult_terrain: bool = False) -> float:
        """Terrain plus independent expenditure; identical effects do not compound (the search reads the same
        rule as arrays, `_search_paths`)."""
        tile = self._tiles.get(position)
        if tile is None:
            return 0
        terrain = self._terrain_units(tile, movement_mode, ignore_difficult_terrain)
        if terrain <= 0:
            return terrain
        extra = max((owner.movement_extra_cost_at(position, movement_mode)
                     for owner in self.get_spatial_conditions_at(position)), default=0)
        return terrain + extra

    def movement_edge_cost_units(
        self,
        from_pos: WorldPosition,
        to_pos: WorldPosition,
        movement_mode: MovementMode,
        *,
        ignore_difficult_terrain: bool = False,
    ) -> float:
        """Return the destination-policy cost for one admitted movement edge."""
        from_tile = self._tiles.get(from_pos)
        to_tile = self._tiles.get(to_pos)
        if from_tile is None or to_tile is None:
            raise ValueError("movement edge cost requires both support Tiles")
        if movement_mode is MovementMode.FLYING:
            return support_distance_feet(from_pos, to_pos) / 5
        return self.movement_cell_cost_units(to_pos, movement_mode,
            ignore_difficult_terrain=ignore_difficult_terrain)

    def _diagonal_transition_allows(self, from_pos: WorldPosition, to_pos: WorldPosition,
                                    channel: WorldEdgeChannel,
                                    requester_uuid: Optional[UUID] = None,
                                    movement_mode: MovementMode = MovementMode.WALKING,
                                    walk_in_danger: bool = True,
                                    subjective: bool = False,
                                    collision_blocked: CellLayer = NO_CELLS_LAYER,
                                    directional_collision_blocked: CellLayer = NO_SIDES_LAYER,
                                    side_cache: Optional[Dict[Tuple[WorldPosition, WorldPosition], bool]] = None,
                                    movement_cell_cache: Optional[Dict[WorldPosition, bool]] = None) -> bool:
        dx = to_pos[0] - from_pos[0]
        dy = to_pos[1] - from_pos[1]
        if abs(dx) != 1 or abs(dy) != 1:
            return False
        if channel is WorldEdgeChannel.MOVEMENT and movement_mode is not MovementMode.FLYING:
            from_tile = self._tiles.get(from_pos)
            to_tile = self._tiles.get(to_pos)
            if (
                from_tile is None
                or to_tile is None
                or from_tile.height != to_tile.height
            ):
                return False

        bridges = ((from_pos[0] + dx, from_pos[1], from_pos[2]), (from_pos[0], from_pos[1] + dy, from_pos[2]))
        for bridge in bridges:
            if bridge not in self._tiles:
                continue
            if not self._transition_cell_allows(
                bridge, channel, requester_uuid, movement_mode,
                walk_in_danger, subjective, collision_blocked,
                movement_cell_cache,
            ):
                continue
            if (
                (
                    channel is not WorldEdgeChannel.MOVEMENT
                    or (
                        self._elevation_transition_allows(
                            from_pos,
                            bridge,
                            movement_mode,
                        )
                        and self._elevation_transition_allows(
                            bridge,
                            to_pos,
                            movement_mode,
                        )
                    )
                )
                and self._cardinal_transition_sides_allow(
                    from_pos, bridge, channel, requester_uuid, movement_mode,
                    subjective, directional_collision_blocked, side_cache,
                )
                and self._cardinal_transition_sides_allow(
                    bridge, to_pos, channel, requester_uuid, movement_mode,
                    subjective, directional_collision_blocked, side_cache,
                )
            ):
                return True
        return False

    def can_transition(self, from_pos: WorldPosition, to_pos: WorldPosition,
                       requesting_entity_uuid: Optional[UUID] = None,
                       movement_mode: MovementMode = MovementMode.WALKING,
                       walk_in_danger: bool = True,
                       subjective: bool = False,
                       collision_blocked: CellLayer = NO_CELLS_LAYER,
                       directional_collision_blocked: CellLayer = NO_SIDES_LAYER,
                       side_cache: Optional[Dict[Tuple[WorldPosition, WorldPosition], bool]] = None,
                       movement_cell_cache: Optional[Dict[WorldPosition, bool]] = None) -> bool:
        """Return whether movement can cross from one adjacent tile to another."""
        if not self.spatial_crossing_allows(from_pos, to_pos, WorldEdgeChannel.MOVEMENT,
            requesting_entity_uuid, movement_mode, subjective=subjective):
            return False
        if from_pos == to_pos:
            return True
        if max(abs(to_pos[0] - from_pos[0]), abs(to_pos[1] - from_pos[1])) > 1:
            return False
        if from_pos not in self._tiles or to_pos not in self._tiles:
            return False
        if abs(to_pos[0] - from_pos[0]) == 1 and abs(to_pos[1] - from_pos[1]) == 1:
            if not self._diagonal_transition_allows(
                from_pos, to_pos, WorldEdgeChannel.MOVEMENT, requesting_entity_uuid, movement_mode,
                walk_in_danger, subjective, collision_blocked,
                directional_collision_blocked, side_cache,
                movement_cell_cache,
            ):
                return False
            return self._transition_cell_allows(
                to_pos,
                WorldEdgeChannel.MOVEMENT,
                requesting_entity_uuid,
                movement_mode,
                walk_in_danger,
                subjective,
                collision_blocked,
                movement_cell_cache,
            )
        if not self._remembered_transition_allows(from_pos, to_pos, directional_collision_blocked):
            return False
        if not self._cardinal_transition_sides_allow(
            from_pos,
            to_pos,
            WorldEdgeChannel.MOVEMENT,
            requesting_entity_uuid,
            movement_mode,
            subjective,
            directional_collision_blocked,
            side_cache,
        ):
            return False
        return self._transition_cell_allows(
            to_pos,
            WorldEdgeChannel.MOVEMENT,
            requesting_entity_uuid,
            movement_mode,
            walk_in_danger,
            subjective,
            collision_blocked,
            movement_cell_cache,
        ) and self._elevation_transition_allows(
            from_pos,
            to_pos,
            movement_mode,
        )

    def forced_step_destination(self, start: WorldPosition, direction: PlanarPosition) -> WorldPosition | None:
        """First support at or below the displaced column; never skip a blocked landing."""
        x, y = start[0] + direction[0], start[1] + direction[1]
        same = self._tiles.get((x, y, start[2]))
        if same is not None:
            return same.position
        # Preserve an ordinary authored progressive step before looking for a drop.
        above = self._tiles.get((x, y, start[2] + 1))
        if above is not None and self._elevation_transition_allows(start, above.position, MovementMode.WALKING):
            return above.position
        return next((tile.position for tile in reversed(self.supports_at(x, y)) if tile.position[2] < start[2]), None)

    def admit_forced_step(self, start: WorldPosition, end: WorldPosition,
                          requester_uuid: UUID) -> LandingKind | None:
        """Admit a normal push step, or a push off a ledge (M5): the body moves one cell sideways at its own
        height to the geometric end above `end`, which needs no support and is never an actor position, past
        no body barrier on that edge (opaque or see-through) and no spell wall, then drops straight down to
        `end`, the first support below."""
        if self.can_transition(start, end, requester_uuid):
            return LandingKind.GROUND
        if start not in self._tiles or end not in self._tiles:
            return None
        if self.get_support_elevation_feet(end) >= self.get_support_elevation_feet(start):
            return None
        over = np.array([(end[0], end[1], start[2])], dtype=np.int64)
        if self._body_passage_clear(start, over, requester_uuid)[0]:
            return LandingKind.FALL
        return None

    def transfer_clear(self, start: WorldPosition, ends: Sequence[WorldPosition] | np.ndarray,
                       requester_uuid: UUID | None, *, subjective: bool = False,
                       walk_in_danger: bool = True) -> np.ndarray:
        """Whether a body passes through the air from start to each support (R4, M2: flight, jumps, drops and
        thrown or pushed bodies), as (n,) bools:
        - the support is on the objective 6 ft sight line from start: the creature could see it, read without
          light, so a remembered landing is judged by the same geometry and knowledge only picks candidates;
        - it is a free landing;
        - the body's line at the band it is carried in (`body_bands`) crosses no see-through body barrier (glass,
          a grille, a railing; opaque ones count through the sight line: "can I see it, and no glass or force
          wall between"), by the one corner rule (`_body_lines_clear`): it goes over lower ones and under higher
          ones (a balcony railing is flown over; floor-to-ceiling glass is not); centre props never block (C7);
        - the 6 ft line crosses no support slab, transparent ones included (C14);
        - no spell wall stops movement or the body (a subjective query reads only the walls it knows).
        """
        positions = np.asarray(ends, dtype=np.int64).reshape(-1, 3)
        if start not in self._tiles:
            return np.zeros(len(positions), dtype=bool)
        requester = BaseBlock.get(requester_uuid) if requester_uuid is not None else None
        senses = requester.get_senses() if subjective and requester is not None else None
        points = world_positions_list(positions)
        allowed = np.array([self.is_walkable_for(*end, requester_uuid, subjective=subjective,
                                                walk_in_danger=walk_in_danger)
            and not any(identity != requester_uuid and (senses is None or identity in senses.entities)
                and (occupant := BaseBlock.get(identity)) is not None and occupant.blocks_walking()
                for identity in self.get_entities_at(end)) for end in points], dtype=bool)
        if not allowed.any():
            return allowed
        reach = max(support_distance_feet(start, end) for end in points) / 5 + 1
        seen = {tuple(row) for row in self.compute_fov_cells([(start, reach)])[0].tolist()}
        allowed &= np.array([end in seen for end in points], dtype=bool)
        if not allowed.any():
            return allowed
        rows = np.flatnonzero(allowed)
        kept = positions[rows]
        count = len(rows)
        source = np.full(count, sample_feet(start[2]), dtype=np.int64)
        clear = slabs_clear(np.full(count, start[0]), np.full(count, start[1]), source, kept[:, 0], kept[:, 1],
                            sample_feet(kept[:, 2]), self._slab_layers(WorldEdgeChannel.PROPAGATION))
        clear &= self._body_lines_clear(start, kept, requester_uuid, senses, arc=True)
        clear &= self._owners_clear(start, world_positions_list(kept), requester_uuid, senses, arc=True)
        allowed[rows] = clear
        return allowed

    def _body_barriers(self, start: WorldPosition, positions: np.ndarray, requester_uuid: UUID | None,
                       senses: Optional[SensesView], bands: AbstractSet[int], *, see_through: bool) -> Set[UUID]:
        """The boundary objects between start and the positions that stop a body in one of these bands, only the
        see-through ones when the move also has a sight line (`see_through`: opaque ones stop that line); a
        subjective query (`senses`) reads only what it knows."""
        box = (min(start[0], int(positions[:, 0].min()))-1, min(start[1], int(positions[:, 1].min()))-1,
               max(start[0], int(positions[:, 0].max()))+1, max(start[1], int(positions[:, 1].max()))+1)
        barriers: Set[UUID] = set()
        for identity in {identity for _, _, rows in self.boundary_sides_in_box(box) for identity in rows}:
            if senses is not None and identity not in senses.objects:
                continue
            placement = self._object_placements.get(identity)
            # The placement's heights meet the bands (bands removed per support, when any, are then read).
            if (placement is None or not any(placement.base_height_steps <= band < placement.top_height_steps
                                             for band in bands)
                    or placement.removed_bands and not any(
                        band in bands for support in placement.covered_supports
                        for band in placement.band_heights(support.position))):
                continue
            provider = BaseBlock.get(identity)
            structure = provider.get_boundary_structure() if provider is not None else None
            if (structure is None or see_through and WorldEdgeChannel.OPTICAL in structure.blocked_channels
                    or boundary_structure_allows(structure, PhysicalAccess.BODY)):
                continue
            barriers.add(identity)
        return barriers

    def _body_lines_clear(self, start: WorldPosition, positions: np.ndarray, requester_uuid: UUID | None,
                          senses: Optional[SensesView], *, arc: bool) -> np.ndarray:
        """Whether a body moving straight from start to each position meets no body barrier on an edge in the
        bands it occupies (`body_bands`), by the line rule's corner rule (`lines_clear` on one store of the barriers'
        edges in the occupied bands, each line flat in each of its bands): a body on an arc goes over barriers lower
        than its band and under higher ones. An arc (flight, jump) also has a sight line, which opaque barriers
        stop, so it reads only see-through ones; along the ground (a push) every barrier counts."""
        allowed = np.ones(len(positions), dtype=bool)
        if not len(positions):
            return allowed
        low_bands, high_bands = body_band_bounds(start[2], positions[:, 2], arc)
        # Each position once per band its body occupies.
        counts = high_bands - low_bands + 1
        rows = np.repeat(np.arange(len(positions)), counts)
        bands_of_rows = low_bands[rows] + np.arange(len(rows)) - np.repeat(np.cumsum(counts) - counts, counts)
        occupied = set(np.unique(bands_of_rows).tolist())
        barriers = self._body_barriers(start, positions, requester_uuid, senses, occupied, see_through=arc)
        if not barriers:
            return allowed
        box = (min(start[0], int(positions[:, 0].min())) - 1, min(start[1], int(positions[:, 1].min())) - 1,
               max(start[0], int(positions[:, 0].max())) + 1, max(start[1], int(positions[:, 1].max())) + 1)
        width, height = box[2] - box[0] + 1, box[3] - box[1] + 1
        low, high = min(occupied), max(occupied)
        # The barriers' edges in every occupied band, in one pass over them.
        edges = np.zeros((high - low + 1, width, height), dtype=np.uint8)
        for identity in barriers:
            placement = self._object_placements[identity]
            if placement.boundary_direction is None:
                continue
            index = CARDINAL_INDEX[placement.boundary_direction]
            dx, dy = CARDINAL_STEPS[index]
            for support in placement.covered_supports:
                bands = [band - low for band in placement.band_heights(support.position) if band in occupied]
                for (x, y), side in (((support.position[0], support.position[1]), index),
                                     ((support.position[0] + dx, support.position[1] + dy), OPPOSITE_CARDINAL[index])):
                    if bands and 0 <= x - box[0] < width and 0 <= y - box[1] < height:
                        edges[bands, x - box[0], y - box[1]] |= np.uint8(1 << side)
        # One store over the bands; each line flat in each band its body occupies.
        store = new_line_store(box[0], box[1], width, height, high - low + 2, low, slab_capacity=len(occupied) + 2)
        no_stops = np.zeros((width, height), dtype=bool)
        for layer in np.flatnonzero(edges.reshape(len(edges), -1).any(axis=1)).tolist():
            write_line_store(store, layer, box, crossing_layers(no_stops, edges[layer]), no_stops,
                             np.zeros((width, height), dtype=np.uint8))
        feet = (BAND_FEET * bands_of_rows + 1).astype(np.int64)
        clear = lines_clear(store, np.full(len(rows), start[0]), np.full(len(rows), start[1]), feet,
                            positions[rows, 0], positions[rows, 1], feet, {})
        np.logical_and.at(allowed, rows, clear)
        return allowed

    def _owners_clear(self, start: WorldPosition, points: Sequence[WorldPosition], requester_uuid: UUID | None,
                      senses: Optional[SensesView], *, arc: bool) -> np.ndarray:
        """Whether no spell wall stops movement or the body between start and each position (a subjective query
        reads only the walls it knows), the body in the bands `body_bands` gives: on an arc, a wall lower than
        its band is flown or jumped over."""
        allowed = np.ones(len(points), dtype=bool)
        channels = tuple(channel for channel in (WorldEdgeChannel.MOVEMENT, PhysicalAccess.BODY)
            if self._local_crossing_owners.get(channel))
        if channels:
            for row, end in enumerate(points):
                allowed[row] = all(self.spatial_crossing_allows(start, end, channel, requester_uuid,
                    MovementMode.FLYING, subjective=senses is not None, arc=arc) for channel in channels)
        return allowed

    def _body_passage_clear(self, start: WorldPosition, positions: np.ndarray, requester_uuid: UUID | None) -> np.ndarray:
        """Whether a body pushed straight along the ground from start to each position (one cell sideways: no
        sight line) meets no body barrier in its own bands, opaque or see-through, and no spell wall."""
        return (self._body_lines_clear(start, positions, requester_uuid, None, arc=False)
                & self._owners_clear(start, world_positions_list(positions), requester_uuid, None, arc=False))

    def can_optical_transition(
        self,
        from_pos: WorldPosition,
        to_pos: WorldPosition,
    ) -> bool:
        """Return whether ordinary light and sight cross one adjacent edge."""
        if abs(to_pos[0] - from_pos[0]) == 1 and abs(to_pos[1] - from_pos[1]) == 1:
            return self._diagonal_transition_allows(
                from_pos,
                to_pos,
                WorldEdgeChannel.OPTICAL,
            )
        return self._cardinal_transition_sides_allow(
            from_pos,
            to_pos,
            WorldEdgeChannel.OPTICAL,
        )

    def can_propagate_transition(self, from_pos: WorldPosition, to_pos: WorldPosition,
                                 requester_uuid: Optional[UUID] = None,
                                 subjective: bool = False) -> bool:
        if abs(to_pos[0] - from_pos[0]) == 1 and abs(to_pos[1] - from_pos[1]) == 1:
            return self._diagonal_transition_allows(from_pos, to_pos, WorldEdgeChannel.PROPAGATION,
                requester_uuid, subjective=subjective)
        return self._cardinal_transition_sides_allow(
            from_pos,
            to_pos,
            WorldEdgeChannel.PROPAGATION,
            requester_uuid,
            subjective=subjective,
        )

    def identify_blocker_at(self, position: WorldPosition,
                            requesting_entity_uuid: Optional[UUID] = None,
                            mode: MovementMode = MovementMode.WALKING) -> str:
        """Identify what's blocking movement at a position.

        Call this after is_walkable_for() returned False to get a descriptive
        name for the blocker. Checks in the same order as is_walkable_for():
        1. Tile itself (missing = "edge of map", blocks_walking = tile.name)
        2. Entity at position
        3. Object at position
        4. Fallback: "obstacle"
        """
        tile = self._tiles.get(position)
        if tile is None:
            return "edge of map"
        if tile.blocks_walking(mode=mode):
            return tile.name

        for entity_uuid in self.get_entities_at(position):
            block = BaseBlock.get(entity_uuid)
            if block is not None and block.blocks_walking(requesting_entity_uuid, mode):
                return block.name

        for obj_uuid in self.get_objects_at(position):
            block = BaseBlock.get(obj_uuid)
            if block is not None and block.blocks_walking(requesting_entity_uuid, mode):
                return block.name

        for condition in self.get_spatial_conditions_at(position):
            if condition.blocks_walking_at(
                position,
                requesting_entity_uuid,
                mode,
            ):
                return condition.name or "spatial condition"

        return "obstacle"

    def _update_bounds(self) -> None:
        """Recalculate grid bounds from tiles."""
        if not self._tiles:
            self._min_x = self._max_x = 0
            self._min_y = self._max_y = 0
        else:
            positions = list(self._tiles.keys())
            self._min_x = min(p[0] for p in positions)
            self._max_x = max(p[0] for p in positions)
            self._min_y = min(p[1] for p in positions)
            self._max_y = max(p[1] for p in positions)
        self._bounds_dirty = False

    @property
    def width(self) -> int:
        """Grid width (max_x - min_x + 1)."""
        if self._bounds_dirty:
            self._update_bounds()
        return self._max_x - self._min_x + 1 if self._tiles else 0

    @property
    def height(self) -> int:
        """Grid height (max_y - min_y + 1)."""
        if self._bounds_dirty:
            self._update_bounds()
        return self._max_y - self._min_y + 1 if self._tiles else 0

    @property
    def bounds(self) -> Tuple[int, int, int, int]:
        """Grid bounds as (min_x, min_y, max_x, max_y)."""
        if self._bounds_dirty:
            self._update_bounds()
        return (self._min_x, self._min_y, self._max_x, self._max_y)

    @property
    def size(self) -> PlanarPosition:
        """Grid size as (width, height)."""
        return (self.width, self.height)

    def create_rectangle(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        *,
        z: int,
        blocks_optics: bool = False,
        blocks_propagation: bool = False,
        name: str = "Floor",
        sprite_name: Optional[str] = None,
        walking_cost: int = 1,
        flying_cost: int = 1,
        swimming_cost: int = 0,
        burrowing_cost: int = 0,
        default_light: LightLevel = LightLevel.BRIGHT_LIGHT,
    ) -> None:
        """Commit a rectangle, then publish Tile facts outside catalog aggregation."""
        positions = {
            (tx, ty, z)
            for tx in range(x, x + width)
            for ty in range(y, y + height)
        }
        for position in positions:
            if position in self._tiles:
                self.validate_tile_detachment(position)
        events_were_enabled = self._events_enabled
        self.disable_events()
        if width > 0 and height > 0:
            self._cover_cells(z, (x, y, x + width - 1, y + height - 1))
        try:
            for tx in range(x, x + width):
                for ty in range(y, y + height):
                    old_tile = self._tiles.get((tx, ty, z))
                    old_illuminations, old_caps = tile_light_contributions(old_tile) if old_tile is not None else ({}, {})
                    old_dimmers = tile_light_dimmers(old_tile) if old_tile is not None else frozenset()
                    if old_tile:
                        self._tiles_by_uuid.pop(old_tile.uuid, None)
                        BaseBlock.unregister(old_tile.uuid)

                    tile = Tile.create(
                        position=(tx, ty, z),
                        blocks_optics=blocks_optics,
                        blocks_propagation=blocks_propagation,
                        name=name,
                        sprite_name=sprite_name,
                        walking_cost=walking_cost,
                        flying_cost=flying_cost,
                        swimming_cost=swimming_cost,
                        burrowing_cost=burrowing_cost,
                        default_light=default_light,
                    )
                    self._seed_replacement_tile_light(tile, old_illuminations, old_caps, old_dimmers)
                    self._tiles[(tx, ty, z)] = tile
                    self._tiles_by_uuid[tile.uuid] = (tx, ty, z)
                    self._write_cells(((tx, ty, z),))
                    self._index_support_position((tx, ty, z))
            for position in positions:
                self._refresh_open_air_surfaces(position)
            self._bounds_dirty = True
        finally:
            self._bump_all_spatial_revisions(positions)
            if events_were_enabled:
                self.enable_events()
        if events_were_enabled:
            EventQueue.register_completion_sequence([
                SpatialChangeEvent(
                    source_entity_uuid=tile.uuid,
                    event_type=EventType.SPATIAL_TILE_CHANGED,
                    change_type=SpatialChangeType.TILE_CHANGED,
                    position=tile.position,
                    tile_present=True,
                    tile_state=tile.to_world_tile_state(),
                    phase=EventPhase.COMPLETION,
                    use_register=False,
                )
                for position in sorted(positions)
                for tile in (self._tiles[position],)
            ])

    @staticmethod
    def validate_entity_position(
        position: Optional[WorldPosition],
        *,
        allow_none: bool = True,
    ) -> None:
        """Require one exact objective coordinate at the Tile boundary."""
        if position is None:
            if allow_none:
                return
            raise ValueError("entity position cannot be None")
        if not GridMap.is_exact_position(position):
            raise ValueError("entity position must be an exact tuple[int, int, int]")

    @staticmethod
    def is_exact_position(position: Optional[WorldPosition]) -> bool:
        """Whether a position is one exact objective coordinate: a tuple of three ints."""
        return (type(position) is tuple and len(position) == 3
                and type(position[0]) is int and type(position[1]) is int and type(position[2]) is int)

    def commit_entity_membership(
        self,
        entity_uuid: UUID,
        expected_old_position: Optional[WorldPosition],
        new_position: Optional[WorldPosition],
    ) -> None:
        """Atomically replace one Entity UUID across authoritative Tiles."""
        if not self._events_enabled:
            raise PositionCommitError(
                ValueError("Entity occupancy requires enabled GridMap events")
            )
        try:
            self.validate_entity_position(expected_old_position)
            self.validate_entity_position(new_position)
        except ValueError as exc:
            raise PositionCommitError(exc) from exc
        block = BaseBlock.get(entity_uuid)
        if block is None:
            raise PositionCommitError(
                ValueError(f"entity identity {entity_uuid} is not registered")
            )
        if new_position is not None and block.get_position() != new_position:
            raise PositionCommitError(
                ValueError("Entity objective position does not match destination")
            )
        if expected_old_position is not None and block.get_position() not in {
            expected_old_position,
            new_position,
        }:
            raise PositionCommitError(
                ValueError("Entity objective position does not match transition")
            )

        old_tile = (
            self._tiles.get(expected_old_position)
            if expected_old_position is not None
            else None
        )
        new_tile = (
            self._tiles.get(new_position)
            if new_position is not None
            else None
        )
        if expected_old_position is not None and old_tile is None:
            raise PositionCommitError(ValueError("source Tile does not exist"))
        if new_position is not None and new_tile is None:
            raise PositionCommitError(ValueError("destination Tile does not exist"))
        if (
            old_tile is not None
            and entity_uuid not in old_tile.get_entity_uuids()
        ):
            raise PositionCommitError(
                ValueError("source Tile does not contain the Entity UUID")
            )
        if (
            new_tile is not None
            and new_position != expected_old_position
            and entity_uuid in new_tile.get_entity_uuids()
        ):
            raise PositionCommitError(
                ValueError("destination Tile already contains the Entity UUID")
            )
        if expected_old_position == new_position:
            return

        old_members = old_tile.get_entity_uuids() if old_tile is not None else None
        new_members = new_tile.get_entity_uuids() if new_tile is not None else None
        try:
            if old_tile is not None and old_members is not None:
                old_tile._replace_entity_uuids(old_members - {entity_uuid})
            if new_tile is not None and new_members is not None:
                new_tile._replace_entity_uuids(new_members | {entity_uuid})
            for position in (expected_old_position, new_position):
                if position is not None:
                    self._refresh_contact_candidate_cell(position)
            self.invalidate_occupancy_paths(
                {position for position in (expected_old_position, new_position) if position is not None})
        except BaseException as exc:
            if old_tile is not None and old_members is not None:
                old_tile._replace_entity_uuids(old_members)
            if new_tile is not None and new_members is not None:
                new_tile._replace_entity_uuids(new_members)
            for position in (expected_old_position, new_position):
                if position is not None:
                    self._refresh_contact_candidate_cell(position)
            raise PositionCommitError(exc) from exc

    def publish_entity_membership(
        self,
        entity_uuid: UUID,
        old_position: Optional[WorldPosition],
        new_position: Optional[WorldPosition],
        *,
        parent_event: Optional[UUID] = None,
        previous_occupancy_layer: Optional[OccupancyLayer] = None,
        occupancy_layer: Optional[OccupancyLayer] = None,
        terminal_release: TerminalOwnerRelease | None = None,
        trajectory: Optional[MovementTrajectory] = None,
    ) -> None:
        """Publish LEFT then ENTERED for one already committed membership, with how the body moved
        (`SpatialChangeEvent.trajectory`; None: it appeared)."""
        block = BaseBlock.get(entity_uuid)
        if block is not None:
            if old_position is not None and previous_occupancy_layer is None:
                previous_occupancy_layer = block.get_occupancy_layer()
            if new_position is not None and occupancy_layer is None:
                occupancy_layer = block.get_occupancy_layer()
        if old_position == new_position and previous_occupancy_layer is occupancy_layer:
            return
        if old_position is not None and old_position != new_position:
            old_tile = self._tiles.get(old_position)
            if (
                old_tile is not None
                and entity_uuid in old_tile.get_entity_uuids()
            ):
                raise ValueError("source membership is still committed")
        if new_position is not None:
            tile = self._tiles.get(new_position)
            if tile is None or entity_uuid not in tile.get_entity_uuids():
                raise ValueError("destination membership is not committed")
        if old_position is not None:
            self.publish_committed_spatial_event(
                SpatialChangeEvent.entity_left(
                    old_position,
                    entity_uuid,
                    new_position,
                    parent_event=parent_event,
                    previous_occupancy_layer=previous_occupancy_layer,
                    occupancy_layer=occupancy_layer,
                    terminal_release=terminal_release,
                    trajectory=trajectory,
                )
            )
        if new_position is not None:
            self.publish_committed_spatial_event(
                SpatialChangeEvent.entity_entered(
                    new_position,
                    entity_uuid,
                    old_position,
                    parent_event=parent_event,
                    previous_occupancy_layer=previous_occupancy_layer,
                    occupancy_layer=occupancy_layer,
                    trajectory=trajectory,
                )
            )
        if old_position != new_position:
            self._publish_area_transitions(
                entity_uuid,
                old_position,
                new_position,
                parent_event=parent_event,
            )

    def set_regions(self, regions: Iterable[DisplayRegion]) -> Tuple[DisplayRegion, ...]:
        """Store validated display regions / areas and rebuild the cell -> area_id index."""
        checked = checked_regions(regions)
        self._regions = checked
        self._regions_by_id = {region.region_id: region for region in checked}
        self._areas_by_cell = index_areas_by_cell(checked)
        return checked

    def get_regions(self) -> Tuple[DisplayRegion, ...]:
        """Return all authored display regions / areas on this map."""
        return self._regions

    def get_region(self, region_id: str) -> Optional[DisplayRegion]:
        """Return one display region / area by id."""
        return self._regions_by_id.get(region_id)

    def areas_at(self, position: Optional[WorldPosition]) -> Tuple[str, ...]:
        """Return sorted unique area/region identifiers covering `position`."""
        if position is None:
            return ()
        return self._areas_by_cell.get(position, ())

    def set_atmosphere(self, atmosphere: Optional[WorldAtmosphereState]) -> None:
        """Store the map's ambient atmosphere state."""
        self._atmosphere = atmosphere

    def get_atmosphere(self) -> Optional[WorldAtmosphereState]:
        """Return the map's ambient atmosphere state, if authored."""
        return self._atmosphere

    def set_roof_shells(self, roof_shells: Mapping[WorldPosition, Dict[str, Any]]) -> None:
        """Store hydrated blueprint roof_shell cell metadata keyed by XYZ."""
        self._roof_shells = {pos: dict(spec) for pos, spec in roof_shells.items()}

    def get_roof_shells(self) -> Dict[WorldPosition, Dict[str, Any]]:
        """Return hydrated blueprint roof_shell cell metadata keyed by XYZ."""
        return {pos: dict(spec) for pos, spec in self._roof_shells.items()}

    def _publish_area_transitions(
        self,
        entity_uuid: UUID,
        old_position: Optional[WorldPosition],
        new_position: Optional[WorldPosition],
        *,
        parent_event: Optional[UUID] = None,
    ) -> None:
        """Emit AreaLeftEvent / AreaEnteredEvent when an entity crosses named area boundaries."""
        if not self._areas_by_cell or not self._events_enabled:
            return
        old_areas = set(self.areas_at(old_position))
        new_areas = set(self.areas_at(new_position))
        if old_areas == new_areas:
            return
        if old_position is not None:
            for area_id in sorted(old_areas - new_areas):
                region = self._regions_by_id.get(area_id)
                EventQueue.publish_completed_fact(
                    AreaLeftEvent(
                        source_entity_uuid=entity_uuid,
                        entity_uuid=entity_uuid,
                        area_id=area_id,
                        area_name=region.name if region is not None else None,
                        environment_kind=region.environment_kind if region is not None else None,
                        description_id=region.description_id if region is not None else None,
                        position=old_position,
                        previous_position=new_position,
                        parent_event=parent_event,
                        phase=EventPhase.COMPLETION,
                        use_register=False,
                    )
                )
        if new_position is not None:
            for area_id in sorted(new_areas - old_areas):
                region = self._regions_by_id.get(area_id)
                EventQueue.publish_completed_fact(
                    AreaEnteredEvent(
                        source_entity_uuid=entity_uuid,
                        entity_uuid=entity_uuid,
                        area_id=area_id,
                        area_name=region.name if region is not None else None,
                        environment_kind=region.environment_kind if region is not None else None,
                        description_id=region.description_id if region is not None else None,
                        position=new_position,
                        previous_position=old_position,
                        parent_event=parent_event,
                        phase=EventPhase.COMPLETION,
                        use_register=False,
                    )
                )

    def get_entity_position(self, entity_uuid: UUID) -> Optional[WorldPosition]:
        """Return a coordinate only for a present Tile member."""
        block = BaseBlock.get(entity_uuid)
        if block is None:
            return None
        position = block.get_position()
        if not GridMap.is_exact_position(position):
            return None
        tile = self._tiles.get(position)
        if tile is None or not tile.holds_entity(entity_uuid):
            return None
        return position

    def _refresh_contact_candidate_cell(self, position: WorldPosition) -> None:
        """Replace ordered contact membership after the native cell commit."""
        tile = self._tiles.get(position)
        chunk = self._spatial_chunk(position)
        entities = tile.get_entity_uuids() if tile is not None else ()
        objects = tile.get_center_object_uuids() if tile is not None else ()
        if entities or objects:
            self._contact_candidate_cells[chunk][position] = (
                tuple(sorted(entities, key=str)), tuple(sorted(objects, key=str)))
        elif chunk in self._contact_candidate_cells:
            self._contact_candidate_cells[chunk].pop(position, None)
            if not self._contact_candidate_cells[chunk]:
                del self._contact_candidate_cells[chunk]

    def _entity_cells_in_bounds(
        self, bounds: Tuple[int, int, int, int],
    ) -> List[Tuple[WorldPosition, Tuple[UUID, ...]]]:
        """Occupied cells in inclusive bounds with their str-ordered entities, by position; one chunk walk."""
        min_x, min_y, max_x, max_y = bounds
        return sorted(((position, row[0])
            for x in range(min_x // SPATIAL_CHUNK_SIZE, max_x // SPATIAL_CHUNK_SIZE + 1)
            for y in range(min_y // SPATIAL_CHUNK_SIZE, max_y // SPATIAL_CHUNK_SIZE + 1)
            for position, row in self._contact_candidate_cells.get((x, y), {}).items()
            if row[0] and min_x <= position[0] <= max_x and min_y <= position[1] <= max_y),
            key=lambda cell: cell[0])

    def get_entities_in_bounds(self, bounds: Tuple[int, int, int, int]) -> Tuple[UUID, ...]:
        """Tile occupants (any life state) in inclusive (min_x, min_y, max_x, max_y),
        ordered by (position, str(uuid)); visits only overlapping chunks."""
        return tuple(identity for _, entities in self._entity_cells_in_bounds(bounds) for identity in entities)

    def get_entities_within(self, center: WorldPosition, radius_feet: int) -> Tuple[UUID, ...]:
        """Tile occupants whose cell is within `radius_feet` by range admission's metric, same order."""
        reach = radius_feet // 5
        cells = self._entity_cells_in_bounds((center[0] - reach, center[1] - reach, center[0] + reach, center[1] + reach))
        return tuple(identity for position, entities in cells
                     if support_distance_feet(center, position) <= radius_feet for identity in entities)

    def get_entities_at(self, position: WorldPosition) -> Set[UUID]:
        """Return a defensive UUID snapshot from one authoritative Tile."""
        self.validate_entity_position(position, allow_none=False)
        tile = self._tiles.get(position)
        if tile is None:
            return set()
        entity_uuids = tile.get_entity_uuids()
        self._validate_entity_membership(position, entity_uuids)
        return entity_uuids

    @staticmethod
    def _validate_entity_membership(position: WorldPosition, entity_uuids: Collection[UUID]) -> None:
        for entity_uuid in entity_uuids:
            block = BaseBlock.get(entity_uuid)
            if block is None or block.get_position() != position:
                raise RuntimeError(
                    f"Tile membership {entity_uuid} does not match {position}"
                )

    def refresh_object_known_source(self, obj: BaseBlock) -> None:
        """Keep placed creator candidates aligned with the object's declared source."""
        order = self._remove_object_known_source(obj.uuid)
        if obj.uuid in self._object_placements:
            if order is None:
                order = self._next_object_placement_order
                self._next_object_placement_order += 1
            self._declared_source_by_object[obj.uuid] = (obj.source_entity_uuid, order)
            self._objects_by_declared_source[obj.source_entity_uuid].add(obj.uuid)

    def _remove_object_known_source(self, object_uuid: UUID) -> Optional[int]:
        previous = self._declared_source_by_object.pop(object_uuid, None)
        if previous is None:
            return None
        source_uuid, order = previous
        candidates = self._objects_by_declared_source[source_uuid]
        candidates.discard(object_uuid)
        if not candidates:
            del self._objects_by_declared_source[source_uuid]
        return order

    def get_known_object_candidates(self, observer_uuid: UUID) -> Tuple[UUID, ...]:
        """Return source candidates in placement order; native knowledge policy still applies."""
        return tuple(sorted(self._objects_by_declared_source.get(observer_uuid, ()),
            key=lambda identity: self._declared_source_by_object[identity][1]))

    def get_all_object_positions(self) -> Dict[UUID, WorldPosition]:
        """Return a derived UUID-to-position snapshot."""
        return {
            object_uuid: placement.position
            for object_uuid, placement in self._object_placements.items()
        }

    def can_reach_between(
        self, start: WorldPosition, end: WorldPosition,
        access: PhysicalAccess, requester_uuid: UUID, *, subjective: bool = False,
        knowledge_observer_uuid: Optional[UUID] = None,
        terminal_provider_uuid: Optional[UUID] = None,
    ) -> bool:
        """Trace physical passage, independently of sight, range and occupancy, on the one line (R3, R4): the
        6 ft line's route, each step read in its own band (`_walk_line`), with this access's own question per owner
        (`contact_passage_allows`), the target's own cell included. Spell walls are asked per step in its band,
        as sight asks them (`_band_crossing_blocks`): what a line can see past, it can reach past. Floors the
        line crosses stop it; a missing cell at Z 0 is solid ground.
        """
        if start not in self._tiles or end not in self._tiles:
            return False
        if start == end:
            return True
        requester = BaseBlock.get(knowledge_observer_uuid or requester_uuid)
        senses = requester.get_senses() if requester is not None else None
        target = frozenset({terminal_provider_uuid}) if terminal_provider_uuid is not None else frozenset[UUID]()
        # The wall sections in the target's own cell are its face, as for the step that enters it.
        face = target | self._entered_sections(WorldEdgeChannel.PROPAGATION, end[:2], end[2] + 1)
        owner_channels = tuple(channel for channel in (WorldEdgeChannel.PROPAGATION, access)
                               if channel is not PhysicalAccess.PROJECTILE
                               and self._local_crossing_owners.get(channel))

        def counted(identity: UUID, ignored: AbstractSet[UUID] = target) -> bool:
            return identity not in ignored and (not subjective or senses is None or identity in senses.objects)

        def column(cell: PlanarPosition) -> List[Tile]:
            return [tile for z in self._cell_exists if (tile := self._tiles.get((cell[0], cell[1], z))) is not None]

        def cell_blocks(cell: PlanarPosition, band: int) -> bool:
            ignored = face if cell == end[:2] else target
            for tile in column(cell):
                in_storey = band in storey(tile.position[2])
                if in_storey and tile.blocks_propagation():
                    return True
                for identity in tile.get_center_object_uuids(band):
                    # A diagonal piece stops a line only across its diagonal (`diagonal_bits`).
                    provider = (BaseBlock.get(identity) if identity not in self._cell_diagonals
                                and counted(identity, ignored) else None)
                    if provider is not None and stops(provider):
                        return True
                # A spell wall's cell strictly between is solid, as for effects; the target's own is its face.
                if in_storey and cell != end[:2] and any(condition.blocks_physical_propagation_at(tile.position)
                                                      for condition in self.get_spatial_conditions_at(tile.position)):
                    return True
                # Terrain support and creature occupancy do not obstruct contact.
                if in_storey and access is not PhysicalAccess.PROJECTILE and any(
                        condition.blocks_walking_at(tile.position, requester_uuid)
                        for condition in self.get_spatial_conditions_at(tile.position)):
                    return True
            return self._ground_void(cell, band)

        def stops(provider: BaseBlock) -> bool:
            if access is PhysicalAccess.PROJECTILE:
                return provider.blocks_propagation()
            return not contact_passage_allows(provider.get_contact_passage(), access,
                                              blocks_movement=provider.blocks_walking(requester_uuid))

        def diagonal_bits(cell: PlanarPosition, band: int) -> int:
            held = 0
            for tile in column(cell):
                for identity in tile.get_center_object_uuids(band):
                    kind = self._cell_diagonals.get(identity)
                    provider = BaseBlock.get(identity) if kind and counted(identity) else None
                    if provider is not None and stops(provider):
                        held |= kind
            return held

        def edge_blocks(cell: PlanarPosition, direction: int, band: int) -> bool:
            step_x, step_y = CARDINAL_STEPS[direction]
            for side_cell, side in ((cell, CARDINAL_DIRECTIONS[direction]),
                                    ((cell[0] + step_x, cell[1] + step_y), CARDINAL_DIRECTIONS[OPPOSITE_CARDINAL[direction]])):
                for tile in column(side_cell):
                    for identity in tile.get_boundary_object_uuids(side, band):
                        provider = BaseBlock.get(identity) if counted(identity) else None
                        structure = provider.get_boundary_structure() if provider is not None else None
                        if structure is None:
                            continue
                        if access is PhysicalAccess.PROJECTILE:
                            if WorldEdgeChannel.PROPAGATION in structure.blocked_channels:
                                return True
                        elif not contact_passage_allows(structure.contact_passage, access, blocks_movement=(
                                WorldEdgeChannel.MOVEMENT in structure.blocked_channels)):
                            return True
            return any(self._band_crossing_blocks(channel, cell, direction, band, requester_uuid,
                                                  subjective=subjective, terminal_provider_uuids=target)
                       for channel in owner_channels)

        return self._walk_line(start, end, cell_blocks, edge_blocks, lambda position: position in self._tiles,
                               target_cell=True, diagonal_bits=diagonal_bits if self._cell_diagonals else None)

    def manual_object_contact(
        self, requester_uuid: UUID, object_uuid: UUID, *,
        access: PhysicalAccess = PhysicalAccess.HAND,
        subjective: bool = False,
        origin: Optional[WorldPosition] = None,
    ) -> Optional[WorldPosition]:
        """Use the object's native contact range from its registered surface."""
        provider = BaseBlock.get(object_uuid)
        if provider is None:
            return None
        reach = provider.get_manual_contact_range()
        return self.attack_object_contact(requester_uuid, object_uuid,
            range_feet=reach, access=access, subjective=subjective, origin=origin)

    def _object_contact_supports(self, placement: WorldObjectPlacement) -> frozenset[WorldPosition]:
        """Existing support contacts on the object's bands, without copying its ownership."""
        offsets = ((0, 0),)
        if placement.boundary_direction is not None:
            offsets += (CARDINAL_STEPS[CARDINAL_INDEX[placement.boundary_direction]],)
        contacts: set[WorldPosition] = set()
        for owner in placement.positions:
            bands = placement.band_heights(owner)
            for dx, dy in offsets:
                x, y = owner[0]+dx, owner[1]+dy
                contacts.add((x, y, owner[2]))
                contacts.update(tile.position for tile in self.supports_at(x, y) if tile.position[2] in bands)
        return frozenset(contacts)

    def manual_object_contact_origins(
        self, requester_uuid: UUID, object_uuid: UUID, origins: AbstractSet[WorldPosition], *,
        subjective: bool = False,
    ) -> Tuple[WorldPosition, ...]:
        """The origins, sorted, from which `manual_object_contact` finds a surface.

        Only origins within the object's reach, by grid distance, of a cell of
        its contact surface are traced: support distance is never shorter than
        grid distance, and the subjective surface is a subset of the full one.
        """
        provider = BaseBlock.get(object_uuid)
        placement = self._object_placements.get(object_uuid)
        if provider is None or placement is None:
            return ()
        reach = provider.get_manual_contact_range()
        steps = reach // 5
        offsets = [(dx, dy) for dx in range(-steps, steps + 1) for dy in range(-steps, steps + 1)
                   if grid_distance_feet((0, 0), (dx, dy)) <= reach]
        contacts = self._object_contact_supports(placement)
        # An origin reaches the material only from a level within its reach of the bands the object fills.
        if not contacts:
            return ()
        bands = ({band for owner in placement.positions for band in placement.band_heights(owner)}
                 or {z for _, _, z in contacts})
        levels = [level for level in self._cell_exists if min(bands) - steps - 1 <= level <= max(bands) + steps + 1]
        near = {(x + dx, y + dy, level) for x, y, z in contacts for dx, dy in offsets for level in levels}
        return tuple(sorted(origin for origin in near.intersection(origins) if self.manual_object_contact(
            requester_uuid, object_uuid, subjective=subjective, origin=origin) is not None))

    def object_contact_beyond(self, object_uuid: UUID, origin: WorldPosition, feet: int) -> bool:
        """Conservative XY rejection before tracing the object's physical contact.

        Height belongs to the material, which may be above its owning support.
        Horizontal distance is a lower bound; the precise query checks height.
        False when unplaced.
        """
        placement = self._object_placements.get(object_uuid)
        return placement is not None and all(
            grid_distance_feet(origin[:2], position[:2]) > feet for position in self._object_contact_supports(placement))

    def object_contact_distance_feet(self, object_uuid: UUID, origin: WorldPosition,
                                     position: WorldPosition) -> int:
        """Physical range to an admitted contact, including raised or cut material."""
        placement = self._object_placements[object_uuid]
        provider = BaseBlock.get(object_uuid)
        target_height = placement.base_height_steps * 5 + (
            provider.get_contact_height_offset_feet() if provider is not None else 0)
        height = object_contact_height_feet(placement, origin, position, target_height)
        return contact_distance_feet(origin, position, height)

    def attack_object_contact(
        self, requester_uuid: UUID, object_uuid: UUID, *,
        range_feet: int, access: PhysicalAccess,
        subjective: bool = False,
        origin: Optional[WorldPosition] = None,
    ) -> Optional[WorldPosition]:
        """Find a reachable footprint surface without walking into the target.

        The result is geometry, not an observation grant. Discovery must still
        expose only the contact actually retained by the requester's senses.
        """
        requester = BaseBlock.get(requester_uuid)
        if origin is None:
            origin = requester.get_position() if requester is not None else None
        placement = self._object_placements.get(object_uuid)
        if origin is None or placement is None or origin not in self._tiles:
            return None
        provider = BaseBlock.get(object_uuid)
        target_height_feet = placement.base_height_steps * 5 + (
            provider.get_contact_height_offset_feet() if provider is not None else 0)
        positions = self._object_contact_supports(placement)

        if subjective:
            senses = requester.get_senses() if requester is not None else None
            contact = senses.objects.get(object_uuid) if senses is not None else None
            creator_knows = provider.is_object_known_to(requester_uuid) if provider is not None else False
            if contact is None and not creator_knows:
                return None
            # An identified anchor does not expose the hidden supports of a
            # multicell body. A boundary can be contacted from the observer's
            # own side without granting sight of its opposite owner tile.
            if contact is not None and not creator_knows:
                positions = {position for position in positions
                             if position == contact.position or position == origin
                             or (senses is not None and cell_visible(senses.cells, position))}

        def distance(position: WorldPosition) -> int:
            height = object_contact_height_feet(placement, origin, position, target_height_feet)
            return contact_distance_feet(origin, position, height)

        for position in sorted(positions, key=lambda point: (distance(point), point)):
            if position not in self._tiles or distance(position) > range_feet:
                continue
            height = object_contact_height_feet(placement, origin, position, target_height_feet)
            if any(position[2] < tile.height and tile.height * 5 <= height
                   for tile in self.supports_at(position[0], position[1])):
                # Do not trace along the lower floor to material above an
                # intervening slab. Its supported upper contact is separate.
                continue
            if self.can_reach_between(origin, position, access, requester_uuid,
                    subjective=subjective, terminal_provider_uuid=object_uuid):
                return position
        return None

    def area_object_contacts(
        self, reached_positions: AbstractSet[WorldPosition], *,
        geometric_positions: AbstractSet[WorldPosition],
        origin: WorldPosition,
    ) -> Dict[UUID, WorldPosition]:
        """Return actual object surfaces contacted by a finite reached area.

        Boundary objects can belong to the unreached neighbor, so both native
        edge contributions matter. A reached solid body receives the effect but
        does not expose boundaries beyond it. Eligibility and damage remain
        with the action; this query never changes the map or expands its area.
        """
        contacts: Dict[UUID, WorldPosition] = {}
        # A blast reaching a cell meets what stands in that support's storey (bands Z and Z + 1), whichever support
        # of the column owns it, and the boundary objects on both sides of its edges toward the area there.
        for position in sorted(reached_positions & geometric_positions):
            if position not in self._tiles:
                continue
            x, y, z = position
            storey_bands = storey(z)
            column = self.supports_at(x, y)
            for identity in sorted({identity for tile in column for band in storey_bands
                                    for identity in tile.get_center_object_uuids(band)}, key=str):
                contacts.setdefault(identity, position)
            if position != origin and self._center_blocks_at(WorldEdgeChannel.PROPAGATION, position):
                continue
            for dx, dy in CARDINAL_STEPS:
                neighbor = (x + dx, y + dy, z)
                if neighbor not in geometric_positions:
                    continue
                direction = self._transition_direction(position, neighbor)
                opposite = self._opposite_direction(direction)
                identities = {identity for tile in column for band in storey_bands
                              for identity in tile.get_boundary_object_uuids(direction, band)}
                identities.update(identity for tile in self.supports_at(x + dx, y + dy) for band in storey_bands
                                  for identity in tile.get_boundary_object_uuids(opposite, band))
                for identity in sorted(identities, key=str):
                    contacts.setdefault(identity, position)
        return contacts

    def _object_placement_candidate(
        self,
        object_uuid: UUID,
        position: WorldPosition,
        *,
        boundary_direction: Optional[CardinalDirection] = None,
        base_height_steps: Optional[int] = None,
        orientation: Optional[CardinalDirection] = None,
        pending_placements: Optional[Dict[UUID, WorldObjectPlacement]] = None,
    ) -> WorldObjectPlacement:
        """Build and validate one complete placement candidate."""
        if (
            type(position) is not tuple
            or len(position) != 3
            or any(type(value) is not int for value in position)
        ):
            raise TypeError("object position must be an exact three-integer tuple")
        tile = self._tiles.get(position)
        if tile is None:
            raise ValueError(f"cannot place object on missing Tile {position}")
        obj = BaseBlock.get(object_uuid)
        if obj is None:
            raise ValueError(f"cannot place missing object {object_uuid}")
        spec = obj.get_world_placement_spec()
        if spec.kind is WorldPlacementKind.CENTER:
            if boundary_direction is not None:
                raise ValueError(
                    "center placement cannot define boundary_direction"
                )
        elif boundary_direction is None:
            raise ValueError("boundary placement requires boundary_direction")
        if base_height_steps is None:
            base_height_steps = tile.height
        if type(base_height_steps) is not int:
            raise TypeError("base_height_steps must be an exact integer")
        parent_uuid = obj.get_supporting_object_uuid()
        if parent_uuid is not None:
            parent = BaseBlock.get(parent_uuid)
            parent_placement = (pending_placements or {}).get(parent_uuid) or self._object_placements.get(parent_uuid)
            if (parent is None or parent_placement is None
                    or (obj.is_active and not parent.is_active)
                    or parent_placement.kind is not WorldPlacementKind.BOUNDARY
                    or len(parent_placement.covered_supports) != 1
                    or parent_placement.base_height_steps != base_height_steps):
                raise ValueError("attached item requires its parent's placed boundary and base")
            if spec.kind is WorldPlacementKind.BOUNDARY:
                if (parent_placement.position != position
                        or parent_placement.boundary_direction is not boundary_direction):
                    raise ValueError("attached item must share its parent's placed boundary")
            else:
                structure = parent.get_boundary_structure()
                assert parent_placement.boundary_direction is not None
                _, receiving_floor = boundary_sides(parent_placement)[1]
                receiving_floor = (receiving_floor[0], receiving_floor[1], parent_placement.base_height_steps)
                if (structure is None or structure.structure is not BoundaryStructureKind.WALL
                        or position != receiving_floor or tile.height != base_height_steps
                        or orientation is None
                        or spec.footprint_offsets != ((0, 0),) or spec.occupies_bands
                        or obj.blocks_walking() or obj.blocks_optics_at_center() or obj.blocks_propagation()
                        or base_height_steps + spec.vertical_extent_steps > parent_placement.top_height_steps):
                    raise ValueError("wall mount requires a nonblocking body on its real adjacent floor")
        previous = self._object_placements.get(object_uuid)
        if previous is not None and (
            previous.position != position or previous.boundary_direction is not boundary_direction
            or previous.base_height_steps != base_height_steps or previous.orientation is not orientation
        ):
            if parent_uuid is not None or any(
                provider.get_supporting_object_uuid() == object_uuid
                for identity in self._object_placements
                if (provider := BaseBlock.get(identity)) is not None
            ):
                raise ValueError("cannot relocate one component of an attached assembly")
        fast_bulk = self._bulk_loading and not self._events_enabled
        supports: list[WorldObjectSupport] = []
        for dx, dy in spec.footprint_offsets:
            # Authoring uses east as the unrotated cardinal orientation.
            if orientation is CardinalDirection.SOUTH:
                dx, dy = dy, -dx
            elif orientation is CardinalDirection.WEST:
                dx, dy = -dx, -dy
            elif orientation is CardinalDirection.NORTH:
                dx, dy = -dy, dx
            covered_position = (position[0] + dx, position[1] + dy, position[2])
            support = self._tiles.get(covered_position)
            if support is None:
                raise ValueError(f"cannot place object on missing Tile {covered_position}")
            if len(spec.footprint_offsets) > 1 and support.height != tile.height:
                raise ValueError("multi-cell footprint requires one support elevation")
            if fast_bulk:
                supports.append(WorldObjectSupport.model_construct(position=covered_position, tile_uuid=support.uuid))
            else:
                supports.append(WorldObjectSupport(position=covered_position, tile_uuid=support.uuid))
        removed_bands = []
        for dx, dy, height in spec.removed_local_bands:
            if orientation is CardinalDirection.SOUTH:
                dx, dy = dy, -dx
            elif orientation is CardinalDirection.WEST:
                dx, dy = -dx, -dy
            elif orientation is CardinalDirection.NORTH:
                dx, dy = -dy, dx
            removed_bands.append((position[0] + dx, position[1] + dy, base_height_steps + height))
        if fast_bulk:
            candidate = WorldObjectPlacement.model_construct(
                _fields_set={
                    "removed_bands",
                    "object_uuid",
                    "covered_supports",
                    "tile_uuid",
                    "position",
                    "kind",
                    "occupies_bands",
                    "boundary_direction",
                    "base_height_steps",
                    "top_height_steps",
                    "orientation",
                },
                removed_bands=tuple(removed_bands),
                object_uuid=object_uuid,
                covered_supports=tuple(supports),
                tile_uuid=tile.uuid,
                position=position,
                kind=spec.kind,
                occupies_bands=spec.occupies_bands,
                boundary_direction=boundary_direction,
                base_height_steps=base_height_steps,
                top_height_steps=base_height_steps + spec.vertical_extent_steps,
                orientation=orientation,
            )
        else:
            candidate = WorldObjectPlacement(
                removed_bands=tuple(removed_bands),
                object_uuid=object_uuid,
                covered_supports=tuple(supports),
                tile_uuid=tile.uuid,
                position=position,
                kind=spec.kind,
                occupies_bands=spec.occupies_bands,
                boundary_direction=boundary_direction,
                base_height_steps=base_height_steps,
                top_height_steps=base_height_steps + spec.vertical_extent_steps,
                orientation=orientation,
            )
        self._validate_placement_collision(candidate)
        for other in (pending_placements or {}).values():
            if (candidate.occupies_bands and other.occupies_bands
                    and candidate.kind is other.kind and candidate.boundary_direction is other.boundary_direction
                    and set(candidate.positions).intersection(other.positions)
                    and max(candidate.base_height_steps, other.base_height_steps)
                    < min(candidate.top_height_steps, other.top_height_steps)):
                raise ValueError("assembly components collide in occupied bands")
        return candidate

    def _placement_band(
        self,
        tile: Tile,
        placement: WorldObjectPlacement,
        height: int,
    ) -> Optional[TileObjectBand]:
        """Return one exact local band used by a placement."""
        if placement.kind is WorldPlacementKind.CENTER:
            return tile.get_center_object_band(height)
        assert placement.boundary_direction is not None
        return tile.get_boundary_object_band(placement.boundary_direction, height)

    def _validate_placement_collision(
        self,
        placement: WorldObjectPlacement,
    ) -> None:
        """Reject only occupied bands on the exact owner Tile and side."""
        for support in placement.covered_supports:
            tile = self._tiles.get(support.position)
            if tile is None or tile.uuid != support.tile_uuid:
                raise ValueError("placement support Tile is no longer current")
            for height in placement.band_heights(support.position):
                band = self._placement_band(tile, placement, height)
                if (
                    placement.occupies_bands
                    and band is not None
                    and band.occupant_uuid not in (None, placement.object_uuid)
                ):
                    raise ValueError("object placement collides with an occupied local band")

    def validate_object_placement(
        self,
        object_uuid: UUID,
        position: WorldPosition,
        *,
        boundary_direction: Optional[CardinalDirection] = None,
        base_height_steps: Optional[int] = None,
        orientation: Optional[CardinalDirection] = None,
    ) -> WorldObjectPlacement:
        """Return the exact candidate accepted by the commit path."""
        return self._object_placement_candidate(
            object_uuid,
            position,
            boundary_direction=boundary_direction,
            base_height_steps=base_height_steps,
            orientation=orientation,
        )

    def _replace_placement_bands(
        self,
        placement: WorldObjectPlacement,
        *,
        add: bool,
    ) -> None:
        """Replace every immutable local band touched by one placement."""
        self._index_cell_diagonal(placement, add)
        if not self._bulk_loading:
            self._index_surface(placement, add)
        for support in placement.covered_supports:
            tile = self._tiles[support.position]
            if placement.kind is WorldPlacementKind.BOUNDARY:
                if add:
                    self._boundary_placements_by_position[support.position].add(placement.object_uuid)
                elif support.position in self._boundary_placements_by_position:
                    members = self._boundary_placements_by_position[support.position]
                    members.discard(placement.object_uuid)
                    if not members:
                        del self._boundary_placements_by_position[support.position]
            for height in placement.band_heights(support.position):
                old = self._placement_band(tile, placement, height)
                object_uuids = set(old.object_uuids if old is not None else ())
                occupant_uuid = old.occupant_uuid if old is not None else None
                if add:
                    object_uuids.add(placement.object_uuid)
                    if placement.occupies_bands:
                        occupant_uuid = placement.object_uuid
                else:
                    object_uuids.discard(placement.object_uuid)
                    if occupant_uuid == placement.object_uuid:
                        occupant_uuid = None
                band = (
                    TileObjectBand(
                        object_uuids=frozenset(object_uuids),
                        occupant_uuid=occupant_uuid,
                    )
                    if object_uuids or occupant_uuid is not None
                    else None
                )
                if placement.kind is WorldPlacementKind.CENTER:
                    tile._replace_center_object_band(height, band)
                else:
                    assert placement.boundary_direction is not None
                    tile._replace_boundary_object_band(
                        placement.boundary_direction,
                        height,
                        band,
                    )
            if not self._bulk_loading:
                if placement.kind is WorldPlacementKind.BOUNDARY:
                    self._refresh_boundary_candidate_cell(support.position)
                else:
                    self._refresh_contact_candidate_cell(support.position)

    def _accept_event_effect(
        self,
        declaration: Event,
    ) -> Optional[Event]:
        """Publish vetoable phases and return the accepted owner effect."""
        current = EventQueue.register(declaration)
        if current.canceled:
            return None
        current = EventQueue.register(
            current.phase_to(EventPhase.EXECUTION)
        )
        if current.canceled:
            return None
        current = EventQueue.register(current.phase_to(EventPhase.EFFECT))
        return None if current.canceled else current

    def _complete_event_effect(
        self,
        effect: Event,
    ) -> Event:
        """Publish completion after the owning GridMap state is committed."""
        has_dynamic = (
            bool(self._dynamic_boundary_conditions)
            and self._event_changes_propagation(effect)
            and self._deferred_boundary_sync_depth == 0
        )
        opens_group = has_dynamic and EventQueue.open_group() is None
        pending_zone_changes: List[Event] = []
        with EventQueue.group(GroupEntryKind.ZONE_MOVE, root=effect) if opens_group else nullcontext() as group:
            if opens_group and group is not None:
                group.completes_after.add(effect.lineage_uuid)
            if isinstance(effect, SpatialChangeEvent):
                self._settle_object_presence_before_completion(effect)
            pending_zone_changes = self._sync_dynamic_conditions_before_spatial_completion(effect)
            self._recompute_lights_before_spatial_completion(effect)
            self._record_group_completions(
                group if opens_group else EventQueue.open_group(),
                (effect,),
                pending_zone_changes,
                opened_here=opens_group,
            )
        for change in pending_zone_changes:
            change.phase_to(EventPhase.COMPLETION)
        completion_updates = self._spatial_world_after_values(effect)
        return EventQueue.register(
            effect.phase_to(
                EventPhase.COMPLETION,
                **completion_updates,
            )
        )

    def _spatial_world_after_values(self, event: Event) -> Dict[str, Any]:
        """Capture existing cold owners only after their world mutation commits."""
        if not isinstance(event, SpatialChangeEvent):
            return {}
        if event.change_type is SpatialChangeType.TILES_CHANGED:
            return {"keyed_tile_changes": tuple(self._keyed_tile_change_after(change)
                for change in event.keyed_tile_changes if change.position in self._tiles)}
        if event.change_type is SpatialChangeType.TILE_CHANGED:
            # A tile change names its tile; a moved support is found where it now stands.
            tile = self._tiles.get(self._tiles_by_uuid.get(event.source_entity_uuid, event.position))
            if tile is None:
                return {"tile_present": False, "tile_state": None}
            return {
                "tile_present": True, "tile_state": tile.to_world_tile_state(),
                "new_light_level": tile.resolved_light_level.value,
            }
        if event.change_type in (SpatialChangeType.OBJECT_PLACED, SpatialChangeType.OBJECT_CHANGED):
            obj = BaseBlock.get(event.object_uuid) if event.object_uuid is not None else None
            if isinstance(obj, ItemPresentationProvider):
                return {"object_state": obj.to_item_presentation_state(),
                    "container_states": obj.snapshot_container_states()
                    if event.change_type is SpatialChangeType.OBJECT_PLACED else ()}
        return {}

    def _recompute_lights_before_spatial_completion(self, effect: Event) -> None:
        """Publish committed optical light deltas before their parent freezes."""
        if not isinstance(effect, SpatialChangeEvent):
            return
        if effect.event_type == EventType.SPATIAL_LIGHT_CHANGED:
            return
        hint = effect.senses_hint
        if hint is None or not hint.requires_light_recompute:
            return
        self.recompute_lights_at_positions(
            effect.get_affected_positions(),
            parent_event=effect.uuid,
        )

    @staticmethod
    def _event_changes_propagation(effect: Event) -> bool:
        """Return whether a spatial fact changed any PROPAGATION blocker."""
        if not isinstance(effect, SpatialChangeEvent):
            return False
        if effect.event_type in (EventType.SPATIAL_LIGHT_CHANGED, EventType.SPATIAL_LIGHT_SOURCES_CHANGED):
            return False
        hint = effect.senses_hint
        if hint is not None and hint.requires_propagation_recompute:
            return True
        if effect.directional_channels and WorldEdgeChannel.PROPAGATION in effect.directional_channels:
            return True
        if effect.event_type in (EventType.SPATIAL_OBJECT_PLACED, EventType.SPATIAL_OBJECT_REMOVED):
            if effect.object_blocks_propagation:
                return True
            structure = effect.object_boundary_structure
            if structure is not None and WorldEdgeChannel.PROPAGATION in structure.blocked_channels:
                return True
        return False

    @contextmanager
    def defer_boundary_zone_sync(self, parent_event: Event):
        """Coalesce dynamic zone refreshes across multiple barrier changes into one flush."""
        self._deferred_boundary_sync_depth += 1
        try:
            yield
        finally:
            self._deferred_boundary_sync_depth -= 1
            if self._deferred_boundary_sync_depth == 0 and self._deferred_boundary_positions:
                positions = set(self._deferred_boundary_positions)
                self._deferred_boundary_positions.clear()
                if self._dynamic_boundary_conditions and self._events_enabled:
                    opens_group = EventQueue.open_group() is None
                    pending_changes: List[Event] = []
                    with EventQueue.group(GroupEntryKind.ZONE_MOVE, root=parent_event) if opens_group else nullcontext() as group:
                        pending_changes = self._flush_dynamic_conditions(positions, parent_event=parent_event)
                        target_group = group if opens_group else EventQueue.open_group()
                        if target_group is not None:
                            for change in pending_changes:
                                target_group.completes_after.add(change.lineage_uuid)
                    for change in pending_changes:
                        change.phase_to(EventPhase.COMPLETION)

    def _flush_dynamic_conditions(
        self,
        changed_positions: AbstractSet[WorldPosition],
        *,
        parent_event: Event,
    ) -> List[Event]:
        """Refresh active dynamic zones near changed propagation edges inside the current group."""
        if not self._dynamic_boundary_conditions or not changed_positions:
            return []
        pending_changes: List[Event] = []
        for condition_uuid in sorted(tuple(self._dynamic_boundary_conditions), key=str):
            condition = self._spatial_conditions.get(condition_uuid)
            if condition is None:
                self._dynamic_boundary_conditions.discard(condition_uuid)
                continue
            change = condition.sync_propagation_boundary(changed_positions, parent_event=parent_event)
            if change is not None:
                pending_changes.append(change)
        return pending_changes

    @staticmethod
    def _record_group_completions(
        group: Any,
        effects: Iterable[Event],
        zone_changes: Sequence[Event],
        *,
        opened_here: bool,
    ) -> None:
        """Record deferred completions into the open group so sensory settles once total."""
        if group is None or not zone_changes:
            return
        for effect in effects:
            group.completes_after.add(effect.lineage_uuid)
            if opened_here:
                EventQueue.run_pre_completion_callbacks(effect)
        for change in zone_changes:
            group.completes_after.add(change.lineage_uuid)
            if opened_here:
                EventQueue.run_pre_completion_callbacks(change)

    def _sync_dynamic_conditions_before_spatial_completion(self, effect: Event) -> List[Event]:
        """Defer or perform dynamic zone sync for one propagation-changing spatial fact."""
        if not self._dynamic_boundary_conditions or not self._event_changes_propagation(effect):
            return []
        assert isinstance(effect, SpatialChangeEvent)
        positions = set(effect.get_affected_positions())
        if effect.directional_position is not None:
            positions.add(effect.directional_position)
        if not positions:
            return []
        if self._deferred_boundary_sync_depth > 0:
            self._deferred_boundary_positions.update(positions)
            return []
        return self._flush_dynamic_conditions(positions, parent_event=effect)

    def _bump_object_revisions(self, object_uuid: UUID, channels: frozenset[SpatialChannel],
                               positions: Collection[WorldPosition]) -> None:
        """Invalidate existing blocker caches."""
        self._bump_spatial_revisions(channels, positions)

    def _object_revision_channels(self, obj: BaseBlock) -> frozenset[SpatialChannel]:
        """Return the revision channels of everything one placed object blocks."""
        blocked: Set[WorldEdgeChannel] = set()
        if obj.blocks_optics_at_center():
            blocked.add(WorldEdgeChannel.OPTICAL)
        if obj.blocks_propagation():
            blocked.add(WorldEdgeChannel.PROPAGATION)
        if obj.blocks_walking():
            blocked.add(WorldEdgeChannel.MOVEMENT)
        structure = obj.get_boundary_structure()
        if structure is not None:
            blocked.update(structure.blocked_channels)
        return edge_revision_channels(blocked)

    def _boundary_event_metadata(
        self,
        placement: WorldObjectPlacement,
        structure: Optional[BoundaryStructure],
    ) -> Dict[str, Any]:
        """The boundary fact's edge, as the event's directional fields: the senses hint reads its cell and
        neighbours, and a moved boundary's revision bump reads its channels."""
        if (
            placement.kind is not WorldPlacementKind.BOUNDARY
            or placement.boundary_direction is None
            or structure is None
        ):
            return {}
        return {
            "directional_position": placement.position,
            "directional_directions": [
                placement.boundary_direction.value
            ],
            "directional_channels": list(structure.blocked_channels),
        }

    def prepare_object_placement(
        self,
        object_uuid: UUID,
        position: WorldPosition,
        parent_event: Optional[UUID] = None,
        *,
        boundary_direction: Optional[CardinalDirection] = None,
        base_height_steps: Optional[int] = None,
        orientation: Optional[CardinalDirection] = None,
        terminal_release: TerminalOwnerRelease | None = None,
    ) -> Optional[PreparedObjectPlacement]:
        """Admit the first placement without detaching its current container."""
        try:
            candidate = self._object_placement_candidate(
                object_uuid, position, boundary_direction=boundary_direction,
                base_height_steps=base_height_steps, orientation=orientation,
            )
        except ValueError:
            return None
        old = self._object_placements.get(object_uuid)
        if old is not None:
            raise ValueError("object is already placed; use move_object")
        obj = BaseBlock.get(object_uuid)
        assert obj is not None
        if terminal_release is not None and obj.source_entity_uuid != terminal_release.entity_uuid:
            raise ValueError("Terminal item placement belongs to another owner")
        effect = None
        if self._events_enabled:
            structure = obj.get_boundary_structure()
            declaration = SpatialChangeEvent.object_placed(
                position,
                object_uuid,
                candidate,
                parent_event=parent_event,
                blocks_optics=obj.blocks_optics_at_center(),
                blocks_propagation=obj.blocks_propagation(),
                blocks_walking=obj.blocks_walking(),
                object_name=obj.name,
                object_map_char=obj.get_map_char(),
                object_boundary_structure=structure,
                **self._boundary_event_metadata(candidate, structure),
            )
            effect = (declaration.model_copy(update={"phase": EventPhase.EFFECT})
                if terminal_release is not None and terminal_release.mandatory
                else self._accept_event_effect(declaration))
            if effect is None:
                return None
        prepared = PreparedObjectPlacement(obj, candidate, effect)
        if (BaseBlock.get(object_uuid) is not obj
                or object_uuid in self._object_placements):
            self.cancel_object_placement(prepared, "Object changed during placement admission")
            return None
        return prepared

    def prepare_destruction_replacement(
        self, previous_uuid: UUID, replacement_uuid: UUID, destruction: ItemDestructionEvent,
    ) -> tuple[PreparedObjectPlacement, List[Tuple[BaseBlock, WorldObjectPlacement, Optional[Event]]]]:
        """Prepare an exact nonblocking replacement after its holder already broke.

        The composition checks its exact holder association. This spatial seam
        admits only the destroyed holder's unchanged, existing receiving floor;
        it grants no condition retirement or other ownership permission.
        """
        accepted = EventQueue.get_event_by_uuid(destruction.uuid)
        if (not isinstance(accepted, ItemDestructionEvent) or accepted.canceled
                or accepted.item_uuid != destruction.item_uuid
                or accepted.phase not in (EventPhase.EFFECT, EventPhase.COMPLETION)):
            raise ValueError("Replacement requires an accepted holder destruction")
        holder = BaseBlock.get(accepted.item_uuid)
        holder_placement = self._object_placements.get(accepted.item_uuid)
        holder_state = holder.snapshot_item_state() if holder is not None else None
        previous = self._object_placements.get(previous_uuid)
        old, new = BaseBlock.get(previous_uuid), BaseBlock.get(replacement_uuid)
        if (holder_state is None or holder_state.integrity is not ItemIntegrity.DESTROYED
                or holder_placement is None or previous is None or old is None or new is None
                or len({accepted.item_uuid, previous_uuid, replacement_uuid}) != 3
                or replacement_uuid in self._object_placements
                or holder_placement.position != previous.position
                or holder_placement.tile_uuid != previous.tile_uuid
                or holder_placement.base_height_steps != previous.base_height_steps):
            raise ValueError("Replacement requires its destroyed holder and exact receiving floor")
        if any(item.get_boundary_structure() is not None or item.blocks_walking()
                or item.blocks_optics_at_center() or item.blocks_propagation() for item in (old, new)):
            raise ValueError("Destruction replacement must be nonblocking")
        candidate = self._object_placement_candidate(replacement_uuid, previous.position,
            base_height_steps=previous.base_height_steps, orientation=previous.orientation)
        if (previous.kind is not WorldPlacementKind.CENTER or previous.occupies_bands
                or previous.removed_bands or len(previous.covered_supports) != 1
                or candidate != previous.model_copy(update={"object_uuid": replacement_uuid})):
            raise ValueError("Destruction replacement must preserve the exact one-cell support and extent")
        if not self._events_enabled:
            return (PreparedObjectPlacement(new, candidate, None), [(old, previous, None)])
        departure = SpatialChangeEvent.object_removed(previous.position, previous_uuid, previous,
            parent_event=accepted.uuid).model_copy(update={"phase": EventPhase.EFFECT})
        arrival = SpatialChangeEvent.object_placed(candidate.position, replacement_uuid, candidate,
            object_name=new.name, object_map_char=new.get_map_char(),
            parent_event=accepted.uuid).model_copy(update={"phase": EventPhase.EFFECT})
        return (PreparedObjectPlacement(new, candidate, arrival),
            [(old, previous, departure)])

    @staticmethod
    def cancel_object_placement(prepared: PreparedObjectPlacement, reason: str) -> None:
        if prepared.effect is not None and not prepared.effect.canceled:
            canceled = prepared.effect.cancel(status_message=reason)
            if EventQueue.get_event_by_uuid(prepared.effect.uuid) is not None:
                EventQueue.register(canceled)

    def validate_prepared_object_placement(self, prepared: PreparedObjectPlacement) -> bool:
        """Recheck admitted geometry before its caller changes membership."""
        candidate = prepared.placement
        if (BaseBlock.get(prepared.obj.uuid) is not prepared.obj
                or prepared.obj.uuid in self._object_placements):
            self.cancel_object_placement(prepared, "Object changed during placement admission")
            return False
        try:
            current = self._object_placement_candidate(
                prepared.obj.uuid, candidate.position,
                boundary_direction=candidate.boundary_direction,
                base_height_steps=candidate.base_height_steps,
                orientation=candidate.orientation,
            )
        except ValueError:
            self.cancel_object_placement(prepared, "Destination changed during placement admission")
            return False
        if current != candidate:
            self.cancel_object_placement(prepared, "Placement geometry changed during admission")
            return False
        return True

    def commit_object_placement(self, prepared: PreparedObjectPlacement) -> WorldObjectPlacement:
        """Commit admitted geometry and provider fields before completion facts."""
        obj, candidate, effect = prepared.obj, prepared.placement, prepared.effect
        if not self.validate_prepared_object_placement(prepared):
            raise RuntimeError("admitted object placement changed before commit")
        self._replace_placement_bands(candidate, add=True)
        self._object_placements[obj.uuid] = candidate
        self.refresh_object_known_source(obj)
        obj.on_grid_object_placed(candidate)
        self._bump_object_revisions(obj.uuid, self._object_revision_channels(obj), candidate.positions)
        if effect is not None:
            self._complete_event_effect(effect)
        return candidate

    def place_object(
        self, object_uuid: UUID, position: WorldPosition,
        parent_event: Optional[UUID] = None, *,
        boundary_direction: Optional[CardinalDirection] = None,
        base_height_steps: Optional[int] = None,
        orientation: Optional[CardinalDirection] = None,
    ) -> WorldObjectPlacement:
        """Commit a first placement; repeating the exact placement is harmless."""
        if not self._events_enabled:
            candidate = self._object_placement_candidate(
                object_uuid, position, boundary_direction=boundary_direction,
                base_height_steps=base_height_steps, orientation=orientation,
            )
            old = self._object_placements.get(object_uuid)
            if old is not None:
                if old == candidate:
                    return old
                raise ValueError("object is already placed; use move_object")
            obj = BaseBlock.get(object_uuid)
            assert obj is not None
            self._replace_placement_bands(candidate, add=True)
            self._object_placements[obj.uuid] = candidate
            self.refresh_object_known_source(obj)
            obj.on_grid_object_placed(candidate)
            if not self._bulk_loading:
                self._bump_object_revisions(obj.uuid, self._object_revision_channels(obj), candidate.positions)
            return candidate
        candidate = self._object_placement_candidate(
            object_uuid, position, boundary_direction=boundary_direction,
            base_height_steps=base_height_steps, orientation=orientation,
        )
        old = self._object_placements.get(object_uuid)
        if old is not None and old == candidate:
            return old
        prepared = self.prepare_object_placement(
            object_uuid, position, parent_event,
            boundary_direction=boundary_direction,
            base_height_steps=base_height_steps, orientation=orientation,
        )
        if prepared is None:
            raise ValueError("object placement was canceled")
        return self.commit_object_placement(prepared)

    def place_object_assembly(
        self, object_uuids: Tuple[UUID, ...], position: WorldPosition,
        boundary_direction: CardinalDirection, *,
        connector_definition: Optional[TraversalConnectorDefinition] = None,
    ) -> Tuple[WorldObjectPlacement, ...]:
        """Accept every component and its passage before committing any placement."""
        if not object_uuids or len(set(object_uuids)) != len(object_uuids):
            raise ValueError("assembly requires unique ordered objects")
        pending: Dict[UUID, WorldObjectPlacement] = {}
        objects: list[BaseBlock] = []
        for identity in object_uuids:
            obj = BaseBlock.get(identity)
            if obj is None or identity in self._object_placements:
                raise ValueError("assembly component must be registered and unplaced")
            if identity != object_uuids[0] and obj.get_supporting_object_uuid() not in pending:
                raise ValueError("assembly components must follow their parent")
            pending[identity] = self._object_placement_candidate(identity, position,
                boundary_direction=boundary_direction, pending_placements=pending)
            objects.append(obj)
        connector = None
        if connector_definition is not None:
            if connector_definition.authored_id in self._connector_uuid_by_authored_id:
                raise ValueError("assembly connector is already registered")
            connector = self._build_connector(connector_definition)
        effects: list[Event] = []
        if self._events_enabled:
            try:
                for obj in objects:
                    candidate = pending[obj.uuid]
                    structure = obj.get_boundary_structure()
                    declaration = SpatialChangeEvent.object_placed(position, obj.uuid, candidate,
                        blocks_optics=obj.blocks_optics_at_center(), blocks_propagation=obj.blocks_propagation(),
                        blocks_walking=obj.blocks_walking(), object_name=obj.name, object_map_char=obj.get_map_char(),
                        object_boundary_structure=structure,
                        **self._boundary_event_metadata(candidate, structure))
                    effect = self._accept_event_effect(declaration)
                    if effect is None:
                        raise ValueError("assembly component placement was canceled")
                    effects.append(effect)
                if connector is not None:
                    effect = self._connector_change_effect(TraversalConnectorChangeOperation.REGISTER,
                        connector_uuid=connector.uuid, authored_id=connector.authored_id,
                        old_connector=None, new_connector=connector, parent_event=None)
                    if effect is None:
                        raise ValueError("window passage registration was canceled")
                    effects.append(effect)
                checked: Dict[UUID, WorldObjectPlacement] = {}
                for obj in objects:
                    if BaseBlock.get(obj.uuid) is not obj or obj.uuid in self._object_placements:
                        raise ValueError("assembly changed during admission")
                    current = self._object_placement_candidate(obj.uuid, position,
                        boundary_direction=boundary_direction, pending_placements=checked)
                    if current != pending[obj.uuid]:
                        raise ValueError("assembly geometry changed during admission")
                    checked[obj.uuid] = current
                if connector is not None and not self.connector_supports_are_current(connector):
                    raise ValueError("assembly connector supports changed during admission")
            except Exception:
                for effect in effects:
                    EventQueue.register(effect.cancel("Assembly admission failed"))
                raise
        for obj in objects:
            candidate = pending[obj.uuid]
            self._replace_placement_bands(candidate, add=True)
            self._object_placements[obj.uuid] = candidate
            self.refresh_object_known_source(obj)
            self._bump_object_revisions(obj.uuid, self._object_revision_channels(obj), candidate.positions)
        if connector is not None:
            self._index_connector(connector)
            self._connector_revision += 1
        for effect in effects:
            self._complete_event_effect(effect)
        return tuple(pending.values())

    def prepare_object_sections(self, sections: Tuple[Tuple[UUID, WorldPosition], ...],
                              *, parent_event: Optional[UUID] = None) -> tuple[PreparedObjectPlacement, ...]:
        """Admit a wall's independent roots before publishing any placed section."""
        if not sections or len({identity for identity, _ in sections}) != len(sections):
            raise ValueError("wall requires unique ordered section identities")
        candidates = [self._object_placement_candidate(identity, anchor) for identity, anchor in sections]
        effects: list[Event] = []
        admitted_objects: list[BaseBlock] = []
        try:
            for (identity, _), candidate in zip(sections, candidates):
                obj = BaseBlock.get(identity)
                if obj is None or identity in self._object_placements or obj.get_supporting_object_uuid() is not None:
                    raise ValueError("wall section must be an unplaced independent root")
                admitted_objects.append(obj)
                if self._events_enabled:
                    declaration = SpatialChangeEvent.object_placed(candidate.position, identity, candidate,
                        parent_event=parent_event, blocks_optics=obj.blocks_optics_at_center(),
                        blocks_propagation=obj.blocks_propagation(), blocks_walking=obj.blocks_walking(),
                        object_name=obj.name, object_map_char=obj.get_map_char())
                    effect = self._accept_event_effect(declaration)
                    if effect is None:
                        raise ValueError("wall section placement was canceled")
                    effects.append(effect)
            if self._events_enabled:
                for (identity, anchor), candidate in zip(sections, candidates):
                    if identity in self._object_placements or self._object_placement_candidate(identity, anchor) != candidate:
                        raise ValueError("wall section changed during admission")
        except Exception:
            for effect in effects:
                EventQueue.register(effect.cancel("Wall section admission failed"))
            raise
        return tuple(PreparedObjectPlacement(admitted_objects[index],candidate,
            effects[index] if self._events_enabled else None) for index,candidate in enumerate(candidates))

    def commit_object_sections(self, prepared: tuple[PreparedObjectPlacement, ...], *, publish: bool = True,
                               connector_definitions: tuple[TraversalConnectorDefinition, ...] = (),
                               clear_receivers: tuple[tuple[int, int, int], ...] = ()) -> Tuple[WorldObjectPlacement, ...]:
        """Admit all sections and their finite connectors, commit, then publish."""
        if connector_definitions and not publish:
            raise ValueError("A connected assembly publishes its complete commit")
        connectors = []
        effects = []
        try:
            for definition in connector_definitions:
                if (definition.authored_id in self._connector_uuid_by_authored_id
                        or any(row.authored_id == definition.authored_id for row in connectors)):
                    raise ValueError("Duplicate assembly connector")
                connector = self._build_connector(definition)
                effect = (self._connector_change_effect(TraversalConnectorChangeOperation.REGISTER,
                    connector_uuid=connector.uuid, authored_id=connector.authored_id,
                    old_connector=None, new_connector=connector, parent_event=None) if self._events_enabled else None)
                if self._events_enabled and effect is None:
                    raise ValueError("Assembly connector registration was refused")
                connectors.append(connector)
                if effect is not None:
                    effects.append(effect)
            if any((tile := self.get_tile(x, y, height)) is None
                    or tile.get_movement_cost(MovementMode.WALKING) <= 0
                    or self.get_entities_at((x, y, height)) or any(tile.get_center_object_bands())
                    for x, y, height in clear_receivers):
                raise ValueError("Assembly receiving space changed during admission")
            if (not all(self.validate_prepared_object_placement(token) for token in prepared)
                    or not all(self.connector_supports_are_current(row) for row in connectors)):
                raise ValueError("Assembly changed during admission")
            if any(row.authored_id in self._connector_uuid_by_authored_id
                    or row.uuid in self._connectors_by_uuid for row in connectors):
                raise ValueError("Assembly connector identity changed during admission")
        except BaseException:
            for effect in effects:
                effect.cancel("Assembly admission failed")
            raise
        for token in prepared:
            obj, candidate = token.obj, token.placement
            self._replace_placement_bands(candidate, add=True)
            self._object_placements[obj.uuid] = candidate
            self.refresh_object_known_source(obj)
            self._bump_object_revisions(obj.uuid, self._object_revision_channels(obj), candidate.positions)
        for connector in connectors:
            self._index_connector(connector)
            self._connector_revision += 1
        if connectors:
            for token in prepared:
                token.obj.on_grid_object_placed(token.placement)
        if publish:
            errors = []
            try:
                self.publish_object_sections(prepared)
            except BaseException as error:
                errors.append(error)
            for effect in effects:
                try:
                    self._complete_event_effect(effect)
                except BaseException as error:
                    errors.append(error)
            if errors:
                raise BaseExceptionGroup("Committed assembly publication failed", errors)
        return tuple(token.placement for token in prepared)

    def publish_object_sections(self, prepared: tuple[PreparedObjectPlacement, ...]) -> None:
        errors=[]
        for token in prepared:
            if token.effect is not None:
                try:self._complete_event_effect(token.effect)
                except BaseException as error:errors.append(error)
        if errors:raise BaseExceptionGroup("Wall section publication failed",errors)

    def place_object_sections(self, sections: Tuple[Tuple[UUID, WorldPosition], ...],
                              *, parent_event: Optional[UUID] = None) -> Tuple[WorldObjectPlacement, ...]:
        return self.commit_object_sections(self.prepare_object_sections(sections,parent_event=parent_event))

    def move_object(
        self,
        object_uuid: UUID,
        position: WorldPosition,
        parent_event: Optional[UUID] = None,
        *,
        boundary_direction: Optional[CardinalDirection] = None,
        base_height_steps: Optional[int] = None,
        orientation: Optional[CardinalDirection] = None,
    ) -> WorldObjectPlacement:
        """Atomically replace one existing exact placement."""
        previous = self._object_placements.get(object_uuid)
        if previous is None:
            raise ValueError("object is not placed; use place_object")
        candidate = self._object_placement_candidate(
            object_uuid,
            position,
            boundary_direction=boundary_direction,
            base_height_steps=base_height_steps,
            orientation=orientation,
        )
        if candidate == previous:
            return previous
        obj = BaseBlock.get(object_uuid)
        assert obj is not None
        departure_effect: Optional[Event] = None
        arrival_effect: Optional[Event] = None
        if self._events_enabled:
            structure = obj.get_boundary_structure()
            departure = SpatialChangeEvent.object_removed(
                previous.position,
                object_uuid,
                previous,
                parent_event=parent_event,
                blocks_optics=obj.blocks_optics_at_center(),
                blocks_propagation=obj.blocks_propagation(),
                blocks_walking=obj.blocks_walking(),
                object_boundary_structure=structure,
                **self._boundary_event_metadata(previous, structure),
            ).with_updates(old_position=candidate.position)
            arrival = SpatialChangeEvent.object_placed(
                candidate.position,
                object_uuid,
                candidate,
                previous_placement=previous,
                parent_event=parent_event,
                blocks_optics=obj.blocks_optics_at_center(),
                blocks_propagation=obj.blocks_propagation(),
                blocks_walking=obj.blocks_walking(),
                object_name=obj.name,
                object_map_char=obj.get_map_char(),
                object_boundary_structure=structure,
                **self._boundary_event_metadata(candidate, structure),
            ).with_updates(old_position=previous.position)
            departure_effect = self._accept_event_effect(departure)
            if departure_effect is None:
                raise ValueError("object relocation departure was canceled")
            try:
                arrival_effect = self._accept_event_effect(arrival)
            except Exception:
                cancellation = departure_effect.cancel(
                    "object relocation arrival failed",
                )
                EventQueue.register(
                    cancellation.model_copy(update={"use_register": True}),
                )
                raise
            if arrival_effect is None:
                cancellation = departure_effect.cancel(
                    "object relocation arrival was canceled",
                )
                EventQueue.register(
                    cancellation.model_copy(update={"use_register": True}),
                )
                raise ValueError("object relocation arrival was canceled")
        self._replace_placement_bands(previous, add=False)
        self._replace_placement_bands(candidate, add=True)
        self._object_placements[object_uuid] = candidate
        self.refresh_object_known_source(obj)
        self._bump_object_revisions(obj.uuid, self._object_revision_channels(obj), set(previous.positions) | set(candidate.positions))
        if departure_effect is not None:
            self._complete_event_effect(departure_effect)
        if arrival_effect is not None:
            self._complete_event_effect(arrival_effect)
        return candidate

    def orient_object(
        self,
        object_uuid: UUID,
        orientation: Optional[CardinalDirection],
        parent_event: Optional[UUID] = None,
    ) -> WorldObjectPlacement:
        """Commit one object's facing and the footprint it resolves."""
        previous = self._object_placements.get(object_uuid)
        if previous is None:
            raise ValueError("object is not placed")
        candidate = self._object_placement_candidate(
            object_uuid,
            previous.position,
            boundary_direction=previous.boundary_direction,
            base_height_steps=previous.base_height_steps,
            orientation=orientation,
        )
        if candidate == previous:
            return previous
        obj = BaseBlock.get(object_uuid)
        if obj is None:
            raise ValueError(f"placed object {object_uuid} is not registered")
        # A turn changes what blocks where when it moves the footprint or swaps a diagonal piece's diagonal.
        local = obj.get_world_placement_spec().cell_diagonal
        changed_channels = (self._object_revision_channels(obj) if candidate.positions != previous.positions
                            or world_cell_diagonal(local, candidate.orientation)
                            != world_cell_diagonal(local, previous.orientation) else frozenset())
        effect = None
        if self._events_enabled:
            declaration = SpatialChangeEvent.object_changed(
                previous.position,
                object_uuid,
                placement=candidate,
                previous_placement=previous,
                blocks_optics_changed=SpatialChannel.OPTICAL in changed_channels,
                blocks_propagation_changed=SpatialChannel.PROPAGATION in changed_channels,
                blocks_walking_changed=SpatialChannel.MOVEMENT in changed_channels,
                parent_event=parent_event,
                object_name=obj.name,
                object_map_char=obj.get_map_char(),
                object_blocks_movement=obj.blocks_walking(),
                object_blocks_optics=obj.blocks_optics_at_center(),
                object_blocks_propagation=obj.blocks_propagation(),
            )
            effect = self._accept_event_effect(declaration)
            if effect is None:
                raise ValueError("object orientation change was canceled")
        self._replace_placement_bands(previous, add=False)
        self._replace_placement_bands(candidate, add=True)
        self._object_placements[object_uuid] = candidate
        self.refresh_object_known_source(obj)
        self._bump_object_revisions(object_uuid, changed_channels, set(previous.positions) | set(candidate.positions))
        if effect is not None:
            self._complete_event_effect(effect)
        return candidate

    def prepare_object_removals(
        self, object_uuids: Tuple[UUID, ...], parent_event: Optional[UUID] = None,
        clear_object_location: bool = True, *, terminal_release: TerminalOwnerRelease | None = None,
    ) -> Optional[List[Tuple[BaseBlock, WorldObjectPlacement, Optional[Event]]]]:
        """Admit a finite owned construction's item removals without mutation."""
        identities = list(dict.fromkeys(object_uuids))
        if any(identity not in self._object_placements for identity in identities):
            return None
        if clear_object_location:
            for identity in identities:
                identities.extend(key for key in self._object_placements
                    if key not in identities and (provider := BaseBlock.get(key)) is not None
                    and provider.get_supporting_object_uuid() == identity)
        prepared: List[Tuple[BaseBlock, WorldObjectPlacement, Optional[Event]]] = []
        causes: Dict[UUID, Optional[UUID]] = dict.fromkeys(identities, parent_event)
        for identity in identities:
            previous = self._object_placements.get(identity)
            obj = BaseBlock.get(identity)
            if previous is None or obj is None:
                self.cancel_object_removals(prepared, "Construction changed before removal")
                return None
            if terminal_release is not None and not obj.permits_terminal_retirement(terminal_release):
                self.cancel_object_removals(prepared, "Object is not owned by this terminal release")
                raise ValueError("Terminal object removal requires its exact native owner")
            supporting_uuid = obj.get_supporting_object_uuid()
            cause = causes.get(supporting_uuid, parent_event) if supporting_uuid is not None else parent_event
            effect = None
            if self._events_enabled:
                declaration = SpatialChangeEvent.object_removed(
                    previous.position, identity, previous, parent_event=cause,
                    blocks_optics=obj.blocks_optics_at_center(), blocks_propagation=obj.blocks_propagation(),
                    blocks_walking=obj.blocks_walking(), object_boundary_structure=obj.get_boundary_structure(),
                    **self._boundary_event_metadata(previous, obj.get_boundary_structure()))
                effect = (declaration.model_copy(update={"phase": EventPhase.EFFECT})
                    if terminal_release is not None and terminal_release.mandatory
                    else self._accept_event_effect(declaration))
                if effect is None:
                    self.cancel_object_removals(prepared, "Construction removal was canceled")
                    return None
            prepared.append((obj, previous, effect))
            causes[identity] = effect.uuid if effect is not None else parent_event
        if any(self._object_placements.get(obj.uuid) != previous for obj, previous, _ in prepared):
            self.cancel_object_removals(prepared, "Construction placement changed before removal")
            return None
        return prepared

    @staticmethod
    def cancel_object_removals(prepared: List[Tuple[BaseBlock, WorldObjectPlacement, Optional[Event]]],
                               reason: str) -> None:
        errors: list[BaseException] = []
        for _, _, effect in prepared:
            if effect is not None and not effect.canceled:
                try:
                    canceled = effect.cancel(status_message=reason)
                    if EventQueue.get_event_by_uuid(effect.uuid) is not None:
                        EventQueue.register(canceled)
                except BaseException as error:
                    errors.append(error)
        if errors:
            raise BaseExceptionGroup("Object removal cancellation failed", errors)

    def commit_object_removals(self, prepared: List[Tuple[BaseBlock, WorldObjectPlacement, Optional[Event]]],
                               *, clear_object_location: bool = True,
                               parent_event: Optional[UUID] = None,
                               publish: bool = True) -> CommittedObjectRemovals:
        """Commit only the exact admitted placements, then publish after-values."""
        if not publish and (clear_object_location or any(
                connector.owner_uuid in {obj.uuid for obj, _, _ in prepared}
                or (connector.aperture is not None and connector.aperture.frame_uuid in
                {obj.uuid for obj, _, _ in prepared}) for connector in self.get_all_connectors())):
            raise ValueError("Unpublished object removal requires caller-owned location cleanup and no connectors")
        if any(self._object_placements.get(obj.uuid) != previous for obj, previous, _ in prepared):
            self.cancel_object_removals(prepared, "Construction changed after admission")
            raise RuntimeError("admitted object removal changed before commit")
        for obj, previous, _ in prepared:
            self._replace_placement_bands(previous, add=False)
            del self._object_placements[obj.uuid]
            self._remove_object_known_source(obj.uuid)
            self._bump_object_revisions(obj.uuid, self._object_revision_channels(obj), previous.positions)
        effects: list[Event] = []
        light_changes: list[SpatialChangeEvent] = []
        for obj, previous, effect in reversed(prepared):
            self.remove_object_connectors(obj.uuid, effect.uuid if effect is not None else parent_event)
            if clear_object_location:
                obj.on_grid_object_removed(previous.position, parent_event=effect)
            if effect is not None:
                if publish:
                    self._complete_event_effect(effect)
                else:
                    if isinstance(effect, SpatialChangeEvent) and effect.senses_hint is not None and effect.senses_hint.requires_light_recompute:
                        changed = self.recompute_lights_at_positions(effect.get_affected_positions(),
                            parent_event=effect.uuid, publish=False)
                        light = self.snapshot_light_change(list(changed), parent_event=effect.uuid)
                        if light is not None:
                            light_changes.append(light)
                    effects.append(effect.model_copy(update=self._spatial_world_after_values(effect)))
        return CommittedObjectRemovals(tuple(effects), tuple(light_changes), published=publish)

    def publish_object_removals(self, committed: CommittedObjectRemovals) -> None:
        """Publish retained after-values without repeating any removal mechanics."""
        if committed.published:
            return
        committed.published = True
        errors: list[BaseException] = []
        prop_positions: Set[WorldPosition] = set()
        root_effect: Optional[Event] = None
        if self._dynamic_boundary_conditions:
            for effect in committed.effects:
                if self._event_changes_propagation(effect) and isinstance(effect, SpatialChangeEvent):
                    prop_positions.update(effect.get_affected_positions())
                    if effect.directional_position is not None:
                        prop_positions.add(effect.directional_position)
                    if root_effect is None:
                        root_effect = effect
        pending_zone_changes: List[Event] = []
        if prop_positions and self._deferred_boundary_sync_depth > 0:
            self._deferred_boundary_positions.update(prop_positions)
            prop_positions.clear()
        opens_group = bool(prop_positions) and EventQueue.open_group() is None
        with EventQueue.group(GroupEntryKind.ZONE_MOVE, root=root_effect) if opens_group else nullcontext() as group:
            if opens_group and group is not None:
                for effect in committed.effects:
                    group.completes_after.add(effect.lineage_uuid)
            if prop_positions and root_effect is not None:
                try:
                    pending_zone_changes = self._flush_dynamic_conditions(prop_positions, parent_event=root_effect)
                    target_group = group if opens_group else EventQueue.open_group()
                    if target_group is not None:
                        for change in pending_zone_changes:
                            target_group.completes_after.add(change.lineage_uuid)
                except BaseException as error:
                    errors.append(error)
            for change in committed.light_changes:
                try:
                    self.publish_committed_spatial_event(change)
                except BaseException as error:
                    errors.append(error)
            self._record_group_completions(
                group if opens_group else EventQueue.open_group(),
                committed.effects,
                pending_zone_changes,
                opened_here=opens_group,
            )
        for change in pending_zone_changes:
            try:
                change.phase_to(EventPhase.COMPLETION)
            except BaseException as error:
                errors.append(error)
        for effect in committed.effects:
            try:
                EventQueue.register(effect.phase_to(EventPhase.COMPLETION))
            except BaseException as error:
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("Committed object removal publication failed", errors)

    def remove_object(self, object_uuid: UUID, parent_event: Optional[UUID] = None,
                      clear_object_location: bool = True) -> bool:
        """Remove a support and attached placements as one accepted change."""
        prepared = self.prepare_object_removals((object_uuid,), parent_event, clear_object_location)
        if prepared is None:
            return False
        self.commit_object_removals(prepared, clear_object_location=clear_object_location,
                                    parent_event=parent_event)
        return True

    def prepare_object_boundary_structure(
        self, object_uuid: UUID, structure: BoundaryStructure, *,
        is_open: bool, parent_event: Optional[UUID] = None,
    ) -> Optional[SpatialChangeEvent]:
        """Admit a door's exact boundary change before its owner mutates state."""
        placement = self._object_placements.get(object_uuid)
        provider = BaseBlock.get(object_uuid)
        if provider is None or placement is None or placement.kind is not WorldPlacementKind.BOUNDARY:
            raise ValueError("boundary structure requires a placed boundary provider")
        previous = provider.get_boundary_structure()
        if previous is None:
            raise ValueError("boundary provider has no current structure")
        changed = tuple(channel for channel in WorldEdgeChannel
            if (channel in previous.blocked_channels) != (channel in structure.blocked_channels))
        channels = edge_revision_channels(changed)
        assert placement.boundary_direction is not None
        declaration = SpatialChangeEvent.object_changed(
            placement.position, object_uuid,
            blocks_optics_changed=SpatialChannel.OPTICAL in channels,
            blocks_propagation_changed=SpatialChannel.PROPAGATION in channels,
            blocks_walking_changed=SpatialChannel.MOVEMENT in channels,
            placement=placement, previous_placement=placement, parent_event=parent_event,
            object_name=provider.name, object_map_char=provider.get_map_char(),
            object_blocks_movement=provider.blocks_walking(),
            object_blocks_optics=provider.blocks_optics_at_center(),
            object_blocks_propagation=provider.blocks_propagation(),
            object_is_open=is_open, object_boundary_structure=structure,
            directional_position=placement.position,
            directional_directions=[placement.boundary_direction.value], directional_channels=list(changed))
        if not self._events_enabled:
            return declaration.model_copy(update={"phase": EventPhase.EXECUTION})
        admitted = EventQueue.publish_declaration(declaration)
        if admitted.canceled:
            return None
        admitted = admitted.phase_to(EventPhase.EXECUTION)
        if admitted.canceled:
            return None
        if (admitted.object_uuid != object_uuid or admitted.placement != placement
                or admitted.object_boundary_structure != structure or admitted.object_is_open is not is_open
                or admitted.directional_channels != list(changed)):
            admitted.cancel(status_message="Door boundary proposal changed during admission")
            return None
        return admitted

    def commit_object_boundary_structure(self, admitted: SpatialChangeEvent) -> None:
        """Commit invalidation after the admitted door state changes, without callbacks."""
        provider = BaseBlock.get(admitted.object_uuid)
        if (provider is None or self._object_placements.get(admitted.object_uuid) != admitted.placement
                or provider.get_boundary_structure() != admitted.object_boundary_structure
                or provider.get_spatial_open_state() is not admitted.object_is_open):
            raise RuntimeError("admitted door boundary changed before commit")
        assert admitted.object_uuid is not None and admitted.placement is not None
        assert admitted.directional_channels is not None
        self._bump_object_revisions(admitted.object_uuid, edge_revision_channels(admitted.directional_channels),
            admitted.placement.positions)

    def publish_object_boundary_structure(self, admitted: SpatialChangeEvent) -> None:
        """Observe a committed door change; EFFECT reactions cannot veto it."""
        if not self._events_enabled:
            return
        effect = admitted.model_copy(update={"use_register": False}).phase_to(EventPhase.EFFECT)
        has_dynamic = (
            bool(self._dynamic_boundary_conditions)
            and self._event_changes_propagation(effect)
            and self._deferred_boundary_sync_depth == 0
        )
        opens_group = has_dynamic and EventQueue.open_group() is None
        pending_zone_changes: List[Event] = []
        errors: list[BaseException] = []
        try:
            with EventQueue.group(GroupEntryKind.ZONE_MOVE, root=effect) if opens_group else nullcontext() as group:
                if opens_group and group is not None:
                    group.completes_after.add(effect.lineage_uuid)
                try:
                    EventQueue.publish_committed_phase(effect)
                finally:
                    self._settle_object_presence_before_completion(effect)
                    pending_zone_changes = self._sync_dynamic_conditions_before_spatial_completion(effect)
                    self._recompute_lights_before_spatial_completion(effect)
                    self._record_group_completions(
                        group if opens_group else EventQueue.open_group(),
                        (effect,),
                        pending_zone_changes,
                        opened_here=opens_group,
                    )
        except BaseException as error:
            errors.append(error)
        for change in pending_zone_changes:
            try:
                change.phase_to(EventPhase.COMPLETION)
            except BaseException as error:
                errors.append(error)
        try:
            completed = effect.model_copy(update={"use_register": False}).phase_to(
                EventPhase.COMPLETION, **self._spatial_world_after_values(effect))
            EventQueue.register_completion_sequence((completed.model_copy(update={"use_register": True}),))
        except BaseException as error:
            errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("Committed boundary publication failed", errors)

    def remove_object_section(self, object_uuid: UUID, volume: ObjectSectionVolume,
                              parent_event: Event) -> bool:
        """Subtract admitted native object bands; retain the live identity and anchor."""
        previous = self._object_placements.get(object_uuid)
        provider = BaseBlock.get(object_uuid)
        if previous is None or provider is None:
            return False
        removed = tuple((x, y, height) for x, y, z in previous.positions
            for height in previous.band_heights((x, y, z)) if volume.contains_band((x, y), height))
        if not removed:
            return False
        candidate = previous.model_copy(update={"removed_bands": (*previous.removed_bands, *removed)})
        if not candidate.positions:
            return False  # Whole retirement belongs to the item's existing owner.
        channels = self._object_revision_channels(provider)
        declaration = SpatialChangeEvent.object_changed(previous.position, object_uuid,
            placement=candidate, previous_placement=previous, parent_event=parent_event.uuid,
            blocks_optics_changed=SpatialChannel.OPTICAL in channels,
            blocks_propagation_changed=SpatialChannel.PROPAGATION in channels,
            blocks_walking_changed=SpatialChannel.MOVEMENT in channels,
            object_name=provider.name, object_map_char=provider.get_map_char(),
            object_blocks_movement=provider.blocks_walking(),
            object_blocks_optics=provider.blocks_optics_at_center(),
            object_blocks_propagation=provider.blocks_propagation(),
        ).with_updates(removed_object_volume=volume)
        effect = self._accept_event_effect(declaration) if self._events_enabled else None
        if self._events_enabled and effect is None:
            return False
        if self._object_placements.get(object_uuid) != previous:
            if effect is not None:
                effect.cancel("Object changed before section removal")
            return False
        self._replace_placement_bands(previous, add=False)
        self._replace_placement_bands(candidate, add=True)
        self._object_placements[object_uuid] = candidate
        self.refresh_object_known_source(provider)
        provider.on_grid_object_placed(candidate)
        self._bump_object_revisions(object_uuid, channels, set(previous.positions) | set(candidate.positions))
        provider.on_object_section_removed(volume, effect or parent_event)
        if effect is not None:
            self._complete_event_effect(effect)
        return True

    def refresh_object_state(
        self, previous: ItemPresentationState, current: ItemPresentationState,
        *, parent_event: Optional[UUID] = None,
    ) -> None:
        """Reindex and publish one committed physical change on the same item."""
        identity = current.item_uuid
        old = self._object_placements[identity]
        provider = BaseBlock.get(identity)
        if provider is None or previous.item_uuid != identity:
            raise ValueError("physical state change requires the same registered item")
        spec = provider.get_world_placement_spec()
        placement = self._object_placement_candidate(identity, old.position,
            boundary_direction=old.boundary_direction if spec.kind is WorldPlacementKind.BOUNDARY else None,
            base_height_steps=old.base_height_steps, orientation=old.orientation)
        self._replace_placement_bands(old, add=False)
        self._replace_placement_bands(placement, add=True)
        self._object_placements[identity] = placement
        self.refresh_object_known_source(provider)
        blocked: Set[WorldEdgeChannel] = set()
        for state in (previous, current):
            if state.blocks_movement:
                blocked.add(WorldEdgeChannel.MOVEMENT)
            if state.blocks_optics:
                blocked.add(WorldEdgeChannel.OPTICAL)
            if state.blocks_propagation:
                blocked.add(WorldEdgeChannel.PROPAGATION)
            if state.boundary_structure is not None:
                blocked.update(state.boundary_structure.blocked_channels)
        channels = edge_revision_channels(blocked)
        self._bump_object_revisions(identity, channels, set(old.positions) | set(placement.positions))
        boundary = old.boundary_direction or placement.boundary_direction
        event = SpatialChangeEvent.object_changed(placement.position, identity,
            placement=placement, previous_placement=old, parent_event=parent_event,
            blocks_optics_changed=SpatialChannel.OPTICAL in channels,
            blocks_propagation_changed=SpatialChannel.PROPAGATION in channels,
            blocks_walking_changed=SpatialChannel.MOVEMENT in channels,
            object_name=current.name, object_map_char=current.map_char,
            object_blocks_movement=current.blocks_movement, object_blocks_optics=current.blocks_optics,
            object_blocks_propagation=current.blocks_propagation, object_is_open=current.is_open,
            object_boundary_structure=current.boundary_structure,
            directional_position=old.position if boundary is not None else None,
            directional_directions=[boundary.value] if boundary is not None else None,
            directional_channels=sorted(blocked) if boundary is not None else None,
        ).with_updates(object_state=current)
        self.publish_committed_spatial_event(event)

    def get_objects_at(self, position: WorldPosition) -> Set[UUID]:
        """Return objects from the exact Tile's local center and side bands."""
        tile = self._tiles.get(position)
        if tile is None:
            return set()
        object_uuids = tile.get_center_object_uuids()
        sides = self._boundary_candidate_cells.get(self._spatial_chunk(position), {}).get(position, {})
        for identities in sides.values():
            object_uuids.update(identities)
        return object_uuids

    def get_boundary_objects_facing(self, position: WorldPosition) -> Set[UUID]:
        """The boundary objects on neighbouring Tiles' sides toward this cell: the far side of a boundary, seen
        from here (`get_objects_at` holds this Tile's own sides). `placement_support_cells` decides the cells."""
        x, y, z = position
        return {identity for owner, _, identities in self.boundary_sides_in_box((x - 1, y - 1, x + 1, y + 1))
                if owner != position for identity in identities
                if position in placement_support_cells(self._object_placements[identity])}

    def get_center_objects_at(
        self,
        position: WorldPosition,
        height: Optional[int] = None,
    ) -> Set[UUID]:
        """Return exact center-band members on one Tile."""
        tile = self._tiles.get(position)
        if tile is None:
            return set()
        return tile.get_center_object_uuids(height)

    def get_boundary_objects_at(
        self,
        position: WorldPosition,
        direction: CardinalDirection,
        height: Optional[int] = None,
    ) -> Set[UUID]:
        """Return exact side-band members on one owner Tile."""
        tile = self._tiles.get(position)
        if tile is None:
            return set()
        return tile.get_boundary_object_uuids(direction, height)

    def has_boundary_objects_at(
        self, position: WorldPosition, direction: CardinalDirection,
        height: Optional[int] = None,
    ) -> bool:
        """Read the current Tile side without copying its provider identities."""
        tile = self._tiles.get(position)
        return tile is not None and tile.has_boundary_objects(direction, height)

    def get_object_placement(
        self,
        object_uuid: UUID,
    ) -> Optional[WorldObjectPlacement]:
        """Return one immutable exact placement, if present."""
        return self._object_placements.get(object_uuid)

    def iter_object_placements(self) -> Tuple[WorldObjectPlacement, ...]:
        """Return a deterministic immutable snapshot of all placements."""
        return tuple(
            self._object_placements[object_uuid]
            for object_uuid in sorted(self._object_placements, key=str)
        )

    def get_object_position(self, object_uuid: UUID) -> Optional[WorldPosition]:
        """Get an object's grid position, or None if not placed."""
        placement = self._object_placements.get(object_uuid)
        return placement.position if placement is not None else None

    @staticmethod
    def _opposite_direction(
        direction: CardinalDirection,
    ) -> CardinalDirection:
        """Return the opposite member of the one canonical direction enum."""
        return {
            CardinalDirection.NORTH: CardinalDirection.SOUTH,
            CardinalDirection.SOUTH: CardinalDirection.NORTH,
            CardinalDirection.EAST: CardinalDirection.WEST,
            CardinalDirection.WEST: CardinalDirection.EAST,
        }[direction]

    @staticmethod
    def _transition_direction(
        source: WorldPosition,
        destination: WorldPosition,
    ) -> CardinalDirection:
        """Return the source-owned side crossed by one cardinal transition."""
        delta = (
            destination[0] - source[0],
            destination[1] - source[1],
        )
        try:
            return {
                (0, 1): CardinalDirection.NORTH,
                (0, -1): CardinalDirection.SOUTH,
                (1, 0): CardinalDirection.EAST,
                (-1, 0): CardinalDirection.WEST,
            }[delta]
        except KeyError as error:
            raise ValueError(
                "world-edge endpoints must be cardinally adjacent"
            ) from error

    def _boundary_contributions(
        self,
        position: WorldPosition,
        direction: CardinalDirection,
    ) -> Tuple[WorldEdgeStructuralContribution, ...]:
        """Derive one exact owner-Tile side layer from placed providers."""
        contributions: List[WorldEdgeStructuralContribution] = []
        for provider_uuid in sorted(
            self.get_boundary_objects_at(position, direction),
            key=str,
        ):
            provider = BaseBlock.get(provider_uuid)
            placement = self._object_placements.get(provider_uuid)
            if provider is None or placement is None:
                continue
            if (
                placement.kind is not WorldPlacementKind.BOUNDARY
                or (placement.position != position and position not in placement.positions)
                or placement.boundary_direction is not direction
            ):
                continue
            structure = provider.get_boundary_structure()
            if structure is None:
                continue
            contributions.append(
                WorldEdgeStructuralContribution(
                    provider_uuid=provider_uuid,
                    base_height_steps=placement.base_height_steps,
                    top_height_steps=placement.top_height_steps,
                    blocked_channels=structure.blocked_channels,
                    contact_passage=structure.contact_passage,
                )
            )
        return tuple(contributions)

    def get_world_edge(
        self,
        source: WorldPosition,
        destination: WorldPosition,
    ) -> WorldEdgeView:
        """Derive one ordered edge from the two incident Tile-side layers."""
        key = AdjacentEdgeKey.between(source, destination)
        source_tile = self._tiles.get(source)
        destination_tile = self._tiles.get(destination)
        if source_tile is None or destination_tile is None:
            raise ValueError(
                "world-edge endpoints must both have supporting Tiles"
            )
        exit_direction = self._transition_direction(source, destination)
        entry_direction = self._opposite_direction(exit_direction)
        return WorldEdgeView(
            key=key,
            source_position=source,
            destination_position=destination,
            source_tile_uuid=source_tile.uuid,
            destination_tile_uuid=destination_tile.uuid,
            source_height_steps=source_tile.height,
            destination_height_steps=destination_tile.height,
            elevation_delta_steps=(
                destination_tile.height - source_tile.height
            ),
            source_surface_kind=source_tile.elevation_surface_kind,
            destination_surface_kind=destination_tile.elevation_surface_kind,
            source_slope_axis=source_tile.slope_axis,
            destination_slope_axis=destination_tile.slope_axis,
            exit_direction=exit_direction,
            entry_direction=entry_direction,
            exit_contributions=self._boundary_contributions(
                source,
                exit_direction,
            ),
            entry_contributions=self._boundary_contributions(
                destination,
                entry_direction,
            ),
        )

    def _refresh_boundary_candidate_cell(self, position: WorldPosition) -> None:
        """Index native side membership after its owning Tile bands settle."""
        tile = self._tiles.get(position)
        chunk = self._spatial_chunk(position)
        was_indexed = position in self._boundary_candidate_cells.get(chunk, {})
        sides = tile.snapshot_boundary_object_uuids() if tile is not None else {}
        if any(sides.values()):
            self._boundary_candidate_cells[chunk][position] = sides
        elif chunk in self._boundary_candidate_cells:
            self._boundary_candidate_cells[chunk].pop(position, None)
            if not self._boundary_candidate_cells[chunk]:
                del self._boundary_candidate_cells[chunk]
        # A column with no sides before or after, beside no column with sides and with no crossing owner on the map,
        # keeps its edges unstructured: nothing to rewrite (most cells of a map build). A placement at the edge of
        # the written box still rewrites: the box grows, and a column it newly covers may face a neighbour's side.
        neighbourhood = [(position[0] + dx, position[1] + dy) for dx, dy in ((0, 0), *CARDINAL_STEPS)]
        if (not was_indexed and not self._crossing_owners_in(neighbourhood)
                and self._transit_box_covers(neighbourhood) and not any(
                (x, y, z) in self._boundary_candidate_cells.get(self._spatial_chunk((x, y, z)), ())
                for x, y in neighbourhood for z in self._cell_exists)):
            return
        # Band words read each side band, so any membership change rewrites the column's edges.
        self._write_structured_edges(cells_and_neighbors((position,)))

    def _crossing_owners_in(self, columns: Iterable[PlanarPosition]) -> bool:
        """Whether a transit channel's crossing owner holds a support of these columns."""
        owners = set().union(*(self._local_crossing_owners.get(channel, set()) for channel in TRANSIT_CHANNELS))
        return bool(owners) and any(tile.get_spatial_condition_uuids() & owners
                                    for x, y in columns for tile in self.supports_at(x, y))

    def _transit_box_covers(self, columns: Iterable[PlanarPosition]) -> bool:
        """Whether the transit layers already cover these columns (all layers share one box)."""
        layer = next(iter(self._transit[TRANSIT_CHANNELS[0]].values()), None)
        if layer is None:
            return False
        width, height = layer.values.shape
        return all(0 <= x - layer.x0 < width and 0 <= y - layer.y0 < height for x, y in columns)

    def get_boundary_route_layers(
        self,
        source: WorldPosition,
        direction: CardinalDirection,
        channel: WorldEdgeChannel,
    ) -> Tuple[Tuple[UUID, ...], Tuple[UUID, ...]]:
        """Return boundary objects reached from one perceivable endpoint."""
        if source not in self._tiles:
            raise ValueError("boundary route source must have a supporting Tile")
        if type(direction) is not CardinalDirection:
            raise TypeError("boundary route direction must be a CardinalDirection")
        if channel not in {
            WorldEdgeChannel.OPTICAL,
            WorldEdgeChannel.PROPAGATION,
        }:
            raise ValueError("boundary route channel must be optical or propagation")
        exit_layer = tuple(sorted(self.get_boundary_objects_at(source, direction), key=str))
        delta = {
            CardinalDirection.NORTH: (0, 1),
            CardinalDirection.SOUTH: (0, -1),
            CardinalDirection.EAST: (1, 0),
            CardinalDirection.WEST: (-1, 0),
        }[direction]
        destination = (source[0] + delta[0], source[1] + delta[1], source[2])
        if destination not in self._tiles:
            return exit_layer, ()
        entry_direction = self._opposite_direction(direction)
        entry_layer = tuple(sorted(self.get_boundary_objects_at(destination, entry_direction), key=str))
        if not entry_layer:
            return exit_layer, ()
        # Optical and propagation channels use the existing XY blocking policy.
        for object_uuid in exit_layer:
            provider = BaseBlock.get(object_uuid)
            structure = provider.get_boundary_structure() if provider is not None else None
            if structure is not None and channel in structure.blocked_channels:
                return exit_layer, ()
        return exit_layer, entry_layer

    def get_objects_with_conditions(self) -> List[BaseBlock]:
        """Get placed objects with active conditions (for environment step).

        Returns BaseBlock (not BaseItem) — GridMap stays type-unaware.
        """
        result: List[BaseBlock] = []
        for obj_uuid in self._object_placements:
            block = BaseBlock.get(obj_uuid)
            if block is not None and block.active_conditions:
                result.append(block)
        return result

    def _walk_line(self, start: WorldPosition, end: WorldPosition,
                   cell_blocks: Callable[[PlanarPosition, int], bool],
                   edge_blocks: Callable[[PlanarPosition, int, int], bool],
                   slab_blocks: Callable[[WorldPosition], bool], *, target_cell: bool = False,
                   diagonal_bits: Callable[[PlanarPosition, int], int] | None = None) -> bool:
        """The one line rule for one pair (`line_steps`), with the reader's own predicates: a crossing blocks by
        its edge in its band; an exact corner when no bridge is open (a bridge: the cell beside both ends and its
        two legs, in that band); a cell strictly between by its centre band, or by a diagonal it crosses there
        (`diagonal_bits`, entering and leaving on its two sides, or its centre for an upright line; a bridge too, by
        the turn through it); a floor where the line reaches its height over it.
        `target_cell` also reads the target's own cell at its sample band."""
        crossings, centres = line_steps(start, end)
        if any(cell_blocks((x, y), band) for x, y, band in centres):
            return False

        def bridge_crossed(cell: PlanarPosition, band: int, entering: tuple[int, int], leaving: tuple[int, int]) -> bool:
            # A bridge holding a diagonal its turn crosses (the joint of a diagonal wall).
            return diagonal_bits is not None and bool(diagonal_bits(cell, band) & diagonal_crossed(entering, leaving))

        if diagonal_bits is not None and centres:
            entering = {(nx, ny): (nx - x, ny - y) for x, y, nx, ny, *_ in crossings}
            leaving = {(x, y): (nx - x, ny - y) for x, y, nx, ny, *_ in crossings}
            for x, y, band in centres:
                held = diagonal_bits((x, y), band)
                steps = entering.get((x, y))   # none for an upright line: it passes the centre, on both diagonals
                if held and held & (DIAG_BOTH if steps is None else diagonal_crossed(steps, leaving[(x, y)])):
                    return False
        for x, y, next_x, next_y, band, direction, corner in crossings:
            if not corner:
                if edge_blocks((x, y), direction, band):
                    return False
                continue
            along_x = CARDINAL_STEPS.index((next_x - x, 0))
            along_y = CARDINAL_STEPS.index((0, next_y - y))
            through_x = (edge_blocks((x, y), along_x, band) or cell_blocks((next_x, y), band)
                         or edge_blocks((next_x, y), along_y, band)
                         or bridge_crossed((next_x, y), band, (next_x - x, 0), (0, next_y - y)))
            through_y = (edge_blocks((x, y), along_y, band) or cell_blocks((x, next_y), band)
                         or edge_blocks((x, next_y), along_x, band)
                         or bridge_crossed((x, next_y), band, (0, next_y - y), (next_x - x, 0)))
            if through_x and through_y:
                return False
        if any(slab_blocks(cell) for cell in slab_cells(start, end, sorted(self._cell_exists))):
            return False
        return not (target_cell and cell_blocks((end[0], end[1]), end[2] + 1))

    def _ground_void(self, cell: PlanarPosition, band: int) -> bool:
        """A cell with no ground support is solid ground in bands 0 and 1, up to a support at Z 1 (R2)."""
        if band not in (0, 1) or (cell[0], cell[1], 0) in self._tiles:
            return False
        return band == 0 or (cell[0], cell[1], 1) not in self._tiles

    def _band_stop(self, channel: WorldEdgeChannel, cell: PlanarPosition, band: int) -> bool:
        layer = self._transit[channel].get(band)
        if layer is not None:
            i, j = cell[0] - layer.x0, cell[1] - layer.y0
            width, height = layer.values.shape
            if 0 <= i < width and 0 <= j < height and layer.values[i, j] & CENTER_BLOCKS:
                return True
        return self._ground_void(cell, band)

    def _band_diagonals(self, channel: WorldEdgeChannel, cell: PlanarPosition, band: int) -> int:
        layer = self._transit[channel].get(band)
        if layer is None:
            return 0
        i, j = cell[0] - layer.x0, cell[1] - layer.y0
        width, height = layer.values.shape
        return (int(layer.values[i, j]) & DIAGONAL_BITS) >> DIAGONAL_SHIFT if 0 <= i < width and 0 <= j < height else 0

    def _band_edge(self, channel: WorldEdgeChannel, cell: PlanarPosition, direction: int, band: int) -> bool:
        layer = self._transit[channel].get(band)
        if layer is None:
            return False
        i, j = cell[0] - layer.x0, cell[1] - layer.y0
        width, height = layer.values.shape
        return 0 <= i < width and 0 <= j < height and self._settled_edge(channel, (cell[0], cell[1], band), direction)

    def _transition_clear(
        self,
        start: WorldPosition,
        end: WorldPosition,
        channel: WorldEdgeChannel,
    ) -> bool:
        """The channel's line from start's 6 ft sample to end's, read in the band words like the field kernel."""
        if channel not in TRANSIT_CHANNELS:
            raise ValueError(f"Unsupported raycast channel: {channel}")
        if start == end:
            return True
        optical = channel is WorldEdgeChannel.OPTICAL
        return self._walk_line(
            start, end,
            lambda cell, band: self._band_stop(channel, cell, band),
            lambda cell, direction, band: self._band_edge(channel, cell, direction, band),
            lambda position: position in self._tiles and not (
                optical and layer_value(self._cell_clear[position[2]], (position[0], position[1])) != 0),
            diagonal_bits=(lambda cell, band: self._band_diagonals(channel, cell, band)) if self._cell_diagonals else None)

    def resolve_propagation_impact(self, start: WorldPosition, target: WorldPosition) -> WorldPosition:
        """Return ``target`` if the propagation line is clear, else the last open tile before the first barrier.

        Follows the exact ``line_steps`` route and transit layers used by
        ``_transition_clear`` (including boundary windows/doors, solid glass tiles,
        and diagonal wall pieces).
        """
        channel = WorldEdgeChannel.PROPAGATION
        if start == target or start not in self._tiles or target not in self._tiles:
            return target
        if (
            self._transition_clear(start, target, channel)
            and not self._band_stop(channel, target[:2], target[2] + 1)
        ):
            return target
        crossings, _ = line_steps(start, target)
        has_diagonals = bool(self._cell_diagonals)
        last_open = start
        blocked_slabs = {
            cell for cell in slab_cells(start, target, sorted(self._cell_exists))
            if cell in self._tiles
        }
        entering_dir: Optional[Tuple[int, int]] = None
        for index, (x, y, next_x, next_y, band, direction, corner) in enumerate(crossings):
            if has_diagonals and index > 0 and entering_dir is not None:
                held = self._band_diagonals(channel, (x, y), band)
                leaving_dir = (next_x - x, next_y - y)
                if held and held & diagonal_crossed(entering_dir, leaving_dir):
                    return last_open
            if not corner:
                if self._band_edge(channel, (x, y), direction, band):
                    return last_open
            else:
                dx, dy = next_x - x, next_y - y
                along_x = CARDINAL_STEPS.index((dx, 0))
                along_y = CARDINAL_STEPS.index((0, dy))
                through_x = (
                    self._band_edge(channel, (x, y), along_x, band)
                    or self._band_stop(channel, (next_x, y), band)
                    or self._band_edge(channel, (next_x, y), along_y, band)
                    or (has_diagonals and bool(self._band_diagonals(channel, (next_x, y), band) & diagonal_crossed((dx, 0), (0, dy))))
                )
                through_y = (
                    self._band_edge(channel, (x, y), along_y, band)
                    or self._band_stop(channel, (x, next_y), band)
                    or self._band_edge(channel, (x, next_y), along_x, band)
                    or (has_diagonals and bool(self._band_diagonals(channel, (x, next_y), band) & diagonal_crossed((0, dy), (dx, 0))))
                )
                if through_x and through_y:
                    return last_open
            if self._band_stop(channel, (next_x, next_y), band):
                return last_open
            if blocked_slabs and any(sx == next_x and sy == next_y for sx, sy, _ in blocked_slabs):
                return last_open
            candidate = (next_x, next_y, band - 1)
            if candidate in self._tiles:
                last_open = candidate
            elif (next_x, next_y, start[2]) in self._tiles:
                last_open = (next_x, next_y, start[2])
            entering_dir = (next_x - x, next_y - y)
        return last_open

    def boundary_surface_ids(self) -> frozenset[UUID]:
        """Placed boundaries seen through their own material: material outside their owning floor's storey, or an
        outer side over open air (an upper storey's exterior wall, a ledge's parapet), which no floor shows from
        outside."""
        return frozenset(self._boundary_surface_uuids)

    def open_air_surface_ids(self) -> frozenset[UUID]:
        """The surfaces seen through their material only from their outer side (walls over air, not tall)."""
        return frozenset(self._open_air_surface_uuids)

    def _index_surface(self, placement: WorldObjectPlacement, present: bool) -> None:
        tall = present and placement.material_leaves_storey
        open_air = present and not tall and self._faces_open_air(placement)
        for members, member in ((self._boundary_surface_uuids, tall or open_air),
                                (self._open_air_surface_uuids, open_air)):
            if member:
                members.add(placement.object_uuid)
            else:
                members.discard(placement.object_uuid)

    def _faces_open_air(self, placement: WorldObjectPlacement) -> bool:
        """A boundary above Z 0 whose outer cell at its owner's storey has no support: its outer face is seen from
        beside or below, never from a floor (a missing cell at Z 0 is solid ground)."""
        if placement.boundary_direction is None or placement.position[2] == 0:
            return False
        dx, dy = CARDINAL_STEPS[CARDINAL_INDEX[placement.boundary_direction]]
        x, y, z = placement.position
        return (x + dx, y + dy, z) not in self._tiles

    def _refresh_open_air_surfaces(self, position: WorldPosition) -> None:
        """A support appearing or leaving at `position` changes whether the boundaries facing it hang over air."""
        x, y, z = position
        for dx, dy in CARDINAL_STEPS:
            for identity in self._boundary_placements_by_position.get((x - dx, y - dy, z), ()):
                placement = self._object_placements.get(identity)
                if (placement is None or placement.boundary_direction is None
                        or CARDINAL_STEPS[CARDINAL_INDEX[placement.boundary_direction]] != (dx, dy)):
                    continue
                self._index_surface(placement, True)

    def boundary_surface_sight(self, origin: WorldPosition, receiver_z: int,
                               targets: Sequence[Tuple[UUID, WorldPosition]], radius: int,
                               ) -> Tuple[np.ndarray, np.ndarray, Dict[int, Box]]:
        """Visible material samples, as target indexes and numeric XYZ ray endpoints, and each target's read box.

        A sample is the usual six-foot sample above the level below its band
        (one foot into the material band). Its near incident column supplies the
        receiver surface, not a newly allocated floor. These are surface queries
        through the same line store as ordinary FOV. A target in range reads, whether its samples are seen or not,
        the box around its line and one column beyond (its route, the columns beside it and its near column lie
        inside): a change of line or light at any level of it must test it again.
        """
        owners, samples = [], []
        lines: List[Tuple[int, PlanarPosition]] = []
        if self._surface_bands_revision != self._optical_revision:
            self._surface_bands.clear()
            self._surface_bands_revision = self._optical_revision
        for index, (identity, owner) in enumerate(targets):
            placement = self._object_placements.get(identity)
            if placement is None or identity not in self._boundary_surface_uuids:
                continue
            direction = placement.boundary_direction
            dx, dy = CARDINAL_STEPS[CARDINAL_INDEX[direction]]
            outward = (origin[0] - owner[0]) * dx + (origin[1] - owner[1]) * dy > 0
            if not outward and identity in self._open_air_surface_uuids:
                continue  # From its inner side a wall over air is shown by its floors, as an ordinary wall.
            near = (owner[0] + dx, owner[1] + dy) if outward else owner[:2]
            if max(abs(near[0] - origin[0]), abs(near[1] - origin[1])) > radius:
                continue
            lines.append((index, near))
            if (*near, receiver_z) not in self._tiles:
                continue
            key = (identity, owner, outward)
            visible_bands = self._surface_bands.get(key)
            if visible_bands is None:
                toward = self._opposite_direction(direction) if outward else direction
                # A front wall on the same incident edge hides the rear owner in the bands it fills; its own support
                # may be on another level than the sample. The edge words merge both sides of an edge, so the near
                # column's own side index tells the front wall from the owner.
                hidden: Set[int] = set()
                for tile in self.supports_at(*near):
                    for other in tile.snapshot_boundary_object_uuids().get(toward, ()):
                        provider = BaseBlock.get(other) if other != identity else None
                        structure = provider.get_boundary_structure() if provider is not None else None
                        front = self._object_placements.get(other)
                        if (structure is not None and front is not None
                                and WorldEdgeChannel.OPTICAL in structure.blocked_channels):
                            hidden.update(front.band_heights(tile.position))
                visible_bands = self._surface_bands[key] = tuple(
                    band for band in placement.band_heights(owner) if band not in hidden)
            low, high = max(receiver_z, origin[2] + 1 - radius), origin[2] + 1 + radius
            for band in visible_bands:
                if low <= band <= high:
                    owners.append(index)
                    samples.append((*near, band - 1))
        reads: Dict[int, Box] = {index: (min(origin[0], near[0]) - 1, min(origin[1], near[1]) - 1,
                                         max(origin[0], near[0]) + 1, max(origin[1], near[1]) + 1)
                                 for index, near in lines}
        points = np.asarray(samples, dtype=np.int64).reshape(-1, 3)
        indexes = np.asarray(owners, dtype=np.int64)
        if not len(points):
            return indexes, points, reads
        source = np.full(len(points), sample_feet(origin[2]), dtype=np.int64)
        heights = points[:, 2] * BAND_FEET + SAMPLE_FEET
        xs = np.full(len(points), origin[0], dtype=np.int64)
        ys = np.full(len(points), origin[1], dtype=np.int64)
        bands = range(min(int(source[0]), int(heights.min())) // BAND_FEET,
                      max(int(source[0]), int(heights.max())) // BAND_FEET + 1)
        store = self._line_store(WorldEdgeChannel.OPTICAL, int(source[0]), bands)
        clear = (lines_clear(store, xs, ys, source, points[:, 0], points[:, 1], heights,
                             self._slab_layers(WorldEdgeChannel.OPTICAL))
                 if store is not None else np.zeros(len(points), dtype=bool))
        return indexes[clear], points[clear], reads

    def raycast_clear(
        self,
        start: WorldPosition,
        end: WorldPosition,
        channel: WorldEdgeChannel = WorldEdgeChannel.OPTICAL,
    ) -> bool:
        """Public transition-aware line check for physical topology."""
        return self._transition_clear(start, end, channel)

    def volume_surface_sight(self, origin: WorldPosition, cells: Sequence[PlanarPosition], center: WorldPosition,
                             radius_feet: int) -> Tuple[Dict[WorldPosition, Tuple[Tuple[float, float, float], ...]],
                                                        Set[WorldPosition]]:
        """The cells of a sphere's footprint on the observer's floor whose top the observer sees over what stands
        between, each with its lower visible planes (heights in steps: a * x + b * y + c), and every support the
        lines read (the dependencies). The lines run from the eye (the observer's 6 ft sample) over each optical
        edge they cross, on any floor, its top read from the store's band words (`_edge_tops`). A cell is granted when the one line rule (`lines_clear`: crossings,
        centres and floors in the bands it passes) clears the line from the eye to the sphere's top over the cell,
        and part of that top lies above its planes (cell-corner maxima, so a partly exposed cell keeps its lower
        half hidden)."""
        z = origin[2]
        eye = z + SAMPLE_FEET / BAND_FEET
        shown: Dict[WorldPosition, Tuple[Tuple[float, float, float], ...]] = {}
        read: Set[WorldPosition] = set()
        count = len(cells)
        if not count:
            return shown, read
        targets = np.asarray(cells, dtype=np.int64).reshape(-1, 2)
        source = np.full(count, sample_feet(z), dtype=np.int64)
        origin_x, origin_y = np.full(count, origin[0], dtype=np.int64), np.full(count, origin[1], dtype=np.int64)
        bx, by, _, between = cells_between(origin_x, origin_y, source, targets[:, 0], targets[:, 1], source)
        firsts = np.cumsum(between) - between
        # The sphere's top over each cell (heights in steps), and whether the line from the eye reaches it.
        dx = np.maximum(0., np.abs(targets[:, 0] - center[0]) - .5)
        dy = np.maximum(0., np.abs(targets[:, 1] - center[1]) - .5)
        tops = center[2] + np.sqrt(np.maximum(0., (radius_feet / BAND_FEET) ** 2 - dx * dx - dy * dy))
        top_feet = np.floor(tops * BAND_FEET).astype(np.int64)
        bands = range(min(int(source[0]), int(top_feet.min())) // BAND_FEET,
                      max(int(source[0]), int(top_feet.max())) // BAND_FEET + 1)
        store = self._line_store(WorldEdgeChannel.OPTICAL, int(source[0]), bands)
        # No store: no line reaches anything (as `_line_fovs`), the routes still read.
        reached = (lines_clear(store, origin_x, origin_y, source, targets[:, 0], targets[:, 1], top_feet,
                               self._slab_layers(WorldEdgeChannel.OPTICAL))
                   if store is not None else np.zeros(count, dtype=bool))
        edge_tops = self._edge_tops(origin, targets, eye, int(top_feet.max()) // BAND_FEET)
        for index, (x, y) in enumerate(cells):
            # The one line's cells (`cells_between`): the observer's, those strictly between, the target's.
            part = slice(int(firsts[index]), int(firsts[index] + between[index]))
            route = [origin[:2], *zip(bx[part].tolist(), by[part].tolist()), (x, y)]
            near = {(cx + dx, cy + dy) for cx, cy in route for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))}
            read.update(tile.position for cx, cy in near for tile in self.supports_at(cx, cy))
            if not reached[index]:
                continue
            planes = _shadow_planes(origin, eye, (x, y), near, edge_tops)
            if not planes:
                continue
            if all(max(a * px + b * py + c for a, b, c in planes) >= tops[index]
                   for px, py in ((x + cx, y + cy) for cx in (-.5, .5) for cy in (-.5, .5))):
                continue
            shown[(x, y, z)] = planes
        return shown, read

    def _edge_tops(self, origin: WorldPosition, targets: np.ndarray, eye: float, high: int
                   ) -> Dict[Tuple[int, int, int], int]:
        """Per optical edge (column x, y and the CARDINAL_STEPS direction it leaves by) within a cell of the box of
        the observer and the targets, the top (in steps) of the highest run of bands it blocks that starts at or
        below the eye's band: the store's band words from the observer's floor band to `high`, every structured
        edge there settled first. A run starting above the eye makes none (a line below its base passes under it);
        a run still blocking at `high` tops at high + 1, above every surface asked about, which its plane then hides
        as the run's real top would; a run below the observer's floor makes a plane under every surface."""
        layers = self._transit[WorldEdgeChannel.OPTICAL]
        if not layers:
            return {}
        bounds = next(iter(layers.values())).box
        box = (max(bounds[0], min(origin[0], int(targets[:, 0].min())) - 2),
               max(bounds[1], min(origin[1], int(targets[:, 1].min())) - 2),
               min(bounds[2], max(origin[0], int(targets[:, 0].max())) + 2),
               min(bounds[3], max(origin[1], int(targets[:, 1].max())) + 2))
        eye_band = math.floor(eye)
        top = np.zeros((box[2] - box[0] + 1, box[3] - box[1] + 1, len(CARDINAL_STEPS)), dtype=np.int64)
        running = np.zeros(top.shape, dtype=bool)
        for band in range(origin[2], high + 1):
            if band not in layers:
                running[:] = False
                continue
            words = self._settled_window(WorldEdgeChannel.OPTICAL, band, box)
            blocked = (((words >> EDGE_BLOCKED_SHIFT) & (words >> EDGE_STRUCTURED_SHIFT))[:, :, None]
                       >> np.arange(len(CARDINAL_STEPS))) & 1 != 0
            running = blocked & (running | (band <= eye_band))
            top = np.where(running, band + 1, top)
        xs, ys, directions = np.nonzero(top)
        return {(box[0] + int(i), box[1] + int(j), int(d)): int(top[i, j, d])
                for i, j, d in zip(xs.tolist(), ys.tolist(), directions.tolist())}

    def compute_fov(
        self,
        origin: WorldPosition,
        max_distance: Optional[float] = None,
    ) -> List[WorldPosition]:
        """`compute_fovs` for one (origin, max_distance)."""
        return self.compute_fovs(((origin, max_distance),))[0]

    def compute_fovs(
        self,
        requests: Sequence[Tuple[WorldPosition, Optional[float]]],
    ) -> List[List[WorldPosition]]:
        """`compute_fov_cells` as position tuples."""
        return [world_positions_list(cells) for cells in self.compute_fov_cells(requests)]

    def compute_fov_cells(
        self,
        requests: Sequence[Tuple[WorldPosition, Optional[float]]],
    ) -> List[np.ndarray]:
        """The cells visible from each origin within its max distance (None: unbounded), as read-only
        (n, 3) int64 support positions, by the one line rule (`layered_sight`): from the origin's 6 ft
        sample to each support's.

        Each origin is answered once, as far as its farthest request asks: by its kept entry when that
        one reaches as far, else by a fresh solve kept in its place (`_line_fovs`).
        """
        timing = action_timing_enabled()
        farthest: Dict[WorldPosition, Optional[float]] = {}
        for origin, max_distance in requests:
            so_far = farthest.get(origin, max_distance)
            farthest[origin] = None if so_far is None or max_distance is None else max(so_far, max_distance)
        entries: Dict[WorldPosition, SightEntry] = {}
        fresh: List[Tuple[WorldPosition, Optional[float]]] = []
        # A kept entry with cells written inside it: only its lines meeting the written box are solved again, merged
        # with its kept answer (taken now: a fresh entry stored below can evict it before its merge).
        only: List[Optional[CellBox]] = []
        kept: List[Optional[np.ndarray]] = []
        for origin, max_distance in farthest.items():
            cache_started = time.perf_counter() if timing else 0.0
            cached = self._fov_cache.get(origin)
            if cached is not None and sight_reaches(cached.distance, max_distance):
                self._fov_cache.move_to_end(origin)
                if cached.stale is None:
                    entries[origin] = cached
                    if timing:
                        record_action_timing("grid.compute_fov.cache_hit_ms", cache_started)
                    continue
                fresh.append((origin, cached.distance))
                only.append(cached.stale)
                kept.append(cached.cells)
                continue
            if timing:
                record_action_timing("grid.compute_fov.cache_miss_ms", cache_started)
            fresh.append((origin, max_distance))
            only.append(None)
            kept.append(None)
        solved = self._line_fovs([(origin, radius, sample_feet(origin[2]) / BAND_FEET) for origin, radius in fresh],
                                 WorldEdgeChannel.OPTICAL, only)
        for (origin, max_distance), box, held, cells in zip(fresh, only, kept, solved):
            if box is not None and held is not None:
                cells = self._merged_sight(origin, held, cells, box)
            entry = entries[origin] = SightEntry(sight_read_box(origin, max_distance), max_distance, cells)
            self._fov_cache[origin] = entry
            self._fov_cache.move_to_end(origin)
            if len(self._fov_cache) > FOV_CACHE_ORIGINS:
                self._fov_cache.popitem(last=False)
        return [sight_within(entries[origin], origin, max_distance) for origin, max_distance in requests]

    def _merged_sight(self, origin: WorldPosition, kept: np.ndarray, solved: np.ndarray, box: CellBox) -> np.ndarray:
        """A kept answer with its lines meeting `box` replaced by their new solve (`solved`), in the solve's order
        (level as `_cell_exists` holds them, then x, then y)."""
        cells = np.concatenate((kept[~lines_meet(origin, kept[:, 0], kept[:, 1], box)], solved))
        order = {z: index for index, z in enumerate(self._cell_exists)}
        levels = np.array([order.get(z, len(order)) for z in cells[:, 2].tolist()], dtype=np.int64)
        cells = cells[np.lexsort((cells[:, 1], cells[:, 0], levels))]
        cells.setflags(write=False)
        return cells

    def _line_fovs(self, requests: Sequence[Tuple[WorldPosition, Optional[float], float]],
                   channel: WorldEdgeChannel, only: Optional[Sequence[Optional[CellBox]]] = None) -> List[np.ndarray]:
        """The one line rule's field from each (origin, planar reach, source height in steps), for every channel
        (design §3.2): the supports within reach whose 6 ft sample the line from the source reaches, read from the
        channel's line store (`lines_clear`). Work grows with the targets in reach and their routes, never with the
        map outside the windows. With `only`, a request's box (when given) keeps only the targets whose line meets
        it (`lines_meet`)."""
        if not requests:
            return []
        if self._bounds_dirty:
            self._update_bounds()
        feet = [round(height * BAND_FEET) for _, _, height in requests]
        # The bands these lines can pass: between each source and the samples of the levels within its reach.
        passed = {source // BAND_FEET for source in feet} | {
            sample_feet(z) // BAND_FEET for z in self._cell_exists
            if any(reach is None or abs(z - origin[2]) <= reach for origin, reach, _ in requests)}
        store = self._line_store(channel, max(feet), range(min(passed), max(passed) + 1))
        answers: List[np.ndarray] = [NO_WORLD_POSITIONS for _ in requests]
        if store is None:
            return answers
        columns: List[List[np.ndarray]] = [[] for _ in range(6)]
        for index, ((origin, reach, _), source) in enumerate(zip(requests, feet)):
            radius = reach if reach is not None else max(self.width, self.height)
            limit = support_reach_squared(reach) if reach is not None else math.inf
            for z, layer in self._cell_exists.items():
                if reach is not None and abs(z - origin[2]) > reach:
                    continue
                lx0, ly0, lx1, ly1 = layer.box
                window = (max(lx0, math.floor(origin[0] - radius)), max(ly0, math.floor(origin[1] - radius)),
                          min(lx1, math.ceil(origin[0] + radius)), min(ly1, math.ceil(origin[1] + radius)))
                if window[0] > window[2] or window[1] > window[3]:
                    continue
                xs, ys = np.nonzero(layer_window(layer, window))
                xs, ys = xs + window[0], ys + window[1]
                if reach is not None:
                    keep = (xs - origin[0]) ** 2 + (ys - origin[1]) ** 2 < limit
                    xs, ys = xs[keep], ys[keep]
                if only is not None and only[index] is not None:
                    keep = lines_meet(origin, xs, ys, only[index])
                    xs, ys = xs[keep], ys[keep]
                for column, values in zip(columns, (xs, ys, np.full(xs.size, z), np.full(xs.size, index),
                                                    np.full(xs.size, origin[0]), np.full(xs.size, origin[1]))):
                    column.append(values)
        if not columns[0]:
            return answers
        tx, ty, tz, owner, ox, oy = (np.concatenate(column) for column in columns)
        source = np.asarray(feet, dtype=np.int64)[owner]
        clear = np.empty(tx.size, dtype=bool)
        for start in range(0, tx.size, LINE_BATCH):
            part = slice(start, start + LINE_BATCH)
            clear[part] = lines_clear(store, ox[part], oy[part], source[part], tx[part], ty[part],
                                      sample_feet(tz[part]), self._slab_layers(channel))
        order = np.argsort(owner[clear], kind="stable")
        kept = np.column_stack((tx[clear], ty[clear], tz[clear]))[order]
        bounds = np.searchsorted(owner[clear][order], np.arange(len(requests) + 1))
        for index in range(len(requests)):
            answer = kept[bounds[index]:bounds[index + 1]]
            answer.setflags(write=False)
            answers[index] = answer
        return answers

    def _slab_layers(self, channel: WorldEdgeChannel) -> Dict[int, Tuple[np.ndarray, Optional[np.ndarray], int, int]]:
        """Per level, the floors that stop the channel where a line reaches their height: every support, less
        the see-through ones for sight (glass floors), as views of the level's grids."""
        optical = channel is WorldEdgeChannel.OPTICAL
        return {z: (layer.values, self._cell_clear[z].values if optical else None, layer.x0, layer.y0)
                for z, layer in self._cell_exists.items()}

    def _line_store(self, channel: WorldEdgeChannel, source_feet: int, bands: range) -> Optional[LineStore]:
        """The channel's line store over the transit box, covering every band a line from `source_feet`, from any
        support's sample or in `bands` can be in, with the boxes written since the last query refreshed."""
        layers = self._transit[channel]
        if not layers or not self._cell_exists:
            return None
        box = next(iter(layers.values())).box
        samples = [sample_feet(z) // BAND_FEET for z in self._cell_exists]
        low = min(0, source_feet // BAND_FEET, *samples, *layers.keys(), *bands[:1])
        high = max(source_feet // BAND_FEET, *samples, *layers.keys(), *bands[-1:])
        store = self._line_stores.get(channel)
        size = (box[2] - box[0] + 1, box[3] - box[1] + 1)
        if store is None:
            store = self._line_stores[channel] = new_line_store(
                box[0], box[1], *size, high - low + 2, low,
                slab_capacity=min(high - low + 2, 16),
            )
            self._line_dirty[channel] = [(box, set())]
        elif ((store.x0, store.y0) != box[:2] or (store.width, store.height) != size or low < store.lowest
              or high >= store.lowest + store.band_count - 1):
            # The transit box never shrinks: the kept bits move into the grown store, new bands hold nothing, and
            # only the cells the box gained are refreshed (with the ring of left stops around them).
            old = (store.x0, store.y0, store.x0 + store.width - 1, store.y0 + store.height - 1)
            low = min(low, store.lowest)
            high = max(high, store.lowest + store.band_count - 2)
            grown = new_line_store(
                box[0], box[1], *size, high - low + 2, low,
                slab_capacity=min(high - low + 2, max(store.slab_count + 2, 16)),
            )
            dx_off, dy_off = old[0] - box[0], old[1] - box[1]
            for old_idx in range(store.band_count - 1):
                old_slot = int(store.band_slot[old_idx])
                if old_slot == 0:
                    continue
                new_slot = ensure_band_slab(grown, store.lowest - low + old_idx)
                grown.words[new_slot, dx_off:dx_off + store.width, dy_off:dy_off + store.height] = store.words[
                    old_slot, :, :store.height
                ]
            grown.has_diagonals = store.has_diagonals
            store = self._line_stores[channel] = grown
            self._line_dirty[channel] += [(strip, set()) for strip in (
                (box[0], box[1], old[0] - 1, box[3]), (old[2] + 1, box[1], box[2], box[3]),
                (old[0], box[1], old[2], old[1] - 1), (old[0], old[3] + 1, old[2], box[3]))
                if strip[0] <= strip[2] and strip[1] <= strip[3]]
        # A written box is refreshed in the bands this query's lines pass that hold something; it is kept, with
        # the bands done, until every band holding something there is.
        holding = {band for band in {0, 1} | set(self._transit[channel])
                   if 0 <= band - store.lowest < store.band_count - 1}
        wanted = holding & set(bands)
        # Boxes with the same bands done are refreshed together (`compact_window_groups`: a map build writes many).
        alike: Dict[frozenset[int], List[Box]] = {}
        for written, done in self._line_dirty[channel]:
            alike.setdefault(frozenset(done), []).append(written)
        merged = [(covering_box([boxes[index] for index in group]), set(done))
                  for done, boxes in alike.items() for group in compact_window_groups(boxes)]
        kept: List[Tuple[Box, Set[int]]] = []
        for written, done in merged:
            todo = wanted - done
            if todo:
                self._refresh_line_store(channel, store, written, todo)
                done |= todo
            if not holding <= done:
                kept.append((written, done))
        self._line_dirty[channel] = kept
        return store

    def _refresh_line_store(self, channel: WorldEdgeChannel, store: LineStore, written: Box, bands: Set[int]) -> None:
        """Recompute the store over a written box and one cell around it (an entry reads its neighbours' edges
        and its bridges), in these bands: structured edges settled there first, then each band's centre stops (a
        cell with no ground support is solid ground in bands 0 and 1) and entry bits (`crossing_layers`)."""
        limit = (store.x0, store.y0, store.x0 + store.width - 1, store.y0 + store.height - 1)
        inner = (max(limit[0], written[0] - 1), max(limit[1], written[1] - 1),
                 min(limit[2], written[2] + 1), min(limit[3], written[3] + 1))
        read = (max(limit[0], inner[0] - 1), max(limit[1], inner[1] - 1),
                min(limit[2], inner[2] + 1), min(limit[3], inner[3] + 1))
        if inner[0] > inner[2] or inner[1] > inner[3]:
            return
        shape = (read[2] - read[0] + 1, read[3] - read[1] + 1)
        no_cells = np.zeros(shape, dtype=bool)
        ground = embed(self._cell_exists[0], read, np.dtype(bool)) if 0 in self._cell_exists else no_cells
        raised = embed(self._cell_exists[1], read, np.dtype(bool)) if 1 in self._cell_exists else no_cells
        part = (slice(inner[0] - read[0], inner[2] - read[0] + 1), slice(inner[1] - read[1], inner[3] - read[1] + 1))
        target = (slice(inner[0] - store.x0, inner[2] - store.x0 + 1), slice(inner[1] - store.y0, inner[3] - store.y0 + 1))
        # A band whose layer and stored bits are empty over the box stays empty; bands 0 and 1 hold the ground void.
        for band in sorted(bands):
            index = band - store.lowest
            layer = self._transit[channel].get(band)
            if layer is None:
                stop, edges = no_cells.copy(), np.zeros(shape, dtype=np.uint8)
                diagonal = np.zeros(shape, dtype=np.uint8)
            else:
                slot = int(store.band_slot[index])
                if (band > 1 and not layer_window(layer, read).any()
                        and (slot == 0 or not (store.words[slot, target[0], target[1]] != 0).any())):
                    continue
                transit = self._settled_window(channel, band, read)
                stop = (transit & CENTER_BLOCKS) != 0
                diagonal = ((transit & DIAGONAL_BITS) >> DIAGONAL_SHIFT).astype(np.uint8)
                edges = ((transit >> EDGE_BLOCKED_SHIFT) & (transit >> EDGE_STRUCTURED_SHIFT) & transit
                         & ALL_EDGES).astype(np.uint8)
            if band == 0:
                stop = stop | ~ground
            elif band == 1:
                stop = stop | (~ground & ~raised)
            write_line_store(store, index, inner,
                             crossing_layers(stop, edges, diags=diagonal if diagonal.any() else None)[
                                 :, part[0], part[1]], stop[part],
                             diagonal[part])

    def _settled_window(self, channel: WorldEdgeChannel, band: int, box: Box) -> np.ndarray:
        """A view of one band's transit words over a box inside the transit box, every structured edge answer
        there settled first."""
        layer = self._transit[channel][band]
        transit = layer_window(layer, box)
        unsettled = (transit >> EDGE_STRUCTURED_SHIFT) & ~transit & EDGES_SETTLED
        for direction in range(len(CARDINAL_STEPS)):
            xs, ys = np.nonzero((unsettled >> direction) & 1)
            for i, j in zip(xs.tolist(), ys.tolist()):
                self._settled_edge(channel, (box[0] + i, box[1] + j, band), direction)
        return transit

    def compute_paths(self, start: WorldPosition, max_distance: Optional[int] = None,
                      requesting_entity_uuid: Optional[UUID] = None,
                      movement_mode: MovementMode = MovementMode.WALKING,
                      walk_in_danger: bool = True,
                      subjective: bool = False,
                      collision_blocked: Optional[Dict[int, CellLayer]] = None,
                      directional_collision_blocked: Optional[Dict[int, CellLayer]] = None,
                      ignore_difficult_terrain: bool = False
                      ) -> Routes:
        """Every cell reachable from start, with its cost and tree path (`path_search`'s reached routes)."""
        return self.path_search(start, max_distance, requesting_entity_uuid, movement_mode, walk_in_danger,
                                subjective, collision_blocked, directional_collision_blocked,
                                ignore_difficult_terrain).reached

    def path_search(self, start: WorldPosition, max_distance: Optional[int] = None,
                    requesting_entity_uuid: Optional[UUID] = None,
                    movement_mode: MovementMode = MovementMode.WALKING,
                    walk_in_danger: bool = True,
                    subjective: bool = False,
                    collision_blocked: Optional[Dict[int, CellLayer]] = None,
                    directional_collision_blocked: Optional[Dict[int, CellLayer]] = None,
                    ignore_difficult_terrain: bool = False
                    ) -> PathSearch:
        """Search every reachable position from start, keeping its query and the inputs it read.

        Args:
            start: Starting position.
            max_distance: Maximum distance to compute paths for, in movement cost units.
            requesting_entity_uuid: If provided, treats cells occupied by OTHER entities as blocked.
                The requesting entity's own position is always walkable.
            movement_mode: Movement mode used for terrain costs.
            walk_in_danger: Whether hazardous positions remain walkable.
            subjective: Whether imperceivable blockers are ignored.
            collision_blocked: Cells remembered as blocked by collision (bool layer).
            directional_collision_blocked: Tile sides remembered as blocked by collision (`side_bit` per cell).
            ignore_difficult_terrain: Whether costs above base movement are capped at 1.

        Returns:
            The kept `PathSearch` (read-only): kept per query in the path cache and dropped by any traversal
            write inside its read box (`_bump_spatial_revisions`, `invalidate_occupancy_paths`).
        """
        if self._bounds_dirty:
            self._update_bounds()

        if movement_mode is MovementMode.FLYING and max_distance is None:
            raise ValueError("Flight navigation requires a movement budget")
        collision_blocked = collision_blocked or {}
        directional_collision_blocked = directional_collision_blocked or {}
        timing = action_timing_enabled()
        cache_key = (
            start,
            max_distance,
            requesting_entity_uuid,
            movement_mode,
            walk_in_danger,
            subjective,
            ignore_difficult_terrain,
            self._connector_revision,
            self._path_requester_signature(requesting_entity_uuid, subjective),
            tuple((z, layer_key(v)) for z, v in sorted(collision_blocked.items())),
            tuple((z, layer_key(v)) for z, v in sorted(directional_collision_blocked.items())),
            self._min_x,
            self._min_y,
            self._max_x,
            self._max_y,
        )
        if movement_mode is MovementMode.FLYING:
            cache_key += (self._optical_revision,)
        cache_started = time.perf_counter() if timing else 0.0
        cached = self._path_cache.get(cache_key)
        if cached is not None:
            self._path_cache.move_to_end(cache_key)
            if timing:
                record_action_timing("grid.compute_paths.cache_hit_ms", cache_started)
            return cached.search
        if timing:
            record_action_timing("grid.compute_paths.cache_miss_ms", cache_started)

        query = PathQuery(requesting_entity_uuid, movement_mode, walk_in_danger, subjective, collision_blocked,
                          directional_collision_blocked)
        start_tile = self.get_tile(*start)
        if (start_tile is None or start_tile.get_movement_cost(movement_mode) <= 0
                or (max_distance is not None and max_distance < 1 and not self._connectors_by_uuid)):
            # Every step costs at least one unit: the search reaches only its start.
            search = lone_search(start, query)
        else:
            started = time.perf_counter() if timing else 0.0
            if movement_mode is MovementMode.FLYING:
                assert max_distance is not None
                search = self._search_flight_paths(start, max_distance, query)
            else:
                search = self._search_paths(start, max_distance, query, ignore_difficult_terrain)
            if timing:
                record_action_timing("grid.compute_paths.search_ms", started)
        tree = search.reached.tree
        self._path_cache[cache_key] = PathEntry(
            None if max_distance is None else (tree.x0 - TRANSITION_READ_REACH + 1, tree.y0 - TRANSITION_READ_REACH + 1,
                                               tree.x0 + tree.width + TRANSITION_READ_REACH - 2,
                                               tree.y0 + tree.height + TRANSITION_READ_REACH - 2), search)
        if len(self._path_cache) > PATH_CACHE_QUERIES:
            self._path_cache.popitem(last=False)
        return search

    def answer_steps(self, query: PathQuery, sources: Sequence[WorldPosition], targets: Sequence[WorldPosition],
                     side_cache: Optional[Dict[Tuple[WorldPosition, WorldPosition], bool]] = None,
                     cell_cache: Optional[Dict[WorldPosition, bool]] = None) -> List[bool]:
        """`can_transition` for each (source, target) step, asked as the search `query` asks."""
        return [self.can_transition(source, target, query.requester_uuid, query.mode, query.walk_in_danger,
                                    query.subjective, query.collision_blocked.get(target[2], NO_CELLS_LAYER),
                                    directional_collision_blocked=query.directional_collision_blocked.get(source[2], NO_SIDES_LAYER),
                                    side_cache=side_cache, movement_cell_cache=cell_cache)
                for source, target in zip(sources, targets)]

    def _path_plane_inputs(self, z: int, box: CellBox, query: PathQuery,
                           ignore_difficult_terrain: bool):
        """Existing planar terrain/occupancy/edge preparation, selected by support Z."""
        x0, y0, width, height = padded(box)
        mode = query.mode
        exists = np.zeros((width, height), dtype=bool)
        exists[1:-1, 1:-1] = embed(self._cell_exists[z], box, np.dtype(bool))
        terrain = np.zeros((width, height), dtype=np.float64)
        heights = np.full((width, height), z, dtype=np.int64)
        tiles = self._tiles
        tile_i, tile_j = np.nonzero(exists)
        for i, j in zip(tile_i.tolist(), tile_j.tolist()):
            tile = tiles[(x0 + i, y0 + j, z)]
            terrain[i, j] = self._terrain_units(tile, mode, ignore_difficult_terrain)
        walk = terrain > 0
        extra = np.full((width, height), -np.inf)
        footprint_cells: List[WorldPosition] = []
        for identity, planes in self._condition_footprint_cells.items():
            if z not in planes:
                continue
            # Reuse the footprint's existing bounds before allocating four
            # comparison arrays for an owner outside this route query.
            if not boxes_intersect(self._condition_footprints[identity][z].box, box):
                continue
            cell_xs, cell_ys = planes[z]
            inside = (cell_xs >= box[0]) & (cell_xs <= box[2]) & (cell_ys >= box[1]) & (cell_ys <= box[3])
            if not inside.any():
                continue
            owner = self._spatial_conditions[identity]
            for x, y in zip(cell_xs[inside].tolist(), cell_ys[inside].tolist()):
                footprint_cells.append((x, y, z))
                if walk[x - x0, y - y0]:
                    extra[x - x0, y - y0] = max(extra[x - x0, y - y0], owner.movement_extra_cost_at((x, y, z), mode))
        step_cost = np.where(walk, terrain + np.where(np.isneginf(extra), 0.0, extra), terrain)
        enter = self._enterable_cells(z, x0, y0, walk, footprint_cells, query)
        allowed, settled = self._movement_edge_answers(z, x0, y0, exists, heights, enter,
                                                       query.directional_collision_blocked.get(z, NO_SIDES_LAYER))
        return x0, y0, width, height, exists, step_cost, enter, allowed, settled

    def _search_paths(self, start: WorldPosition, max_distance: Optional[int], query: PathQuery,
                      ignore_difficult_terrain: bool) -> PathSearch:
        """The one ground search: one plane per level the budget reaches over its box (`search_box`), each with its
        cell and edge inputs (`_path_plane_inputs`); a walker also steps between neighbouring supports a level
        apart and takes authored stair legs. Per cell: the cost of entering it and whether the requester can; per
        edge its answer, settled when read. With every step costing one unit and no stair on the map the search is
        breadth-first, else weighted in integer feet (a stair's cost need not divide by five). A stair can be
        cheaper than its XY span: the box and levels grow by the reach of the budget around the far end of
        every stair with an end inside them (`_search_extent`).
        """
        walking = query.mode is MovementMode.WALKING
        box, reach_levels, stairs = self._search_extent(start, max_distance, walking)
        x0, y0, width, height = padded(box)
        plane_size = width * height
        levels = [z for z in sorted(self._cell_exists) if z in reach_levels]
        planes = {z: index * plane_size for index, z in enumerate(levels)}
        size = len(levels) * plane_size
        enter = np.zeros(size + 1, dtype=bool)
        exists = np.zeros(size + 1, dtype=bool)
        costs = np.zeros(size + 1)
        allowed = np.zeros(size + 1, dtype=np.uint8)
        settled = np.zeros(size + 1, dtype=np.uint8)
        for z, offset in planes.items():
            _, _, _, _, cells, terrain, walk, answers, known = self._path_plane_inputs(
                z, box, query, ignore_difficult_terrain)
            exists[offset:offset + plane_size] = cells.ravel()
            enter[offset:offset + plane_size] = walk.ravel()
            costs[offset:offset + plane_size] = terrain.ravel()
            allowed[offset:offset + plane_size] = answers[:-1]
            settled[offset:offset + plane_size] = known[:-1]
        side_cache: Dict[Tuple[WorldPosition, WorldPosition], bool] = {}
        cell_cache: Dict[WorldPosition, bool] = {}
        landing_cache: Dict[WorldPosition, bool] = {}
        requester = BaseBlock.get(query.requester_uuid) if query.requester_uuid is not None else None
        senses = requester.get_senses() if query.subjective and requester is not None else None
        # The cells a walker may leave for another level: beside a support a level up or down, or at a stair's end.
        linked = np.zeros(size + 1, dtype=bool)
        if walking:
            for z, offset in planes.items():
                beside = np.zeros((width, height), dtype=bool)
                for other in (z - 1, z + 1):
                    if other in planes:
                        cells = exists[planes[other]:planes[other] + plane_size].reshape(width, height)
                        beside[1:, :] |= cells[:-1, :]
                        beside[:-1, :] |= cells[1:, :]
                        beside[:, 1:] |= cells[:, :-1]
                        beside[:, :-1] |= cells[:, 1:]
                linked[offset:offset + plane_size] = beside.ravel()
            for (x, y, z), _, _ in self._walking_legs():
                if z in planes and box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                    linked[planes[z] + (x - x0) * height + y - y0] = True

        def position(cell: int) -> WorldPosition:
            local = cell % plane_size
            return x0 + local // height, y0 + local % height, levels[cell // plane_size]

        def flat(target: WorldPosition) -> int:
            return planes[target[2]] + (target[0] - x0) * height + target[1] - y0

        def settle(cell: int, directions: List[int]) -> List[bool]:
            """The answers of structured steps out of one cell (`answer_steps`)."""
            source = position(cell)
            return self.answer_steps(query, [source] * len(directions),
                                     [(source[0] + STEPS[d][0], source[1] + STEPS[d][1], source[2]) for d in directions],
                                     side_cache, cell_cache)

        def landing_clear(target: WorldPosition) -> bool:
            clear = landing_cache.get(target)
            if clear is None:
                clear = landing_cache[target] = not any(identity != query.requester_uuid
                    and (not query.subjective or senses is None or identity in senses.entities)
                    and (block := BaseBlock.get(identity)) is not None and block.blocks_walking()
                    for identity in self.get_entities_at(target))
            return clear

        def climbs(cell: int) -> List[Tuple[int, int, float, Optional[TraversalConnectorCommand]]]:
            """A walker's steps out of one cell to another level, with the feet they count and weigh (`_dijkstra`):
            progressive steps to a neighbouring support a level apart, then authored stair legs."""
            if not linked[cell]:
                return []
            source = position(cell)
            found: List[Tuple[int, int, float, Optional[TraversalConnectorCommand]]] = []
            for destination, connector in self._level_links(source):
                if (destination[2] not in planes
                        or not (box[0] <= destination[0] <= box[2] and box[1] <= destination[1] <= box[3])):
                    continue
                target = flat(destination)
                if connector is None:
                    if enter[target] and self.answer_steps(query, [source], [destination], side_cache, cell_cache)[0]:
                        found.append((target, 5 * int(costs[target]), costs[target] * 5, None))
                    continue
                if not walkable_stair(connector):
                    continue
                if not enter[target] or not landing_clear(destination):
                    continue
                feet = self.connector_movement_cost(connector, source, query.requester_uuid, Size.MEDIUM,
                    subjective=query.subjective, ignore_difficult_terrain=ignore_difficult_terrain)
                if feet is None:
                    continue
                found.append((target, feet, feet, TraversalConnectorCommand(connector_uuid=connector.uuid,
                    connector_revision=connector.revision, connector_digest=connector.objective_digest,
                    source_position=source, destination_position=destination)))
            return found

        origin = flat(start)
        offsets = flat_offsets(height)
        legs: Dict[int, TraversalConnectorCommand] = {}
        if not stairs and bool(np.all(costs[exists] == 1)):
            units, pred, order = self._breadth_first(origin, size, offsets, enter, allowed, settled, settle, climbs,
                                                     max_distance)
            cost = np.where(units >= 0, units * 5, units)
        else:
            cost, pred, order, legs = self._dijkstra(origin, size, offsets, enter, costs, allowed, settled, settle,
                                                     climbs, max_distance)
        tree = PathTree(start, x0, y0, width, height, frozen_array(cost), frozen_array(pred), frozen_array(order),
                        planes, legs)
        return PathSearch(query, reached_routes(tree), frozen_array(costs), frozen_array(allowed),
                          frozen_array(settled))

    def _level_links(self, position: WorldPosition) -> List[Tuple[WorldPosition, Optional[TraversalConnector]]]:
        """The supports on another level joined to this one: each neighbouring support a level apart (a progressive
        step, None), then the far end of each stair leg leaving it (enabled vertical stairs whose supports are
        current, either way when bidirectional). Walking and connected spread each ask their own question of them."""
        links: List[Tuple[WorldPosition, Optional[TraversalConnector]]] = [
            (tile.position, None) for dx, dy in STEPS[:CARDINAL_COUNT]
            for tile in self.supports_at(position[0] + dx, position[1] + dy) if abs(tile.position[2] - position[2]) == 1]
        for connector in self.get_connectors_at(position):
            if not self._is_stair_leg(connector):
                continue
            first, second = connector.endpoints
            if position == first.position:
                links.append((second.position, connector))
            elif connector.bidirectional:
                links.append((first.position, connector))
        return links

    def _is_stair_leg(self, connector: TraversalConnector) -> bool:
        """An enabled free non-aperture architectural climb or passage whose supports are current:
        admits vertical stairs, ladders, and free non-aperture passages (ramps/spirals/turning stairs)
        while keeping rope wells, lifts, and aperture windows out of walking paths and propagation."""
        return (
            connector.enabled
            and connector.aperture is None
            and connector.action_cost_type is None
            and connector.kind in (
                TraversalConnectorKind.VERTICAL_STAIRS,
                TraversalConnectorKind.LADDER,
                TraversalConnectorKind.PASSAGE,
            )
            and self.connector_supports_are_current(connector)
        )

    def _walking_legs(self) -> List[Tuple[WorldPosition, WorldPosition, TraversalConnector]]:
        """The stair legs a walker takes on its own (`_is_stair_leg`, `walkable_stair`), as (the end it leaves,
        the end it reaches, the stair): first to second, and back when bidirectional."""
        legs: List[Tuple[WorldPosition, WorldPosition, TraversalConnector]] = []
        for connector in self._connectors_by_uuid.values():
            if not (walkable_stair(connector) and self._is_stair_leg(connector)):
                continue
            first, second = (endpoint.position for endpoint in connector.endpoints)
            legs.append((first, second, connector))
            if connector.bidirectional:
                legs.append((second, first, connector))
        return legs

    def _search_extent(self, start: WorldPosition, max_distance: Optional[int], walking: bool
                       ) -> Tuple[CellBox, Set[int], bool]:
        """The box and levels a ground search can reach, and whether a stair leg a walker takes lies in them
        (`_walking_legs`): the budget's reach around the start (`search_box`; a walker also climbs a level per
        unit), grown, for a walker, around the far end of each leg whose near end the budget reaches, by the
        budget left there at most (the budget less the fewest units to the near end from a place already
        reached, max(|dx|, |dy|, |dz|), less the leg's feet), until no leg adds any."""
        bounds = (self._min_x, self._min_y, self._max_x, self._max_y)
        legs = self._walking_legs() if walking else []
        if max_distance is None:
            return bounds, set(self._cell_exists), bool(legs)

        def levels_near(z: int, reach: float) -> Set[int]:
            return {level for level in self._cell_exists if level == z or walking and abs(level - z) <= reach}

        box, levels = search_box(start, max_distance, bounds), levels_near(start[2], max_distance)
        reached: Dict[WorldPosition, float] = {start: float(max_distance)}
        grown = True
        while grown:
            grown = False
            for near, far, connector in legs:
                left = max(budget - max(abs(near[0] - x), abs(near[1] - y), abs(near[2] - z))
                           for (x, y, z), budget in reached.items()) - connector.movement_cost_feet / BAND_FEET
                if left < 0 or left <= reached.get(far, -1.):
                    continue
                reached[far] = left
                grown = True
                box = union_box(box, search_box(far, left, bounds))
                levels |= levels_near(far[2], left)

        def inside(position: WorldPosition) -> bool:
            return box[0] <= position[0] <= box[2] and box[1] <= position[1] <= box[3] and position[2] in levels
        return box, levels, any(inside(near) and inside(far) for near, far, _ in legs)

    def _search_flight_paths(self, start: WorldPosition, max_distance: float, query: PathQuery) -> PathSearch:
        """Direct supported landings, never routes through intermediate landings (M3): the candidates are the
        objective sight field within the budget, admitted by `transfer_clear`; knowledge (visible or seen) picks
        among them for the actor. The route representation stores feet and one predecessor: the take-off cell.
        """
        candidates = self.compute_fov(start, max_distance + 1)
        positions = np.array(candidates, dtype=np.int64).reshape(-1, 3)
        distances = support_distances_feet(start, positions)
        selected = (distances > 0) & (distances <= round(max_distance * 5))
        positions, distances = positions[selected], distances[selected]
        if not len(positions):
            return lone_search(start, query)
        box = search_box(start, max_distance, (self._min_x, self._min_y, self._max_x, self._max_y))
        x0, y0, width, height = padded(box)
        plane_size = width * height
        levels = sorted({start[2], *positions[:, 2].tolist()})
        planes = {z: index * plane_size for index, z in enumerate(levels)}
        size = len(planes) * plane_size
        origin = planes[start[2]] + (start[0] - x0) * height + start[1] - y0
        cost = np.full(size + 1, -1, dtype=np.int64)
        pred = np.full(size + 1, size, dtype=np.int64)
        cost[origin] = 0
        order = [origin]
        admitted = self.transfer_clear(start, positions, query.requester_uuid,
                                             subjective=query.subjective, walk_in_danger=query.walk_in_danger)
        # Candidate order is deterministic across objective and subjective queries.
        for row in np.lexsort((positions[:, 1], positions[:, 0], positions[:, 2])).tolist():
            end = tuple(positions[row].tolist())
            if (not admitted[row]
                    or layer_value(query.collision_blocked.get(end[2], NO_CELLS_LAYER), end[:2])):
                continue
            target = planes[end[2]] + (end[0] - x0) * height + end[1] - y0
            cost[target], pred[target] = distances[row], origin
            order.append(target)
        tree = PathTree(start, x0, y0, width, height, frozen_array(cost), frozen_array(pred),
                        frozen_array(np.array(order, dtype=np.int64)), planes)
        return PathSearch(query, reached_routes(tree), frozen_array(np.zeros(size + 1)),
                          frozen_array(np.zeros(size + 1, dtype=np.uint8)),
                          frozen_array(np.zeros(size + 1, dtype=np.uint8)))

    @staticmethod
    def _breadth_first(origin: int, size: int, offsets: np.ndarray, enterable: np.ndarray, allowed: np.ndarray,
                       settled: np.ndarray, settle: Callable[[int, List[int]], List[bool]],
                       climbs: Callable[[int], List[Tuple[int, int, float, Optional[TraversalConnectorCommand]]]],
                       max_distance: Optional[int]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Unit-cost search: a first-in first-out queue over the flat cells.

        An expanded cell reads its `STEPS` in order into each unreached cell that can be entered, then its steps to
        another level (`climbs`, unit cost here); the first to reach a cell is its predecessor. An unsettled step
        is answered (`settle`) when read and recorded in `allowed` / `settled`.
        """
        steps = list(enumerate(offsets.tolist()))
        enter = enterable.tolist()
        cost = [-1] * (size + 1)
        pred = [size] * (size + 1)
        cost[origin] = 0
        order = [origin]
        queue = deque(order)
        while queue:
            cell = queue.popleft()
            next_cost = cost[cell] + 1
            if max_distance is not None and next_cost > max_distance:
                continue
            known, answers = int(settled[cell]), int(allowed[cell])
            for direction, offset in steps:
                neighbour = cell + offset
                if cost[neighbour] >= 0 or not enter[neighbour]:
                    continue
                if not known >> direction & 1:
                    known |= 1 << direction
                    settled[cell] = known
                    if settle(cell, [direction])[0]:
                        answers |= 1 << direction
                        allowed[cell] = answers
                if not answers >> direction & 1:
                    continue
                cost[neighbour] = next_cost
                pred[neighbour] = cell
                order.append(neighbour)
                queue.append(neighbour)
            for neighbour, _, _, _ in climbs(cell):
                if cost[neighbour] < 0:
                    cost[neighbour] = next_cost
                    pred[neighbour] = cell
                    order.append(neighbour)
                    queue.append(neighbour)
        return np.array(cost, dtype=np.int64), np.array(pred, dtype=np.int64), np.array(order, dtype=np.int64)

    @staticmethod
    def _dijkstra(origin: int, size: int, offsets: np.ndarray, enterable: np.ndarray, step_cost: np.ndarray,
                  allowed: np.ndarray, settled: np.ndarray, settle: Callable[[int, List[int]], List[bool]],
                  climbs: Callable[[int], List[Tuple[int, int, float, Optional[TraversalConnectorCommand]]]],
                  max_distance: Optional[int]
                  ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, Dict[int, TraversalConnectorCommand]]:
        """Weighted search on (priority, cell), in feet: entering a cell counts its whole units times five toward the
        distance (a fraction of a unit is not charged to the distance) and weighs its full cost in the priority; a
        step to another level (`climbs`) counts its own feet in both (a stair's need not divide by five).

        The priority adds each step's weight plus DIAGONAL_EPSILON per diagonal step, in float, left to right. A cell
        is relaxed on a strictly lower priority; `order` is first relaxation. Flat order is (x, y) order, so ties
        pop as on positions. The unsettled steps of an expanded cell into enterable cells are answered (`settle`)
        before it is read and recorded in `allowed` / `settled`. Returns the costs, predecessors, order and the
        stair leg that reached each cell reached by one.
        """
        steps = list(enumerate(offsets.tolist()))
        enter = enterable.tolist()
        weights = [cost * 5 for cost in step_cost.tolist()]
        feet = [5 * int(cost) for cost in step_cost.tolist()]
        limit = round(max_distance * 5) if max_distance is not None else None
        priorities: Dict[int, float] = {origin: 0.0}
        true_costs: Dict[int, int] = {origin: 0}
        predecessors: Dict[int, int] = {origin: size}
        legs: Dict[int, TraversalConnectorCommand] = {}
        order = [origin]
        queue: List[Tuple[float, int]] = [(0.0, origin)]
        expanded: Set[int] = set()
        while queue:
            priority, cell = heapq.heappop(queue)
            if cell in expanded:
                continue
            expanded.add(cell)
            known, answers = int(settled[cell]), int(allowed[cell])
            unsettled = [direction for direction, offset in steps
                         if enter[cell + offset] and not known >> direction & 1]
            if unsettled:
                for direction, answer in zip(unsettled, settle(cell, unsettled)):
                    known |= 1 << direction
                    answers |= answer << direction
                settled[cell], allowed[cell] = known, answers
            edges = [(cell + offset, feet[cell + offset], weights[cell + offset],
                      DIAGONAL_EPSILON if direction >= CARDINAL_COUNT else 0.0, None)
                     for direction, offset in steps
                     if enter[cell + offset] and answers >> direction & 1 and weights[cell + offset] > 0]
            edges += [(target, cost, weight, 0.0, command) for target, cost, weight, command in climbs(cell)]
            for neighbour, cost, weight, preference, command in edges:
                true_cost = true_costs[cell] + cost
                if limit is not None and true_cost > limit:
                    continue
                candidate = priority + weight + preference
                previous = priorities.get(neighbour)
                if previous is None or candidate < previous:
                    if previous is None:
                        order.append(neighbour)
                    priorities[neighbour] = candidate
                    true_costs[neighbour] = true_cost
                    predecessors[neighbour] = cell
                    if command is None:
                        legs.pop(neighbour, None)
                    else:
                        legs[neighbour] = command
                    heapq.heappush(queue, (candidate, neighbour))
        cost_array = np.full(size + 1, -1, dtype=np.int64)
        pred = np.full(size + 1, size, dtype=np.int64)
        found = np.array(order, dtype=np.int64)
        cost_array[found] = [true_costs[cell] for cell in order]
        pred[found] = [predecessors[cell] for cell in order]
        return cost_array, pred, found, legs

    def _enterable_cells(self, z: int, x0: int, y0: int, walk: np.ndarray, footprint_cells: Collection[WorldPosition],
                         query: PathQuery) -> np.ndarray:
        """`is_walkable_for` over a padded box at (x0, y0) (`walk`: its Tiles' walkability; the ring is never
        enterable).

        It differs from the Tile's walkability only at cells holding an entity or a center object, spatial
        condition footprint cells (`footprint_cells`), hazard-owner cells when hazards are avoided, and
        remembered collision cells; it is read there.
        """
        width, height = walk.shape
        box = (x0 + 1, y0 + 1, x0 + width - 2, y0 + height - 2)
        enter = walk.copy()
        if query.requester_uuid is not None:
            candidates = {position for position, _ in self.contact_cells_in_box(box) if position[2] == z}
            candidates.update(footprint_cells)
            if not query.walk_in_danger:
                candidates.update(self._hazard_cells_in_box(z, box))
            candidates.update((x, y, z) for x, y in remembered_cells(query.collision_blocked.get(z, NO_CELLS_LAYER), box))
            for x, y, _ in candidates:
                if walk[x - x0, y - y0]:
                    enter[x - x0, y - y0] = self.is_walkable_for(x, y, z, query.requester_uuid, query.mode,
                                                                 query.walk_in_danger, query.subjective,
                                                                 query.collision_blocked.get(z, NO_CELLS_LAYER))
        enter[[0, -1], :] = False
        enter[:, [0, -1]] = False
        return enter

    def _movement_edge_answers(self, z: int, x0: int, y0: int, exists: np.ndarray, heights: np.ndarray, enter: np.ndarray,
                               remembered_sides: CellLayer) -> Tuple[np.ndarray, np.ndarray]:
        """`can_transition` for the eight `STEPS` out of every cell of a padded box at (x0, y0), where it is
        decided by the cells' Tile presence and enterability: (allowed, settled) flat edge bytes (plus OFF).

        A step is structured — its answer can read more — when there is any global crossing owner; a local
        movement crossing owner holds a Tile within one cardinal step of either end; its exit or entry side holds
        boundary objects; a directional collision is remembered on it; or it changes height (a diagonal also
        through any leg via a bridge). Every other cardinal step is allowed when both Tiles exist and the target
        is enterable, every other diagonal one when both Tiles exist and the target and one bridge are
        enterable. Structured steps are left unsettled, and so is every step out of or into the ring.
        """
        width, height = exists.shape
        padded_box = (x0, y0, x0 + width - 1, y0 + height - 1)
        side = np.zeros((width, height), dtype=np.uint8)
        for position, direction, _ in self.boundary_sides_in_box(padded_box):
            if position[2] != z:
                continue
            side[position[0] - x0, position[1] - y0] |= np.uint8(side_bit(direction))
        owner_cells = np.zeros((width + 2, height + 2), dtype=bool)
        for identity in self._local_crossing_owners.get(WorldEdgeChannel.MOVEMENT, ()):
            footprint = self._condition_footprints.get(identity, {}).get(z)
            if footprint is not None:
                owner_cells |= embed(footprint, (x0 - 1, y0 - 1, x0 + width, y0 + height), np.dtype(bool))
        near = (owner_cells[1:-1, 1:-1] | owner_cells[:-2, 1:-1] | owner_cells[2:, 1:-1]
                | owner_cells[1:-1, :-2] | owner_cells[1:-1, 2:])
        remembered = embed(remembered_sides, padded_box, np.dtype(np.uint8))
        ring = np.zeros((width, height), dtype=bool)
        ring[[0, -1], :] = True
        ring[:, [0, -1]] = True
        structured: List[np.ndarray] = []
        allowed = np.zeros((width, height), dtype=np.uint8)
        for direction, (dx, dy) in enumerate(STEPS[:CARDINAL_COUNT]):
            target_exists = _shifted(exists, dx, dy)
            exit_bit, entry_bit = side_bit(CARDINAL_DIRECTIONS[CARDINAL_STEPS.index((dx, dy))]), side_bit(
                CARDINAL_DIRECTIONS[CARDINAL_STEPS.index((-dx, -dy))])
            structured.append(((side & exit_bit) != 0) | ((_shifted(side, dx, dy) & entry_bit) != 0)
                              | near | _shifted(near, dx, dy) | ((remembered & exit_bit) != 0)
                              | (exists & target_exists & (heights != _shifted(heights, dx, dy))))
            allowed |= np.where(exists & target_exists & _shifted(enter, dx, dy), STEP_BITS[direction], np.uint8(0))
        for direction, (dx, dy) in enumerate(STEPS[CARDINAL_COUNT:], start=CARDINAL_COUNT):
            along_x, along_y = STEP_INDEX[(dx, 0)], STEP_INDEX[(0, dy)]
            structured.append(near | _shifted(near, dx, dy)
                              | (exists & _shifted(exists, dx, dy) & (heights != _shifted(heights, dx, dy)))
                              | structured[along_x] | _shifted(structured[along_y], dx, 0)
                              | structured[along_y] | _shifted(structured[along_x], 0, dy))
            bridge = _shifted(enter, dx, 0) | _shifted(enter, 0, dy)
            allowed |= np.where(exists & _shifted(exists, dx, dy) & _shifted(enter, dx, dy) & bridge,
                                STEP_BITS[direction], np.uint8(0))
        settled = np.full((width, height), 0xFF, dtype=np.uint8)
        for direction, edge in enumerate(structured):
            dx, dy = STEPS[direction]
            settled &= np.where(edge | ring | _shifted(ring, dx, dy), ~STEP_BITS[direction], np.uint8(0xFF))
        allowed &= settled
        return np.append(allowed.ravel(), np.uint8(0)), np.append(settled.ravel(), np.uint8(0))

    def hazard_cells(self, z: int, box: CellBox, entity_uuid: Optional[UUID]) -> CellLayer:
        """`is_position_hazardous_for` over a box, as a bool layer: read only at cells some hazard owner covers
        (`hazard_owners`), the only cells it can hold."""
        values = np.zeros((box[2] - box[0] + 1, box[3] - box[1] + 1), dtype=bool)
        for x, y, _ in self._hazard_cells_in_box(z, box):
            values[x - box[0], y - box[1]] = self.is_position_hazardous_for(x, y, z, entity_uuid)
        return CellLayer(box[0], box[1], frozen_array(values))

    def _hazard_cells_in_box(self, z: int, box: CellBox) -> Set[WorldPosition]:
        """The cells of a box some hazard owner covers."""
        _, xs, ys, _, _, _ = self.hazard_owners(z)
        inside = (xs >= box[0]) & (xs <= box[2]) & (ys >= box[1]) & (ys <= box[3])
        return {(x, y, z) for x, y in zip(xs[inside].tolist(), ys[inside].tolist())}

    def walkable_cells(self, z: int, layer: CellLayer) -> CellLayer:
        """`is_walkable` (walking) at the cells of a bool layer, as a bool layer over its box."""
        values = np.zeros(layer.values.shape, dtype=bool)
        xs, ys = np.nonzero(layer.values)
        is_walkable = self.is_walkable
        values[xs, ys] = [is_walkable(x, y, z) for x, y in zip((xs + layer.x0).tolist(), (ys + layer.y0).tolist())]
        return CellLayer(layer.x0, layer.y0, frozen_array(values))

    def get_path(self, start: WorldPosition, end: WorldPosition,
                 max_distance: Optional[int] = None,
                 requesting_entity_uuid: Optional[UUID] = None) -> Optional[List[WorldPosition]]:
        """Get path from start to end, or None if no path exists."""
        return route(self.compute_paths(start, max_distance, requesting_entity_uuid), end)

    def set_tile_base_light(
        self,
        position: WorldPosition,
        level: LightLevel,
        parent_event: Optional[UUID] = None,
    ) -> bool:
        """Set one Tile's objective ambient light through map ownership."""
        if type(level) is not LightLevel:
            raise TypeError("level must be a LightLevel")
        tile = self._tiles.get(position)
        if tile is None:
            raise ValueError(f"light Tile not found at {position}")
        if tile.default_light is level:
            return False
        old = tile.resolved_light_level
        preview = resolve_tile_light_level(tile, level)
        execution: Optional[SpatialChangeEvent] = None
        if preview is not old and self._events_enabled:
            declaration = SpatialChangeEvent.light_changed(
                position,
                tile.uuid,
                parent_event=parent_event,
                new_light_level=preview.value,
                light_level_map={cell_key(position): preview.value},
            )
            declaration = cast(
                SpatialChangeEvent,
                EventQueue.publish_declaration(declaration),
            )
            if declaration.canceled:
                return False
            execution = cast(
                SpatialChangeEvent,
                declaration.phase_to(EventPhase.EXECUTION),
            )
            if execution.canceled:
                return False
        tile.default_light = level
        if preview is not old:
            self._bump_spatial_revisions(frozenset({SpatialChannel.ILLUMINATION}), {position})
        if execution is not None:
            effect = cast(
                SpatialChangeEvent,
                EventQueue.publish_committed_phase(
                    execution.model_copy(
                        update={"use_register": False},
                    ).phase_to(EventPhase.EFFECT)
                ),
            )
            self._complete_event_effect(effect)
        return True

    def apply_light_modifier(
        self,
        source_uuid: UUID,
        positions: Set[WorldPosition],
        level: LightLevel,
        *,
        cap: bool = False,
        parent_event: Optional[UUID] = None,
    ) -> Set[WorldPosition]:
        """Apply one source-owned illumination or cap to existing Tiles."""
        changed: Set[WorldPosition] = set()
        for position in positions:
            tile = self._tiles.get(position)
            if tile is None:
                continue
            did_change = (
                tile._add_illumination_cap(source_uuid, level)
                if cap
                else tile._add_illumination(source_uuid, level)
            )
            if did_change:
                changed.add(position)
        self._fire_light_batch_events(
            list(changed),
            parent_event=parent_event,
        )
        return changed

    def apply_light_dimmer(
        self,
        source_uuid: UUID,
        positions: Set[WorldPosition],
        *,
        parent_event: Optional[UUID] = None,
    ) -> Set[WorldPosition]:
        """Lower existing Tiles' light one step for one source; dimmers never stack."""
        changed = {position for position in positions
                   if (tile := self._tiles.get(position)) is not None and tile._add_illumination_dimmer(source_uuid)}
        self._fire_light_batch_events(list(changed), parent_event=parent_event)
        return changed

    def remove_light_modifier(
        self,
        source_uuid: UUID,
        positions: Set[WorldPosition],
        parent_event: Optional[UUID] = None,
        *, publish: bool = True,
    ) -> Set[WorldPosition]:
        """Remove one source-owned illumination fact from existing Tiles."""
        changed: Set[WorldPosition] = set()
        for position in positions:
            tile = self._tiles.get(position)
            if tile is not None and tile._remove_light_modifier(source_uuid):
                changed.add(position)
        if publish:
            self._fire_light_batch_events(list(changed), parent_event=parent_event)
        elif changed:
            self._bump_spatial_revisions(frozenset({SpatialChannel.ILLUMINATION}), changed)
        return changed

    def _refresh_optical_candidate_cells(self, positions: Collection[WorldPosition]) -> None:
        """Index the cells holding a spatial condition reference (a negative membership test)."""
        for position in positions:
            tile = self._tiles.get(position)
            chunk = self._spatial_chunk(position)
            if tile is not None and tile.get_spatial_condition_uuids():
                self._optical_candidate_cells[chunk].add(position)
            elif chunk in self._optical_candidate_cells:
                self._optical_candidate_cells[chunk].discard(position)
                if not self._optical_candidate_cells[chunk]:
                    del self._optical_candidate_cells[chunk]

    # ------------------------------------------------------------ optical obscurement (plan §6b)

    def _write_condition_obscurement(self, condition: SpatialConditionOwner,
                                     positions: Collection[WorldPosition]) -> None:
        """Replace one owner's per-plane footprints, excluding suppressed cells."""
        value = condition.optical_obscurement_value()
        suppressed = {cell for suppression in condition.spatial_suppressions for cell in suppression.positions}
        cells = [position for position in positions if position not in suppressed] if value is not None else []
        old = self._obscurement_layers.pop(condition.uuid, {})
        self._obscurement_active.pop(condition.uuid, None)
        new = {}
        if cells and value is not None:
            new = self._obscurement_layers[condition.uuid] = {
                z: cells_layer(plane, OBSCUREMENT_BITS[value]) for z, plane in split_planes(cells).items()}
            self._obscurement_active[condition.uuid] = condition.contributions_active()
        if not self._bulk_loading:
            for z in old.keys() | new.keys():
                box = union_box(old[z].box, new[z].box) if z in old and z in new else (new[z] if z in new else old[z]).box
                self._derive_obscurement(z, box)

    def _derive_obscurement(self, z: int, box: Box) -> None:
        """Re-derive changed cells from active owners on this plane."""
        grid = self._cell_obscurement[z]
        if not grid.values.size:
            return
        x0, y0 = max(box[0], grid.x0), max(box[1], grid.y0)
        x1, y1 = min(box[2], grid.box[2]), min(box[3], grid.box[3])
        if x0 > x1 or y0 > y1:
            return
        clipped = (x0, y0, x1, y1)
        combined = np.zeros((x1 - x0 + 1, y1 - y0 + 1), dtype=np.uint8)
        for owner_uuid, planes in self._obscurement_layers.items():
            layer = planes.get(z)
            if layer is not None and self._obscurement_active[owner_uuid] and boxes_intersect(layer.box, clipped):
                combined |= embed(layer, clipped, np.dtype(np.uint8))
        region = grid.values[x0 - grid.x0:x1 - grid.x0 + 1, y0 - grid.y0:y1 - grid.y0 + 1]
        if not np.array_equal(region, combined):
            region[...] = combined
            self._bump_sight_grids()

    def settle_obscurement_activity(self) -> None:
        """Re-derive the planes of owners whose activity changed."""
        for owner_uuid, planes in self._obscurement_layers.items():
            active = self._spatial_conditions[owner_uuid].contributions_active()
            if active is not self._obscurement_active[owner_uuid]:
                self._obscurement_active[owner_uuid] = active
                for z, layer in planes.items():
                    self._derive_obscurement(z, layer.box)

    def obscurement_layers(self, z: int) -> Tuple[Tuple[UUID, CellLayer], ...]:
        """Contributing owner layers on one receiver plane."""
        return tuple((owner_uuid, planes[z]) for owner_uuid, planes in self._obscurement_layers.items()
                     if z in planes and self._obscurement_active[owner_uuid])

    @property
    def cell_obscurement(self) -> Dict[int, CellLayer]:
        """Combined obscurement by plane, after activity settlement."""
        return self._cell_obscurement

    def condition_footprint(self, condition_uuid: UUID, z: int) -> Optional[CellLayer]:
        """One condition's committed footprint on the requested plane."""
        return self._condition_footprints.get(condition_uuid, {}).get(z)

    def hazard_owners(self, z: int) -> Tuple[Tuple[SpatialConditionOwner | BaseBlock, ...], np.ndarray, np.ndarray, np.ndarray,
                                     Tuple[Tuple[ConcealmentHolder, ...], ...], np.ndarray]:
        """Every owner whose hazard rule `is_position_hazardous_for` reads, with the cells it covers.

        Returns the owners and, concatenated, their cells' x, y and owner index; then, per owner, the
        conditions hiding a hazard there (a hidden spatial condition is its own; a block's are its
        hidden hazard conditions), which perception notices, and whether the owner hides itself (a
        hidden spatial condition, whose own rule then holds only for those who know it).
        Spatial conditions are owners over their footprints (each states its own
        rule); a Tile or placed object is one only while it holds a condition
        with a hazard filter on the ground layer, or a Tile a hazardous residue:
        the inputs of `BaseBlock.is_hazardous_for` and `Tile.is_hazardous_for`.
        """
        owners: List[SpatialConditionOwner | BaseBlock] = []
        hidden: List[Tuple[ConcealmentHolder, ...]] = []
        xs: List[np.ndarray] = []
        ys: List[np.ndarray] = []
        for identity, planes in self._condition_footprint_cells.items():
            if z not in planes:
                continue
            cell_xs, cell_ys = planes[z]
            condition = self._spatial_conditions[identity]
            owners.append(condition)
            hidden.append((condition,) if condition.concealment is not None else ())
            xs.append(cell_xs)
            ys.append(cell_ys)
        spatial = len(owners)
        # Tiles and placed objects: those under a hazardous residue (the field's cells) and the
        # ground-hazard holders BaseBlock keeps at its condition membership commits.
        blocks: Dict[UUID, Tuple[BaseBlock, Collection[WorldPosition]]] = {}
        for field in self._residue_fields.values():
            if field.entry_handler_uuid is not None:
                for cell in field.cells:
                    tile = self._tiles.get(cell)
                    if tile is not None:
                        blocks[tile.uuid] = (tile, (cell,))
        for identity in BaseBlock.ground_hazard_holders:
            if identity in blocks:
                continue
            position = self._tiles_by_uuid.get(identity)
            if position is not None:
                blocks[identity] = (self._tiles[position], (position,))
                continue
            placement = self._object_placements.get(identity)
            block = BaseBlock.get(identity)
            if placement is not None and block is not None:
                blocks[identity] = (block, placement.positions if placement.boundary_direction is None
                                    else (placement.position,))
        for block, cells in blocks.values():
            cells = tuple(cell for cell in cells if cell[2] == z)
            if not cells:
                continue
            owners.append(block)
            hidden.append(tuple(condition for condition in block.concealment_holders()
                                if condition.concealment is not None
                                and condition.concealment.aspect is ConcealedAspect.HAZARD))
            xs.append(np.array([cell[0] for cell in cells], dtype=np.int64))
            ys.append(np.array([cell[1] for cell in cells], dtype=np.int64))
        if not owners:
            empty = np.zeros(0, dtype=np.int64)
            return (), empty, empty, empty, (), np.zeros(0, dtype=bool)
        owner_of = np.repeat(np.arange(len(owners), dtype=np.int64), [len(cell_xs) for cell_xs in xs])
        self_hidden = np.array([index < spatial and bool(rows) for index, rows in enumerate(hidden)], dtype=bool)
        return (tuple(owners), np.concatenate(xs).astype(np.int64), np.concatenate(ys).astype(np.int64), owner_of,
                tuple(hidden), self_hidden)

    def concealed_object_hosts(self, z: int) -> Tuple[Tuple[BaseBlock, ...], np.ndarray, np.ndarray, np.ndarray]:
        """Every placed object whose presence or actions a condition hides (`BaseBlock.concealment_hosts`), with
        its cells: the owners and, concatenated, their cells' x, y and owner index (as `hazard_owners`)."""
        hosts: List[BaseBlock] = []
        xs: List[np.ndarray] = []
        ys: List[np.ndarray] = []
        for identity in BaseBlock.concealment_hosts:
            placement = self._object_placements.get(identity)
            block = BaseBlock.get(identity)
            if placement is None or block is None:
                continue
            cells = tuple(cell for cell in placement_support_cells(placement) if cell[2] == z)
            if not cells:
                continue
            hosts.append(block)
            xs.append(np.array([cell[0] for cell in cells], dtype=np.int64))
            ys.append(np.array([cell[1] for cell in cells], dtype=np.int64))
        if not hosts:
            empty = np.zeros(0, dtype=np.int64)
            return (), empty, empty, empty
        owner_of = np.repeat(np.arange(len(hosts), dtype=np.int64), [len(cell_xs) for cell_xs in xs])
        return tuple(hosts), np.concatenate(xs), np.concatenate(ys), owner_of

    def optical_obscurement_bits_at(self, position: WorldPosition) -> int:
        """The OBSCUREMENT_BITS covering one cell, from every contributing owner."""
        self.settle_obscurement_activity()
        return layer_value(self._cell_obscurement[position[2]], position[:2])

    def _apply_lights_batch(self, sources: Sequence[LightSourceData]) -> None:
        if not sources:
            return
        by_z: Dict[int, List[LightSourceData]] = {}
        for src in sources:
            by_z.setdefault(src.position[2], []).append(src)
        changed_positions: Set[WorldPosition] = set()
        for group in by_z.values():
            fields = self._light_fovs(group, [src.position for src in group])
            for src, visible in zip(group, fields):
                affected = self._light_levels(src, src.position, visible)
                self._set_light_footprint(src, affected)
                self._revise_light_source(src)
                for pos, level in affected.items():
                    tile = self._tiles.get(pos)
                    if tile is not None and tile._add_illumination(src.uuid, level):
                        changed_positions.add(pos)
        if changed_positions:
            self._write_cells(changed_positions)
            self._light_revision += 1

    def add_light_sources_batch(
        self,
        specs: Sequence[Tuple[
            WorldPosition,
            int,
            int,
            int,
            Optional[UUID],
            LightAppearance,
            int,
            Optional[str],
            Optional[float],
        ]],
    ) -> List[UUID]:
        """Add multiple cold static light sources and solve their FOVs in one batched pass."""
        created: List[LightSourceData] = []
        active: List[LightSourceData] = []
        uuids: List[UUID] = []
        for position, very_bright_ft, bright_ft, dim_ft, anchor_uuid, app, height_feet, color_hex, intensity in specs:
            source = LightSourceData(
                position=position,
                appearance=app,
                height_feet=height_feet,
                color_hex=color_hex,
                intensity=intensity,
                very_bright_radius_feet=very_bright_ft,
                bright_radius_feet=bright_ft,
                dim_radius_feet=dim_ft,
                anchor_uuid=anchor_uuid,
            )
            self._light_sources[source.uuid] = source
            uuids.append(source.uuid)
            created.append(source)
            if anchor_uuid:
                anchor = BaseBlock.get(anchor_uuid)
                if anchor:
                    anchor.attach_light_source(source.uuid)
            if self._is_light_effectively_active(source):
                active.append(source)
        if not self._bulk_loading and active:
            self._apply_lights_batch(active)
        return uuids

    def add_light_source(self, position: WorldPosition, bright_radius_feet: int,
                         dim_radius_feet: int, anchor_uuid: Optional[UUID] = None,
                         very_bright_radius_feet: int = 0,
                         parent_event: Optional[UUID] = None,
                         publish_event: bool = True, sunlight: bool = False,
                         contribution_owner_uuid: Optional[UUID] = None,
                         appearance: LightAppearance = "neutral",
                         height_feet: int = SAMPLE_FEET,
                         color_hex: Optional[str] = None,
                         intensity: Optional[float] = None) -> UUID:
        """Add a light source at a position.

        Computes illuminated area via FOV from position.
        Very bright radius -> VERY_BRIGHT, bright annulus -> BRIGHT_LIGHT, dim annulus -> DIM_LIGHT.

        Args:
            position: Center of the light source
            bright_radius_feet: Radius of bright light in feet
            dim_radius_feet: Radius of dim light in feet (total radius = bright + dim)
            anchor_uuid: If set, light follows this BaseBlock's movement
            very_bright_radius_feet: Radius of very bright light in feet (innermost zone)

        Returns:
            UUID of the light source
        """
        source = LightSourceData(
            position=position, appearance=appearance, height_feet=height_feet,
            color_hex=color_hex, intensity=intensity,
            very_bright_radius_feet=very_bright_radius_feet,
            bright_radius_feet=bright_radius_feet,
            dim_radius_feet=dim_radius_feet,
            anchor_uuid=anchor_uuid,
            sunlight=sunlight,
            contribution_owner_uuid=contribution_owner_uuid,
        )
        self._light_sources[source.uuid] = source

        if anchor_uuid:
            anchor = BaseBlock.get(anchor_uuid)
            if anchor:
                anchor.attach_light_source(source.uuid)

        if not self._bulk_loading and self._is_light_effectively_active(source):
            self._apply_light_source(
                source,
                parent_event=parent_event,
                publish_event=publish_event,
            )

        return source.uuid

    def get_light_source_affected_positions(self, light_uuid: UUID) -> frozenset[WorldPosition]:
        """Return the exact current footprint of one light contribution."""
        source = self._light_sources.get(light_uuid)
        return frozenset(source.affected_tiles) if source is not None else frozenset()

    def _light_height(self, source: LightSourceData) -> int:
        placement = self.get_object_placement(source.anchor_uuid) if source.anchor_uuid is not None else None
        if placement is not None:
            return placement.base_height_steps
        tile = self._tiles.get(source.position)
        return tile.height if tile is not None else 0

    def _revise_light_source(self, source: LightSourceData) -> None:
        source.revision += 1
        source.base_height_steps = self._light_height(source)
        self._light_source_revisions[source.uuid] = source.revision

    def light_source_revision(self, identity: UUID) -> int:
        """Current optical version, retained after an emitter is extinguished."""
        return self._light_source_revisions.get(identity, 0)

    def retire_light_source_revisions(self, held: set[UUID], removals: set[UUID]) -> frozenset[UUID]:
        """Drop extinct emitter revisions after every observer released its source row."""
        retired = frozenset((self._light_source_revisions.keys() | removals) - self._light_sources.keys() - held)
        for identity in retired:
            self._light_source_revisions.pop(identity, None)
        return retired

    def light_source_rows(self) -> List[Tuple[UUID, Optional[UUID], int, Tuple[Any, ...]]]:
        """Each active emitter's observer-independent descriptor values, with its anchor.

        The renderer needs an emitter, not another per-cell illumination map; an
        observer is shown the emitters whose lit cells reach a visible cell
        (`light_slot_words`), never hidden inventory identities.
        """
        rows = []
        for identity in set(self._light_sources):
            source = self._light_sources[identity]
            if not self._is_light_effectively_active(source):
                continue
            rows.append((identity, source.anchor_uuid, self._light_slot_of.get(identity, -1), (
                source.revision, source.position, source.base_height_steps, source.appearance,
                source.color_hex, source.intensity,
                source.very_bright_radius_feet, source.bright_radius_feet, source.dim_radius_feet,
                source.anchor_uuid is not None and self.get_entity_position(source.anchor_uuid) is not None)))
        return rows

    def is_sunlit(self, position: WorldPosition) -> bool:
        """Read active sunlight through the existing occluded light footprint."""
        return any(source.sunlight and self._is_light_effectively_active(source)
                   and position in source.affected_tiles for source in self._light_sources.values())

    def get_light_source_position(
        self,
        light_uuid: UUID,
    ) -> Optional[WorldPosition]:
        """Return the objective coordinate of one existing light source."""
        source = self._light_sources.get(light_uuid)
        return source.position if source is not None else None

    def remove_light_source(self, light_uuid: UUID,
                            parent_event: Optional[UUID] = None,
                            publish_event: bool = True) -> Optional[SpatialChangeEvent]:
        """Remove one source; silent owners retain its exact native light delta."""
        source = self._light_sources.pop(light_uuid, None)
        if source is None:
            return

        old_positions = set(source.affected_tiles)
        changed = self._remove_light_source_tiles(
            source,
            parent_event=parent_event,
            publish_event=publish_event,
        )
        self._release_light_slot(source)

        if source.anchor_uuid:
            anchor = BaseBlock.get(source.anchor_uuid)
            if anchor:
                anchor.detach_light_source(light_uuid)

        return self.snapshot_light_change(changed, parent_event=parent_event,
            source_positions=old_positions) if not publish_event else None

    def cleanup_block_light_sources(
        self,
        block_uuid: UUID,
        *,
        publish_event: bool = True,
        parent_event: Optional[UUID] = None,
    ) -> None:
        """Permanently remove all light sources attached to a destroyed block."""
        block = BaseBlock.get(block_uuid)
        if block is None:
            return
        for light_uuid in block.get_attached_light_sources():
            self.remove_light_source(light_uuid, publish_event=publish_event, parent_event=parent_event)
        self._block_light_suppressions.pop(block_uuid, None)

    def _is_light_effectively_active(self, source: LightSourceData) -> bool:
        """Compose authored state, condition ownership and anchor suppression."""
        if source.contribution_owner_uuid is not None:
            owner = BaseObject.get_contribution_owner(source.contribution_owner_uuid)
            if owner is None or not owner.contributions_active():
                return False
        return bool(
            source.is_active
            and (
                source.anchor_uuid is None
                or not self._block_light_suppressions.get(source.anchor_uuid)
            )
        )


    def set_block_light_suppressed(
        self,
        block_uuid: UUID,
        token: str,
        suppressed: bool,
        parent_event: Optional[UUID] = None,
    ) -> None:
        """Add or remove one owner's reversible suppression of anchored lights.

        Suppressions compose by token. Illumination changes only when the first
        token is added or the last token is removed, so independent rules never
        restore light that another rule still suppresses.
        """
        tokens = self._block_light_suppressions[block_uuid]
        was_suppressed = bool(tokens)
        if suppressed:
            tokens.add(token)
        else:
            tokens.discard(token)
            if not tokens:
                self._block_light_suppressions.pop(block_uuid, None)
        is_suppressed = bool(self._block_light_suppressions.get(block_uuid))
        if was_suppressed == is_suppressed:
            return

        block = BaseBlock.get(block_uuid)
        if block is None:
            return
        for light_uuid in block.get_attached_light_sources():
            source = self._light_sources.get(light_uuid)
            if source is None or not source.is_active:
                continue
            if is_suppressed:
                self._remove_light_source_tiles(source, parent_event=parent_event)
            else:
                self._apply_light_source(source, parent_event=parent_event)

    def light_source(self, light_uuid: UUID) -> Optional[LightSourceData]:
        """A copy of one light source's values (its emission height included), or None."""
        source = self._light_sources.get(light_uuid)
        return None if source is None else source.model_copy()

    def move_light_source(self, light_uuid: UUID, new_position: WorldPosition,
                          parent_event: Optional[UUID] = None) -> None:
        """Move a light source to a new position using delta computation.

        Only touches tiles that actually change — tiles in the overlap area
        with the same light level are left untouched (no events fired).
        For a 1-tile move, this typically touches ~10% of affected tiles.
        """
        source = self._light_sources.get(light_uuid)
        if source is None:
            return

        if not self._is_light_effectively_active(source):
            self._remove_light_source_tiles(source, parent_event=parent_event)
            source.position = new_position
            return

        timing = action_timing_enabled()
        started = time.perf_counter() if timing else 0.0
        old_affected = dict(source.affected_tiles)
        new_affected = self._compute_light_tiles(source, new_position)
        if timing:
            record_action_timing("grid.move_light_source.compute_tiles_ms", started)

        started = time.perf_counter() if timing else 0.0
        changed_positions: List[WorldPosition] = []
        all_positions = set(old_affected) | set(new_affected)
        for pos in all_positions:
            old_level = old_affected.get(pos)
            new_level = new_affected.get(pos)
            if old_level == new_level:
                continue

            tile = self._tiles.get(pos)
            if tile is None:
                continue

            if old_level is not None and new_level is None:
                if tile._remove_light_modifier(source.uuid):
                    changed_positions.append(pos)
            elif new_level is not None:
                if tile._add_illumination(source.uuid, new_level):
                    changed_positions.append(pos)
        if timing:
            record_action_timing("grid.move_light_source.apply_delta_ms", started)

        source_changed = (source.position != new_position or old_affected != new_affected
            or source.base_height_steps != self._light_height(source))
        source.position = new_position
        self._set_light_footprint(source, new_affected)
        if source_changed:
            self._revise_light_source(source)

        started = time.perf_counter() if timing else 0.0
        self._fire_light_batch_events(changed_positions, parent_event=parent_event,
            source_positions=all_positions if source_changed else set())
        if timing:
            record_action_timing("grid.move_light_source.publish_batch_ms", started)

    def toggle_light_source(
        self,
        light_uuid: UUID,
        active: bool,
        parent_event: Optional[UUID] = None,
    ) -> None:
        """Toggle a light source on/off without destroying it."""
        source = self._light_sources.get(light_uuid)
        if source is None:
            return
        if source.is_active == active:
            return

        source.is_active = active
        if self._is_light_effectively_active(source):
            self._apply_light_source(source, parent_event=parent_event)
        else:
            self._remove_light_source_tiles(source, parent_event=parent_event)

    @staticmethod
    def _light_radius_tiles(source: LightSourceData) -> int:
        """The radius of a source's lit-area solve, in tiles."""
        return max((source.bright_radius_feet + source.dim_radius_feet) // 5, 1)

    def _compute_light_tiles(self, source: LightSourceData,
                             position: Optional[WorldPosition] = None) -> Dict[WorldPosition, LightLevel]:
        """Compute which tiles a light source would affect and at what level.

        Pure computation — does NOT modify any tiles.
        Uses FOV from position so light doesn't go through walls.
        """
        pos = position or source.position
        return self._light_levels(source, pos, self._light_fovs((source,), (pos,))[0])

    def _light_fovs(self, sources: Sequence[LightSourceData], positions: Sequence[WorldPosition]) -> List[List[WorldPosition]]:
        """Each emitter's lit field by the one line rule, from its own emitting height above its support (each
        light object declares it: a held torch 4 ft), on every map. A light at the 6 ft sample lights what a
        creature standing there sees: the sight field, kept per origin (`compute_fov_cells`)."""
        requests = [(pos, self._light_radius_tiles(source), pos[2] + source.height_feet / BAND_FEET)
                    for source, pos in zip(sources, positions)]
        at_sample = [index for index, source in enumerate(sources) if source.height_feet == SAMPLE_FEET]
        chosen = set(at_sample)
        rest = [index for index in range(len(requests)) if index not in chosen]
        fields: List[np.ndarray] = [NO_WORLD_POSITIONS for _ in requests]
        if at_sample:
            for index, cells in zip(at_sample, self.compute_fov_cells([requests[index][:2] for index in at_sample])):
                fields[index] = cells
        if rest:
            for index, cells in zip(rest, self._line_fovs([requests[index] for index in rest],
                                                          WorldEdgeChannel.OPTICAL)):
                fields[index] = cells
        return [world_positions_list(cells) for cells in fields]

    def _light_levels(self, source: LightSourceData, pos: WorldPosition,
                      visible_positions: List[WorldPosition]) -> Dict[WorldPosition, LightLevel]:
        """The level a source at ``pos`` lights each Tile of its light FOV (``visible_positions``) at."""
        record_action_count("light.source_fov", 1)
        bright_radius_tiles = source.bright_radius_feet / 5
        very_bright_radius_tiles = source.very_bright_radius_feet / 5 if source.very_bright_radius_feet > 0 else 0
        result: Dict[WorldPosition, LightLevel] = {}
        for tile_pos in visible_positions:
            if tile_pos not in self._tiles:
                continue
            dx = tile_pos[0] - pos[0]
            dy = tile_pos[1] - pos[1]
            dist_tiles = support_distance_feet(pos, tile_pos) / 5
            if very_bright_radius_tiles > 0 and dist_tiles <= very_bright_radius_tiles:
                result[tile_pos] = LightLevel.VERY_BRIGHT
            elif source.bright_radius_feet > 0 and dist_tiles <= bright_radius_tiles:
                result[tile_pos] = LightLevel.BRIGHT_LIGHT
            else:
                result[tile_pos] = LightLevel.DIM_LIGHT
        return result

    def _apply_light_source(self, source: LightSourceData,
                            parent_event: Optional[UUID] = None,
                            publish_event: bool = True) -> None:
        """Compute and apply illumination from a light source to tiles.
        Suppresses per-tile events and fires a single senses update after."""
        if not self._is_light_effectively_active(source):
            return
        previous = source.affected_tiles
        self._set_light_footprint(source, self._compute_light_tiles(source))
        source_changed = previous != source.affected_tiles or source.revision == 0
        if source_changed:
            self._revise_light_source(source)
        changed_positions: List[WorldPosition] = []
        for pos, level in source.affected_tiles.items():
            tile = self._tiles.get(pos)
            if tile is not None:
                if tile._add_illumination(source.uuid, level):
                    changed_positions.append(pos)
        if publish_event:
            self._fire_light_batch_events(changed_positions, parent_event=parent_event,
                source_positions=set(previous) | set(source.affected_tiles) if source_changed else set())
        elif changed_positions:
            self._bump_spatial_revisions(frozenset({SpatialChannel.ILLUMINATION}), set(changed_positions))

    def _remove_light_source_tiles(self, source: LightSourceData,
                                   parent_event: Optional[UUID] = None,
                                   publish_event: bool = True) -> List[WorldPosition]:
        """Remove illumination from all tiles affected by this light source.
        Suppresses per-tile events and fires a single senses update after."""
        changed_positions: List[WorldPosition] = []
        for pos in source.affected_tiles:
            tile = self._tiles.get(pos)
            if tile:
                if tile._remove_light_modifier(source.uuid):
                    changed_positions.append(pos)
        previous = set(source.affected_tiles)
        self._set_light_footprint(source, {})
        if previous:
            self._revise_light_source(source)
        if publish_event:
            self._fire_light_batch_events(changed_positions, parent_event=parent_event,
                source_positions=previous)
        elif changed_positions:
            self._bump_spatial_revisions(frozenset({SpatialChannel.ILLUMINATION}), set(changed_positions))

        return changed_positions

    def _fire_light_batch_events(
        self,
        changed_positions: List[WorldPosition],
        parent_event: Optional[UUID] = None,
        *, source_positions: Optional[Set[WorldPosition]] = None,
    ) -> None:
        """Publish one complete event for an atomic light-field delta.

        The event carries every changed position so rule handlers and observer
        senses consume the same authoritative batch exactly once.

        Args:
            changed_positions: Tiles whose resolved light level changed.
            parent_event: Optional causal parent event UUID.
        """
        if changed_positions:
            self._bump_spatial_revisions(frozenset({SpatialChannel.ILLUMINATION}), set(changed_positions))
        group = EventQueue.open_group()
        if group is not None and not group.settling:
            # Illumination is already committed; its one publication waits for
            # the group's close (plan §5.4).
            if self.settle_pending_lights not in group.settlers:
                group.settlers.append(self.settle_pending_lights)
            self._pending_light_positions.update(changed_positions)
            self._pending_light_sources.update(source_positions or ())
            if self._pending_light_parent is None:
                self._pending_light_parent = parent_event
            return
        event = self.snapshot_light_change(changed_positions, parent_event=parent_event,
            source_positions=source_positions)
        if event is not None:
            self.publish_committed_spatial_event(event)

    def settle_pending_lights(self, parent_event: Optional[UUID] = None) -> None:
        """Publish every light change held while a simultaneous group was open, as one fact."""
        changed = sorted(self._pending_light_positions)
        sources = set(self._pending_light_sources)
        # The group's open root adopts its one light fact; a recorded parent
        # may already be complete.
        parent = parent_event or self._pending_light_parent
        self._pending_light_positions.clear()
        self._pending_light_sources.clear()
        self._pending_light_parent = None
        if not changed and not sources:
            return
        event = self.snapshot_light_change(changed, parent_event=parent, source_positions=sources)
        if event is not None:
            self.publish_committed_spatial_event(event)

    def snapshot_light_change(self, changed_positions: List[WorldPosition], *,
                              parent_event: Optional[UUID] = None,
                              source_positions: Optional[Set[WorldPosition]] = None) -> Optional[SpatialChangeEvent]:
        """Retain actual level changes, or an optical-only source notification.

        A constant MAX field does not run LIGHT_CHANGED gameplay handlers.
        """
        if not changed_positions:
            if not source_positions:
                return None
            position = min(source_positions)
            tile = self._tiles.get(position)
            if tile is None:
                return None
            return SpatialChangeEvent(source_entity_uuid=tile.uuid,
                event_type=EventType.SPATIAL_LIGHT_SOURCES_CHANGED,
                change_type=SpatialChangeType.LIGHT_SOURCES_CHANGED,
                position=position, phase=EventPhase.DECLARATION,
                use_register=False, parent_event=parent_event,
                senses_hint=SensesUpdateHint(directional_positions=source_positions))
        batch_hint = SensesUpdateHint(
            light_changed_positions=set(changed_positions),
            directional_positions=source_positions,
        )
        representative_position = min(changed_positions)
        representative_tile = self._tiles.get(representative_position)
        if representative_tile is None:
            return
        level_map = {
            cell_key(position): tile.resolved_light_level.value
            for position in sorted(set(changed_positions))
            if (tile := self._tiles.get(position)) is not None
        }
        return SpatialChangeEvent.light_changed(
            representative_position,
            representative_tile.uuid,
            senses_hint=batch_hint,
            parent_event=parent_event,
            new_light_level=representative_tile.resolved_light_level.value,
            light_level_map=level_map,
        )

    def _settle_object_presence_before_completion(
        self,
        effect: SpatialChangeEvent,
    ) -> None:
        """Settle owned conditions and light inside the committed placement cause."""
        object_uuid = effect.object_uuid
        if object_uuid is None:
            return
        anchor = BaseBlock.get(object_uuid)
        if anchor is not None and not (
            effect.event_type is EventType.SPATIAL_OBJECT_REMOVED and effect.old_position is not None
        ):
            anchor.on_world_placement_committed(effect)
        if effect.event_type is EventType.SPATIAL_OBJECT_REMOVED:
            if effect.old_position is not None:
                return
            self.set_block_light_suppressed(
                object_uuid,
                OBJECT_WORLD_PRESENCE_LIGHT_SUPPRESSION_TOKEN,
                True,
                parent_event=effect.uuid,
            )
            return
        if effect.event_type is not EventType.SPATIAL_OBJECT_PLACED:
            return
        if anchor is not None:
            for light_uuid in anchor.get_attached_light_sources():
                if light_uuid in self._light_sources:
                    self.move_light_source(
                        light_uuid,
                        effect.position,
                        parent_event=effect.uuid,
                    )
        self.set_block_light_suppressed(
            object_uuid,
            OBJECT_WORLD_PRESENCE_LIGHT_SUPPRESSION_TOKEN,
            False,
            parent_event=effect.uuid,
        )

    def _settle_entity_presence_before_completion(
        self,
        effect: SpatialChangeEvent,
    ) -> None:
        """Settle anchored light inside its direct occupancy cause."""
        entity_uuid = effect.entity_uuid
        if entity_uuid is None:
            return
        if effect.event_type is EventType.SPATIAL_ENTITY_LEFT:
            if effect.old_position is None:
                self.set_block_light_suppressed(
                    entity_uuid,
                    ENTITY_WORLD_PRESENCE_LIGHT_SUPPRESSION_TOKEN,
                    True,
                    parent_event=effect.uuid,
                )
            return
        if effect.event_type is not EventType.SPATIAL_ENTITY_ENTERED:
            return
        if self.get_entity_position(entity_uuid) != effect.position:
            # An entry consequence can relocate again before this entry closes.
            # The newer membership has already settled the attached lights.
            return
        anchor = BaseBlock.get(entity_uuid)
        if anchor is not None:
            for light_uuid in anchor.get_attached_light_sources():
                if light_uuid in self._light_sources:
                    self.move_light_source(
                        light_uuid,
                        effect.position,
                        parent_event=effect.uuid,
                    )
        self.set_block_light_suppressed(
            entity_uuid,
            ENTITY_WORLD_PRESENCE_LIGHT_SUPPRESSION_TOKEN,
            False,
            parent_event=effect.uuid,
        )

    def recompute_lights_at_position(self, position: WorldPosition,
                                     parent_event: Optional[UUID] = None) -> None:
        """Recompute lights affected by one changed cell."""
        self.recompute_lights_at_positions({position}, parent_event=parent_event)

    def rebuild_sight_and_light(self) -> None:
        """Diagnostic cold rebuild of query geometry and ordinary illumination.

        Re-read committed supports/owners rather than cached routes or prepared
        geometry. Callers refresh observers separately and compare the result;
        normal settlement never pays for this whole-world check.
        """
        self._fov_cache.clear()
        self._propagation_fov_cache.clear()
        self._line_stores.clear()
        positions = set(self._tiles)
        for channel in TRANSIT_CHANNELS:
            self._write_transits(channel, positions)
        self._write_structured_edges(positions)
        ordinary = self._light_sources.keys() | self._light_source_revisions.keys()
        for tile in self._tiles.values():
            illuminations, _ = tile_light_contributions(tile)
            for identity in illuminations.keys() & ordinary:
                tile._remove_light_modifier(identity)
        for source in self._light_sources.values():
            if not self._is_light_effectively_active(source):
                source.affected_tiles = {}
        self.recompute_lights_at_positions(positions, publish=False)
        self._write_cells(positions)
        # Reconstruct emitter membership as well as illumination. The normal
        # writer applies key deltas, which would retain a stale unchanged bit.
        for layer in self._cell_light_slots.values():
            layer.values.fill(0)
        for source in self._light_sources.values():
            affected = source.affected_tiles
            if not affected:
                continue
            source.affected_tiles = {}
            self._set_light_footprint(source, affected)

    def sight_cache_diagnostics(self) -> dict[str, int]:
        """Retained query data, excluding the world's ordinary owner arrays."""
        return {
            'fov_entries': len(self._fov_cache),
            'propagation_entries': len(self._propagation_fov_cache),
        }

    def recompute_lights_at_positions(
        self, positions: Set[WorldPosition], parent_event: Optional[UUID] = None,
        *, publish: bool = True,
    ) -> set[WorldPosition]:
        """Recompute once each source whose lit-area solve read a changed cell; publish one light fact.

        A source's lit area is a deterministic optical solve from its position
        (`_compute_light_tiles`); a source whose read box holds no changed cell
        would recompute the same area, so it is not selected. The selected sources'
        solves are one batch (`compute_fovs`): the loop below writes Tile illumination,
        light slots and source revisions only, which neither a solve nor the selection reads.
        """
        all_changed: set[WorldPosition] = set()
        moved_lit_areas: set[WorldPosition] = set()
        changed_box = cells_box(positions)
        if changed_box is None:
            return all_changed
        relit = [source for source in self._light_sources.values()
                 if self._is_light_effectively_active(source)
                 and box_reads_any(sight_read_box(source.position, self._light_radius_tiles(source)),
                                   changed_box, positions)]
        reached = self._light_fovs(relit, [source.position for source in relit])
        for source, visible_positions in zip(relit, reached):
            old_affected = dict(source.affected_tiles)
            new_affected = self._light_levels(source, source.position, visible_positions)

            changed_positions: List[WorldPosition] = []
            all_positions = set(old_affected) | set(new_affected)
            for pos in all_positions:
                old_level = old_affected.get(pos)
                new_level = new_affected.get(pos)
                if old_level == new_level:
                    tile = self._tiles.get(pos)
                    if (
                        tile is not None
                        and new_level is not None
                        and tile._add_illumination(source.uuid, new_level)
                    ):
                        changed_positions.append(pos)
                    continue

                tile = self._tiles.get(pos)
                if tile is None:
                    continue

                if old_level is not None and new_level is None:
                    if tile._remove_light_modifier(source.uuid):
                        changed_positions.append(pos)
                elif new_level is not None:
                    if tile._add_illumination(source.uuid, new_level):
                        changed_positions.append(pos)

            source_changed = (old_affected != new_affected
                or source.base_height_steps != self._light_height(source))
            self._set_light_footprint(source, new_affected)
            if source_changed:
                self._revise_light_source(source)
            all_changed.update(changed_positions)
            if source_changed:
                moved_lit_areas.update(all_positions)
        # One cause, one light fact: every re-lit source settles together (plan §5.5).
        if publish:
            self._fire_light_batch_events(sorted(all_changed), parent_event=parent_event,
                source_positions=moved_lit_areas)
        elif all_changed:
            self._bump_spatial_revisions(frozenset({SpatialChannel.ILLUMINATION}), set(all_changed))
        return all_changed

    def is_blocking_propagation(
        self, x: int, y: int, z: int, *, observer_uuid: Optional[UUID] = None,
    ) -> bool:
        """Check if position blocks AoE propagation (physical barriers only).

        Propagation is independent from optical opacity.
        """
        tile = self._tiles.get((x, y, z))
        if tile is None or tile.blocks_propagation():
            return True
        observer = BaseBlock.get(observer_uuid) if observer_uuid is not None else None
        senses = observer.get_senses() if observer is not None else None
        for obj_uuid in self.get_center_objects_at((x, y, z)):
            if senses is not None and obj_uuid not in senses.objects:
                continue
            block = BaseBlock.get(obj_uuid)
            if block is not None and block.blocks_propagation():
                return True
        return False

    def compute_propagation_fov(self, origin: WorldPosition,
                                max_distance: Optional[float] = None) -> List[WorldPosition]:
        """`compute_propagation_fov_cells` as position tuples."""
        return world_positions_list(self.compute_propagation_fov_cells(origin, max_distance))

    def compute_propagation_fov_cells(self, origin: WorldPosition,
                                      max_distance: Optional[float] = None) -> np.ndarray:
        """`compute_propagation_fovs` for one (origin, max_distance)."""
        return self.compute_propagation_fovs(((origin, max_distance),))[0]

    def compute_propagation_fovs(self, requests: Sequence[Tuple[WorldPosition, Optional[float]]]) -> List[np.ndarray]:
        """Each request's reached support positions as a read-only (n, 3) int64 array.

        The one line rule (`_line_fovs`) on the propagation channel: slabs,
        physical bands, boundaries and propagation conditions block it, a cell
        with no ground support is solid ground in bands 0 and 1. Magical darkness
        does not block propagation. The reach is the map bounds within
        ``max_distance``. Each one is kept per (origin, max_distance); the ones
        not kept are solved together.
        """
        answers: Dict[Tuple[WorldPosition, Optional[float]], np.ndarray] = {}
        fresh: List[Tuple[WorldPosition, Optional[float]]] = []
        for key in dict.fromkeys(requests):
            cache_started = time.perf_counter()
            cached = self._propagation_fov_cache.get(key)
            if cached is not None:
                self._propagation_fov_cache.move_to_end(key)
                answers[key] = cached.cells
                record_action_timing("grid.compute_propagation_fov.cache_hit_ms", cache_started)
            else:
                fresh.append(key)
                record_action_timing("grid.compute_propagation_fov.cache_miss_ms", cache_started)
        solved = self._line_fovs([(origin, max_distance, sample_feet(origin[2]) / BAND_FEET)
                                  for origin, max_distance in fresh], WorldEdgeChannel.PROPAGATION)
        for (origin, max_distance), cells in zip(fresh, solved):
            answers[(origin, max_distance)] = cells
            self._propagation_fov_cache[(origin, max_distance)] = PropagationEntry(sight_read_box(origin, max_distance),
                                                                                   cells)
            self._propagation_fov_cache.move_to_end((origin, max_distance))
            if len(self._propagation_fov_cache) > FOV_CACHE_ORIGINS:
                self._propagation_fov_cache.popitem(last=False)
        return [answers[key] for key in requests]

    def has_overhead_slab(self, position: WorldPosition) -> bool:
        """Return whether a higher floor or roof support sits directly above this cell."""
        return any(
            tile.position[2] > position[2]
            for tile in self.supports_at(position[0], position[1])
        )

    def connected_propagation_positions(
        self,
        origin: WorldPosition,
        geometric: Set[WorldPosition],
        *,
        max_steps: Optional[int] = None,
    ) -> Set[WorldPosition]:
        """Spread within one footprint using the current objective topology.

        Adjacent footprints share the existing revision-invalidated edge and
        cell queries. A solid terminal cell is reached but cannot carry the
        effect onward; the origin itself may still emit from a solid cell.
        When ``max_steps`` is given, path length is capped with 10/14
        octagonal Dijkstra (diagonal steps require at least one open bridge),
        stopping effects from wrapping indefinitely around long walls.
        """
        if origin not in geometric or origin not in self._tiles:
            return set()
        if max_steps is None:
            remaining = {position for position in geometric if position in self._tiles}
            remaining.remove(origin)
            reached = {origin}
            pending = [origin]
            while pending:
                current = pending.pop()
                if current != origin and self._center_blocks_at(WorldEdgeChannel.PROPAGATION, current):
                    continue
                for direction, (dx, dy) in enumerate(CARDINAL_STEPS):
                    neighbor = (current[0] + dx, current[1] + dy, current[2])
                    if neighbor not in remaining:
                        continue
                    if not self._storey_edge_blocks(WorldEdgeChannel.PROPAGATION, current, direction):
                        remaining.remove(neighbor)
                        reached.add(neighbor)
                        pending.append(neighbor)
                connected = [destination for destination, connector in self._level_links(current)
                             if (connector is not None and connector.aperture is None)
                             or self._elevation_transition_allows(current, destination, MovementMode.WALKING)
                             and self.can_propagate_transition(current, destination)]
                for neighbor in connected:
                    if neighbor in remaining:
                        remaining.remove(neighbor)
                        reached.add(neighbor)
                        pending.append(neighbor)
            return reached
        if max_steps <= 0:
            return {origin}
        budget = max(max_steps * 10 + 4, (max_steps * 108 + 9) // 10)
        allowed = {position for position in geometric if position in self._tiles}
        best_cost: Dict[WorldPosition, int] = {origin: 0}
        heap: List[Tuple[int, WorldPosition]] = [(0, origin)]
        channel = WorldEdgeChannel.PROPAGATION
        while heap:
            cost, current = heapq.heappop(heap)
            if cost > best_cost[current]:
                continue
            if current != origin and self._center_blocks_at(channel, current):
                continue
            cx, cy, cz = current
            next_cardinal = cost + 10
            if next_cardinal <= budget:
                for direction, (dx, dy) in enumerate(CARDINAL_STEPS):
                    neighbor = (cx + dx, cy + dy, cz)
                    if neighbor not in allowed:
                        continue
                    prev = best_cost.get(neighbor)
                    if prev is not None and prev <= next_cardinal:
                        continue
                    if not self._storey_edge_blocks(channel, current, direction):
                        best_cost[neighbor] = next_cardinal
                        heapq.heappush(heap, (next_cardinal, neighbor))
                for destination, connector in self._level_links(current):
                    if destination not in allowed:
                        continue
                    prev = best_cost.get(destination)
                    if prev is not None and prev <= next_cardinal:
                        continue
                    if (
                        (connector is not None and connector.aperture is None)
                        or self._elevation_transition_allows(current, destination, MovementMode.WALKING)
                        and self.can_propagate_transition(current, destination)
                    ):
                        best_cost[destination] = next_cardinal
                        heapq.heappush(heap, (next_cardinal, destination))
            next_diag = cost + 14
            if next_diag <= budget:
                for dx, dy, dir_x, dir_y in _DIAGONAL_PROPAGATION_BRIDGES:
                    neighbor = (cx + dx, cy + dy, cz)
                    if neighbor not in allowed:
                        continue
                    prev = best_cost.get(neighbor)
                    if prev is not None and prev <= next_diag:
                        continue
                    bx = (cx + dx, cy, cz)
                    open_x = (
                        bx in self._tiles
                        and not self._storey_edge_blocks(channel, current, dir_x)
                        and not self._center_blocks_at(channel, bx)
                        and not self._storey_edge_blocks(channel, bx, dir_y)
                    )
                    if not open_x:
                        by = (cx, cy + dy, cz)
                        open_y = (
                            by in self._tiles
                            and not self._storey_edge_blocks(channel, current, dir_y)
                            and not self._center_blocks_at(channel, by)
                            and not self._storey_edge_blocks(channel, by, dir_x)
                        )
                        if not open_y:
                            continue
                    best_cost[neighbor] = next_diag
                    heapq.heappush(heap, (next_diag, neighbor))
        return set(best_cost)

    def clear(self) -> None:
        """Clear all tiles, entity positions, object positions, cell grids, and light sources."""
        if any(tile.get_entity_uuids() for tile in self._tiles.values()):
            raise ValueError("cannot clear GridMap while entities are deployed")
        if self._spatial_conditions:
            raise ValueError(
                "cannot clear GridMap while spatial conditions are active"
            )
        registered_objects = tuple(self._object_placements.items())
        for object_uuid, placement in registered_objects:
            obj = BaseBlock.get(object_uuid)
            if obj is not None:
                obj.on_grid_object_removed(
                    placement.position,
                    clear_location=True,
                )
        for tile in tuple(self._tiles.values()):
            BaseBlock.unregister(tile.uuid)
        self._tiles.clear()
        self._tiles_by_uuid.clear()
        self._support_columns.clear()
        self._object_placements.clear()
        self._boundary_placements_by_position.clear()
        self._objects_by_declared_source.clear()
        self._declared_source_by_object.clear()
        self._next_object_placement_order = 0
        self._spatial_conditions.clear()
        self._dynamic_boundary_conditions.clear()
        self._deferred_boundary_sync_depth = 0
        self._deferred_boundary_positions.clear()
        self._residue_fields.clear()
        self._local_crossing_owners.clear()
        self._spatial_condition_positions.clear()
        self._spatial_condition_layers.clear()
        self._connectors_by_uuid.clear()
        self._connector_uuid_by_authored_id.clear()
        self._connector_uuids_by_endpoint.clear()
        self._optical_candidate_cells.clear()
        self._boundary_candidate_cells.clear()
        self._boundary_surface_uuids.clear()
        self._open_air_surface_uuids.clear()
        self._cell_diagonals.clear()
        self._surface_bands.clear()
        self._surface_bands_revision = -1
        self._contact_candidate_cells.clear()
        self._dirty_support_chunks.clear()
        self._bulk_load_depth = 0
        self._bulk_loading = False
        self._light_sources.clear()
        self._light_source_revisions.clear()
        self._block_light_suppressions.clear()
        self._regions = ()
        self._regions_by_id.clear()
        self._areas_by_cell.clear()
        self._atmosphere = None
        self._roof_shells.clear()
        self._cell_exists: Dict[int, CellLayer] = {}
        self._cell_light: Dict[int, CellLayer] = {}
        self._cell_light_slots: Dict[int, CellLayer] = {}
        self._light_slot_of.clear()
        self._obscurement_layers.clear()
        self._obscurement_active.clear()
        self._cell_obscurement: Dict[int, CellLayer] = {}
        self._cell_clear: Dict[int, CellLayer] = {}
        for channel in TRANSIT_CHANNELS:
            self._transit[channel].clear()
        self._bump_sight_grids()
        self._bump_light_grid()
        self._condition_footprints.clear()
        self._condition_footprint_cells.clear()
        self._pending_events.clear()
        self._pending_committed_events.clear()
        self._pending_light_positions.clear()
        self._pending_light_sources.clear()
        self._pending_light_parent = None
        self._bounds_dirty = True
        # Revisions stay monotonic: a rebuilt world never repeats a value the
        # previous world used.
        self._optical_revision += 1
        self._movement_revision += 1
        self._occupancy_revision += 1
        self._connector_revision += 1
        self._light_revision += 1
        self._propagation_revision += 1
        # The world itself is gone: every cached query goes with it.
        self._path_cache.clear()
        self._fov_cache.clear()
        self._propagation_fov_cache.clear()
        self._line_stores.clear()
        self._line_dirty.clear()

    def get_all_tiles(self) -> Dict[WorldPosition, Tile]:
        """Get all tiles (for serialization/debugging)."""
        return self._tiles.copy()

    def get_tiles_with_conditions(self) -> List[Tile]:
        """Get tiles with active conditions (for environment step)."""
        return [
            tile
            for tile in self._tiles.values()
            if tile.get_conditions()
        ]

    def tile_count(self) -> int:
        """Get number of tiles."""
        return len(self._tiles)

def get_map() -> GridMap:
    """Get the global GridMap instance."""
    return GridMap.get_instance()


def reset_map() -> None:
    """Reset the global GridMap (for testing)."""
    GridMap.reset()
