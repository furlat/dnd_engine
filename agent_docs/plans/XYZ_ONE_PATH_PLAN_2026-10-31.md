# One rule, one owner (31 October)

Branch `feature/opus-ishatmyself` from `a6a84cd14`. Goal: every XYZ question (what a line reaches, which band a
moving body is in, which corner a crossing may pass, what a blast touches, how much of a cloud is seen, which cells a
walker reaches) has **one owner that decides it**, every consumer asks that owner, and the owner is fast. The
executor built these paths and owns every decision here. Inputs: [the duplication study](../research/XYZ_DUPLICATION_STUDY_2026-10-31.md)
and Astra's [independent review](../XYZ_ONE_PATH_REVIEW_2026-10-31.md), whose five reproductions and seven
corrections are all accepted.

## What the review changed

| Earlier claim | Fact | Now |
|---|---|---|
| Flat-map blasts ignore doors (study F) | They collect edge contributions; `test_object_attack_geometry_damage.py:142` covers it | The real switch is raised material: the many-floor branch reads only the blast's band, the flat one every band (review 5) |
| Fallback 1 is a walking detail | Frigid Air's entry admission and damage contact use the old every-band span while transfer admission uses the carried band: an admitted flight takes 20 cold damage (review 1) | Body band is one rule with every consumer (step 2) |
| Volume tops are a low-priority fallback | Live bypass: eye at support height, its own floor only, no slabs; grants survive an opaque ceiling (review 2) | Step 5, keeping the client's `lower_height_planes` |
| Transfers share the line rule | `flight_barriers_clear` counts touching a corner as crossing; the line walk passes a corner with one open bridge (review 3) | Step 3 |
| The banded kernel is slower only per step | It builds over the union of every floor's box and scans whole support arrays: one remote support makes a local 4 ft light 0.41 → 7.79 ms (review 4) | Step 6 bounds preparation first |
| Both line paths read `line_steps` (study B) | The field kernel has its own vectorised arithmetic | Share the formulas, not the scalar walk (step 6) |
| Deletions D, E, G, H are free | Untested | Each gets an equivalence and a cost check (step 8) |

Measured on this branch before any change (one process per sample, 2 samples, `xyz_kernel_timing` cases, every
request forced onto the banded kernel vs today's choice): sight crypt 13 → 24 ms, workshop 13 → 23 ms, effect crypt
15 → 26 ms, Wall of Stone cast crypt 40 → 46 ms; open floor **71 → 44 ms (faster)**; exercise map unchanged. Same
cell counts in every case. So the banded traversal is not slower in itself; the cost is in what it prepares and scans.

## The one rule per question

| Question | Owner (after) | Consumers that must ask it |
|---|---|---|
| What a line from a source height reaches | `_line_fovs` → one kernel (`banded_visibility`) | sight, effects, light, `raycast_clear`'s field users, volume surfaces' blockers |
| One pair's line, per access | `_walk_line` over `line_steps` | reach, shots, missile interception, transfers' see-through barriers and pushes (step 3) |
| Band arithmetic of a line step | one formula used by `line_steps` and the kernel (works on ints and arrays) | both of the above |
| Band(s) a moving body occupies | one function in `wall_geometry`: a ground move (walk, push, connector) in its own bands; a direct arc (`MovementTrajectory.DIRECT_ARC`: flight, jump, throw) in the carried band of the higher 6 ft sample | transfer admission (`_owners_clear`, barriers), spell-wall movement (`wall_crossing_cells`, Wind Wall), hazard entry (`FrigidAirZone.admits_occupancy_transition`), damage contact |
| What a blast touches | `area_object_contacts`, one rule (step 4) | AoE damage |
| How much of a cloud's top is seen | volume-surface planes built from the line rule's blockers (step 5) | `sensory.py` upper surfaces, publication |
| Which cells a walker reaches | one search (step 7) | movement, AI, Choices |

## Steps

Each step: the reproduction as a test first (it fails), the fix in the owner, consumers moved, the old code deleted,
focused tests and parity batches, a timing check on the lanes it touches. One commit per step, titled with exactly
what it does. The full suite runs once on the integrated branch before Astra's second look (review: avoids seven
27-minute runs). Timing gates use the qualification harness with the same workload, reference (`a6a84cd14`) and
acceptance rule (median delta over base spread and over 5%).

1. **Reproductions as tests** (HOW_TO_TEST.md: observable results at public boundaries): Frigid Air flight damage,
   cloud grants under a ceiling, the glass corner (sight, BODY reach and transfer agree), the raised prop with and
   without a remote floor, and Astra's cost case kept as a timing probe (not a test). Expected failures until their
   step lands.
2. **Body band, one function.** `wall_support_path_contact`'s every-band span is deleted. Admission and hazard read
   the same band: the spatial change's parent `StepMovementEvent.trajectory` gives the move kind, the function gives
   the band, and `_owners_clear`, `wall_crossing_cells`, Wind Wall, Frigid Air entry and damage contact all call it.
   Ground moves answer as today (same-floor walking is unchanged).
3. **Transfer corners.** See-through barriers on a transfer and pushes are read by `_walk_line` with BODY access in
   the band from step 2, so the corner rule is the line rule's; `flight_barriers_clear` is deleted. The glass-corner
   test passes for sight, reach and transfer alike.
4. **Area contacts, one rule.** A blast reaching a cell touches the centre objects and the boundary objects on its
   edges in that cell's storey: the bands from its support up to the next support above in that column (no support
   above: every band). It stops at blocking cells. The rule depends on the column, never on the map's floor count:
   the raised prop is touched on both maps of review 5, door and breach tests unchanged. The floor-count branch is
   deleted.
5. **Volume surfaces.** `upper_volume_sight_planes` is rebuilt on the line rule's facts: the eye at the observer's
   6 ft sample, boundary tops crossed on every band the lines pass, and the slab above: a cell is granted only where
   part of its surface lies between the lower planes and the lowest stop above (ceiling). Output contract unchanged
   (`VolumeSurfaceSight.lower_height_planes` for client clipping); no whole-cell grant from one visible point.
6. **One line kernel, bounded.** (a) Time preparation and traversal separately: kernel lanes, a local door toggle,
   Astra's 4 ft light with a remote support. (b) Preparation is bounded: built per request group over the box of its
   windows and the bands its lines span, edges settled only there, and kept per band with local updates on a write
   instead of a whole-map rebuild per revision; targets collected inside the reach box, not from whole support
   arrays. (c) The step band formula shared with `line_steps`. (d) Then `_compute_directional_fovs`,
   `_solve_directional_group`, `_one_plane_window` and the choice in `_line_fovs` are deleted. Gate: every kernel
   lane, the door toggle, Astra's case (local cost independent of remote supports), every Gallery lane, and the Wall
   of Stone cast at or under base with 4 ft torches.
7. **One walking search.** `_search_paths` is deleted after proving `_search_stacked_paths` reads only the floors
   and box the query reaches (no whole-map read on flat queries). Gate: flat walking lanes at base.
8. **Remaining floor-count branches** (spell-wall candidates `gridmap.py:2834`, object contacts `:3763, :3796,
   :3868`, senses `sensory.py:2637, :2668`, tremorsense `gridmap.py:7311`): each deleted with an equivalence check
   on the catalog's one-floor maps and a cost check on the lanes that call it; tremorsense keeps its own meaning
   (connected spread, not a line).
9. **Legacy boundary hint fields.** Reader audit across backend, Python SDK, TypeScript SDK and the client (read
   only). No readers: removed. Readers: kept and recorded as a protocol item for the human; not removed here.
10. **Status, ledger, study and handoff** updated; full suite; timing table; hand to Astra.

If a gate fails, the step stops with the numbers; no second path is kept to pass it.

## Reviewers (AGENTS.md)

- **Anti-slop:** one authoritative owner per rule; consumers never compute their own geometry, heights or bands;
  no branch on global map facts (floor count, map shape, "flat"); selecting work by the data a request actually
  touches (its box, its bands) is allowed only inside the owner and only with answers proven equal; every claim of
  equal behaviour or lower cost carries its check; commit titles say exactly what was built.
- **Anti-OOP:** systems over data (GridMap tables, the kernel, plain functions in `wall_geometry`); no solver or
  adapter hierarchy, no wrappers, no type checks or getattr to dispatch.
- **Plan tracker:** a sub-agent checks each commit against this plan and the reviewers above, and stops the
  executor when it drifts into side details or adds a path.
