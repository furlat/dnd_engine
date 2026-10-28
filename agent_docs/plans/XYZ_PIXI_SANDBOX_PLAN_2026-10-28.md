# Small Pixi map sandbox

Authorized 28 October 2026 on `feature/xyz3d`. This is the human's requested interactive workbench, not the rejected XYZ migration plan. Build inside this worktree; use `/home/tommaso/Dev/MapEditor` as the source for existing isometric/editor conventions and reusable modules, preserving that dirty source checkout. Copy a small untracked asset subset from NDClient. Include floor, wall, door, window, stair and bridge construction at explicit XYZ locations. No character or game session is required.

## Delivery

1. A local Pixi app under `mapeditor/`: editable XYZ floors, boundary walls/doors/windows, stairs and bridge stamps; active height, orientation, cutaway, erase/undo and save/load. Reuse MapEditor coordinate/picking/nearest-texture code and its 128×64 isometric convention. Read real asset metadata for source orientation and pivots. Keep media untracked and record where the selected files came from.
2. A dedicated local development endpoint in this worktree, isolated from player servers: document + probe point + selected query -> evaluated locations, reached locations and timing. The human explicitly authorized new swappable sandbox solvers, measured on every call. Keep production algorithms untouched. Start with a straightforward 3D segment/face reference and a NumPy candidate sharing XY crossings across receiver heights; distinguish these experimental implementations from the production engine.
3. First fixture: two three-storey buildings with ten clear tiles between their facing, initially open façades. Each room/floor has a centre probe, plus one courtyard probe. Floors at Z=0,2,4 are separate surfaces; no stairs in this fixture initially. Walls, windows and open/closed doors can replace any boundary, including the empty façades. Evaluate all receiver floors from any probe. Do not flatten the scene into one canonical support per XY. The hypothesis to measure is shared XY work plus batched height checks scaling roughly with added receiving tiles; it is not an established performance claim.
4. Run one combined meaningful validation: backend query behavior/cleanup, TypeScript/build, browser create/edit/save/load/probe and actual texture loading. Start the app and open it for the human. Preserve the old map notes and explicit rejection of the historical XYZ plan.

## Scope and checks

Requested boundary: user places floors/edges/assemblies, clicks a probe and sees green/red evaluated cells. Gray means not evaluated, never a false blocked result. Door state changes affect the next query. Glass may pass vision/light while blocking movement. Upper and lower authored surfaces remain distinct. Save/load preserves XYZ and edits. The tool reports unsupported native projection cases instead of silently changing the map.

The endpoint runs in its own process; experimental geometry never resets or changes a live game. No transport/SDK/client migration, whole-engine XYZ rewrite, asset regeneration, old plan reuse, physics support graph or artwork readiness gate is part of this tool. Bridge artwork and upper/lower editor geometry are included rather than deferred. Prototype rules: finite-height opaque boundary faces, opaque horizontal floor surfaces, transparent window apertures, centre-to-centre sight at a configurable height above support, geometric light reach with bright/dim ranges. These are explicit playground assumptions, not settled production sensory rules. Stairs follow visibility/light validation; movement initially uses cardinal same-height floor adjacency and authored connector endpoints.

Repository-required reviewers: `xyz_editor_antislop` and `xyz_editor_antioop`; adherence tracker: `xyz_editor_plan_tracker`. Reviews focus on a usable edit→probe loop, correct occlusion at overlapping heights, solver agreement and honest performance reporting. Batch validation after the implementation push. No permission question remains pending.

## Implemented checkpoint — 28 October

The workbench runs at `http://localhost:5178`, with its isolated API on port
8019. [Run instructions](../../mapeditor/README.md) describe the prototype rules
and the two commands to restart it. The default fixture contains 260 receiving
surfaces at 180 XY positions over three levels. Its seven observers agree
between the reference and shared-XY implementations. A ground-floor observer
sees opposite-storey room centres through the open façade, but cannot see
straight through its own ceiling.

Completed: editable floors and directional boundaries; wall/window/door
replacement and door toggling; per-height view/cutaway, camera rotation, point
selection; all-floor result maps, geometric light and floor-graph movement;
per-call preparation/kernel/handler/round-trip timings; comparison mode,
five-sample timing and JSON export; undo and scene export/import. Stairs and
bridge artwork are available as stamps. Their limitations are explicit:
stairs use endpoint links, while bridge collision currently consists of the
deck surface only. Bank/girder/curved-underside geometry is not implemented;
this limitation is displayed next to bridge scenes. The default building
fixture remains stair-free as requested.

Validation after implementation:

- `uv run --no-sync python -m pytest mapeditor/tests -q`: **17 passed**, including
  90 randomized overlapping-floor/hole/window/door comparisons. One dependency
  deprecation warning from Starlette's existing httpx test transport.
- `npm --prefix mapeditor run build`: TypeScript and production build passed.
- `node mapeditor/scripts/browser-check.mjs`: passed with no browser errors.
  Exercises all seven observers, canvas wall/window/door edits, door state,
  undo, export/import, four camera views, bridge-under-deck occlusion,
  vision/light/movement selection and repeated timings. Screenshots and results
  are under ignored `mapeditor/artifacts/`.
- Anti-OOP review found no engine-global coupling and independently checked
  reference agreement. Anti-slop review inspected the running app; its bridge
  visual-placement and visible-limitation feedback is incorporated. The plan
  tracker confirmed the requested edit→probe delivery.

A local diagnostic (not production qualification) recorded shared-XY kernels
around **0.17 / 0.47 / 0.95 ms** for 1 / 3 / 6 storeys, with 180 / 260 / 380
surfaces. Corresponding scalar reference medians were roughly 2.2 / 8.7 / 23.7
ms. Three-storey geometry preparation was about 0.49 ms. Raw diagnostic samples
are in `mapeditor/artifacts/scaling-check.json`; browser acceptance independently
recorded a five-sample kernel median of 0.47 ms. Costs are not linear solely in
receiver count: the candidate still loops over additional wall spans and floor
levels. That is the identified next optimization target, not evidence that the
human's desired scaling is already achieved.

The source MapEditor checkout and production engine algorithms are unchanged.
62 selected colour sheets were copied intact into ignored local media; source
paths/crops/pivots are retained. No artwork was regenerated or committed.

### Requested fixture and shortcut follow-ups

Q/E now rotate the camera left/right. The human then requested larger rooms,
more ground behind the buildings, rear observers and two observers at opposite
courtyard ends at the height of probe 7. Rooms are now 8×7 tiles; façades remain
at the same X boundaries, leaving ten clear courtyard columns. The default
three-storey fixture has 870 surfaces, 646 XY positions and 11 observers. Probe
7 remains `[8,2,0]`; probes 8–11 cover behind A, behind B, the north courtyard
end and the south courtyard end, all at Z=0. Earlier timing numbers above are
for the smaller historical fixture and must not be applied to this larger one.

1/2 select the previous/next named observer and wrap at the ends; R remains
placement rotation. These shortcuts ignore text fields and modified keypresses.
No sensory rules changed. Larger rooms can hide the opposite top-storey centre
behind its floor edge; both solvers still evaluate the actual geometry.
The production build and browser acceptance pass for the expanded fixture,
including all 11 observers and 1/2 cycling with wraparound.

### Layer inspection, paired probes and basin follow-up

The human requested explicit transparency-layer control, hidden wall artwork,
exact room-centre probes with open-front counterparts, and a basin surrounded
by cliffs with four equal tile margins and observers above them.

View/edit layer buttons now choose the opaque focus layer. A slider sets other
layers' opacity, including their overlays/markers. Manual layer selection
disables Follow observer; the checkbox restores automatic following. Hide walls,
doors and windows filters artwork only, never query geometry. Terrain cliffs
remain visible. Cutaway and Solo continue to work.

Rooms are 9×7 so their true centres are tile centres. Six front-row-centre probes
are appended, preserving courtyard probe 7 and the four exterior probes. The
existing lower rectangle `X=-10..27, Y=-6..10` is surrounded by four tiles on
each side at Z=2; the outer rectangle is `X=-14..31, Y=-10..14`. Finite opaque
cliff boundaries span Z=0..2. Godot's existing two-step Ground G12 cliff artwork
is copied intact. Four additional Z=2 observers sit on the rim. The default
scene now has 21 observers, 1,402 supports and 1,150 distinct XY positions.
No projection/visibility algorithm changed; cliff is another finite opaque
boundary kind. Grid bounds match the tiled outer rectangle, with equal margins.

Batch validation covers exact probe centres/front counterparts, all four margin
widths/corners, every observer, unchanged queries when walls are hidden, manual
layer/follow behaviour, existing editor controls and solver agreement.
Result: production build passed, 21 backend checks passed, and combined browser
acceptance passed with no errors. All 21 observers agree between solvers. The
updated basin and focused-layer screenshots were inspected by the implementer
and plan tracker; no scope issue remains for this requested fixture/view slice.

The human subsequently requested a Normal rendering toggle and clarified that
sensory highlights need their own button. Normal mode shows every layer at full
opacity without the active-Z construction grid; returning restores the previous
layer mode. Hide/Show sensory highlights independently controls coloured tile
overlays and result colours on probe markers. Numbered locations, selected
observer and sidebar results remain available. Wall hiding stays independent.
TypeScript and a focused browser check pass: mode restoration, active-Z
independence in Normal mode, highlight toggle persistence and unchanged queries.

The next requested fixture update moves rim observers 18–21 to the outermost
border tiles and appends cliff-edge observers 22–25, one on each inner rim edge
overlooking the basin. All eight are at Z=2; earlier probe numbers, geometry and
solver rules remain unchanged. The default fixture now has 25 observers.

### Annotated visual corrections

The human flagged the cliff facing, unjoined building corners and visibility
from an edge tile. Preserve signed artwork ownership alongside canonical
collision edges, and derive wall corners from compatible adjacent painted
edges using Godot's matched D1/D2 stone artwork. Keep both physical edges;
replacing/erasing a member restores the appropriate straight pieces. Check all
four camera views and existing edit/probe behavior in one batch. No general
autotiling framework or sensory-rule change belongs to this correction.

The inspected west-edge observer is 2.5 feet back from the lip. Its ray toward
the adjacent lower tile hits the upper floor 0.5 feet before the lip, then the
cliff face at 9 feet beneath the 10-foot top. Both solvers agree. Report this
point-sampling behavior explicitly rather than silently introducing leaning.
The existing plan tracker and source reviewers cover this bounded correction.

Visual correction completed: signed ownership points all four cliff faces into
the basin, and compatible walls now use matched D1/D2 corner artwork. Four
camera views inspected; build, 22 backend checks and full browser acceptance
pass. Independent reviewers found no blocking issue. Collision/visibility rules
are unchanged. Screenshots: `mapeditor/artifacts/corrected-normal-{0,1,2,3}.png`.

The human next proposed casting from a creature's occupied box corners and its
upper centre, with entity height, and asked about cost and 2024 D&D rules. First
verify the source rule and measure centre / five upper samples / nine box
samples against the current fixture. Keep this a bounded diagnostic, retaining
the current default and separate point-light behavior. Do not silently claim
that finite samples exactly solve continuous-volume visibility or cover.

Diagnostic complete: 1,402 surfaces and all 25 observers, nine timed repetitions
per method after warm-up, alternating method order. Median-of-observer medians:
centre 1.81 ms; five repeated calls 8.78 ms / five-source batch 6.92 ms; nine
repeated calls 15.79 ms / nine-source batch 10.78 ms. Preparation measured
separately at 0.90 ms. Both source and target height are four feet; these are
kernel measurements, not HTTP latency or entity-to-entity visibility timings.
Five samples see the adjacent lower tile from cliff observer 22. Nine samples
add seven targets each for observers 14 and 17, none for the other 23 observers.
All batch/repeated results agree; six observers also agree with the independent
scalar oracle. A closed wall remains blocking when sampling near its boundary.
The app's defaults and production code remain unchanged. Reproducible diagnostic:
`mapeditor/scripts/probe_samples.py`; raw output under ignored artifacts.

The corner brush was also checked through real UI paint, all four rotations,
erase, window replacement and undo. Correct corners restore after undo, and
queries follow the two physical edges independently.

### Principled performance iteration

The human rejects the roughly 10 ms sampling candidate and asks for principled
algorithms targeting current 2D cost. They explicitly accept a ground-floor-only
production baseline despite its different workload. Measure uncached solves,
warm result-cache hits separately, and static preparation separately. Preserve
all active physics/sampling semantics while comparing candidate implementations.
Research angular/interval visibility, spatially indexed ray traversal and shared
height tests from first principles. Profile the present kernel, then implement
and measure a bounded isolated candidate rather than proliferating frameworks.
Track preparation and edits as well as the query; do not hide costs in caches.
Reviewers remain xyz_editor_antislop / xyz_editor_antioop with the existing
adherence tracker. Production engine code remains read-only.

Human correction: favor minimal plausible 2D-derived visibility, explicitly
allow coarse binary distance/edge rules and ignore exact cross-height angles.
This supersedes preservation of exact 3D ray semantics for new approximation
candidates. Do not start a native 3D kernel. Iterate named swappable floor
projection policies on the fixed scene, using existing production 2D routines;
report their intentional visual differences, timings, and cheap rules. Retain
exact point solvers only as optional visual comparison, not acceptance oracles.

Implemented the approximation iteration in `mapeditor/flat_solvers.py`. It
reuses production 2D route/entry functions and reduces all floor bits together.
Three named policies are selectable; the floor-opening policy is the default.
Raw flat projection leaks through ceilings and is retained only as a control.
The near-drop cutoff is adjustable and optional. A second iteration packs floor
absence bits into the same reduction, lowering the default kernel from ~0.147
ms to ~0.11 ms on 1,402 surfaces / 25 observers. Production ground-only fresh
results measured ~0.115 ms arrays / ~0.122 ms tuples for 646 tiles / 9 observers;
result-cache hits (~0.002 ms) are excluded from that baseline.

The approximation passes ordinary wall/window/open-door cases, direct ceiling
and bridge separation, all intervening floor checks, cliff lip visibility and
explicit near-drop behavior. Reviews caught a floating-height floor-index bug
and an out-of-range tile increasing the route-table radius; both are corrected.
Tests cover their regressions and every mask-width transition through 25 levels.
Production files remain untouched. No native 3D kernel was built.

One prepared-document cache is bounded to one scene and holds no query answers.
API evidence: warm five-solve requests had ~0.126 ms kernel, ~0.717 ms document
check, ~1.64 ms handler median; edit rebuild ~3.20 ms. First route-table setup
added ~52 ms once. The UI reports these separately; 0.11 ms is not full request
latency. Initial browser validation passed all 25 observers in all three new
policies, plus prior edit/door/save/load/camera checks. Backend suite: 41 passed;
production frontend build passed. User visual judgment remains the point of the
selectable approximation modes; passing these checks does not certify exact 3D.

### Height-limit table / analytical bound experiment

The human proposes a small precomputed table for blind distance and visible depth
at discrete heights, or an analytical approximation bounding normal 2D visibility.
Use similar triangles: source eye S, target eye T, slab H give fraction
f=(H-S)/(T-S), only for 0<f<1. A gap at distances(a,b) along the map bearing permits
target distances(a/f,b/f). Multiple gaps are a union; multiple crossed slabs an
intersection. Heights alone cannot supply map-dependent edge distances.

Implement the equivalent bounded lookup: retain the current 2D wall test, then
sample floor occupancy at sourceXY+f*(targetXY-sourceXY). Compare direct formula
and a small source-level/target-level/slab coefficient table, rebuilt with point
height or scene. Measure setup and solve independently; compare floor-only
results against scalar floor faces and show combined differences from the full
point solver. Preserve closed seams and actual point heights. This is a centre-
point correction and can restore the cliff blind tile; it does not silently add
occupied-space peeking. Keep the current floor-opening default, add one selectable
candidate only if the measured behavior/cost warrants it. Existing reviewers and
tracker cover this slice; no production spatial edits or native kernel.

Human follow-up: precompute the four corners plus centre at the chosen point
height to remove the ledge sampling artefact. Add a bounded floor-only five-source
candidate sharing the same 2D wall pass. Precompute corner crossing offsets from
(1-f)*sourceOffset; accept a target only if one consistent source sample clears
all slabs. Keep range measured between tile centres and clearly distinguish this
from five full wall-and-floor rays. Measure it against centre/table and the older
full five-ray cost; validate independent floor-only corner rays, closed walls and
the cliff's adjacent lower tile. No change to the underlying 2D wall semantics.


Implementation result: both optional height modes are selectable, with the
previous floor-opening default preserved. Three-level table: 216 bytes; corner
offsets: 1,728 bytes. All 25 observers' floor gates match independent scalar
floor rays, for centre and five sources. Median kernels: floor openings .131 ms,
formula .196 ms, table .182 ms, table+corners .277 ms. The corner mode restores
the adjacent lower cliff tile without five complete 2D wall passes. It remains
more restrictive than full five-source rays around walls (562 missing / zero
extra cells on this fixture). Centre mode is 150 extra / zero missing versus
full point rays. Shared 2D wall rules and centre XYZ range are explicit in UI.
48 backend checks pass, including same-corner-through-all-slabs and range/eye-
height/seam cases; production frontend build passes. Production files unchanged.
Browser acceptance also passes: 25 exact-mode observers plus 125 approximation
observer/mode combinations, editing and existing scene controls, with no browser
errors. The cliff edge is blocked in centre-height mode and reached in corner
mode as intended. Anti-OOP review independently checked 300 randomized corner
floor queries against scalar rays; no blocking findings. Tracker confirms scope
and validation completion. Current sandbox API serves both new modes on port8019.

### Centre height-limit cost reduction

The human asks to lower the ~0.18 ms centre-only height-limit kernel. Profile the
current path, preserve its output and all existing modes, then make bounded
changes to the actual hot work. Compare alternating old/new runs on all 25
observers, with static preparation and extra memory reported separately. Keep
pre-change source in ignored artifacts for paired comparison. No answer cache,
new physics, production edits or native kernel. Existing tracker and anti-OOP /
anti-slop reviewers cover scope and correctness. Run focused oracle/API and
browser checks after the implementation batch, not a full engine suite.


Completed: profile attributed ~half the centre cost to per-slab floor checks.
Prepared source-level/receiver/slab associations now allow one batched occupancy
lookup, with exact closed-seam behavior and unchanged source/range rules. The
direct formula stays independent. Actual paired measurements (100 warm samples,
all 25 observers): centre .1688→.1278 ms, corners .2582→.2267 ms; default floor
openings .1087→.1083 ms. Extra arrays: 71,882 bytes for this scene; flat preparation
1.001→1.078 ms. No query answers are cached and production code is unchanged.

48 API tests pass. All fixed-scene and 1,680 randomized old/new masks agree across
six policies and up to 25 levels. Full fixed-scene independent centre/corner
floor-oracle checks still pass; anti-OOP review independently checks 300 further
randomized probes against direct formula and scalar floors, with no blocker.
The source baseline and paired evidence remain under mapeditor/artifacts; the
reproducible paired runner is mapeditor/scripts/bench_height_speed.py.

The refreshed browser passes both height modes at room/courtyard/cliff probes.
An additional actual-HTTP paired comparison across all 25 observers confirms
centre kernel .2089→.1666 ms (~20% lower); five-solve handler2.036→1.899 ms. All
responses match. This distinguishes the noisier server path from the tight
.1688→.1278 ms benchmark. The temporary baseline server is stopped, and the
optimized backend remains live on port8019. Source reviews found no blocker.

### Connected stairs and visible movement routes

Human request: add stairs between floors and from ground to cliff, and ensure
pathfinding works. Add a connected-building preset/default while retaining the
plain, stair-free sensory fixture. Use the existing broad 2H flight (2×3 body,
lower y+3, upper y-1, 25ft cost) and 2×2 spiral2H (lower[1,0], upper[1,-1],
20ft sandbox cost), rotated with their assets. Cut upper shafts; provide landing
supports and remove cliff faces only across the actual stair entrance. Add two
rim access flights. No new artwork or character simulation.

Movement uses distinct XYZ support nodes, same-floor cardinal edges and authored
bidirectional stair links. Prepare the graph per scene edit; Dijkstra returns
range-limited reachability plus a selected target's route and cost. Block movement
across walls/windows/closed doors, including intermediate boundaries along a
stair link at the existing foot+0.5-height sample. Links remain authored stair
traversals, not a new solid-volume walking simulator. Explicit costs are optional
for legacy scene links; absent cost retains Euclidean endpoint distance.

Add a Move destination picker and route overlay, with stair entrances/exits shown.
Stair erasure removes its links; erased landings invalidate paths; undo/import
restore the edited scene. Validate climb/descent, two floors sharing XY, weighted
shortest routes, range, wall/door changes, missing supports, and browser fixture /
route selection / stamp rotations / save/load in one batch after implementation.
Retain all sensory modes and timing controls. Existing anti-slop/anti-OOP reviewers
and adherence tracker apply. No production navigation changes or broader physics.


Implemented the connected default and retained the No stairs sensory fixture.
Six assemblies / ten bidirectional links connect both buildings and two rim
access flights. The scene has 1,382 supports and 29 probes. Broad/spiral shafts
use existing authored layouts. Movement prepares its graph only when requested;
first graph preparation is labeled accurately. Dijkstra returns a route/cost
with the existing range-limited reached set. Crossed walls/windows/closed doors
block links, and missing landings disable them. No production file changed.

55 API tests pass. The dedicated stair check passes all four rotations for both
authored types, eight full-scene routes, reverse travel, route picking, export /
import and erase/undo. Review found that deleting a stair's body anchor could
leave live links; corrected by erasing the owning connector and covered through
real UI input. Erase stairs also accepts body cells rather than only the anchor.
A ground↔top costs120ft; B110ft; court→north/south landings55/60ft. Movement solves
in those checks cost0.36–0.46ms, separately from scene preparation. Source artwork
is unchanged; small legacy stamps remain labeled illustrative. The normal
TypeScript/production build passes. Current API port8019 serves this checkpoint.
The full existing sensory/editor browser suite also passes on No stairs after
adding the new default. Final review caught overlapping stairs sharing an anchor:
erasure now gathers every affected connector ID, and the model/browser check
covers the overlap plus body/landing deletion. Rebuilt frontend passes. No
outstanding source-review finding remains; movement stays an authored support
and connector graph, not a full solid-volume or character locomotion system.
