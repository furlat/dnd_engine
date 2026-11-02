# Backend → client, 2 November: everything in one place

- **Branch:** `features/astra-terrain` (dnd engine folder). The range is `4df756579a..` the commit that adds this file.
- **Protocol:** player schema **32**, digest `a62205d9d7863073a9ef2ae855e00dd3d245832a0a9aceca87ca8c4df6ed0c86`. Both
  SDKs are regenerated; regenerate yours from `sdk/protocol/player-api-v1.schema.json`.
- **Details** live in `SHAPED_WALLS_FIT_CLIENT_HANDOFF_2026-11-02.md` and `SCHEMA_32_CLIENT_HANDOFF_2026-11-02.md`.
  This file is the one to read.

## 1. Shaped walls: each piece on its measured fit

| Pieces | On the wire | Engine rule |
|---|---|---|
| 14 straights (intact, broken, half, full-to-half) | `kind: boundary`, `boundary_direction` = orientation, bands 1 (half) or 2 | an ordinary border wall; its cell stays open |
| 4 diagonals, `arena_curve_2[_broken]` | unchanged: center, orientation, bands | lines across the cell's diagonal stop; the cell is closed. Rising is SW–NE facing east; a quarter turn swaps |
| `tower_curve_{1,2}[_broken]` | unchanged | fills its cell in its band |
| `arena_curve_1[_broken]` | center, `occupies_bands: false`, blocks nothing | a 6% corner clip |

- **Your `presentation/finite_walls.gd` `fill` path** no longer receives straights.
- **Sight flag:** admit the wall rule on `blocks_optics`, not `blocks_propagation`.

## 2. Every face's authored look (your 2.1)

- `ObjectState.face_appearances` carries every authored face of a wall, door or window whenever a seat receives it.
  Each row replaces the held looks whole.
- **Camouflage still applies:** an unfound secret door shows its disguise's faces.
- **Unchanged:** `observed_faces` and the surface residues.
- The lining fallback can go.

## 3. Joinery (your 2.2): nothing new

The opening's `ObjectLook` (`item_id`, `visual_variant_id`, door mechanism and swing), its placement band and its
neighbours' face looks are all published. There is no host object to name.

## 4. Roofs

- **The layout** (`TileSurface.roof`), identical on every slab of a roof:
  - unchanged: `footprint`, `form`, `ridge_axis`, `eave_z` (the slab tiles' Z) and `openings`;
  - new: `covering`, `gable_finish` and `features`.
- **One roof path:** `roof_slabs`, used live and in every map's cold build.
- **Walkability:** pitched slabs are not standable; flat terraces are.
- **Refused at authoring:** footprints not connected along edges, and gables that are not rectangles.
- **The even-width rule for joins** is not enforced by the backend: it is the art kit's limit. Map authors check
  joins with `tools/plan_roof.mjs`.
- **Saltstep** (now on this branch): house B clay gable on x at eave 8; temple and belfry slate hips at eave 10;
  house A keeps its terrace.
- **House lab:**
  - **Your §7 rows:** A1, A2, A4, B1, the stone room and the wood room. A4's eave is **4**, because its timber
    upper storey tops at 4.
  - **L:** 22–25 × 18–19 plus 22–23 × 20–21.
  - **T:** 34–35 × 7–12 plus 30–33 × 9–10.
  - The L and T are slate hips with arms 2 wide. The planner reports `supported: true` for both.
  - **Row C, ready for the pending art:** C1 chimney, C2 dormer, C3 `gable_finish: lining`, C4 hatch. Today the
    planner flags each element as unqualified, so these roofs draw flat until the Factory delivers.

## 5. Stairs

- **Every stair costs 10 ft a storey:** broad flights and spirals. Before, flights were 25 and spirals 20; the
  human's decision, kept for testing.
- **Stairs climbing a cliff lean on it:** the cliff keeps its face behind the flight. On Saltstep's y 5|6 edge,
  x 24–25 is now faced like its neighbours. The same holds for every other kit-built cliff flight (Saltstep's
  four, the Hanging Shrine's).

## 6. Maps stand on rock

Every ground edge over the void, on every rim-enabled opus map, is faced down to a base 2 steps under the map's
lowest ground (Z −2 on Saltstep). The faces are ordinary cliff faces, stacked in pieces of at most 4 steps, as in
`stack_test.py`.
- **Ground at Z 0** on the edge now has a face.
- **Unchanged:** the five rim-less labs (doors, finite walls, house, props, walls).

## 7. Every opus map builds

`tests/engine/test_opus_maps_build.py` builds all twelve opus maps, every piece placed and every named place
reachable on foot:
- `cliff_heights`, `doors_lab`, `finite_walls_lab`, `hanging_shrine`, `house_lab`, `prefab_gallery`;
- `props_lab`, `saltstep`, `smoke`, `stack_test`, `terrain_lab`, `walls_lab`.

The finite walls lab shows all 26 shaped pieces on the new fits.

## 8. Odd-width roof joins (house lab row D)

The Factory's odd-join pass (`FACTORY_TO_CLIENT_ROOF_ODD_JOINS_2026-11-02.md`) needs no backend change: its inputs
(footprint union, form, eave, covering) are unchanged.
- **Every authored roof plans `supported`** with the updated planner: all 15 earlier ones, and the three below.
- **Row D:** three one-storey stone buildings, hips at eave 2 with the ridge on x and wings to the north, built
  after the Factory fixture (a 10-long block of depth a, a wing of width b). The lab grows to 36 × 33.

| Building | Block | Wing | Covering | Planner |
|---|---|---|---|---|
| D1, L | 1–10 × 24–26 (a = 3) | 1–3 × 27–30 (b = 3, length 4, west end) | slate | supported, 43 pieces |
| D2, end join | 13–22 × 24–28 (a = 5) | 20–22 × 29–31 (b = 3, length 3, east end) | clay | supported, 60 pieces |
| D3, T | 25–34 × 24–26 (a = 3) | 27–31 × 27–30 (b = 5, length 4, centred) | plank | supported, 52 pieces |

- **Nothing authored uses what the Factory still holds:** the T at (4, 3), (5, 3), (6, 3) and (6, 5), and thatch
  compounds.

## 9. Rim faces are published (your §3.4.1)

- **You were right.** A face that reaches below the tile it hangs from (a "hanging facade") was disclosed only
  through a floor beside it, below its top. A rim face hangs over the void, where no floor exists, so no seat ever
  received one. Revealed Saltstep sent its 79 interior faces and none of the rim.
- **Now:** a hanging facade whose outer column has **no support at any level below its top** (the map's edge, a
  cut) is published with the top tile it is anchored on, and its outer face is in `observed_faces`. Every other
  hanging facade keeps the old rule.
- **On Saltstep:** 174 of the 268 cliff faces are rim faces. They arrive with their top tile, the 108 lowest
  pieces reaching base −2.
- **Your mirror of the face rule** (`presentation/world.gd` `residue_observed_faces`) takes the same case: a
  hanging facade's outer face is observed when its owner floor is visible and the outer column holds no support
  below the facade's top.
- **Backend source:** `dnd/player/world_publication.py` `void_faces`; the column index is
  `WorldFacts.support_levels`.

**Acceptance:** the rim faces arrive, and the town stands on rock from all four camera angles.

## Not yet, in order

1. **Stairs described by construction** (your stairs request Part B): construction, material, cells, rise, run,
   width and edges on each flight, as schema 33. It is approved; the movement cost stays 10 ft.
2. **A scenery ring around each map** (your §3.4): hills, trees, water.
3. **Ceilings: proposed, not built.** Today a slab counts as seen only from above. Inside a ground floor you
   receive the storey above only where you see it through the stairwell, and the roof only if you saw it from
   outside. Proposed: every seen floor cell also discloses the first slab above it, seen from below, as its
   existence and look only (no light, conditions or contents). It would ride schema 33.
4. **Engine speed:**
   - computing the action choices takes 32% of AI turn time;
   - full senses refreshes take 16%, and their results are not reused between refreshes.

## Acceptance

1. **Saltstep:**
   - the town stands on rock on every side, with no floating sheets;
   - the quay stair leans on a faced cliff;
   - the roofs draw as in section 4.
2. **Every face:** a ground seat gets both faces' looks on every lined wall it receives.
3. **The finite walls lab:** straights stand on their edge, diagonals and arena curve 2 on their diagonal, tower
   curves fill their cells, and arena curve 1 blocks nothing.
4. **House lab:** every row of your §7 draws, plus the L and T valleys.
