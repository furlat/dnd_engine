# Diagonal edges: shaped walls in the edge paradigm, plus the client's wall and roof needs (2 November)

## The human's words (the only rules)

- "people should not be able to move in the tile at all since it is blocked in half — half tile is not enough for a
  unit to walk in" (diagonal walls).
- "what you had to do is keeping our rendering paradigma and include the possibility of diagonally positioned
  blocker like windowalls already do".
- "curves can be approximated by diagonal for sight if you want".
- No slowdown: the exact finite solid was rejected for its cost.

**Not rules, and not to be invented.** Everything beyond these words is a design choice. Each such choice is listed
below as mine.

## What changes

1. **Diagonal blocker (engine).**
   - A wall piece can stand along a cell's diagonal: rising (SW–NE) or falling (NW–SE). It blocks only the channels
     its item blocks, the way a window's frame and glass do.
   - The line kernel blocks a line that crosses the diagonal in a cell strictly between its ends, in the band the
     line enters that cell. Rising separates the W/N sides from S/E; falling separates N/E from S/W. Entering or
     leaving through one of the diagonal's end corners touches it.
   - It is a per-step flag read only where the line store holds a diagonal: no cost on maps without them.
   - `lines_clear` and `_walk_line` apply the same rule.
2. **Movement.** The tile under a diagonal is not standable in the wall's bands (the human's rule).
3. **Shaped wall content.**
   - Straight, half and broken pieces become ordinary edge (boundary) walls with their band heights.
   - The four diagonals become diagonal blockers.
   - Each curve cell becomes the diagonal its arc runs closest to (my choice of which diagonal, from the authored
     arc).
   - Nothing stays a cell-filling centre block.
4. **Client needs** (`NDClientGodot/agent_docs/WALL_ROOF_GEOMETRY_NEEDS_2026-11-02.md`):
   - every face's authored look on received walls;
   - window and door joinery facts;
   - `TileSurface.roof.covering`.
   - One schema bump with these, and one handoff.

## Checks

- Tests per piece type: sight across and along a diagonal, standability, the edge walls.
- Line-kernel benchmarks before and after: maps without diagonals unchanged; showdown, gallery and XYZ lanes,
  interleaved, quoting medians and slower-pair counts.
- Full suite before anything reaches the main folder.

## Reviewers (AGENTS.md)

- **Anti-slop:**
  - no rule beyond the human's words;
  - no second line path;
  - no geometry solver;
  - one handoff.
- **Anti-OOP:** placement facts and arrays, plain functions; no new classes beyond data fields.
- **Plan tracker:** checks each commit against this plan.
