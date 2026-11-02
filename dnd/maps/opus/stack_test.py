"""Experiment: can stacked cliff faces draw a drop taller than the 4-step art?

Three 8-step stone towers on earth, left to right (west to east), each faced on all sides one way:
one 8-step face; two 4-step faces; a 4-step face over two 2-step faces.
"""
from dnd.content.items.environment_item_builders import build_cliff_face
from dnd.maps.opus.kit import DELTA, Made, Site

TITLE = 'Stacked cliffs'
SIZE = (20, 12)

site = Site(*SIZE)
site.fill(0, 0, 19, 11, 0, 'earth')

TOWERS = ((2, ((0, 8),)), (8, ((4, 4), (0, 4))), (14, ((4, 4), (2, 2), (0, 2))))
for x0, bands in TOWERS:
    cells = {(x, y) for x in range(x0, x0 + 4) for y in range(4, 8)}
    site.fill(x0, 4, x0 + 3, 7, 8, 'stone')
    for x, y in sorted(cells):
        for side, (dx, dy) in DELTA.items():
            if (x + dx, y + dy) in cells:
                continue
            site.quiet_edge(x, y, side)
            for base, height in bands:
                label = f'stack_{x}_{y}_{side.name}_{base}'
                def make(x=x, y=y, side=side, base=base, height=height, label=label):
                    face = build_cliff_face(height_steps=height)
                    face.place_on_grid((x, y, 8), boundary_direction=side, base_height_steps=base)
                    return Made(((label, face.uuid),))
                site._piece(label, make)

site.spawn('survey', 10, 1, 0)
site.spawn('statue', 18, 10, 0)
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', [(10, 1, 0), (10, 10, 0), (0, 6, 0), (19, 6, 0), (6, 6, 0), (13, 6, 0)])
SHOTS = [{'name': 'towers', 'focus': [10, 6, 4], 'level': 8, 'zoom': 14, 'quarters': [0, 1, 2, 3]}]


def build(grid):
    return site.build(grid)
