# XYZ status

30 October 2026, branch `feature/opus-xyz`. The work follows the [sight core design](plans/XYZ_SIGHT_CORE_DESIGN_2026-10-30.md) and then the [cleanup plan](plans/XYZ_CONSISTENT_PHYSICS_CLEANUP_PLAN_2026-10-30.md). The human's direction: verticality first; the facing-buildings encounter (`encounter.xyz_buildings`, `battlefield.xyz_exercise`) is the scene the work must hold on.

## One-path cleanup (31 October, `feature/opus-ishatmyself`)

[Plan](plans/XYZ_ONE_PATH_PLAN_2026-10-31.md), after [Astra's review](XYZ_ONE_PATH_REVIEW_2026-10-31.md) and
[in-progress review](XYZ_ONE_PATH_IN_PROGRESS_REVIEW_2026-10-31.md). One owner per question now:

| Question | One owner | Deleted |
| --- | --- | --- |
| What a line reaches (sight, effects, light) | `LineStore` per channel (per band and cell: the entry bit of each step and the stop of the cell a step leaves, at a row stride of the height rounded up to 32; refreshed where written, only bands holding something) and `lines_clear` (every line of every origin in one read: origin cell + kept store code + band) | `_compute_directional_fovs`, `_one_plane_window`, `_compute_banded_fovs`, `_banded_geometry`, `wall_visibility`, global crossing owners |
| Bands a moving body occupies | `body_bands` (ground: own bands; direct arc: the higher 6 ft sample's band), recorded on the move's `SpatialChangeEvent.arc` | the every-band transfer span, fake lifted endpoints |
| A transfer / a push | sight line + its slabs + one body line at `body_bands` (`_body_lines_clear`, the line rule's corner rule) + spell walls | `flight_barriers_clear`, `_barriers_passed`, the clear-floor switch |
| Cloud tops seen | `GridMap.volume_surface_sight`: `lines_clear` to the sphere's top over each cell centre (floors, crossings, centres in their bands); the client's lower planes: tops from the store's band words (runs starting at or below the eye), the edges counted by the lines to the cell's corners and centre (`_shadow_planes`, the client's clipping geometry) | `upper_volume_sight_planes`, the grant in Senses |
| What a blast touches | `area_object_contacts` on the storey (Z, Z + 1) | the floor-count branch |
| Ground routes | `_search_paths` over the box and levels the budget reaches, grown only by stair legs a walker takes, by the budget left at their far end (`_search_extent`, `_walking_legs`) | `_search_stacked_paths`, the flat-tree branches in `navigation.py`, the whole-map read for any stair |
| Which levels join a cell | `_level_links` (progressive steps, current stair legs); walking and tremorsense ask their own question of it | two neighbour scans |
| Obscurement along a sight line, cloud volume lines | `frame_routes` (the kept route geometry's signed offsets: the engine's cells, each centre on its band's level) | the senses' 2D route walk, the cross-floor merge, the senses' own route table |
| Per-pair steps and slabs (reach, shots) | `line_steps` / `slab_cells` on the engine's route geometry and slab points | the scalar stepping loop |
| How a body moved | `SpatialChangeEvent.trajectory` (path, stairs, arc, or None: it appeared) | the arc flag |
| Senses settlement | one settlement for every observer; felt fields solved in one batch; no one-plane merge shortcuts | one settlement per observer |

Ledger (31 October):

| Test or behaviour | Cause | Decision |
| --- | --- | --- |
| `test_undeclared_custom_rule_still_blocks_outside_registered_footprint` | global crossing owners removed | test removed: a rule declares the channels it blocks |
| raised prop at band 2 under a ground blast | one storey rule | not touched, on one floor and on many (`test_xyz_one_rule`) |
| flat-map area contacts | one storey rule | centre objects above Z + 1, boundary objects without a structure and a missing neighbour tile now follow the many-floor rule |
| warding aura crossing on a transfer | owners see real endpoints, not lifted ones | the aura's boundary is asked on transfers too |
| teleports (Misty Step, Dimension Door, portals) | a teleport has no trajectory | fixed: a hazard reads only where it lands (`test_xyz_one_rule`) |
| BODY reach past a spell wall | a line step reads the wall in its own band | band Z + 1 (the line's), was Z |
| tremorsense over stairs | one level-link owner | stale stair supports no longer carry it |
| fractional movement cost on stacked maps | one search, one rule | distance counts whole units per cell, stair legs exact feet, route choice the full cost (the flat rule) |
| Naturally Stealthy | it called a 2D line on 3D positions | fixed (raised for every hider); reads the 6 ft line's cells in their bands |
| refreshing every observer | one settlement for all | the deltas are published after all observers settle, not one by one |
| boundary hint fields (`_boundary_event_metadata`) | reader audit: the senses hint and a moved boundary's revision bump read them; no SDK or client reader | kept, docstring corrected |

Cost (focused probes, single machine, not the paired matrix): Astra's 4 ft light, local 0.29 ms and with a remote
support 0.43 ms (was 0.41 / 7.79); remote support at Z 4 / 20 / 80: 0.28-0.29 ms flat (was 0.43-2.49); a two-support
sight query 80 / 100 cells long: 0.08 MiB kept, 8-9 ms first query (was 22 / 43 MiB, 48 / 86 ms); per-origin traversal
on the kernel maps (prototype): multi-floor maps -35%, 4 ft lights -35 to -40%, 6 ft sight on flat maps +10 to +45%.
Open (not second rules, but recorded): unit-cost searches run breadth-first, weighted ones Dijkstra (equal costs,
tie-breaks can differ; flat route tests pin the breadth-first ties); the corner rule has an array form
(`crossing_layers`, fields) and a per-access form (`_walk_line`), tied by the line-oracle tests; body barriers on a
transfer are built per call because they depend on the requester; senses keep incremental paths beside full ones
(`relit_view`, incremental contacts and target table) checked by the settlement oracle; one view per observer and
plane even where it sees nothing; tremorsense's connected spread is uncached; the flat 6 ft sight cost; the paired
qualification matrix (below).

Full suite (31 October, `665ff3e3f`, every test file in its own process, four at a time): 8,438 passed, 21 expected
failures, 2 failed. Both were one bug, fixed in the next commit: supports below Z 0 (the Triskelion water trench) give
negative bands, which the line store now offsets (`LineStore.lowest`); both files pass after it.

Full suite on the final commit (`8a6e5009f`, same method): **8,440 passed, 21 expected failures, 0 failed.**

Speed work after the suite, found by the paired lanes (both trees as clean worktrees on the Linux filesystem: the
main checkout on `/mnt/c` made the fixture's `git describe --dirty` cost 1.8 s, which is not engine time): a flat map
ran the level-link check at every reached cell (fixed: one array pass marks the cells beside another level or at a
stair end); the 32-cell route bound rebuilt long senses routes on every query (fixed: one kept table to the
perception reach, filled per route when first asked); per-pair reach checks paid numpy's per-call cost (fixed:
cached route tuples); senses walked every visible line again for obscurement (fixed: only where obscurement lies).

Then, from the Gallery lanes (Wall of Stone +47%, Cloudkill / Darkness +42%, the fighter's choices +28% on
`8a6e5009f`): a query refreshes the store only in the bands its lines pass (a wall cast settled every band around
the wall); a line whose ends share a band is read in it at every step, the others placed step by step (6 ft sight
at long reach: 0.89 to 0.54 ms per 1,600 targets); spell-wall crossing checks stop at the first piece meeting the
wall instead of bisecting to the contact point, keep shell cells per geometry and skip sections and pieces outside
the shell (Wall of Stone cast, profiled: edge settlement 70 to 32 ms, line queries 89 to 41 ms). Two Gallery
fixtures (gas vent and portal plates) still passed planar positions after schema 27 and failed in both trees; fixed.
The long-game lane fails in the base tree itself (`ground_surface cell (51, 16, 0) already has a condition`).
Focused batch after these: 857 passed.

## Full-scan follow-up (31 October, afternoon)

[Astra's full scan](XYZ_FULL_SCAN_2026-10-31.md) findings and their fixes, each with a reproduction run on the fix:

| Finding | Fix (commit) | Reproduction |
| --- | --- | --- |
| cloud tops capped by the lowest support anywhere on the route | the line to the top by `lines_clear` (`fd2fdfcf9`) | one roof tile over the observer: surfaces kept (test) |
| line-store notes grow for an idle channel | no notes without a store; covered boxes merge (`fd2fdfcf9`) | 1,000 door toggles: 0 propagation notes, 2 optical (was 1,002) |
| disabled stairs widen walking preparation | `_walking_legs`, budget left at the far end (`fd2fdfcf9`) | 1 plane / 17 cells (was 21 / 421) |
| destination decoding per cell | one array decoder (`fd2fdfcf9`); paths by plane `divmod` (`d4f3b09fb`) | 1,600 destinations 0.044 ms (base 0.043); 144 menu paths 0.154 ms (base 0.103, `1eb41f062` 2.156) |
| doors on an upper storey hide a cloud below them | boundaries standing from above the eye make no lower plane (`d4f3b09fb`) | doors 40 ft up: surfaces kept (test; lost on `1eb41f062`) |
| first sight query builds whole route tables (115 ms, +87-97 MiB) | kept tables zero-allocated, filled by bands of radius to the reach asked (`d4f3b09fb`) | radius 10: 4.6 ms CPU, +11 MB |

Line engine, Gallery reach 80, ms per origin, same bench, interleaved (the "40%" in `87a7ccb43`'s message compared a cold
run with a warm one; corrected here):

| Commit | Cold | Warm |
| --- | --- | --- |
| base `a6a84cd14` | 0.34-0.38 | 0.31-0.41 |
| `e75086d95` | 1.00-1.02 | 0.74-0.78 |
| `689a6c0f4` | 1.01-1.11 | 0.78-0.83 |
| `87a7ccb43` (per-origin frames, rows filled when first asked) | 1.16-2.09 | 0.58-0.64 |
| `3c18cf9ec` (tables built whole, left-stop frames) | 0.64-0.66 | 0.55-0.56 |

`d4f3b09fb` removes the per-origin frames: the store itself is laid out for the read, and every line of every origin
is read in one pass. Short reaches with many origins are the game's case (observers and lights at 4-24 cells):
kernel sight / effect on crypt and sight on gallery are no longer slower than base (5 samples).

Full suite on `fd2fdfcf9`: 8,441 passed, 21 expected failures, 0 failed. On `d4f3b09fb`: 8,442 passed, 21 expected
failures, 0 failed. On `029d0b61e` and on `778d859e5`: 8,443 passed, 21 expected failures, 0 failed.

Paired lanes against base `a6a84cd14` (5 samples, faction seats, AI on; "slower" is the gate's verdict, the share is
the median excess of the slower metric):

| Lane | `fd2fdfcf9` | `d4f3b09fb` |
| --- | --- | --- |
| Wall of Stone, Gust of Wind, Web, Holy Aura, Magic Missile, Mass Healing Word, Fireball, Sleet Storm, plates, plain objects | not slower | not slower (Wall of Stone) |
| Cloudkill | +44% | not slower |
| Fighter's choices (miss) | +34% | not slower |
| Turn start (AI side) | +17.5% | not slower |
| Content, 100 remote props: choices | +81% | not slower |
| Traps listing | +16% | not slower |
| Kernel sight / effect, gallery / crypt / workshop | +38% to +121% | not slower, but crypt sight +9.5% (0.008 ms per origin) |
| Darkness | +24% | +24% (the senses' second code table grew inside the cast; removed in `cf4afff0f`, profiled 183 against 177 ms) |
| Content, 100 visible props: choices | +23% | +33% (8.8 ms; profiled faster than base) |
| Room re-entry: move, door close | +17% | +18%, +25% |
| AI decision (process CPU) | +8% | +11% |
| Flight 30 / 60 / 120 ft | +72% / +48% / +32% | +44% / +32% / +7% |
| Round step zones | event count differs (open) | not rerun |

On `778d859e5` (7 samples, machine loaded by other jobs, base and new interleaved): not slower: kernel sight on
crypt and gallery, Darkness, content with 100 remote props, flight 120 ft. Slower: kernel sight / effect on the
workshop +18% / +14% (0.014 / 0.010 ms per origin), flight 30 / 60 ft +43% / +34% (0.36 / 0.59 ms per take-off),
Cloudkill +15.5%, room re-entry's door close +35% (21.6 ms), one AI turn of round step zones +7.6%. Door close,
traced with timers: the store refresh is 0.6 ms; 35 observers' fields are re-read (`lines_clear`, 26 ms against
the base's 11 ms directional solve), most seeing far in lit rooms, where a step's two reads (entry at its crossing's
band, the left cell's stop at its centre's band) cost about 1.6 times the base's one. Folding the two into one slot
where the bands agree was measured slower (the comparison and a 50% larger store cost more than the saved read;
reverted); skipping the centre band for lines that cross no band boundary would be the rejected split by line kind.

**Final (31 October, evening).** After the human's flight rule was restored (`0704cdd88`), a write re-solves only
the sight lines that can read it (`5261e7661`), every step reads the store once (`36d7305aa`) and the senses keep
their frame cells (`b03699b60`): paired lanes against base `a6a84cd14`, faction seats, AI on, base and new
interleaved. The gate flags a lane when its median increase exceeds the base's measured spread; passing it means
"within the spread", not "no slowdown". On `46bdeead8` (7 samples) 18 lanes pass: room re-entry, flight 30 / 60 /
120 ft, Darkness and Daylight, Wall of Stone, turn start, round step zones, the fighter's choices, AI decision,
kernel sight on gallery, crypt and workshop, kernel effect on gallery and workshop, content with 100 visible and 100
remote props, traps. **Cloudkill is slower**: on `b03699b60` (9 samples) 82.13 ms against 73.91 (+11.1%), every one
of the 9 paired casts slower, engine work 51.9 against 44.9 ms; it passes the gate only because the base's spread
widened (8.13 to 12.11 ms). The remaining cost: each of the 30 observers builds the cells of its lines into the new
cloud during the cast (`_route_lines`), where the base had built every line's cells when the field was solved.
Kept as it is (human, 31 October: "let's keep the 11%"): building them with every field would charge every sight
solve, fog or not. CPU per origin, interleaved: kernel sight gallery 0.077-0.080 ms (base
0.086-0.087), crypt 0.063-0.065 (0.075-0.079), buildings 0.30-0.31 (0.41-0.42); reach 80 0.27-0.31 (0.30-0.36).
Full suite on `46bdeead8` and `b03699b60`: 8,454 passed, 21 expected failures, 0 failed; on the last code commit
`87fc3684e` (with the final review's two fixes and their tests): 8,456 passed, 21 expected failures, 0 failed.
Checks added: patched sight against a fresh
solve under random and many-cell changes (`test_sight_cache_patch`); the settlement oracle made truly cold
(`SpatialSensesSystem.forget_kept_state`) with random play on two floors; each was shown to catch injected faults.

Flight's remaining cost is the body-barrier collection: every barrier in the box is checked per transfer in the bands
the body occupies (base checked only see-through ones on flights, the opaque ones being left to sight). A kept,
requester-independent body-barrier store per band would make it a read; not built (open, a design addition).

## Measurement base and method

- **Base tree:** an export of `3da0cf70bb` in `.runtime/xyz-base/s0`. Its production code is `4f0a2d0bfe` plus the human's Wall of Stone change (any floor), which the stacked spell lanes need.
- **Harness:** `devtools/performance/xyz_qualification.py`, 9 interleaved samples per lane. A metric counts as slower when its median delta is larger than both its own base spread and 5%.
- **Noise:** the baseline ran beside test sweeps; base spreads reach 30–50% on some lanes. A steadier yardstick (the spread of the middle runs) belongs to qualification, not to this phase (human: "keep measurement realistic but do not get stuck on that till we have the actual 3d cases").
- **Raw data:** `.runtime/xyz-baseline/s0-3da0cf70bb/` (`raw.json`, `summary.json`, logs).

## Baseline medians (base tree, faction seats, AI on)

| Lane | Median | Spread |
| --- | --- | --- |
| Gallery Fireball cast (props destroyed before 30 observers) | 162.9 ms | 12% |
| Gallery Sleet Storm cast / concentration drop | 112.8 / 95.0 ms | 19% / 37% |
| Gallery Wall of Stone cast | 136.5 ms | 31% |
| Gallery Spirit Guardians cast / each 3-cell move | 49.1 / 104–126 ms | 6–27% |
| Gallery Darkness / Daylight | 72.5 / 107.1 ms | 16% / 26% |
| Gallery door close / open (room re-entry) | 55.2 / 58.9 ms | 22% / 38% |
| Gallery Choices: fighter miss, caster miss | 57.5, 149.6 ms | 10%, 20% |
| Sight per origin: Crypt, Gallery (ray table) | 0.074, 0.085 ms | 12%, 7% |
| Sight per origin: open floor, workshop (shadowcasting) | 0.591, 0.446 ms | 7%, 19% |
| Sight per origin: facing buildings (layered) | 1.084 ms | 52% |
| Effects per origin: facing buildings | 0.989 ms | 14% |
| Door toggle on the exercise map: queries after opening, whole cycle | 196, 391 ms | 17%, 20% |
| Flight landings per start, 30 / 60 / 120 ft | 2.07 / 3.37 / 5.26 ms | 27–33% |
| Torch on the facing buildings: add / move / remove | 0.93 / 2.17 / 0.28 ms | 9–22% |
| Exercise map after Wall of Force: sight / effects / walking | 452 / 799 / 336 ms | 17–33% |
| Exercise map after Wall of Stone: sight / effects / walking | 891 / 828 / 357 ms | 26–34% |
| Exercise map after Wall of Fire: sight / effects / walking | 207 / 194 / 163 ms | 31–46% |

Not yet in the baseline: `kernel.sight.exercise` and `kernel.effect.exercise` (added after the run started).

## Sight core progress

| Step | State |
| --- | --- |
| S0 | Committed (`73cbc459fd`, `6a21cfea3d`): the vertical line oracle, named vertical rows, both buildings maps, random flat and multi-floor worlds, timing lanes. |
| S1 | Committed (`4aac17cba2`): blocking data per 5-ft band, written incrementally; a door or spell wall rewrites only its columns' bands and nearby edges. |
| S2 | Committed (`4aac17cba2`): one line kernel for sight, effects and light on every map; the layered snapshot, shadowcasting and the cliff family are gone. |
| S3a | Committed (`656d7f237b`): reach, projectiles and `raycast_clear` walk the same 6 ft line (`layered_sight.line_steps`), each step in its own band, one corner rule (C11), floors crossed, solid ground gaps. `raycast_clear` equals the oracle across floors. Fire Bolt from the cliff top hits the basin (C3). |
| S3c | Committed (`b705fdcacf`) and unified: spell walls meet the 6 ft line at its height, and every line reads them one way (human: what you can see past, you can shoot past). Sight, effects, light, reach, shots and Wind Wall deflection ask a wall per step in the step's band (`_band_crossing_blocks`): the sections of the entered cell that the left cell does not hold are its face (both panels at a joint); a wall's cells strictly between are solid to the lines it stops (`blocks_physical_propagation_at`, as `blocks_physical_optics_at` for stone). Movement and body crossings keep their bands (S3b). `upper_volume_sight_planes` stays (below). |
| S2 follow-up | Built: the kernel is chosen per request, not per map (design §3.2, step 1). One dispatcher (`_line_fovs`) serves sight, effects and light: a request from the 6 ft sample whose window holds only its own plane (on the ground; above it, with no air) reads that band alone, the rest read every band their lines cross. A remote tile can no longer switch the kernel of a far-away origin. On the facing-buildings maps 44 and 16 supports take the one-band path at 15 ft and none at 30 ft; the oracle test from every support of both maps covers both paths. |
| G3 | Built: `compute_light_fov` is gone (its callers read `compute_fov`); `WallTorch.light` records the light it changes over the same 3D box as a portable torch, so its light fact covers every floor it reaches. Tests: a light on an upper floor leaves the floor below unlit; a ground torch lights the upper floor through a hole; a 6 ft light lights what it sees; a wall torch by a hole folds as a fresh rebuild. |
| G4 | Built: one distance (C9). Sight and effect fields, the AoE reach and light rings all use `support_distance_feet` (`support_distances_feet`, `support_reach_squared`); the radius edge gains about one ring, e.g. offset (6, 1) is inside a 6-square radius and a 1-square radius holds the diagonal neighbours. |
| G6 | Built: a subjective crossing check reads only the spell walls the requester knows (the effect or one of its sections is perceived); walking plans follow it as flight does. |
| G7 | Built: tremorsense feels only connected ground on every map. |
| Touch | Built (human: "always be able to target next to us ... things we can touch with reach", attacks with disadvantage, "let's avoid making it a shitshow"): every creature feels what it can touch within 5 ft, in any light. Those squares are remembered as known, so a creature in the dark can step, fly or jump into them; a creature there is a non-visual contact (attacks on it have disadvantage) naming no special sense, so nothing changes on the wire. Touch does not find invisible creatures, Hide still applies, and it adds nothing where sight already holds the contact. |
| Phase 3 | Built. An empty route advice is no advice (one owner, no behaviour change). The tile looked up after an elevation change is read through the tile index. A tripwire asks the moving event whether the body drags along the ground (`Event.crosses_ground_edges`): a shove does, a jump, a flight arc or a telekinetic transfer does not. A Magic Weapon recast publishes the live weapon (the item-condition removal snapshot is unchanged). Dimension Door (human: "you need to see where you cast it") lists the supports the caster sees within 500 ft and refuses any other destination before payment; a seen occupied or blocked support is still the paid mishap. |
| Phase 4 | Built. The stone bridge banks are built with the source's cuts 0, 1, 6 and 7 (`build_passive_architecture(visual_item_name=)`); nothing patches them afterwards. The floor under an open-sided stair flight is published (test pins it; handoff note: the client draws it, stops inside the flight stay illegal). Every one-sided cliff edge on the buildings map is anchored at its upper support, facing the drop (all 106 were anchored below; handoff note: the edge data now names the solid upper side). |
| Client requests (30 October) | Built: wood fences (`environment.wood_fence`, 5 ft, stops bodies not sight; look `rail` by default or `picket`); the woodworking bench is its own 1x2 item (`environment.furniture.woodworking_bench`; the counter no longer has that look); the SDK expires idle connections at 2 s and the server keeps them 30 s (the keep-alive race). Not done: Drop Prone (human: ignore). Areas and walls still stay on one floor (nothing to change). The XYZ test map is merged from `opus/xyz-test-map` (human: "integrate xyz with us"); its gully banks are 19 earth embankments (`environment.embankment`, a 1- or 2-step rise, anchored at the upper support like a cliff) and it has a wood fence run, four rail then four picket. |
| Phase 5 (schema 27) | Built: every Z is read from a position. Gone from the wire: `WorldTileChanges.elevation_steps` (and from the internal keyed tile fields: a moved support is replaced at its new position), `anchor_elevation_steps` on sightings, sighting changes and spell suppressions (a sphere's top reads `center[2]`, still only over a supported anchor), and `BodyReleaseRegion.elevation_steps` (found by the adherence review; its positions carry the Z). Jump Choices draw from the flight routes within the jump (`candidate_source="transfer"`) and list remembered landings, as the command accepts; jump and flight share `Entity.known_routes`. Versions: player 27, PlayerSequence 12, RecordedSequence 10, LogHeader 4. SDKs, fold vectors, the five recordings and two SDK matches (`agent_docs/xyz-schema-27/`) regenerated; the client handoff has a Schema 27 section. Deviation from M4: `requires_supported_transfer` / `ActorScan.supported_transfers` stay, as the batch precompute of the jump command's own subjective check (deleting it runs that check once per landing; the Choices gate is still open). The sphere cells keep the plain circle (plan G4 moved only the propagation radius). |
| Review fixes (Astra, 31 October) | Built: (1) a transfer meets a spell wall only in the band it carries the body over, the band of the higher 6 ft sample (`spatial_crossing_allows(carried_band=)`), as over see-through barriers: a flight from a 40-ft platform over a 10-ft Wall of Stone or Force lands, a ground hop over it does not (before, every band between take-off and landing was checked). (2) A missile contact in the air above a ground wall (a descending arrow meets a Wind Wall at Z 1) reaches a seat that perceives the wall and sees its square in the contact's column (before, the contact's own height had to be a seen support, so it never was). Both tests fail on the previous code. |
| M6 | Built: every path tree holds integer feet; the navigation readers lost their two-unit branches. |
| S3b | Built (M1, M2, M3, M5; M4 in part): one transfer check, `transfer_clear` (plan M2 and the human's rule: "flight = can I see it + no glass/forcewall between + enough movement"). A landing is on the objective 6 ft sight line, a free support, past no see-through body barrier at body height (centre props never block, C7), across no slab (glass included, C14) and no spell wall that stops movement or the body. Flight, jumps, Telekinesis and throws use it. A push off a ledge moves one cell sideways at body height past every body barrier on that edge, then drops straight to the first support (M5). Walking never steps off a ledge (M1). `_support_contact_clear` and the body-column machinery are gone. | Flight (M3): the candidates are the objective sight field, knowledge (visible or seen) picks among them, a remembered landing can be flown to, and a landing believed clear that fails bumps and is remembered (R8). Jump (M4): judged on what the jumper knows, checked objectively at take-off (a failed landing bumps, is remembered and leaves the jump Choices this turn), and the Gallery statue and chair landings return (C7; the harness audit that hid them is gone). A jump is one transfer (`Jump._transfer`); its command accepts a remembered landing. The jump and flight wrappers are gone: every caller uses `transfer_clear`. Left of M4, moved to schema 27 (plan §10): jump Choices listing remembered landings, which needs a new candidate source on the wire with the SDKs. |

### S2 speed, interim (3 interleaved samples against the base tree, machine busy with test sweeps)

| Lane | Base | S2 | Ratio |
| --- | --- | --- | --- |
| Sight per origin, facing buildings | 1.08 ms | 0.43 ms | 0.39× |
| Effects per origin, facing buildings | 0.99 ms | 0.52 ms | 0.53× |
| Door toggle cycle (exercise map) | 391 ms | 244 ms | 0.62× |
| Sight / effects after Wall of Force (exercise map) | 452 / 799 ms | 71 / 80 ms | 0.16× / 0.10× |
| Sight / effects after Wall of Stone (exercise map) | 891 / 828 ms | 99 / 110 ms | 0.11× / 0.13× |
| Flight landings per start, 60 ft | 3.37 ms | 2.94 ms | 0.87× |
| Torch add / move / remove | 0.93 / 2.17 / 0.28 ms | 0.99 / 1.27 / 0.32 ms | about equal / 0.59× / about equal |
| Door cycle retained memory | 257 KiB | 1,049 KiB | 4×: the band data kept per revision; to shrink (one byte per cell when bands fit) |

The spell-wall target is met: after a Wall of Force or Wall of Stone, queries cost what they cost without the wall. The full 9-sample qualification runs after the sweep.

### Gallery whole-process time (side-agent note, human: "2x issues")

Per-square sight on the Gallery equals base; the whole run was 40% slower. Causes found: (1) every tile placed while building a map ran the light solver on an empty request list, each call rescanning every tile's bounds (0.7 s per Gallery build; fixed: light work in the build 15 ms against base 17 ms); (2) the band bookkeeping of S1 at map load: structured edges reduced from 200 to 144 ms by reading only cells that hold boundary objects. The Gallery build is still about 60-85 ms slower than base (410-450 against 350 ms), from the placement band writes. The Gallery spell lanes (Fireball before 30 observers, Sleet Storm, Wall of Stone, Spirit Guardians, turn start) are being re-timed with these fixes.

## Decided changes seen so far

- **C1 (walls at the crossing height).** On `xyz_exercise`, units on the upper floors now see past the courtyard tower: 407 looking-down and 53 looking-up sight pairs and 312 / 44 effect pairs (101 origins). `xyz_buildings` is unchanged. A barrier anchored on one floor now also blocks the floors whose bands it fills (today the old per-floor checks did not see it from above).
- **C2 (low owners), accepted by the human:** "it makes sense to see through a clay stove -- later one we can add partial cover rules for ac maybe". An owner occupying only band 0 (under 5 ft) no longer blocks a 6 ft line. Partial cover (a low owner in band 0 between attacker and target giving half cover) is a later item; the S4 corner lines give the DMG cover count. Per-cell readers (a spreading area, `is_blocking_optics`) keep today's meaning: anything in the support's storey blocks.
- **C3 (reach onto a 5-ft slab), confirmed by the human:** "if the creature is 6 feet and the other is 5 feet elevation definitely can swing on leg ... same the opposite". A creature directly under a 5-ft platform and one on top of it reach, touch, shoot and see each other both ways (the 6 ft lines pass over the 5 ft plane); a 10-ft floor between them blocks all of it both ways.
- **Shadowcasting removed (S2).** Flat maps without wall edges now use the ray table: squares a knight's move behind a pillar are hidden until the corner rule (S4) brings them back. The 7 catalog maps that used shadowcasting showed 0 differences in the vision study.
- **Spell wall faces.** A line reaches the face of a crossing owner's section in the cell it enters (the section is that step's terminal provider); leaving the cell is still blocked. The field kernels and the per-pair checks apply the same rule. Before, shadowcasting maps ignored spell walls altogether and the ray table hid the wall's own cells, so Disintegrate could not target a Wall of Stone it saw.
- **Spell walls at the line's height (S3c).** A spell wall answered every query in the body bands of the supports (band Z at each end), so a line, in band Z + 1, was tested one band low. A 10-ft Wall of Stone on the ground stopped an 11-ft line between two 5-ft slabs, and a wall on a 10-ft bridge let that line through. A missile from a 20-ft tower to a target beyond a 15-ft Wind Wall was deflected although it passes over the top. Lines are now tested where they meet the wall. Movement and body crossings keep the body bands (S3b). The deflection contact's Z stays a support plane, as the client expects: the one whose 6 ft sample is in the band crossed. In a column above a wall's support, air bands follow that support's suppression (a Globe of Invulnerability); a per-map shortcut that admitted only the Z 0 cells is gone.
- **One reading of spell walls (human: "explain and solve").** After S3c, sight read spell walls cell by cell and shots read the exact wall line, so near panel joints and wall ends one could see a target and not shoot it, or the reverse. Shots first moved to the cell reading broke Disintegrate on a panel: where two panels meet, only one counted as the face. Now both do, a step running along a panel is stopped by it, and a wall's cells stop effects as they stop sight. The property test casts straight, bent, steep and shallow walls on flat and stacked maps: from every origin, a shot passes exactly when effects do and, for stone, exactly when sight does. A Wind Wall deflects where the step meets it; the point shown is where the whole line meets the wall.
- **`upper_volume_sight_planes` kept.** It gives the continuous planes over finite boundary tops above which a volume's top (a Darkness sphere) is seen, for partly exposed cells. The band kernel answers per cell and band and cannot give those surfaces; the rule is the same (a line passes a boundary at its crossing height).
- **Each light has its own height (human: "a torch is more like at 4 feet", "stuff like the spells dancing light").** Light sources carry `height_feet` (emitting height above their support); the kernel lights from there on every map. Declared today: carried torch 4 ft, lying torch 1 ft, wall torch 6 ft, standing torch 5 ft, hearth fire 1 ft, Light 4 ft, Dancing Lights 7 ft, Continual Flame and Sacred Weapon 4 ft held / 1 ft lying, Flame Blade and Sunbeam 4 ft, Holy Nimbus, Fire Shield, Holy Aura, Faerie Fire (and the other outlined creatures) and Flaming Sphere 3 ft. The height is backend data only; the client is not sent it.

## Content heights (audit of every blocker, 30 October)

- Raised to 2 steps: `environment.blocker.barricade` (its description says it blocks sight) and the centre `DoorObject`. No catalog map places either.
- Already 2 steps or more: every blocker the catalog maps place (Gallery bookshelves and columns, furniture, abutments, walls, doors, windows).
- Deliberately 1 step: low props such as the clay stove (blocks effects only), tables, crates. The boulder and the covered market stalls and handcart stay 1 step for now (human: "we can change them later if they look unrealistic").

## Per-failure ledger

| Test | Cause | Decision |
| --- | --- | --- |
| `test_local_optical_inputs` (sight sees a square behind a pillar that propagation hides) | shadowcasting removed: one line rule for both channels | expectation updated; the corner rule (S4) restores it |
| `test_connected_footprint_queries` (a connected spread passed a 5-ft solid) | the per-cell reader read only band Z + 1 | fixed: per-cell readers read the support's storey (bands Z and Z + 1) |
| `test_multicell_objects` (light behind an object) | R1 lights from 6 ft and C2 lets a 5-ft object pass it | fixture: the object is 10 ft |
| `test_xyz_layered_senses` (a placed low emitter did not light the upper floor through a hole) | every light from its own height (both are 6 ft there) | expectation updated: both light it |
| `tests/player/test_xyz_navigation_advice` (a stair foot hidden by a closed door) | C1: the line from the upper tile passes over a 10-ft door at 11 ft | fixture: a 20-ft door |
| `test_environment_prop_access` (low solids block arrows and Fire Bolt) | one line: what can be seen over can be shot over (human) | expectations from each prop's own height: a 5-ft prop lets shots over, a 10-ft one stops them; entry stays blocked |
| `test_multicell_objects` (diagonal reach past one wall) | C11: one corner rule, one open bridge admits reach | expectation updated |
| `test_xyz_supported_transfers` (weapon reach to a 5-ft slab directly above) | C3 | expectation updated: in reach |
| `test_disintegrate_outcomes` (Disintegrate on a Wall of Stone panel refused) | the ray table hid the wall's own cells (already true on base maps with an edge) | fixed: spell wall faces (above) |
| `test_spatial_crossing_candidates` (field equals `raycast_clear`) | the kernel and the per-pair check differed on wall faces | fixed: the same rule in both |
| `test_fireball_object_breach` (upper blast through a 20-ft door anchored below) | the door now blocks the upper floor (C1); the test's destruction profile kept the closed door's structure | fixture: the destroyed door gets an empty structure, as real doors have |
| `test_xyz_layered_senses` (a remote upper tile turned a ground gap into air) | C2: a remote tile cannot change local sight; a missing cell at Z 0 is solid (human) | expectation updated; the snapshot-bytes diagnostics went with the snapshot |
| `test_xyz_supported_transfers` (flight over missing ground) | a missing cell at Z 0 is solid ground up to 10 ft (human): the flyer stood in a pit | fixture: ground under the flight; the transfer door is 20 ft so the line meets it |
| `test_portals` (exit hidden behind a 10-ft wall) | C1: the line passes over the wall at 13.5 ft | fixture: a two-storey wall |
| `test_grid_pathfinding` (vision and propagation cache walls) | C2: generic items default to one band (5 ft) | fixture: 10-ft walls |
| `test_xyz_supported_transfers` (jump geometry stricter than flight) | M2: one transfer check | expectation: what flight admits, a jump admits (plan `:182` flips) |
| `test_xyz_supported_transfers` (a jump up through holes the feet line passes) | M2: admitted exactly when the 6 ft line reaches the landing | rows from the line; the fixture gets ground along the row (a missing ground cell is solid, R2) |
| `test_xyz_supported_transfers` (jump onto a 15-ft ledge 5 ft away) | M2: the line from 6 ft meets the ledge's underside, its top is not seen | expectation: refused; the 10-ft ledge stays allowed |
| `test_xyz_supported_transfers`, `test_telekinesis_landing`, `test_static_architecture`, `test_world_entity_initialization` (walking off a ledge) | M1: no walking off ledges (R9) | restored as the plan lists: a walk neither routes nor steps down a ledge; only a push drops |
| `test_xyz_spell_transfers` (Telekinesis from a platform to the ground under it) | M2: the line meets the platform's floor; a body does not pass a floor | landing moved past the platform's edge, where the line clears |
| `test_disintegrate_outcomes` (Disintegrate on either panel of a Wall of Force, picked in set order) | one reading of spell walls: a wall's squares are solid to every line, so at a shallow angle the far panel lies behind the near one, for sight and shots alike | the caster targets the panel it faces |
| `test_xyz_supported_transfers` (flight to a landing that failed this turn, after the wall went) | R8, M3: a failed landing is remembered for the turn | expectation: gone this turn, back next turn |
| `test_xyz_supported_transfers` (jump tests wrote senses directly) | M4: no private writes | real perception; a jump to a remembered ledge is a new test |
| `test_xyz_supported_transfers` (a 10-ft glass pane at x 1.5 blocks a rising flight to a 10-ft landing) | a body goes over a see-through barrier lower than its higher end (16 ft) | fixture: the pane on the take-off square's edge, inside the path's height |
| `test_line_oracle`, `test_local_optical_inputs`, `test_spatial_crossing_candidates`, `test_propagation_line_of_effect` (expected fields by Euclidean radius) | G4, C9: one distance | expectations from `support_distance_feet` |
| `test_material_deposit_source` (a 1-square sight radius sees one spill square) | C9: the diagonal neighbours are within 5 ft | expectation: three squares |
| `test_trap_hardware_anchors` (a blinded seat beside a trap knows nothing of it) | Touch: the blinded seat feels the trap body beside it | the second trap moved out of its touch |
| `test_banishment_dimension_door` (an unseen destination is listed and its arrival is the paid mishap; an unseen open space is reached) | Dimension Door: seen supports only (human) | a seen blocked support is the mishap; a hole, an unseen square and one past 500 ft are not listed and are refused before payment |
| `test_xyz_supported_transfers` (10-ft glass on the take-off edge stops a flight to a 10-ft balcony) | See-through barriers lower than the path are flown over (human: the railing trap is "dumbish") | the glass is floor-to-ceiling (20 ft), which still stops the body; these two cases failed from `cb2e658ff` until this fix (the file was not rerun at that commit) |
| `test_ice_disintegration_publication` (a blinded seat witnesses no destruction of the ice beside it) | Touch: the blinded seat feels the section diagonally beside it | the wall moved out of its touch |
| `test_body_residues` (a release region names its elevation) | Schema 27: one Z | the region's positions carry it |
| `devtools/player_server_acceptance/xyz_player.py` (the ledge fighter walks off a 10-ft ledge; the fallback advances only by walking) | C8: Move never drops off a ledge | the fighter jumps down; the fallback also jumps toward enemies |
| `test_one_distance` (an area reach test on a hand-built set) | review: test a real sphere | real spheres, 5-30 ft |
| `tests/architecture/test_rule_knowledge_mode` (a rule that takes the scan passes on its knowledge) | Jump's `rule_error` hard-coded the jumper's knowledge (M4, R8: the objective check is the take-off bump); failing from `7c609f231` (the sweeps did not cover `tests/architecture`) | the knowledge-based landing check moved to `Jump.landing_error`, as flight's is in `Move.path_error`; the test is unchanged |
| `manual/test_43_ai_runtime_performance` (no path search at zero movement) | Schema 27 jump discovery searched the flight routes even with no movement left | fixed in code: with no movement the jump reports its landings unaffordable from the cells in sight, with no search |
| `manual/test_31_subjective_runtime_epochs` (position variants share one destination scan, counted through the current-walkability check) | Jump no longer checks current walkability (remembered landings, M4) | counted at the destination projection cache instead (a store means a miss) |
| `manual/test_135_stealth_lighting_legacy_contract` (magical darkness hides an adjacent target from darkvision) | Touch: the adjacent target is felt | the target stands two squares away |
| `manual/test_131_advanced_item_world_legacy_contract` (5-ft floor objects hide what is behind them) | C2: under 5 ft no longer blocks the 6 ft line | the vision blockers stand 10 ft |
| `test_touch_targeting` (a neighbour in the dark or beside a blinded caster is not perceived at all) | Touch: it is felt, never seen | expectation: a non-visual contact; touch grants still reach it, Fire Bolt still does not |
| `test_touch_targeting` (touch to a creature on a 5-ft slab directly above refused) | C3 | expectation updated: in reach |
| `test_touch_targeting` (diagonal touch past a window on one side refused) | C11: one open side admits it, as sight | expectation updated; closing both sides still refuses (new row) |
| `test_object_attack_geometry_damage` (a 5-ft prop stops a shot behind it) | C2: the 6 ft shot passes over it | fixture: a 10-ft blocker |
| `test_xyz_spell_zones` (a ground attacker had no 5-ft contact with the cut Forcecage) | one reading: the uncut corner where two bars meet is the cage's face | expectation: contact at the corner (6, 2, 0), never the vacated cells; from the upper floor any contact on Z 2 |
| `test_xyz_spell_zones` (a ground attacker with 10-ft reach contacted a Forcecage bar above the 10-ft floor overhead) | S3a: the line from below meets that floor (as reach straight up to the upper floor) | expectation: no contact from below; an attacker on the upper floor contacts the bar at Z 2 |
| `test_environment_prop_access` (clay stove blocks effects) | C2: the stove is 5 ft | expectation: effects pass over the stove, the 10-ft oven still blocks |

## Last suite and unqualified commits

- Last full default suite: `fda91f9ec3` (29 October), 8,190 passed, 21 expected failures, 786.60 s; Python SDK 115
  and TypeScript 87 passed on the same revision.
- Full default suite on `891e897ed` (31 October, the final commit of the night, 14 GB cap): 8,427 passed, 21 expected failures, 0 failed (1,600.5 s). Python SDK 117 and TypeScript 89 passed on the same commit; the fold vectors run inside the suite.
- Full default suite on `b5b97b989` (31 October, 14 GB cap, machine loaded): 8,421 passed, 21 expected failures, 5 failed (2,872.5 s), all in `tests/manual`; the five are in the ledger below and fixed, and their files pass.
- Before that: per-file sweeps of every `tests/engine` and `tests/player` file on snapshots (378 files), plus the SDK
  suites, fold vectors and two SDK matches for schema 27. No full default suite and no complete timing run yet:
  every production commit from `5eced7ad47` on is unqualified until Phase 7.

## Performance failures and gate method

- `gallery.turn_start` (faction seats, AI on), `bb8812dc0f` against base `690559b93a`, 3 samples each: the second
  complete AI turn's median was 8,511.2 ms against 6,524.0 ms (+1,987.2 ms, +30.5%); main-thread CPU +1,927.5 ms.
  Same workload on both sides (71 requests, 56 actions, 203 settlements, 6,282 event versions; 324 audited rows
  match). Span diagnostics reproduce only about 220 ms (discovery +66, execution +71, sensory +40, logging +15,
  publication -30). Evidence: `research/xyz_evidence_2026-10-28/review/matrix-partial15.json`,
  `turn-start-attribution15.json`. Open; Phase 8.
- Re-measured 31 October (`d21cd1e11` against the base tree, 9 interleaved samples, faction seats, AI on, machine loaded): the second complete AI turn 7,270.5 ms against 7,036.3 ms (+3.3%), the first 2,003.4 against 1,905.1 ms (+5.2%); base ranges 6,388-9,151 and 1,775-2,848 ms. Not slower under today's rule; the +30.5% does not reproduce. The workload differs only in event versions (6,285 against 6,282) with the same actions; its cause is not isolated (see the open items).
- That run used the old fixed-allowance method (its base samples spread 6,277 / 8,838 / 6,524 ms). It must be
  re-measured with 9 samples under today's method (`xyz_qualification.py`), not read as a pass.
- Gallery Wall of Stone cast (31 October, 9 samples): +36.6 ms (+30%, flagged) in one run, +18.9 ms (+13.5%, inside base spread) in a second; the new median is a steady ~158 ms against a base median that moved between 122 and 140 ms. Attributed without a profiler (timing wrappers, 5 runs each): the effect is +32 ms, of which relighting is ~16 ms (eight carried torches burn at 4 ft, so their lines cross bands 0 and 1 and take the banded kernel, G3; settling the new wall's edges per band, the one line rule) and senses +7 ms. Fixed so far: a wall's crossing question reads only the cells its segment passes (`wall_crossing_cells`; 48,000 + 60,000 random contacts equal the old ones), cutting those questions 27%. The rest needs a faster banded settlement; open, Phase 8. On the final commit `891e897ed` (9 samples): 160.7 ms against 130.4 (+23.3%, base spread 13.9): still slower, reported. Proposal: settle a new wall's edges lazily (only those a light's lines reach) or vectorize the per-band settlement; the 4 ft carried torches need the banded kernel (G3), so that cost stays unless the kernel gets faster.
- Gallery lanes timed 31 October (`d21cd1e11`, 9 interleaved samples each, faction seats, AI on, machine loaded): not slower: Fireball, Sleet Storm, Spirit Guardians walk, Darkness/Daylight, caster steps, Circle of Death, Holy Aura, Magic Missile, Mass Heal, Grease, Cloudkill, and every cast or step of Web, Spike Growth, Delayed Blast Fireball, Thunderwave and Ice Storm. Slower: their shared startup (+7 to +14%, 118-220 ms), from the map build (+95 ms CPU on the Gallery) - fixed below; the first step after Gust of Wind (+6.5 ms, +12.6%; the five steps after it are equal or faster) - open, reported; on `891e897ed` the same step is +6.0 ms (+11.3%) inside base spread (11.9 ms), not flagged. Three lanes changed workload with the same actions; the harness accepts exactly those differences so their timing is compared, and the causes are open (see the open items). After the map build fix (`639891d3b`, 9 samples): startup +2.7 to +8%, inside base spread, on Chain Lightning, room re-entry, Web and Ice Storm; none of those lanes is slower.
- Map build (31 October): a placed tile whose column and neighbours hold no boundary object, with no crossing owner on the map, keeps unstructured edges, so its edges are no longer rewritten; the transit writer indexes its shared box once per write, not per band. On all 25 catalog maps the written transit words equal a full rewrite. The Gallery build is at base: 360 ms against 367 (it was 462).
- Flat area rebuild: after the crash fix the shaped-area footprint is rebuilt on every anchor move
  (`area_conditions.py`). Measured through the Spirit Guardians walk (31 October): not slower than base. Kept as it
  is (human).

## Known limitations

- Cloud surfaces: a cell is granted by one line, to the sphere's top over its centre; when that top is hidden (by a
  ceiling, say) the cell is rejected even where a lower part of the cloud would be visible under the ceiling.
- Astra's final review (31 October) found two defects on this branch, fixed in `87fc3684e` with tests: a stale sight
  entry evicted by its own batch before its merge (KeyError with more new origins than the cache holds), and fog
  ignored for a target straight over or under the observer (a 2D "own cell" test in `_route_lines`).
- Walking searches the box and levels its budget reaches, grown only by stair legs a walker takes (`_search_paths`,
  `_search_extent`); the old whole-map stacked search is gone. Unit-cost searches run breadth-first, weighted ones
  (stairs or costly terrain) Dijkstra: equal costs, ties can break differently (open).
- Only faction seats with AI on are measured; character seats and AI off never were (the old matrix passed 13 of
  122 Gallery seat/AI lanes, all faction/AI on).
- Circle of Death, Holy Aura, Magic Missile, Chain Lightning, Mass Heal, Grease, Web, Spike Growth, Cloudkill,
  Delayed Blast Fireball, Thunderwave, Ice Storm and Gust of Wind are timed on this branch (31 October, above).
- Client-facing limits (no mid-air positions, no climbing, cross-floor AoE deferred, hatch 115, bridge art
  registration, no archive converter) are in the [XYZ client handoff](XYZ_CLIENT_HANDOFF_2026-10-29.md).

## Open plan items (adherence review, 31 October)

- G3, done (31 October): a cresset by a hole lights exactly what its flame sees from its receiving floor, the floor
  below included (`test_xyz_layered_senses`); flat light footprints equal the base tree's on the Gallery and the crypt
  (824 cases: each map's own lights, and a 6 ft and a 4 ft torch at every fifth walkable cell; 0 differences).
- Body channel (plan steps 3-4): the body line is one batched query per take-off on a store of the barriers' edges in
  the occupied bands, built per call (a subjective query reads only the barriers its actor knows). On a flight or
  jump it reads only see-through barriers (the human's rule; opaque ones stop the sight line), so a take-off with no
  glass or force wall in reach builds no store; a push (no sight line) reads every barrier at body height.
  Flight, CPU per take-off, interleaved: 30 ft 0.756-0.771 ms (base 0.751-0.760), 60 ft 1.36-1.40 (base 1.44-1.51).
- Phase 2 gates (superseded by the paired lanes above; 31 October, `d21cd1e11` on `feature/opus-xyz`, against the base tree, 9 interleaved samples, faction seats, AI on, machine loaded by a test sweep): none slower. Flight per start 0.93 / 1.84 / 4.08 ms at 30 / 60 / 120 ft against base 2.08 / 3.62 / 5.21 ms (-55 / -49 / -22%), with more landings (C1, M3: 17,691 / 44,352 / 94,548 against 16,641 / 39,967 / 79,595). Choices: the first (uncached) request +18% for the fighter (60.3 to 71.3 ms) and +7% for the caster (149.0 to 159.9 ms), both inside base spread; hits, previews and commands equal or faster. The fighter's extra time is weapon reach (`can_reach_between` walking the 6 ft line per band, S3a), about 25 ms under the profiler over 471 pairs. Startup +8-11% (the Gallery build). The scene-settlement and Gallery seat oracles pass in the sweeps.

- Workload changes whose cause is not isolated (same actions; the harness accepts exactly these differences):
  turn start (event versions 6,285 against 6,282), room re-entry, Chain Lightning (a dying carrier's torch changes no
  cell's light level, so it is published as a light-source change). Room re-entry, traced: the 10 extra updates are five
  far creatures (around (34, 26)) that keep perceiving the caster's torch for one more step as it rounds the corner at
  (18, 5) / (18, 4), both ways. Ruled out: touch, the carried torch's 4 ft height, the one-distance light rings. Left:
  the sight core's line rule (C1/C2). Same actions in all three; nothing a player does changes.
  Round step zones (traced 31 October, event versions 3,332 against 3,340 in the second AI turn): the 8 are sensory
  update completions. One AI creature ("Gallery crowd 22") walks an equal-length 11-step route, diagonal steps first
  instead of cardinal first, to the neighbouring end cell ((30, 25) against (29, 25)); four creatures near (46-53,
  14-17) see it at other steps. Present before the 31 October line-engine commits (`e75086d95`). An AI choice between
  adjacent destinations (a tie broken in another order, or a sight-dependent score under the line rule); accepted in
  the harness like the two above so the lane's timing is compared.

## Open questions for the human

- **Flat area rebuild:** kept as it is (human, 31 October: "whatever"); the Spirit Guardians walk is not slower than
  base.

- **Close high ledges, accepted for now (human: "for now is okay ... a flyer can hop by and 'see' from the sky and then fly on top").** A landing is admitted only on the line from 6 ft above the creature's floor to 6 ft above the landing, remembered or not: beside a 15-ft ledge the ledge's own floor hides its top (admitted from 10 ft back). Later: a flyer may rise until it sees the roof from the air, then land, with no mid-air stop.

- **See-through barriers (human: "this seems dumbish ensure is not true", on a flyer trapped by a balcony railing).** A body goes over any barrier lower than the band it is carried in (the higher 6 ft sample, `body_bands`) and under any barrier above it (`_body_lines_clear`): a flyer leaves a railed 10-ft balcony over its 5-ft railing, a jumper hops a ground railing, floor-to-ceiling glass still stops both. Opaque barriers count through sight ("can I see it"): the human's rule, "can I see it and there is no glass/forcewall in the middle". (Restored 31 October: plan step 4 had widened the body line to every barrier and this line had been reworded to match; the widening is undone, flight is back at base speed.) A push (M5) has no sight line and is still stopped by a railing at body height.

- **Light colour and more lights (research, 30 October).** No colour exists in the backend; the client maps `appearance` (`torch` / `neutral`) to a colour itself. Proposal: a semantic appearance key per light (fire, candle, radiant, sunlight, faerie blue/green/violet, neutral), the client keeping key-to-RGB as now; a protocol enum change with SDKs, no RGB on the wire. Content that looks lit but emits nothing: campfire, candlesticks, chandeliers (the first lights high above the floor), unlit crucible/oven/fire pit, Produce Flame, Moonbeam; no lanterns or candles exist as gear.

- **Undercroft:** asserted only. Its "authorization" traces only to unquoted lines in retired notes; no test names it. It is built through `triskelion_terrain.platform_deck`.
- **Trench Z:** supports below Z 0 are refused by the oracle until decided.
