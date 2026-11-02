# Monty against the native AI: friction and behaviour log

Evidence for `MONTY_VS_AI_PLAN_2026-11-01.md` (b4 and c2). Each entry gives the call or log line it comes from.

## Session cost (the human, 2 November)

"make this sessions to have optimal play trading off token spent vs number of turns you need to take to interactively
discover information vs information you get automatically ... track those variables automatically for each session
so you can compare / with respect to number of turns/actions taken".

- **Measured:** the Monty journal records `mcp_reply` for every tool call: the characters sent and read.
- **Per-call cost (side note, 2 November):** each call also makes the agent reread its conversation and reason
  again, which Monty cannot see. `reread_chars` is its lower bound: every call rereads the session's earlier Monty
  exchanges. It grows with the square of the calls.
- **Report:** `python -m monty_sandbox.costs events.jsonl` prints, per session:
  - MCP calls, executes, refusals and failed executes;
  - host calls, committed commands and ended turns;
  - per-command and per-turn ratios.
  - Characters / 4 approximates tokens. The agent's own reasoning is not visible to Monty.
- **Cost is read next to outcome:** a cheap turn that wastes its action is not better (see F6).

| Showdown run (seed 7, seat Party) | Executes | Commands | Turns | Executes / turn | Read chars / turn | Sent chars / turn | Reread chars / turn |
|---|---|---|---|---|---|---|---|
| Rounds 1–3, no helpers, discovering the wire | 35 | 15 | 6 | 5.8 | 13,641 | 3,680 | ~330,000 |
| Rounds 3–5, own helpers redefined after resume | 6 | 8 | 4 | 1.5 | 4,504 | 1,799 | 22,646 |
| Rounds 5–6, `game_view` plus the saved `do` toolkit | 3 | 6 | 4 | 0.75 | 3,563 | 948 | 9,195 |
| Rounds 7–9, fresh agent with `game_view`, `game_options`, `game_do`, `game_end_turn` | 7 | 13 | 7 | 1.0 | 3,201 | 483 | 16,011 |

- **First row:** reconstructed from the old journal and the saved replies (`mcp_reply` did not exist yet). Its reread
  approximates the open_session reply as 7,200 characters.
- **Second row:** `monty_sandbox.costs` output. It played badly: a stale-variable move, and the cancelled shot of F6.
- **Third row:** one execute per turn.
  - Its read characters are mostly the open_session reply: the guide plus the loaded toolkit.
  - Reread grows with session length, so rows of different lengths compare only roughly. Compare equal turn counts.

- **Fourth row:** no toolkit; one execute per turn. Reading is mostly the session opening (guide 6k characters).

## Frictions (Monty)

**F1. No situation view.**
- `game_read` gives status, audience and record counts only (`record_bytes` 813,441 at the start).
- To learn who I am, where everyone is and their hit points took five executes:
  - initialization `bodies` for names and HP (they carry no positions);
  - `choices` target sets for positions and distances;
  - the HUD for resources.
- Allies appear in `choices` only when the current actor can target them.
- Terrain (levels, ladders, the tower the skeleton archer used) is not readable without folding `world_updates` and
  the sensory rows.
- **The human's direction (2 November):**
  - "that is why we have monty so agent receives data structure with postprocessor (foldign?) within it rather than
    raw stream";
  - "if you already have it use that";
  - "keep down the toekns as much as possible".
- **Fixed:** `game_view(game_ref, after)`.
  - Monty folds the seat's own records with the engine's player fold, the one native AI seats use. It does this
    lazily, when the view is asked for.
  - The view gives: the round, who acts, its resources, and every known creature as rows under one header (HP,
    place, feet from the acting actor, who sees it now, changing conditions). Fallen creatures are listed apart.
  - Log lines after a cursor, without per-step lines and with repeats collapsed.
  - Standing traits appear only in the first view.
  - Size: the first view is about 2,000 characters; a turn view about 1,100.
  - Folding the showdown's 72 records takes 140 ms cold and 0.07 ms per operation after.
- **Not shown yet:** terrain (levels, ladders, cover). Positions carry z in 5-ft steps.
- **Test gap:**
  - Monty's tests have no real game: the in-process server needs the engine's full stack.
  - The view is accepted by live play here. A recorded fixture would be 820 KB for this encounter.

**F2. Refusals were opaque. Fixed in `9ce3c9496`.**
- `execute` with `wait_ms` 20000 returned only "Error executing tool execute". The reason was in `mcp.log`.

**F3. What happened is not in the answer.**
- After `game_act` the reply is a receipt and status. The outcome (hit, miss, damage, the AI turns that followed)
  needs `game_events` and a walk over `lineages[].events[].combat_log.compact`.
- Those lines come in lineage completion order, not chronological order. For example "Goblin Archer takes 5
  bludgeoning, gains Prone" is printed before "jumps (14, 10, 2) → (15, 12, 0)".
- Fire damage to objects reads "Unknown takes 40 fire".

**F4. Multiattack targeting.**
- The guide says "Targets are ordered and may repeat".
- Two targets for "Multiattack: 2 × Longbow" preview as "Additional targets require a multi-entity action": the
  multiattack takes one target and applies twice.
- Preview said so, so this cost one round trip.

**F5. Lost helpers on restart.**
- The MCP restart lost the REPL, which is expected.
- Resume with `expected_attachment_epoch` worked.
- My helpers had to be pasted again: `save_as` / `export_tools` exist, but nothing prompts their use.

**F6. A silently cancelled action reads as committed.**
- Scout "Multiattack: 2 × Longbow" at the Skeleton Archer: receipt `committed`, no combat log line.
- The only trace is event 1398, `phase: cancel`, `cancellation.phase: declaration`, `action_economy_spent: false`,
  `outcome_code: null`.
- The agent cannot tell its turn did nothing, or why.
- **Second case, with a confirming preview:**
  - Sorcerer at (18, 17, 0), the archer at (20, 8, 4) and `seen_by` it.
  - "Fire Bolt": preview `can_confirm: true`, receipt `committed`.
  - Event 1434 is a `spell` fact with `phase: cancel`, `cancellation.phase: declaration`, `outcome_code: null`,
    `area_propagation: line_of_effect`.
- **Asymmetry:** both party ranged attacks on the archer up its tower died this way, while the archer's shots down
  resolve ("Skeleton Archer misses Sorcerer").
- **Root cause, reproduced in-process** (`random.seed(7)`, Sorcerer at (18, 17, 0), Skeleton Archer at (20, 8, 4)):
  - The engine's message is "A physical barrier blocks this action" (`base_actions.py`, `can_reach_between`).
    `cancellation.outcome_code` is null, and the message is not projected to the seat.
  - The Sorcerer only hears the archer: it is in `senses.entities` but not in `senses.seen`. Choices offer a heard
    creature as a target, which D&D allows.
  - The authoritative trace is blocked by the tower's upper-storey directional walls, at (20, 11..12, 2..4) on
    bands 2–5.
  - The subjective trace passes because the seat does not know those walls. A wall is published through its owner
    floor, and a ground observer cannot see the tower's upper floors, even though the walls' outer faces stand in
    its view.
- **Monty side, fixed:** `game_act` returns `outcome.cancelled` (action, phase, economy spent, reason). The agent now
  reads "cancelled at declaration, nothing spent" instead of a bare `committed`.
- **Engine gaps, logged, not fixed in this phase:**
  - The seat is not told the outer faces of walls on storeys whose floors it cannot see. This is sensory publication,
    with a performance cost to measure.
  - A cancellation's reason does not reach the player; it would need a field on the wire's `ActionCancellation`.
- **Harness note:** `view.STEP` drops movement lines by matching log text (tracker's note); a fact-kind filter
  would be sturdier.

## Native AI behaviour (c2)

**A1. A wounded archer jumps to its death.**
- Goblin Archer at 4/10 HP shot the Knight, then "jumps (10, 11, 2) → (11, 14, 0)", "takes 6 bludgeoning",
  "has been defeated!".

**A2. An archer leaves height for melee and lands prone.**
- The other Goblin Archer (full HP) shot the Knight.
- It walked the ledge "(10, 8, 2) → … (14, 10, 2)", then jumped "→ (15, 12, 0)": "takes 5 bludgeoning",
  "gains Prone".
- It landed next to the Knight, who killed it next turn with advantage.

**A3. The ogre walks away from the Knight to chase the Scout.**
- After its attack: "(17, 12, 0) → … (9, 16, 0)", 40 ft, taking the Knight's opportunity attack (missed).
- Plausible target choice (the Scout is softer). Kept as an observation, not a defect, until the harness shows it
  costs the AI.

**Good: shoot and step out of sight.**
- Skeleton Archer: "misses Sorcerer", "moves outside current perception". It was unseen by all three party members
  next turn.

## The AI-vs-AI harness (plan step a)

`PYTHONPATH=. python -m devtools.ai_turn_log encounter.vertical_showdown --seeds 1 2 … --output log.jsonl`.

- **How it plays:** every slot plays `builtin.basic` through the AI tests' own composer (`tests.ai.support`).
- **One row per decision:** round, actor, outcome, action and target (from the decision's row id), place before and
  after, every HP change, and the decision's own `DECISION_TOTAL` time.
- **The summary:** decisions, outcomes, actions, decision time median and p90, and self-damaging drops (the actor
  ends two or more steps lower and loses HP).
- **Seeds do not replay a game:** entity UUIDs come from `uuid4`, and the policy breaks ties on keys holding UUIDs.
  Changes are therefore judged on distributions over several seeds, before and after, interleaved. "Before" runs
  from `git archive HEAD` in a scratch copy.

**Engine crash found by the harness:**
- "Damage must be greater than 0 instead of -1": an unarmed strike at Strength 6 rolls 1 − 2.
- Fixed in `Dice.roll`: damage and healing totals are at least 0.
- Regression: `tests/engine/test_dice_event_semantics.py::test_a_negative_damage_bonus_never_makes_damage_negative`.

## AI changes (c3), from first principles

**Movement has a purpose:**
- to reach a place to strike from;
- or to explore when no foe is known.

**Falls (A1, A2):**
- A jump is `airborne` in the AI's spatial semantics.
- Landing two or more steps below the start is a fall, so its risk is the expected 1d6 per 10 ft.
- A fall whose worst case could kill is never taken.
- The engine already applies fall damage ("takes 5 bludgeoning, gains Prone"); the AI did not price it.

**After a strike on a creature that still stands:**
- The first versions were refuted by the harness. "Hold" cut damage per round; "do not close in" sent creatures
  wandering through the explore rule.
- The rule kept:
  - the actor closes in only if its strongest attack had no target where it began the turn (the ogre after its
    javelin, greatclub 15.5 against javelin 8.5);
  - otherwise it holds (archers keep range and height);
  - a post-strike move must make progress (exploring is for when no foe is known).
- Reach is observed from the seat's own choices at the turn's first decision; nothing is looked up by name.
- The skeleton archer's "shoot then step out of sight" in the first log was the explore rule wandering. In the
  original AI's post-strike moves it jittered between (20, 10, 6) and (20, 12, 6).

**Showdown, 8 seeds × 150 decisions** (damage counts only damage to others):

| | Self-damaging drops | Jumps | Moves | Rounds reached | Damage per round | Decision ms median / p90 |
|---|---|---|---|---|---|---|
| Before | 40 | 80 | 378 | 51 | 23.0 | 50.2 / 104.2 |
| After | 11 | 45 | 242 | 62 | 25.6 | 48.0 / 112.0 |

- **Remaining drops:** the Cult Fanatic (full HP) takes about 1d6 to reach melee range for its touch spell, and archers
  with no target from their ledge come down to find one. Both are priced choices.
- **Not done:** a danger measure per place (stepping into cover after a strike) and Hold Person on the same target
  again.

## Monty: acting by name (F7)

**F7. Every agent writes the same target resolver.**
- Each session wrote a helper to turn "Fire Bolt at 9c9af048" into target-set indices: about 1,500 characters,
  re-sent or re-loaded every session.
- Mine used list offsets where native binding indices belong, and worked by coincidence.
- **Fixed** (`monty_sandbox/intents.py`, pure functions over Choices, tested on a Choices response):
  - `game_options`: the available actions with creature target ids; object targets counted apart (the Heavy
    Crossbow listed 76 walls and crates).
  - `game_do(action, target | at | toward)`: `toward` takes the action's reachable place nearest a creature's last
    known place (from the fold) or a given place. It returns done, log and cancelled actions, or why not.
  - `game_end_turn`.
- `monty_sandbox.costs` counts commands and turns from these as well. Before the fix it reported 0 for a session
  that played 13 commands.
- **Seen in play:**
  - `toward` refuses when a creature's last place is unknown ("No known place for 9c9af048" after the archer moved
    unseen).
  - Options list allies as creature targets too: a naive policy cast Light on the Scout. Factions are in the view.

## Full-length games and the next AI findings

**Full games.** 8 seeds, cap 600 decisions, before (`git archive` of the commit before c3) against after, interleaved
(`devtools.ai_turn_log`):

| | Ended | Party / garrison wins | Rounds to end | Self-damaging drops | Damage per round, ended games | Decision ms median / p90 |
|---|---|---|---|---|---|---|
| Before | 8 / 8 | 7 / 1 | 8–16 (median 9.5) | 46 | ~21.9 | 44.9 / 91.9 |
| After | 7 / 8 | 5 / 2 | 10–17 (median 14) | 7 | ~21.4 | 44.3 / 86.4 |

- **Decision time:** "after" was slower in 3 of 8 seeds (per-game median), so no slowdown.
- **Longer games:** before, garrison creatures ended games early by falling to their deaths. The garrison now wins
  more often.
- **Seeds:** they do not replay a game (UUIDs), which deviates from the plan's "seeded replay". Judged on
  distributions instead.

**A5. Exploration stalemate** (seed 7 after, still active at round 94):
- The Skeleton Archer on its tower and the Sorcerer on the ground perceive neither each other nor a last known place.
- Both "explore" every turn without memory across turns: the archer shuttles (22, 8, 6) ↔ (22, 10, 4), and the
  Sorcerer wanders and jumps.
- Before, such games ended because the archer jumped off its tower.
- **Next principle to apply:** exploring should go where the seat has not been or seen recently, which needs memory
  across turns; and a foe's last known place should outlast its loss from view.

**A4. Control before damage, decided by rule order alone.**
- `hostile_control` comes before `direct_damage`, so any control candidate beats any damage. Hold Person on a 10-HP
  goblin archer beats a Fire Bolt that would likely kill it.
- Example: seed 1 (after), the Sorcerer cast Hold Person five times in four rounds on one goblin archer.
- Fixing it needs control and damage in one currency (the save chance is not in the seat's data). Not done by guess.

**Re-applying a condition (committed).**
- Control counts a hostile only for condition keys the action would newly establish (its target effect's
  `condition_semantic_keys` against the hostile's folded condition keys).
- 8 seeds × 200 decisions: Hold Person cast on a repeat target 30 → 27; damage per round 24.1 → 23.6; decision
  median 45.6 → 44.3 ms.
- **Engine data gap found:**
  - Conditions report their behavior id (`condition.paralyzed`), and profiles built by `spell_utils` use content ids
    (`condition.paralyzed`).
  - Hold Person and Hold Monster, Sleep, Web, Entangle, the potions, and 66 lines of the AI's own
    `action_semantics.py` use legacy class paths (`dnd.conditions.Paralyzed`). These match only conditions without
    a content binding.
  - Unifying the vocabulary is an engine content sweep, not done here.

## Trial 2: a fresh game against the improved AI (seed 11)

**Cost:**
- I played the party from a fresh session with `game_view`, `game_options`, `game_do` and `game_end_turn`.
- 12 executes for 12 turns and 27 commands, 0 failed executes.
- Per turn: 614 characters sent, 3,340 read, 26k reread lower bound.
- Trial 1 (raw stream): 5.8 executes, about 3,700 sent and 13.6k read per turn.

**Play:**
- Scout's longbow dropped a goblin archer.
- The Cult Fanatic paralysed the Knight (Hold Person).
- Fireball on the ledge killed the second archer and left the Fanatic at 3 HP; it held concentration.
- **A6, observed:** the Fanatic recast Hold Person on the Knight, who was already held. Recasting ended its own
  concentration, freed the Knight, and the new cast was saved.
  - The "control values only new conditions" rule could not see it: Hold Person's profile named
    `dnd.conditions.Paralyzed`, while the Knight's condition reports `condition.paralyzed`.
  - Fixed by the condition-key sweep below.
- Magic Missile ×3 killed the Fanatic; Scorching Ray ×3 killed the Skeleton Archer (in sight this time, not
  cancelled); Knight, Scout and Fire Bolt killed the Ogre in round 5.
- **A5, seen from the player side:** the last Shieldwing Imp was never perceived. Nine Search actions over rounds
  5–8 found nothing, and no imp turn line appeared. The game cannot end.
  - In AI-vs-AI games imps do engage (80 melee attacks after, 51 before), so it is probably stuck somewhere out of
    perception. A seat cannot see why.

**F9. Multi-target spells through game_do.**
- Magic Missile's darts and Scorching Ray's rays need one target index each.
- `game_do` took one target, so both were cast with raw `game_act`.
- **Fixed:** `targets=[id, ...]`, in order, repeats allowed.

## Condition keys: one vocabulary (engine content)

- A condition reports its content id as its semantic key (`condition.paralyzed`, `condition.spell.hold_person`).
- 33 target-effect and self-setup profiles in the spell, potion and monster-trait modules named conditions by
  legacy class path. The AI's "already has it" checks (control re-application, self-setup suppression) could never
  match them.
- **Fixed:** they now take keys from the content registry at action time through
  `spell_utils.condition_content_keys`, as `spell_condition_profile` already did. The tests pinning the old strings
  now expect content ids.
- **Left as they are:** Entangle and Black Tentacles restraints (no content declaration), `RecklessAttacking` in
  the AI's own semantics, and the AI semantics' action keys (a different namespace).
- **Process slip:** I ran the explore-memory comparison while editing these files, so its "after" seeds mixed
  code. It is discarded and must be rerun.

## F6 fixed: walls over open air are seen through their material (the human: "start the f6 fix")

**Rule.** A boundary above Z 0 whose outer cell at its storey has no support (an upper storey's exterior wall, a
ledge's parapet) is in the surface index, as a tall boundary is. A ground observer sees it through samples of its
material (`boundary_surface_sight`) and learns it. Its own reach check then agrees with the engine's, and an
attack at a creature behind it is no longer offered and then cancelled.
- The outer face over air is also observed from a visible floor in the outer column below the top (as a hanging
  facade).
- The index follows tile creation, removal and elevation beside the wall (`_refresh_open_air_surfaces`).
- Tests: `tests/engine/test_exterior_wall_contacts.py`. All three fail on the baseline.

**Cost, showdown.** 130 of 196 boundaries hang over air; 2 were in the index before. Party senses, interleaved:

| Step | Full recompute per observer | Incremental step |
|---|---|---|
| Base | ~15 ms | ~11 ms |
| Naive F6 | ~36 ms | ~90 ms |
| A creature's move re-tests no surface (it changes no line or light) | ~40 ms | ~65 ms |
| The grant row compares volume grants only (surface reads never reach the table) | ~37 ms | ~34 ms |
| Read sets become the box around the line | ~23 ms | ~19 ms |
| Front-wall bands cached until the next optical change | ~17 ms | ~13 ms |

- The rest is the seat's 27 newly known walls and their sample lines.
- Cliff lanes: incremental cliffs got faster (2.4 → 2.2 ms, 5 of 5 pairs).

**Building-heavy maps** (quiet machine, base `a4804fc05^` against F6, interleaved, 3 rounds, one faction's observers,
one of them stepping):

| Encounter | Surface boundaries | Full recompute per observer | Step |
|---|---|---|---|
| `xyz_buildings` | 106 → 206 | 19.1 → 12.9 ms (faster 3/3) | 31.3 → 17.1 ms (faster 3/3) |
| `xyz_exercise` | 106 → 212 | 19.6 → 12.4 ms (faster 3/3) | 52.2 → 11.2 ms (faster 3/3) |
| `vertical_showdown` | 2 → 130 | 13.7 → 16.5 ms (slower 3/3) | 10.5 → 13.1 ms (slower 3/3) |
| `lantern_gallery` (no surfaces) | 0 → 0 | 5.42 → 5.35 ms (slower 2/3) | 3.95 → 4.06 ms (slower 1/3) |

- **Faster XYZ maps:** they already had about 106 tall surfaces on the expensive path, and the four fixes make that
  path cheaper than the rest of the new surfaces cost.
- **The showdown** pays its 128 newly known walls.
- **Maps without upper storeys** are unchanged.

**Tuning, about 40 minutes (the human: "max 1 hour on trying to cut the cost").**
- A wall over air (not tall) is sampled only from its outer side; from its inner side its floors show it, as an
  ordinary wall, and both kinds of evidence count. That is 68 of 130 showdown targets per observer, sampled from
  inside above their own slab and almost never clear.
- `fills_band` replaces building every band tuple to test one band.

| Encounter | Base | At the commit | Tuned |
|---|---|---|---|
| Showdown, full | 13.2 ms | 15.7 ms | 14.9 ms (+13%, slower 4/4) |
| Showdown, step | 10.0 ms | 12.4 ms | 10.7 ms (+7%, slower 4/4) |
| `xyz_buildings`, full | 20.3 ms | 13.5 ms | 11.5 ms |
| `xyz_buildings`, step | 33.6 ms | 18.2 ms | 10.7 ms |

- The showdown's remainder is the work of knowing its newly visible walls.
- Caching sampler results per observer position would only flatter forced recomputes: an observer recomputes in
  play because it moved.
