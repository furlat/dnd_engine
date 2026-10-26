# Memory and game-log backend handoff

Date: 2026-10-26. Governed by [the revised plan](plans/MEMORY_AND_GAME_LOG_PLAN_2026-10-26.md).
Candidate 5 is `ab0dae9c1a3f7bc333b4d46efa35029d3718e623`, frozen at
`.runtime/memory-game-log/candidate-5`. It includes the remaining inline-modifier
and spell-slot-debit ownership fixes plus the reviewed timing-harness correction.
Candidate 4 is `ce0e4f000b88c4f36338b69bcf41c29b2666fe3e`, frozen at
`.runtime/memory-game-log/candidate-4`, with the temporary-modifier ownership
correction described below. Candidate 3,
`f20a2382c4a3d81d46676d670dfd86ecc8b6c4d3`, adds the orphan discovery cleanup and
census to candidate 2, `86f4639c303f7d07ed3a9d510c6f2fc89eae656f`. Their source
copies remain under `candidate-3` and `candidate-2`; each snapshot has its own
`.source-revision` marker.
The trusted base remains `f065ed5b03105bf08ed5873d5053bf1914c02724`.
C10 (`2e388add483c7aa5d2d7c1230a960fd797cde3c2`) reuses settled contact
before-values; C11 (`fd9d0fd72eb68b3c03728f1fec4155a88ddcea0f`) selects
after-values in one pass. C12 (`a647b04dde`) skips recomposition of unchanged contacts in initial
observer refreshes. C13 narrows repeated light-source merging while preserving
the existing reset behavior.
C9 is `a7ff476beb74020de9dc86c8bcc4af855af913fe`, following C8
`4e445288e3917878281b65d13c15f65d8c110ec8`, C7
`afa3bc90b3412ac2629e92ab42fea97dd8420a97` and C6
`2edb6f5e3843ea7322f0138b2c3b51a67d1badd4` under `candidate-6`. C5 remains
the completed functional checkpoint; its full suite, memory and parity evidence
does not qualify the later cost changes. C9 closes the Fireball request-time gap
in the measured lane, while startup and whole-fixture CPU remain slower than
the trusted base. Initial projection construction is the next profiling target.

## Qualification status

| Gate | Candidate 2 | Candidate 3 | Candidate 4 | Candidate 5 |
| --- | --- | --- | --- | --- |
| Fixed-world memory | **Pass**, expanded seat-state census | **Pass**, also includes discovery owners | **Pass**, same expanded census | **Pass**, same expanded census |
| Full timing matrix | Not qualified | Held; no C3 timing started | Held; no C4 timing started | **Stopped by human**; 83/186 metrics failed in the first two completed groups |
| Full default suite | **Pass**, 7,705 passed / 21 expected failures | **Pass**, 7,705 passed / 21 expected failures | **Pass**, 7,715 passed / 21 expected failures | **Pass**, 7,721 passed / 21 expected failures |
| Named gameplay/replay parity | **Pass**, named scenarios + 12 log replays + Gallery 24 turns | Orphan change: **pass**, 8 boundaries + both log replays | **Pass**, six pairs + 12 log replays + Gallery 24 turns | **Pass**, six pairs + 12 log replays + Gallery 24 turns |
| Standalone Gallery memory census | Not qualified separately | **Failed owner audit**: temporary advantage results accumulate | **Failed owner audit**: 26 inline results/debits remain | **Pass** for the 24-turn fixture and sampled owners |

Focused evidence retained in candidate 2: 34 spatial lifetime/replay tests and
43 async delivery/reconnect/archive/reuse tests passed, with independent reviews
clear. Candidate 3's orphan cleanup has 19 focused passing tests and both
independent reviews clear; its repeated native scenario exercises two decisions
and departures while preserving the live player seat's generation. Its full
default-suite result is recorded under `default-suite-candidate-3` (954.97 seconds).

This is an implementation checkpoint, not acceptance of the remaining stages.
Candidate 1's apparent memory pass is superseded because its census omitted
player-state caches. Its first non-Gallery timing run failed 166 of 306 measured
metrics; those results remain recorded and are not waived by the changes here.

## Active cost iteration and stopped timing run

**Gallery cost limitation:** the first `logging_cost.py` bypassed
`worker.run_process` and called `gallery_crowd.run` directly. The real Gallery
CLI enters through the worker, which collects/freezes the import graph and
disables automatic GC. The earlier C6/C7/C8 whole-fixture Gallery runs use a
different collection policy and are diagnostic, not production-qualified.
The raw results below remain unchanged. The trap fixture, isolated serializer
call counts, log equality and replay correctness are separate evidence. The
corrected tool includes the real bootstrap inside its whole-fixture clock.
Its completed C8 comparison below still fails the trusted-base cost gate.
The broad matrix remains stopped.

The human stopped the broad C5 run after the six-faction/400-trap first refresh
took 1,030 ms against 234 ms at the trusted base. Its completed hidden-knowledge
and hidden-object groups failed 43/86 and 40/100 metrics respectively. All twelve
jobs completed functionally; that does not make their timings pass. The partial
artifacts remain under `.runtime/memory-game-log/qualification-other-5`. The
launcher and active child were stopped before any Gallery timing job began.
Unfinished groups supply no qualification, and no regression has been waived.

The approved work now follows profile → targeted change → exact-workload
measurement → log/replay correctness. The isolated trap diagnosis found startup
JSON serialization contending with the first refresh: about 644 ms serialization
versus 18 ms compression for roughly 6,440 versions / 13 MB JSON. Waiting for
that writer was diagnostic only; its excluded wait is not a speed improvement.
Evidence is under `trap-refresh-diagnosis`.

Three interleaved prototype pairs replaced deep-copy handoff with synchronous
encoding and a bounded byte queue. Trap refresh medians fell 1,058→251 ms;
whole setup/play/drain CPU fell 4,106→2,932 ms and wall time 3,974→3,000 ms.
Gallery Fireball fell 736→348 ms and whole-run CPU 5,718→5,059 ms, while Gallery
startup rose 3,113→3,619 ms. That startup cost is included in the whole-run
comparison. These are prototype observations, not production qualification or
an accepted comparison against the trusted base.

C6 implements synchronous encoding before native execution or retirement
resumes; the writer retains bytes and scalar metadata and performs compression
and I/O. Both source reviews are clear. The focused codec/writer/replay/transport/
archive run passed 26 tests in 95.45 seconds, covering snapshot isolation,
queue overflow, encoding failure and replay after native registry reset.
C6 has no completed broad source qualification.

The source comparison in `byte-handoff-cost-2/status.json` has now
completed all twelve jobs with exit 0: three interleaved C5/C6 pairs for traps
and three for Gallery Fireball. All twelve result files report complete logs,
no writer failure and no lost batch. `devtools/performance/logging_cost.py`
records whole-fixture wall, main-thread CPU and process CPU, including setup,
play and writer drain; imports are excluded. Its `comparison.json` records the
following raw medians in milliseconds; Gallery rows are diagnostic under the
bootstrap limitation above:

| Measured cost | C5 | C6 |
| --- | ---: | ---: |
| Traps first refresh | 1,011.44 | 254.69 |
| Traps first refresh including logging handoff | 1,018.87 | 258.17 |
| Traps logging setup | 660.96 | 298.98 |
| Traps whole-fixture process CPU / main-thread CPU | 4,969.32 / 4,275.19 | 3,705.37 / 3,673.95 |
| Traps whole-fixture wall time | 4,930.07 | 3,796.14 |
| Gallery Fireball operation | 601.76 | 304.14 |
| Gallery Fireball logging portion | 59.25 | 139.89 |
| Gallery startup | 2,674.33 | 3,199.41 |
| Gallery whole-fixture process CPU / main-thread CPU | 4,965.32 / 3,945.35 | 4,456.09 / 4,404.59 |
| Gallery whole-fixture wall time | 4,969.12 | 4,548.11 |

The trap comparison establishes improvement against C5 for that fixture.
Gallery's higher startup, main-thread CPU and synchronous logging cost remain
visible, but its bootstrap mismatch prevents a production-performance claim.
Neither comparison establishes no regression against the trusted base. Subsequent
profiling found the duplicate event serialization addressed by C7 below. The earlier
`byte-handoff-cost-1` launch exited 2 before the tool export was ready and supplies
no valid measurement.

The broad matrix remains stopped while measured cost fixes are assessed. The
Gallery EndTurn/EndRound tooling correction must also complete its real paired
functional probes before those timing lanes run: the measured block must include
every automatic Advance through the next external input. Source review and
lightweight aggregation checks alone do not qualify that unrun gate.

### C7 concrete serializer and C8 fragments

The union adapter encoded each of Fireball's 571 event versions twice. Selecting
the already-known record's concrete serializer makes 571 calls with identical
JSON values. C7 passes 16 focused codec, coverage, replay and archive tests.
Three fresh C6/C7 Fireball pairs finish successfully with complete logs in
`concrete-codec-cost`. Their medians fall from 118.77→67.55 ms for logging,
253.55→200.52 ms for the full operation, 3,800.76→3,523.25 ms for whole-fixture
process CPU, and 2,706.46→2,243.80 ms for startup. Whole-fixture main-thread CPU
falls 3,752.69→3,468.76 ms and wall time 3,891.07→3,618.45 ms; setup and writer
drain remain included. `comparison.json` was corrected for a scalar-filter bug
using the retained raw measurements, without rerunning them. The GC-bootstrap
limitation makes these diagnostic C6/C7 comparisons, not production-performance
acceptance or broad C7 qualification.

C8 implements identity-only reuse of already encoded private-grant
and combat-log fragments within one synchronous batch. Every occurrence remains
in the unchanged JSON format; no value-key construction or cross-batch cache is
introduced. Its 22 focused encoding/writer/replay/archive checks and final ten
encoding contracts pass, including malformed-input behavior and cycle-error
normalization. A real Gallery run preserves all JSON values and decoded records
across header, three batches and ending. Those correctness results remain valid.
The initial `fragment-codec-cost` comparison is diagnostic for Gallery and shows
no whole-CPU win: its median rises about 2.4% despite reduced operation/logging
cost. The corrected comparison is recorded below.

### Corrected C8 cost and flat-assembly iteration

`worker-entry-base-check` completes three fresh trusted-base/C8 Fireball pairs
through the actual worker entry. Median operation time is 163.51→178.36 ms,
startup 1,389.56→1,630.20 ms and whole-fixture process CPU
2,406.83→2,751.82 ms. These increases exceed their observed within-source
spreads: the timing gate still fails and the CPU gap is not waived. All six jobs
complete functionally; that does not establish performance acceptance.

GC callbacks confirm that the earlier direct-entry startup diagnostic incurred
a 263.82 ms generation-2 collection of zero objects. No reducer change is based
on that harness artifact. Iteration 4 instead simplifies batch assembly in
`game_log.py`, removing three intermediate helpers. Under the actual worker
bootstrap, its prototype preserves exact bytes for all three real batches;
five encoding-only pairs reduce CPU for the startup batch 54.59→44.72 ms and
for the Fireball batch 29.14→22.30 ms. This is codec evidence, not whole-fixture
qualification. The implementation passes 26 focused encoding/writer/replay/archive
tests in 36.55 seconds; independent production-diff review is clear.

### C9 measured result and remaining startup cost

`flat-codec-worker-cost` completes nine fresh jobs through the real worker:
three interleaved samples each of base, C8 and C9. Fireball operation medians are
161.210 / 168.014 / 161.127 ms, closing C9's request-time gap in this lane.
Whole-fixture process CPU remains 2,245.367 / 2,563.372 / 2,556.348 ms and startup
1,257.755 / 1,557.052 / 1,519.434 ms. These remaining regressions exceed the
observed noise spread and are not waived; this is not whole-plan acceptance.

A separate single startup attribution pair uses the actual worker/GC policy.
`begin_projections` takes 43.47→310.52 ms CPU, within `initialize_audiences`
59.25→369.13 ms. Initial AI reduction costs 20.50 ms, startup log preparation
13.12 ms and submission 71.09 ms. These nested diagnostic timings must not be
summed as independent samples. Native session creation is lower in that one
pair, with no speed-gate claim. Initial projection construction is now the
profiling target; no client/schema change or gameplay shortcut is part of it.
Evidence is in `fireball-cost-diagnosis/startup-components-*.json`.

### C10 contact reuse and the next selector change

The complete `contact-before-worker-cost-2` nine-job comparison measures
base/C9/C10 Fireball at 161.84/169.84/168.88 ms (within base's 17.10 ms spread),
startup at 1,353.55/1,647.76/1,634.87 ms and whole-fixture process CPU at
2,490.87/2,747.83/2,789.66 ms. It demonstrates no material startup or whole-CPU
win from C10; the roughly 12% CPU gap is still open. An earlier incomplete
attempt is retained separately and provides no acceptance.

A same-input diagnostic verifies every old/new output and measures initial
before-contact capture at 74.72→7.45 ms CPU across 12,477 calls. The after-contact
selector still costs 75.42 ms across 12,844 calls; a one-pass prototype takes
57.69 ms with identical results. These injected, old-first clocks explain local
work and do not override the whole-fixture result.

The next isolated change implements that selector without new state or changed
contact rules. Both reviews are clear. Eight explicit sight-priority/UUID-tie/
observation-order cases for entities and objects pass against C9 first; all 55
selected composition, audience, summon, optical, retirement and replay tests
pass on the change. A real Gallery differential against C9's original selector
and settlement function matches all 66 complete settlement states and changes,
with a complete game log. The fresh C11 comparison is now complete.

`contact-selector-worker-cost-2` measures base/C9/C11 at
160.37/162.26/164.22 ms for Fireball, within base's 24.39 ms spread. Startup is
1,326.86/1,647.72/1,555.04 ms; process CPU is 2,345.23/2,770.36/2,717.28 ms.
The startup median falls 92.68 ms from C9, but the gap from base remains. CPU
spreads are 259.27/260.00/193.01 ms, so the smaller C9→C11 CPU difference is
not a robust whole-fixture win. An unprofiled C11 attribution run measures
initial projection at 234.22 ms CPU versus C9's earlier 310.52 ms; this nested,
single-run diagnostic is not a separate speed gate.

### C12 unchanged initial contacts

The actual-input census finds 6,840 of 9,490 initial object-contact names and
870 of 1,530 entity-contact names repeating the same member's previous value.
C12 skips those whole-holder recompositions only during initial resets when
both the member and the prior composed view exist. It still folds every event,
cell, light, effect and capability update; ordinary deltas are unchanged.

Both source reviews are clear. Four explicit reset/handover/preloaded-view
cases also pass on C9; 59 selected composition, audience, summon, optical,
retirement and replay tests pass on C12 in 15.58 seconds. The production Gallery
differential matches all 66 full composed changes and states against C9, and
the log completes. The prototype's old-first CPU sum of 206.68→105.01 ms is
attribution evidence only. The completed nine-job base/C11/C12 comparison in
`unchanged-contact-worker-cost` measures Fireball at 165.42/157.54/157.90 ms,
startup at 1,304.76/1,496.39/1,423.75 ms and process CPU at
2,376.71/2,573.95/2,519.57 ms. C12 saves 72.64 ms startup versus C11. The remaining
base gaps, 118.99 ms startup and 142.86 ms process CPU (about 6%), exceed their
observed spreads and remain failed/unwaived.

### C13 initial light invalidation

Initial observer resets also caused all known light identities to run through
the full member merger. C13 retains the exact old global coverage and ordinary
event/departure names, but skips merging sources unaffected by resetting members.
The first view still uses the full sweep. A preliminary prototype changed a
removal-only edge and was rejected; the adopted intersection preserves it.

Five explicit source-removal, revision-fallback, repeated-reset, removal-only and
preloaded-first-view cases pass unchanged C12 first. The candidate passes 64
selected tests in 16.68 seconds, both final reviews, and a production Gallery
differential of all 66 full states/changes against C9, with a complete objective
log. The narrowed prototype's 102.38→87.22 ms settlement CPU sum is attribution
only. Direct-base trap and Fireball measurements follow this checkpoint.

## Candidate 5 memory evidence

Evidence: `.runtime/memory-game-log/soak-qualification-5/` contains `run.json`,
`rounds.jsonl`, `summary.json`, `logging.json` and `evidence-check.json`. Console
output is the adjacent `soak-qualification-5.log`.

| Observation | Result |
| --- | --- |
| Rounds / matching-phase comparisons | 5 warm-up + 50 measured / 44 |
| World and counted owners | Stable, including discovery owners |
| Traced slope / budget | 0.0019535310614724405 MiB/round / 1 MiB/round |
| First/last measured traced bytes | 1,291,274 / 1,391,849 |
| Measured RSS range | 281,239,552–281,501,696 bytes |
| Retired-index entries / pending lineages | 0 / 0 |
| Objective-log / spool / discovery failures | None |
| Discovery generation entries / current-menu owners | 0 / 0; empty counter dictionary 64 shallow bytes |
| Sampled description counts | Caster 0; fighter 0–1 |
| Final delivery records | Caster 516; fighter 335; assigned equals committed |
| Objective log | 2,731,701 bytes; 518 physical records; complete end at cursor 8,412 |
| Gate result | `memory_gate_passed=true` |

Raw-row recomputation matches the recorded slope. An independent reviewer also
checked all 44 phases and the physical framing. The log has the exact full C5
revision in `code_commit`, a complete ending and no lost batch. The objective
writer drains before each sample. This is direct-worker
and synchronous real-spool evidence, with no Host archive task, asynchronous host
load, dynamic orphan seats or qualified latency measurement. The separate C5
Gallery census below supplies the different, changing-world ownership evidence.

Exact command:

```bash
cd /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/candidate-5
DND_BUILD_REVISION=$(cat .source-revision) \
DND_GAME_LOG_DIRECTORY=/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-5/logs \
PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 \
/home/tommaso/.cache/dnd-engine/venv/bin/python -u -m devtools.performance.memory_soak \
  --output /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-5 \
  --warmup 5 --rounds 50
```

### Candidate 5 standalone Gallery ownership

The ordinary Gallery fixture completed all 24 requested human turns with AI on
and faction seats. Raw results and the comparative record are under
`.runtime/memory-game-log/diagnostics-qualification-5/`. The seven sampled
boundaries—startup, five round boundaries and final—have zero registered modifier
UUIDs absent from live value rows and zero registered handler UUIDs absent from
the active queue index. This checks exact identities rather than matching names;
the raw `gallery-memory-qualification-5.memory.owner-names.jsonl` rows were also
checked directly.

| Observation | C5 Gallery result |
| --- | --- |
| Traced live bytes | 188,128,096 → 183,279,961 (−4.62 MiB) |
| RSS | 537.77 → 703.47 MiB; sampled peak 705.42 MiB |
| Final retained events / encounter log entries | 0 / 0 |
| Stale indexes / unfinished lineages / inactive discovery | 0 / 0 / 0 |
| Unmatched modifier / handler UUIDs across all seven samples | 0 / 0 |
| Maximum sampled queued / in-flight objective batches | 2 / 1 |
| Objective log | Complete, 975 batches / 977 physical records, 38,521,467 bytes |

The 76 additional `ModifiableValue` entries after setup (5,939→6,015) have a
concrete live owner: two Ice Storm terrain writes acquire walking-cost values on
43 and 33 previously scalar tiles. `tile-value-owner-evidence.json` records the
committed writes at indexes 54,889 and 67,218. `Tile.edit_movement_cost` retains
each tile's editable value until tile disposal so existing condition references
remain valid. This is bounded by touched tiles in the fixed map; those owners
are not silently discarded to force a flat count.

This is a changing-world diagnostic under tracemalloc, with no writer drain at
census, and is not timing evidence or a replacement for the fixed-world soak.
The RSS increase is retained explicitly; the falling traced total alone is not
the ownership proof. Seven boundary samples cannot prove every possible
gameplay lifetime. The physical disk measurement in
`.runtime/memory-game-log/disk-per-turn-candidate-5.json` counts 174 distinct
completed native turn starts and 1,458,763 bytes for the header/startup. Including
that startup cost, the objective file averages 221,387.74 bytes per native turn
or 1,605,061.125 bytes (1.53 MiB) per requested human turn. External player spools
and filesystem allocation are excluded; this is not a marginal per-turn or
latency estimate. C5's default suite and parity completed; the broad timing run
was subsequently stopped for the cost iteration above.

C5's default suite passed 7,721 tests with 21 expected failures and one existing
fixture warning in 1,124.06 seconds (`default-suite-candidate-5/pytest.log`). All
22 parity jobs completed successfully. Its Gallery24 retirement-off/on pair has
identical events/logs and byte-identical published updates, with 1,119 report
rows per run. Both objective logs are complete with 970 batches each and sizes
42,603,857 / 42,593,366 bytes; these parity runs are separate from the standalone
ownership diagnostic above. Evidence is under `parity-qualification-5`.

## Candidate 4 memory evidence

Evidence: `.runtime/memory-game-log/soak-qualification-4/` contains `run.json`,
`rounds.jsonl`, `summary.json`, `logging.json` and `evidence-check.json`. Console
output is the adjacent `soak-qualification-4.log`.

| Observation | Result |
| --- | --- |
| Rounds / matching-phase comparisons | 5 warm-up + 50 measured / 44 |
| World and counted owners | Stable, including discovery owners |
| Traced slope / budget | 0.0019334421237977614 MiB/round / 1 MiB/round |
| First/last measured traced bytes | 1,290,441 / 1,391,005 |
| Measured RSS range | 281,931,776–282,193,920 bytes |
| Retired-index entries / pending lineages | 0 / 0 |
| Objective-log / spool / discovery failures | None |
| Discovery generation entries / current-menu owners | 0 / 0; empty counter dictionary 64 shallow bytes |
| Sampled description counts | Caster 0; fighter 0–1 |
| Final delivery records | Caster 516; fighter 335; assigned equals committed |
| Objective log | 2,730,087 bytes; 518 physical records; complete end at cursor 8,412 |
| Gate result | `memory_gate_passed=true` |

The raw-row slope was recomputed independently of the summary. An independent
reviewer also verified all 44 phases and the physical log. Physical framing
inspection confirms the exact full C4 `code_commit` header, complete final record,
and no lost batch. The scope remains a drained objective writer, direct worker
and synchronous real delivery spool; no Host archive task or asynchronous host
load is present, and instrumented round time is not latency evidence. The fixture
creates no dynamic orphan seats. This pass does not replace the separate Gallery
owner census needed to validate the temporary-modifier correction.

Exact command:

```bash
cd /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/candidate-4
DND_BUILD_REVISION=$(cat .source-revision) \
DND_GAME_LOG_DIRECTORY=/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-4/logs \
PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 \
/home/tommaso/.cache/dnd-engine/venv/bin/python -u -m devtools.performance.memory_soak \
  --output /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-4 \
  --warmup 5 --rounds 50
```

The separate C4 Gallery24 run completed all requested turns and reduced traced
memory from 188,870,017 to 180,198,681 bytes. Its history and encounter log buffers
ended empty, and its 1,066-batch, 41,200,802-byte objective log is complete. The
owner audit nevertheless failed: 26 registered results had no remaining value-row
owner—Long Range 14, Threatened 4, Shield 6, and restored-slot `cost` 2. These
remain failure evidence under `diagnostics-qualification-4/`, including
`gallery-memory-comparison.json` and the per-name census. C5 contains the reviewed
producer and exact-debit cleanup fixes; it does not retroactively qualify C4.
C4's six named retirement pairs and twelve log replays with empty native
registries pass. Its Gallery24 retirement-off/on comparison also passes with
identical events/logs and byte-identical published updates
(`parity-qualification-4/gallery-long24-compare.stdout`). The full default suite
passed 7,715 tests with 21 expected failures and the existing fixture warning;
raw output and JUnit evidence are under `default-suite-candidate-4`.

## Candidate 3 memory evidence

Evidence: `.runtime/memory-game-log/soak-qualification-3/` contains `run.json`,
`rounds.jsonl`, `summary.json`, `logging.json` and `evidence-check.json`. Console
output is the adjacent `soak-qualification-3.log`.

| Observation | Result |
| --- | --- |
| Rounds / matching-phase comparisons | 5 warm-up + 50 measured / 44 |
| World and counted owners | Stable, including discovery owners |
| Traced slope / budget | 0.001953643624808322 MiB/round / 1 MiB/round |
| First/last measured traced bytes | 1,291,260 / 1,403,962 |
| Measured RSS range | 282,402,816–282,927,104 bytes |
| Retired-index entries / pending lineages | 0 / 0 |
| Objective-log / spool / discovery failures | None |
| Discovery generation entries / current-menu owners | 0 / 0; empty counter dictionary 64 shallow bytes |
| Sampled description counts | Caster 0; fighter 0–1 |
| Final delivery records | Caster 516; fighter 335; assigned equals committed |
| Objective log | 2,732,660 bytes; 518 physical records; complete end at cursor 8,412 |
| Gate result | `memory_gate_passed=true` |

Physical header inspection confirms `code_commit` equals the full candidate-3
revision above. The end record is complete with no lost batch. This run uses the
same drained objective-writer, synchronous-spool fixed-world scope as candidate
2 below. It does not qualify host backlog or latency, and creates no dynamic
orphan seats. The two-cycle regression is the separate evidence for orphan
discovery retirement. No remembered-actor forgetting rule is implied.

Exact command:

```bash
cd /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/candidate-3
DND_BUILD_REVISION=f20a2382c4a3d81d46676d670dfd86ecc8b6c4d3 \
DND_GAME_LOG_DIRECTORY=/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-3/logs \
PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 \
/home/tommaso/.cache/dnd-engine/venv/bin/python -u -m devtools.performance.memory_soak \
  --output /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-3 \
  --warmup 5 --rounds 50
```

### Gallery finding and the next ownership correction

The standalone C3 Gallery census is separate from the fixed-world pass above.
Traced memory decreased from 188,064,354 to 181,616,657 bytes, but registered
`AdvantageModifier` instances increased from 29 to 1,660. Its raw census and
comparison are retained under `.runtime/memory-game-log/diagnostics-qualification-3/`.
The aggregate improvement does not qualify that leaking owner.

The audited cause is fresh modifier results returned by contextual suppliers
with registration enabled. Candidate 4 changes 25 explicit producers
across conditions, creature transforms, monster traits, origin saves and spells
to leave these results unregistered. Their installed `Contextual*` modifiers
keep their existing ownership. No evaluator default or registry scan changes.

The same audit also found three concrete teardown omissions: Laughter's
temporary damage-save advantage, Bestow Curse's turn constraint, and the
entity-owned transforms discarded on recovery from dying. Their existing
cleanup now unregisters the exact owned IDs. Gallery's two retained contextual
critical modifiers belong to two still-dying creatures; those are valid owners,
not evidence of the separate recovery defect.

Six real repeated-read scenarios failed before the producer correction and pass
after it: ordinary fear, Weird, residue fear, charm, invisibility and underwater
combat. The tests preserve rule outcomes, including visibility changes and
residue departure, while checking that installed owners survive and discarded
results do not accumulate. The expanded behavior run passed 404 tests in 31.36
seconds, including ownership, life-state, conditions, residue fear, spell,
monster-trait and origin-save cases. Output is retained as
`.runtime/memory-game-log/contextual-ownership-focused.log`; the six original
failures are in `contextual-owner-before.log`. Both independent source/test
reviews are clear. C4 still requires a frozen-source Gallery census and the
remaining qualification gates; these fixes do not retroactively qualify C3.

## Candidate 2 memory evidence

Raw evidence: `.runtime/memory-game-log/soak-qualification-2/{run.json,rounds.jsonl,summary.json,logging.json}`.
Console output: `.runtime/memory-game-log/soak-qualification-2.log`.

| Observation | Result |
| --- | --- |
| Rounds | 5 warm-up + 50 measured |
| Matching-phase comparisons | 44; world and all counted owners stable |
| Traced slope | 0.0019698262300525677 MiB/round, about 2.02 KiB/round |
| Allowed slope | 1 MiB/round |
| First/last measured traced bytes | 1,303,851 / 1,405,924 |
| Measured RSS | 287,358,976 bytes throughout |
| Retired-index entries / pending lineages | 0 / 0 |
| Sampled description counts | Caster 0; fighter 0–1, matching projection keys |
| Final delivery records | Caster 516; fighter 335; assigned equals committed |
| Delivery metadata | 192 shallow bytes per audience; pending records/bytes and writer backlog zero |
| Objective log | Complete end, no lost batch or failure; 2,731,322 bytes |
| Gate result | `memory_gate_passed=true` |

The native seed is 7, Python hash seed 0, and identities are fresh UUIDs. Python
3.13.12 ran from `/home/tommaso/.cache/dnd-engine/venv/bin/python`. The snapshot
is not a Git checkout, so `run.json` correctly leaves its automatic revision
field null; the source marker above supplies its provenance.
The objective file's header likewise contains `code_commit="unknown"`: this run
did not set `DND_BUILD_REVISION`. Its pinned source is established by the frozen
directory and marker, not by the log header. Independent framing inspection found
518 physical records ending with `complete=true`, no lost batch, and cursor 8,412.

This lane runs the worker, reference seats and a real synchronous delivery spool.
It drains the objective writer before each census and includes that wait in its
instrumented duration. It does not qualify latency, async host backlog under
load, or the host's final archive task. Owner counts are shallow and overlapping;
they are not summed into retained bytes. Both independent reviewers checked the
implementation; a separate artifact check recomputed the slope and matching-phase
client/projection/writer counts from all 55 rows.

Exact run command, from the frozen source (use a fresh output directory to repeat):

```bash
cd /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/candidate-2
DND_GAME_LOG_DIRECTORY=/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-2/logs \
PYTHONHASHSEED=0 \
/home/tommaso/.cache/dnd-engine/venv/bin/python -u -m devtools.performance.memory_soak \
  --output /mnt/c/Users/tommaso/Documents/Dev/dnd_engine/.runtime/memory-game-log/soak-qualification-2 \
  --warmup 5 --rounds 50
```

For a repeat run, additionally set
`DND_BUILD_REVISION=86f4639c303f7d07ed3a9d510c6f2fc89eae656f` so the saved log
identifies the frozen source. That variable was not present in the original
command above.

## Follow-up: departed orphan discovery

Final integration review found a separate candidate-2 lifetime omission:
`DiscoveryCache.seat_generations` retained an entry after an orphan AI decided
and departed. Its latest cached menu could also remain until another discovery.
The fixed-world run above creates no orphan seats, so its pass does not qualify
this dynamic owner.

The follow-up removes the departed seat's counter and clears the latest menu
only when that seat owns it. Another live seat's counter remains unchanged.
The existing native scenario now exercises two orphan decisions/departures,
using the caster's sixth- and seventh-level slots without restoring resources.
It failed on the retained key before the fix; the related suite then passed
19 tests. The census now counts discovery owners and rejects inactive-seat
generation or current-menu entries. Candidate 3 passes the expanded fixed-world
soak; its other qualification gates remain separate in the status table.

`.runtime/memory-game-log/orphan-discovery-owners.json` records both departures:
native controllers stay 2, native actors/combatants 3, orphan controllers 0,
audience runtimes 2, and discovery generations 1 (the live player seat). All
current-menu/Preview owners return to zero. Shared current actor/sheet counts
stay 3 and neither departed actor remains in the native or shared actor map.

Existing remembered-actor data is preserved: party actors/birth keys and shared
names rise 4→5, item records 8→10, visual loadouts 4→5, and player spatial commit
cursors 2→3 across the two distinct summoned creatures. Departed player actors
have `present=false`, no last position and no controlled inventory. This follows
the existing terminal-departure fold (`reduction.py`) and retained birth/name
lookup used by seat logs (`application.py`); it is not a constant-memory claim
for an unlimited stream of newly observed creatures. No additional forgetting
rule was introduced.

## Runtime behavior and saved games

- Logging is always on. `DND_GAME_LOG_DIRECTORY` overrides the default repository
  `.runtime/game-logs` directory. Each game epoch owns `objective.dndlog` there.
- Completed logs remain until manually deleted. At game end, external-seat
  committed spool prefixes are copied off-thread into the epoch's `players/`
  folder. Its manifest records copied, committed and assigned counts; a failed
  pending write cannot produce a complete archive claim. AI frames are regenerated
  from the objective record rather than stored as player spools.
- Reconnect retains its original spool for 24 hours. Permanent archive copies
  remain after those originals expire.
- Objective-log queue/disk failure marks the log incomplete while play continues.
  Delivery-spool write failure fails the hosted game. Archive-copy failure leaves
  the archive incomplete and does not stop play.
- Approved plan decision 11 releases spatial descriptions when a seat neither
  perceives nor remembers the effect. Every later entry carries its existing
  description again. Hidden expiry alone does not erase remembered state. The
  reducer and projection use the same existing sensory evidence.

The objective replay entry points are `dnd.player.game_replay.replay_game_log`
and `summarize_game_log`. There is no dedicated objective-log CLI. For example,
from the backend environment:

```python
from pathlib import Path
from dnd.player.game_replay import replay_game_log, summarize_game_log

path = Path(".runtime/game-logs/<game-epoch>/objective.dndlog")
for frame in replay_game_log(path):
    print(frame.batch, frame.source_cursor, tuple(frame.states))
print(summarize_game_log(path).model_dump_json())
```

Exhaust the iterator to validate the end record. Default replay rejects gaps,
uncoded events and incomplete endings. `allow_incomplete=True` is a diagnostic
prefix mode, not a completeness claim. The separate existing
`devtools/performance/spool_replay.py` CLI requires an oracle-run directory and
manifest; it is not a reader for arbitrary game archive folders.

## Compatibility and review

No SDK files or public protocol fields changed. Querying
`server.protocol.protocol_identity()` in the trusted base and frozen candidate 5
returns the same protocol version 1, player schema version 20, and schema digest
`16e3c2df35c1858432a21cff3475fb8ca18eab08ddd9976ff4501afd885f093a`.
The diff from the trusted base for `sdk/` and `server/protocol.py` is empty.
The earlier candidate-2 identity check remains historical corroboration.
Spatial re-entry may carry an existing content row again; no client edits are
part of this backend work.

The history-tail optimization retains absolute cursor values, rejects cursors
before the retained prefix, and returns an empty tail at or beyond the end. It
keeps the existing iteration-start upper bound and introduces no history copy.
Independent review found no contract change for serialized native operations;
the focused positive-history checks passed 9 tests before the candidate freeze.

The acceptance and spool timing tools gate complete external steps: Choices/Preview/
Command plus every automatic Advance until external input returns, and EndTurn
through that same boundary for spool exchanges. Acceptance requests 100 complete
steps and retains at least 100 raw exchanges. Ordered semantic signatures and
block counts must match across all samples; a mismatch fails the lane as
noncomparable. Per-request medians remain descriptive, so the extra deferred
turn-start request cannot dilute a claimed improvement. Spool startup advances
are also aggregated separately. Its `awaited_disk_ms` measures only disk work
awaited by an exchange; actual asynchronous batch work is retained separately,
including thread scheduling/write/flush. Failed timing summaries now return a
failure exit status and the serial launcher reports overall failure.

Both independent reviewers cleared this diagnostic-only correction. The two
common timing tools were mirrored into `trusted-base` with before-file backups
and a provenance record at
`.runtime/memory-game-log/harness-block-proof/baseline-harness-provenance.json`.
Baseline production, frozen candidates and the original failed C1 reports were
not changed. Spool actor labels preserve first-observation/repetition order,
not roster names; this is a workload-order check, while the separate parity
gate checks gameplay. Small real base/candidate functional probes verify this
accounting under concurrent load and supply no accepted latency measurements.
The final probes completed successfully: acceptance used 10 blocks and 33/35
base/candidate requests; the matching spool block included four/six automatic
advances, with eight/ten more during startup. All aggregates equal their raw
request rows. Acceptance's second episode had a different initial input actor,
which the summary correctly reported as noncomparable. This remains evidence
of the guard working, not acceptance of that workload. Exact counts and the
mismatch are in `harness-block-proof/functional-proof.json`.

Candidates 2, 4 and 5 have completed their default suites and named/Gallery parity.
Candidates 3, 4 and 5 pass their fixed-world soaks; C3 and C4's separate Gallery
owner audits failed for the recorded causes. C5 passes its standalone Gallery
owner proof. Its partial timing failure remains open. C6–C8 retain their focused
correctness evidence; their earlier whole-fixture Gallery timings are diagnostic
because they bypassed the real worker bootstrap. C9's corrected comparison
closes the Fireball request-time gap for this lane, with startup and whole-fixture
CPU still failing against base. Initial projection cost is under investigation.
No broad matrix is running, and C5's functional results are not transferred to
these later changes.
Trusted-base performance acceptance remains open.
Results stay tied to their actual source; failed or noncomparable gates remain
open until resolved or explicitly waived by the human.


### Latest direct-base cost evidence and next residuals

C13 is `ff90c6526763cf70d834d759f65c5e7a85dc07be`. All twelve fresh direct-base
jobs in `current-cost-base-check` complete successfully, three interleaved pairs
for each original failing fixture. Medians in milliseconds:

| Cost | Trusted base | C13 | Base / C13 spread |
| --- | ---: | ---: | ---: |
| Gallery Fireball operation | 157.97 | 155.31 | 3.85 / 6.37 |
| Gallery startup | 1,312.07 | 1,440.26 | 74.24 / 34.90 |
| Gallery whole-fixture process CPU | 2,348.33 | 2,526.05 | 85.66 / 49.02 |
| 400-trap first refresh, including candidate log handoff | 190.16 | 197.83 | 8.32 / 11.27 |
| 400-trap whole-fixture process CPU | 2,860.49 | 3,106.24 | 45.21 / 103.71 |

The two request-time gaps are within measured variation. Gallery startup and
both whole-fixture CPU gaps still exceed it; they are not waived. C13's native
trap refresh alone is 196.32 ms; the gate above includes the logging handoff.
Whole-fixture clocks include setup and drain. The earlier different absolute
base timings remain historical; only fresh pairs are compared here. The broad
matrix remains stopped, and C5 functional qualification is not transferred.

Review of the stopped C5 artifacts verifies that summon-control finished its
six base/candidate jobs before the stop, adding 32/88 failed metrics to the
historical first-two-group 83/186 snapshot. All 54 candidate objective files have
C5 headers and complete endings. The raw reports' `git_commit` inherited the
parent checkout and is not their snapshot provenance: source paths, the earlier
trusted-base provenance and C5 log headers establish it. This is additional
historical failure evidence, not current performance qualification.

A single fresh diagnostic pair in `residual-cost-c13` checks the largest other
historical failures before choosing further work:

- 200 concealed keys / one faction: first refresh 71.55 ms base versus 72.14 ms
  C13 including logging; both finish with 702 perceived objects. The old large
  stall is absent in this pair, with no new spread/acceptance claim.
- Hostile Fey complete turn: 90.75→107.86 ms, all three/four Advances included.
  Both have 42 sensory events; 219/229 versions reflect the deferred boundary.
- Multiple summons, repeated movement: 18.86→24.84 and 19.25→26.07 ms. Each has
  the same 61 versions, two movement steps, 18 sensory events, six updated
  observers and one public record. Both keep two summons, six native actors
  and four controlled/observing party members. Candidate logs are complete.

A nested CPU attribution pair (`summon-components-c13-*`) wraps only those
actual dispatches under the existing runner's collection policy. Across three
summon moves, capture takes 10.97→15.79 ms CPU; C13 log preparation/recording
and retirement takes another 6.48 ms, including 3.98 ms encoding/submission,
1.55 ms preparation and 0.71 ms retirement. For the complete Fey turn, capture
is 9.77→17.85 ms and recording/retirement 8.08 ms. These nested figures must not
be summed twice. AI reduction itself is only 0.92 ms across the three moves and
1.31 ms across the Fey turn; most added capture CPU is in seat projection.
The baseline probe imports the frozen base via absolute PYTHONPATH and reports
that source path, but its cwd is the parent checkout; this injected run is
attribution only, not a qualified timing sample. The next target is shared seat
publication inside these complete operations, with logging and retirement costs
kept visible. No further production change is justified without that profile.


The remaining Fey/movement measurements now include three fresh interleaved
pairs (`residual-cost-c13` plus `residual-cost-c13-confirmation`). Fey's complete
turn is 90.75 ms at base versus 112.80 ms at C13; spreads are 7.68/8.35 ms.
Initial summon movement is 18.84→24.74 ms; the two repeated moves are
19.26→25.66 and 19.28→27.64 ms, with spreads no larger than 1.61 ms. All workload
counts, complete-turn sums and current log-completeness checks pass. These
remaining timing regressions are confirmed, not waived.

The targeted projection profiles show the ordinary event/seat walk rather than
another large duplicated projector. A further ignored startup-cache prototype
avoids 400 retained-body constructions (1,035→635) with identical interval
values, but saves only 5.15 ms in its injected same-input run. It is not adopted;
there is no additional production cache or capture change. Source remains C13.
The serial qualification batch uses the frozen C13 source `ff90c6526763cf70d834d759f65c5e7a85dc07be`.
The full default suite passes (7,754 passed, 21 expected failures), and the
fixed-world soak passes 50 measured rounds with 44 stable phase comparisons.
The standalone Gallery owner census, all 22 named/Gallery parity and replay jobs,
and the independent physical audit of all 16 logs also pass. Timing remains
failed and unwaived; the broad timing matrix stays stopped.

C13 completed evidence so far:

- `default-suite-candidate-13/{run.json,pytest.log,results.xml}`: 7,775 JUnit
  cases, zero failures/errors; 7,754 passed and 21 `pytest.xfail`. Pytest takes
  1,150.02 seconds (launcher wall 1,195.58 seconds). The existing transport
  fixture's `VersionRows` serialization warning is unchanged.
- `soak-qualification-13/{rounds.jsonl,summary.json,logging.json}`: five warmup
  plus fifty measured rounds. Independently recomputed slope is
  0.001982881882611443 MiB/round. All 44 matching-phase actor states and owner
  counts agree. Across all 55 samples there are no retained events, pending
  lineages, stale indexes or writer/discovery failures. RSS is
  279,363,584–279,887,872 bytes. Measured client spatial descriptions stay at
  zero for the caster and zero or one for the fighter. Spool metadata stays
  192 bytes per seat. The completed log is 2,713,042 bytes, with 518 physical
  frames, 516 batches, 8,412 versions and 513 objective log entries. The physical
  frame, header, contiguous-index and terminal-cursor audit passes.
- Independent anti-slop artifact review confirms the source marker, process
  environment, JUnit counts, raw slope and all matching-phase owner counts.
  Source-copy `run.json` revision nulls are not commit claims: the launcher,
  absolute source path and `.source-revision` identify C13.

`diagnostics-qualification-13` records the separate 24/24-human-turn Gallery
run with blue AI and faction seats. This uses the existing immune-party long-game
fixture: the reported ordinary mode does not make it a timing sample. Traced
memory is 145.526→171.947 MiB (+26.421 MiB); its sampled peak is 193.232 MiB and
actual traced peak 359.428 MiB. RSS is 478.195→721.945 MiB (+243.75 MiB); tracer
overhead is separate. None of these figures means flat or negative growth.
All seven UUID audits find zero unmatched registered modifiers/handlers. All
sampled stale indexes, unfinished lineages, capture pending state, inactive
discovery seats and log failures are zero. Final retained events and combat-log
rows are zero, at cursor 74,876. Registered value counts are flat from round 1.
Independent anti-OOP artifact review finds no new orphan-owner signature but
does not attribute every retained byte. Light-removal counts are sums across
observers, not distinct retired light sources. The standalone run has no host
spool/archive; those claims come from the separate soak/default tests.
Its physical log has 905 frames, 903 batches, 74,876 versions and 1,017 objective
entries, with 39,799,097 bytes and a complete end record.

`parity-qualification-13` completes all 22 jobs. The six named pairs have identical
packets and delivered/native states; all twelve disk-only replays reproduce the
seat states with empty native registries. The seeded Gallery24 off/on recordings
have identical native events/logs and byte-identical published updates. Both
physical Gallery logs have 970 batches and 85,213 event versions. The separate
`qualification-functional-13/evidence-check.json` audit reads all 16 physical logs
without native hydration, verifies their C13 headers, contiguous event and
objective-log indexes, complete endings and matching terminal cursors, and
independently recomputes the soak slope and matching-phase counts. It exits zero.
The long-lived outer shell session reported exit 143 when reaped after completion;
all five recorded stage processes exited zero, the pipeline's final status is
complete, and the separate raw-artifact audit above independently passes.

### C14 integration checkpoint: repeated condition-record field lookup

The only production change after C13 binds `rule.model.model_fields` once inside
the existing normalization branch of `prepare_version`. It preserves the filter,
field order, update precedence, validation and passive context. The focused
400-trap profile identifies 63,600 descriptor accesses for 1,600 condition
versions. The same-input prototype (`trap-preparation-c13/result.json`) lowers
median preparation thread CPU from 63.343 to 55.160 ms over four alternating
pairs; every pair improves and the full 12,953,606-byte startup batch remains
identical. This is a local diagnostic saving, not whole-fixture qualification.

All 24 selected log coverage, encoding, failure-path and replay tests pass in
28.69 seconds (`field-hoist-tests-final/{results.xml,logs}` and its sibling stdout).
Anti-slop, anti-OOP and plan reviews are clear. The first selected run's sole
failure was an existing test comparing the order of decoded `FrozenSet` grant
members. It fails on unchanged C13 on attempt 6; the corrected assertion, which
normalizes only the three observation-grant mappings, passes 1,000 identity
cases against that same source. Original encoder equality and all other fields
and list ordering remain exact. Evidence is in `field-hoist-tests/c13-*.txt`.
An intermediate rerun stopped after six test markers with no result and no live
process; the complete final rerun above supplies the result.

The human requested committing all pending fixes here. Fresh whole-trap
base/C13/C14 comparisons remain pending. The earlier startup/CPU and summon
regressions stay failed and unwaived; C13's full suite/soak/Gallery qualification
is not relabelled as a C14 run. No SDK or server protocol files differ from the
trusted base. The client contract remains protocol 1 / player schema 20, with
the same recorded schema digest; no client handoff or migration is needed.
