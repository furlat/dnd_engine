"""Finite walls lab: the 26 schema-29 finite wall shapes, placed through the backend helpers.

Every shape stands on flat paving with Surveyors on both sides, so each capture shows an actor in
front of and behind it in every camera quarter:
  A (y 3)   dressed stone: intact, broken a/b/c, half, half broken, full-to-half, facing east
  B (y 7)   redwood: the same seven roles, facing north
  C (y 11)  diagonals: stone rising/falling (east), redwood rising (north) and falling (south)
  D (y 15)  curves as two-cell joints: tower intact (east) and broken (west), arena intact (east)
            and broken (north) on their default H3 tier
  E         a broken stone run and a full-to-half redwood run (place_workshop_wall_run)
  F         a stone window bay and a redwood door bay (place_workshop_opening_bay)
A cold authored world cannot hold destroyed or cut walls (both are dynamic events): break or cut a
wall in play to see its remains or removed_cells; the client's tests cover both states.
"""
from dnd.content.items.static_architecture import place_shaped_wall, place_workshop_opening_bay, place_workshop_wall_run
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Made, Site, _turn

TITLE = 'Finite walls lab'
SIZE = (36, 22)
PAVING = 'authored.newfloor.gray-painted-stone-0'
ROLES = ('intact_control', 'broken_a', 'broken_b', 'broken_c', 'half', 'half_broken', 'full_to_half')

site = Site(*SIZE, rim=False)
site.fill(0, 0, 35, 21, 0, 'stone')
site.floor(0, 0, 35, 21, PAVING)
probes: list[tuple[int, int, int]] = [(17, 19, 0)]
SHOTS: list[dict] = []


def shaped(item_id: str, x: int, y: int, orientation=EAST) -> None:
    label = f'finite_{item_id.removeprefix("environment.wall.")}_{x}_{y}'
    def make():
        return Made(((label, place_shaped_wall(item_id, (x, y, 0), orientation=orientation).uuid),))
    site._piece(label, make)


def shot(name: str, x: int, y: int) -> None:
    SHOTS.extend({'name': f'{name}_{style}', 'focus': [x, y, 0], 'level': level, 'style': style, 'zoom': 7,
                  'quarters': [0, 1, 2, 3], 'clean': True} for level, style in ((0, 'invisible'), (4, 'opaque')))


# A, B: straights. A straight sits on its orientation's edge of the anchor cell:
# viewers stand in the anchor cell and in the neighbour beyond that edge.
for index, role in enumerate(ROLES):
    x = 2 + 2 * index
    shaped(f'environment.wall.dressed_stone_{role}', x, 3, EAST)
    probes += [(x, 3, 0), (x + 1, 3, 0)]
    shaped(f'environment.wall.redwood_{role}', x, 7, NORTH)
    probes += [(x, 7, 0), (x, 8, 0)]
shot('stone_straights', 8, 3)
shot('redwood_straights', 8, 7)

# C: diagonals (their anchor cell is not walkable): viewers on both sides.
for x, item_id, orientation in ((3, 'dressed_stone_diagonal_rising', EAST), (6, 'dressed_stone_diagonal_falling', EAST),
                                (9, 'redwood_diagonal_rising', NORTH), (12, 'redwood_diagonal_falling', SOUTH)):
    shaped(f'environment.wall.{item_id}', x, 11, orientation)
    probes += [(x - 1, 11, 0), (x + 1, 11, 0), (x, 12, 0), (x, 10, 0)]
shot('diagonals', 7, 11)

# D: curves. Two adjacent cells of one curve use consecutive local-Y anchors,
# turned together with the orientation.
for x, family, suffix, orientation in ((3, 'tower', '', EAST), (7, 'tower', '_broken', WEST),
                                       (11, 'arena', '', EAST), (15, 'arena', '_broken', NORTH)):
    for cell in (0, 1):
        dx, dy = _turn((0, cell), orientation)
        shaped(f'environment.wall.{family}_curve_{cell + 1}{suffix}', x + dx, 15 + dy, orientation)
    probes += [(x - 1, 15, 0), (x + 1, 15, 0)]
probes += [(11, 15, 0), (15, 15, 0)]   # under the raised arena tier (its base is H3)
shot('curves', 9, 15)

# E: runs of three independent owners.
def run(x: int, y: int, family: str, design: str, orientation) -> None:
    label = f'run_{family}_{design}_{x}_{y}'
    def make():
        return Made(((label, place_workshop_wall_run((x, y, 0), family=family, design=design,
                                                     orientation=orientation)[0].uuid),))
    site._piece(label, make)


run(21, 4, 'dressed_stone', 'broken', EAST)
run(26, 4, 'redwood', 'full_to_half', NORTH)
probes += [(21, 4, 0), (22, 4, 0), (26, 4, 0), (26, 5, 0)]
shot('runs', 23, 4)

# F: opening bays (finite flanks with the existing window and door).
def bay(x: int, y: int, design: str, orientation) -> None:
    label = f'bay_{design}_{x}_{y}'
    def make():
        return Made(((label, place_workshop_opening_bay((x, y, 0), design=design, orientation=orientation)[0].uuid),))
    site._piece(label, make)


bay(21, 10, 'stone_window', EAST)
bay(26, 10, 'redwood_door', NORTH)
probes += [(21, 10, 0), (22, 10, 0), (26, 10, 0), (26, 11, 0)]
shot('bays', 23, 10)

# Viewers: one start, then a Surveyor at every probe point.
site.spawn('survey', 17, 19, 0)
site.spawn('statue', 34, 20, 0)
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', list(dict.fromkeys(probes)))


def build(grid):
    return site.build(grid)
