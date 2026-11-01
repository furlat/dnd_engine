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

- **First row:** reconstructed from the old journal and the saved replies (`mcp_reply` did not exist yet). Its reread
  approximates the open_session reply as 7,200 characters.
- **Second row:** `monty_sandbox.costs` output. It played badly: a stale-variable move, and the cancelled shot of F6.
- **Third row:** one execute per turn.
  - Its read characters are mostly the open_session reply: the guide plus the loaded toolkit.
  - Reread grows with session length, so rows of different lengths compare only roughly. Compare equal turn counts.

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
- **Engine question, outside Monty:** choices and preview offer a target that declaration then drops without a
  reason, probably over line of effect.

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
