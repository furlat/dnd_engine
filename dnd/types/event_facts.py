"""Shared passive event vocabulary and world after-values."""

from dnd.types.position import WorldPosition

from dataclasses import dataclass
from enum import Enum
from typing import Annotated, Tuple, Optional, TypedDict
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StrictInt, with_config
from dnd.types.materials import TileSurface
from dnd.types.world import LightLevel
from dnd.types.residues import TileResidueState
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.core.traversal_connectors import ConnectorActionCostType, ConnectorProvocationPolicy, TraversalConnectorKind, TraversalConnector


class EventType(str, Enum):
    """Kinds of state transitions that handlers and logs can subscribe to."""

    BASE_ACTION = "base_action"
    ACTION_APPLICATION_COMMITTED = "action_application_committed"
    ACTION_COSTS_COMMITTED = "action_costs_committed"
    CONDITION_MEMBERSHIP_COMMITTED = "condition_membership_committed"
    REST_RESOURCES_RECOVERED = "rest_resources_recovered"
    PERMANENT_FEATURE_USED = "permanent_feature_used"
    REST_COMPLETED = "rest_completed"
    SPELL_MASTERY_STUDIED = "spell_mastery_studied"
    SPELLBOOK_CHANGED = "spellbook_changed"
    SPELL_PREPARATION_CHANGED = "spell_preparation_changed"
    ACTOR_SHEET = "actor_sheet"
    ATTACK = "attack"
    MOVEMENT = "movement"
    STEP_MOVEMENT = "step_movement"
    FORCED_MOVEMENT = "forced_movement"
    PORTAL_TRANSFER = "portal_transfer"
    MECHANISM_ACTIVATION = "mechanism_activation"
    ABILITY_CHECK = "ability_check"
    SAVING_THROW = "saving_throw"
    SKILL_CHECK = "skill_check"
    INFLICT_DAMAGE = "inflicted_damage"
    TAKE_DAMAGE = "take_damage"
    DAMAGE_APPLIED = "damage_applied"
    HEAL = "heal"
    HEALING_APPLIED = "healing_applied"
    MAXIMUM_HIT_POINT_REDUCTION = "maximum_hit_point_reduction"
    TEMPORARY_HIT_POINTS_CHANGED = "temporary_hit_points_changed"
    CAST_SPELL = "cast_spell"
    ATTACK_MISS = "attack_miss"
    ATTACK_HIT = "attack_hit"
    ATTACK_CRITICAL = "attack_critical"
    CONDITION_APPLICATION = "condition_application"
    CONDITION_REMOVAL = "condition_removal"
    CONDITION_STATE_CHANGED = "condition_state_changed"
    WEAPON_EQUIP = "weapon_equip"
    WEAPON_UNEQUIP = "weapon_unequip"
    ARMOR_EQUIP = "armor_equip"
    ARMOR_UNEQUIP = "armor_unequip"
    SHIELD_EQUIP = "shield_equip"
    SHIELD_UNEQUIP = "shield_unequip"
    ITEM_LOCATION_STATE = "item_location_state"
    ITEM_HOLDINGS_RELEASED = "item_holdings_released"
    ITEM_DESTRUCTION = "item_destruction"
    ITEM_CHARGE_CONSUMPTION = "item_charge_consumption"
    WORLD_INITIALIZED = "world_initialized"
    WORLD_MODIFIED = "world_modified"
    ENTITY_CREATED = "entity_created"
    ENTITY_FACTION_CHANGED = "entity_faction_changed"
    CONTROLLER_ASSIGNMENT_CHANGED = "controller_assignment_changed"
    SUMMON_ADMISSION = "summon_admission"
    ENTITY_LEVEL_ADDED = "entity_level_added"
    ENTITY_LEVEL_REMOVED = "entity_level_removed"

    TRIGGER_EVENT = "trigger_event"

    DICE_ROLL = "dice_roll"
    D20_ROLL_RESULT = "d20_roll_result"
    ATTACK_D20_ROLL_RESULT = "attack_d20_roll"
    SAVE_D20_ROLL_RESULT = "save_d20_roll"
    CHECK_D20_ROLL_RESULT = "check_d20_roll"
    DAMAGE_ROLL_RESULT = "damage_roll_result"
    SPELL_DAMAGE_ROLL_RESULT = "spell_damage_roll_result"
    EFFECT_APPLICATION = "spatial_effect_application"
    HEAL_ROLL_RESULT = "heal_roll_result"
    ENEMY_SPOTTED = "enemy_spotted"
    ENEMY_KILLED = "enemy_killed"
    ENEMY_ENGAGED = "enemy_engaged"

    SPATIAL_ENTITY_ENTERED = "spatial_entity_entered"
    SPATIAL_ENTITY_LEFT = "spatial_entity_left"
    SPATIAL_TILE_CHANGED = "spatial_tile_changed"
    SPATIAL_OBJECT_PLACED = "spatial_object_placed"
    SPATIAL_OBJECT_REMOVED = "spatial_object_removed"
    SPATIAL_PERCEIVABILITY_CHANGED = "spatial_perceivability_changed"
    SPATIAL_LIGHT_CHANGED = "spatial_light_changed"
    SPATIAL_LIGHT_SOURCES_CHANGED = "spatial_light_sources_changed"
    SPATIAL_OBJECT_CHANGED = "spatial_object_changed"
    TRAVERSAL_CONNECTOR_CHANGED = "traversal_connector_changed"
    MOVEMENT_COLLISION = "movement_collision"
    SENSORY_UPDATE = "sensory_update"
    SPATIAL_EFFECT_CHANGED = "spatial_effect_changed"
    SPATIAL_EFFECT_INTERACTION = "spatial_effect_interaction"
    AREA_REACHED = "area_reached"
    AREA_ENTERED = "area_entered"
    AREA_LEFT = "area_left"
    FIRE_EXPOSURE = "fire_exposure"
    EXPOSED_FLAME_IGNITED = "exposed_flame_ignited"
    WIND_EXPOSURE = "wind_exposure"

    ENCOUNTER_START = "encounter_start"
    ENCOUNTER_END = "encounter_end"
    INITIATIVE_ORDER_CHANGED = "initiative_order_changed"
    ROUND_START = "round_start"
    ROUND_END = "round_end"
    TURN_START = "turn_start"
    TURN_END = "turn_end"
    LIFE_STATE_CHANGE = "life_state_change"
    REVIVE = "revive"
    DEATH_SAVE = "death_save"
    INSTANT_DEATH = "instant_death"
    DEATH = "death"



class LandingKind(str, Enum):
    """Actual support contact for one forced movement leg."""

    GROUND = "ground"
    FALL = "fall"
    CONTROLLED = "controlled"
    IMPACT = "impact"


class MovementTrajectory(str, Enum):
    """Geometry used to present an ordered voluntary movement transition."""

    PATH = "path"
    DIRECT_ARC = "direct_arc"
    CONNECTOR_TRANSFER = "connector_transfer"



class SpatialChangeType(str, Enum):
    """Types of spatial changes that can occur."""
    ENTITY_ENTERED = "entity_entered"
    ENTITY_LEFT = "entity_left"
    TILE_CHANGED = "tile_changed"
    TILES_CHANGED = "tiles_changed"
    TILE_CREATED = "tile_created"
    TILE_REMOVED = "tile_removed"
    OBJECT_PLACED = "object_placed"
    OBJECT_REMOVED = "object_removed"
    PERCEIVABILITY_CHANGED = "perceivability_changed"
    LIGHT_CHANGED = "light_changed"
    LIGHT_SOURCES_CHANGED = "light_sources_changed"
    OBJECT_CHANGED = "object_changed"
    MOVEMENT_COLLISION = "movement_collision"



class GroupEntryKind(str, Enum):
    """Where one simultaneous group was opened (plan §5.2)."""

    AREA_APPLICATION = "area_application"
    ZONE_INSTALL = "zone_install"
    ZONE_MOVE = "zone_move"
    ZONE_REMOVE = "zone_remove"
    REACTION = "reaction"
    WALL_FORMATION = "wall_formation"
    CAST_LOOP = "cast_loop"
    NESTED_BATCH = "nested_batch"
    ROUND_STEP = "round_step"
    TRAP_FIRE = "trap_fire"
    PORTAL_TRANSFER = "portal_transfer"
    MATERIAL_INTERACTION = "material_interaction"
    DEPLOYMENT = "deployment"
    # One creature's move step: its facts (left, entered, the zones and lights that follow it)
    # settle perception once; it is not simultaneous, so handlers run as without a group.
    MOVE_STEP = "move_step"


# The entries whose facts happen at once: inside them, after-group handlers, summon departures and
# reactions wait for the group's settlement (plan §5.3). A move step is one creature's own step.
SIMULTANEOUS_ENTRIES: frozenset[GroupEntryKind] = frozenset(GroupEntryKind) - {GroupEntryKind.MOVE_STEP}
# What a move step causes and joins it: the zones anchored to the mover follow it. Any other entry
# opened inside a step starts after the step's facts settled.
JOINS_A_STEP: frozenset[GroupEntryKind] = frozenset({GroupEntryKind.ZONE_MOVE})


class HandlerGroupDispatch(str, Enum):
    """When a handler runs relative to an open simultaneous group (plan §5.3)."""

    INLINE = "inline"
    AFTER_GROUP = "after_group"


class EventPhase(str, Enum):
    """Lifecycle phase for one logical event lineage.

    `DECLARATION`, `EXECUTION`, and `EFFECT` are handler-visible phases.
    `COMPLETION` stores final lineage and combat-log data but does not dispatch
    event handlers. `CANCEL` records an aborted lineage.
    """

    DECLARATION = "declaration"
    EXECUTION = "execution"
    EFFECT = "effect"
    COMPLETION = "completion"
    CANCEL = "cancel"



class WorldTileState(BaseModel):
    """Complete renderer-neutral state of one admitted support Tile."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tile_uuid: UUID
    position: WorldPosition
    surface: TileSurface
    name: str
    blocks_optics: bool
    blocks_propagation: bool
    walking_cost: StrictInt = Field(ge=0)
    flying_cost: StrictInt = Field(ge=0)
    swimming_cost: StrictInt = Field(ge=0)
    burrowing_cost: StrictInt = Field(ge=0)
    elevation_steps: StrictInt
    surface_kind: ElevationSurfaceKind
    slope_axis: Optional[SlopeAxis] = None
    default_light: LightLevel
    resolved_light: LightLevel
    condition_names: Tuple[str, ...] = ()
    residues: tuple[TileResidueState, ...] = ()


def tile_own_condition_names(tile: WorldTileState) -> Tuple[str, ...]:
    """A tile's own condition names; its residues' material names follow them, in residue order
    (`Tile.condition_names`)."""
    return tile.condition_names[:len(tile.condition_names) - len(tile.residues)]


def tile_residue_names(tile: WorldTileState) -> Tuple[str, ...]:
    """The material names of a tile's residues, in its residue order."""
    return tile.condition_names[len(tile.condition_names) - len(tile.residues):]


class WorldTileChanges(TypedDict, total=False):
    """A known tile's changed scalars on the player wire: present fields replace its values, omitted fields are
    unchanged. A tile's surface and name never change for its uuid; its conditions and residues have their own rows."""

    __pydantic_config__ = ConfigDict(extra="forbid")

    blocks_optics: bool
    blocks_propagation: bool
    walking_cost: Annotated[StrictInt, Field(ge=0)]
    flying_cost: Annotated[StrictInt, Field(ge=0)]
    swimming_cost: Annotated[StrictInt, Field(ge=0)]
    burrowing_cost: Annotated[StrictInt, Field(ge=0)]
    surface_kind: ElevationSurfaceKind
    slope_axis: Optional[SlopeAxis]
    default_light: LightLevel


@with_config(ConfigDict(extra="forbid"))
class KeyedTileFields(TypedDict, total=False):
    """The Tile fields a keyed change can carry: present fields replace the recorded values."""

    walking_cost: Annotated[StrictInt, Field(ge=0)]
    flying_cost: Annotated[StrictInt, Field(ge=0)]
    swimming_cost: Annotated[StrictInt, Field(ge=0)]
    burrowing_cost: Annotated[StrictInt, Field(ge=0)]
    blocks_optics: bool
    blocks_propagation: bool
    surface_kind: ElevationSurfaceKind
    slope_axis: Optional[SlopeAxis]
    default_light: LightLevel
    condition_names: Tuple[str, ...]


class KeyedResidueChange(BaseModel):
    """One material's keyed change on one Tile: the writer names the key, completion reads its after-value."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    residue_id: str
    # The contribution row the deposit appended or grew; None when no contribution row changed. The fold
    # applies the whole material `state`; the key is for E3-world's per-contribution disclosure.
    contribution_index: Optional[StrictInt] = Field(default=None, ge=0)
    # The material's after-value on the tile; None once it is removed.
    state: Optional[TileResidueState] = None


class KeyedTileChange(BaseModel):
    """One Tile's keyed change (plan Q4 (W)): the fields and materials one writer changed, with their after-values."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    position: WorldPosition
    fields: KeyedTileFields = Field(default_factory=lambda: KeyedTileFields())
    residues: Tuple[KeyedResidueChange, ...] = ()


class WorldConnectorState(BaseModel):
    """Complete renderer-neutral state of one admitted connector."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    connector_uuid: UUID
    frame_uuid: Optional[UUID] = Field(default=None, exclude_if=lambda value: value is None)
    authored_id: str
    kind: TraversalConnectorKind
    presentation_key: str
    endpoints: Tuple[WorldPosition, WorldPosition]
    support_tile_uuids: Tuple[UUID, UUID]
    endpoint_elevations_feet: Tuple[int, int]
    movement_cost_feet: StrictInt = Field(ge=0)
    owner_uuid: Optional[UUID] = Field(default=None, exclude_if=lambda value: value is None)
    flight_run_cells: Optional[StrictInt] = Field(default=None, ge=1, le=3, exclude_if=lambda value: value is None)
    structural: bool = Field(default=False, exclude_if=lambda value: not value)
    action_cost_type: Optional[ConnectorActionCostType] = None
    action_cost_amount: StrictInt = Field(default=0, ge=0)
    bidirectional: bool
    enabled: bool
    provocation_policy: ConnectorProvocationPolicy


def project_world_connector(
    connector: TraversalConnector,
) -> WorldConnectorState:
    """Project one live connector without runtime integrity derivations."""
    start, end = connector.endpoints
    return WorldConnectorState(
        connector_uuid=connector.uuid,
        frame_uuid=connector.aperture.frame_uuid if connector.aperture is not None else None,
        authored_id=connector.authored_id,
        kind=connector.kind,
        presentation_key=connector.presentation_key,
        endpoints=(start.position, end.position),
        support_tile_uuids=(start.support_tile_uuid, end.support_tile_uuid),
        endpoint_elevations_feet=(start.elevation_feet, end.elevation_feet),
        movement_cost_feet=connector.movement_cost_feet,
        owner_uuid=connector.owner_uuid,
        flight_run_cells=connector.flight_run_cells,
        structural=connector.structural,
        action_cost_type=connector.action_cost_type,
        action_cost_amount=connector.action_cost_amount,
        bidirectional=connector.bidirectional,
        enabled=connector.enabled,
        provocation_policy=connector.provocation_policy,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AppliedWorldFact:
    """What one recorded world fact changed in the world fold, as `world_facts.apply_world_fact` applied it.

    Each case fills it only from its own event: which records it wrote (and, for a residue, whether the tile held
    that material before). A seat-independent record read by every seat's world publication, which reads the
    values from the world as of the occurrence: never a compare of two world states. Tiles kept (same identity):
    `tiles` the event's own keyed changes (E2's records, written by the native writers), `tile_fields` the scalar
    fields a tile-field, elevation or condition fact wrote, `light` the cells whose objective light it wrote,
    `tile_conditions` the cells whose own condition names a condition fact wrote. `replaced` cells whose tile was
    written whole, created or removed; `objects` the objects written (`moved` those whose placement it wrote);
    `contents` each container's added and removed items; `connectors` each connector written, with its value
    before the event (None: absent), as the event carries it.
    """

    tiles: Tuple[KeyedTileChange, ...] = ()
    tile_fields: Tuple[Tuple[WorldPosition, frozenset[str]], ...] = ()
    new_residues: frozenset[Tuple[WorldPosition, str]] = frozenset()
    light: frozenset[WorldPosition] = frozenset()
    tile_conditions: frozenset[WorldPosition] = frozenset()
    replaced: frozenset[WorldPosition] = frozenset()
    objects: frozenset[UUID] = frozenset()
    moved: frozenset[UUID] = frozenset()
    contents: Tuple[Tuple[UUID, Tuple[UUID, ...], Tuple[UUID, ...]], ...] = ()
    connectors: Tuple[Tuple[UUID, Optional[WorldConnectorState]], ...] = ()


def written_cells(applied: AppliedWorldFact) -> frozenset[WorldPosition]:
    """Every cell whose tile the fact wrote, in any of its fields (a new residue's cell is one of `tiles`')."""
    return frozenset((*applied.replaced, *applied.light, *applied.tile_conditions,
                      *(change.position for change in applied.tiles), *(position for position, _ in applied.tile_fields)))
