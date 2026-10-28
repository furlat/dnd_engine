# Map authoring, room composition and procedural generation

28 October 2026. Research against backend **`38c4b0e63f`**, the completed Triskelion content sprint. Branch: **`feature/astra-maps`**, created from that commit at the human's request. The adjacent Godot checkout was inspected read-only; it is a moving consumer checkout, not a versioned dependency of this report. External sources were consulted on 28 October.

**This is a study and proposed direction, not an implemented editor or authorization to implement every idea below.** No gameplay, server, SDK, client or artwork changes accompany it. Suggested API names, records, algorithms and acceptance examples are explicitly proposals. Existing capabilities are identified separately and tied to code.

**Latest direction, 28 October:** the human paused the single-playable-height workaround and requested XYZ exploration, beginning with interactive structure/vision/light/AoE comparisons before choosing an implementation. They then explicitly clarified: **do not reuse the old XYZ plan; it is failure evidence only. Continue from the principles already discussed.** [Discussion notes](MAP_AUTHORING_DISCUSSION_NOTES_2026-10-28.md) preserve the micro/meso/macro scope, one-edge support proposal, explored construction-panel alternative and this pivot. [Visual exploration notes](XYZ_VISUAL_EXPLORATION_NOTES_2026-10-28.md) record the examples and their illustrative assumptions. Section 1.1 records the earlier narrowed scope; its one-height compromise is now historical, not the XYZ requirement.

## 1. Recommendation

**Human refinement, 28 October: start smaller, with ground support and placement rules for walls, doors and windows.** Account for relative direction, placed orientation and the source asset's authored direction. Include elevated support and wall stacking while retaining one playable support per XY. Cliffs and stairs follow; room furnishing and dungeon generation are later consumers. Section 1.1 records this scope and supersedes the original room-first recommendation and the ordering in section 14.

A later room tool can offer: draw a floor region, select library/storehouse/bedroom, choose openings, pin anything already placed, and ask for a valid arrangement. Save the resulting authored choices and launch them through the normal game pipeline. It is not the first delivery.

We already own most of the mechanical building blocks: semantic floors and finishes, boundary walls and doors, native prop footprints, attached fixtures, stateful assemblies, elevation, explicit traversal, world edits and publication. The missing layer is reusable composition over these pieces, a durable map input document, and a server interface for editing and materializing it.

Use different methods at different scales:

| Scale | Useful first method | Why |
| --- | --- | --- |
| Dungeon purpose and routes | A small explicit graph of rooms and intended connections | Makes entrances, loops, destinations and later locks understandable. |
| Room outlines | Rectangles and cell masks, with a few authored templates | Immediately compatible with our Tile supports and boundary walls. |
| Connections | Matching openings plus grid corridor routing | Preserves opening width, support height and physical ownership. |
| Furniture | Candidate placement, hard exclusions, weighted preferences and bounded backtracking | Reuses the content sprint; keeps doors, approaches and circulation clear. |
| Set pieces | Authored groups of existing recipes | Desk/chair, storage bay, cabinet passage and cresset remain meaningful assemblies. |
| Finishes and repeated detail | Autotiling; optionally small WFC or pattern-rewrite passes | Local adjacency is valuable here and does not need to decide the entire dungeon. |
| Final validity | Native admission, movement, interactions, perception and publication | A plausible picture does not prove the space works in this game. |

Do not make WFC, full XYZ, an art generator, a generic node editor or an entirely new content registry prerequisites. None is necessary for a useful room generator.

```mermaid
flowchart LR
    A[Draw or generate room intent] --> B[Room cells and openings]
    B --> C[Connect rooms and reserve routes]
    C --> D[Place furniture and assemblies]
    D --> E[Choose finishes and dressing]
    E --> F[Resolved authoring document]
    F --> G[Native build and validation]
    G --> H[Author preview]
    F --> I[Save editable map]
    G --> J[Existing encounter assembly and player publication]
```

The arrows are composition dependencies. This does not propose a runtime graph engine or new classes for every box.

### 1.1 Human-directed starting scope: supports and structural placement

The human separated micro tools (brushes, placement, adjacency, autotiling), meso tools (rooms) and macro tools (dungeon layouts and connections). The first content set is **walls × doors × windows**. Cliffs and the stairs that reach their upper surfaces come afterward. No room or dungeon generator is needed to make the first tools useful. This is a scope clarification and design record, not an implementation or a claim that the checks below already exist.

**Ground and playable surfaces.** The draft records the area with ground support at `z=0`. Initial authoring uses `z>=0`; this is an editor constraint, not a new engine-wide ban on negative heights. Existing native height units are five-foot steps. Keep foundation coverage distinct from the selected playable surface:

- A coordinate can have no support, or one selected support elevation `h(x,y)>=0`.
- A selected support at zero supplies ordinary ground-floor play.
- A selected support above zero supplies the upper surface only. Its lower region is closed/non-playable, as requested; no lower playable Tile is instantiated at that XY.
- The ground footprint may remain in the draft as foundation information after selecting an elevated surface. It is not a hidden second runtime Tile.
- A tall room may keep its interior supports at zero while its walls rise through several height bands. Wall height does not create an intermediate floor.

For example, a hall can have a ground-level aisle beside a raised platform. The platform's XY cells have upper supports; the aisle's XY cells retain ground supports. There is no accessible room beneath the platform. A future stair connects distinct lower and upper landing coordinates. Closing the lower platform region also needs consistent boundary construction: absence of a lower Tile alone is not a declaration of solid masonry or correct sight blocking.

**Physical support is an authored relationship.** An elevated surface needs an explicit supported footprint and intended construction beneath/around it. A closed raised construction is a useful first case. A wall loop must not silently generate a floor across every enclosed cell. Likewise, `covered_supports` currently associates an object with existing Tiles; it does not prove a load-bearing structure. The exact permitted floor-span constructions remain a design choice. No load calculation, collapse simulation, arbitrary cantilever solver or second runtime support graph is requested.

**Adjacency compares oriented pieces.** Record relative offset, owner side, placed rotation, source-facing convention, vertical interval and relevant joining/receiving faces. A wall run, corner, doorway and window section must fit in plan and elevation. Asset-local footprint and joining sides rotate together. Use admitted rotations and source variants; do not assume a cardinal field always names an asset's visual front, infer mounting from pixels, or substitute camera orientation for world orientation. Current cresset/rack source normals already differ and require different rotation mappings (`mounted_props.py:47`). An adjacency table can expose these relations without copying the physical profiles into another catalog.

**Wall stacking.** A structural section has an existing edge/span and a half-open height interval `[base, top)`. A proposed stack check requires matching footprint/edge continuation, compatible orientation/faces and an intended receiver at its base. Contiguous sections such as `[0,2)` and `[2,4)` can form a taller wall without a second floor. Gaps and overlaps must be intentional parts of an opening recipe, not an accidental floating section. Above a door/window, upper masonry rests on the intended fixed construction; the movable leaf is not its structural receiver. Compatibility can be represented by small plain records and local checks over existing recipes.

Current native admission already accepts non-overlapping wall bands, but it does not validate stack support. Ordinary wall sections are two steps high (`dnd/items/environment.py:116`). Do not repurpose `supported_by_uuid` for vertical stacks: the existing attachment path requires parent and child to share a base height (`dnd/core/gridmap.py:3500`). Destruction of a lower section does not imply that a new collapse mechanic has been approved.

**Openings must work at their actual height.** A high window in a tall hall must not require inventing an upper walkable floor. A door intended for passage needs usable receiving surfaces; an upper facade window may have no traversable landing. Preserve the selected recipe's glass, grille, sash, sill and state behavior rather than equating every opening with a passage.

Two concrete code gaps belong to this structural work:

1. `place_window` currently has no independent base-height argument, requires supports on both sides, and uses assembly placement at the owner Tile's elevation (`dnd/content/items/window_builders.py:79`; `dnd/core/gridmap.py:3953`). Elevated facade openings need an explicit placement path that separates the structure from any usable passage. Do not satisfy that builder with fake floor Tiles.
2. Walking considers boundary height intervals, but ordinary optical and propagation edge blocking does not (`dnd/core/world_edges.py:78`). A solid upper section above an open door can still block the lower opening in those channels. The bounded stacked-opening case needs correction/qualification during this work. The upper-volume sight helper explicitly leaves ordinary actor FOV unchanged (`dnd/core/gridmap.py:4975`). This is a specific engine gap, not a reason to demand full multi-floor addressing first.

The initial useful result is a small ground patch with oriented wall runs/corners, correctly fitted doors/windows, and explicit support/stacking diagnostics. Raised closed patches and tall open interiors must obey the single-support rule. Then add cliffs and stair connections over the same support facts. Saveable unfinished drafts remain allowed; diagnostics govern successful build/play, not whether work can be saved.

The anti-slop and anti-OOP reviewers checked this refinement against code. Their corrections above distinguish Tile ownership from structural support, retain negative-height capability outside this editor scope, avoid fake upper floors and attachment misuse, and include the actual elevated-opening gaps. No gameplay code or tests changed in this clarification.

## 2. What exists today

### 2.1 Source map

These are current code owners, not claims copied from archived plans.

| Area | Current owner | What it supplies |
| --- | --- | --- |
| Support cells | [Tile](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_tiles.py:58) | Integer XY address, semantic surface, four movement-mode costs, support elevation, stairs/ramp axis, base lighting, object bands and condition membership. |
| World storage and queries | [GridMap](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/gridmap.py:388) | Tile storage, occupancy, object placement, connectors, spatial conditions, movement, optics, propagation and lighting. |
| Placement input and output | [world_placement.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/types/world_placement.py:26) | CENTER/BOUNDARY placement, local footprints, orientation, occupied bands, support identities and committed geometry. |
| Edge facts | [world_edges.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/world_edges.py:38) | Canonical adjacent-edge identity, directed queries, contributions from both sides and progressive elevation rules. |
| Traversal | [traversal_connectors.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/traversal_connectors.py:82) | Explicit endpoints, cost, directionality, enabled state, presentation key and bounded aperture/stair policies. |
| Live authoring operations | [world_authoring.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/world_authoring.py:172) | Event-backed place/move/orient/remove item, set/remove Tile, elevation/light edits and connector operations. |
| Surface values | [materials.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/types/materials.py:23) | Physical base material, ordered layers, passive finishes and finite decorations with rotation/offset. |
| Surface recipes | [surfaces.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/surfaces.py:21) | Selected finishes, coverings, receiver-clipped dressing and source-specific receiver requirements. |
| Furniture physics | [WorldPropProfile](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/world_prop_builders.py:30) | Footprint, height, material, blocking, HP, variants and destruction behaviour. |
| Furniture construction | [build_world_prop](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/world_prop_builders.py:1236) | Materializes profiles as native items and placement specs. Related functions build searchable/display props. |
| Openings | [door profiles](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/door_profiles.py:13), [window builders](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/window_builders.py:1), [paired doors](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/paired_doors.py:1) | Physical channels, states, opening families, frames, finite spans and assembly admission. |
| Wall attachments | [mounted_props.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/mounted_props.py:17) | Actual wall parent and receiving floor, including source-specific mounting conventions. |
| Stateful arrangements | [cabinet builders](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/cabinet_builders.py:33), [cresset builders](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/cresset_builders.py:22), [floorboard cache](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/floorboard_cache.py:17) | Existing recipes for linked owners, actuators, contents and lifecycle. |
| Terrain/architecture | [triskelion_terrain.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/triskelion_terrain.py:13), [static_architecture.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/static_architecture.py:74) | Rivers, trenches, platforms, openings, beams, spiral/timber stairs, skylight and waterfall. |
| Authored maps | [battlefield_catalog.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/scenarios/battlefield_catalog.py:1375) | **22 registered builders** at the inspected commit. These are Python layouts, not a room-generation library. |
| Concrete room examples | [Lantern Crypt/Gallery](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/scenarios/battlefield_catalog.py:714), [terraced keep](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/maps/terraced_keep.py:17) | Cell-set rooms, exposed-edge shells, partitions, openings, hand-authored furniture rows and elevation. |
| Battlefield description | [battlefields.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/content/battlefields.py:122) | Catalog identity, dimensions, capabilities and a compact preview. Its preview vocabulary is much smaller than the current world model. |
| Encounter launch | [EncounterRecipe](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/content/encounters.py:909), [assembler](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/scenarios/encounter_assembler.py:415) | Roster/deployment and a `battlefield_id`; the assembler resolves the fixed battlefield catalog. |
| Existing preflight | [encounter_compatibility.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/scenarios/encounter_compatibility.py:212) | Spawn admission and a limited cross-faction connectivity check, including an interactable-door fallback. |
| Author view exporter | [export_world_authoring.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/devtools/export_world_authoring.py:1) | Full-map projection using player world values for Studio input; a useful adapter, with limitations below. |
| Public HTTP | [server/app.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/server/app.py:173) | Player bootstrap, status, attachment, initialization, ACK, choices, preview, commands, receipts, content and events. No current map editing routes. |
| Private launch | [ServerConfig](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/server/config.py:25), [worker Start](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/server/worker_protocol.py:11) | Existing encounter/recipe inputs and seat setup. No arbitrary map document input. |

The `dnd/scenarios/README.md` count of nine battlefields is stale: the current `_BUILDERS` dictionary contains 22. `server/README.md` also contains an older schema number; current protocol exports, not that prose, define schema 24. This report does not silently update unrelated historical documentation.

### 2.2 The old map editor is historical evidence

The archived [map-editor chapter plan](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/agent_docs/to_archive/engine_book/chapter_19_map_editor_scenario_authoring_plan.md) describes catalogs, Tile patches, saved maps, visibility/walkability layers and HTTP operations. Its named `server/mapeditor_support.py`, `server/api_models.py` and `server/event_server.py` are not files in the current server.

Those names are useful reminders of product functions we once considered, **not APIs to call or restore wholesale**. The current source provides native world operations and a player server. A current map-document/save-load/authoring-HTTP path still needs to be designed.

`dnd/scenarios/authored_catalog.json` contains rosters, deployments and encounters. It does not contain the full geometry of the registered battlefields. Likewise, `BattlefieldPreview` has a limited set of terrain/object categories; it cannot represent every current footprint, surface layer, wall face, assembly, nested container or connector.

### 2.3 How a battlefield becomes a game

The current cold build is valuable and should be preserved:

1. Resolve a known battlefield definition and Python builder.
2. Require an empty GridMap, EventQueue and registered-Tile set.
3. Suppress ordinary construction events while building the actor-free world.
4. Snapshot and validate the cold world.
5. Publish one `WorldInitializedEvent`.
6. Materialize reserved traps, ignite authored wall torches, and settle deferred prop behaviours.
7. Perform encounter compatibility checks and create/deploy actors through the existing encounter assembler.

See [build_battlefield](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/scenarios/battlefield_catalog.py:1409) and its subsequent settlement functions. A document-backed battlefield should join this chronology. It should not create a second encounter startup sequence.

There is one specific extension point to design: `EncounterRecipe` currently selects a catalog `battlefield_id`. Merely adding an HTTP map endpoint does not make generated geometry launchable. The normal assembler must receive or resolve an accepted document-backed battlefield through a finite, explicit input path.

## 3. Our map is more than a tile bitmap

### 3.1 Coordinates and support

The current world address is `(x, y)`. North is `(0,+1)`, east is `(+1,0)`. A Tile has one support elevation in **five-foot steps**. Object base/top heights use the same step convention; some specific interaction points use feet, such as Window99's seven-foot contact offset.

`GridMap._tiles` stores **one Tile per XY**. Object bands at multiple heights do not create additional walkable floors. A supported elevated platform is possible; simultaneous playable ground and deck at the same XY is not represented by two Tiles today.

The engine can have sparse floor cells and holes. A missing Tile is not a floor that happens to look dark. Do not fill an enclosing rectangle with walkable floor unless those cells are intended supports. Conversely, an outside wall does not require a ring of invented impassable floor Tiles: the Crypt already places walls on the exposed edges of actual floor cells.

There is also a practical mismatch to resolve for arbitrary documents: native map storage is not intrinsically limited to positive coordinates, but static encounter spawn preflight currently checks `0 <= x < width` and `0 <= y < height`. A first document format can normalize its compiled bounds to a nonnegative origin; supporting arbitrary origins through launch requires a deliberate preflight change.

### 3.2 Five different meanings of adjacency

| Relation | Question it answers | What must not be inferred from it |
| --- | --- | --- |
| Cell adjacency | Are two support coordinates neighbours? | That walking or sight can cross their edge. |
| Physical edge relationship | Which objects block movement, optics, propagation or contact across this boundary? | That every channel shares the same answer. |
| Room graph connection | Should room A lead to room B, and through what kind of opening? | That an embedded corridor and usable door already exist. |
| Prop relationship | Is this chair in front of this desk, or this cresset mounted on that wall? | That pixel overlap establishes support or ownership. |
| Visual adjacency | Which carpet edge, wall corner or finish transition should be drawn? | That it can change collision, disclose an unseen room or create a passage. |

A future helper API should make these relations explicit. A single `neighbors` dictionary reused for all five would obscure important rules.

### 3.3 Boundary walls and doors

`AdjacentEdgeKey` gives an undirected canonical identity for two cardinally adjacent cells. Queries remain directed and inspect both incident sides. Those sides are independent placement volumes: the native system can represent contributions on both. A generator should deliberately choose whether one or both are intended, rather than accidentally constructing duplicate walls when two room shells meet.

The wall's owner side also affects the authored masonry's visual position. The Crypt builder already calls this out. Choosing the lexicographically smaller cell as the *only* ownership rule would deduplicate edges, but can select the wrong source-facing convention. Keep the canonical edge key for identity and a separate explicit owner cell/direction for placement.

Schema 24 supports a single boundary object over several contiguous edges. Door92 has four; it is one state and HP owner. Door91 is a different recipe: linked ordinary leaves plus independent fixed masonry. A generic opening helper must select the appropriate existing recipe, not assume every wide opening is one scaled single door.

Window99 demonstrates why `transparent == traversable` is wrong: sight passes through the glass, and even after glass destruction its high sill/frame does not admit ordinary traversal. A window is not interchangeable with a room connector.

### 3.4 Movement, sight and propagation

Tile costs are movement-mode facts; walking cost 1 is normal, 2 difficult, 0 impassable. They are not inferred from `Material.WATER`, a carpet appearance or a source filename. Conditions can change costs independently of the permanent surface.

Native diagonal movement requires a valid route through an intermediate cardinal neighbour; current non-flying diagonals also require equal endpoint height. A generic eight-neighbour flood fill will therefore overstate access if it ignores walls and intermediate cells. Use our movement predicates for final checks. See [movement and diagonal rules](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/gridmap.py:2595).

Progressive one-step walking requires compatible stairs/ramp facts and matching slope axes at both endpoints. Authored ladders, ropes, lifts, finite stairs and passages use explicit traversal connectors with their own restrictions. A room graph edge may compile to an ordinary opening or one of those connectors; the terms should not be conflated.

Structural height intervals currently affect walking, but **optical and propagation blocking are still XY rules for these contributions**. A low wall cannot generally be assumed transparent to an observer on a high deck merely because its top is lower. This is the real reason some bridge arrangements remain deferred; it does not prevent ordinary room authoring, raised terrain, passive beams, ceilings or the finite stair recipes already implemented.

### 3.5 Footprint, occupancy and circulation are distinct

`WorldPlacementSpec` supplies the physical footprint, band occupancy and vertical extent. `blocks_movement` supplies gameplay blocking. Passive layers can share a support with furniture. `covered_supports` records real supporting Tiles; `removed_bands` permits bounded openings in authored volumes.

An automatic furniture tool needs one additional concept: **space that should remain available to use or pass the furniture**. This is an authoring constraint, not a second collision system. Examples: a floor cell from which a chest can be opened, a path between doors, the receiver for a dropped cresset torch, and a free landing beyond a stair.

No new carried-item representation is involved. A retrieved portable prop remains inventory content, as agreed in the content sprint.

## 4. Construction and editing constraints that matter

### 4.1 Draft data is not the live world

Construction of native owners can register objects and activate behaviour. Search and backtracking should therefore manipulate small plain records and masks, not repeatedly instantiate, delete and recreate real furniture in the running game.

The native world has global registries. `GridMap.clear()` does not mean complete object retirement; `remove_world_item()` removes placement without destroying the item. A failed cold builder also does not automatically unwind everything it constructed. The complete [engine reset](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/runtime_reset.py:18) resets engine registries but explicitly leaves server/session resources to their owners.

**Proposed boundary:** generate a candidate document without live owners, then validate/materialize it in an exclusively owned authoring worker/world. A failed generated proposal need not replace the draft; a failed native build must not replace the last good preview or reset a running game. Ordinary user edits can still be saved while incomplete. Reuse the existing process isolation pattern; do not add a thread that mutates another session's global map.

### 4.2 There are small admission units, not a whole-room transaction

GridMap already has candidate validation, prepared placement, commit-time rechecks and bounded assembly/section commits. These are good mechanisms for a door, frame, attached parts and connector. They are not an atomic transaction over arbitrary Tiles, inventories, fixtures, lights and conditions.

For an initial editor, atomicity can belong to replacing **draft data**. The server checks the edit payload and expected revision, then applies the whole source edit or none of it. A schema-valid draft may be incomplete, disconnected or currently impossible to build; saving it must remain possible. Reference and placement problems can be attached as diagnostics. Native materialization and playability validation happen separately with owned cleanup on failure. A general live-world undo/rollback engine is unnecessary for the first room tool.

Track the edited draft revision separately from the last successfully built preview revision. If revision 8 cannot build, keep its editable source and the revision 7 preview, clearly labelled as stale. Do not silently revert the draft or present the old preview as revision 8. Launch only an explicitly selected successfully validated revision.

### 4.3 Repainting an occupied support is not a trivial setter

`set_world_tile` can replace a Tile. [Tile detachment validation](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/gridmap.py:1270) refuses replacement while actors, objects, connectors, handlers or conditions reference that Tile. The floor-dressing helper explicitly instructs callers to apply the resulting surfaces before placing occupants/objects.

Therefore, the first draft compiler should finish support surfaces before dependent owners. Editing a furnished draft can rebuild its disposable preview world. If interactive preview later requires incremental repainting, add a supported in-place surface edit with correct publication rather than bypassing Tile identity checks. That is an optimization/feature decision to measure, not a prerequisite for room generation.

### 4.4 Published world state is not a durable map constructor

`Tile.to_world_tile_state()` records resolved movement/light and condition/residue after-values. Item projection records presentation and inventory values, not every construction recipe or dynamic attachment. Saving those packets and calling them a map definition would conflate initial design with running state.

Save a resolved authoring document with explicit content choices, placements, initial states, inventory recipes and local references. Compile fresh runtime UUIDs when launching. Reuse existing native value types where they are valid inputs; do not serialize Pydantic live graphs, registries or callbacks.

The existing authoring exporter forces all cells visible and effective light to 3, and passes an empty discovery set. It is useful for rendering a full map but is **not** a lighting oracle, a complete hidden-content inspector or a round-trip save format. An editor needs separate full-author inspection and actual observer/lighting validation.

## 5. A practical room model

The following are proposed authoring records, not new ECS entities.

| Record | Minimal useful information |
| --- | --- |
| Room | Local ID, floor cell mask or rectangular shape, support elevation, purpose, selected palette, openings and generation/pinning choices. |
| Opening | Local ID, boundary span, facing/owner side, intended adjacent region, recipe selection and required access. |
| Connection | Two opening IDs; ordinary adjacency, corridor or an existing traversal recipe. |
| Placement | Local ID, existing content/assembly recipe, anchor, orientation, parameters and local parent/reference IDs. |
| Furnishing request | Selected room, required/optional sets, counts/density preferences, circulation reservation and pinned placements. |
| Accepted map | Resolved supports, structural/assembly recipes, contents, initial states, selected surfaces, spawn markers and editor metadata. |

Room labels are useful for rerolling, grouping and inspecting a draft. Native movement still reads Tiles/edges/objects. Do not introduce a parallel room-authority graph into every movement query.

A selected palette is a finite collection of compatible authored choices, not a new physical material. Changing a floor finish must preserve physical intent. Where a chosen replacement really has different mechanics, the result should be revalidated and shown as a gameplay change.

Generation-specific preferences belong beside the few room recipes that use them: `against_wall`, `face_room`, `beside_desk`, desired frequency, preferred clearance. Physics already belongs to `WorldPropProfile`, opening definitions and assembly composers. Do not copy HP, blocking masks and footprints into a second procedural catalog.

## 6. Room shells and connectors: concrete algorithms

### 6.1 Extract a shell from cells

Let `R` be a finite set of floor coordinates and `N4` the four cardinal offsets. Its exposed shell is:

```text
shell(R) = {(p, d) | p in R and p + delta(d) not in R}
```

This is O(number of cells) with a hash set and reproduces the basic technique in the Crypt. Rectangular rooms, L-shaped rooms and holes all work. Keep selected openings as spans on this shell and replace those spans with appropriate door/window/open-arch recipes.

When rooms touch, first determine their intended relationship. Merge floors and derive the outer shell once; add explicit internal partitions where desired. Alternatively, reconcile per-room shell edges by canonical edge key. Two adjacent room masks do not inherently mean either an open plan or a partition: that is authored intent.

An outline with no matching native wall source can still be a valid cell mask with cardinal edges. Arbitrary diagonal walls or curved collision geometry are a separate extension; they are not required for irregular grid rooms.

### 6.2 Match openings before placing rooms

A room opening needs enough information to decide compatibility: width in edges, outward direction, support height, ordinary passage versus a particular traversal kind, and the selected content family. These are plain values, not a general socket framework.

For each permitted room rotation:

1. Rotate the room's floor mask, opening spans and anchored placements together.
2. Pair candidate openings with opposite normals and compatible widths/heights.
3. Compute the translation aligning their spans.
4. Reject overlap of intended floor/structural occupancy and conflicts with pinned areas.
5. Reserve the shared passage and both approach regions.
6. Instantiate one intended structural connection, not a door from each room independently.

For a four-edge Door92, reserving one cell because the anchor is one cell would be wrong. For Door91, the independent outer piers must also fit. For a cabinet passage, the route must include its interior and both relevant states. These constraints are recipe-specific and already partly enforced by native composers.

### 6.3 Corridors between non-touching rooms

Route between actual opening approach cells, rather than room centres. A centre-to-centre line can cut through a required prop or exit through the wrong wall.

Use A* over a **draft construction grid** with hard forbidden cells and soft costs for length, bends, digging, proximity to other corridors or crossing reserved zones. This routing grid is a design search space; it is not a replacement gameplay pathfinder. For a corridor of width `w`, test the whole swept footprint along the route, including bends. Searching a one-cell line and widening afterward can collide with rooms.

After carving, create the actual supports and boundary shell, reconcile intersections and validate through native movement. If routing fails, move a room or select a different opening within a finite retry budget. Do not silently cut through pinned geometry.

For a small room cluster, candidate opening pairs can be enumerated directly. Delaunay triangulation is optional when many scattered rooms need a sparse connection graph; it is not necessary to connect two rooms or a modest authored graph.

### 6.4 Connectivity and progression are separate checks

Current preflight accepts a traversable relationship for **any hostile pair**, with a fallback that treats closed open-state blockers as usable. It does not prove that all rooms, every spawn or every treasure approach is reachable; it does not solve lock/key dependencies.

For generation, define required destinations explicitly: entrance, exits, encounter staging areas, required interactables and chosen secondary routes. Check their connectivity after furniture is placed.

Later, a simple reusable-key puzzle can be checked by repeatedly finding reachable rooms under the currently available keys, collecting new reachable keys, and repeating until no new key appears. Consumption, one-way transitions, switches and resource budgets require a richer state `(position, inventory/state)` search. Destructible doors and spells can create intentional alternative solutions, so the promised guarantee must specify the assumed party and allowed actions. Do not call a graph-theoretic key ordering a proof of all D&D play.

## 7. Classical dungeon algorithms and their fit

These methods are alternatives for producing draft geometry, not proposals to add every generator now.

| Method | Mechanism | Strength | Main limitation here | Fit |
| --- | --- | --- | --- | --- |
| BSP subdivision | Split a region, place rooms in leaves, connect subtrees | Simple non-overlap and controllable scale | Rectangular partition character; loops need another pass | Good baseline for building floor plans. |
| Rooms and mazes | Scatter rooms, grow mazes in remaining space, join regions, prune dead ends | Dense connected exploration and tunable loops | Can make windy, grid-aligned corridors | Good dungeon baseline. |
| Room placement + graph + corridors | Place/separate rooms, choose graph edges, route corridors | Separates room shape from connectivity | Abstract edges may be impossible to route physically | Strong fit after room authoring works. |
| Template growth | Attach compatible authored rooms at openings | Reuses hand-authored gameplay and furnishings | Packing/loops can require backtracking | Strong fit for selected Triskelion room families. |
| Explicit graph embedding | Place room templates to satisfy a supplied graph | Controls purposeful structure and cycles | Geometric embedding can be expensive or impossible | Later, when story/layout constraints matter. |
| Cyclic mission generation | Start from alternate routes and apply progression patterns | Better route choice than a bare tree | Needs semantic obstacle and progression data | Later graph layer. |
| Cellular automata | Smooth random binary occupancy | Fast organic cave masks | Disconnected components and narrow passages | Optional natural rooms/caves. |
| Random walk / digger | Grow floor along a moving frontier | Connected growth is easy to understand | Weak room purpose/shape control | Small cave or corridor variant. |
| Noise fields | Sample correlated values and classify | Coherent dirt, dampness, vegetation and regional themes | No route or room guarantee | Dressing/environment fields. |
| WFC / constraint tiling | Propagate local compatibility and select states | Rich repeated structures from a small vocabulary | Global use and solvability need added constraints | Finishes, patterns, bounded local layouts. |
| Rewrite rules | Replace matched local or graph patterns | Expressive set pieces and staged refinement | General rule systems can become hard to debug | Learn the technique; use explicit functions first. |
| Scored placement / optimization | Place items under exclusions, improve preferences | Directly addresses furnishing | Search budget and preference tuning | Best immediate furnishing approach. |

### 7.1 BSP

Recursively split a rectangle while both children can still contain a room plus clearance. Place a room in each terminal region, then connect the children bottom-up. The partition prevents room overlap by construction. Corridor routing and later furnishings can still invalidate usability. Split ratios and depth control uniformity; extra selected connections add loops. See the original community tutorial [Basic BSP Dungeon Generation](https://chizaruu.github.io/roguebasin/basic_bsp_dungeon_generation).

Our adaptation: each leaf produces a room cell mask, not a filled wall/floor raster. The shell helper produces native boundaries. A sibling connection produces actual opening spans. Minimum dimensions should come from the selected room purpose and its required arrangement, not a universal hard-coded minimum.

### 7.2 Rooms and mazes

Bob Nystrom's algorithm combines non-overlapping rooms with maze-filled leftover regions, connects those regions using a spanning structure, optionally opens extra connectors, and removes dead-end corridors. Its explanation includes tunable room sizes, winding and connectivity. [Rooms and Mazes](https://journal.stuffwithstuff.com/2014/12/21/rooms-and-mazes/).

Our adaptation: keep region IDs while carving; they can become room/corridor ownership in a draft. Preserve dead ends deliberately chosen for rewards or secrets rather than indiscriminately pruning them. Translate the result into support cells and boundary edges only after carving has stabilized.

### 7.3 Room graph plus minimum spanning tree

The TinyKeep developer describes scattering rectangles, separating overlaps, choosing rooms, forming a Delaunay graph, keeping a minimum spanning tree and restoring selected extra edges. Those edges are then realized as corridors. The tree guarantees connectivity of the **abstract graph**, not automatically of our furnished native map. [Phi Dinh's original explanation](https://www.reddit.com/r/gamedev/comments/1dlwc4/procedural_dungeon_generation_algorithm_explained/).

For our first implementation, start with simple non-overlapping placement or a supplied small graph. A complete graph is manageable for a small room count; a geometric neighbour graph becomes useful at larger counts. Do not import a geometry library just to generate a few connections. Physical relaxation is an option, not a required server simulation loop.

Adding arbitrary loop edges can bypass a planned lock. Choose loops before assigning progression, or validate the resulting progression again. Graph properties worth recording include connected components, cycle rank `E - V + C`, articulation rooms and travel distances. None alone measures fun.

### 7.4 Graph-constrained template layout

Ondřej Nepožitek's Edgar work assigns room shapes and positions while satisfying graph connections. It uses configuration spaces to identify non-overlapping, connectable relative placements, decomposes graphs into chains, and searches with simulated annealing/backtracking. [Algorithm implementation article](https://ondra.nepozitek.cz/blog/graph-based-dungeon-generator-implementation-2/).

Our small-grid version can initially enumerate valid offsets between a few masks/openings and use bounded discrete search. Precompute those offsets only where reuse justifies it. If a designer supplies an impossible planar arrangement, return a useful conflicting-room/opening diagnostic; do not erase a requested connection to make the generator succeed.

### 7.5 Cycles before decoration

Joris Dormans explains cyclic generation as two routes between an entry and goal, with different obstacles, shortcuts or key placement. A few deliberate cycles can give a level structure without requiring a huge graph. [The developer's account](https://ctrl500.com/tech/handcrafted-feel-dungeon-generation-unexplored-explores-cyclic-dungeon-generation/).

For us, a useful example is entrance → guardroom → library → vault, plus a secret return route from vault to entrance. Room purpose and alternative access should be chosen before props. The physical secret door, cabinet passage or lever is then an existing content recipe fulfilling a selected role. Do not infer a lock/key puzzle merely because a room happens to contain a chest and a door.

### 7.6 Caves and natural regions

Cellular automata repeatedly update a binary mask from neighbour counts. Flood-fill the result, retain or connect desired components, then enforce minimum passage widths. Sebastian Lague's [Unity tutorial source](https://github.com/SebLague/Procedural-Cave-Generation) is useful for studying this full mask/region/passage progression. Donjon also describes cavern generation and joining disconnected cave systems in its [own generator notes](https://donjon.bin.sh/code/dungeon/).

For this engine, a cave mask becomes actual supports, not a mesh collider copied from Unity. Marching-squares art can soften its appearance later. Noise and automata should not randomly delete pinned supports, stair landings or required routes. Cave generation can follow the room tool; it need not delay the initial authored-room work.

## 8. WFC in enough detail to decide where to use it

### 8.1 What problem it solves

In a tiled constraint model, each cell has a domain of possible states. A state may be a tile plus orientation. Compatibility relations specify which pairs may meet on each side. Fixed cells, boundaries and region restrictions shrink the domains.

The overlapping model instead extracts small patterns from an example and permits placements whose overlapping regions agree. It captures local arrangements from examples but does not understand what a chest, usable doorway or puzzle means. Gumin's [reference repository](https://github.com/mxgmn/WaveFunctionCollapse) describes both models and pattern augmentation. Karth and Smith place the method in the context of constraint satisfaction in [their original paper](https://escholarship.org/uc/item/1f29235t).

### 8.2 The loop

```text
give each cell its permitted states
apply pinned cells and region/boundary restrictions
propagate exclusions
while some cell has more than one state:
    choose an unresolved cell with low entropy / small domain
    choose one permitted state with a seeded weighted draw
    remove its alternatives
    propagate every resulting exclusion to neighbours
    if a domain is empty:
        backtrack or report this attempt failed
return the resolved assignment only when all required cells are resolved
```

For positive state weights `w`, the weighted entropy of a cell's remaining domain is:

```text
W = sum(w)
H = log(W) - sum(w * log(w)) / W
```

The reference [Model.cs](https://github.com/mxgmn/WaveFunctionCollapse/blob/master/Model.cs) maintains weight sums and compatibility counts, selects among permitted states, and propagates bans. Its ordinary search does not implement a general backtracking solver. A step limit must not be mistaken for proof that a complete assignment was produced; inspect completion explicitly in any implementation we adopt.

### 8.3 Local consistency is not dungeon completion

Every neighbouring pair can be legal while the dungeon contains disconnected walkable islands, no exit, two unreachable switches or a chair blocking the only approach to a desk. Pattern frequencies also are not exact quotas: a weight is a preference among locally available states, not a guarantee of exactly one treasure chest.

Boris's [practical WFC notes](https://www.boristhebrave.com/2020/02/08/wave-function-collapse-tips-and-tricks/) explain the lack of global structure in ordinary local models. DeBroglie adds explicit [global constraints](https://boristhebrave.github.io/DeBroglie/articles/constraints.html) and [path constraints](https://boristhebrave.github.io/DeBroglie/articles/path_constraints.html). These capabilities show that WFC can be extended; they do not make connectivity free or identify it with arbitrary gameplay solvability.

Three workable designs for us:

1. Fix room geometry, doors and circulation first; WFC chooses permitted local finishes/detail in the remaining cells.
2. Use a small adjacency model to suggest room partitions, then explicitly validate topology and reject invalid candidates.
3. Add connectivity/count constraints inside the solver only if measured rejection rates justify the extra implementation.

The first is the lowest-risk experiment. WFC should earn its place by producing better results than weighted local selection.

### 8.4 How to encode our content without a state explosion

Do not form one state for every combination of floor material × finish × wall type × door state × furniture × facing × lighting. That couples unrelated decisions and can produce thousands of variants before any search begins.

Instead, keep a few explicit passes with fixed inputs: supports/structure, coverings, grouped furnishings, then passive detail. A multi-cell item must remain one item with an anchor and footprint; independently placing its pieces as unrelated WFC states can create half a table or half a door. If a WFC experiment uses fragments, they need explicit same-instance constraints and later reconstruction—extra work that the ordinary placement search avoids.

Rotation must transform both geometry and matching rules. Mirroring is not automatically legal: asymmetric openings, mechanisms, source designs and mount orientation may disallow it. Treat an edge with unknown player-side information differently from an empty edge when rendering; editor objective input is a separate context.

### 8.5 Cost and failure handling

For `N` cells and `T` states, dense domains cost O(NT); compatibility tables can approach O(dT²), and cached support counters O(dNT), where `d` is neighbour directions. Naively rescanning every cell for minimum entropy after each choice can add quadratic selection work. Bitsets, queues and cached counts help; they do not remove hard search cases.

Use finite attempts/backtracks and report the location and eliminated choices on failure. Seeded retries should vary only the allowed generated region. Preserve pinned cells and boundary conditions. Store the successful resolved result so opening a saved map does not rerun a solver whose heuristics may have changed.

DeBroglie's [implementation notes](https://boristhebrave.github.io/DeBroglie/articles/developing.html) explain AC4-style support counts and reversible domain changes. Merrell's earlier [model-synthesis implementation](https://github.com/merrell42/model-synthesis) is useful context for example-based local constraints and incremental synthesis. Neither requires us to port an entire framework to try one small room.

### 8.6 A bounded first WFC experiment

Use a room whose supports, openings and mandatory paths are pinned. Give the experiment a small vocabulary of compatible floor/covering motifs and explicit border states. Compare it with simple neighbour-aware selection on the same room inputs. Measure success rate, retries, edit locality and visual repetition—not only whether the solver terminates.

For furnishing, first compare against the placement algorithm below. WFC is less attractive if most of the work is selecting a handful of multi-cell assemblies with approach constraints; that problem already has a smaller direct representation.

## 9. Automatic furnishing: the immediate high-value layer

### 9.1 Hard constraints versus preferences

| Hard validity | Soft preference |
| --- | --- |
| Native supports and allowed footprint/rotation exist | A bookshelf is preferably against a wall. |
| No forbidden physical overlap | Two chairs preferably form a pair. |
| Required doors, landings and interaction approaches remain usable | A room has a clear focal object. |
| Required destinations remain connected | Storage is clustered instead of evenly scattered. |
| Mounts have the real permitted wall/floor parent | Lighting is balanced or intentionally uneven. |
| Required assembly parts and local references are present | Decoration avoids excessive repetition. |
| Explicitly pinned choices are retained | A selected symmetry axis is approximately respected. |

A preference may be relaxed. A hard constraint may not be silently traded for a better score. For example, `against_wall` may be a preference for an ordinary desk but a real requirement for a mounted rack.

### 9.2 Candidate generation

For each requested item or set piece, enumerate anchors and allowed orientations within the room. Transform the native profile footprint, require its supports, and reject hard conflicts. Build explicit approach-cell candidates for interactions whose usability the recipe promises.

Useful subsets reduce work substantially: wall runs for bookshelves, corners for certain storage groups, central zones for a table, and selected real wall faces for mounted fixtures. These subsets are authoring preferences or genuine recipe requirements; they should not become universal placement restrictions on the item.

For an item footprint `F`, a candidate anchor `p` is admissible with respect to a free support mask `M` when every translated footprint cell lies in `M`. This is a discrete erosion/configuration-space test. Obstacles can equivalently be expanded by the reflected footprint. Keep edge blockers and height requirements separate; a cell mask alone cannot capture an opening in a wall.

### 9.3 Order and bounded search

Place the most constrained requirements first: pinned arrangements, mandatory large assemblies, rare wall-mounted fixtures, then larger groups, ordinary furniture and optional clutter. A minimum-remaining-values heuristic chooses the requirement with the fewest remaining candidate poses.

```text
reserve chosen openings, landings and required approach/path regions
install pinned draft placements
enumerate candidate poses from existing physical profiles
choose the unresolved required group with fewest valid poses
try a pose, update occupancy and affected candidate sets
check cheap local constraints; periodically check required connectivity
if a required group loses every pose, undo the local choice and try another
after required groups succeed, add optional groups within density preferences
run final native admission and promised interaction checks
```

This is a search over data. Only the selected candidate is materialized. Keep a list of the changed cells/candidate sets for undo rather than deep-copying an entire native world at each choice.

Optional clutter can be omitted with a diagnostic. A missing required altar, disconnected exit or impossible pinned arrangement is a failed candidate. The user should be able to see “desk group has no legal pose after preserving the east doorway,” not just “generation failed.”

### 9.4 Scores and local improvement

After validity, score arrangements with a small explicit set of recipe weights:

```text
score = wall_alignment + group_coherence + desired_symmetry
        + useful_open_space + preferred_light_coverage
        - unwanted_repetition - crowding - unnecessary_route_detours
```

The signs describe preferences, not a universal tuned formula. Start with weighted candidate ordering and a few local moves/swaps. Simulated annealing is an option if greedy choices repeatedly trap the layout: occasionally accept a worse valid score, reducing that probability over time. Never use a soft penalty to permit invalid native overlap.

Merrell et al.'s [Interactive Furniture Layout Using Interior Design Guidelines](https://graphics.cs.berkeley.edu/papers/Merrell-IFL-2011-08/) treats arrangement as competing layout preferences under user constraints and samples suggestions. The transferable lesson is joint arrangement with pinned objects, not copying residential measurements or GPU Monte Carlo machinery into a D&D room.

### 9.5 Groups beat independent random props

Good first groups use existing content:

- Library bay: shelves, desk/chair, optional light, access aisle.
- Storehouse bay: barrel/crate/sack group with a reachable storage face.
- Bedroom: bed, bedside stand and chest with an approach route.
- Dining arrangement: table/seats and a reserved route around the group.
- Secret passage: existing cabinet/wardrobe assembly plus its required front/back approach.
- Mounted lighting: actual cresset/torch recipe on a valid wall with a receiving floor.

These are proposals for authoring composition, not new mechanics. In particular, a wooden chair placement does not imply a new Sit action; books on the current ordinary bookshelf profile are decorative unless a chosen searchable/storage recipe supplies contents.

Some current profile variants intentionally share one coarse footprint. The generator should use that actual gameplay footprint and separately expose any visual arrangement concerns. It must not invent a larger collision shape by measuring a screenshot or demand a global art-fit certification step.

### 9.6 Scatter and surface fields

Uniform random placement tends to produce accidental clumps or unnaturally even decoration. For rubble/clutter, use authored clusters; for spaced accents, a minimum-distance sample is useful. Bridson's [Poisson-disk sampling paper](https://www.cs.ubc.ca/~rbridson/docs/bridson-siggraph07-poissondisk.pdf) describes an efficient active-list/background-grid method. It is a point sampler, not a guarantee that our multi-cell props or their approaches fit.

A dampness or wear field can bias existing decorative choices near walls, water or traffic. It does not automatically create Wet, poison or damage. Glass shards illustrate the distinction: use the existing gameplay recipe when difficult terrain is intended; use a passive decoration only when that is actually the intended content.

## 10. Drawing and autotiling: what Godot/Unity teach us

### 10.1 Current Godot consumer

The inspected client uses its own world projection and authored source composition. It is not simply assigning a native Godot TileMap atlas cell for each backend Tile.

- [placement.gd](/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot/placement.gd:38) converts backend XY/elevation and camera rotation into drawing contacts and order.
- [surface_appearances.gd](/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot/presentation/surface_appearances.gd:35) selects floor finishes, coverings and clipped decorations. Its covering adjacency checks neighbouring elevation, appearance, coverage and rotation.
- [wall_appearances.gd](/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot/presentation/wall_appearances.gd:13) builds wall context and distinguishes unknown from visible-empty neighbours.
- [world.gd](/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot/presentation/world.gd:1) composes published object states with source selections, including mechanisms and destruction state.

Thus the earlier observation that Godot selected only `base_material` is no longer a safe description of the current checkout. Surface-layer consumption exists in the inspected code. This is source inspection, not a fresh client rendering qualification.

The backend editor should produce semantic surface/placement values. Godot still owns source part selection, clipping, camera projection and draw order. A backend helper can choose a carpet coverage pattern; it should not ship pixel positions or silently change physics to satisfy a corner sprite.

### 10.2 Godot terrains

Godot's terrain tools distinguish **Connect** from **Path** painting. Connect considers nearby matching terrain; Path preserves the painted path relationship, allowing adjacent routes to remain separate. `TileMapLayer.set_cells_terrain_connect/path` may also update neighbours and requires the needed terrain combinations. TileMapLayer updates are batched; forcing repeated internal updates is costly. [Official TileMapLayer documentation](https://docs.godotengine.org/en/4.6/classes/class_tilemaplayer.html), [official terrain painting guide](https://github.com/godotengine/godot-docs/blob/master/tutorials/2d/using_tilemaps.rst).

Our application: two red carpet strips touching need not be one connected rug. Keep authored coverage/rotation or explicit path intent where necessary. Recompute the affected neighbourhood on an edit, not the entire map. These are principles for our own consumer; adopting TileMapLayer itself would be a separate client decision.

### 10.3 Unity Rule Tile and Tiled

Unity Rule Tile matches neighbour conditions, can rotate/mirror rules, and chooses fixed, random or animated output. Its documented neighbour range can extend beyond the usual 3×3 neighbourhood. It can also select collider output, which we would **not** use as gameplay authority in this architecture. [Official Rule Tile reference, versioned 3.0](https://docs.unity3d.com/Packages/com.unity.2d.tilemap.extras@3.0/manual/RuleTile.html).

Tiled supports terrain sets and probability-weighted variants, with explicit rotation/flip permissions. Its terrain brush is useful evidence that aesthetic variation and local matching can be a relatively small tool rather than a whole dungeon generator. [Official Tiled terrain guide](https://docs.mapeditor.org/en/stable/manual/terrain/).

An ordinary autotile selector answers “which drawing fits these already chosen neighbours?” WFC asks “which choices for all these cells can coexist?” They can use related edge/corner labels, but they are not interchangeable algorithms.

### 10.4 Tutorials worth studying, with boundaries

Chris Bradfield's [Godot dungeon tutorial](https://kidscancode.org/blog/2018/12/godot3_procgen6/) demonstrates room generation using physics separation, then connections and a TileMap. It is explicitly Godot 3-era material. Study its decomposition and visual debugging, not obsolete API spellings or a timed wait for bodies to settle as a backend determinism strategy.

The Unity cave tutorial cited above shows mask generation, cleanup and geometry construction. Its mesh/collider layer is not our world model. In both cases, preserve the algorithmic idea while compiling to existing native Tiles, boundaries and objects.

## 11. Modern generators and procedural artwork

| Tool/source | What its own documentation establishes | Lesson for this project |
| --- | --- | --- |
| [Dungeon Alchemist](https://www.dungeonalchemist.com/faqs) | Draw a room/theme and it fills floors, doors, windows, objects and lighting; its current FAQ says its in-house procedural algorithms use artist-created content and do not use generative AI/LLMs. | The room-first interaction is directly relevant. Its public description does not establish that its solver is WFC; do not claim to reproduce its internals. |
| [Dungeon Architect: layout, markers, themes](https://docs.dungeonarchitect.dev/unreal/start-here/how-it-works/) | Separates spatial layout from named placement markers and themed art; also supports stitching authored modules. | Separate room geometry from palette and dressing. Our output markers must resolve to actual native recipes when they affect gameplay. |
| [Dungeon Architect Snap Grid Flow](https://docs.dungeonarchitect.dev/unity/snap-grid-flow/sgf-create-flow-graph/) | Flow paths, alternate paths and room categories influence module layout. | A small graph can express meaningful routes before selecting art. Builder-specific limitations matter; do not generalize guarantees from one product mode to all modes. |
| [DunGen doorways](https://dungen-docs.aegongames.com/2.18/core-concepts/doorways/) | Prefab connection points have facing, compatibility sockets, connectors and unused-opening blockers. | Reuse the idea as plain opening data; instantiate one connection per pair. Its AABB/concavity restrictions are implementation choices, not new restrictions on our cell masks. |
| [Dungeondraft](https://dungeondraft.net/) | Smart tiling, object scattering, lighting, dungeon/cave generation and VTT export. | Painting, generation and editability can coexist. An exported image/wall layer is not our full interactive mechanical map. |
| [Watabou One Page Dungeon](https://watabou.github.io/dungeon) | Semi-symmetrical layouts, room notes and several image/vector/data exports. | Local symmetry and semantic room annotations can make procedural layouts legible. Export data as well as pictures. |
| [MarkovJunior](https://github.com/mxgmn/MarkovJunior) | Pattern-rewrite programs with constraint propagation produce many kinds of generated structures. | Small set-piece rules are powerful. A new general rewrite language is not required to implement our initial room groups. |

“Procedural art” covers several different tasks. We can already choose among authored variants, arrange repeated pieces, derive corners/edges, clip a finite decal across receivers and vary decoration. Creating a new mesh/texture/image is another task. A generated picture does not supply collision, support, destructibility, inventory, visibility ownership or interaction rules.

A sensible future text-assisted workflow would translate intent into the same explicit room request and allowed content IDs, then run the normal generator and validator. It should not bypass native admission or invent a content identity. No LLM or image-generation integration is needed for the proposed first tool.

## 12. Proposed server authoring interface

### 12.1 Separate authoring from player knowledge

The current player protocol intentionally publishes subjective knowledge. Map authoring requires complete geometry and access to hidden design choices. It needs an authoring context and authorization separate from a player seat. This is a direct functional distinction, not a request for an elaborate permissions framework.

Reuse the existing HTTP conventions, strict value contracts and exclusive worker ownership. Keep editor operations outside `PlayerChoices` and ordinary gameplay commands. Opening a draft must not grant the controlled character knowledge of hidden rooms.

### 12.2 A small proposed surface

These are illustrative routes, **not current endpoints or settled route names**:

| Operation | Illustrative route | Result |
| --- | --- | --- |
| Discover supported content/recipes | `GET /api/v1/authoring/catalog` | Cold IDs, allowed parameters, native-derived placement metadata and selected room recipes. |
| Create/read a draft | `POST /api/v1/authoring/maps`, `GET .../maps/{id}` | Editable source document and revision. |
| Edit a draft | `POST .../maps/{id}/edits` | A typed batch such as paint support, set opening, place group, remove selection. |
| Generate a selection | `POST .../maps/{id}/generate` | Candidate changes, seed/settings and useful diagnostics; can target one room/layer. |
| Validate/build preview | `POST .../maps/{id}/validate` | Native validation report and, on success, materialized author-view data labelled with that draft revision. |
| Persist/reopen | `POST .../maps/{id}/save`, read/list operations | Durable authoring data, including unfinished drafts. Storage can initially be ordinary JSON files. |
| Play a saved revision | A deliberate launch operation beside existing deployment composition | A fresh game through the existing encounter path, with roster/deployment separate from map editing. |

An initial version can combine validation and preview into one operation; separate routes are not a requirement. Saving does not require a playable result. Prefer one semantic batch over one HTTP request per floor Tile or bookshelf. A rectangle fill or furnishing request should be compact input even though its accepted result resolves to many concrete cells and placements.

Use an expected draft revision to reject stale edits. A retried write needs a defined outcome; choose the smallest request-ID/receipt convention consistent with the existing service, without copying every gameplay sequencing mechanism into an editor. Undo should undo source edits; it should not rewind live combat events.

For work that outlasts a request, a bounded task ID with status/cancel is a possible later extension. Do not begin with a generic workflow service. First measure native build and room generation time.

### 12.3 Proposed input sketch

This is explanatory JSON, not a schema that exists in the repository. `room.library` would be a new authored room recipe, whereas the prop IDs below already exist.

```json
{
  "schema_version": 1,
  "map_id": "example.library_pair",
  "rooms": [
    {
      "id": "library",
      "shape": {"kind": "rectangle", "origin": [1, 1], "size": [8, 6]},
      "elevation_steps": 0,
      "purpose": "room.library",
      "floor_finish": "triskelion.floor.red-wood-panelling-0",
      "openings": [
        {"id": "west_entry", "owner_cell": [1, 3], "direction": "west", "span": 1},
        {"id": "east_exit", "owner_cell": [8, 3], "direction": "east", "span": 1}
      ]
    }
  ],
  "furnishing": {
    "room": "library",
    "seed": 8123,
    "required": [
      {"item_id": "environment.furniture.bookshelf", "count": 4},
      {"item_id": "environment.furniture.writing_desk", "count": 1}
    ],
    "preserve": ["west_entry", "east_exit"]
  }
}
```

This request intentionally omits details that the resolved document must contain: selected wall/door recipes, actual furniture poses, approach reservations, complete support surface values and any contents. It is a generation request, not yet a launchable map. The server must never treat omitted construction choices as evidence that they were validated.

### 12.4 Source, result and runtime identity

Keep three meanings clear without building three independent databases:

- The **request/settings** explain how a portion was generated.
- The **resolved document** is what the user accepted and can edit/save.
- The **runtime world** is a fresh materialization with native UUIDs and state.

Local IDs such as `library.north_shelf_2` identify draft placements and references. Runtime UUIDs are assigned during materialization; assembly composers still own their children and links. If an internal child needs editor selection, return the mapping explicitly. Do not expose arbitrary Python constructor paths as a public “recipe” field.

Persist the actual accepted arrangement. A seed alone is insufficient after catalog, ordering or algorithm changes. For rerolls, use deterministic per-room/per-layer random streams, stable candidate ordering and a recorded generator revision. Do not use Python's process-randomized `hash()` as a portable seed. A small stable seed-derivation function suffices; a new content-addressed storage/checksum system does not follow from this need.

### 12.5 Native materialization order

Proposed compiler order, subject to each selected existing recipe:

1. Validate input references, allowed content and compatible room/opening decisions on plain data.
2. Resolve all support surfaces and heights, including passive floor decorations that require Tile replacement before occupancy.
3. Build structural owners and supporting walls.
4. Build attached/interactive assemblies and inventories through their explicit composers, in dependency order.
5. Register independent selected connectors against their real supports. Connectors already created by an assembly composer stay inside that composer's admission operation; do not register them a second time. Window assembly, for example, already admits its connector with the frame and insert.
6. Publish the cold world, then activate deferred lights, traps and other dynamics according to the established chronology.
7. Produce full-author preview/diagnostics; launch actors separately when play is requested.

Some surface helpers need wall facts to validate a decoration even though surfaces must precede live wall occupancy. Resolve those requirements from the proposed structural placements in the draft, or add a small pure authoring projection of the selected wall recipe. Do not solve that ordering issue by temporarily constructing live walls and bypassing Tile-detachment checks.

The existing cold builder handles a finite set of dynamic settlements, not every possible future content recipe. A new document compiler must explicitly account for the selected cresset/cabinet/hazard initialisation path before claiming it can serialize the entire content catalog. Start with the supported room palette and extend through concrete recipes.

## 13. Worked example: a library with two usable entrances

Take the eight-by-six room in the JSON sketch. The current ordinary bookshelf, desk, table and wooden-chair profiles each occupy one gameplay cell, although their heights and blocking differ. This example uses those actual coarse footprints; it does not assert source meshes are interchangeable.

1. Generate its 48 supports and the perimeter edges.
2. Reserve the west/east opening edges at `y=3`; require actual receiving floor cells outside both entries when connecting to other regions.
3. Reserve the main passage on row 3. A wider passage is an authoring choice tied to the desired traffic/actors, not a new global movement rule.
4. Enumerate shelf candidates along north/south wall runs, excluding the passage approaches. Prefer a coherent bank of shelves.
5. Choose a desk/chair arrangement with a free reachable approach. A chair is blocking furniture in the current profile, so do not count its occupied cell as a walkable interaction stance.
6. Add an optional table only if required routes and approaches remain valid.
7. Select the existing floor finish, then optional carpet/dressing without changing native collision.
8. Build the candidate natively. Test both entry-to-entry access and access to required interaction stances; inspect actual light if lights were requested.

Illustrative top-down occupancy, with openings on the west/east boundaries of row 3:

```text
       x=1 2 3 4 5 6 7 8
y=6      . S S . . S S .
y=5      . . . . . . . .
y=4      . D C . . . . .
y=3   in . . . . . . . . out
y=2      . . . . . . T .
y=1      . . . . . . . .

S shelf, D desk, C chair, T optional table; dots are support cells.
```

This is an explanation of the proposed solver, **not a generated/validated fixture from this research turn**. Actual orientation and approach selection must use the room group's authored relationships and native checks.

If the user pins a chest into the centre of the passage, the tool can propose rerouting the passage or removing optional furniture. It must not silently move that pinned chest. If no accepted route remains, return the conflicting pin and route requirement. Rerolling the carpet should not move the room, doors or shelves.

## 14. What to build first, and what to postpone

This was the original room-first sequence for discussion, not work performed in this study. **The human's smaller structural-first scope in section 1.1 now takes precedence.** The room/document/server/furnishing progression below remains a later roadmap, not authorization to skip the ground, orientation and structural placement work.

| Step | Concrete result | Existing pieces to reuse | Main proof |
| --- | --- | --- | --- |
| A. Room helper | One rectangle/cell-mask room with shell and selected openings | Tile inputs, Crypt shell pattern, native boundary builders | Correct ownership, rotations, no duplicate shared walls. |
| B. Editable document + native build | Save/reopen the same authored room and rebuild a disposable preview | Existing value types, cold-world chronology, explicit recipe functions | Save/load preserves intended inputs; rejected builds do not contaminate another world. |
| C. Server draft interface | Create/edit/validate the document through HTTP | Host conventions and exclusive worker ownership | Same document reaches native preview; player seats gain no editor authority. |
| D. Furnish one room | Library/storehouse/bedroom groups, pins and bounded rerolls | Physical profiles, content assemblies, movement/contact checks | Required routes and approaches survive furnishing. |
| E. Connect rooms | Two rooms, corridors, openings, then a small graph with loops | Edge helpers and existing traversal recipes | Every required destination reachable under stated assumptions. |
| F. Optional algorithms | BSP/rooms-and-mazes, local WFC, cave masks, richer progression | Same document/materialization path | Demonstrable benefit over the simpler baseline. |

Steps B–D can be delivered as one small end-to-end slice if that yields a usable tool sooner. Avoid months of metadata work before a room can be drawn. The first three room purposes only need their selected content, not a mandatory classification of the entire catalog.

**Can proceed on the current model:** ordinary rooms, doors/windows, furnishings, wall fixtures, secret passages, irregular cell masks, rivers/trenches, raised platforms, passive overhead artwork, finite stairs, semantic finishes, server drafts and room-level rerolls.

**Needs later spatial work:** independently playable floors stacked at one XY, general walk-under/walk-over bridges, through-floor hatch traversal between stacked supports, vertical sight/targeting/propagation and arbitrary 3D collision. These are real limitations; none blocks the first room authoring tool.

**Needs product choices before a later implementation plan is finalized:** whether the first author UI lives in the Godot client or a separate tool; which room purposes come first; whether play-launch initially selects only saved maps; and which progression/party assumptions a generated dungeon promises. The research does not need those decisions to establish the backend foundations.

## 15. How to evaluate the helpers without repeating the last timing mistake

No implementation benchmarks or new gameplay tests were run for this research-only change. The following are proposed validation targets.

### Behaviour

- A room shell/opening works in all permitted rotations; adjacent rooms share the intended physical owners.
- Furniture admission uses actual full footprints and parent supports; constrained approaches stay reachable.
- Door92 spans every edge; Door91 piers survive leaf changes; cabinet passage and cresset lifecycle are preserved by the selected recipe.
- A document with an impossible required placement returns a concrete failure without partial accepted edits.
- Pinned placements and unrelated room layers remain stable under local rerolls.
- Save/load reproduces resolved authored choices without relying on incidental runtime UUIDs or current generator randomness.
- A room can be compiled, inspected and launched through the real worker; player publication and cold replay match the built world.
- Repeated failed/successful preview builds release native owners and session resources; map replacement does not grow registries or leave lights/conditions behind.

Use existing tests such as [world geometry](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/engine/test_world_geometry_contract.py), [cold initialization](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/engine/test_world_entity_initialization.py), [bounded Triskelion content](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/engine/test_triskelion_bounded_followups.py) and [worker publication](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/player/test_triskelion_content_publication.py) as behaviour references. Read `HOW_TO_TEST.MD` before adding tests. Implement a useful slice, then run a combined relevant batch; do not build a separate ceremonial test suite for every decorative asset.

### Generation quality

Record required-destination reachability, rejected required placements, optional omissions, corridor width/length, bottlenecks, loops, approach access, density and repeated motifs. Inspect multiple seeds and adversarial pinned layouts. Report failure rate and cause, not just attractive selected screenshots. Human visual judgment remains necessary for composition; these metrics do not prove aesthetic quality.

### Performance and memory

Separate time/CPU for document transforms, candidate enumeration, constraint search, native materialization, dynamic settlement, projection/encoding and client preparation. Count native owners created and released. Include unsuccessful attempts and final publication, not just the fast graph-generation phase.

Start with one room, several connected rooms and a dense furnished map. Compare the same accepted input and seed/settings when studying a regression. If native materialization dominates, profile it before optimizing WFC. If one candidate pose causes excessive placement checks, inspect that path before launching another broad matrix.

GridMap has bounding-box cell arrays for several derived layers. A map with a few tiny rooms extremely far apart can cost much more than its Tile count suggests. Keep extent as well as room/prop count in diagnostics. Cold imports and worker reuse are separate from per-generation cost and should be reported separately.

## 16. Review record and research limits

The repository-required **anti-OOP** and **anti-slop** reviewers independently inspected the current source and the completed draft. Their concrete corrections are incorporated: no existing map-save/HTTP-editor claim, no after-value-as-constructor claim, no all-room solvability claim from current encounter preflight, no whole-room transaction claim, no unsafe reset/repaint assumption and no XYZ blocker for ordinary rooms. The final draft review also clarified that unfinished source documents remain editable/saveable and that assembly-owned connectors stay with their existing composer.

The report is based on code inspection and primary algorithm/product documentation. It does not claim a benchmark comparison between generators, a reproduced proprietary solver, or a new native validation pass. The worked layout and HTTP/data sketches are proposed examples. Existing code can be reused without importing old failed infrastructure or changing the completed content sprint.

After the human-directed ground and structural placement work in section 1.1, a useful room-level loop is: **draw a room → choose openings and purpose → furnish while preserving access → inspect native results → save → play**. The same document and compiler can then support larger graphs, different algorithms and richer visual tools.
