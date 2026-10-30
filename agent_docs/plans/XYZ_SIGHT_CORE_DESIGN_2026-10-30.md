# One sight method: the banded ray table

30 October 2026. Design for the human; S0 in progress.

This **replaces G1 and G2** (and the line-test parts of G3 and G5) of the [cleanup plan](XYZ_CONSISTENT_PHYSICS_CLEANUP_PLAN_2026-10-30.md), which is on hold until this design is accepted. Code references are to `feature/opus-xyz` (`7090c5adc9`, production code = `4f0a2d0bfe`).

## 1. What the human asked for

- "we need a single method super efficient to always work".
- "if there is a faster alternative we use that if there is a proper alternative with the 3d taken in actual consideration we do that but the point is being super efficient".
- The 2D pass runs on the flattened XY plane and is then corrected by the angle/height table ("2d plane + table to read from angles covering"; "use 2d and then a single pass to correct based on z").
- A missing cell is air only above ground (Z > 0).
- Correct first.

Decisions of 30 October, after S0's measurements:
- **The DMG corner rule** ("corner I would say if we can"): a line of sight exists between two squares if, from a corner of one, a line to any part of the other neither passes through nor touches a blocker (DMG 2014 p. 251, grid rules). Touching at the viewer's own starting corner does not count; otherwise a one-square corridor is blind. "If we can" makes it conditional on the cost gate in §6.
- **Symmetric:** two squares see each other if the rule passes in either direction.
- **One rule for every channel:** sight, effects (line of effect, area reach) and light.
- **Spells are part of validation and speed:** "let's integrate validation and proper handling of spells … remember the fireball destroying the items in the hall with a lot of observers", and "sleet storm as well as it was the slowest spell".
- **Wall of Stone forms on any floor** (`3da0cf70bb`); the existing-stone requirement is gone.

## 2. What runs today

| Path | Used when | Cost per cold origin (measured) | How it stays current |
| --- | --- | --- | --- |
| Symmetric shadowcasting (`dnd/core/shadowcast.py`, Python, per cell) | flat map with **no** optical edge anywhere: 7 of 22 catalog maps (open floors, weather review, field cache, arcane device, workshop) | 0.76–2.21 ms | none; recomputed per query. Ignores spell-wall crossing owners. Logged on 18 Oct as "a second sight rule" and as a rule violation. |
| **Directional ray table** (`_compute_directional_fovs` → `wall_visibility`, the speed track's PV1a-4) | flat map with any optical edge: 12 maps (Crypt, Gallery, Storehouse, …) | 0.10–0.18 ms (Gallery) | incremental per-plane `_transit` words (centre bit, structured, settled and blocked edge bits) written by `_write_transits` / `_write_structured_edges`; edge answers settled lazily on first read (`_settled_edge`) |
| Layered (`_compute_layered_fovs` → `layered_visibility`) | any map with more than one plane anywhere: 3 maps | 1.15–1.5 ms on Gallery-sized windows | a per-revision snapshot **rebuilt by Python loops over every tile and placement** on each optical or propagation change. It carries the three vertical rules of audit row 2. |
| Per-pair line tests: `upper_volume_sight_planes`, `raycast_clear` / `_transition_clear`, the `can_reach_between` walk, `_support_contact_clear`, `wall_support_path_contact`, the flight landing mask | individual pairs | — | each has its own geometry |

The speed track already made the directional ray table the main method. The other two kernels and the per-pair tests are what make the physics inconsistent and the layered maps slow.

## 3. The method

### 3.1 Data: banded transit, kept incrementally

The speed track's per-channel `_transit[channel][z]` words become **`_transit[channel][band]`**, with one band per 5-ft height step. The word layout and the lazy edge answers stay the same.

**The predicates lose their floor dependence** (Astra). Today `_center_blocks_at` treats an absent tile as blocking, and edge checks require supporting tiles at both endpoints. Bands between floors usually have neither.
- A band word is computed from the owners that **occupy that band**: tiles, objects, boundaries and crossing owners. That includes barriers anchored on another floor, such as a tall wall anchored at Z 0 that occupies the bands above it.
- No air tile is created, and a supporting tile is never required in a band.
- "A missing cell is solid" applies only to ground-level and lower bands (Z ≤ 0), read from `_cell_exists`.

Each owner is written into the bands it physically occupies:

| Owner | Bands |
| --- | --- |
| Tile centre blockers (wall tiles) | their full storey |
| Objects | `placement.band_heights(position)`; centre or edge bits as today |
| Boundary edges, cliffs included | their bands. Cliffs are ordinary edges; the cliff family is gone. |
| Crossing owners (spell walls) | structured edges in the bands their footprint spans, answered lazily as today |
| A missing cell at Z ≤ 0 | a stop in its storey's bands, read from `_cell_exists`; no writer |
| A missing cell at Z > 0 | air: nothing written |

Slabs (floors) remain `_cell_exists[z]`, plus the transparent-surface rule for OPTICAL, at height z.

**On a flat map** the only band a 6 ft line uses is band 1 (5–10 ft above Z 0).
- That band equals today's plane-0 layer.
- One exception: an owner present only in band 0, under 5 ft, such as a low bench, no longer blocks a 6 ft line. This is change C2.

### 3.2 Kernel: one function for every channel

`line_fov(channel, requests)` is today's `_solve_directional_group` / `wall_visibility`, generalized. For each group of origins (`compact_window_groups`, as today):

**Order: verticality first** (human: "this is all secondary if we do not worry about verticality … we are here to solve the xyz"). Steps 1–6 below are built and proven with **one centre line per target**, the speed track's route, plus the height band at every step. The corner rule (C12) is layered on afterwards, in S4, as extra stages over the same banded data, so it never changes the vertical design:
- stage 1 is this centre line: a clear centre line means visible, because the corner rule sees everything the centre ray sees;
- stage 2, when the centre line hits a blocker: the squares in that column that every corner line also crosses; all blocked means hidden;
- stage 3, for the rest: corner lines one at a time, each stopping at its first contact, stopping at the first clear one. Back corners never decided a target and are dropped.

Measured in bits read against today's single route (S0 analysis, flat maps): Gallery 1.11× at 50 ft and 1.17× at 120 ft; Crypt 1.64× and 1.62×; open floor 1.00×; open rooms crowded with pillars 1.53× and 2.4×. The pillar case still grows with range; the planned fix shares work along a clear corner line, as today's table shares route prefixes. Symmetry ("if I see you, you see me") is to be measured as the combination of the two creatures' own fields, instead of tracing reverse lines: the reverse lines add about a third more reads and decided 0–0.3% of squares.

1. **Decide the needed bands before any preparation** (Astra).
   - A request whose window holds only its origin's plane needs one band: its sample band. It prepares and reads **only that band**, exactly today's directional work.
   - Other bands are prepared only for requests whose targets lie on other planes, and only for the bands their lines can pass through.
2. **Entry layers per needed band** over the group's box (the existing `entry_layers`), packed into bit words. The packing exists in `layered_sight.py` and was measured 25–42% faster than plain arrays.
3. **Per origin:** the existing frame fill, one word per needed band.
4. **Per target:** gather `frame[steps]` along its route from the existing supercover route table.
5. **Height correction** (the single extra pass), only for targets on another plane:
   - **Edges** are tested at the line's **actual crossing fraction**, not `k/len`, because grid steps are not evenly spaced along a ray. The route table gains a precomputed crossing fraction per step, next to the steps it already stores.
     - Example from Astra: from (0,0,0) to (4,0,4), the first edge is crossed at f = 0.125, height 8.5 ft, band 1. `k/len` would pick band 2.
   - **Centre blockers** are tested separately from edges, at the fraction where the line passes the cell's centre, clamped to the cell's entry and exit. Today's entry bits merge centre and edge into one bit per step; for cross-plane targets they are kept as two bits, each with its own fraction. (`tests/line_oracle.py` is the reference.)
   - The band at a fraction f is `floor(s + (t − s)·f)` for sample heights s and t (support + 1.2 steps). AND it with that band's bit, then any-reduce.
   - **Slabs:** the existing `limits` table (f = (H − S)/(T − S)), checked at the crossing point.
6. **Radius:** unchanged in this design: today's per-kernel radius filters are kept, so flat results stay comparable. Moving every radius to `support_distance_feet` stays in the cleanup plan's G4, with its C9 boundary changes (Astra: offset (6,1) is outside today's 6-cell radius but inside the floored distance).

**Results:**
- The kernel choice is never per world, so a remote tile cannot change local sight.
- Shadowcasting, the layered snapshot rebuild and the cliff family all go.

### 3.3 Everything reads the one method

- **Whole-field queries** call `line_fov`:
  - sight (`compute_fov_cells`);
  - light (emitters at support + 1.2);
  - propagation (`compute_propagation_fov_cells`, the AoE line of effect, the tremorsense ray);
  - flight candidates (OPTICAL).
- **Per-pair tests** walk the same route over the same banded transit, with the same per-step band. They keep only their own predicate:
  - reach applies the per-access `contact_passage_allows`;
  - interception (`wall_support_path_contact`) returns the crossing band as the contact Z;
  - transfers add every crossed slab, transparent ones included;
  - `raycast_clear` uses the channel's bits;
  - `upper_volume_sight_planes` is replaced if the rule gives the same surfaces (checked in S3).

  One corner policy applies to all of them: the existing entry rule.
- **Caches:** `_fov_cache` and the propagation cache are keyed by origin and channel, with the existing scoped invalidation. They carry no kernel flags.

## 4. Alternatives, and how we choose

| | Cost per origin | 3D | Verdict |
| --- | --- | --- | --- |
| **A. Banded corner table (this design)** | flat: about 1.3–2× today's single route (to be measured, §6 gate); stacked: plus one band bit per member | heights along the centre axis; floors by the slab table | implement first |
| B. Shadowcasting per band, in numpy | O(r²) per origin instead of O(r³); the Python version measured 5–15× slower | **not a drop-in:** a visibility mask loses *where* a ray was blocked, which the height correction needs (Astra) | an optional experiment only, if A's route cost dominates at the radii the game uses (measure r = 20/40/80). It must reach oracle parity. |
| C. Exact 3D ray casting | much higher | exact | rejected by the human ("no full 3D") |

**Rule:** keep A unless B is measured clearly faster at game radii. If B wins, only the 2D pass changes; the data (§3.1) and the height correction (§3.2 step 4) stay as they are.

## 5. Correctness

- **Scalar oracle (test-only module, `tests/line_oracle.py`).** It decides one pair at a time with the centre line and exact fractions: heights, slabs, ground void, edges and centre owners in their bands. Spell walls enter in S1–S2 as the edges their own predicate blocks (`blocks_crossing_between` for each adjacent transition), never through the kernel's tables. S4 adds the corner rule's reference.
  - It derives every crossing **independently** from the endpoints and the owners, using exact parametric crossings of cell boundaries, cell centres and slab heights. It never reuses the optimized route table or band selection (Astra).
  - Its cases include steep rays, reversed rays, exact corners, same-XY vertical queries, and barriers in an intermediate band anchored on another floor.

  `line_fov` must equal it:
  - on randomized flat and stacked worlds (pillars, gaps, low props, edges, holes, slabs, spell walls);
  - on the Q1 upper-floor probe, the cliff cases and the glass slab.
- **Flat equality with today** (radius unchanged, §3.2 step 6):
  - on all 12 directional catalog maps, every origin, sight and propagation equal the current directional kernel, apart from the C2 low-prop cells (listed);
  - on the 7 shadowcast maps, differences are listed; they are the centre line's pillar shadows until S4 brings the corner rule.
- **Spells:** the oracle cases include a Wall of Force (effects and walking, see-through), a Wall of Stone (sight too) and a Wall of Fire (opaque cells), flat and stacked. The Gallery spell lanes compare each cast's outcome (deaths, damage, destroyed props, events) between base and candidate; a difference is either a decided change or a failure.
- **Incremental equals full:** the existing `test_xyz_scene_settlement.py` mutation oracle and the Gallery seat oracle stay green.

## 6. Speed targets

Measured on the same machine against `4f0a2d0bfe`, with 9 interleaved samples:

| What | Target |
| --- | --- |
| Flat maps with edges (Gallery, Crypt) | per origin ≤ today's directional (0.10–0.18 ms) |
| The 7 open maps | faster than shadowcasting (today 0.76–2.21 ms) |
| `xyz_buildings` | faster than today's layered (1.15–1.5 ms) and ideally within about 2× flat |
| A door toggle on `xyz_buildings` | no snapshot rebuild; only incremental band writes. Time the mutation **plus the queries that follow it**, with allocations and retained memory, against today's rebuild (Astra). |
| **Corner rule gate ("if we can")** | flat per origin ≤ 2× today's directional and below shadowcasting; if the prototype misses it, the human chooses between the corner rule and the centre ray |
| **Spell walls on stacked maps** | after a Wall of Force or Wall of Stone, sight, effects and walking near it cost at most 1.5× the same queries without the wall. Today: 3–5× (`kernel.spell.*`: sight 2.9 / 4.9 ms, effects 5.3 / 4.8 ms per origin, walking 6.5 / 5.8 ms per walker, against about 1 ms without a wall); Wall of Fire, which only marks cells, already costs what the layered kernel costs |
| Lanes | sight, light and propagation lanes; the Gallery spell lanes (Fireball destroying the hall's props before 30 observers, Sleet Storm as the slowest spell, Wall of Stone, Spirit Guardians) and turn_start, which are expected faster, not merely equal |

## 7. Steps (one commit each)

| Step | Work |
| --- | --- |
| S0 | The scalar oracle (tests only): the centre line with heights, floors, ground void, edges, owners in their bands; named vertical cases (steep lines, Q1, cliffs, glass, a ground-anchored wall passing an upper floor) and random multi-floor worlds. `kernel.*` timing cases (sight, effects, door, flight, light, spell walls flat and stacked) and the base numbers at `3da0cf70bb` (production = `4f0a2d0bfe` plus the Wall of Stone change). The corner-rule cost analysis is kept as evidence for S4. |
| S1 | Banded transit: writers put owners into their bands, with floor-independent band predicates (§3.1). For flat maps the band-1 view equals today's layer (tested); the only change is C2. The incremental mutation tests add a barrier anchored on another floor that occupies an intermediate band; a door toggle and a spell wall write only their bands. |
| S2 | `line_fov` (centre line plus band per step) replaces the directional, shadowcast and layered kernels for sight, light and propagation. It equals the oracle on random multi-floor worlds; timing on `xyz_buildings` and `xyz_exercise` against today's layered kernel, including the door toggle and spell walls on stacked maps. Delete `shadowcast.py` and its bookkeeping, the layered snapshot and `layered_visibility`'s rebuild, the cliff family, and the kernel flags. |
| S3 | Per-pair tests on banded transit: reach, interception, transfers, `raycast_clear` and volume surfaces. Delete `_support_contact_clear` and the duplicate geometry. |
| S4 | The corner rule (C12) as stages over the finished vertical kernel (§3.2), with the §6 gate, and symmetry by combining creature pairs, measured first. |

The rest of the cleanup plan (movement, fixes, schema 27, docs, qualification) resumes on top of this, unchanged in intent.

## 8. Questions for the human

None open. C2 is accepted ("it makes sense to see through a clay stove"); partial cover from low owners is a later item, read from the same bands and, after S4, from the corner lines. C12 is the corner rule, conditional on the §6 gate.
