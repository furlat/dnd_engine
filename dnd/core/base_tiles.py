"""Tile primitives for terrain, lighting, elevation, and object bands."""

from dnd.types.position import WorldPosition

from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, Optional, Set, Tuple
from uuid import UUID, uuid4
from pydantic import Field, PrivateAttr, StrictInt, model_validator
from dnd.core.base_block import BaseBlock, MovementMode, LightLevel
from dnd.core.base_conditions import BaseCondition
from dnd.core.base_object import BaseObject, build_creatable_models
from dnd.core.events import WorldTileState
from dnd.core.values import ModifiableValue, Channel, Kind, add_modifier, retire_value
from dnd.core.modifiers import NumericalModifier
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.types.materials import Material, TileSurface
from dnd.types.residues import TileResidueState
from dnd.types.world import CardinalDirection, OccupancyLayer
from dnd.types.spatial_effects import SpatialEffectLayer

def validate_elevation_surface_tuple(
    height: int,
    surface_kind: ElevationSurfaceKind,
    slope_axis: Optional[SlopeAxis],
) -> None:
    """Validate one exact stored support tuple without creating a Tile."""
    if type(height) is not int:
        raise TypeError("tile height must be an exact integer number of steps")
    if type(surface_kind) is not ElevationSurfaceKind:
        raise TypeError("surface_kind must be an ElevationSurfaceKind")
    if slope_axis is not None and type(slope_axis) is not SlopeAxis:
        raise TypeError("slope_axis must be a SlopeAxis or None")
    if surface_kind is ElevationSurfaceKind.ORDINARY:
        if slope_axis is not None:
            raise ValueError(
                "ordinary elevation surfaces cannot define a slope axis"
            )
    elif slope_axis is None:
        raise ValueError("stairs and ramps require a slope axis")


@dataclass(frozen=True, slots=True)
class TileObjectBand:
    """Immutable occupancy snapshot for one vertical Tile band."""

    object_uuids: frozenset[UUID] = frozenset()
    occupant_uuid: Optional[UUID] = None


@dataclass(slots=True)
class TileLight:
    """Current objective light inputs; GridMap's light grid holds the resolved value."""

    illuminations: Dict[UUID, LightLevel] = field(default_factory=dict)
    caps: Dict[UUID, LightLevel] = field(default_factory=dict)
    # Sources lowering the lit level one step; any number count once.
    dimmers: Set[UUID] = field(default_factory=set)


class Tile(BaseBlock):
    """Single grid cell stored by `GridMap`.

    Tiles inherit condition and event-handler support from `BaseBlock`. They
    carry movement-mode costs, intrinsic optical/propagation policy, elevation, and
    objective lighting state; `GridMap` owns spatial queries and pathfinding.
    """

    name: str = Field(default="Floor", description="The name of the tile")
    position: Tuple[StrictInt, StrictInt, StrictInt] = Field(
        default=(0, 0, 0),
        description="Strict objective coordinate owned by this Tile.",
    )
    surface: TileSurface = Field(
        default_factory=lambda: TileSurface(base_material=Material.STONE),
        description="Validated semantic support surface.",
    )
    blocks_optics: bool = Field(
        default=False,
        description="Whether the Tile intrinsically blocks ordinary XY optics.",
    )
    blocks_propagation_field: bool = Field(
        default=False,
        description="Whether the Tile intrinsically blocks physical propagation.",
    )
    sprite_name: Optional[str] = Field(default=None, description="The name of the sprite to use for the tile")
    allow_events_conditions: bool = Field(default=True, description="Tiles can have conditions")

    walking_cost: StrictInt | ModifiableValue = Field(
        default=1,
        description="Walking movement cost; 1 is normal, 2 is difficult terrain, and 0 is impassable.",
    )
    flying_cost: StrictInt | ModifiableValue = Field(
        default=1,
        description="Flying movement cost for this tile.",
    )
    swimming_cost: StrictInt | ModifiableValue = Field(
        default=0,
        description="Swimming movement cost for this tile.",
    )
    burrowing_cost: StrictInt | ModifiableValue = Field(
        default=0,
        description="Burrowing movement cost for this tile.",
    )

    @property
    def height(self) -> int:
        """Read-only compatibility height; the support address owns elevation."""
        return self.position[2]
    elevation_surface_kind: ElevationSurfaceKind = Field(
        default=ElevationSurfaceKind.ORDINARY,
        description="Authored support-surface kind for progressive elevation.",
    )
    slope_axis: Optional[SlopeAxis] = Field(
        default=None,
        description="Cardinal axis of stairs or ramp.",
    )
    default_light: LightLevel = Field(
        default=LightLevel.BRIGHT_LIGHT,
        description="Base objective light level before illumination or obscurement modifiers.",
    )
    # Set by `model_post_init`: a private default factory would cost pydantic a
    # signature inspection per Tile.
    _light: TileLight = PrivateAttr()
    _center_object_bands: Dict[int, TileObjectBand] = PrivateAttr(default={})
    # Residue after-values per material, written by that material's map field (plan §5.9).
    _residues: Dict[str, TileResidueState] = PrivateAttr(default={})
    _residue_names: Dict[str, str] = PrivateAttr(default={})
    _hazardous_residues: Set[str] = PrivateAttr(default=set())
    # Sides with no bands are absent.
    _boundary_object_bands: Dict[
        CardinalDirection,
        Dict[int, TileObjectBand],
    ] = PrivateAttr(default={})
    _entity_uuids: set[UUID] = PrivateAttr(default=set())
    _spatial_condition_uuids: Dict[
        SpatialEffectLayer,
        set[UUID],
    ] = PrivateAttr(default={})

    def model_post_init(self, __context: Any) -> None:
        """Give the Tile its own objective light state."""
        self._light = TileLight()
        super().model_post_init(__context)

    @model_validator(mode="after")
    def validate_elevation_surface(self) -> "Tile":
        """Keep every stored elevation tuple internally coherent."""
        validate_elevation_surface_tuple(
            self.height,
            self.elevation_surface_kind,
            self.slope_axis,
        )
        return self

    def get_center_object_band(self, height: int) -> Optional[TileObjectBand]:
        """Return the immutable center band at `height`, or None."""
        return self._center_object_bands.get(height)

    def get_center_object_bands(self) -> Tuple[Tuple[int, TileObjectBand], ...]:
        """Return immutable center-band snapshots ordered by height."""
        return tuple(sorted(self._center_object_bands.items()))

    def get_boundary_object_band(
        self,
        direction: CardinalDirection,
        height: int,
    ) -> Optional[TileObjectBand]:
        """Return the immutable boundary band on `direction` at `height`, or None."""
        bands = self._boundary_object_bands.get(direction)
        return bands.get(height) if bands is not None else None

    def get_boundary_object_bands(
        self,
        direction: CardinalDirection,
    ) -> Tuple[Tuple[int, TileObjectBand], ...]:
        """Return immutable boundary-band snapshots ordered by height."""
        return tuple(
            sorted(self._boundary_object_bands.get(direction, {}).items())
        )

    def get_center_object_uuids(self, height: Optional[int] = None) -> set[UUID]:
        """Return center members without constructing an ordered band snapshot."""
        if height is not None:
            band = self._center_object_bands.get(height)
            return set(band.object_uuids) if band is not None else set()
        return {
            object_uuid
            for band in self._center_object_bands.values()
            for object_uuid in band.object_uuids
        }

    def snapshot_boundary_object_uuids(self) -> Dict[CardinalDirection, Tuple[UUID, ...]]:
        """Capture every owner side once for a batch of spatial queries."""
        sides = self._boundary_object_bands
        return {direction: tuple(sorted({identity for band in sides.get(direction, {}).values()
                                        for identity in band.object_uuids}, key=str))
                for direction in CardinalDirection}

    def get_boundary_object_uuids(
        self,
        direction: CardinalDirection,
        height: Optional[int] = None,
    ) -> set[UUID]:
        """Return side members at one height or across that side's bands."""
        bands = self._boundary_object_bands.get(direction, {})
        if height is not None:
            band = bands.get(height)
            return set(band.object_uuids) if band is not None else set()
        return {
            object_uuid
            for band in bands.values()
            for object_uuid in band.object_uuids
        }

    def has_boundary_objects(self, direction: CardinalDirection,
                             height: Optional[int] = None) -> bool:
        """Read current side occupancy without creating a defensive UUID set."""
        bands = self._boundary_object_bands.get(direction)
        if not bands:
            return False
        if height is not None:
            band = bands.get(height)
            return band is not None and bool(band.object_uuids)
        for band in bands.values():
            if band.object_uuids:
                return True
        return False

    def _replace_center_object_band(
        self,
        height: int,
        band: Optional[TileObjectBand],
    ) -> None:
        """Replace one complete center band; owned by GridMap commits."""
        if band is None:
            self._center_object_bands.pop(height, None)
        else:
            self._center_object_bands[height] = band

    def _replace_boundary_object_band(
        self,
        direction: CardinalDirection,
        height: int,
        band: Optional[TileObjectBand],
    ) -> None:
        """Replace one complete boundary band; owned by GridMap commits."""
        direction_bands = self._boundary_object_bands.setdefault(direction, {})
        if band is None:
            direction_bands.pop(height, None)
        else:
            direction_bands[height] = band

    def get_entity_uuids(self) -> set[UUID]:
        """Return a defensive snapshot of the Tile's present Entities."""
        return set(self._entity_uuids)

    def holds_entity(self, entity_uuid: UUID) -> bool:
        """Whether the Entity is present on this Tile (no snapshot)."""
        return entity_uuid in self._entity_uuids

    def _replace_entity_uuids(self, entity_uuids: set[UUID]) -> None:
        """Replace complete occupancy; called only by GridMap commits."""
        self._entity_uuids = set(entity_uuids)

    def add_spatial_condition_reference(
        self,
        condition_uuid: UUID,
        layer: SpatialEffectLayer,
    ) -> None:
        """Index one independently owned condition affecting this Tile."""
        self._spatial_condition_uuids.setdefault(layer, set()).add(
            condition_uuid,
        )

    def remove_spatial_condition_reference(
        self,
        condition_uuid: UUID,
        layer: SpatialEffectLayer,
    ) -> None:
        """Remove one independently owned condition reference from this Tile."""
        condition_uuids = self._spatial_condition_uuids.get(layer)
        if condition_uuids is None:
            return
        condition_uuids.discard(condition_uuid)
        if not condition_uuids:
            self._spatial_condition_uuids.pop(layer)

    def get_spatial_condition_uuids(
        self,
        layer: Optional[SpatialEffectLayer] = None,
    ) -> set[UUID]:
        """Return independent condition UUIDs affecting this Tile."""
        if layer is not None:
            return set(self._spatial_condition_uuids.get(layer, set()))
        return {
            condition_uuid
            for condition_uuids in self._spatial_condition_uuids.values()
            for condition_uuid in condition_uuids
        }

    def get_conditions(self) -> Dict[UUID, BaseCondition]:
        """Return every directly or independently owned condition here."""
        conditions = dict(self.active_conditions_by_uuid)
        for condition_uuid in self.get_spatial_condition_uuids():
            condition = BaseCondition.get(condition_uuid)
            if not isinstance(condition, BaseCondition):
                raise RuntimeError(
                    "Tile references a missing spatial condition "
                    f"{condition_uuid}",
                )
            if not condition.is_active_spatial_condition():
                raise RuntimeError(
                    "Tile references an inactive spatial condition "
                    f"{condition_uuid}",
                )
            conditions[condition_uuid] = condition
        return conditions

    def _movement_cost(self, mode: MovementMode) -> int | ModifiableValue:
        match mode:
            case MovementMode.WALKING:
                return self.walking_cost
            case MovementMode.FLYING:
                return self.flying_cost
            case MovementMode.SWIMMING:
                return self.swimming_cost
            case MovementMode.BURROWING:
                return self.burrowing_cost
        raise KeyError(mode)

    def get_movement_cost(self, mode: MovementMode) -> int:
        """Read the effective cost without allocating a modifier graph."""
        cost = self._movement_cost(mode)
        return cost if isinstance(cost, int) else cost.normalized_score

    def edit_movement_cost(self, mode: MovementMode) -> ModifiableValue:
        """Acquire this mode's existing modifier owner for an explicit edit.

        Ordinary terrain stays scalar. Once acquired, a graph keeps its identity
        until tile disposal so conditions and other live references remain valid.
        """
        cost = self._movement_cost(mode)
        if isinstance(cost, ModifiableValue):
            return cost
        value = ModifiableValue(
            source_entity_uuid=self.source_entity_uuid,
            source_entity_name=self.source_entity_name,
            base=cost,
            name=f"{mode.value.capitalize()} Cost",
        )
        if cost <= 0 and mode is not MovementMode.FLYING:
            name = {MovementMode.WALKING: "Impassable", MovementMode.SWIMMING: "No Water",
                    MovementMode.BURROWING: "No Earth"}[mode]
            add_modifier(value, Channel.SELF_STATIC, Kind.MAX, NumericalModifier.create(
                source_entity_uuid=self.source_entity_uuid, name=name, value=0))
        match mode:
            case MovementMode.WALKING:
                self.walking_cost = value
            case MovementMode.FLYING:
                self.flying_cost = value
            case MovementMode.SWIMMING:
                self.swimming_cost = value
            case MovementMode.BURROWING:
                self.burrowing_cost = value
        return value

    def value_fields(self) -> tuple[ModifiableValue, ...]:
        """A tile's values are its materialized movement costs."""
        return self.movement_cost_values()

    def movement_cost_values(self) -> tuple[ModifiableValue, ...]:
        """Return only already-materialized graphs for ownership and cleanup."""
        return tuple(value for value in (
            self.walking_cost, self.flying_cost, self.swimming_cost, self.burrowing_cost,
        ) if isinstance(value, ModifiableValue))

    def to_world_tile_state(self) -> WorldTileState:
        """Return this support's exact cold after-value for native publication."""
        return WorldTileState(
            tile_uuid=self.uuid, position=self.position, surface=self.surface,
            name=self.name, blocks_optics=self.blocks_optics,
            blocks_propagation=self.blocks_propagation_field,
            walking_cost=self.get_movement_cost(MovementMode.WALKING),
            flying_cost=self.get_movement_cost(MovementMode.FLYING),
            swimming_cost=self.get_movement_cost(MovementMode.SWIMMING),
            burrowing_cost=self.get_movement_cost(MovementMode.BURROWING),
            elevation_steps=self.height, surface_kind=self.elevation_surface_kind,
            slope_axis=self.slope_axis, default_light=self.default_light,
            resolved_light=self.resolved_light_level,
            condition_names=self.condition_names(),
            residues=self.residue_states(),
        )

    def condition_names(self) -> Tuple[str, ...]:
        """This tile's condition names: its active conditions, then its materials in residue order."""
        return (*self.active_conditions, *(self._residue_names[key] for key in sorted(self._residues)))

    def residue_states(self) -> Tuple[TileResidueState, ...]:
        """This tile's residue after-values, one per material."""
        return tuple(self._residues[key] for key in sorted(self._residues))

    def residue_state(self, residue_id: str) -> Optional[TileResidueState]:
        return self._residues.get(residue_id)

    def record_residue(self, state: TileResidueState, *, name: str, hazardous: bool) -> None:
        """Store one material's after-value; only its map field writes it."""
        self._residues[state.residue_id] = state
        self._residue_names[state.residue_id] = name
        if hazardous:
            self._hazardous_residues.add(state.residue_id)

    def forget_residue(self, residue_id: str) -> Optional[TileResidueState]:
        """Drop one material's after-value; only its map field removes it."""
        self._residue_names.pop(residue_id, None)
        self._hazardous_residues.discard(residue_id)
        return self._residues.pop(residue_id, None)

    def is_hazardous_for(self, entity_uuid: Optional[UUID] = None, *,
                         occupancy_layer: OccupancyLayer = OccupancyLayer.GROUND) -> bool:
        """Hazard conditions, plus a hazardous material lying on the ground here."""
        return (super().is_hazardous_for(entity_uuid, occupancy_layer=occupancy_layer)
                or (occupancy_layer is OccupancyLayer.GROUND and bool(self._hazardous_residues)))

    def snapshot_world_tile(self) -> WorldTileState:
        """Supply the resulting Tile facts to its existing condition publisher."""
        return self.to_world_tile_state()

    def blocks_walking(self, requesting_entity_uuid: Optional['UUID'] = None,
                       mode: MovementMode = MovementMode.WALKING) -> bool:
        """A tile blocks walking if its movement cost for the given mode is 0 or less."""
        return self.get_movement_cost(mode) <= 0

    def blocks_optics_at_center(self) -> bool:
        """Return the Tile's intrinsic ordinary-optics policy."""
        return self.blocks_optics

    def blocks_propagation(self) -> bool:
        """Return the Tile's intrinsic physical-propagation policy."""
        return self.blocks_propagation_field

    def _add_illumination(self, source_uuid: UUID, level: LightLevel) -> bool:
        """Install one GridMap-owned objective illumination contribution; an identical one changes nothing."""
        light = self._light
        if light.illuminations.get(source_uuid) is level:
            return False
        old = self.resolved_light_level
        light.illuminations[source_uuid] = level
        return self.resolved_light_level != old

    def _add_illumination_cap(self, source_uuid: UUID, level: LightLevel) -> bool:
        """Install one GridMap-owned source cap on objective illumination."""
        old = self.resolved_light_level
        light = self._light
        light.caps[source_uuid] = level
        return self.resolved_light_level != old

    def _add_illumination_dimmer(self, source_uuid: UUID) -> bool:
        """Install one GridMap-owned one-step reduction of objective illumination."""
        old = self.resolved_light_level
        light = self._light
        light.dimmers.add(source_uuid)
        return self.resolved_light_level != old

    def _remove_light_modifier(self, source_uuid: UUID) -> bool:
        """Remove one GridMap-owned illumination contribution, cap or dimmer."""
        old = self.resolved_light_level
        light = self._light
        light.illuminations.pop(source_uuid, None)
        light.caps.pop(source_uuid, None)
        light.dimmers.discard(source_uuid)
        return self.resolved_light_level != old

    @property
    def resolved_light_level(self) -> LightLevel:
        """Objective light level (no observer). Lights brighten, darkness overrides."""
        return _resolve_light_contributions(self._light, self.default_light)

    def directions_toward(self, other_position: WorldPosition) -> Tuple[str, ...]:
        """Return tile-relative cardinal directions touched by a transition."""
        if self.position is None:
            return ()

        dx = other_position[0] - self.position[0]
        dy = other_position[1] - self.position[1]
        directions = []
        if dx > 0:
            directions.append("east")
        elif dx < 0:
            directions.append("west")
        if dy > 0:
            directions.append("north")
        elif dy < 0:
            directions.append("south")
        return tuple(directions)

    @classmethod
    def create(cls, position: WorldPosition,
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
               default_light: LightLevel = LightLevel.BRIGHT_LIGHT) -> 'Tile':
        """Create support with compact authored movement costs."""
        validate_tile_creation_inputs(
            position, blocks_optics=blocks_optics,
            blocks_propagation=blocks_propagation, name=name,
            sprite_name=sprite_name, surface=surface,
            walking_cost=walking_cost, flying_cost=flying_cost,
            swimming_cost=swimming_cost, burrowing_cost=burrowing_cost,
            elevation_surface_kind=elevation_surface_kind,
            slope_axis=slope_axis, default_light=default_light,
        )
        tile_uuid = uuid4()

        return cls(
            uuid=tile_uuid,
            source_entity_uuid=tile_uuid,
            position=position,
            surface=surface if surface is not None else TileSurface(base_material=Material.STONE),
            blocks_optics=blocks_optics,
            blocks_propagation_field=blocks_propagation,
            name=name,
            sprite_name=sprite_name,
            walking_cost=walking_cost,
            flying_cost=flying_cost,
            swimming_cost=swimming_cost,
            burrowing_cost=burrowing_cost,
            elevation_surface_kind=elevation_surface_kind,
            slope_axis=slope_axis,
            default_light=default_light
        )

    @classmethod
    def _create_bulk(
        cls,
        position: WorldPosition,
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
        *,
        validate: bool = True,
    ) -> 'Tile':
        """Fast validated Tile construction for GridMap.bulk_load(), sharing immutable surfaces
        while allocating fresh per-tile private containers and registering in BaseBlock._registry."""
        if validate:
            validate_tile_creation_inputs(
                position, blocks_optics=blocks_optics,
                blocks_propagation=blocks_propagation, name=name,
                sprite_name=sprite_name, surface=surface,
                walking_cost=walking_cost, flying_cost=flying_cost,
                swimming_cost=swimming_cost, burrowing_cost=burrowing_cost,
                elevation_surface_kind=elevation_surface_kind,
                slope_axis=slope_axis, default_light=default_light,
            )
        cls._ensure_bulk_ready()
        return cls._create_bulk_unchecked(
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

    @classmethod
    def _ensure_bulk_ready(cls) -> None:
        global _TILE_MODEL_BUILT
        if not _TILE_MODEL_BUILT:
            build_creatable_models(cls)
            _TILE_MODEL_BUILT = True

    @classmethod
    def _bulk_populate_grid_tiles(
        cls,
        tiles_data: Any,
        tiles_map: Dict[WorldPosition, 'Tile'],
        by_uuid: Dict[UUID, WorldPosition],
        support_cols: Dict[Tuple[int, int], list],
        dirty_chunks: Set[Tuple[int, int]],
        spatial_chunk_size: int,
        fallback_set_tile: Any,
    ) -> int:
        """Create and insert non-existing tiles directly into GridMap indexes in one tight loop."""
        cls._ensure_bulk_ready()
        obj_new = _OBJECT_NEW
        obj_set = _OBJECT_SETATTR
        tpl_copy = _BULK_TILE_TEMPLATE_DICT.copy
        fields_tpl = _BULK_TILE_FIELDS_SET
        registry = BaseBlock._registry
        new_uuid = uuid4
        tile_light_cls = TileLight
        default_surface = _DEFAULT_STONE_SURFACE
        light_cls = LightLevel
        count = 0
        for x, y, z, walk_cost, swim_cost, light, surface in tiles_data:
            pos = (x, y, z)
            if pos in tiles_map or type(x) is not int or type(y) is not int or type(z) is not int or type(light) is not light_cls:
                fallback_set_tile(
                    x, y, z,
                    fire_event=False,
                    default_light=light,
                    walking_cost=walk_cost,
                    swimming_cost=swim_cost,
                    surface=surface,
                )
                count += 1
                continue
            tile_uuid = new_uuid()
            tile = obj_new(cls)
            d = tpl_copy()
            d["uuid"] = tile_uuid
            d["source_entity_uuid"] = tile_uuid
            d["blocks"] = {}
            d["condition_immunities"] = []
            d["contextual_condition_immunities"] = {}
            d["active_conditions"] = {}
            d["active_conditions_by_uuid"] = {}
            d["active_conditions_by_source"] = {}
            d["event_handlers"] = {}
            d["position"] = pos
            d["surface"] = surface if surface is not None else default_surface
            d["walking_cost"] = walk_cost
            d["swimming_cost"] = swim_cost
            d["default_light"] = light
            obj_set(tile, "__dict__", d)
            obj_set(tile, "__pydantic_extra__", None)
            obj_set(tile, "__pydantic_fields_set__", set(fields_tpl))
            obj_set(tile, "__pydantic_private__", {
                "_light": tile_light_cls({}, {}, set()),
                "_center_object_bands": {},
                "_residues": {},
                "_residue_names": {},
                "_hazardous_residues": set(),
                "_boundary_object_bands": {},
                "_entity_uuids": set(),
                "_spatial_condition_uuids": {},
                "_attached_light_sources": set(),
                "_concealment_holders": (),
            })
            registry[tile_uuid] = tile
            tiles_map[pos] = tile
            by_uuid[tile_uuid] = pos
            key = (x, y // spatial_chunk_size)
            col = support_cols.get(key)
            if col is None:
                support_cols[key] = [pos]
            else:
                col.append(pos)
            dirty_chunks.add(key)
            count += 1
        return count

    @classmethod
    def _create_bulk_unchecked(
        cls,
        position: WorldPosition,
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
    ) -> 'Tile':
        """Ultra-fast validated-inputs Tile construction using copied field templates and fresh containers."""
        tile_uuid = uuid4()
        tile = _OBJECT_NEW(cls)
        d = _BULK_TILE_TEMPLATE_DICT.copy()
        d["uuid"] = tile_uuid
        d["source_entity_uuid"] = tile_uuid
        d["blocks"] = {}
        d["condition_immunities"] = []
        d["contextual_condition_immunities"] = {}
        d["active_conditions"] = {}
        d["active_conditions_by_uuid"] = {}
        d["active_conditions_by_source"] = {}
        d["event_handlers"] = {}
        d["position"] = position
        d["name"] = name
        d["sprite_name"] = sprite_name
        d["surface"] = surface if surface is not None else _DEFAULT_STONE_SURFACE
        d["blocks_optics"] = blocks_optics
        d["blocks_propagation_field"] = blocks_propagation
        d["walking_cost"] = walking_cost
        d["flying_cost"] = flying_cost
        d["swimming_cost"] = swimming_cost
        d["burrowing_cost"] = burrowing_cost
        d["elevation_surface_kind"] = elevation_surface_kind
        d["slope_axis"] = slope_axis
        d["default_light"] = default_light
        _OBJECT_SETATTR(tile, "__dict__", d)
        _OBJECT_SETATTR(tile, "__pydantic_extra__", None)
        _OBJECT_SETATTR(tile, "__pydantic_fields_set__", set(_BULK_TILE_FIELDS_SET))
        _OBJECT_SETATTR(tile, "__pydantic_private__", {
            "_light": TileLight({}, {}, set()),
            "_center_object_bands": {},
            "_residues": {},
            "_residue_names": {},
            "_hazardous_residues": set(),
            "_boundary_object_bands": {},
            "_entity_uuids": set(),
            "_spatial_condition_uuids": {},
            "_attached_light_sources": set(),
            "_concealment_holders": (),
        })
        BaseBlock._registry[tile_uuid] = tile
        return tile


_TILE_MODEL_BUILT = False
_OBJECT_NEW = object.__new__
_OBJECT_SETATTR = object.__setattr__
_DEFAULT_STONE_SURFACE = TileSurface(base_material=Material.STONE)
_BULK_TILE_TEMPLATE_DICT: Dict[str, Any] = {
    "name": "Floor",
    "description": None,
    "uuid": None,
    "source_entity_uuid": None,
    "source_entity_name": None,
    "target_entity_uuid": None,
    "target_entity_name": None,
    "context": None,
    "blocks": None,
    "position": (0, 0, 0),
    "faction": None,
    "stealth_dc": None,
    "intrinsic_invisibility": False,
    "active_conditions": None,
    "active_conditions_by_uuid": None,
    "condition_immunities": None,
    "contextual_condition_immunities": None,
    "active_conditions_by_source": None,
    "event_handlers": None,
    "allow_events_conditions": True,
    "surface": _DEFAULT_STONE_SURFACE,
    "blocks_optics": False,
    "blocks_propagation_field": False,
    "sprite_name": None,
    "walking_cost": 1,
    "flying_cost": 1,
    "swimming_cost": 0,
    "burrowing_cost": 0,
    "elevation_surface_kind": ElevationSurfaceKind.ORDINARY,
    "slope_axis": None,
    "default_light": LightLevel.BRIGHT_LIGHT,
}
_BULK_TILE_FIELDS_SET = frozenset({
    "blocks_optics",
    "blocks_propagation_field",
    "burrowing_cost",
    "default_light",
    "elevation_surface_kind",
    "flying_cost",
    "name",
    "position",
    "slope_axis",
    "source_entity_uuid",
    "sprite_name",
    "surface",
    "swimming_cost",
    "uuid",
    "walking_cost",
})


# Factory locations are governed by the content-recovery visual overlay.
# Keep new Tile helper definitions below these authored factories.





def floor_factory(position: WorldPosition) -> Tile:
    """Create a floor tile (bright light, outdoor default)."""
    return Tile.create(position, name="Floor", sprite_name="floor.png")


def dark_floor_factory(position: WorldPosition) -> Tile:
    """Create a dark floor tile (darkness, dungeon default)."""
    return Tile.create(position, name="Floor", sprite_name="floor.png",
                       default_light=LightLevel.DARKNESS)


def wall_factory(position: WorldPosition) -> Tile:
    """Create a wall tile."""
    tile = Tile.create(
        position,
        walking_cost=0,
        flying_cost=0,
        blocks_optics=True,
        blocks_propagation=True,
        name="Wall",
        sprite_name="wall.png",
    )
    return tile


def water_factory(position: WorldPosition) -> Tile:
    """Create a water tile (can't walk, can see through, can swim)."""
    tile = Tile.create(
        position,
        walking_cost=0,
        swimming_cost=1,
        name="Water",
        sprite_name="water.png",
    )

    return tile


def difficult_terrain_factory(position: WorldPosition) -> Tile:
    """Create a difficult terrain tile (walking costs 2x movement)."""
    tile = Tile.create(
        position,
        walking_cost=2,
        name="Difficult Terrain",
        sprite_name="rough.png",
    )

    return tile


def validate_tile_creation_inputs(
    position: WorldPosition,
    *,
    blocks_optics: bool,
    blocks_propagation: bool,
    name: str,
    sprite_name: Optional[str],
    surface: Optional[TileSurface],
    walking_cost: int,
    flying_cost: int,
    swimming_cost: int,
    burrowing_cost: int,
    elevation_surface_kind: ElevationSurfaceKind,
    slope_axis: Optional[SlopeAxis],
    default_light: LightLevel,
) -> None:
    """Validate every Tile creation input before allocating owned values."""
    if (
        type(position) is not tuple
        or len(position) != 3
        or any(type(coordinate) is not int for coordinate in position)
    ):
        raise TypeError("tile position must be three exact integers")
    if type(blocks_optics) is not bool:
        raise TypeError("blocks_optics must be an exact boolean")
    if type(blocks_propagation) is not bool:
        raise TypeError("blocks_propagation must be an exact boolean")
    if type(name) is not str:
        raise TypeError("tile name must be a string")
    if sprite_name is not None and type(sprite_name) is not str:
        raise TypeError("sprite_name must be a string or None")
    if surface is not None and type(surface) is not TileSurface:
        raise TypeError("surface must be a TileSurface or None")
    for cost_name, cost in {
        "walking_cost": walking_cost,
        "flying_cost": flying_cost,
        "swimming_cost": swimming_cost,
        "burrowing_cost": burrowing_cost,
    }.items():
        if type(cost) is not int or cost < 0:
            raise ValueError(
                f"{cost_name} must be a nonnegative strict integer"
            )
    if type(default_light) is not LightLevel:
        raise TypeError("default_light must be a LightLevel")
    validate_elevation_surface_tuple(
        position[2],
        elevation_surface_kind,
        slope_axis,
    )


def resolve_tile_light_level(
    tile: Tile,
    default_light: LightLevel,
) -> LightLevel:
    """Preview objective light with another authored default, without mutation."""
    return _resolve_light_contributions(tile._light, default_light)


def _resolve_light_contributions(light: TileLight, default_light: LightLevel) -> LightLevel:
    if type(default_light) is not LightLevel:
        raise TypeError("default_light must be a LightLevel")
    brightest = default_light
    for level in light.illuminations.values():
        if level.value > brightest.value:
            brightest = level
    if light.dimmers and brightest.value > LightLevel.DARKNESS.value:
        brightest = LightLevel(brightest.value - 1)
    if not light.caps:
        return brightest
    darkest = min(light.caps.values(), key=lambda level: level.value)
    return LightLevel(min(brightest.value, darkest.value))


def tile_light_contributions(
    tile: Tile,
) -> Tuple[Dict[UUID, LightLevel], Dict[UUID, LightLevel]]:
    """Return detached GridMap-owned illumination and cap contributions."""
    light = tile._light
    return dict(light.illuminations), dict(light.caps)


def tile_light_dimmers(tile: Tile) -> FrozenSet[UUID]:
    """Return the sources lowering this tile's light one level."""
    return frozenset(tile._light.dimmers)


def validate_tile_owned_movement_graph(tile: Tile) -> None:
    """Authenticate every locally owned movement value and modifier row."""
    if tile.source_entity_uuid != tile.uuid or BaseBlock.get(tile.uuid) is not tile:
        raise ValueError("Tile registry ownership is not current")
    values = tile.movement_cost_values()
    if len({value.uuid for value in values}) != len(values):
        raise ValueError("Tile movement value identities are not distinct")
    modifiers = []
    for value in values:
        if value.source_entity_uuid != tile.uuid or ModifiableValue.get(value.uuid) is not value:
            raise ValueError("Tile movement value ownership is not current")
        modifiers.extend(row.modifier for row in value.modifiers)
    if len({modifier.uuid for modifier in modifiers}) != len(modifiers):
        raise ValueError("Tile movement modifier identities are not distinct")
    if any(
        modifier.source_entity_uuid != tile.uuid
        or BaseObject.get(modifier.uuid) is not modifier
        for modifier in modifiers
    ):
        raise ValueError("Tile movement modifier ownership is not current")


def release_tile_owned_movement_graph(tile: Tile) -> None:
    """Release one detached Tile's authenticated movement values."""
    validate_tile_owned_movement_graph(tile)
    for value in tile.movement_cost_values():
        retire_value(value)
    BaseBlock.unregister(tile.uuid)
