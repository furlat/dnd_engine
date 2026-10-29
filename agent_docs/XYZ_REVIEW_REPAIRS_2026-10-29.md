# XYZ review repairs

The human relayed [Opus's scan](XYZ_IMPLEMENTATION_SCAN_2026-10-29.md) and directed
us to integrate it and continue. Prior M2–M5 acceptance claims are provisional:
focused passes did not qualify the missing fold vectors, old spell suites,
terminal matches or the complete final timing matrix. No regression is waived.

Latest human direction: “let's go for spirit guardians for now - we can ignore cross floor aoe for now honestly”. Cross-floor AoE is deferred; retain current own-floor production behavior. Diagnose and verify Spirit Guardians, then commit this repair checkpoint. The complete timing matrix remains a later qualification requirement, not a reason to postpone the requested checkpoint.

Current order:

1. Repair all four golden-vector generators/consumers; add independent same-XY
   upper/lower removal and lighting examples. Keep hand-authored expectations.
2. Convert the five named legacy spell fixtures and classify actual differences.
   Restore the stair-shaft rejection and AI's no-known-route behavior. Reconcile
   object contact distance with the existing rule and its discovery consumers.
3. Finish content, registered floor selectors and route-disclosure corrections.
   Platform undercroft is explicitly authorized by the human's latest request.
   Native bridge geometry is authorized; client artwork registration is not yet
   delivered by this backend. Physical hatch115 remains unimplemented.
4. Preserve the layered AoE measurements as diagnostic evidence; cross-floor
   delivery is now human-deferred. Run exact-scene mutations against cold refresh and seat folds;
   complete actual terminal SDK-agent recordings, persistence and memory checks.
5. Qualify corrected frozen source with full tests and the fixed performance
   policy below. Consolidate docs/evidence afterward, preserving failure numbers
   and provenance. Godot remains with the client owner.

## Fixed performance policy

- Keep baseline `690559b93a`, identical workloads and three samples per source,
  alternating execution order. No concurrent test/server work during samples.
- Fix each metric's allowance before the candidate run. Use M0's three-sample
  baseline spread where available. For later lanes, use the first recorded
  baseline samples for that same workload/metric, never a later wider spread.
  A genuinely new metric needs a baseline-only calibration saved before its
  candidate is run. Publish the complete allowance table with the final driver.
- Compare paired current-baseline and candidate medians against that fixed
  allowance. Wall, main-thread CPU, whole-process CPU, setup and drain remain
  distinct measurements. Record all failures; reruns cannot enlarge allowances.
- Diagnose failures, change an identified cause, then rerun the same lane and
  sample count. The final corrected commit needs one complete matrix. Narrow
  later checks do not qualify earlier missing rows.

The latest M6 native run passed 23 rows. The content run stopped at
`visible-100/log_finish_and_drain/wall_ms`: base median 101.104519 ms, candidate
101.317067 ms, delta +0.212548 ms against fixed initial base spread 0.055631 ms.
That attempt remains failed. The corrected `review-candidate02` now passes all
20 `visible-100` metrics against the same fixed allowances. The identified fix
wakes the writer through its queue instead of waiting for the 100 ms poll: fresh
base/candidate drain medians are 102.863/0.896 ms. Whole-fixture CPU is
663.787/667.097 ms, within its original 51.083 ms allowance. This closes that
case only; it does not qualify the remaining matrix.


The next corrected-source case, `spirit_guardians_walk`, fails ten fixed metrics.
The two later moves cost about +4.03 and +4.69 ms wall time; the latter costs
+4.74 ms whole-process CPU. The run stopped before Gust. Profiles preserve the
same event counts; fresh shape computation totals about 1.1 ms across three
steps under cProfile, so it does not explain the whole ordinary-time gap.
The profile itself perturbs base/candidate totals and is attribution evidence
only. The remaining cost investigation must isolate planar effect publication,
packed-plane folding and shape work with identical inputs; no successful later
rerun may enlarge the allowances.

The next targeted iteration (`review-candidate03`) removes NumPy index-array
construction for spatial-effect mask reads of up to 32 positions. All 1,140
captured Gallery calls (28/29 positions) return identical answers; ten diagnostic
repetitions reduce the total gather work from 10.77 to 3.34 ms across the whole
fixture. This is a local computation gain, not an end-to-end speed claim.
The affected native, sensory and publication batch passes **129 checks**.
The seven-operation Gallery recording before/after this optimization has
identical events/logs and byte-identical player updates. The first comparison
invocation lacked PYTHONPATH and failed before loading either recording; the
corrected comparison uses those same recorded files and passes.
The unchanged three-pair gate nevertheless fails **19 of 33 metrics**. Its
largest move delta is **+9.41 ms**, and whole-fixture process CPU is **+136.92 ms**.
Raw samples and the fixed original allowances are retained; no rerun or waiver
turns that result into a pass. The complete source remains performance-unqualified.

The following iteration (`review-candidate04`, parent `8018797bb3`) closes
**the recorded Spirit Guardians faction/AI-on regression lane**. Low-overhead
attribution measured fresh aura geometry at about 0.6 ms per three-step move;
it did not explain the whole gap. Captured ordinary inputs showed that 527 of
569 cell-delta calls kept the same visibility, yet moving light made the old
path recompute added/removed visible-cell masks. The new path compares only the
changed light/hazard values. All 569 deltas match the prior implementation;
the captured delta work falls from 25.63 to 18.33 ms across the fixture.
Small contact tables now test exact XYZ set membership directly instead of
repeated plane splitting, packing and `isin`; all 146 captured answers match,
and their work falls from 4.43 to 1.67 ms. Larger tables keep the array path.
Neither change adds retained state or changes aura geometry, clipping or damage.

The affected batch passes **95 tests**, and the seven-operation Gallery
transcript has identical events/logs and byte-identical player updates against
the previous checkpoint. Anti-OOP review finds no blocker; the timing claims
retain the anti-slop review's scope and CPU qualification.
Exactly three alternating base/candidate samples pass **all 33 original fixed
allowances**, with no threshold changes. Cast and move wall medians improve;
whole-process CPU remains +58.08 ms, inside its original 67.01 ms allowance.
This closes this lane only, not the other seat/AI layouts or the remaining
migration matrix. Earlier failed samples remain evidence. See
[the complete measurements](research/xyz_evidence_2026-10-28/review/guardians-passed04.json).

The M6 review also exposed phantom contacts at removed wall panels and mismatched
object-height range/discovery. Corrections pass 157 grouped content/transfer
checks. The established endpoint approximation remains: a supported adjacent
upper contact can be admitted; it must not be replaced by an empty lower panel.
No stricter flight geometry rule is introduced by that repair.

## Current repair evidence

- Fresh default run `default04`: 8,178 passed, three failed, 21 expected failures.
  The three failures were an overbroad fixture edit that placed two unrelated
  flat-device cases upstairs. Their corrected batch, including the tripwire
  edge contract and scene import, passes 33 checks. The fresh full run `default05` passes: **8,184 passed, 21 expected failures,
  zero failures**, in 874.81 seconds. The earlier failure remains recorded. This
  precedes the newly found flat attached-area repair below.
- The separate 24-turn Gallery memory run `gallery-memory02` failed during an
  AI shove: a shaped attached area translated its clipped footprint past the
  map boundary and publication rejected nonexistent support cells. The original
  flat implementation has the same translation defect. The repair uses existing
  shape recomputation for flat anchored areas as well as stacked ones. The
  94-check attached-area/transfer batch passes, including edge clipping and
  restored membership after returning inward; flat cost qualification is pending. The earlier combined memory+full-view oracle run
  was interrupted because oracle snapshots both inflated the memory workload
  and slowed tracing. Neither attempt is a passing Gallery memory gate. The corrected standalone
  `gallery-memory03` completes all 24 human turns with AI and a complete 38.8 MB
  objective log. All retired indexes are empty; the final queue and capture
  pending lists are empty. Traced live memory rises 41.0 MiB and RSS 160.5 MiB
  as the live world changes (0→104 conditions and additional discovered content).
  This changing-world curve is separate from the stable fixed-world soak, not
  evidence of zero growth.
- Six named memory-retirement parity pairs pass with retirement on and off:
  concentration zone, delayed blast, multiattack, tripwire, Spare the Dying and
  orphan control. Exact packets, folded states and native actor/condition state
  agree at every recorded boundary. The separate seeded 24-turn Gallery pair
  also passes across 1,136 operations: events/logs identical and delivered updates
  byte-identical with retirement enabled versus disabled.
- Current SDK suites again pass: 115 Python and 87 TypeScript. Both independent
  installed-SDK clients complete the reference and exercise encounters against
  native AI. Normal operator closure retires the native world and copies both
  player spools; fresh followers then reattach and consume the retained final
  prefix. Offline objective replay matches all 301 publications (92 reference,
  209 exercise), and every archived player frame matches its independent SDK
  recording byte-for-byte. These are scripted SDK clients, not an LLM match.
  Winning seats correctly report `outside_encounter` followed by `closed`;
  `terminal` remains the defeated-seat lifecycle. No production lifecycle rule
  was changed to obtain that evidence.
- Two independent reasoning agents then played the existing exercise through
  separate Monty/installed-SDK seats against native AI (`review-agents01`). They
  chose their own tactics: a 20-foot shove/fall, stairs, flight down to ground, an
  upper-floor jump, door opening and ranged/spell attacks. Both won naturally;
  normal operator close retired the world. Fresh replay matches all 43 received
  frames (26 Expedition, 17 Survey), with complete byte-matching player archives.
  This match precedes only the subsequently tested attached-area boundary fix.
  Monty workspace archival exposed a separate client handling defect after the
  final frame: it treated normal `game_closed` as failure. The client now accepts
  that response only with authoritative `closed` and the exact consumed final
  cursor; all 19 Monty player-contract checks pass. The original failed archive
  calls are retained; server-owned log/player archival itself passed.
- The 5+50-round flat soak passes: approximately 2 KiB per round, RSS unchanged
  at 286,789,632 bytes, all 44 matching-phase owner comparisons stable, retired
  indexes empty and complete objective log. The new exact-scene soak repeats
  stair traversal, an opening/closing door, fog, light replacement and blindness.
  Its first run used ordinary Move downhill, whose cheaper drop caused damage
  and broke concentration; the fixture now explicitly selects the stair. Its
  second run exposed a diagnostic-created traversal template retained each
  round; that temporary template now uses `use_register=False`. These failed
  attempts remain recorded. The corrected stacked soak passes all 44 matching
  phases with no owner-count growth or retired indexes, a complete 3.43 MB log,
  about 5.8 KiB/round traced slope, and RSS 309,948,416 → 310,734,848 bytes.
  Ordinary Move currently minimizes route cost: a 5-foot drop can beat a 20-foot
  stair. Its existing safe-path policy covers disclosed hazards/threats, not
  fall-damage edge costs; no new routing preference was silently introduced.
- All four golden fold families are converted. New w15/v9 cases distinguish
  same-XY floor removal, re-entry and light. SDK checks: Python 115, TypeScript 87.
- Supported same-floor shortening of Telekinesis is restored; an interrupted
  cross-height hop remains at its takeoff support. The five audited legacy spell
  suites and grouped XYZ content/navigation checks pass.
- The wider `default02` diagnostic loaded source before later helper repairs:
  6,100 passed, 1,938 failed, 134 setup errors, 21 expected failures. This is a
  failed qualification attempt, not today's remaining failure count. Dominant
  shared causes are XY setup defaults, coordinate unpacking and stale planar
  publication readers. Batch fixture repairs continue; invalid inputs, direction
  vectors and authored elevations require separate review.
- Bridge geometry stays; unregistered art selectors were removed and their
  registration handed off explicitly. Native floors use registered wood and earth
  appearances. Standard cliff builders now carry the solid cliff blocking rule.
- `area-review01` measures the intended repeated XY circle with the existing
  height table. Its warmed rows are promising but its first comparison samples
  include geometry-cache rebuilding. It is diagnostic only, not AoE acceptance.
  Preserve its calibration; corrected measurements may not widen allowances.
  The corrected three-pair `review-area-layered02` measures the intended one
  shared height-table pass and repeated XY circle, separating cold preparation.
  All four line-of-effect kernel rows pass their original allowances (about
  0.058–0.091 ms layered, slightly faster than their own-floor baselines).
  Connected-spread rows fail: adding cross-floor receivers costs 0.101–0.168 ms,
  above their separately recorded baseline-only allowances. These are kernels,
  not full cast/Preview/publication qualification. Do not turn this mixed result
  into a blanket claim that every cross-floor area is too slow; line-of-effect
  integration is now deferred by the human, independently of these mixed timings.
- The subsequent grouped legacy repair run (`behavior13`) passed 500 checks and
  failed nine. Further repairs restore nearby XYZ touch candidates, the planar
  wall-path shorthand, and the baseline meaning of a zero navigation override
  (including walking routes after flight exhaustion). Tripwires distinguish
  grounded crossings from supported jump/flight and controlled/impact transfers.
  These changes still require the remaining full-suite and timing gates.
- Old jump tests requiring intermediate AIR occupancy are superseded by the
  explicit supported-transfer rule. Their replacements assert one ground landing,
  takeoff interruption with no movement commit, and a real restraining Web
  activated during the takeoff reaction. They do not restore airborne occupancy.
- Wall presentation paths and artwork offsets stay XY; support references are XYZ.
  Elevated fixtures use their actual rekeyed support. A raised-wall heat test now
  puts its caster on the platform too, so casting does not cross its floor slab.
  The old flat Fire Bolt sense-buff check forced a melee hit; it now forces a spell
  hit through the existing test helper rather than relying on a random attack roll.

## Sparse supports and legacy flat compatibility

The human clarified that XYZ must stay sparse, with no air Tiles or dense 3D
volume. Actual storage already does this: only real supports have Tile identities;
layered sight crosses implicit air and tests actual slabs and blockers. Existing
one-plane maps retain their legacy kernel, including opaque gaps in that kernel.

The extra review assertion that converting a flat map to layered must preserve
its opaque-gap behavior was not a requirement in the accepted plan. Independent
review identified that as an invented parity claim, so it is withdrawn—not a
waiver of an existing flat regression. The tests now preserve explicit-room
blocker parity, check gap locality within an already-layered scene, and explicitly
record the legacy/layered distinction without manufacturing air Tiles. Adding the
first upper plane selects layered semantics for the map; this is not claimed to
be universally equivalent to the legacy flat void interpretation.

The attempted per-query-radius dispatch was reverted: it would make the same gap
change opacity when the radius reaches another floor and could make mixed-radius
batches disagree with separate queries. No such dispatch or new map mode remains.

Earlier targeted checks: 197 passed for sight/propagation/geometry and 57 passed
for tile-field publication, projection, residue retreats, Dimension Door and
exact-scene settlement. Those historical runs do not close the full suite or
qualify later changes. The exercise test checks live seat folds and cold
observer/light rebuild after door/glass/hole/movement/light mutations.

## Outstanding after this repair checkpoint

1. **Spirit Guardians performance:** the recorded faction/AI-on lane now passes
   all 33 fixed metrics after the unchanged-visibility and contact-membership
   fixes. Other seat/AI layouts remain part of the outstanding matrix.
2. **Remaining fixed-allowance matrix:** run the final committed source across
   native/content/Gallery lanes, both seat layouts and AI modes, including the
   same-floor spell and movement lanes. Caster and fighter Jump differences are
   now causally audited under BODY admission; all other menu checks remain strict.
   The current `turn_start` comparison fails; its investigation is recorded below.
   Retain every failed attempt; do not change historical noise allowances.
3. **Final-source correctness now passes:** `fda91f9ec3` passes the complete
   default suite with 8,190 passed and 21 expected failures, plus 115 Python SDK
   and 87 TypeScript SDK tests. No production source changed during those runs.
   The earlier 8,189-pass/one-failure result is retained below with its narrow
   scan-context correction. Existing independent SDK matches, 24-turn parity,
   archive/reconnect and fixed-world memory evidence are recorded above.
   These correctness passes do not close performance or client acceptance.
4. **Client delivery:** the Python/TypeScript SDKs and golden examples are
   migrated; Godot's XYZ fold, rendering, interaction, above/below acceptance and
   timing belong to the client owner. Bridge artwork registration is still with
   that owner; native bank/undercroft geometry is implemented. No Godot edits were
   made here. The physical hatch115 is still unimplemented, separate from the
   existing magical hatch and closed artwork.
5. **Rollout:** finish the versioned client/server handoff and final M7/M8
   qualification before merging/releasing the migration. This commit is a repair
   checkpoint, not a zero-regression or rollout approval.

Cross-floor AoE is explicitly deferred by the human. General climbing and actor
mid-air positions remain outside scope; they are not hidden remaining tasks.

## Remaining qualification resumed after 464b781cdb

- Gust of Wind faction/AI-on passes all 33 held metrics on the same frozen
  candidate04 source (native code at464b781cdb). All33 held metrics pass; this does
  not qualify other seat/AI layouts.
- The benchmark driver now records complete target pools/action identities
  in a separate untimed process. Comparison permits only the two documented
  statue-crossing jump endpoints in their audited faction/AI-on lane, keeps raw
  reports, and compares remaining endpoints, walking paths, safety flags, action
  costs, outcomes and the recorded long-game action/termination sequence. The saved base/M3 menus compare exactly under
  that named rule; an extra target-count change is rejected.
- Long-game qualification uses grouped request costs and whole-run/CPU totals,
  not arbitrary per-request indexes. This does not remove aggregate workload
  validation or enlarge existing allowances.
- M7 inspection found unchanged archive-envelope versions despite XYZ payloads.
  The bounded fix advances objective LogHeader 1→2, RecordedSequence 7→8 and
  PlayerSequence 9→10. Live schema25 and objective framing stay unchanged. The
  objective reader rejects old headers before snapshot decoding and directs the
  caller to recorded code_commit and matching dependencies; no converter exists.
  These envelope changes occur after default06 loaded, so fresh archive/SDK
  checks are required in addition to that full-run result.

- Archive changes are committed as `4ef8338420`. The focused archive/replay/SDK
  batch passes154 Python checks; TypeScript passes87. The live schema25 digest
  is unchanged. Independent anti-OOP and anti-slop archive reviews found no blocker.
- `default06` finished8184 passed /1 failed /21xfail. Its replay subprocess
  loaded the new header2 reader after the running parent had already loaded the
  old header1 writer. Reading that exact log reproduces the intended early
  version rejection. This is a mixed-source failed run, not a gameplay fix or a
  passing full suite. `default07` passes **8187 /21xfail, zero failures** on stable production source4ef8338420 (836.61s).

## Flight scaling cost repair after 4ef8338420

The new scaling fixture first failed before measurement because its support
enumeration expected Tile values instead of coordinate keys, then because it
mistook the legacy sight kernel's padding perimeter for real receiver supports.
Those are diagnostic-fixture repairs; native behavior was not changed for them.
`scaling03` then exposed real flight costs:768 supports on three floors took
299 ms at 60 feet and1,308 ms at 120 feet. The run stopped at the larger six-floor case.
Profiling found 38,216 hop checks rebuilding unchanged column/body-band facts.

The repair reuses those facts only inside the active flight query, rejects
certain slab collisions in a batch, and batches wall-side collisions using the
existing supercover routes and native one-step BODY interval. Both diagonal
bridges remain required. Surviving hops still pass the original landing,
spatial-crossing and complete body checks. No new flight rule, actor location,
map-owned cache or geometry authority is introduced. Grounded paths build none
of these flight arrays. Extracting the shared provider policy does add a function
call to scalar contact checks, so flat Jump timing still needs qualification.

Column/slab reuse alone left the full scene’s 120-foot query at 2,395 ms. Its profile
showed 113,325 complete BODY checks, 110,568 rejected. Batched wall rejection
reduces that warmed query to about 440 ms at 1,086 reached supports. A minimum batch
of 16 candidates avoids slowing the common 30-foot query with tiny NumPy batches.
The ordinary 30-foot scene query is about 9.6 ms (was 15 ms); 60 feet is 115 ms (was 790 ms).
These are warm diagnostics, not fixed-flat gate passes. The complete 1/3/6-level,
equal-support and with/without-stairs runs are still required on final source.

All routes and costs agree exactly with frozen `4ef8338420` in six budget/scene
cases, the long 120-foot scene, and 48 seeded sparse-world cases (including subjective
knowledge and door changes). The updated 88-test native/seat batch passes. Two
independent source reviews found no semantic blocker. The full `default07` pass
precedes this optimization; it does not qualify later source automatically.
Compact evidence: [flight cost and parity](research/xyz_evidence_2026-10-28/review/flight-cost05.json).

## Native scaling and remaining Choices qualification

Frozen `cf49364ff2` completes all 42 native scaling rows and the same 25 probe
positions on both stair fixtures. Warm sight in the full buildings scene is
0.209 ms; 30/60/120-foot flight is 9.37/112.07/455.93 ms. Across the identical
probes, median sight is 0.163 ms without stairs and 0.160 ms with stairs.
Walking at 150 feet rises from 7.74 to 18.16 ms while median reached supports
rise from 646 to 1,109. This is additional reachable work, not equal-work parity:
the connected fixture also removes 20 supports and cuts four cliff edges.
Cold results include the first shared route-table construction; differing
visible-support counts and flat dispatch prevent a blanket “3D is faster” claim.
See [scaling](research/xyz_evidence_2026-10-28/review/native-scaling05.json) and
[stairs](research/xyz_evidence_2026-10-28/review/native-stairs05.json).

Choices faction/AI-on `cost06` fails setup (+0.569 ms, allowance 0.305 ms) and
Preview (+0.153 ms, allowance 0.030 ms): 19/21 metrics pass. Query-local scan
reuse removes repeated Preview work; empty-light and single-plane contact-delta
shortcuts change no published values. Their 75-test batch passes. `cost07`
passes 20/21, with Preview 2.24 ms versus 5.83 ms at base; setup still fails
(+0.956 ms). Empty concealment-table work is then skipped; its 56-test batch
passes, but `cost08` still fails setup (+0.591 ms) and three menu measurements.
All failed results remain in `review/choices-failed06.json`, `choices-failed07.json` and `choices-failed08.json`; none qualifies
the complete lane. Existing allowances are unchanged. Only three previously
unmeasured whole-fixture metrics were baseline-calibrated before the candidate.

Direct main-thread span instrumentation attributes remaining setup work to
sensory settlement. A thread-clock cProfile experiment produced negative spans
and is excluded from attribution; its raw output is retained. The following
iteration avoids constructing a full empty hazard frame and reuses Fire Bolt's
already-traced object contact through the existing `ObjectContact` admission
contract. The latter preserves the full argument match before reuse and adds
no retained cache. Hazard/cold-oracle checks pass 56 tests; object spell,
emitter/range, attack and Choices checks pass 44. `cost09` recovers all menu
metrics but still fails setup (+1.271 ms, allowance 0.305 ms):20/21 pass.
The next shortcut skips effect-observation masks only when there are no live
effects and no observer remembers one. The combined affected batch passes 69;
the four-operation Choices transcript matches the pre-optimization source06
exactly in events/logs and byte-for-byte in delivered updates. Fixed three-pair
`cost10` passes all 21 original allowances: setup delta −0.066 ms against the
held 0.305 ms allowance. No earlier limit changed. See
[the complete result](research/xyz_evidence_2026-10-28/review/choices-passed10.json).
This qualifies the faction/AI-on Choices lane only; the complete final matrix
and final-source suite remain open. Independent anti-OOP and anti-slop reviews
found no semantic blocker.

The next fixed run on the same production source (`98a058e25d`, frozen
`review-candidate10`) passes **214 metrics across ten cases**: native traps,
plain/hidden objects, sparse/visible/remote content, Fireball, caster steps,
room re-entry and AI decision (Gallery faction/AI-on). The preceding 21-metric
Choices pass belongs to the same source. Before the run, 56 genuinely missing
metrics were baseline-calibrated; all 289 existing entries remain unchanged. The original first-source records were independently audited:
none of the older matching metrics had been omitted or recalibrated.
[Complete results](research/xyz_evidence_2026-10-28/review/matrix-passed11.json).
Remaining Gallery cases and other seat/AI layouts still need qualification;
this is not a full-matrix pass.

Baseline-only `review-calibration12` completes the remaining faction/AI-on
Gallery metrics, including three matching 50-turn long-game samples. The table
now contains 596 metric limits, with every previously committed entry preserved.
`review-matrix12` on frozen source10 passes Sleet Storm and Ice Storm, then
stops at the fighter menu comparison. Exactly eight Jump targets disappear:
seven cross the BODY-blocking Winged statue, and one crosses the Wooden chair.
Removing the chair restores only its target; removing the statue afterward
restores the other seven. This is the accepted BODY-transfer rule, not a new
waiver. The driver now checks exact source-specific counts (393 base /385 new),
the audited positions and Jump-only pool before normalizing; every other
target, action, cost and command outcome still matches strictly. Raw menus stay
intact. The original three pairs then fail eight of21 timing metrics; no new
samples replace that result. See [the causal audit](research/xyz_evidence_2026-10-28/review/fighter-jump-audit12.json).

The fighter profile finds an unordered free-aim existence search doing796 range
checks after XYZ changes set order, versus25 at base. Trying the actor's cell
first, only when it belongs to the same seen set and passes the same predicate,
reduces this to one check. The original full search remains the fallback. Its
55-test batch passes; `fighter13` passes17/21 fixed metrics, leaving only the
first cached response slower (+0.034ms, allowance0.012ms).

That request repeats worker turn/seat validation inside the session query.
The serial worker now passes its immediately authorized Entity to the existing
Choices calculation; session/AI callers retain the validating wrapper. Nothing
caches authorization. All39 affected transport, defeated-seat, summon-control
and AI checks pass, including three new rejection cases against a populated
menu cache. Independent source reviews find no admission or lifecycle blocker.
`fighter14` passes all21 original limits with exactly three alternating pairs:
menu54.388ms versus54.484ms base, cached0.084ms versus0.078ms, Preview1.775ms
versus3.752ms. All earlier failures remain. A repeated-hit diagnostic (15µs new,
16µs base) is attribution only, not a replacement for the fixed first-hit gate.
[Complete passing samples](research/xyz_evidence_2026-10-28/review/fighter-passed14.json).
The complete Gallery matrix and final-source default suite remain open.

One warmed existing120-foot flight query also closes the narrow temporary-memory
check:1,382 supports,1,086 reached,4,589,225 bytes traced peak,532,209 bytes held
with the result and1,993 bytes after releasing it and the route cache. This is
allocation evidence, not RSS or timing; the recorded~456ms query limitation
remains. [Memory evidence](research/xyz_evidence_2026-10-28/review/flight-memory14.json).

`review-matrix15` on `bb8812dc0f` passes twelve further faction/AI-on cases:
Circle of Death, Holy Aura, Magic Missile, Chain Lightning, Mass Heal, Grease,
Web, Spike Growth, Cloudkill, Darkness/Daylight, Delayed Blast Fireball and
Thunderwave/Spike Growth. It then stops at `turn_start`, with eight failed
metrics including setup and whole-process CPU. The second complete-turn span
has base samples6.277/8.838/6.524 seconds and candidate8.511/8.583/5.882 seconds:
median delta+1.987 seconds against the unchanged63.757ms allowance. Both execute
the same71 requests and6,282 event versions. [All passing and failed rows](research/xyz_evidence_2026-10-28/review/matrix-partial15.json).

The diagnostic profiler's inconsistent inclusive counters are excluded from
causal attribution. Separate nested main-thread spans measure6.085s base and
6.303s candidate, a smaller distributed gap: discovery, action execution and
sensory work add cost while publication falls. Broadly changing execution speed
is plausible but unproven; neither this diagnostic nor a later fast sample
clears the fixed gate. No speculative production fix or replacement gate run
has been made. The stable-source full default/SDK checks proceed independently.
[Attribution and limits](research/xyz_evidence_2026-10-28/review/turn-start-attribution15.json).


The stable `default08` run on `bb8812dc0f` completes with **8,189 passed,
one failed and 21 expected failures** (789.49 s). The sole failure is the
architecture rule requiring scan readers to forward their caller's knowledge:
`preview_aoe_target` accepted a scan but could independently construct a
subjective one. It now requires the caller's scan. Rich session discovery
constructs one only when needed and shares it for that query's enrichments;
existing command/Preview callers already pass theirs. No scan is retained.
The direct Globe fixture supplies the same subjective context without changing
its expected recipients. All 53 focused architecture, Globe, Choices, free-aim,
compound and deferred-AoE checks pass. The anti-OOP and plan-adherence reviews
find no semantic blocker. This fixes the failure, not the qualification status:
a new complete default run will check the committed correction. Python SDK
checks pass 115 tests and TypeScript passes 87 on `bb8812dc0f`; no wire fields
change in this internal correction. Logs remain under
`.runtime/xyz-migration/review-remaining05/` (`default08.log`,
`preview-scan16-tests.log`, `sdk-python08.log`, `sdk-typescript08.log`).

The six already-recorded failed-gate logs also match all 324 selected completed
action/step/outcome rows (147 movement steps, 41 attacks, 16 movement actions,
16 other actions, 74 cost commitments, 23 damage and seven healing records),
after converting only XY positions to Z=0. The audit compares the explicitly
listed gameplay fields, not every event/publication field. No collection runs
inside either source's timed operation; the separate post-operation collections
range from 51 to 142 ms. Neither changed selected actions nor an in-operation
GC pause explains the two-second gap. This is analysis of saved data, with no
new gate samples or allowance changes; its fields and results are included in
[the attribution record](research/xyz_evidence_2026-10-28/review/turn-start-attribution15.json).


Final stable-source `default09` on **`fda91f9ec3`** passes **8,190 tests with
21 expected failures in 786.60 s**. Both final SDK checks pass on that same
revision: Python 115 tests (0.97 s), TypeScript build and 87 tests. Production
files were unchanged for the complete run. The three logs are
`.runtime/xyz-migration/review-remaining05/{default09,sdk-python09,sdk-typescript09}.log`.
The corrected architecture check and all default gameplay tests now pass;
the earlier failed default run remains evidence, not a discarded attempt.
The eight failed turn-start metrics, unmeasured seat/AI combinations, long-range
flight cost and separate client acceptance remain as recorded. This checkpoint
does not claim zero performance regressions or approve rollout.


## Human stop and preserved final change

The human stopped further performance work on 29 October and then explicitly
requested committing the work as it stood and writing the client handoff.
`5eced7ad47` preserves the existing optimization: a command with no extra target
UUIDs does not build a secondary-target pool or its unused scan. The prior
focused run passes 34 tests with one expected failure (session admission,
Choices, compound selections, cardinality and high-level spell transport).
Its log is `.runtime/xyz-migration/review-remaining05/turn-secondary18-tests.log`.
The full 8,190-test pass and SDK passes remain attributed to `fda91f9ec3`, before
this last change; no new full run or timing claim is made. Nothing was undone.
The turn-detail17 diagnostic files remain under ignored `.runtime`; they do not
replace the failed gate. Further optimization and matrix runs are stopped,
not completed or waived. The consolidated
[client handoff](XYZ_CLIENT_HANDOFF_2026-10-29.md) gives the implemented contract,
map IDs, rendering/fold rules, asset status and outstanding qualifications.
