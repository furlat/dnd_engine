# Memory and game-log backend handoff

Date: 2026-10-26. Governed by [the revised plan](plans/MEMORY_AND_GAME_LOG_PLAN_2026-10-26.md).
Candidate 4 is `ce0e4f000b88c4f36338b69bcf41c29b2666fe3e`, frozen at
`.runtime/memory-game-log/candidate-4`, with the temporary-modifier ownership
correction described below. Candidate 3,
`f20a2382c4a3d81d46676d670dfd86ecc8b6c4d3`, adds the orphan discovery cleanup and
census to candidate 2, `86f4639c303f7d07ed3a9d510c6f2fc89eae656f`. Their source
copies remain under `candidate-3` and `candidate-2`; each snapshot has its own
`.source-revision` marker.
The trusted base remains `f065ed5b03105bf08ed5873d5053bf1914c02724`.

## Qualification status

| Gate | Candidate 2 | Candidate 3 | Candidate 4 |
| --- | --- | --- | --- |
| Fixed-world memory | **Pass**, expanded seat-state census | **Pass**, also includes discovery owners | **Pass**, same expanded census |
| Full timing matrix | Not qualified | Held; no C3 timing started | **Pending**; no regression waived |
| Full default suite | **Pass**, 7,705 passed / 21 expected failures | **Pass**, 7,705 passed / 21 expected failures | **Pending** |
| Named gameplay/replay parity | **Pass**, named scenarios + 12 log replays + Gallery 24 turns | Orphan change: **pass**, 8 boundaries + both log replays | **Pending** |
| Standalone Gallery memory census | Not qualified separately | **Failed owner audit**: temporary advantage results accumulate | **Pending** |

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

No SDK files or public protocol fields changed. Independently querying
`server.protocol.protocol_identity()` in the trusted base and candidate 2 returned
the same protocol version 1, player schema version 20, and schema digest
`16e3c2df35c1858432a21cff3475fb8ca18eab08ddd9976ff4501afd885f093a`.
Spatial re-entry may carry an existing content row again; no client edits are
part of this backend work.

The history-tail optimization retains absolute cursor values, rejects cursors
before the retained prefix, and returns an empty tail at or beyond the end. It
keeps the existing iteration-start upper bound and introduces no history copy.
Independent review found no contract change for serialized native operations;
the focused positive-history checks passed 9 tests before the candidate freeze.

The final timing harness now gates complete external steps: Choices/Preview/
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

Candidate 2's default suite and named/Gallery parity are complete. Candidates 3
and 4 pass their fixed-world soaks; C3's separate Gallery census exposed the
temporary-modifier leak above. C4's Gallery census, default suite, parity and
timing remain pending. Results stay tied to their actual source.
Failed gates remain open until resolved or explicitly waived by the human.
