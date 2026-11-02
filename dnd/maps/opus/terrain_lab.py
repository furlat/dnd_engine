"""Terrain lab: the 1 Nov Asset Factory cliffs, the earth bank-to-cliff corner and the four ground layers.

Every cliff face here is placed by hand (edges quieted, one face per band), so drops taller than the
kit's MAX_CLIFF are allowed: the client now has exact columns up to 8 steps. Stacked faces hang from
their owner's top support (anchor at the top, base_height_steps per band), as stack_test does.

West to east, south to north (native NORTH is +y):
- pillars: one-cell stone columns H1..H8 (single full faces, straights on all four sides);
- earth pillars: the same in earth (cliff faces given material earth);
- blocks: 2x2 stone and earth blocks at H2, H5 and H8 (every cell an outer corner);
- inner corners: L-shaped stone plateaus at H3 and H6 (one inner corner, one outer corner each);
- stacks: 2x2 stone towers 2+2+4, 4+4 and 1+1+1, an earth 2+2+4 tower, and an L-shaped 2+2+4
  stone tower (inner corner of stack pieces). The backend may not send most stacked faces yet;
- bank corner: the XYZ (21,3) notch, twice (cliff west of the bank's upper support, and east);
- ground layers: cobbles, pebbles, trash_timber and leaves, a 2x2 patch each on earth.
"""
from uuid import uuid4

from dnd.content.items.environment_item_builders import build_cliff_face
from dnd.content.surfaces import with_floor_layer
from dnd.types.world_placement import BoundaryStructureKind
from dnd.items.environment import DIRECTIONAL_CHANNELS, DirectionalWall
from dnd.maps.opus.kit import DELTA, EAST, WEST, Made, Site
from dnd.types.materials import Material, SurfaceAppearance, TileSurface

TITLE = 'Terrain lab'
SIZE = (44, 34)

site = Site(*SIZE)
site.fill(0, 0, 43, 33, 0, 'earth')


def earth_cliff_face(height_steps: int) -> DirectionalWall:
    """build_cliff_face in earth (the builder has no material; the client draws cliff/earth sets)."""
    return DirectionalWall(source_entity_uuid=uuid4(), item_id='environment.cliff_face', name='Cliff Face',
                           structure_kind=BoundaryStructureKind.CLIFF, vertical_extent_steps=height_steps,
                           blocked_channels=DIRECTIONAL_CHANNELS, material=Material.EARTH, is_targetable=False,
                           include_in_senses_objects=False, include_in_adjacent_senses_objects=False,
                           include_in_available_object_actions=False)


def raise_cells(cells: set[tuple[int, int]], height: int, bands: tuple[tuple[int, int], ...], material: str = 'stone',
                floor: str = 'stone') -> None:
    """Raise cells to height with one hand-placed cliff face per band on every outer edge."""
    for x, y in cells:
        site.fill(x, y, x, y, height, floor)
    for x, y in sorted(cells):
        for side, (dx, dy) in DELTA.items():
            if (x + dx, y + dy) in cells:
                continue
            site.quiet_edge(x, y, side)
            for base, top in bands:
                label = f'cliff_{x}_{y}_{side.name.lower()}_{base}'
                def make(x=x, y=y, side=side, base=base, top=top, label=label):
                    face = (build_cliff_face(height_steps=top - base) if material == 'stone' else earth_cliff_face(top - base))
                    face.place_on_grid((x, y, height), boundary_direction=side, base_height_steps=base)
                    return Made(((label, face.uuid),))
                site._piece(label, make)


def block(x0: int, y0: int, w: int, h: int, missing: tuple[tuple[int, int], ...] = ()) -> set[tuple[int, int]]:
    return {(x, y) for x in range(x0, x0 + w) for y in range(y0, y0 + h)} - set(missing)


# Pillars H1..H8, stone (y=2) and earth (y=5).
for index, height in enumerate(range(1, 9)):
    raise_cells({(2 + 3 * index, 2)}, height, ((0, height),))
    raise_cells({(2 + 3 * index, 5)}, height, ((0, height),), 'earth', 'earth')

# 2x2 blocks: every cell is an outer corner.
for index, height in enumerate((2, 5, 8)):
    raise_cells(block(2 + 4 * index, 9, 2, 2), height, ((0, height),))
    raise_cells(block(14 + 4 * index, 9, 2, 2), height, ((0, height),), 'earth', 'earth')

# L-shaped plateaus: the missing north-east cell is the inner corner's low cell.
for index, height in enumerate((3, 6)):
    raise_cells(block(28 + 4 * index, 9, 2, 2, ((29 + 4 * index, 10),)), height, ((0, height),))

# Stacked towers.
raise_cells(block(2, 14, 2, 2), 8, ((0, 2), (2, 4), (4, 8)))
raise_cells(block(6, 14, 2, 2), 8, ((0, 4), (4, 8)))
raise_cells(block(10, 14, 2, 2), 3, ((0, 1), (1, 2), (2, 3)))
raise_cells(block(14, 14, 2, 2), 8, ((0, 2), (2, 4), (4, 8)), 'earth', 'earth')
raise_cells(block(18, 14, 2, 2, ((19, 15),)), 8, ((0, 2), (2, 4), (4, 8)))

# Bank-to-cliff corner (the XYZ (21,3) notch): an earth plateau at H2 (y 19..21) with banks on its
# north edge (y 21 -> 22) and a one-cell notch at (5,21) open to the north. (6,21) has its bank north
# and its cliff west into the notch; (4,21) mirrors it with its cliff east.
site.fill(2, 19, 9, 20, 2, 'earth')
site.fill(2, 21, 9, 21, 2, 'earth', face='bank')
site.fill(5, 21, 5, 21, 0, 'earth')
for x, side in ((6, WEST), (4, EAST)):
    site.quiet_edge(x, 21, side)
    def make(x=x, side=side):
        face = build_cliff_face(height_steps=2)
        face.place_on_grid((x, 21, 2), boundary_direction=side, base_height_steps=0)
        return Made(((f'notch_cliff_{x}', face.uuid),))
    site._piece(f'notch_cliff_{x}', make)

# Ground layers on earth.
EARTH = TileSurface(base_material=Material.EARTH, appearance=SurfaceAppearance(appearance_key='fantasy.ground.a1'))
for index, layer in enumerate(('cobbles', 'pebbles', 'trash_timber', 'leaves')):
    for dx in range(2):
        for dy in range(2):
            site.special[(14 + 4 * index + dx, 20 + dy, 0)] = with_floor_layer(EARTH, f'authored.entrance.reuse.{layer}')

site.spawn('survey', 22, 27, 0)
site.spawn('statue', 40, 31, 0)
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', [(22, 27, 0), (12, 0, 0), (2, 7, 0), (24, 7, 0), (12, 12, 0), (34, 12, 0), (11, 18, 0), (5, 24, 0), (19, 24, 0)])
SHOTS = [
    {'name': 'pillars', 'focus': [13, 4, 2], 'level': 8, 'zoom': 14, 'quarters': [0, 1, 2, 3]},
    {'name': 'blocks', 'focus': [16, 10, 3], 'level': 8, 'zoom': 14, 'quarters': [0, 1, 2, 3]},
    {'name': 'inner_corners', 'focus': [31, 10, 3], 'level': 6, 'zoom': 18, 'quarters': [0, 1, 2, 3]},
    {'name': 'stacks', 'focus': [11, 15, 4], 'level': 8, 'zoom': 14, 'quarters': [0, 1, 2, 3]},
    {'name': 'bank_corner', 'focus': [5, 21, 1], 'level': 2, 'zoom': 20, 'quarters': [0, 1, 2, 3]},
    {'name': 'ground_layers', 'focus': [20, 21, 0], 'level': 0, 'zoom': 18, 'quarters': [0, 1, 2, 3]},
]


def build(grid):
    return site.build(grid)
