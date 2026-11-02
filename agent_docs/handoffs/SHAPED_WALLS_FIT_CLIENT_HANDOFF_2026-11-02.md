# Client handoff: shaped walls on their measured fit (2 November)

> Read `BACKEND_TO_CLIENT_2026-11-02.md` first: it gathers this file and the rest of the day in one place.

- **Branch:** `features/astra-terrain` (dnd engine folder). Plan: `agent_docs/plans/DIAGONAL_EDGES_PLAN_2026-11-02.md`.
- **Protocol:** player schema **31**, unchanged; no new fields. What changes is which placement kind the straight pieces
  use, and one curve that no longer blocks.
- **Why:** each piece now sits on the grid shape its authored footprint fits best. The footprint is Astra's centreline
  and thickness, clipped to its cell, scored against every border, corner and diagonal on the lines between cell
  centres. Before this, all 26 pieces filled their cell.

## Per piece type, on the wire

| Pieces | Placement | Item | Engine rule |
|---|---|---|---|
| 14 straight `{dressed_stone,redwood}_{intact_control,broken_a,broken_b,broken_c,half,half_broken,full_to_half}` | **`kind: boundary`**, `boundary_direction` = `orientation`, bands 1 (`half`, `half_broken`) or 2 | an ordinary wall: `boundary_structure` (wall, its material, movement/optical/propagation, structural), lining in `visual_variant_id`, optional `wall_base` and `face_appearances` | a border wall in its bands; its cell stays open |
| 4 `…_diagonal_{rising,falling}`, 2 `arena_curve_2[_broken]` | unchanged: `kind: center`, `orientation`, band span | unchanged | a line across the cell's diagonal stops; a line through one triangle passes; the cell is closed |
| 4 `tower_curve_{1,2}[_broken]` | unchanged | unchanged | fills its cell in its band (0.75 cells thick, 65% / 76% of the cell) |
| 2 `arena_curve_1[_broken]` | `kind: center`, **`occupies_bands: false`** | **`blocks_movement: false`, `blocks_optics: false`** | blocks nothing (a corner clip, 6% of its cell); still targetable and breakable |

- **Diagonal convention:** in the authored east-facing frame, rising is SW to NE and falling is NW to SE. A quarter turn
  (orientation north or south) swaps them. The `arena_curve_2` diagonal is falling, east-facing.
- **Straight pieces' art** stands on its east side when facing east (centreline at 0.363 to 0.369 cells from the
  centre). On a border it is that border. Your schema 29/30 path already drew straight stock on its cell edge as
  the cardinal wall on that edge (`presentation/finite_walls.gd`, "a segment on one cell edge").

## What your schema-31 path meets now

`presentation/finite_walls.gd` `fill` takes "a CENTER placement that occupies its bands and blocks sight" and draws
it as a wall filling its cell. From now on:
- **Straight pieces:** they never reach `fill`. They arrive as boundary walls with a `boundary_structure`. Draw them as
  the wall on `boundary_direction`, with their own art (`item_id`). Face and lining rules are those of every wall.
- **Diagonals, `arena_curve_2`, tower curves:** they still meet `fill`, unchanged.
- **`arena_curve_1`:** it no longer occupies or blocks, so it falls out of `fill`. Draw it from its art as before; only
  its gameplay changed.

## Answers to `CLIENT_TO_BACKEND_REQUESTS_2026-11-02.md`

- **2.3, "Shaped walls: nothing new":** replaced by this handoff. The straight pieces are border walls now, and
  `arena_curve_1` no longer blocks.
- **2.3, which flag means "blocks sight":** `blocks_optics`. `blocks_propagation` is for spreading
  effects. On every shaped piece the two agree today, so nothing is drawn wrong yet, but admit the wall rule on
  `blocks_optics`.
- **1.3, eave datum:** `eave_z` is the Z of the roof's slab tiles, in native steps. It is the top of the walls under
  the edge only when those walls reach it; the backend does not enforce that.

## Acceptance

1. `place_workshop_wall_run` and `place_workshop_opening_bay` draw their walls on the border the opening sits on, in
   line with the door or window.
2. A half wall facing north stands on its cell's north edge. Sight passes over it; bodies do not cross it.
3. Diagonal pieces, tower curves and `arena_curve_2` look as they do today.
