"""Walls lab: the Asset Factory 1 Nov client-completion walls, one small plot per case.

Every plot is an open L (an arm along the south edge, an arm up the west edge, the
combined corner where they meet), so each lining shows its corner, a straight and
both free ends, with the same look on both faces. The client draws these as
complete H0 bodies (no old host underneath) since the 89-wall adoption.
  Row A (y 3)  F8 linings, no base: white plaster, ochre plaster, gray painted stone,
               black/red marble, lemon plaster, dark wood panelling, clean white ceramic
  Row B (y 10) gray marble v2 (F8), damp dressed stone on F8 and on F1, gray marble (F1),
               red wood panelling (F1); ceramic with a redwood base (beaded ends);
               white plaster with a pale-stone base (ordinary H0 fits)
  Row C (y 17) bases on the legacy parents: painted red wood panelling (redwood and
               gray-stone), the three carved faces flanked by damp stone (dark-timber),
               an isolated damp-stone wall (pale-stone: straight base plus both ±0.57
               returns), a painted run of four (end returns)
"""
from dnd.maps.opus.kit import EAST, NORTH, SOUTH, WEST, Site
from dnd.maps.opus.prefabs import F1, F8

TITLE = 'Walls lab'
SIZE = (46, 25)
PAVING = 'authored.newfloor.gray-painted-stone-0'

site = Site(*SIZE, rim=False)
site.fill(0, 0, 45, 24, 0, 'stone')
site.floor(0, 0, 45, 24, PAVING)


def lined(x: int, y: int, side, look: str, kit: str = F8, base: str | None = None) -> None:
    site.wall(x, y, 0, side, kit=kit, outside=look, inside=look, base=base)


def ell(x0: int, y0: int, look: str, kit: str = F8, base: str | None = None, arm: int = 3) -> None:
    """South arm x0..x0+arm-1 and west arm y0..y0+arm-1; they share the corner cell (x0, y0)."""
    for x in range(x0, x0 + arm):
        lined(x, y0, SOUTH, look, kit, base)
    for y in range(y0, y0 + arm):
        lined(x0, y, WEST, look, kit, base)


ROW_A = ['white_plaster', 'ochre_plaster', 'gray_painted_stone', 'black_red_marble', 'lemon_plaster',
         'dark_wood_panelling', 'clean_white_ceramic']
PLOTS: dict[str, tuple[int, int]] = {}
for index, look in enumerate(ROW_A):
    x0 = 2 + 6 * index
    ell(x0, 3, look)
    PLOTS['A_' + look] = (x0, 3)

ROW_B = [('gray_marble_v2', F8, None), ('damp_dressed_stone', F8, None), ('damp_dressed_stone', F1, None),
         ('gray_marble', F1, None), ('red_wood_panelling', F1, None), ('clean_white_ceramic', F8, 'redwood'),
         ('white_plaster', F8, 'pale-stone')]
for index, (look, kit, base) in enumerate(ROW_B):
    x0 = 2 + 6 * index
    ell(x0, 10, look, kit, base)
    PLOTS[f'B_{look}_{"f1" if kit == F1 else "f8"}' + (f'_{base}' if base else '')] = (x0, 10)

# Row C: legacy parents (FIT_SELECTION fits) -----------------------------------------
ell(2, 17, 'painted_red_wood_panelling', base='redwood')
ell(8, 17, 'painted_red_wood_panelling', base='gray-stone')
PLOTS['C_painted_redwood'] = (2, 17)
PLOTS['C_painted_gray_stone'] = (8, 17)
# Carved faces only have a straight piece: damp stone (thin F8) closes each end.
for x, look in ((14, 'damp_dressed_stone'), (15, 'carved_crying_face'), (16, 'carved_laughing_face'),
                (17, 'carved_scowling_face'), (18, 'damp_dressed_stone')):
    lined(x, 17, SOUTH, look, base='dark-timber')
PLOTS['C_carved'] = (14, 17)
lined(24, 17, SOUTH, 'damp_dressed_stone', base='pale-stone')   # isolated: closed164 isolated + both returns
PLOTS['C_isolated_damp'] = (24, 17)
for y in range(17, 21):                                          # painted run: legacy ends with end returns
    lined(30, y, WEST, 'painted_red_wood_panelling', base='dark-timber')
PLOTS['C_painted_run'] = (30, 17)
for y in range(17, 21):                                          # same run, the other base styles side by side
    lined(36, y, WEST, 'painted_red_wood_panelling', base='pale-stone')
    lined(40, y, EAST, 'painted_red_wood_panelling', base='gray-stone')
PLOTS['C_painted_runs_styles'] = (38, 17)

site.spawn('survey', 22, 14, 0)
site.spawn('statue', 44, 23, 0)
probes = [(22, 14, 0)] + [(x0 + 2, y0 - 1, 0) for x0, y0 in PLOTS.values()] + [(x0 - 1, y0 + 2, 0) for x0, y0 in PLOTS.values()]
probes = list(dict.fromkeys(point for point in probes if 0 <= point[0] < SIZE[0] and 0 <= point[1] < SIZE[1]))
DEPLOYMENT = site.deployment()
PREVIEW = site.preview('survey', probes)
SHOTS = [{'name': name, 'focus': [x0 + 1, y0 + 1, 0], 'level': 2, 'zoom': 6, 'quarters': [0, 1, 2, 3], 'clean': True}
         for name, (x0, y0) in PLOTS.items()]


def build(grid):
    return site.build(grid)
