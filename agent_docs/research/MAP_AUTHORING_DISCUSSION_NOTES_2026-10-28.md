# Map authoring discussion and XYZ pivot

28 October 2026. Human decisions and exploratory alternatives following the map-authoring study. This records the discussion; it does not authorize a particular spatial algorithm or claim an implementation.

**Latest explicit correction:** the old XYZ plan is only evidence of what failed and what not to do. The human explicitly forbids reusing it as a design or implementation strategy. Continue from the first principles already discussed below; do not restart requirements discovery or substitute another abstraction. No engine code has been changed.

## Durable map-authoring direction

- Begin with **micro tools**: positioning, brushes, adjacency, snapping and autotiling. Room creation is a later meso layer; dungeon layout/connection is a macro layer. The study's original room-first order was superseded.
- First content: **walls × doors × windows**. Cliffs and stairs that reach higher terrain follow. Furnishing and room/dungeon generation must reuse these foundations.
- Compatibility includes relative position/direction, placed orientation, source asset's authored direction, joining/attachment side and height. A generic north/east flag does not establish an asset's visual front. Preserve source-specific pivots/faces and physical placement.
- Start reasoning from a ground support region at `z=0`, initially use `z>=0`; underground construction can follow. Do not remove the engine's existing negative-height support.
- Tall open-interior buildings, vertical wall stacking, high windows and actual supported upper surfaces matter. Walls do not automatically create a whole floor across their enclosed polygon.
- The human proposed a deliberately simple construction-support rule: a wall provides one top edge, a corner two; a floor panel needs at least one supported edge, then can support adjacent edges at the same height. This was a proposed authoring rule, not structural engineering. It is independent of whether gameplay addresses are XY or XYZ.
- A suggested validation interpretation was that support ultimately reaches grounded construction, so a disconnected loop cannot prove its own support. It would permit broad connected floors without a load/span limit. This interpretation was discussed, not implemented or separately approved as a complete solver.

## Single-playable-height alternative explored, then set aside

We explored retaining at most one playable Tile per XY while allowing walls at several vertical bands. A raised floor would exclude playable space beneath its footprint; adjacent ground could stay usable. Tall halls could keep a ground floor and high walls without intermediate floors.

The human then identified that multiple construction floors were still needed to support upper structures. The assistant proposed authoring several construction panels at different heights but selecting one gameplay Tile per XY. These panels would have separate authored identities; they would not be multiple runtime Tiles sharing a UUID. This added a distinction between structural surfaces and playable surfaces.

**The human explicitly redirected the task to recovering XYZ to avoid that workaround.** Do not implement the selected-playable-Tile/panel model as the accepted direction. Keep this record to explain the pivot. The one-height restriction and closed-under-upper-floor compromise are no longer requirements of the XYZ investigation.

## Current XYZ investigation

The human initially asked to recover `agent_docs/XYZ_ADDITION_PLAN_2026-10-15.md`, then explicitly clarified that it is **negative historical evidence only**, because the previous work became too slow. The assistant's initial interpretation of it as the starting design was rejected. Do not reuse the old plan, its implementation order, abstractions or algorithm prescriptions. Keep existing algorithm behavior and speed as the central constraints. Zero performance impact is a target requiring evidence, not something this discussion has demonstrated.

The human suggested that an observer above might treat visible lower surfaces as part of one projected 2D plane, while an observer below ignores planes above. This is a **candidate simplification to demonstrate**, not a settled visibility or light rule. Decide separately whether “ignore” means hiding roofs for rendering or excluding upper receivers from physical perception. Open shafts, glass, balconies, bridges and beams over openings distinguish those meanings.

Before committing to the spatial design or engine migration, the human requested simple interactive visualizations of structures and candidate rules for **vision, light and AoE propagation**. The visualization must make its assumptions visible and distinguish ray access, ground-attached effects and connected spread. No per-target demonstration algorithm is evidence that a production algorithm meets the performance requirement. No automatic choice of Euclidean spell ranges, body-height sampling, multi-floor FOV solves or movement-based blast propagation is authorized.

Create a separate managed worktree on the human-requested **`feature/xyz3d`** branch. Keep `feature/astra-maps` as the map discussion checkpoint. The first work on XYZ is the visual comparison of the discussed principles; engine, SDK and client migration are not started by this note. The managed worktree is `/home/tommaso/.codex/worktrees/xyz3d/dnd_engine`, based on documentation checkpoint `20631b0472` (runtime code remains `38c4b0e63f`).

## Code observations already checked

- `GridMap._tiles` currently stores one Tile per XY. `Tile.height` is in five-foot steps.
- Wall placement has an independent base/top interval and can already occupy non-overlapping bands on the same edge. The Tile reference is not proof of load-bearing support.
- Existing `supported_by_uuid` validation is for same-base inserts/mounts, not vertical stack support.
- `place_window` currently derives assembly height from the owner Tile and requires another support across the opening. High facade windows need deliberate handling; fake floor Tiles are not the solution.
- Ordinary boundary optical/propagation checks ignore vertical intervals. An upper wall above an open door can block the lower opening in those channels. The separate upper-volume sight helper does not fix ordinary actor FOV.
- The single-height workaround would not fix these optical/window issues by itself. XYZ also needs explicit slab and boundary crossing semantics.

## Related documents

- [Map authoring study](MAP_AUTHORING_AND_PROCEDURAL_GENERATION_STUDY_2026-10-28.md): code inventory, placement rules, algorithms and product research.
- [Old XYZ plan](../XYZ_ADDITION_PLAN_2026-10-15.md): failure-history reference only. Explicitly rejected as the design to follow; old measurements are not a current baseline.
- [Earlier multi-floor study](../MULTI_FLOOR_ENGINE_STUDY_AND_PLAN_2026-10-13.md) and [earlier implementation proposal](../MULTI_FLOOR_IMPLEMENTATION_PLAN_2026-10-13.md): historical inventories/cases only where superseded.
