# M5 combat/effects — qualified backend checkpoint

> Historical evidence. Qualification claims below were reopened by the 29 October review. See [current repairs](../../../XYZ_REVIEW_REPAIRS_2026-10-29.md). Superseded one-off runners, source patches, profiler dumps and recording tarballs remain recoverable from commit `59991d590f`; current maintained drivers live in `devtools/performance/` and `devtools/player_server_acceptance/`.

M4 backend checkpoint: `b942a8d619`. These are subsequent working-tree changes;
M5 is not yet qualified. SDK generation, focused native checks and live replay
are recorded below; the additional moving-aura cost gate is still open.

## Explicit own-floor AoE fallback

The plan already authorizes keeping areas on their origin floor if cross-floor
work exceeds measured variation. The first connected-spread prototype is
rejected on that basis. It preserves the existing planar flood, seeds other
floors only from already reached nonblocking cells using the existing
height-table propagation, and never treats a stair action as a gas opening.
Its repeated propagation solves are far too expensive:

| Fixture | Phase | Own-floor wall / CPU ms | Cross-floor wall / CPU ms | Reached supports |
| --- | --- | --- | --- | --- |
| Small floor hole | Cold | 0.275 / 0.272 | 9.580 / 9.539 | 16 / 46 |
| Small floor hole | Repeat | 0.213 / 0.212 | 1.454 / 1.446 | 16 / 46 |
| Native exercise | Cold | 0.671 / 0.664 | 90.985 / 90.600 | 29 / 100 |
| Native exercise | Repeat | 0.431 / 0.428 | 89.839 / 89.445 | 29 / 100 |

Five alternating pairs, no simultaneous tests/benchmarks. `area-cost.json`
contains every wall/CPU sample and receiver count. `area-cost-driver.py` is the
exact local driver; its `floor_only` argument belongs to the rejected source
saved as `cross-floor-area-prototype.py.txt`. To reproduce, use that source as
`dnd/core/aoe.py` in an isolated copy of this checkpoint, then run the driver
with the copy on PYTHONPATH. Do not install the prototype into production.
The prototype was measured before broader cross-floor correctness qualification;
these numbers reject that implementation, not prove every future algorithm slow.

Production keeps the original own-floor shapes and connected flood. The hole,
shaft and balcony **cross-floor blast cases are not delivered**. Sight, light,
ordinary ranged targeting and supported transfers remain layered. The human was
informed of the fallback during implementation. Native shape/Preview/damage
checks explicitly enforce the chosen floor instead of labeling cross-floor
cases as passes. Walls retain their separately declared physical height.

## Work already checked

- All existing area-spell Preview/execution parity cases and staged Fireball
  breakage pass in the focused 48-check batch, with flat fixtures explicitly XYZ.
- Seven new native checks pass for Telekinesis cast/repeat (allied/hostile,
  rise/drop, costs and invalid landing/range), Misty Step and Dimension Door.
- Persistent zone and wall checks are being completed. Do not read this document
  as a whole-spell, persistence, SDK or full-suite acceptance report.


## Native migration checkpoint (timing pending)

The frozen `m5-candidate01` working tree is based on `b942a8d619`. The combined
batch passes 334 checks: exact-floor area/Preview/staged damage, supported
Telekinesis and paid repeat (including stale public selections), teleports,
wall/Forcecage partial cuts, actual upper-caster Disintegrate, upstairs summons
and loot drops, return reservation, stair-triggered Silence, fleeing on zero-
and 75-foot-cost connectors, and the existing layered sense/movement cases.
The broader wall and high-level field tests retain their flat outcomes.
The exact neutral position leaf is now covered by the DAG test's explicit
import allowance; no runtime dependency was added to that leaf.

Concrete shared-owner corrections include preserving Z when moving a field,
using support distance for nearby attack modifiers and Arcane Sword,
using native route costs for forced fleeing, and deriving upper object contact
surfaces from existing placement bands without duplicating object ownership.
Local wall crossing candidates use the existing support columns. Wall physical
bands, per-band removed sections and effect suppression remain separate facts.
Own-floor area fallback still applies, including around holes; taller physical
walls and lower-owned objects retain their declared physical extent.

Python SDK: 115 passes. TypeScript SDK: 87 passes. Both were regenerated after
SpatialDamageSource's two position fields became XYZ. Schema 25 digest:
`b2f2ca2cee181b10a5a3c57b8507c6e5dcd9a8d0d7badb8d6be63b70296ae888`.
These SDK suites are not a substitute for a fresh recorded multi-seat game.

Paired Gallery timings are running against the original `690559b93a` source,
using the retained whole-operation wall/main-thread/process-CPU wrapper. No
performance pass or M5 completion is claimed here. M6 still includes authored
receiver conversion (notably cresset and chain fixture coordinates); M7 includes
the default suite, fresh logs/replay and the memory gate.


Candidate 02 includes the final contact review corrections: retain all valid
cross-Z manual approach origins, and do not target the absent lower material of
a partially cut wall. The combined rerun had 334 passes and one test-fixture
failure (the selected door's native contact range is zero, so it was not a
valid five-foot contact example). The corrected existing-item example and both
wall suites pass together: 68 checks. Production code was unchanged by that
fixture correction. See `native-combined-review.txt` and
`native-contacts-final.txt` for the exact evidence.

Fresh `m5-live01` games complete both scripted encounter paths using two installed
Python SDK consumers and native AI. Their reconnect checks pass. Replay matches
all 331 publications; TypeScript also decodes all 331 saved frames. The archives
include player packets, traces, acceptance and objective logs, with server
credentials excluded. `terminal=false` still means this is encounter completion,
not the M7 terminal-session archive gate.

The first paired run passed Fireball and Cloudkill but stopped at an unconverted
Wall of Stone benchmark vertex list before a measured operation. That fixture
now explicitly appends its authored base Z. The second run uses the frozen
`m5-candidate02`; no engine source is changed during measurement.


## Moving fields and focused cost follow-up

Candidate 02 passed 88/88 Gallery comparisons and 23/23 native trap/object
comparisons against original baseline `690559b93a`. Samples and whole-operation
wall/main-thread/process-CPU drivers are retained under `timing/`.

The additional Guardians cross-floor case exposed invalid translation of a
clipped lower footprint onto upper holes. Shaped attached areas now use their
existing shape recomputation on a changed floor. Fully suppressed attached
areas retain their existing lifetime with zero memberships; moving away restores
their shape, and concentration removal releases them normally. No new owner or
cache is introduced. Globe is established before movement: its existing registry
does not retroactively recompute other zones when registered/unregistered.

The 52-case lifecycle batch passes, including supported 35-foot Telekinesis
rejection, actual upstairs ordinary death/revival, sparse upper landings,
protection, old-floor listener release and concentration cleanup. Anti-OOP review
accepts the lifetime fix. Candidate 03's added `spirit_guardians_walk` lane fails
11 of 28 timing rows: three moves exceed measured spread, by 1.529–4.515 ms in
whole-operation median. This is a failure, not a waiver. Profiles retain identical
event counts and identify per-cell moving-effect publication and repeated
receiver-plane lookup, rather than layered sight, as avoidable added work.

Candidate 04 restores bulk array gathering for effect retirement and chooses a
member's packed floors once per effect row. Ninety-one affected sensory/audience/
XYZ checks pass; twelve broader recorded-boundary cases fail at their unchanged
XY fixture setup before reaching the feature (M6 fixture conversion). Their
failure output is retained. The focused paired timing rerun is pending.


Candidate 04 passes all 56 added Guardian/Gust walking comparisons. Subsequent
review extends shape recomputation to same-Z steps on stacked maps: an upper
platform remains clipped after landing, so translating that footprint on the
next step is also invalid. Fully suppressed, partly suppressed and unprotected
small/large platforms now cover movement upstairs, walking along the upper
floor, returning downstairs and final concentration cleanup.

A fresh live exercise exposed a diagonal shove attempting a cardinal elevation
edge check. The drop shortcut now applies only to cardinal steps; diagonal
forced transfers use the existing diagonal/airborne admission. Actual native
shoves cover clear, occupied and missing first landings in both directions.
The combined final affected batch passes 134 tests. Both final live scenarios
complete (`m5-live03`), reconnect succeeds, and objective replay matches all
331 publications. These remain encounter-completion recordings, not the M7
terminal archive qualification. Current-source focused timing is running as
candidate 05; its results must be checked before the M5 commit.


## M5 qualification

Candidate 05 passes Guardians but its third Gust move fails four timing metrics
(1.120 ms wall excess, baseline spread 0.675 ms). The retained focused profile
shows further single-plane evidence copying. Candidate 06 bypasses the merge
when there is only one receiving plane. Its five alternating pairs pass all
56 Guardian/Gust whole-operation wall/main-thread/process-CPU comparisons. This
closes the affected cost gate; no failure is waived. Earlier 88 Gallery and 23
native comparisons cover the other changed owner families. Both failed and
successful samples and profiles are retained in `timing/`.

Final validation: 134 native/sensory/audience cases before the last single-plane
copy removal; 73 affected cases after it. Python/TypeScript SDK suites passed
115/87 after regeneration. Final live recordings (`*-final-sdk-log.tar.gz`)
contain 45/44 and 114/128 frames, exact offline replay, and successful reconnect.
The TypeScript reader decodes all 331. Those recordings precede only the final
single-plane copy removal, covered by the 73-case batch and Gallery's native
publication path. Runtime shape/diagonal landing fixes are included in them.

M5 backend is complete under the explicitly selected own-floor area fallback.
M6 content/authoring and old test-fixture conversion, M7 complete suite/terminal
archives/memory, and M8 stacked scaling/final handoff remain open. Godot is not
modified or qualified by this backend checkpoint.
