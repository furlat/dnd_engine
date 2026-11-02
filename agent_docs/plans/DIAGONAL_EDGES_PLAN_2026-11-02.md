# Shaped walls: border walls and diagonal walls (2 November)

Branch `feature/opus-monty-vs-ai` (worktree `/home/tommaso/opus-worktrees/dnd_engine-monty-vs-ai`). Nothing reaches the
dnd engine folder without the human's yes.

## The human's words (the only rules)

- "the only thing of difference we have is half walls and 2 third walls with different height"
- "pieces on diamond diagonals instead of borders need to interact with geometry differently and lead to blocking
  movement on the cell"
- "curves can be approximated by diagonal for sight if you want"
- "keeping our rendering paradigm and include the possibility of diagonally positioned blocker like windowalls
  already do"
- The exact finite solid was rejected for its slowdown. No slowdown.
- The current state, all 26 pieces as cell-filling blocks with no shape data: "pychotich". It goes away.
- Roofs: the art factory is working on roof data. **Not in this plan.**

## Target, per piece

| Pieces | Placement | Blocking | On the wire |
|---|---|---|---|
| 14 straight: `{dressed_stone,redwood}_{intact_control,broken_a,broken_b,broken_c,half,half_broken,full_to_half}` | **border** (boundary) wall, like every wall | ordinary wall in its bands; half walls 1 band, the others their own span | `kind: boundary`, `boundary_direction`, band span (instead of center) |
| 4 diagonal: `…_diagonal_{rising,falling}` | center piece on the cell's diagonal | lines crossing the diagonal are blocked; a line through one triangle passes; the cell is closed to movement | unchanged (center, `orientation`, band span) |
| 8 curves: `{tower,arena}_curve_{1,2}[_broken]` | as the diagonals, on the diagonal the arc runs closest to | as the diagonals | unchanged |

- No schema change for walls: no new fields, only the straight pieces' placement kind and edge.
- **Which border a straight piece stands on** comes from its art's registration (Factory data, read only). If the data
  does not say, I ask the human; I do not guess.

## Steps

1. **Kernel**, done as WIP in 7560880b8, untested.
   - The diagonal blocker in `layered_sight` (`DIAGONAL_CROSSINGS`, the store's `diags`), the transit bits and
     `_walk_line`.
   - Test: sight across and along a diagonal, a line through one triangle, and the vector and one-line readers
     agreeing.
2. **Diagonals and curves.**
   - `WorldPlacementSpec.cell_diagonal` on the 4 diagonals and the 8 curves (each curve's diagonal from its arc).
   - Their cell stays closed to movement (`occupies_bands`, `blocks_movement`).
   - Tests per piece.
3. **Straight pieces.**
   - Boundary placement with their band span.
   - `place_shaped_wall`, the wall runs and the opening bay place them on a border.
   - Tests: blocking in their bands, sight over a half wall.
4. **Cost.** Line-kernel benchmarks, base against new, interleaved: lanes without diagonals unchanged; showdown and
   XYZ maps. Medians and slower-pair counts.
5. **Full suite, then one short client handoff** with the exact data per piece type. Then the human decides about the
   dnd engine folder.

## Not in this plan

- **Roofs:** the art factory.
- **The client's other requests** (every face's look, window and door joinery): separate, after this.

## Reviewers (AGENTS.md)

- **Anti-slop:**
  - no rule beyond the human's words above;
  - no second line path;
  - no geometry solver;
  - no new wire fields;
  - straight-piece borders from data, not guessed.
- **Anti-OOP:** data fields and plain functions only.
- **Plan tracker:** checks each commit against this plan.
