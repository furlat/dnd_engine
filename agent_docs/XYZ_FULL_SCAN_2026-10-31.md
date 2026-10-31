# XYZ consolidation: full follow-up scan, 31 October 2026

## Follow-up through 1eb41f062

A further working-copy rewrite in `gridmap.py` and `layered_sight.py` appeared during this pass. I captured and tested it separately. The measurements under “Sight startup and ordinary queries” apply to the committed version. The table immediately below covers the newer rewrite.

### Newest working copy

It replaces the per-viewer scratch frames with a map-owned table of entry directions and preceding-cell stops. The field solver gathers directly from that table. The same **375 tests passed** on this snapshot, and the same 9,080 route cases matched the previous outputs. The real Fog Cloud cast with doors overhead still lost all six surfaces. Navigation did not change in this rewrite.

| Work measured | Branch base `a6a84cd14` | Committed `1eb41f062` | New map-owned table |
| --- | ---: | ---: | ---: |
| Crypt, warmed field CPU ms/viewer | 0.079–0.080 | 0.122–0.130 | **0.079–0.098** |
| Stacked exercise, warmed field CPU ms/viewer | 0.399–0.401 | 0.511–0.545 | **0.401–0.442** |
| Crypt, bytes allocated for the optical map table | — | 25,740 | **605,682** |
| Stacked exercise, bytes allocated for the optical map table | — | 151,368 | **2,269,778** |

Every sampled field contained the same cells. Warm reads improved on both maps. The newer layout spends persistent memory per map and channel on nine direction slots and padded rows. The byte counts sum the optical table's NumPy array sizes, while the RSS measurement below covers the process. In paired runs, the radius-80 obscurement component on the rewrite took 0.72–1.08 ms on one floor and 1.87–2.80 ms across four levels, against 0.66–0.67 and 1.77–1.96 ms on the committed implementation. These component timings are noisier than the field timings and do not establish a whole-game slowdown.

The first query still builds the complete geometry and direction tables. On the same two-support test the new version took **115.27 ms median CPU** across three fresh processes, against 4.80 ms at `689a6c0f4`. RSS immediately after the first query was **87–97 MiB** above its pre-query level, with a **120–128 MiB** increase in peak RSS. This measures initialization and temporary allocation as well as the kept data. It does not indicate growth on every turn.

I tested the pending changes to `sensory.py`, `view.py` and `layered_sight.py` in a separate copy of `3c18cf9ec`. Those three files match the subsequently committed `1eb41f062`. **375 focused tests passed**, including the XYZ encounter, the scalar line oracle, transfers, navigation, senses settlement and clouds. The working copy also contained a test-only corner oracle. Its new functions have no callers outside that file. The untracked files were this review and two Triskelion documents.

The pending sensory change gave identical route cells, obscurement bits and preceding cells for **9,080 target cases** against its immediate parent. Cases included level, rising and falling lines, negative Z and offsets out to radius 80. On a warmed radius-80 batch of 1,800 targets, the CPU cost of assembling and combining obscurement rows fell from **1.00 to 0.51 ms** on the same floor and **2.33 to 1.66 ms** across four levels. The sampled change keeps the shared line geometry.

The original four reproductions have improved. The one-tile roof now leaves the cloud visible. After 1,000 door toggles, the idle propagation channel retains zero update records and the queried optical channel holds two. Twenty disabled stairways leave a five-foot walk at one plane and 17 cost entries. Listing 1,600 destination coordinates now takes 0.044 ms against 0.043 ms at the branch base.

### A door overhead still hides the cloud below

I reproduced this in the published senses of a real Fog Cloud cast. With a ground wall between the observer and the cloud, six upper cloud cells are visible. Adding floor supports 40 feet overhead leaves all six visible. Placing closed doors on those upper supports removes all six, including after a full senses refresh. A separate call to the common optical solver still sees the cloud top below the upper door. `GridMap._boundary_shadow_planes` collects providers on every floor, then projects a shadow from each wall's top without requiring the viewing line to intersect its occupied height. This clipping calculation can veto the common solver's answer. See [the clipping calculation](../dnd/core/gridmap.py#L5421).

There is a second partial-visibility case. Put a radius-25-foot sphere at X=6, a ground door at X=8 facing east and a 15-foot ceiling over the scene. At cell X=10 the tallest part of the sphere is behind the ceiling. In the same cell, the sphere's surface at X=10.25 is about 13.2 feet high, above the door's projected shadow and below the ceiling. The current calculation rejects the whole cell when the line to its tallest part fails. This misses the partially exposed surface described in step 5. See [the top sample](../dnd/core/gridmap.py#L5395) and [step 5](plans/XYZ_ONE_PATH_PLAN_2026-10-31.md).

### Sight startup and ordinary queries still cost more

Building the whole radius-80 route tables on first use reintroduces a fixed startup cost. In three alternating fresh processes per revision, the first sight query on a map with two supports 30 cells apart had median CPU time **4.80 ms at `689a6c0f4` and 133.84 ms at `1eb41f062`**. Both returned the same two supports. On the new code, process RSS rose **55–57 MiB** over the call and the increase in peak RSS was **150–152 MiB**. The caches start empty here. This cost is paid once per process. See [route geometry construction](../dnd/core/layered_sight.py#L126) and [route code construction](../dnd/core/layered_sight.py#L298).

| Fresh field at radius 10 with warmed geometry | Branch base `a6a84cd14` | Previous review `689a6c0f4` | Current `1eb41f062` |
| --- | ---: | ---: | ---: |
| Crypt, CPU ms/viewer | 0.079–0.080 | 0.096–0.099 | 0.122–0.124 |
| Stacked exercise, CPU ms/viewer | 0.399–0.401 | 0.394–0.398 | 0.511–0.540 |

These are 24 sampled viewers per map, with the final FOV result cache cleared for each call. Each process measured five sweeps after warm-up. The ranges cover two processes per revision in mirrored run order. The actual fields matched across all three revisions. Timing the current frame builder separately on the same workload cost **0.025 ms/viewer on the Crypt and 0.117 ms/viewer on the exercise**. It allocates two scratch arrays per origin with an average combined size of 203 KiB and 996 KiB respectively on those maps. This measures a specific contributor to the warm regression. See [the frame builder](../dnd/core/layered_sight.py#L244).

### Listing coordinates recovered, but materializing paths regressed

The movement menu calls `destination_path` inside its destination loop. That call now sorts plane offsets and builds NumPy lookup arrays just to decode **one** coordinate. On a tree path it runs the decoder again on the short predecessor chain. The batched destination-list benchmark skips both costs. See [the decoder](../dnd/core/navigation.py#L166), [the path call](../dnd/core/navigation.py#L329) and [the menu caller](../dnd/entity.py#L6785).

I built a real 13×13 ground map and requested a walk with a six-cell movement budget. The 169 resulting paths were identical at all revisions.

| CPU ms for all 169 paths | Branch base | Previous review | Current |
| --- | ---: | ---: | ---: |
| One `destination_path` call per menu entry | 0.114–0.115 | 0.184–0.185 | **2.299–2.346** |
| `route_items` over the whole tree | 0.116–0.119 | 0.189–0.190 | **1.190–1.234** |

Each number is the median of 13 reconstructions in a fresh process. This measures the path component a caller uses, rather than the entire movement menu. The review ran focused tests and the measurements above. A full suite and game-performance matrix on this commit are outside those results.

## Earlier review through 689a6c0f4

Reviewed `feature/opus-ishatmyself`, changes since its `a6a84cd14` base and the previous in-progress review. The branch advanced during this review: the reproducible checks first used a frozen export of `0c67be257`, then the updated `layered_sight.py` subsequently committed as `689a6c0f4`. No production code, tests, branches or commits were changed by this review. Diagnostic scripts and exports are outside the repository under `/tmp/xyz-review4-*` and `/tmp/xyz_review4_*`.

The code is substantially more consolidated. It is not yet clean enough to call the work finished. Four current findings remain below: a separate cloud-occlusion rule, growing deferred-update metadata, walking preparation that includes unusable stairs, and an avoidable destination-conversion slowdown. An additional crash found during the scan was fixed in the latest commit; it is recorded separately, not reported as still open.

## What improved

- Sight, light and propagation fields call one `lines_clear` kernel over `LineStore`. The former directional/banded/shadowcasting method selection and geometry rebuild are gone.
- `cells_between`, `line_steps` and the field kernel consume common route geometry. Scalar access checks still need their own readers for contact permissions, but do not invent another stepping algorithm.
- There is one walking search and one representation for its floor planes. Breadth-first versus weighted queue selection serves different costs inside that search; it is not another XYZ rule.
- Movement publication carries its trajectory. The focused tests now cover high flight, low flight, telekinesis and teleportation through residual cold air, and all pass.
- Transfers use the common corner rule, and area contacts no longer switch semantics when an unrelated floor exists.
- The new core consists of data containers and functions. I found no new solver hierarchy, `getattr` dispatch or late-import workaround in this change. Dependency, source-model hygiene and crossing-declaration checks pass.

The remaining scalar reads, incremental settlements and requester-dependent barrier preparation are not automatically duplicate implementations. They answer different access questions or update existing results. The cloud exception below is different: it independently decides whether intervening floors hide a surface, and gives a contradictory answer.

## Current findings

### 1. P2 — Cloud tops still use a separate, incorrect ceiling rule

Location: `dnd/core/gridmap.py:5387–5395`, `volume_surface_sight`, with `_boundary_shadow_planes` immediately below it.

The function picks the lowest support above the observer's floor **anywhere along the XY route**, then clips the cloud's visible top to that height. It does not test whether the ray actually crosses that floor at the floor's XY position. It also treats these supports as ceilings without consulting the optical transparency used by the common slab checker.

Reproduction on the reviewed production code:

- Ground rectangle: origin `(0, 0, 0)`, cloud footprint target `(10, 0, 0)`.
- Closed standard door on the east edge of `(2, 0, 0)`.
- Sphere centered at `(10, 0, 0)`, radius 30 feet.
- Compare no upper floor with exactly one roof tile at `(0, 0, 2)`, directly above the observer.

| Result | No roof | One roof tile above observer |
| --- | --- | --- |
| `volume_surface_sight` grants the upper surface | Yes | **No** |
| Common `lines_clear`, from the 6-foot eye to the 30-foot cloud top, including the same floors | Yes | **Yes** |

The second answer is physically consistent with the chosen line rule: at the edge of the one-tile roof, the rising line is still below its 10-foot height; it leaves the roof before reaching that height. The roof cannot cap the entire distant cloud.

The plan promised volume surfaces from the store. Moving the old plane calculation into GridMap did not accomplish that. Its placement-height scans and corner tests also remain separate from the band's blocking data. Retain the client's partial-surface clipping output, but floor occlusion needs the common crossing rule. Do not replace this with another whole-route minimum-height shortcut.

### 2. P2 — Deferred geometry updates grow when a channel is not queried

Locations: `dnd/core/gridmap.py:1069`, `:1116`, `:5605–5619`.

Both transit writes and structured-edge writes append `(box, set())` records to `_line_dirty`. Deduplication happens only when that channel's `_line_store` is requested. Even a channel with no allocated line store collects every write, although its first query discards that history and builds from current data.

Reproduction: a fixed 6×6 ground map, one door, alternate opening/closing, query sight after each change, do not cast a propagation spell. Nothing is added to the world.

| Door changes | Pending optical records | Pending propagation records | Approximate retained record/container bytes |
| --- | --- | --- | --- |
| 0 | 1 | 2 | 1,208 |
| 100 | 2 | 102 | 36,784 |
| 500 | 2 | 502 | 177,680 |
| 1,000 | 2 | 1,002 | 354,320 |

The byte count sums the lists, record tuples, boxes and sets; it is not process RSS or the entire object graph. The linear retained-record growth itself is decisive. The memory work required a fixed world's retained state to stop growing with repeated activity. A later query may compact or discard the backlog, but an idle channel has no bound before then.

Dirty state should summarize outstanding spatial changes rather than preserve a write history. In particular, a nonexistent derived store does not need an invalidation record for every change.

### 3. P2 — Unusable stairs expand walking preparation beyond the budget

Location: `dnd/core/gridmap.py:5979–5991`, `_search_extent`.

The extent calculation visits all connectors whose endpoint enters its growing box/level set. It does not check `enabled`, connector kind, direction, current support identity, action requirement or remaining movement cost before expanding around both ends. Each new endpoint receives the original full budget. The actual search later rejects unusable connectors, but it has already allocated and prepared their planes. Merely encountering such a connector also selects the weighted search instead of the unit-cost breadth-first search.

Reproduction:

- A 5-foot walking budget at `(0, 0, 0)`.
- Supports on 21 levels, with endpoints alternating X=0 and X=1 at Z=0,2,…,40.
- Add 20 cardinal-adjacent stair connectors joining those supports, each **disabled** and costing 30 feet.

| Walking result/preparation | Before connectors | After disabled connectors |
| --- | --- | --- |
| Reachable destinations | 4 | 4 |
| Prepared planes | 1 | **21** |
| Cost-array entries | 17 | **421** |

This is not a route-admission bug: the actor still cannot take the stairs. It is unnecessary preparation, and contradicts the status claim that only reachable stairs expand the search. Filter impossible links before expanding and account for the movement that remains. Keep the existing zero-cost and exact-foot connector cases intact.

### 4. P2 — Destination conversion lost vectorization

Locations: `dnd/core/navigation.py:166–172`, `:286–289`.

`route_destinations` now calls `_position` for every destination. `_position` scans the plane-offset dictionary for every cell. The previous flat implementation calculated all X/Y coordinates with array arithmetic. A common XYZ representation is useful; converting every coordinate through a Python dictionary loop is not required by that representation.

Independent diagnostic timing, same Python environment and destination arrays, old function from `a6a84cd14` versus current function, identical outputs. Nine interleaved batches of 100 calls; medians per call:

| Destinations | Previous flat conversion | Current conversion |
| --- | --- | --- |
| 169 | 0.00685 ms | 0.02347 ms |
| 1,600 | 0.04320 ms | 0.24319 ms |

These are **only destination-conversion costs**, not whole Choices or turn timings. They identify a real extra cost but do not explain all reported regressions. Multiple planes add dictionary search work as well. Decode plane indexes and local coordinates in arrays for the common representation; this does not require bringing back another walking solver.

`tree_mask` was also changed from vectorized flat decoding to a per-position loop. That is an additional profiling candidate, not independently timed here.

## Crash found and subsequently fixed during this scan

On frozen `0c67be257`, the focused run produced **301 passes and one failure**. Starting `encounter.xyz_exercise` failed in `lines_clear` with an out-of-bounds `store.stops.take(inner)` index. The single scene test also failed on the preceding live revision; the frozen failure rules out another test's leaked state as the explanation.

Cause in `0c67be257`: `step_bands` used `_UNREACHED = 1 << 22` for inactive boundary passes, then multiplied it by route denominators in int32. With denominator 1000, the supposedly unreachable threshold wraps negative. A line then gains bands it never crosses. Minimal arithmetic check: sources `[6, 6]`, targets `[16, 26]`, fractions `0/1000` returned bands `[3, 1]` instead of `[1, 1]`.

The later implementation selects only lines participating in each boundary pass and no longer multiplies that sentinel. I captured it while uncommitted, tested it in the diagnostic export, and it was subsequently committed as `689a6c0f4`. The **same 302-test batch passes**, including the XYZ scene settlement test. This crash is therefore **resolved at the reviewed latest commit**, not an outstanding finding.

## Validation and limits

- Latest kernel (`689a6c0f4`): **302 passed** across one-rule regressions, the independent line oracle, reach, transfers, walking, cloud propagation, crossing candidates, object damage and the real XYZ scene settlement.
- Before that last kernel-only edit (`0c67be257`): a separate **111 passed** across architecture checks, navigation demand/routes, general settlement, layered senses and player navigation advice. These were not a full default-suite rerun.
- Reproduced the four findings above independently. The cloud, dirty-update, search-extent and navigation code did not change in the final kernel commit.
- The reported full suite of 8,440 passes belongs to **`8a6e5009f`**, before several subsequent production edits. It cannot qualify every later commit.
- The status document's Wall of Stone +47%, Cloudkill/Darkness +42% and fighter Choices +28% describe the older `8a6e5009f` matrix. They are not fresh measurements of `689a6c0f4`; this review does not claim those exact percentages still apply.
- No full performance matrix was run for this review. The destination-conversion measurement is a narrow causal check. The new band loop also performs work per crossed height band; its effect on representative mixed-height batches remains to be measured separately from preparation and publication.

After the final test batch, another uncommitted rewrite of `lines_clear` appeared in the working tree, adding per-origin `_frames` and cached `route_codes`. I read it, but the pass counts above apply to **committed `689a6c0f4`**, not that later experiment. It derives its codes from the common geometry, so the additional representation is not itself a second ray rule. It does introduce roughly 32 MiB of additional maximum route-code array storage (allocated lazily, not necessarily resident immediately), and scratch frames sized to radius 80 even for shorter queries. Those costs and equivalence need measurement before claiming that experiment is an improvement. The four findings above are outside that edit.

## Assessment for the next implementation pass

Keep the consolidation. Do not restart the XYZ architecture or add another field solver to compensate for these findings. Fix the mismatched cloud ceiling rule, bound dirty metadata, exclude unusable stairs from preparation, and restore efficient array conversion inside the single representation. Preserve the latest crash fix.

“One owner per rule” does not mean every input needs identical work. Selecting only active bands or decoding coordinates in batches is an optimization inside one rule. A different occlusion formula hidden in a cloud helper is a second rule. That distinction is the useful standard for the remaining cleanup.
