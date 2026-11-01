# Selected wall geometry — 1 November 2026

The human explicitly authorized extending physics for the selected workshop
broken, diagonal and curved walls. This follows the completed half-wall and
client-content batches; it does not replace the remaining prop census work.

## Implementation

1. Extend the existing immutable wall-assembly geometry data with an optional
   top profile and finite planar clip. Segment profiles use normalized fraction along the
   centerline; clipped ring profiles use angle. Absent fields preserve current
   wire values. Preserve source origins, actual thickness, cardinal rotation
   and angular phase. The selected circular pieces are clipped annuli, not full
   rings or arbitrary-radius structures. Values are authored physical envelopes;
   tiny fracture relief and individual coping triangles are not reconstructed.
2. One ordinary WorldItem owns one local shape, health and destruction. Resolve
   local geometry against its committed placement. No caster, spell condition,
   component-per-sprite, air Tile or automatic walkable top. Existing supporting
   floors remain explicit. Overhang contributes collision/contact candidates,
   not extra support requirements.
3. Add finite-shape intersection to the existing pure wall geometry module.
   Clip against real thickness/end caps, base and variable top; share this math
   between scalar queries and batched array queries. Preserve six-foot sight
   samples and the existing body-band policy for walking/flying/transfers.
4. Index placed ordinary shapes locally. Existing movement, sight/light,
   propagation and contact entry points read that geometry. Geometry owners
   contribute no contradictory full-cell/full-edge blocker. Update nearby
   movement-cache entries, sight dependencies and old/new bounds on placement,
   destruction, relocation and retirement. Legacy maps without shaped walls
   retain the existing band/line-store fast path. Do not rewrite spell ownership.
5. Publish resolved shapes through existing construction_geometry with no spell
   owner. Preserve camouflage, observation, deltas, cold replay and SDK decoding.
   Finite overhang adds optional `touched_cells` to the existing placement: sparse
   observation/contact addresses, never extra supports or filled cells. The cold
   fold uses that recorded membership rather than duplicating geometry in SDKs.
   Regenerate schema/SDKs for these added optional data under repository policy.
6. Author the finite stone/redwood static profiles, two diagonal headings and
   selected tower/arena clipped pieces, plus three-cell runs and opening bays
   using existing independent wall/window/door owners. Optional bases/films
   remain presentation; they never select physical collision.

## Acceptance

Batch tests after implementation: two rays at different heights within one
five-foot band distinguish a real notch; a diagonal blocks its volume and end
caps without filling neighboring cells; a clipped curve leaves its hollow side
and unselected ring cells open. Movement/pathfinding and reach agree with those
shapes; direct sight and field/light results agree. Damage/removal clears the
same owner's geometry and invalidates cached answers. Support/parent checks do
not create floors or force overhang to have a floor. Real publication and cold
replay retain the same geometry. Existing solid-wall, spell-wall and shared-line
checks remain green. Measure the same flat public query before/after and a
representative mixed shaped-wall scene, reporting preparation and warm cost
separately; do not rerun wider benchmarks until noise hides a regression.

## Source boundaries

Source evidence stays in Factory. Straight per-family height profiles are in
library/authored/wall-family-static-v5/SOURCE_MANIFEST.json, variants[].height_profile_native.
Stone overrides the global recipe profiles. Source center X is .36328125 stone
(.36325 half), .36875 redwood; tangent Y is -.5..+.5. Full widths .3990625/.3475,
half widths .3511/.32718; full H2.035 and half H1. Diagonals are already recentered
around zero, length sqrt(2), retaining full width. Their source X offset must
not be applied twice.

Tower: inner/outer R16/16.75, H1, selected centered cells (16,5)/(16,6).
Arena: inner/outer R26/26.3, H2.3, selected cells (20,17)/(20,18), mounted at H3.
Global centers are (.5,.5); subtract the owner cell to author local geometry.
Each source cell clips to its center ±.5. Broken curve tops are the selected
piecewise-linear angular profiles; rotate their angular phase with the path.
Source manifests and producer curve selection retain mesh-quantization details.
No textures, meshes, masks, bank paths or art IDs enter runtime.

## Reviews

Anti-OOP review: ordinary data ownership, DAG imports, shared geometry math,
local invalidation, no fake spell owner or parallel full-cell obstacle.
Anti-slop review: actual behavior witnesses, selected-source bounds, no deferred
shapes relabeled complete, no unrelated systems. The plan-adherence subagent
tracks this geometry work and the remaining prop content together.

## Completed implementation and qualification

Implemented all six steps: 26 finite profiles (14 straight states, four
diagonals, eight clipped curve states), retaining the existing two half-wall
IDs, and native placement/run/opening-bay helpers. The separate omitted-prop
batch was committed as dcaa81631d; the source census and catalogue followed in
cfeee9c2d9. No artwork or Godot code was changed.

Schema 29 publishes the optional height profile, clip rectangle and explicit
removed cells through construction_geometry, plus touched_cells for observation
membership. Both SDK contracts were regenerated. The new world fold vector
checks that overhang observation membership never becomes a floor support.
Partial cuts retain surviving upper material and follow relocation/rotation.

The final anti-OOP source review found no remaining blocker in its targeted
scope. Corrections during review covered body-band touching, placement and
orientation notifications, partial cuts, exterior surface visibility, vertical
terminal-cell clipping and clipped-curve visual end caps. The anti-slop tracker
confirmed selected-source coverage and concrete run/opening recipes.

The existing target-cell surface policy remains: optical/propagation rays stop
at entry to the target XY cell and sample-height band; earlier material blocks.
This preserves visible wall surfaces and does not add per-actor subcell
occlusion. Physical hand/body/projectile access retains full-segment checks.
Curve chord subdivision is used only for the existing planar volume-effect
render clipping; authoritative finite-solid intersections use analytic arcs.
Raised/cut walls omit optional lower render planes while still filtering the
actual top sight line. Generic prop mounting still requires a cardinal receiver.

Focused evidence, with failed attempts retained rather than called passes:

- Initial new-geometry batch: 32 passes and one test using the wrong Routes
  interface; corrected to the public has_route query.
- Geometry/legacy/publication batch: 79 passed in 19.31 seconds.
- Additional shape/lifecycle/fold checks: 41 passed in 22.31 seconds.
- Broader walls, spells, shared-line oracle/reach, XYZ, schema, Python SDK and
  architecture batch: 582 passed and one failure in 127.64 seconds. The new
  stone window bay incorrectly supplied its lining as a visual variant. The
  helper now authors the existing E/W face appearances, rotated with the bay.
- Final geometry/content/world-fold/real publication and cold replay/dependency
  batch: **85 passed in 114.99 seconds**, including the corrected opening bay.
- TypeScript SDK: **95 passed**, none failed.
- Added a partial-cut step to the publication/replay witness after that batch:
  **1 passed in 6.46 seconds**, covering the cut delta, later destruction,
  reconnect and disk-only replay. Its initial generic parent was unfinished,
  then unsupported as a generic Event by capture; the fixture now records a
  typed, completed WorldModifiedEvent with before/after states. No runtime
  publication change was needed. The preceding focused batch also passed all
  17 native shape checks.

These batches overlap; their counts must not be added into a claimed distinct
suite total. No new full-suite or clean-machine performance qualification was
run. Tests/line_oracle.py is an unrelated existing working-tree edit, preserved
and excluded from this commit; the broad regression used that working tree.

### Measured cost

Repeatable script: devtools/bench_shaped_walls.py. Same 24×16 floor, six walls,
128 origins per round (exceeding the 64-entry FOV cache), five rounds, range 12.
Base dcaa81631d and candidate used Linux temporary source copies and the same
venv to avoid WSL filesystem-read differences. Other machine jobs were active.
Preparation and first-field costs are separate from warmed uncached fields.

| Scene | Preparation ms | First field ms | Warm median ms | Round range ms |
| --- | ---: | ---: | ---: | ---: |
| Base, six legacy walls | 21.232 | 4.281 | 0.0906 | 0.0857–0.0964 |
| Candidate, six legacy walls | 24.056 | 4.788 | 0.0949 | 0.0922–0.1026 |
| Candidate, six finite walls before knot batching | 23.490 | 5.142 | 1.4376 | 1.3879–1.4573 |
| Candidate, six finite walls after knot batching | 26.382 | 4.787 | 1.0667 | 0.9318–1.3379 |

The ordinary scene's warmed delta is +0.0043 ms with overlapping ranges;
preparation/first-field numbers are higher. This does not prove zero regression.
The finite scene pays for actual shape intersection; batching profile knots
reduced measured cost but leaves about 1 ms per warmed field in this fixture.
No wider timing run or tolerance change was used to declare that cost absent.
Bounded evidence stays here; temporary source copies/profiler files are not
repository artifacts. The handoff records the remaining client adoption and
visual clipping limits.

The user's roof question was checked separately: elevated support slabs already
serve as flat roofs, while place_skylight only authors its visual frame. No
general pitched-roof authoring helper exists. That question does not extend
this implementation into a new roof system.
