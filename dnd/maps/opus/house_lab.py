"""House lab: isolated houses, built bottom-up, for checking draw order and wall composition.

Each plot is one case on flat paving, with viewers (Surveyors) placed inside, outside, in the
doorway and behind corners, so actor-against-wall order shows in every capture:
  A1 one floor, plaster, door only        A2 one floor, plaster, door and windows
  A3 one floor with a roof terrace         A4 two floors: plaster below, timber above, spiral stair
  B1 two floors, both plaster (needs the backend's wall faces above open air)
  B2 plain stone room                      B3 plain wood room          B4 a lone plaster corner
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site
from dnd.maps.opus.prefabs import F8, lined_house

TITLE = 'House lab'
SIZE = (36, 22)
PAVING = 'authored.newfloor.gray-painted-stone-0'
WOOD_FLOOR = 'authored.floor.red-wood-panelling-0'

site = Site(*SIZE, rim=False)
site.fill(0, 0, 35, 21, 0, 'stone')
site.floor(0, 0, 35, 21, PAVING)

# Row A (y 3..6) --------------------------------------------------------------------
lined_house(site, 2, 3, 5, 6, 0, look='ochre_plaster', door=(3, 3, SOUTH), roof=None)                       # A1
lined_house(site, 10, 3, 13, 6, 0, look='ochre_plaster', door=(11, 3, SOUTH), roof=None,                     # A2
            windows={(13, 3, SOUTH): None, (13, 5, EAST): None, (10, 5, WEST): None})
lined_house(site, 18, 3, 21, 6, 0, look='lemon_plaster', door=(19, 3, SOUTH))                               # A3
lined_house(site, 26, 3, 29, 6, 0, look='ochre_plaster', door=(27, 3, SOUTH), roof=None,                     # A4
            upper={'spiral': (27, 4, EAST), 'windows': {(26, 5, WEST): None}})

# Row B (y 13..16) ------------------------------------------------------------------
lined_house(site, 2, 13, 5, 16, 0, look='lemon_plaster', door=(3, 13, SOUTH), roof=None,                     # B1
            upper={'spiral': (3, 14, EAST), 'look': 'lemon_plaster'})
site.floor(10, 13, 13, 16, 'authored.floor.damp-dressed-stone-0')                                            # B2
site.room(10, 13, 13, 16, 0, material='stone', doors={(11, 13, SOUTH): None},
          windows={(13, 15, EAST): 'environment.window.fantasy_d7'})
site.floor(18, 13, 21, 16, WOOD_FLOOR)                                                                       # B3
site.room(18, 13, 21, 16, 0, material='wood', doors={(19, 13, SOUTH): None},
          windows={(21, 15, EAST): 'environment.window.fantasy_g8'})
for x in range(26, 30):                                                                                      # B4
    site.wall(x, 13, 0, SOUTH, kit=F8, outside='ochre_plaster', inside='ochre_plaster', base='gray-stone')
for y in range(13, 17):
    site.wall(26, y, 0, WEST, kit=F8, outside='ochre_plaster', inside='ochre_plaster', base='gray-stone')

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
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', probes)
SHOTS = [{'name': name, 'focus': [x0 + 2, y0 + 2, 0], 'level': level, 'style': style, 'zoom': 7,
          'quarters': [0, 1, 2, 3], 'clean': True}
         for name, (x0, y0) in PLOTS.items() for level, style in ((0, 'invisible'), (4, 'opaque'))]


def build(grid):
    return site.build(grid)
