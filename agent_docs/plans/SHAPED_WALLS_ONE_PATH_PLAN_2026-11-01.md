# Shaped walls on the one path: plan (1 November)

Branch `opus/saves-astra-again` (from `features/astra-terrain` a848912fc), worktree
`/home/tommaso/opus-worktrees/dnd_engine-saves-astra-again`. Facts below are from the code at that head.

## What happened

`3ded9c8d33` ("Implement finite workshop wall geometry and authoring") added 26 shaped walls
(`SHAPED_WALL_PROFILES`, `dnd/content/items/shaped_wall_builders.py`) and a **second obstruction path** for them:

- **Grid:** each wall is a one-cell CENTER placement that blocks nothing on the grid (`occupies_bands=False`, coarse
  block flags False).
- **Store:** GridMap keeps its exact geometry (`_item_wall_shapes`, `_item_wall_chunks`, `_item_wall_changes`).
- **Filter:** a NumPy segment-solid test (`_item_wall_lines_clear`, `_item_wall_bodies_clear`, `_item_wall_line_clear`,
  `wall_volume_hits`, `wall_shadow_planes`) runs after the band/line store and removes blocked results.
- **Reach:** about 25 hooks in `gridmap.py`, covering sight, light, propagation, reach, contact, walkability, transitions,
  flight bodies and revisions. `3a754a1852` (tall cliffs) has since added one more, in `boundary_surface_sight`.
- **Flag:** every edge query carries a `finite_shapes=` flag.
- **Cache loss:** the movement side cache is switched off (`side_cache = None`) on any map holding a single shaped wall.
- **Events:** the events force full recomputes when `touched_cells` is non-empty (`events.py` ~4238, ~4292).
- **Cost:** recorded in `WALL_WORKSHOP_PHYSICS_PLAN_2026-11-01.md`:139. A warm field of view over six shaped walls
  takes 1.067 ms, against 0.095 ms for six ordinary walls, about 11×.
- **Deletions:** the same commit deleted the cardinal `dressed_stone_half` / `redwood_half` boundary walls.
- **Usage:** no map or scenario places any shaped wall. Only the dev bench and the content catalogue do.

This breaks the human's rule: one path per question, make the one path fast, no second representation.

The precedent for finite geometry on the one path already exists. Spell walls are crossing owners: the edges around
their footprint are marked structured, settled once by the exact predicate into the per-band transit words, and read
by the one kernel (`lines_clear`) as plain bits.

Astra's handoff (`agent_docs/handoffs/FINITE_WALL_ENGINE_HANDOFF_TO_OPUS_2026-11-01.md`, main checkout,
uncommitted) confirms these facts. It adds:
- the two `*_half` ids were kept but moved onto finite geometry;
- the wire changes are in schema 29;
- the global side-cache bypass and the cliff hook are listed among its review risks;
- its own words: "do not assume exact continuous shape geometry is a fixed user requirement".

## Decision proposed: integrate on existing placement kinds, keep exact shape as presentation only

No asset is rejected, and no new physics code is added. Each shaped wall is placed as an existing kind, and the one
store, one kernel, one transition rule and one flight rule then cover it unchanged.

**One rule for all 26 (the human, 1 November: "movement on that cell should be blocked"): a shaped wall fills its
cell.** Each is a CENTER placement with `occupies_bands=True`, blocking movement, sight, light and propagation
in its bands. Its orientation changes only how it is drawn.

| Walls (ids) | Geometry (verified) | Today (Astra's filter) | Grid form |
|---|---|---|---|
| Straight: `{dressed_stone,redwood}_{intact_control,broken_a,broken_b,broken_c,half,half_broken,full_to_half}` (14) | Slab from (x, -0.5) to (x, 0.5), x ≈ 0.363, about 0.35–0.40 cells wide; misses the cell centre | cell walkable (centre free), lines blocked only where they cross the slab | the cell solid |
| Diagonal: `{dressed_stone,redwood}_diagonal_{rising,falling}` (4) | Corner to corner; covers the centre | cell not walkable | the cell solid |
| Curved: `{tower,arena}_curve_{1,2}[_broken]` (8) | Arc clipped to the cell; covers the centre | cell not walkable | the cell solid; arena 3 steps up |

- **Bands:** a wall fills the bands `base .. base + round(height_feet / 5) - 1`, at least one. The 10.175 ft walls fill
  2 bands, the 5 ft halves 1, the arena 11.5 ft fills 2 from step 3.
- **Ragged tops:** a broken top or cut section removes a band (`removed_local_bands`) only where it opens that band
  over the whole wall, judged by the same half-band rule. Destruction keeps today's `removed_bands` path.
- **Client:** `construction_geometry` (`WallAssemblyPresentationGeometry`) stays published unchanged; the client still
  draws the exact shape.
- **Wire:** stays as schema 29/30 left it. The fields stay: `construction_geometry`, `height_profile`, `clip_bounds`,
  `removed_cells` and `touched_cells`.
  - `touched_cells` is no longer produced: it is empty, as for every other object, because it only carried
    overhang membership. The field stays on the wire until a later schema change drops it.
  - The `w16` overhang fold vector stays valid protocol data.
  - No schema bump.

**Kept:** the older geometry helpers that spell walls use (`wall_crosses_path`, `wall_path_contact`,
`wall_support_path_contact`, `wall_line_contact`), and spell crossing owners as they are.

**Deleted:**
- every `_item_wall_*` member and hook;
- the `finite_shapes` flag;
- the `side_cache = None` line;
- the `_object_revision_channels` all-channels case;
- the `events.py` forced recomputes;
- the contact-candidate shell code;
- the `wall_geometry.py` functions the commit added for the filter (`wall_volume_hits`, `_cut_wall_volume_hits`,
  `_clip_positive`, `_circle_interval`, `_wall_top_edges`, `wall_shadow_planes`). `wall_shell_cells` and
  `wall_shell_box` predate the commit and stay.

**Alternatives weighed:**
- Settling shaped walls edge by edge like spell walls would give edge-level precision for more code.
- Rejecting the assets loses content that maps cleanly.

Neither is proposed.

## Fidelity changes (ledger, not questions: they follow from the one rule)

These assertions in `tests/engine/test_shaped_walls.py` depend on sub-cell geometry. Each is rewritten to the grid
form above and listed in the commit:

- the notch-height knots (7 ft against 8 ft, same band);
- sight and projectile through `broken_b`'s 4.8 ft notch, open only where a whole band is open;
- the diagonal's end-cap lines at x = 4.6 and 4.8;
- the broken curve's 1 ft against 4.5 ft top (band 0);
- the coping overhang `removed_cells` entry in the neighbour cell;
- `can_optical_transition` into a curve's hollow side;
- `volume_surface_sight` lower clipping planes;
- turning a straight wall north no longer re-lights the target;
- a straight wall's cell is no longer walkable.

All other rows hold as they are (classification of all 4 test files: 13 functions SAME, 7 with sub-cell rows, 2 unclear).

## Decided by the human (1 November)

1. Grid fidelity accepted: "1 i accept".
2. Implemented on `opus/saves-astra-again`: "2 you do it".

## Questions for the human (recommendation first; answered above)

1. Accept grid fidelity for shaped walls, giving up sight through the empty half of a diagonal cell and through a
   notch narrower than its cell? **Recommended: yes.**
2. Ownership: `features/astra-terrain` is Astra's live branch. Should this land on `opus/saves-astra-again` for the
   human to merge, and should Astra stop extending the filter (the cliff hook) meanwhile?

## Steps

1. **Placement:** `shaped_wall_builders` / `static_architecture`: every shaped wall is a CENTER placement with
   `occupies_bands=True`, with its bands and removed bands from the profile.
2. **Deletion:** remove the filter path everywhere the inventory lists, including the cliff hook from `3a754a1852`.
   `touched_cells` is filled from the placement.
3. **Tests:** rewrite the ledger rows; keep the rest. Run the shaped-wall, workshop, publication, sight-cache and
   settlement-oracle tests.
4. **Cost:** rerun `devtools/bench_shaped_walls.py` against the six-legacy-wall scene, same bench and same commit;
   quote medians and slower-pair counts.

## Reviewers (AGENTS.md)

- **Anti-slop:**
  - no shaped-wall special case left in `gridmap.py`, `events.py` or senses;
  - no new flag;
  - geometry used only to derive placement capability at build time and for presentation;
  - the ledger lists every changed assertion.
- **Anti-OOP:** no new classes or wrappers; profiles stay data; placement kinds are the existing ones.
- **Plan tracker:** a sub-agent checks each commit against this plan.

## Implementation notes (1 November)

- **Deletion:** reverse-applying `3ded9c8d33`'s `gridmap.py` and `events.py` diffs onto the head. Every gridmap hunk
  of that commit was part of the filter path. One hunk conflicted with `3a754a1852`'s boundary-surface tracking and
  was removed by hand, along with that commit's own filter call in `boundary_surface_sight`.
- **Walkability, the one change outside the deletion:** a centre object now stops a body standing at Z only if it
  fills band Z, the body's band (`body_bands`), so a raised wall such as the arena curve 3 steps up is walked under.
  Sight already read centre objects per band. Before this, any centre object on a tile blocked walking at every
  height.
- **Cuts:** these follow the existing rule. A section volume spans 2 cells by 2 bands; a cut that would remove every
  band is refused ("whole retirement belongs to the item's existing owner").
- **Tests:** the ledger rows were rewritten in `test_shaped_walls.py`, `test_wall_workshop_content.py` and the
  publication test. Two rows were dropped: the `volume_surface_sight` lower-plane row (centre solids cast no lower
  planes, as before for every centre solid) and the vertical-ray test.
- **Found, not patched:** a vertical line inside one column (same XY) reads floors only in the one kernel, so a
  centre solid in that column does not stop it. This holds for every centre solid, not only shaped walls; it is
  reported to the human as a general gap.
