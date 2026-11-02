"""Regions lab: two two-storey buildings authored as display regions, for the client's floor selection and room cuts.

  west  a stone ground storey of two rooms, the hall (x 2..5) and the kitchen (x 6..9), the wall between them
        put up by the hall with an interior door (the opening between the rooms); a timber stair in the kitchen up
        to a timber loft; a clay gable roof over it all.
  east  a plaster house (lined_house): a spiral stair up to a plaster upper storey, and a timber flight from there
        through a hatch onto a roof terrace with a parapet.
Regions: west (west.ground: west.ground.hall, west.ground.kitchen; west.upper: west.upper.loft) and
east (east.ground: east.ground.room; east.upper: east.upper.room; the terrace is its roof). The paving between
and around them is outdoors and has no region.
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site
from dnd.maps.opus.prefabs import UPPER_FLOOR, WOOD_FLOOR, lined_house

TITLE = 'Regions lab'
SIZE = (22, 13)
PAVING = 'authored.newfloor.gray-painted-stone-0'
WEST_WELL = tuple((x, y) for x in (7, 8) for y in (5, 6, 7))      # the kitchen flight's run, open above it

site = Site(*SIZE, rim=False)
site.fill(0, 0, SIZE[0] - 1, SIZE[1] - 1, 0, 'stone')
site.floor(0, 0, SIZE[0] - 1, SIZE[1] - 1, PAVING)

# West: two ground rooms, a timber stair, a loft, a pitched roof ---------------------------------------------------
with site.building('west'):
    with site.storey('west.ground'):
        site.floor(2, 3, 9, 8, WOOD_FLOOR)
        site.room(2, 3, 5, 8, 0, material='stone', doors={(3, 3, SOUTH): None, (5, 5, EAST): None},
                  windows={(2, 6, WEST): None}, region='west.ground.hall')
        site.room(6, 3, 9, 8, 0, material='stone', open_sides=tuple((6, y, WEST) for y in range(3, 9)),
                  windows={(7, 8, NORTH): None}, region='west.ground.kitchen')
        site.timber_stairs(8, 7, 0, WEST)      # run (7..8, 5..7) from the kitchen at y 4 up to the loft at y 8
    with site.storey('west.upper'):
        site.deck(2, 3, 9, 8, 2, UPPER_FLOOR, holes=WEST_WELL)
        site.room(2, 3, 9, 8, 2, material='wood', windows={(2, 5, WEST): None}, region='west.upper.loft')
    site.roof(2, 3, 9, 8, 4, material='earth', form='gable', ridge_axis='x', covering='clay')

# East: a spiral up, a flight through a hatch onto the roof terrace ---------------------------------------------------
lined_house(site, 13, 3, 18, 8, 0, look='ochre_plaster', door=(15, 3, SOUTH), windows={(17, 3, SOUTH): None},
            upper={'spiral': (14, 5, EAST), 'look': 'ochre_plaster', 'roof_stairs': (17, 4, EAST),
                   'hatch': tuple((x, y) for x in (17, 18) for y in (4, 5, 6))},
            region='east')

site.spawn('survey', 11, 1, 0)
site.spawn('statue', 20, 11, 0)
site.place('west kitchen', 7, 6, 0)
site.place('west loft', 4, 5, 2)
site.place('east upper', 16, 7, 2)
site.place('east terrace', 14, 7, 4)
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', [(11, 1, 0), (4, 6, 0), (7, 6, 0), (4, 5, 2), (16, 7, 2), (14, 7, 4)])
SHOTS = [{'name': name, 'focus': [x, y, 0], 'level': level, 'style': style, 'zoom': 9, 'quarters': [0, 1, 2, 3],
          'clean': True}
         for name, (x, y) in (('west', (6, 6)), ('east', (16, 6))) for level, style in ((0, 'invisible'), (4, 'opaque'))]


def build(grid):
    return site.build(grid)
