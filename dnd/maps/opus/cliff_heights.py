"""Cliff and bank heights: one isolated rock of each cliff height (1-4 steps) and earth banks of 1 and 2."""
from dnd.maps.opus.kit import Site

TITLE = 'Cliff heights'
SIZE = (20, 12)
site = Site(*SIZE)
site.fill(0, 0, 19, 11, 0, 'earth')
for index, height in enumerate((1, 2, 3, 4)):
    site.fill(2 + index * 4, 2, 3 + index * 4, 3, height, 'stone')
site.fill(2, 7, 4, 9, 1, 'earth', face='bank')
site.fill(8, 7, 10, 9, 2, 'earth', face='bank')
site.spawn('survey', 1, 6, 0)
site.spawn('statue', 18, 10, 0)
DEPLOYMENT = site.deployment()
PREVIEW = {'survey': [(1, 6, 0), (18, 1, 0), (1, 11, 0), (18, 6, 0)]}
SHOTS = [{'name': 'cliffs', 'focus': [10, 6, 0], 'level': 4, 'zoom': 16, 'quarters': [0, 1]}]


def build(grid):
    return site.build(grid)
