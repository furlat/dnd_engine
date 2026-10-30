# XYZ status

30 October 2026, branch `feature/opus-xyz`. The work follows the [sight core design](plans/XYZ_SIGHT_CORE_DESIGN_2026-10-30.md) and then the [cleanup plan](plans/XYZ_CONSISTENT_PHYSICS_CLEANUP_PLAN_2026-10-30.md). The human's direction: verticality first; the facing-buildings encounter (`encounter.xyz_buildings`, `battlefield.xyz_exercise`) is the scene the work must hold on.

## Measurement base and method

- **Base tree:** an export of `3da0cf70bb` in `.runtime/xyz-base/s0`. Its production code is `4f0a2d0bfe` plus the human's Wall of Stone change (any floor), which the stacked spell lanes need.
- **Harness:** `devtools/performance/xyz_qualification.py`, 9 interleaved samples per lane. A metric counts as slower when its median delta is larger than both its own base spread and 5%.
- **Noise:** the baseline ran beside test sweeps; base spreads reach 30–50% on some lanes. A steadier yardstick (the spread of the middle runs) belongs to qualification, not to this phase (human: "keep measurement realistic but do not get stuck on that till we have the actual 3d cases").
- **Raw data:** `.runtime/xyz-baseline/s0-3da0cf70bb/` (`raw.json`, `summary.json`, logs).

## Baseline medians (base tree, faction seats, AI on)

| Lane | Median | Spread |
| --- | --- | --- |
| Gallery Fireball cast (props destroyed before 30 observers) | 162.9 ms | 12% |
| Gallery Sleet Storm cast / concentration drop | 112.8 / 95.0 ms | 19% / 37% |
| Gallery Wall of Stone cast | 136.5 ms | 31% |
| Gallery Spirit Guardians cast / each 3-cell move | 49.1 / 104–126 ms | 6–27% |
| Gallery Darkness / Daylight | 72.5 / 107.1 ms | 16% / 26% |
| Gallery door close / open (room re-entry) | 55.2 / 58.9 ms | 22% / 38% |
| Gallery Choices: fighter miss, caster miss | 57.5, 149.6 ms | 10%, 20% |
| Sight per origin: Crypt, Gallery (ray table) | 0.074, 0.085 ms | 12%, 7% |
| Sight per origin: open floor, workshop (shadowcasting) | 0.591, 0.446 ms | 7%, 19% |
| Sight per origin: facing buildings (layered) | 1.084 ms | 52% |
| Effects per origin: facing buildings | 0.989 ms | 14% |
| Door toggle on the exercise map: queries after opening, whole cycle | 196, 391 ms | 17%, 20% |
| Flight landings per start, 30 / 60 / 120 ft | 2.07 / 3.37 / 5.26 ms | 27–33% |
| Torch on the facing buildings: add / move / remove | 0.93 / 2.17 / 0.28 ms | 9–22% |
| Exercise map after Wall of Force: sight / effects / walking | 452 / 799 / 336 ms | 17–33% |
| Exercise map after Wall of Stone: sight / effects / walking | 891 / 828 / 357 ms | 26–34% |
| Exercise map after Wall of Fire: sight / effects / walking | 207 / 194 / 163 ms | 31–46% |

Not yet in the baseline: `kernel.sight.exercise` and `kernel.effect.exercise` (added after the run started).

## Sight core progress

| Step | State |
| --- | --- |
| S0 | Committed (`73cbc459fd`, `6a21cfea3d`): the vertical line oracle, named vertical rows, both buildings maps, random flat and multi-floor worlds, timing lanes. |
| S1 | Built: blocking data per 5-ft band, written incrementally; a door or spell wall rewrites only its columns' bands and nearby edges. |
| S2 | Built: one line kernel for sight, effects and light on every map; the layered snapshot, shadowcasting and the cliff family are gone. |

### S2 speed, interim (3 interleaved samples against the base tree, machine busy with test sweeps)

| Lane | Base | S2 | Ratio |
| --- | --- | --- | --- |
| Sight per origin, facing buildings | 1.08 ms | 0.43 ms | 0.39× |
| Effects per origin, facing buildings | 0.99 ms | 0.52 ms | 0.53× |
| Door toggle cycle (exercise map) | 391 ms | 244 ms | 0.62× |
| Sight / effects after Wall of Force (exercise map) | 452 / 799 ms | 71 / 80 ms | 0.16× / 0.10× |
| Sight / effects after Wall of Stone (exercise map) | 891 / 828 ms | 99 / 110 ms | 0.11× / 0.13× |
| Flight landings per start, 60 ft | 3.37 ms | 2.94 ms | 0.87× |
| Torch add / move / remove | 0.93 / 2.17 / 0.28 ms | 0.99 / 1.27 / 0.32 ms | about equal / 0.59× / about equal |
| Door cycle retained memory | 257 KiB | 1,049 KiB | 4×: the band data kept per revision; to shrink (one byte per cell when bands fit) |

The spell-wall target is met: after a Wall of Force or Wall of Stone, queries cost what they cost without the wall. The full 9-sample qualification runs after the sweep.

## Decided changes seen so far

- **C1 (walls at the crossing height).** On `xyz_exercise`, units on the upper floors now see past the courtyard tower: 407 looking-down and 53 looking-up sight pairs and 312 / 44 effect pairs (101 origins). `xyz_buildings` is unchanged. A barrier anchored on one floor now also blocks the floors whose bands it fills (today the old per-floor checks did not see it from above).
- **C2 (low owners), accepted by the human:** "it makes sense to see through a clay stove -- later one we can add partial cover rules for ac maybe". An owner occupying only band 0 (under 5 ft) no longer blocks a 6 ft line. Partial cover (a low owner in band 0 between attacker and target giving half cover) is a later item; the S4 corner lines give the DMG cover count. Per-cell readers (a spreading area, `is_blocking_optics`) keep today's meaning: anything in the support's storey blocks.
- **Shadowcasting removed (S2).** Flat maps without wall edges now use the ray table: squares a knight's move behind a pillar are hidden until the corner rule (S4) brings them back. The 7 catalog maps that used shadowcasting showed 0 differences in the vision study.
- **Spell wall faces.** A line reaches the face of a crossing owner's section in the cell it enters (the section is that step's terminal provider); leaving the cell is still blocked. The field kernels and the per-pair checks apply the same rule. Before, shadowcasting maps ignored spell walls altogether and the ray table hid the wall's own cells, so Disintegrate could not target a Wall of Stone it saw.
- **Light from 6 ft (R1).** Every emitter lights from its support's 6 ft sample on every map; stacked maps lit placed torches from floor level before. A torch above a slab therefore leaves the floor below unlit, and an owner under 5 ft no longer shadows light (C2). The rest of G3 (the `compute_light_fov` alias, `WallTorch.light`, its own tests) comes with S3.

## Content heights (audit of every blocker, 30 October)

- Raised to 2 steps: `environment.blocker.barricade` (its description says it blocks sight) and the centre `DoorObject`. No catalog map places either.
- Already 2 steps or more: every blocker the catalog maps place (Gallery bookshelves and columns, furniture, abutments, walls, doors, windows).
- Deliberately 1 step: low props such as the clay stove (blocks effects only), tables, crates. The boulder and the covered market stalls and handcart stay 1 step for now (human: "we can change them later if they look unrealistic").

## Per-failure ledger

| Test | Cause | Decision |
| --- | --- | --- |
| `test_local_optical_inputs` (sight sees a square behind a pillar that propagation hides) | shadowcasting removed: one line rule for both channels | expectation updated; the corner rule (S4) restores it |
| `test_connected_footprint_queries` (a connected spread passed a 5-ft solid) | the per-cell reader read only band Z + 1 | fixed: per-cell readers read the support's storey (bands Z and Z + 1) |
| `test_multicell_objects` (light behind an object) | R1 lights from 6 ft and C2 lets a 5-ft object pass it | fixture: the object is 10 ft |
| `test_xyz_layered_senses` (a placed low emitter did not light the upper floor through a hole) | R1: every emitter samples 6 ft | expectation updated: carried and placed lights both light it |
| `test_disintegrate_outcomes` (Disintegrate on a Wall of Stone panel refused) | the ray table hid the wall's own cells (already true on base maps with an edge) | fixed: spell wall faces (above) |
| `test_spatial_crossing_candidates` (field equals `raycast_clear`) | the kernel and the per-pair check differed on wall faces | fixed: the same rule in both |
| `test_fireball_object_breach` (upper blast through a 20-ft door anchored below) | the door now blocks the upper floor (C1); the test's destruction profile kept the closed door's structure | fixture: the destroyed door gets an empty structure, as real doors have |
| `test_xyz_layered_senses` (a remote upper tile turned a ground gap into air) | C2: a remote tile cannot change local sight; a missing cell at Z 0 is solid (human) | expectation updated; the snapshot-bytes diagnostics went with the snapshot |
| `test_xyz_supported_transfers` (flight over missing ground) | a missing cell at Z 0 is solid ground up to 10 ft (human): the flyer stood in a pit | fixture: ground under the flight; the transfer door is 20 ft so the line meets it |
| `test_portals` (exit hidden behind a 10-ft wall) | C1: the line passes over the wall at 13.5 ft | fixture: a two-storey wall |
| `test_grid_pathfinding` (vision and propagation cache walls) | C2: generic items default to one band (5 ft) | fixture: 10-ft walls |
| `test_environment_prop_access` (clay stove blocks effects) | C2: the stove is 5 ft | expectation: effects pass over the stove, the 10-ft oven still blocks |

## Open questions for the human

- **Undercroft:** asserted only.
- **Trench Z:** supports below Z 0 are refused by the oracle until decided.
