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
| Transfers share the line rule | `flight_barriers_clear` counts touching a corner as crossing; the line walk passes a corner with one open bridge (review 3) | Step 4: a transfer is one engine query |
| The banded kernel is slower only per step | It builds over the union of every floor's box and scans whole support arrays: one remote support makes a local 4 ft light 0.41 → 7.79 ms (review 4) | Step 3 bounds preparation and settles edges at write time |
| Both line paths read `line_steps` (study B) | The field kernel has its own vectorised arithmetic | Share the formulas, not the scalar walk (step 3) |
| Deletions D, E, G, H are free | Untested | Each gets an equivalence and a cost check (step 8) |

Measured on this branch before any change (one process per sample, 2 samples, `xyz_kernel_timing` cases, every
request forced onto the banded kernel vs today's choice): sight crypt 13 → 24 ms, workshop 13 → 23 ms, effect crypt
15 → 26 ms, Wall of Stone cast crypt 40 → 46 ms; open floor **71 → 44 ms (faster)**; exercise map unchanged. Same
cell counts in every case. Two samples, preparation not split from traversal: this says only that the slowdown is
not uniform (one map faster), so it is not the route-and-height method itself; step 3 splits the two before
designing against either.

## Progress (31 October)

Steps 1-9 are committed on `feature/opus-ishatmyself` (`6a958ac47` to `665ff3e3f`), with the fixes from Astra's
in-progress review and the tracker's two passes, and the senses audit's second geometry folded into the engine.
What stayed or changed against the steps below is in the [status](../XYZ_STATUS_2026-10-30.md#one-path-cleanup-31-october-featureopus-ishatmyself):
transfers read a store of the requester's barriers in the bands the body occupies rather than a shared body channel
(a subjective query reads only the barriers its actor knows). After Astra's full scan (`87a7ccb43` to `029d0b61e`):
the line store is laid out for the read (per band and cell, the entry bit of each step and the stop of the cell a
step leaves, side by side) and every line of every origin is read in one pass, with no per-call preparation; cloud
tops are granted by `lines_clear` and their lower planes come from the store's band words (step 5); the full scan's
seven findings are fixed. Step 10: [handoff](../XYZ_ONE_PATH_HANDOFF_2026-10-31.md).

## The one rule per question

| Question | Owner (after) | Consumers that must ask it |
|---|---|---|
| What a line from a source height reaches, per channel (optical, propagation, body) | the line engine (step 3): one store of blocking bits, one batched query | sight, effects, light, transfers (body channel at the carried band), volume surfaces |
| One pair's line, per access (hand, weapon, projectile; deflection point) | `_walk_line` over the engine's store and formulas | reach, shots, missile interception |
| Band arithmetic (line steps, the 6 ft sample, the carried band) | `layered_sight.py`, written for ints and arrays | the engine, `_walk_line`, body bands |
| Band(s) a moving body occupies | `body_bands(start, end, arc)` in `layered_sight.py`: along the ground its own bands, on a direct arc the carried band of the higher 6 ft sample | spell walls (`wall_contact`, `wall_crossing_cells`; Stone, Ice, Force, Forcecage, Wind Wall, fields), Frigid Air entry and damage contact, `_band_crossing_blocks`, transfer admission |
| What a blast touches | `area_object_contacts` on the existing storey (Z, Z+1) and `_center_blocks_at` | AoE damage |
| How much of a cloud's top is seen, and what invalidates it | GridMap, from the store (step 5) | `sensory.py` upper surfaces, publication |
| Which cells a walker reaches | one search (step 7) | movement, AI, Choices |

## Steps

Each step: the reproduction as a test first (it fails), the fix in the owner, consumers moved, the old code deleted,
focused tests and parity batches. One commit per step, titled with exactly what it does. The full suite runs once on
the integrated branch before Astra's second look (review: avoids seven 27-minute runs).

**Cost is a design property, not a race against the old code.** Base is itself slow in places, so "no slower than
base" proves little. Each owner states its cost model (what its work grows with) and is checked against it: a
query's work grows with its own window, its bands and the targets in reach, never with the map's size, floor count or
remote content; a write's work grows with the cells it changes. The qualification harness (same workload,
reference `a6a84cd14`, same acceptance rule) still runs on the integrated branch to catch regressions, not to set
targets.

1. **Reproductions as tests** (done, `6a958ac47`): Frigid Air flight damage, the glass corner, cloud tops under a
   ceiling, the raised prop with and without a remote floor; strict expected failures until their step lands.
2. **Body band, one function.** `body_bands(start, end, arc)` in `layered_sight.py`. The move kind is a fact of the
   move, written by the move commit onto the `SpatialChangeEvent` it emits (`arc`: true for a direct arc, flight or
   jump; pushes, falls and walking are along the ground), so the hazard reads it with no parent lookup or type check
   (the field is internal: `SpatialChangeEvent` is not in the public schema). `blocks_crossing_between` and
   `wall_contact` take `arc` instead of endpoints lifted to a fake height; `wall_support_path_contact` reads the bands
   from `body_bands`; `_band_crossing_blocks` and `spatial_crossing_allows` stop choosing bands themselves. Same-floor
   walking unchanged. Cost: unchanged (same calls, one band range computed once per segment).
3. **The line engine: one store of blocking facts, one batched query.** The algorithm stays the route-and-height
   one (the banded kernel's core): gather the targets in reach, read their precomputed XY routes, compute every
   crossing's and centre's height band in one array operation, gather the blocking bits of those cells in those
   bands, apply the one corner rule (a corner passes through either open bridge) and the floor crossings, reduce
   each line to clear/blocked. What changes is the work around it:
   - **Store:** per channel (optical, propagation, body) one array over the transit box and the band range: per
     band and cell the eight entry bits (`crossing_layers`: entering by each step is blocked, the corner rule folded
     in) and the centre stop (ground void included). A write records the box it changed; the next query first
     refreshes the recorded boxes (settle their structured edges, recompute their entry bits, a one-cell margin),
     so a bulk write (a map build) pays once, and a query then only gathers. No whole-map rebuild, no per-call
     preparation. One producer: the refresh; a test compares the store after random writes with one refreshed
     over the whole box. Prototype (scratch, not committed): window-bounded inputs plus one batched traversal per
     group give 0 mismatches against today's kernels on every origin of crypt and exercise (sight and effects, 6 ft
     and 4 ft); rebuilding the inputs per call costs 0.2-0.7 ms per origin, which is why the store keeps them.
     With a ready store, one byte of entry bits per band and cell, and route geometry (cell offsets, entry masks,
     crossing and centre fractions, padding biases) kept per radius beside the route table, traversal per origin:
     crypt 0.08-0.09 ms (today 0.077 at 6 ft, 0.156 at 4 ft), open floor 0.105 ms (0.079 / 0.18), exercise
     0.28-0.31 ms (0.41-0.47); 0 mismatches on all three maps. The open floor at 6 ft is the one case still slower
     than the one-band kernel (+33%); it is worked on inside the one engine, not by keeping the other.
   - **Edge answers settled at write time** for the cells a write touches, so a query never calls a Python predicate
     per edge. The global crossing owner goes (`_global_crossing_owners`, the full settle at `gridmap.py:5455`, `:5690`,
     `:5703`): the default `crossing_channels` declares nothing (today `None` makes every `WallFieldZone` and
     undeclared condition global, so one Blade Barrier unsettles every edge on the map); a condition whose predicate
     can block declares its channels (architecture test). Requester-dependent walls (Wind Wall, warding auras) stay
     per-requester predicates over the owners near the segment, as now.
   - **Query reads only its window:** targets from the support chunks inside the reach box, bits from the chunks
     and bands its lines span.
   - **Traversal arithmetic in the route table.** Profiled (crypt, no writes, so no preparation): the banded
     query's time is its own per-request arithmetic, 0.17 ms per origin against the one-band kernel's 0.085 ms;
     the crossing and centre fractions depend only on the route's shape, yet are recomputed per request. The kept
     route table carries each step's crossing fraction and clamped centre fraction (exact integer ratios), so per
     request a step's band is one multiply-add and one floor division, then the bit gathers.
   - **One formula module** for the step fractions, bands and corner bridges, written for arrays; `_walk_line` reads
     the same store and formulas for its one line.
   - Then `_compute_directional_fovs`, `_solve_directional_group`, `_one_plane_window`, the choice in `_line_fovs`,
     `_banded_geometry` and its cache are deleted.
   - **Cost checks:** Astra's case (a local 4 ft light with and without a remote support: equal), a local door toggle
     (work in the door's chunks only), per-origin cost against window size on the kernel maps, a Blade Barrier on the
     map (queries away from it do no extra work), the Wall of Stone cast with 4 ft torches (write cost in the wall's
     chunks). Preparation and traversal timed separately.
4. **Transfers are one engine query.** A transfer is: the landing is seen (the optical field, which carries slabs),
   and the body channel's line at the carried band is clear of see-through barriers (glass, force walls; opaque
   ones stop the sight line: the human's rule "can I see it and there is no glass/forcewall in the middle"; the
   first wording here, "see-through ones included", widened it to every barrier and was corrected on 31 October), and no requester-dependent wall stops the body (`_owners_clear`). Batched over all landings.
   `flight_barriers_clear`, `_barriers_passed`, `_body_passage_clear`'s rectangles and the `clear_floors` switch
   (`gridmap.py:3109`) are deleted. Glass-corner test passes. Cost: one batched query per take-off, like sight.
5. **Volume surfaces from the store.** The grant, its planes and its invalidation set move into GridMap: the eye at
   the observer's 6 ft sample, boundary tops from the band words of every band the lines pass (not placement
   heights), and the floor above as a ceiling; a cell is granted only where part of its surface lies between the
   lower planes and the ceiling; its dependencies are the cells and bands those lines read, so a new ceiling
   invalidates it. Contract unchanged (`VolumeSurfaceSight.lower_height_planes`); no whole-cell grant from one
   visible point. Senses only call it. Cost: per observer, the cloud cells in its window.
6. **Area contacts, one rule.** The existing storey of a support (bands Z and Z+1, as `_storey_edge_blocks` and
   `connected_propagation_positions` use): a blast reaching a cell touches the centre objects and both sides'
   boundary objects of its edges in those bands, and stops where `_center_blocks_at` says the cell blocks. No floor
   count. The raised-prop test expects the same answer on both maps (prop at band 2: not touched); door and breach
   tests unchanged; the dropped neighbour-tile requirement and contribution filter are recorded in the ledger.
7. **One walking search.** `_search_stacked_paths` is bounded first (levels the query can reach, the connector box
   instead of the whole bounds at `:5954`, per-level arrays only for those levels), then `_search_paths` is deleted;
   the path cache keeps its read box with connectors present (`:5809`).
8. **Remaining floor-count branches and map-wide switches:** spell-wall candidates `gridmap.py:2834`, object contacts
   `:3763, :3796, :3868`, senses `sensory.py:2637, :2668` (band membership moves to GridMap, not computed in Senses),
   tremorsense `:7311` (keeps its meaning, connected spread), `_local_crossing_owners_present()` in the map build;
   the stale docstring at `:7262`. Each with an equivalence check on the catalog's one-floor maps.
9. **Legacy boundary hint fields.** Reader audit across backend, Python SDK, TypeScript SDK and the client (read
   only). No readers: removed. Readers: kept and recorded as a protocol item; not removed here.
10. **Status, ledger, study and handoff** updated; full suite; qualification table; hand to Astra. The uncommitted S4
   corner oracle (`tests/line_oracle.py`) is not part of this plan and stays out of its commits.


If a cost check fails, the step stops with the numbers; no second path is kept to pass it.

## Reviewers (AGENTS.md)

- **Anti-slop:** one authoritative owner per rule; consumers never compute their own geometry, heights or bands;
  no branch on global map facts (floor count, map shape, "flat"); selecting work by the data a request actually
  touches (its box, its bands) is allowed only inside the owner and only with answers proven equal; every claim of
  equal behaviour or lower cost carries its check; commit titles say exactly what was built.
- **Anti-OOP:** systems over data (GridMap tables, the kernel, plain functions in `wall_geometry`); no solver or
  adapter hierarchy, no wrappers, no type checks or getattr to dispatch.
- **Plan tracker:** a sub-agent checks each commit against this plan and the reviewers above, and stops the
  executor when it drifts into side details or adds a path.
