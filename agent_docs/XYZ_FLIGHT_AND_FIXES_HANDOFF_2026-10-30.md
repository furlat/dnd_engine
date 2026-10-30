# XYZ: remembered flight landings and pending fixes

30 October 2026. From Opus to Astra, relayed by the human. Branch `feature/xyz3d` at `4f0a2d0bfe`.

**Sources:**
- An independent engine review of `59991d590f..HEAD`.
- Two probes against the real engine (darkness and walking, below).
- Code reading.
- [XYZ_SLOWDOWNS_AND_LIMITATIONS_2026-10-29.md](XYZ_SLOWDOWNS_AND_LIMITATIONS_2026-10-29.md).

**Section E is pending:** the reviews of repairs, tests/timing and protocol/assets will be appended.

The human's principles still hold:
- Lean: no new systems or layers.
- Flight is only navigation, and only between supports.
- No performance regressions.

## A. Flight: remembered landings, the same knowledge as walking

### A.1 What the engine does today (probed, not inferred)

Probe scene: a lit corridor x1–5 next to a dark one x6–11. The walker has no darkvision; the flyer has Fly 60.

| Case | Walking offers | Flight offers |
| --- | --- | --- |
| Dark cells never seen | x1–5 | x1–5 |
| Dark cells seen before, dark now | x1–11 | x1–5 ("Flight landing is not currently visible", `actions.py:817`) |
| Unseen creature at x7 in the remembered dark | The plan goes through x7. The move stops at x6, x7 is remembered as blocked, and the route disappears. | n/a |
| Invisible Wall of Force, flyer can't see it | n/a | The landing is offered; execution cancels and the flyer stays at take-off (`test_force_wall_blocks_flight_without_disclosing_an_unseen_barrier`) |

Walking uses visible **plus remembered** cells (`entity.py` `_materialize_navigation_distance`: `known = visible | seen`, then `admit()`). Flight uses only cells visible right now. The fix brings flight to the same knowledge as walking.

### A.2 Implementation: a mask intersection, no new algorithm

**Landing candidates**, all within the remaining budget by `support_distance_feet`, must be:

1. **Ray-clear from take-off, ignoring light.**
   - Use the flyer's stored per-observer `RouteSight` (`sensory.py:800`, field `sight`; `view.py:331`).
   - It is already kept for relighting, so this adds no sensory work.
   - Light and darkness don't change it; walls and slabs do.
2. **Known:** visible now (`senses.cells`) OR remembered (`senses.seen`). This is exactly walking's rule.
3. **Admitted by the existing landing mask:** a free support, plus the barrier rule in A.3.

**Cross-floor landings:**
- Verify that the layered centre-table result before light is kept per observer, the same way.
- If it isn't, do one table lookup per *flight query*. Do not add it to sensory settlement.

**Execution:**
- Execution keeps its objective revalidation: an unseen barrier or an unseen occupant cancels the transfer at take-off.
- Add the walking-equivalent memory: a cancelled landing is remembered as blocked, so Choices stop offering it and the AI can't retry it forever. Today a failed flight records nothing (`actions.py:1021` guards collision memory with `if not flying`).

**Gates:**
- Flight query cost no worse than the current direct flight: 1.61 / 3.19 / 3.64 ms at 30/60/120 ft on the buildings map.
- Sensory settlement timings unchanged.
- No hop graph, no multi-hop routes, one direct transfer.

### A.3 The barrier rule: "no glass/forcewall in the middle"

**The problem:**
- Today `_flight_landing_mask` (`gridmap.py:2984-3007`) treats every see-through body-blocking *centre* prop as a barrier.
- A `work_stool`, `lidded_vessel` or `clay_stove` on the line blocks a visible hop, and with no detours there is no other way across.
- That is not the human's rule.

**The fix:** barriers are only
- see-through **edge** blockers (glass, window grilles and frames), and
- the existing crossing rules (Wall of Force, Wall of Ice, Forcecage, Wind Wall, Antilife Shell).

Centre props never block a flight leg.

### A.4 Flight cleanup

- **Dead code:** delete the leftover landing-graph code, about 50 lines:
  - `BodyColumnFacts` (`gridmap.py:112`);
  - `_body_column_facts` (3074-3092);
  - the `body_columns` parameters (3046, 3072, 3099);
  - `contact_column` (3129-3135);
  - the dead branches in `_support_contact_clear` (3150-3158, 3196-3204).
- **`known_crossing_owners`** (`gridmap.py:2717, 2739, 3017`; `crossing_provider_uuids()` on the protocol, `SpatialCondition` and `SolidWallZone`) is a knowledge rule only flight uses.
  - Drop it if the object-barrier pass already catches perceived wall sections.
  - Otherwise use the same rule for walking. Walking and flight must judge knowledge alike.
- **Cost formula:** `gridmap.py:5945` copies the support-distance formula inline. Call `support_distance_feet`.
- **Latent gap, record only:** flight no longer checks see-through tiles with `flying_cost <= 0`, or conditions with `blocks_walking_at` along the line. No content hits this today.

## B. Engine fixes from the review

1. **Dimension Door** (`conjuration.py:4100-4117`) lists positions over holes. Picking one gives a paid mishap, and the scan covers the whole bounds box on every floor in range.
   - The plan says teleports always end at an exact support.
   - **Fix:** list supports only, bounded by range.
2. **Item-condition removal** (`base_block.py:1510-1516`) now re-snapshots the live item on *every* item-condition removal, not only coatings.
   - **Fix:** confirm it is correct for every item condition and cover one non-coating case with a test, or limit it to coatings.
3. **`gridmap.py:3016`** indexes the `defaultdict` `_local_crossing_owners[channel]` inside a query, which inserts empty keys. **Fix:** use `.get`.
4. **Shaped-area move on flat maps** (`area_conditions.py:1186`) now always rebuilds the footprint. That fixed a crash, but it is the likely cause of the Spirit Guardians timing loss.
   - **Fix:** keep the crash fix; skip the rebuild when the footprint is unchanged.
5. **Object reach** (`contact_distance_feet`) counts raised material height. For example, the window-99 grille at 7 ft is 10 ft away from the floor next to it.
   - This follows the earlier scan fix and is correct under the distance rule, but players will see it.
   - **Fix:** record it in the client handoff.

## C. Verified correct, no action needed

- **Performance shortcuts:**
  - `5eced7ad47`, `bb8812dc0f`, `98a058e25d` and `464b781cdb` change no behaviour.
  - `fda91f9ec3` leaves the player API unchanged.
  - No production code reads env vars, test or benchmark names, or harness flags.
- **Requested work:**
  - Coating replacement and client contacts were requested (`plans/XYZ_CLIENT_FOLLOWUPS_2026-10-30.md` items 4 and 1).
  - Schema bumps: player 26, PlayerSequence 11, RecordedSequence 9, LogHeader 3.
  - A contact is disclosed only when its support is perceived.
- **Archives:** old ones are rejected, with no converter.
- **Approach routes:** limited to enemies, gated on seen floors, capped at 120 ft, and sent as indices.
- **Code rules:** no new late imports, getattr/hasattr or z=0 fallbacks.

## D. Performance (stopped by the human; status only)

From the slowdowns doc:
- Gallery `turn_start` is **+1,987 ms (+30.5%)** median against a 63.8 ms allowance, with main-thread CPU at +1,927 ms.
- **13 of 122** Gallery seat/AI lanes pass on `bb8812dc0f`.
- There is no complete timing run on the final checkpoint.
- The attribution reproduces only about 135–220 ms of the 2 s gap.
- The base samples alone range from 6.3 to 8.8 s, so three samples cannot separate cost from noise.
- Item B4 is a concrete candidate for the Spirit Guardians loss.

Nothing is waived. Resuming is the human's call.

## E. Review results

### E.1 Protocol, assets and clutter (review complete)

**Verified correct:**
- All 34 fold vectors byte-match regeneration from the four generators. w15 and v9 cover (4,4,0) and (4,4,2) at the same XY.
- The schema and identity files in all three SDK copies match `public_schema()`. The SDK changes are generated files only.
- No air position reaches the wire. A deflection is published only at a perceived exact support.
- Archives are rejected, not converted (`Literal` versions).
- No backend edits to NDClientGodot.

**Fix:**
1. **Stale contract docs.**
   - `sdk/protocol/README.md` lines 6 and 13, `XYZ_CLIENT_HANDOFF_2026-10-29.md`, and `XYZ_WIRE_CONTRACT_2026-10-28.md` (lines 1, 11, 99–100) still say schema 25, PlayerSequence 10, RecordedSequence 8 and LogHeader 2. The current values are 26/11/9/3.
   - The wire contract never mentions the deflection Z.
   - `XYZ_TRISKELION_CONTENT_HANDOFF` still lists the dropped `stone-abutment` and `stone-deck` keys.
   - Update the version lines, mark the dropped keys superseded, and link `XYZ_CLIENT_FOLLOWUPS_HANDOFF_2026-10-30.md`.
2. **Stone art published twice.**
   - Stone banks carry `stone-cell-{0,1,6,7}` (`static_architecture.py:280`).
   - The `stone-bridge-cell-{0,1,6,7}` surfaces draw the same art at Z−2, so the client must de-duplicate (`bridge-compositions.json` `stone_bank_duplicates`).
   - Give the art one owner (the bank), and leave the end-cell surface members empty.
3. **Redundant elevation fields still published.**
   - `WorldTileChanges.elevation_steps` (it is position Z).
   - Area `anchor_elevation_steps` (always the anchor's own Z; `area_conditions.py:192, 1125`).
   - Drop both in one coordinated schema bump with the client handoff. These are the §6.1(8) double-elevation trap.
4. **Engine-wide item-condition snapshot** (same as B2): `_complete_condition_removal` now refreshes `resulting_item` for every item-condition removal. Only 346 focused tests ran. Run the default suite, or limit it to replacement transactions.
5. **`.gitignore` `/agent_docs/measurements`** (uncommitted) hides only 9 untracked logs (2 MB). 44 files (2.2 MB) stay tracked, and `/agent_docs/audits` is ignored but has 467 tracked files.
   - Either `git rm --cached` what should be ignored, or narrow the rule to what is really untracked.
6. **Evidence only half cleaned.** `agent_docs/research/xyz_evidence_2026-10-28/` is still 142 files and 6.8 MB tracked. Remove from git:
   - six `.gz` profiles (1 MB);
   - `m0/probes-six-feet.json` (549 KB);
   - `review/` failed-run dumps (`choices-failed06–09`, `fighter-failed12/13`);
   - `fixed-allowances.json` (277 KB);
   - the two `bridge-*.journal.json.gz` (312 KB).

   The raw copies already live in the ignored `.runtime/`.
7. **Doc sprawl.**
   - There are 14 XYZ docs, about 370 KB. "8,190 passed" is repeated in 6 places, and RECOVERY_PLAN still says flight costs "about 456 ms" below the 3.64 ms figure.
   - Merge REVIEW_REPAIRS, SLOWDOWNS and the status sections into one current status doc, and delete superseded paragraphs.
8. **The two untracked `TRISKELION_*` producer docs** belong to the asset-producer lane. Do not commit them here.

**For the human, not Astra:**
- **Unapproved client scope:** client commit `bde3cd1f8` adds two new items, a floor under open-sided stairs and a cliff upper-side selector. They are client-side and look self-assigned.
- **Floor material:** XYZ map floors are now EARTH outside the wood cells (per the 29 October scan). That is a rules-visible material change, from STONE.

### E.2 Audit of the 29 October scan repairs (review complete)

**Verified fixed:**
- **A1 fold vectors:** 43/43 tests pass, including same-XY cases.
- **A2 legacy spell tests:** 134/134 pass, with fixture-input Z only.
- **A4 stair-shaft guard:** restored, with its test.
- **A6 object reach:** uses `support_distance_feet`.
- **B8 floor art.**
- **C12 catalog:** compact again.
- **C13 duplicate builder:** removed.
- **C18 approach routes.**
- **D20 stacked oracle:** `test_xyz_scene_settlement.py`.
- **D21 cross-floor AoE:** deferred by a quoted human decision.

**Fix:**
1. **AI progress is zeroed** (A5, partial).
   - `seat_policy.py:147` keeps walking candidates now, but `_progress` (`:280`) returns 0 for every move when the advice is `()`. A probe gives progress 1.0 with `None` and 0.0 with `()`.
   - So on stacked maps with no route, the AI loses today's progress metric.
   - The new test has a single candidate, so it can't see this.
   - **Fix:** with no advice, fall back to today's metric, and test with several candidates.
2. **Sight on one floor depends on unrelated tiles elsewhere** (C15 made real).
   - `test_legacy_flat_void_and_implicit_layered_air_are_distinct_without_air_tiles` (`test_xyz_layered_senses.py:67-81`) *asserts* that adding a tile at (40,40,2) makes a same-floor gap at (3,0,0) transparent.
   - A far-away upper tile must never change ground-floor sight. That is the per-world kernel switch (23 `len(cell_exists)` branches) leaking into behaviour.
   - **Fix:** choose the planar or layered behaviour from the planes the query actually reaches, so a gap means the same thing with or without remote floors. Change the test to assert locality.
3. **Content changed after its builder** (the B9 pattern, repeated): `static_architecture.py:282` mutates the stone bank's `visual_item_name` after the builder runs. Put it in the builder, together with the double-art fix (E.1 item 2).
4. **Leftovers still present** (C17):
   - the dead cross-floor branch at `aoe.py:268`;
   - the Jump multi-step loop at `actions.py:3813`;
   - the inline distance formula at `gridmap.py:6916`;
   - two cost units at `navigation.py:283-287`.
5. **Slot packing has no measurement** (C14). `layered_sight.py:86-97` is unchanged, and the plan requires a measurement. Measure it against a plain per-Z layout, or simplify.
6. **Type checks to remove** (D25 and new):
   - `isinstance(event, TileElevationChangeEvent)` at `gridmap.py:4230` (read `_tiles_by_uuid`);
   - the new tripwire `isinstance` on the parent event class at `dnd/spatial/triggers.py:213`.
7. **Tests that touch private state** (D24): they still write `actor.senses.cells`/`seen` (`test_xyz_supported_transfers.py:273`, plus new ones at 448 and 456). Drive the state through real perception instead.
8. **Evidence:** the final SDK log tarballs the scan said to keep were deleted. Keep one final pair of SDK match transcripts (D22: the agent match ran on pre-final source, with no transcripts in the repo). Everything else follows E.1 item 6.
9. **Unqualified checkpoint:** the flight rewrite and `4f0a2d0bfe` came after the last full suite (`fda91f9ec3`) and the last timing (`bb8812dc0f`). Run the default suite after A–E.

**Decisions not on record** (Astra asserts them; there is no human quote):
- **Bridge-art authorization:** asserted only.
- **Cliff faces:** now block all channels for *every* `environment.cliff_face` (`environment_item_builders.py:231-243`), a global change with no decision.
- **Undercroft:** asserted only.
- **Trench Z and the vertical torch radius:** no record.

Astra must not treat these as decided. The human answers below.

### E.3 Tests and timing honesty (review complete)

**Verified honest:**
- The turn_start failure is reported with the correct numbers.
- No allowance was edited after the fact.
- No regression is described as waived.
- **The test conversion does not weaken the suite:**
  - 0 skip/xfail, 0 tolerances, 0 retry loops and 0 net deleted tests;
  - no elevated fixture flattened to z=0;
  - no production z=0 fallback.
- **Spot runs all pass:** fold vectors 43, legacy spell files 69, `test_xyz_*` 168, player XYZ 32, architecture 121.
- **Lanes now faster:** Fireball −2.9%, 400-trap first refresh −4.1%, AI decisions −3% to −11%, caster Preview 6.95 → 2.56 ms.

**Fix:**
1. **Gate allowances too wide to detect regressions.**
   - Each allowance is the range of 3 baseline samples: 48 of 430 rows allow more than 20% of the base median, and 2 allow more than 100%. Examples:
     - `native.objects_plain/setup` allows 1,607 ms on a 73.6 ms base;
     - the Ice Storm spell allows 45.7%, from calibration samples of 127/116/88 ms when the gated base ran 80–95 ms.
   - 307 allowances were committed together with the results that use them.
   - **Fix:** calibrate allowances in a separate commit before any candidate run, using at least 9 interleaved base samples (median ± a robust spread, not max−min).
   - The turn_start base alone ranges 6,277–8,838 ms, so no 3-sample judgment of that lane means anything.
2. **No per-failure ledger.** The `default02` run had 1,938 failures and 134 errors, summarized only as "dominant shared causes". The plan requires each failure to be classified.
   - At minimum, record a reason for:
     - the 3 inverted voluntary-drop assertions (G6);
     - the 3 scenario changes without a stated reason: `test_telekinesis_landing.py:337`, `test_wall_of_fire.py:447-452`, `test_triskelion_content_publication.py:199`;
     - `test_world_entity_initialization.py:75-77`, still named `..._not_through_cliff_edges` but now asserting that going down a cliff edge is legal.
3. **The final source is untimed and has no full suite.** `5eced7ad47`, both flight rewrites and `4f0a2d0bfe` have no timing and no full suite. The last full suite was `fda91f9ec3`.
   - Untimed lanes include:
     - long_game, round_step_zones, summon_retirement, turn_undead, wall_of_stone, gas_vent_plate, portal_plate and mass_healing_word;
     - every character-seat and AI-off layout.
   - After A–E, run the default suite; timing waits for G4.

## G. Human decisions, 30 October (normative)

**Principle:** one consistent physics. Walking, flight, jump, forced movement, light and sight all read the same masks and the same centre height table, under the same rules. No movement type gets its own special-case geometry. Never full 3D.

1. **Cliff face.**
   - The human: "is like a wall bro but of course we can cast from above a cliff to below".
   - **Rule:** a cliff face blocks sight and spells that cross the face within its height band, as a wall does. A line passing over its top edge is clear, so from above the cliff you see and cast down.
   - This is read from the existing centre height table and the face's own band. There is no extra system.
   - The rule lives in `build_cliff_face` only, never as a change after construction.
   - **Tests:**
     - a rim observer sees and targets basin cells, including the cell at the cliff's foot (6 + 6 ft samples over a 10-ft face);
     - Fire Bolt from the rim hits a basin target;
     - a basin observer cannot see through the face to rim cells whose line crosses it below its top.
2. **Light uses the sight kernel.**
   - The human: "light in godot has an height … can we do something similarly here without slowing down things? I prefer we use masks/table for height/z rather than doing full3d".
   - **Rule:** an emitter has a height: its declared height, or a carrier's 6 ft. The cells it lights are exactly those its rays reach through the same 2D route + centre height table that sight uses, within its bright/dim radius under the distance rule. Light reaches other floors only through openings and over edges, exactly as sight does.
   - The `torches.py:689-693` vertical-radius change must conform to this: no lighting through slabs.
   - **Gate:** flat-map light settlement timings unchanged.
3. **Client items 5 and 6** are approved as backend fixes, "if properly implemented":
   - (5) Publish the intended floor surface under open-sided stair footprints (`static_architecture.py:193-216`) through the existing world owners, without making stops inside the stair legal.
   - (6) Anchor every one-sided cliff edge at its **upper** support (`xyz_buildings.py:90-105`), so the existing edge data names the upper, solid side. No new assembly protocol.
4. **Order of work.**
   - The human: performance "was stopped because astra was being unable to fix them".
   - **(a) First:** clean up, and make movement, light and vision computations correct and elegantly written. That covers sections A, B and E plus decisions 1, 2, 5 and 6.
   - **(b) Only then performance,** with the recalibrated gate (E.3 item 1).
5. **Jump is jump.**
   - The human: "jump is fucking jump … some pseudo physics which I do not understand why you guys fool with it all the time".
   - **Rule:** a jump uses the flight rule from section A (visible or remembered landing, no glass or force wall in between), with the jump's existing distance and costs instead of the flight budget.
   - Delete the separate body-corridor geometry for jumps (`_support_contact_clear` path). The 8 lost Gallery jump targets (statue, chair) come back.
   - Forced movement (shove/pull) lands on the first support below the actual column. Its passage uses the same clear-line check (objective optical line plus exceptional barriers), so `_support_contact_clear` can be deleted entirely. Apply this per the consistency principle; flag it if a test shows a real behaviour loss.
6. **No walking off ledges.**
   - The human: "that needs to shove/forced movement or fly or jump — totally made up".
   - **Rule:** an ordinary Move never leaves a ledge or cliff edge downward. Leaving a height only happens by forced movement, flight or jump.
   - Revert the plain-Move drop, and restore the three inverted assertions:
     - `test_telekinesis_landing.py:216`;
     - `test_static_architecture.py:149`;
     - `test_world_entity_initialization.py:75-77`, which matches its name `_not_through_cliff_edges` again.
7. **Not decided by the human:** the undercroft and the trench Z. Leave them as implemented, but record them as open questions, not as human decisions.

## F. Process

**Order:** cleanup and correctness first (G4), in separate commits:
1. Movement: A, G5 and G6.
2. Light and vision: G1, G2 and E.2 item 2.
3. Remaining B and E fixes, including G3.
4. The default suite, plus the per-failure ledger.

**Then:**
- Run focused tests per commit, plus flight and jump fixture timings for the movement changes.
- Run anti-slop and anti-OOP reviews of each diff.
- Do broad performance work only after cleanup, with the recalibrated gate.
- Do not message other chats; the human relays.
