"""Props lab: the native props the client bound from its existing library art on 1 Nov 2026.

Every prop faces north, three cells apart on open ground, each look in its own cell, so the four
camera quarters show whether each view is registered to the right camera (an asymmetric piece such
as a tent, the gallows or the lookout tower shows a north/south swap at once).
  row A (y 4)   tents, lookout tower, gallows, siege frame
  row B (y 10)  wells, forge, ladder, bone pile, basins, blue-topped bench, purple-canopy stall
  row C (y 16)  crystal outcrops, stone remnants, washstand, wash basin, papers, tableware
  row D (y 22)  trees, stumps, shrubs, hedges, groundcover
"""
from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.maps.opus.kit import NORTH, Made, Site

TITLE = 'Props lab'
SIZE = (46, 27)

ROWS = (
    (4, [('furniture.pitched_tent', None), ('furniture.pitched_tent', 'red'), ('furniture.pavilion_tent', None),
         ('furniture.pavilion_tent', 'red'), ('furniture.lookout_tower', None), ('furniture.lookout_tower', 'red_banner'),
         ('furniture.gallows', None), ('furniture.wheeled_siege_frame', None)]),
    (10, [('furniture.roofed_well', None), ('furniture.open_stone_well', None), ('furniture.stone_forge', None),
          ('furniture.wooden_ladder', None), ('furniture.bone_pile', None), ('furniture.stone_basin', 'empty'),
          ('furniture.stone_basin', 'red_liquid'), ('furniture.wooden_bench', 'blue_top'),
          ('furniture.rough_market_stall', 'purple_canopy')]),
    (16, [('furniture.crystal_outcrop', 'blue'), ('furniture.crystal_outcrop', 'red'), ('furniture.crystal_outcrop', 'purple'),
          ('furniture.low_stone_remnant', 'irregular'), ('furniture.low_stone_remnant', 'triangular'),
          ('furniture.low_stone_remnant', 'timber_braced'), ('furniture.washstand', None), ('furniture.wash_basin', None),
          ('furniture.papers_and_ink', None), ('furniture.tableware', None)]),
    (22, [('vegetation.broadleaf_tree', 'round_crown'), ('vegetation.broadleaf_tree', 'tall_crown'),
          ('vegetation.broadleaf_tree', 'spreading_crown'), ('vegetation.broadleaf_tree', 'autumn'),
          ('vegetation.conifer', 'slender'), ('vegetation.conifer', 'broad_boughs'), ('vegetation.conifer', 'wide'),
          ('vegetation.bare_tree', 'forked'), ('vegetation.bare_tree', 'branching'), ('vegetation.tree_stump', 'cut'),
          ('vegetation.clipped_shrub', None), ('vegetation.low_hedge', 'straight'), ('vegetation.tall_hedge', 'corner'),
          ('vegetation.groundcover', 'patch_1'), ('vegetation.grassy_shrub', 'clump_1')]),
)

site = Site(*SIZE, rim=False)
site.fill(0, 0, SIZE[0] - 1, SIZE[1] - 1, 0, 'vegetation')


def place(item: str, x: int, y: int, look: str | None) -> None:
    label = f'{item}_{look}_{x}_{y}'
    def make():
        variant = ItemVisualVariantParameters(visual_variant_id=look) if look else None
        prop = build_world_prop(f'environment.{item}', defer_behaviors=True, variant=variant)
        prop.place_on_grid((x, y, 0), orientation=NORTH)
        return Made(((label, prop.uuid),))
    site._piece(label, make)


for y, pieces in ROWS:
    for index, (item, look) in enumerate(pieces):
        place(item, 2 + 3 * index, y, look)

# Reference: a registered vendor original (Fantasy chest A1) facing north at the end of row B. Its
# rest uses the same vendor camera registration the new library rests use.
def reference_chest():
    chest = build_storage_chest('Reference chest', include_loot_all_action=False, item_id='environment.chest.fantasy_a1')
    chest.place_on_grid((2 + 3 * 9, 10, 0), orientation=NORTH)
    return Made((('reference_chest', chest.uuid),))
site._piece('reference_chest', reference_chest)

site.spawn('survey', 1, 1, 0)
site.spawn('statue', 44, 25, 0)
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', [(1, 1, 0), (12, 7, 0), (24, 7, 0), (12, 13, 0), (24, 13, 0), (12, 19, 0), (24, 19, 0),
                                  (12, 25, 0), (30, 25, 0), (40, 19, 0)])
SHOTS = [{'name': name, 'focus': focus, 'level': 4, 'style': 'opaque', 'zoom': zoom, 'quarters': [0, 1, 2, 3], 'clean': True}
         for name, focus, zoom in (('tents-towers', [12, 4, 0], 14), ('wells-basins', [14, 10, 0], 15),
                                   ('stone-domestic', [15, 16, 0], 16), ('trees', [22, 22, 0], 24))]


def build(grid):
    return site.build(grid)
