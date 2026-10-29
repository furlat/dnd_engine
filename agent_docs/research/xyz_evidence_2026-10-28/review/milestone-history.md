# Historical XYZ implementation notes

These notes were moved out of the governing plan after the 29 October audit.
The historical M2–M5 qualification claims below are provisional and do not
establish final compatibility, performance or completion. Current repairs and
remaining gates are recorded in `agent_docs/XYZ_REVIEW_REPAIRS_2026-10-29.md`.

### Implementation record — 28 October

The human authorized proceeding through the complete migration, with minimal
3D regressions and zero existing 2D benchmark regressions. M0/M1 are complete;
M2 has passed its native behavior and flat Gate F checkpoint (details below). Baseline is clean `690559b93a`, CPython 3.13 via the
locked uv environment, source and measurements on the WSL Linux filesystem.
The mandatory plan tracker and both required reviewers are active. No gameplay
rule is reopened and no timing regression is waived.

M0 evidence and reproduction commands are in the
[baseline record](../research/xyz_evidence_2026-10-28/m0/README.md).
All 54 fixed probes have identical answers at four/six feet; ten named cases
pass with floor openings. The current profile audit confirms no one-step
optical blocker. Native/sandbox/codec batch: 121 passes; after the sandbox
default changed to six feet, its historical geometric diagnostics explicitly
retain four feet and the 60-check sandbox/codec batch plus editor build pass.

M1 adds plain world/planar aliases and a tagged planar-mask codec without
changing live schema 24. The [wire contract](../XYZ_WIRE_CONTRACT_2026-10-28.md)
specifies owner batches, row ordering, removals, light/audience examples,
route identity and activation/archive handling. The final admission codec also
rejects repeated/reversed/empty planes. Paired key measurements choose plain XYZ
tuples: the actual fresh planar visibility/support-read operation is unchanged
at about 0.168 ms; isolated dictionary and tuple memory costs are recorded.
That prototype does not qualify M2 or waive its whole-game timing gate.
Anti-OOP review's batch-canonicality correction is incorporated. Anti-slop
review's baseline-only tolerance, character-seat/AI-off control and fixed-seed
hidden-object repetitions are incorporated. Native production migration begins
after this checkpoint.

M2 prerequisite: occupied-height edits now reject before declaration and
revalidate after admission callbacks, without moving an actor. Same-height
no-ops remain allowed. Telekinesis/Misty Step/cloud fixtures now author support
before deployment or movement rather than raising occupied ground. The full
height-edit consumer batch passes (369 checks). Anti-OOP review passed. This
small rule cut does not yet change native coordinate ownership or qualify M2.


M2 working-tree progress (not qualified or committed): exact XYZ Tile/actor
ownership and per-Z planar sensory/navigation arrays are implemented. The native
sensory events, reference fold and player `cell_planes` producer/consumer now
carry exact floors; shared object/contact/connector records remain outside the
plane loops. Public protocol activation is schema 25; generated SDKs remain
pending M4 and this branch is not ready for a client handoff.

The focused native/support/packed-wire/publication batch passes 24 checks. It
includes two supports at the same XY, independent actor contacts/light, recorded
sensory-fold equality, a two-observer startup through capture, projection, JSON
and the client reference fold, and retirement of only the departed floor's
visibility while preserving explored memory. A direct Entity transfer in these
checks proves membership/publication, not movement admission. A real flat
session also reaches a human turn and completes Choices → Preview → Move.
At this earlier checkpoint Gallery's actor-free authored map built; the later
worker and timing results below supersede that checkpoint's status. Native
cross-floor routing/transfers, full stacked sensory settlement,
SDK delivery, the exact playable map and remaining stages are still pending.

The legacy single-support authoring adapter resolves the one actual support in
an authored XY column and rejects ambiguous stacked columns. Native GridMap and
commands have no implicit Z. The plane-batch review caught missing strict/order/
nonempty validation and one old XY event-grant lookup; both were corrected.

M2 subsequent working-tree evidence: Gallery now executes the actual flat
Fireball (15 targets, 416 damage, 571 event versions), Choices/Preview/command,
movement, room doors and AI turn. A dropped Z in connected area propagation was
found and fixed before timing; the earlier fast single-target Fireball is invalid
performance evidence. Ordinary walking routes now retain the selected stair
command/revision/digest and execute its native transfer once. The focused batch
passes 29 checks, including independent movement grants and take-off cancellation,
connector disablement and a newly occupied landing. Flight/jump/fall are still
unfinished; these stair checks do not qualify the full native movement cut.

**Gate F failed** on the first complete paired M2 progress run. Raw evidence:
`.runtime/xyz-migration/flat-gate-m2-progress/result.json` (three interleaved
samples per tree, AI on, source held fixed during the run). Room entry/door rows
regress by 1.598–5.359 ms beyond their own baseline spreads. The original full AI
turn 379.440 → 394.847 ms is **noncomparable**, not a qualified regression: random
UUID tie order changed the selected target, producing a Shield reaction in one
baseline sample and ten extra event versions. Actual objective logs establish
that difference. A dedicated seeded UUID stream now runs before imports in both
sources, separately from gameplay dice; completed actions, targets and reactions
are checked from objective logs after timing.
Other named lanes are within measured baseline variation; this does not waive
the failing lanes. Candidate spread is never used to enlarge the allowance.

Profiles `xyz-m2-room-profile-01.json` and `xyz-m2-room-base-profile-01.json`
(each tree's `.runtime/single-pass/gallery_crowd/`) attribute the room gap to
sensory contacts/cell publication/event construction and seat publication,
not mainly path search. Expansion is paused for this cost iteration. The first
change shares the exact contact row comparison between added/removed evidence,
retains Z in its identity, and validates plane ordering/emptiness in one pass.
The subsequent cost06 run recovers all twelve room operations (candidate medians
0.058–5.904 ms below baseline) and the matching AI turn (376.408 → 374.194 ms).
It has three interleaved samples per source, with no workload mismatches. The
changes remove duplicate contact sorting, planar array copies, repeated packed
composition and intermediate member ranking. Composition now patches final
member snapshots and ranks each changed floor once per settlement; no additional
retained cache is introduced. The focused batch passes 61 checks, with a later
29-check audience batch also covering repeated multi-floor member updates,
hazards, removal of all members and re-entry. Exact authored stair costs, zero-
cost stairs after movement exhaustion and occupied intermediate landings are
covered. All twelve room operations have zero O1 live-seat/reference-fold
differences; this is publication/fold agreement, not an independent sensory solve.

Cost06 controls recover Fireball and Choices miss/hit/command. Preview remains
slower by 0.261 ms against 0.189 ms baseline spread. The movement control includes
a roughly doubled baseline sample, so its inflated spread is not accepted as
qualification. Profiles attribute Preview's extra work to duplicate visible-cell
tuple materialization and nested distance calls. Cost07 removes those costs and
rechecks Preview plus clean movement before further movement implementation.
Raw results and diagnostic source context for the cost-related files are preserved in the
[M2 cost evidence](../research/xyz_evidence_2026-10-28/m2-cost/README.md).
No M2 completion, SDK handoff, zero-flat-regression or stacked-sensory completion
claim is made.


Subsequent native timing and movement checkpoint (still M2, uncommitted): cost07
passes Preview and clean movement controls. Cost08 exposes dense trap/object
regressions. Source profiles attribute refresh/movement to repeated XYZ contact
mask gathers and per-shadowcast-cell floor lookups. Cost09 fuses the gathers,
adds their one-contact path, hoists the optical plane per fresh solve and fills
constant floor heights once. All dense refresh/movement rows recover, as does
whole trap process CPU (2923.531 → 2872.021 ms). Listing/search remain slower.
Cost10 simplifies BODY passage on a genuinely single-level map; object listings
recover, but trap listing/search and plain-object second refresh still fail.
Their raw interleaved results, including failures, are preserved in the same
cost-evidence directory. No timing waiver or M2 exit is claimed.

Native support-to-support flight and Jump now commit one landing, with take-off
revalidation and no air occupancy. The bounded flyer search traces only support
hops that could improve a route within budget. Shove lands on the first actual
support below the destination column; an occupied/missing landing leaves the
target at origin. Existing action-attempt expenditure is separate from rejected
displacement. A post-landing effect or later flight loss does not rewind a
completed transfer. Existing physical owner bands admit BODY, weapon/window and
projectile policies separately; same-floor weapon contact keeps its previous
path. Threat candidates cover disclosed floors within reach.

The transfer corridor is an implementation approximation: project XY once,
interpolate the existing one-step contact band across each crossed cell, and
read existing owner base/top bands. Adjacent terminal slabs are the selected
landing contact; same-XY transfers cannot pass through them. This closes the
named staggered-holes failure (an opening elsewhere on a floor is not passage)
without creating air positions or a new persistent interval/index system.
Source review found no required correction. The 82-check native/publication
batch passes, including real flight take-off OA and Jump allowance/resource/
interruption cases. Jump and cross-height threat command fixtures explicitly
supply already-perceived landing cells; they do not qualify M3 perception.
Those pending checks are resolved by the acceptance checkpoint below.
Wall spell geometry and the later-stage paths remain unqualified; the rekey hooks
alone do not qualify their complete gameplay.


M2 acceptance checkpoint:

- Cost11 removes duplicate target-cost resolution and the default no-block
  spatial-condition check from BODY admission. All trap/plain-object rows pass;
  hidden steady/listing miss by .150/.091 ms beyond their baseline spreads.
- Cost12 retains that source with the native drop/rekey work. A focused five-pair
  hidden-object repeat passes all rows; contact count is 395 in every sample.
  The repeat has larger baseline variation (steady spread 4.385 ms, listing
  4.556 ms), so this is a pass under the declared gate, not evidence that every
  individual operation became faster. Profiles showed no additional refresh work.
- Final affected Gallery run on frozen `m2-cost12`: all 22 comparisons pass,
  no workload mismatches. Room/doors, AI, Choices/Preview/command, movement and
  Fireball run with logging. AI whole turn is 398.457 vs 383.167 ms, within the
  34.472 ms base spread; this small-sample result does not prove identical speed.
- Current focused batch: 95 passes, including first-support voluntary drops,
  lost landing support at take-off, hazard ownership after support rekey,
  disabled-event/external light cleanup, Globe protection and recorded Tile facts.

`native-gate11-*`, `native-gate12-*`, `flat-gate-cost12.json` and
`m2-native-checks.txt` retain the results. No failed historical sample is deleted.
The final correctness-only rekey fixes (Globe registration, disabled-event light,
observation revisions and portal/tripwire endpoint references) do not run in
these flat timing fixtures. Wall spell geometry, complete stacked perception,
all SDK/client delivery and the full default suite remain later-stage work.
Gate F is passed for M2's listed operations; this is not whole-migration approval.

The current-source room oracle also passes: zero live-seat/reference-fold
differences at setup and all twelve operations (`room-oracle12-o1.json`).


M3 algorithm correction during implementation: the human asked, “didn't we say
we were going to use 2d plane + table to read from angles covering?” The agent
had followed the later lean text and integrated floor gaps instead. Source
inspection confirmed the separate playground coefficient-table implementation.
M3 now integrates that intended table approach; existing floor-gap candidate
results remain diagnostic and do not qualify the chosen rule. The 32-check
mutation batch and 92-check native batch pass on that earlier candidate; they
must be rerun for the table rule. Flat room/doors pass, but the first menu and
command controls regress by 16.476/15.347 ms beyond base variation and are being
profiled. No timing waiver or M3 completion is claimed.


M3 checkpoint: native shared-2D/centre-table sight, light and multi-plane sensory
settlement are qualified for the named cases and affected flat gate. See
[the complete evidence and preserved failures](../research/xyz_evidence_2026-10-28/m3-cost/README.md).
The native batch has 97 passes; the strengthened cold-light/fold batch has 38.
Gallery's 12 room/door operations have zero live-seat/fold differences.
The exact scene's prepared geometry is 0.149 ms median, cold preparation+solve
1.577 ms; prepared arrays peak at 448,500 bytes and clear/reset retire them.
These are geometry-only times. With 29 observers, complete domain mutations
are 29–47 ms; cold full refresh is dominated by navigation. M4/M8 still need
full stacked route/scaling and game timings.

The failed first flat measurements and their profiles/repeats are retained.
Equal contact-row tables now skip sorting. Focused repeats recover the two
dense regressions and the Gallery Choices/command failures within measured
baseline variation, with CPU spans labelled. No waiver. The baseline Choices
has two extra jump targets through a movement-blocking statue because its old
check used propagation; M2/M3 use the human-approved BODY transfer rule. This
approved behavior change is explicitly distinguished from identical workload.
M4 begins with the exact playable catalog, SDKs and native/SDK session journeys;
no Godot implementation or whole-game completion is claimed.

### M4 progress — 29 October (history; final qualification below)

The exact native reference and tower/hole exercise are authored in the ordinary
catalog. Protocol 25 and both generated SDKs now carry XYZ and packed planes.
The strict extra-position command and handwritten eligibility keys are updated.
The native preview preserves holes and negative XY bounds. Legacy authored
deployments were converted using their actual built supports, not an assumed
zero height. All 44 authored encounters assemble through the normal assembler.

Two independent installed-Python-SDK players and native AI finished both matches
(`.runtime/xyz-migration/m4-live05`), with both player seats reattaching. The
reference has 85 publications per seat; the exercise 114/127. Fresh objective-log
replay matches every saved player state; TypeScript also decodes all 411 frames.
These are completed combats (`encounter_ended=true`, `terminal=false`), not proof
of the later terminal-stream/archive lifecycle gate. The owned server closes
and finalizes the log after the encounter. No Godot completion is implied.

The exercise records flight into/out of the tower, door close/open, three jumps,
a 20-foot balcony shove/fall, a voluntary drop through the single hole, torch
extinguish/ignite, and normal attacks. Real execution exposed two fixed bugs:
flight discovery priced a multi-cell hop as five feet, and replay rejected an
omitted empty `MovementEvent.connector_legs`.

The AI’s old direct-distance progress cannot navigate A Z2→B Z2 (down, across,
up). Current Choices only cover this turn’s budget, so §6.1(6)’s permitted shared
query extension is necessary. `approach_routes` runs one existing subjective
walking search on stacked maps, with ordinary known-path/free-endpoint admission.
AI scores its offered endpoints along those routes. Flat worlds skip the query;
no AI-private pathfinder or geometric stair-goal fallback was introduced.
Native senses remember observed connector UUID/revisions, shared by ordinary
Move and advice, so seeing endpoints at different times cannot invent a stair
or disclose an unseen rewiring/cost change. Free steps retain forward ordering;
walking advice does not replace flight/jump scoring.

M4 temporarily rejects spells on multiple support heights through shared family
admission; scripted avoidance of unqualified M5 spells does not count as a guard.
M5 will remove this guard as the spell families are qualified. Existing flat
spell lanes still run.

The latest combined native/map/log/AI/catalog/import batch passed 147 checks;
Python SDK 115 and TypeScript SDK 87 passed. Later free-leg/flight and connector
knowledge cases are included in the checkpoint’s final evidence batch. The
M4 flat Gate F is not yet qualified. The first broad runner named
`native-m4-playable01` accidentally still selected `m3-table02`; its 22/23
passing rows are M3-source diagnostic evidence, not an M4 gate. The separate
`m4-trap-listing01` correctly selected frozen `m4-playable01` and confirmed a
repeatable Jump/BODY listing CPU increase (about 1.3 ms cold, 0.3 ms warm).
That shared physical-clearance work is being optimized before a corrected
M4 comparison against original `690559b93a`. No regression is waived and M4
is not yet marked complete.

The first correction (`native-m4-playable02`) also missed the full source path
and was stopped as invalid. The correctly sourced `native-m4-playable03`
against frozen `m4-playable02` passed 22/23 rows: cold listing remained +0.424 ms
against 0.233 ms baseline spread. Jump now batches its native BODY predicate
with query-local flat cell/side reuse, while keeping every candidate's shared
admission and fresh Preview/execution checks. The remaining cold profile led to
skipping condition footprints outside the route query using their existing bounds;
`native-m4-playable04` measures that frozen `m4-playable03`. See the durable
[M4 evidence](../research/xyz_evidence_2026-10-28/m4/README.md), which preserves
the SDK recordings and the distinction between failed and pending gates.

### M4 backend qualification — 29 October

The final affected native/map/AI/log/catalog/architecture batch passes 160 tests.
Both independently controlled SDK matches rerun on final source (`m4-live06`):
85/85 and 114/127 publications, both seats reattached, both combats completed.
Fresh objective replay matches all 411 publications; TypeScript decodes them all.
Python SDK 115 and TypeScript SDK 87 checks pass. Credential-free recordings,
replay receipts, tests and timing evidence are versioned in the M4 evidence folder.

The correctly sourced native gate passes 23/23 comparisons. The broad Gallery
run executes all cases but initially fails Fireball and two room-entry timing
rows. Focused profiles attribute Fireball's excess to queue/thread waiting and
identify avoidable absent-removal-marker lookups in room entry. Intersecting
actual removal markers with current light sources removes that redundant work.
The five-pair targeted follow-up passes 52/52 operation wall/main/process CPU
comparisons against original baseline spread. Fireball totals are 155.710 ms
base / 151.603 ms candidate. Room-entry medians include small increases within
measured baseline spread; no regression is waived. Failed samples and the
successful repeat are both retained. Unchanged AI, Choices and caster-step
lanes pass the broad comparison. Shared 2D traversal plus the centre height-limit
table remains the sensory design; none of these fixes substitutes 3D rays.

Anti-OOP review accepts the local BODY predicate reuse and light-marker cleanup.
Anti-slop review finds no additional correctness blocker. M4 backend is complete;
Godot acceptance, complete spells/effects, terminal archive lifecycle, the full
default suite, memory and final stacked scaling remain M5–M8. The old flat-light
test fixtures still needing explicit-Z setup conversion are recorded, not hidden
as a full-suite pass.

### M5 progress — own-floor area fallback selected

The initial correct-by-construction connected-spread candidate repeatedly queried
existing table-backed propagation from reached cells to seed other floors.
Five paired footprint measurements show ~90.985 ms cold / 89.839 ms repeat on
the native exercise, versus 0.671 / 0.431 ms with its own-floor flood. The
candidate is removed; the already-decided own-floor AoE fallback applies.
The human has been informed. Cross-floor Fireball hole/shaft/balcony damage is
**not delivered**, rather than a passing cross-floor test. Sight/light keep the
shared 2D routes and centre height-limit table; flight, jump and ranged targeting
remain cross-floor. Source, raw samples and limitations are in
[the M5 evidence](../research/xyz_evidence_2026-10-28/m5/README.md).

M5 implementation is in progress: explicit XYZ effect anchors, shape overrides,
teleports and physical wall boundaries are being migrated; the temporary M4
spell guard is removed in this unqualified working tree. Forty-eight focused
area/Preview/staged-breakage checks and seven Telekinesis/teleport checks pass.
Further zone, wall, summon/return/drop, SDK and affected flat timing qualification
remain required before the M5 checkpoint.


M5 later working checkpoint: 334 combined checks now pass, including real
upper-caster Disintegrate, independent upper/lower wall bands, stale public
Telekinesis repeat rejection, stair zone entry/exit, native flee-route costs,
upper summon death/dismissal drops and reserved returns. The source review also
found and corrected remaining XY-only combat distances, two aura position fields,
spell payload coordinates and moving-field translation. Python/TypeScript SDKs
are regenerated and pass 115/87 tests. `m5-candidate01` is frozen for the paired
cost gate; M5 is still **in progress**, not qualified. Full default tests, fresh
recorded games and memory remain outstanding. See the M5 evidence for commands
and limits; historical intermediate fixture failures are retained under `.runtime`.


### M5 backend qualification — 29 October

M5 combat/effects now uses exact XYZ anchors, targets, memberships and physical
wall bands, under the selected own-floor AoE fallback recorded above. Native
casts cover upper Disintegrate, Telekinesis cast/repeat limits and stale landings,
teleports, summons/loot/returns, ordinary remains/revival, connector zone entry,
flee route costs, moving Guardians and suppression cleanup. Sparse upper fields
recompute their shapes on all stacked-world anchor moves; fully suppressed
attached fields keep their lifetime without memberships. A live AI diagonal
balcony shove exposed a cardinal-edge dispatch error, now fixed and covered by
clear/occupied/missing first-landing cases in both directions.

Qualification: 334 combined checks earlier, 134 final affected checks, then 73
checks after the last publication-copy optimization; SDK suites 115 Python /87
TypeScript. Both live two-seat/native-AI encounters complete and reconnect;
replay matches all 331 recorded publications, also decoded by TypeScript.
These are encounter-completion recordings, not M7 terminal-session proof.

Cost: 88/88 Gallery and 23/23 native trap/object comparisons pass. Added moving-
aura lanes initially fail; profiles locate per-cell publication and repeated
floor/merge work, not the sensory height table. Bulk gathers, per-row floor
selection and single-plane evidence reuse close those gaps: five alternating
pairs on final candidate06 pass 56/56 Guardian/Gust metrics. Failed samples are
retained and no regression is waived. See the M5 evidence README for source
provenance, commands and the final live recording's one performance-only delta.

M5 backend is complete. M6 content/authoring and fixture conversion starts next;
M7 whole-suite/persistence/memory and M8 stacked scaling/handoff remain open.
Godot remains with the client owner. Sight/light still use shared 2D traversal
plus the precomputed centre height-limit table, with six-foot samples.
