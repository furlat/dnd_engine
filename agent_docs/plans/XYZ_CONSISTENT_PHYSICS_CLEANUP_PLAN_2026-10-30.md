# XYZ: one consistent physics — cleanup plan

30 October 2026.
- **Executor:** Opus, on branch `feature/opus-xyz`, starting at `4f0a2d0bfe`.
- **Safety reviewer:** Astra, via the human.
- **Inputs:** the [handoff](../XYZ_FLIGHT_AND_FIXES_HANDOFF_2026-10-30.md), four code studies, and Opus's geometry consistency pass (§2), all at `4f0a2d0bfe`. Probes are under `/tmp/claude-1000/-mnt-c-Users-tommaso-Documents-Dev-dnd-engine/ab518066-b09e-4d5f-b4c8-5b2d938240f6/scratchpad/{study_*,q1}`.

**Phase 1 (G1, G2 and the line-test parts of G3/G5) is replaced by the [sight-core design](XYZ_SIGHT_CORE_DESIGN_2026-10-30.md).** The other phases resume on top of it.

## 1. Goal and principles (the human's words)

- **One consistent physics.** Walking, flight, jump, forced movement, reach, light and sight read the same masks and the same centre height table, under the same rules. No movement type gets its own special-case geometry. Never full 3D: "I prefer we use masks/table for height/z rather than doing full3d".
- **2D first, then one height correction.** "the idea is we use 2d and then we do a single pass to correct based on z distance the more realistic it is the better it is but let's not add 3d geometry for nothing if we can do 2d plus a small fix".
- **Correct first, and fast.** "we do in order a) cleaning up and ensuring movement/light/vision computations are correct and elegantly written". Also "things have to be fast also faster than now … measurement are gonna be noisy — but we have to be correct first".
- **Lean.** No new systems or layers; delete special cases. No `isinstance`/`getattr` cheats, no late imports, imports form a DAG.

## 2. Geometry consistency audit (code at `4f0a2d0bfe`)

| # | Computation | Vertical rule today | Missing cell | Distance | Code |
| --- | --- | --- | --- | --- | --- |
| 1 | Sight, single-plane map | none: shadowcast, or the directional ray when any optical edge exists | **wall** (`~exists`) | unfloored planar Euclid radius | `gridmap.py:5598-5620`, `5480` |
| 2 | Sight, layered map | slabs tested **at the crossing** (`limits`, fraction f); walls/props by **band overlap over the whole ray height range**; cliffs a **third rule**, same plane only; bands built only at **endpoint heights**; wall tiles occupy **only band z+1** | air | planar Euclid ≤ r **and** \|dz\| ≤ r | `layered_sight.py:131-176`, `gridmap.py:5632-5731` |
| 3 | Kernel choice | **per world**: `len(_cell_exists) > 1`, so one remote tile switches every query | — | — | `gridmap.py:5586-5627` + 23 branches |
| 4 | Light | flat: the sight kernel without height. Layered: carried at z+1.2; placed at the anchor's **base band** or **floor level**, so its own slab hides everything below | as 1 or 2 | `max(sqrt(planar), \|dz\|)`, unfloored | `gridmap.py:6657-6668, 6895-6925` |
| 5 | Spell propagation / AoE line of effect | flat directional (**any** band blocks); layered as 2 in the PROPAGATION channel | wall / air | AoE radius `ceil(sqrt(farthest))` | `gridmap.py:7290-7315`, `aoe.py:271` |
| 6 | Reach, threat, touch, projectiles | flat supercover with corner bridges; layered or cross-height uses `_support_contact_clear`, a **separate interpolated body-band corridor** | wall / air | `support_distance_feet` | `gridmap.py:3679-3790, 3094-3210` |
| 7 | `raycast_clear` (body responses) | its own transition-aware flat line (`_transition_clear`) | wall | — | `gridmap.py:5380` |
| 8 | Flight | the flyer's **currently lit** visible cells, plus its own landing mask (centre and edge see-through body blockers, crossing rules with a flight-only knowledge rule) | as sight | `support_distance_feet`, written inline | `gridmap.py:2963-3034, 5932-5975` |
| 9 | Jump and forced moves | `_support_contact_clear` corridor; drops admitted through walking's `can_transition` | air | jump distance | `actions.py:364-440, 3596-3940` |
| 10 | Walking | adjacency, stairs and slopes; **multi-level drop edges**; unseen blockers ignored; bumps remembered | — | step costs | `gridmap.py:2853-2880, 6063-6065` |
| 11 | Tremorsense | propagation ray, with ground connectivity **only on layered maps** | as 5 | sense radius | `sensory.py:2215-2232` |
| 12 | Sense ranges (darkvision etc.) | already `max(vertical_feet, floored planar)`; no change needed (Astra's correction) | — | as `support_distance_feet` | `view.py:358-366` |
| 13 | Spell walls (crossing rules) | per-step predicate on flat maps; layered stamps them at the **6 ft band of every floor in the column** | — | — | `gridmap.py:5703-5718` |
| 14 | Missile interception and spell-wall contacts | `wall_support_path_contact`: **band overlap over the whole endpoint height range**. Probe: it reports a contact with a 10-ft wall where the line crosses at 23.5 ft. | — | — | `wall_geometry.py:210`, used by `wall_constructions.py:67, 82, 252, 874` and `wall_fields.py:172` (Wind Wall) |
| 15 | Corner policy at an exact grid corner | the sight/propagation kernel accepts **either** diagonal passage; the reach walk requires **both**. Probe: propagation True, projectile reach False for the same diagonal. | — | — | `layered_sight.py`/`view.py` entry rules; `gridmap.py:3775-3790` |

**Result:** 5 vertical rules, 2 missing-cell rules, 4 distance formulas (3, since sense ranges already match), 4 line implementations (shared route, `_support_contact_clear`, `_transition_clear`, `wall_support_path_contact`) and 2 corner policies.

## 3. The one rule set (target)

- **R1 — Samples.** Every creature, emitter, spell origin and target is sampled at its support + 1.2 steps (6 ft). No floor-level or base-band emitters.
- **R2 — A missing cell is air only above ground** (human: "an empty tile to be considered air should have z > 0").
  - A missing cell at Z > 0 never blocks.
  - A missing cell at Z ≤ 0 is solid ground: it blocks like a full-storey wall tile, as flat maps do today.
  - The meaning of a gap then depends only on its own Z, never on whether other floors exist, so locality is fixed.
- **R3 — One line test.**
  - Use the shared XY supercover route.
  - The line's height at each route step is interpolated between the two samples.
  - An owner blocks if it is in the channel **and** the line's height **where it crosses that owner** lies in one of the owner's bands. Wall tiles and objects occupy their full declared bands.
  - Slabs block where the line crosses their height over a slab cell (today's `limits` table).
  - Cliff faces are ordinary edges; the `cliffs` family is deleted.
  - A same-floor line has constant height, so it reduces **exactly** to today's 2D wall pass at band z+1.
  - Implementation: one extra per-step band bit (the band at that step's line height) AND-ed into the existing packed edge bits before the existing OR-reduce. Bands are built for every integer height between the samples in the window. No full 3D.
  - **One corner policy for every line:** the kernel's existing entry rule at an exact grid corner. Reach, projectiles and transfers use it too (C11).
  - **Other line tests follow the same rule:** missile interception and spell-wall contacts (`wall_support_path_contact`, audit row 14) use the crossing height too, so the published contact Z is the crossing band.
- **R4 — Three channels on the one line.**

  | Channel | Used by | What blocks |
  | --- | --- | --- |
  | OPTICAL | sight, light | optical owners |
  | PROPAGATION | spells, AoE line of effect, reach, threat, touch, projectiles, the tremorsense ray, `raycast_clear` | propagation owners |
  | Transfer | flight, jump, forced pushes | **the OPTICAL line plus see-through edge body blockers (glass, grilles) plus every support slab the line crosses (transparent ones too, from existing support data) plus crossing rules**, the human's flight rule; centre props never block |

- **R5 — Crossing rules** are evaluated at the step where the line crosses them, per channel, with one knowledge rule for everyone. An owner is known if it is in `spatial_effects`, or if any of its `crossing_provider_uuids()` is perceived.
- **R6 — One distance: 2D plus a height correction.** `support_distance_feet` (floored planar distance, corrected by the height difference) is used for every range:
  - FOV radius;
  - reach and spell range;
  - flight and jump budgets;
  - the AoE radius;
  - light radii (human: "2d plus a small fix").

  Sense ranges already use it (`view.py:358-366`). **Cross-floor AoE stays deferred** (human: "we can ignore cross floor aoe for now"), so areas keep their origin floor (`Sphere.positions_from`).
- **R7 — Kernel choice is speed only, per query.** Use the flat fast path when the query window holds one plane. It must equal R1–R6, proven by a randomized parity test. Shadowcast is deleted. The flags are removed from the cache keys.
- **R8 — One knowledge rule for plans.**
  - Walking, flight and jump plans use cells visible now or remembered (`senses.seen`), and ignore unperceived owners.
  - Execution checks the objective truth.
  - A cancelled flight or jump landing is remembered as blocked (`collision_blocked`), as the handoff decided. It is offered again from the next turn.
- **R9 — Leaving a height:** only by forced movement, flight or jump. An ordinary Move never steps down a ledge.
- **R10 — Tremorsense** always requires ground connectivity.

## 4. Player-visible changes (each follows from §3; the human may veto any)

| # | Change | Rule |
| --- | --- | --- |
| C1 | Walls and edges are tested at the height where the line crosses them, not over the line's whole height range. Someone on a floor resting on a 10-ft wall sees and shoots the ground outside (probe today: none of x3–8 is seen; the geometry says all of it is). On `xyz_exercise`, units on the upper floors see past the courtyard tower: 407 looking-down and 53 looking-up sight pairs, and 312 / 44 effect pairs, become visible (S0 measurement, 101 origins). `xyz_buildings` is unchanged. | R3 |
| C2 | A remote tile can no longer change local sight. Ground-level gaps stay solid, so flat maps keep today's behaviour. Low (band-0, under 5 ft) props no longer block a 6 ft line: the Gallery gains +3 to +35 propagation cells at 4 of 25 origins over low benches. | R2, R3, R7 |
| C3 | Fire Bolt from a cliff top hits a basin target it can see. Reach up to a creature on a 5 ft slab directly above becomes legal. | R4 |
| C4 | Floor-level torches light down through holes. | R1 |
| C5 | Walking avoids a Wall of Force it can see. | R5 |
| C6 | Flight takes remembered landings. A blind flyer can fly to remembered spots. A failed landing is remembered and offered again only from the next turn. | R8 |
| C7 | The fighter's 8 Gallery jump targets over the statue and chair return, and so do the caster's 2, (28,13,0) and (29,12,0). Jumps cancel at take-off like flight. | R4 |
| C8 | Ordinary Move no longer drops off ledges (revert). A shove off any height lands on the first support below. | R9 |
| C9 | Range boundary cells shift slightly where unfloored distances become `support_distance_feet`: the sight radius edge, and torch bright/dim edges (about one ring). | R6 |
| C10 | Tremorsense on flat maps also requires ground connectivity. | R10 |
| C11 | At an exact grid corner between two blockers, weapon reach and projectiles pass exactly when sight and spells pass. Today reach demands both diagonal sides open. | R3 corner policy |
| C12 | Every map moves to the DMG corner rule (human, 30 October; see the [sight design](XYZ_SIGHT_CORE_DESIGN_2026-10-30.md) §1), symmetric, for sight, effects and light. Nothing today's ray table sees becomes hidden; squares a knight's move behind pillars become visible. On random rooms with pillars it sees 1,711 more squares than the ray table, and 945 more / 38 fewer than shadowcasting. Conditional on the cost gate. | R7 |
| C13 | Missile interception (Wind Wall and spell walls) no longer triggers when the line passes above the wall. | R3 |
| C14 | Flight, jump and controlled forced moves can no longer pass through a transparent (glass) floor slab. This is a correction: the old body-transfer check rejected it, and a naive optical check would let it through. | R4 |

Human decisions on the remaining handoff items:
- **Dimension Door:** "it's a spell — you need to see where you cast it for now". Options are the currently visible supports within range, so no unseen cell is listed.
- **Stone bridge art:** left as it is. Only the after-builder mutation is moved into the builder.
- **Flat area rebuild:** moved to Phase 8 (performance).

## 5. Phase 0: measurement tooling and baseline (no production change)

The human: "let's not be autistic about timing tolerance … things have to be fast also faster than now … measurement are gonna be noisy — but we have to be correct first". So no tolerance machinery.

**0.1 Harness** (`devtools/performance/xyz_qualification.py`):
- Add `--samples N` (default 9), interleaved base/new as today, and report each lane's median delta in ms and %.
- **Clear slowdowns are fixed, noise is not chased.** A lane counts as slower when its median delta is larger than both its own base spread and 5%. Small deltas are recorded, not argued.
- **Decided workload changes.** The workload assertion (`:251-252`) stays. For a lane whose work a decided C-item changes, record both workloads instead of raising, and still compare timing:
  - `gallery.choices_fighter` and `gallery.choices_caster` for C7, with `JUMP_AUDITS` deleted in M4;
  - `gallery.fireball` and `gallery.spirit_guardians` if C2's low-prop change alters their propagation.

**0.2 Kernel cases** inside `xyz_qualification.sample()`, as a `kernel.*` case family (one sample per process, JSON output, public API only):
- the line kernel per channel, on 2 flat maps, the Gallery and `xyz_buildings`;
- fresh flight landings at 30/60/120 ft;
- one torch add/move/remove, flat and stacked.

These replace `.runtime/xyz-flight-direct/measure-visible.py` (which reads the private `_path_cache`) and the p14 microbench.

**0.3 Baseline** at `4f0a2d0bfe`, with `--seats faction --ai-side on`, on:
- `native.traps`, `native.objects_plain`, `native.objects_hidden`;
- `content.visible-100`, `content.remote-100`;
- `gallery.darkness_daylight`, `gallery.room_reentry`, `gallery.caster_steps`;
- `gallery.choices_fighter`, `gallery.choices_caster`;
- `gallery.fireball`, `gallery.spirit_guardians`;
- the `kernel.*` cases.

`turn_start` belongs to Phase 8.

**Exit:** the baseline medians are recorded in the status doc; the harness change is committed.

## 6. Phase 1: the geometry core (one line test)

### G1 — Crossing-height bands (R3, R5)

**Kernel** (`layered_sight.py` / `_compute_layered_fovs`):
- Replace the band-overlap loop (`layered_sight.py:157-161`) and the always-applied `source_walls`/`target` terms with the per-step band bit.
- Build bands for every integer height between the min and max sample within the window, not only endpoint heights (`gridmap.py:5647`).
- Wall tiles get their full storey bands (`gridmap.py:5671, 5677`).
- Crossing-rule edges are stamped at their true band per floor, not at every floor's 6 ft band (`gridmap.py:5703-5718`).
- Delete the `cliffs` family, `cliff_bits` and the CLIFF branch (`gridmap.py:5697-5701`; `layered_sight.py:152-157`).
- Keep the slot packing; it was measured 25–42% faster.

**Tests:**
- the Q1 probe scene (`scratchpad/q1/upper_floor_shot.py`), asserting the geometry rows;
- same-floor walls still block;
- cliff on `xyz_buildings` with the real builder:
  - the rim edge (−11,7,2) sees the foot (−10,7,0);
  - (−12,7,2) does not see the foot but sees x ≥ −9;
  - basin (−9,7,0) does not see (−13,7,2);
- a wall on an intermediate storey blocks a line crossing at its height;
- a crossing-rule wall blocks only at its bands.

**Interception (audit row 14, C13):** `wall_support_path_contact` (`wall_geometry.py:210`) tests the wall at the line's crossing height, not over the whole endpoint height range. Its callers keep their signatures: `wall_constructions.py:67, 82, 252, 874` and `wall_fields.py:172` (Wind Wall). Tests:
- a missile whose line crosses a 10-ft wall at 23.5 ft gets no contact;
- one crossing at 6 ft does;
- the published contact Z equals the crossing band (`test_xyz_client_followups.py` Wind Wall cases).

**Speed:** `kernel.*` layered sight and propagation should be no slower than base.
- One optimization attempt is allowed: the per-step band bit, built only for bands present in the window.
- If it is clearly slower after that, stop and report the number. Do not drop the rule, and do not start open-ended kernel work.

### G2 — Missing cell is air; one kernel per query (R2, R7)

- **Missing cells by their own Z (R2).**
  - Flat masks (`gridmap.py:5480`) keep `~exists` for Z ≤ 0 planes and drop it for Z > 0.
  - The layered build adds missing Z ≤ 0 cells as full-storey stops, like wall tiles, and treats missing Z > 0 cells as air.
  - Flat-map gap semantics are unchanged. Deleting shadowcast changes only corner shadows (C12).
- Delete the shadowcast path (`:5605-5620`) with all its bookkeeping:
  - `dnd/core/shadowcast.py` and its import (`:26`);
  - `_directional_blocking_owners` (`:555-556`), its refreshes (`:1038, 4266`) and its reset (`:7445`);
  - `_has_directional_blockers` (`:5333-5335`);
  - the tests that read them (`test_scoped_query_caches.py:155`, `test_local_optical_inputs.py:259`). Rewrite them on behaviour.
- The flat directional fast path writes centre and edge transit only from owners whose bands include z+1, so it equals G1 at constant height.
- Choose the fast path per query when the query window holds one plane. Remove `directional` and `len(_cell_exists) > 1` from the FOV and propagation cache keys (`:5586-5627, 7306-7315`).
- Delete the other world-level branches, or reduce them to per-query window checks (the 23-branch list in the vision study).
  - The dead ones are `aoe.py:268` and `wall_fields.py:46`.
  - `gridmap.py:5835` and `sensory.py:2646` are one-plane shortcuts. Delete each only after the G2 parity test shows the general path gives identical results on single-plane windows; otherwise keep it as the fast path.
  - `area_object_contacts` (`gridmap.py:3924`) keeps its layered branch, the one consistent with R2 (a boundary contact toward a missing neighbour is admitted). Delete the flat branch.
- **Tests:**
  - Replace `test_xyz_layered_senses.py:67-81` with `test_a_gap_means_the_same_with_or_without_other_floors`: (6,0,0) sight and propagation are equal with no tile, with (40,40,2), (3,5,2) or (3,0,2), and after each is removed. The (4,0,0) blocker still blocks.
  - Add a randomized fast-path-versus-layered parity test: gaps, pillars, band-0 props, edges. This proves the two new kernels agree; it does not prove parity with the old behaviour.
  - Pin the C12 change explicitly: a flat 7×7 room, observer (1,1,0), full-height pillar (3,3,0). (4,5,0) is not seen; shadowcasting saw it.
  - Re-run the 20 flat catalog maps' sight per origin. They must still show 0 differences against base; any difference is reported.
  - `test_propagation_line_of_effect` (120 random rooms) and `test_eb_12_003d` should stay green unchanged, since ground-level gaps stay solid. A failure there is a regression, not a rule change.
- **Speed:** all flat lanes, plus `kernel.*` flat sight, which is expected faster without shadowcast (measured 5–15× per cold origin).
- **Stop condition:** if a single-plane query has to use the slower layered kernel (6–10×), stop and report.

### G3 — Samples: emitters at 6 ft (R1)

- `_light_fovs` (`gridmap.py:6895-6902`) requests every emitter at its support + 1.2 through `compute_fov_cells`.
- Delete only the height expression in `_light_fovs` (`:6898-6900`).
  - `_light_height` stays: `_revise_light_source` uses it to write the renderer field `base_height_steps` (`:6657-6666`).
  - Delete the `compute_light_fov` alias (`:5733`); move its 2 test callers to `compute_fov`.
- `WallTorch.light` (`torches.py:772-776`) uses the same 3D candidate box as `torches.py:686-693`.
- **Tests:**
  - a torch above a slab leaves Z0 unlit;
  - through a hole, the lit cells at Z0 equal the sight set from the emitter ∩ radius, for carried, placed and cresset torches;
  - a ground torch lights upward through a hole;
  - `WallTorch.light` by a hole: fold = fresh;
  - flat footprint parity on Gallery and crypt.

### G4 — One distance (R6)

- FOV radius filters (`sight_within`, `gridmap.py:268-275`; `layered_visibility`'s `within` and \|dz\| check) use `support_distance_feet`.
- Sense ranges already do (`view.py:358-366`); no change.
- The AoE propagation radius uses it (`aoe.py:271`). Membership stays on the origin floor: cross-floor AoE is deferred.
- Light radii use it (`_light_levels`, `gridmap.py:6913-6916`).
- Add a vectorized `support_distances_feet(origin, positions)` to `dnd/core/elevation.py`, used by every array call site, including the flight inline copy (`gridmap.py:5945`).
- **Tests:** boundary cells for the sight radius, an AoE sphere and a torch radius.

### G5 — One line for reach and body responses (R4)

**Why reach cannot run on the plain kernel:** reach carries per-access provider rules. `contact_passage_allows` decides access per HAND / LIGHT_WEAPON / WEAPON / NATURAL / BODY / PROJECTILE; real windows, doors and cabinet passages depend on it. Reach also carries a knowledge observer and a terminal provider (`gridmap.py:3679-3755`). The cached propagation kernel cannot see any of these.

**So `can_reach_between` keeps exactly one provider walk inside GridMap:**
- It is today's flat `cell_allows`/`side_allows` walk along the shared supercover route (`:3775-3790`).
- At each step it reads the owner bands at **the 6 ft line's height at that step**, the same R3 rule.
- **At an exact grid corner it uses the kernel's entry rule** (one corner policy, C11), not "both diagonal sides open".
- **Slabs:** it checks every opaque or body-blocking support slab the line crosses, using the same `limits` crossing data. That includes a same-XY vertical line, which has no XY steps.
- Together these make it valid across heights.
- Delete the `_support_contact_clear` call and its layered branch (`:3762-3764`).
- Same line and same heights as the kernel; a different predicate per access.

**Other changes:**
- Objective PROJECTILE reach with no terminal provider may read the propagation kernel directly, as a fast path.
- `raycast_clear` / `_transition_clear` (`:5380`, used by `body_responses.py:78`) use the same walk.
- **Tests:**
  - Fire Bolt from the `xyz_buildings` rim (−12,7,2) hits a seen basin target (−6,7,0);
  - reach to a creature on a 5 ft slab directly above (C3);
  - bars or a grille admit a hand or light weapon but not a body or longsword, at the same height and across heights;
  - reach through a slab between floors at the same XY is refused;
  - at an exact diagonal corner between two blockers, projectile reach equals propagation (C11);
  - `test_xyz_supported_transfers.py:320-330` flips;
  - threat cells and `body_responses` regressions stay green.

### G6 — Known crossings for everyone (R5, C5): its own commit

- Move the "known owner" rule into `spatial_crossing_allows` (`gridmap.py:2737-2740`), under its existing `subjective` guard. An owner is known if it is in `spatial_effects`, or if any of its `crossing_provider_uuids()` is perceived.
- Delete the `known_crossing_owners` parameter (`:2717, 2739, 3021`).
- **Test:** a walker who sees a Wall of Force gets no subjective path through it; one who cannot see it does, and bumps.

### G7 — Tremorsense connectivity (R10, C10): its own commit

- `sensory.py:2223` applies `connected_propagation_positions` on every map, not only layered ones.
- **Test:** a tremorsense creature does not feel a creature on an isolated slab at the same XY, on a flat-style map with a raised island.

**Phase 1 exit:**
- Focused sight, light, propagation, sensory and reach tests.
- The `test_xyz_scene_settlement.py` incremental-versus-full oracle and the Gallery seat oracle.
- All Phase 0 gates.
- A one-shot adherence review.

## 7. Phase 2: movement on the core

- **M1 — No walking off ledges (R9, revert).**
  - Delete:
    - the `can_transition` drop branch (`gridmap.py:2872-2880`);
    - the walking drop edges (`:6063-6065` becomes `if abs(dz) > 1: continue`);
    - Move's `dropping` code (`actions.py:1067, 1076, 1142-1144`);
    - `is_drop_step`.
  - Restore `test_telekinesis_landing.py:216`, `test_static_architecture.py:149` and `test_world_entity_initialization.py:75-77`.
  - Invert `test_xyz_supported_transfers.py:358-385`.
- **M2 — The transfer check (R4): one function.**
  - `GridMap.transfer_clear(start, ends, requester, *, subjective) -> ndarray[bool]`. A landing must:
    - be on the objective OPTICAL line from G1. This is the human's "can I see it", read without light, so remembered landings use the geometric line and knowledge only picks the candidates;
    - be a free support;
    - have no see-through **edge** body blocker (glass, grilles) on the line. The barrier list is built once per call; a subjective query uses only perceived blockers;
    - cross no support slab at all, transparent ones included, read from existing support data with the same `limits` crossing rule (C14);
    - pass `spatial_crossing_allows` for MOVEMENT and BODY, which includes G6's knowledge rule.
  - Delete the centre-contact branch (`gridmap.py:2984`), so centre props never block.
  - `:3016`'s `defaultdict` indexing disappears with `_flight_landing_mask` (M3). If any such indexing survives, use `.get(channel, ())`.
- **M3 — Flight.**
  - Candidates: `compute_fov_cells([(start, budget+1)])` within budget, then `transfer_clear`, then `collision_blocked`.
  - Remove `flight_visibility` from the cache key, and pass the collision layers into the three flight searches (`entity.py:6518-6528`, `actions.py:742, 862`).
  - Knowledge: `admit(visible|seen)` (`entity.py:6526`, unchanged), and `Move.path_error` accepts seen (`actions.py:817`).
  - **Bump memory (R8)** in `Move._apply` (`actions.py:1014-1046`), replacing `if not flying`:
    - when the subjective `transfer_clear` passes but the objective one fails, add the landing cell to `collision_blocked` and publish the existing `movement_collision` event;
    - if `projection.py:882` rejects a non-adjacent collision, stop and ask. Do not edit player publication on the fly.
  - Callers move onto `transfer_blocks`:
    - `Move.path_error` (`actions.py:835`), subjective;
    - the objective checks before and after the step in `Move._apply` (`:1017, 1111`);
    - the tests that call the deleted functions directly (`test_xyz_supported_transfers.py:156, 171, 205, 422`), rewritten through commands.
  - Then delete `admit_flight_transfer` and `_flight_landing_mask`.
  - **Tests:**
    - real-light remembered landings, replacing the `senses.cells`/`seen` writes at `test_xyz_supported_transfers.py:436-466`;
    - never-seen landings not offered;
    - a cross-floor remembered landing;
    - a cancelled landing disappears from flight and jump Choices this turn and returns next turn (`:210-215`).
  - **Gate:** kernel-script flight within allowance (base 1.61/3.19/3.64 ms).
- **M4 — Jump.**
  - Discovery is the flight search with budget = min(`jump_distance_feet()`, remaining movement), then `admit(visible|seen)` and `candidate_source="transfer"`.
  - Delete `requires_supported_transfer` (set at `actions.py:3619`), `ActorScan.supported_transfers` and `entity.py:6293-6298`.
  - **One jump discovery path.** `Jump.get_valid_positions` (`actions.py:3667-3705`) is a second, visible-only path. Its callers are `base_actions.py:1566, 1568, 1630` and `entity.py:7406`. It reads the same flight tree plus `admit(visible|seen)`, or is deleted if those callers can take the shared one.
  - `rule_error`: ground contact, known landing, range, `transfer_clear`.
  - `_apply` is one transfer, and the loop at `:3813` is deleted.
    - The objective `transfer_clear` runs **before** the step event, so it cancels at take-off.
    - It runs **again after** the take-off reactions and before payment and commit, as today (`:3862`). Reactions can remove or occupy the landing, move the actor or change its movement.
  - **Failed-landing memory for Jump**, in `Jump._apply` (R8): when the subjective check passed but an objective check fails, add the landing cell to `collision_blocked` and publish the same `movement_collision` event as Move.
  - Restore the 8 Gallery targets, and delete `JUMP_AUDITS` and the 385/77 expectations (`xyz_qualification.py`).
  - **Tests:**
    - `:182` flips;
    - `:218-227` becomes "admitted exactly when the line reaches the landing";
    - `:277-318`: no private writes; drive the vertical case through real remembered perception;
    - a Lantern Gallery jump over the statue;
    - a reaction that occupies the landing after take-off cancels the jump before payment;
    - a failed jump landing disappears from jump Choices this turn;
    - flight, jump and controlled forced moves up through a glass slab at the same XY are rejected (C14).
- **M5 — Forced movement.**
  - The push is checked by the **same `transfer_clear` barrier list** from M2, with a geometric end `(x+dx, y+dy, z)` that needs no support. No new band test.
  - No air position is ever created or published: the target is committed only at the landing support.
  - The drop goes straight down to the first support below.
  - Delete the airborne fallback in `admit_forced_step` (`gridmap.py:2959`).
  - Controlled and impact moves use `transfer_clear`. This covers `commit_forced_movement`, `Shove.calculate_final_position` and Telekinesis.
  - Delete:
    - `_support_contact_clear`, `admit_airborne_transfer(s)`;
    - `BodyColumnFacts`, `_body_column_facts`, `contact_column`, `FlatBodyContacts`;
    - every `body_columns` parameter and its dead branch.
  - **Tests:** `test_shove_off_supported_ledge…[20|250]` stay green, plus Telekinesis landing.
- **M6 — One cost unit in path trees:** feet everywhere (`gridmap.py:5929` `cost*5`; `navigation.py:283-287, 359, 487`).

**Phase 2 exit:**
- Focused transfer, telekinesis, static-architecture, world-initialization, combat-actions, tripwire, portal and navigation-advice tests.
- The flight, Choices, fighter and caster gates.
- A one-shot adherence review.

## 8. Phase 3: engine fixes

1. **AI progress, no behaviour change:**
   - `route_progress = route_progress or None`, and line 147 back to `is not None`, so "no advice" has one owner.
   - Test: 5 walking targets with the best not listed first; `decide(None) == decide(())` == that target.
2. **Tile elevation lookup** (`gridmap.py:4230`): read `_tiles_by_uuid` instead of `isinstance`.
3. **Tripwire** (`triggers.py:211-215`): add `Event.crosses_ground_edges()` (default False; overridden by StepMovementEvent and ForcedMovementEvent, following the `get_effect_origin` pattern) and remove both `isinstance` checks. Add shove and Telekinesis tripwire tests.
4. **Item-condition removal snapshot:** no change. Add the Magic Weapon recast regression; put it in `tests/manual/` if it takes more than about 10 s.
5. **Dimension Door: you must see where you cast** (human decision).
   - `get_valid_positions` (`conjuration.py:4100-4117`) lists the caster's currently visible supports within range, using `support_distance_feet`. It no longer scans the bounds of every floor.
   - The command rejects an unseen or unsupported destination before payment (`:4144-4145`).
   - The mishap remains for an occupied or non-walkable visible support.
   - Tests in `test_banishment_dimension_door.py` and `test_xyz_spell_transfers.py:101`:
     - a visible upper support is listed;
     - a hole, an unseen cell and anything past 500 ft are not;
     - an unseen destination is rejected without payment.

## 9. Phase 4: content and client items

1. **Stone banks:**
   - Add `visual_item_name` to `build_passive_architecture` (`visual_item_name or profile.visual_item_name`) and delete the after-builder loop (`static_architecture.py:280-282`).
   - Test the exact cut names. The surface art is unchanged.
2. **Floor under stairs:** already published. Add a regression test (`test_triskelion_content_publication.py:609`) and a handoff note.
3. **Cliff upper anchor:** in `xyz_buildings.py:111-115`, anchor at the upper support, with a placement test.

## 10. Phase 5: protocol schema 27

**Field removal:**
- `WorldTileChanges.elevation_steps`: field at `event_facts.py:257`; producer at `world_publication.py:277-278`.
- `anchor_elevation_steps`:
  - on `SpatialEffectSighting`, `SightingChanges`, `SpellSuppression` and internal `PerceivedSpatialEffect`;
  - producers at `area_conditions.py:192, 1125, 1135, 1141`, `wall_constructions.py:264`, `wall_fields.py:106`, `walls.py:131`, `sensory.py:3076` and `world_publication.py:165`;
  - consumers at `audience.py:121, 158-159`, `projection.py:139, 179-180` and `reduction.py:311`;
  - `sensory.py:2814` uses `sphere.center[2]` instead.

Also fix the docstring at `facts.py:1145`.

**Moved here from M4 (executor, 30 October):** jump Choices drawn from the flight search, listing remembered (seen) landings, need a new `candidate_source` value on the wire (`PositionRegion`, SDK `contracts.py:1448`). The command already accepts a remembered landing.

**Versions:** player 27, PlayerSequence 12, RecordedSequence 10, LogHeader 4, `server/protocol.py:46`.

**Regenerate, in order:** export, Python codegen, TypeScript codegen, the four fold-vector generators, then `cmp` the copies.

**Tests:**
- the schema review, Python codegen and SDK suite, `npm test`, and the fold-vector tests;
- `test_tile_field_updates.py:86-97` and `test_game_log.py:50`;
- the behaviour files;
- new `elevation_steps` rejection cases in Python and TypeScript.

**Then:**
- Regenerate the five `.player.json` recordings.
- Add a "Schema 27" handoff section covering:
  - the versions;
  - the Z sources;
  - the stairs note;
  - the cliff anchor change;
  - the object-reach note: raised material counts its height, e.g. the window-99 grille at 7 ft is 10 ft away;
  - C1–C14.
- Run fresh `xyz_buildings` and `xyz_exercise` SDK match transcripts and commit one compressed archive.

## 11. Phase 6: docs and evidence

- **Stale lines:**
  - `sdk/protocol/README.md:6, 13, 393-394`;
  - `XYZ_CLIENT_HANDOFF_2026-10-29.md:25-35, 232, 240-242`;
  - `XYZ_WIRE_CONTRACT_2026-10-28.md:1, 6, 11, 53-55, 96-101`, plus the deflection Z;
  - `XYZ_TRISKELION_CONTENT_HANDOFF:3, 5-6, 44-45`;
  - `RECOVERY_PLAN.md:15`;
  - `plans/XYZ_CLIENT_FOLLOWUPS_2026-10-30.md:69`.
- **Status doc:** one `agent_docs/XYZ_STATUS_2026-10-30.md` replaces `XYZ_REVIEW_REPAIRS`, `XYZ_SLOWDOWNS_AND_LIMITATIONS` and `review/milestone-history.md`. It holds the last suite, the unqualified commits, the performance failures and gate method, the per-failure ledger, and the open questions (undercroft, trench Z). RECOVERY_PLAN keeps one line plus a link.
- **Evidence:** move out of git into `.runtime/xyz-evidence-untracked/`, and fix the citing READMEs:
  - the 6 m4 `.gz` profiles;
  - `m0/probes-six-feet.json`;
  - `review/choices-failed06–09`, `fighter-failed12/13`, `guardians-failed01/03`;
  - `fixed-allowances.json`;
  - the two `bridge-*.journal.json.gz`.
- **`.gitignore`:** narrow the rule to `/agent_docs/measurements/triskelion-extra-2026-10-27/baseline-logs/`. Leave `/agent_docs/audits`, and leave the `TRISKELION_*` producer docs untracked.

## 12. Phase 7: qualification

- **Default suite:**
  ```
  systemd-run --user --scope -p MemoryMax=14G -- env PYTHONDONTWRITEBYTECODE=1 \
    /home/tommaso/.cache/dnd-engine/venv/bin/python -m pytest -q -p no:cacheprovider \
    --junitxml=.runtime/opus-xyz/default.xml 2>&1 | tee .runtime/opus-xyz/default.log
  ```
- **Per-failure ledger** in the status doc. Each failure is setup/API conversion, a decided rule change (cite C1–C14), or a regression (fixed).
- **Also run:** both SDK suites, the fold vectors, and every Phase 0 gate on the final commit. A slower lane is reported, never waived.

## 13. Phase 8: performance (requires the human's go after phase 7)

- Attribute the turn_start gap with the phase-0 sampling, using exclusive CPU spans and work counts.
- Fix the flat area rebuild.
- Time the remaining Gallery lanes.

## 14. Process

- **Commits:** one per numbered step on `feature/opus-xyz`, each with its tests green. No push. The handoff and this plan are committed first.
- **Reviews:**
  - One-shot anti-slop and anti-OOP reviews of this plan: done, and folded in.
  - **Plan adherence (AGENTS.md):** a fresh adherence reviewer at every phase boundary reviews that phase's diff against this plan. It is created fresh each time, not reactivated cold, following the human's guidance on sub-agent cost.
  - A fresh anti-slop plus anti-OOP review of each phase's diff.
  - Astra reviews for safety, via the human.
- **Work stays on the main thread:** edits, tests and timing.
- **Stop and report to the human** if:
  - a gate fails for a reason that is not a decided rule change;
  - a rule would need a new system;
  - work would touch NDClientGodot or hand-written client code.

## 15. Questions for the human

- None open. The human may still veto any of C1–C14.
