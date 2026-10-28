# XYZ structure and query examples

28 October 2026. Branch `feature/xyz3d`; managed worktree `/home/tommaso/.codex/worktrees/xyz3d/dnd_engine`. Runtime source is unchanged from `38c4b0e63f`. This is an interactive behavioral discussion, not an engine implementation or a selected production algorithm.

## Human direction

Continue from the principles already discussed: real XYZ support locations, structural edges/walls/openings with independent height and source-aware orientation, the simple one-supported-edge authoring rule, and preserving current planar algorithms and speed wherever possible. The previous separate-construction-panel/single-playable-Tile workaround is set aside.

**Do not reuse the old XYZ plan.** The human explicitly rejected treating it as a design starting point. Old work is evidence of failed approaches only. The assistant's initial attempt to recover it as the governing plan was incorrect and has been superseded.

The human asked to see structures and query behavior before choosing an implementation. Their projection idea is the subject of the visual: when above, project visible lower surfaces into the 2D view; when below, ignore higher planes. The word "visible" still needs an agreed obstruction rule. Roof hiding for drawing, excluding upper receivers from a physical query, and projecting already-admitted receivers are different operations.

## What the comparison actually demonstrates

The left panel is one explicit interpretation: retain every receiver on or below the source's support height, project queries to the source sample height, and use vertical walls that intersect that height. It does **not** select a single canonical floor in world storage. It ignores horizontal slabs in that projected query. This is an illustration to inspect, not a claim that it captures the human's entire intended rule or every possible use of a 2D solver.

The right panel uses simple independent geometric checks to make intervening structures visible. Straight sample-to-sample segments test horizontal slabs and finite vertical intervals. These per-target checks are a tiny demonstration/oracle, not a proposed production implementation and not performance evidence. There is no recommendation to substitute ray casting for current batched visibility.

Both panels use identical geometry and sources. The display-only cutaway fades geometry above the source without altering either query's classifications. This makes roof hiding independently inspectable.

## Structures

| Example | Distinction exposed |
| --- | --- |
| Balcony | A descending line from far back crosses the observer's own slab; near the edge it can leave the footprint before descending. |
| Sealed stacked floors | Separate real receivers share XY; an opaque slab separates them. |
| Shaft / stair opening | Access through a bounded opening differs from access through intact floor. The drawn stairs do not establish optical/effect access. |
| Bridge | Low-to-low access below a deck can be clear while the same-XY upper/lower query crosses it. |
| Door + upper masonry | A clear lower doorway and a solid upper interval must be distinguishable. |
| Glass | Optical transmission and physical-effect access can differ by explicit face policy. |
| Low wall below balcony | A wall omitted at source height may still intercept a descending line. |

## Query assumptions, deliberately not gameplay decisions

- This is a fixed-Y X/Z section with ten sampled columns. It cannot prove routes around objects in Y.
- Each sample sits 0.6 existing height steps (three feet) above its receiving floor. This illustrative offset is not a new creature-eye/body model or a rule adopted from the old plan.
- The range slider uses `max(abs(delta_x), abs(delta_z))` in five-foot units for the demonstration. It does not redefine any spell, sense or movement metric.
- Vision shows geometric access only; darkvision, illumination requirements, concealment and perception policy are absent.
- Light shows transmission. Marker opacity is illustrative attenuation, not engine brightness.
- Direct AoE shows origin-to-receiver physical access. It is not a universal rule for spells or Fireball.
- Connected-air AoE is an explicitly unapproved alternative: four-neighbour fill on a quarter-step X/Z air lattice inside the finite section and range. It can travel around a ledge/low wall. This is neither the movement graph nor the selected production propagation rule. Whether such vertical wrapping is desirable is one of the visual questions.
- Ground patches stay on the receiving support level and require connected floor cells in the section; they do not copy to another height with matching XY.
- Glass is explicitly configured to transmit vision/light and block the demo's physical propagation. Real effect exceptions remain owned by their existing rules.
- Slab/wall grazes count as blocked in this toy. The primary examples do not rely on grazing. Floor-top visibility and entity visibility are not separately modeled here.

## Saved output and checks

The editable conversation visualization is `xyz-structure-rules.html` in the task's durable visualization directory:

`/mnt/c/Users/tommaso/.codex/visualizations/2026/10/26/01a17796-2588-7f20-bef8-492da9f98471/`

The same directory contains the local preview, browser check script, screenshots and `xyz-visual-checks.json`. The browser checks cover 17 explicit outcomes, all 35 structure/query combinations, display-only cutaway invariance, and layout at 800/360 pixels. They validate the demonstration, not engine gameplay or performance. No engine, SDK or Godot files were edited.

## Current code observations retained independently of the old plan

The current path search uses padded arrays, fixed neighbour offsets and lazily settled edge bits (`dnd/core/gridmap.py:5196`). A generic neighbour callback rewrite is not automatically a minimal change. Preserve actual fast paths and measure any future change against current code.

Direct propagation and connected propagation already have different owners (`gridmap.py:6361` and `:6387`). Real XYZ receiving identities should not erase that difference. Current AI uses the player seat/menu/Preview; memory history is bounded and replay uses the objective log. None of those completed changes is reopened by the XYZ discussion.

The old performance figures are not a current baseline. This visual makes no speed, memory, parity or production-readiness claim. The next conversation should settle the example outcomes before an implementation strategy is written.

## Occupied-space source samples — 28 October follow-up

The human proposed using corners of the occupied box instead of the original
single eye point, retaining entity height and an upper-centre sample. The
[2024 DMG line-of-sight rule in the licensed Roll20 compendium](https://roll20.net/compendium/dnd5e/Rules%3ARunning%20Combat?expansion=33359)
uses a source-space corner and an unobstructed line to some part of the target
space. It does not define an eight-corner 3D sampling scheme. Finite box samples,
heights and tolerances remain our explicit computational approximation. Cover
uses a separate corner-count procedure; a visibility union is not cover.

The original cliff failure was caused by centre sampling: the eye stood 2.5 ft
back from the lip. Its ray to the adjacent lower tile hit the upper floor 0.5 ft
before the lip. The proposed upper-corner samples reach that lower tile.

Offline experiment: same 1,402 supports, all 25 observers, 150-ft radius, 4-ft
source and target heights. Compare the existing centre point, four upper box
corners plus upper centre (five), and all eight corners plus upper centre (nine).
Samples are inset by 0.00001 tile from lateral boundaries; lower samples are
that far above support. This prevents an outgoing ray from skipping a wall
because its source lies exactly on the wall plane. A closed-wall case is checked.
Receivers remain the existing centre points, not sampled target volumes.

| Sources | Repeated kernels | Shared XY + source-height batch |
|---|---:|---:|
| Centre only | 1.81 ms | — |
| Five upper samples | 8.78 ms | 6.92 ms |
| Nine box samples | 15.79 ms | 10.78 ms |

Geometry preparation is 0.90 ms separately. These are the median of per-observer
medians, with nine measured samples after warm-up and rotated method order;
HTTP, rendering and reference comparison are excluded. Five-source batched
medians range 6.59–7.82 ms, nine-source 10.35–12.06 ms. No claim applies to larger
maps, arbitrary entities or the eventual target-volume rule.

Five upper samples fix the immediate lower-cliff target. Adding bottom corners
finds seven additional receivers each for top-front observers 14 and 17, and
none for the other 23 observers. These gains show that five and nine are genuinely
different approximations, not interchangeable optimizations. All 25 batched
results match repeated calls; six observers match the scalar reference. The
script is `mapeditor/scripts/probe_samples.py`, output is ignored
`mapeditor/artifacts/source-sampling-results.json`.

Likely next optimization to measure: centre first, then evaluate additional
sources only for unresolved targets, retaining shared XY work. This is not yet
implemented or timed. Source-only sampling can be asymmetric and can miss a
visible part of a target whose centre is occluded; completing space-to-space
visibility requires target-space treatment as well. Height should ultimately
belong to each observed/observing entity instead of the current shared slider.
Point light sources should not acquire creature-sized sampling automatically.
The running app still uses its original point rule; this diagnostic does not
change the default, the light model or the production engine.

## Minimal 2D approximation iteration

The human rejected the nine-source 10 ms path and explicitly prefers plausible,
cheap 2D-based behavior over exact 3D geometry. A ground-floor-only comparison
is accepted as a performance baseline, not geometric parity. The actual current
production directional FOV on 646 ground tiles / 160 edges / nine origins costs
0.115 ms per fresh array result, 0.122 ms including tuple output. Result caches
were cleared outside timing; settled static topology remained prepared. Cached
answers cost 0.002 ms and are not the target baseline. Map construction was
284 ms; its first topology/route solve was 48 ms. See `scripts/baseline_2d.py`
and ignored `artifacts/production-2d-baseline.json` under mapeditor.

Algorithm directions considered from primary descriptions:

- [Rotational 2D visibility sweep](https://www.redblobgames.com/articles/visibility/)
  shares wall-endpoint angular events, but adopting it would replace our current
  directional-grid behavior and need additional cross-floor assumptions.
- [Symmetric shadowcasting](https://www.albertford.com/shadowcasting/) and
  [permissive tile visibility](https://www.adammil.net/blog/v125_Roguelike_Vision_Algorithms.html)
  have different corner/space models. They are useful references, not reasons
  to silently change existing wall/window rules or claim exact 3D coverage.
- Spatially indexed finite-plane rays would remove the measured 260-span scan,
  but preserving nine 3D sources is no longer the requested target. The proposed
  native kernel was not implemented after the human's correction.
- Selected: reuse production 2D entry rules and precomputed supercover routes,
  encode each floor as bits, and reduce all floor masks in one traversal. The
  only new spatial policy is an explicit binary cross-floor gate.

Iterations on all 1,402 supports and 25 observers:

| Candidate | Median kernel | Result |
|---|---:|---|
| Flat floor projections | ~0.09 ms | Fast, but directly sees through ceilings; control only |
| Add intervening-floor gap check | ~0.147 ms | Blocks own ceilings/decks; permits views across open court and over cliff lip |
| Pack floor-gap bits into the same route reduction | ~0.112 ms | Same results with one traversal; selected default |
| Add optional near-drop distance gate | ~0.130 ms | Adjustable binary heuristic; no change on most of this fixture |

The default rule requires source/target floor wall paths to be clear. For each
floor between their heights, some cell along the XY route must lack that slab.
Cliffs are ignored for cross-height routes; same-floor walls and cliffs still
block. Range is planar. A continuous slab blocks direct up/down sight. Openings
at different heights need not align on one physical ray; distant lower walls
can overblock because the endpoint-floor projections are both checked. These
are explicit approximations to inspect in the app, not unresolved parity bugs.
From room-centre observer 1, the default sees all opposite-storey centres and
none directly through its own upper floors. Cliff observer 22 sees the adjacent
lower tile. Raw flat mode exposes its own upper floors and remains visibly
labelled as having no ceiling rule.

The live selector defaults to `2D + floor openings`; comparison against the 3D
point solver is optional and labelled as differences. No production solver was
changed. There is no source-corner fan in the new default. Movement is unchanged.
One scene's preparation is kept until document/point-height changes, never query
answers. Warm API five-solve requests measured 0.126 ms median kernel, 0.717 ms
scene check and 1.64 ms total handler; direct HTTP round trip was 8.2 ms median.
An edit rebuilt the scene in 3.20 ms. A cold process also pays ~52 ms once to
initialize the production route table. Browser/proxy/JSON time is separate.

41 backend checks cover wall/door/window behavior, floors, cliffs, bridges,
near-drop cutoff, edit invalidation, mask widths, fractional point-height
identity and far-away tiles. Browser acceptance includes all 25 observers for
all three approximation policies, along with prior editing/rendering checks.
Review found and corrected rounded floor identity and query-window sizing;
out-of-range distant tiles no longer force a larger uncached route table.


## Height bounds and precomputed corner offsets

The human proposed blind-distance / visible-depth tables by height, then asked
to include the four source corners plus centre. Implemented as optional modes
`height_limits` and `height_corners`, retaining the floor-opening default.

For source eye S, target eye T, slab H, the crossing fraction is
`f=(H-S)/(T-S)` when `0<f<1`. A map opening from distance a to b along that bearing
permits target distances `a/f < D < b/f`. Disjoint openings form a union and
crossed slabs an intersection. Heights alone cannot determine these bounds:
actual edge distance and direction still come from the live map. Looking up
occupancy at the projected crossing is the equivalent, cheaper implementation.

Example with a four-foot eye height: an observer 2.5 feet back from a ten-foot
cliff needs a lower target more than 6.25 horizontal feet away to clear the lip.
The adjacent five-foot tile centre is hidden. Moving the source sample to the
front corners removes that setback and sees the nearby lower tile. Looking up
from four feet to a ten-foot upper floor, a front edge a feet away limits visible
depth behind the edge to `2a/3`. Thus this gate handles both kinds of bound.

For a source-corner XY offset c the crossing is
`centreXY + f*(targetXY-centreXY) + (1-f)*c`.
Fractions and corner offsets are precomputed per source level, target level and
slab. The corner retry only handles targets blocked by the centre floor test;
one corner must remain clear through all slabs. Four corners are inset by
1e-6 tile to stay inside the source square. Every sample has the selected point
height; targets and range remain centre-based. This is a source footprint test,
not eight cube corners, creature silhouettes, cover, or wall-corner peeking.

Measured 30 warm samples per method per observer, rotated order: floor openings
0.131 ms, formula 0.196 ms, table 0.182 ms, table+corners 0.277 ms. The complete
scene has 1,402 receivers and 25 observers. Table storage is 216 bytes plus 1,728
for corner offsets; complete flat preparation 1.03 ms separately. Production's
previous ground-only comparison was ~0.12 ms for 646 tiles; this candidate does
not claim to equal that smaller workload. The previous full five-source shared-
XY geometric solver cost 6.92 ms and has different wall semantics.

The centre and corner floor gates match independent scalar floor faces for all
25 observers. The complete centre approximation differs from full point rays by
150 extra / zero missing cells across 35,050 observer/receiver pairs, versus
2,663 / zero for floor openings (which also uses planar range). The complete
corner approximation differs from full five-source rays, with the same centre
range, by zero extra / 562 missing cells. These remaining wall differences are
intentional: one centre-based 2D wall pass is shared, so it cannot peek around
walls. These are fixture results, not a global correctness claim.

API checks include the cliff near blind tile, upper-deck visible depth, an
adversarial two-slab case where different corners separately clear each slab but
no single corner clears both, closed wall/window/door behavior, eye-height edits,
closed floor seams and matching XYZ light bands. See the sandbox README and
`mapeditor/scripts/bench_height_limits.py` for reproduction.


### Centre-height cost reduction

After the human asked to reduce .18 ms, profiling showed roughly half the cost
in repeated floor selection, coordinate arrays and seam handling. Batch all
centre slab crossings using prepared receiver/fraction/slab-offset associations;
retain the independent formula implementation and all query semantics. Paired
actual old/new kernels: centre .1688→.1278 ms (24% lower), corners .2582→.2267 ms,
floor openings .1087→.1083 ms. Each side uses 100 fresh warm queries per observer
on all 25 observers; these are kernel times, not request latency.

The tradeoff is 71,882 additional prepared bytes and .076 ms extra flat setup
(1.001→1.078 ms) on the fixed scene. Associations grow with receivers and crossed
levels; no per-origin query answers or new unbounded caches are retained. Fixed
masks and 1,680 randomized old/new masks match. 48 API tests and the independent
centre/corner floor checks pass. The anti-OOP reviewer also validated 300 random
cases against formula and scalar floor intersections. Paired source/evidence:
mapeditor/artifacts/flat_before_height_speed.py and height-speed-results.json;
runner mapeditor/scripts/bench_height_speed.py. The existing solver option now
uses this implementation with no change in visible rules.

A paired HTTP check over all 25 observers confirms ~20% lower centre kernel in
the real server path (.2089→.1666 ms), with identical answers. Five-solve handler
median2.036→1.899 ms; HTTP/JSON latency is not included. Browser checks for both
height modes pass at room, court and cliff probes. The server-path kernel is
noisier than the tight warmed benchmark; both are recorded rather than treating
0.128 ms as guaranteed UI latency. Temporary baseline server stopped; current
port8019 backend is refreshed. See height-speed-http-paired.json and
height-speed-browser.json in mapeditor/artifacts.
