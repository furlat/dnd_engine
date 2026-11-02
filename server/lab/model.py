"""The lab sidecar's messages (agent_docs/plans/LAB_SIDECAR_SCOPE_2026-11-02.md): the requests a line carries, the
replies, and the export document. Nested rows are the player protocol's own types, which the client's SDK decodes
by name (`StructureRows`, `StructureObject`, `StructureChange`, `PlayerWorld`)."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from dnd.core.layered_sight import SAMPLE_FEET
from dnd.player.facts import PlayerWorld, StructureObject, StructureRows
from dnd.types.event_facts import WorldConnectorState
from dnd.types.materials import Material, TileSurface
from dnd.types.position import WorldPosition
from dnd.types.senses import PERCEPTION_REACH_CELLS, SenseMode
from dnd.types.world import CardinalDirection, LightLevel
from server.protocol import schema_document

LIGHT_APPEARANCES = Literal['torch', 'neutral']


class Message(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)


class Probe(Message):
    """A viewpoint with no body (the human: "a probe that can query sensory with specific
    range/darkvision/movement/fly"): nothing is placed, nothing occupies a cell, nobody sees it."""

    position: WorldPosition
    senses: tuple[SenseMode, ...] = ()          # darkvision, devil's sight, truesight, blindsight, tremorsense
    sight_range_cells: int = PERCEPTION_REACH_CELLS   # a creature's in an encounter
    ordinary_sight: bool = True
    movement: Literal['walk', 'fly', 'swim', 'burrow'] = 'walk'   # the engine's movement modes
    movement_feet: int | None = None            # the movement budget; a flier needs one


# Requests --------------------------------------------------------------------------------------------------------
class Export(Message):
    op: Literal['export'] = 'export'


class Sight(Message):
    """What the probe would see: each visible support with its effective light (play's sensory composition)."""
    op: Literal['sight'] = 'sight'
    probe: Probe


class Path(Message):
    """The probe's route through the waypoints in order (from its position), leg by leg."""
    op: Literal['path'] = 'path'
    probe: Probe
    waypoints: tuple[WorldPosition, ...] = Field(min_length=1)


class LightAdd(Message):
    """A light the lab adds: free-standing, or hung on an object or creature (`anchor`), which it then follows."""
    op: Literal['light_add'] = 'light_add'
    light: str
    position: WorldPosition
    bright_feet: int
    dim_feet: int
    very_bright_feet: int = 0
    height_feet: int = SAMPLE_FEET              # emission height above its support
    anchor: UUID | None = None
    appearance: LIGHT_APPEARANCES = 'torch'


class LightMove(Message):
    op: Literal['light_move'] = 'light_move'
    light: str
    position: WorldPosition


class LightRemove(Message):
    op: Literal['light_remove'] = 'light_remove'
    light: str


class TileSet(Message):
    op: Literal['tile_set'] = 'tile_set'
    position: WorldPosition
    surface: TileSurface = TileSurface(base_material=Material.STONE)
    default_light: LightLevel = LightLevel.BRIGHT_LIGHT


class TileRemove(Message):
    op: Literal['tile_remove'] = 'tile_remove'
    position: WorldPosition


class WallPlace(Message):
    """A wall on a cell's side: an `environment.wall.*` kit, or a plain wall of the material."""
    op: Literal['wall_place'] = 'wall_place'
    position: WorldPosition
    side: CardinalDirection
    material: Material = Material.STONE
    kit: str | None = None


class DoorPlace(Message):
    """A door on a cell's side: an `environment.door.*` assembly, or the plain door."""
    op: Literal['door_place'] = 'door_place'
    position: WorldPosition
    side: CardinalDirection
    item: str | None = None
    is_open: bool = False


class WindowPlace(Message):
    op: Literal['window_place'] = 'window_place'
    position: WorldPosition
    side: CardinalDirection
    family: str = 'environment.window.fantasy_g8'


class ItemRemove(Message):
    op: Literal['item_remove'] = 'item_remove'
    item: UUID


class ObjectOpen(Message):
    """Open or close a door or a lidded container (a chest), through its own rule."""
    op: Literal['object_open'] = 'object_open'
    item: UUID
    open: bool


class ObjectLight(Message):
    """Light or put out a wall or standing torch."""
    op: Literal['object_light'] = 'object_light'
    item: UUID
    lit: bool


class ItemDestroy(Message):
    op: Literal['item_destroy'] = 'item_destroy'
    item: UUID


LabRequest = Annotated[Export | Sight | Path | LightAdd | LightMove | LightRemove | TileSet | TileRemove | WallPlace
                       | DoorPlace | WindowPlace | ItemRemove | ObjectOpen | ObjectLight | ItemDestroy,
                       Field(discriminator='op')]


class Envelope(Message):
    """One line in: the client's request id and the request."""
    id: int
    request: LabRequest


# Replies ---------------------------------------------------------------------------------------------------------
class LitCell(Message):
    position: WorldPosition
    light: LightLevel


class LightSource(Message):
    """An emitter: its identity, anchor (the object or creature it hangs on, if any), the client's id for a light
    the lab added, and its shape. Every listed light is lit (an unlit torch is an object whose state says so). The
    engine's lights have an appearance, not a colour."""
    source: UUID
    anchor: UUID | None
    lab_id: str | None
    position: WorldPosition
    base_height_steps: int
    height_feet: int
    lit: bool
    appearance: LIGHT_APPEARANCES
    very_bright_radius_feet: int
    bright_radius_feet: int
    dim_radius_feet: int


class TileLight(Message):
    position: WorldPosition
    default_light: LightLevel
    resolved_light: LightLevel


class MapExport(Message):
    """The whole map with no seat: the structure, every other object with its state and the connectors those
    objects carry, the lights and each tile's light. The engine has no map-wide ambient level: the tiles' default
    light is the map's setting."""
    world: PlayerWorld
    structure: StructureRows
    objects: tuple[StructureObject, ...]
    connectors: tuple[WorldConnectorState, ...]
    lights: tuple[LightSource, ...]
    tile_light: tuple[TileLight, ...]


class Seen(Message):
    """What a probe would see: each visible support with its effective light."""
    cells: tuple[LitCell, ...]


class PathStep(Message):
    position: WorldPosition
    mode: str                         # the probe's movement, or the kind of the connector this step takes
    connector: UUID | None = None
    connector_id: str | None = None   # the connector's authored id (its row is in the export's structure)


class Route(Message):
    reachable: bool
    steps: tuple[PathStep, ...] = ()


class Changed(Message):
    """What a change did, from the facts play publishes, in the export's format: the after-values of the structure
    rows it changed (play's own rows, without lineage timing) and the keys it removed, the object a request named
    as it now is when it is not structure (a chest, a torch), the cells whose light changed, the cells the changed
    structure stands on (sight there may differ: ask again), and what an edit placed."""
    structure: StructureRows = StructureRows()
    tiles_removed: tuple[WorldPosition, ...] = ()
    objects_removed: tuple[UUID, ...] = ()
    connectors_removed: tuple[UUID, ...] = ()
    objects: tuple[StructureObject, ...] = ()
    light: tuple[LitCell, ...] = ()
    cells: tuple[WorldPosition, ...] = ()
    placed: tuple[UUID, ...] = ()


LabReply = MapExport | Seen | Route | Changed


class Reply(Message):
    """One line out, naming its inputs: the request's id (None for a line that is not a request), the loaded map,
    the accepted world revision (one more per accepted change, in the order sent) and the request itself; then
    its result or error."""
    id: int | None
    map: str
    revision: int
    request: LabRequest | None = None
    ok: bool
    result: LabReply | None = None
    error: str | None = None


def lab_schema() -> dict:
    """The sidecar's published schema (`lab-sidecar-v1.schema.json`): a line in, a line out and the export file,
    with every protocol row they nest, for the SDKs' `decode_lab` / `decodeLab` by name."""
    return schema_document((('Envelope', Envelope), ('Reply', Reply), ('MapExport', MapExport)),
                           'https://neurodragon.invalid/contracts/lab-sidecar-v1.schema.json')

