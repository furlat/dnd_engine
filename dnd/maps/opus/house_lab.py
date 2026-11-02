"""House lab: isolated houses, built bottom-up, for checking draw order and wall composition.

Each plot is one case on flat paving, with viewers (Surveyors) placed inside, outside, in the
doorway and behind corners, so actor-against-wall order shows in every capture:
  A1 one floor, plaster, door only        A2 one floor, plaster, door and windows
  A3 one floor with a roof terrace         A4 two floors: plaster below, timber above, spiral stair
  B1 two floors, both plaster (needs the backend's wall faces above open air)
  B2 plain stone room                      B3 plain wood room          B4 a lone plaster corner
  L, T one stone room over a union of two rectangles, under one slate hip roof (the client's valleys)
  C1-C4 pending art (client doc section 5): a chimney, a dormer, a gable closed in its lining, a hatch
  D1-D3 odd-width joins under one hip (FACTORY_TO_CLIENT_ROOF_ODD_JOINS_2026-11-02): an L, an end join, a T
Every house but A3 (the flat terrace control) and B4 carries a pitched roof through `site.roof`, its eave at the top
of the walls it caps (CLIENT_TO_BACKEND_ROOF_CONSTRUCTION_2026-11-02, section 7).
Every house but B4 is a display region named for its plot (A1 ... D3), with its storeys and one room per storey; the
L, the T and D1-D3 are one room over their two rectangles.
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site
from dnd.maps.opus.prefabs import F8, lined_house, plain_room

TITLE = 'House lab'
SIZE = (36, 33)
PAVING = 'authored.newfloor.gray-painted-stone-0'
WOOD_FLOOR = 'authored.floor.red-wood-panelling-0'
STONE_FLOOR = 'authored.floor.damp-dressed-stone-0'

site = Site(*SIZE, rim=False)
site.fill(0, 0, SIZE[0] - 1, SIZE[1] - 1, 0, 'stone')
site.floor(0, 0, SIZE[0] - 1, SIZE[1] - 1, PAVING)

# Row A (y 3..6) --------------------------------------------------------------------
lined_house(site, 2, 3, 5, 6, 0, look='ochre_plaster', door=(3, 3, SOUTH), roof=None, region='A1')          # A1
with site.building('A1'):
    site.roof(2, 3, 5, 6, 2, material='earth', form='gable', ridge_axis='x', covering='clay')
lined_house(site, 10, 3, 13, 6, 0, look='ochre_plaster', door=(11, 3, SOUTH), roof=None, region='A2',        # A2
            windows={(13, 3, SOUTH): None, (13, 5, EAST): None, (10, 5, WEST): None})
with site.building('A2'):
    site.roof(10, 3, 13, 6, 2, material='earth', form='hip', ridge_axis='x', covering='clay')
lined_house(site, 18, 3, 21, 6, 0, look='lemon_plaster', door=(19, 3, SOUTH), region='A3')                  # A3
lined_house(site, 26, 3, 29, 6, 0, look='ochre_plaster', door=(27, 3, SOUTH), roof=None, region='A4',        # A4
            upper={'spiral': (27, 4, EAST), 'windows': {(26, 5, WEST): None}})
with site.building('A4'):
    site.roof(26, 3, 29, 6, 4, material='vegetation', form='gable', ridge_axis='y', covering='thatch')   # over the timber storey

# Row B (y 13..16) ------------------------------------------------------------------
lined_house(site, 2, 13, 5, 16, 0, look='lemon_plaster', door=(3, 13, SOUTH), roof=None, region='B1',       # B1
            upper={'spiral': (3, 14, EAST), 'look': 'lemon_plaster'})
with site.building('B1'):
    site.roof(2, 13, 5, 16, 4, material='earth', form='gable', ridge_axis='x', covering='clay')
plain_room(site, 10, 13, 13, 16, 0, material='stone', floor=STONE_FLOOR, door=(11, 13, SOUTH),               # B2
           windows={(13, 15, EAST): 'environment.window.fantasy_d7'}, region='B2')
with site.building('B2'):
    site.roof(10, 13, 13, 16, 2, material='stone', form='gable', ridge_axis='x', covering='slate')
plain_room(site, 18, 13, 21, 16, 0, material='wood', floor=WOOD_FLOOR, door=(19, 13, SOUTH),                 # B3
           windows={(21, 15, EAST): 'environment.window.fantasy_g8'}, region='B3')
with site.building('B3'):
    site.roof(18, 13, 21, 16, 2, material='wood', form='gable', ridge_axis='y', covering='plank')
for x in range(26, 30):                                                                                      # B4
    site.wall(x, 13, 0, SOUTH, kit=F8, outside='ochre_plaster', inside='ochre_plaster', base='gray-stone')
for y in range(13, 17):
    site.wall(26, y, 0, WEST, kit=F8, outside='ochre_plaster', inside='ochre_plaster', base='gray-stone')

# Joined buildings: two stone rooms left open where they meet, under one slate hip ---------------------------------
# L (behind the gap between B3 and B4): a 4 x 2 arm, x 22..25 y 18..19, with a 2 x 2 arm on its west end.
with site.building('L'):
    with site.storey('L.ground'):
        site.floor(22, 18, 25, 19, STONE_FLOOR)
        site.floor(22, 20, 23, 21, STONE_FLOOR)
        site.room(22, 18, 25, 19, 0, material='stone', doors={(24, 18, SOUTH): None},
                  open_sides=((22, 19, NORTH), (23, 19, NORTH)), region='L.ground.room')
        site.room(22, 20, 23, 21, 0, material='stone', open_sides=((22, 20, SOUTH), (23, 20, SOUTH)), region='L.ground.room')
    site.roof(22, 18, 25, 19, 2, material='stone', form='hip', ridge_axis='x', covering='slate', also=((22, 20, 23, 21),))
# T (east of the middle lane): a 2 x 6 bar, x 34..35 y 7..12, with a 4 x 2 stem joined at its middle.
with site.building('T'):
    with site.storey('T.ground'):
        site.floor(34, 7, 35, 12, STONE_FLOOR)
        site.floor(30, 9, 33, 10, STONE_FLOOR)
        site.room(34, 7, 35, 12, 0, material='stone', open_sides=((34, 9, WEST), (34, 10, WEST)), region='T.ground.room')
        site.room(30, 9, 33, 10, 0, material='stone', doors={(30, 10, WEST): None},
                  open_sides=((33, 9, EAST), (33, 10, EAST)), region='T.ground.room')
    site.roof(34, 7, 35, 12, 2, material='stone', form='hip', ridge_axis='y', covering='slate', also=((30, 9, 33, 10),))

# Row C (y 18..21): pending art, one case per house, drawn by the client once the Factory's pieces exist -----------
# C4's hatch has no way up: the lab has no ladder, and a pitched roof is not standable.
plain_room(site, 1, 18, 4, 21, 0, material='stone', floor=STONE_FLOOR, door=(2, 18, SOUTH), region='C1')   # C1
with site.building('C1'):
    site.roof(1, 18, 4, 21, 2, material='earth', form='gable', ridge_axis='x', covering='clay',
              features=(('chimney', 4, 19, EAST),))                   # on the east gable end, toward its wall
plain_room(site, 6, 18, 9, 21, 0, material='stone', floor=STONE_FLOOR, door=(8, 18, SOUTH), region='C2')    # C2
with site.building('C2'):
    site.roof(6, 18, 9, 21, 2, material='stone', form='hip', ridge_axis='x', covering='slate',
              features=(('dormer', 7, 18, SOUTH),))                   # on the south eave, facing out of it
lined_house(site, 11, 18, 14, 21, 0, look='ochre_plaster', door=(13, 18, SOUTH), roof=None, region='C3')     # C3
with site.building('C3'):
    site.roof(11, 18, 14, 21, 2, material='earth', form='gable', ridge_axis='x', covering='clay', gable_finish='lining')
plain_room(site, 16, 18, 19, 21, 0, material='wood', floor=WOOD_FLOOR, door=(17, 18, SOUTH), region='C4')    # C4
with site.building('C4'):
    site.roof(16, 18, 19, 21, 2, material='earth', form='gable', ridge_axis='x', covering='clay',
              openings=((17, 19),))                                   # an inner row, off the eaves and gable ends

# Row D (y 24..31): the Factory's odd-width join fixture, a 10-cell block with a wing north of it --------------------
# Two stone rooms left open where they meet, under one hip; the ridge runs along the block.
with site.building('D1'):                                                                                    # D1: L
    with site.storey('D1.ground'):
        site.floor(1, 24, 10, 26, STONE_FLOOR)
        site.floor(1, 27, 3, 30, STONE_FLOOR)             # block 10 x 3, wing 3 wide x 4 long at its west end
        site.room(1, 24, 10, 26, 0, material='stone', doors={(5, 24, SOUTH): None},
                  open_sides=tuple((x, 26, NORTH) for x in range(1, 4)), region='D1.ground.room')
        site.room(1, 27, 3, 30, 0, material='stone', open_sides=tuple((x, 27, SOUTH) for x in range(1, 4)),
                  region='D1.ground.room')
    site.roof(1, 24, 10, 26, 2, material='stone', form='hip', ridge_axis='x', covering='slate', also=((1, 27, 3, 30),))
with site.building('D2'):                                                                                    # D2: end join
    with site.storey('D2.ground'):
        site.floor(13, 24, 22, 28, STONE_FLOOR)
        site.floor(20, 29, 22, 31, STONE_FLOOR)           # block 10 x 5, wing 3 wide x 3 long at its east end
        site.room(13, 24, 22, 28, 0, material='stone', doors={(17, 24, SOUTH): None},
                  open_sides=tuple((x, 28, NORTH) for x in range(20, 23)), region='D2.ground.room')
        site.room(20, 29, 22, 31, 0, material='stone', open_sides=tuple((x, 29, SOUTH) for x in range(20, 23)),
                  region='D2.ground.room')
    site.roof(13, 24, 22, 28, 2, material='earth', form='hip', ridge_axis='x', covering='clay', also=((20, 29, 22, 31),))
with site.building('D3'):                                                                                    # D3: T
    with site.storey('D3.ground'):
        site.floor(25, 24, 34, 26, STONE_FLOOR)
        site.floor(27, 27, 31, 30, STONE_FLOOR)           # block 10 x 3, wing 5 wide x 4 long centred on it
        site.room(25, 24, 34, 26, 0, material='stone', doors={(29, 24, SOUTH): None},
                  open_sides=tuple((x, 26, NORTH) for x in range(27, 32)), region='D3.ground.room')
        site.room(27, 27, 31, 30, 0, material='stone', open_sides=tuple((x, 27, SOUTH) for x in range(27, 32)),
                  region='D3.ground.room')
    site.roof(25, 24, 34, 26, 2, material='wood', form='hip', ridge_axis='x', covering='plank', also=((27, 27, 31, 30),))

# Viewers: one start, then a Surveyor at every probe point ------------------------------
site.spawn('survey', 17, 10, 0)
site.spawn('statue', 34, 20, 0)
PLOTS = {'A1': (2, 3), 'A2': (10, 3), 'A3': (18, 3), 'A4': (26, 3), 'B1': (2, 13), 'B2': (10, 13), 'B3': (18, 13), 'B4': (26, 13)}
probes = [(17, 10, 0)]
for name, (x0, y0) in PLOTS.items():
    probes += [(x0 + 1, y0 - 1, 0),      # in front of the door (south side)
               (x0 + 3, y0 + 3, 0),      # inside, clear of the spiral stairs
               (x0 + 4, y0 + 1, 0),      # outside the east wall
               (x0 - 1, y0 + 3, 0),      # outside the west wall, toward the back
               (x0 + 2, y0 + 4, 0)]      # behind the north wall
probes += [(26, 4, 2), (2, 16, 2), (20, 5, 2)]   # upper storeys (A4, B1) and the A3 roof terrace
probes += [(24, 17, 0), (23, 19, 0), (22, 21, 0), (25, 21, 0),   # L: door, inner corner, west arm, outside its crook
           (29, 10, 0), (31, 9, 0), (35, 11, 0), (33, 11, 0)]    # T: door, stem, bar, outside its crook
probes += [(2, 17, 0), (3, 20, 0), (5, 20, 0),       # C1: door, inside, outside the chimney's gable end
           (8, 17, 0), (7, 20, 0), (10, 20, 0),      # C2: door, inside, outside its east wall
           (13, 17, 0), (12, 20, 0), (15, 20, 0),    # C3: door, inside, outside its east gable
           (17, 17, 0), (17, 19, 0), (20, 20, 0)]    # C4: door, under the hatch, outside its east gable
probes += [(5, 23, 0), (8, 25, 0), (2, 29, 0), (5, 28, 0),       # D1: door, block, wing, outside its crook
           (17, 23, 0), (15, 26, 0), (21, 30, 0), (18, 30, 0),   # D2: door, block, wing, outside its crook
           (29, 23, 0), (33, 25, 0), (29, 29, 0), (25, 28, 0)]   # D3: door, block, wing, outside a crook
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', probes)
FOCUS = {name: (x0 + 2, y0 + 2) for name, (x0, y0) in PLOTS.items()} | {'L': (23, 19), 'T': (33, 10)} \
    | {'C1': (3, 20), 'C2': (8, 20), 'C3': (13, 20), 'C4': (18, 20)} | {'D1': (5, 27), 'D2': (18, 27), 'D3': (29, 27)}
SHOTS = [{'name': name, 'focus': [x, y, 0], 'level': level, 'style': style, 'zoom': 7,
          'quarters': [0, 1, 2, 3], 'clean': True}
         for name, (x, y) in FOCUS.items() for level, style in ((0, 'invisible'), (4, 'opaque'))]


def build(grid):
    return site.build(grid)
