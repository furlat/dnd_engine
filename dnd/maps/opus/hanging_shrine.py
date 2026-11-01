"""The Hanging Shrine: a dry gorge between a banked village terrace and a rock
ledge climbing to a shrine plateau and its watchtower.

Heights (5 ft steps): gorge 0, village and ledge 2, house upper floor and
plateau 4, tower upper room 6, tower roof 8.
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site

TITLE = 'The Hanging Shrine'
SIZE = (32, 26)

site = Site(*SIZE)


def gorge(y: int) -> tuple[int, int]:
    """West and east gorge columns (inclusive) of row y: wide at the mouths, 4 cells at the bridge."""
    for top, span in ((3, (13, 18)), (7, (13, 17)), (11, (13, 16)), (15, (12, 16)), (20, (12, 17))):
        if y <= top:
            return span
    return (11, 17)


# Ground ----------------------------------------------------------------
for y in range(SIZE[1]):
    west, east = gorge(y)
    site.fill(0, y, west - 1, y, 2, 'earth', face='bank')
    site.fill(west, y, east, y, 0, 'earth')
    site.fill(east + 1, y, SIZE[0] - 1, y, 2, 'earth', face='cliff')
site.fill(22, 13, 31, 25, 4, 'stone', face='cliff')

# Rock: a 3-step pillar standing in the gorge, a 1-step outcrop on the village terrace.
site.fill(14, 15, 15, 16, 3, 'stone')
site.fill(1, 1, 2, 2, 3, 'stone')

# A terrain stair out of the gorge onto the ledge (progressive tiles, 2 lanes).
site.terrain_stairs(16, 18, EAST, 0, 2, width=2, floor='stone')

# West village: two-storey house with a balcony over the porch ------------
site.floor(3, 15, 8, 20, 'wood')
site.room(3, 15, 8, 20, 2, material='stone', doors={(5, 15, SOUTH): None},
          windows={(8, 17, EAST): None, (8, 18, EAST): None, (6, 20, NORTH): None, (3, 18, WEST): None})
site.timber_stairs(4, 16, 2, EAST)                       # run (4..5, 16..18) from y=19 up to the landing at y=15
site.deck(3, 15, 8, 20, 4, 'wood', holes=tuple((x, y) for x in (4, 5) for y in (16, 17, 18)))
site.room(3, 15, 8, 20, 4, material='wood', doors={(8, 17, EAST): None},
          windows={(8, 19, EAST): None, (5, 15, SOUTH): None, (3, 17, WEST): None, (7, 20, NORTH): None})
site.deck(9, 16, 10, 19, 4, 'wood')                      # balcony over the porch
for y in range(16, 20):
    site.fence(10, y, 4, EAST)
for x in (9, 10):
    site.fence(x, 16, 4, SOUTH)
    site.fence(x, 19, 4, NORTH)
site.deck(3, 15, 10, 20, 6, 'wood')                      # roof, Fly only

# Village plaza and the way down into the gorge ----------------------------
site.timber_stairs(13, 6, 0, SOUTH)                      # gorge floor (x 13..15) up to the terrace at x=12
for y in (12, 13, 14):
    site.fence(11, y, 2, EAST)
site.prop('barrel_cluster', 2, 9, 2)
site.prop('crate_stack', 3, 9, 2)
site.prop('hand_pump', 7, 11, 2)
site.prop('wooden_bench', 9, 12, 2, EAST)
site.prop('hay_bale', 1, 3, 2)
site.prop('wheelbarrow', 4, 4, 2)
site.torch(12, 9, 2)

# Bridge over the pinch ---------------------------------------------------
site.bridge(13, 10, 0, EAST, 'timber')
site.torch(17, 12, 2)

# Gorge floor: a smugglers' camp under the village ------------------------
site.prop('cold_fire_pit', 14, 22, 0)
site.prop('crate_stack', 12, 24, 0)
site.prop('large_crate_stack', 13, 24, 0)
site.prop('barrel_cluster', 16, 23, 0)
site.prop('felled_log', 15, 2, 0)
site.prop('sack_bundles', 17, 1, 0)

# Ledge and shrine plateau ------------------------------------------------
site.timber_stairs(25, 12, 2, WEST)                      # ledge (24..25, 10..12) up to the plateau at y=13
site.prop('training_dummy', 20, 4, 2)
site.prop('archery_target', 28, 6, 2)
site.prop('timber_pile', 24, 2, 2)
site.prop('winged_statue', 24, 20, 4)
site.prop('stone_bench', 23, 17, 4, EAST)
site.prop('stone_pedestal', 26, 15, 4)
site.prop('slender_monument', 30, 15, 4)
site.torch(22, 14, 4)

# Watchtower: spiral up to the lookout room, roof for flyers ---------------
site.room(28, 21, 31, 25, 4, material='stone', doors={(28, 23, WEST): None})
site.spiral(29, 22, 4, EAST)
site.deck(28, 21, 31, 25, 6, 'wood', holes=((29, 22), (30, 22), (29, 23), (30, 23)))
site.room(28, 21, 31, 25, 6, material='stone', windows={(28, 22, WEST): 'environment.window.fantasy_d7',
          (28, 24, WEST): 'environment.window.fantasy_d7', (30, 21, SOUTH): 'environment.window.fantasy_d7'})
site.spiral(29, 24, 6, EAST)                             # lookout room up to the roof (lands at 30,23)
roof_hatch = ((29, 24), (30, 24), (29, 25), (30, 25))
site.deck(28, 21, 31, 25, 8, 'stone', holes=roof_hatch)
for x, y, side in ([(x, 21, SOUTH) for x in range(28, 32)] + [(x, 25, NORTH) for x in range(28, 32)]
                   + [(28, y, WEST) for y in range(21, 26)] + [(31, y, EAST) for y in range(21, 26)]):
    if (x, y) not in roof_hatch:
        site.fence(x, y, 8, side)

# Names -------------------------------------------------------------------
site.spawn('survey', 6, 11, 2)
site.spawn('statue', 26, 18, 4)
site.place('gorge camp', 15, 21, 0)
site.place('under the bridge', 14, 10, 0)
site.place('bridge deck', 15, 11, 2)
site.place('house upper floor', 7, 17, 4)
site.place('balcony', 10, 18, 4)
site.place('porch under balcony', 9, 18, 2)
site.place('ledge', 19, 20, 2)
site.place('shrine', 25, 18, 4)
site.place('tower lookout', 30, 24, 6)
site.place('house roof', 6, 18, 6, flight=True)
site.place('tower roof', 31, 22, 8)

DEPLOYMENT = site.deployment()
# Previews: one Surveyor per vantage point; the seat sees what all of them see.
PREVIEW = {'survey': [(6, 11, 2), (15, 11, 2), (14, 21, 0), (17, 4, 0), (7, 18, 4), (10, 17, 4),
                      (25, 18, 4), (31, 22, 8), (19, 20, 2), (24, 6, 2), (2, 22, 2)]}
SHOTS = [
    {'name': 'overview', 'focus': [16, 13, 2], 'level': 8, 'zoom': 30, 'quarters': [0, 1, 2, 3]},
    {'name': 'gorge', 'focus': [14, 13, 0], 'level': 0, 'zoom': 16, 'quarters': [0, 2]},
    {'name': 'village', 'focus': [7, 16, 2], 'level': 4, 'zoom': 14, 'quarters': [0, 2]},
    {'name': 'shrine', 'focus': [26, 19, 4], 'level': 8, 'zoom': 14, 'quarters': [1, 3]},
    {'name': 'pillar', 'focus': [15, 15, 0], 'level': 4, 'zoom': 9, 'quarters': [0, 1, 2, 3]},
    {'name': 'outcrop', 'focus': [2, 2, 2], 'level': 4, 'zoom': 8, 'quarters': [0, 2]},
]


def build(grid):
    return site.build(grid)
