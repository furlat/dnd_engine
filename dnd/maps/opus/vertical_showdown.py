"""Vertical showdown: a keep and a tower face each other across a dusk courtyard.

The west keep has a ground hall and a 10-ft gallery; a railed balcony juts from the gallery over the courtyard and
a railed timber walkway runs from it at 10 ft to the east tower (Z 0, 2, 4 and a roof at 6 with a parapet). The
gallery's north wall has a glass window. The courtyard holds a fountain, crates, barrels and a statue. Built from a
plain scene document (`build_document`), then props and cressets.
"""
from uuid import uuid4

from dnd.content.items.cresset_builders import place_cresset
from dnd.content.items.environment_item_builders import build_wall_torch
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.maps.xyz_buildings import build_document
from dnd.types.world import CardinalDirection, LightLevel
from dnd.world_authoring import place_world_item

TITLE = 'Vertical showdown'
SIZE = (28, 22)
# The live map fills the test map's two zones: the party in the courtyard, the opposing piece on the tower roof.
DEPLOYMENT = {'survey': [(13, 18, 0)], 'statue': [(22, 9, 6)]}

KEEP = (1, 4, 8, 15)            # x0, y0, x1, y1 (inclusive), the keep's footprint
TOWER = (20, 7, 25, 12)
BALCONY = (9, 8, 10, 11)        # at Z 2, east of the gallery
WALKWAY = (11, 9, 19, 10)       # at Z 2, from the balcony to the tower
ROOF = 6
# Stairs: (origin, rotation); a timber flight from the hall to the gallery, and one spiral per tower storey, each
# shaft open through the floor above (a 2 x 2 hole), placed so no stair stands on another's shaft.
KEEP_FLIGHT = (2, 12, 0)
TOWER_SPIRALS = ((21, 11, 0), (23, 8, 2), (22, 10, 4))


def cells(box):
    x0, y0, x1, y1 = box
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def ring(box, z, kind, *, skip=(), height=2, look=None, labels=None):
    """Edges around a box at Z: (cell, side) pairs not in `skip`, named by `labels` where given."""
    x0, y0, x1, y1 = box
    sides = ([((x0, y), 'west') for y in range(y0, y1 + 1)] + [((x1, y), 'east') for y in range(y0, y1 + 1)]
             + [((x, y0), 'north') for x in range(x0, x1 + 1)] + [((x, y1), 'south') for x in range(x0, x1 + 1)])
    rows = []
    for (x, y), side in sides:
        if ((x, y), side) in skip:
            continue
        row = dict(x=x, y=y, z=z, side=side, kind=kind, open=False, height=height)
        if look is not None:
            row['look'] = look
        if labels and ((x, y), side) in labels:
            row['label'] = labels[((x, y), side)]
        rows.append(row)
    return rows


def openings() -> set:
    """The floor cells left open above each stair: the flight's stairwell, each spiral's shaft."""
    x, y, z = KEEP_FLIGHT
    holes = {(x + dx, y + dy, z + 2) for dx in range(2) for dy in range(3)}
    for x, y, z in TOWER_SPIRALS:
        holes |= {(x + dx, y + dy, z + 2) for dx in range(2) for dy in range(2)}
    return holes


def document() -> dict:
    keep, tower, holes = set(cells(KEEP)), set(cells(TOWER)), openings()
    floors = [dict(x=x, y=y, z=0, material='wood' if (x, y) in keep | tower else 'ground')
              for x in range(SIZE[0]) for y in range(SIZE[1])]
    upper = [(x, y, 2) for x, y in cells(KEEP) + cells(BALCONY) + cells(WALKWAY)]
    upper += [(x, y, z) for z in (2, 4, ROOF) for x, y in cells(TOWER) if (x, y, 2) not in upper or z != 2]
    floors += [dict(x=x, y=y, z=z, material='wood') for x, y, z in upper if (x, y, z) not in holes]
    edges = []
    # The keep: a door from the hall to the courtyard; the gallery opens east onto the balcony; a north window.
    edges += ring(KEEP, 0, 'wall', skip={((8, 9), 'east')}, labels={((8, 7), 'east'): 'hall_outer'})
    edges.append(dict(x=8, y=9, z=0, side='east', kind='door', open=False, height=2, label='hall_door'))
    gallery_opening = {((8, y), 'east') for y in range(BALCONY[1], BALCONY[3] + 1)}
    edges += ring(KEEP, 2, 'wall', skip=gallery_opening | {((4, 4), 'north')})
    edges.append(dict(x=4, y=4, z=2, side='north', kind='window', open=False, height=2, label='gallery_window'))
    # The balcony's railing, open where the walkway leaves it.
    walkway_rows = range(WALKWAY[1], WALKWAY[3] + 1)
    edges += ring(BALCONY, 2, 'fence', look='rail',
                  skip={((9, y), 'west') for y in range(BALCONY[1], BALCONY[3] + 1)}
                  | {((10, y), 'east') for y in walkway_rows})
    edges += [dict(x=x, y=y, z=2, side=side, kind='fence', open=False, height=1, look='rail')
              for x in range(WALKWAY[0], WALKWAY[2] + 1) for y, side in ((WALKWAY[1], 'north'), (WALKWAY[3], 'south'))]
    # The tower: a door at its base, a window and the walkway's door on the second floor, a window on the third.
    edges += ring(TOWER, 0, 'wall', skip={((20, 9), 'west')}, labels={((20, 11), 'west'): 'tower_outer'})
    edges.append(dict(x=20, y=9, z=0, side='west', kind='door', open=False, height=2, label='tower_door'))
    edges += ring(TOWER, 2, 'wall', skip={((20, 9), 'west'), ((20, 10), 'west'), ((20, 8), 'west')})
    edges += [dict(x=20, y=y, z=2, side='west', kind='door', open=True, height=2, label=f'walkway_door_{y}')
              for y in walkway_rows]
    edges.append(dict(x=20, y=8, z=2, side='west', kind='window', open=False, height=2, label='tower_window_2'))
    edges += ring(TOWER, 4, 'wall', skip={((20, 10), 'west')})
    edges.append(dict(x=20, y=10, z=4, side='west', kind='window', open=False, height=2, label='tower_window_4'))
    edges += ring(TOWER, ROOF, 'fence', look='picket', height=1)
    props = [dict(x=KEEP_FLIGHT[0], y=KEEP_FLIGHT[1], z=KEEP_FLIGHT[2], asset='broad_stairs', rotation=0)]
    props += [dict(x=x, y=y, z=z, asset='spiral_stairs', rotation=0) for x, y, z in TOWER_SPIRALS]
    probes = [dict(name='Courtyard', point=[13, 18, 0]), dict(name='Hall', point=[4, 9, 0]),
              dict(name='Gallery', point=[4, 9, 2]), dict(name='Balcony', point=[10, 8, 2]),
              dict(name='Walkway', point=[15, 9, 2]), dict(name='Tower base', point=[22, 9, 0]),
              dict(name='Tower roof', point=[22, 9, ROOF])]
    return dict(version=1, name=TITLE, floors=floors, edges=edges, props=props, probes=probes)


LOW_PROPS = (('environment.furniture.nymph_fountain', (14, 14, 0)), ('environment.furniture.crate_stack', (12, 5, 0)),
             ('environment.furniture.large_crate_stack', (17, 16, 0)),
             ('environment.furniture.barrel_cluster', (11, 15, 0)),
             ('environment.furniture.winged_statue', (18, 5, 0)))
# A cresset lights the floor across its wall: the courtyard by the two doors. Wall torches light the interiors.
CRESSETS = ('hall_outer', 'tower_outer')
TORCHES = ((2, 5, 0), (7, 5, 2), (25, 12, 0), (25, 12, 2), (21, 7, 4))


def build(grid):
    probes, objects = build_document(grid, document(), default_light=LightLevel.DIM_LIGHT)
    for index, (item_id, position) in enumerate(LOW_PROPS):
        prop = build_world_prop(item_id, defer_behaviors=True)
        prop.place_on_grid(position, orientation=CardinalDirection.NORTH)
        objects[f'prop_{index}'] = prop.uuid
    for label in CRESSETS:
        assembly = place_cresset(objects[label], lit=True)
        objects[f'{label}_cresset'] = assembly.holder.uuid
    for index, position in enumerate(TORCHES):
        torch = build_wall_torch()
        place_world_item(torch, position, author_uuid=uuid4())
        torch.light()
        objects[f'torch_{index}'] = torch.uuid
    return probes, objects
