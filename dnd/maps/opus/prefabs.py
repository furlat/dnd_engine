"""Prefabs: buildings and pieces made only of combinations the client draws with
real art (see agent_docs/MAP_AUTHORING_GUIDE_2026-11-01.md in the client).

Every prefab places onto a Site at an inclusive rectangle and height. Doors
and windows name edges as (x, y, side). Upper storeys are directional timber
walls: the backend does not yet disclose the outer face of a wall standing over
open air, so a lined upper storey would show its bare host outside.
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site

F8 = 'environment.wall.fantasy_f8'          # plasters, wallpapers, stripes, panelling, gray painted stone
F1 = 'environment.wall.fantasy_f1'          # gray marble, red wood panelling, damp dressed stone
SELF_DOOR = ('environment.door.indoor_door_shabby_plain', 'unbarred')   # draws itself on lined walls
WOOD_FLOOR = 'authored.floor.red-wood-panelling-0'
UPPER_FLOOR = 'authored.floor.red-wood-panelling-1'
ROOF_TILE = 'authored.newfloor.clean-white-tile-0'
SLATE = 'authored.newfloor.slate-0'


def parapet(site: Site, x0: int, y0: int, x1: int, y1: int, z: int, *, look: str = 'picket',
            skip: tuple = ()) -> None:
    """Fence the outer edges of a roof or balcony; skip lists (x, y) cells to leave open."""
    for x in range(x0, x1 + 1):
        for y, side in ((y0, SOUTH), (y1, NORTH)):
            if (x, y) not in skip:
                site.fence(x, y, z, side, look)
    for y in range(y0, y1 + 1):
        for x, side in ((x0, WEST), (x1, EAST)):
            if (x, y) not in skip:
                site.fence(x, y, z, side, look)


def plain_room(site: Site, x0: int, y0: int, x1: int, y1: int, z: int, *, material: str = 'stone',
               floor: str | None = None, door: tuple | None = None, windows: dict | None = None,
               region: str | None = None) -> None:
    """Directional stone or wood walls (real straights and corners) with a directional door: a one-room building
    (regions `region`, by default 'room_<x0>_<y0>_<z>'; '<region>.ground'; '<region>.ground.room')."""
    building = region or f'room_{x0}_{y0}_{z}'
    with site.building(building), site.storey(f'{building}.ground'):
        if floor:
            _floor(site, x0, y0, x1, y1, z, floor)
        site.room(x0, y0, x1, y1, z, material=material, doors={door: None} if door else {}, windows=windows or {},
                  region=f'{building}.ground.room')


def lined_house(site: Site, x0: int, y0: int, x1: int, y1: int, z: int, *, look: str, kit: str = F8,
                door: tuple, windows: dict | None = None, floor: str = WOOD_FLOOR, base: str | None = 'gray-stone',
                upper: dict | None = None, roof: str | None = ROOF_TILE, roof_open: tuple = (),
                region: str | None = None) -> dict:
    """A lined ground storey (one look on both faces of every wall, a self-drawn door,
    standalone windows), an optional timber upper storey and an optional roof terrace.

    upper: {'stairs': (x, y, orientation), 'well': ((x, y), ...), 'windows': {...}} puts a timber
    storey at z+2 reached by an interior timber stair; the well is its stairwell hole. 'spiral':
    (x, y, orientation) uses a compact 2x2 spiral stair instead (its well is that 2x2), and 'look'
    lines the upper storey like the ground one instead of timber. Optional
    'roof_stairs': (x, y, orientation) and 'hatch': ((x, y), ...) climb from that storey to the roof.
    roof: a floor finish for a terrace on top (parapet around it), or None; roof_open lists (x, y)
    roof cells whose parapet is left open (e.g. where a plank leaves).
    region: the building's region id (default 'house_<x0>_<y0>_<z>'), with storeys '<region>.ground' and
    '<region>.upper', each one room '<storey>.room'; the terrace is the building's roof. Open the building again
    (`with site.building(region):`) to add a pitched roof.
    Returns the heights used: {'ground': z, 'upper': z+2 or None, 'roof': top or None}.
    """
    building = region or f'house_{x0}_{y0}_{z}'
    top = z + 2
    upper_z = None
    hatch: tuple = ()
    with site.building(building):
        with site.storey(f'{building}.ground'):
            _floor(site, x0, y0, x1, y1, z, floor)
            site.room(x0, y0, x1, y1, z, kit=kit, outside=look, inside=look, base=base,
                      doors={door: SELF_DOOR}, windows=windows or {}, region=f'{building}.ground.room')
            if upper:
                if 'spiral' in upper:
                    sx, sy, orientation = upper['spiral']
                    assert orientation is EAST, 'the spiral well below is laid out for an east-facing spiral'
                    site.spiral(sx, sy, z, orientation)   # body (sx..sx+1, sy..sy+1); lands at (sx+1, sy-1) above
                    well = tuple((sx + dx, sy + dy) for dx in (0, 1) for dy in (0, 1))
                else:
                    sx, sy, orientation = upper['stairs']
                    site.timber_stairs(sx, sy, z, orientation)
                    well = tuple(upper['well'])
        if upper:
            upper_z = top
            with site.storey(f'{building}.upper'):
                site.deck(x0, y0, x1, y1, upper_z, UPPER_FLOOR, holes=well)
                if 'look' in upper:
                    site.room(x0, y0, x1, y1, upper_z, kit=kit, outside=upper['look'], inside=upper['look'],
                              windows=upper.get('windows', {}), region=f'{building}.upper.room')
                else:
                    site.room(x0, y0, x1, y1, upper_z, material='wood', windows=upper.get('windows', {}),
                              region=f'{building}.upper.room')
                if 'roof_stairs' in upper:
                    rx, ry, rorientation = upper['roof_stairs']
                    site.timber_stairs(rx, ry, upper_z, rorientation)
                    hatch = tuple(upper['hatch'])
            top = upper_z + 2
        roof_z = None
        if roof:
            roof_z = top
            site.deck(x0, y0, x1, y1, roof_z, roof, holes=hatch, roof=True)
            parapet(site, x0, y0, x1, y1, roof_z, skip=tuple(roof_open) + hatch)
    return {'ground': z, 'upper': upper_z, 'roof': roof_z}


def fence_run(site: Site, x0: int, y0: int, x1: int, y1: int, z: int, side, *, look: str = 'picket',
              gates: tuple = ()) -> None:
    """Fence one side of a straight run of cells; gates lists (x, y) cells left open. There is no
    floor transition art, so a fence along a material seam (garden to paving) makes it read as an edge."""
    for x in range(min(x0, x1), max(x0, x1) + 1):
        for y in range(min(y0, y1), max(y0, y1) + 1):
            if (x, y) not in gates:
                site.fence(x, y, z, side, look)


def fence_pen(site: Site, x0: int, y0: int, x1: int, y1: int, z: int, *, look: str = 'rail',
              gate: tuple | None = None) -> None:
    """A fenced pen; gate is the (x, y, side) edge left open."""
    for x in range(x0, x1 + 1):
        for y, side in ((y0, SOUTH), (y1, NORTH)):
            if (x, y, side) != gate:
                site.fence(x, y, z, side, look)
    for y in range(y0, y1 + 1):
        for x, side in ((x0, WEST), (x1, EAST)):
            if (x, y, side) != gate:
                site.fence(x, y, z, side, look)


def _floor(site: Site, x0: int, y0: int, x1: int, y1: int, z: int, floor: str) -> None:
    """Repaint ground at z, or lay a deck when the floor is above the ground there."""
    ground = [site.ground.get((x, y)) for x in range(min(x0, x1), max(x0, x1) + 1)
              for y in range(min(y0, y1), max(y0, y1) + 1)]
    if all(cell is not None and cell.z == z for cell in ground):
        site.floor(x0, y0, x1, y1, floor)
    else:
        site.deck(x0, y0, x1, y1, z, floor)
