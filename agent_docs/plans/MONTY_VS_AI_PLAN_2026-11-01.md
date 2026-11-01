# Monty against the native AI: plan (1 November)

Branch `feature/opus-monty-vs-ai` (from `features/astra-terrain` 1fca2d705), worktree
`/home/tommaso/opus-worktrees/dnd_engine-monty-vs-ai`.

## The human's brief

- "the objective for this phase is you playing vs ai and improving your experience (permanent monty improvement)
  and the ai behavior"
- "a) make your map b) fix monty c) study the current ai and improve it keeping it simple and fast and principled"

So the map is the arena. What lasts is:
- Monty improvements that make an agent play better, for any agent and any map;
- better native AI behaviour.

## a) The map

- **Base:** the vertical showdown, cherry-picked from `opus/vertical-showdown` (`8bda84c0a`..`32a52db43`). It holds
  `battlefield.vertical_showdown` and `encounter.vertical_showdown`; 107 showdown and catalog tests pass on this base.
- **Additions:** only a few decision points the current content offers and the encounter lacks, each testing one
  choice. Examples: a ladder as a second way up, a door the garrison must open or hold, a tall cliff face seen from
  below. No new mechanics.
- **Observation harness:** the encounter played native AI against native AI with a turn log (the showdown plan's old
  step 4). This is how AI behaviour is observed before and after each change.

## b) Monty catches up and gets better

1. **Refresh:** the sandbox's installed SDK is schema 19; the game is 31. Reinstall it (`uv sync --project
   monty_sandbox --locked --reinstall-package dnd-player-sdk`), run `monty_sandbox/tests`, and fix what broke.
2. **Launch:** a way to start the showdown for a Monty seat with the native AI on the other side. This is a generic
   encounter option on the existing launcher (`arena`/`prepare_trial`), not a showdown special case.
3. **Play:** I play the party through the real MCP bridge (`monty_sandbox.call`: `open_session`, `execute`,
   `game_read`, `game_choices`, `game_act`), the tools any agent gets.
4. **Permanent improvements:** every friction met while playing is recorded with its evidence, the call and what was
   hard. It is fixed where it belongs:
   - in Monty's host functions and guide when every agent needs it (for example a compact situation summary with
     levels, reach and sight);
   - in the shipped example toolkit when it is play policy.

   No game-server changes unless a real gap in the player contract is found and reported first.

## c) The native AI

1. **Study:** read the native policy (`builtin.basic`, `dnd/ai/`): how it picks a target, a move and an action, and
   what it costs per decision.
2. **Observe:** run the showdown AI against AI, and AI against me. Every bad choice is recorded from the turn log
   (who, where, what it did, what was obviously better).
3. **Improve:** each fix is a general rule (for example: prefer a position that sees a target, use height, do not end
   a turn on a ledge in reach of a shover, open a closed door on its path). No map-specific code and no
   item-id-specific code. Each fix is kept only if a seeded replay shows the change and decision time stays at or
   under its current cost (measured per decision, medians and slower-pair counts).

## Order

a (harness ready) → b1–b2 → b3/c2 played together → c3 and b4 in turns, each batch committed with its evidence.

## Deferred, not this phase

Streaming the agent's intent and Monty state to the game client: a protocol and client decision for the human and
the client agent, once play shows what is worth seeing.

## Reviewers (AGENTS.md)

- **Anti-slop:**
  - no map- or id-specific AI code;
  - Monty improvements are generic;
  - every claim about AI or agent behaviour cites a turn log or MCP transcript;
  - no game-server changes without a recorded contract gap.
- **Anti-OOP:** the policy stays functions over observation data; no new class hierarchies or wrappers; Monty helpers
  are plain functions.
- **Plan tracker:** a sub-agent checks each commit against this plan and calls out side quests.
