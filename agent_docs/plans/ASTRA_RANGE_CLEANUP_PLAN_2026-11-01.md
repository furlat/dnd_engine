# Cleanup of the astra-terrain range: plan (1 November)

Branch `opus/saves-astra-again`, worktree `/home/tommaso/opus-worktrees/dnd_engine-saves-astra-again`. Range audited:
`8c5ec8732..a848912fc2` (19 commits on `features/astra-terrain`).

## The human's brief

- "kinda crazy what he did. Target is to remove all of those unjustified changes; he was supposed to do only content
  and a bit of the affordances."
- "do all of them" (wire and SDK included), "so I can see final results in case we roll back a few commits".
- "something he was working on that is important is showing cliffs", "but could have been done more elegantly".
- "keep working and fix anything invasive; I have to go for a while".

## Audit (three read-only reviewers plus my own reading; shaped walls are already done in `e02edba70`)

| Commit | Finding | Severity | Decision |
|---|---|---|---|
| `3a754a1852` (tall cliffs) | `_boundary_surface_contacts` re-implements contact visibility (range bits, light table, reveals) for tall boundaries and replaces the ordinary result. It has drifted: no first-surface or magical-darkness branch, and a different vertical distance. | high | rebuild, keep the behaviour (step 1) |
| `3a754a1852` | Front-wall occlusion per sample through `BaseBlock.get(...).get_boundary_structure()`, not the store's edge words | high | step 1 |
| `3a754a1852` | `surface_keys` re-resolves every tall-boundary target for every view on every settle (no dependencies); per-row Python loops; the benchmark measures only full recomputes | medium | step 1 |
| `3a754a1852` | Hanging facades published with no faces; the "hanging" test written twice and inconsistently (`gridmap` against `world_publication`) | medium/low | step 1 |
| `3ded9c8d33` wire (schema 29) | `touched_cells`, `height_profile`, `clip_bounds` and `removed_cells` on the shared wall geometry, plus ordinary walls publishing `construction_geometry`: they served only the deleted finite-shape path | invasive | step 2: remove (schema bump, SDKs regenerated) |
| `8c46839510` (roofs) | Roof checks in core: `base_tiles` footprint/eave validation, `gridmap` refusing elevation edits on roof tiles, and a **generic** "Tile changed during admission" refusal on every `set_tile`. The last one broke the existing nested-acceptance contract (`test_local_optical_inputs`, 2 failures). The footprint is also copied onto every slab. | medium, plus a regression | step 0: roof-keyed core checks removed; the roof helper's re-entrancy guard becomes an explicit `set_tile(require_empty=True)` precondition that its authoring call passes; physics untouched |
| range as a whole | 4 test failures left by the range (0 at `8c5ec8732`): the 2 above, `test_patch_fields` (`wall_base` not in the item field partition) and the public inventory (shaped walls missing) | regression | step 0: fixed |
| `4de434f5f4` (exterior faces) | The outer-face grant reads the objective world (`opposite not in world.tiles`) | low | listed |
| content (`world_prop_builders`, `mounted_props`, `interactive_props`) | Id special cases in shared builders; `place_wall_prop` duplicates three helpers; the turret edits its lever template after building it | medium (content) | listed |
| tests, wire consistency, tooling | No weakened tests (renames only). Schema 28/29/30 regenerated consistently. No engine import of devtools. | clean | none |

## Step 0: regressions and roof core (done first: they broke existing contracts)

- **Roof core checks:** both roof hunks in `gridmap.py` and the roof validation in `base_tiles` are removed.
  `set_tile(require_empty=True)` refuses a creation whose address was taken by a nested author during
  admission; `set_world_tile(require_empty=True)` passes it on. Default callers keep the nested-acceptance
  contract.
- **Roof ledger:** `test_roof_elevation_and_membership...` lost its two assertions on the removed core
  refusals. A roof's layout can go stale after an elevation edit, as it already does after a slab is removed
  (fold vector `w17`).
- **Inherited tests:** `wall_base` is recorded with the world look in `test_patch_fields`; the shaped walls
  are in the public inventory.

## Step 1: tall cliffs on shared parts (behaviour kept: the 16 witnesses in `tests/engine/test_cliff_surface_contacts.py` and `tests/player/test_cliff_surface_publication.py`)

- **One predicate:** "material outside its owner's storey" is defined once, on the placement, and used by the gridmap
  index and by publication.
- **One line query:** `boundary_surface_sight` stays as the single batched `lines_clear` over material samples (the same
  kernel as `volume_surface_sight`). It reads the front-wall occlusion from the store's settled optical edge words.
  Like `volume_surface_sight`, it returns the positions its lines read.
- **Shared evaluation:** sensory evaluates the samples through `route_sight` and `lit_view` (first surface, magical
  darkness, range and light as for every route) and the shared `reveals`. The copied evaluation goes.
- **Dependencies instead of forcing:** the `surface_keys` re-resolution of every surface on every settle is replaced by
  the returned read positions, as volume surfaces do.
- **Faces:** a facade seen through a material sample publishes the face it was seen from.

### Step 1 as built

- **Predicates:** `WorldObjectPlacement.material_leaves_storey` drives the gridmap index; `hangs_off_its_storey`
  drives publication. These are two different questions, each now defined once; the audit's "two disagreeing
  copies" were these two.
- **Shared rules:** `route_sight` takes one vertical distance per route (a single value as before for the field), and
  `lit_rows` names `lit_view`'s visibility rule; cliff samples go through both in one pass. Only samples whose lines
  can read obscurement are grouped per level, for their route lines. The reveal rule is one function, `_reveals`,
  for ordinary rows and samples.
- **Audit corrected:** Astra's inlined evaluation had not drifted for visibility. `lit_view`'s first-surface and
  magical-darkness branch only shapes surface rows, and a per-sample vertical distance is correct. What it lacked
  was being the shared code.
- **Front walls:** still read from the near column's own side index, once per target. The store's edge words
  merge both sides of an edge and cannot tell the front wall from the cliff behind it.
- **Forcing:** scoped to the surfaces inside each settled view's window, instead of every surface on the map. Full
  dependency tracking (the cells each sample's line reads) remains a follow-up.
- **Faces:** a hanging facade still publishes with no faces, as before. Carrying the observer's side needs a
  publication signature change, which is listed as open.
- **Cost:** `devtools/bench_cliff_contacts.py`, ten interleaved pairs against `a848912fc`, both within noise.

  | Scene | `a848912fc` median | rework median | rework slower in |
  |---|---|---|---|
  | six ordinary walls | 1.415 ms | 1.435 ms | 6 of 10 pairs |
  | six H8 cliffs | 1.829 ms | 1.763 ms | 5 of 10 pairs |

  Two earlier versions of this rework were 26% and then 9.5% slower on cliffs. They were fixed by the one-pass
  samples and by reading front walls once per target.

## Step 2: the schema-29 shaped-wall wire

Remove the fields that only the deleted filter used, with a schema bump and regenerated SDKs (Python, TypeScript,
schema, ledger and fold vectors):
- `touched_cells`;
- `height_profile`, `clip_bounds` and `removed_cells` on the wall geometry;
- ordinary walls publishing `construction_geometry`.

Shaped walls become plain content: id, material, height and lining, drawn by their artwork. Spell walls keep their
geometry.

### Step 2 as built

- **Engine:** the schema-29 model hunks of `3ded9c8d33` are reversed (`base_item`, `base_block`,
  `presentation_geometry`, `facts`, `world_columns`, `world_placement`), and `wall_geometry.py` is back to its
  pre-commit text. Shaped-wall profiles are content: name, material, highest top, lining and mounting, with no
  geometry.
- **Wire:** schema 31. `devtools/export_player_protocol.py`, then `generate_player_python.py` (with the user's
  `datamodel-codegen`) and `sdk/player-typescript/tools/generate.mjs` (with the main checkout's `node_modules`
  linked in, uncommitted). The schema diff is exactly the four fields plus the version. The `w16` fold vector and
  its generator are removed. The TypeScript SDK tests pass, 96 of 96.
- **Docs:** the protocol README has a schema 31 note. Astra's wall handoff is marked superseded. The content
  catalogue tooling describes cell-filling walls.

## Reviewers (AGENTS.md)

- **Anti-slop:** behaviour kept for cliffs, proved by the existing witnesses. No new path, no copied evaluation, no
  forced recompute. Anything removed is listed.
- **Anti-OOP:** placement facts stay data; no new classes or wrappers.
- **Plan tracker:** checks each commit against this plan.

## Open items for the human (not done here)

1. **Cliff samples, dependencies:** each sample's line should register the cells it reads, as volume surfaces do.
   Until then, the surfaces inside each settled view's window are re-resolved on every settle; this is scoped, not
   removed. The cliff path costs about 5% more than Astra's inlined version on `bench_cliff_contacts`.
2. **Faces of hanging facades:** a facade seen only through material samples publishes with no faces (unchanged).
   Choosing the face toward the observer needs `observed_faces` to see observer positions, which is a publication
   signature change.
3. **Vertical lines inside one column:** they read floors only in the one kernel, so a centre solid in that column
   does not stop them. This holds for every centre solid, not only shaped walls.
4. **Exterior faces (`4de434f5f4`):** the outer-face grant reads the objective world (`opposite not in
   world.tiles`), so a seat can infer that an unseen support exists. Low severity.
5. **Roof layout:** the full footprint is copied onto every slab and goes stale after edits by design (`w17`).
6. **Content tidiness:** item-id special cases in shared builders (`wall_rack` with the `compact_tools` look,
   `wall_candle`, `wall_shelves`); `place_wall_prop` duplicates the dedicated rack, cresset and pump helpers; the
   turret edits its lever template after building it; the cage roof slab has no owner link.
7. **All cliffs as sense objects:** every cliff and embankment now enters each observer's contact table
   (`include_in_senses_objects=True`), including short ones. Their cost is not measured separately; ordinary-wall
   scenes are unchanged.
8. **Front walls before a cliff:** these are read once per target through the near column's side index
   (`get_boundary_structure().blocked_channels`), not through the store's edge words as step 1 first asked. Edge
   words merge both sides of an edge and cannot tell the front wall from the cliff behind it.
