# One view for everyone, memory that does not grow, and the game on disk

Date: 2026-10-26.
Status: stage 0 complete. Baseline and shadow measurements are recorded; integrated qualification is in progress.
Stages 2b–6 have implementation and focused behavior evidence; full qualification is in progress.
Candidate 13 passes the full parity, memory and default-suite gates. Later stages
remain unqualified until final paired timing passes or the human explicitly waives a regression.
Baseline processes use an isolated trusted-base copy, so implementation cannot alter their production source.
- The second revision followed the anti-slop and anti-OOP reviews.
- The third revision (26 Oct) closes the five gaps from Codex's review in the simplest form that works:
  - the AI folds its updates immediately;
  - the summon set is pruned with retirement;
  - the spool write stays where it is unless it measures slow;
  - the game log gets boundary and end records;
  - replay is checked on game state, not on packet bytes.
- The fourth revision (26 Oct) records the human's decisions (§6). The main one: a summon that loses control gets a dynamically spawned AI of its own.

This plan replaces the rejected [Astra plan](ASTRA_MEMORY_GROWTH_PLAN_2026-10-25.md); see the [post-mortem](../ASTRA_MEMORY_GROWTH_POSTMORTEM_2026-10-26.md).

- Stage 0 created `codex/memory-and-game-log` from `f065ed5b03`, the last trusted commit. All code references are to that base.
- The rejected branch is reference material only. It is never merged, and none of its code is copied in without fresh review.
- Its current source and cleanup were preserved in `f70cd8c213`, tagged `archive/astra-memorygrowth-rejected`, before switching branches. The fresh branch's first checkpoint contains documents only: this plan, the post-mortem, measurements, census, ledger, historical Astra plan, recovery entry and the existing Triskelion documents. Production code and tests remain at the trusted base.

## 1. What the human asked for, in order

1. **The AI consumes the same facts, through the same reducer, as a player seat** (the human, Codex).
   - A summon has no AI start of its own: it joins its controller as another unit.
   - A summon that loses control never joins another faction's AI. It gets a dynamically spawned AI of its own.
2. **Memory does not grow per round.**
3. **The game is saved to disk asynchronously, without blocking play,** and is fully replayable for debugging and AI training.
   - The objective record alone is enough only if every view can be recomputed from it.
   - Otherwise both are saved, if the disk pressure is acceptable.
4. **Reconnect is served from disk.**
5. **No time regressions,** and conditions and gameplay unchanged.

## 2. Findings

### 2.1 The AI and the seats see the world through different code

**Seats**
- Engine events → capture (`dnd/player/capture.py`) → `SessionProjection` (`projection.py`) → seat facts (`audience.py`, `facts.py`) → packets.
- The reference reducer (`reduction.py`, `world_reduction.py`) folds the packets into a `PlayerState`.
- The action menu is `PlayerChoices`, built from the live engine by `get_available_actions` (`session.py:325-345`). Only a seat whose actor owns the current EXTERNAL turn may ask for it (`_current_player`, `session.py:307-322`).

**The native AI**
- Raw `EventQueue` versions → `AIKnowledge` (`dnd/ai/runtime/knowledge_system.py`, `knowledge_reduction.py`, `world_projection.py`) → its own observation types (`dnd/ai/contracts/observation.py`) → `SubjectiveWorldState` (single entry: `state_projection.py:92-118`).
- Its action menu is a decision epoch built from the same `get_available_actions` call, plus `action_semantics.py` (1,969 lines) (`decision_epoch.py:128-168`). The basic policy chooses from `current_epoch.affordances` (`basic.py:340-358, 408-420`).

**What the AI reads, against the seat facts**
- **Present in the seat:** name, uuid, normal/temporary/max HP, faction, life state, last position, the active actor.
- **Derivable from the seat:**
  - total HP;
  - dead;
  - controlled, from the audience;
  - condition names and semantic keys;
  - visible/remembered, from `senses`;
  - hazardous cells;
  - observers, from `entity_members`;
  - concentration (a STATUS condition);
  - effect protections (`ConditionMember.state.outcome_protections`, `bodies.py:150-151`).
- **AI-only, and read:** `healing_blocked` (`basic.py:575`). `ConditionState` has no healing field (`types/actor.py:56-79`). This is decision 4.
- **AI-only, projected for every creature it sees, never read:** damage resistances, immunities, vulnerabilities and creature type. They are a leak and are deleted with the AI path.
- **Hidden conditions:** the seat drops INTERNAL conditions (`bodies.py:479`); the AI keeps them.
- **Exact HP and AC** go to every seat (`facts.py:271`). This is unchanged.

**Last-known positions differ**

| | AI | Seat |
| --- | --- | --- |
| Source | Any sense | Sight only |
| Cleared when the cell is seen empty | Never | Yes |
| Creature leaves play | Stays remembered | Removed |
| Values when contact is lost | Blanked | Kept, stale |

This is decision 1.

**Timing**
- An autonomous AI turn runs `start_turn()` and the decision in one batch (`encounter.py:1580-1581, 1667-1714`), and capture runs only afterwards (`worker.py:210`). The AI decides before its own start-of-turn damage, expirations and death saves reach any seat.
- An EXTERNAL turn has a boundary after the turn start (`encounter.py:1632-1664`). A deferred autonomous mode exists with no caller (`DEFERRED_AUTONOMOUS`, `resolve_deferred_controller_step`, `encounter.py:1634-1665, 1779`).
- `Encounter.run_turn` (`encounter.py:1478-1512`) chains decisions with no capture.

**The AI's movement guard**
- It re-checks between steps (`movement_revalidation.py`, its ContextVar hook in `dnd/core/action_execution.py:79-105`, and plumbing in `action_dispatch.py` and `execution.py:90-110`).
- Seat facts change only when a lineage completes (`capture.py:591`), so the guard has nothing new to read mid-move. This is decision 2.

**Summons**
- A player's summon joins the player's seat through `assign_control` (`audience.py:61-82`) and an initial observer refresh (`encounter.py:740-742`).
- An AI's summon gets its own `NativeAIController` through `_create_owned_ai` (`summoning/system.py:614-619`), called at 232, 413, 506 and 644. It is chosen by branching on `execution_mode is EXTERNAL` (`system.py:228-235, 640-646`).
- The encounter guards the joins as EXTERNAL-only (`encounter.py:534-535, 600-601, 723-726, 740-742`).
- The only control transfer is summon control loss. It gives the summon a new AI and its own hostile faction, `uncontrolled_summon:{uuid}` (`system.py:413, 583-605`). This is decision 3.

**The controlled set has several copies**
- Session seats (`session.py:101, 141-157`), `ProjectionState.audience`, `PlayerState.audience`.
- Fixed tuples in `controller.py:42-44`, `assignment.py:92-94` and `state_projection.py:50-52`.
- The check at `assignment.py:205`.

**Already dead**
- The external-AI boundary moved to `server_obsolete/` in `b9c746d895`. `services/ai_policy_server` (1,026 lines) imports it and cannot load.
- `subjective_projection.py` (638 lines) and `observation_replay.py` (284 lines) have no production importer.

### 2.2 Cost: the AI as a seat is cheaper than its knowledge path

Measured at base (Gallery, medians of 3 under load). "AI as a seat" means one in-process seat for the 26-member AI side: publication plus an in-memory reference fold, with no byte encoding. The probes are scratch scripts; stage 1 records them as a lane.

| Operation | AI knowledge advance today | AI as a seat |
| --- | ---: | ---: |
| Caster step | 2.1 ms | 3.6 ms |
| Spirit Guardians move | 18–22 ms | ~12.8 ms |
| Ice Storm | 47 ms | 15.3 ms |
| Circle of Death | 60 ms | 20.8 ms |
| Fireball | 64 ms | 23.6 ms |
| Sleet cast / drop | 105 / 70 ms | 18.5 / 18.8 ms |
| 50-turn long game, total | 6.65 s | 5.13 s |

- The AI's cold fold at encounter start (134–163 ms) disappears.
- **Not yet measured:**
  - the decision layer reading `PlayerState` and `PlayerChoices`;
  - sheets and HUD for AI members;
  - the extra turn-start boundary.
- **The caster step is 1.5 ms slower.** It fails the gate (§5) unless the human waives it.
- **The reference fold grows per round.** `combat_log_appends +=` (`reduction.py:891`) appends every round, against goal 2.

### 2.3 Memory (rejected-branch measurements; re-measured in stage 1)

Seeded Gallery game, 24 turns, 30 actors ([measurements](../MEMORY_GROWTH_MEASUREMENTS_2026-10-25.md)):

| State | Growth over 24 turns | Notes |
| --- | ---: | --- |
| Baseline | 685 MiB (111 MiB/round) | 70,169 stored event versions; BaseObject registry 11,059 |
| Ownership fixes, deliverable 1 | 634 MiB | Registry −6,856: 6,658 discarded door/chest choices, 167 Damage packets, 21 Attacks |
| Retiring settled events | 61 MiB; RSS 1,605 → 636 MiB | Also includes deliverable 1, 45 more inline temporary values, and no Dice/DiceRoll index. All 767 frames byte-identical. |
| Expired modifiers released (found by the soak) | 0.004 MiB/round over 50 rounds | 400 abandoned modifiers were the last leak |

- Retiring settled history is the fix.
- The ownership fixes are what let retirement free objects: an object still in a registry survives its event's retirement.
- **Other per-event growth in the worker:**
  - `SessionProjection.versions`, `lineages` and `walked` (`projection.py:1881-1893`);
  - per seat: `public_versions`, `public_cursors` and `disclosed_lineages` (`:1916-1920`).
- **Rejected-branch cost to beat:** a mean round of 615 ms with archive plus retirement, against 408 ms public-only ([post-mortem](../ASTRA_MEMORY_GROWTH_POSTMORTEM_2026-10-26.md), lanes not equivalent).

### 2.4 Reconnect and disk today

**Reconnect already reads records from disk**
- `/initialization` reads record 0.
- `/events?after=n` streams the spool's file prefix (`server/app.py:180-189, 236-275`).
- A stream serves only committed records. `readable` raises rather than waits (`app.py:136-139`).

**What a reconnecting client does**
- It re-folds from frame 0. A 50-turn game is 1,395 records (12 MB) and takes 0.54 s.

**What grows on the host**
- Only the offsets list: one `(position, size)` per frame per seat, about 120 B each (`recording.py:20, 75`).
- Frames are already length-prefixed.

**The spool write**
- It is awaited inside each exchange before the reply (`connection.py:54-59`).
- Spools expire 24 hours after the game ends (`host.py:17`, `recording.py:100`).

## 3. Design

### 3.1 The AI is a seat

**AI seats**
- `Session.ai_seats: dict[str, PlayerAudience]`, one per AI side.
- They get the same `AudienceRuntime`, projection, seat facts, sheets and HUD as `Session.seats`. They have no credential, spool or byte encoding.
- The external-seat readers keep reading `Session.seats` (13 readers in `session.py`, `worker.py` and `application.py`). Only `control_changed` and the capture runtimes iterate both. There is no seat-kind flag.

**Order of a turn**
- The native AI uses the existing deferred boundary (`DEFERRED_AUTONOMOUS`, `resolve_deferred_controller_step`): turn start, capture, decide.
- `Encounter.run_turn` goes through the same boundary.
- The extra operation per AI turn is timed.

**Feed**
- `capture_application_operation` (`application.py:83`) is the one capture entry every runner already calls (the worker, gallery).
- It folds each AI seat's `PlayerUpdate` into that seat's `PlayerState` with `reduce_operation` right there, at every operation.
  - There is no pending list, so nothing piles up while an AI side can't act (incapacitated, or no turn for a long time).
  - The §2.2 probe already timed exactly this: publication plus an in-memory fold per operation.
- The controller just reads its seat's current state when it decides. There is no feeder class.
- The 7 test files that run `NativeAIController` without a session get one.

**Inputs**
- The AI reads its seat's `PlayerState`, sheets and HUD.
- It gets its action menu as `PlayerChoices`, through the same `_player_choices_for_transport` path. That path's gate is widened from "EXTERNAL turn owner" to "the seat that controls the current actor".
- The decision epoch and `action_semantics.py` are either derived from `PlayerChoices` alone or deleted. Stage 2a lists every field the policy reads that `PlayerChoices` lacks, and the human decides each.
- There is no adapter that rebuilds `SubjectiveWorldState`.

**Acting** (decision 7)
- The AI submits its chosen `PlayerChoices` option through the same session command a seat uses.
- The AI-only dispatch is deleted.

**Controlled set**
- The controller holds none; the encounter's combatant→controller map is the authority.
- The policy reads "mine" as `state.viewing_audience.controls()` from its own fold.
- The tuples in `controller.py`, `assignment.py` and `state_projection.py` are deleted, along with the check at `assignment.py:205`.

**Summons join their controller**
- Both summoning branches become `controller=caster_controller, owner=caster.uuid` (`system.py:228-235, 640-646`).
- The encounter's EXTERNAL-only guards on joins and the initial observer refresh are dropped (`encounter.py:535, 600-601, 725, 740-742`).
- `_create_owned_ai` and summoning's `dnd.ai` imports (`system.py:7-8`) are deleted.
- **Control loss spawns an AI seat** (decision 3).
  - The session hands the summoning system one spawn function when it binds it. On control loss (`system.py:413`), and in `rebind_encounter` (`:644`), the summoning system calls it with the summon. The function:
    - opens a new AI seat whose audience is that summon alone. The seat starts from the projection's current folds, not from history. Today a seat opens by capturing from cursor 0 (`application.py:46`), and retirement removes that history.
    - returns the new seat's controller.
  - The summon keeps its own hostile faction, `uncontrolled_summon:{uuid}`. It never joins another faction's seat.
  - The summoning system imports nothing from `dnd.ai`.
- **`SummoningSystem._committed_casts` gets a lifetime** (`system.py:65, 137, 158, 345`).
  - Today it gains one cast lineage per summon cast and is cleared only when the system closes (`:758`).
  - It exists to stop a later phase of the same cast from summoning twice. Once that cast's lineage is retired, no phase of it can run again.
  - So `retire_settled_history` (stage 4) also drops the retired lineages from this set: one line in the driver, no weak references.
  - Until stage 4, it grows per summon cast, not per round; that is a few bytes each.

**Rules for everyone**
- Last-known positions follow the seat's rule (decision 1).
- The AI's movement guard is deleted (decision 2).
- The AI stops reading "healing blocked" (decision 4).
- The AI loses INTERNAL conditions, like every seat. Stage 2a reports whether the policy reads any.

**One reducer, bounded**
- `combat_log_appends` becomes the next expected log index plus the latest batch. This is in the reference reducer, so it applies to everyone.
- Stage 2a lists the readers of the full list.
- Spatial-effect descriptions live only while the seat perceives or remembers that effect. Once neither view needs one, the reference fold releases it and publication releases its sent marker. Re-entry resends the existing content fact. This delivery-rule change was explicitly approved by the human during qualification; it adds no wire fields or client changes.

**Imports**
- `dnd.ai` imports `dnd.player.{facts, reduction, world_reduction}`. Their import closure (50 modules) reaches no `dnd.ai`, `entity`, `encounter` or `events`.
- The modules stay where they are; moving them touches `sdk/protocol/field-ledger.json`.
- A transitive architecture test pins that closure.
- `dnd.player.{session, application, projection, capture}` are added to `FORBIDDEN_POLICY_PREFIXES` (`test_ai_import_direction.py:37-43`).

### 3.2 Memory

**Ownership fixes** (each frees memory, or is what lets retirement free it):
- Discarded discovery choices stop registering.
- Expired condition and turn-cost modifiers are unregistered. This includes Heroes' Feast and Harm, and Raging's redundant override is removed.
- Spatial-handler and Water Slam teardown.
- One-use actions, damage and healing packets, and the audited inline temporary values stop registering.
- Die size is carried on the roll for the three `Dice.get` readers, with the fighter GWF metadata fix. Then the `Dice` and `DiceRoll` registries and `get` are deleted.
- The dead `Session.births` and `WorldFacts.world` are deleted.

**Retirement is written fresh.** The rejected branch's versions are reference only, as the post-mortem requires.
- **`EventQueue`:**
  - `_all_events` is a list, `_retained_start` an int, and compaction is `del _all_events[:k]`.
  - Absolute cursors, and `retire_before` prunes every queue index. The `get_events_by_*` indexes stay, because 216 test call sites use them.
  - Retirement runs only when the existing quiescence fields are at rest: `_event_batch_depth`, `_pending_event_batch`, `_open_group`, `_preflight_depth`, `_pre_completion_running`.
  - There is no universal stale-parent rule (Spare the Dying, [census](../MEMORY_HISTORY_READER_CENSUS_2026-10-25.md)).
  - A lineage that never completes is reported.
- **Driver:**
  - One function, `retire_settled_history`, in `dnd/player/retirement.py`, with no `server` import. It runs at the operation boundary in every runner.
  - The floor is the minimum of:
    - the shared capture checkpoint;
    - the first index of each pending capture root;
    - `current_turn_started_source_event_cursor − 1`;
    - the game log's handed-off cursor.
  - With the AI as a seat there is no AI cursor and no consumer registry.
- **Projection pruning:**
  - A system function over `SessionProjection` and the seat states, AI seats included, with no native inputs.
  - Live effect origins come from the projection's own fold. A new `ConditionFact` field is not on the player wire.
- **Light-source revisions:**
  - Two owners, `dnd/blocks/sensory.py` and `dnd/player/audience.py`, each with one read function and one prune function.
  - A new `GridMap` primitive retires revisions between them.
- **History readers:**
  - Turn witnesses are covered by the floor.
  - Sheet publication validation, concentration's previous-publication comparison and the actor-sheet lookup are converted to current owner facts.
  - A read below the retained start fails loudly.

**Never ported:** the registry scan with `isinstance`, weak registries, the `WeakValueDictionary` event de-duplication, the always-on wire changes, the acknowledgement protocol, capacity accounting, the expiry change, and `server/replay.py`.

### 3.3 The game log, replay and reconnect

**Game log**
- The format and the reader live in `dnd/player/game_log.py`, with no `server` import.
- The worker owns its game's log. `server/` owns only the writer thread and the file handles.
- Passive preparation and encoding run on the game loop inside the driver step,
  before native state can mutate. The cost iteration below replaces deep-copy
  handoff after directly measuring its CPU cost and writer contention.
- Only encoded bytes and scalar batch metadata cross to the writer thread, which
  compresses and writes. The queue is bounded. A failed log's end record may be
  decoded and rewritten on that cold path to report its final completeness.
- On a disk failure or a full queue, the game continues, the log is marked incomplete from that batch, and retirement continues.
- Detachment is declared as data, keyed by `EVENT_MODELS` (`event_record.py:49`).
- An event class with no entry writes an `uncoded` record and marks the log incomplete. A coverage test fails the build.
- **Contents:**
  - a header with the code commit and content versions;
  - every native event version, detached;
  - **one boundary record per operation.** It holds:
    - the command number and the seat that sent it, if any;
    - the operation's root event indices;
    - the seats it published to, with their cursors.

    This is what lets replay cut the events into the same operations. It is a few dozen bytes per operation.
  - **one end record, written when the game ends cleanly.** It holds:
    - the final cursor;
    - whether the log is complete;
    - if not, the first batch that was lost.
- **A log without an end record is incomplete,** however well formed its frames are. Length framing only finds where a torn last frame starts.
- On a full queue or a disk failure, the worker sets the incomplete flag. The writer records a gap marker if it still can. Either way, the end record states the result.

**One history record for capture**
- Capture reads history in six places (`capture.py:286-297, 443, 562, 645-646, 684-685, 698, 721, 730`): versions, uuid→index, lineage→indices, child links, generation and end cursor.
- These become one plain data record that capture reads, and nothing else:
  - **Live,** it holds the `EventQueue`'s own containers, with no copy.
  - **On replay,** the log reader fills the same containers. It decodes events with `use_register=False`.
- An architecture test pins capture's history reads to that record. There is no strategy class.

**Replay**
- Replay regenerates, from the log alone with native registries cleared:
  - every seat's packets, AI seats included;
  - `reduce_game_summary`.
- It uses the same capture, projection and reducers, cut at the logged operation boundaries. The queue is never hydrated.
- **The gate is game state, not bytes.** At every turn boundary, each seat's folded `PlayerState` from replay must equal the state folded from the delivered frames, and `reduce_game_summary` must match.
  - Random identities that carry no game meaning are not compared: `state_revision` UUIDs, audience ids and similar.
  - Byte-identical packets would mean also recording every random id and publication detail the worker uses. Nobody needs that: the delivered frames themselves are kept (decision 5).
- Replay is for debugging and AI training. It is exact for the recorded code version and best-effort across versions.

**The spool write stays in the exchange unless it measures slow**
- The objective log does not wait for disk. Its synchronous preparation and encoding cost is included in the timing gate; compression and writes run on the writer thread.
- The delivery spool is a different thing.
  - Its write is already a buffered write and flush on a thread, with no fsync (`connection.py:54-59`, `recording.py:62-64`).
  - Moving it would break command receipts: they are built from `seat.publication.cursor` right after `_exchange` (`host.py:406-414`). It would also need new rules for live clients when the spool fails.
- Stage 1 times the spool write per exchange.
- **Only if it costs more than the run-to-run spread is it moved.** In that case:
  - the cursor is assigned when the frame is queued, and the receipt carries that cursor;
  - `readable` waits a short time for an assigned but uncommitted record, instead of raising (`app.py:136-139`);
  - shutdown drains outstanding writes;
  - a failed spool write ends the game with an error, as a failed write does today.
- No wire change is planned. If one turns out to be needed, the work stops and the human is asked.

**Reconnect from disk, with nothing growing per frame**
- The per-frame offsets list is removed.
- Each stream keeps its own `(sequence, byte position)` and reads forward through the existing length prefixes. An attach scans the prefixes from the start.
- No new file format.
- The 24-hour spool expiry is untouched.

### 3.4 Keeping conditions and gameplay correct

**Live state**
- Conditions, modifiers, durations, concentration and handlers live on entities and keep their removal rules. Retirement removes only event history.

**Parity, with retirement off against retirement after every operation**
- Every frame, AI seats included, and every actor and condition state at each turn must be identical. This covers seeded Gallery games and a condition-heavy set:
  - concentration;
  - persistent zones;
  - Delayed Blast Fireball;
  - Multiattack;
  - traps;
  - Spare the Dying;
  - summons;
  - summon control loss.

**Soak**
- At most 1 MiB per round over 50 rounds of a fixed world.
- Object counts by type equal at matching world phases.
- Zero retired entries in owning indexes.

## 4. Stages

| Stage | Work | Exit evidence |
| --- | --- | --- |
| 0 | **Complete, 26 October, at the human's request.** Preserved the rejected checkout and cleanup at `archive/astra-memorygrowth-rejected` (`f70cd8c213`); created `codex/memory-and-game-log` from `f065ed5b03`. | First checkpoint contains documents only; no rejected production code or tests adopted. |
| 1 | Baselines at base: the timing lanes (§5), including the AI-as-seat probe, a reconnect lane and the spool write's share of each exchange; the memory census tool without archive dependencies; the Gallery memory run; the soak. | Numbers recorded with their commands. |
| 2a | Shadow AI seats: built and fed beside the existing AI path, with nothing switched. | Three lists: epoch fields missing from `PlayerChoices`, readers of `combat_log_appends`, and INTERNAL condition reads. Any input difference outside the §2.1 rows goes to the human; this is a report, not a gate. Shadow cost recorded. |
| 2b | The switch: deferred turn boundary; policy on `PlayerState`, `PlayerChoices`, sheets and HUD; decisions 1, 2, 4 and 7; bounded combat-log fold. | AI behaviour tests on the seat pass, and seeded Gallery games play through. Timing gate with the AI side on. |
| 2c | Summons join their controller. Control loss spawns the summon's own AI seat from the projection's current folds (decision 3). | Summon and control-loss tests. The spawned seat's first state shows exactly what the summon perceives at that moment. Control loss works with retirement after every operation. Parity. |
| 2d | Deletions: the AI knowledge path, observation types, the movement guard, the dead code and tests in decision 6, and the AI test files listed in 2a. | Architecture tests; default suite green. |
| 3 | Ownership fixes, one patch and one test each. | Zero unowned registered instances per repeat of each case; Gallery re-measured. |
| 4 | Retirement: queue, driver, pruning, reader conversions. | Parity and soak (3.4); timing gate, including the tail read with retirement off. |
| 5 | Game log with boundary and end records; offsets list removed. The spool write moves only if stage 1 showed it costs. | Timing gate with logging on; codec coverage test; a log cut short has no end record and reads as incomplete; full-queue test; reconnect lane. |
| 6 | One history record and replay. | Same seat states at every turn boundary and the same game summary; disk per turn. |
| 7 | Qualification: Gallery parity, 50-round soak, every lane, default suite. | All of the above, plus an independent review. |

**Process**
- An anti-slop and an anti-OOP reviewer review each stage's diff.
- A plan-adherence tracker runs during implementation.
- Backend only: no client, SDK or protocol file is touched. Nothing is pushed.

## 5. The timing gate ("no time regressions")

**Lanes**, each measured base against new, interleaved, under load:
- `devtools/performance/gallery_crowd.py`, `ordinary` mode, with faction and character seats: all 31 cases, run with the AI side off and on (today only `ai_decision` and `long_game` turn it on, `gallery_crowd.py:1229-1230`).
- `hidden_knowledge_timing.py` and `hidden_objects_timing.py`.
- `summon_control_performance.py` and `summon_defeat_performance.py`.
- `player_server_acceptance/performance.py`.
- The reconnect lane.
- The fighter Choices case uses Gallery ally 1 in both AI modes, preserving the same measured actor and the whole blue side's control. It must execute Choices, Preview and Command. `ai_decision/off` is explicitly inapplicable because there is no AI; `turn_start` still runs both modes. The AI decision lane measures a complete turn, including every turn-start boundary. Long-game comparisons use total wall time and grouped request costs, not arbitrary request indexes.
- From stage 5 on, every lane also runs with logging on.

**Pass rule**
- No lane's median may be slower than base beyond the run-to-run spread measured in the same session.
- A slower lane fails its stage unless the human waives it. The known candidate is the AI caster step, +1.5 ms.

## 6. Decisions

Taken by the human on 26 October:

1. **Last-known creature positions follow the seat's rule for everyone:**
   - sight only;
   - cleared when the cell is seen empty;
   - removed when the creature leaves play;
   - values as last seen.
2. **The AI moves like a player command.** Its mid-move guard is deleted. An engine movement-stop rule would need a plan of its own.
3. **A summon that loses its controller never joins another faction's AI.**
   - It gets a dynamically spawned AI seat of its own, opened at that moment from the projection's current state, with no history replay.
   - It keeps its hostile-to-everyone faction.
   - Its knowledge starts from what it perceives at that moment. Creatures it remembered but can't currently see are not carried over.
4. **The AI stops reading "healing blocked",** like a player.
5. **The game log keeps the objective log.** The external seats' spool files are copied into the log directory when the game ends, off the hot path. AI seat frames are never stored; replay regenerates them.
6. **Stage 2d deletes:**
   - `services/ai_policy_server` (it cannot load);
   - `custom_ai/tactical`;
   - `subjective_projection.py`;
   - `observation_replay.py`;
   - `tests/manual/test_40`;
   - the test files of the deleted AI knowledge path (about 23, listed in 2a). Tests of AI behaviour are rewritten onto the seat.
7. **The AI acts through the same session command as a seat.** The AI-only dispatch is deleted.

Also decided by the human during implementation on 26 October:

8. Always log games.
9. Keep completed game logs until manually deleted. The existing 24-hour reconnect spool expiry is unchanged.
10. The AI requests the same player Preview call for AoE affected-target scoring, including friendly-fire checks. Include that cost in decision timings.
11. Release spatial-effect descriptions once the seat no longer perceives or remembers the effect, and resend the existing description on re-entry. The human approved this after the expanded census exposed retained descriptions of undisclosed expirations. No new wire fields or client edits.

Stage 2a's only additional policy input was AoE affected-target scoring, resolved
by decision 10. No further unresolved policy input was found.

Still open:
- Waiving any lane the timing gate fails. The known candidate is the AI caster step.

## 7. Not in this plan

- No client, SDK or protocol changes.
- No change to exact HP and AC in seat packets.
- No engine movement-stop rule.
- No client checkpoint for faster reconnect.
- No host-restart resume.
- No snapshot/resume of live games.
- No new rules beyond decisions 1–4.


## Implementation evidence in progress (26 October)

The preserved baseline source is `.runtime/memory-game-log/trusted-base` (production from
`f065ed5b03`); shadow measurements use the separate `ebb6f90d9e` snapshot. Tool-only baseline
repairs and original errors are recorded in `.runtime/memory-game-log/baseline-harness-fixes.json`.
The 342-sample remaining Gallery matrix had three failed samples, including a native anchored-zone
failure. A failed sample supplies no passing timing evidence. Baseline/shadow retries run serially.

Implemented, with qualification still pending:

- AI turns capture their start before deciding; policy inputs are the seat state, Choices and the
  approved Preview calls. Commands use the same session admission/execution. The old knowledge,
  epoch/observation and movement-guard paths are deleted. Existing policy/registry/instrumentation
  behavior and mixed native test coverage were retained or ported. Shared command admission accepts
  ordered multi-target custom-policy selections; feedback naming cannot reject them.
- Ordinary summons share caster control. An orphan opens from current recorded facts and fresh
  perception, with its own hostile faction. Veto/departure paths release it. The dedicated test now
  proves this after the original cast has left native history.
- Temporary native owners are released precisely; Dice/DiceRoll no longer have registries. The
  related selected suite passed 410 tests. Independent code reviews do not qualify timing or every
  constructor through runtime evidence.
- Queue indexes use absolute retained cursors; retirement follows capture and log handoff. The
  native encounter's top-level combat-log list also required a retained-start counter and retirement:
  it otherwise kept each round despite the bounded client fold. Its existing range readers retain
  absolute indexes and reject retired reads.
- The spool retains counts/bytes and streams forward after one reconnect scan. Selected transport
  and spool cases passed 34 tests across the initial run and targeted retries; six focused cases
  passed again after publication ordering was corrected. Finished external spools are copied off-thread
  to the permanent game directory; copy completeness is explicit and original expiry is unchanged.
- Objective log detachment runs before retirement; the bounded writer performs JSON/compression/I/O.
  It records operation boundaries, all objective logs, standalone-log cursors, catalog and seat metadata,
  plus native versions and their capture-owned facts. Disk/full-queue loss does not stop play. These
  records are being validated through replay; they are not yet qualified as complete across all cases.

Focused retirement comparisons with logging on matched native events/logs, AI updates, actor/condition
state and external packet bytes for summon retirement and an AI turn. Artifacts are under
`.runtime/memory-game-log/stage4-parity`. The condition-specific tests include delayed fireball,
Spare the Dying, Multiattack and a trap with their original event history removed.

The first broad default-suite run was interrupted after 1,786 passing tests and 19 expected failures
because its one failure exposed duplicate actor-fact production in log detachment. That duplication
has been removed: the logger receives the capture checkpoint's latest bounded fact batch. This is
not a passing default-suite result; the complete suite must run again after integration settles.

No timing regression has been waived. No client, SDK or protocol file has been changed or pushed.

Stage 6 now passes live-versus-replayed seat state and game-summary checks with native registries
cleared, including a hostile orphan initialized after its cast history has retired. Capture and replay
read the same plain history record. Child-index membership is recorded explicitly rather than inferred
from an old parent; replay prunes its own retained prefix. Summary is an explicit offline whole-log pass.
The combined focused checks passed 33 tests. Independent review identified and verified fixes for
end-record validation, orphan initialization packets and causal child-index reconstruction.

The second broad run reached 6,868 passing tests and 19 expected failures, then stopped at 20 failures.
These include obsolete native-history reads in player tests, which are being ported to recorded evidence
or evidence captured before retirement. This is not a passing default-suite result.

The shadow-only matrix completed 60 samples. Five metrics exceeded the measured spread; this records
the cost of running both paths and does not qualify the migrated implementation. The raw results and
recomputed comparison are under `.runtime/memory-game-log/stage2a-timing`. All original baseline errors
remain recorded; their unchanged Gallery fixtures passed subsequent reruns.

### Qualification findings after the first frozen candidate

Candidate 1 is `7f36e3bff9c09633b4b51ec4647ef64e1f174ba8`, archived under
`.runtime/memory-game-log/candidate-1`. It is an implementation checkpoint, not an accepted stage.

- The first fixed-world run completed 5 warm-up plus 50 measured rounds: 44 matching-phase
  comparisons, no pending native lineages or stale indexes, complete objective log, and
  0.00405272 MiB/round traced growth. **Its `memory_gate_passed=true` is superseded:** the
  census omitted several `PlayerState` collections, including spatial-effect content.
- The expanded census exposes actual growth at a matching phase: caster static-content entries
  4→10 and fighter 4→8 across six rounds, while their visible/remembered counts at that phase
  stay zero. Replaying the original 55 rounds leaves 53/37 static-content entries.
  `.runtime/memory-game-log/soak-expanded-functional/summary.json` records a failed gate.
  Other newly counted state collections remain stable. A witnessed committed removal now
  releases its content, but undisclosed expirations still retain it under the existing send-once rule.
  The human has now approved releasing unused descriptions and resending existing content
  on re-entry (decision 11). Implementation and the expanded 50-round rerun are pending; no
  new wire fields or client changes are required. Memory is **not qualified**.
- The first non-Gallery paired timing run completed all 60 jobs without a functional, log or
  reconnect failure, with 202 complete candidate objective logs. **166 of 306 timing metrics
  regress beyond the measured spread**; 140 pass. The raw results are in
  `.runtime/memory-game-log/qualification-other-1`. Counts include component rows, not 306
  independent games. No regression is waived. Later serializer and detachment improvements
  are not covered by those measurements and require a new candidate run.
- The measured delivery write triggers the plan's conditional asynchronous spool work. In
  `two_sides`, baseline Advance write median is 0.530 ms against exchange-median spread
  0.050 ms; Command is 0.528 ms against 0.039 ms. Mixed does not trigger in the paired run.
  The asynchronous write implementation and transport/reconnect verification are in progress.
- Named delayed-fireball validation found a prepared child whose parent became known only
  at completion. Capture kept its provisional root forever. Reparenting the existing pending
  tree fixes that lifetime; 24 focused cases passed and the off/on DBF trace matches at five
  boundaries, with its old cast retired before blast release.
- The player-only suite exposed additional test reads of retired native history. Those fixtures
  are being migrated to actual disk records or native evidence retained before capture, with
  gameplay, attribution, privacy and reconnect assertions preserved. The complete default suite
  must still run on the integrated result.

The retirement-off tail-read gate was run in three interleaved fresh base/candidate processes,
reading the same final 64 versions from histories of 128, 8,192 and 65,536 versions. Candidate 1
regressed by 0.286–0.696 microseconds per read beyond the measured spread. Binding the retained
list/cursor locally and keeping the unretired index loop free of offset arithmetic removes that
regression: all three comparisons pass in `.runtime/memory-game-log/tail-qualification-3/result.json`.
The two earlier failed comparisons remain under `tail-qualification-1` and `tail-qualification-2`.
Nine event/history retirement cases also passed. The timing is explicitly an iterator-only gate,
not evidence about gameplay or logging overhead.

The conditional asynchronous delivery spool is implemented. A complete native reply assigns its
existing receipt cursors before entering a bounded two-batch write queue; reads await the committed
prefix and shutdown drains accepted writes. Disk failure still fails the game. Independent review
found no blocker; 43 transport, recording, archive and worker-reuse cases passed, including delayed
real files, receipts before commit, pending HTTP initialization, cancellation, multi-seat failure and
an idle host awakened by write failure. Archive manifests distinguish assigned and committed counts.
This is functional evidence; the next frozen candidate still needs paired timing and reconnect runs.

### Candidate 2 qualification in progress

The integrated source is committed at `86f4639c303f7d07ed3a9d510c6f2fc89eae656f` and exported
unchanged to `.runtime/memory-game-log/candidate-2`; `.source-revision` and the adjacent provenance
record identify it. Both reviewers cleared the approved spatial lifetime change. The public protocol
identity is exactly the trusted base's protocol 1 / player schema 20 / digest
`16e3c2df35c1858432a21cff3475fb8ca18eab08ddd9976ff4501afd885f093a`; no SDK or protocol files changed.

The expanded memory gate now **passes** in `.runtime/memory-game-log/soak-qualification-2`:
5 warm-up plus 50 measured rounds; 44 matching-phase comparisons; stable world and all expanded
owner counts; zero stale indexes or pending lineages; no log or spool failure. Traced slope is
0.00196982623 MiB/round (about 2.02 KiB), with live bytes 1,303,851→1,405,924 and constant RSS
287,358,976 bytes. The objective log is complete, 2,731,322 bytes. Spatial content is bounded to
perceived or remembered effects (final caster 0, fighter 1); projection and client keys agree.
Spool assigned and committed counts match at 516/335 with scalar metadata of 192 bytes per seat.
This run drains the objective writer before each census and uses a direct worker with synchronous
real-file delivery spools. It qualifies settled memory, not asynchronous host latency or archival
load. Queue bounds/failure behavior have separate transport tests. Full suite, parity and paired
timing remain in progress; no timing regression has been waived.

Candidate 2's six named retirement-off/on comparisons pass: concentration (5 boundaries), delayed
fireball (5), Multiattack (6), tripwire (5), Spare the Dying (6), and orphan lifecycle (8). All 12
complete objective logs reproduce exact per-boundary seat states with native registries empty.
The 24-human-turn Gallery off/on comparison also passes: events/logs identical and published
updates byte-identical across 1,112 measured request transcript entries. Each objective log has
970 batches and a complete end; sizes are 42,582,978 / 42,587,500 bytes. These deliberately growing
transcripts are gameplay evidence, never memory or timing evidence. The ignored replay runner's
initial string-versus-Path argument failure is preserved; its corrected rerun passed.

Final integration review then found another owner outside the fixed-world fixture: each departed
orphan AI could leave `DiscoveryCache.seat_generations` behind, and its last menu could remain
cached until the next discovery. This is an actual integration defect; candidate 2's fixed-world
memory pass does not prove dynamic-seat cleanup. The correction and repeated-orphan regression,
plus discovery-owner census entries, are in progress for candidate 3. Final paired timing waits
for that correction. A standalone 24-turn Gallery memory run is also pending, separate from the
large transcript above. The full candidate-2 default suite is still running.

The complete candidate-2 default suite finished successfully: **7,705 passed, 21 expected failures**,
with one existing `VersionRows` fixture serialization warning; no unexpected failures. Pytest time
985.39 seconds. Raw output, JUnit and source/environment metadata are retained under
`.runtime/memory-game-log/default-suite-candidate-2`. This result belongs to `86f4639c30`; the
subsequent orphan discovery cleanup is being tested separately and will be qualified on candidate 3.

The orphan cleanup is now implemented in the existing departure callback: remove only that seat's
generation and clear its menu/encoding only if it owns the current cache; preserve other seats'
generations and the existing Preview invalidation. The regression fails before the fix and passes
after it across two real summon/control-loss/decision/departure lifetimes. Nineteen focused cases
pass; native controllers, actors and application runtimes return to their previous counts. Discovery
owners and inactive-seat checks are now counted by the memory tools. The lifetime audit also records
existing remembered actor/item/loadout/name data for newly encountered creatures; those contract
facts are not silently deleted. The fixed-world memory gate does not claim a flat state across an
unlimited number of distinct encountered creatures. See the qualification handoff for exact counts.

### Candidate 3 qualification in progress

Candidate 3 is `f20a2382c4a3d81d46676d670dfd86ecc8b6c4d3`, exported to
`.runtime/memory-game-log/candidate-3`. The only production change from candidate 2 is the six-line
orphan discovery cleanup; both independent reviews are clear. Its orphan retirement comparison
passes at eight boundaries, and both logs replay to all eight recorded states with native registries
empty. The complete C3 default suite and standalone Gallery24 memory diagnostic are running.

The C3 fixed-world soak again **passes**, now including discovery owners: 5 warm-up plus 50 measured
rounds, 44 stable phase comparisons, no stale indexes, pending lineages or discovery/log/spool failure.
Traced slope is 0.001953643624808322 MiB/round, with 1,291,260→1,403,962 traced live bytes. The physical
518-frame objective file has the exact C3 code-commit header and a complete end at cursor 8,412;
it is 2,732,660 bytes. Evidence is in `.runtime/memory-game-log/soak-qualification-3` and its independent
`evidence-check.json`. As before, writer queues drain before this settled-memory census; dynamic
orphan lifetime is proved separately by the repeated regression. The serial final timing launcher
waits for functional/memory diagnostics to finish, then measures non-Gallery lanes and all 31 Gallery
cases against the preserved trusted base. No timing result has been inferred from these diagnostics.

The standalone C3 Gallery24 run completed all 24 human turns with a complete objective log
(1,066 batches, 41,134,669 bytes). Compared with the same fresh trusted-base fixture, traced live
memory changed 188,064,354→181,616,657 bytes (−6.15 MiB), versus 153,488,613→869,456,795
(+682.80 MiB). Final retained events and the encounter combat-log buffer are both zero, versus
70,169 events and 1,001 log entries at base. No stale queue indexes or unfinished lineages were
seen; the writer queue was not drained at census and sampled at most one queued plus one in-flight
batch. Expanded discovery owners contain no inactive seat. Raw evidence is under
`.runtime/memory-game-log/diagnostics-qualification-3` and candidate 3's Gallery memory report.

**This does not qualify every owner.** The census also found `AdvantageModifier` registry entries
rising from 29 to 1,660 after fear effects, despite the improved aggregate memory. Contextual fear
suppliers construct temporary evaluation results with registration enabled. The corresponding
explicit producer lifetime fix and regression are in progress under stage 3's ownership work;
related temporary callback returns are being audited. Installed condition modifiers retain their
normal ownership. The final timing launcher was stopped while still waiting; no C3 timing job
started. The fixed-world soak result remains valid for that fixture, not a substitute for this
larger-world finding.

The full C3 default suite passed: **7,705 passed, 21 expected failures**, with the same existing
fixture warning (954.97 seconds). This is recorded under `default-suite-candidate-3`; it does not
qualify the subsequent ownership fixes.

The contextual-result audit identifies 25 fresh modifier results that are consumed as values and
never installed or owned. Each producer now opts those results out of registration explicitly;
installed contextual wrappers and evaluator behavior remain unchanged. Exact existing teardown
points also release recorded modifier IDs for Laughter's temporary damage-save advantage, Bestow
Curse's temporary inaction constraint, and creature-transform/life-state cleanup. Real repeated
condition/read and damage/healing scenarios prove unchanged gameplay and owner release. The
new/related set passes 24 cases and the expanded 15-file behavior run passes **404 tests** in
31.36 seconds (`contextual-ownership-focused.log`). Both independent source/test reviews are clear.

The separate life-state recovery repro found 12 stale IDs per dying→alive cycle before the fix.
That is distinct from Gallery's two final contextual critical modifiers: both belonged to actors
still dying in that run, so they were valid live owners. Live Haste effects likewise explain the
arithmetic-factor increase. These distinctions are retained in `recorded-owner-causes.json` and
the repro evidence; type growth alone is not called a leak. Candidate 4 will repeat standalone
Gallery memory with per-name ownership diagnostics, full integration and final paired timings.

### Candidate 4 evidence and final owner audit

Candidate 4 is `ce0e4f000b88c4f36338b69bcf41c29b2666fe3e`. Its expanded fixed-world soak
passes again: 5+50 rounds, 44 stable matching phases, zero stale indexes/pending lineages or
log/spool/discovery failures, and 0.0019334421237977614 MiB/round. The physical 518-record log
has the exact source revision and complete cursor 8,412; 2,730,087 bytes. Gallery and full-suite
checks are separate; the fixed-world result does not cover every spell/attack producer.

Gallery's additional per-name census verifies the contextual fear-result growth is gone, but finds
more temporary expression rows missed by the earlier direct-return audit: Long Range, Threatened
ranged/spell attacks, Shield, Parry, Protection, Shocking Grasp's metal advantage and Disintegrate's
flat term. Eight explicit producers now opt out of registration locally. Six repeated native
attack/spell regressions preserve roll, damage and reaction outcomes and owner lifetimes; the
expanded affected suite passes 175 tests in 34.25 seconds after correcting an unsupported Shield
factory argument to an equivalent direct construction. The original failed test outputs remain.
No evaluator or modifier default changes. The census's remaining `cost` entries are traced to
Font-of-Magic spell-slot restoration removing a debit row without unregistering its exact owner;
that cleanup and its native resource/slot regression are being completed. At C4 round five all
other named modifier registrations have live value-row owners, including Haste and dying-state
modifiers. C4 therefore remains failed for the identified residual owners despite bounded history.

Independent timing-harness review found that per-request medians could hide additional deferred
AI steps. The final tooling retains raw per-kind data descriptively but compares complete external
steps through the next input boundary, including every automatic advance, with explicit semantic
workload comparability checks. Async spool awaited-write time is named as such; actual background
write timing is reported separately, never represented as zero work. Non-Gallery gate failure must
propagate into the final queue status. These diagnostic-only corrections are being independently
reviewed and mirrored into the trusted-base tooling, with its production source untouched. The
first 166/306 failure report remains historical evidence, not rewritten under the new grouping.

C4 Gallery24 completes all requested turns with traced memory 188,870,017→180,198,681 bytes
(−8.27 MiB), RSS 538.45→663.79 MiB, final event/log buffers empty, and a complete 1,066-batch
41,200,802-byte objective log. Its final 26 unmatched modifier registrations are specifically
Long Range 14, Threatened 4, Shield 6 and spent-slot `cost` 2. All have confirmed producer/removal
causes and reviewed working-tree corrections. The native-registry reduction from C3 (5,482→3,901)
shows the contextual fear fix worked, but does not waive these remaining owners. Name-count
comparisons explain active Haste/Weird/dying state; the next diagnostic also checks UUID membership
against live value rows/handler indexes so shared names cannot mask a stale owner.

The eight inline modifiers pass 175 affected tests. Font-of-Magic now unregisters the exact restored
slot debit after removing its row; repeated real conversion preserves sorcery-point, slot, action and
receipt outcomes. Its related suite passes 97 tests with 19 expected failures. Both reviews are clear.
C4's six named retirement pairs and twelve empty-registry log replays also pass. The remaining
Gallery parity pair and full suite are still finishing; the final timing launcher was stopped before
starting any timed job. The corrected diagnostic tooling and all remaining ownership changes will
be frozen together for candidate 5.

### Candidate 5 qualification in progress

The remaining eight inline reading suppliers, exact Font debit release and reviewed complete-block
timing tooling are committed at `ab0dae9c1a3f7bc333b4d46efa35029d3718e623`, frozen as
`.runtime/memory-game-log/candidate-5`. Baseline tooling changes are backed up and documented in
`harness-block-proof/baseline-harness-provenance.json`; trusted production remains unchanged.
Four functional probes complete, and aggregate timings exactly sum their recorded raw exchanges.
The mixed acceptance probe genuinely differs at the second episode's first actor, and is explicitly
non-comparable; it supplies no passing timing evidence. Spool blocks remain comparable despite the
new deferred boundaries (4 versus 6 advances in the sampled automatic block).

C5's expanded fixed-world soak **passes**: 5+50 rounds, 44 matching-phase comparisons, stable world
and owner counts, zero stale indexes, pending lineages or discovery/log/spool failures. Slope is
0.0019535310614724405 MiB/round, traced live bytes 1,291,274→1,391,849. Its physical 518-record log
carries the exact C5 revision and complete end cursor 8,412, with 2,731,701 bytes. Raw and independent
evidence are under `soak-qualification-5`. The same drained direct-worker/synchronous-spool scope
applies. Standalone Gallery will check actual UUID ownership, not merely matching names; broad
suite, parity and final paired timing remain open. The timing launcher requires an explicit reviewed
gate-release marker and will propagate failed or non-comparable lanes into its final status.

The complete C4 default suite finished successfully: **7,715 passed, 21 expected failures**, one
existing `VersionRows` fixture warning; 1,230.35 seconds. Raw/JUnit/provenance files are under
`default-suite-candidate-4`. C5's subsequent inline/Font changes remain tied to their own pending
full-suite run, not silently covered by this result.

C5's standalone Gallery24 run now completes with traced live bytes
188,128,096→183,279,961 (−4.62 MiB), against the trusted fixture's +682.80 MiB.
RSS rises 537.77→703.47 MiB, with a sampled peak of 705.42 MiB; traced live memory
and process RSS are distinct measurements. Final event and combat-log buffers
are empty. All seven samples have zero registered modifier or handler UUIDs
without live owners; queue indexes, pending lineages and discovery owners also
have no residue. The additional 76 value graphs match exactly 43 then 33 tiles
edited by Ice Storm and retained by those tiles. This changing-world diagnostic
does not replace the fixed-world soak, and its fresh identities do not supply
cross-candidate gameplay parity. The writer was active, not drained at sampling.

The complete C5 objective log contains 975 batches / 977 physical records and
38,521,467 bytes. It records 174 distinct completed native turn starts during
24 human turns: 221,387.74 bytes per native turn, or 1,605,061.125 bytes per human
turn, including the 1,458,763-byte header/startup. External spools and filesystem
allocation are separate. Evidence is under `diagnostics-qualification-5` and
`disk-per-turn-candidate-5.json`; no latency inference is made from this run.
The six named retirement pairs and all twelve disk-only replays pass on C5;
the Gallery parity pair and complete default suite are still finishing.

Querying `protocol_identity()` from frozen C5 again returns the trusted base's
protocol 1 / schema 20 / digest recorded above. The base-to-current diff for SDK
files and `server/protocol.py` is empty. Final timing remains pending, and no
regression has been waived.

C5's final functional gates now **pass**. The full default suite completes with
**7,721 passed, 21 expected failures**, one existing `VersionRows` fixture warning,
exit 0, in 1,124.06 pytest seconds. The final Gallery24 retirement-off/on pair
has identical native events/logs and byte-identical published updates across
1,119 report rows. Both objective logs have 970 batches and complete endings,
at 42,603,857 / 42,593,366 bytes. All 22 parity jobs, including the six named
pairs and twelve empty-native-registry replays, finish successfully.

The reviewed release marker `qualification-5-ready` starts final timing on the
unchanged C5 snapshot, serially: the retirement-off history-tail check, 60 paired
non-Gallery jobs and 732 Gallery jobs covering all 31 cases in both seat and AI
modes (AI-decision/off is inapplicable). `qualification-final-5-status.json`
records progress and preserves failures. Timing acceptance remains open; no
regression or non-comparable workload has been waived.

### Human-directed cost iteration

The human explicitly stopped the broad timing run after the first-refresh result
with 400 traps (six factions): 1,030 ms versus 234 ms at base. The completed first
two groups have 43/86 hidden-knowledge and 40/100 hidden-object regressions;
their twelve jobs passed functionally. The partial run remains under
`qualification-other-5`; unfinished samples do not qualify anything. The launcher
and its active child were stopped. No Gallery timing job started.

The requested process is now a committed checkpoint followed by a tight
profile → targeted change → exact-workload measurement → log/replay correctness
loop. Count game-thread cost and total CPU, not just the apparent request latency.
The human supplied feedback proposing serialization to bytes instead of deep-copy
handoff, payload-size analysis, and logging-off diagnostic attribution. Evaluate
these on real batches before choosing a change; moving cost to Start alone is
not an improvement. No timing regression is waived by this instruction.

**Gallery measurement correction:** the initial `logging_cost.py` called
`gallery_crowd.run` directly. Gallery's real CLI instead installs that entry as
`worker.main` and invokes `worker.run_process`, which collects and freezes the
import graph and disables automatic GC. The omitted bootstrap leaves a different
collection policy active. Accordingly, the initial C6/C7/C8 whole-fixture Gallery
cost results remain diagnostic and do not qualify production performance. The
corrected C8 comparison is recorded after iteration 3 below.
Their raw results are preserved; no numbers are silently replaced. This defect
does not concern the native trap fixture or invalidate the isolated serializer
call counts, log-value equivalence, or replay correctness evidence. The corrected
tool includes the real worker bootstrap inside the whole-fixture clock.
Corrected comparisons and startup attribution must precede further production
algorithm changes; the broad matrix stays stopped.

The first isolated six-faction/400-trap probe records first-refresh wall times
of 200 ms at base, 236 ms on C5 without logging, and 993 ms with logging. Waiting
for the startup writer solely as a diagnostic brings that refresh to 225 ms;
the excluded wait itself takes 527 ms and is not a performance pass. The startup
batch has about 6,440 event versions / 13 MB of JSON. A writer-only cold profile
finds 644 ms in JSON serialization versus 18 ms in compression. Native senses
and navigation code are unchanged from base, and this arena has no AI seats or
projection retirement. Evidence is under `trap-refresh-diagnosis`. Concurrent
cProfile output mixes Python 3.13 threads and is not used for attribution;
the isolated writer profile holds the main thread waiting.

Before Gallery starts, its two EndTurn/EndRound timing cases also require the
reviewed diagnostic correction: include every automatic Advance through the
next external input in the measured block. The tooling records raw inner
requests and rejects mismatched semantic workloads. Both source reviews and
lightweight aggregation checks pass, but real paired functional probes remain
pending. This checkpoint does not claim that unrun tool gate has passed.

#### Cost iteration 1: encode once, then hand off bytes

Checkpoint before this iteration: `2f6e0d9fb7`. Two alternative JSON encoders
were compared on real trap and Gallery batches; switching to a Python dump plus
stdlib JSON did not improve the trap batch and was slower on Gallery, so it was
rejected. GC instrumentation accounted for only about 21 ms during the slow
refresh and does not explain the main regression.

Three interleaved prototype pairs then replaced batch deep-copy handoff with
synchronous encoding and queued only bytes. The six-faction/400-trap refresh
median fell 1,058→251 ms; total setup/play/drain CPU fell 4,106→2,932 ms and wall
time 3,974→3,000 ms. Setup fell 378→331 ms, so this result does not hide the cost
there. Gallery Fireball fell 736→348 ms and whole-run CPU 5,718→5,059 ms;
Gallery startup rose 3,113→3,619 ms, which is explicitly included in the whole-run
cost. Every prototype log completed. These are prototype comparisons, not final
qualification of the production implementation or a waiver against base.

The resulting implementation has separate borrowed preparation and retained
snapshot helpers. Runtime preparation reaches synchronous encoding before play
or retirement resumes; the writer owns bytes and scalar metadata only. Header
and end snapshots are also encoded on handoff. Ordinary writer work is compression
and file I/O; a late loss passively decodes its own end bytes to mark both evidence
flags incomplete. Producer encoding failure loses the exact batch without stopping
play. Detachment transformations now reside in the existing data table.

Both source reviews are clear. The focused codec/writer/replay/transport/archive
run passes **26 tests** in 95.45 seconds, including mutable header/end resources,
nested event/log/grant/actor facts, subsequent batches, queue overflow, actual
encoding failure, and native/AI/orphan replay after registry reset. The saved
format and contents are unchanged. A fresh source comparison follows using
`devtools/performance/logging_cost.py`, whose whole-fixture wall/main-thread/process
CPU includes setup, play and writer drain. The full matrix remains stopped while
the human-directed cost iteration proceeds.

The C5→C6 comparison (`byte-handoff-cost-2`) completes all twelve
fresh jobs with complete logs. Three-pair medians: trap first refresh
1,011→255 ms, whole-fixture CPU 4,969→3,705 ms; Gallery Fireball 602→304 ms,
whole-fixture CPU 4,965→4,456 ms. Gallery startup rises 2,674→3,199 ms and is
included. The trap samples show improvement against C5, not acceptance against
base. The Gallery samples are diagnostic because of the worker-bootstrap
omission described above; they do not establish a production cost improvement.

#### Cost iteration 2: select the concrete record serializer

A main-thread-only call census finds 1,142 `encode_event` calls for 571 Fireball
versions through the `LogRecord` union adapter. The concrete model serializer
makes 571 calls and emits identical JSON values. Five interleaved in-process
samples of the same borrowed batch measure median CPU 100→53 ms. The production
change is to serialize the already-known record model directly. The file format,
facts, queue ownership and failure behavior stay the same. Evidence and diagnostic
scripts are under `fireball-cost-diagnosis`; injected diagnostic timings are not
whole-operation acceptance samples.

A separate same-format fragment prototype measures 26 ms with per-batch identity
memoization versus 24 ms with additional value-key construction. It is not yet
production code. Keep it separate from the duplicate-serialization fix so each
cost reduction has its own evidence and review.

The concrete-model change passes the 16 focused game-log, coverage, replay and
archive tests in 62.79 seconds (`concrete-codec-focused-corrected.log`). The first
invocation used the wrong archive-test directory and collected no tests; it is
retained separately and is not counted. Anti-OOP/ownership review is clear.

The concrete-serializer change is committed as C7,
`afa3bc90b3412ac2629e92ab42fea97dd8420a97`. Three fresh interleaved Fireball
pairs compare C6 `2edb6f5e3843ea7322f0138b2c3b51a67d1badd4` with C7; all six
jobs exit 0 and report complete logs, no writer failure and no lost batch.
Evidence is under `.runtime/memory-game-log/concrete-codec-cost`. The initial
summary's scalar-filter bug was corrected from the retained raw results;
the measurements were not rerun or replaced.

| Fireball median cost, milliseconds | C6 | C7 |
| --- | ---: | ---: |
| Logging portion | 118.77 | 67.55 |
| Complete operation | 253.55 | 200.52 |
| Startup | 2,706.46 | 2,243.80 |
| Whole-fixture process CPU | 3,800.76 | 3,523.25 |
| Whole-fixture main-thread CPU | 3,752.69 | 3,468.76 |
| Whole-fixture wall time | 3,891.07 | 3,618.45 |

These raw whole-fixture costs include setup, play and writer drain, excluding
imports, but omit the real worker bootstrap and use a different automatic-GC
policy. They are diagnostic C6/C7 comparisons, not production qualification.
Neither these timings nor the focused correctness tests establish no regression
against the trusted base. The broad matrix remains stopped.

#### Cost iteration 3: reuse identical fragments within one batch

The next authorized change reuses encoded private-grant and combat-log fragments
by object identity during one synchronous `LogBatch` encoding. Every original
occurrence remains in the same JSON format. There is no value-key construction
or cache surviving the batch. The scope is the existing `event_record` and
`game_log` encoding path; writer ownership and saved replay semantics stay the
same. This iteration is separate from C7 and is in progress. Its focused
correctness/replay checks and exact-workload performance measurements are pending;
the earlier fragment prototype is not production acceptance evidence.

The fragment implementation preserves every repeated occurrence while reusing
only its JSON bytes. The six new encoding-contract cases first pass against C7;
then all 22 encoding, writer, replay and archive tests pass against the new code
in 38.27 seconds. A real Gallery Fireball run compares every JSON value and the
validated record against C7's concrete-model encoder at each handoff: header,
three batches (including the 15,586,277-byte Fireball batch), and ending all match,
without duplicate keys. That instrumented run is correctness evidence only.
Independent review found an empty-map shortcut could normalize malformed values;
it is corrected to retain the prior serializer's behavior, with focused coverage.

The final malformed-input checks preserve rejection of empty lists/booleans,
retain the old null representation, and convert a recursive log's error to the
same caught encoding-failure category. All ten focused encoding cases pass;
the independent implementation review is clear. The shared writer/replay tests
already passed above. The C7/C8 comparison uses the same Fireball and 400-trap
workloads, serially with startup/drain CPU recorded. The initial Gallery runs
share the worker-bootstrap omission above and remain diagnostic.

C8 is committed as `4e445288e3917878281b65d13c15f65d8c110ec8`. Its raw
`fragment-codec-cost` results do not support a whole-fixture CPU win: Gallery
process CPU rises about 2.4% at the median amid substantial variation, despite
lower operation/logging times. Startup attribution is ongoing; a profiler's
apparent allocation hotspot must not be treated as an algorithmic cause before
checking collection callbacks and the correct worker entry. No further
production algorithm change or broad timing restart is justified by those raw
Gallery numbers. The corrected worker-bootstrap comparison is recorded next.

The corrected `worker-entry-base-check` completes three fresh trusted-base/C8
Fireball pairs through the actual worker entry, with bootstrap, setup, play and
writer drain inside the whole-fixture clock. All six jobs complete functionally.
The measured cost gate still **fails**:

| Median cost, milliseconds | Trusted base | C8 |
| --- | ---: | ---: |
| Fireball operation | 163.51 | 178.36 |
| Startup | 1,389.56 | 1,630.20 |
| Whole-fixture process CPU | 2,406.83 | 2,751.82 |
| Whole-fixture main-thread CPU | 2,406.83 | 2,700.12 |
| Whole-fixture wall time | 2,429.97 | 2,814.46 |

The operation, startup and process-CPU increases exceed their observed
within-source spreads; the CPU gap is not waived. Separately, GC callbacks in
the earlier direct-entry diagnostic confirm a 263.82 ms generation-2 collection
that collects zero objects (`fireball-cost-diagnosis/ai-initialization-gc.json`).
That collection explains part of the misleading attribution in the old harness;
it is not evidence for a reducer change. The production reducer is unchanged by
this investigation.

#### Cost iteration 4: assemble one flat batch payload

A prototype under the actual worker bootstrap emits exactly the same bytes for
all three real Gallery batches. Five interleaved encoding-only pairs reduce
median CPU for the startup batch from 54.59→44.72 ms and for the Fireball batch
from 29.14→22.30 ms (`fireball-cost-diagnosis/flat-components.json`). These are
repeated codec measurements on the same batches, not fresh whole-game samples
or proof that the remaining base regression is resolved.

The production edit is limited to flat assembly in `dnd/player/game_log.py`,
removing three intermediate assembly helpers. It retains the same fragment
reuse, JSON bytes, writer ownership and replay contract. Focused correctness
and fresh whole-fixture cost results are recorded below.
The overall plan remains in progress and the broad matrix remains stopped.

The flat-assembly implementation passes all 26 focused encoding, writer, replay
and archive tests in 36.55 seconds (`flat-codec-focused.log`). Exact production
diff review is clear, including byte order, empty rows, borrowed-value lifetime
and the malformed-recursion failure boundary. Fresh production comparisons
against C8 and the trusted base use the corrected worker bootstrap.

C9 is committed as `a7ff476beb74020de9dc86c8bcc4af855af913fe`.
`flat-codec-worker-cost` completes nine fresh jobs: three interleaved samples
each of the trusted base, C8 and C9, all through the actual worker entry.

| Fireball median cost, milliseconds | Trusted base | C8 | C9 |
| --- | ---: | ---: | ---: |
| Complete operation | 161.210 | 168.014 | 161.127 |
| Startup | 1,257.755 | 1,557.052 | 1,519.434 |
| Whole-fixture process CPU | 2,245.367 | 2,563.372 | 2,556.348 |
| Whole-fixture main-thread CPU | 2,245.369 | 2,510.288 | 2,508.497 |
| Whole-fixture wall time | 2,267.579 | 2,653.939 | 2,641.553 |

C9 closes the request-time gap for this Fireball lane. Startup and whole-fixture
CPU remain slower than the trusted base beyond the measured noise spread;
neither is waived. One operation result does not complete the timing matrix or
qualify the whole plan.

The next attribution probe uses the actual worker with automatic GC disabled.
Its single base/candidate startup pair measures `begin_projections` CPU
43.47→310.52 ms within `initialize_audiences` 59.25→369.13 ms. The AI's initial
reduction takes 20.50 ms; startup log preparation takes 13.12 ms and submission
71.09 ms. These nested component timings are not additive qualification samples.
Native session creation is 1,253→1,154 ms in that one pair, which is not a claimed
speed gate. Raw evidence is in `fireball-cost-diagnosis/startup-components-*.json`.
Initial projection construction is the largest measured unresolved startup cost
and is the next profiling target. No client/schema change or gameplay shortcut
is implied; further edits must follow the measured cause and preserve seat/replay
equivalence. The broad matrix remains stopped and the overall plan in progress.

#### Cost iteration 5: reuse the already composed contact before-values

The corrected startup profile localizes most projection cost to 24,954 calls of
`_composed_contact`, with about 2.65 million UUID hashes. `apply_settlement`
rebuilds entity/object before-values by visiting every member even though its
existing composed view already owns the preceding settlement's contact value.
Evaluate reusing that contact with a frozen copy of its current member index on
first touch, before any membership mutation for that identity. Keep the existing
composition when there is no prior view, and leave after-values, effect merging,
visibility rules, saved facts and protocol unchanged. Review multiple member
updates/removals and terminal departure, then compare complete output against the
old implementation and run the composition oracle before measuring this change.
No persistent cache or additional state is proposed.

The implementation adds one stateless helper and changes only the four before-
contact sites. Independent reviews confirm the prior-view and first-touch
membership invariants, including removals, resets and witnessed departures.
Four new entity/object × observer/contact-removal cases first pass against C9;
all 47 selected composition, audience, summon, optical, retirement and replay
tests then pass on the change in 14.33 seconds. A real Gallery diagnostic compares
every complete composed change, member snapshot, view, holder index and working
cell array against C9's original function on an independent copy. All 66
settlements match, and the game log completes. Injected-copy timings and cycles
from that diagnostic do not qualify production latency or memory.


C10 (`2e388add48`) completes a fresh nine-job base/C9/C10 comparison in
`contact-before-worker-cost-2`. Fireball medians are 161.84/169.84/168.88 ms,
within the measured base spread of 17.10 ms. Startup is
1,353.55/1,647.76/1,634.87 ms and whole-fixture process CPU is
2,490.87/2,747.83/2,789.66 ms. This comparison demonstrates no material startup
or whole-fixture win from C10, and the roughly 12% CPU gap remains unwaived.
The first incomplete attempt is retained separately and supplies no acceptance.

A same-input diagnostic then times both implementations at every contact call,
asserting identical results before continuing the actual worker fixture.
Initial before-contact capture takes 74.72 ms CPU with the previous algorithm
and 7.45 ms with C10 across 12,477 calls. The original after-contact selector
still takes 75.42 ms across 12,844 calls; a single-pass prototype takes 57.69 ms.
All comparisons agree, including the subsequent operation. This local cost
reduction is not a whole-fixture gate: the instrumented run executes both paths,
and its clocks are injected. Raw evidence is
`fireball-cost-diagnosis/contact-counterfactual.json` and its script.

#### Cost iteration 6: select a composed contact in one pass

Replace only `_composed_contact`'s temporary member-to-contact dictionary and
second-pass maximum lookup with one scan that collects members and retains the
maximum `(visual, -member.int)` contact. Preserve missing-contact behavior,
empty output, observer membership, tie-breaking and all before/after values.
No persistent cache, new state, field, API or gameplay change. Check both entity
and object contacts through settlement output and the cold-composition oracle,
then compare the whole workload against base and the preceding candidate.
Independent anti-slop and anti-OOP review remain required. This small measured
cost is part of the unresolved initial projection cost, not a substitute for
closing the startup/CPU gate or qualifying the rest of the matrix.


Iteration 6 implementation and both source reviews are complete. Eight explicit
entity/object, sight-priority, UUID-tie and observation-order cases also pass
against C9's original selector (19 composition tests total). The candidate then
passes all 55 selected composition, audience, summon, optical, retirement and
replay tests in 15.80 seconds. A real Gallery differential loads C9's original
selector and settlement function together: all 66 complete settlement changes,
member snapshots, composed views, holder indexes and working cell arrays match.
The objective log completes. These diagnostic copies are not latency or memory
qualification. Whole-fixture measurement follows this checkpoint.


C11 (`fd9d0fd72e`) completes nine actual-worker base/C9/C11 jobs in
`contact-selector-worker-cost-2`. Median Fireball is 160.37/162.26/164.22 ms,
within the base's 24.39 ms spread. Startup is 1,326.86/1,647.72/1,555.04 ms;
whole-fixture process CPU is 2,345.23/2,770.36/2,717.28 ms. The startup median
falls by 92.68 ms from C9, but the base gap remains. Process-CPU spreads are
259.27/260.00/193.01 ms; the smaller C9→C11 CPU difference is not a robust
whole-fixture win. The first relative-PYTHONPATH invocation fails during import,
with no workload executed; its artifacts remain separate. No regression is waived.

An unprofiled C11 attribution run measures `begin_projections` at 234.22 ms CPU
and `initialize_audiences` at 305.96 ms; the previous C9 diagnostic measured
310.52/369.13 ms. Startup log preparation/submission takes 12.92/60.31 ms and
initial AI reduction 21.08 ms. These are nested single-run attribution figures,
not a new timing gate. The remaining projection cost is still the largest
localized startup addition.

#### Cost iteration 7: omit unchanged contacts from initial-reset recomposition

The actual-input census finds 9,490 object-contact names in initial refreshes,
of which 6,840 equal the same member's previous value, plus 870 equal entity
contacts out of 1,530. Ordinary delta rows have no repeated equal values in this
fixture. An initial reset currently reselects each such contact across all its
holders even though that member's contribution did not change.

For initial observations with a prior member snapshot only, narrow the entity
and object invalidation sets to changed/new/deleted contacts. Compare each old
value with the reset's changed-map value; absent means removed, and changed
values win if a key is also in the removal set, as the shared fold already does.
Continue every sensory fold, event, settlement, cell/light update and publication.
No new state, cache, field, special AI path or changed disclosure rule.

An ignored prototype compares complete states and changes against C11 on all
66 real Gallery settlements, with identical results and a complete log. Its
old-first same-input CPU sum is 206.68→105.01 ms; deep copies and injected clocks
make this attribution evidence, not whole-fixture qualification. Review reset
removals, repeated values, later changes by another member and original before-
values, then run the existing composition/replay oracles and full-workload
comparison. Raw census and prototype records are in `fireball-cost-diagnosis`.


Both iteration-7 reviews are clear. Filtering requires the composed view
captured at settlement entry as well as the prior member, so preloaded members
still populate a first view. Four explicit reset/handover/preloaded-view cases
pass against C9 (23 composition tests total); the candidate passes 59 selected
composition, audience, summon, optical, retirement and replay tests in 15.58
seconds. Production Gallery differential against the original C9 selector and
settlement matches all 66 full composed states and changes with a complete log.
The preceding C11 source is preserved in `candidate-11` for the fresh paired
comparison. No full-suite, memory or broad timing result is transferred to C12.


C12 (`a647b04dde`) completes all nine actual-worker jobs in
`unchanged-contact-worker-cost`. Base/C11/C12 Fireball medians are
165.42/157.54/157.90 ms; startup is 1,304.76/1,496.39/1,423.75 ms and whole-
fixture process CPU is 2,376.71/2,573.95/2,519.57 ms. C12 reduces startup
72.64 ms from C11 while leaving the operation unchanged. The remaining base
regressions are 118.99 ms startup and 142.86 ms CPU (about 6%); they exceed
base/C12 spreads of 89.25/27.75 ms and 81.15/79.36 ms respectively. Both remain
failed and unwaived. This does not qualify the other timing lanes.

#### Cost iteration 8: avoid merging untouched lights during initial refresh

The remaining projection profile contains repeated light-source merging. Every
initial observation currently adds all known light identities to the merge set,
even when only one member reset and other sources have identical contributors.
An ignored actual-input prototype avoids that work, but review finds a changed
edge: clearing a last removal-only entry that the old global sweep leaves behind.
It is not adopted merely because this Gallery fixture matches.

A narrower variant retains exactly the old global initial coverage: final
member source/removal keys plus the prior view's light-source keys. Ordinary
event and departed-member names remain unfiltered. With an existing prior view,
add only the intersection of that global set and the old source/removal keys
of members reset in this settlement. With no prior view, add the entire old
global set. This preserves the old removal-only edge and source arbitration;
all changed inputs still run through the existing merger. It adds only a local
set, with no new owner, format, field or disclosure behavior.

Both reviewers prove the omitted identities have unchanged contributors,
revisions and merge order. The narrower prototype matches all 66 actual Gallery
settlement changes and full states, with a complete log; old-first CPU sums are
102.38→87.22 ms, diagnostic only. Before adoption, exercise source disappearance,
lower-revision fallback, repeated resets, the known removal-only edge and first-
view initialization against the old implementation. Then run the related replay
checks and whole workload. The broad matrix remains stopped.


C13 implements only that narrowed initial-light invalidation. All five explicit
edge contracts pass on unchanged C12 first (28 composition tests). The candidate
passes 64 selected composition, audience, summon, optical, retirement and replay
tests in 16.68 seconds. Both final source reviews are clear. The production
Gallery differential matches all 66 complete states and changes against C9's
original selector/settlement, with a complete objective log. Fresh direct-base
measurements of both the 400-trap and Fireball fixtures follow this checkpoint;
no broad performance or later-source functional qualification is inferred.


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
fixed-world soak passes 50 measured rounds with 44 stable phase comparisons
and 0.001983 MiB/round growth. An independent artifact audit confirms both.
The standalone Gallery owner census, all 22 named/Gallery parity and replay jobs,
and the independent physical audit of all 16 logs also pass. Gallery's changing
world grows 26.42 MiB in traced memory and 243.75 MiB RSS from startup; its seven
sampled modifier/handler ownership checks are clean, and final retained events
and combat-log rows are zero. This is not a flat-memory claim; the fixed-world
soak supplies that growth gate. Timing still fails and the broad matrix stays stopped.

#### Cost iteration 9: read condition-record fields once per version

The focused 400-trap startup profile finds 63,600 accesses to Pydantic's class
field descriptor while normalizing 1,600 condition-event versions. In
`prepare_version`'s existing model-conversion branch, bind
`fields = rule.model.model_fields` once, then use that mapping inside the existing
filter. Keep validation, passive context, field order and all recorded values.
No cache, retained state, new format or alternate event path is introduced.

The ignored same-input counterfactual (`trap-preparation-c13/result.json`)
prepares the same 6,440 startup versions four times per variant in alternating
order. Median thread CPU is 63.343→55.160 ms, and every paired difference is
positive. Both variants produce identical 12,953,606-byte batches. These are
injected preparation clocks, not whole-fixture qualification. The approximately
8 ms saving does not clear the remaining startup/CPU or summon timing failures.
The hoist is implemented in the C14 checkpoint. Anti-slop, anti-OOP and plan
reviews are clear; all 24 selected log coverage, encoding, failure-path and
disk-replay tests pass. The first selected run exposed a pre-existing assertion
that compared serialized order of set-valued observation grants after decoding.
It reproduces on unchanged C13; the corrected assertion compares those three
grant memberships as sets and preserves all other fields and list ordering.
The corrected contract passes 1,000 identity cases against C13 as well.
The human requested integration and commitment of all pending fixes at this
checkpoint. Fresh whole-trap base/C13/C14 comparisons remain pending, and no
timing regression is waived. C13's full qualification remains attributed to C13;
C14 has the focused evidence above. No SDK/client/protocol change or handoff is
required; the protocol remains version 1 / player schema 20.
