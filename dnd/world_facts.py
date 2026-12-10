"""Fold recorded world after-values without consulting native world owners."""

from dataclasses import dataclass, field
from uuid import UUID

from dnd.blocks.base_item import ItemResourceChangeEvent, ItemLocationStateEvent, ItemHoldingsReleasedEvent
from dnd.core.base_conditions import ConditionApplicationEvent, ConditionRemovalEvent
from dnd.core.events import (
    Event, EventPhase, TraversalConnectorChangeEvent, SpatialChangeEvent, SpatialChangeType, SpatialEffectChangeEvent, TileElevationChangeEvent,
    WorldConnectorState, WorldInitializedEvent, WorldModifiedEvent, WorldObjectState,
    WorldTileState, EntityCreatedEvent, ControllerAssignmentChangedEvent,
)
from dnd.types.event_facts import AppliedWorldFact, KeyedTileChange, KeyedTileFields, project_world_connector
from dnd.core.item_types import ContainerState, ItemLocation, ItemPresentationState
from dnd.types.world import CardinalDirection, LightLevel, cell_key, key_cell
from dnd.types.atmosphere import WorldAtmosphereState
from dnd.types.position import WorldPosition
from dnd.types.actor_facts import ConditionFact
from dnd.types.display_regions import DisplayRegion, index_areas_by_cell
from dnd.types.world_placement import CARDINAL_DELTAS, WorldPlacementKind, placement_support_cells


@dataclass(slots=True)
class WorldFacts:
    """Current cold world values; boundary membership indexes those same objects."""

    tiles: dict[WorldPosition, WorldTileState] = field(default_factory=dict)
    objects: dict[UUID, WorldObjectState] = field(default_factory=dict)
    containers: dict[UUID, ContainerState] = field(default_factory=dict)
    containers_by_owner: dict[UUID, set[UUID]] = field(default_factory=dict)
    connectors: dict[UUID, WorldConnectorState] = field(default_factory=dict)
    boundaries: dict[tuple[WorldPosition, CardinalDirection], set[UUID]] = field(default_factory=dict)
    # Query membership includes the opposite incident support of each boundary.
    objects_by_position: dict[WorldPosition, set[UUID]] = field(default_factory=dict)
    containers_by_item: dict[UUID, set[UUID]] = field(default_factory=dict)
    remnants_by_item: dict[UUID, set[UUID]] = field(default_factory=dict)
    constructions_by_provider: dict[UUID, set[UUID]] = field(default_factory=dict)
    constructions_by_position: dict[WorldPosition, set[UUID]] = field(default_factory=dict)
    # The camouflaged object each camouflage condition hides, by the condition a notice names.
    camouflaged_by_holder: dict[UUID, set[UUID]] = field(default_factory=dict)
    # Per column, the levels holding a support (a facade over a column with none below its top hangs over the void).
    support_levels: dict[tuple[int, int], set[int]] = field(default_factory=dict)
    # The map's authored display regions (buildings, storeys, rooms, areas), as its cold world recorded them.
    regions: tuple[DisplayRegion, ...] = ()
    regions_by_id: dict[str, DisplayRegion] = field(default_factory=dict)
    areas_by_cell: dict[WorldPosition, tuple[str, ...]] = field(default_factory=dict)
    atmosphere: WorldAtmosphereState | None = None


def world_areas_at(world: WorldFacts, position: WorldPosition) -> tuple[str, ...]:
    """Sorted unique area/region identifiers covering `position`."""
    return world.areas_by_cell.get(position, ())


def world_objects_at(world: WorldFacts, positions: set[WorldPosition]) -> set[UUID]:
    """Objects on touched supports, including either incident side of a boundary."""
    identities: set[UUID] = set()
    for position in positions & world.objects_by_position.keys():
        identities.update(world.objects_by_position[position])
    return identities


def _index_object(world: WorldFacts, identity: UUID, value: WorldObjectState, *, remove: bool) -> None:
    memberships = []
    if value.placement.kind is WorldPlacementKind.BOUNDARY:
        assert value.placement.boundary_direction is not None
        memberships.append((world.boundaries, tuple((support.position, value.placement.boundary_direction)
                                                    for support in value.placement.covered_supports)))
    memberships.append((world.objects_by_position, placement_support_cells(value.placement)))
    memberships.append((world.remnants_by_item, value.item.remnant_state.intact_supported_items
        if value.item.remnant_state is not None else ()))
    memberships.append((world.constructions_by_provider, tuple(
        row.provider_uuid for row in value.item.construction_suppressions)))
    memberships.append((world.constructions_by_position, tuple(
        position for row in value.item.construction_suppressions for position in row.positions)))
    memberships.append((world.camouflaged_by_holder, (value.item.camouflage_holder,)
        if value.item.camouflage_holder is not None else ()))
    for index, keys in memberships:
        for key in set(keys):
            if remove:
                members = index[key]
                members.remove(identity)
                if not members:
                    del index[key]
            else:
                index.setdefault(key, set()).add(identity)


@dataclass(slots=True)
class StructureWrites:
    """The tiles and objects one fact wrote, each with its value before the fact first wrote it (None: absent),
    captured where the fold writes it: a removed or reclassified record keeps what it was (the static map's
    changes, agent_docs/plans/STATIC_MAP_ENDPOINT_SCOPE_2026-11-02.md §4; connectors keep theirs in `connectors`)."""

    tiles: dict[WorldPosition, WorldTileState | None] = field(default_factory=dict)
    objects: dict[UUID, WorldObjectState | None] = field(default_factory=dict)


@dataclass(slots=True)
class _Written:
    """One fold's writes as it makes them: the parts of its `AppliedWorldFact` a case fills."""

    tiles: list[KeyedTileChange] = field(default_factory=list)
    tile_fields: list[tuple[WorldPosition, frozenset[str]]] = field(default_factory=list)
    structure: StructureWrites | None = None
    new_residues: set[tuple[WorldPosition, str]] = field(default_factory=set)
    light: set[WorldPosition] = field(default_factory=set)
    tile_conditions: set[WorldPosition] = field(default_factory=set)
    replaced: set[WorldPosition] = field(default_factory=set)
    objects: set[UUID] = field(default_factory=set)
    moved: set[UUID] = field(default_factory=set)
    contents: dict[UUID, tuple[list[UUID], list[UUID]]] = field(default_factory=dict)
    connectors: list[tuple[UUID, WorldConnectorState | None]] = field(default_factory=list)


# The changeable scalars a condition's tile after-value carries.
_TILE_SCALARS = frozenset({"walking_cost", "flying_cost", "swimming_cost", "burrowing_cost", "blocks_optics",
    "blocks_propagation", "surface_kind", "slope_axis", "default_light"})


def _applied(written: _Written) -> AppliedWorldFact:
    return AppliedWorldFact(tiles=tuple(written.tiles), tile_fields=tuple(written.tile_fields),
        new_residues=frozenset(written.new_residues), light=frozenset(written.light),
        tile_conditions=frozenset(written.tile_conditions), replaced=frozenset(written.replaced),
        objects=frozenset(written.objects), moved=frozenset(written.moved),
        contents=tuple((owner, tuple(added), tuple(removed)) for owner, (added, removed) in written.contents.items()),
        connectors=tuple(written.connectors))


def _put_object(world: WorldFacts, identity: UUID, value: WorldObjectState | None, written: _Written, *,
                placed: bool = False) -> None:
    """An object's after-value (None: removed). `placed`: the event wrote its placement; a new object is placed."""
    if written.structure is not None:
        written.structure.objects.setdefault(identity, world.objects.get(identity))
    previous = world.objects.pop(identity, None)
    if previous is not None:
        _index_object(world, identity, previous, remove=True)
    if value is not None:
        for row in value.container_states:
            _put_container(world, row, written)
        if value.contained_items is not None:
            _put_container(world, ContainerState(item=value.item, items=value.contained_items), written)
        elif identity in world.containers:
            _put_container(world, world.containers[identity].model_copy(update={"item": value.item,
                "owner_uuid": None}), written)
        if value.contained_items is not None or value.container_states:
            value = value.model_copy(update={"contained_items": None, "container_states": ()})
        world.objects[identity] = value
        _index_object(world, identity, value, remove=False)
    written.objects.add(identity)
    if value is not None and (placed or previous is None):
        written.moved.add(identity)


def _contents(written: _Written, owner: UUID) -> tuple[list[UUID], list[UUID]]:
    return written.contents.setdefault(owner, ([], []))


def _put_container(world: WorldFacts, value: ContainerState, written: _Written) -> None:
    identity = value.item.item_uuid
    previous = world.containers.get(identity)
    old = {item.item_uuid: item for item in previous.items} if previous is not None else {}
    new = {item.item_uuid: item for item in value.items}
    for item_uuid in old.keys() - new.keys():
        owners = world.containers_by_item[item_uuid]
        owners.discard(identity)
        if not owners:
            del world.containers_by_item[item_uuid]
    for item_uuid in new.keys() - old.keys():
        world.containers_by_item.setdefault(item_uuid, set()).add(identity)
    if previous is not None and previous.owner_uuid is not None and previous.owner_uuid != value.owner_uuid:
        owned = world.containers_by_owner[previous.owner_uuid]
        owned.discard(identity)
        if not owned:
            del world.containers_by_owner[previous.owner_uuid]
    if value.owner_uuid is not None:
        world.containers_by_owner.setdefault(value.owner_uuid, set()).add(identity)
    world.containers[identity] = value
    added, removed = _contents(written, identity)
    added.extend(key for key, item in new.items() if old.get(key) != item)
    removed.extend(old.keys() - new.keys())


def _put_contained_state(world: WorldFacts, item: ItemPresentationState, written: _Written) -> None:
    for owner in tuple(world.containers_by_item.get(item.item_uuid, ())):
        container = world.containers[owner]
        _put_container(world, container.model_copy(update={"items": tuple(
            item if child.item_uuid == item.item_uuid else child for child in container.items)}), written)
    if item.item_uuid in world.containers:
        _put_container(world, world.containers[item.item_uuid].model_copy(update={"item": item}), written)


def _remove_container(world: WorldFacts, identity: UUID, written: _Written) -> None:
    previous = world.containers.get(identity)
    if previous is not None:
        _put_container(world, previous.model_copy(update={"items": (), "owner_uuid": None}), written)
        del world.containers[identity]


def _remove_contained_item(world: WorldFacts, identity: UUID, written: _Written) -> bool:
    """Recorded membership identifies the source, including older owner stamps."""
    changed = False
    for owner in tuple(world.containers_by_item.get(identity, ())):
        obj = world.containers[owner]
        retained = tuple(item for item in obj.items if item.item_uuid != identity)
        if retained != obj.items:
            _put_container(world, obj.model_copy(update={"items": retained}), written)
            changed = True
    return changed


def world_event_positions(
    world: WorldFacts, event: Event, condition: ConditionFact | None = None,
) -> set[WorldPosition]:
    """Return changed cells and incident sides before applying a recorded fact."""
    positions: set[WorldPosition] = set()
    identity: UUID | None = None
    if condition is not None and condition.resulting_tile is not None:
        positions.add(condition.resulting_tile.position)
    if condition is not None and condition.resulting_item is not None:
        identity = condition.resulting_item.item_uuid
    match event:
        case WorldInitializedEvent():
            return {row.position for row in event.tiles} | set(world.tiles)
        case WorldModifiedEvent():
            if event.tile_position is not None:
                positions.add(event.tile_position)
                if isinstance(event.after, WorldTileState):
                    positions.add(event.after.position)
            identity = event.object_uuid
            if isinstance(event.after, WorldObjectState):
                positions.update(event.after.placement.positions)
        case TraversalConnectorChangeEvent():
            positions.update(event.get_affected_positions())
        case ItemLocationStateEvent():
            identity = event.item_state.item_uuid
            if event.world_placement is not None:
                positions.update(event.world_placement.positions)
            if event.owner_uuid is not None and (owner := world.objects.get(event.owner_uuid)) is not None:
                positions.update(owner.placement.positions)
        case ItemHoldingsReleasedEvent():
            identity = event.item_uuid
        case ItemResourceChangeEvent():
            identity = event.item_uuid
        case TileElevationChangeEvent():
            positions.update(event.get_affected_positions())
        case SpatialEffectChangeEvent():
            positions.update(event.get_affected_positions())
        case SpatialChangeEvent():
            positions.add(event.position)
            identity = event.object_uuid
            if event.old_position is not None:
                positions.add(event.old_position)
            # Every tile a TILES_CHANGED fact changes (residues, terrain) is a changed cell.
            positions.update(change.position for change in event.keyed_tile_changes)
            for placement in (event.placement, event.previous_placement):
                if placement is not None:
                    positions.update(placement.positions)
            for key in event.light_level_map or {}:
                positions.add(key_cell(key))
        case ConditionApplicationEvent() | ConditionRemovalEvent():
            if event.resulting_tile is not None:
                positions.add(event.resulting_tile.position)
            if event.resulting_item is not None:
                identity = event.resulting_item.item_uuid
    if identity is not None:
        if (obj := world.objects.get(identity)) is not None:
            positions.update(obj.placement.positions)
        for owner in world.containers_by_item.get(identity, ()):
            if (container_object := world.objects.get(owner)) is not None:
                positions.update(container_object.placement.positions)
    return positions | {
        (x + dx, y + dy, z) for x, y, z in positions for dx, dy in CARDINAL_DELTAS.values()
    }


def apply_keyed_tile_change(previous: WorldTileState, change: KeyedTileChange) -> WorldTileState:
    """One Tile's keyed change applied to its recorded value: the changed fields, the changed materials."""
    update: dict[str, object] = dict(change.fields)
    if change.residues:
        materials = {row.residue_id: row for row in previous.residues}
        for row in change.residues:
            if row.state is None:
                del materials[row.residue_id]
            else:
                materials[row.residue_id] = row.state
        # The tile lists its materials in residue order (`Tile.residue_states`).
        update["residues"] = tuple(materials[key] for key in sorted(materials))
    return previous.model_copy(update=update)


def light_written(event: SpatialChangeEvent) -> dict[WorldPosition, int]:
    """The cells a LIGHT_CHANGED fact names, with each one's objective light after it."""
    levels = {key_cell(key): level for key, level in (event.light_level_map or {}).items()}
    if event.new_light_level is not None:
        levels[event.position] = event.new_light_level
    return levels


def apply_world_fact(
    world: WorldFacts, event: Event, condition: ConditionFact | None = None, *,
    structure: StructureWrites | None = None,
) -> AppliedWorldFact | None:
    """Apply only recorded after-values, returning what they changed (None: nothing applied); callers own
    phase/source ordering. `structure`, when given, receives the tiles and objects written with their values
    before."""
    if event.canceled:
        return None
    written = _Written(structure=structure)
    if condition is not None and condition.resulting_tile is not None:
        _resulting_tile(world, condition.resulting_tile, written)
        return _applied(written)
    if condition is not None and condition.resulting_item is not None:
        _put_contained_state(world, condition.resulting_item, written)
        previous = world.objects.get(condition.resulting_item.item_uuid)
        if previous is None:
            return _applied(written)
        _put_object(world, condition.resulting_item.item_uuid,
                    previous.model_copy(update={"item": condition.resulting_item}), written)
        return _applied(written)
    match event:
        case WorldInitializedEvent():
            for position in {*world.tiles, *(row.position for row in event.tiles)}:
                _note_tile(world, written, position)
            for identity in world.objects:
                if structure is not None:
                    structure.objects.setdefault(identity, world.objects[identity])
            world.tiles = {row.position: row for row in event.tiles}
            world.regions = event.regions
            world.regions_by_id = {region.region_id: region for region in event.regions}
            world.areas_by_cell = index_areas_by_cell(event.regions)
            world.atmosphere = event.atmosphere
            world.support_levels = {}
            for position in world.tiles:
                _index_support(world, position, True)
            written.replaced.update(world.tiles)
            world.objects.clear()
            world.containers.clear()
            world.containers_by_owner.clear()
            world.boundaries.clear()
            world.objects_by_position.clear()
            world.containers_by_item.clear()
            world.remnants_by_item.clear()
            world.constructions_by_provider.clear()
            world.constructions_by_position.clear()
            for obj in event.objects:
                _put_object(world, obj.item.item_uuid, obj, written)
            world.connectors = {row.connector_uuid: row for row in event.connectors}
            written.connectors.extend((row.connector_uuid, None) for row in event.connectors)
        case EntityCreatedEvent():
            for row in event.container_states:
                _put_container(world, row, written)
        case ControllerAssignmentChangedEvent():
            pass  # The changed control roots must refresh their contents grants.
        case TraversalConnectorChangeEvent():
            if (event.phase is not EventPhase.COMPLETION
                    or (event.old_connector is None and event.new_connector is None)):
                return None
            previous = world.connectors.get(event.connector_uuid)
            if event.new_connector is None:
                world.connectors.pop(event.connector_uuid, None)
            else:
                world.connectors[event.connector_uuid] = project_world_connector(event.new_connector)
            if world.connectors.get(event.connector_uuid) != previous:
                written.connectors.append((event.connector_uuid, previous))
        case WorldModifiedEvent():
            if event.tile_position is not None:
                if isinstance(event.after, WorldTileState):
                    if event.after.position != event.tile_position:
                        _note_tile(world, written, event.tile_position)
                        world.tiles.pop(event.tile_position, None)
                        _index_support(world, event.tile_position, False)
                        written.replaced.add(event.tile_position)
                    _put_tile(world, event.after, written)
                elif event.after is None:
                    _note_tile(world, written, event.tile_position)
                    world.tiles.pop(event.tile_position, None)
                    _index_support(world, event.tile_position, False)
                    written.replaced.add(event.tile_position)
            elif event.object_uuid is not None:
                if isinstance(event.after, WorldObjectState) or event.after is None:
                    _put_object(world, event.object_uuid, event.after, written, placed=True)
            elif event.connector_uuid is not None:
                if isinstance(event.after, WorldConnectorState):
                    if world.connectors.get(event.connector_uuid) == event.after:
                        return None
                    world.connectors[event.connector_uuid] = event.after
                    written.connectors.append((event.connector_uuid, event.before
                        if isinstance(event.before, WorldConnectorState) else None))
                elif event.after is None and world.connectors.pop(event.connector_uuid, None) is not None:
                    written.connectors.append((event.connector_uuid, event.before
                        if isinstance(event.before, WorldConnectorState) else None))
        case ItemHoldingsReleasedEvent():
            _remove_contained_item(world, event.item_uuid, written)
            if (container := world.containers.get(event.item_uuid)) is not None:
                _put_container(world, container.model_copy(update={"owner_uuid": None}), written)
            return _applied(written)
        case ItemLocationStateEvent():
            identity = event.item_state.item_uuid
            for row in event.container_states:
                _put_container(world, row, written)
            _put_contained_state(world, event.item_state, written)
            if (container := world.containers.get(identity)) is not None:
                _put_container(world, container.model_copy(update={"owner_uuid": event.owner_uuid
                    if event.location is ItemLocation.INVENTORY else None}), written)
            _remove_contained_item(world, identity, written)
            owner = world.containers.get(event.owner_uuid) if event.owner_uuid is not None else None
            if (owner is not None
                    and event.location is ItemLocation.INVENTORY):
                _put_container(world, owner.model_copy(update={
                    "items": tuple(sorted((*owner.items, event.item_state),
                        key=lambda item: str(item.item_uuid))),
                }), written)
            if event.location is ItemLocation.FLOOR:
                if event.world_placement is None:
                    raise ValueError("floor item fact requires its recorded placement")
                previous = world.objects.get(identity)
                _put_object(world, identity, WorldObjectState(
                    placement=event.world_placement, item=event.item_state,
                    contained_items=previous.contained_items if previous is not None else None,
                ), written, placed=True)
            else:
                _put_object(world, identity, None, written)
            if event.location in (ItemLocation.DESTROYED, ItemLocation.MERGED):
                _remove_container(world, identity, written)
        case ItemResourceChangeEvent():
            previous = world.objects.get(event.item_uuid)
            if event.item_destroyed:
                _remove_contained_item(world, event.item_uuid, written)
                _remove_container(world, event.item_uuid, written)
            else:
                for owner in tuple(world.containers_by_item.get(event.item_uuid, ())):
                    container = world.containers[owner]
                    _put_container(world, container.model_copy(update={"items": tuple(
                        child.model_copy(update={"charges": event.charges_after,
                            "stack_count": event.stack_count_after}) if child.item_uuid == event.item_uuid else child
                        for child in container.items)}), written)
            if previous is not None:
                value = None if event.item_destroyed else previous.model_copy(update={
                    "item": previous.item.model_copy(update={
                        "charges": event.charges_after, "stack_count": event.stack_count_after,
                    }),
                })
                _put_object(world, event.item_uuid, value, written)
        case ConditionApplicationEvent() | ConditionRemovalEvent():
            if event.resulting_tile is not None:
                _resulting_tile(world, event.resulting_tile, written)
            elif event.resulting_item is not None:
                _put_contained_state(world, event.resulting_item, written)
                previous = world.objects.get(event.resulting_item.item_uuid)
                if previous is None:
                    return _applied(written)
                _put_object(world, event.resulting_item.item_uuid,
                            previous.model_copy(update={"item": event.resulting_item}), written)
            else:
                return None
        case TileElevationChangeEvent():
            previous = world.tiles.get(event.position)
            if previous is None:
                return None
            # A tile's Z is its position: a moved support is replaced at the new position.
            fields = KeyedTileFields(surface_kind=event.new_surface_kind, slope_axis=event.new_slope_axis)
            destination = (event.position[0], event.position[1], event.new_height_steps)
            _note_tile(world, written, event.position)
            _note_tile(world, written, destination)
            if destination != event.position:
                del world.tiles[event.position]
                _index_support(world, event.position, False)
                written.replaced.update((event.position, destination))
            world.tiles[destination] = event.tile_state or previous.model_copy(
                update={**fields, "position": destination, "elevation_steps": event.new_height_steps})
            _index_support(world, destination, True)
            written.tile_fields.append((destination, frozenset(fields)))
        case SpatialChangeEvent():
            for row in event.container_states:
                _put_container(world, row, written)
            if event.change_type is SpatialChangeType.TILES_CHANGED:
                if not event.keyed_tile_changes:
                    return None
                for change in event.keyed_tile_changes:
                    previous = world.tiles.get(change.position)
                    if previous is None:
                        raise ValueError(f"A keyed tile change requires its recorded tile {change.position}")
                    held = {row.residue_id for row in previous.residues}
                    written.new_residues.update((change.position, row.residue_id) for row in change.residues
                        if row.state is not None and row.residue_id not in held)
                    _note_tile(world, written, change.position)
                    world.tiles[change.position] = apply_keyed_tile_change(previous, change)
                    written.tiles.append(change)
            elif event.change_type is SpatialChangeType.TILE_CHANGED:
                if event.tile_present is False:
                    _note_tile(world, written, event.position)
                    world.tiles.pop(event.position, None)
                    _index_support(world, event.position, False)
                    written.replaced.add(event.position)
                elif event.tile_state is not None:
                    _put_tile(world, event.tile_state, written)
                elif (previous := world.tiles.get(event.position)) is not None:
                    fields = KeyedTileFields()
                    if event.tile_walking_cost is not None:
                        fields["walking_cost"] = event.tile_walking_cost
                    if event.tile_flying_cost is not None:
                        fields["flying_cost"] = event.tile_flying_cost
                    if event.tile_swimming_cost is not None:
                        fields["swimming_cost"] = event.tile_swimming_cost
                    if event.tile_burrowing_cost is not None:
                        fields["burrowing_cost"] = event.tile_burrowing_cost
                    if event.tile_blocks_optics is not None:
                        fields["blocks_optics"] = event.tile_blocks_optics
                    if event.tile_blocks_propagation is not None:
                        fields["blocks_propagation"] = event.tile_blocks_propagation
                    tile_updates: dict[str, object] = dict(fields)
                    if event.new_light_level is not None:
                        tile_updates["resolved_light"] = LightLevel(event.new_light_level)
                        written.light.add(event.position)
                    _note_tile(world, written, event.position)
                    world.tiles[event.position] = previous.model_copy(update=tile_updates)
                    if fields:
                        written.tile_fields.append((event.position, frozenset(fields)))
                else:
                    return None
            elif event.change_type is SpatialChangeType.TILE_REMOVED:
                _note_tile(world, written, event.position)
                world.tiles.pop(event.position, None)
                _index_support(world, event.position, False)
                written.replaced.add(event.position)
            elif event.change_type is SpatialChangeType.LIGHT_CHANGED:
                for position, level in light_written(event).items():
                    if (previous := world.tiles.get(position)) is not None:
                        resolved = LightLevel(level)
                        if previous.resolved_light is not resolved:
                            world.tiles[position] = previous.model_copy(update={"resolved_light": resolved})
                        # The event's after-value, whether or not an earlier version already wrote it.
                        written.light.add(position)
            elif event.change_type is SpatialChangeType.OBJECT_REMOVED and event.object_uuid is not None:
                _put_object(world, event.object_uuid, None, written)
            elif event.change_type in (SpatialChangeType.OBJECT_PLACED, SpatialChangeType.OBJECT_CHANGED):
                if event.object_uuid is None:
                    return None
                previous = world.objects.get(event.object_uuid)
                item = event.object_state or (previous.item if previous is not None else None)
                placement = event.placement or (previous.placement if previous is not None else None)
                if item is None or placement is None:
                    return None
                if event.object_state is None:
                    item_updates: dict[str, object] = {"boundary_structure": event.object_boundary_structure}
                    for key, value in (
                        ("name", event.object_name), ("map_char", event.object_map_char),
                        ("is_open", event.object_is_open), ("blocks_movement", event.object_blocks_movement),
                        ("blocks_optics", event.object_blocks_optics),
                        ("blocks_propagation", event.object_blocks_propagation),
                    ):
                        if value is not None:
                            item_updates[key] = value
                    item = item.model_copy(update=item_updates)
                _put_object(world, event.object_uuid, WorldObjectState(
                    item=item, placement=placement,
                    contained_items=previous.contained_items if previous is not None else None,
                ), written, placed=event.placement is not None)
            else:
                return None
        case _:
            return None
    return _applied(written)


def _note_tile(world: WorldFacts, written: _Written, position: WorldPosition) -> None:
    """Before a tile write: its value then, once per fact (`StructureWrites`)."""
    if written.structure is not None:
        written.structure.tiles.setdefault(position, world.tiles.get(position))


def _index_support(world: WorldFacts, position: WorldPosition, present: bool) -> None:
    """Keep `support_levels` with `tiles` wherever a support appears or goes."""
    levels = world.support_levels.setdefault(position[:2], set())
    if present:
        levels.add(position[2])
        return
    levels.discard(position[2])
    if not levels:
        del world.support_levels[position[:2]]


def _put_tile(world: WorldFacts, tile: WorldTileState, written: _Written) -> None:
    """A tile written whole. Its surface and name never change for its uuid (a replaced tile has a new one), which
    is what lets a seat hold them as the tile's static row."""
    _note_tile(world, written, tile.position)
    previous = world.tiles.get(tile.position)
    if (previous is not None and previous.tile_uuid == tile.tile_uuid
            and (previous.surface != tile.surface or previous.name != tile.name)):
        raise ValueError(f"A tile's surface and name never change for its uuid {tile.tile_uuid}")
    world.tiles[tile.position] = tile
    _index_support(world, tile.position, True)
    written.replaced.add(tile.position)


def _resulting_tile(world: WorldFacts, tile: WorldTileState, written: _Written) -> None:
    """A condition fact's tile after-value: the tile's own condition names (its residues' follow them) and every
    changeable scalar it carries (a tile condition may change its costs or optics)."""
    _note_tile(world, written, tile.position)
    world.tiles[tile.position] = tile
    written.tile_conditions.add(tile.position)
    written.tile_fields.append((tile.position, _TILE_SCALARS))
    written.light.add(tile.position)
