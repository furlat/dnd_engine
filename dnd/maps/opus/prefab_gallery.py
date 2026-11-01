"""Prefab gallery: one plot per combination the client draws with real art.

Built only from qualified recipes (client wall_appearances, door_assemblies,
bank/cliff/fence kits). Every capture of it must report 0 missed sources and 0
unresolved selections, so it doubles as a regression scene for the client.
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site

TITLE = 'Prefab gallery'
SIZE = (40, 31)

PLASTER = 'environment.wall.fantasy_f8'
MARBLE = 'environment.wall.fantasy_f1'
SELF_DOOR = ('environment.door.indoor_door_shabby_plain', 'unbarred')   # draws itself on any wall
WOOD_FLOOR = 'authored.floor.red-wood-panelling-0'
ROOF_TILE = 'authored.newfloor.clean-white-tile-0'

site = Site(*SIZE)
site.fill(0, 0, 39, 30, 0, 'earth')


def parapet(x0: int, y0: int, x1: int, y1: int, z: int, look: str = 'picket') -> None:
    for x in range(x0, x1 + 1):
        site.fence(x, y0, z, SOUTH, look)
        site.fence(x, y1, z, NORTH, look)
    for y in range(y0, y1 + 1):
        site.fence(x0, y, z, WEST, look)
        site.fence(x1, y, z, EAST, look)


# P1 stone room: directional stone walls (real corners), directional door, Fantasy windows.
site.floor(1, 1, 6, 5, 'authored.floor.damp-dressed-stone-0')
site.room(1, 1, 6, 5, 0, material='stone', doors={(3, 1, SOUTH): None},
          windows={(6, 3, EAST): 'environment.window.fantasy_d7', (1, 3, WEST): 'environment.window.fantasy_a4'})

# P2 wood room: directional wood walls, wood windows.
site.floor(9, 1, 14, 5, WOOD_FLOOR)
site.room(9, 1, 14, 5, 0, material='wood', doors={(11, 1, SOUTH): None},
          windows={(14, 3, EAST): 'environment.window.fantasy_g8', (9, 3, WEST): 'environment.window.fantasy_c4'})

# P3 ochre plaster house on the f8 kit: lined straights, ends and corners, standalone
# windows, a self-drawn door, a tiled roof terrace behind a picket parapet.
site.floor(17, 1, 23, 6, WOOD_FLOOR)
site.room(17, 1, 23, 6, 0, kit=PLASTER, outside='ochre_plaster', inside='ochre_plaster',
          doors={(20, 1, SOUTH): SELF_DOOR},
          windows={(18, 1, SOUTH): None, (22, 1, SOUTH): None, (23, 4, EAST): None, (17, 4, WEST): None})
site.deck(17, 1, 23, 6, 2, ROOF_TILE)
parapet(17, 1, 23, 6, 2)

# P4 gray marble hall on the f1 kit with a plain f1 dividing wall and a joined interior door.
site.floor(26, 1, 31, 7, 'authored.floor.gray-marble-0')
site.floor(32, 1, 37, 7, 'authored.floor.red-black-checker-0')
site.room(26, 1, 37, 7, 0, kit=MARBLE, outside='gray_marble', inside='gray_marble',
          doors={(28, 1, SOUTH): ('environment.door.fantasy_a1', None)})
for y in range(1, 8):
    if y == 4:
        site.door(31, y, 0, EAST, 'environment.door.indoor_door_shabby')
    else:
        site.wall(31, y, 0, EAST, kit=MARBLE)

# P5 earth bank shapes on a raised platform (H2): straights, outer corners, an inner
# corner (notch), a trench and a three-sided pit (channel), a four-sided pit, a rounded end.
site.fill(2, 10, 8, 15, 2, 'earth', face='bank')
site.cut(7, 14, 8, 15)                         # the notch: inner corner at (7, 14)
site.fill(7, 14, 8, 15, 0, 'earth')
site.fill(5, 10, 5, 13, 0, 'earth')            # the channel: trench, then a pit_three at its head
site.fill(3, 14, 3, 14, 0, 'earth')            # a four-sided pit
site.fill(10, 10, 11, 15, 2, 'earth', face='bank')   # a 2-wide strip: rounded ends

# P6 cliff columns at 1, 3 and 4 steps, and an H1 bank run that joins an H1 cliff run.
for index, height in enumerate((1, 3, 4)):
    site.fill(17 + index * 4, 11, 18 + index * 4, 12, height, 'stone')
site.fill(16, 15, 21, 17, 1, 'earth', face='bank')
site.fill(22, 15, 27, 17, 1, 'earth', face='cliff')

# P7 fence pen: rail outside with a gate gap, a picket divider making two tees.
for x in range(30, 38):
    if x != 33:
        site.fence(x, 10, 0, SOUTH)
    site.fence(x, 16, 0, NORTH)
for y in range(10, 17):
    site.fence(30, y, 0, WEST)
    site.fence(37, y, 0, EAST)
for y in range(11, 17):
    site.fence(33, y, 0, EAST, 'picket')
site.prop('hay_bale', 31, 14, 0)
site.prop('feed_trough', 35, 13, 0)

# P8 two-storey house: ochre plaster ground floor, timber upper storey, interior stair, roof terrace.
site.floor(2, 21, 8, 27, WOOD_FLOOR)
site.room(2, 21, 8, 27, 0, kit=PLASTER, outside='ochre_plaster', inside='ochre_plaster',
          doors={(4, 21, SOUTH): SELF_DOOR}, windows={(7, 21, SOUTH): None, (2, 24, WEST): None, (8, 24, EAST): None})
site.timber_stairs(7, 26, 0, WEST)            # ground (y 23) up to the upper floor (y 27)
site.deck(2, 21, 8, 27, 2, WOOD_FLOOR, holes=tuple((x, y) for x in (6, 7) for y in (24, 25, 26)))
site.room(2, 21, 8, 27, 2, material='wood',                       # timber upper storey (exterior looks over
          # open air are not disclosed yet: see the backend handoff)
          windows={(3, 21, SOUTH): None, (5, 21, SOUTH): None, (2, 25, WEST): None, (8, 22, EAST): None})
site.deck(2, 21, 8, 27, 4, ROOF_TILE)
parapet(2, 21, 8, 27, 4)

# P9 wall material transitions: straight runs A A B of plain fantasy walls.
for y, (a, b) in ((22, ('d1', 'f1')), (24, ('d1', 'd8')), (26, ('d8', 'g1'))):
    for x, kind in ((12, a), (13, a), (14, b)):
        site.wall(x, y, 0, SOUTH, kit=f'environment.wall.fantasy_{kind}')

# P10 damp dressed stone: an isolated lined cell (the only lining with isolated art) and
# a run of three.
site.wall(18, 22, 0, SOUTH, kit=PLASTER, outside='damp_dressed_stone', inside='damp_dressed_stone')
for x in range(17, 20):
    site.wall(x, 25, 0, SOUTH, kit=PLASTER, outside='damp_dressed_stone', inside='damp_dressed_stone')

# P11 a wood room with rugs: covering edge kits on a 3x3 patch and a runner.
site.floor(24, 21, 30, 27, WOOD_FLOOR)
site.floor(26, 23, 28, 25, WOOD_FLOOR + '+authored.covering.red_lush')
site.floor(25, 26, 29, 26, WOOD_FLOOR + '+authored.covering.red_runner')
site.room(24, 21, 30, 27, 0, material='wood', doors={(27, 21, SOUTH): None},
          windows={(30, 24, EAST): 'environment.window.fantasy_g8'})
site.prop('table', 27, 24, 0)

# Names -----------------------------------------------------------------------
site.spawn('survey', 20, 8, 0)
site.spawn('statue', 35, 20, 0)
for name, point in (('stone room', (3, 3, 0)), ('wood room', (11, 3, 0)), ('plaster house', (20, 3, 0)),
                    ('marble hall west', (29, 4, 0)), ('marble hall east', (34, 4, 0)), ('two-storey upper', (4, 26, 2)),
                    ('rug room', (25, 24, 0))):
    site.place(name, *point)
site.place('plaster roof', 20, 3, 2, flight=True)
site.place('platform', 6, 11, 2, flight=True)

DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', [(20, 8, 0), (8, 8, 0), (34, 8, 0), (15, 19, 0), (29, 18, 0), (10, 29, 0),
                                  (22, 29, 0), (36, 28, 0), (3, 3, 0), (11, 3, 0), (20, 3, 0), (29, 4, 0),
                                  (34, 4, 0), (4, 26, 2), (25, 24, 0), (1, 9, 0),
                                  (2, 12, 2), (8, 12, 2), (4, 15, 2), (11, 12, 2), (6, 10, 2)])
SHOTS = [
    {'name': 'row1', 'focus': [19, 4, 0], 'level': 4, 'zoom': 22, 'quarters': [0, 2]},
    {'name': 'banks', 'focus': [6, 13, 0], 'level': 2, 'zoom': 10, 'quarters': [0, 1, 2, 3]},
    {'name': 'cliffs', 'focus': [22, 14, 0], 'level': 4, 'zoom': 11, 'quarters': [0, 2]},
    {'name': 'row3', 'focus': [16, 25, 0], 'level': 4, 'zoom': 18, 'quarters': [0, 2]},
    {'name': 'marble', 'focus': [31, 4, 0], 'level': 2, 'zoom': 9, 'quarters': [0, 2]},
    {'name': 'fence', 'focus': [33, 13, 0], 'level': 2, 'zoom': 8, 'quarters': [0]},
]


def build(grid):
    return site.build(grid)
