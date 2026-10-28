# XYZ spatial playground

Local, experimental Pixi editor on `feature/xyz3d`. Start with two three-storey
buildings with 9×7-tile rooms, ten clear tiles apart and open facing façades.
The connected default has 29 probes: four stair-landing probes plus the original
25 probes. Those cover each room's exact centre and the middle tile of
its open-front row, the courtyard, the ground
behind each building, both outer ends of the courtyard, and paired cliff-rim
positions on every side: one on the outermost border tile and one on the inner
edge overlooking the basin. The original lower rectangle is centred inside a four-tile-wide
raised rim on every side. Its inner cliffs rise from Z=0 to Z=2 (ten feet);
the whole rim is tiled and walkable, including its corners. No game session or
character is needed. Production engine code is unchanged.

## Run

From the backend worktree:

```sh
uv sync --locked --compile-bytecode
python3 mapeditor/scripts/prepare_assets.py
npm --prefix mapeditor ci
bash mapeditor/scripts/dev.sh
```

Open <http://localhost:5178>. API documentation is at
<http://127.0.0.1:8019/api/docs>. Vite proxies `/api` to the isolated Python
service. The service reuses pure production 2D geometry helpers; it creates no
game session and changes no production engine state.
The two services can also be run separately:

```sh
uv run --no-sync python -m uvicorn mapeditor.backend:app --host 127.0.0.1 --port 8019
npm --prefix mapeditor run dev
```

## Use

- **Buildings + stairs** is the connected default: broad flights in A, spirals in
  B, and north/south stairs onto the cliff rim. **No stairs** restores the earlier
  sensory benchmark fixture without changing its geometry.
- **Move** shows reachability within the range budget. Choose a destination from
  the dropdown or click **Pick destination on active floor**. The cyan route and
  its distance appear; the observer remains the start point. Raise the budget
  for long trips around the rim (the courtyard-to-west-rim route costs 190 ft).
- Broad/spiral stamps use their authored orientation and open an upper shaft;
  the compass selector gives the direction of ascent. **Erase stairs** accepts
  any body tile at its base or either landing and removes that assembly's links.
  Erasing its supporting body floor also removes its connections. Undo restores
  the full edit; erasing a stair does not magically fill its shaft or cliff cut.
- Choose a floor height. Click/drag to paint floor tiles or boundaries; the
  selected compass side determines which edge of the tile is edited. North/west
  normalize to the neighboring cell's south/east collision edge, while retaining
  the artwork's owning side. Two perpendicular walls painted from the same tile
  automatically draw as a matching corner. Erasing/replacing one restores the
  straight piece; the two collision edges remain independent.
- Wall, window, closed door and open door replace the same edge. Toggle Door
  changes an existing door; Erase Boundary clears it.
- Click **Run probe** after editing. Select named observers or pick an existing
  floor at the active height. Receiver maps on the right expose all floors,
  including ones hidden by upper artwork. Click a receiver map to inspect its Z.
- The default **2D + floor openings** mode uses ordinary 2D sight with a cheap
  ceiling/deck rule. The selector also offers a near-drop distance variant, a
  flat control with no ceiling rule, and the previous exact point solvers.
  Comparison is optional and reports intentional differences from 3D point sight.
- Point height defaults to the decided six feet at both ends. The older
  four-foot height/corner experiments remain explicit diagnostic settings.
- **View / edit layer** buttons select Z directly. In Focus mode, the chosen
  layer is opaque and **Other layers** sets the opacity of all remaining levels.
  Manually choosing a layer turns off **Follow observer's layer**, so cycling
  observers does not move the layer being inspected. Re-enable it to follow.
- **Normal rendering** shows every layer at full opacity, without the active-Z
  construction grid. **Return to layer view** restores the previous Focus,
  Cutaway or Solo mode. Probe overlays and the wall-hide toggle stay independent.
- **Hide/Show sensory highlights** independently toggles the coloured tile
  overlays and target-result colours in any view mode. Numbered probe locations
  and the selected observer remain visible; results stay in the side panel.
- **Hide walls, doors & windows** removes boundary artwork only. All geometry
  remains in solver queries; visibility results and exported maps are unchanged.
  Terrain cliffs remain drawn.
- Middle/right drag pans; wheel zooms; Q/E rotate the view left/right; R changes
  placement orientation. Cutaway and Solo let you edit below another floor.
- 1/2 select the previous/next named observer, wrapping at either end. Probe 7
  remains the central courtyard point in the default three-storey fixture;
  the four extra exterior probes are also at Z=0.
- Export/Import preserves the full XYZ document, probes and connectors. Undo
  restores an edit stroke or a preset replacement. Reload starts the default
  fixture; export a scene you want to keep.
- Rebuild the fixture with 1–6 storeys to measure added receivers and overlap.
  Switch implementations, compare their output, or time five calls on the same
  prepared geometry. Export the last 200 measurements.

## Rules under test

The default is now an explicit 2D approximation, following the human's preference
for plausible results at production-2D cost rather than exact height angles:

- Same-floor sight uses production 2D boundary/diagonal-entry rules.
- Cross-floor sight must pass the wall tests for both endpoint floors. Cliff
  faces are ignored for these cross-height tests so the lip can be looked over.
- Each intervening floor must have an opening somewhere along the projected
  map route. A continuous ceiling/deck blocks the view. Openings need not align
  on a physical 3D ray; this is intentionally more permissive than the old rule.
- Range and bright/dim light bands use XY distance. Height selects floor and
  wall layers, not a ray angle. Movement keeps its existing floor graph.
- The optional near-drop mode rejects nearby cross-floor targets unless the
  higher endpoint occupies an edge tile. Its cutoff is adjustable; it is a
  binary distance heuristic, not an angle calculation.

The plain flat control omits the floor-opening test and therefore sees through
ceilings. It is retained for comparison, not selected by default.

Two additional height-limit modes test the human's table proposal:

- **2D + height limits:** precompute `f=(H-S)/(T-S)` for source eye height S,
  target eye height T and every crossed floor H. Check floor occupancy at
  `sourceXY + f*(targetXY-sourceXY)`. This implements the before-visible / still-
  visible bounds without constructing distance intervals. Floors at endpoints
  are excluded and floor seams stay closed.
- **2D + height limits · 5 points:** first try the centre, then four corners just
  inside the source tile at the same point height. Their crossing offsets are
  precomputed as `(1-f)*cornerOffset`. One consistent source must clear **every**
  crossed floor. The target stays at its centre. This restores visibility of
  the lower tile immediately beside the ten-foot cliff.
- Both modes retain one centre-based 2D wall test. They do **not** add wall-corner
  peeking or claim full five-ray geometric visibility. Range and light bands use
  centre-to-centre XYZ distance, so corner samples do not extend range. Source
  and target currently use the same selected point height above their supports.

The two **3D point** modes retain the earlier rules:

One unit is five feet in X/Y/Z. Floors are distinct opaque horizontal surfaces
at the same XY; they are not flattened to one canonical tile. Boundaries are
finite-height faces, two steps tall by default. A window has a transparent
opening from 0.5 to 1.8 steps above its base; sill/header remain opaque. Open
doors have no blocker. Edge/corner touches block; ray endpoints are excluded.

Vision is a point-to-point geometric query at the adjustable height above each
support (default four feet). It does not implement creature senses, partial
cover, silhouettes or illumination-dependent perception. Light shares this
occlusion, labels the inner half of the radius bright and the outer half dim;
it does not shade the sprite artwork. Range is Euclidean in XYZ.

Under the 3D point modes, probes named “edge” stand at the centre of the edge tile, 2.5 feet back
from its boundary. At the ten-foot cliff, the four-foot-high observer's ray
toward the adjacent lower tile hits the upper floor before reaching the lip.
It cannot see that target under these sampling rules; leaning over the edge
is not modeled.

Movement uses Dijkstra on a prepared graph of distinct XYZ supports. Cardinal
same-height steps cost five feet. Only authored stair links connect heights;
sharing XY never connects floors. Broad 2H flights use 25-foot bidirectional
transfers; spiral 2H stairs use a 20-foot sandbox transfer. Legacy links without
an authored cost retain their Euclidean endpoint distance.

Wall/window/closed-door boundaries block both cardinal movement and stair-link
crossings at the existing support+0.5 movement sample. Open doors pass. Missing
landings disable their links, and map edits rebuild the prepared graph. Stair
shafts are explicitly authored floor openings; the graph does not infer a solid
stair volume or body-clearance envelope. Broad/spiral layouts are registered from
existing source geometry; the older small timber/stone stamps remain illustrative.
No creature size, stamina, collisions with actors, or intermediate tread stops
are simulated. The plain **No stairs** fixture remains available for comparison.

The connected three-storey fixture has 1,382 surfaces, six stair assemblies, ten
links (two per broad flight, one per spiral) and 29 probes. A has two broad
flights, B two spirals, and the basin two broad flights to the north/south rim.
Upper shaft tiles are removed and cliff faces are cut only across those access
flights. Example routes: A ground-centre to top-centre 120 ft; B 110 ft; courtyard
to north/south upper landings 55/60 ft. Reverse trips have the same costs.

Movement graph preparation is lazy: sensory-only queries do not pay for it.
The first Move call reports its setup as preparation; later queries reuse the
graph but solve again. The eight connected-route checks measured about 0.36–0.46
ms per reachability+route solve on the fixed scene. This is a movement workload,
separate from the sensory kernel timings below. The first graph/scene request
included ~6.5 ms of preparation; warmed scene checks were ~0.45–0.83 ms.

Validation: 55 backend tests pass, including weighted route selection, ascent /
descent, range boundaries, wall/window/door changes and missing supports. Run
`node --experimental-strip-types mapeditor/scripts/stair-check.mjs` with the
services running for authored stamp rotations, full-fixture paths, browser route
picking, erasure, undo and save/load. Screenshots and raw results are under ignored
`artifacts/stairs-*.png` and `stair-check.json`.

The timber/stone bridge stamps preserve upper and lower support identities.
Their initial optical model is the flat deck only: bank, girder and curved
underside artwork is **not collision geometry yet**. This is displayed in the
editor. Do not treat a successful bridge query as physical asset qualification.

## Solvers and measurements

`floor_gaps`, `ledge_near`, `flat_layers`: reuse production supercover route
tables and directional wall-entry rules. Floor states are packed into bits;
one route traversal reduces all layers together. The floor-opening version
also packs missing-floor bits into that same traversal when they fit one word.
No 3D ray fan, compiled extension or voxel volume is introduced.

`reference`: Python segment intersections against finite wall and floor faces.
It is deliberately simple, independent of the optimized intersection path.

`shared_xy`: NumPy computes a crossing once per XY receiver and boundary plane,
then evaluates heights for stacked receivers. Floors use occupancy grids per Z
instead of a receiver-by-floor-tile tensor. This is native NumPy arithmetic in
the backend, not a production-engine solver or a JavaScript visibility mock.

The older shared-XY candidate still loops over wall spans and floor levels. Linear scaling with
added tiles is a hypothesis to investigate, not an established property.
Neither implementation comes from the rejected historical XYZ plan.

The UI reports preparation, selected solver kernel, server handler total, CPU,
and browser round trip separately. Server total includes repeats and optional
reference comparison; it excludes HTTP parsing/validation and response JSON
encoding. `solve_ms` is the median when repeating; individual samples are
exported. Browser round trip includes proxy/network/JSON overhead. Do not compare
the cold first browser call to warmed kernel times.

One prepared scene is retained while its document and point height are unchanged;
edits rebuild it. Probe answers are never cached. The UI labels reuse and still
times document checking. The production route table also has a one-time cold
initialization cost. All subsequent queries reuse that geometric table.

On the 1,402-surface / 25-observer fixture, the floor-opening kernel measures
about 0.11 ms; the actual production ground-only 646-tile baseline is about
0.12 ms for a fresh result with prepared static geometry. These workloads differ.
API measurements with five solves per request show about 0.13 ms kernel median,
0.72 ms document check and 1.64 ms handler total, excluding HTTP parsing and
response encoding. A scene edit rebuild measured 3.20 ms; the first process-wide
route-table initialization added about 52 ms to its first solve. Raw evidence
is in ignored `artifacts/production-2d-baseline.json`, `flat-iterations.json`
and `flat-api-timings.json`.

The height experiment measures all 25 observers, 30 warm samples each, with
method order rotated. Median of observer medians on the same 1,402-surface scene:

| Method | Kernel time |
| --- | ---: |
| Floor openings | 0.131 ms |
| Height limits, direct formula | 0.196 ms |
| Height limits, coefficient table | 0.182 ms |
| Table plus four corners and centre | 0.277 ms |

The earlier full five-source geometric implementation cost 6.92 ms. Its wall
semantics differ; this is not a parity speedup. The three-level coefficient table
uses 216 bytes; corner offsets add 1,728 bytes. Height coefficients are geometric
constants, not cached query answers. Full flat preparation is about 1.03 ms in
this diagnostic, separately from exact geometry construction and API overhead.

Both centre and five-source floor gates match the independent scalar floor-face
oracle for every observer. Combined with the existing 2D walls, the centre mode
has 150 extra / zero missing receiver cells versus the full point solver, down
from 2,663 extra / zero missing with the floor-opening rule. Across 25×1,402
comparisons, the corner mode has zero extra / 562 missing cells versus full five-
source rays with the same centre-based range. Wall peeking remains unmodeled;
these fixture totals are not a general accuracy guarantee. The optional full
point comparison in the UI is a different source model from the corner mode.

Run `uv run --no-sync python -m mapeditor.scripts.bench_height_limits` for the
formula/table/corner timing and independent floor-oracle checks. Raw results:
ignored `artifacts/height-corner-results.json` (earlier centre-only result in
`height-limit-results.json`). Default floor-opening behavior is unchanged.

### Centre-height optimization

The latest implementation batches all centre floor crossings into one occupancy
lookup. Map preparation records the receiver rows, fractions and slab offsets
for each possible source level; the query still reads floor occupancy, applies
range and walls, and computes a fresh answer. Closed seams and every mode's
visibility semantics are preserved. The direct-formula path remains independent.

Alternating old/new calls on all 25 observers, 100 warm samples per method:

| Method | Before | After |
| --- | ---: | ---: |
| Floor openings | 0.109 ms | 0.108 ms |
| Centre height limits | 0.169 ms | **0.128 ms** |
| Height limits with corners | 0.258 ms | **0.227 ms** |

That is a 24% reduction for the centre kernel in the paired measurement. The
previous 0.18 ms figure came from a different run. This does not measure HTTP or
renderer latency. Flat preparation rises from 1.001 to 1.078 ms and prepared
arrays grow by 71,882 bytes (~70 KiB) on this three-level fixture, beyond the
small coefficient/corner tables above. Associations grow with receiver count,
source levels and crossed slabs; this memory figure is scene-specific.

All fixed-scene outputs and 1,680 randomized old/new masks match, across all six
policies, varied point heights and up to 25 levels. The independent centre and
five-source floor-oracle checks still pass, as do the 48 API tests. The baseline
source is preserved locally in ignored `artifacts/flat_before_height_speed.py`;
run `uv run --no-sync python -m mapeditor.scripts.bench_height_speed` for paired
measurements. Results are in ignored `artifacts/height-speed-results.json`.

The refreshed browser passes room, courtyard and cliff queries for both height
modes. A separate alternating HTTP comparison over all 25 observers measures
centre kernel medians of **0.209→0.167 ms** (20% lower) in the actual server path;
the handler with five solves measures 2.036→1.899 ms, excluding JSON/network.
All HTTP answers match. These live timings are noisier/higher than the tight
0.169→0.128 ms kernel benchmark. Evidence: `height-speed-http-paired.json` and
`height-speed-browser.json` under ignored artifacts. The temporary baseline
server was stopped; port8019 serves the optimized implementation.

## Provenance and validation

`src/iso.ts` and `src/tilemapConfig.ts` are copied from the existing MapEditor
working checkout at `/home/tommaso/Dev/MapEditor/app/src` (HEAD `e4fefe0`, dirty
working tree preserved). The editor follows its pixel-art texture and pivot
placement conventions. Its unfinished 2D/Native schema migration was not copied.

`prepare_assets.py` copies 74 selected colour sheets intact from NDClient, Godot,
and the producer's accepted bridge sources. Crop rectangles, source views and
pivots remain source metadata. Images and generated catalog are ignored. Each
local media copy is listed in `public/media/sources.json`. Windows combine the
outer frame, bars and glass. The stone bridge uses the v5 runtime selection.
Walls use Godot's matched D1/D2 straight/corner set and its separate corner
pose mapping. Cliff G12 artwork faces away from the high-side owning tile,
into the basin. Source pivots and camera views are preserved.

```sh
uv run --no-sync python -m pytest mapeditor/tests -q
npm --prefix mapeditor run build
node mapeditor/scripts/browser-check.mjs
```

The browser check needs the two running services and the locally installed
Playwright/Chromium paths documented inside the script. Artifacts go into the
ignored `mapeditor/artifacts/` directory.
