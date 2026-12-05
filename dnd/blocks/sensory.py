"""Authoritative observer-local perception and navigation state.

Perception is data (plan §6b, PV1a): one settlement path recomputes each selected
observer's view with the array rule of `dnd.core.view` over the map's objective
cell grids, then publishes its cells as arrays and emits the difference of its
masks. Python runs per observer, per target on hit cells, per hazard owner and per
spatial condition; never per visible cell.
"""

from typing import AbstractSet, Any, Callable, Dict, FrozenSet, Iterable, List, Mapping, Optional, Self, Sequence, Set, Tuple
from uuid import UUID, uuid4
from pydantic import Field, InstanceOf, PrivateAttr

import math
from dataclasses import dataclass

import numpy as np
import time

from dnd.core.effect_types import ObservedChangeRef, ObservedField
from dnd.action_timing import action_timing_enabled, record_action_count, record_action_timing
from dnd.core.base_object import BaseObject
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import ConditionApplicationEvent, ConditionRemovalEvent
from dnd.core.base_tiles import Tile
from dnd.core.gridmap import CellBox, ConcealmentHolder, GridMap, SpatialConditionOwner, get_map
from dnd.core.concealment_types import NOTICED_ON_OBJECTS, Concealment, knower_key, knows, notices, with_knowers
from dnd.core.navigation import NO_CELLS_LAYER, NO_ROUTES, NO_SIDES_LAYER, Routes, has_route
from dnd.core.presentation_geometry import SpherePresentationGeometry
from dnd.core.values import ModifiableValue
from dnd.core.view import (FRAME_DISTANCE_FEET, MAGICAL_DARKNESS_BIT, NO_CELLS, NO_POSITIONS, OFF, PLAIN, R,
    SIDE, SPECIAL, SURVIVORS, Box, CellLayer, OpticalView, PerceivedCells, Position, RouteRows, RouteSight,
    boxes_intersect, embed, frame_box, frame_index, frame_of, frame_rows, layer_value, layer_window, lit_view,
    CENTER, RouteLines, range_bits, relit_view, route_sight, rows_positions, sense_radius_cells, union_box,
    window_of, lit_rows, UNSEEN)
from dnd.core.layered_sight import BAND_FEET, frame_routes, keep_frame_routes, sample_feet, step_bands
from dnd.core.events import (
    Event, EventType, EventPhase, SpatialChangeEvent,
    SpatialEffectChangeEvent, DeathEvent, EventQueue, OpenGroup, SensoryUpdateEvent,
    SensoryUpdateReason, SensesUpdateHint, TraversalConnectorChangeEvent,
)
from dnd.core.cells import pack_layers, pack_mask, pack_values
from dnd.core.planes import cell_visible, split_planes, world_positions_list
from dnd.types.position import WorldPosition
from dnd.core.elevation import support_distance_feet, support_reach_squared
from dnd.core.sensory_fold import sense_modes_key
from dnd.types.cells import (EMPTY_CELLS, EMPTY_VALUES, CellMask, CellValues, no_cells,
    PlaneMask, PlaneMasks, PlaneValues, ValuePlanes)
from dnd.types.event_facts import SpatialChangeType
from dnd.types.senses import (
    PerceivedContact, PerceivedLightSource, PerceivedSpatialEffect, SenseMode, SenseModesKey, SensesType, SightProbe,
    VolumeSurfaceSight, SensesSnapshot as SensesSnapshot,
)
from dnd.types.spatial_effects import SpatialEffectAnchorKind, SpatialEffectChangeOperation
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel


# Contact sense masks: one bit per SensesType, in enum order.
SENSE_BITS = {sense: 1 << index for index, sense in enumerate(SensesType)}
BLINDSIGHT_BIT, TREMORSENSE_BIT = SENSE_BITS[SensesType.BLINDSIGHT], SENSE_BITS[SensesType.TREMORSENSE]
# The special-sense tuple of a mask in the two native orders: by value (one contact) and in enum
# order (the merge of a multi-cell object's contacts).
SENSES_BY_VALUE = tuple(tuple(sorted((sense for sense, bit in SENSE_BITS.items() if mask & bit), key=lambda s: s.value))
                        for mask in range(256))
SENSES_BY_ENUM = tuple(tuple(sense for sense in SensesType if mask & SENSE_BITS[sense])
                       for mask in range(256))
# The contact sense bits an optical eligibility establishes (its special visual senses).
ELIGIBLE_SENSE_BITS = np.array([sum(SENSE_BITS[sense] for sense, bit in (
    (SensesType.DARKVISION, 2), (SensesType.DEVILS_SIGHT, 4), (SensesType.TRUESIGHT, 8)) if eligibility & bit)
    for eligibility in range(16)], dtype=np.uint8)
NONVISUAL_SENSES = ((SensesType.BLINDSIGHT, BLINDSIGHT_BIT), (SensesType.TREMORSENSE, TREMORSENSE_BIT))
# Every creature feels what it can touch, within 5 ft, in any light: those squares are known and a creature there is
# felt, unseen (attacks on it have disadvantage). Touch does not pierce invisibility; Hide still applies. Its bit sits
# outside the named senses (the sense tables cover every uint8 mask): a contact felt by touch names no special sense.
TOUCH_BIT = 1 << 7
assert TOUCH_BIT not in SENSE_BITS.values() and TOUCH_BIT > max(SENSE_BITS.values())
TOUCH_RADIUS_CELLS = 1
UNTOUCHED = np.uint8(0xFF & ~TOUCH_BIT)
DELTAS = {CardinalDirection.NORTH: (0, 1), CardinalDirection.SOUTH: (0, -1),
          CardinalDirection.EAST: (1, 0), CardinalDirection.WEST: (-1, 0)}
OPPOSITE = {CardinalDirection.NORTH: CardinalDirection.SOUTH, CardinalDirection.SOUTH: CardinalDirection.NORTH,
            CardinalDirection.EAST: CardinalDirection.WEST, CardinalDirection.WEST: CardinalDirection.EAST}
CHANNELS = (WorldEdgeChannel.OPTICAL, WorldEdgeChannel.PROPAGATION)
# The values one settlement shares between its observers: an immutable contact, emitter
# descriptor or change reference with the same inputs is built once (discarded after the settlement).
SharedValues = Dict[Tuple[Any, ...], Any]



def _empty_seen() -> CellLayer:
    return CellLayer(0, 0, np.zeros((0, 0), dtype=bool))


class Senses(BaseBlock):
    """One observer's published perception (cells as arrays, contacts) and its navigation facts."""

    visual_access: ModifiableValue = Field(
        default_factory=lambda: ModifiableValue(
            source_entity_uuid=UUID(int=0),
            base=1,
            name="Visual Access",
        ),
        description="Neutral 1/0 gate for whether visual perception is available.",
    )
    entities: Dict[UUID, PerceivedContact] = Field(default_factory=dict, description="Perceived entity contacts by UUID.")
    objects: Dict[UUID, PerceivedContact] = Field(default_factory=dict, description="Perceived object contacts by UUID.")
    cells: Dict[int, InstanceOf[PerceivedCells]] = Field(
        default_factory=dict, exclude=True,
        description="Visible cells, their effective light, eligibility and known hazards, over the window.",
    )
    seen: Dict[int, InstanceOf[CellLayer]] = Field(default_factory=dict, exclude=True,
                                        description="Cells this observer has previously seen, in map coordinates.")
    known_connectors: FrozenSet[Tuple[UUID, int]] = Field(default_factory=frozenset, exclude=True,
        description="Connector UUID/revision observed with both endpoints and any frame visible together.")
    spatial_effects: Dict[UUID, PerceivedSpatialEffect] = Field(
        default_factory=dict, description="Discovered fixture cells and their last observed state.",
    )
    light_sources: Dict[UUID, PerceivedLightSource] = Field(default_factory=dict)
    light_source_removals: Dict[UUID, int] = Field(default_factory=dict)
    walkable: Dict[int, InstanceOf[CellLayer]] = Field(default_factory=dict, exclude=True,
                                            description="Walkable visible cells (bool layer over the window).")
    paths: InstanceOf[Routes] = Field(default=NO_ROUTES, exclude=True,
                                      description="Known subjective routes: destinations, costs and paths.")
    safe_paths: InstanceOf[Routes] = Field(default=NO_ROUTES, exclude=True,
                                           description="Known routes that avoid perceptible hazardous tiles.")
    sense_modes: List[SenseMode] = Field(default_factory=list, description="Special sense modes with ranges.")
    sense_mode_sources: Dict[UUID, SenseMode] = Field(
        default_factory=dict,
        description="Source-owned structural special senses keyed by grant UUID.",
    )
    collision_blocked: Dict[int, InstanceOf[CellLayer]] = Field(
        default_factory=dict, exclude=True,
        description="Cells discovered blocked by imperceivable entities or objects during movement (bool layer).",
    )
    directional_collision_blocked: Dict[int, InstanceOf[CellLayer]] = Field(
        default_factory=dict, exclude=True,
        description="Tile sides discovered blocked by imperceivable blockers during movement (side_bit per cell).",
    )
    _paths_dirty: bool = PrivateAttr(default=False)
    _last_passive_perception: int = PrivateAttr(default=0)
    # Read before the first snapshot only by an initial publication, whose sense modes are sent regardless.
    _last_sense_modes_key: SenseModesKey = PrivateAttr(default=())
    _last_visual_access: int = PrivateAttr(default=1)
    _perception_max_distance: int = PrivateAttr(default=20)
    _path_revision: int = PrivateAttr(default=0)
    _path_max_distance: Optional[int] = PrivateAttr(default=None)

    def value_fields(self) -> tuple[ModifiableValue, ...]:
        """This block's values: its value fields, in declaration order."""
        return (self.visual_access,)

    @property
    def path_revision(self) -> int:
        """Return the revision of the observer's materialized path facts."""
        return self._path_revision

    @property
    def path_max_distance(self) -> Optional[int]:
        """Return the maximum movement-cost distance covered by cached paths."""
        return self._path_max_distance

    def has_clean_paths_for_distance(self, max_distance: int) -> bool:
        """Return whether cached paths are clean and cover the requested radius."""
        return (
            not self._paths_dirty
            and self._path_max_distance is not None
            and self._path_max_distance >= max_distance
        )

    def compute_sense_modes_key(self) -> SenseModesKey:
        """The current sense modes as one comparable value, for change detection (`sense_modes_key`)."""
        return sense_modes_key(self.get_sense_modes())

    def snapshot_perception(self, passive_perception: int) -> None:
        """Store current perception state for change detection."""
        self._last_passive_perception = passive_perception
        self._last_sense_modes_key = self.compute_sense_modes_key()
        self._last_visual_access = self.visual_access.normalized_score

    def has_sense(self, sense_type: SensesType) -> bool:
        """Check if entity has a sense type (any range)."""
        return any(
            sm.sense_type == sense_type for sm in self.get_sense_modes()
        )

    def has_sense_in_range(self, sense_type: SensesType, distance_feet: int) -> bool:
        """Check if a sense type covers a specific distance."""
        for sm in self.get_sense_modes():
            if sm.sense_type == sense_type:
                return sm.range_feet == 0 or distance_feet <= sm.range_feet
        return False

    def get_effective_light_levels(self, observer_uuid: UUID) -> Dict[str, int]:
        """Return subjective light for every cell currently visible to an observer.

        Args:
            observer_uuid: Entity whose special senses resolve the light levels.

        Returns:
            Mapping keyed as ``"x,y"`` with integer ``LightLevel`` values.
        """
        del observer_uuid
        result = {}
        for z, cells in self.cells.items():
            xs, ys = np.nonzero(cells.visible.values)
            levels = cells.light.values[xs, ys].tolist()
            result.update({f"{x},{y},{z}": level for x, y, level in zip((xs + cells.visible.x0).tolist(),
                (ys + cells.visible.y0).tolist(), levels)})
        return result

    def get_sense_range(self, sense_type: SensesType) -> int:
        """Returns range in feet. -1 = not present, 0 = unlimited."""
        for sm in self.get_sense_modes():
            if sm.sense_type == sense_type:
                return sm.range_feet
        return -1

    def get_sense_modes(self) -> List[SenseMode]:
        """Return this block's sense modes. Override of BaseBlock.get_sense_modes()."""
        ranges: Dict[SensesType, int] = {}
        for mode in (*self.sense_modes, *self.sense_mode_sources.values()):
            if mode.contribution_owner_uuid is not None:
                owner = BaseObject.get_contribution_owner(mode.contribution_owner_uuid)
                if owner is None or not owner.contributions_active():
                    continue
            current = ranges.get(mode.sense_type)
            if current is None:
                ranges[mode.sense_type] = mode.range_feet
            elif current == 0 or mode.range_feet == 0:
                ranges[mode.sense_type] = 0
            else:
                ranges[mode.sense_type] = max(current, mode.range_feet)
        return [
            SenseMode(sense_type=sense_type, range_feet=range_feet)
            for sense_type, range_feet in sorted(
                ranges.items(),
                key=lambda row: row[0].value,
            )
        ]

    def add_sense_mode_source(
        self,
        source_id: UUID,
        mode: SenseMode,
    ) -> None:
        """Install one source-owned special sense contribution."""
        existing = self.sense_mode_sources.get(source_id)
        if existing is not None and existing != mode:
            raise ValueError(
                f"sense source {source_id} already owns a different mode",
            )
        self.sense_mode_sources[source_id] = mode

    def remove_sense_mode_source(self, source_id: UUID) -> bool:
        """Remove exactly one source-owned special sense contribution."""
        return self.sense_mode_sources.pop(source_id, None) is not None

    def get_distance(self, position: WorldPosition) -> int:
        """Return the decided support distance in five-foot cells."""
        return support_distance_feet(self.position, position) // 5

    def get_feet_distance(self, position: WorldPosition) -> int:
        """Return the greater of planar and vertical support distance in feet."""
        return support_distance_feet(self.position, position)

    def replace_navigation(
        self,
        walkable: Dict[int, CellLayer],
        paths: Routes,
        safe_paths: Routes,
        path_max_distance: Optional[int] = None,
    ) -> None:
        """Replace navigation facts without mutating perception-owned state."""
        self.walkable = walkable
        self.paths = paths
        self.safe_paths = safe_paths
        self._path_max_distance = path_max_distance
        self._paths_dirty = False
        self._path_revision += 1

    def get_threathened_positions(self, *, close_pressure: bool = False,
                                 knowledge_observer_uuid: Optional[UUID] = None,
                                 candidate_positions: Optional[Iterable[WorldPosition]] = None) -> List[WorldPosition]:
        """Current main-hand reach through structural providers, without cost gates.

        Close-range pressure is capped at five feet independently of OA reach.
        Creature occupancy and floor navigation costs do not block weapon contact.
        Supplied candidates restrict the query while retaining native visibility.
        """
        actor = BaseBlock.get(self.source_entity_uuid)
        if actor is None:
            return []
        access, reach = actor.get_melee_threat_access()
        if close_pressure:
            reach = min(reach, 5)
        if reach <= 0:
            return []
        grid = get_map()
        if candidate_positions is None:
            # Only cells within the reach square can be within reach (feet = floor(euclid) * 5).
            cells = reach // 5
            x, y, z = self.position
            candidate_positions = [(x + dx, y + dy, level) for level in self.cells if abs(level - z) <= cells
                                   for dx in range(-cells, cells + 1) for dy in range(-cells, cells + 1)]
        return [position for position in candidate_positions
                if cell_visible(self.cells, position) and position != self.position
                and self.get_feet_distance(position) <= reach
                and grid.can_reach_between(self.position, position, access, self.source_entity_uuid,
                    subjective=knowledge_observer_uuid is not None,
                    knowledge_observer_uuid=knowledge_observer_uuid)]

    @classmethod
    def create(
        cls,
        source_entity_uuid: UUID,
        name: str = "Senses",
        source_entity_name: Optional[str] = None,
        target_entity_uuid: Optional[UUID] = None,
        target_entity_name: Optional[str] = None,
        position: WorldPosition = (0, 0, 0),
    ) -> Self:
        """Create a senses block for one owning entity."""
        return cls(source_entity_uuid=source_entity_uuid, name=name, source_entity_name=source_entity_name, target_entity_uuid=target_entity_uuid, target_entity_name=target_entity_name, position=position)


def _sorted_contacts(
    values: Dict[UUID, PerceivedContact],
) -> Dict[UUID, PerceivedContact]:
    """Return contacts in deterministic UUID order."""
    return {uuid: values[uuid] for uuid in sorted(values, key=str)}


@dataclass(frozen=True)
class PublishedSenses:
    """One observer's published perception at one moment: what a sensory event diffs.

    Cells, seen cells, contacts and emitters are replaced whole by each recompute
    (an unchanged one keeps its object), never mutated, so they are held by
    reference; the fixture and removal mappings, mutated in place, are detached.
    """

    position: WorldPosition
    cells: Dict[int, PerceivedCells]
    seen: Dict[int, CellLayer]
    entities: Dict[UUID, PerceivedContact]
    objects: Dict[UUID, PerceivedContact]
    spatial_effects: Dict[UUID, PerceivedSpatialEffect]
    light_sources: Dict[UUID, PerceivedLightSource]
    light_source_removals: Dict[UUID, int]
    paths_dirty: bool
    passive_perception: int
    sense_modes_key: SenseModesKey
    sense_modes: Tuple[SenseMode, ...]
    visual_access: int


def published_senses(senses: Senses) -> PublishedSenses:
    """Capture what an observer has published, for a later sensory delta."""
    return PublishedSenses(
        position=senses.position, cells=senses.cells, seen=senses.seen,
        entities=senses.entities, objects=senses.objects,
        spatial_effects=dict(senses.spatial_effects), light_sources=senses.light_sources,
        light_source_removals=dict(senses.light_source_removals), paths_dirty=senses._paths_dirty,
        passive_perception=senses._last_passive_perception, sense_modes_key=senses._last_sense_modes_key,
        sense_modes=tuple(senses.get_sense_modes()),  # fresh values each call; an event copies them
        visual_access=senses._last_visual_access,
    )


def capture_senses_snapshot(senses: Senses) -> SensesSnapshot:
    """The observer's published perception as a `SensesSnapshot` of packed cell sets."""
    visible, light, hazard = [], [], []
    for z, cells in sorted(senses.cells.items()):
        mask, (levels, danger) = pack_layers(cells.visible.x0, cells.visible.y0, cells.visible.values.astype(bool),
            embed(cells.light, cells.visible.box, np.dtype(np.uint8)), embed(cells.hazard, cells.visible.box, np.dtype(np.uint8)))
        if not no_cells(mask):
            visible.append(PlaneMask(z, mask))
            light.append(PlaneValues(z, levels))
            hazard.append(PlaneValues(z, danger))
    seen = tuple(PlaneMask(z, mask) for z, layer in sorted(senses.seen.items())
        if not no_cells(mask := pack_mask(layer.x0, layer.y0, layer.values.astype(bool))))
    return SensesSnapshot(
        position=senses.position,
        visible=tuple(visible),
        seen=seen,
        entities=dict(senses.entities),
        objects=dict(senses.objects),
        effective_light_levels=tuple(light),
        hazardous_cells=tuple(hazard),
        spatial_effects=dict(senses.spatial_effects),
        light_sources=dict(senses.light_sources),
        light_source_removals=dict(senses.light_source_removals),
        paths_dirty=senses._paths_dirty,
        passive_perception=senses._last_passive_perception,
        sense_modes_key=senses._last_sense_modes_key,
        sense_modes=tuple(mode.model_copy(deep=True) for mode in senses.get_sense_modes()),
        visual_access=senses._last_visual_access,
    )


@dataclass(frozen=True)
class PlaneCellChange:
    """One observer's published-cell change: the packed cells its sensory event carries (an initial
    observer's against no cells) and whether its visible, seen and hazard cells differ from before."""

    visible_added: CellMask
    visible_removed: CellMask
    seen_added: CellMask
    light_changed: CellValues        # the after light where a cell was added or its light changed
    hazards_changed: CellValues      # the after hazard where a cell was added or its hazard changed
    visible_differs: bool
    seen_differs: bool
    hazard_differs: bool


NO_PLANE_CHANGE = PlaneCellChange(EMPTY_CELLS, EMPTY_CELLS, EMPTY_CELLS, EMPTY_VALUES, EMPTY_VALUES, False, False, False)
# One observer's settlement as emission reads it (`SpatialSensesSystem._settle`): its published perception before,
# the prior values of the fixtures it re-observed, the box its published cells changed in (None: anywhere), and
# the hidden things it noticed.
ObserverSettled = Tuple[PublishedSenses, Dict[UUID, Optional[PerceivedSpatialEffect]], Optional[Box], FrozenSet[UUID]]


def _clipped(box: Box, within: Optional[Box]) -> Optional[Box]:
    """A box cut to another one (None: not cut); None when nothing is left."""
    if within is None:
        return box
    cut = (max(box[0], within[0]), max(box[1], within[1]), min(box[2], within[2]), min(box[3], within[3]))
    return cut if cut[0] <= cut[2] and cut[1] <= cut[3] else None


def _comparison_window(layer: CellLayer, box: Box, dtype: np.dtype) -> np.ndarray:
    """Read-only comparison window; avoid padding/copying when the layer covers it."""
    x0, y0 = box[0] - layer.x0, box[1] - layer.y0
    x1, y1 = box[2] - layer.x0 + 1, box[3] - layer.y0 + 1
    if x0 >= 0 and y0 >= 0 and x1 <= layer.values.shape[0] and y1 <= layer.values.shape[1]:
        return layer.values[x0:x1, y0:y1].astype(dtype, copy=False)
    return embed(layer, box, dtype)


def _plane_cell_change(before_cells: PerceivedCells, after_cells: PerceivedCells,
                       before_seen: CellLayer, after_seen: CellLayer, initial: bool,
                 within: Optional[Box] = None) -> PlaneCellChange:
    """Visible cells added and removed, seen cells added, and changed light / hazard after-values,
    with whether the visible, seen and hazard cells differ at all.

    Each is one mask difference over the union of the two windows, cut to `within` when the
    settlement states that the cells and seen cells differ nowhere outside it, so the cost follows
    that box; published cells that did not change are the same object. Each is packed straight
    from the arrays (packing trims to the set cells, so a cut box packs the same sets). An initial
    observer's delta is against no cells; its flags compare with what it held before.
    """
    if not initial and before_cells is after_cells and before_seen is after_seen:
        return NO_PLANE_CHANGE
    if initial:
        within = None
    seen_added, seen_differs = EMPTY_CELLS, False
    if initial or before_seen is not after_seen:
        if not before_seen.values.size or not after_seen.values.size:
            seen_differs = bool(before_seen.values.any() or after_seen.values.any())
            seen_added = pack_mask(after_seen.x0, after_seen.y0, after_seen.values)
        elif (seen_box := _clipped(union_box(before_seen.box, after_seen.box), within)) is not None:
            seen_before = _comparison_window(before_seen, seen_box, np.dtype(bool))
            seen_after = _comparison_window(after_seen, seen_box, np.dtype(bool))
            # The seen cells only grow (each recompute ORs its visible cells in).
            seen_added = pack_mask(seen_box[0], seen_box[1], seen_after if initial else seen_after & ~seen_before)
            seen_differs = bool((seen_after != seen_before).any())
    b, a = before_cells, after_cells
    if not a.visible.values.size and not b.visible.values.size:
        return PlaneCellChange(EMPTY_CELLS, EMPTY_CELLS, seen_added, EMPTY_VALUES, EMPTY_VALUES, False, seen_differs, False)
    if not initial and b.visible is a.visible:
        # Unchanged visibility needs no added/removed masks. Moving light and
        # fields can change either value layer without changing a single visible
        # cell; compare only those layers, inside the settlement's changed box.
        if b.light is a.light and b.hazard is a.hazard:
            return PlaneCellChange(EMPTY_CELLS, EMPTY_CELLS, seen_added, EMPTY_VALUES, EMPTY_VALUES, False, seen_differs,
                              False)
        box = _clipped(a.visible.box, within)
        if box is None:
            return PlaneCellChange(EMPTY_CELLS, EMPTY_CELLS, seen_added, EMPTY_VALUES, EMPTY_VALUES,
                                   False, seen_differs, False)
        visible = _comparison_window(a.visible, box, np.dtype(bool))
        light_values, hazard_values, hazard_differs = EMPTY_VALUES, EMPTY_VALUES, False
        if b.light is not a.light:
            light = _comparison_window(a.light, box, np.dtype(np.uint8))
            moved = _comparison_window(b.light, box, np.dtype(np.uint8)) != light
            light_values = pack_values(box[0], box[1], visible & moved, light)
        if b.hazard is not a.hazard:
            hazard = _comparison_window(a.hazard, box, np.dtype(bool))
            moved = _comparison_window(b.hazard, box, np.dtype(bool)) != hazard
            hazard_values = pack_values(box[0], box[1], visible & moved, hazard)
            hazard_differs = bool(moved.any())
        return PlaneCellChange(EMPTY_CELLS, EMPTY_CELLS, seen_added, light_values,
                              hazard_values, False, seen_differs, hazard_differs)
    union = (a.visible.box if not b.visible.values.size else b.visible.box if not a.visible.values.size
             else union_box(b.visible.box, a.visible.box))
    box = _clipped(union, within)
    if box is None:
        return PlaneCellChange(EMPTY_CELLS, EMPTY_CELLS, seen_added, EMPTY_VALUES, EMPTY_VALUES, False, seen_differs, False)
    after_visible = _comparison_window(a.visible, box, np.dtype(bool))
    after_light = _comparison_window(a.light, box, np.dtype(np.uint8))
    after_hazard = _comparison_window(a.hazard, box, np.dtype(bool))
    before_visible = _comparison_window(b.visible, box, np.dtype(bool))
    hazard_moved = _comparison_window(b.hazard, box, np.dtype(bool)) != after_hazard
    visible_differs = bool((before_visible != after_visible).any())
    if initial:
        added_mask, (light_values, hazard_values) = pack_layers(box[0], box[1], after_visible,
            after_light, after_hazard)
        return PlaneCellChange(added_mask, EMPTY_CELLS, seen_added, light_values, hazard_values,
            visible_differs, seen_differs, bool(hazard_moved.any()))
    else:
        added, removed = after_visible & ~before_visible, before_visible & ~after_visible
        light_changed = after_visible & (~before_visible | (_comparison_window(b.light, box, np.dtype(np.uint8)) != after_light))
        hazard_changed = after_visible & (~before_visible | hazard_moved)
    return PlaneCellChange(pack_mask(box[0], box[1], added), pack_mask(box[0], box[1], removed), seen_added,
                      pack_values(box[0], box[1], light_changed, after_light),
                      pack_values(box[0], box[1], hazard_changed, after_hazard),
                      visible_differs, seen_differs, bool(hazard_moved.any()))


@dataclass(frozen=True)
class CellChange:
    visible_added: PlaneMasks
    visible_removed: PlaneMasks
    seen_added: PlaneMasks
    light_changed: ValuePlanes
    hazards_changed: ValuePlanes
    visible_differs: bool
    seen_differs: bool
    hazard_differs: bool


NO_CELL_CHANGE = CellChange((), (), (), (), (), False, False, False)


def _cell_change(before: PublishedSenses, after: PublishedSenses, initial: bool,
                 within: Optional[Box] = None) -> CellChange:
    if not initial and before.cells is after.cells and before.seen is after.seen:
        return NO_CELL_CHANGE
    added, removed, seen, light, hazards = [], [], [], [], []
    visible_differs = seen_differs = hazard_differs = False
    for z in sorted(before.cells.keys() | after.cells.keys() | before.seen.keys() | after.seen.keys()):
        change = _plane_cell_change(before.cells.get(z, NO_CELLS), after.cells.get(z, NO_CELLS),
            before.seen.get(z, NO_CELLS_LAYER), after.seen.get(z, NO_CELLS_LAYER), initial, within)
        for result, mask in ((added, change.visible_added), (removed, change.visible_removed), (seen, change.seen_added)):
            if not no_cells(mask):
                result.append(PlaneMask(z, mask))
        if not no_cells(change.light_changed.cells):
            light.append(PlaneValues(z, change.light_changed))
        if not no_cells(change.hazards_changed.cells):
            hazards.append(PlaneValues(z, change.hazards_changed))
        visible_differs |= change.visible_differs
        seen_differs |= change.seen_differs
        hazard_differs |= change.hazard_differs
    return CellChange(tuple(added), tuple(removed), tuple(seen), tuple(light), tuple(hazards),
                      visible_differs, seen_differs, hazard_differs)


def _contact_delta(before: Dict[UUID, PerceivedContact], after: Dict[UUID, PerceivedContact], initial: bool,
                   touched: Optional[FrozenSet[UUID]] = None) -> Tuple[Dict[UUID, PerceivedContact], Set[UUID]]:
    """Changed and removed contacts; an unchanged mapping is the same object, an unchanged contact too.
    With `touched`, only those targets can differ (the recompute's own row difference)."""
    if initial:
        return dict(after), set()
    if before is after:
        return {}, set()
    if touched is not None:
        return ({uuid: contact for uuid in touched if (contact := after.get(uuid)) is not None
                 and (previous := before.get(uuid)) is not contact and previous != contact},
                {uuid for uuid in touched if uuid not in after and uuid in before})
    changed = {uuid: contact for uuid, contact in after.items()
               if (previous := before.get(uuid)) is not contact and previous != contact}
    return changed, set(before) - set(after)


def emit_sensory_update_delta(
    owner_uuid: UUID,
    cause_event: Optional[Event],
    before: PublishedSenses,
    after: PublishedSenses,
    reason: SensoryUpdateReason,
    *,
    register_event: bool = True,
    initial: bool = False,
    cells: CellChange,
    settlement: int,
    shared: Optional[SharedValues] = None,
    contact_deltas: Optional[Tuple[Tuple[Dict[UUID, PerceivedContact], Set[UUID]],
                                   Tuple[Dict[UUID, PerceivedContact], Set[UUID]]]] = None,
    concealed_noticed: FrozenSet[UUID] = frozenset(),
) -> Optional[SensoryUpdateEvent]:
    """Emit a completed sensory event for one observer transition.

    Args:
        owner_uuid: Entity UUID that owns the senses component.
        cause_event: Actual causal event, or None for an independent refresh.
        before: Published perception before the transition.
        after: Published perception after the transition.
        reason: Typed reason for the sensory transition.
        register_event: Whether to register the completed event immediately.
        initial: Publish the complete after-state without an unrecorded seed.
        cells: The cell change of this before and after (`_cell_change`), against no cells when initial.
        settlement: The settlement the transition belongs to (`SpatialSensesSystem._settlement`).
        shared: The settlement's shared values: equal change references are built once.
        contact_deltas: The entity and object contact deltas, when the caller computed them.

    Returns:
        The completed sensory event when the perception differs, otherwise None.
    """
    timing = action_timing_enabled()
    total_started = time.perf_counter() if timing else 0.0
    started = time.perf_counter() if timing else 0.0
    visible_added, visible_removed, seen_added = cells.visible_added, cells.visible_removed, cells.seen_added
    light_changed, hazards_changed = cells.light_changed, cells.hazards_changed

    if contact_deltas is None:
        contact_deltas = (_contact_delta(before.entities, after.entities, initial, None),
                          _contact_delta(before.objects, after.objects, initial, None))
    (entity_changed, entity_removed), (object_changed, object_removed) = contact_deltas
    effects_changed = {
        identity: value for identity, value in after.spatial_effects.items()
        if initial or before.spatial_effects.get(identity) != value
    }
    effects_removed = set() if initial else before.spatial_effects.keys() - after.spatial_effects.keys()

    sources_changed = ({} if not initial and before.light_sources is after.light_sources else
        {identity: value for identity, value in after.light_sources.items()
         if initial or before.light_sources.get(identity) is not value and before.light_sources.get(identity) != value})
    sources_removed = {identity: revision for identity, revision in after.light_source_removals.items()
        if not initial and before.light_source_removals.get(identity) != revision}
    passive_changed = initial or before.passive_perception != after.passive_perception
    sense_modes_changed = initial or before.sense_modes_key != after.sense_modes_key
    visual_access_changed = initial or before.visual_access != after.visual_access
    position_changed = initial or before.position != after.position
    perception_capability_changed = (
        reason in {SensoryUpdateReason.CONDITION, SensoryUpdateReason.LIFE_STATE}
        and (passive_changed or sense_modes_changed or visual_access_changed)
    )
    paths_refresh_needed = (
        (initial and after.paths_dirty)
        or ((not before.paths_dirty) and after.paths_dirty)
        or (perception_capability_changed and after.paths_dirty)
    )

    cells_changed = bool(visible_added or visible_removed or seen_added)
    light_moved, hazards_moved = bool(light_changed), bool(hazards_changed)
    has_delta = any((
        cells_changed,
        entity_changed,
        entity_removed,
        object_changed,
        object_removed,
        paths_refresh_needed,
        passive_changed,
        sense_modes_changed,
        visual_access_changed,
        position_changed,
        light_moved,
        hazards_moved,
        effects_changed,
        effects_removed,
        sources_changed,
        sources_removed,
        concealed_noticed,
    ))
    if not has_delta:
        if timing:
            record_action_timing("sensory_reducer.emit.delta_ms", started)
            record_action_timing("sensory_reducer.emit.total_ms", total_started)
        return None

    if timing:
        record_action_timing("sensory_reducer.emit.delta_ms", started)
    started = time.perf_counter() if timing else 0.0
    entity_changed, object_changed = _sorted_contacts(entity_changed), _sorted_contacts(object_changed)
    observed_changes: list[ObservedChangeRef] = []
    source_index = EventQueue.get_event_index(cause_event.uuid) if cause_event is not None else None
    if cause_event is not None and source_index is not None:
        fields: tuple[tuple[ObservedField, tuple[UUID, ...]], ...] = (
            ("position", (owner_uuid,) if position_changed else ()),
            ("visibility", (owner_uuid,) if cells_changed else ()),
            ("light", (owner_uuid,) if light_moved else ()),
            ("hazards", (owner_uuid,) if hazards_moved else ()),
            ("senses", (owner_uuid,) if passive_changed or sense_modes_changed or visual_access_changed else ()),
            ("paths", (owner_uuid,) if paths_refresh_needed else ()),
            ("entity_contact", (*entity_changed, *sorted(entity_removed, key=str))),
            ("object_contact", (*object_changed, *sorted(object_removed, key=str))),
            ("spatial_effect", (*effects_changed, *effects_removed)),
        )
        references = shared if shared is not None else {}
        for field, owners in fields:
            for identity in owners:
                key = ("observed", cause_event.uuid, source_index, field, identity)
                reference = references.get(key)
                if reference is None:
                    reference = references[key] = ObservedChangeRef(source_event_uuid=cause_event.uuid,
                        source_index=source_index, resolution_ref=cause_event.resolution_ref,
                        field=field, owner_uuid=identity)
                observed_changes.append(reference)
    sensory_event = SensoryUpdateEvent(
        source_entity_uuid=owner_uuid,
        target_entity_uuid=owner_uuid,
        observer_uuid=owner_uuid,
        observed_changes=tuple(observed_changes),
        initial=initial,
        observer_position=after.position,
        observer_position_changed=position_changed,
        effective_light_levels_changed=light_changed,
        light_sources_changed=sources_changed,
        light_sources_removed=sources_removed,
        hazardous_cells_changed=hazards_changed,
        spatial_effects_changed=effects_changed,
        spatial_effects_removed=effects_removed,
        concealed_noticed=concealed_noticed,
        cause_event_uuid=cause_event.uuid if cause_event is not None else None,
        update_reason=reason,
        settlement=settlement,
        parent_event=cause_event.uuid if cause_event is not None else None,
        parent_lineage=cause_event.lineage_uuid if cause_event is not None else None,
        phase=EventPhase.COMPLETION,
        use_register=False,
        visible_cells_added=visible_added,
        visible_cells_removed=visible_removed,
        seen_cells_added=seen_added,
        entity_contacts_changed=entity_changed,
        entity_contacts_removed=entity_removed,
        object_contacts_changed=object_changed,
        object_contacts_removed=object_removed,
        paths_dirty=paths_refresh_needed,
        passive_perception_changed=passive_changed,
        passive_perception=after.passive_perception if passive_changed else None,
        sense_modes_changed=sense_modes_changed,
        sense_modes=(
            [mode.model_copy(deep=True) for mode in after.sense_modes]
            if sense_modes_changed
            else None
        ),
        visual_access_changed=visual_access_changed,
        visual_access=after.visual_access if visual_access_changed else None,
    )
    if timing:
        record_action_timing("sensory_reducer.emit.construct_event_ms", started)

    started = time.perf_counter() if timing else 0.0
    if register_event:
        EventQueue.register(sensory_event)
    if timing:
        record_action_timing("sensory_reducer.emit.completion_ms", started)
        record_action_timing("sensory_reducer.emit.total_ms", total_started)
    return sensory_event


@dataclass(frozen=True)
class SightInputs:
    """What an observer's sight stage reads, besides light: while all of them hold, its route
    sight and felt cells are kept. The grids are compared by value over the window, the only
    cells a route, a frame lookup or a felt cell of this view reads."""

    scalars: Tuple                   # origin, perception reach, sense modes, ordinary sight, visual access,
                                     # optical and propagation revisions, window
    exists: np.ndarray               # Tile presence over the window
    obscurement: np.ndarray          # OBSCUREMENT_BITS over the reach on every level the lines read, then the window
    version: int                     # the settlement's grid version these were read at


def _same_sight_inputs(first: SightInputs, second: SightInputs) -> bool:
    return (first.scalars == second.scalars and np.array_equal(first.exists, second.exists)
            and np.array_equal(first.obscurement, second.obscurement))


@dataclass(frozen=True)
class LightSnapshot:
    """The objective light grid at one light-grid version: a read-only copy owned by the system,
    taken once per version (`SpatialSensesSystem._world`) and held by every field lit with it."""

    version: int                     # GridMap.light_grid_revision when taken
    layer: CellLayer                 # the resolved LightLevel values over the cell box, read-only


def _light_change(lit: LightSnapshot, current: LightSnapshot) -> np.ndarray:
    """The cells whose objective light differs between two snapshots of one map ((n, 2) positions,
    x-major). The cell grids only grow, so the earlier box lies inside the current one."""
    if lit is current:
        return NO_POSITIONS
    box = current.layer.box
    xs, ys = np.nonzero(embed(lit.layer, box, np.dtype(np.uint8)) != current.layer.values)
    return np.column_stack((xs + box[0], ys + box[1])).astype(np.int64)


@dataclass(frozen=True)
class ObserverField:
    """One observer's settled sight, owned by the system and keyed by observer uuid.

    A settlement re-runs a stage only when its inputs changed: the sight stage on
    `sight_inputs`, the light stage at the cells whose objective light changed since the
    snapshot it was lit with (`light`); contacts, hazards, fixtures and emitters read the
    published view every time. The routes are kept while their key (origin, radius, optical
    revision) holds; the window and contact rows describe the last published view.
    """

    origin: Position
    window: Box                      # the published window: the frame around origin within the map cells
    selection: Box                   # the cells whose change can reach this view (window and one halo)
    optical_key: Tuple[Position, int, int]
    routes: RouteRows
    felt_keys: Tuple[Tuple[Optional[SensesType], Tuple[Position, int, int, int]], ...]  # None: touch
    felt_rows: Tuple[np.ndarray, ...]
    sight_inputs: SightInputs
    sight: RouteSight
    light: LightSnapshot             # the objective light the optical view was lit with
    optical: OpticalView
    exists_frame: np.ndarray
    felt_frame: np.ndarray
    seen_frame: np.ndarray
    senses_frame: np.ndarray
    contact_rows: np.ndarray         # the published contacts as rows: kind, uuid halves, x, y, visual, senses
    contact_uuids: np.ndarray        # each contact row's target (object array of UUID)
    contact_maps: Tuple[Dict[UUID, PerceivedContact], Dict[UUID, PerceivedContact]]
    contact_changes: Optional[Tuple[FrozenSet[UUID], FrozenSet[UUID]]]  # entities, objects the last recompute touched
    table_version: Optional[int]     # the version of the target table the published contacts were resolved against
    passive: Optional[int]           # and the passive perception they were resolved with
    light_sources: Dict[UUID, PerceivedLightSource]
    light_values: Dict[UUID, Tuple]  # each published emitter's descriptor inputs
    light_inputs: Optional[Tuple]    # what the published emitters were derived from (reused while equal)
    volumes: Dict[UUID, FrozenSet[Position]]          # the seen volumes the published fixtures were observed with
    upper: Dict[UUID, Tuple[VolumeSurfaceSight, ...]]  # and their upper surfaces
    volume_grants: FrozenSet[Position]                 # the cells those volumes' lines tested (its grant row's)
    known_concealed: FrozenSet[UUID]                   # the hidden things in view it knew when last settled
    surface_reads: Mapping[int, Box]  # per surface-boundary target key, the box of columns its samples read


def _changed_light_rows(previous: Optional[ObserverField], inputs: SightInputs,
                        light_changes: Mapping[int, np.ndarray]) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """The fast-path decision: with the observer's sight inputs held, its sight rows whose objective
    light changed since its view was lit (sorted, maybe none) and their map cells ((n, 2)); None (the
    full path) when it has no settled view or any sight input changed.

    What happened objectively is read once per settlement: the cells whose light differs from each
    snapshot a settled view was lit with (`_light_change`, given as `light_changes`), the
    contact targets whose rows changed (`_table_changes`), the emitter rows that changed
    (`_light_table_diff`). What each observer has seen of it follows from its own view.

    Every input one observer's settlement reads, and how the fast path stands to it:

    - Read by both paths, every settlement: passive perception; the sight scope (position, perception
      reach, sense modes, visual access, ordinary sight); the settlement world (Tile presence, light,
      obscurement owners, hazard owners and cells, emitter rows, revisions); the target table and its
      facts; construction knowledge; the hazard rule (`is_hazardous_for`) of every owner reaching a
      visible cell; volume sight (obscurement owners, footprints, suppressions, the light at entrance
      cells); spatial conditions and their observations; the emitters' anchor disclosure.
    - Sight inputs, compared here: origin, max distance, sense modes, ordinary sight, visual access,
      optical and propagation revisions and the window (the scalars), and Tile presence and the
      combined obscurement over the window by value (`_same_sight_inputs`). They held, so the
      wall-FOV routes (keyed by origin, reach and optical revision), felt cells (keyed by origin,
      radius and propagation revision), exists frame and route sight are the published ones, as the
      full path keeps them.
    - Objective light: the full path reads it over the whole frame; here only where it differs from
      the snapshot the view was lit with. `lit_view` reads the light only at sight rows and judges each
      row from its own eligibility and its own cell's light. So with no changed sight row the published
      optical view is current; otherwise it differs from the published one at most at the changed
      rows: `relit_view` updates their effective light when none of them becomes seen or unseen or is
      a surface candidate, and `lit_view` runs in full otherwise. The frames differ at most there too
      (`RelitCells`): the changed visibility or senses are the view's `frame_changes`, which the
      contacts read (with the named cells, the table changes and the volatile targets, as before).
    - Downstream of the optical view: published cells are patched at those cells (`_publish_cells`;
      hazards run in full), so emission compares them within their box (`_cell_change`).
    - Contacts: with the passive perception held too, only the targets whose table rows changed since
      the view's table, that stand on a named or changed cell, or whose observability rule reads the
      world are resolved again (observability, `is_observable_to`, is asked for those); every other
      contact is the published one (`_contacts`, the incremental rule of the full path).
    - Emitters: with the visible cells held too, an emitter whose row held keeps its lighting (a
      source's lit cells change only with its revision, which its row holds); the changed rows are
      read from their lit-slot words (`_refresh_light_sources`).
    - Grants: with the cells its volumes tested held too, the view's grant row stands (it reads only
      the routes, felt cells, origin, window and those cells).
    """
    if previous is None or not (inputs is previous.sight_inputs
                                or _same_sight_inputs(previous.sight_inputs, inputs)):
        return None
    cells = light_changes[previous.light.version]
    if not cells.size:
        return cells[:, 0], cells
    # x-major cells give sorted frame rows.
    rows = frame_index(cells[:, 0], cells[:, 1], previous.origin)
    seen = (rows != OFF) & _in_sorted(rows, previous.sight.rows)
    return rows[seen], cells[seen]


NO_CONTACT_ROWS = np.zeros((0, 9), dtype=np.int64)
# The recent contact-table updates whose changed targets are kept: a view settled within that many updates
# resolves only the targets they changed (and the ones its own settlement names).
TABLE_CHANGES_KEPT = 64
CELL_PACK_LIMIT = 1 << 20
NO_UUIDS = np.zeros(0, dtype=object)


@dataclass(frozen=True)
class GrantTable:
    """The cells whose facts each settled observer is granted (its routes, felt cells and volume
    routes), owned by the system and their only holder: a settlement replaces its observers' rows,
    register and unregister drop a row, reset and a replaced map empty it (no rows is no table, the
    system's cold state). Each row is a bool layer over the observer's window; the rows are read
    together through one flat array."""

    observers: Tuple[UUID, ...]
    z: np.ndarray
    x0: np.ndarray                   # each row's window origin, width and height
    y0: np.ndarray
    width: np.ndarray
    height: np.ndarray
    offset: np.ndarray               # each row's first index in `flat`
    flat: np.ndarray                 # every row's values, x-major, concatenated


def _grant_table(rows: Sequence[Tuple[UUID, int, CellLayer]]) -> Optional[GrantTable]:
    """The table of these rows (observer, granted cells over its window); none without rows."""
    if not rows:
        return None
    layers = [layer for _, _, layer in rows]
    sizes = np.array([layer.values.size for layer in layers], dtype=np.int64)
    return GrantTable(tuple(identity for identity, _, _ in rows),
                      np.array([z for _, z, _ in rows], dtype=np.int64),
                      np.array([layer.x0 for layer in layers], dtype=np.int64),
                      np.array([layer.y0 for layer in layers], dtype=np.int64),
                      np.array([layer.values.shape[0] for layer in layers], dtype=np.int64),
                      np.array([layer.values.shape[1] for layer in layers], dtype=np.int64),
                      np.concatenate(([0], np.cumsum(sizes)[:-1])).astype(np.int64),
                      np.concatenate([layer.values.reshape(-1) for layer in layers]))


def _replace_grants(table: Optional[GrantTable], rows: Mapping[UUID, Optional[Dict[int, CellLayer]]]) -> Optional[GrantTable]:
    """The table with these observers' rows replaced (None drops a row)."""
    kept = [] if table is None else [
        (identity, z, CellLayer(int(x0), int(y0), table.flat[offset:offset + width * height].reshape(width, height)))
        for identity, z, x0, y0, width, height, offset in zip(table.observers, table.z.tolist(), table.x0.tolist(), table.y0.tolist(),
                                                           table.width.tolist(), table.height.tolist(),
                                                           table.offset.tolist())
        if identity not in rows or rows[identity] is not None and z not in rows[identity]]
    return _grant_table(kept + [(identity, z, layer) for identity, levels in rows.items() if levels is not None for z, layer in levels.items() if layer.values.size])


# One view's seen volumes, their upper surfaces and the cells their routes grant (`_volume_sight`).
VolumeSights = Tuple[Dict[UUID, FrozenSet[Position]], Dict[UUID, Tuple[VolumeSurfaceSight, ...]], Set[Position]]
# One view's resolved contacts (`_contacts`): entities, objects, its evidence rows and their targets, and the
# entities and objects the recompute touched (None for a first view).
ResolvedContacts = Tuple[Dict[UUID, PerceivedContact], Dict[UUID, PerceivedContact], np.ndarray, np.ndarray,
                         Optional[Tuple[FrozenSet[UUID], FrozenSet[UUID]]]]


@dataclass(frozen=True)
class EffectObservation:
    """One receiver plane's newly observed fixture evidence, before publication."""

    touched: Set[UUID]
    candidates: Dict[UUID, Tuple[SpatialConditionOwner, Set[Position], Set[Position]]]
    reobserved: CellLayer


@dataclass(frozen=True)
class VisibleStack:
    """The settled views' visible cells before and after their settlement, stacked over one box
    (a local value of one settlement)."""

    box: Box
    before: np.ndarray               # (views, width, height) bool
    after: np.ndarray


def _layers_box(layers: Iterable[CellLayer]) -> Box:
    """The union of the non-empty layers' boxes ((0, 0, -1, -1) when all are empty)."""
    boxes = [layer.box for layer in layers if layer.values.size]
    if not boxes:
        return 0, 0, -1, -1
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _visible_stack(before: Sequence[CellLayer], after: Sequence[CellLayer]) -> VisibleStack:
    """The views' visible cells before and after, each stacked over the union of all their boxes."""
    box = _layers_box((*before, *after))
    stacks = []
    for layers in (before, after):
        out = np.zeros((len(layers), box[2] - box[0] + 1, box[3] - box[1] + 1), dtype=bool)
        for index, layer in enumerate(layers):
            if layer.values.size:
                x0, y0 = layer.x0 - box[0], layer.y0 - box[1]
                out[index, x0:x0 + layer.values.shape[0], y0:y0 + layer.values.shape[1]] = layer.values
        stacks.append(out)
    return VisibleStack(box, stacks[0], stacks[1])


def _granted_at(table: Optional[GrantTable], positions: Iterable[Position]) -> Set[UUID]:
    """The table's observers granted any of these cells."""
    cells = np.array(list(positions), dtype=np.int64).reshape(-1, 3)
    if table is None or not cells.size:
        return set()
    i = cells[None, :, 0] - table.x0[:, None]
    j = cells[None, :, 1] - table.y0[:, None]
    inside = (cells[None, :, 2] == table.z[:, None]) & (i >= 0) & (i < table.width[:, None]) & (j >= 0) & (j < table.height[:, None])
    granted = np.zeros(inside.shape, dtype=bool)
    granted[inside] = table.flat[(table.offset[:, None] + i * table.height[:, None] + j)[inside]]
    return {table.observers[index] for index in np.flatnonzero(granted.any(axis=1)).tolist()}


@dataclass(frozen=True)
class LightSourceRow:
    """One active emitter's observer-independent descriptor values, read once per settlement."""

    identity: UUID
    anchor_uuid: Optional[UUID]
    values: Tuple                    # revision, position, height, appearance, radii, actor_anchored


@dataclass(frozen=True)
class LightSourceTable:
    """The active emitters of one settlement as columns (frozen, built once)."""

    rows: Tuple[LightSourceRow, ...]
    slots: np.ndarray                # each emitter's lit-slot bit index
    anchor_entity_key: np.ndarray    # the anchor's contact target key as an entity (-1 when unanchored)
    anchor_item_key: np.ndarray      # and as an object
    key: Tuple                       # every row's inputs: while they hold, the settlement keeps this table


@dataclass(frozen=True)
class SettlementWorld:
    """The objective inputs every observer of one settlement reads the same (frozen, built once)."""

    z: int
    exists: CellLayer
    light: LightSnapshot
    obscurement_owners: Tuple[Tuple[UUID, CellLayer], ...]
    obscurement: CellLayer           # OR of the contributing owners' bits over the cell box
    hazard_owners: Tuple[SpatialConditionOwner | BaseBlock, ...]
    hazard_x: np.ndarray             # the owners' cells, concatenated, with each cell's owner index
    hazard_y: np.ndarray
    hazard_owner: np.ndarray
    hazard_concealments: Tuple[Tuple[ConcealmentHolder, ...], ...]  # per owner, the conditions hiding a hazard there
    hazard_self_hidden: np.ndarray   # per owner: a hidden spatial condition (its own rule holds only for knowers)
    object_hosts: Tuple[BaseBlock, ...]  # placed objects whose presence or actions a condition hides
    object_host_x: np.ndarray        # their cells, concatenated, with each cell's host index
    object_host_y: np.ndarray
    object_host_owner: np.ndarray
    light_sources: LightSourceTable
    optical_revision: int
    propagation_revision: int
    sight_version: int               # GridMap's Tile and obscurement grid revision (advanced by their writers)


@dataclass(frozen=True)
class ViewConcealment:
    """What one view knows of the hidden things it reaches, decided before any stage publishes."""

    cell_rows: np.ndarray        # the hazard owners' cells as this view's frame rows (OFF outside it)
    reaching: np.ndarray         # the hazard owners with a cell it sees
    owner_known: np.ndarray      # per reaching owner: False for a hidden spatial condition it doesn't know
    known: FrozenSet[UUID]       # the hidden things in view it knows
    marks: FrozenSet[Position]   # the cells of those it came to know since it last settled
    noticed: FrozenSet[UUID]     # those it noticed in this settlement


STEALTH_NONE = np.iinfo(np.int64).min
ROW_ENTITY, ROW_OBJECT, ROW_SIDE, ROW_KNOWN = 0, 1, 2, 3
UUID_LOW = (1 << 64) - 1


@dataclass(frozen=True)
class ContactTable:
    """Every contact target on the map's cells, as arrays (frozen): kept across settlements and
    updated from its explicit inputs, the cells the settlement's facts name.

    A target's observer-independent facts (stealth DC, invisibility, whether its observability
    rule reads the world) are columns; unlisted targets have no row. A cell row is one (occupied
    cell, target) pair of an entity or a center object; a side row is one object on a boundary
    side, with the channels open from across that side.
    """

    box: Box                         # the map cells the table covers
    blocks: Tuple[BaseBlock, ...]
    uuids: Tuple[UUID, ...]
    uuid_objects: np.ndarray         # the same uuids as an object array, for row gathers
    targets: Dict[Tuple[UUID, bool], int]   # (uuid, listed as an entity) -> target index
    entity_index: Dict[UUID, int]
    uuid_halves: np.ndarray          # (targets, 2) uint64
    stealth: np.ndarray              # int64 stealth DC, STEALTH_NONE when unhidden
    invisible: np.ndarray            # bool
    volatile: np.ndarray             # bool: the observability rule reads the world (asked every settlement)
    cell_x: np.ndarray
    cell_y: np.ndarray
    cell_z: np.ndarray
    cell_target: np.ndarray
    cell_kind: np.ndarray            # ROW_ENTITY or ROW_OBJECT
    side_x: np.ndarray               # the owner Tile of the side
    side_y: np.ndarray
    side_z: np.ndarray
    across_x: np.ndarray
    across_y: np.ndarray
    across_tile: np.ndarray          # bool: the cell across holds a Tile
    across_optical: np.ndarray       # bool: the optical channel is open from across
    across_propagation: np.ndarray   # bool: the propagation channel is open from across
    side_target: np.ndarray
    side_position_x: np.ndarray      # the boundary placement position (the contact position)
    side_position_y: np.ndarray
    # A target's contact for an observer is a function of the observer's view and of the target's
    # rows: its cells (or side) and its facts. A target key is its system-wide id times two plus its
    # class (0 entity, 1 object); each row's inputs are one int64 row, so two tables are compared
    # by value per target.
    target_key: np.ndarray           # per target
    cell_input: np.ndarray           # (cell rows, 6): x, y, kind, target key, stealth, invisible
    side_input: np.ndarray           # (side rows, 12): the side columns, target key, position, stealth, invisible
    cell_target_key: np.ndarray
    side_target_key: np.ndarray


def _pack_cells(keys: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """(key, x, y) as one exact int64: 21 bits per coordinate, the key (an observer index, or 0;
    0 <= key < 2^20) above them."""
    if xs.size and (np.abs(xs).max() >= CELL_PACK_LIMIT or np.abs(ys).max() >= CELL_PACK_LIMIT
                    or keys.max() >= 1 << 20):
        raise ValueError("cell coordinates or keys exceed the packed key range")
    return (keys << 42) | ((xs + CELL_PACK_LIMIT) << 21) | (ys + CELL_PACK_LIMIT)


TargetFacts = Tuple[BaseBlock, int, int, bool, bool]  # block, key, stealth DC, invisible, volatile


@dataclass(frozen=True)
class TargetColumns:
    """A contact table's per-target columns, in target order."""

    blocks: Tuple[BaseBlock, ...]
    uuid_objects: np.ndarray         # object array of the uuids
    uuid_halves: np.ndarray          # (targets, 2) uint64
    target_key: np.ndarray           # int64: the target's id times two plus its class (0 entity, 1 object)
    stealth: np.ndarray              # int64
    invisible: np.ndarray            # bool
    volatile: np.ndarray             # bool


def _listed_columns(facts: Sequence[Tuple[UUID, bool, TargetFacts]]) -> TargetColumns:
    """The columns of these read targets (uuid, listed as an entity, facts)."""
    uuid_objects = np.empty(len(facts), dtype=object)
    uuid_objects[:] = [identity for identity, _, _ in facts]
    return TargetColumns(
        tuple(values[0] for _, _, values in facts), uuid_objects,
        np.array([(identity.int >> 64, identity.int & UUID_LOW) for identity, _, _ in facts],
                 dtype=np.uint64).reshape(-1, 2),
        np.array([values[1] for _, _, values in facts], dtype=np.int64),
        np.array([values[2] for _, _, values in facts], dtype=np.int64),
        np.array([values[3] for _, _, values in facts], dtype=bool),
        np.array([values[4] for _, _, values in facts], dtype=bool))


def _kept_columns(table: ContactTable, indexes: np.ndarray) -> TargetColumns:
    """A kept table's columns at these targets."""
    return TargetColumns(tuple(table.blocks[index] for index in indexes.tolist()), table.uuid_objects[indexes],
                         table.uuid_halves[indexes], table.target_key[indexes], table.stealth[indexes],
                         table.invisible[indexes], table.volatile[indexes])


def _joined_columns(first: TargetColumns, second: TargetColumns) -> TargetColumns:
    return TargetColumns(first.blocks + second.blocks,
                         np.concatenate((first.uuid_objects, second.uuid_objects)),
                         np.concatenate((first.uuid_halves, second.uuid_halves)),
                         np.concatenate((first.target_key, second.target_key)),
                         np.concatenate((first.stealth, second.stealth)),
                         np.concatenate((first.invisible, second.invisible)),
                         np.concatenate((first.volatile, second.volatile)))


def _contact_table_value(box: Box, columns: TargetColumns, cell_array: np.ndarray,
                         side_array: np.ndarray) -> ContactTable:
    """The table of these targets' columns and rows: cells (x, y, target, kind) and sides (side x, y,
    across x, y, across tile, optical, propagation, target, position)."""
    uuids = tuple(columns.uuid_objects.tolist())
    as_entity = ((columns.target_key & 1) == 0).tolist()
    halves, target_key = columns.uuid_halves, columns.target_key
    stealth, invisible, volatile = columns.stealth, columns.invisible, columns.volatile
    cell_x, cell_y, cell_target, cell_kind = cell_array[:, 0], cell_array[:, 1], cell_array[:, 2], cell_array[:, 3]
    side_target = side_array[:, 7]
    cell_keys, side_keys = target_key[cell_target], target_key[side_target]
    cell_input = np.column_stack((cell_x, cell_y, cell_kind, cell_keys, stealth[cell_target],
                                  invisible[cell_target], cell_array[:, 4])).astype(np.int64).reshape(-1, 7)
    side_input = np.column_stack((side_array[:, :7], side_keys, side_array[:, 8:10], stealth[side_target],
                                  invisible[side_target], side_array[:, 10])).astype(np.int64).reshape(-1, 13)
    return ContactTable(
        box, columns.blocks, uuids, columns.uuid_objects,
        dict(zip(zip(uuids, as_entity), range(len(uuids)))),
        {identity: index for index, (identity, entity) in enumerate(zip(uuids, as_entity)) if entity},
        halves, stealth, invisible, volatile,
        cell_x, cell_y, cell_array[:, 4], cell_target, cell_kind,
        side_array[:, 0], side_array[:, 1], side_array[:, 10], side_array[:, 2], side_array[:, 3], side_array[:, 4] != 0,
        side_array[:, 5] != 0, side_array[:, 6] != 0, side_target, side_array[:, 8], side_array[:, 9],
        target_key, cell_input, side_input, cell_keys, side_keys)


@dataclass(frozen=True)
class SightScope:
    """What one viewpoint's view reads for one settlement (read once: the settlement's wall-FOV routes and the
    view both use it): its probe's values on one receiver plane. `key` is the viewpoint: an observer's uuid, whose
    kept field the view reads."""

    key: UUID
    origin: Position
    max_distance: int
    modes: Dict[SensesType, int]
    visual_access: bool
    ordinary_sight: bool
    optical_reach: int                       # cells the observer's sight reaches: 0 without visual access
    optical_key: Tuple[Position, int, int]   # origin, optical reach, optical revision
    z: int                                  # receiver plane; origin stays the actual source


@dataclass(frozen=True)
class RelitCells:
    """A held view's sight cells whose objective light changed, and what it sees there now: its optical
    view, frames and published cells differ from the published ones at most at these cells (a local
    value of one settlement)."""

    x: np.ndarray                    # map cells
    y: np.ndarray
    visible: np.ndarray              # bool
    light: np.ndarray                # uint8 effective LightLevel, 0 where unseen
    eligibility: np.ndarray          # uint8 eligibility bits, 0 where unseen


def _rows_lit(optical: OpticalView, rows: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """At sorted frame rows: whether the optical view sees each, and its effective light and eligibility
    there (0 where unseen)."""
    if not optical.rows.size:
        none = np.zeros(rows.size, dtype=np.uint8)
        return np.zeros(rows.size, dtype=bool), none, none
    place = np.minimum(np.searchsorted(optical.rows, rows), optical.rows.size - 1)
    visible = optical.rows[place] == rows
    return (visible, np.where(visible, optical.light[place], np.uint8(0)),
            np.where(visible, optical.eligibility[place], np.uint8(0)))


@dataclass(frozen=True)
class ObserverView:
    """One viewpoint's optical and felt cells for one settlement, before contacts and hazards. `key` is the
    viewpoint (an observer's uuid: the stages after the view read the observer and its senses by it)."""

    key: UUID
    origin: Position
    modes: Dict[SensesType, int]
    ordinary_sight: bool
    optical_radius: int
    field: ObserverField
    published: bool                  # the observer has a settled view (its published contacts are its own)
    lit_kept: bool                   # sight and light inputs held: the published optical view is current
    relit: Optional[RelitCells]      # with the sight held and its light changed: the only cells it can differ at
    frame_changes: Optional[Set[Position]]  # with the sight held: the cells whose visibility or senses
                                            # changed (contacts read only those); None when the sight changed
    optical: OpticalView
    exists_frame: np.ndarray         # bool frame of the cells holding a Tile
    seen_frame: np.ndarray           # bool frame of the visible cells
    senses_frame: np.ndarray         # uint8 frame: contact sense bits established on visible cells
    felt_frame: np.ndarray           # uint8 frame: BLINDSIGHT / TREMORSENSE bits on felt cells
    z: int                          # receiver plane, independent of origin


def _granted_cells(view: ObserverView, volume_grants: Set[Position]) -> CellLayer:
    """The cells whose facts a view grants, over its window: its wall-FOV routes, felt cells and the
    routes its seen volumes tested."""
    origin, window = view.origin, view.field.window
    grants = np.zeros(OFF + 1, dtype=bool)
    grants[view.field.routes.rows] = True
    grants |= view.felt_frame != 0
    if volume_grants:
        cells_array = np.array(sorted(volume_grants), dtype=np.int64)
        grants[frame_index(cells_array[:, 0], cells_array[:, 1], origin)] = True
    grants[OFF] = False
    return CellLayer(window[0], window[1], window_of(grants, origin, window))


_INERT_SENSES_HINT = SensesUpdateHint()


def _perception_inert(event: Event) -> bool:
    """Whether a fact changes nothing a settlement reads: a tiles fact with the empty hint.

    Only `SpatialChangeEvent.tiles_changed(inert=True)` builds one (residue amounts, a harmless
    material's presence); a harmful material's presence is published as tile mechanics, and a
    Tile's hazard reads no amount (`Tile.is_hazardous_for`).
    """
    return (isinstance(event, SpatialChangeEvent) and event.change_type is SpatialChangeType.TILES_CHANGED
            and event.senses_hint == _INERT_SENSES_HINT)


@dataclass(frozen=True)
class NavigationRead:
    """The cells one observer's last navigation materialization read and their traversal stamp then
    (`GridMap.traversal_stamp`): its paths are current while the stamp of those cells is unchanged."""

    box: CellBox
    traversal_stamp: int
    connector_revision: int


@dataclass
class _GroupSettlement:
    """Facts recorded for one observer while a simultaneous group is open."""

    events: List[Event]
    full: bool = False
    max_distance: Optional[int] = None


# Facts that change no line or light: a creature entering or leaving a cell, or how perceivable it is.
_NOT_OPTICAL = frozenset({EventType.SPATIAL_ENTITY_ENTERED, EventType.SPATIAL_ENTITY_LEFT,
                          EventType.SPATIAL_PERCEIVABILITY_CHANGED})

class SpatialSensesSystem:
    """Single reducer for observer-local visual cells and typed contacts."""

    SYSTEM_NAME = "spatial_senses"
    SPATIAL_EVENTS = {
        EventType.SPATIAL_ENTITY_ENTERED,
        EventType.SPATIAL_ENTITY_LEFT,
        EventType.SPATIAL_TILE_CHANGED,
        EventType.SPATIAL_OBJECT_PLACED,
        EventType.SPATIAL_OBJECT_REMOVED,
        EventType.SPATIAL_OBJECT_CHANGED,
        EventType.SPATIAL_PERCEIVABILITY_CHANGED,
        EventType.SPATIAL_LIGHT_CHANGED,
        EventType.SPATIAL_LIGHT_SOURCES_CHANGED,
        EventType.SPATIAL_EFFECT_CHANGED,
    }
    EVENT_TYPES = {
        EventType.DEATH,
        EventType.CONDITION_APPLICATION,
        EventType.CONDITION_REMOVAL,
        EventType.LIFE_STATE_CHANGE,
        EventType.TURN_START,
        EventType.TRAVERSAL_CONNECTOR_CHANGED,
        *SPATIAL_EVENTS,
    }

    def __init__(self) -> None:
        self.senses_by_observer: Dict[UUID, Senses] = {}
        self.published_observers: Set[UUID] = set()
        self.fields: Dict[UUID, Dict[int, ObserverField]] = {}
        self._pending: Dict[UUID, _GroupSettlement] = {}
        self._settling = False
        self._absorbing_light = False
        self._settled_with_light = False
        # The settled observers' grants (written by each settlement, dropped with their fields).
        self._grants: Optional[GrantTable] = None
        # The identity grants of a creature at a cell, valid while no observer's published
        # perception changes: every perception write (register, unregister, recompute,
        # reset, a replaced map) clears them with the grant table's write.
        self._identity_grants: Dict[Tuple[UUID, WorldPosition], FrozenSet[str]] = {}
        # Advances with every clear of the identity grants (and starts again at 0 when the system resets):
        # a grant read at one epoch holds while it does.
        self.identity_epoch = 0
        # Each registered observer's id as text (written with `senses_by_observer`): the identity
        # grants share these strings instead of formatting an id per grant. The Encounter keeps its own
        # such table for its event computers (`dnd.encounter._ID_STRINGS`); this module cannot import it.
        self._id_texts: Dict[UUID, str] = {}
        # Contact targets' ids (each target once, in first-seen order): their keys compare by value
        # across settlements. Append-only; reset clears it with every field that holds a key.
        self._target_ids: Dict[UUID, int] = {}
        # The last settlement's emitter table, kept while every row holds (compared by value).
        self._light_table: Optional[LightSourceTable] = None
        # The objective light at the last settlement's light-grid version (replaced when the version moves).
        self._light: Dict[int, LightSnapshot] = {}
        # The contact target table, kept and updated at the cells each settlement's facts name; its
        # version advances with every update, and each recent update's changed target keys are kept by
        # the version it made (`TABLE_CHANGES_KEPT` of them).
        self._table: Optional[ContactTable] = None
        self._table_version = 0
        # The map the fields and tables were read from.
        self._map: Optional[GridMap] = None
        self._table_changes: Dict[int, np.ndarray] = {}
        # The last settled group's late-completing facts and its observers. A
        # zone change opened in that group completes right after it (its
        # completion reads settled senses); those observers already settled it.
        self._covered_facts: FrozenSet[UUID] = frozenset()
        self._covered_observers: FrozenSet[UUID] = frozenset()
        # Each observer's last navigation read, replaced by its next materialization; reset clears it.
        self._navigation_reads: Dict[UUID, NavigationRead] = {}
        # The next settlement's marker: the observers one pass settles share it (`SensoryUpdateEvent.settlement`).
        self._next_settlement = 0

    def attach(self) -> None:
        """Attach the reducer to the existing pre-completion event boundary."""
        EventQueue.add_pre_completion_system(
            self.SYSTEM_NAME,
            self,
            self.EVENT_TYPES,
        )

    def forget_kept_state(self) -> None:
        """Diagnostic cold state, the senses' side of `GridMap.rebuild_sight_and_light`: every kept field, the
        contact table and its recorded changes, the emitter table and the light snapshots are dropped; the
        observers stay, and their next recompute builds all of it from the world. Normal settlement never calls
        it; a check compares what settlement published with what a recompute after it gives."""
        self.fields.clear()
        self._table = None
        self._table_changes.clear()
        self._light_table = None
        self._light = {}

    def reset(self) -> None:
        """Clear observers and their fields."""
        self.senses_by_observer.clear()
        self._id_texts.clear()
        self.published_observers.clear()
        self.fields.clear()
        self._covered_facts = frozenset()
        self._covered_observers = frozenset()
        self._pending.clear()
        self._settling = False
        self._absorbing_light = False
        self._settled_with_light = False
        self._grants = None
        # A reset runtime is cold (the content loader requires every field empty): the epoch starts
        # again at 0. The Encounter's carry never outlives that in use: the queue's reset removes its
        # computers, and installing them clears it.
        self._identity_grants.clear()
        self.identity_epoch = 0
        self._target_ids.clear()
        self._light_table = None
        self._light = {}
        self._table = None
        self._table_version = 0
        self._table_changes.clear()
        self._map = None
        self._navigation_reads.clear()
        self._next_settlement = 0

    def _settlement(self) -> int:
        """A new settlement's marker: one per `_emit_settlement` pass (its observers' events share it) and one
        per explicit refresh (`_emit_refresh`)."""
        marker = self._next_settlement
        self._next_settlement += 1
        return marker

    def _recording(self) -> bool:
        """Whether facts are recorded for the open group instead of settled now.

        A settling group no longer records: facts other systems publish while
        settling reduce normally. The group's own pending light is absorbed so
        it merges into the observers' single pass.
        """
        group = EventQueue.open_group()
        return (group is not None and not self._settling
                and (self._absorbing_light or not group.settling))

    def settle_group(self, group: OpenGroup) -> None:
        """Publish the group's pending light and settle every recorded observer once: with the light
        fact, before it completes (its consumers read the settled view), or after, without one."""
        self._absorbing_light, self._settled_with_light = True, False
        try:
            get_map().settle_pending_lights(parent_event=group.root_uuid)
        finally:
            self._absorbing_light = False
        if not self._settled_with_light or self._pending:
            covered = self._covered_observers if self._settled_with_light else frozenset()
            self._settle_recorded(group)
            self._covered_observers |= covered

    def _settle_recorded(self, group: OpenGroup) -> None:
        """Settle every observer recorded while the group was open, once, with all its facts; one that
        recorded only inert facts and was asked no refresh is not settled."""
        root_uuid = group.root_uuid
        pending, self._pending = self._pending, {}
        # A zone change opened in the group completes right after it and its
        # covered observers skip it then: they settle its cells now, with the
        # group's own facts.
        for lineage in group.completes_after:
            versions = EventQueue.get_events_by_lineage(lineage)
            if not versions:
                continue
            for observer_uuid in self.selected_observers(versions[-1]):
                settlement = pending.get(observer_uuid)
                if settlement is not None:
                    settlement.events.insert(0, versions[-1])
        pending = {identity: settlement for identity, settlement in pending.items()
                   if settlement.full or not all(_perception_inert(event) for event in settlement.events)}
        self._covered_facts, self._covered_observers = frozenset(group.completes_after), frozenset(pending)
        if not pending:
            return
        root = EventQueue.get_event_by_uuid(root_uuid) if root_uuid is not None else None
        sensory_events: List[SensoryUpdateEvent] = []
        self._settling = True
        try:
            observers = [identity for identity in sorted(pending, key=str)
                         if identity in self.senses_by_observer and BaseBlock.get(identity) is not None]
            for observer_uuid in observers:
                settlement = pending[observer_uuid]
                if settlement.max_distance is not None:
                    self.senses_by_observer[observer_uuid]._perception_max_distance = settlement.max_distance
            shared: SharedValues = {}
            events = {identity: pending[identity].events for identity in observers}
            settled = self._settle(observers, events, shared=shared)
            sensory_events = self._emit_settlement(observers, settled, events, root, shared)
        finally:
            self._settling = False
        if sensory_events:
            EventQueue.register_completion_sequence(sensory_events)
            self.published_observers.update(event.observer_uuid for event in sensory_events)

    def _target_key(self, identity: UUID, as_entity: bool) -> int:
        """A contact target's key: its id times two plus its class (0 entity, 1 object)."""
        target_id = self._target_ids.setdefault(identity, len(self._target_ids))
        return target_id * 2 + (0 if as_entity else 1)

    def register_observer(self, observer_uuid: UUID, senses: Senses) -> None:
        """Register an observer without independently materializing its world view."""
        self.senses_by_observer[observer_uuid] = senses
        self._id_texts[observer_uuid] = str(observer_uuid)
        if self.fields.pop(observer_uuid, None) is not None:
            self._grants = _replace_grants(self._grants, {observer_uuid: None})
        self._drop_identity_grants()

    def record_navigation_read(self, observer_uuid: UUID, box: CellBox, traversal_stamp: int, connector_revision: int) -> None:
        """Keep the cells a written navigation materialization read, with their traversal stamp when read."""
        self._navigation_reads[observer_uuid] = NavigationRead(box, traversal_stamp, connector_revision)

    def navigation_current(self, observer_uuid: UUID, grid: GridMap) -> bool:
        """Whether no traversal write touched a cell the observer's last navigation materialization read."""
        read = self._navigation_reads.get(observer_uuid)
        return (read is not None and grid.connector_revision == read.connector_revision
                and grid.traversal_stamp(read.box) == read.traversal_stamp)

    def unregister_observer(self, observer_uuid: UUID) -> None:
        """Remove an observer and its field."""
        self.senses_by_observer.pop(observer_uuid, None)
        self._id_texts.pop(observer_uuid, None)
        self.published_observers.discard(observer_uuid)
        if self.fields.pop(observer_uuid, None) is not None:
            self._grants = _replace_grants(self._grants, {observer_uuid: None})
            self._drop_identity_grants()

    # ------------------------------------------------------------------ selection

    def observers_granted(self, positions: Iterable[Position]) -> Set[UUID]:
        """Observers whose last view grants any of these cells (wall field, felt cells, volume routes)."""
        return _granted_at(self._grants, positions)

    def _observers_reaching(self, box: Box) -> Set[UUID]:
        """Observers with a settled view whose selection box intersects a change box."""
        return {identity for identity, levels in self.fields.items() if any(boxes_intersect(field.selection, box) for field in levels.values())}

    def _holders(self, subject_uuid: UUID, *, entity: bool, item: bool) -> Set[UUID]:
        """Observers whose published contacts include the subject."""
        return {identity for identity, senses in self.senses_by_observer.items()
                if entity and subject_uuid in senses.entities or item and subject_uuid in senses.objects}

    def identifying_observers(self, subject_uuid: UUID, position: WorldPosition) -> FrozenSet[str]:
        """String ids of the creature itself and each observer granted its cell holding its contact.

        Every holder is a registered Entity: only entities register as
        observers, and an entity leaves the registry after it unregisters here.
        """
        grants = self._identity_grants.get((subject_uuid, position))
        if grants is None:
            holders = self.contact_holders(subject_uuid, _granted_at(self._grants, (position,)))
            holders.add(subject_uuid)
            id_texts = self._id_texts
            # In the holders' own order, as before: a frozenset's iteration order follows its insertions.
            grants = self._identity_grants[(subject_uuid, position)] = frozenset(
                id_texts.get(holder) or str(holder) for holder in holders)
        return grants

    def _drop_identity_grants(self) -> None:
        """Every perception write's end of the identity grants: they are cleared and the epoch advances."""
        self._identity_grants.clear()
        self.identity_epoch += 1

    def contact_holders(self, subject_uuid: UUID, observers: AbstractSet[UUID]) -> Set[UUID]:
        """Those observers whose current entity contacts include this subject."""
        return {identity for identity in observers
                if (senses := self.senses_by_observer.get(identity)) is not None and subject_uuid in senses.entities}

    def selected_observers(self, event: Event) -> Set[UUID]:
        """The observers one fact can change: own facts name their observer; every other fact
        reaches the observers whose window box intersects its change box, and the holders of the
        subjects it names."""
        registered = self.senses_by_observer
        if event.event_type is EventType.TURN_START:
            return {event.source_entity_uuid} if event.source_entity_uuid in registered else set()
        grid = get_map()
        if event.event_type in {
            EventType.CONDITION_APPLICATION,
            EventType.CONDITION_REMOVAL,
            EventType.LIFE_STATE_CHANGE,
        }:
            target = event.target_entity_uuid
            if target is not None and target in registered:
                return {target}
            tile = grid.get_tile_by_uuid(target) if target is not None else None
            placement = grid.get_object_placement(target) if target is not None else None
            positions = (tile.position,) if tile is not None else placement.positions if placement is not None else ()
            return self._observers_reaching_cells(positions)
        if isinstance(event, DeathEvent):
            return self._holders(event.entity_uuid, entity=True, item=False)
        if isinstance(event, SpatialEffectChangeEvent):
            if event.operation is SpatialEffectChangeOperation.FOOTPRINT_CHANGED:
                delta = set(event.affected_positions) ^ set(event.previous_positions)
                return self._observers_reaching_cells(delta)
            return self._observers_reaching_cells(event.get_affected_positions())
        if isinstance(event, TraversalConnectorChangeEvent):
            return self._observers_reaching_cells(event.get_affected_positions()) | {
                identity for identity, senses in self.senses_by_observer.items()
                if any(key == event.connector_uuid for key, _ in senses.known_connectors)}
        if not isinstance(event, SpatialChangeEvent):
            return set()
        if event.event_type is EventType.SPATIAL_ENTITY_LEFT and event.old_position is not None:
            return set()
        positions = self._candidate_positions(event)
        selected = self._observers_reaching_cells(positions)
        if (event.entity_uuid is not None and event.entity_uuid in registered
                and event.event_type is EventType.SPATIAL_ENTITY_ENTERED):
            selected.add(event.entity_uuid)
        hint = event.senses_hint
        if hint is not None:
            if hint.entity_left is not None:
                selected |= self._holders(hint.entity_left[0], entity=True, item=False)
            if hint.entity_died is not None:
                selected |= self._holders(hint.entity_died[0], entity=True, item=False)
            if hint.object_removed is not None:
                selected |= self._holders(hint.object_removed[0], entity=False, item=True)
            if hint.perceivability_entity is not None:
                selected |= self._holders(hint.perceivability_entity, entity=True, item=True)
            if hint.requires_paths:
                selected |= {identity for identity, senses in registered.items() if identity in self.fields
                             and any(has_route(senses.paths, position) or has_route(senses.safe_paths, position)
                                     for position in positions)}
        return {identity for identity in selected if identity in registered}

    def _observers_reaching_cells(self, positions: Iterable[Position]) -> Set[UUID]:
        cells = list(positions)
        if not cells:
            return set()
        xs, ys = [cell[0] for cell in cells], [cell[1] for cell in cells]
        return self._observers_reaching((min(xs), min(ys), max(xs), max(ys)))

    # ------------------------------------------------------------------ settlement

    def __call__(self, event: Event) -> None:
        """Reduce the selected observers before the causal event completes."""
        record_action_count("sensory.reducer_call", 1)
        if self._recording():
            for observer_uuid in self.selected_observers(event):
                self._pending.setdefault(observer_uuid, _GroupSettlement([])).events.append(event)
            group = EventQueue.open_group()
            if self._absorbing_light and group is not None and event.event_type in (
                    EventType.SPATIAL_LIGHT_CHANGED, EventType.SPATIAL_LIGHT_SOURCES_CHANGED):
                # The group's own light fact is its last: the group settles with it, before it completes;
                # what its consumers do then reduces as after the group.
                self._absorbing_light, self._settled_with_light = False, True
                self._settle_recorded(group)
            return
        if _perception_inert(event):
            return
        deferred: Set[UUID] = set()
        if event.lineage_uuid in self._covered_facts:
            deferred = set(self._covered_observers)
        if event.event_type in (EventType.SPATIAL_LIGHT_CHANGED, EventType.SPATIAL_LIGHT_SOURCES_CHANGED):
            parent = EventQueue.get_event_by_uuid(event.parent_event) if event.parent_event is not None else None
            if isinstance(parent, SpatialChangeEvent) and parent.senses_hint is not None and parent.senses_hint.requires_light_recompute:
                # The geometry parent observes after every affected emitter has
                # settled. Its observers must not see partial source recomputes.
                deferred = set(self.selected_observers(parent))
        observers = [identity for identity in sorted(self.selected_observers(event), key=str)
                     if identity not in deferred and identity in self.senses_by_observer]
        if not observers:
            return
        shared: SharedValues = {}
        events = {identity: [event] for identity in observers}
        settled = self._settle(observers, events, shared=shared)
        sensory_events = self._emit_settlement(observers, settled, events, event, shared)
        if sensory_events:
            EventQueue.register_completion_sequence(sensory_events)
            self.published_observers.update(event.observer_uuid for event in sensory_events)

    def _settle(self, observers: Sequence[UUID], events: Mapping[UUID, Sequence[Event]], *,
                shared: SharedValues,
                ) -> Dict[UUID, ObserverSettled]:
        """Recompute every observer of one settlement; returns each one's prior published state,
        the prior values of the fixtures it re-observed, the box its cells changed in and the hidden
        things it noticed."""
        befores = {identity: published_senses(self.senses_by_observer[identity]) for identity in observers}
        affected = {identity: self._affected_cells(events[identity]) for identity in observers}
        optical = {identity: self._affected_cells(events[identity], optical_only=True) for identity in observers}
        # The target table re-reads the cells the facts name (the same cells as the fixtures).
        table_cells: Optional[Set[Position]] = set()
        for identity in observers:
            cells = affected[identity]
            if cells is None:
                table_cells = None
                break
            table_cells |= cells
        # A fact that gives a hidden thing away exposes it to the observers it reaches.
        exposed = {identity: frozenset(event.spatial_effect_uuid for event in events[identity]
                                       if isinstance(event, SpatialEffectChangeEvent) and event.exposes)
                   for identity in observers}
        touched = self._recompute(observers, affected, shared, table_cells, exposed, optical)
        return {identity: (befores[identity], *touched[identity]) for identity in observers}

    def _emit_settlement(self, observers: Sequence[UUID],
                         settled: Mapping[UUID, ObserverSettled],
                         events: Mapping[UUID, Sequence[Event]], cause: Optional[Event],
                         shared: SharedValues) -> List[SensoryUpdateEvent]:
        """Every settled observer's sensory event; an observer settled without facts publishes a
        refresh, registered at once. Returns the settled events (registered by the caller as one
        completion sequence)."""
        diagnostic = action_timing_enabled()
        sensory_events: List[SensoryUpdateEvent] = []
        settlement = self._settlement()
        for observer_uuid in observers:
            after = published_senses(self.senses_by_observer[observer_uuid])
            initial = observer_uuid not in self.published_observers
            started = time.perf_counter() if diagnostic else 0.0
            change = _cell_change(settled[observer_uuid][0], after, initial, settled[observer_uuid][2])
            if diagnostic:
                record_action_timing("sensory.settlement.cell_changes_ms", started)
            if not events[observer_uuid]:
                self._emit_refresh(observer_uuid, settled[observer_uuid][0], after, initial, change)
                continue
            sensory_event = self._emit_settled(observer_uuid, settled[observer_uuid], after, initial, change,
                                               events[observer_uuid], cause, shared, settlement)
            if sensory_event is not None:
                sensory_events.append(sensory_event)
        return sensory_events

    def _emit_settled(self, observer_uuid: UUID,
                      settled: ObserverSettled,
                      after: PublishedSenses, initial: bool, change: CellChange,
                      events: Sequence[Event], cause: Optional[Event],
                      shared: SharedValues, settlement: int) -> Optional[SensoryUpdateEvent]:
        """Emit the difference of one observer's published perception."""
        senses = self.senses_by_observer[observer_uuid]
        before, effect_before, _, noticed = settled
        fields = self.fields[observer_uuid]
        # A merged contact can change only where a plane's did: the planes' touched targets, unioned, bound the
        # delta while the planes are the same ones.
        changes = [field.contact_changes for field in fields.values()]
        contact_changes = (tuple(frozenset().union(*(change[slot] for change in changes)) for slot in (0, 1))
                           if all(change is not None for change in changes)
                           and before.cells.keys() == after.cells.keys() else None)
        entity_delta = _contact_delta(before.entities, after.entities, initial,
                                      contact_changes[0] if contact_changes is not None else None)
        object_delta = _contact_delta(before.objects, after.objects, initial,
                                      contact_changes[1] if contact_changes is not None else None)
        # Only the fixtures this settlement re-observed can change (an initial update carries all).
        before = _replace_effects(before, {identity: value for identity, value in effect_before.items()
                                           if value is not None})
        if not initial:
            after = _replace_effects(after, {identity: senses.spatial_effects[identity]
                                             for identity in set(effect_before) if identity in senses.spatial_effects})
        projection_changed = any((
            before.position != after.position,
            change.visible_differs,
            change.seen_differs,
            bool(entity_delta[0] or entity_delta[1]) if not initial else before.entities != after.entities,
            bool(object_delta[0] or object_delta[1]) if not initial else before.objects != after.objects,
            before.passive_perception != after.passive_perception,
            change.hazard_differs,
            before.spatial_effects != after.spatial_effects,
        ))
        if projection_changed or any(self._changes_visible_topology(event, senses, shared) for event in events):
            senses._paths_dirty = True
            after = _replace_paths_dirty(after)
        # A group's settlement attaches to its still-open root: a completed
        # fact can no longer adopt children (lineage capture follows them).
        return emit_sensory_update_delta(
            observer_uuid,
            cause if cause is not None else events[-1],
            before,
            after,
            self._reason_for(events[-1], observer_uuid),
            register_event=False,
            initial=initial,
            cells=change,
            settlement=settlement,
            shared=shared,
            contact_deltas=(entity_delta, object_delta),
            concealed_noticed=noticed,
        )

    def recompute_observers(self, observer_uuids: Sequence[UUID], *,
                            max_distance: Optional[int] = None) -> Dict[UUID, FrozenSet[UUID]]:
        """Replace these observers' published cells and contacts from the current world, in one settlement; per
        observer, the hidden things it noticed."""
        noticed: Dict[UUID, FrozenSet[UUID]] = {}
        settling: List[UUID] = []
        for observer_uuid in observer_uuids:
            noticed[observer_uuid] = frozenset()
            senses = self.senses_by_observer.get(observer_uuid)
            if senses is None or BaseBlock.get(observer_uuid) is None:
                continue
            if self._recording():
                # Inside a simultaneous group perception reads see pre-group
                # perception; the observer settles once when the group closes.
                settlement = self._pending.setdefault(observer_uuid, _GroupSettlement([]))
                settlement.full = True
                if max_distance is not None:
                    settlement.max_distance = max_distance
                continue
            if max_distance is not None:
                senses._perception_max_distance = max_distance
            settling.append(observer_uuid)
        if settling:
            results = self._recompute(settling, {observer_uuid: None for observer_uuid in settling}, {}, None)
            noticed.update({observer_uuid: results[observer_uuid][2] for observer_uuid in settling})
        return noticed

    def recompute_observer(self, observer_uuid: UUID, *, max_distance: Optional[int] = None) -> FrozenSet[UUID]:
        """`recompute_observers` for one observer."""
        return self.recompute_observers([observer_uuid], max_distance=max_distance)[observer_uuid]

    def publish_observer_refresh(
        self, observer_uuid: UUID, before: PublishedSenses, *,
        initial: bool = False, parent_event: Event | None = None, concealed_noticed: FrozenSet[UUID] = frozenset(),
    ) -> Optional[SensoryUpdateEvent]:
        """Record existing perception; a re-admitted observer can publish an initial under its assignment cause."""
        senses = self.senses_by_observer.get(observer_uuid)
        if senses is None:
            return None
        after = published_senses(senses)
        initial = initial or observer_uuid not in self.published_observers
        started = time.perf_counter() if action_timing_enabled() else 0.0
        change = _cell_change(before, after, initial)
        if action_timing_enabled():
            record_action_timing("sensory.settlement.cell_changes_ms", started)
        return self._emit_refresh(observer_uuid, before, after, initial, change, parent_event=parent_event,
                                  concealed_noticed=concealed_noticed)

    def _emit_refresh(self, observer_uuid: UUID, before: PublishedSenses, after: PublishedSenses, initial: bool,
                      change: CellChange, *, parent_event: Event | None = None,
                      concealed_noticed: FrozenSet[UUID] = frozenset()) -> Optional[SensoryUpdateEvent]:
        """Publish a refresh in its own settlement. Ordinary refreshes remain independent roots;
        re-admission supplies the exact committed assignment as its causal parent."""
        event = emit_sensory_update_delta(observer_uuid, parent_event, before, after, SensoryUpdateReason.UNKNOWN,
                                          initial=initial, cells=change, settlement=self._settlement(),
                                          concealed_noticed=concealed_noticed)
        if event is not None:
            self.published_observers.add(observer_uuid)
        return event

    def _affected_cells(self, events: Sequence[Event], *, optical_only: bool = False) -> Optional[Set[Position]]:
        """Cells whose fixtures and hazards the facts name; None means every visible cell. `optical_only` leaves
        out the facts that change no line or light: a creature entering or leaving a cell, or its perceivability
        (creatures do not block sight), which is all a material sample of a boundary reads."""
        positions: Set[Position] = set()
        for event in events:
            if optical_only and event.event_type in _NOT_OPTICAL:
                continue
            event_positions = self._hazard_positions_for(event)
            if event_positions is None:
                return None
            positions |= event_positions
        return positions

    # ------------------------------------------------------------------ the recompute

    def _world(self, z: int) -> SettlementWorld:
        grid = get_map()
        if grid is not self._map:
            # A replaced map: every field and table read the old one.
            self.fields.clear()
            self._grants = None
            self._drop_identity_grants()
            self._light_table = None
            self._light = {}
            self._table = None
            self._table_changes.clear()
            self._map = grid
        exists = grid.cell_exists[z]
        grid.settle_obscurement_activity()
        hazard_owners, hazard_x, hazard_y, hazard_owner, hazard_concealments, hazard_self_hidden = grid.hazard_owners(z)
        object_hosts, object_host_x, object_host_y, object_host_owner = grid.concealed_object_hosts(z)
        light_rows = tuple(grid.light_source_rows())
        # A table whose every row held is the same table: an observer's emitters then compare by identity.
        lights = self._light_table
        if lights is None or lights.key != light_rows:
            lights = self._light_table = LightSourceTable(
                tuple(LightSourceRow(identity, anchor, values) for identity, anchor, _, values in light_rows),
                np.array([slot for _, _, slot, _ in light_rows], dtype=np.int64),
                np.array([self._target_key(anchor, True) if anchor is not None else -1
                          for _, anchor, _, _ in light_rows], dtype=np.int64),
                np.array([self._target_key(anchor, False) if anchor is not None else -1
                          for _, anchor, _, _ in light_rows], dtype=np.int64),
                light_rows)
        light = self._light.get(z)
        if light is None or light.version != grid.light_grid_revision:
            # The grid's light is written in place: a snapshot is a read-only copy.
            values = grid.cell_light[z].values.copy()
            values.setflags(write=False)
            light = self._light[z] = LightSnapshot(grid.light_grid_revision,
                                                CellLayer(grid.cell_light[z].x0, grid.cell_light[z].y0, values))
        return SettlementWorld(z, exists, light, grid.obscurement_layers(z), grid.cell_obscurement[z],
                               hazard_owners, hazard_x, hazard_y, hazard_owner, hazard_concealments,
                               hazard_self_hidden, object_hosts, object_host_x, object_host_y, object_host_owner, lights,
                               grid.optical_revision, grid.propagation_revision, grid.sight_grid_revision)

    def _recompute(self, observers: Sequence[UUID], affected: Mapping[UUID, Optional[Set[Position]]],
                   shared: SharedValues, table_cells: Optional[Set[Position]],
                   exposed: Mapping[UUID, FrozenSet[UUID]] = {},
                   optical: Mapping[UUID, Optional[Set[Position]]] = {},
                   ) -> Dict[UUID, Tuple[Dict[UUID, Optional[PerceivedSpatialEffect]], Optional[Box], FrozenSet[UUID]]]:
        """Recompute the observers' views with one settlement world and one target table. Returns, per
        observer, the prior values of the fixtures it re-observed, the box its published cells changed
        in (`_publish_cells`) and the hidden things it noticed (`_concealment`)."""
        diagnostic = action_timing_enabled()
        # The passive-perception rule runs before any world read: its contextual inputs may commit
        # world changes, which this settlement's world and target table then include.
        started = time.perf_counter() if diagnostic else 0.0
        passives = {}
        for observer_uuid in observers:
            owner = BaseBlock.get(observer_uuid)
            assert owner is not None
            passives[observer_uuid] = owner.get_passive_perception()
        if diagnostic:
            record_action_timing("sensory.settlement.passive_ms", started)
        started = time.perf_counter() if diagnostic else 0.0
        planes = get_map().cell_exists.keys()
        retired_effects: Dict[UUID, Dict[UUID, Optional[PerceivedSpatialEffect]]] = {}
        retired_grants = {}
        for identity in observers:
            senses = self.senses_by_observer[identity]
            retired = senses.cells.keys() - planes
            if not retired:
                continue
            before_cells = senses.cells
            senses.cells = {z: value for z, value in before_cells.items() if z not in retired}
            for z in retired:
                self.fields.get(identity, {}).pop(z, None)
                self._light.pop(z, None)
            retired_grants[identity] = {z: NO_CELLS_LAYER for z in retired}
            for effect, previous in tuple(senses.spatial_effects.items()):
                if not any(p[2] in retired for p in previous.positions):
                    continue
                retired_effects.setdefault(identity, {})[effect] = previous
                kept = tuple(p for p in previous.positions
                             if p[2] not in retired or not cell_visible(before_cells, p))
                if not kept:
                    del senses.spatial_effects[effect]
                else:
                    senses.spatial_effects[effect] = previous.model_copy(update={
                        'positions': kept,
                        'visible_volume_positions': tuple(p for p in previous.visible_volume_positions if p[2] not in retired),
                        'upper_volume_surfaces': tuple(row for row in previous.upper_volume_surfaces if row.position[2] not in retired),
                        'suppressions': tuple(row.model_copy(update={'positions': tuple(p for p in row.positions if p[2] not in retired)})
                                              for row in previous.suppressions)})
        if retired_grants:
            self._grants = _replace_grants(self._grants, retired_grants)
        worlds = {z: self._world(z) for z in planes}
        if diagnostic:
            record_action_timing("sensory.settlement.world_ms", started)
        probes = [(observer_uuid, self._observer_probe(observer_uuid)) for observer_uuid in observers]
        scopes = [_probe_scope(observer_uuid, probe, world) for observer_uuid, probe in probes
                  for world in worlds.values()]
        started = time.perf_counter() if diagnostic else 0.0
        routes_of = self._wall_fov_routes(scopes)
        # Every felt field this settlement reads, solved together (each view then reads it kept).
        get_map().compute_propagation_fovs(sorted({(scope.origin, radius) for scope in scopes
                                                   for _, _, radius in _felt_radii(scope)}))
        if diagnostic:
            record_action_timing("sensory.recompute.wall_fov_ms", started)
        # What happened to the light objectively: the cells whose light differs from each snapshot a settled
        # view was lit with, read once.
        light_changes: Dict[int, Dict[int, np.ndarray]] = {z: {} for z in planes}
        for scope in scopes:
            z = scope.z
            settled = self.fields.get(scope.key, {}).get(scope.z)
            if settled is not None and settled.light.version not in light_changes[z]:
                light_changes[z][settled.light.version] = _light_change(settled.light, worlds[z].light)
        views = []
        for scope, routes in zip(scopes, routes_of):
            record_action_count("sensory.observer_settled", 1)
            started = time.perf_counter() if diagnostic else 0.0
            views.append(self._view(scope, worlds[scope.z], routes, light_changes[scope.z]))
            if diagnostic:
                record_action_timing("sensory.recompute.view_ms", started)
        started = time.perf_counter() if diagnostic else 0.0
        knowledge = self._concealment(views, worlds, passives, exposed)
        if diagnostic:
            record_action_timing("sensory.settlement.concealment_ms", started)
        started = time.perf_counter() if diagnostic else 0.0
        previous_table = self._table
        table = self._target_table(table_cells)
        if table is not previous_table:
            self._table, self._table_version = table, self._table_version + 1
            if previous_table is not None:
                self._table_changes[self._table_version] = _changed_targets(previous_table, table)
            self._table_changes.pop(self._table_version - TABLE_CHANGES_KEPT, None)
        if diagnostic:
            record_action_timing("sensory.settlement.contact_table_ms", started)
        started = time.perf_counter() if diagnostic else 0.0
        named: Dict[FrozenSet[Position], np.ndarray] = {}
        since: Dict[Optional[int], Optional[np.ndarray]] = {}
        changed: List[Optional[np.ndarray]] = []
        volatile = table.target_key[table.volatile]
        for view in views:
            field, cells = view.field, affected[view.key]
            # The table the published contacts were resolved against is compared with the current one
            # through the changed targets of every update since (None when one is no longer kept).
            if field.table_version not in since:
                since[field.table_version] = self._table_changes_since(field.table_version)
            base = since[field.table_version]
            if view.frame_changes is not None and cells is not None and base is not None \
                    and field.passive == passives[view.key]:
                # The sight and passive perception held: only the targets whose rows differ between
                # the two tables, which stand on a cell the facts name or whose visibility or senses
                # changed, or whose observability rule reads the world, can change contact.
                cells_key = frozenset(cells)
                at = named.get(cells_key)
                if at is None:
                    at = named[cells_key] = _targets_at(table, cells_key)
                seen_at = _targets_at(table, view.frame_changes) if view.frame_changes else at[:0]
                # A surface boundary's samples read columns away from it (`boundary_surface_sight`): it is resolved
                # again when a fact that can change a line or light names a cell of one of them (a creature moving
                # changes neither).
                surface_cells = optical.get(view.key, cells)
                if field.surface_reads and (surface_cells is None or surface_cells):
                    columns = None if surface_cells is None else {position[:2] for position in surface_cells}
                    at = np.concatenate((at, np.asarray([key for key, read in field.surface_reads.items()
                                                         if columns is None or any(
                                                             read[0] <= x <= read[2] and read[1] <= y <= read[3]
                                                             for x, y in columns)], dtype=np.int64)))
                changed.append(np.unique(np.concatenate((base, at, seen_at, volatile))))
                record_action_count("sensory.contacts.incremental", 1)
            else:
                changed.append(None)
        contacts, surface_reads = self._contacts(views, table, [passives[view.key] for view in views],
                                                 changed, shared)
        if diagnostic:
            record_action_timing("sensory.settlement.contacts_ms", started)
        # The views publish stage by stage, each stage over every view: cells, volume sight, fixtures,
        # emitters, then grants and fields. Every rule hook a stage asks (hazards, fixture observations
        # and hazard perception) reads the observer's own published senses, which the earlier stages
        # wrote for every view, or the objective world, which no stage writes; no fact is stored while
        # they run.
        grouped_observers: Dict[UUID, List[int]] = {}
        for index, view in enumerate(views):
            grouped_observers.setdefault(view.key, []).append(index)
        for identity, indexes in grouped_observers.items():
            senses = self.senses_by_observer[identity]
            for slot, name in ((0, "entities"), (1, "objects")):
                merged = {}
                origin = views[indexes[0]].origin
                for index in indexes:
                    for target, contact in contacts[index][slot].items():
                        prior = merged.get(target)
                        if prior is None:
                            merged[target] = contact
                            continue
                        chosen = min((prior, contact), key=lambda row:
                            (not row.visual, _distance_feet(origin, row.position), row.position))
                        special = tuple(sense for sense in SensesType
                            if sense in prior.special_senses or sense in contact.special_senses)
                        merged[target] = chosen.model_copy(update={
                            'visual': prior.visual or contact.visual, 'special_senses': special})
                if slot == 0:
                    senses.entities = merged
                else:
                    senses.objects = merged
        started = time.perf_counter() if diagnostic else 0.0
        published = [self._publish_cells(view, worlds[view.z], passives[view.key], resolved, known)
                     for view, resolved, known in zip(views, contacts, knowledge)]
        connectors = get_map().get_all_connectors()
        connector_ids = frozenset(row.uuid for row in connectors)
        for identity in grouped_observers:
            senses = self.senses_by_observer[identity]
            if not connectors and not senses.known_connectors:
                continue
            observed = {row.uuid: row.revision for row in connectors
                if all(cell_visible(senses.cells, endpoint.position) for endpoint in row.endpoints)
                and (row.aperture is None or row.aperture.frame_uuid in senses.objects)}
            remembered = frozenset((key, revision) for key, revision in senses.known_connectors
                if key in connector_ids and key not in observed) | frozenset(observed.items())
            if remembered != senses.known_connectors:
                senses.known_connectors = remembered
                senses._paths_dirty = True
        before_visible = [visible for visible, _ in published]
        if diagnostic:
            record_action_timing("sensory.recompute.cells_ms", started)
            started = time.perf_counter()
        sights = [self._volume_sight(view, worlds[view.z]) for view in views]
        if diagnostic:
            record_action_timing("sensory.recompute.volume_geometry_ms", started)
            started = time.perf_counter()
        grouped: Dict[int, List[int]] = {}
        for index, view in enumerate(views):
            grouped.setdefault(view.z, []).append(index)
        stacks = {z: _visible_stack([before_visible[i] for i in indexes],
            [self.senses_by_observer[views[i].key].cells[z].visible for i in indexes]) for z, indexes in grouped.items()}
        drafts = [None for _ in views]
        for z, indexes in grouped.items():
            answers = self._spatial_effect_observations([views[i] for i in indexes], [sights[i] for i in indexes],
                [before_visible[i] for i in indexes], affected, [contacts[i] for i in indexes], stacks[z],
                [knowledge[i].marks for i in indexes])
            for index, answer in zip(indexes, answers):
                drafts[index] = answer
        effect_before = self._publish_spatial_effects(views, sights, drafts, grouped_observers)
        for identity, before in retired_effects.items():
            effect_before[identity].update(before)
        effects = [effect_before[view.key] for view in views]
        if diagnostic:
            record_action_timing("sensory.recompute.spatial_effects_ms", started)
            started = time.perf_counter()
        lights = [None for _ in views]
        visual_keys = {identity: np.unique(np.concatenate([
            contacts[index][2][contacts[index][2][:, 5] != 0, 7] for index in indexes]))
            for identity, indexes in grouped_observers.items() if len(indexes) > 1}
        for z, indexes in grouped.items():
            answers = self._refresh_light_sources([views[i] for i in indexes], worlds[z],
                [contacts[i] for i in indexes], shared, stacks[z], visual_keys)
            for index, answer in zip(indexes, answers):
                lights[index] = answer
        if diagnostic:
            record_action_timing("sensory.recompute.light_sources_ms", started)
        for identity, indexes in grouped_observers.items():
            senses = self.senses_by_observer[identity]
            merged = {}
            for index in indexes:
                for light_uuid, light in lights[index][2].items():
                    prior = merged.get(light_uuid)
                    if prior is None or (light.anchor_entity_uuid is not None or light.anchor_item_uuid is not None):
                        merged[light_uuid] = light
            for light_uuid in senses.light_sources.keys() - merged.keys():
                senses.light_source_removals[light_uuid] = max(senses.light_sources[light_uuid].revision,
                                                              get_map().light_source_revision(light_uuid))
            if senses.light_source_removals:
                for light_uuid in senses.light_source_removals.keys() & merged.keys():
                    del senses.light_source_removals[light_uuid]
            senses.light_sources = merged
        touched: Dict[UUID, Tuple[Dict[UUID, Optional[PerceivedSpatialEffect]], Optional[Box], FrozenSet[UUID]]] = {}
        grants: Dict[UUID, Optional[Dict[int, CellLayer]]] = {}
        for view, (entities, objects, contact_rows, contact_uuids, contact_changes), (volumes, upper, volume_grants), effect_before, \
                (light_inputs, light_values, light_sources), (_, cells_within), known, resolved, reads in zip(
                    views, contacts, sights, effects, lights, published, knowledge, changed, surface_reads):
            observer_uuid, field = view.key, view.field
            if resolved is not None and field.surface_reads:
                again = set(resolved.tolist())
                reads = {**{key: read for key, read in field.surface_reads.items() if key not in again}, **reads}
            # The grant row holds routes, felt cells and volume grants (`_granted_cells`), never a surface's reads,
            # which wake its re-test themselves (`surface_reads`).
            granted = frozenset(volume_grants)
            if not (view.frame_changes is not None and field.volume_grants == granted):
                # Unless the sight held (its routes, felt cells, origin and window are the published ones) and so
                # did the cells its volumes tested, its row in the grant table is written again.
                grants.setdefault(observer_uuid, {})[view.z] = _granted_cells(view, volume_grants)
            self.fields.setdefault(observer_uuid, {})[view.z] = ObserverField(
                field.origin, field.window, field.selection, field.optical_key, field.routes, field.felt_keys,
                field.felt_rows, field.sight_inputs, field.sight, field.light, field.optical,
                field.exists_frame, field.felt_frame, field.seen_frame, field.senses_frame,
                contact_rows, contact_uuids, (entities, objects), contact_changes, self._table_version, passives[observer_uuid],
                light_sources, light_values, light_inputs, volumes, upper, granted, known.known, reads)
            prior = touched.get(observer_uuid)
            if prior is None:
                touched[observer_uuid] = (effect_before, cells_within, known.noticed)
            else:
                first, within, noticed = prior
                for identity, value in effect_before.items():
                    first.setdefault(identity, value)
                touched[observer_uuid] = (first, union_box(within, cells_within)
                    if within is not None and cells_within is not None else None, noticed | known.noticed)
        # The grants are written once the settlement is published.
        if grants:
            self._grants = _replace_grants(self._grants, grants)
        self._drop_identity_grants()
        return touched

    def _table_changes_since(self, version: Optional[int]) -> Optional[np.ndarray]:
        """The target keys whose rows any table update after `version` changed: every target whose rows
        differ between that table and the current one is among them. None when an update since is not
        kept (or the table never was)."""
        if version is None:
            return None
        updates: List[np.ndarray] = [np.zeros(0, dtype=np.int64)]
        for later in range(version + 1, self._table_version + 1):
            keys = self._table_changes.get(later)
            if keys is None:
                return None
            updates.append(keys)
        return np.unique(np.concatenate(updates))

    def _observer_probe(self, observer_uuid: UUID) -> SightProbe:
        """What an observer's sight reads of the observer this settlement: its position and senses."""
        senses = self.senses_by_observer[observer_uuid]
        owner = _observer(observer_uuid)
        origin = owner.get_position()
        assert origin is not None
        return SightProbe(origin=origin, sense_modes=tuple((mode.sense_type, mode.range_feet)
                                                           for mode in senses.get_sense_modes()),
                          max_distance=senses._perception_max_distance,
                          visual_access=senses.visual_access.normalized_score > 0,
                          ordinary_sight=owner.has_ordinary_visual_sight())

    def probe_view(self, probe: SightProbe) -> List[Tuple[WorldPosition, int]]:
        """What would be seen from a viewpoint with these senses, by every observer's own view (`_view`): each
        visible support with its effective light, as an observer publishes them. The probe has no body: no
        contacts, no kept field, nothing published."""
        worlds = {z: self._world(z) for z in get_map().cell_exists.keys()}
        scopes = [_probe_scope(uuid4(), probe, world) for world in worlds.values()]
        seen: List[Tuple[WorldPosition, int]] = []
        for scope, routes in zip(scopes, self._wall_fov_routes(scopes)):
            optical = self._view(scope, worlds[scope.z], routes, {}).optical
            seen += [((x, y, scope.z), light) for (x, y), light
                     in zip(rows_positions(optical.rows, scope.origin[:2]), optical.light.tolist())]
        return seen

    def _wall_fov_routes(self, scopes: Sequence[SightScope]) -> List[RouteRows]:
        """Each view's wall-FOV routes: its field's while the optical key holds, none without visual
        reach, else from its wall FOV; those wall FOVs are solved together (`GridMap.compute_fov_cells`)."""
        kept: List[Optional[RouteRows]] = []
        for scope in scopes:
            previous = self.fields.get(scope.key, {}).get(scope.z)
            kept.append(previous.routes if previous is not None and previous.optical_key == scope.optical_key
                        else None)
        solving = [index for index, (scope, routes) in enumerate(zip(scopes, kept))
                   if routes is None and scope.optical_reach > 0]
        solved = dict(zip(solving, get_map().compute_fov_cells(
            [(scopes[index].origin, scopes[index].optical_reach) for index in solving])))
        routes_of: List[RouteRows] = []
        for index, (scope, routes) in enumerate(zip(scopes, kept)):
            if routes is None:
                routes = _line_routes(scope.origin, solved[index][solved[index][:, 2] == scope.z]
                                      if index in solved else np.zeros((0, 3), dtype=np.int64))
            routes_of.append(routes)
        return routes_of

    def _view(self, scope: SightScope, world: SettlementWorld, routes: RouteRows,
              light_changes: Mapping[int, np.ndarray]) -> ObserverView:
        """Optical and felt cells of one observer, as arrays, over its wall-FOV ``routes``
        (`_wall_fov_routes`): the sight stage runs when its inputs changed; while they hold, the light
        stage runs only when the objective light changed at a sight row (`_changed_light_rows`)."""
        origin, max_distance = scope.origin, scope.max_distance
        modes, visual_access, ordinary_sight = scope.modes, scope.visual_access, scope.ordinary_sight
        optical_reach, optical_key = scope.optical_reach, scope.optical_key
        previous = self.fields.get(scope.key, {}).get(world.z)
        grid = get_map()
        reach = optical_reach
        felt_radii = _felt_radii(scope)
        for _, _, radius in felt_radii:
            reach = max(reach, radius)
        obscurement = world.obscurement
        # The obscurement every line of this view reads: each level its cells lie on, by value over the reach.
        reach_box = (origin[0] - reach, origin[1] - reach, origin[0] + reach, origin[1] + reach)
        no_obscurement = CellLayer(0, 0, np.zeros((0, 0), dtype=np.uint8))
        along_layers = [grid.cell_obscurement.get(level, no_obscurement) for level in routes.levels]
        cell_box = world.exists.box
        window = (max(origin[0] - reach, cell_box[0]), max(origin[1] - reach, cell_box[1]),
                  min(origin[0] + reach, cell_box[2]), min(origin[1] + reach, cell_box[3]))
        if window[0] > window[2] or window[1] > window[3]:
            window = (origin[0], origin[1], origin[0]-1, origin[1]-1)
        selection = (origin[0] - reach - 1, origin[1] - reach - 1, origin[0] + reach + 1, origin[1] + reach + 1)
        along_inputs = np.concatenate([embed(layer, reach_box, np.dtype(np.uint8)).ravel() for layer in along_layers]
                                      + [_window_values(obscurement, window).ravel()])
        scalars = (origin, max_distance, tuple(sorted(modes.items())), ordinary_sight, visual_access,
                   world.optical_revision, world.propagation_revision, window,
                   grid.connector_revision if SensesType.TREMORSENSE in modes else 0)
        if previous is not None and previous.sight_inputs.scalars == scalars:
            held = previous.sight_inputs
            inputs = held if held.version == world.sight_version else SightInputs(
                scalars, _window_values(world.exists, window), along_inputs, world.sight_version)
        else:
            inputs = SightInputs(scalars, _window_values(world.exists, window), along_inputs, world.sight_version)
        changed = _changed_light_rows(previous, inputs, light_changes)
        relit_rows, relit_cells = changed if changed is not None else (None, NO_POSITIONS)
        if previous is not None and relit_rows is not None:
            record_action_count("sensory.fast_path", 1)
            # Held sight inputs hold the optical key (the scalars hold all of it): ``routes`` are the field's.
            sight = previous.sight
            felt_keys, felt_rows, felt_frame = previous.felt_keys, previous.felt_rows, previous.felt_frame
            exists = previous.exists_frame
        else:
            record_action_count("sensory.full_recompute", 1)
            exists = frame_of(world.exists, origin)
            plane_obscurement = frame_of(obscurement, origin)
            along = np.concatenate([frame_of(layer, origin) for layer in along_layers])
            sight = route_sight(routes, _route_lines(routes, _obscured_box(along_layers, reach_box))
                                if along.any() or plane_obscurement.any() else None,
                                modes, ordinary_sight, exists, plane_obscurement, along)
            keys: List[Tuple[Optional[SensesType], Tuple[Position, int, int, int]]] = []
            rows_of: List[np.ndarray] = []
            felt_frame = np.zeros(OFF + 1, dtype=np.uint8)
            previous_felt = dict(zip(previous.felt_keys, previous.felt_rows)) if previous is not None else {}
            for sense_type, bit, radius in felt_radii:
                key = (sense_type, (origin, radius, world.propagation_revision,
                                   grid.connector_revision if sense_type is SensesType.TREMORSENSE else 0))
                rows = previous_felt.get(key)
                if rows is None:
                    cells = grid.compute_propagation_fov_cells(origin, radius)
                    # Tremorsense feels only through connected ground, on every map (G7, R10).
                    if sense_type is SensesType.TREMORSENSE:
                        connected = grid.connected_propagation_positions(origin, set(world_positions_list(cells)))
                        cells = np.asarray(sorted(connected), dtype=np.int64).reshape(-1, 3)
                    rows = frame_rows(cells[cells[:, 2] == world.z, :2], origin[:2])
                keys.append(key)
                rows_of.append(rows)
                felt_frame[rows] |= bit
            felt_keys, felt_rows = tuple(keys), tuple(rows_of)
        frame_changes: Optional[Set[Position]] = set() if relit_rows is not None else None
        lit_kept = previous is not None and relit_rows is not None and not relit_rows.size
        relit: Optional[RelitCells] = None
        if previous is not None and lit_kept:
            optical, seen_frame, senses_frame = previous.optical, previous.seen_frame, previous.senses_frame
        elif previous is not None and relit_rows is not None:
            # The optical view and its frames differ from the published ones at most at the re-lit rows.
            layer = world.light.layer
            relit_x, relit_y = relit_cells[:, 0], relit_cells[:, 1]
            relit_optical = relit_view(previous.optical, sight, relit_rows,
                                       layer.values[relit_x - layer.x0, relit_y - layer.y0])
            if relit_optical is not None:
                # Only effective light changed: visibility and senses, the frames, are the published ones.
                optical, seen_frame, senses_frame = relit_optical, previous.seen_frame, previous.senses_frame
                visible, light_at, eligibility_at = _rows_lit(optical, relit_rows)
            else:
                record_action_count("sensory.light_recompute", 1)
                optical = lit_view(sight, exists, frame_of(layer, origin))
                visible, light_at, eligibility_at = _rows_lit(optical, relit_rows)
                senses_at = ELIGIBLE_SENSE_BITS[eligibility_at]
                moved = (visible != previous.seen_frame[relit_rows]) | (senses_at != previous.senses_frame[relit_rows])
                if moved.any():
                    seen_frame, senses_frame = previous.seen_frame.copy(), previous.senses_frame.copy()
                    seen_frame[relit_rows], senses_frame[relit_rows] = visible, senses_at
                    frame_changes = {(x, y, world.z) for x, y in rows_positions(relit_rows[moved], origin[:2])}
                else:
                    # A light change that moves no visible cell and no sense keeps the contacts' view.
                    seen_frame, senses_frame = previous.seen_frame, previous.senses_frame
            relit = RelitCells(relit_x, relit_y, visible, light_at, eligibility_at)
        else:
            record_action_count("sensory.light_recompute", 1)
            optical = lit_view(sight, exists, frame_of(world.light.layer, origin))
            seen_frame = np.zeros(OFF + 1, dtype=bool)
            seen_frame[optical.rows] = True
            senses_frame = np.zeros(OFF + 1, dtype=np.uint8)
            senses_frame[optical.rows] = ELIGIBLE_SENSE_BITS[optical.eligibility]
        field = ObserverField(origin, window, selection, optical_key, routes, felt_keys, felt_rows, inputs, sight,
                              world.light, optical, exists, felt_frame, seen_frame, senses_frame,
                              previous.contact_rows if previous is not None else NO_CONTACT_ROWS,
                              previous.contact_uuids if previous is not None else NO_UUIDS,
                              previous.contact_maps if previous is not None else ({}, {}), None,
                              previous.table_version if previous is not None else None,
                              previous.passive if previous is not None else None,
                              previous.light_sources if previous is not None else {},
                              previous.light_values if previous is not None else {},
                              previous.light_inputs if previous is not None else None,
                              previous.volumes if previous is not None else {},
                              previous.upper if previous is not None else {},
                              previous.volume_grants if previous is not None else frozenset(),
                              previous.known_concealed if previous is not None else frozenset(),
                              previous.surface_reads if previous is not None else {})
        return ObserverView(scope.key, origin, modes, ordinary_sight, optical_reach,
                            field, previous is not None, lit_kept, relit, frame_changes, optical, exists,
                            seen_frame,
                            senses_frame, felt_frame, world.z)

    def _target_table(self, named: Optional[Set[Position]]) -> ContactTable:
        """The settlement's contact targets. The kept table is updated at the cells the settlement's
        facts name: their occupancy, their targets' facts, and the boundary sides at and beside
        them; a fact that names no cells, a first settlement or a grown map builds it afresh."""
        grid = get_map()
        box = grid.bounds
        previous = self._table
        incremental = previous is not None and named is not None and previous.box == box
        if incremental and not named:
            return previous
        facts: Dict[Tuple[UUID, bool], Optional[TargetFacts]] = {}
        # A boundary whose material leaves its owner's storey is a contact of its own (seen through its material
        # samples); every other boundary is shown through its incident floors unless it is listed itself.
        surfaces = grid.boundary_surface_ids()

        def target(identity: UUID, as_entity: bool) -> Optional[TargetFacts]:
            key = (identity, as_entity)
            if key not in facts:
                block = BaseBlock.get(identity)
                listed = block is not None and (block.appears_in_entity_contacts() if as_entity
                                                else block.should_include_in_senses_objects() or identity in surfaces)
                facts[key] = (block, self._target_key(identity, as_entity),
                              STEALTH_NONE if block.stealth_dc is None else block.stealth_dc, block.is_invisible,
                              block.observability_reads_the_world()) if listed else None
            return facts[key]

        if not grid.get_all_tiles():
            cell_entries, side_entries = [], []
        elif incremental:
            assert previous is not None and named is not None
            sided = set(named)
            sided.update((x + dx, y + dy, z) for x, y, z in named for dx, dy in DELTAS.values())
            cell_entries = grid.contact_cells_at(named)
            side_entries = grid.boundary_sides_at(sided)
        else:
            cell_entries = grid.contact_cells_in_box(box)
            side_entries = grid.boundary_sides_in_box(box)
        cells: List[Tuple[UUID, bool, int, int, int]] = []
        for (x, y, z), (entity_ids, object_ids) in cell_entries:
            for identity in entity_ids:
                if target(identity, True) is not None:
                    cells.append((identity, True, x, y, ROW_ENTITY, z))
            for identity in object_ids:
                if target(identity, False) is not None:
                    cells.append((identity, False, x, y, ROW_OBJECT, z))
        sides: List[Tuple[Any, ...]] = []
        for (x, y, z), direction, side_objects in side_entries:
            dx, dy = DELTAS[direction]
            across_tile = grid.has_tile(x + dx, y + dy, z)
            channels = self._open_channels(grid, (x, y, z), direction) if across_tile else ()
            for identity in side_objects:
                placement = grid.get_object_placement(identity) if target(identity, False) is not None else None
                if placement is None or placement.boundary_direction is None:
                    continue
                sides.append((identity, x, y, x + dx, y + dy, across_tile, WorldEdgeChannel.OPTICAL in channels,
                              WorldEdgeChannel.PROPAGATION in channels, x, y, z))
        kept_cells = kept_sides = None
        if incremental:
            assert previous is not None and named is not None
            # Every row away from the named cells is the kept table's (its targets' facts below).
            kept_cells = ~_world_rows_named(previous.cell_x, previous.cell_y, previous.cell_z, named)
            kept_sides = ~_world_rows_named(previous.side_x, previous.side_y, previous.side_z, sided)
            for index, kind in zip(previous.cell_target[~kept_cells].tolist(),
                                   previous.cell_kind[~kept_cells].tolist()):
                target(previous.uuids[index], kind == ROW_ENTITY)
            for index in previous.side_target[~kept_sides].tolist():
                target(previous.uuids[index], False)
        listed = [(identity, as_entity, values) for (identity, as_entity), values in facts.items() if values is not None]
        index_of = {(identity, as_entity): index for index, (identity, as_entity, _) in enumerate(listed)}
        cell_rows = [(x, y, index_of[(identity, as_entity)], kind, z) for identity, as_entity, x, y, kind, z in cells]
        side_rows = [(x, y, ax, ay, tile, optical, propagation, index_of[(identity, False)], px, py, z)
                     for identity, x, y, ax, ay, tile, optical, propagation, px, py, z in sides]
        cell_array = np.array(cell_rows, dtype=np.int64).reshape(-1, 5)
        side_array = np.array(side_rows, dtype=np.int64).reshape(-1, 11)
        columns = _listed_columns(listed)
        if incremental:
            assert previous is not None and kept_cells is not None and kept_sides is not None
            # Every other target's facts are the kept table's: the targets with a kept row that this
            # settlement did not read follow the read ones, in kept order (a key is the target's
            # (uuid, listed as an entity) pair: its id and class).
            read_keys = np.array([target_id * 2 + (0 if as_entity else 1) for identity, as_entity in facts
                                  if (target_id := self._target_ids.get(identity)) is not None], dtype=np.int64)
            kept = np.unique(np.concatenate((previous.cell_target[kept_cells], previous.side_target[kept_sides])))
            kept = kept[~np.isin(previous.target_key[kept], read_keys)]
            columns = _joined_columns(columns, _kept_columns(previous, kept))
            # The kept rows, re-indexed; a target no longer listed loses them.
            remap = np.full(len(previous.uuids), -1, dtype=np.int64)
            remap[kept] = len(listed) + np.arange(kept.size, dtype=np.int64)
            for index, (identity, as_entity, _) in enumerate(listed):
                held = previous.targets.get((identity, as_entity))
                if held is not None:
                    remap[held] = index
            old_cells = np.column_stack((previous.cell_x, previous.cell_y, remap[previous.cell_target],
                                         previous.cell_kind, previous.cell_z)).astype(np.int64).reshape(-1, 5)[kept_cells]
            old_sides = np.column_stack((previous.side_x, previous.side_y, previous.across_x, previous.across_y,
                                         previous.across_tile, previous.across_optical, previous.across_propagation,
                                         remap[previous.side_target], previous.side_position_x,
                                         previous.side_position_y, previous.side_z)).astype(np.int64).reshape(-1, 11)[kept_sides]
            cell_array = np.concatenate((old_cells[old_cells[:, 2] >= 0], cell_array))
            side_array = np.concatenate((old_sides[old_sides[:, 7] >= 0], side_array))
        return _contact_table_value(box, columns, cell_array, side_array)

    def _concealment(self, views: Sequence[ObserverView], worlds: Mapping[int, SettlementWorld], passives: Mapping[UUID, int],
                     exposed: Mapping[UUID, FrozenSet[UUID]]) -> List[ViewConcealment]:
        """Notice: every hidden thing a view reaches that its knowers don't know is noticed when its passive
        Perception meets the DC or it is in plain view (`notices`), or when a fact of this settlement
        exposes it (a trap firing). Hidden traps and hazards are found on the hazard owners it sees, hidden
        objects (their presence or what they do) on the concealed object hosts it sees. Every notice is
        decided, then written in one `GridMap.record_concealment`, before any stage reads; a view then
        re-observes the hidden things it came to know since it last settled (its own notices and its
        party's)."""
        frames, host_frames = [], []
        for view in views:
            world = worlds[view.z]
            if world.hazard_owner.size:
                cell_rows = frame_index(world.hazard_x, world.hazard_y, view.origin)
                frames.append((cell_rows, np.unique(world.hazard_owner[(cell_rows != OFF) & view.seen_frame[cell_rows]])))
            else:
                frames.append((world.hazard_owner, world.hazard_owner))
            if world.object_host_owner.size:
                host_rows = frame_index(world.object_host_x, world.object_host_y, view.origin)
                host_frames.append(np.unique(world.object_host_owner[(host_rows != OFF) & view.seen_frame[host_rows]]))
            else:
                host_frames.append(world.object_host_owner)
        writes: Dict[UUID, Tuple[ConcealmentHolder, Concealment]] = {}
        noticed: List[Set[UUID]] = [set() for _ in views]
        for index, (view, (_, reaching), hosts) in enumerate(zip(views, frames, host_frames)):
            world = worlds[view.z]
            hidden = world.hazard_concealments
            owner = _observer(view.key)
            passive, exposing = passives[owner.uuid], exposed.get(owner.uuid, frozenset())
            candidates = [holder for owner_index in reaching.tolist() for holder in hidden[owner_index]]
            candidates += [holder for host_index in hosts.tolist()
                           for holder in world.object_hosts[host_index].concealment_holders()
                           if holder.concealment is not None and holder.concealment.aspect in NOTICED_ON_OBJECTS]
            for holder in candidates:
                written = writes.get(holder.uuid)
                record = written[1] if written is not None else holder.concealment
                if record is None or knows(record, owner.faction, owner.uuid):
                    continue
                if notices(record, passive) or holder.uuid in exposing:
                    writes[holder.uuid] = (holder, with_knowers(record, (knower_key(record, owner.faction, owner.uuid),)))
                    noticed[index].add(holder.uuid)
        if writes:
            get_map().record_concealment(tuple(writes.values()))
        # Each owner's cells are one run of the concatenated owner cells (`GridMap.hazard_owners`).
        starts_of = {z: np.searchsorted(world.hazard_owner, np.arange(len(world.hazard_concealments) + 1))
                     for z, world in worlds.items()}
        result = []
        for index, (view, (cell_rows, reaching)) in enumerate(zip(views, frames)):
            world = worlds[view.z]
            hidden, self_hidden = world.hazard_concealments, world.hazard_self_hidden
            starts = starts_of[view.z]
            owner = _observer(view.key)
            owner_known = np.ones(reaching.size, dtype=bool)
            known: Set[UUID] = set()
            marks: Set[Position] = set()
            for row, owner_index in enumerate(reaching.tolist()):
                for holder in hidden[owner_index]:
                    if knows(holder.concealment, owner.faction, owner.uuid):
                        known.add(holder.uuid)
                        if holder.uuid not in view.field.known_concealed:
                            run = slice(starts[owner_index], starts[owner_index + 1])
                            seen = cell_rows[run] != OFF
                            marks.update((x, y, world.z) for x, y in zip(
                                world.hazard_x[run][seen].tolist(), world.hazard_y[run][seen].tolist()))
                    elif self_hidden[owner_index]:
                        owner_known[row] = False
            result.append(ViewConcealment(cell_rows, reaching, owner_known, frozenset(known), frozenset(marks),
                                          frozenset(noticed[index])))
        return result

    def _publish_cells(self, view: ObserverView, world: SettlementWorld, passive: int,
                       resolved: ResolvedContacts, known: ViewConcealment) -> Tuple[CellLayer, Optional[Box]]:
        """Hazards, cells, seen cells and contacts of one view, published on its Senses.
        Returns the visible cells it published before, and the box outside which its published
        cells and seen cells are the ones before (None: they may differ anywhere)."""
        senses, origin = self.senses_by_observer[view.key], view.origin
        observer_uuid = view.key
        entities, objects, _, _, _ = resolved
        window = view.field.window
        # Each published layer that held is kept (the same object): a stage that did not run, or
        # ran to the same values, changes nothing downstream.
        z = world.z
        published = senses.cells.get(z, NO_CELLS)
        same_window = (published.visible.x0, published.visible.y0) == window[:2] and \
            published.visible.values.shape == (window[2] - window[0] + 1, window[3] - window[1] + 1)

        def kept_layer(values: np.ndarray, layer: CellLayer) -> CellLayer:
            if same_window and np.array_equal(layer.values, values):
                return layer
            return CellLayer(window[0], window[1], values)
        relit = view.relit if same_window else None
        if view.lit_kept and same_window:
            visible, light, eligibility = published.visible, published.light, published.eligibility
        elif relit is not None:
            # The optical view and its frames changed at most at the re-lit cells: each layer is the
            # published one with those cells' values, kept when they are the same (as `kept_layer`).
            at = (relit.x - window[0], relit.y - window[1])

            def kept_cells(values: np.ndarray, layer: CellLayer) -> CellLayer:
                if np.array_equal(layer.values[at], values):
                    return layer
                patched = layer.values.copy()
                patched[at] = values
                return CellLayer(window[0], window[1], patched)
            visible = kept_cells(relit.visible, published.visible)
            light = kept_cells(relit.light, published.light)
            eligibility = kept_cells(relit.eligibility, published.eligibility)
        else:
            light_frame = np.zeros(OFF + 1, dtype=np.uint8)
            light_frame[view.optical.rows] = view.optical.light
            eligibility_frame = np.zeros(OFF + 1, dtype=np.uint8)
            eligibility_frame[view.optical.rows] = view.optical.eligibility
            visible = kept_layer(window_of(view.seen_frame, origin, window), published.visible)
            light = kept_layer(window_of(light_frame, origin, window), published.light)
            eligibility = kept_layer(window_of(eligibility_frame, origin, window), published.eligibility)
        # With no visible hazard owners there is no frame to scatter or mask.
        # A formerly hazardous window must still publish its cleared cells.
        cell_rows, reaching = known.cell_rows, known.reaching
        if not reaching.size:
            hazard = (published.hazard if same_window and not published.hazard.values.any() else
                      CellLayer(window[0], window[1], np.zeros(
                          (window[2] - window[0] + 1, window[3] - window[1] + 1), dtype=bool)))
        else:
            # Each reached owner states its rule once per observer. Hidden
            # conditions count only for observers who know them.
            hazard_frame = np.zeros(OFF + 1, dtype=bool)
            hazardous = np.zeros(len(world.hazard_owners), dtype=bool)
            hazardous[reaching] = [bool(owner_known) and world.hazard_owners[owner].is_hazardous_for(observer_uuid)
                                   for owner, owner_known in zip(reaching.tolist(), known.owner_known.tolist())]
            hazard_frame[cell_rows[hazardous[world.hazard_owner]]] = True
            hazard_frame[OFF] = False
            hazard_frame &= view.seen_frame
            hazard = kept_layer(window_of(hazard_frame, origin, window), published.hazard)
        if (visible is published.visible and light is published.light and eligibility is published.eligibility
                and hazard is published.hazard):
            cells = published
        else:
            cells = PerceivedCells(visible, light, eligibility, hazard)
        before_visible = published.visible
        seen = senses.seen.get(z, NO_CELLS_LAYER)
        if cells.visible is not before_visible:
            sx0, sy0, sx1, sy1 = seen.box
            if relit is not None and sx0 <= window[0] and sy0 <= window[1] and window[2] <= sx1 and window[3] <= sy1:
                # The seen cells hold every published visible cell, and the visible cells changed at most
                # at the re-lit ones: the newly seen are among those.
                gx, gy = relit.x - sx0, relit.y - sy0
                newly = relit.visible & ~seen.values[gx, gy]
                if newly.any():
                    grown = seen.values.copy()
                    grown[gx[newly], gy[newly]] = True
                    senses.seen = {**senses.seen, z: CellLayer(sx0, sy0, grown)}
            else:
                seen_box = window if not seen.values.size else union_box(seen.box, window)
                senses.seen = {**senses.seen, z: CellLayer(seen_box[0], seen_box[1], embed(seen, seen_box, np.dtype(bool))
                                        | embed(cells.visible, seen_box, np.dtype(bool)))}
        # The squares touched are known (remembered as seen) in any light, so a creature can step into them.
        touched = window_of((view.felt_frame & TOUCH_BIT) != 0, origin, window)
        seen = senses.seen.get(z, NO_CELLS_LAYER)
        if touched.any() and not (seen.values.size and window[0] >= seen.box[0] and window[1] >= seen.box[1]
                                  and window[2] <= seen.box[2] and window[3] <= seen.box[3]
                                  and np.all(layer_window(seen, window)[touched])):
            seen_box = window if not seen.values.size else union_box(seen.box, window)
            senses.seen = {**senses.seen, z: CellLayer(seen_box[0], seen_box[1], embed(seen, seen_box, np.dtype(bool))
                                    | embed(CellLayer(window[0], window[1], touched), seen_box, np.dtype(bool)))}
        # Perception is committed before fixtures are observed: an observation reads the new contacts.
        senses.position = origin
        if senses.cells.get(z) is not cells:
            senses.cells = {**senses.cells, z: cells}
        senses._last_passive_perception = passive
        senses._last_sense_modes_key = senses.compute_sense_modes_key()
        senses._last_visual_access = senses.visual_access.normalized_score
        within = ((int(relit.x.min()), int(relit.y.min()), int(relit.x.max()), int(relit.y.max()))
                  if relit is not None and hazard is published.hazard else None)
        return before_visible, within

    def _boundary_surface_contacts(self, views: Sequence[ObserverView], table: ContactTable,
                                   observers: np.ndarray, rows: np.ndarray, truesight: np.ndarray,
                                   see_invisible: np.ndarray,
                                   ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[Dict[int, Box]]]:
        """Side evidence of tall boundaries at their material's height (`boundary_surface_sight` samples), judged
        like every route: `route_sight` and `lit_view` per sample level, the light of the real incident receiver
        floor (no air cell becomes a Tile or a visible floor), and the one reveal rule for an invisible target.
        Also each view's read columns per target key (`boundary_surface_sight`), the target's dependencies."""
        grid = get_map()
        surface_targets = np.asarray([index for identity in grid.boundary_surface_ids()
                                      if (index := table.targets.get((identity, False))) is not None], dtype=np.int64)
        special = np.isin(table.side_target[rows], surface_targets)
        visual = np.zeros(len(rows), dtype=bool)
        masks = np.zeros(len(rows), dtype=np.uint8)
        reads: List[Dict[int, Box]] = [{} for _ in views]
        for observer, view in enumerate(views):
            if not view.optical_radius:
                continue
            members = np.flatnonzero((observers == observer) & special)
            if not members.size:
                continue
            targets = [(table.uuids[table.side_target[row]],
                        (int(table.side_x[row]), int(table.side_y[row]), int(table.side_z[row])))
                       for row in rows[members]]
            owners, points, target_reads = grid.boundary_surface_sight(view.origin, view.z, targets,
                                                                       view.optical_radius)
            for index, read in target_reads.items():
                key = int(table.side_target_key[rows[members[index]]])
                reads[observer][key] = union_box(reads[observer][key], read) if key in reads[observer] else read
            if not len(points):
                continue
            light = frame_of(grid.cell_light[view.z], view.origin)
            # One pass over every sample, each at its own height; a sample whose line can read obscurement is judged
            # with its level's route lines (one group per level), as the field's routes are.
            lowest, highest = min(view.origin[2], int(points[:, 2].min())), max(view.origin[2], int(points[:, 2].max()))
            obscured = any(lowest <= z <= highest and layer.values.any() for z, layer in grid.cell_obscurement.items())
            clear = np.zeros(OFF + 1, dtype=np.uint8)
            groups = [np.flatnonzero(points[:, 2] == level) for level in np.unique(points[:, 2])] if obscured \
                else [np.arange(len(points))]
            for subset in groups:
                rows_at = frame_index(points[subset, 0], points[subset, 1], view.origin)
                order = np.argsort(rows_at, kind="stable")
                subset, rows_at = subset[order], rows_at[order]
                routes = _line_routes(view.origin, points[subset])
                lines, plane, along = None, clear, clear[:0]
                if obscured:
                    along_layers = tuple(grid.cell_obscurement.get(z, NO_CELLS_LAYER) for z in routes.levels)
                    along = np.concatenate([frame_of(layer, view.origin) for layer in along_layers])
                    plane = frame_of(grid.cell_obscurement.get(int(points[subset[0], 2]), NO_CELLS_LAYER), view.origin)
                    if along.any() or plane.any():
                        lines = _route_lines(routes, _obscured_box(along_layers, view.field.window))
                vertical = np.abs(points[subset, 2] - view.origin[2]) * BAND_FEET
                sight = route_sight(routes, lines, view.modes, view.ordinary_sight, view.exists_frame, plane, along)
                kept = view.exists_frame[rows_at]
                seen = np.zeros(len(subset), dtype=bool)
                seen[kept] = lit_rows(sight, light) != UNSEEN
                eligibility = np.zeros(len(subset), dtype=np.uint8)
                eligibility[kept] = sight.eligibility
                distance = np.maximum(FRAME_DISTANCE_FEET[rows_at], vertical)
                chosen = members[owners[subset]]
                invisible = table.invisible[table.side_target[rows[chosen]]]
                seen &= ~invisible | _reveals(truesight[observer], see_invisible[observer], distance)
                visual[chosen[seen]] = True
                np.bitwise_or.at(masks, chosen[seen], ELIGIBLE_SENSE_BITS[eligibility[seen]])
        return special, visual, masks, reads

    def _contacts(self, views: Sequence[ObserverView], table: ContactTable, passives: Sequence[int],
                  changed: Sequence[Optional[np.ndarray]], shared: SharedValues,
                  ) -> Tuple[List[ResolvedContacts], List[Dict[int, Box]]]:
        """Every view's entity and object contacts, as evidence rows over the settlement's table.

        A target's contact is a function of the observer's view and of that target's rows (its
        cells or side and its facts). For a view with changed target keys (its view and passive
        perception having held), only those targets' rows are resolved again and every other row
        is the published one; a view without them resolves every row. All views' (observer, row)
        pairs are resolved as one set of arrays: the per-target rules (hiding, invisibility,
        boundary evidence) are masks; Python runs per resolved (observer, target) and per changed
        contact. A row is kind, uuid halves, x, y, visual, senses, target key."""
        grid = get_map()
        count = len(views)
        observers = np.arange(count, dtype=np.int64)
        # The (observer, table row) pairs resolved now; equal changed sets select their rows once.
        selected_rows: Dict[bytes, Tuple[np.ndarray, np.ndarray]] = {}
        every = (np.arange(table.cell_target.size), np.arange(table.side_target.size))
        parts = []
        for keys in changed:
            if keys is None:
                parts.append(every)
                continue
            memo = keys.tobytes()
            rows_of = selected_rows.get(memo)
            if rows_of is None:
                rows_of = selected_rows[memo] = (np.flatnonzero(np.isin(table.cell_target_key, keys)),
                                                 np.flatnonzero(np.isin(table.side_target_key, keys)))
            parts.append(rows_of)
        cell_obs = np.repeat(observers, [cells.size for cells, _ in parts])
        side_obs = np.repeat(observers, [sides.size for _, sides in parts])
        cell_rows = np.concatenate([cells for cells, _ in parts]).astype(np.int64)
        side_rows = np.concatenate([sides for _, sides in parts]).astype(np.int64)
        origin_x = np.array([view.origin[0] for view in views], dtype=np.int64)
        origin_y = np.array([view.origin[1] for view in views], dtype=np.int64)
        receiver_z = np.array([view.z for view in views], dtype=np.int64)
        vertical_feet = np.array([abs(view.z-view.origin[2])*5 for view in views], dtype=np.int64)
        seen = np.stack([view.seen_frame for view in views]).reshape(-1)
        established = np.stack([view.senses_frame for view in views]).reshape(-1)
        felt = np.stack([view.felt_frame for view in views]).reshape(-1)

        def frame(obs: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
            """Each pair's frame row and its index in the stacked frames."""
            rows = frame_index(xs, ys, (origin_x[obs], origin_y[obs]))
            return rows, obs * (OFF + 1) + rows

        def sense_range(sense: SensesType) -> np.ndarray:
            return np.array([view.modes.get(sense, -1) for view in views], dtype=np.int64)
        truesight, see_invisible = sense_range(SensesType.TRUESIGHT), sense_range(SensesType.SEE_INVISIBLE)

        def reveals(obs: np.ndarray, rows: np.ndarray) -> np.ndarray:
            return _reveals(truesight[obs], see_invisible[obs], np.maximum(FRAME_DISTANCE_FEET[rows], vertical_feet[obs]))

        passive = np.array(passives, dtype=np.int64)
        own_index = np.array([table.entity_index.get(view.key, -1) for view in views], dtype=np.int64)
        # Cell rows: the cell's own evidence.
        cell_x, cell_y = table.cell_x[cell_rows], table.cell_y[cell_rows]
        cell_kind, cell_target = table.cell_kind[cell_rows], table.cell_target[cell_rows]
        rows, at = frame(cell_obs, cell_x, cell_y)
        cell_visual = seen[at] & (reveals(cell_obs, rows) | ~table.invisible[cell_target])
        # Touch counts only where sight does not establish the contact, and never for an invisible target.
        cell_mask = (np.where(cell_visual, established[at], 0)
                     | np.where(table.invisible[cell_target] | cell_visual, felt[at] & UNTOUCHED, felt[at]))
        cell_on_floor = table.cell_z[cell_rows] == receiver_z[cell_obs]
        side_on_floor = table.side_z[side_rows] == receiver_z[side_obs]
        # Contacts retain their real owner position. Existing physical bands
        # may also provide evidence on another receiver floor.
        for z in np.unique(receiver_z):
            cell_members = np.flatnonzero((receiver_z[cell_obs] == z) & ~cell_on_floor
                                         & (cell_kind == ROW_OBJECT))
            for member in cell_members:
                placement = grid.get_object_placement(table.uuids[cell_target[member]])
                if placement is not None:
                    cell_on_floor[member] = int(z)+1 in placement.band_heights(
                        (int(cell_x[member]), int(cell_y[member]), int(table.cell_z[cell_rows[member]])))
            side_members = np.flatnonzero((receiver_z[side_obs] == z) & ~side_on_floor)
            for member in side_members:
                row = side_rows[member]
                placement = grid.get_object_placement(table.uuids[table.side_target[row]])
                if placement is not None:
                    side_on_floor[member] = int(z)+1 in placement.band_heights(
                        (int(table.side_x[row]), int(table.side_y[row]), int(table.side_z[row])))
        cell_keep = (cell_on_floor & (table.stealth[cell_target] < passive[cell_obs]) & (cell_visual | (cell_mask != 0))
                     & ~((cell_kind == ROW_ENTITY) & (cell_target == own_index[cell_obs])))
        # Side rows: a side is reached from its owner Tile, and from across unless the far Tile's
        # exit layer blocks the channel.
        side_target = table.side_target[side_rows]
        own_rows, own = frame(side_obs, table.side_x[side_rows], table.side_y[side_rows])
        across_rows, across = frame(side_obs, table.across_x[side_rows], table.across_y[side_rows])
        own_optical = seen[own]
        hidden = table.invisible[side_target]
        own_felt = felt[own]
        across_tile = table.across_tile[side_rows]
        across_tile = np.stack([view.exists_frame for view in views]).reshape(-1)[across]
        across_optical = seen[across] & across_tile & table.across_optical[side_rows]
        across_felt = felt[across]
        across_propagation = (across_felt != 0) & across_tile & table.across_propagation[side_rows]
        visual_own = own_optical & (reveals(side_obs, own_rows) | ~hidden)
        visual_across = across_optical & (reveals(side_obs, across_rows) | ~hidden)
        side_visual = visual_own | visual_across
        # Touch counts only where sight does not establish the contact, and never for an invisible target.
        own_felt = np.where(hidden | side_visual, own_felt & UNTOUCHED, own_felt)
        across_felt = np.where(hidden | side_visual, across_felt & UNTOUCHED, across_felt)
        side_mask = (np.where(visual_own, established[own], 0) | np.where(visual_across, established[across], 0)
                     | np.where(own_optical | (own_felt != 0), own_felt, 0)
                     | np.where(across_optical | across_propagation, across_felt, 0))
        surface_reads: List[Dict[int, Box]] = [{} for _ in views]
        if grid.boundary_surface_ids():
            surface_rows, surface_keep, surface_mask, surface_reads = self._boundary_surface_contacts(
                views, table, side_obs, side_rows, truesight, see_invisible)
            material = side_on_floor.copy()
            for member in np.flatnonzero(surface_rows):
                row = side_rows[member]
                placement = grid.get_object_placement(table.uuids[table.side_target[row]])
                material[member] = placement.fills_band(
                    (int(table.side_x[row]), int(table.side_y[row]), int(table.side_z[row])),
                    int(receiver_z[side_obs[member]]) + 1)
            # A wall over open air is seen through its material from its outer side and through its floors from its
            # inner side, as an ordinary wall: both kinds of evidence count. A tall surface's floors never show it.
            open_air = grid.open_air_surface_ids()
            floors_count = surface_rows & np.isin(side_target, np.asarray(
                [table.targets[(identity, False)] for identity in open_air if (identity, False) in table.targets],
                dtype=np.int64)) if open_air else np.zeros_like(surface_rows)
            floor_visual, floor_mask, floor_on = side_visual, side_mask, side_on_floor
            side_visual = np.where(surface_rows, surface_keep, side_visual) | (floors_count & floor_visual)
            nonvisual = np.where(material, side_mask & (BLINDSIGHT_BIT | TREMORSENSE_BIT | TOUCH_BIT), 0)
            side_mask = np.where(surface_rows, surface_mask | nonvisual, side_mask) | np.where(floors_count, floor_mask, 0)
            side_on_floor = np.where(surface_rows, material | surface_keep, side_on_floor) | (floors_count & floor_on)
        side_keep = side_on_floor & (table.stealth[side_target] < passive[side_obs]) & (side_visual | (side_mask != 0))
        # Observability is the target's own rule, asked once per kept (observer, target).
        targets = max(len(table.blocks), 1)
        cell_pairs, side_pairs = cell_obs * targets + cell_target, side_obs * targets + side_target
        kept_pairs = np.unique(np.concatenate((cell_pairs[cell_keep], side_pairs[side_keep])))
        hidden_pairs = [pair for pair, obs, target in zip(kept_pairs.tolist(), (kept_pairs // targets).tolist(),
                                                          (kept_pairs % targets).tolist())
                        if not table.blocks[target].is_observable_to(views[obs].key)]
        if hidden_pairs:
            cell_keep &= ~np.isin(cell_pairs, hidden_pairs)
            side_keep &= ~np.isin(side_pairs, hidden_pairs)
        halves = table.uuid_halves.astype(np.int64)
        resolved_cells = np.column_stack((cell_kind, halves[cell_target], cell_x, cell_y, cell_visual, cell_mask,
                                          table.target_key[cell_target], table.cell_z[cell_rows])).astype(np.int64).reshape(-1, 9)[cell_keep]
        resolved_sides = np.column_stack((np.full(side_rows.size, ROW_SIDE), halves[side_target],
                                          table.side_position_x[side_rows], table.side_position_y[side_rows],
                                          side_visual, side_mask, table.target_key[side_target], table.side_z[side_rows]
                                          )).astype(np.int64).reshape(-1, 9)[side_keep]
        cell_uuids, side_uuids = table.uuid_objects[cell_target[cell_keep]], table.uuid_objects[side_target[side_keep]]
        cell_obs, side_obs = cell_obs[cell_keep], side_obs[side_keep]
        # Explicit construction knowledge is not visual sight or truesight.
        # Only the declaring creator receives this otherwise invisible contact.
        known: List[Tuple[int, int, UUID, Position]] = []
        for obs, view in enumerate(views):
            observer_uuid = view.key
            for identity in grid.get_known_object_candidates(observer_uuid):
                subject = BaseBlock.get(identity)
                placement = grid.get_object_placement(identity)
                if subject is not None and placement is not None and subject.is_object_known_to(observer_uuid):
                    known.append((obs, len(known), identity, placement.position))
        known_rows = np.zeros((len(known), 9), dtype=np.int64)
        known_obs = np.array([obs for obs, _, _, _ in known], dtype=np.int64)
        known_uuids = np.empty(len(known), dtype=object)
        if known:
            known_rows[:, 0] = ROW_KNOWN
            known_rows[:, 1:3] = np.array([(identity.int >> 64, identity.int & UUID_LOW)
                                           for _, _, identity, _ in known], dtype=np.uint64).astype(np.int64)
            known_rows[:, 3:5] = [position[:2] for _, _, _, position in known]
            known_rows[:, 8] = [position[2] for _, _, _, position in known]
            known_rows[:, 7] = [self._target_key(identity, False) for _, _, identity, _ in known]
            known_uuids[:] = [identity for _, _, identity, _ in known]
        # The published rows; a view with changed keys keeps those of its unchanged targets.
        previous_rows = np.concatenate([view.field.contact_rows for view in views]).reshape(-1, 9)
        previous_uuids = np.concatenate([view.field.contact_uuids for view in views])
        previous_obs = np.repeat(observers, [view.field.contact_rows.shape[0] for view in views])
        key_space = int(max(previous_rows[:, 7].max(initial=0), table.target_key.max(initial=0),
                            known_rows[:, 7].max(initial=0))) + 1
        full = np.array([keys is None for keys in changed], dtype=bool)
        changed_pairs = np.concatenate([obs * key_space + keys for obs, keys in enumerate(changed)
                                        if keys is not None] or [np.zeros(0, dtype=np.int64)])

        def is_changed(obs: np.ndarray, keys: np.ndarray, kinds: np.ndarray) -> np.ndarray:
            """Rows resolved now: a full view's, a changed target's, and construction knowledge."""
            return full[obs] | np.isin(obs * key_space + keys, changed_pairs) | (kinds == ROW_KNOWN)
        compared = is_changed(previous_obs, previous_rows[:, 7], previous_rows[:, 0])
        kept = ~compared
        merged = np.concatenate((previous_rows[kept], resolved_cells, known_rows, resolved_sides))
        merged_uuids = np.concatenate((previous_uuids[kept], cell_uuids, known_uuids, side_uuids))
        merged_obs = np.concatenate((previous_obs[kept], cell_obs, known_obs, side_obs))
        merged_known = np.concatenate((np.zeros(int(kept.sum()) + resolved_cells.shape[0], dtype=np.int64),
                                       np.array([order for _, order, _, _ in known], dtype=np.int64),
                                       np.zeros(resolved_sides.shape[0], dtype=np.int64)))
        # Evidence order per view: cells x-major, within a cell entities then objects each in str
        # order (the cell's own order), construction knowledge, sides by target. str(uuid) order is
        # the order of the 128-bit value: the halves compare unsigned.
        kind = merged[:, 0]
        is_cell, is_side = kind <= ROW_OBJECT, kind == ROW_SIDE
        category = np.where(is_cell, 0, np.where(is_side, 2, 1))
        unsigned = (merged[:, 1:3].view(np.uint64) ^ np.uint64(1 << 63)).view(np.int64)
        first = np.where(is_cell, merged[:, 3], np.where(is_side, 0, merged_known))
        second = np.where(is_cell, merged[:, 4], 0)
        within = np.where(is_cell, kind, 0)
        order = np.lexsort((unsigned[:, 1], unsigned[:, 0], within, second, first, category, merged_obs))
        merged, merged_uuids, merged_obs = merged[order], merged_uuids[order], merged_obs[order]
        # The resolved rows against the published rows of the same targets: a target whose rows all
        # held keeps its contact.
        resolved = is_changed(merged_obs, merged[:, 7], merged[:, 0])
        new_changed = np.zeros(merged.shape[0], dtype=bool)
        old_changed = np.zeros(previous_rows.shape[0], dtype=bool)
        now = _row_identity(merged_obs[resolved], merged[resolved])
        before = _row_identity(previous_obs[compared], previous_rows[compared])
        new_changed[resolved], old_changed[compared] = _changed_rows(now, before)
        return _contact_maps(views, merged, merged_uuids, merged_obs, new_changed,
                             previous_rows, previous_uuids, previous_obs, old_changed, shared), surface_reads

    @staticmethod
    def _open_channels(grid, position: Position, direction: CardinalDirection) -> Tuple[WorldEdgeChannel, ...]:
        """Channels on which a side is reached from across it: those the far Tile's exit layer does not block."""
        dx, dy = DELTAS[direction]
        blocked: Set[WorldEdgeChannel] = set()
        for identity in grid.boundary_side_objects((position[0] + dx, position[1] + dy, position[2]), OPPOSITE[direction]):
            block = BaseBlock.get(identity)
            structure = block.get_boundary_structure() if block is not None else None
            if structure is not None:
                blocked.update(structure.blocked_channels)
        return tuple(channel for channel in CHANNELS if channel not in blocked)

    def _volume_sight(self, view: ObserverView, world: SettlementWorld,
                      ) -> VolumeSights:
        """Each seen volume's visible geometry, its upper surfaces and the routes it grants.

        First-surface sight establishes a volume. Its geometry may be viewed from
        another camera, but physical walls and every other obscuring owner still
        clip it; ground and actor sight stay the optical view's.
        """
        optical = view.optical
        if not optical.surface_rows.size:
            return {}, {}, set()
        grid = get_map()
        origin, modes = view.origin, view.modes
        z = world.z
        surface_set = optical.surface_rows
        light = frame_of(world.light.layer, origin)
        exists = frame_of(world.exists, origin)
        candidates = np.zeros(OFF + 1, dtype=bool)
        candidates[view.field.routes.rows] = True
        frame = frame_box(origin)
        owner_frames = {owner_uuid: frame_of(layer, origin) for owner_uuid, layer in world.obscurement_owners
                        if boxes_intersect(layer.box, frame)}
        sights: Dict[UUID, FrozenSet[Position]] = {}
        upper: Dict[UUID, Tuple[VolumeSurfaceSight, ...]] = {}
        providers_of: Dict[UUID, Dict[UUID, FrozenSet[Position]]] = {}
        grants: Set[Position] = set()
        owners = [owner_uuid for owner_uuid, own in owner_frames.items() if own[surface_set].any()
                  and grid.get_spatial_condition(owner_uuid) is not None]
        for owner_uuid in owners:
            condition = grid.get_spatial_condition(owner_uuid)
            assert condition is not None
            own = owner_frames[owner_uuid]
            others = np.zeros(OFF + 1, dtype=np.uint8)
            for other_uuid, other in owner_frames.items():
                if other_uuid != owner_uuid:
                    others |= other
            at_entrance = own[surface_set] != 0
            entrance_light = optical.surface_light_rows[at_entrance]
            entrance_eligibility = optical.surface_eligibility[at_entrance]
            established = bool(((entrance_eligibility & SPECIAL) != 0).any() or (
                ((entrance_eligibility & PLAIN) != 0) & exists[entrance_light]
                & (light[entrance_light] > LightLevel.DARKNESS.value)).any())
            footprint = grid.condition_footprint(owner_uuid, z)
            assert footprint is not None
            occupied_x, occupied_y = np.nonzero(footprint.values)
            occupied_x, occupied_y = occupied_x + footprint.x0, occupied_y + footprint.y0
            suppressed = [cell[:2] for suppression in condition.spatial_suppressions for cell in suppression.positions if cell[2] == z]
            if suppressed:
                # Geometry is the footprint and the suppressed cells, sorted (x, y).
                everything = np.unique(np.concatenate((np.column_stack((occupied_x, occupied_y)),
                                                       np.array(suppressed, dtype=np.int64).reshape(-1, 2))), axis=0)
                xs, ys = everything[:, 0], everything[:, 1]
                in_footprint = _gather(footprint.values, footprint.box, everything)
            else:
                xs, ys = occupied_x, occupied_y
                in_footprint = np.ones(occupied_x.size, dtype=bool)
            observation = condition.get_spatial_observation(set(), observer_uuid=view.key)
            sphere = observation.area_geometry if observation is not None else None
            rows = frame_index(xs, ys, origin)
            in_view = candidates[rows]
            surfaces: Dict[Position, VolumeSurfaceSight] = {}
            dependencies: Set[Position] = set()
            # A sphere's top is measured from its anchor's support (its centre's Z); an unsupported anchor shows none.
            if isinstance(sphere, SpherePresentationGeometry) and grid.has_tile(*sphere.center):
                near = ~in_view & in_footprint & ((xs - origin[0]) ** 2 + (ys - origin[1]) ** 2
                                                  < support_reach_squared(view.optical_radius))
                shown, read = grid.volume_surface_sight(origin, list(zip(xs[near].tolist(), ys[near].tolist())),
                                                        sphere.center, sphere.radius_feet)
                # Tested routes are dependencies even when rejected: a remote door closing OR reopening, or a floor
                # laid above, must update this surface sight.
                dependencies |= read
                surfaces.update({position: VolumeSurfaceSight(position=position, lower_height_planes=planes)
                                 for position, planes in shown.items()})
            tested = in_view.copy()
            if surfaces:
                tested |= _cells_mask(surfaces, (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), z)[
                    xs - int(xs.min()), ys - int(ys.min())]
            visible: FrozenSet[Position] = frozenset()
            upper_rows: List[VolumeSurfaceSight] = []
            if tested.any() and established:
                picked = rows[tested]
                picked_x, picked_y = xs[tested], ys[tested]
                routes = _frame_lines(origin, picked_x, picked_y)
                codes = own[routes]
                inside = codes != 0
                enters = inside.any(axis=1)
                entry = inside.argmax(axis=1)
                line = np.arange(picked.size)
                dark = (codes[line, entry] & MAGICAL_DARKNESS_BIT) != 0
                light_rows = routes[line, np.where(dark & (entry > 0), entry - 1, entry)]
                crossed = np.bitwise_or.reduce(others[routes], axis=1)
                eligibility = range_bits(modes, view.ordinary_sight, np.maximum(
                    FRAME_DISTANCE_FEET[picked], abs(z - origin[2]) * BAND_FEET)) & SURVIVORS[crossed]
                shown = enters & exists[light_rows] & (eligibility != 0) & (
                    ((eligibility & SPECIAL) != 0)
                    | (((eligibility & PLAIN) != 0) & (light[light_rows] > LightLevel.DARKNESS.value)))
                shown_cells = [(x, y, z) for x, y in zip(picked_x[shown].tolist(), picked_y[shown].tolist())]
                if surfaces:
                    upper_rows = [surfaces[cell] for cell in shown_cells if cell in surfaces]
                    shown_cells = [cell for cell in shown_cells if cell not in surfaces]
                visible = frozenset(shown_cells)
            if established:
                grants |= dependencies
            sights[owner_uuid] = visible
            if upper_rows:
                upper[owner_uuid] = tuple(upper_rows)
            providers_of[owner_uuid] = {row.provider_uuid: frozenset(row.positions)
                                        for row in condition.spatial_suppressions}
        touched = set(owners)
        for owner_uuid in owners:
            touched.update(providers_of[owner_uuid])
        volumes: Dict[UUID, FrozenSet[Position]] = {}
        for identity in touched:
            visible = sights.get(identity, frozenset())
            if identity in self.senses_by_observer[view.key].spatial_effects and grid.get_spatial_condition(identity) is not None:
                occupied = grid.get_spatial_condition_positions(identity)
                for owner_uuid in owners:
                    provided = providers_of[owner_uuid].get(identity)
                    if provided is not None:
                        visible = visible | (sights[owner_uuid] & provided & occupied)
            if visible:
                volumes[identity] = frozenset(visible)
        return volumes, upper, grants

    def _spatial_effect_observations(
        self, views: Sequence[ObserverView], sights: Sequence[VolumeSights], before_visible: Sequence[CellLayer],
        affected: Mapping[UUID, Optional[Set[Position]]],
        resolved: Sequence[ResolvedContacts], stack: VisibleStack, known_marks: Sequence[FrozenSet[Position]],
    ) -> List[Optional[EffectObservation]]:
        """Re-observe every view's fixtures on its newly visible and affected cells, in one pass over the
        stacked views: each spatial condition's footprint meets every view's re-observed cells at once,
        and a view asks only the conditions it meets. Hidden parts keep their last observation. Returns,
        per view, the touched owners and newly observed cells, before shared publication."""
        grid = get_map()
        conditions = grid.get_spatial_conditions()
        if not conditions and not any(self.senses_by_observer[view.key].spatial_effects for view in views):
            return [None] * len(views)
        box, now, before = stack.box, stack.after, stack.before
        z = views[0].z
        marks = np.zeros(now.shape, dtype=bool)
        named: Dict[FrozenSet[Position], np.ndarray] = {}
        everywhere = np.zeros(len(views), dtype=bool)
        for index, view in enumerate(views):
            cells = affected[view.key]
            if cells is None:
                everywhere[index] = True
            elif cells:
                key = frozenset(cells)
                mask = named.get(key)
                if mask is None:
                    mask = named[key] = _cells_mask(key, box, z)
                marks[index] = mask
            if known_marks[index]:
                # The hidden things it has just come to know are observed again where it sees them.
                marks[index] = marks[index] | _cells_mask(known_marks[index], box, z)
        reobserved = now & (everywhere[:, None, None] | ~before | marks)
        changed = reobserved | (before & ~now)
        any_reobserved = reobserved.any(axis=(1, 2)).tolist()
        any_changed = changed.any(axis=(1, 2)).tolist()
        affected_seen = (now & marks).any(axis=(1, 2)).tolist()
        surfaces_of: Dict[int, Set[Position]] = {}
        object_changes: Dict[UUID, List[int]] = {}
        object_contact_views: Set[int] = set()
        # The fixture stage reads the visible cells, the seen volumes and the cells the facts name: while
        # the first two held and no named cell is visible or a volume surface, the published fixtures
        # stand. An observation also reads the observer's contacts (a fixture's anchor) and what it knows
        # (`_concealment`): any contact change or a newly known hidden thing re-runs the stage.
        for index, (view, (volumes, upper, _), (_, _, _, _, contact_changes)) in enumerate(zip(views, sights, resolved)):
            surfaces = {position for positions in volumes.values() for position in positions}
            surfaces.update(row.position for rows in upper.values() for row in rows)
            cells = affected[view.key]
            if not (view.published and self.senses_by_observer[view.key].cells[view.z].visible is before_visible[index] and cells is not None
                    and contact_changes == (frozenset(), frozenset()) and not known_marks[index]
                    and volumes == view.field.volumes and upper == view.field.upper
                    and not affected_seen[index] and surfaces.isdisjoint(cells)):
                surfaces_of[index] = surfaces
                if contact_changes is not None and contact_changes[1]:
                    object_contact_views.add(index)
                    for identity in contact_changes[1]:
                        object_changes.setdefault(identity, []).append(index)
        # A published fixture is touched when it holds volume, upper-surface or suppression cells, or when
        # one of its cells changed.
        touched_of: Dict[int, Set[UUID]] = {}
        for index in surfaces_of:
            touched = touched_of[index] = set()
            for identity, previous in self.senses_by_observer[views[index].key].spatial_effects.items():
                if (previous.visible_volume_positions or previous.upper_volume_surfaces
                        or any(row.positions for row in previous.suppressions)):
                    touched.add(identity)
                elif any_changed[index] and previous.positions and _world_gather(z, changed[index], box, previous.positions).any():
                    touched.add(identity)
        # A footprint is observed on changed cells, volume surfaces or a changed object anchor's
        # remaining visible cells. Each footprint is read once against every observing view.
        live = [index for index, surfaces in surfaces_of.items()
                if any_reobserved[index] or surfaces or index in object_contact_views]
        candidates_of: Dict[int, Dict[UUID, Tuple[SpatialConditionOwner, Set[Position], Set[Position]]]] = {
            index: {} for index in live}
        if live:
            rows_of = np.array(live, dtype=np.int64)
            order_of = {index: order for order, index in enumerate(live)}
            reobserved_live = reobserved[rows_of]
            surface_masks = {order: _cells_mask(surfaces_of[index], box, z) for order, index in enumerate(live)
                             if surfaces_of[index]}
            for condition in conditions:
                footprint = grid.condition_footprint(condition.uuid, z)
                if footprint is None:
                    continue
                fx0, fy0, fx1, fy1 = footprint.box
                x0, y0, x1, y1 = max(fx0, box[0]), max(fy0, box[1]), min(fx1, box[2]), min(fy1, box[3])
                if x0 > x1 or y0 > y1:
                    continue
                inside_footprint = footprint.values[x0 - fx0:x1 - fx0 + 1, y0 - fy0:y1 - fy0 + 1]
                part = (slice(x0 - box[0], x1 - box[0] + 1), slice(y0 - box[1], y1 - box[1] + 1))
                hit_cells = inside_footprint & reobserved_live[:, part[0], part[1]]
                # An anchor contact can change while the effect's other visible cells hold.
                # Re-observe only this owner's visible footprint for those observers.
                if condition.anchor_kind is SpatialEffectAnchorKind.WORLD_OBJECT and condition.anchor_uuid is not None:
                    for index in object_changes.get(condition.anchor_uuid, ()):
                        hit_cells[order_of[index]] |= inside_footprint & now[index][part]
                for order, surface_mask in surface_masks.items():
                    index = live[order]
                    volumes, upper, _ = sights[index]
                    seen_on = now[index]
                    if condition.uuid in volumes or condition.uuid in upper:
                        seen_on = now[index] | _cells_mask(volumes.get(condition.uuid, frozenset()), box, z) | _cells_mask(
                            [row.position for row in upper.get(condition.uuid, ())], box, z)
                    hit_cells[order] |= inside_footprint & (surface_mask & seen_on)[part]
                orders, ox, oy = np.nonzero(hit_cells)
                if not orders.size:
                    continue
                shown = now[rows_of[orders], ox + part[0].start, oy + part[1].start].tolist()
                xs, ys = (ox + x0).tolist(), (oy + y0).tolist()
                bounds = np.searchsorted(orders, np.arange(len(live) + 1)).tolist()
                for order, index in enumerate(live):
                    low, high = bounds[order], bounds[order + 1]
                    if low == high:
                        continue
                    observed = [(x, y, z) for x, y in zip(xs[low:high], ys[low:high])]
                    candidates_of[index][condition.uuid] = (condition, set(observed), {
                        position for position, seen in zip(observed, shown[low:high]) if seen})
        return [EffectObservation(touched_of[index], candidates_of.get(index, {}),
                    CellLayer(box[0], box[1], reobserved[index])) if index in surfaces_of else None
                for index in range(len(views))]

    def _publish_spatial_effects(self, views: Sequence[ObserverView], sights: Sequence[VolumeSights],
            drafts: Sequence[Optional[EffectObservation]], grouped: Mapping[UUID, Sequence[int]],
            ) -> Dict[UUID, Dict[UUID, Optional[PerceivedSpatialEffect]]]:
        """Merge receiver-plane evidence, then observe and publish each owner once."""
        results = {}
        for observer_uuid, indexes in grouped.items():
            active = [drafts[index] for index in indexes if drafts[index] is not None]
            if not active:
                results[observer_uuid] = {}
                continue
            view = views[indexes[0]]
            senses, owner = self.senses_by_observer[view.key], _observer(view.key)
            reobserved = {views[index].z: drafts[index].reobserved for index in indexes if drafts[index] is not None}
            touched = set().union(*(draft.touched for draft in active))
            candidates = {}
            volumes, upper = {}, {}
            for index in indexes:
                seen_volumes, seen_upper, _ = sights[index]
                for identity, cells in seen_volumes.items():
                    volumes.setdefault(identity, set()).update(cells)
                for identity, rows in seen_upper.items():
                    upper.setdefault(identity, []).extend(rows)
            for draft in active:
                for identity, (condition, observed, visible) in draft.candidates.items():
                    if identity not in candidates:
                        candidates[identity] = (condition, set(observed), set(visible))
                    else:
                        candidates[identity][1].update(observed)
                        candidates[identity][2].update(visible)

            def is_visible(position: Position) -> bool:
                return cell_visible(senses.cells, position)

            observations: Dict[UUID, PerceivedSpatialEffect] = {}
            for condition, observed_positions, observed_visible in candidates.values():
                if not knows(condition.concealment, owner.faction, owner.uuid):
                    continue
                volume_positions = observed_positions & volumes.get(condition.uuid, set())
                observation = condition.get_spatial_observation(observed_visible, observer_uuid=observer_uuid)
                if observation is not None:
                    observations[condition.uuid] = observation.model_copy(update={
                        "owner_revision": condition.observation_revision,
                        "duration": condition.snapshot_duration(),
                        "positions": tuple(sorted(set(observation.positions) | volume_positions)),
                        "visible_volume_positions": tuple(sorted(volumes.get(condition.uuid, ()))),
                        "upper_volume_surfaces": tuple(upper.get(condition.uuid, ()))})
            for identity, observation in observations.items():
                previous = senses.spatial_effects.get(identity)
                retained_suppressions = ({row.provider_uuid: row for row in previous.suppressions}
                    if previous is not None and previous.area_geometry == observation.area_geometry else {})
                suppressions = []
                for outcome in candidates[identity][0].spatial_suppressions:
                    retained = retained_suppressions.get(outcome.provider_uuid)
                    provider = observations.get(outcome.provider_uuid, senses.spatial_effects.get(outcome.provider_uuid))
                    if retained is None:
                        if provider is None or provider.area_geometry is None:
                            continue
                        retained = outcome.model_copy(update={"provider_content_ref": provider.content_ref,
                            "area_geometry": provider.area_geometry})
                    admitted = {position for position in outcome.positions
                                if is_visible(position) or position in volumes.get(identity, ())}
                    suppressions.append(retained.model_copy(update={"positions": tuple(sorted(admitted))}))
                observations[identity] = observation.model_copy(update={"suppressions": tuple(suppressions)})
            touched.update(observations)
            results[observer_uuid] = {identity: senses.spatial_effects.get(identity) for identity in touched}
            for identity in touched:
                previous = senses.spatial_effects.get(identity)
                observed = observations.pop(identity, None)
                kept = set()
                if previous is not None and previous.positions:
                    # Gather each observed plane in bulk, as the planar path did;
                    # per-cell layer lookups dominate moving-field publication.
                    again = np.zeros(len(previous.positions), dtype=bool)
                    for z, layer in reobserved.items():
                        again |= _world_gather(z, layer.values, layer.box, previous.positions)
                    kept = {position for position, seen in zip(previous.positions, again.tolist()) if not seen}
                if observed is not None:
                    kept.update(observed.positions)
                value = observed or previous
                if not kept or value is None:
                    senses.spatial_effects.pop(identity, None)
                    continue
                suppressions = observed.suppressions if observed is not None else tuple(
                    row.model_copy(update={"positions": tuple(position for position in row.positions
                        if is_visible(position))}) for row in previous.suppressions)
                senses.spatial_effects[identity] = value.model_copy(update={"positions": tuple(sorted(kept)),
                    "visible_volume_positions": tuple(sorted(volumes.get(identity, ()))),
                    "upper_volume_surfaces": tuple(upper.get(identity, ())), "suppressions": suppressions})
        return results

    # ------------------------------------------------------------------ light sources and helpers

    def _refresh_light_sources(
        self, views: Sequence[ObserverView], world: SettlementWorld,
        resolved: Sequence[ResolvedContacts], shared: SharedValues, stack: VisibleStack,
        visual_keys_by_observer: Mapping[UUID, np.ndarray],
    ) -> List[Tuple[Tuple, Dict[UUID, Tuple], Dict[UUID, PerceivedLightSource]]]:
        """Every view's compact emitter descriptors: the emitters lighting a visible cell; cell
        illumination has its native events. An emitter's anchor is disclosed when the observer sees it
        (its contact rows) or is it. A view's inputs are the settlement's emitter table, its visible
        cells and the targets of its visual contacts: while they hold, its published emitters stand;
        otherwise only the emitters whose row, lighting or anchor disclosure changed are described
        again. The lighting and disclosure are array passes over the views (the stacked visible cells'
        lit-slot words, OR-ed per view); a view whose sight and visible cells held keeps the lighting of
        every emitter whose row held, and reads only the changed rows' words. Returns, per
        view, those inputs with the per-emitter lighting and disclosure, and each published emitter's
        descriptor inputs."""
        grid = get_map()
        lights = world.light_sources
        results: Dict[int, Tuple[Tuple, Dict[UUID, Tuple], Dict[UUID, PerceivedLightSource]]] = {}
        pending: List[int] = []
        visual_keys_of: List[np.ndarray] = []
        for index, (view, (_, _, contact_rows, _, _)) in enumerate(zip(views, resolved)):
            visual_keys = visual_keys_by_observer.get(view.key)
            if visual_keys is None:
                visual_keys = np.sort(contact_rows[contact_rows[:, 5] != 0, 7])
            known = view.field.light_inputs
            if (known is not None and known[0] is lights and known[1] is self.senses_by_observer[view.key].cells[view.z].visible
                    and np.array_equal(known[2], visual_keys)):
                results[index] = (known, view.field.light_values, view.field.light_sources)
                continue
            pending.append(index)
            visual_keys_of.append(visual_keys)
        if not pending:
            return [results[index] for index in range(len(views))]
        count, emitters = len(pending), lights.slots.size
        # The previous emitter tables the pending views published from, each compared with this one once.
        tables: Dict[int, List[Tuple[int, Tuple]]] = {}
        for order, index in enumerate(pending):
            known = views[index].field.light_inputs
            if known is not None:
                tables.setdefault(id(known[0]), []).append((order, known))
        diffs = {table: _light_table_diff(published[0][1][0], lights) for table, published in tables.items()}
        # A view whose sight and visible cells held keeps the lighting of the emitters whose row held: a
        # source's lit cells change only with its revision, which its row holds (`GridMap._revise_light_source`
        # follows every footprint write). Its sight holding also rules out a world rebuilt on this map, which
        # restarts the sources' revisions but advances the optical revision the sight inputs hold.
        held = {table: [(order, known) for order, known in published
                        if views[pending[order]].frame_changes is not None
                        and known[1] is self.senses_by_observer[views[pending[order]].key].cells[views[pending[order]].z].visible]
                for table, published in tables.items()}
        fresh = sorted(set(range(count)) - {order for pairs in held.values() for order, _ in pairs})
        lit = np.zeros((count, emitters), dtype=bool)
        # The current windows lie in the current cell box (a published one may predate a replaced map).
        box = _layers_box(self.senses_by_observer[views[index].key].cells[views[index].z].visible for index in pending)
        if box[0] <= box[2]:
            words = grid.light_slot_words(views[0].z, box)
            slotted = (lights.slots >= 0) & (lights.slots // 64 < words.shape[2])
            if slotted.any():
                inside = (slice(box[0] - stack.box[0], box[2] - stack.box[0] + 1),
                          slice(box[1] - stack.box[1], box[3] - stack.box[1] + 1))
                if fresh:
                    lit[np.ix_(fresh, np.flatnonzero(slotted))] = _lit_by_views(
                        stack.after[np.array([pending[order] for order in fresh], dtype=np.int64),
                                    inside[0], inside[1]], words, lights.slots[slotted])
                for table, pairs in held.items():
                    if not pairs:
                        continue
                    orders = [order for order, _ in pairs]
                    previous_index, row_changed, _ = diffs[table]
                    kept = np.flatnonzero((previous_index >= 0) & ~row_changed)
                    lit[np.ix_(orders, kept)] = np.stack([known[3] for _, known in pairs])[:, previous_index[kept]]
                    changed_rows = np.flatnonzero(slotted & row_changed)
                    slots = lights.slots[changed_rows]
                    # The changed emitters light no cell outside the box of the cells they light now.
                    lit_now = _slot_bits(words, slots).any(axis=2)
                    xs, ys = np.flatnonzero(lit_now.any(axis=1)), np.flatnonzero(lit_now.any(axis=0))
                    if xs.size:
                        part = (slice(int(xs[0]), int(xs[-1]) + 1), slice(int(ys[0]), int(ys[-1]) + 1))
                        visible = stack.after[np.array([pending[order] for order in orders], dtype=np.int64),
                                              inside[0], inside[1]]
                        lit[np.ix_(orders, changed_rows)] = _lit_by_views(visible[:, part[0], part[1]], words[part],
                                                                          slots)
        # Each view's own key, in view order (as each view's stage assigned it).
        own = np.array([self._target_key(views[index].key, True) for index in pending], dtype=np.int64)
        key_space = int(max(lights.anchor_entity_key.max(initial=0), lights.anchor_item_key.max(initial=0),
                            own.max(initial=0), max((int(keys.max(initial=0)) for keys in visual_keys_of)))) + 1
        visual_pairs = np.concatenate([order * key_space + keys for order, keys in enumerate(visual_keys_of)])
        orders = np.arange(count, dtype=np.int64)[:, None] * key_space
        anchor_entity = (lights.anchor_entity_key >= 0)[None, :] & (
            _in_sorted(orders + lights.anchor_entity_key[None, :], visual_pairs)
            | (lights.anchor_entity_key[None, :] == own[:, None]))
        anchor_item = (lights.anchor_item_key >= 0)[None, :] & _in_sorted(orders + lights.anchor_item_key[None, :],
                                                                           visual_pairs)
        # The rows whose emitter, lighting or disclosure differ from what each view's published emitters
        # read, for the views that published from one previous table at once.
        check = np.ones((count, emitters), dtype=bool)
        gone_of: List[Tuple[UUID, ...]] = [()] * count
        for table, published in tables.items():
            members = [order for order, _ in published]
            previous_index, row_changed, gone = diffs[table]
            present = previous_index >= 0

            def before(flags: List[np.ndarray]) -> np.ndarray:
                """The published views' flags per previous emitter row, placed on the current rows."""
                values = np.zeros((len(flags), emitters), dtype=bool)
                values[:, present] = np.stack(flags)[:, previous_index[present]]
                return values
            check[members] = (row_changed[None, :] | (lit[members] != before([known[3] for _, known in published]))
                              | (anchor_entity[members] != before([known[4] for _, known in published]))
                              | (anchor_item[members] != before([known[5] for _, known in published])))
            for order in members:
                gone_of[order] = gone
        for order, index in enumerate(pending):
            senses, field = self.senses_by_observer[views[index].key], views[index].field
            known = field.light_inputs
            row_check, gone = check[order], gone_of[order]
            inputs = (lights, senses.cells[views[index].z].visible, visual_keys_of[order], lit[order].copy(),
                      anchor_entity[order].copy(), anchor_item[order].copy())
            previous = field.light_sources
            previous_values = field.light_values
            if known is not None and not gone and not row_check.any():
                results[index] = (inputs, previous_values, previous)
                continue
            check_rows, lit_rows = np.flatnonzero(row_check).tolist(), lit[order, row_check].tolist()
            entity_rows, item_rows = anchor_entity[order, row_check].tolist(), anchor_item[order, row_check].tolist()
            # A first view describes every lit emitter afresh; a settled one starts from what it published.
            sources = dict(previous) if known is not None else {}
            values_of = dict(previous_values) if known is not None else {}
            membership = known is None
            replaced = False
            # Emitters gone from the table are no longer lit.
            for identity in gone:
                membership = sources.pop(identity, None) is not None or membership
                values_of.pop(identity, None)
            for row, row_lit, entity_seen, item_seen in zip(
                    [lights.rows[row_index] for row_index in check_rows], lit_rows, entity_rows, item_rows):
                identity = row.identity
                if not row_lit:
                    membership = sources.pop(identity, None) is not None or membership
                    values_of.pop(identity, None)
                    continue
                values = row.values + (row.anchor_uuid if entity_seen else None, row.anchor_uuid if item_seen else None)
                old = previous.get(identity)
                if old is not None and previous_values.get(identity) == values:
                    sources[identity] = old
                else:
                    key = ("light", identity, values)
                    descriptor = shared.get(key)
                    if descriptor is None:
                        revision, position, height, appearance, color_hex, intensity, very_bright, bright, dim, actor_anchored, \
                            anchor_entity_uuid, anchor_item_uuid = values
                        descriptor = shared[key] = PerceivedLightSource(
                            source_uuid=identity, revision=revision, position=position, base_height_steps=height,
                            appearance=appearance, color_hex=color_hex, intensity=intensity,
                            very_bright_radius_feet=very_bright, bright_radius_feet=bright,
                            dim_radius_feet=dim, actor_anchored=actor_anchored, anchor_entity_uuid=anchor_entity_uuid,
                            anchor_item_uuid=anchor_item_uuid)
                    sources[identity] = descriptor
                current = previous.get(identity)
                membership = membership or current is None
                replaced = replaced or (current is not None and current is not sources[identity])
                values_of[identity] = values
            if not membership and not replaced:
                results[index] = (inputs, values_of, sources)
                continue
            if membership:
                # Published in table order; a replaced descriptor keeps its place.
                listed = [row.identity for row in lights.rows if row.identity in sources]
                sources = {identity: sources[identity] for identity in listed}
                values_of = {identity: values_of[identity] for identity in listed}
            results[index] = (inputs, values_of, sources)
        return [results[index] for index in range(len(views))]

    @staticmethod
    def _residue_tile(event: Event) -> Optional[Tile]:
        """The Tile whose residue membership this condition fact changed, if any."""
        if (isinstance(event, (ConditionApplicationEvent, ConditionRemovalEvent))
                and event.target_entity_uuid is not None
                and event.condition.snapshot_tile_residue() is not None):
            return get_map().get_tile_by_uuid(event.target_entity_uuid)
        return None

    def _hazard_positions_for(self, event: Event) -> Optional[Set[WorldPosition]]:
        """Cells whose hazards a fact can change; None means every visible cell."""
        residue_tile = self._residue_tile(event)
        if residue_tile is not None:
            return {residue_tile.position}
        if isinstance(event, SpatialChangeEvent):
            if (event.event_type is EventType.SPATIAL_LIGHT_CHANGED and event.senses_hint is not None
                    and event.senses_hint.light_changed_positions is not None):
                positions = set(event.senses_hint.light_changed_positions)
                # A light child of a move or placement also re-reads its cause's cells.
                parent = EventQueue.get_event_by_uuid(event.parent_event) if event.parent_event is not None else None
                if isinstance(parent, SpatialChangeEvent) and parent.event_type is not EventType.SPATIAL_LIGHT_CHANGED:
                    positions |= self._candidate_positions(parent)
                return positions
            return self._candidate_positions(event)
        if isinstance(event, SpatialEffectChangeEvent):
            return event.get_affected_positions()
        if isinstance(event, (ConditionApplicationEvent, ConditionRemovalEvent)) and event.resulting_tile is not None:
            return {event.resulting_tile.position}
        return None

    def _changes_visible_topology(self, event: Event, senses: Senses, shared: SharedValues) -> bool:
        """Whether the fact changes movement topology at a cell the observer sees or at an object it holds.
        A fact's cells are read once per settlement (`shared`); each observer gathers its visible cells there."""
        if isinstance(event, SpatialChangeEvent):
            hint = event.senses_hint
            if hint is None or not hint.requires_paths:
                return False
            return (_any_visible(senses.cells, shared, event, lambda: self._candidate_positions(event))
                or (event.object_uuid is not None and event.object_uuid in senses.objects))
        if isinstance(event, SpatialEffectChangeEvent):
            return _any_visible(senses.cells, shared, event, event.get_affected_positions)
        return False

    @staticmethod
    def _reason_for(event: Event, observer_uuid: UUID) -> SensoryUpdateReason:
        if event.event_type is EventType.TURN_START:
            return SensoryUpdateReason.TURN_START
        if event.event_type in (EventType.SPATIAL_LIGHT_CHANGED, EventType.SPATIAL_LIGHT_SOURCES_CHANGED):
            return SensoryUpdateReason.LIGHT
        if event.event_type is EventType.SPATIAL_PERCEIVABILITY_CHANGED:
            return SensoryUpdateReason.PERCEIVABILITY
        if event.event_type is EventType.DEATH:
            return SensoryUpdateReason.DEATH
        if event.event_type is EventType.LIFE_STATE_CHANGE:
            return SensoryUpdateReason.LIFE_STATE
        if event.event_type in {
            EventType.CONDITION_APPLICATION,
            EventType.CONDITION_REMOVAL,
        }:
            return SensoryUpdateReason.CONDITION
        if isinstance(event, SpatialChangeEvent) and event.entity_uuid == observer_uuid:
            return SensoryUpdateReason.SELF_MOVEMENT
        return SensoryUpdateReason.SPATIAL

    @staticmethod
    def _candidate_positions(event: SpatialChangeEvent) -> Set[WorldPosition]:
        positions = event.get_affected_positions()
        hint = event.senses_hint
        if hint is None:
            return positions
        for fact in (
            hint.entity_entered,
            hint.entity_left,
            hint.entity_died,
            hint.object_placed,
            hint.object_removed,
        ):
            if fact is not None:
                positions.add(fact[1])
        if hint.light_changed_positions:
            positions.update(hint.light_changed_positions)
        if hint.directional_positions:
            positions.update(hint.directional_positions)
        if hint.directional_neighbors:
            positions.update(hint.directional_neighbors)
        return positions


def _any_visible(cells: Dict[int, PerceivedCells], shared: SharedValues, fact: Event,
                 positions: Callable[[], Iterable[WorldPosition]]) -> bool:
    key = ("fact cells", fact.uuid)
    planes = shared.get(key)
    if planes is None:
        planes = shared[key] = {z: np.array(plane, dtype=np.int64) for z, plane in split_planes(positions()).items()}
    return any(_gather(cells[z].visible.values, cells[z].visible.box, plane).any()
               for z, plane in planes.items() if z in cells)


def _changed_targets(previous: ContactTable, current: ContactTable) -> np.ndarray:
    """The target keys whose rows (cells or side, and facts) differ between two tables."""
    if previous is current:
        return np.zeros(0, dtype=np.int64)
    new_cells, old_cells = _changed_rows(current.cell_input, previous.cell_input)
    new_sides, old_sides = _changed_rows(current.side_input, previous.side_input)
    return np.unique(np.concatenate((current.cell_target_key[new_cells], previous.cell_target_key[old_cells],
        current.side_target_key[new_sides], previous.side_target_key[old_sides])))


def _world_rows_named(xs: np.ndarray, ys: np.ndarray, zs: np.ndarray,
                      positions: AbstractSet[WorldPosition]) -> np.ndarray:
    if xs.size <= 512:
        # Contact tables are usually small. Test their exact XYZ keys directly
        # rather than splitting/packing the same changed cells for each column.
        return np.fromiter(((x, y, z) in positions
                            for x, y, z in zip(xs.tolist(), ys.tolist(), zs.tolist())),
                           dtype=bool, count=xs.size)
    result = np.zeros(xs.size, dtype=bool)
    for z, plane in split_planes(positions).items():
        rows = np.flatnonzero(zs == z)
        if not rows.size:
            continue
        named = np.array(plane, dtype=np.int64)
        result[rows] = np.isin(_pack_cells(np.zeros(rows.size, dtype=np.int64), xs[rows], ys[rows]),
            _pack_cells(np.zeros(named.shape[0], dtype=np.int64), named[:, 0], named[:, 1]))
    return result


def _reveals(truesight: np.ndarray, see_invisible: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """Whether truesight or see invisible reaches each distance (feet; a range of 0 reaches everywhere, -1 is
    none): an invisible target is seen there."""
    return ((truesight == 0) | ((truesight > 0) & (distance <= truesight))
            | (see_invisible == 0) | ((see_invisible > 0) & (distance <= see_invisible)))


def _targets_at(table: ContactTable, positions: Set[WorldPosition]) -> np.ndarray:
    """Target keys whose exact support cells or incident sides were named."""
    if not positions:
        return np.zeros(0, dtype=np.int64)
    return np.concatenate((table.cell_target_key[_world_rows_named(table.cell_x, table.cell_y, table.cell_z, positions)],
        table.side_target_key[_world_rows_named(table.side_x, table.side_y, table.side_z, positions)
            | _world_rows_named(table.across_x, table.across_y, table.side_z, positions)]))


def _in_sorted(values: np.ndarray, keys: np.ndarray) -> np.ndarray:
    """Whether each value is among sorted keys."""
    if not keys.size:
        return np.zeros(values.shape, dtype=bool)
    return keys[np.minimum(np.searchsorted(keys, values), keys.size - 1)] == values


def _slot_bits(words: np.ndarray, slots: np.ndarray) -> np.ndarray:
    """Each emitter slot's bit in lit-slot words (..., words): bool (..., slots)."""
    return ((words[..., slots // 64] >> (slots % 64).astype(np.uint64)) & np.uint64(1)) != 0


def _lit_by_views(visible: np.ndarray, words: np.ndarray, slots: np.ndarray) -> np.ndarray:
    """Whether each emitter slot lights a visible cell of each view: the views' visible cells
    (views, width, height) and the lit-slot words over the same box (width, height, words), OR-ed
    per view in one masked reduce. Returns (views, slots) bool."""
    return _slot_bits(np.bitwise_or.reduce(np.where(visible[..., None], words[None], np.uint64(0)), axis=(1, 2)),
                      slots)


def _light_table_diff(previous: LightSourceTable, current: LightSourceTable,
                      ) -> Tuple[np.ndarray, np.ndarray, Tuple[UUID, ...]]:
    """Each current emitter row's index in the previous table (-1 when new), whether its row
    differs, and the emitters of the previous table no longer in the current one."""
    index = {row.identity: position for position, row in enumerate(previous.rows)}
    previous_index = np.array([index.get(row.identity, -1) for row in current.rows], dtype=np.int64)
    changed = np.array([found < 0 or previous.key[found] != row for found, row in zip(previous_index.tolist(),
                                                                                        current.key)], dtype=bool)
    current_identities = {row.identity for row in current.rows}
    return (previous_index, changed.reshape(-1),
            tuple(row.identity for row in previous.rows if row.identity not in current_identities))


def _changed_rows(now: np.ndarray, before: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Both sides of an exact row difference, sharing the ordering and groups."""
    if np.array_equal(now, before):
        return np.zeros(now.shape[0], dtype=bool), np.zeros(before.shape[0], dtype=bool)
    if not now.shape[0] or not before.shape[0]:
        return np.ones(now.shape[0], dtype=bool), np.ones(before.shape[0], dtype=bool)
    both = np.concatenate((now, before))
    order = np.lexsort(both.T[::-1])
    ordered = both[order]
    group = np.concatenate(([0], np.cumsum((ordered[1:] != ordered[:-1]).any(axis=1))))
    old = order >= now.shape[0]
    present_now = np.zeros(int(group[-1]) + 1, dtype=bool)
    present_before = np.zeros_like(present_now)
    present_now[group[~old]] = True
    present_before[group[old]] = True
    changed_now = np.empty(now.shape[0], dtype=bool)
    changed_before = np.empty(before.shape[0], dtype=bool)
    changed_now[order[~old]] = ~present_before[group[~old]]
    changed_before[order[old] - now.shape[0]] = ~present_now[group[old]]
    return changed_now, changed_before


def _row_identity(obs: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """Each (observer, contact row): observer and XY cell; the target key, kind,
    visual and senses; and Z. Two rows are equal exactly when their identities are: a target key names one
    uuid and its class for as long as any field holds it (`SpatialSensesSystem._target_ids` is
    append-only and cleared only with every field), so the uuid halves add nothing."""
    kind_bits = max(ROW_ENTITY, ROW_OBJECT, ROW_SIDE, ROW_KNOWN).bit_length()
    attributes = ((rows[:, 7] << kind_bits | rows[:, 0]) << 1 | rows[:, 5]) << len(SENSE_BITS)
    return np.column_stack((_pack_cells(obs, rows[:, 3], rows[:, 4]), attributes | rows[:, 6], rows[:, 8]))


def _first_rows(slot_of: np.ndarray, pairs: np.ndarray, is_touched: np.ndarray, slots: np.ndarray,
                ) -> Tuple[np.ndarray, List[int]]:
    """The first row of each (observer, target) pair on a touched slot, ordered by slot and then by
    row, and each slot's bounds in that order."""
    in_touched = np.flatnonzero(is_touched[slot_of])
    _, first = np.unique(pairs[in_touched], return_index=True)
    first = in_touched[np.sort(first)]
    first = first[np.argsort(slot_of[first], kind="stable")]
    return first, np.searchsorted(slot_of[first], slots).tolist()


def _contact_maps(views: Sequence[ObserverView], rows: np.ndarray, uuids: np.ndarray, obs: np.ndarray,
                  changed: np.ndarray, previous_rows: np.ndarray, previous_uuids: np.ndarray,
                  previous_obs: np.ndarray, previous_changed: np.ndarray, shared: SharedValues,
                  ) -> List[ResolvedContacts]:
    """Every view's entity and object contacts from the evidence rows of all views (in evidence order,
    grouped by view, with whether each row changed) and their published rows: the targets with a
    changed row are resolved again from their rows, every other contact is kept. Python runs per
    touched row and per view.

    Contacts are listed in evidence order, each at its first row, whatever the history of the
    recomputes: while the order of a class's targets held, the map is a copy of the published one
    with the touched contacts replaced in place. A published map is never mutated
    (`published_senses` holds it by reference)."""
    count = len(views)
    key_space = int(max(rows[:, 7].max(initial=0), previous_rows[:, 7].max(initial=0))) + 1
    # (observer, target) pairs and (observer, class) slots: class 0 entities, 1 objects.
    pair, previous_pair = obs * key_space + rows[:, 7], previous_obs * key_space + previous_rows[:, 7]
    slot = obs * 2 + (rows[:, 0] != ROW_ENTITY)
    previous_slot = previous_obs * 2 + (previous_rows[:, 0] != ROW_ENTITY)
    slots = np.arange(2 * count + 1)
    # The targets with a changed row, and per slot their uuids: the published rows' first, then the
    # new rows', each in row order (a touched set's iteration order reaches the removed contacts).
    touched_pairs = np.unique(np.concatenate((previous_pair[previous_changed], pair[changed])))
    touched_slot = np.concatenate((previous_slot[previous_changed], slot[changed]))
    by_slot = np.argsort(touched_slot, kind="stable")
    touched_bounds = np.searchsorted(touched_slot[by_slot], slots).tolist()
    touched_uuids = np.concatenate((previous_uuids[previous_changed], uuids[changed]))[by_slot].tolist()
    starts: List[Tuple[Dict[UUID, PerceivedContact], Dict[UUID, PerceivedContact]]] = [
        view.field.contact_maps if view.published else ({}, {}) for view in views]

    def contact(position: Position, visual: bool, mask: int, previous: Optional[PerceivedContact],
                ) -> PerceivedContact:
        special = SENSES_BY_VALUE[mask]
        if (previous is not None and previous.position == position and previous.visual == visual
                and previous.special_senses == special):
            return previous
        key = ("contact", position, visual, special)
        value = shared.get(key)
        if value is None:
            value = shared[key] = PerceivedContact(position=position, visual=visual, special_senses=special)
        return value

    # The touched targets' contacts, resolved from their rows in evidence order.
    fresh: List[Dict[UUID, PerceivedContact]] = [{} for _ in range(2 * count)]
    selected = _in_sorted(pair, touched_pairs)
    side_contacts: Set[Tuple[int, UUID]] = set()
    for observer, (kind, _, _, x, y, visual, mask, _, z), identity in zip(
            obs[selected].tolist(), rows[selected].tolist(), uuids[selected].tolist()):
        visual = bool(visual)
        start_entities, start_objects = starts[observer]
        if kind == ROW_ENTITY:
            fresh[2 * observer][identity] = contact((x, y, z), visual, mask, start_entities.get(identity))
            continue
        fresh_objects = fresh[2 * observer + 1]
        if kind == ROW_KNOWN:
            if identity not in fresh_objects:
                fresh_objects[identity] = contact((x, y, z), False, 0, start_objects.get(identity))
            continue
        found = fresh_objects.get(identity)
        first_side = kind == ROW_SIDE and (observer, identity) not in side_contacts
        if kind == ROW_SIDE:
            side_contacts.add((observer, identity))
        if first_side or found is None:
            fresh_objects[identity] = contact((x, y, z), visual, mask, start_objects.get(identity))
            continue
        # A multi-cell object: the best evidence, the union of its senses in enum order.
        origin = views[observer].origin
        chosen_position = min(((not found.visual, _distance_feet(origin, found.position), found.position),
                               (not visual, _distance_feet(origin, (x, y, z)), (x, y, z))))[2]
        established = 0
        for sense in found.special_senses:
            established |= SENSE_BITS[sense]
        key = ("contact", chosen_position, found.visual or visual, SENSES_BY_ENUM[established | mask])
        merged = shared.get(key)
        if merged is None:
            merged = shared[key] = PerceivedContact(position=chosen_position, visual=key[2], special_senses=key[3])
        fresh_objects[identity] = merged
    # Each touched slot's targets at their first row, now and as published.
    is_touched = np.zeros(2 * count, dtype=bool)
    is_touched[touched_slot] = True
    first, listed_bounds = _first_rows(slot, pair, is_touched, slots)
    previous_first, previous_bounds = _first_rows(previous_slot, previous_pair, is_touched, slots)
    listed_keys, previous_keys = rows[first, 7].tolist(), previous_rows[previous_first, 7].tolist()
    listed_uuids = uuids[first].tolist()
    view_bounds = np.searchsorted(obs, np.arange(count + 1)).tolist()
    results: List[ResolvedContacts] = []
    for observer, view in enumerate(views):
        maps: List[Dict[UUID, PerceivedContact]] = []
        touched_sets: List[FrozenSet[UUID]] = []
        for class_index, published in enumerate(starts[observer]):
            at = 2 * observer + class_index
            # set() first: its insertion order fixes the frozen set's iteration order, which reaches
            # the removed contacts of the sensory event.
            touched_set = frozenset(set(touched_uuids[touched_bounds[at]:touched_bounds[at + 1]]))
            listed = slice(listed_bounds[at], listed_bounds[at + 1])
            if not touched_set:
                maps.append(published)
            elif published and listed_keys[listed] == previous_keys[previous_bounds[at]:previous_bounds[at + 1]]:
                updated = dict(published)
                updated.update(fresh[at])
                maps.append(updated)
            else:
                maps.append({identity: fresh[at][identity] if identity in fresh[at] else published[identity]
                             for identity in listed_uuids[listed]})
            touched_sets.append(touched_set)
        results.append((maps[0], maps[1], rows[view_bounds[observer]:view_bounds[observer + 1]],
                        uuids[view_bounds[observer]:view_bounds[observer + 1]],
                        (touched_sets[0], touched_sets[1]) if view.published else None))
    return results


def _world_gather(z: int, mask: np.ndarray, box: Box, positions: Sequence[WorldPosition]) -> np.ndarray:
    if len(positions) <= 32:
        # Small visible footprints cost more to unpack into index arrays than
        # to read directly. Keep the vectorized path for larger fields.
        x0, y0, x1, y1 = box
        return np.array([level == z and x0 <= x <= x1 and y0 <= y <= y1
                         and mask[x - x0, y - y0] for x, y, level in positions], dtype=bool)
    cells = np.asarray(positions, dtype=np.int64).reshape(-1, 3)
    i, j = cells[:, 0] - box[0], cells[:, 1] - box[1]
    inside = ((cells[:, 2] == z) & (i >= 0) & (i < mask.shape[0])
              & (j >= 0) & (j < mask.shape[1]))
    values = np.zeros(cells.shape[0], dtype=bool)
    values[inside] = mask[i[inside], j[inside]]
    return values


def _gather(mask: np.ndarray, box: Box, positions: Sequence[Position] | np.ndarray) -> np.ndarray:
    """A box-anchored mask's values at some cells, False outside the box."""
    cells = np.asarray(positions, dtype=np.int64).reshape(-1, 2)
    i, j = cells[:, 0] - box[0], cells[:, 1] - box[1]
    inside = (i >= 0) & (i < mask.shape[0]) & (j >= 0) & (j < mask.shape[1])
    values = np.zeros(cells.shape[0], dtype=bool)
    values[inside] = mask[i[inside], j[inside]]
    return values


def _cells_mask(positions: Iterable[WorldPosition], box: Box, z: int) -> np.ndarray:
    """A bool mask over a box holding some cells (cells outside it are left out)."""
    mask = np.zeros((box[2] - box[0] + 1, box[3] - box[1] + 1), dtype=bool)
    cells = np.array([position[:2] for position in positions if position[2] == z], dtype=np.int64).reshape(-1, 2)
    if cells.size:
        i, j = cells[:, 0] - box[0], cells[:, 1] - box[1]
        inside = (i >= 0) & (i < mask.shape[0]) & (j >= 0) & (j < mask.shape[1])
        mask[i[inside], j[inside]] = True
    return mask


def _distance_feet(origin: Position, position: Position) -> int:
    return max(int(FRAME_DISTANCE_FEET[(position[0] - origin[0] + R) * SIDE + position[1] - origin[1] + R]),
               abs(position[2] - origin[2]) * 5)


def _line_routes(origin: WorldPosition, cells: np.ndarray) -> RouteRows:
    """The wall-FOV candidates `cells` ((n, 3), one plane) of an origin, sorted by frame row, with the levels their
    lines can read: from the origin's level to the plane's."""
    offsets = cells[:, :2] - np.asarray(origin[:2], dtype=np.int64)
    if offsets.size and np.abs(offsets).max() > R:
        raise ValueError(f"perception reach exceeds the frame radius {R}")
    # The field's lines are read through the kept frame codes when obscurement lies on them (`_route_lines`).
    keep_frame_routes(int(np.abs(offsets).max(initial=0)))
    unsorted = (offsets[:, 0] + R) * SIDE + offsets[:, 1] + R
    order = np.argsort(unsorted, kind="stable")
    plane = int(cells[0, 2]) if len(cells) else origin[2]
    return RouteRows(unsorted[order], cells[order], origin,
                     tuple(range(min(origin[2], plane), max(origin[2], plane) + 1)))


def _route_lines(routes: RouteRows, obscured: Optional[Box]) -> RouteLines:
    """The cells each candidate's line passes before it (`RouteLines`): the observer's cell, then the cells strictly
    between on the one 6 ft line (steps 1 to length - 2 of its route, `frame_routes`), each on the level whose
    sample band the line passes its centre in (band - 1, `step_bands`). A line reads only cells within the box of
    its ends, so only the lines whose box meets the `obscured` box (every obscured cell they can read) are walked;
    the others read none (no obscurement, no cell before). The observer's own position is no line; a target over or
    under it (same column, another level) is one, reading the observer's cell alone."""
    origin, cells = routes.origin, routes.cells
    walked = (np.zeros(len(cells), dtype=bool) if obscured is None else
              (np.minimum(cells[:, 0], origin[0]) <= obscured[2]) & (np.maximum(cells[:, 0], origin[0]) >= obscured[0])
              & (np.minimum(cells[:, 1], origin[1]) <= obscured[3]) & (np.maximum(cells[:, 1], origin[1]) >= obscured[1])
              & ((cells[:, 0] != origin[0]) | (cells[:, 1] != origin[1]) | (cells[:, 2] != origin[2])))
    picked = cells[walked]
    count = len(picked)
    near = np.full(len(cells), OFF, dtype=np.int64)
    stride = OFF + 1
    observer = (origin[2] - routes.levels[0]) * stride + CENTER
    if not count:
        return RouteLines(np.zeros((0, 0), dtype=np.int32), observer, walked, near)
    steps, geometry, rows = frame_routes(picked[:, 0] - origin[0], picked[:, 1] - origin[1])
    lengths = geometry.lengths[rows].astype(np.int64)
    line = np.arange(count)
    near[walked] = np.where(lengths >= 3, steps[line, np.maximum(lengths - 2, 0)], CENTER)
    # Steps 1 to length - 2: every step past the end is padding already; the target's own (step length - 1) is not.
    # A line straight up or down (no step: the target over the observer's own cell) has none between.
    inner = steps[:, 1:max(steps.shape[1] - 1, 1)]
    target = lengths - 2
    ending = (target >= 0) & (target < inner.shape[1])
    inner[line[ending], target[ending]] = OFF
    along = step_bands(inner, stride, routes.levels[0] + 1, np.full(count, sample_feet(origin[2]), dtype=np.int64),
                       sample_feet(picked[:, 2]), geometry.pc, geometry.qc, rows, slice(1, 1 + inner.shape[1]))
    return RouteLines(along, observer, walked, near)


def _obscured_box(layers: Sequence[CellLayer], box: Box) -> Optional[Box]:
    """The box of the obscured cells of these levels inside a box, None when there are none."""
    found: Optional[Box] = None
    for layer in layers:
        cells = embed(layer, box, np.dtype(np.uint8))
        xs, ys = np.nonzero(cells)
        if xs.size:
            found = union_box(found, (box[0] + int(xs.min()), box[1] + int(ys.min()),
                                      box[0] + int(xs.max()), box[1] + int(ys.max()))) if found else (
                box[0] + int(xs.min()), box[1] + int(ys.min()), box[0] + int(xs.max()), box[1] + int(ys.max()))
    return found


def _frame_lines(origin: WorldPosition, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Per target (xs, ys), the frame cells of its one line in order (`frame_routes`): the origin's, the cells
    strictly between and its own, padded with OFF."""
    steps, _, _ = frame_routes(xs - origin[0], ys - origin[1])
    lines = np.full((len(xs), max(steps.shape[1], 2)), OFF, dtype=np.int64)
    lines[:, :steps.shape[1]] = steps
    lines[:, 0] = CENTER
    return lines


def _observer(key: UUID) -> BaseBlock:
    """The observer a view's key names (the stages after the view read it)."""
    owner = BaseBlock.get(key)
    assert owner is not None
    return owner


def _probe_scope(key: UUID, probe: SightProbe, world: SettlementWorld) -> SightScope:
    """A viewpoint's scope on one receiver plane: its optical reach is the farthest of ordinary sight and its
    darkvision, devil's sight and truesight, none without visual access."""
    modes = dict(probe.sense_modes)
    optical_radius = sense_radius_cells(0, probe.max_distance) if probe.ordinary_sight else 0
    for sense_type in (SensesType.DARKVISION, SensesType.DEVILS_SIGHT, SensesType.TRUESIGHT):
        sense_range = modes.get(sense_type)
        if sense_range is not None:
            optical_radius = max(optical_radius, sense_radius_cells(sense_range, probe.max_distance))
    optical_reach = optical_radius if probe.visual_access else 0
    return SightScope(key, probe.origin, probe.max_distance, modes, probe.visual_access, probe.ordinary_sight,
                      optical_reach, (probe.origin, optical_reach, world.optical_revision), world.z)


def _felt_radii(scope: SightScope) -> List[Tuple[Optional[SensesType], int, int]]:
    """A view's felt senses with their bits and radii in cells: each nonvisual sense it has, then touch."""
    return [*((sense_type, bit, sense_radius_cells(scope.modes[sense_type], scope.max_distance))
              for sense_type, bit in NONVISUAL_SENSES if sense_type in scope.modes),
            (None, TOUCH_BIT, TOUCH_RADIUS_CELLS)]


def _window_values(layer: CellLayer, window: Box) -> np.ndarray:
    """A copy of a cell grid's values over a window inside its box (kept to compare by value)."""
    return layer.values[window[0] - layer.x0:window[2] - layer.x0 + 1,
                        window[1] - layer.y0:window[3] - layer.y0 + 1].copy()


def _replace_effects(value: PublishedSenses, effects: Dict[UUID, PerceivedSpatialEffect]) -> PublishedSenses:
    return PublishedSenses(value.position, value.cells, value.seen, value.entities, value.objects, effects,
                           value.light_sources, value.light_source_removals, value.paths_dirty,
                           value.passive_perception, value.sense_modes_key, value.sense_modes, value.visual_access)


def _replace_paths_dirty(value: PublishedSenses) -> PublishedSenses:
    return PublishedSenses(value.position, value.cells, value.seen, value.entities, value.objects,
                           value.spatial_effects, value.light_sources, value.light_source_removals, True,
                           value.passive_perception, value.sense_modes_key, value.sense_modes, value.visual_access)


spatial_senses_system = SpatialSensesSystem()


def native_light_revisions(observers: tuple[Senses, ...]) -> tuple[set[UUID], set[UUID]]:
    """Emitter rows and removal revisions held by current native observers, suspended ones included."""
    held: set[UUID] = set()
    removed: set[UUID] = set()
    for senses in observers:
        held.update(senses.light_sources)
        removed.update(senses.light_source_removals)
    return held, removed


def prune_native_light_revisions(observers: tuple[Senses, ...], retired: frozenset[UUID]) -> None:
    """Release only removal markers whose emitter is absent from every current owner."""
    for senses in observers:
        for identity in retired:
            senses.light_source_removals.pop(identity, None)
