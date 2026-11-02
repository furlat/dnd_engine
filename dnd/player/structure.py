"""The complete structure a seat receives whatever it observes (agent_docs/plans/STATIC_MAP_ENDPOINT_SCOPE_2026-11-02.md).

Architecture is its builders' explicit fact (`item.architecture`); a connector follows its assembly (its owner's or
frame's membership, else its builder's `structural` flag); every tile is structure through its static row and
shape. The records reuse the observation path's own looks, placements and content ids: one vocabulary.
"""

from dataclasses import dataclass, replace
from uuid import UUID

from dnd.core.events import WorldObjectState
from dnd.player.facts import (BoundaryStructureStatic, ObjectState, StructureChange, StructureObject, StructureRows,
    StructureTile, TileLook, WorldUpdate)
from dnd.player.world_columns import pack_placement, split_floor_item, structure_id, tile_look_id
from dnd.player.world_publication import floor_item
from dnd.types.cells import cell_in
from dnd.types.event_facts import AppliedWorldFact, WorldConnectorState, WorldTileState
from dnd.types.position import WorldPosition
from dnd.world_facts import StructureWrites, WorldFacts


def object_is_structure(state: WorldObjectState) -> bool:
    return state.item.architecture


def connector_is_structure(world: WorldFacts, connector: WorldConnectorState) -> bool:
    """A connector owned by, or framed in, an object is structure when that object is; an ownerless one when its
    builder said so."""
    anchor = connector.owner_uuid if connector.owner_uuid is not None else connector.frame_uuid
    if anchor is not None:
        owner = world.objects.get(anchor)
        return owner is not None and object_is_structure(owner)
    return connector.structural


def structure_tile(tile: WorldTileState) -> tuple[StructureTile, TileLook]:
    look = tile_look_id(tile.surface, tile.name)
    return (StructureTile(tile_uuid=tile.tile_uuid, position=tile.position, look=look,
                          elevation_steps=tile.elevation_steps, surface_kind=tile.surface_kind,
                          slope_axis=tile.slope_axis),
            TileLook(look_id=look, surface=tile.surface, name=tile.name))


def presented_object(world: WorldFacts, state: WorldObjectState) -> tuple[StructureObject, BoundaryStructureStatic | None]:
    """An object's look, state (its lights included) and placement, as no seat in particular sees it (no residues,
    no concealment), with the boundary structure row its state names."""
    item = state.item
    look, full = split_floor_item(floor_item(item, (), item.face_appearances))
    anchor = world.tiles.get(state.placement.position)
    placement = pack_placement(state.placement, anchor.tile_uuid if anchor is not None else None)
    static = (BoundaryStructureStatic(structure_id=structure_id(item.boundary_structure), structure=item.boundary_structure)
              if item.boundary_structure is not None else None)
    return StructureObject(look=look, state=full, placement=placement), static


def structure_object(world: WorldFacts, state: WorldObjectState) -> tuple[StructureObject, BoundaryStructureStatic | None]:
    """An architecture object's look, placement and structural state (no lights, effects, residues, hit points,
    stack or contents), with the boundary structure row its state names."""
    presented, static = presented_object(world, state)
    full = presented.state
    structural = ObjectState(name=full.name, visual_item_name=full.visual_item_name, map_char=full.map_char,
        boundary_structure=full.boundary_structure, is_open=full.is_open, is_pickable=full.is_pickable,
        face_appearances=full.face_appearances,
        remnant_state=full.remnant_state, integrity=full.integrity, destruction_outcome=full.destruction_outcome)
    return replace(presented, state=structural), static


def structure_rows(world: WorldFacts, sent: set[str], *, tiles: tuple[WorldPosition, ...] = (),
                   objects: tuple[UUID, ...] = (), connectors: tuple[UUID, ...] = ()) -> StructureRows:
    """These records whole, with the tile looks and boundary structures they name that `sent` (the seat's static
    content ids, updated) does not hold yet."""
    looks, structures, tile_rows, object_rows = {}, {}, [], []
    for position in tiles:
        row, look = structure_tile(world.tiles[position])
        tile_rows.append(row)
        if look.look_id not in sent:
            looks[look.look_id] = look
    for identity in objects:
        row, static = structure_object(world, world.objects[identity])
        object_rows.append(row)
        if static is not None and static.structure_id not in sent:
            structures[static.structure_id] = static
    sent.update(looks)
    sent.update(structures)
    return StructureRows(tile_looks=tuple(looks.values()), boundary_structures=tuple(structures.values()),
                         tiles=tuple(tile_rows), objects=tuple(object_rows),
                         connectors=tuple(world.connectors[identity] for identity in connectors))


def structure_connectors(world: WorldFacts) -> set[UUID]:
    """The connectors the structure holds: the snapshot's (`structure_delta` keeps it after)."""
    return {identity for identity, connector in world.connectors.items() if connector_is_structure(world, connector)}


def structure_snapshot(world: WorldFacts, sent: set[str]) -> StructureRows:
    """The complete structure: every tile, every architecture object, every structural connector, and the map's
    authored display regions."""
    return replace(structure_rows(world, sent, tiles=tuple(sorted(world.tiles)),
        objects=tuple(sorted((identity for identity, state in world.objects.items() if object_is_structure(state)),
                             key=str)),
        connectors=tuple(sorted((identity for identity, connector in world.connectors.items()
                                 if connector_is_structure(world, connector)), key=str))), regions=world.regions)


@dataclass(frozen=True, slots=True)
class StructureDelta:
    """What one fact did to the structure, seat-independent: records added or changed (whole, read from the world
    as of the fact) and records removed (by key)."""

    tiles: tuple[WorldPosition, ...] = ()
    tiles_removed: tuple[WorldPosition, ...] = ()
    objects: tuple[UUID, ...] = ()
    objects_removed: tuple[UUID, ...] = ()
    connectors: tuple[UUID, ...] = ()
    connectors_removed: tuple[UUID, ...] = ()


def _tile_shape(tile: WorldTileState) -> tuple:
    return tile.tile_uuid, tile.surface, tile.name, tile.elevation_steps, tile.surface_kind, tile.slope_axis


def structure_delta(world: WorldFacts, writes: StructureWrites, applied: AppliedWorldFact | None,
                    held_connectors: set[UUID]) -> StructureDelta | None:
    """The structural part of one fact's writes, each record compared with its own value before the fact (captured
    where the fold wrote it, so a removed or reclassified record keeps what it was); None when the structure is
    unchanged. A light, condition or residue change of a tile, or any change of a non-architecture object, is not
    structural. A connector's membership follows its owner, which may go first (in this fact or an earlier one):
    `held_connectors`, the connectors the structure holds (updated), says what it was."""
    tiles, tiles_removed = [], []
    for position, before in writes.tiles.items():
        after = world.tiles.get(position)
        if after is None:
            if before is not None:
                tiles_removed.append(position)
        elif before is None or _tile_shape(before) != _tile_shape(after):
            tiles.append(position)
    objects, objects_removed = [], []
    for identity, before in writes.objects.items():
        after = world.objects.get(identity)
        was = before is not None and object_is_structure(before)
        now = after is not None and object_is_structure(after)
        if now and (not was or structure_object(world, before) != structure_object(world, after)):
            objects.append(identity)
        elif was and not now:
            objects_removed.append(identity)
    connectors, connectors_removed = [], []
    for identity, _ in (applied.connectors if applied is not None else ()):
        after = world.connectors.get(identity)
        if after is not None and connector_is_structure(world, after):
            connectors.append(identity)
            held_connectors.add(identity)
        elif identity in held_connectors:
            connectors_removed.append(identity)
            held_connectors.discard(identity)
    delta = StructureDelta(tuple(tiles), tuple(tiles_removed), tuple(objects), tuple(objects_removed),
                           tuple(connectors), tuple(connectors_removed))
    return delta if delta != StructureDelta() else None


def structure_change(world: WorldFacts, delta: StructureDelta, sent: set[str], *, at_update: int,
                     observed: bool) -> StructureChange:
    """One seat's change for a fact's delta: the records whole with the static rows it does not hold yet."""
    return StructureChange(at_update=at_update, observed=observed,
        rows=structure_rows(world, sent, tiles=delta.tiles, objects=delta.objects, connectors=delta.connectors),
        tiles_removed=delta.tiles_removed, objects_removed=delta.objects_removed,
        connectors_removed=delta.connectors_removed)


def observed_in(update: WorldUpdate, delta: StructureDelta) -> bool:
    """Whether a seat's world update at the same fact shows this delta (any of its records): the change applies
    with that update, its animation timing."""
    objects = {*(update.objects.item_uuids if update.objects is not None else ()), *update.objects_removed}
    if objects & {*delta.objects, *delta.objects_removed}:
        return True
    connectors = {*(row.connector_uuid for row in update.connectors), *update.connectors_removed}
    if connectors & {*delta.connectors, *delta.connectors_removed}:
        return True
    cells = {*delta.tiles, *delta.tiles_removed}
    planes = {plane.z: plane for plane in update.cell_planes}
    return (any(change.position in cells for change in update.tile_changes)
            or any((plane := planes.get(z)) is not None and cell_in(plane.entered, (x, y)) for x, y, z in cells))
