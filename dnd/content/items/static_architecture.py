"""Finite Triskelion architecture composed from existing spatial primitives.

These recipes author reusable parts, not rooms. They add no support layer:
callers supply real floor Tiles before placing an arch, beam or bridge. The
stone bridge's visual choice is tied to the fixed retained-bank layout below.
"""

from collections.abc import Sequence
from types import MappingProxyType
from typing import Literal
from uuid import UUID

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.items.passive_architecture_builders import build_passive_architecture
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy, TraversalConnector, TraversalConnectorDefinition,
    TraversalConnectorKind,
)
from dnd.types.world import CardinalDirection, MovementMode
from dnd.types.world_placement import CARDINAL_DELTAS


# Source entrance-bridges/BANK_VISIBILITY_PROFILE: 36 retained filled bank
# cells; the four landing caps and four deck cells complete the H2 crossing.
BRIDGE_BANK_CELLS = tuple((x, y) for x in (*range(-3, 1), *range(3, 7))
                         for y in range(-2, 3) if (x, y) not in ((0, 0), (0, 1), (3, 0), (3, 1)))
BRIDGE_WALKING_CELLS = tuple((x, y) for x in range(4) for y in range(2))
BRIDGE_SUPPORT_HEIGHTS = MappingProxyType({position: 2
    for position in (*BRIDGE_BANK_CELLS, *BRIDGE_WALKING_CELLS)})


def _offset(position: tuple[int, int], local: tuple[int, int],
            orientation: CardinalDirection) -> tuple[int, int]:
    x, y = local
    if orientation is CardinalDirection.NORTH:
        x, y = -y, x
    elif orientation is CardinalDirection.WEST:
        x, y = -x, -y
    elif orientation is CardinalDirection.SOUTH:
        x, y = y, -x
    return position[0] + x, position[1] + y


def _direction(direction: CardinalDirection, orientation: CardinalDirection) -> CardinalDirection:
    rotated = _offset((0, 0), CARDINAL_DELTAS[direction], orientation)
    return next(value for value, delta in CARDINAL_DELTAS.items() if delta == rotated)


def _floor(position: tuple[int, int], height: int) -> None:
    tile = get_map().get_tile(*position)
    if tile is None or tile.height != height or tile.get_movement_cost(MovementMode.WALKING) <= 0:
        raise ValueError(f"Architecture requires a walkable H{height} floor at {position}")


def _place(items: Sequence[tuple[WorldItem, tuple[int, int], int, CardinalDirection | None]],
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


def place_opening(position: tuple[int, int], *, span: Literal[1, 2],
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
        _floor(_offset(position, local, orientation), tile.height)
    key = (f"triskelion.open_arch.visual_v2_{'one' if span == 1 else 'two'}_cell"
           if design == "stone_arch" else "triskelion.empty_doorway89.complete_two_cell")
    item = build_passive_architecture(key)
    return _place(((item, position, tile.height, None),), orientation)[0]


def place_overhead_beam(position: tuple[int, int], bearings: tuple[UUID, UUID], *,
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
                or wall.visual_variant_id != "triskelion.wall_lining.damp_dressed_stone"):
            raise ValueError("Beam requires both matching intact terminal wall bearings")
    footprint = tuple((x, 0) for x in range(-2, 3))
    for local in footprint:
        _floor(_offset(position, local, orientation), height)
    key = ("triskelion.overhead_beam.singed_hewn_beam_v2" if singed
           else "triskelion.overhead_beam.clean_hewn_beam")
    item = build_passive_architecture(key)
    return _place(((item, position, height + 2, None),), orientation)[0]


def place_entrance_bridge(position: tuple[int, int], *, material: Literal["timber", "stone"],
                          orientation: CardinalDirection = CardinalDirection.EAST) -> tuple[WorldItem, ...]:
    """Place the fixed two-cell-gap crossing over the authored H2 support recipe.

    `position` is the source's left landing (0,0). All 44 support cells must
    already exist. The 36 retained filled-bank cells are bounded by ordinary
    retaining walls; no boundary or center volume fills the open deck gap.
    The stone key selects only its v5 bank-dependent visual, never raw v3/v4.
    """
    if material not in ("timber", "stone"):
        raise ValueError("Unknown entrance bridge material")
    for local, height in BRIDGE_SUPPORT_HEIGHTS.items():
        _floor(_offset(position, local, orientation), height)
    bank_cells = set(BRIDGE_BANK_CELLS) | {(0, 0), (0, 1), (3, 0), (3, 1)}
    pieces = []
    for local in sorted(bank_cells):
        for side, (dx, dy) in CARDINAL_DELTAS.items():
            if (local[0] + dx, local[1] + dy) in bank_cells:
                continue
            wall = build_passive_architecture("environment.architecture.bridge_bank")
            pieces.append((wall, _offset(position, local, orientation), 0, _direction(side, orientation)))
    key = ("triskelion.entrance.stone_assembly_v5_bank_visible" if material == "stone"
           else "triskelion.entrance.timber_supported_crossing")
    owner = build_passive_architecture(key)
    pieces.append((owner, _offset(position, (1, 0), orientation), 2, None))
    return _place(pieces, orientation)


def place_spiral_stairs(position: tuple[int, int], *, authored_id: str,
                        direction: Literal["up", "down"], movement_cost_feet: int,
                        orientation: CardinalDirection = CardinalDirection.EAST) -> TraversalConnector:
    """Connect a real lower landing to its adjacent external south continuation.

    The two-by-two source body has one lower support per XY, never duplicate
    upper treads. Downward stairs require H-2 across the shaft, with no H0 floor
    left over it. The south continuation supplies the distinct upper support;
    the east continuation supplies the lower entrance. This is one map only.
    """
    if direction not in ("up", "down"):
        raise ValueError("Unknown spiral stair direction")
    lower_height = 0 if direction == "up" else -2
    for local in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 0)):
        _floor(_offset(position, local, orientation), lower_height)
    lower = _offset(position, (1, 0), orientation)
    upper = _offset(position, (1, -1), orientation)
    _floor(upper, lower_height + 2)
    definition = TraversalConnectorDefinition(authored_id=authored_id,
        kind=TraversalConnectorKind.VERTICAL_STAIRS,
        presentation_key=f"triskelion.stair_exit.spiral_{direction}_2h.native_v1",
        endpoint_positions=(lower, upper) if direction == "up" else (upper, lower),
        movement_cost_feet=movement_cost_feet, bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
    connector = get_map().register_connector(definition)
    if connector is None:
        raise ValueError("Spiral stair registration was canceled")
    return connector
