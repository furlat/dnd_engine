# Memory and game-log backend handoff

Date: 2026-10-26. Governed by [the revised plan](plans/MEMORY_AND_GAME_LOG_PLAN_2026-10-26.md).
Candidate 2 is `86f4639c303f7d07ed3a9d510c6f2fc89eae656f`, frozen at
`.runtime/memory-game-log/candidate-2`; its `.source-revision` records that commit.
The trusted base remains `f065ed5b03105bf08ed5873d5053bf1914c02724`.

## Qualification status

| Gate | Candidate 2 status |
| --- | --- |
| Fixed-world memory | **Pass**, with the expanded census below |
| Full timing matrix | **Pending**; no regression waived |
| Full default suite | **Pending** |
| Named gameplay/replay parity | **Pending** |
| Focused spatial lifetime/replay checks | 34 passed; independent anti-slop and anti-OOP reviews clear |
| Async delivery/reconnect/archive/reuse checks | 43 passed; independent implementation review clear |

This is an implementation checkpoint, not acceptance of the remaining stages.
Candidate 1's apparent memory pass is superseded because its census omitted
player-state caches. Its first non-Gallery timing run failed 166 of 306 measured
metrics; those results remain recorded and are not waived by the changes here.

## Memory evidence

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
generation or current-menu entries. Candidate-3 qualification is pending.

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

Final timing, default-suite and named-parity evidence will be added to the status
table when their candidate-2 runs finish. Failed gates remain open until resolved
or explicitly waived by the human.
