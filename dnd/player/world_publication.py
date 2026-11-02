"""A seat's world publication (player schema 16): what it perceives of tiles, objects, contents and connectors
change at one occurrence.

Functions of the session world as of the occurrence (`WorldFacts`), what the occurrence wrote (`AppliedWorldFact`,
which names the records: this module never compares two world states; a re-entering record's value digest meets
the seat's stamp only through `world_stamps.unchanged_since`), the seat's composed view before and after it
and the seat's knowledge (the objects it observes, the containers whose contents it sees and the static rows it
was sent), which `seat_world_update` advances. The client's memory is never read: what it holds follows from the
rules
(EVENT_NATIVE_PUBLICATION_PLAN_2026-10-18 §3.2-§3.5; GODOT_CLIENT_SCHEMA_16_HANDOUT_2026-10-19 §2.4):

- a record perceived before and after the occurrence travels as its keyed change;
- a record entering perception travels whole: a cell entering the composed view (or a visible tile replaced),
  every object touching it and every connector with an endpoint there; an object newly observed; a container
  whose contents become visible. A tile or an object whose value now is the one the seat holds (its digest stamp,
  `world_stamps`), seen on no new face and by the same members, is unchanged instead: an entered cell in
  `tiles_unchanged`, an object on one in `objects_unchanged`, nothing for one off them (the client still holds it).
  An object with suppressions, item effects or concentration slots always travels whole (`world_stamps.stampable`);
- the seat sees an object go when it observed it and the occurrence removed or moved it, or when it sees the
  object's support without it;
- leaving perception sends nothing;
- static rows (a tile's surface and name, a residue material, an object's look) travel once per seat.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from uuid import UUID

from dnd.core.planes import (difference_planes as mask_difference, pack_planes as mask_from_positions,
    intersection_planes as mask_intersection, plane_positions as mask_positions, union_planes as mask_union,
    plane_contains as cell_in)
from dnd.player.cell_planes import world_cell_planes
from dnd.types.position import WorldPosition

from dnd.core.item_types import ItemIntegrity, ItemPresentationState, ItemRemnantState, camouflaged
from dnd.player.audience import AudiencePerception, PlayerAudience
from dnd.player.facts import (BoundaryStructureStatic, ContainedItem, ContainerContents, ContentsChange,
    ContributionRow, FloorItem, ObjectLook, ObjectRow, ObjectState, PlayerObject, ResidueKey, ResidueMaterial,
    ResidueRow, TileConditions, TileFieldUpdate, TileLook, TileStatic, WorldUpdate)
from dnd.player.world_digests import TileDigests, cached_tile_digest
from dnd.player.world_stamps import (SeatStamps, object_digest, object_stamps, object_view, stamp_world_update,
    stampable, tile_stamps, unchanged_since)
from dnd.player.static_sent import StaticSent
from dnd.player.world_columns import (pack_object_rows, pack_placement, pack_tile_columns, split_floor_item,
    tile_look_id)
from dnd.types.cells import PlaneMask
from dnd.types.event_facts import (AppliedWorldFact, WorldConnectorState, WorldTileChanges, WorldTileState,
    tile_own_condition_names, tile_residue_names)
from dnd.types.residues import ObjectResidueState, TileResidueState
from dnd.types.surface_appearance import FaceAppearance
from dnd.types.senses import SensesSnapshot
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import WorldObjectPlacement, boundary_sides, placement_support_cells
from dnd.world_facts import WorldFacts, world_objects_at

Position = WorldPosition


def void_faces(world: WorldFacts, placement: WorldObjectPlacement) -> tuple[CardinalDirection, ...]:
    """A hanging facade's outer faces over a column with no support at any level below its top (the map's edge, a
    cut): no floor beside it can show them, so the top tile it is anchored on does."""
    return tuple(sorted({face for face, (x, y, _) in boundary_sides(placement)[1::2]
                         if not any(z < placement.top_height_steps for z in world.support_levels.get((x, y), ()))},
                        key=lambda face: face.value))


def object_observed(world: WorldFacts, view: SensesSnapshot | None, identity: UUID) -> bool:
    """A contact, or a boundary's appearance through either visible incident support (an attachment needs its own
    contact: a visible supporting wall is no permission to disclose a hidden insert, and a hidden presence such as
    a secret door needs its own contact too)."""
    if view is None:
        return False
    if identity in view.objects:
        return True
    obj = world.objects[identity]
    if obj.item.supported_by_uuid is not None or obj.item.boundary_structure is None or obj.item.presence_concealed:
        return False
    if obj.placement.hangs_off_its_storey:
        # Seeing its remote supporting floor does not expose a hanging facade, unless no floor can: one over a
        # column with no support in its span (the map's edge, a cut) shows with the top tile it is anchored on.
        return bool(void_faces(world, obj.placement)) and any(
            cell_in(view.visible, owner) for _, owner in boundary_sides(obj.placement)[::2])
    return any(cell_in(view.visible, cell) for _, cell in boundary_sides(obj.placement))


def observed_faces(world: WorldFacts, placement: WorldObjectPlacement,
                   visible: tuple[PlaneMask, ...]) -> tuple[CardinalDirection, ...]:
    """Visible incident faces, including the exterior over air.

    Visibility masks contain supports, never air cells. When the opposite cell
    has no support at this height, the visible owning support discloses both
    faces, and so does a visible floor in the opposite column below the top (the
    floor its material samples are read from, as for a hanging facade). An
    existing but unseen opposite support does not grant that face.
    """
    if placement.hangs_off_its_storey:
        # A facade hanging off its owner's storey is seen from a floor beside it below its top (the floor its
        # material samples are read from); its remote owner floor shows only its faces over the void.
        sides = boundary_sides(placement)
        seen = {face for face, (x, y, _) in sides
                if any(plane.z < placement.top_height_steps and cell_in(visible, (x, y, plane.z)) for plane in visible)}
        if any(cell_in(visible, owner) for _, owner in sides[::2]):
            seen.update(void_faces(world, placement))
        return tuple(sorted(seen, key=lambda face: face.value))
    sides = boundary_sides(placement)
    faces = set()
    for (inner, owner), (outer, opposite) in zip(sides[::2], sides[1::2]):
        owner_visible = cell_in(visible, owner)
        if owner_visible:
            faces.add(inner)
        if cell_in(visible, opposite) or (opposite not in world.tiles and (owner_visible or any(
                plane.z < placement.top_height_steps and cell_in(visible, (opposite[0], opposite[1], plane.z))
                for plane in visible))):
            faces.add(outer)
    return tuple(sorted(faces, key=lambda face: face.value))


def observed_remnant(state: ItemRemnantState | None, known: Collection[UUID]) -> ItemRemnantState | None:
    """A composite names only the attachments whose look the seat was sent: never an undisclosed identity."""
    if state is None:
        return None
    return state.model_copy(update={"intact_supported_items": tuple(
        identity for identity in state.intact_supported_items if identity in known)})


def floor_item(item: ItemPresentationState, residues: tuple[ObjectResidueState, ...],
               face_appearances: tuple[FaceAppearance, ...] = ()) -> FloorItem:
    return FloorItem(item_uuid=item.item_uuid, item_id=item.item_id, name=item.name,
        visual_item_name=item.visual_item_name, visual_variant_id=item.visual_variant_id, wall_base=item.wall_base,
        stack_count=item.stack_count, is_pickable=item.is_pickable, item_effects=item.item_effects,
        map_char=item.map_char, boundary_structure=item.boundary_structure,
        contact_passage=item.contact_passage,
        supported_by_uuid=item.supported_by_uuid,
        blocks_propagation=item.blocks_propagation,
        is_open=item.is_open, is_lit=item.is_lit, is_engaged=item.is_engaged,
        very_bright_radius_feet=item.very_bright_radius_feet,
        bright_radius_feet=item.bright_radius_feet,
        dim_radius_feet=item.dim_radius_feet,
        surface_residues=residues, face_appearances=face_appearances, current_hit_points=item.current_hit_points, maximum_hit_points=item.maximum_hit_points,
        concentration_capacity=item.concentration_capacity, concentration_slots=item.concentration_slots,
        door_mechanism=item.door_mechanism, door_swing=item.door_swing, remnant_state=item.remnant_state,
        integrity=item.integrity, destruction_outcome=item.destruction_outcome,
        construction_owner_uuid=item.construction_owner_uuid, construction_geometry=item.construction_geometry,
        construction_suppressions=item.construction_suppressions, known_to_creator=item.known_to_creator)


def contents_granted(world: WorldFacts, view: SensesSnapshot, identity: UUID) -> bool:
    """A container's contents are seen while it is open (or broken) and in visual contact, unless they are
    hidden (an unsearched drawer, a false back)."""
    obj = world.objects[identity]
    contact = view.objects.get(identity)
    return (identity in world.containers and contact is not None and contact.visual
            and not obj.item.contents_concealed
            and (obj.item.is_open is True or obj.item.integrity is ItemIntegrity.DESTROYED))


def container_granted(world: WorldFacts, view: SensesSnapshot, audience: PlayerAudience, identity: UUID) -> bool:
    """Follow this exact container's accessible ancestors to sight or control."""
    pending = [identity]
    visited: set[UUID] = set()
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        container = world.containers.get(current)
        if container is None or container.item.contents_concealed or not (container.item.is_open
                or container.item.integrity is ItemIntegrity.DESTROYED):
            continue
        if container.owner_uuid in audience.controlled:
            return True
        if current in world.objects and contents_granted(world, view, current):
            return True
        pending.extend(world.containers_by_item.get(current, ()))
    return False


def disclosed_floor_item(world: WorldFacts, view: SensesSnapshot, identity: UUID, known: Collection[UUID],
                         found: Collection[UUID]) -> FloorItem:
    """What the seat sees of an observed object now: every face's authored look (part of its appearance, like its
    wall base), residues on its observed faces, the suppression rows of providers it perceives (their cells it sees),
    a remnant naming only known attachments. A camouflaged object is its camouflage's renderer data and its physics,
    nothing else."""
    obj = world.objects[identity]
    faces = set(observed_faces(world, obj.placement, view.visible))
    residues = {}
    for residue in obj.item.surface_residues:
        seen = tuple(face for face in residue.faces if face in faces)
        if seen:
            residues[residue.condition_uuid] = residue.model_copy(update={"faces": seen})
    shows = obj.item.camouflage
    if shows is not None and camouflaged(obj.item, found):
        return FloorItem(item_uuid=identity, item_id=shows.item_id, name=shows.name, visual_item_name=shows.name,
            visual_variant_id=shows.visual_variant_id, wall_base=shows.wall_base, map_char=shows.map_char,
            face_appearances=shows.face_appearances,
            boundary_structure=shows.boundary_structure, is_open=None, is_lit=None,
            is_pickable=obj.item.is_pickable, blocks_propagation=obj.item.blocks_propagation,
            contact_passage=obj.item.contact_passage,
            surface_residues=tuple(residues[key] for key in sorted(residues, key=str)))
    suppressions = []
    for outcome in obj.item.construction_suppressions:
        provider = view.spatial_effects.get(outcome.provider_uuid)
        if provider is not None and provider.area_geometry is not None:
            suppressions.append(outcome.model_copy(update={"provider_content_ref": provider.content_ref,
                "area_geometry": provider.area_geometry,
                "positions": tuple(sorted(position for position in outcome.positions
                    if cell_in(view.visible, position)))}))
    item = obj.item.model_copy(update={"remnant_state": observed_remnant(obj.item.remnant_state, known),
        "construction_suppressions": tuple(suppressions)})
    return floor_item(item, tuple(residues[key] for key in sorted(residues, key=str)), item.face_appearances)


def disclosed_world_object(world: WorldFacts, view: SensesSnapshot, identity: UUID,
                           known: Collection[UUID], found: Collection[UUID]) -> PlayerObject:
    """An observed object as the seat sees it now, with its contents when they are seen."""
    obj = world.objects[identity]
    return PlayerObject(placement=obj.placement, item=disclosed_floor_item(world, view, identity, known, found))


def object_members(world: WorldFacts, perception: AudiencePerception, audience: PlayerAudience,
                   identity: UUID) -> int | None:
    """Which observers observe the object (bit i: `audience.observers[i]`); None for a one-observer seat.

    Exact whenever an object row is sent; between rows the client holds the bits of its last row (plan §8, Q1), and a
    contact's members are the sensory contact rows' (`object_contact_members`, E3-sensory)."""
    if len(audience.observers) == 1:
        return None
    return sum(1 << index for index, observer in enumerate(audience.observers)
               if object_observed(world, perception.members.get(observer), identity))


@dataclass(frozen=True, slots=True)
class SensedWorld:
    """A member's sensory occurrence, as the seat's world publication reads it: the object contacts and spatial
    effects it changed or removed."""

    contacts: frozenset[UUID]
    effects: frozenset[UUID]


def _whole_residue(position: Position, residue: TileResidueState) -> ResidueRow:
    return ResidueRow(position=position, residue_id=residue.residue_id, condition_uuid=residue.condition_uuid,
        amount=residue.amount, contributions=tuple(ContributionRow(index=index, contribution=row)
            for index, row in enumerate(residue.contributions)))


@dataclass(slots=True)
class _Rows:
    """One update's rows as they are built."""

    tile_looks: list[TileLook] = field(default_factory=list)
    tile_statics: list[TileStatic] = field(default_factory=list)
    residue_materials: list[ResidueMaterial] = field(default_factory=list)
    object_looks: list[ObjectLook] = field(default_factory=list)
    boundary_structures: list[BoundaryStructureStatic] = field(default_factory=list)


def _material(rows: _Rows, tile: WorldTileState, residue_id: str, sent: StaticSent, pending: StaticSent) -> None:
    """A residue material's static row, once per seat (its name is the tile's name for it)."""
    if residue_id in sent.residues or residue_id in pending.residues:
        return
    index = next((index for index, row in enumerate(tile.residues) if row.residue_id == residue_id), None)
    if index is None:
        raise ValueError(f"A residue material's static row is read from a tile holding it ({residue_id})")
    residue = tile.residues[index]
    rows.residue_materials.append(ResidueMaterial(residue_id=residue_id, name=tile_residue_names(tile)[index],
        description=residue.description, max_amount=residue.max_amount))
    pending.residues.add(residue_id)


def _look(rows: _Rows, look: ObjectLook, sent: StaticSent, pending: StaticSent) -> None:
    """An object's look row, on first sight and whenever it differs from the last the seat was sent (a display
    emptied)."""
    if pending.object_looks.get(look.item_uuid, sent.object_looks.get(look.item_uuid)) != look:
        rows.object_looks.append(look)
        pending.object_looks[look.item_uuid] = look


def _split(rows: _Rows, item: FloorItem, sent: StaticSent, pending: StaticSent) -> ObjectState:
    """A floor item's state; its look and its boundary structure travel as static rows, once per seat."""
    look, state = split_floor_item(item)
    _look(rows, look, sent, pending)
    identity = state.boundary_structure
    if (item.boundary_structure is not None and identity is not None and identity not in sent.boundary_structures
            and identity not in pending.boundary_structures):
        rows.boundary_structures.append(BoundaryStructureStatic(structure_id=identity, structure=item.boundary_structure))
        pending.boundary_structures.add(identity)
    return state


def _contained(rows: _Rows, items: Iterable[ItemPresentationState], sent: StaticSent,
               pending: StaticSent) -> tuple[ContainedItem, ...]:
    result = []
    for child in items:
        result.append(ContainedItem(item_uuid=child.item_uuid, state=_split(rows, floor_item(child, ()), sent, pending)))
    return tuple(result)


def _scalars(changes: WorldTileChanges, keys: Iterable[str], tile: WorldTileState) -> None:
    """A perceived tile's written scalars with their values as of the occurrence. Its condition names follow its own
    conditions' and residues' rows (a residue writer's names are its materials', which the client derives)."""
    for key in keys:
        match key:
            case "walking_cost":
                changes["walking_cost"] = tile.walking_cost
            case "flying_cost":
                changes["flying_cost"] = tile.flying_cost
            case "swimming_cost":
                changes["swimming_cost"] = tile.swimming_cost
            case "burrowing_cost":
                changes["burrowing_cost"] = tile.burrowing_cost
            case "blocks_optics":
                changes["blocks_optics"] = tile.blocks_optics
            case "blocks_propagation":
                changes["blocks_propagation"] = tile.blocks_propagation
            case "surface_kind":
                changes["surface_kind"] = tile.surface_kind
            case "slope_axis":
                changes["slope_axis"] = tile.slope_axis
            case "default_light":
                changes["default_light"] = tile.default_light
            case "condition_names":
                pass
            case _:
                raise ValueError(f"No player wire field for the tile field {key}")


def seat_world_update(world: WorldFacts, occurrence: int, applied: tuple[AppliedWorldFact, ...], before: tuple[PlaneMask, ...],
                      view: SensesSnapshot, perception: AudiencePerception, audience: PlayerAudience,
                      sensed: SensedWorld | None, *, observed: set[UUID], granted: set[UUID], sent: StaticSent,
                      pending: StaticSent, digests: TileDigests, stamps: SeatStamps,
                      found: Collection[UUID], refresh_controlled: bool = False) -> WorldUpdate | None:
    """One seat's world update at an occurrence, or None when it perceives no world change there.

    `applied` is what the occurrence wrote (for a member's sensory occurrence, what the changes it saw happen
    wrote, folded at their own versions): it names the records written, whose values are read from `world` as
    of the occurrence. `before` is the composed view's visible cells before it, `view` the composed view after
    it. It writes the seat knowledge it is given: `observed` and `granted` (the seat's observed objects and seen
    contents) become the seat's perception after it, and the static rows sent here join `pending` (the walk's,
    merged into `sent` once its group is emitted, never mid-walk: plan §3.5), its stamps the walk's (`stamps.walk`).
    `digests` are the session's tile digests, `found` the camouflage holders the seat's party has learned.
    """
    visible = view.visible
    replaced = set().union(*(row.replaced for row in applied))
    entered_cells = mask_intersection(mask_from_positions(replaced), visible) if replaced else ()
    left: set[Position] = set()
    if before is not visible:
        entered_cells = mask_union(entered_cells, mask_difference(visible, before))
        left.update(mask_positions(mask_difference(before, visible)))
    entered = set(mask_positions(entered_cells))
    rows = _Rows()

    # Tiles: the entered cells whole (their static rows first: a placement's anchor tile is derived from them),
    # but those the seat still has as they are.
    unchanged_tiles = {position for position in entered if position in world.tiles
                       and unchanged_since(tile_stamps(stamps, position), position,
                                           cached_tile_digest(digests, world.tiles, position))}
    tiles = {position: world.tiles[position] for position in sorted(entered - unchanged_tiles)
             if position in world.tiles}
    tile_conditions: dict[Position, tuple[str, ...]] = {}
    residues: dict[tuple[Position, str], ResidueRow] = {}
    residues_removed: dict[tuple[Position, str], ResidueKey] = {}
    for position, tile in tiles.items():
        if tile.tile_uuid not in sent.tiles and tile.tile_uuid not in pending.tiles:
            look = tile_look_id(tile.surface, tile.name)
            if look not in sent.tile_looks and look not in pending.tile_looks:
                rows.tile_looks.append(TileLook(look_id=look, surface=tile.surface, name=tile.name))
                pending.tile_looks.add(look)
            rows.tile_statics.append(TileStatic(position=position, tile_uuid=tile.tile_uuid, look=look))
            pending.tiles.add(tile.tile_uuid)
        if own := tile_own_condition_names(tile):
            tile_conditions[position] = own
        for residue in tile.residues:
            _material(rows, tile, residue.residue_id, sent, pending)
            residues[(position, residue.residue_id)] = _whole_residue(position, residue)

    # Objects: which the occurrence can change the seat's observation of, and which it observes after.
    written = set().union(*(row.objects for row in applied))
    moved = set().union(*(row.moved for row in applied))
    contacts = sensed.contacts if sensed is not None else frozenset()
    effects = sensed.effects if sensed is not None else frozenset()
    touching = world_objects_at(world, entered)
    for position in entered & world.constructions_by_position.keys():
        touching.update(world.constructions_by_position[position])
    providers = set()
    for identity in effects:
        providers.update(world.constructions_by_provider.get(identity, ()))
    # Adding/removing an opposite support can change face disclosure even when
    # the wall and its visible owning support did not change.
    support_changed = world_objects_at(world, replaced) if replaced else set()
    candidates = written | world_objects_at(world, entered | left) | touching | providers | contacts | support_changed
    after = {identity for identity in candidates
             if identity in world.objects and object_observed(world, view, identity)}
    before_observed = observed & candidates
    whole = (after - observed) | (after & (touching | providers | support_changed))
    unchanged = set()
    known_before = sent.object_looks | pending.object_looks
    for identity in whole:
        seen = object_view(stamps, identity)
        if seen is None:
            continue
        placement = world.objects[identity].placement
        look, state = split_floor_item(disclosed_floor_item(world, view, identity, known_before, found))
        if (look == known_before.get(identity) and stampable(state) and set(observed_faces(world, placement, visible)) <= seen.faces
                and object_members(world, perception, audience, identity) == seen.members
                and unchanged_since(object_stamps(stamps, identity), identity, object_digest(state, placement))):
            unchanged.add(identity)
    whole -= unchanged
    for identity in sorted(whole, key=str):
        item = world.objects[identity].item
        _look(rows, split_floor_item(disclosed_floor_item(world, view, identity, known_before, found)
                                     if camouflaged(item, found) else floor_item(item, ()))[0], sent, pending)
    known = sent.object_looks | pending.object_looks
    # A composite names an attachment once its look is sent: its row is sent again with the new name.
    remnants = {remnant for identity in whole for remnant in world.remnants_by_item.get(identity, ())}
    remnants = {identity for identity in remnants - whole
                if identity in after or identity not in candidates and identity in observed}
    changed = ((after & before_observed & written) | remnants) - whole
    object_rows = []
    held_tiles = sent.tiles | pending.tiles
    for identity in sorted(whole | changed, key=str):
        placement = world.objects[identity].placement
        anchor = world.tiles.get(placement.position)
        state = _split(rows, disclosed_floor_item(world, view, identity, known, found), sent, pending)
        object_rows.append(ObjectRow(item_uuid=identity, members=object_members(world, perception, audience, identity),
            state=state, placement=pack_placement(placement, anchor.tile_uuid
                if anchor is not None and anchor.tile_uuid in held_tiles else None)
                if identity in whole or identity in moved else None,
            observed_faces=observed_faces(world, placement, visible)))
    removed = sorted((identity for identity in before_observed - after
        if identity in written or identity not in world.objects
        or any(cell_in(visible, cell) for cell in placement_support_cells(world.objects[identity].placement))),
        key=str)
    observed.difference_update(candidates)
    observed.update(after)

    # Contents: whole when they become seen (or their container is sent whole), keyed while seen.
    dirty = {identity for identity in candidates if identity in world.containers or identity in granted}
    for record in applied:
        for owner, added, removed_items in record.contents:
            dirty.add(owner)
            dirty.update(identity for identity in (*added, *removed_items) if identity in world.containers or identity in granted)
    if refresh_controlled:
        dirty.update(granted)
        dirty.update(identity for actor_uuid in audience.controlled
            for identity in world.containers_by_owner.get(actor_uuid, ()))
    granted_after = set(granted) if dirty else granted
    checked: set[UUID] = set()
    pending_containers = list(dirty)
    while pending_containers:
        identity = pending_containers.pop()
        if identity in checked:
            continue
        checked.add(identity)
        if container_granted(world, view, audience, identity):
            granted_after.add(identity)
        else:
            granted_after.discard(identity)
        container = world.containers.get(identity)
        if container is None:
            continue
        pending_containers.extend(child.item_uuid for child in container.items
            if child.item_uuid in world.containers)
    contents = []
    whole_contents = ((granted_after - granted) if dirty else set()) | (whole & granted_after)
    for identity in sorted(whole_contents, key=str):
        contents.append(ContainerContents(container_uuid=identity, items=_contained(rows,
            world.containers[identity].items, sent, pending)))
    keyed_contents: dict[UUID, tuple[set[UUID], set[UUID]]] = {}
    for row in applied:
        for owner, added, removed_items in row.contents:
            if owner in granted and owner in granted_after and owner not in whole:
                upserts, removals = keyed_contents.setdefault(owner, (set(), set()))
                upserts.update(added)
                removals.update(removed_items)
    contents_changed = []
    for owner in sorted(keyed_contents, key=str):
        upserts, removals = keyed_contents[owner]
        held = {child.item_uuid: child for child in world.containers[owner].items}
        contents_changed.append(ContentsChange(container_uuid=owner,
            upserted=_contained(rows, (held[identity] for identity in sorted(upserts & held.keys(), key=str)),
                sent, pending),
            removed=tuple(sorted(removals - held.keys(), key=str))))
    if granted_after is not granted:
        granted.clear()
        granted.update(granted_after)

    # An aperture's frame must itself be disclosed. Visible floor cells cannot
    # reveal a concealed door; reacquiring its contact republishes its route.
    def connector_seen(row: WorldConnectorState) -> bool:
        return (all(cell_in(visible, point) for point in row.endpoints)
            and (row.frame_uuid is None or row.frame_uuid in observed))

    connectors: dict[UUID, WorldConnectorState] = {}
    connectors_removed = []
    if entered or whole or removed:
        for row in world.connectors.values():
            if ((entered.intersection(row.endpoints) or row.frame_uuid in whole)
                    and connector_seen(row)):
                connectors[row.connector_uuid] = row
            elif (row.frame_uuid in removed
                    and all(cell_in(before, point) and cell_in(visible, point) for point in row.endpoints)):
                connectors_removed.append(row.connector_uuid)
    for record in applied:
        for identity, previous in record.connectors:
            current = world.connectors.get(identity)
            if current is not None and connector_seen(current):
                connectors[identity] = current
            elif (previous is not None and identity not in connectors_removed
                  and (previous.frame_uuid is None or previous.frame_uuid in observed
                       or previous.frame_uuid in before_observed)
                  and all(cell_in(before, point) and cell_in(visible, point) for point in previous.endpoints)):
                connectors.pop(identity, None)
                connectors_removed.append(identity)

    # Keyed tile changes of the perceived tiles.
    tile_changes: dict[Position, WorldTileChanges] = {}
    light: dict[Position, int] = {}

    def perceived(position: Position) -> WorldTileState | None:
        """A tile seen before and after the occurrence (and not entering), as of now; leaving sends nothing."""
        return (world.tiles.get(position) if position not in entered and cell_in(before, position)
                and cell_in(visible, position) else None)

    # Each touched material: whether the client held it before this update (its first change here is not a new
    # deposit) and whether it was removed in between.
    materials: dict[tuple[Position, str], tuple[bool, set[int], bool]] = {}
    for record in applied:
        for change in record.tiles:
            if (tile := perceived(change.position)) is None:
                continue
            _scalars(tile_changes.setdefault(change.position, WorldTileChanges()), change.fields, tile)
            for residue in change.residues:
                key = (change.position, residue.residue_id)
                held, indexes, removed_between = materials.get(key, (key not in record.new_residues, set(), False))
                if residue.contribution_index is not None:
                    indexes.add(residue.contribution_index)
                materials[key] = (held, indexes, removed_between or residue.state is None)
        for position, keys in record.tile_fields:
            if (tile := perceived(position)) is not None:
                _scalars(tile_changes.setdefault(position, WorldTileChanges()), keys, tile)
        for position in record.light:
            if (tile := perceived(position)) is not None:
                light[position] = tile.resolved_light.value
        for position in record.tile_conditions:
            if (tile := perceived(position)) is not None:
                tile_conditions[position] = tile_own_condition_names(tile)
    for (position, residue_id), (held, indexes, removed_between) in materials.items():
        tile = world.tiles[position]
        now = next((row for row in tile.residues if row.residue_id == residue_id), None)
        if now is None:
            if held:
                residues_removed[(position, residue_id)] = ResidueKey(position=position, residue_id=residue_id)
        elif not held or removed_between:
            _material(rows, tile, residue_id, sent, pending)
            residues[(position, residue_id)] = _whole_residue(position, now)
        else:
            residues[(position, residue_id)] = ResidueRow(position=position, residue_id=residue_id, amount=now.amount,
                contributions=tuple(ContributionRow(index=index, contribution=now.contributions[index])
                    for index in sorted(indexes)))
    tile_changes = {position: changes for position, changes in tile_changes.items() if changes}
    update = WorldUpdate(occurrence=occurrence, cell_planes=world_cell_planes(entered_cells, unchanged_tiles, tiles, light),
        tile_looks=tuple(rows.tile_looks), tile_statics=tuple(rows.tile_statics),
        tile_conditions=tuple(TileConditions(position=position, names=names)
            for position, names in sorted(tile_conditions.items())),
        tile_changes=tuple(TileFieldUpdate(position=position, changes=changes)
            for position, changes in sorted(tile_changes.items())),
        residue_materials=tuple(rows.residue_materials),
        boundary_structures=tuple(rows.boundary_structures),
        residues=tuple(residues[key] for key in sorted(residues)),
        residues_removed=tuple(residues_removed[key] for key in sorted(residues_removed)),
        object_looks=tuple(rows.object_looks), objects=pack_object_rows(object_rows),
        # An unchanged composite re-sent as a changed row (an attachment of it newly sent) travels as that row.
        objects_unchanged=tuple(sorted((unchanged - changed) & touching, key=str)), objects_removed=tuple(removed),
        contents=tuple(contents), contents_changed=tuple(contents_changed),
        connectors=tuple(connectors[identity] for identity in sorted(connectors, key=str)),
        connectors_removed=tuple(connectors_removed))
    if update == WorldUpdate(occurrence=occurrence):
        return None
    stamp_world_update(stamps, update, object_rows, lambda position: cached_tile_digest(digests, world.tiles, position),
                       {row.item_uuid: world.objects[row.item_uuid].placement for row in object_rows
                        if row.placement is not None})
    return update
