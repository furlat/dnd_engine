"""Plumbing smoke test: a flat yard with one raised platform."""
from dnd.types.materials import Material, SurfaceAppearance, TileSurface
from dnd.types.world import LightLevel

TITLE = 'Live map smoke test'
SIZE = (12, 12)
DEPLOYMENT = {'survey': [(2, 2, 0)], 'statue': [(8, 4, 0)]}


def build(grid):
    ground = TileSurface(base_material=Material.EARTH, appearance=SurfaceAppearance(appearance_key='fantasy.ground.a1'))
    for x in range(12):
        for y in range(12):
            raised = 7 <= x <= 9 and 7 <= y <= 9
            grid.set_tile(x, y, 2 if raised else 0, fire_event=False, default_light=LightLevel.BRIGHT_LIGHT, surface=ground)
    return {'yard': (2, 2, 0), 'platform': (8, 8, 2)}, {}, ()
