# XYZ: measured slowdowns, limitations and hypotheses

## Latest 30 October correction: reuse visibility, check only exceptions

The 35 ms direct-flight version still traced ordinary BODY geometry separately
for every landing. The human clarified that visibility should settle ordinary
geometry; only special barriers justify extra passage work. That full corridor
trace is now removed from flight discovery and execution. Jump/forced-transfer
geometry remains unchanged. Glass and other transparent BODY providers use
only their declared bands; force/wind barriers use existing crossing predicates.
Known wall sections also identify their crossing owner without revealing unseen
walls. No new registry, client action or wire field was added.

On the same 1,382-support buildings map, an actor with 748 visible supports now
gets fresh native flight results in **1.609 / 3.190 / 3.639 ms** at 30/60/120 feet.
Those return 183/508/661 supports, including origin, with direct paths only.
These timings reuse actor visibility and exclude perception, Choices row
construction, replication and rendering. Objective queries obtain optical FOV
once; their warm fresh-path medians are 1.420/3.150/3.883 ms. The first objective
query costs about 50 ms with cold optical/table preparation; that is not hidden
in the warm result. Exception-rich scenes are not qualified by this fixture.

**145 focused tests pass**, including glass, force-wall knowledge and removal,
take-off revalidation, stairs/walking, and the deliberate low-slab rule change.
[Recorded evidence](research/xyz_evidence_2026-10-28/review/flight-visibility-2026-10-30.json).
The following 35 ms and earlier graph figures are preserved as historical
checkpoints. The separate complete-AI-turn failure remains unresolved.

## 30 October update: direct flight replaces the landing graph

The human rejected indirect flight routing. Flight now offers only a direct
transfer to a currently visible support within the remaining budget, with a
free landing and the existing physical passage check. Walking is unchanged.
The many-hop search and its unused batching helper are removed. Visibility
changes invalidate flight results; commands reject hidden or indirect routes.

Same reference buildings/origin, fresh objective native queries:

| Budget | Before | Direct flight | Reached supports before → after, including origin |
| --- | ---: | ---: | ---: |
| 30 feet | 9.779 ms | 3.246 ms | 207 → 169 |
| 60 feet | 114.241 ms | 14.976 ms | 595 → 348 |
| 120 feet | 448.089 ms | 34.784 ms | 1,086 → 369 |

The longest returned route shrinks from seven positions to two. These queries
measure physical reach without an actor visibility filter; they are not menu
or client timings. Fewer destinations are intentional: indirect detours are
no longer offered. The 120-foot query is about 13 times faster, but still costs
about 35 ms. This does not resolve the separate complete-AI-turn failure.

The focused transfer, stairs, spell-transfer, walking/navigation and knowledge
checks pass **135 tests**. Anti-OOP, anti-slop and scope reviews found no blocker.
The broad matrix remains stopped. [Recorded samples and scope](research/xyz_evidence_2026-10-28/review/flight-direct-2026-10-30.json).

The remainder of this document preserves the **29 October checkpoint**, before
this correction; its old flight costs and graph explanation are historical.

Status at 29 October 2026. Branch: `feature/xyz3d`; production code checkpoint:
`5eced7ad47`; existing handoff checkpoint: `d6b1a9b9c8`.
Active checkout: `/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`.

**The migration is implemented, but zero performance regressions have not been
demonstrated.** A complete AI turn fails its original timing gate, long-range
flight is still expensive, and much of the timing matrix is unqualified.
The sight kernel's small measured cost does not settle those other costs.

This document uses existing evidence and code inspection only. Performance work
remains stopped at the human's request. No benchmarks, optimization or gameplay
changes were performed to write it. Suggested diagnostic distinctions below
are hypotheses to investigate only if that work is requested again.

## 1. The measured problems

| Measurement | Recorded result | What it establishes |
| --- | --- | --- |
| Gallery `turn_start`, second complete automatic turn, faction seats / AI on | Base median **6,523.958 ms**; candidate **8,511.167 ms**. Delta **+1,987.209 ms**, about **30.5%**; allowed delta **63.757 ms** | A failed fixed performance gate on candidate `bb8812dc0f` against base `690559b93a` |
| Same turn, main-thread CPU | Median delta **+1,927.460 ms**, allowed **53.106 ms** | The failure is not solely elapsed time spent waiting off the main thread |
| Fresh 120-foot flight search, reference buildings | **455.932 ms**, 1,086 reached supports | A substantial remaining absolute navigation cost on `cf49364ff2`; this is not a comparison against an equivalent legacy 2D flight fixture |
| Fresh sight query, reference buildings, 300-foot range | **0.209 ms**, 748 reached supports | This particular warm native sight query is inexpensive; it excludes complete turn, publication, transport and client costs |

These are different operations, maps and source checkpoints. The 0.209 ms sight
result cannot be substituted for the full turn's cost. Nor should the flight
result be described as a 456 ms cost added to every ordinary walk.

### The failed turn is a complete AI workload

The second `end_turn_and_next_start` operation executes **71 worker requests,
57 AI steps, 56 actions, 203 sensory settlements and 6,282 event versions**.
It is not just a single start-of-turn effect or one visibility calculation.

The three samples per source were:

| Sample index | Base, ms | Candidate, ms |
| --- | ---: | ---: |
| 0 | 6,277.061 | 8,511.167 |
| 1 | 8,838.312 | 8,583.277 |
| 2 | 6,523.958 | 5,882.156 |

Execution order was base 0, candidate 0, candidate 1, base 1, base 2, candidate 2.
The candidate's fast third sample does not erase the failed median. The spread
also means this evidence alone cannot identify a stable two-second code cost.

Eight of this lane's thirteen metric rows fail: setup, second-turn total,
second-turn wrapper wall/process CPU/main CPU, and whole-fixture wall/process
CPU/main CPU. These are overlapping measurements of one case, not eight
independent gameplay failures. The original limits were retained; none of these
failures is waived. See [the recorded matrix](research/xyz_evidence_2026-10-28/review/matrix-partial15.json).

## 2. What the attribution actually found

A separate instrumented diagnostic reproduced a **smaller, distributed gap**:
worker dispatch wall time was 6,085.113 versus 6,302.805 ms; main-thread CPU was
6,051.351 versus 6,272.726 ms. That is approximately 218 ms wall / 221 ms CPU,
not the failed gate's two seconds.

Selected main-thread CPU spans from that diagnostic:

| Span | Base, ms | Candidate, ms | Delta, ms |
| --- | ---: | ---: | ---: |
| Available-action discovery | 1,744.899 | 1,811.330 | +66.431 |
| Execute player action, own time excluding instrumented children | 1,089.267 | 1,160.481 | +71.214 |
| Sensory recomputation | 1,185.421 | 1,225.751 | +40.330 |
| Capture/publication | 746.181 | 716.409 | −29.772 |
| Runtime log recording, including batch submission | 288.223 | 302.790 | +14.567 |

These rows are diagnostic observations, not separate acceptance tests. Nested
parent and child spans must not be added together. They identify places with
cost, but do not explain the full failing gate. The diagnostic `cProfile`
inclusive counters were inconsistent with their enclosing operation and were
excluded from causal timing attribution.

An additional saved diagnostic, `turn-detail17`, also showed a smaller gap
(about 135 ms in dispatch main-thread CPU). It pointed at entity action
collection, path-action collection, scan construction and action dispatch;
some other spans improved. It was one instrumented pair on later code, not a
replacement gate. Renamed/split functions must be compared by equivalent work,
not treated as wholly new cost because their old name is absent.

The six failed-gate game logs agree on **324 selected completed action, step
and outcome records**, after the disclosed XY-to-XYZ normalization. This checks
the listed gameplay fields, not every event field or all internal calculations.
No garbage collection occurred inside the timed operation. Separate collections
of roughly 51–142 ms occurred afterward. Those collections and a different
sequence of the audited actions do not explain the two-second operation gap.
See [attribution and audit scope](research/xyz_evidence_2026-10-28/review/turn-start-attribution15.json).

## 3. Hypotheses, with their limits

### A. Additional work spread across discovery, execution and sensory handling

**Supported as a contributor; its total contribution is unknown.** Both span
diagnostics find extra CPU in several areas rather than one dominant new call.
XYZ adds support selection and height-aware checks, and the migrated session
and sensory paths must handle planes. Equal action counts do not imply equal
internal work per action.

If resumed, the useful distinction would be counts of candidate targets,
support/height checks and scan construction in the same failing operation,
paired with exclusive CPU spans. More broad timing rows alone would not answer
which extra operations account for the gap. Existing evidence does not justify
assigning all two seconds to XYZ geometry, AI menus or sensory work individually.

### B. Execution-rate variation amplifies the observed gap

**Plausible, not established.** Both sources have widely varying sample times;
the later diagnostics reproduce only part of the difference. Main-thread CPU
also increases, so explaining everything as sleeping or blocked wall time is
insufficient. Different execution rates could affect CPU duration as well as
wall duration, but there is no matching per-run host telemetry to prove that.

Claims about Windows load, CPU frequency, cache placement, thermal throttling
or a particular CPU core would be speculation. Guest cache information did not
provide a usable core-group distinction; no affinity experiment established a
cause. This hypothesis cannot be used to widen the allowed noise or waive the
failure. It would need controlled evidence alongside the original gate.

### C. Avoidable secondary-target discovery

**A real unnecessary operation was found and removed; its speed benefit is
unmeasured.** Previously a command built its secondary-target pool and scan
even when it selected no extra target UUIDs. Commit `5eced7ad47` makes that work
conditional in [session.py](../dnd/player/session.py), while retaining selection
admission checks. Its focused run passed **34 tests with one expected failure**.

There is no post-change full timing run. It is incorrect to claim this fixes
the complete-turn failure, or to credit it with the cost of every scan seen in
the diagnostic: most scans belong to other necessary operations.

### D. Logging still costs CPU, but the old writer-thread explanation is stale

The current [game log implementation](../dnd/player/game_log.py) encodes records
before handing bytes to the writer; the writer compresses and writes those
bytes. The earlier memory-work hypothesis about the writer encoding large
Pydantic records does not describe this current handoff.

The direct spans show about 303 ms of candidate log-recording CPU in the
complete turn, versus 288 ms at base. Logging is part of the workload, but this
diagnostic does not establish it as the source of the two-second regression.
No current evidence proves a writer/GIL contention explanation.

## 4. Flight: the clearest remaining algorithmic cost

Saved fresh warm query medians for the reference buildings: 1,382 supports,
three occupied Z levels, origin `(8, 2, 0)`, source `cf49364ff2`:

| Budget | Walking | Reached by walking | Flying | Reached by flying |
| --- | ---: | ---: | ---: | ---: |
| 30 feet | 2.844 ms | 169 | 9.373 ms | 207 |
| 60 feet | 6.357 ms | 461 | 112.073 ms | 595 |
| 120 feet | 16.552 ms | 1,030 | 455.932 ms | 1,086 |

An unchanged 120-foot flight cache hit is about **0.011 ms**. That is reuse of
an answer, not the cost of constructing a fresh answer after relevant state
changes. The corresponding cold case was about **474 ms**. Neither cache-hit
timing nor warm sight timing makes fresh flight cheap.

Code inspection gives a concrete hypothesis: in
[`GridMap._search_stacked_paths`](../dnd/core/gridmap.py), each expanded flying
support scores candidate landing supports, filters by budget and improvement,
then admits surviving hops through physical contact checks. This is a much
denser potential edge set than walking's local neighbours. A larger reachable
region can multiply candidate comparisons and contact work, even with batched
distance/slab rejection. That explains why linear scaling with returned tiles
is not a safe expectation. It is a structural inference, not a measured split
of the 456 ms among candidate scoring, sorting and physical admission.

Earlier optimization already reused body-column facts within a query and
rejected certain blocked hops before full contact checks. For example, a
768-support, three-floor, 120-foot case fell from about 1,399 to 74 ms against
the earlier XYZ implementation. The reference-building 60-foot case fell from
about 790 to 115 ms. These are improvements over earlier XYZ code, not proof of
legacy 2D parity. Fifty-five exact route/cost comparisons and 88 focused tests
qualified that repair. The remaining cost is real despite those improvements.

There are **no air Tile entities or mid-air actor positions**. However, sparse
authored supports do not mean every temporary solver buffer is sparse:
stacked navigation allocates bounded planar arrays for occupied Z levels.
Their size depends on XY bounds times the number of levels, including holes
inside those bounds. Walking with authored connectors can use the full map
bounds because connector cost need not match its XY span. Very spread-out
maps may therefore cost more than their support count suggests; that shape of
map has not been comprehensively qualified.

One warmed flight allocation diagnostic peaked at **4.59 MB**, retained about
532 KB with its result, and fell to about 2 KB after releasing the result and
clearing the route cache. This is neither a process-RSS measurement nor a
long-session leak test. It supports temporary allocation pressure for that
query, not a claim of an ongoing memory leak.

Evidence: [scaling](research/xyz_evidence_2026-10-28/review/native-scaling05.json),
[flight repair/parity](research/xyz_evidence_2026-10-28/review/flight-cost05.json),
[allocation diagnostic](research/xyz_evidence_2026-10-28/review/flight-memory14.json).

## 5. What the stairs and sight measurements do not prove

Across the same 25 probe positions, median sight was 0.163 ms without stairs
and 0.160 ms with stairs. The 150-foot walking median rose from 7.74 to 18.16 ms,
while median reached supports rose from 646 to 1,109. The connected fixture
also removes 20 supports and cuts four cliff edges. This is not an equal-work
regression test: opening routes makes the search do more work.

Native measurements separate cold queries, fresh warm queries and cache hits.
They do not include Godot rendering/folding or all worker/session work. The
small sight result concerns the implemented centre height-table approach; it
does not qualify arbitrary exact 3D ray geometry, corner sampling or every map
shape. See [the stair comparison](research/xyz_evidence_2026-10-28/review/native-stairs05.json).

## 6. Remaining qualification and gameplay limitations

**Performance coverage is incomplete.** On the latest fully measured source,
`bb8812dc0f`, 13 of 122 applicable Gallery seat/AI lanes pass, covering 149
metric rows. The next lane, `turn_start`, fails eight rows. Additional passes
exist on earlier sources and for native/content checks; they are not silently
promoted to qualification of every later change. The other Gallery lanes are
not all known failures: many lack a completed comparison on that source, and
some combinations lack a complete original allowance set. The six separate
native/content lanes bring the overall planned count to 128. There is no
complete timing run on final production checkpoint `5eced7ad47`.

**Correctness evidence is stronger, but source-specific.** The full default
suite on `fda91f9ec3` passed **8,190 tests with 21 expected failures**. Python
SDK checks passed 115 tests; TypeScript build and 87 tests passed on the same
revision. The final secondary-target optimization came afterward and has its
34-pass / one-expected-failure focused result, not a new full-suite result.

The following are current boundaries, rather than unexplained regressions:

| Area | Current boundary |
| --- | --- |
| Sight model | Planar traversal plus centre height tables, with six-foot sight samples at both ends. No corner sampling or creature-specific eye height; no claim of exact volumetric optics. |
| Distance | Retains the agreed existing rule, combining planar distance and vertical separation with their maximum, rather than introducing Euclidean XYZ distance. |
| Flight and jumping | Travel between supported floor positions. No actor can stop at an air position. This is an explicit human requirement. |
| Climbing | General climbing is excluded. Authored traversal aids and existing jump/fly/fall mechanisms are separate. |
| Area spells | General cross-floor AoE is explicitly deferred. Ordinary areas remain on their own floor; explicit physical height bands are not a promise of cross-floor spheres/circles. |
| Missing support | Upper empty space is not represented by air Tiles. Layered sight semantics differ from the legacy flat-map treatment of missing cells as opaque; blanket parity for every historically elevated layout is not established. |
| Client | Python/TypeScript schemas and folds are migrated. Godot integration, rendering and performance are the client owner's outstanding work, not qualified by backend tests. |
| Triskelion art/content | Terrace undercroft and bridge-bank geometry are implemented. Bridge artwork registration is still a client asset task; unregistered art keys were omitted. Physical hatch115 remains unimplemented. |
| Compatibility | Player schema is 25. Older archived logs require their recorded code revision; there is no archive converter or live-session migration. |

The implemented contract and client acceptance work are in the
[client handoff](XYZ_CLIENT_HANDOFF_2026-10-29.md); detailed scope and earlier
failures remain in [review repairs](XYZ_REVIEW_REPAIRS_2026-10-29.md).

## 7. Evidence preservation

The linked compact JSON evidence is committed and travels with this branch.
Large raw diagnostics remain ignored in the preserved, detached worktree at
`/home/tommaso/.codex/worktrees/xyz3d/dnd_engine`, principally under
`.runtime/xyz-migration/review-remaining05/` and
`.runtime/single-pass/gallery_crowd/`. They are not included in a normal push.
The base-side `turn-detail17` files are under
`.runtime/xyz-migration/base-690559b93a/.runtime/single-pass/gallery_crowd/`.

Relevant raw files include `turn-detail17-{base,new}.log`, the corresponding
`turn-detail17-*-stages.json` files, `default09.log`, `sdk-python09.log`,
`sdk-typescript09.log` and `turn-secondary18-tests.log`. These preserve the
diagnostic/test context; they do not replace the committed failed gate.

No timing limit has been waived, no failed evidence is withdrawn, and the
preserved optimization has not been rolled back. Further performance work is
stopped, rather than completed.
