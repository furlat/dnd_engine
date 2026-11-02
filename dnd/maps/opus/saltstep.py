"""Saltstep: a whitewashed hillside town climbing from its harbour.

Tiers (5 ft steps): water 0, quay 2, lower town 4, upper town 6; house
storeys 4/6 with roof terraces at 8; the temple hall 6, gallery 8, slate
roof 10; the belfry 6/8. Under the town, the crypt (-2): a sea cave opens at
the back of the harbour basin (water 0) and climbs down to a stair hall, the
crypt hall, a vault and an ossuary, from which a stair tower in the rock rises
to the belfry's ground floor.

Routes up for the party landing on the quay: the east quay stair, the covered
west quay stair, the grand stair into the courtyard held by the guard, the
west garden flank, and House A's interior up to its roof terrace and across a
plank onto the temple balcony. Down to the water: the basin stair off the quay.

Display regions: buildings house_a, house_b, temple and belfry, each with two
storeys of one room, and the crypt: the sea cave (0), the halls (-2: the stair
hall, the crypt hall, two passages, the vault, the ossuary) and the stair
tower's shaft. The
plank and the temple balcony are outdoors.
"""
import os
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site
from dnd.types.world import LightLevel
from dnd.maps.opus.prefabs import fence_run, lined_house

TITLE = 'Saltstep'
SIZE = (30, 24)
# The spell roster: the party's Sorcerers of Storms, Embers and Frost with a Shieldbearer (zone_1) and Wizards of
# Walls, Wards and Summons (zone_3) against the Sorcerer of Venom, the Wizard of Whispers, a guard, a bandit and a
# wolf (zone_2), and the crypt's dead below the town: two skeleton warriors, a skeleton archer, a ghoul and a zombie
# (zone_4). The casters are dnd.content.characters.premades.SPELL_ROSTER_BUILDS.
ENCOUNTER = 'encounter.saltstep_spell_roster'

QUAY = 'authored.floor.damp-dressed-stone-0'
STREET = 'authored.newfloor.gray-painted-stone-0'
COURT = 'authored.floor.gray-marble-0'
HOUSE = 'authored.floor.red-wood-panelling-0'
UPPER = 'authored.floor.red-wood-panelling-1'
ROOF = 'authored.newfloor.clean-white-tile-0'
HALL = 'authored.floor.red-white-checker-0'
GALLERY = 'authored.floor.gray-marble-1'
SLATE = 'authored.newfloor.slate-0'
CRYPT = 'authored.floor.damp-dressed-stone-1'     # the crypt's dressed floor (the cave itself is bare stone)
HOUSE_DOOR = ('environment.door.indoor_door_shabby_plain', 'unbarred')   # draws itself on any wall
MARBLE = 'environment.wall.fantasy_f1'      # the wall the gray marble look is made for
# One window per building, from the wall family it stands in (window art takes no lining):
HOUSE_WINDOW = 'environment.window.fantasy_f16'    # F-row timber-trimmed window: the plaster F8 houses
TEMPLE_WINDOW = 'environment.window.fantasy_f7'    # F1's own window, pale stone plinth: the marble temple
BELFRY_WINDOW = 'environment.window.fantasy_d7'    # D1's own window: the plain stone ('stone.wall' is D1 art) belfry
VAULT_DOOR = 'environment.door.indoor_door_shabby_battens'
OSSUARY_GATE = 'environment.door.fantasy_c1'        # an iron lift gate: closed, it stops feet but not eyes

# No ambient light: every tile is dark (1) and only light sources light the town, the cave and the crypt: the
# torches below (the server lights every placed torch once the world is published), carried torches and lit
# items, and spells. OPUS_SALTSTEP_LIGHT sets an ambient level instead (2 dim, 3 bright daylight;
# dnd.types.world.LightLevel).
site = Site(*SIZE, start_zone='zone_1', light=LightLevel(int(os.environ.get('OPUS_SALTSTEP_LIGHT', '1'))))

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

# Belfry: an open lookout over the courtyard, over the crypt stair ----------------
# Its ground floor holds two stairwells: up to the lookout in the south-east corner (landing at (25, 20, 8)),
# and the crypt stair's well in the north-west corner, open down the stair tower (landing at (24, 19, 6)). The
# well's outer walls stand on the yard side of their edges, the lookout's walls over the up stair on the ground
# floor's cells: neither stairwell has a floor at that storey to hold them.
UP_WELL_WALLS = ((25, 18, SOUTH), (26, 18, SOUTH), (26, 18, EAST), (26, 19, EAST))
with site.building('belfry'):
    with site.storey('belfry.ground'):
        site.room(23, 18, 26, 21, 6, material='stone', doors={(23, 19, WEST): HOUSE_DOOR},
                  open_sides=((23, 20, WEST), (23, 21, WEST), (23, 21, NORTH), (24, 21, NORTH)),
                  region='belfry.ground.room')
        for x, y, side in ((22, 20, EAST), (22, 21, EAST), (23, 22, SOUTH), (24, 22, SOUTH)):
            site.wall(x, y, 6, side, 'stone')
        site.spiral(26, 19, 6, WEST)                   # (25, 19, 6) up to (25, 20, 8)
    with site.storey('belfry.lookout'):
        site.deck(23, 18, 26, 21, 8, 'stone', holes=((25, 18), (26, 18), (25, 19), (26, 19)))
        site.room(23, 18, 26, 21, 8, material='stone', open_sides=UP_WELL_WALLS, windows={
            (23, 18, SOUTH): BELFRY_WINDOW, (24, 18, SOUTH): BELFRY_WINDOW, (23, 20, WEST): BELFRY_WINDOW,
            (26, 20, EAST): BELFRY_WINDOW, (24, 21, NORTH): BELFRY_WINDOW, (25, 21, NORTH): BELFRY_WINDOW},
            region='belfry.lookout.room')
        for x, y, side in UP_WELL_WALLS:
            site.wall(x, y, 6, side, 'stone', at=8)
    site.roof(23, 18, 26, 21, 10, material='stone', form='hip', ridge_axis='x', covering='slate')

# The crypt (-2) ---------------------------------------------------------------
# Caverns dug under the town (Site.dig): the rock around each is faced up to the ground above it, and a cavern
# opens where it meets another cavern or the open water at its own floor. The basin stair takes the quay down
# into the harbour; the basin's water runs in at the back of it under the quay (the cave mouth, 2 steps high),
# and the cave climbs down a timber flight to the stair hall. Rooms are 4 steps high, passages a storey (the
# rock over each door). From the ossuary the stair tower rises through the rock to the belfry: four spiral
# flights turning between shaft B (24-25, 18-19) and the well (23-24, 20-21), which opens through the belfry floor.
site.timber_stairs(10, 3, 0, WEST)                     # the basin stair: the water (y 0) up to the quay (y 4)
# Regions: the crypt is one building under the town (each cavern's cover is the ground over it): the cave storey at
# 0, the halls storey at -2 (rooms 4 steps high, the two passages a storey) and the stair tower's shaft.
with site.building('crypt'):
    with site.storey('crypt.cave'):
        with site.chamber('crypt.cave.sea_cave'):
            site.dig(14, 4, 15, 4, 0, 'water')         # the cave mouth: the basin runs in under the quay
            site.dig(14, 5, 15, 7, 0, 'stone')         # the sea cave, under the quay and the street
    with site.storey('crypt.halls'):
        with site.chamber('crypt.halls.stair_hall'):
            site.dig(14, 8, 15, 11, -2, CRYPT, height=4)
            site.timber_stairs(14, 8, -2, EAST)        # the hall (y 11) up to the cave (y 7)
        with site.chamber('crypt.halls.crypt_hall'):  # under the street and the court
            site.dig(12, 12, 17, 15, -2, CRYPT, height=4)
        with site.chamber('crypt.halls.vault_passage'):
            site.dig(11, 14, 11, 14, -2, CRYPT)
        with site.chamber('crypt.halls.ossuary_passage'):
            site.dig(18, 15, 20, 15, -2, CRYPT)
        with site.chamber('crypt.halls.vault'):
            site.dig(8, 13, 10, 15, -2, CRYPT, height=4)
            site.door(11, 14, -2, WEST, VAULT_DOOR)
        with site.chamber('crypt.halls.ossuary'):     # under the yard south of the belfry
            site.dig(21, 14, 26, 17, -2, CRYPT, height=4)
            site.door(20, 15, -2, EAST, OSSUARY_GATE)
    # The stair tower: shaft B and its two side cells open from the crypt to the belfry floor, the well cut through it.
    with site.storey('crypt.tower'), site.chamber('crypt.tower.shaft'):
        site.dig(24, 18, 25, 19, -2, CRYPT, height=8)
        site.dig(23, 19, 23, 19, -2, CRYPT, height=8)
        site.dig(25, 20, 25, 20, -2, CRYPT, height=8)
        site.cut(23, 20, 24, 21)
        site.deck(23, 20, 24, 21, -2, CRYPT)
        for z in (0, 4):                               # the well's landings
            site.deck(23, 20, 25, 20, z, 'stone')
            site.deck(23, 21, 24, 21, z, 'stone')
        site.deck(24, 18, 25, 19, 2, 'stone')          # shaft B's landing ((23, 18) is rock)
        site.deck(23, 19, 23, 19, 2, 'stone')
        for z in (-2, 2):
            site.spiral(25, 19, z, WEST)               # shaft B: (24, 19, z) up to (24, 20, z + 2)
        for z in (0, 4):
            site.spiral(23, 20, z, EAST)               # the well: (24, 20, z) up to (24, 19, z + 2)
# Torches: the cave mouth (lighting the basin under the jetty too), each room, the stair hall's foot, the ossuary passage's mouth, the tower's floor and each
# landing (on the cell beside each flight's foot).
for x, y, z in ((14, 5, 0), (12, 15, -2), (17, 12, -2), (10, 13, -2), (21, 17, -2), (26, 14, -2), (23, 21, -2),
                (15, 12, -2), (17, 15, -2), (25, 20, 0), (23, 19, 2), (25, 20, 4)):
    site.torch(x, y, z)
site.chest(8, 14, -2, 'Crypt hoard', ('consumable.healing_potion', 'consumable.healing_potion', 'consumable.potion_haste',
                                      'consumable.potion_greater_invisibility', 'spell_item.scroll_fireball'), EAST)
for x, y, z, item in ((23, 14, -2, 'unfinished_coffin'), (25, 14, -2, 'unfinished_coffin'),
                      (12, 12, -2, 'stone_pedestal'), (8, 15, -2, 'stone_pedestal')):
    site.prop(item, x, y, z)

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
                   (12, 0, 'lidded_vessel'), (13, 0, 'barrel_cluster'), (16, 4, 'bucket'), (15, 4, 'sack_bundles'),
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
# With no ambient light, torches light every tier: along the quay, the lower-town street, inside both
# houses, around the courtyard and the temple hall, and on the roof terraces.
for x, y, z in ((2, 3, 2), (14, 5, 2), (28, 3, 2),
                (3, 7, 4), (16, 11, 4), (27, 12, 4), (12, 9, 4), (21, 11, 4),
                (5, 17, 6), (19, 19, 6), (16, 22, 6), (3, 21, 6), (9, 20, 6), (14, 17, 6),
                (12, 10, 8), (22, 11, 6)):
    site.torch(x, y, z)
# Where those leave people walking in the dark: the jetty over the basin route, the street south and north of
# both houses, the flank stair's head, north of the temple, the east yard round the belfry and both its floors,
# the temple gallery and balcony.
for x, y, z in ((13, 2, 2),
                (10, 7, 4), (20, 7, 4), (12, 13, 4), (21, 13, 4),
                (0, 14, 6), (10, 22, 6), (26, 21, 6), (28, 20, 6), (25, 17, 6), (28, 16, 6), (23, 23, 6),
                (9, 21, 8), (9, 16, 8), (15, 16, 8), (14, 15, 8), (23, 21, 8)):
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
# The party lands on the quay: Storms, Embers, Frost and the Shieldbearer (zone_1), then Walls, Wards and Summons.
for x, y in ((5, 3), (6, 3), (5, 4), (6, 4)):
    site.spawn('zone_1', x, y, 2)
for x, y in ((7, 4), (8, 4), (7, 5)):
    site.spawn('zone_3', x, y, 2)
# Dev switch (timing a fight in view without preview): OPUS_SALTSTEP_FIGHT=1 lands the
# whole watch on the quay beside the party, so every unit is visible from the start.
FIGHT = os.environ.get('OPUS_SALTSTEP_FIGHT') == '1'
for x, y, z in (((9, 4, 2), (9, 5, 2), (11, 4, 2), (12, 5, 2), (13, 4, 2)) if FIGHT else
                ((23, 18, 8),    # the Sorcerer of Venom on the belfry lookout
                 (16, 15, 6),    # guard at the top of the grand stair
                 (24, 21, 8),    # bandit in the belfry
                 (14, 9, 4),     # wolf in the street
                 (12, 18, 6))):  # the Wizard of Whispers in the temple hall
    site.spawn('zone_2', x, y, z)
# The crypt's dead (zone_4): two skeleton warriors in the crypt hall, a skeleton archer and a ghoul in the
# ossuary, a zombie over the hoard.
for x, y, z in ((13, 13, -2), (16, 14, -2), (24, 16, -2), (22, 15, -2), (9, 14, -2)):
    site.spawn('zone_4', x, y, z)
site.place('house A roof', 11, 9, 8)
site.place('plank', 10, 13, 8)
site.place('temple balcony', 12, 15, 8)
site.place('temple gallery', 9, 18, 8)
site.place('west garden', 2, 18, 6)
site.place('sea cave', 15, 6, 0)
site.place('stair hall', 14, 11, -2)
site.place('crypt hall', 14, 14, -2)
site.place('vault', 9, 13, -2)
site.place('ossuary', 25, 16, -2)
site.place('tower foot', 24, 19, -2)
site.place('belfry stairwell', 24, 19, 6)

DEPLOYMENT = site.deployment()
PREVIEW = site.preview('zone_1', [(5, 3, 2), (26, 3, 2), (16, 9, 4), (3, 9, 4), (11, 10, 8), (22, 11, 6), (16, 16, 6),
                      (2, 20, 6), (12, 15, 8), (9, 18, 8), (26, 21, 8), (27, 22, 6), (15, 19, 6),
                      (12, 1, 2),    # the jetty end, over the basin
                      (15, 6, 0), (14, 14, -2),     # the sea cave and the crypt hall
                      # Hanging cliff faces are disclosed only to an eye on their own side: the street behind
                      # House A and House B (the court's south face), the vault, the ossuary passage, the ossuary,
                      # and the stair tower's foot and landings.
                      (10, 13, 4), (20, 13, 4), (26, 12, 4), (10, 15, -2), (19, 15, -2), (25, 17, -2),
                      (24, 19, -2), (24, 20, 0), (24, 20, 4)])
SHOTS = [
    {'name': 'town', 'focus': [15, 12, 4], 'level': 10, 'zoom': 26, 'quarters': [0, 1, 2, 3]},
    {'name': 'houses', 'focus': [16, 10, 4], 'level': 8, 'zoom': 13, 'quarters': [0, 2]},
    {'name': 'temple', 'focus': [12, 17, 6], 'level': 8, 'zoom': 12, 'quarters': [1, 3]},
    {'name': 'crypt', 'focus': [18, 14, -2], 'level': 0, 'zoom': 16, 'quarters': [0, 2]},
]


def build(grid):
    return site.build(grid)
