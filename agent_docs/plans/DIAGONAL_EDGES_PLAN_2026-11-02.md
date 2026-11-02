# Shaped walls: border walls and diagonal walls (2 November)

In the dnd engine folder, branch `features/astra-terrain` (the human: "do it in the dnd engine folder").

## The human's words (the only rules)

- "the only thing of difference we have is half walls and 2 third walls with different height"
- "pieces on diamond diagonals instead of borders need to interact with geometry differently and lead to blocking
  movement on the cell"
- "curves can be approximated by diagonal for sight if you want"
- "if they fit a L on the borders that is also okay"; the per-piece fits below, measured, approved ("yes let's go").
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
| 2 `arena_curve_2[_broken]` | center piece on the falling diagonal | as the diagonals | unchanged |
| 4 `tower_curve_{1,2}[_broken]` (0.75 cells thick, 65% / 76% of the cell) | center piece over the whole cell | blocks its cell in its band; closed to movement | unchanged |
| 2 `arena_curve_1[_broken]` (a corner clip, 6% of the cell) | center piece | blocks nothing (targetable, breakable) | unchanged |

Fits measured on Astra's geometry (centreline and thickness clipped to the cell) against nothing, each border, each
L corner, each diagonal and the whole cell, on the 1,004 lines between cell centres through the cell: the chosen fit
has the fewest wrong lines for every piece, and straights and diagonals never block a line the wall does not touch.

- No schema change for walls: no new fields, only the straight pieces' placement kind and edge.
- **Which border a straight piece stands on**: measured on Astra's geometry (the table's fit): the orientation's
  border.

## Steps

1. **Kernel**, done as WIP in 7560880b8, untested.
   - The diagonal blocker in `layered_sight` (`DIAGONAL_CROSSINGS`, the store's `diags`), the transit bits and
     `_walk_line`.
   - Test: sight across and along a diagonal, a line through one triangle, and the vector and one-line readers
     agreeing.
2. **Diagonals and curves.**
   - `WorldPlacementSpec.cell_diagonal` on the 4 diagonals and `arena_curve_2`; the other curves per the table.
   - Their cell stays closed to movement (`occupies_bands`, `blocks_movement`), except `arena_curve_1`.
   - Tests per piece.
3. **Straight pieces.**
   - Boundary placement with their band span.
   - `place_shaped_wall`, the wall runs and the opening bay place them on a border.
   - Tests: blocking in their bands, sight over a half wall.
4. **Cost.** Line-kernel benchmarks, base against new, interleaved: lanes without diagonals unchanged; showdown and
   XYZ maps. Medians and slower-pair counts.
5. **Full suite, then one short client handoff** with the exact data per piece type. Then the human decides about the
   dnd engine folder.

6. **Roofs: the data for the client's composition** (`NDClientGodot/agent_docs/CLIENT_TO_BACKEND_REQUESTS_2026-11-02.md`
   1.1, 1.2; the human: "notes about roofs from client that we might want to roll into this work").
   - `RoofDefinition` gains `covering` (thatch, clay, slate, plank, shingle) and `gable_finish` (timber, lining), both
     optional, and `features` (chimney or dormer, `{kind, cell, side}`), a feature's cell a covered footprint cell.
   - `place_roof` takes them. No coverings authored on maps (absent: the client falls back to the material).
   - Schema 32 with the Python and TypeScript SDKs, field ledger, a fold vector; a test; a client handoff.
7. **Every face's authored look** for each wall a seat receives (requests 2.1; the human: "those are needed", and on
   reversing the README's "must not reveal an unseen room's finish": "yeah please this privacy created so many
   problems to the renderer"). Camouflage still shows only its disguise. Ships with step 6 as schema 32.
8. **Window and door joinery** (requests 2.2). The human: "what I want the backend to know is which door variant it
   is; the client will infer from the neighbouring walls' variants how to draw it". Already published (`item_id`,
   `visual_variant_id`, door mechanism and swing, placement band; neighbouring walls' looks since step 7); no change.
   - Steps 7 and 8 change what a seat is sent: the code is mapped first, then one proposal to the human, then code.

9. **Roofs authored for the client's roof planner** (`NDClientGodot/agent_docs/CLIENT_TO_BACKEND_ROOF_CONSTRUCTION_2026-11-02.md`,
   forwarded by the human: "we have a big update and an algo for irregular shapes").
   - Saltstep lands on this branch (merge of `opus/vertical-map`, only `dnd/maps/opus` files).
   - One roof path: `roof_slabs` builds every roof's slabs (one layout on each, pitched slabs not walkable);
     `place_roof` writes them live, the map kit's `Site.roof` cold (no events). The kit's late import is gone.
   - The client's footprint rules on the layout: cells connect along edges; a gable covers a rectangle (an L or T
     is a hip).
   - Saltstep's three roofs carry their coverings (house B clay, temple and belfry slate); the house lab gets the
     client's seven roofs and one L and one T hip building (sub-agent).

## Not in this plan

- **Roof composition** (planner, kit pieces): the art factory and the client.
- **The client's movement questions** (requests 3.x).

## Reviewers (AGENTS.md)

- **Anti-slop:**
  - no rule beyond the human's words above;
  - no second line path;
  - no geometry solver;
  - no new wire fields;
  - straight-piece borders from data, not guessed.
- **Anti-OOP:** data fields and plain functions only.
- **Plan tracker:** checks each commit against this plan.
