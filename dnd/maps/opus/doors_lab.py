"""Doors lab: the six Asset Factory Desert doors in every rest, for checking swing, rests and order.

Free-standing doors on open sand, two cells apart, so each leaf is seen against the floor:
  row N (y 5, boundary NORTH)  A1, C7, C9 hinges: closed, open inward, open outward
  row E (y 10, boundary EAST)  the same nine, facing east
  row L (y 15, boundary NORTH) C1, C3, C5 lifts: closed, open
Outward opens toward the boundary_direction neighbour (north of row N, east of row E); inward
opens into the door's own cell.

Remembered rests (a door the viewer has seen and then lost sight of): play the map without
--preview, move the Surveyor from its start (24, 16) one cell north into the hide room through
its open door, and close that door. Every lab door is then out of sight and draws its remembered
frame-plus-leaf rest; walking back out shows the live assemblies again.
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site

TITLE = 'Doors lab'
SIZE = (30, 22)
HINGES = ('environment.door.desert_a1', 'environment.door.desert_c7', 'environment.door.desert_c9')
LIFTS = ('environment.door.desert_c1', 'environment.door.desert_c3', 'environment.door.desert_c5')
RESTS = ((False, 'outward'), (True, 'inward'), (True, 'outward'))   # closed, open inward, open outward

site = Site(*SIZE, rim=False)
site.fill(0, 0, SIZE[0] - 1, SIZE[1] - 1, 0, 'sand')

for family, item in enumerate(HINGES):
    for rest, (opened, swing) in enumerate(RESTS):
        site.door(3 + 8 * family + 2 * rest, 5, 0, NORTH, item, open=opened, swing=swing)    # row N
        site.door(2 + 9 * family + 3 * rest, 10, 0, EAST, item, open=opened, swing=swing)    # row E
for family, item in enumerate(LIFTS):
    for rest, opened in enumerate((False, True)):
        site.door(3 + 6 * family + 2 * rest, 15, 0, NORTH, item, open=opened)              # row L

# Hide room (24..25, 17..18): plain stone walls, an open plain door on its south side.
for x, y, side in ((24, 18, NORTH), (25, 18, NORTH), (25, 17, SOUTH),
                   (24, 17, WEST), (24, 18, WEST), (25, 17, EAST), (25, 18, EAST)):
    site.wall(x, y, 0, side)
site.door(24, 17, 0, SOUTH, open=True)

site.spawn('survey', 24, 16, 0)
site.spawn('statue', 1, 20, 0)
DEPLOYMENT = site.deployment()
# Map previews: viewers that keep every door in sight (the seat sees what all of them see).
PREVIEW = site.preview('survey', [(24, 16, 0), (13, 3, 0), (13, 7, 0), (14, 12, 0), (10, 13, 0), (9, 17, 0)])
SHOTS = [{'name': name, 'focus': focus, 'level': 4, 'style': 'opaque', 'zoom': zoom, 'quarters': [0, 1, 2, 3], 'clean': True}
         for name, focus, zoom in (('hinges-north', [13, 5, 0], 12), ('hinges-east', [14, 10, 0], 14),
                                   ('lifts', [9, 15, 0], 10), ('hide-room', [24, 17, 0], 6))]


def build(grid):
    return site.build(grid)
