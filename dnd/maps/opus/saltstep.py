"""Saltstep: a whitewashed hillside town climbing from its harbour.

Tiers (5 ft steps): water 0, quay 2, lower town 4, upper town 6; house
storeys 4/6 with roof terraces at 8; the temple hall 6, gallery 8, slate
roof 10; the belfry 6/8.

Routes up for the party landing on the quay: the east quay stair under the
bandit on House B's roof, the covered west quay stair, the grand stair into
the courtyard held by the guard, the west garden flank, and House A's
interior up to its roof terrace and across a plank onto the temple balcony.

Display regions: buildings house_a, house_b, temple and belfry, each with two
storeys of one room. The plank and the temple balcony are outdoors.
"""
import os
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site
from dnd.types.world import LightLevel
from dnd.maps.opus.prefabs import fence_run, lined_house

TITLE = 'Saltstep'
SIZE = (30, 24)
ENCOUNTER = 'encounter.srd_low_cr_patrol'   # Fighter archer vs bandit, guard, kobold, wolf, acolyte

QUAY = 'authored.floor.damp-dressed-stone-0'
STREET = 'authored.newfloor.gray-painted-stone-0'
COURT = 'authored.floor.gray-marble-0'
HOUSE = 'authored.floor.red-wood-panelling-0'
UPPER = 'authored.floor.red-wood-panelling-1'
ROOF = 'authored.newfloor.clean-white-tile-0'
HALL = 'authored.floor.red-white-checker-0'
GALLERY = 'authored.floor.gray-marble-1'
SLATE = 'authored.newfloor.slate-0'
HOUSE_DOOR = ('environment.door.indoor_door_shabby_plain', 'unbarred')   # draws itself on any wall
MARBLE = 'environment.wall.fantasy_f1'      # the wall the gray marble look is made for
# One window per building, from the wall family it stands in (window art takes no lining):
HOUSE_WINDOW = 'environment.window.fantasy_f16'    # F-row timber-trimmed window: the plaster F8 houses
TEMPLE_WINDOW = 'environment.window.fantasy_f7'    # F1's own window, pale stone plinth: the marble temple
BELFRY_WINDOW = 'environment.window.fantasy_d7'    # D1's own window: the plain stone ('stone.wall' is D1 art) belfry

# Dim global light (2): torches brighten their surroundings and nothing goes unseen. Full darkness (1)
# left every unlit roof and wall undisclosed, so undrawn; OPUS_SALTSTEP_LIGHT=3 restores bright daylight
# (dnd.types.world.LightLevel).
site = Site(*SIZE, start_zone='zone_1', light=LightLevel(int(os.environ.get('OPUS_SALTSTEP_LIGHT', '2'))))

# Terrain tiers ----------------------------------------------------------
site.fill(0, 0, 29, 1, 0, 'water')
site.fill(0, 2, 29, 5, 2, QUAY)
site.fill(9, 2, 16, 3, 0, 'water')                     # a harbour basin cut into the quay
site.deck(12, 0, 13, 3, 2, 'wood')                     # a jetty from the quay out over the basin
site.fill(0, 6, 29, 13, 4, STREET)
site.fill(0, 14, 29, 23, 6, COURT)
site.floor(0, 15, 6, 23, 'vegetation')         # the west garden
site.floor(21, 14, 29, 23, 'earth')            # the east yard behind the belfry
site.floor(0, 6, 5, 9, 'vegetation')           # a lower-town garden

# Quay to lower town: east (exposed) and west (covered) stairs.
site.timber_stairs(25, 5, 2, WEST)
site.timber_stairs(4, 5, 2, WEST)
# Lower to upper town: the grand stair and the west garden flank.
site.timber_stairs(17, 13, 4, WEST)
site.timber_stairs(2, 13, 4, WEST)

# House A: two storeys, roof terrace, plank to the temple balcony -----------
lined_house(site, 8, 8, 13, 12, 4, look='ochre_plaster', floor=HOUSE, door=(10, 8, SOUTH), region='house_a',
            windows={(12, 8, SOUTH): HOUSE_WINDOW, (8, 10, WEST): HOUSE_WINDOW, (13, 10, EAST): HOUSE_WINDOW},
            upper={'look': 'ochre_plaster',      # the same plaster on both storeys
                   'stairs': (12, 11, WEST), 'well': tuple((x, y) for x in (11, 12) for y in (9, 10, 11)),
                   'windows': {(9, 8, SOUTH): HOUSE_WINDOW, (11, 8, SOUTH): HOUSE_WINDOW, (8, 11, WEST): HOUSE_WINDOW,
                               (13, 9, EAST): HOUSE_WINDOW},
                   'roof_stairs': (9, 9, EAST), 'hatch': tuple((x, y) for x in (9, 10) for y in (9, 10, 11))},
            roof=ROOF, roof_open=((10, 12), (11, 12)))
site.deck(10, 13, 11, 14, 8, 'wood')                   # the plank over the street
for y in (13, 14):
    site.fence(10, y, 8, WEST)
    site.fence(11, y, 8, EAST)

# House B: two plaster storeys under a clay-tile gable roof ---------------------
lined_house(site, 19, 8, 24, 12, 4, look='lemon_plaster', floor=HOUSE, door=(19, 10, WEST), region='house_b',
            windows={(21, 8, SOUTH): HOUSE_WINDOW, (23, 8, SOUTH): HOUSE_WINDOW, (24, 11, EAST): HOUSE_WINDOW},
            upper={'look': 'lemon_plaster',      # the same plaster on both storeys
                   'stairs': (23, 9, NORTH), 'well': tuple((x, y) for x in (21, 22, 23) for y in (9, 10)),
                   'windows': {(20, 8, SOUTH): HOUSE_WINDOW, (22, 8, SOUTH): HOUSE_WINDOW, (19, 12, NORTH): HOUSE_WINDOW,
                               (24, 9, EAST): HOUSE_WINDOW}},
            roof=None)
with site.building('house_b'):
    site.roof(19, 8, 24, 12, 8, material='earth', form='gable', ridge_axis='x', covering='clay')

# Temple: hall, galleried atrium, south balcony, slate roof ------------------
with site.building('temple'):
    with site.storey('temple.hall'):
        site.floor(8, 16, 15, 21, HALL)
        site.room(8, 16, 15, 21, 6, kit=MARBLE, outside='gray_marble', inside='gray_marble', base='pale-stone',
                  doors={(11, 16, SOUTH): 'environment.door.fantasy_a1'},
                  windows={(8, 18, WEST): TEMPLE_WINDOW, (15, 18, EAST): TEMPLE_WINDOW, (8, 20, WEST): TEMPLE_WINDOW},
                  region='temple.hall.room')
        site.timber_stairs(14, 20, 6, WEST)            # hall (y 17) up to the gallery (y 21)
    atrium = tuple((x, y) for x in range(10, 13) for y in range(17, 21))
    stairwell = tuple((x, y) for x in (13, 14) for y in (18, 19, 20))
    with site.storey('temple.gallery'):
        site.deck(8, 16, 15, 21, 8, GALLERY, holes=atrium + stairwell)
        site.room(8, 16, 15, 21, 8, kit=MARBLE, outside='gray_marble', inside='gray_marble', base='pale-stone',   # the hall's marble
                  doors={(11, 16, SOUTH): 'environment.door.indoor_door_elegant'},
                  windows={(13, 16, SOUTH): TEMPLE_WINDOW, (8, 19, WEST): TEMPLE_WINDOW, (15, 17, EAST): TEMPLE_WINDOW},
                  region='temple.gallery.room')
site.deck(9, 15, 14, 15, 8, 'wood')                    # the balcony over the courtyard
for x in range(9, 15):
    if x not in (10, 11):
        site.fence(x, 15, 8, SOUTH)
site.fence(9, 15, 8, WEST)
site.fence(14, 15, 8, EAST)
with site.building('temple'):
    site.roof(8, 16, 15, 21, 10, material='stone', form='hip', ridge_axis='x', covering='slate')   # slate hip roof

# Belfry: an open lookout over the courtyard -------------------------------
with site.building('belfry'):
    with site.storey('belfry.ground'):
        site.room(23, 18, 26, 21, 6, material='stone', doors={(23, 19, WEST): HOUSE_DOOR}, region='belfry.ground.room')
        site.spiral(24, 19, 6, EAST)                   # lands at (25, 18, 8)
    with site.storey('belfry.lookout'):
        site.deck(23, 18, 26, 21, 8, 'stone', holes=((24, 19), (25, 19), (24, 20), (25, 20)))
        site.room(23, 18, 26, 21, 8, material='stone', windows={
            (24, 18, SOUTH): BELFRY_WINDOW, (25, 18, SOUTH): BELFRY_WINDOW, (23, 20, WEST): BELFRY_WINDOW,
            (26, 20, EAST): BELFRY_WINDOW, (24, 21, NORTH): BELFRY_WINDOW, (25, 21, NORTH): BELFRY_WINDOW},
            region='belfry.lookout.room')
    site.roof(23, 18, 26, 21, 10, material='stone', form='hip', ridge_axis='x', covering='slate')

# Cover and life ------------------------------------------------------------
for x, y, item in ((15, 7, 'barrel_cluster'), (16, 7, 'crate_stack'), (6, 11, 'wheelbarrow'), (26, 9, 'sack_bundles'),
                   (27, 12, 'timber_pile'), (3, 7, 'hay_bale')):
    site.prop(item, x, y, 4)
site.prop('hand_pump', 15, 10, 4)
site.prop('nymph_fountain', 17, 18, 6)
for x, y, item in ((19, 15, 'stone_bench'), (7, 15, 'winged_statue'), (20, 21, 'animal_statue'), (18, 22, 'stone_bench')):
    site.prop(item, x, y, 6, EAST)
site.prop('three_faced_statue', 11, 20, 6)
# The east yard behind the belfry: a working yard with cover.
site.floor(21, 14, 23, 17, 'vegetation')
for x, y, item in ((22, 15, 'hay_bales_stacked'), (27, 15, 'loaded_wagon'), (28, 18, 'timber_pile'), (26, 22, 'feed_trough'),
                   (21, 20, 'hand_pump'), (28, 21, 'barrel_cluster'), (24, 15, 'wheelbarrow')):
    site.prop(item, x, y, 6)
site.torch(10, 15, 6)
site.torch(13, 15, 6)

# Dressing: props the client draws (content index: client_status ready) ----------
# Quay, around the basin: fish drying and stores on the west quay, a jetty with its catch, the market and
# cargo on the east quay, torches against the town wall.
for x, y, item in ((0, 2, 'timber_pile'), (1, 4, 'parked_cart'), (7, 3, 'crate_stack'), (7, 2, 'barrel_cluster'),
                   (8, 2, 'hide_drying_rack'), (8, 3, 'hide_drying_rack'), (6, 5, 'wooden_signpost'),
                   (12, 0, 'lidded_vessel'), (13, 0, 'barrel_cluster'), (10, 4, 'bucket'), (15, 4, 'sack_bundles'),
                   (17, 3, 'rough_market_stall'), (19, 3, 'pale_market_stall'), (21, 3, 'green_market_stall'),
                   (18, 4, 'produce_tub'), (20, 4, 'pottery_group'), (21, 4, 'crate_stack'), (23, 3, 'large_crate_stack'),
                   (23, 2, 'barrel_cluster'), (26, 2, 'barrel_cluster'), (27, 2, 'lidded_vessel'), (29, 2, 'cannonball_pile'),
                   (28, 4, 'hay_bale')):
    site.prop(item, x, y, 2)
site.torch(10, 5, 2)
site.torch(22, 5, 2)
# Lower town: a tavern in House A (sign and benches outside, bar and tables inside), stores in House B.
for x, y, item, look in ((11, 7, 'tavern_sign', None), (12, 7, 'wooden_bench', None), (7, 9, 'long_bench', None),
                         (18, 12, 'framed_notice_board', None), (25, 7, 'covered_handcart', None),
                         (18, 9, 'pottery_jar', None), (18, 11, 'pottery_cluster', None),
                         (1, 8, 'feed_trough', None), (4, 8, 'dog_hutch', None),
                         (8, 12, 'bar_counter', 'end'), (9, 12, 'bar_counter', 'straight'), (9, 9, 'long_dining_table', None),
                         (24, 12, 'storage_shelving', None), (20, 8, 'worktable', None), (24, 8, 'crate_stack', None)):
    site.prop(item, x, y, 4, look=look)
site.torch(7, 12, 4)
site.torch(26, 10, 4)
# With no global light, torches light every tier: along the quay, the lower-town street, inside both
# houses, around the courtyard and the temple hall, and on the roof terraces.
for x, y, z in ((2, 3, 2), (14, 5, 2), (28, 3, 2),
                (3, 7, 4), (16, 11, 4), (27, 12, 4), (12, 9, 4), (21, 11, 4),
                (5, 17, 6), (19, 19, 6), (16, 22, 6), (3, 21, 6), (9, 20, 6), (14, 17, 6),
                (12, 10, 8), (22, 11, 6)):
    site.torch(x, y, z)
# Upper storeys and roof terraces: a bed upstairs, drying racks and pots on the roofs, cover for the bandit.
for x, y, z, item, look in ((24, 8, 6, 'cot', None),
                            (13, 8, 8, 'hide_drying_rack', None), (8, 8, 8, 'pottery_group', None), (8, 9, 8, 'long_bench', None),
                            ):
    site.prop(item, x, y, z, look=look)
# Court: banners at the temple, benches round the fountain, a notice board at the top of the grand stair.
for x, y, item in ((8, 15, 'short_red_banner'), (15, 15, 'short_red_banner'), (16, 17, 'stone_bench'),
                   (18, 14, 'framed_notice_board'), (19, 19, 'slender_monument')):
    site.prop(item, x, y, 6)
# Temple hall: a red runner up the nave to the statue, pews either side, a shrine.
site.floor(11, 17, 11, 19, HALL + '+authored.covering.red_runner')
for x, y in ((9, 17), (10, 17)):   # each bench is three cells long
    site.prop('long_bench', x, y, 6)
site.prop('shrine_platform', 12, 21, 6)
# West garden: the temple's graveyard (no plant props exist).
for x, y, item in ((1, 17, 'grave_marker'), (3, 17, 'grave_marker'), (1, 21, 'grave_marker'), (3, 21, 'grave_marker'),
                   (5, 21, 'grave_marker'), (1, 23, 'grave_marker'), (3, 23, 'grave_marker'), (5, 17, 'slender_monument'),
                   (5, 23, 'stone_bench')):
    site.prop(item, x, y, 6)
# East yard: a smithy and a training ground.
for x, y, item in ((26, 16, 'anvil'), (25, 16, 'grindstone'), (29, 19, 'training_dummy'), (29, 22, 'archery_target'),
                   (22, 18, 'loose_straw_1'), (24, 22, 'loose_straw_3'), (27, 17, 'loose_straw_5'), (25, 14, 'loose_straw_2'),
                   (22, 22, 'felled_log'), (28, 23, 'dog_hutch'), (29, 15, 'hay_bales_upright')):
    site.prop(item, x, y, 6)
# Fences on the ground seams (no floor transition art): the gardens off the paving, the yard off the court.
# Gates face the routes: the west quay stair lands in the lower garden, the flank stair below the west garden.
fence_run(site, 5, 6, 5, 9, 4, EAST, gates=((5, 7),))
fence_run(site, 0, 9, 5, 9, 4, NORTH, gates=((2, 9),))
fence_run(site, 0, 15, 6, 15, 6, SOUTH, gates=((1, 15), (2, 15)))
fence_run(site, 6, 15, 6, 23, 6, EAST, gates=((6, 19),))
fence_run(site, 21, 14, 21, 23, 6, WEST, look='rail', gates=((21, 15), (21, 19)))

# Forces ----------------------------------------------------------------------
site.spawn('zone_1', 5, 3, 2)                          # the archer lands on the quay
# Dev switch (timing a fight in view without preview): OPUS_SALTSTEP_FIGHT=1 lands the
# whole patrol on the quay around the archer, so all six units are visible from the start.
FIGHT = os.environ.get('OPUS_SALTSTEP_FIGHT') == '1'
for x, y, z in (((9, 4, 2), (9, 5, 2), (11, 4, 2), (12, 5, 2), (13, 4, 2)) if FIGHT else
                ((26, 19, 8),    # bandit on the belfry lookout
                 (16, 15, 6),    # guard at the top of the grand stair
                 (24, 21, 8),    # kobold in the belfry
                 (14, 9, 4),     # wolf in the street
                 (12, 18, 6))):  # acolyte in the temple hall
    site.spawn('zone_2', x, y, z)
site.place('house A roof', 11, 9, 8)
site.place('plank', 10, 13, 8)
site.place('temple balcony', 12, 15, 8)
site.place('temple gallery', 9, 18, 8)
site.place('west garden', 2, 18, 6)

DEPLOYMENT = site.deployment()
PREVIEW = site.preview('zone_1', [(5, 3, 2), (26, 3, 2), (16, 9, 4), (3, 9, 4), (11, 10, 8), (22, 11, 6), (16, 16, 6),
                      (2, 20, 6), (12, 15, 8), (9, 18, 8), (26, 21, 8), (27, 22, 6), (15, 19, 6),
                      (12, 1, 2)])   # the jetty end, over the basin
SHOTS = [
    {'name': 'town', 'focus': [15, 12, 4], 'level': 10, 'zoom': 26, 'quarters': [0, 1, 2, 3]},
    {'name': 'houses', 'focus': [16, 10, 4], 'level': 8, 'zoom': 13, 'quarters': [0, 2]},
    {'name': 'temple', 'focus': [12, 17, 6], 'level': 8, 'zoom': 12, 'quarters': [1, 3]},
]


def build(grid):
    return site.build(grid)
