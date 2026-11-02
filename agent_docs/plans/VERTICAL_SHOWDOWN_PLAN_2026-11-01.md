# Vertical showdown: plan (1 November)

Branches: engine `opus/vertical-showdown` (from `feature/opus-ishatmyself` 8c5ec8732), worktree
`/home/tommaso/opus-worktrees/dnd_engine-vertical-showdown`; client `opus/vertical-showdown` (from
`feature/xyz-migration` dd916e48a), worktree `/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot-vertical-showdown`.

**Goal.** One hand-built encounter that uses the XYZ mechanics together, playable in the Godot client and run end to
end as a test: archers shooting over a balcony railing, a flyer that can see through glass but not pass it, fog in
the courtyard with its top seen from the balcony, a Wall of Stone thrown across a gap, a door slammed mid-turn, a
push off a ledge, a teleport past a hazard.

## The map (28 x 22, dusk)

- **West keep**: ground hall (Z 0) and gallery (Z 2, 10 ft) joined by interior stairs. A 10-ft balcony on the
  courtyard side with a 5-ft wood railing (archers shoot over it; a flyer leaves over it). One glass pane in the
  gallery's north wall (seen through, not passed). A door from the hall to the courtyard.
- **East tower**: Z 0, Z 2, Z 4 and a roof at Z 6 with a low parapet; stairs inside; a door at its base.
- **Walkway**: a railed timber walkway at Z 2 from the balcony to the tower's second floor, over the courtyard
  (plain floor and rail rows; `xyz_bridge.py`'s 4 x 2 crossing has bank bodies at both ends and does not fit
  between two buildings). Three cells of its south rail are broken: a rail stops a push, so this is the one ledge
  a body can be pushed off (a 10-ft fall).
- **Courtyard** (Z 0): a fountain (no well prop exists), crates and barrels (cover), a winged statue.
- **Light**: dim courtyard; wall torches by the two doors and in the interiors, mounted unlit and lit by the
  battlefield catalog after the cold build, so height and darkvision matter.

**Engine gap (reported, not patched).** A cresset cannot be part of a cold battlefield: `place_cresset` emits 7
events even unlit, and `build_battlefield` rejects a cold build that advances the EventQueue. No catalog map uses
one; the showdown uses wall torches.

**Heights.** Edge `height` is in 5-ft steps and must match the asset: walls, doors and the window frame are 2,
every fence is 1 (5 ft; it stops bodies, not sight or effects). `build_document` reads it only for cliffs and
embankments, so a wrong value elsewhere is silent.

## The sides

- **Party** (human): a Knight; a Scout (longbow); a level-9 caster with Fog Cloud, Wall of Stone, Fly, Misty Step,
  Thunderwave: the level-9 standard sorcerer premade (it knows Thunderwave) with the catalog's standard six grants
  for that premade (Cloudkill, Haste, Hypnotic Pattern, Invisibility, Shatter, Slow; audited by test_191) plus
  the other four.
- **Garrison** (native AI): two goblin archers on the balcony, a skeleton archer on the tower roof, two Shieldwing
  Imps (fly 40 ft, Devil's Sight), an ogre in the courtyard, a cult fanatic on the walkway.
  One faction and one participant in two roster slots, keep (archers, imps) and tower (the rest): reusable
  formations hold five per zone and must fit every authored roster (test_72).

## Steps

1. **Geometry as a live map** (`dnd/maps/opus/vertical_showdown.py`, through the live-map hook copied from
   `opus/vertical-map`): built and rebuilt in the client with `tools/play.py --engine <worktree> --map <file>
   --test-script res://tools/map_capture.gd`; captures read on every floor until the map reads right.
2. **Frozen content**: `battlefield.vertical_showdown` built from the same module (one builder, no copy), and
   `encounter.vertical_showdown` in the authored catalog: both rosters, deployment zones, the party human and the
   garrison native AI; the catalog inventory tests updated.
3. **Client branch**: `vertical_showdown` as a `tools/play.py` scenario; `authoring/server_ids.json` refreshed (the
   content digest changes with a new encounter; the protocol does not).
4. **End to end**: an engine test that builds the encounter and plays AI against AI for a number of rounds with the
   checks on after every turn (the settlement oracle against a cold recompute, kept sight against a fresh solve), and
   asserts the game progresses: the imps fly, the archers shoot from height, nobody stands in the air.
5. **Watch it**: client captures of the opening and of a played turn on each floor.

## Reviewers (AGENTS.md)

- **Anti-slop**: the encounter is data. No engine rule, branch or special case for this map; anything the map needs
  that the engine lacks is reported, not patched in for the scenario (scenarios README: no hidden mechanics). One
  builder for the live map and the frozen battlefield. Claims about what the AI does carry the turn log.
- **Anti-OOP**: plain builder functions and catalog data; no new map or encounter classes, no wrappers.
- **Plan tracker**: a sub-agent checks each commit against this plan and stops side quests.

## Status (1 November, paused by the human: rendering setup too much hassle)

- **Step 1 done** (engine `6d2a59ae8`): the map, built cold through the catalog; heights checked against the
  assets; one pushable ledge. **Step 2 done** (engine `cb7bde7a2`): `dnd/maps/vertical_showdown.py` is the one
  builder of `battlefield.vertical_showdown`; `encounter.vertical_showdown` is in the authored catalog (written
  through the models' `create`, digests computed); `tests/engine/test_vertical_showdown.py` plus the catalog
  inventory tests pass (107), and the content-set and player suites (825).
- **Step 3 half done** (client `opus/vertical-showdown`): backend pin `a3fe2f7be` (8c5ec8732), the
  `vertical_showdown` scenario in `tools/play.py` and `tools/play_config.py` (`42a15b8fc`). Not done: a snapshot
  of the showdown engine commit, the pin bump to it and the `authoring/server_ids.json` refresh.
- **Not started**: step 4 (AI against AI; `sessions.create_authored_session` on the recipe with the party slot
  switched to native AI, then `sessions.advance_controller` in a loop) and step 5.
- **Rendering in a client worktree does not work without the main checkout's untracked files.** `/build/`
  (generated presentation) and `/assets/*` (art) are git-ignored and exist only in
  `/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot`. The cost was running the client's file work from WSL (the
  human's diagnosis): a WSL `cp -a` of `build/` over `/mnt/c` moved 0.9 GB in 28 minutes and did not finish, and
  git on `/mnt/c` timed out. Copy from Windows instead (`cmd.exe /c robocopy ... /E`). A directory junction (`mklink /J`) to the main checkout's `build/` worked at once.
  The art needs the same per folder (several folders are partly tracked). With `build/` linked, the showdown
  launched in Godot (`play.py --scenario vertical_showdown`) and the backend built it, but every sprite, icon and
  portrait was missing, so the capture wrote nothing.
- The client worktree keeps, uncommitted, the live-map tooling copied from the main checkout's uncommitted work
  (`--map`, `tools/map_capture.gd`, `tools/map_preview.sh`).
