# One sight method: the banded ray table

30 October 2026. Design for the human; not started.

This **replaces G1 and G2** (and the line-test parts of G3 and G5) of the [cleanup plan](XYZ_CONSISTENT_PHYSICS_CLEANUP_PLAN_2026-10-30.md), which is on hold until this design is accepted. Code references are to `feature/opus-xyz` (`7090c5adc9`, production code = `4f0a2d0bfe`).

## 1. What the human asked for

- "we need a single method super efficient to always work".
- "if there is a faster alternative we use that if there is a proper alternative with the 3d taken in actual consideration we do that but the point is being super efficient".
- The 2D pass runs on the flattened XY plane and is then corrected by the angle/height table ("2d plane + table to read from angles covering"; "use 2d and then a single pass to correct based on z").
- A missing cell is air only above ground (Z > 0).
- Correct first.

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

1. **Decide the needed bands before any preparation** (Astra).
   - A request whose window holds only its origin's plane needs one band: its sample band. It prepares and reads **only that band**, exactly today's directional work.
   - Other bands are prepared only for requests whose targets lie on other planes, and only for the bands their lines can pass through.
2. **Entry layers per needed band** over the group's box (the existing `entry_layers`), packed into bit words. The packing exists in `layered_sight.py` and was measured 25–42% faster than plain arrays.
3. **Per origin:** the existing frame fill, one word per needed band.
4. **Per target:** gather `frame[steps]` along its route from the existing supercover route table.
5. **Height correction** (the single extra pass), only for targets on another plane:
   - **Edges** are tested at the line's **actual crossing fraction**, not `k/len`, because grid steps are not evenly spaced along a ray. The route table gains a precomputed crossing fraction per step, next to the steps it already stores.
     - Example from Astra: from (0,0,0) to (4,0,4), the first edge is crossed at f = 0.125, height 8.5 ft, band 1. `k/len` would pick band 2.
   - **Centre blockers** are tested separately from edges, at the fraction where the line passes the cell's centre, clamped to the cell's entry and exit. Today's entry bits merge centre and edge into one bit per step; for cross-plane targets they are kept as two bits, each with its own fraction.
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
| **A. Banded ray table (this design)** | flat: today's fastest; stacked: plus one band bit per step | heights by the crossing-band rule; floors by the slab table | implement first |
| B. Shadowcasting per band, in numpy | O(r²) per origin instead of O(r³); the Python version measured 5–15× slower | **not a drop-in:** a visibility mask loses *where* a ray was blocked, which the height correction needs (Astra) | an optional experiment only, if A's route cost dominates at the radii the game uses (measure r = 20/40/80). It must reach oracle parity. |
| C. Exact 3D ray casting | much higher | exact | rejected by the human ("no full 3D") |

**Rule:** keep A unless B is measured clearly faster at game radii. If B wins, only the 2D pass changes; the data (§3.1) and the height correction (§3.2 step 4) stay as they are.

## 5. Correctness

- **Scalar oracle (test-only module).** It walks one line at a time with the exact rule: ground void, crossing owners, and the entry corner rule.
  - It derives every crossing **independently** from the endpoints and the owners, using exact parametric crossings of cell boundaries, cell centres and slab heights. It never reuses the optimized route table or band selection (Astra).
  - Its cases include steep rays, reversed rays, exact corners, same-XY vertical queries, and barriers in an intermediate band anchored on another floor.

  `line_fov` must equal it:
  - on randomized flat and stacked worlds (pillars, gaps, low props, edges, holes, slabs, spell walls);
  - on the Q1 upper-floor probe, the cliff cases and the glass slab.
- **Flat equality with today** (radius unchanged, §3.2 step 6):
  - on all 12 directional catalog maps, every origin, sight and propagation equal the current directional kernel, apart from the C2 low-prop cells (listed);
  - on the 7 shadowcast maps, differences are listed. The vision study measured 0; Astra's pillar case is C12.
- **Incremental equals full:** the existing `test_xyz_scene_settlement.py` mutation oracle and the Gallery seat oracle stay green.

## 6. Speed targets

Measured on the same machine against `4f0a2d0bfe`, with 9 interleaved samples:

| What | Target |
| --- | --- |
| Flat maps with edges (Gallery, Crypt) | per origin ≤ today's directional (0.10–0.18 ms) |
| The 7 open maps | faster than shadowcasting (today 0.76–2.21 ms) |
| `xyz_buildings` | faster than today's layered (1.15–1.5 ms) and ideally within about 2× flat |
| A door toggle on `xyz_buildings` | no snapshot rebuild; only incremental band writes. Time the mutation **plus the queries that follow it**, with allocations and retained memory, against today's rebuild (Astra). |
| Lanes | sight, light and propagation lanes; Gallery Fireball, Spirit Guardians and turn_start, which are expected faster, not merely equal |

## 7. Steps (one commit each)

| Step | Work |
| --- | --- |
| S0 | The scalar oracle (tests only), plus `kernel.*` timing cases and the base numbers. |
| S1 | Banded transit: writers put owners into their bands, with floor-independent band predicates (§3.1). For flat maps the band-1 view equals today's layer (tested); the only change is C2. The incremental mutation tests add a barrier anchored on another floor that occupies an intermediate band. |
| S2 | `line_fov` replaces the directional, shadowcast and layered kernels for sight, light and propagation. Oracle, flat-equality and settlement tests. Timing. Delete `shadowcast.py` and its bookkeeping, the layered snapshot and `layered_visibility`'s rebuild, the cliff family, and the kernel flags. |
| S3 | Per-pair tests on banded transit: reach, interception, transfers, `raycast_clear` and volume surfaces. Delete `_support_contact_clear` and the duplicate geometry. |
| S4 | Measure alternative B, only if the S2 numbers say the route cost dominates. |

The rest of the cleanup plan (movement, fixes, schema 27, docs, qualification) resumes on top of this, unchanged in intent.

## 8. Questions for the human

None. This design follows (b) and the stated speed rule. The human may veto C2 (low props under 5 ft stop blocking a 6 ft line) or C12 (corner shadows on open maps).
