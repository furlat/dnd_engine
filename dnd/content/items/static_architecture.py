"""Finite authored architecture composed from existing spatial primitives.

These recipes author reusable parts, not rooms. Callers supply real floor
Tiles before placing an arch, beam or finite bridge. A bridge keeps its lower
passage and upper deck as independent supports.
"""

from collections.abc import Sequence
from typing import Literal
from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.items.passive_architecture_builders import build_passive_architecture
from dnd.content.items.shaped_wall_builders import SHAPED_WALL_PROFILES, ShapedWallFit, build_shaped_wall
from dnd.content.items.environment_item_builders import build_authored_door
from dnd.content.items.window_builders import place_window
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy, TraversalConnector, TraversalConnectorDefinition,
    TraversalConnectorKind,
)
from dnd.types.materials import Material, SurfaceAppearance, TileSurface
from dnd.types.world import CardinalDirection, MovementMode
from dnd.types.position import PlanarPosition, WorldPosition
from dnd.types.world_placement import CARDINAL_DELTAS
from dnd.types.surface_appearance import FaceAppearance


def _offset(position: WorldPosition, local: PlanarPosition,
            orientation: CardinalDirection) -> WorldPosition:
    x, y = local
    if orientation is CardinalDirection.NORTH:
        x, y = -y, x
    elif orientation is CardinalDirection.WEST:
        x, y = -x, -y
    elif orientation is CardinalDirection.SOUTH:
        x, y = y, -x
    return position[0] + x, position[1] + y, position[2]


def _direction(direction: CardinalDirection, orientation: CardinalDirection) -> CardinalDirection:
    rotated = _offset((0, 0, 0), CARDINAL_DELTAS[direction], orientation)[:2]
    return next(value for value, delta in CARDINAL_DELTAS.items() if delta == rotated)


def _floor(position: WorldPosition) -> None:
    tile = get_map().get_tile(*position)
    if tile is None or tile.get_movement_cost(MovementMode.WALKING) <= 0:
        raise ValueError(f"Architecture requires a walkable support at {position}")


def _place(items: Sequence[tuple[WorldItem, WorldPosition, int, CardinalDirection | None]],
           orientation: CardinalDirection) -> tuple[WorldItem, ...]:
    """Use existing placement admission for the finite composition."""
    grid = get_map()
    prepared = []
    try:
        for item, position, height, side in items:
            token = grid.prepare_object_placement(item.uuid, position,
                boundary_direction=side, base_height_steps=height, orientation=orientation)
            if token is None:
                raise ValueError("Architecture placement was canceled")
            prepared.append(token)
        grid.commit_object_sections(tuple(prepared), publish=False)
    except Exception:
        for token in prepared:
            grid.cancel_object_placement(token, "Architecture placement failed")
        for item, *_ in items:
            item.retire()
        raise
    # Publication follows the committed placement; an observer failure cannot
    # turn this into a rejected placement or erase the accepted architecture.
    for token in prepared:
        token.obj.synchronize_floor_placement(token.placement)
    grid.publish_object_sections(tuple(prepared))
    return tuple(item for item, *_ in items)


def place_opening(position: WorldPosition, *, span: Literal[1, 2],
                  orientation: CardinalDirection = CardinalDirection.EAST,
                  design: Literal["stone_arch", "empty_doorway89"] = "stone_arch") -> WorldItem:
    """One finite visual owner; its two coarse piers block, its opening does not.

    Local Y runs across the opening; local X runs through it. The existing
    removed-band representation leaves every opening cell free at both bands.
    It does not turn the header into a floor or declare mesh-level clearance.
    """
    if span not in (1, 2) or design not in ("stone_arch", "empty_doorway89"):
        raise ValueError("Unknown finite opening design")
    if design == "empty_doorway89" and span != 2:
        raise ValueError("Doorway89 is a two-cell opening")
    grid = get_map()
    tile = grid.get_tile(*position)
    if tile is None:
        raise ValueError("An opening needs an existing floor")
    footprint = tuple((0, y) for y in range(-1, span + 1))
    for local in footprint:
        _floor(_offset(position, local, orientation))
    key = (f"authored.open_arch.visual_v2_{'one' if span == 1 else 'two'}_cell"
           if design == "stone_arch" else "authored.empty_doorway89.complete_two_cell")
    item = build_passive_architecture(key)
    return _place(((item, position, tile.height, None),), orientation)[0]


def place_overhead_beam(position: WorldPosition, bearings: tuple[UUID, UUID], *,
                        orientation: CardinalDirection = CardinalDirection.EAST,
                        singed: bool = False) -> WorldItem:
    """A fixed 4.9-cell beam at H2, admitted against both real F8 wall tops."""
    grid = get_map()
    tile = grid.get_tile(*position)
    if tile is None or len(set(bearings)) != 2:
        raise ValueError("A beam needs a floor and two distinct terminal bearings")
    height = tile.height
    for identity, local, side in zip(bearings, ((-2, 0), (2, 0)),
                                    (CardinalDirection.WEST, CardinalDirection.EAST), strict=True):
        wall = BaseItem.get(identity)
        placement = grid.get_object_placement(identity)
        if (wall is None or placement is None or wall.item_id != "environment.wall.fantasy_f8"
                or wall.integrity is not ItemIntegrity.INTACT
                or placement.position != _offset(position, local, orientation)
                or placement.boundary_direction is not _direction(side, orientation)
                or placement.base_height_steps != height or placement.top_height_steps != height + 2
                or wall.visual_variant_id != "authored.wall_lining.damp_dressed_stone"):
            raise ValueError("Beam requires both matching intact terminal wall bearings")
    footprint = tuple((x, 0) for x in range(-2, 3))
    for local in footprint:
        _floor(_offset(position, local, orientation))
    key = ("authored.overhead_beam.singed_hewn_beam_v2" if singed
           else "authored.overhead_beam.clean_hewn_beam")
    item = build_passive_architecture(key)
    return _place(((item, position, height + 2, None),), orientation)[0]


# A stair climbing one storey (two steps) costs 10 feet of movement, whatever its run: the human, for game purposes.
STAIR_FLIGHT_FEET = 10


def place_spiral_stairs(position: WorldPosition, *, authored_id: str,
                        direction: Literal["up", "down"], movement_cost_feet: int = STAIR_FLIGHT_FEET,
                        orientation: CardinalDirection = CardinalDirection.EAST) -> TraversalConnector:
    """Connect explicit lower/upper supports at the supplied XYZ stair origin.

    The two-by-two body is anchored on its lower floor. Its upper continuation
    is two steps above that floor; direction selects route ordering/artwork.
    The shaft must remain open through its upper plane.
    """
    if direction not in ("up", "down"):
        raise ValueError("Unknown spiral stair direction")
    lower_height = position[2]
    for local in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 0)):
        _floor(_offset(position, local, orientation))
    grid = get_map()
    for local in ((0, 0), (1, 0), (0, 1), (1, 1)):
        x, y, _ = _offset(position, local, orientation)
        if any(lower_height < tile.height <= lower_height + 2 for tile in grid.supports_at(x, y)):
            raise ValueError("Spiral stair shaft must be open through the upper floor")
    lower = _offset(position, (1, 0), orientation)
    upper = _offset((position[0], position[1], lower_height + 2), (1, -1), orientation)
    _floor(upper)
    definition = TraversalConnectorDefinition(authored_id=authored_id,
        kind=TraversalConnectorKind.VERTICAL_STAIRS,
        presentation_key=f"authored.stair_exit.spiral_{direction}_2h.native_v1",
        endpoint_positions=(lower, upper) if direction == "up" else (upper, lower),
        movement_cost_feet=movement_cost_feet, structural=True, bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
    connector = get_map().register_connector(definition)
    if connector is None:
        raise ValueError("Spiral stair registration was canceled")
    return connector


def place_river_arch(position: WorldPosition, *,
                     orientation: CardinalDirection = CardinalDirection.EAST) -> WorldItem:
    """Two actual stone piers flank two swimming receivers; source shift is baked."""
    grid = get_map()
    origin = grid.get_tile(*position)
    if origin is None:
        raise ValueError("River arch requires its two water receivers")
    for y in (-1, 2):
        _floor(_offset(position, (0, y), orientation))
    for y in (0, 1):
        tile = grid.get_tile(*_offset(position, (0, y), orientation))
        if tile is None or tile.height != origin.height or tile.get_movement_cost(MovementMode.SWIMMING) <= 0:
            raise ValueError("River arch opening requires coplanar swimming receivers")
    item = build_passive_architecture("authored.river110.arch")
    return _place(((item, position, origin.height, None),), orientation)[0]

def place_timber_stairs(position: WorldPosition, *, authored_id: str,
                        orientation: CardinalDirection = CardinalDirection.EAST) -> WorldItem:
    """One 2×3 H0/H2 flight, two lanes, whole-flight transfers of STAIR_FLIGHT_FEET.

    Its twelve fractional risers stay in the artwork; the occupied flight has no
    intermediate stop.
    """
    grid = get_map()
    tile = grid.get_tile(*position)
    if tile is None:
        raise ValueError("Stairs require a lower receiver")
    height = tile.height
    cells = tuple(_offset(position, (x, y), orientation) for x in range(2) for y in range(3))
    for cell in cells:
        _floor(cell)
        if grid.get_entities_at(cell) or any(grid.get_tile(*cell).get_center_object_bands()):
            raise ValueError("Stair flight receivers must be clear")
    endpoints = tuple((_offset(position, (lane, 3), orientation),
                       _offset((position[0], position[1], height + 2), (lane, -1), orientation)) for lane in range(2))
    for lower, upper in endpoints:
        _floor(lower)
        _floor(upper)
    body = build_passive_architecture("authored.auction114.flight")
    token = None
    try:
        token = grid.prepare_object_placement(body.uuid, position, base_height_steps=height, orientation=orientation)
        if token is None:
            raise ValueError("Stair flight placement refused")
        definitions = tuple(TraversalConnectorDefinition(authored_id=f"{authored_id}.lane{lane}",
            kind=TraversalConnectorKind.VERTICAL_STAIRS, presentation_key="authored.auction114.flight",
            endpoint_positions=ends, flight_run_cells=3, owner_uuid=body.uuid,
            movement_cost_feet=STAIR_FLIGHT_FEET, bidirectional=True, enabled=True,
            provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
            for lane, ends in enumerate(endpoints))
        grid.commit_object_sections((token,), connector_definitions=definitions,
            clear_receivers=cells)
    except BaseException:
        if grid.get_object_placement(body.uuid) is None:
            if token is not None:
                grid.cancel_object_placement(token, "Stair flight rejected")
            if not body.retire():
                raise RuntimeError("Rejected stair flight could not retire")
        raise
    return body


def place_skylight(position: WorldPosition, *, ceiling_height_steps: int = 2,
                    orientation: CardinalDirection = CardinalDirection.EAST) -> WorldItem:
    """A static 6×6 perimeter around an open 4×4 center and visual light shaft.

    Position is the outer ring's minimum anchor. Existing ground remains beneath
    the opening; this creates no roof floor, obstruction, light source or route.
    The appearance selects the frame modules plus independent shaft composition.
    """
    body = build_passive_architecture("authored.skylight109.opening")
    return _place(((body, position, ceiling_height_steps, None),), orientation)[0]


def place_waterfall_ribbon(lip_position: WorldPosition, *,
                           orientation: CardinalDirection = CardinalDirection.EAST) -> WorldItem:
    """A three-step visual curtain anchored at a lip, independent of terrain depth.

    Source H0 is the top lip: align it to placement.top_height_steps once. The
    appearance occupies the lip's XY receiver and hangs below it. No receiving
    floor, drop-depth minimum, obstruction, floor or falling rule is created.
    """
    lip = get_map().get_tile(*lip_position)
    if lip is None:
        raise ValueError("Waterfall ribbon requires an existing lip support")
    body = build_passive_architecture("authored.waterfall311.ribbon")
    return _place(((body, lip_position, lip.height - 3, None),), orientation)[0]


def place_bridge_abutments(position: WorldPosition, *,
                          material: Literal["timber", "stone"],
                          orientation: CardinalDirection = CardinalDirection.EAST) -> tuple[WorldItem, ...]:
    """Admit the source's fixed 4×2 crossing: four H0–H2 banks and an H2 deck.

    The caller supplies the eight upper supports and four rooted lower bank
    receivers. The two-cell span stays hollow underneath. Its deck is the native
    slab; fractional girders/vault surfaces are artwork, not extra walkable
    positions or fractional collision meshes. Banks block their lower storey
    without blocking the deck above them. The source has no parapets.
    """
    if material not in ("timber", "stone"):
        raise ValueError("Unknown finite bridge material")
    grid = get_map()
    banks = tuple(_offset(position, (x, y), orientation) for x in (0, 3) for y in (0, 1))
    for bank in banks:
        _floor(bank)
        if grid.get_entities_at(bank) or any(grid.get_tile(*bank).get_center_object_bands()):
            raise ValueError("Bridge abutment receivers must be clear")
    upper_cells = tuple(_offset((position[0], position[1], position[2] + 2), (x, y), orientation)
                        for x in range(4) for y in range(2))
    for cell in upper_cells:
        _floor(cell)
    upper_tiles = tuple(grid.get_tile(*cell) for cell in upper_cells)
    # The stone banks show the source's four bank cuts; the timber banks share one.
    cuts = (tuple(f"authored.entrance.stone-cell-{cell}" for cell in (0, 1, 6, 7)) if material == "stone"
            else (None,) * len(banks))
    bodies = tuple(build_passive_architecture(f"authored.entrance.{material}_abutment", visual_item_name=cut)
                   for cut in cuts)
    tokens = []
    try:
        for index, (body, bank) in enumerate(zip(bodies, banks, strict=True)):
            facing = orientation if material == "stone" or index < 2 else _direction(CardinalDirection.WEST, orientation)
            token = grid.prepare_object_placement(body.uuid, bank, orientation=facing)
            if token is None:
                raise ValueError("Bridge abutment placement was refused")
            tokens.append(token)
        for cell, tile in zip(upper_cells, upper_tiles, strict=True):
            if grid.get_tile(*cell) is not tile or tile.get_movement_cost(MovementMode.WALKING) <= 0:
                raise ValueError("Bridge upper receivers changed during admission")
        # Include supports introduced by admission callbacks inside the bank,
        # not just its foundation. The upper landing is outside its solid band.
        receivers = tuple(tile.position for x, y, z in banks for tile in grid.supports_at(x, y)
                          if z <= tile.position[2] < z + 2)
        grid.commit_object_sections(tuple(tokens), clear_receivers=receivers, publish=False)
    except Exception:
        for token in tokens:
            grid.cancel_object_placement(token, "Bridge abutment placement failed")
        for body in bodies:
            body.retire()
        raise
    for token in tokens:
        token.obj.synchronize_floor_placement(token.placement)
    grid.publish_object_sections(tuple(tokens))
    return bodies


def bridge_deck_surface(material: Literal["timber", "stone"], cell: int,
                        quarter_turns: Literal[0, 1, 2, 3] = 0) -> TileSurface:
    """Select one finite bridge composition, local index = 2*x + y.

    Client composition: timber deck at support Z plus matching girder at Z-.4;
    stone cut at Z-2 (includes the bank at end cells). These are visual offsets,
    never supports or additional physical owners. See the client follow-up handoff.
    """
    if material not in ("timber", "stone") or not 0 <= cell < 8:
        raise ValueError("Expected a timber/stone bridge cell in the finite 4×2 span")
    return TileSurface(base_material=Material.WOOD if material == "timber" else Material.STONE,
        appearance=SurfaceAppearance(
            appearance_key=f"authored.entrance.{material}-bridge-cell-{cell}",
            quarter_turns=quarter_turns))


def place_shaped_wall(item_id: str, position: WorldPosition, *,
                      orientation: CardinalDirection = CardinalDirection.EAST,
                      base_height_steps: int | None = None) -> WorldItem:
    """Place selected finite stock on one real floor; arena stock defaults to its authored H3 mount."""
    _floor(position)
    profile = SHAPED_WALL_PROFILES[item_id]
    height = position[2] + profile.mounting_height_steps if base_height_steps is None else base_height_steps
    item = build_shaped_wall(item_id, uuid4())
    side = orientation if profile.fit is ShapedWallFit.BORDER else None
    return _place(((item, position, height, side),), orientation)[0]


def place_workshop_wall_run(position: WorldPosition, *, family: Literal["dressed_stone", "redwood"],
                            design: Literal["broken", "full_to_half"] = "broken",
                            orientation: CardinalDirection = CardinalDirection.EAST) -> tuple[WorldItem, ...]:
    """Three independent damageable wall owners, admitted and published as one placement."""
    if family not in ("dressed_stone", "redwood") or design not in ("broken", "full_to_half"):
        raise ValueError("Unknown selected wall run")
    roles = ("intact_control", "broken_a", "intact_control") if design == "broken" else (
        "intact_control", "full_to_half", "half")
    positions = tuple(_offset(position, (0, y), orientation) for y in (-1, 0, 1))
    for cell in positions:
        _floor(cell)
    items = tuple(build_shaped_wall(f"environment.wall.{family}_{role}", uuid4()) for role in roles)
    return _place(tuple((item, cell, cell[2], orientation) for item, cell in zip(items, positions)), orientation)


def place_workshop_opening_bay(position: WorldPosition, *, design: Literal["stone_window", "redwood_door"],
                                orientation: CardinalDirection = CardinalDirection.EAST) -> tuple[BaseItem, ...]:
    """Selected three-cell bay: independent flank walls and the existing door or window assembly."""
    if design not in ("stone_window", "redwood_door"):
        raise ValueError("Unknown selected opening bay")
    positions = tuple(_offset(position, (0, y), orientation) for y in (-1, 0, 1))
    for cell in positions:
        _floor(cell)
    family = "dressed_stone" if design == "stone_window" else "redwood"
    if design == "stone_window":
        opening = place_window("environment.window.decorative_98", position, orientation,
            wall_variant=ItemVisualVariantParameters(face_appearances=tuple(FaceAppearance(face=_direction(face, orientation),
                appearance=SurfaceAppearance(appearance_key="authored.wall_lining.damp_dressed_stone"))
                for face in (CardinalDirection.EAST, CardinalDirection.WEST))))
        middle = tuple(item for item in (opening.wall, opening.insert) if item is not None)
    else:
        door = build_authored_door("environment.door.indoor_door_elegant")
        middle = _place(((door, position, position[2], orientation),), orientation)
    flanks = tuple(build_shaped_wall(f"environment.wall.{family}_intact_control", uuid4()) for _ in (0, 1))
    try:
        _place(tuple((item, cell, cell[2], orientation) for item, cell in zip(flanks, (positions[0], positions[2]))),
               orientation)
    except BaseException as error:
        if any(get_map().get_object_placement(item.uuid) is not None for item in flanks):
            raise  # Committed placement survives an observer/publication failure.
        failures = [error]
        for item in reversed(middle):
            try:
                if not item.retire():
                    raise RuntimeError("Opening bay cleanup was refused")
            except BaseException as cleanup:
                failures.append(cleanup)
        if len(failures) > 1:
            raise BaseExceptionGroup("Opening bay placement failed", failures)
        raise
    return (flanks[0], *middle, flanks[1])
