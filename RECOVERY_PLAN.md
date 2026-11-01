Roofs (1 November): the [roof helper plan](agent_docs/plans/ROOF_AUTHORING_HELPER_PLAN_2026-11-01.md) is implemented with ordinary eave-level slabs, flat walkable roofs, non-landable gable/hip roofs and explicit holes. Schema 30 adds an optional shared RoofDefinition on TileSurface; both SDKs are regenerated. Native authoring/admission checks pass (87), the broader selected checks pass after the recorded packet-fixture correction, real-seat/cold replay passes, and TypeScript passes 96. The [roof client handoff](agent_docs/handoffs/ROOF_AUTHORING_CLIENT_HANDOFF_2026-11-01.md) records exact fields, renderer ownership and the absence of a new closable-hatch feature.

Factory completion (1 November): the [readiness plan](agent_docs/plans/FACTORY_COMPLETION_BACKEND_READINESS_PLAN_2026-11-01.md) audits all eight delivery categories and fixes tall/stacked cliff observation at material height. Existing object contacts carry it to seats and cold replay; no wire change. The grouped batch passed 307 checks and the final batched-contact follow-up passed 22. The [client handoff](agent_docs/handoffs/FACTORY_COMPLETION_BACKEND_HANDOFF_2026-11-01.md) records source-anchor placement, existing selectors and timing limits. The separate relayed roof-helper request is governed by the [roof plan](agent_docs/plans/ROOF_AUTHORING_HELPER_PLAN_2026-11-01.md).

Wall workshop (1 November): the human-authorized [finite-wall physics plan](agent_docs/plans/WALL_WORKSHOP_PHYSICS_PLAN_2026-11-01.md) now implements 26 ordinary item profiles, selected jagged/diagonal/curved solids and placement/run/opening helpers. Schema 29 and both SDKs publish their geometry and observation membership. Final focused checks: 85 native/publication/replay/fold/import tests and 95 TypeScript SDK tests pass. The plan records earlier failures/corrections, additional shape costs and qualification limits. The [client handoff](agent_docs/handoffs/WALL_WORKSHOP_BACKEND_HANDOFF_2026-11-01.md) is the adoption entry point; Godot/artwork remain untouched.

Prop coverage correction (1 November): the initial prop inventory omitted categories including flora, trees and stone objects. The reopened [prop plan](agent_docs/plans/PROP_BACKEND_COMPLETION_PLAN_2026-11-01.md) delivered the 46 omitted source records through 20 native profiles in dcaa81631d. Sol's full source audit and catalogue update followed in cfeee9c2d9. Earlier batch validation remains valid; the later census, rather than the initial 22 added IDs alone, establishes the recorded source coverage.

Prop content (1 November): the authorized [prop completion plan](agent_docs/plans/PROP_BACKEND_COMPLETION_PLAN_2026-11-01.md) delivered missing props in `209bae3448`; the functional follow-up adds ladder traversal, cage doors/locks/interiors and lootable cargo/market stock using existing composers. Final content count is 22 added prop IDs, two cage boundary component IDs and 19 appearance selectors. Targeted gameplay, factory, destruction, publication and cold-replay checks pass; the [client handoff](agent_docs/handoffs/PROP_BACKEND_COMPLETION_CLIENT_HANDOFF_2026-11-01.md) records exact placement and state mappings, including the unverified wooden cage open-state art. The catalogue reads the implementation ledger, semantic annotations, separate produced-art quality audit and Sol's ongoing floor transition matrix.

Environment content (1 November): `features/astra-terrain` commits the neutral
content-name migration (`0dafa8f26e`, matching Godot rename `0fa1b336f`) and the
bounded appearance delivery (`16ce0b602a`). The [implementation plan](agent_docs/plans/ENVIRONMENT_APPEARANCE_CONTENT_PLAN_2026-11-01.md)
records wall bases, faceted gray, 36 passive dressings, authored cliff heights,
the door-swing convention and passing focused checks. Player schema is now 28;
both SDKs are regenerated. The [client handoff](agent_docs/handoffs/ENVIRONMENT_APPEARANCE_CLIENT_HANDOFF_2026-11-01.md)
records required contract adoption and remaining client/art composition. No
artwork or new physical system was introduced. The [content catalogue](agent_docs/handoffs/TERRAIN_CONTENT_INDEX_2026-10-31.html)
is maintained separately by its assigned catalogue agent.

XYZ (31 October): the [consistent physics cleanup plan](agent_docs/plans/XYZ_CONSISTENT_PHYSICS_CLEANUP_PLAN_2026-10-30.md) is being executed on `feature/opus-xyz`; its status, suite runs, timing gates, per-failure ledger and open questions are in [XYZ_STATUS_2026-10-30.md](agent_docs/XYZ_STATUS_2026-10-30.md), and the client's entry point is the [XYZ client handoff](agent_docs/XYZ_CLIENT_HANDOFF_2026-10-29.md) (schema 27).

Map research and sandbox history are in the [authoring study](agent_docs/research/MAP_AUTHORING_AND_PROCEDURAL_GENERATION_STUDY_2026-10-28.md),
[discussion notes](agent_docs/research/MAP_AUTHORING_DISCUSSION_NOTES_2026-10-28.md)
and [sandbox plan](agent_docs/plans/XYZ_PIXI_SANDBOX_PLAN_2026-10-28.md).
The human authorized the current whole-game migration after those studies.
The old XYZ plan is failure evidence only; do not reuse its architecture.

Earlier, separate work is retained below as historical context.

For the current memory and game-log work, follow the
[revised plan](agent_docs/plans/MEMORY_AND_GAME_LOG_PLAN_2026-10-26.md).
Stage 0 was completed on 26 October: `codex/memory-and-game-log` starts at the
trusted `f065ed5b03`, with a first checkpoint containing documents only.
Stage 1 and shadow measurements use isolated source copies; failed baseline samples are being audited.
Stages 2b–6 have implementation and focused tests; full qualification is in progress.
Candidate 2 passes the expanded 50-round memory gate after the human-approved spatial-description release/resend change.
Candidate 2 passes named and 24-turn Gallery parity and the full default suite (7,705 passed, 21 expected failures).
Candidate 3, `f20a2382c4`, includes the reviewed orphan-seat discovery-cache cleanup and passes the expanded fixed-world soak.
Its standalone Gallery run removes the large history growth but exposes a remaining temporary AdvantageModifier registration leak during fear evaluation. Candidate 5 (`ab0dae9c1a`) includes the reviewed inline attack/reaction and spell-slot-restoration ownership fixes plus complete-block timing tooling. It passes the expanded fixed-world soak, standalone Gallery ownership census, all named/Gallery parity and replay checks, and the full default suite (7,721 passed, 21 expected failures). Final paired timing was stopped for the targeted cost iteration below; performance acceptance remains open.
The first paired timing candidate also fails; no regression has been waived.
The human stopped the broad C5 timing run after the 400-trap first-refresh regression
and requested a focused cost-reduction iteration. Preserve the completed qualification
evidence, profile the actual cost, change one cause, and verify the same workload and
log/replay correctness before returning to the full matrix.
The cost iterations replace deep-copy handoff with synchronous encoding and a
bounded byte queue, remove duplicate serialization and repeated contact
composition, and retain compression/I/O on the writer. The measured trap and
Fireball request-time gaps are within observed variation, but startup and whole-
fixture CPU remain above base. C13 skips unchanged contact contributions and untouched light merges during
initial resets; its 64 selected tests and all 66 Gallery settlement comparisons
pass. Fresh direct-base pairs recover the trap and Fireball request timings;
startup/whole CPU remain slower, and smaller Fey/movement residuals are being
attributed to seat publication and logging. Corrected Gallery timings use the real worker
bootstrap; earlier direct-entry whole-fixture timings are diagnostic only.
The qualification handoff and revised plan record each source and remaining gate.
C13's fresh full suite passes (7,754 passed, 21 expected failures), as do its
50-round fixed-world soak, standalone Gallery ownership checks and all 22 parity/
replay jobs. Independent artifact reviews and physical audits of all 16 logs pass.
Gallery's changing world grows 26.42 MiB traced and 243.75 MiB RSS from startup;
the fixed-world soak has 44 stable phase comparisons. Performance remains unqualified.
The subsequent C14 checkpoint hoists a repeated condition-record field lookup;
its same-input prototype saves about 8 ms and preserves every recorded byte.
All 24 focused log/replay tests and the source reviews pass; an existing
set-order assertion is corrected without changing its recorded-value contract.
The human requested integration and commitment here. Fresh whole-trap pairs
remain pending, so C14 does not close or waive the remaining timing gaps.
No client/SDK/protocol change or client handoff is required.
No rejected implementation was carried into this branch. The plan records the human's decisions and the remaining decision gates.

The rejected `feature/astra-memorygrowth` work, including its uncommitted
objective-playback cleanup, is preserved at annotated tag
`archive/astra-memorygrowth-rejected` (`f70cd8c213`). Never merge that branch or
tag. Its prior completion/approval claims remain retracted. The
[post-mortem](agent_docs/ASTRA_MEMORY_GROWTH_POSTMORTEM_2026-10-26.md), measurements,
census, event ledger and
[old plan](agent_docs/plans/ASTRA_MEMORY_GROWTH_PLAN_2026-10-25.md)
are retained as historical evidence; they do not qualify the fresh implementation.

For the backend work needed by the ready Triskelion assets, follow the
[27 October backend plan](agent_docs/plans/TRISKELION_READY_ASSETS_BACKEND_PLAN_2026-10-27.md).
The human authorized implementation of the backend-only plan against `012005b62a`: appearance authoring,
physical profiles and mounting, static architecture, and the remaining cabinet/
cresset assemblies. B0 is complete: Aegis Spark/Necrotic Bless removed, ordinary
Bless/Bane granted to the skeleton warlock, 7,753 tests passed with 21 expected
failures. B1/B2 appearance authoring and player schema 21 are qualified;
B3 physical profiles, mounting and paired-door admission are qualified (499 checks).
B4 arches/beams/spiral stairs and B5 cabinet/cresset assemblies are implemented.
Both bridge assemblies remain unsupported: native optical/propagation blocking
ignores wall height, so filled banks incorrectly block H2 deck sight. The rejected
bridge recipe was removed under the plan's explicit fallback; no new solver or
approximation was introduced. B6 worker/replay/spool/SDK checks pass; the final
default suite completed with 7,886 passed, three failures and 21 expected failures.
All three failures are corrected and pass in the 30-check focused rerun; the
mounting/factory fixes also pass their broader 59-check batch. No known failure
remains. The 586-row coverage ledger and backend handoff record
source artwork holds separately from backend support.
Implementation and evidence are recorded per slice in the plan.
The human also added removal of Aegis Spark and Necrotic Bless, including their
exclusive definitions, grants and special cases; the same plan records this as
B0. Necrotic Bless's skeleton-warlock grant is to be replaced by ordinary Bless
and Bane for their respective support/enemy roles. The plan records the settled
fireplace, window, cabinet and cresset rules and per-slice evidence.
The [closed content push](agent_docs/plans/CONTENT_PUSH_OPUS_PLAN_2026-10-23.md)
records the content already implemented through 24 October, including searchable
props, locks, display depletion, curtains and local hazards. Its closing record
supersedes the older plan's missing-capability claims and records hallucinations
removed at the human's request. Room composition and new engine systems remain
outside this asset follow-up. The [older inventory plan](agent_docs/plans/TRISKELION_BACKEND_CONTENT_PLAN_2026-10-23.md),
[complete source inventory](agent_docs/TRISKELION_BACKEND_CONTENT_INVENTORY_2026-10-23.md)
and [5e conversion pass](agent_docs/TRISKELION_5E_CONVERSIONS_2026-10-23.md)
remain historical source context; they do not reauthorize superseded choices.
No code from the stopped Triskelion worktree is adopted.

For the human-requested follow-up covering the producer's remaining 46 ready-asset
requirements, see the [additional-content plan](agent_docs/plans/TRISKELION_EXTRA_ASSETS_BACKEND_PLAN_2026-10-27.md).
The human authorized implementation on 27 October; P0–P3 are qualified.
The requested implementation push adds P4 chains and the supported P5–P7
openings/wardrobe/terrain/stairs, with bounded spatial holds recorded per row.
The supported implementation is committed as `6735f041e5`. The default run had
7,938 passes, 25 failures and 21 expected failures; all named failures have passing
focused corrections. Final grouped content 80 and world/log 34 checks pass, as do
both SDK suites and 148-packet decoding. Inactive costs show no observed regression;
chain and warmed glass cycles have stable ownership. P8 evidence and the handoff
record 35 implemented, 4 partial and 7 unsupported requirements. Portable props are
inventory-only; no hand attachments or carrying system was added.
On 28 October the human corrected the remaining scope: eight entries are ordinary
backend follow-ups, not blocked on XYZ or asset-fit certification. Bridges42/43
and functional hatch115 are deferred. The plan's latest correction separates
bounded content from optional playable undercroft/roof space and height-aware
occlusion. The eight bounded follow-ups and cabinet front/back gating are now
implemented: coverage is 43 implemented / 3 deferred XYZ. Combined corrected
native/sensory/publication/replay batch: 112 passes; SDK: 114 Python / 86 TypeScript
passes, and both decode 158 packets from 12 distinct worker journals. Full default completed
with 7,979 passes, 4 door-fixture failures and 21 expected failures; all four were
corrected and the 285-check rerun passes. Cost profiles and remaining measurement
variation are recorded in bounded-2026-10-28/RESULTS.md; no memory gate is waived.
Both SDKs are regenerated for schema 24: existing
covered_supports now admits multi-edge boundary ownership; no new wire fields.
It uses the adventure as a baseline while permitting the
human's requested gameplay extensions, including functional wall chains whose
attachment is owned and published by their bound condition. Glass terrain,
ordinary content, assemblies and unresolved spatial limits have separate phases.
The supplied producer response resolves the canister empty/remnant and wardrobe
through-passage artwork holds and supplies bounded chain attachment references.
The linked producer handoff records remaining fit/idle-state limits; source
delivery does not qualify backend behavior. All 46 entries remain in scope.
The completed 586-row delivery and its evidence remain intact.

The death/invisibility repairs are implemented in the current checkout:
per-creature zero-HP policy, terminal defeat publication, and caster reveal before
area damage. See the [repair plan](agent_docs/plans/DEATH_INVISIBILITY_INVESTIGATION_2026-10-22.md)
and [client handoff](agent_docs/DEATH_INVISIBILITY_CLIENT_HANDOFF_2026-10-22.md).
The combined selected suite passed 102 tests; separate reveal checks passed 86.
The handoff records timing limits and adoption requirements. No client files
were changed, and the separate selected-AoE implementation remains unstarted.

For the selected AoE request and agent-local stamping computation, see the
[selected AoE plan](agent_docs/plans/SELECTED_AOE_AIMS_PLAN_2026-10-22.md).
The human clarified that the stamp is filtered by existing open-space
connectivity: sealed barriers block disconnected portions; gaps let it spread.
The plan retains inverse stamping and adds a batched reachability mask whose
parity and cost still need qualification. Implementation has not started.
The earlier free-ground-aim Preview cache repair is committed as
`bedc3d92dc`; its focused tests passed. The selected plan retains actual stamping
measurements and separates them from the untimed exhaustive correctness oracle.

For the three newly authorized production publication repairs (Ice destruction,
Myrmidon Landing identity and Arcane Sword anchor), follow the
[production fact repair plan](agent_docs/plans/PRODUCTION_FACT_REPAIRS_2026-10-22.md).
All three are implemented and independently reviewed; 219 selected tests passed
with one expected failure. The plan records timings, the client handoff and a
separate pre-existing summon content-declaration failure found by a broader check.

For the human-requested change making summons follow their caster's control,
see the [summon controller ownership plan](agent_docs/plans/SUMMON_CONTROLLER_OWNERSHIP_PLAN_2026-10-22.md).
Implementation and the requested fair Monty summoner match are complete. The plan
records the pre-change summon/sensory timings, independent reviews, validation
limits and the human-requested single dragon color choice. The
[client handoff](agent_docs/SUMMON_CONTROL_CLIENT_HANDOFF_2026-10-22.md) describes
schema 18 and links the match evidence. The human then identified
missing caster-zero-HP dismissal independent of concentration. The
[caster defeat cleanup plan](agent_docs/plans/SUMMON_CASTER_DEFEAT_CLEANUP_PLAN_2026-10-22.md)
is implemented; regressions and source review passed. The fresh independent
match ended naturally and both SDKs/replay passed. Its summons had already
departed before caster defeat, so direct live dismissal is explicitly not
exercised; native and real-worker cases prove that boundary with living summons.
The earlier duel's weapon-survival
behavior is defect evidence, not acceptance of the corrected lifetime rule.

Follow the [NDClient implementation plan](/home/tommaso/Dev/NDClient/agent_docs/NDCLIENT_IMPLEMENTATION_PLAN_COMPLETE_2026-10-11_v3.md).

For the human-requested server movement optimization, follow the
[server movement rework plan](agent_docs/SERVER_LOCAL_MOVEMENT_REWORK_PLAN_2026-10-12.md).
Its scope, implementation status and independent validation are recorded there.

For the human-requested available-actions computation and server/SDK redesign,
follow the [player action discovery rework plan](agent_docs/PLAYER_ACTION_DISCOVERY_REWORK_PLAN_2026-10-13.md).
It specifies shared subject/position tables, exact eligibility and on-demand
subjective AoE previews. The server and both SDKs implement schema 8; completed
qualification, remaining native costs and the client handoff are recorded in
that plan. The separate 9.5 ms movement target remains unmet.

Historical only, superseded by the 28 October first-principles discussion: the
[minimal XYZ plan](agent_docs/XYZ_ADDITION_PLAN_2026-10-15.md), based on committed
production `229ce025f3ffbf876cbb34f63d0de26a9051d088`. It preserves existing
systems and fast paths, requires a bounded height/address proof and actual
command timing before bulk migration, and excludes the failed material/world
redesign. Antislop, antiOOP and contract review qualify the first proof only;
the algorithm and named vertical-area decisions remain unqualified.
Implementation has not started. Flight remains excluded. The older
[multifloor plan](agent_docs/MULTI_FLOOR_IMPLEMENTATION_PLAN_2026-10-13.md),
especially its section 19 fixture inventory, and the
[initial study](agent_docs/MULTI_FLOOR_ENGINE_STUDY_AND_PLAN_2026-10-13.md)
retain historical evidence; their implementation strategy is superseded.
