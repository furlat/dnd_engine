"""The lab sidecar's state and requests (agent_docs/plans/LAB_SIDECAR_SCOPE_2026-11-02.md).

The lab holds one built map as play projects it for an audience with no creature, the spectator: every request that
changes the world runs play's operation path over its own interval, so its after-values are play's rows and its
world is play's fold. A probe is a viewpoint with no body: sight by play's own view, paths by play's own search.
"""
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from dnd.blocks.sensory import spatial_senses_system
from dnd.content.items.environment_item_builders import (
    build_authored_door, build_directional_door, build_directional_wall, build_solid_wall)
from dnd.content.items.window_builders import place_window
from dnd.content_system.bootstrap import bootstrap_content_system
from dnd.content_system.runtime import SERVER_CONTENT_SYSTEM_RUNTIME
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorSwing
from dnd.core.navigation import route, route_connector_commands, route_units
from dnd.items.environment_interactables import set_item_lit, set_item_open
from dnd.player.application import AudienceRuntime, capture_recorded_operation, initialize_recorded_audiences
from dnd.player.audience import PlayerAudience
from dnd.player.content import UIContentManifest
from dnd.player.content_composition import ui_content_manifest
from dnd.player.facts import PlayerWorld, StructureObject, StructureRows, StructureTile
from dnd.player.history import live_history
from dnd.player.session import Operation, operation_light, operation_roots
from dnd.player.structure import connector_is_structure, object_is_structure, presented_object, structure_snapshot
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.types.event_facts import WorldConnectorState
from dnd.types.position import WorldPosition
from dnd.types.senses import SightProbe
from dnd.types.world import LightLevel, MovementMode
from dnd.core.elevation import support_distance_feet
from dnd.world_authoring import (
    damage_world_item, destroy_world_item, place_world_item, remove_world_item, remove_world_tile, set_world_tile,
    world_item)
from server.lab.model import (
    Changed, DoorPlace, Export, ItemDamage, ItemDestroy, ItemRemove, Jump, LabReply, LabRequest, LightAdd, LightMove, LightRemove,
    LightSource, LitCell, MapExport, ObjectLight, ObjectOpen, Path, PathStep, Probe, Route, Seen, Sight, TileLight,
    TileRemove, TileSet, WallPlace, WindowPlace)

SPECTATOR = 'lab'
MOVEMENT = {'walk': MovementMode.WALKING, 'fly': MovementMode.FLYING, 'swim': MovementMode.SWIMMING,
            'burrow': MovementMode.BURROWING}


@dataclass(slots=True)
class Lab:
    """One built map as play projects it for the spectator (its projection state, the capture checkpoint and the
    session world), the content catalog, the accepted world revision (one more per accepted change), and the
    lights the lab added, by the client's ids."""
    runtime: AudienceRuntime
    catalog: UIContentManifest
    world: PlayerWorld
    author: UUID
    build: UUID = field(default_factory=uuid4)     # this process's build: its ids hold only for it
    revision: int = 0
    lights: dict[str, UUID] = field(default_factory=dict)


def open_lab(battlefield_id: str) -> Lab:
    """Build the map with no session and start play's projection for the spectator (an opus map: the
    `battlefield.xyz_test_map` id with `OPUS_MAP` set, as the server reads it)."""
    if not SERVER_CONTENT_SYSTEM_RUNTIME.is_installed:
        SERVER_CONTENT_SYSTEM_RUNTIME.install(bootstrap_content_system())
    reset_engine_runtime()
    build_battlefield(battlefield_id)
    catalog = ui_content_manifest()
    spectator = PlayerAudience(controlled=(), observers=(uuid4(),))
    runtimes, initializations = initialize_recorded_audiences({SPECTATOR: spectator}, frozenset(), battlefield_id,
                                                              catalog, live_history())
    return Lab(runtimes[SPECTATOR], catalog, initializations[SPECTATOR].world, uuid4())


def answer(lab: Lab, request: LabRequest) -> LabReply:
    match request:
        case Export():
            return export(lab)
        case Sight():
            return sight(request.probe)
        case Path():
            return path(request.probe, request.waypoints)
        case Jump():
            return jump(request.probe, request.to, request.distance_feet)
        case LightAdd():
            return light_add(lab, request)
        case LightMove():
            return operate(lab, lambda: get_map().move_light_source(lab.lights[request.light], request.position))
        case LightRemove():
            return operate(lab, lambda: get_map().remove_light_source(lab.lights.pop(request.light)))
        case TileSet():
            return operate(lab, lambda: set_world_tile(request.position, author_uuid=lab.author,
                                                       surface=request.surface, default_light=request.default_light))
        case TileRemove():
            return tile_remove(lab, request.position)
        case WallPlace() | DoorPlace() | WindowPlace():
            return place(lab, request)
        case ItemRemove():
            return operate(lab, lambda: remove_world_item(world_item(request.item), author_uuid=lab.author))
        case ObjectOpen():
            return operate(lab, lambda: set_item_open(world_item(request.item), request.open, author_uuid=lab.author),
                           named=request.item)
        case ObjectLight():
            return operate(lab, lambda: set_item_lit(world_item(request.item), request.lit, author_uuid=lab.author),
                           named=request.item)
        case ItemDestroy():
            return operate(lab, lambda: destroy_world_item(world_item(request.item)), named=request.item)
        case ItemDamage():
            return operate(lab, lambda: damage_world_item(world_item(request.item), request.amount, request.damage_type,
                                                          author_uuid=lab.author), named=request.item)


def emitters(lab: Lab) -> dict[UUID, LightSource]:
    """The grid's lit emitters as the export lists them, by source."""
    grid = get_map()
    named = {source: name for name, source in lab.lights.items()}
    rows = {}
    for source, anchor, _, _ in grid.light_source_rows():
        light = grid.light_source(source)
        assert light is not None
        rows[source] = LightSource(source=source, anchor=anchor, lab_id=named.get(source), position=light.position,
            base_height_steps=light.base_height_steps, height_feet=light.height_feet, lit=True,
            appearance=light.appearance, very_bright_radius_feet=light.very_bright_radius_feet,
            bright_radius_feet=light.bright_radius_feet, dim_radius_feet=light.dim_radius_feet)
    return rows


def export(lab: Lab) -> MapExport:
    """The map as it stands, with no seat: play's structure snapshot of the session world, every other object with
    the connectors it carries, the grid's lights and each tile's light."""
    world = lab.runtime.session.world
    lights = emitters(lab)
    by_key = lambda row: str(row[0])
    return MapExport(
        build=lab.build,
        world=lab.world,
        structure=structure_snapshot(world, set()),
        objects=tuple(presented_object(world, state)[0] for _, state in sorted(world.objects.items(), key=by_key)
                      if not object_is_structure(state)),
        connectors=tuple(connector for _, connector in sorted(world.connectors.items(), key=by_key)
                         if not connector_is_structure(world, connector)),
        lights=tuple(lights[source] for source in sorted(lights, key=str)),
        tile_light=tuple(TileLight(position=position, default_light=tile.default_light,
                                   resolved_light=tile.resolved_light) for position, tile in sorted(world.tiles.items())))


def sight(probe: Probe) -> Seen:
    """What would be seen from the probe, by every observer's own view."""
    seen = spatial_senses_system.probe_view(SightProbe(origin=probe.position, max_distance=probe.sight_range_cells,
        sense_modes=tuple((mode.sense_type, mode.range_feet) for mode in probe.senses),
        ordinary_sight=probe.ordinary_sight))
    return Seen(cells=tuple(LitCell(position=position, light=LightLevel(light)) for position, light in seen))


def path(probe: Probe, waypoints: tuple[WorldPosition, ...]) -> Route:
    """Play's path search from the probe's position through each waypoint in turn, with its movement and one
    budget for the whole route (each leg spends its cost), for no creature."""
    grid = get_map()
    mode = MOVEMENT[probe.movement]
    budget = None if probe.movement_feet is None else probe.movement_feet / 5
    steps = [PathStep(position=probe.position, elevation_feet=grid.get_support_elevation_feet(probe.position),
                      mode=mode.value)]
    for target in waypoints:
        routes = grid.compute_paths(steps[-1].position, None if budget is None else int(budget), None, mode)
        leg, cost = route(routes, target), route_units(routes, target)
        if leg is None or cost is None:
            # Play's search says only reachable or not; a target with no support is one fact it rests on.
            reason = (None if grid.has_tile(*target) else
                      f'{target} has no support: walks and flights end on supports (no mid-air stops)')
            return Route(reachable=False, steps=tuple(steps), reason=reason)
        commands = route_connector_commands(routes, target)
        for index, position in enumerate(leg[1:], start=1):
            command = commands.get(index)
            connector = grid.get_connector(command.connector_uuid) if command is not None else None
            steps.append(PathStep(position=position, elevation_feet=grid.get_support_elevation_feet(position),
                                  mode=connector.kind.value if connector is not None else mode.value,
                                  connector=connector.uuid if connector is not None else None,
                                  connector_id=connector.authored_id if connector is not None else None))
        budget = None if budget is None else budget - cost
    return Route(reachable=True, steps=tuple(steps))


def jump(probe: Probe, to: WorldPosition, distance_feet: int) -> Route:
    """Play's jump rule for no creature: a landing within the jump's distance (support distance, as `Jump` measures
    it) that the transfer from the take-off reaches clear (`transfer_clear`, as `Jump` checks it at take-off). The
    reply carries both heights and the drop; play applies fall damage for it."""
    grid = get_map()
    start = PathStep(position=probe.position, elevation_feet=grid.get_support_elevation_feet(probe.position), mode='jump')
    distance = support_distance_feet(probe.position, to)
    if distance > distance_feet:
        return Route(reachable=False, steps=(start,), reason=f'{to} is {distance} ft away, beyond a {distance_feet} ft jump')
    if not grid.transfer_clear(probe.position, [to], None)[0]:
        return Route(reachable=False, steps=(start,), reason=f'the jump to {to} is blocked or has no free landing')
    landing = PathStep(position=to, elevation_feet=grid.get_support_elevation_feet(to), mode='jump')
    return Route(reachable=True, steps=(start, landing),
                 drop_feet=max(0.0, start.elevation_feet - landing.elevation_feet))


def tile_remove(lab: Lab, position: WorldPosition) -> Changed:
    """Remove a support, by play's authoring rule: a cell with no tile is refused, and so is a tile objects stand on
    (the refusal names them: remove or destroy them first)."""
    grid = get_map()
    if not grid.has_tile(*position):
        raise ValueError(f'There is no tile at {position}')
    standing = sorted((lab.runtime.session.world.objects[identity].item.name, str(identity))
                      for identity in grid.get_objects_at(position) if identity in lab.runtime.session.world.objects)
    if standing:
        raise ValueError(f'The tile at {position} holds {", ".join(f"{name} ({identity})" for name, identity in standing)}: '
                         f'a tile is removed only when nothing stands on it')
    return operate(lab, lambda: remove_world_tile(position, author_uuid=lab.author))


def light_add(lab: Lab, request: LightAdd) -> Changed:
    if request.light in lab.lights:
        raise ValueError(f'Light {request.light} already exists')
    def add() -> None:
        lab.lights[request.light] = get_map().add_light_source(
            request.position, request.bright_feet, request.dim_feet, anchor_uuid=request.anchor,
            very_bright_radius_feet=request.very_bright_feet, appearance=request.appearance,
            height_feet=request.height_feet)
    return operate(lab, add)


def place(lab: Lab, request: WallPlace | DoorPlace | WindowPlace) -> Changed:
    """A wall, door or window on a cell's side, built as the opus kit builds it; the reply names what it placed."""
    placed: list[UUID] = []
    def make() -> None:
        match request:
            case WallPlace():
                item = (build_solid_wall(request.kit, uuid4()) if request.kit
                        else build_directional_wall(material=request.material))
            case DoorPlace():
                item = (build_authored_door(request.item, is_open=request.is_open, swing=DoorSwing.OUTWARD)
                        if request.item else build_directional_door(is_open=request.is_open))
            case WindowPlace():
                assembly = place_window(request.family, request.position, request.side,
                                        source_entity_uuid=lab.author)
                placed.extend((assembly.wall.uuid,) + (() if assembly.insert is None else (assembly.insert.uuid,)))
                return
        place_world_item(item, request.position, author_uuid=lab.author, boundary_direction=request.side,
                         base_height_steps=request.position[2])
        placed.append(item.uuid)
    changed = operate(lab, make)
    return changed.model_copy(update={'placed': tuple(placed)})


def operate(lab: Lab, change: Callable[[], object], *, named: UUID | None = None) -> Changed:
    """Run one change to the world, then play's operation path over its interval for the spectator. The reply is
    play's structure rows as after-values (each record's last row, removals by key; no lineage timing outside an
    operation), the `named` object as it now is when it is not structure, the cells whose light changed (each at
    its light now), the grid's emitters added, changed or gone, and the cells the changed structure stands on. The
    `named` object comes whole as it now is (its hit points included), structure or not. An accepted change advances
    the revision."""
    before = emitters(lab)
    start = EventQueue.event_cursor()
    try:
        change()
    finally:
        # Whatever the change published is captured, even when it failed partway: the spectator never skips a fact.
        end = EventQueue.event_cursor()
        updates, _ = capture_recorded_operation({SPECTATOR: lab.runtime},
            Operation(start, end, operation_roots(start, end)), lab.catalog, history=live_history(), ai_seats={})
    lab.revision += 1
    update = updates.get(SPECTATOR)
    changes = () if update is None else (
        tuple(change for lineage in update.lineages for change in lineage.structure_changes) + update.structure_changes)
    tiles: dict[WorldPosition, StructureTile | None] = {}
    objects: dict[UUID, StructureObject | None] = {}
    connectors: dict[UUID, WorldConnectorState | None] = {}
    looks, structures = {}, {}
    for structure_change in changes:
        rows = structure_change.rows
        looks.update((row.look_id, row) for row in rows.tile_looks)
        structures.update((row.structure_id, row) for row in rows.boundary_structures)
        tiles.update({**{row.position: row for row in rows.tiles}, **dict.fromkeys(structure_change.tiles_removed)})
        objects.update({**{row.look.item_uuid: row for row in rows.objects},
                        **dict.fromkeys(structure_change.objects_removed)})
        connectors.update({**{row.connector_uuid: row for row in rows.connectors},
                           **dict.fromkeys(structure_change.connectors_removed)})
    world = lab.runtime.session.world
    state = world.objects.get(named) if named is not None else None
    after = emitters(lab)
    after_tiles = tuple(row for row in tiles.values() if row is not None)
    after_objects = tuple(row for row in objects.values() if row is not None)
    return Changed(
        structure=StructureRows(tile_looks=tuple(looks.values()), boundary_structures=tuple(structures.values()),
                                tiles=after_tiles, objects=after_objects,
                                connectors=tuple(row for row in connectors.values() if row is not None)),
        tiles_removed=tuple(key for key, row in tiles.items() if row is None),
        objects_removed=tuple(key for key, row in objects.items() if row is None),
        connectors_removed=tuple(key for key, row in connectors.items() if row is None),
        objects=() if state is None else (presented_object(world, state)[0],),
        light=tuple(LitCell(position=position, light=world.tiles[position].resolved_light)
                    for position in sorted(operation_light(start, end)) if position in world.tiles),
        lights=tuple(row for source, row in sorted(after.items(), key=lambda item: str(item[0]))
                     if before.get(source) != row),
        lights_removed=tuple(sorted(before.keys() - after.keys(), key=str)),
        cells=tuple(sorted({*(row.position for row in after_tiles), *(row.placement.position for row in after_objects),
                            *(key for key, row in tiles.items() if row is None)})))
