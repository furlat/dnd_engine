# XYZ implementation scan

29 October 2026. Opus, read-only. Relayed by the human.

## Scope and method

- **Range:** `feature/xyz3d`, `9d45199457..HEAD` (7 commits, 343 files), plus the uncommitted tree (51 modified files, 2 untracked).
- **Reviewers:** four independent read-only reviewers covered:
  - engine;
  - data, content and assets;
  - protocol, SDK and Godot;
  - tests and timing honesty.
- **Re-verified by Opus:**
  - the fold-vector failures;
  - the legacy-test failures;
  - the deleted stair guard;
  - the plan's recorded human decisions on the centre table and climbing.
- **Governing rules:**
  - [the migration plan](plans/XYZ_GAME_MIGRATION_PLAN_2026-10-28.md);
  - [the review handoff](XYZ_PLAN_REVIEW_HANDOFF_2026-10-28.md);
  - the lean addendum;
  - `AGENTS.md`;
  - `HOW_TO_TEST.md`;
  - `ASSETS.md`.
- **The human's principle:** as lean as possible; no new systems or layers.

## A. Must fix

1. **The SDK golden fold vectors were never migrated.**
   - `sdk/protocol/fold-vectors/**` (32 files), their generators `devtools/fold_vectors_{world,sensory,bodies,groups}.py`, and `tests/player/test_{world,client,group,body}_fold_vectors.py` are unchanged.
   - The generators crash on XY tuples (`fold_vectors_world.py:76/178`).
   - 35 of 41 fold-vector tests fail. Opus reproduced 29 failures in the world and client files; base `9d45199457` passes all 41.
   - No vector has two cells at one XY on different Z.
   - The handoff's "reference fold migrated" hides this, and Godot builds its fold from these files.
   - **Fix:** migrate the generators, add same-XY/different-Z world and sensory vectors (lower cell removed, light on two floors), regenerate, and get all green.

2. **Legacy tests fail at setup, unclassified.**
   - The tests reviewer counted 132 failures in files this range touched:

     | File | Result |
     | --- | --- |
     | `test_telekinesis_landing.py` | 22 failed, 19 errors |
     | `test_bg3_rank_one_two_spells.py` | 45 failed |
     | `test_high_level_spell_controls.py` | 18 failed |
     | `test_cloud_propagation.py` | 21 failed |
     | `test_misty_step.py` | 7 errors |

   - Opus reproduced `test_misty_step.py` + `test_cloud_propagation.py`: 21 failed and 7 errors.
   - The cause is flat fixture inputs (`position.2 Field required`).
   - M5 claims "ordinary flat spell outcomes remain compatible" and that Telekinesis is qualified.
   - **Fix:** convert the fixture inputs per the §9 policy, or classify each failure. M5 is not complete until then.

3. **Gate F regressions passed by rerunning with a wider allowance.**

   | Case | First run | Rerun |
   | --- | --- | --- |
   | M2 hidden listing | +0.969 ms vs spread 0.878 | +0.731 passes on spread 4.556, from one base outlier |
   | M2 hidden steady | +1.236 fails | +2.215 passes on spread 4.385 |
   | M4 room entry, row 4 | +0.882 vs 0.459 | +0.911 after the fix, passes on wider spread |
   | M4 room entry, row 11 | +0.748 vs 0.594 | +1.086 after the fix, passes on wider spread |

   - In each case the sample count or harness changed between runs.
   - **Fix:**
     - Use a fixed allowance (M0's, or pooled) and a constant sample count.
     - Record repeatable regressions and ask the human for a waiver.
     - Run one full gate F on each *committed* source. M4 `playable05` and M5 `candidate06` never had a complete run.

4. **The stair-shaft guard was deleted.**
   - `place_spiral_stairs` no longer rejects an H0 floor left over a down shaft.
   - `test_down_spiral_rejects_an_upper_floor_left_over_the_shaft` was renamed and repurposed.
   - A down spiral at `(4,4,-2)` with the z=0 floor over the shaft is accepted.
   - No reason is recorded.
   - **Fix:** restore the rule and its test, unless the human decides otherwise.

5. **The AI stops walking on stacked maps when no route is known.**
   - At `dnd/ai/seat_policy.py:129-130, 166-169`, any `approach_routes` presence (every multi-floor map) drops every walking candidate that isn't on a hostile route, including exploration.
   - This breaks "AI with no known route keeps today's behaviour".
   - **Fix:** filter only when `route_progress` is non-empty.

6. **(Uncommitted) a second distance rule for object reach.**
   - `gridmap.py:3730-3745` `attack_object_contact` replaces `support_distance_feet` with an inline `max(planar, |…|)`.
   - It has no 5-ft round-up and allows non-multiple-of-5 offsets.
   - It breaks the `object_contact_beyond` invariant (`:3681-3691`).
   - **Fix:** use `support_distance_feet` with an effective target Z.

## B. Content and assets

7. **(Uncommitted) bridge art is not registered.**
   - `dnd/maps/xyz_bridge.py` (untracked, but imported by the untracked `tests/engine/test_xyz_content.py`) binds these keys:
     - `triskelion.entrance.timber-deck-0/1`;
     - `stone-deck`;
     - `timber-abutment`;
     - `stone-abutment`.
   - They exist only in the raw delivery manifest. They are not in NDClient `authoring/` or NDClientGodot `assets/measured`.
   - `ASSETS.md` registration was skipped.
   - There are new profiles and `place_bridge_abutments`, while the plan said "existing profiles".
   - **Human decision:** register the art through `ASSETS.md`, or omit the appearance keys.

8. **Floors use no existing floor art.**
   - All 1,382 floors are bare `Material.WOOD` or `STONE`.
   - Sandbox ground (`fantasy.ground.a1`) became STONE, although `Material.EARTH` exists.
   - The registered `triskelion.floor.red-wood-panelling-0` (`content/surfaces.py:35`) is unused.
   - **Fix:** use the existing surface appearances, so the map looks like the familiar scene (§7).

9. **The cliff face is altered after construction.**
   - `dnd/maps/xyz_buildings.py:109-112` adds the OPTICAL/PROPAGATION channels and CLIFF kind to `build_cliff_face()` output.
   - `environment.cliff_face` therefore behaves two ways under one content ID.
   - **Fix:** put the rule in `build_cliff_face` itself, after the human confirms that cliffs block sight.

10. **(Uncommitted) gameplay changes beyond coordinate conversion.**
    - `triskelion_terrain.platform_deck` now creates a walkable undercroft through the drawn posts. The receiver-empty check was removed, and the Triskelion plan had deferred the undercroft.
    - `dry_trench` support Z changed.
    - The torch light radius now includes vertical supports (`torches.py:686-693`).
    - **Human decision** for each.

## C. Slop and clutter

11. **The evidence directory holds 15.5 MB and 139 new files.** The plan asked for a small versioned directory. It contains:
    - 6 SDK-log tarballs (7.7 MB, three generations of the same matches);
    - 12 cProfile dumps (2.4 MB);
    - a 2,208-line source `.patch`;
    - a rejected prototype as `.py.txt`;
    - 21 ad hoc driver scripts, some duplicated;
    - a duplicate of the map JSON.

    **Fix:** keep the READMEs, pass/fail notes, final replay receipts and final SDK logs. Drop the rest. Move any driver worth keeping into `devtools/`.

12. **`dnd/scenarios/authored_catalog.json` was reformatted** from minified (351 KB) to pretty-printed (704 KB, 21k lines). The real change is about +23 KB: Z added, digests regenerated, 2 encounters and 7 rosters. **Fix:** write it compact again.

13. **Duplicate scene data and builder.**
    - `dnd/maps/xyz_buildings.json` is byte-identical to the evidence copy.
    - `devtools/performance/xyz_native_senses.py:26-55` is a second builder with invented `xyz.fixture.*` item IDs.
    - The production builder carries its dead window branch (`xyz_buildings.py:113-114`).
    - **Fix:** one data file; the devtools call `build_xyz_buildings`.

14. **Layered sight adds per-height edge layers and byte slot packing** (`layered_sight.py:68-101`, `gridmap.py:5483-5560`).
    - The human chose the centre table at M3; that stays.
    - The slot packing came with no recorded measurement, and the lean addendum excluded it.
    - **Fix:** justify it with numbers or simplify.

15. **Flat and stacked worlds take different code paths.**
    - There are 24 `len(cell_exists) == 1 / > 1` branches across gridmap, sensory, aoe, area_conditions, wall_fields and navigation.
    - Same-floor sight on a stacked map uses a different kernel than on a flat map. The plan said the choice is per *query*.
    - **Fix:** choose by the planes in the query's reach, or add same-floor equivalence tests.

16. **Flight passage has its own geometry.** `_support_contact_clear` (`gridmap.py:2952`, about 120 lines) does not reuse sight's shared route and slab test (§5.3), so sight and passage can disagree on holes.

17. **Leftovers:**
    - a dead cross-floor branch in `aoe.py:264-270` under the fallback;
    - the multi-step loop in `JumpAction._apply` (the path is always two supports);
    - the distance formula written three times instead of calling one helper;
    - two cost units in `core/navigation.py` `route_units`.

18. **`approach_routes`** is allowed by §6.1(6), but:
    - `navigation.py:17` `len(grid.cell_exists) <= 1` is an objective read that tells any seat whether other floors exist;
    - it runs an unbounded `compute_paths` on every Choices for every seat, and routes to allies;
    - its steps are raw tuples instead of `positions` indices.

    **Fix:** gate it on known planes and hostile contacts, bound it, and use indices.

19. **Doc sprawl.**
    - The plan grew by about 417 lines, roughly 370 of them a progress log.
    - `RECOVERY_PLAN.md` still says "planning … no implementation authorized" below the new text.
    - **Fix:** delete superseded paragraphs and move the progress log into the evidence READMEs.

## D. Unfinished or overstated

20. **The M3 oracle never ran on the stacked mutation variants.** Only flat Gallery and small 9×3 fixtures were checked. Run `seat_oracle` plus a cold refresh after each operation on the exact-scene variants.
21. **The AoE own-floor fallback was triggered by a rejected prototype**, not the §5.4 design (shared hole mask plus the same planar circle per floor).
    - There was no profiling attempt.
    - "Human informed" is asserted, but there is no record of it.
    - **Human decision** (section F).
22. **The SDK "matches" are scripted waypoint players** (`xyz_player.py` `EXERCISE_STEPS`) with `terminal=false`. They are not the agent or terminal matches of M4.7. The scripts are disclosed, but M4.7 is not met.
23. **The Godot handoff is stale.** In `agent_docs/XYZ_WIRE_CONTRACT_2026-10-28.md`:
    - the status still says M4;
    - the M4 spell guard it describes is gone;
    - the AoE fallback is not listed;
    - the §8 items are missing: picking, cutaway, journal replay, and §6.1(7) same-XY target rejection;
    - 35 redundant `*_elevation_*` / `*_height_steps` fields are still published (the §6.1(8) double-elevation trap);
    - the final sample streams are not linked.
24. **Tests that mirror private state:**
    - `test_xyz_supported_transfers.py:210-213` writes `actor.senses.cells`;
    - `test_xyz_content.py:12` imports `_offset`;
    - `tests/sensory_cells.py` duplicates `tests/sensory_planes.py`.
25. **Minor wording and defaults:**
    - The `JumpEvent.path` description "Straight-line airborne cell path" (`actions.py:3513`) and the "Air path:" log text are wrong: the path holds supports only.
    - `isinstance(event, TileElevationChangeEvent)` at `gridmap.py:4074` should read `_tiles_by_uuid` instead.
    - Silent `(0,0,0)` defaults on Entity/BaseBlock/Tile.

## E. Verified clean

- **Positions:**
  - no actor is committed or published at an air position;
  - Choices list supports only;
  - a no-support shove is rejected;
  - occupied height edits are rejected.
- **Rules not added:** no climbing code, no corner sampling, and no sample height other than 6 ft. The support-distance rule is used (except finding 6).
- **Imports:** no late imports, no getattr/hasattr, and 0 import cycles.
- **Wire:** Z-tagged planes, no level slots on the wire, no tuple expansion.
  - Schema 25 is generated consistently.
  - The only server change is the version.
  - There is no archive upgrader.
- **Python SDK:** the suite passes 115 tests, and the TypeScript and Python eligibility helpers key XYZ.
- **Godot:** no backend edits to NDClientGodot. Its new `lighting.gd` keys tiles by `Vector2i`; that is a note for the client agent.
- **Map and assets:** the map loads through the existing catalogs, and all its keys exist except the bridge art. No artwork was added.
- **Recorded human decisions:** the M3 centre table and climbing excluded.

## F. Human decisions needed

1. **AoE across floors:** accept the own-floor fallback, or first measure the planned §5.4 design.
2. **Bridge art:** register it through `ASSETS.md`, or omit the appearance keys.
3. **Cliff faces:** should they block sight and propagation? (Fix the rule in one place either way.)
4. **Undercroft, dry trench and vertical torch radius changes:** accept or revert each.
5. **Stair-shaft guard:** restore (recommended) or accept its removal.
6. **Gate F regressions in A3:** waive them, or require fixes.
