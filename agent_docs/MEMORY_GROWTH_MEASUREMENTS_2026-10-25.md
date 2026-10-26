# Memory growth measurements — 2026-10-25

Branch: `feature/astra-memorygrowth`. Baseline completed before gameplay repairs.

## Reproducible cohort

Source: `/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`; Python 3.13.12 from `/home/tommaso/.cache/dnd-engine/venv`. Dependencies synchronized from the lockfile. This diagnostic enables tracemalloc and includes local client reducers and the host recording spool in the same process; timings are not production latency measurements.

```bash
PYTHONHASHSEED=0 GALLERY_IDENTITIES=seeded \
UV_PROJECT_ENVIRONMENT=/home/tommaso/.cache/dnd-engine/venv \
uv run --no-sync python -c 'import devtools.performance.gallery_transcript; import runpy; runpy.run_module("devtools.performance.gallery_crowd", run_name="__main__")' \
--case long_game --turns 24 --memory-owners --name astra-memory-seeded-baseline-24
```

The existing transcript module installs deterministic IDs and dice before engine imports; importing it does not run its recorder. Worker startup also receives the fixture test seed `3`. Keep this exact launcher for comparisons. The earlier `astra-memory-baseline-24` pilot was stopped and is excluded because its identity/hash settings differed.

The workload completed 24 human turns, five full round checkpoints and part of round six, with 30 actors and native AI opponents. Actors and effects learn/change during play: this is a growth diagnosis, not a fixed-world plateau test.

## Baseline

| Sample | RSS MiB | Traced live MiB | Events | Direct event storage MiB | BaseObject entries | Dice / rolls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| initial_check 1 | 471.64 | 144.51 | 1,231 | 3.62 | 3,460 | 30 / 30 |
| round_check 1 | 786.25 | 330.05 | 14,905 | 52.83 | 4,994 | 124 / 124 |
| round_check 2 | 1006.90 | 459.66 | 28,731 | 102.09 | 6,373 | 230 / 230 |
| round_check 3 | 1180.96 | 572.88 | 41,024 | 145.34 | 7,741 | 333 / 333 |
| round_check 4 | 1314.08 | 672.52 | 52,613 | 186.07 | 9,023 | 448 / 448 |
| round_check 5 | 1519.79 | 774.18 | 64,202 | 226.82 | 10,315 | 559 / 559 |
| final_check 6 | 1604.88 | 829.62 | 70,169 | 247.66 | 11,059 | 623 / 623 |

Traced live growth: **685.11 MiB**, or **28.55 MiB per human turn**. Between completed rounds 1 and 5 it grew **111.03 MiB per round**. Initialization/first-round allocation is therefore not the whole explanation.

Owner findings:

- Queue: +68,938 stored versions, +244.04 MiB direct Event model/dict/field-set/child-list storage. This is a lower bound, not exclusive graph size; it excludes payload graphs and does not attribute shared payloads twice.
- BaseObject: +7,599 entries, including 5,210 OpenChestAction, 826 OpenDirectionalDoorAction, 622 CloseDirectionalDoorAction, 167 Damage and 21 Attack. Live effects/modifiers also changed; do not label every registry delta a leak.
- Dice and DiceRoll each gained 593 entries. Existing native events can also retain rolls, so registry fixes alone cannot release all recorded results.
- Shared projection retained 70,169 version and 45,740 lineage keys; the amber seat retained 25,461 public version/cursor keys and 7,794 disclosed/public lineage keys.
- Capture had zero pending roots/trees at the final sample. Actor count stayed 30; active conditions rose from 0 to 75; combat log reached 1,001 entries.
- Amber recording stored 767 frames / 7,653,986 data bytes on disk. Offset list and tuple storage was 49,888 bytes: real linear growth, but not a leading contributor in this run.

Artifacts: `.runtime/single-pass/gallery_crowd/astra-memory-seeded-baseline-24.json`, `.memory.jsonl`, `.log`, and `.frames/` with that same stem. Run status: passed. Owner summaries contain scalars only; they do not retain heap snapshots.

## Numeric acceptance gates

Deliverable 1: repeated discarded choices, completed one-use actions, damage/healing packets and removed handlers must add **zero unowned registered instances**. The disk offset index must add **zero RAM entries per frame**. Preserve gameplay/public facts and report the residual same-cohort curve; no claim that this stage alone bounds native event memory.

Final retirement qualification: in a stable-world cycle after warmup, measure at least 50 further rounds. Target sustained traced-live slope **at most 1 MiB per round**, below 1% of this baseline’s 111 MiB/round late-run growth. Completed native event/lineage/offset/transient-owner counts must remain bounded by current unresolved work and one recording batch, with **zero retired entries left in owning indexes**. The structural bound is required even if byte slope passes. Separate a create/remove cycle and increasing cohort lengths must show no abandoned owners. RSS is reported alongside live allocations; it need not decrease after each release. If a measured legitimate lasting-world increment prevents this fixed-world control, classify and remove that increment from the control rather than calling historical growth acceptable.

## Deliverable-1 comparison

The identical launcher/workload completed successfully as `astra-memory-seeded-deliverable1-24`; artifact suffixes match the baseline. The comparison ran after gameplay changes were frozen. A separately discovered content-pack weak-index rollback correction is qualified through its loader tests; that boundary is not exercised by this game workload.

| Metric | Baseline final | Deliverable 1 final |
| --- | ---: | ---: |
| Traced live MiB | 829.62 | 777.92 |
| Traced growth from initialized sample, MiB | 685.11 | 633.58 |
| Traced growth per completed round, rounds 1–5, MiB | 111.03 | 101.76 |
| RSS MiB | 1,604.88 | 1,538.96 |
| Stored native Events | 70,169 | 70,169 |
| Direct Event model storage bytes | 259,692,040 | 259,692,040 |
| BaseObject registry entries | 11,059 | 4,203 |
| ModifiableValue registry entries | 6,000 | 6,000 |
| Dice / DiceRoll identity entries | 623 / 623 | 0 / 593 |
| Public frames | 767 | 767 |
| RAM offset entries | 767 | 0 |
| Disk frame bytes | 7,653,986 | 7,653,986 |
| Disk seek-index bytes | — | 9,204 |

Every one of the **767 public frames is byte-for-byte identical**, checked by streaming both recordings. All **917 report operation entries** have identical operation kinds and event counts. Every round checkpoint also has the same native event count. This is strong parity evidence for this cohort, not a claim that it covers every spell or view.

Final traced savings are **51.70 MiB** (growth reduced by **51.53 MiB**, accounting for the initialized footprint difference). The registry lost **6,856 entries**, including all 6,658 measured discarded door/chest choices, 167 Damage packets, and 21 transient Attacks; ten fewer entries were already present at initialization. Remaining newly registered types are modifiers/durations and live condition classes. This workload goes from 0 to 75 active conditions, so those deltas require a lifecycle control before being called leaks. Rolls now survive through real event ownership; the weak index does not make recorded results disappear.

Weak-index diagnostics report wrapper, backing table and weak-entry shallow storage separately. Do not compare the wrapper size alone against the old strong dictionary or add overlapping owner graphs. RAM offset count is structurally zero; the spool's fixed handles/buffers still occupy memory.

## Deliverable-2 gate

The small repairs do **not** flatten memory: **633.58 MiB** residual growth, unchanged event storage and growing projection occurrence maps remain. Complete archive capture and event retirement are therefore justified by measured owner growth, not only the original report. This measured gate admitted stages C–E following the passed 49-case loader compatibility suite and independent review. The implementation and final qualification below supersede this intermediate status.

At the deliverable-1 gate, projection cleanup deliberately covered only a removed effect absent from all current members' raw observations after its complete group. Unseen retained effect owners and sent-content IDs still have consumers; full map bounds still required archive/publication qualification. Do not relabel that subset as a solved projection history bound.


Supplement after the frozen deliverable-1 cohort: an exact inline-constructor
audit identified 45 additional temporary packet/read values still registering.
Those sites now explicitly opt out and their repeat-use tests pass. The cohort
figures above describe the measured earlier state; the final archive/retirement
cohort below includes those additional repairs.


## Native retirement: identical mixed-game cohort — 2026-10-26

The same seeded launcher completed `astra-memory-seeded-retirement-24`, now with
full archive commitment and native retirement at the existing worker boundary.
Artifacts have the same suffixes and directory as the frozen cohorts above.

| Metric | Baseline | Deliverable 1 | Retirement |
| --- | ---: | ---: | ---: |
| Final traced live MiB | 829.62 | 777.92 | 193.08 |
| Growth from initialized sample, MiB | 685.11 | 633.58 | 61.02 |
| Final RSS MiB | 1,604.88 | 1,538.96 | 636.36 |
| Native event versions retained | 70,169 | 70,169 | 0 |
| BaseObject registry entries | 11,059 | 4,203 | 4,203 |
| Dice / DiceRoll index entries | 623 / 623 | 0 / 593 | 0 / 0 |
| Public frames | 767 | 767 | 767 |

All **767 public frames remain byte-for-byte identical to baseline**; all **917
operation kinds and event counts match**. Every acknowledged census has zero
native events. Total native source production is unchanged; retirement removes
ownership rather than suppressing gameplay. The game still adds legitimate live
conditions and observation knowledge. Its 61.02 MiB increase is not used as the
fixed-world acceptance metric.

This cohort loaded source before the final expired-modifier repair described
below. It qualifies mixed-game parity and the archive/retirement reduction; the
following 50-round run qualifies final transient ownership. Frozen cohort
figures have not been retroactively altered.

## Sustained fixed-world acceptance — 2026-10-26

```bash
UV_PROJECT_ENVIRONMENT=/home/tommaso/.cache/dnd-engine/venv \
uv run --no-sync python -m devtools.performance.retirement_soak \
--output .runtime/retirement-soak-fixed-2026-10-26 --warmup 5 --rounds 50
```

The harness uses the existing Gallery driver, real worker Advance/EndTurn and
native Move/Dodge actions, Fog Cloud/concentration creation and removal, Blinded
expiry, light-source replacement, public folds and disk archive acknowledgement.
Two fixed human-controlled premades repeat the same finite world cycle. Tracing
begins after startup. Measurements use ordinary worker collection points, with
no extra forced collection, process restart or archive truncation.

The first run (`.runtime/retirement-soak-2026-10-26`) passed the numeric budget at
0.013887 MiB/round but **failed structural acceptance**. At matching world phases
(rounds 7→55), BaseObject entries grew 235→635: 224 AdvantageModifier, 112
NumericalModifier and 64 AutoHitModifier entries remained after their conditions
or turn costs ended. These 400 entries are abandoned owners; the larger raw
round-6-to-55 delta also includes a different set of currently live conditions.
The exact sources were Dodge, Blinded and completed action-economy cost rows.
Their existing teardown now unregisters each actually removed owned modifier.
Persistent and vetoed-removal modifiers retain their lifetime. No generic
registry cleanup or wider modifier redesign was added.

The corrected run passed both acceptance gates:

- **Traced slope: 0.004165 MiB/round**, against the previously recorded 1 MiB/round
  ceiling. Final traced growth footprint: 1.42 MiB with retirement, versus
  45.36 MiB in the retained-history control. These figures exclude startup.
- **Every measured round matches its first equivalent world phase** (round
  modulo six) for registry types, queue indexes, projection occurrence maps,
  capture work, lights and live world counts. No structural differences remain.
- At matching rounds 7 and 55: BaseObject **187→187**, ModifiableValue **237→237**,
  Dice/DiceRoll zero. All native event indexes, capture roots/trees/pending work
  and native combat log are empty at acknowledged boundaries. Three current
  condition applications account for the retained occurrence keys.
- Light state remains three owned sources/revisions and three bounded removal
  facts still needed by current observations. Final RSS is 267.43 MiB and flat
  in the measured retirement interval.
- Every native action outcome, current actor value and source-event count
  matches the control. The final complete archive has **8,410 source rows and
  517 batches**, with 22,084,737 objective bytes. Disk growth is intentional.

`run.json`, `summary.json` and the two `rounds.jsonl` streams record the exact
conditions and evidence. The control uses fresh UUIDs and a legacy public spool;
it does not serialize the objective archive. This comparison proves native
outcome parity and memory release, not public-byte parity or isolated retirement
latency. Instrumented mean round time was 615 ms with archive+retirement versus
408 ms in the public-only retained control; the asymmetry prevents attributing
that difference to retirement. The separate seeded Gallery comparison above
provides exact public-byte parity.

The reference clients retain learned spatial content descriptors to play older
original recordings, which may omit a descriptor on later re-entry. The final
cold seat folds contain 54 and 37 such descriptors. These compatibility caches
are not native event ownership and are included in the small measured growth;
this work does not claim that every client content dictionary is bounded.
Backend occurrence/effect-instance maps follow current or remembered owners.

## Disk-only replay, AI startup and reconnect

Fresh-process AI startup consumed all 8,410 archived rows through the existing
knowledge reducer: caster 2.095 s, fighter 2.049 s and their union 2.058 s. Each
finished at the full source cursor with zero open events, two known actors and
225 known cells. Native event and BaseObject registries stayed empty. The OS
file cache was not flushed. These are one-time full-prefix costs; ordinary AI
updates remain incremental. Evidence: `cold-bootstrap.json` in the fixed-soak
directory. Separate archive-bootstrap tests compare actual knowledge values.

Fresh-process original-seat playback folded all 516 caster and 335 fighter
records after native teardown (`cold-original-views.json`). These measurements
precede cleanup; the rejected client work is documented in the post-mortem.

The reconnect tests cover retained and fresh attachments, old/middle/final
cursors, interrupted records, a committed command with a lost reply, concurrent
appends and input admission after catch-up. Disk commitment controls native
retirement; client acknowledgement controls input admission. A disconnected
seat creates neither a native-history pin nor a per-client RAM backlog. Complete
archives remain available after delivery expiry. Failed writes stop further
mutation and leave the last committed prefix readable.
