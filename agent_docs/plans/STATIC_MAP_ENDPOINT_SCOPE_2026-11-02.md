# Static map: complete structure, ordered edits, display regions (scope, 2 November)

- **Branch:** `opus/static-map-endpoint`. Read-only scoping; nothing below is built yet.
- **Answers:** `NDClientGodot/agent_docs/FULL_MAP_AND_DISPLAY_REGIONS_BACKEND_SCOPE_2026-11-02.md`.
- **Background:** BG3 keeps exploration, room concealment, camera presentation, perception, line of sight and
  lighting separate. Only the last three are gameplay.

## The human's words

- Two new tracks. One is "fixing the rendering client and taking an approach more similar to bg3 where we send the
  static map to the client beforehand so it can separate work from geometry vs animations".
- "this endpoint could help and support also a map creating app".
- "for now we can ignore the concealments".
- "let's be sure that the game and this feed are two separate things": the structure feed is the renderer's. No
  gameplay or agent reader takes it (section 8).
- On a separate endpoint (offered when a side note showed every seat's stream carries the feed): "who cares let's
  accept it is fair all have this godlike data". The feed stays in the initialization and operation records of every
  seat.

## What exists (all checked against the code)

| Need | Already there |
|---|---|
| A complete world at one cut | `SessionProjection.world` (`dnd/player/projection.py:1958`): one `WorldFacts` per game, shared by every seat, folded from the objective record. It holds every tile, object and connector at startup (`WorldInitializedEvent`, `battlefield_catalog.py:1474-1514`) and after each operation (`apply_world_fact`, `projection.py:1340`). |
| Structural edits | Already folded there: door open/close and wall break or cut (SpatialChange OBJECT_CHANGED, `world_facts.py:489-511`), tiles and roof slabs (WorldModified 323-333, TILE_CHANGED/REMOVED 441-474, elevation 411-425), objects placed, moved or removed, connectors (311-346). |
| One startup cut, no gap, no double | Startup cuts every seat at `live_history()` (`history.py:30-34`), stored as spool record 0. Each operation's interval starts where the last ended (`session.py:549-569`). The client refuses gaps and drops repeats (`transport.py:412-426`). |
| Recording and replay | Per-seat spools of exact wire bytes plus the objective `LogBatch` log. `replay_game_log` regenerates every seat (`game_replay.py:43-146`). |
| A complete-map export | `devtools/export_world_authoring.py:40-70` already builds a whole-map `PlayerSequence` for Studio, offline, through `seat_world_update` with every cell in view. |
| A structural vocabulary | `TileStatic`, `TileLook` (surface, roof), `ObjectLook`, `ObjectState`, `ObjectPlacement`, connectors (`dnd/player/facts.py`). |

**Missing:**
- **An architecture membership rule.** There is no flag; `is_pickable` and `WorldPlacementKind` don't separate it.
- **Any building, storey or room identity.** The kit and prefabs know them while building and drop them.
- **A packet for a seat that observes nothing** (`worker.py:280-282`).
- **The connector projection** drops `owner_uuid` and `flight_run_cells` (`traversal_connectors.py:322-342`).

## Design

Revised after the client review (`NDClientGodot/agent_docs/reviews/STATIC_MAP_SCOPE_CLIENT_REVIEW_2026-11-02.md`);
see "Review round 1".

### 1. Architecture membership: explicit, from the builders

- **Objects.** An object is architecture when its builder says so: a cold item fact `architecture: bool`, set by
  - the boundary structures (walls, cliffs, embankments, retaining walls, doors, fences, window walls and inserts);
  - passive architecture (arches, abutments, door frames, stair flight bodies, beams, skylight, the waterfall
    ribbon: fixed terrain scenery off a cliff lip);
  - shaped walls;
  - fixed ladders (`place_ladder`'s body, which owns its connector).
- **The fact lives on the item, so it survives a break or remnant state.** A replacement is a new object with its
  own builder's fact.
- **Everything else stays on the observation path:** actors, loot, inventories, containers (the wardrobe and its
  back frame), furniture props, spell walls (`construction_owner_uuid`), trap hardware and effects.
- **Connectors follow their assembly:**
  - an owned connector is structure when its owner is (a stair flight, a fixed ladder);
  - an aperture connector follows its frame (a window or door frame is architecture; the wardrobe's back frame is
    not, so the wardrobe passage stays observed with its cabinet);
  - an ownerless authored connector (spiral stairs, the catalog's rope and lift) is structure by an explicit flag
    its builder sets on the definition.

  One canonical connector identity on both paths: observation never adds a second one.
  `project_world_connector` keeps `owner_uuid` and `flight_run_cells`.
- **Ambiguous cases, decided here:**
  - a fence is architecture (a boundary FENCE);
  - a fireplace, barrels and a wall banner are props;
  - a hinged window insert is architecture, through its frame;
  - cage bars and gate are architecture (boundary walls);
  - every `DirectionalWall` and `DirectionalDoor` is architecture by default, however it is built.
- **Concealment is ignored for now** (the human). Known gap: a secret door appears as itself in the structure.

### 2. The structural projection, field by field

Reuse the existing records, selecting fields; no parallel vocabulary.

| Record | Included | Left on the observation path |
|---|---|---|
| Tile | `TileStatic` (uuid, position), `TileLook` (surface with roof and appearance, name), and from `WorldTileState`: `elevation_steps`, `surface_kind`, `slope_axis` | light, conditions, residues, the optics and propagation flags (conditions toggle them) |
| Architecture object | `ObjectLook`, `ObjectPlacement` (with `removed_bands`), and from `ObjectState`: name, visual name, map char, `boundary_structure` id, `is_open`, `is_pickable` (left out, the record's default would say true), `integrity`/remnant, `destruction_outcome` (selects the broken artwork, e.g. a broken door), `face_appearances` | lights and light radii, item effects, residues, suppressions, hit points, stack, contents |
| Boundary structure table | every `BoundaryStructureStatic` row a structural object references, sent with it (snapshot or edit) before or with its first use | — |
| Connector | `WorldConnectorState` with `owner_uuid` and `flight_run_cells` | — |

### 3. Snapshot: inside initialization, at the existing startup cut

- `PlayerInitialization` gains `structure`: the section 2 projection of the architecture in `SessionProjection.world`
  at the startup cut, with the regions (section 5).
- **Same cut as initialization:** spool record 0 holds both, so there is no new attach point.

### 4. Edits: ordered changes inside each operation, for every seat

- **Captured during the existing fold, not diffed afterwards.** Each recorded fact's fold (`apply_world_fact`)
  already knows what it wrote (`_Written`). It also records membership transitions at its write boundary:
  - `_put_object` and the tile writers know the previous row before replacing it;
  - an architecture row that disappears, or stops being architecture, is a **removal**;
  - the opposite transition is an **addition**;
  - architecture to architecture is a **change**;
  - a connector's membership follows an owner that may go first, so the shared projection keeps the ids of the
    connectors the structure holds (`SessionProjection.structure_connectors`), and a removal reads that.
  - Condition-written tiles are captured too (`_resulting_tile`).
- **Each change is the record as of that fact** (the world at that occurrence, as publication already reads it).
- **The operation packet keeps the ordered list:** `structure_changes`, in fact order. A door opening and closing in
  one operation is two changes; a support removed and recreated is two.
- **Timing belongs to the change, not the record.** A change carries the seat's public occurrence of the
  `WorldUpdate` produced by the same fact, when the seat observed that fact; otherwise none.
- **Display admission, defined with the client:** changes apply in their order.
  - An observed change applies at its occurrence.
  - An unobserved change applies when the display reaches its position in the order: just before the next observed
    change, or at the operation's settlement if none follows.
  - **A discovery forces pending changes first.** Before a `WorldUpdate` that discloses a record (it enters the
    seat's knowledge) is shown, every pending change to that record up to that point applies. A player never
    discovers a changed wall while its old geometry still stands.
  - So an earlier hidden value can never land after a later observed one, and nothing mutates the scene on packet
    receipt.
- **A seat that observed nothing still gets a packet when structure changed:** the worker's "has something to
  publish" test includes structure changes.
- **The ordering contract:** the operation is the unit.
  - The snapshot is the world at the startup cut; operation n's changes are exactly its interval's folded facts,
    in order.
  - Same interval and spool record, so nothing is missing or doubled across reconnects: catch-up replays records
    1..head as today.
  - No new counter: transport sequence, inner event cursor and generation keep their roles.
- **Observation is unchanged:** `WorldUpdate.entered` still replaces only the seat's knowledge and never deletes
  structure, which is a separate store.

### 5. Display regions: authored in the kit and prefabs, carried by the cold world

- **The record:** `DisplayRegion`:
  - a stable authored id;
  - kind: building, storey or room;
  - parent;
  - footprint cells (exact XYZ, split levels allowed);
  - vertical extent;
  - member references: boundary and cover objects, roof slabs by position, openings, stairwells and connector ids;
  - partial membership where a wall or roof spans regions.
- **No room on actors, no room events, no flood fill.** An outdoor support has no region.
- **The source:**
  - `Site` gains a region scope used by `lined_house`, `plain_room` and direct `room`/`deck`/`roof` calls;
  - `build` resolves labels to the runtime uuids it already returns.
  - Kit gaps to close: the spiral returns no uuid, a window records only its wall, a bridge records only one body.
- **The carrier:** `WorldInitializedEvent.regions` (authored map data) → `WorldFacts.regions` → `structure.regions`.
  - Identity survives a door opening or a wall breaking; the member objects carry the edit.
  - A map-authoring edit may replace a region explicitly.
  - References are cells and object uuids; a replaced tile changes uuid, not cell.
- **Older maps** (xyz buildings, the showdown) keep no regions until authored.

### 6. Presentation stays the client's

- The backend delivers the complete structure and the regions as metadata. It chooses no visibility policy.
- **The client's proposal, kept separate from the data:** room discovery (a room shown once any of its cells is in
  the seat's knowledge), storey selection, and physical or camera occlusion are three different things. Seeing one
  landing reveals that landing's room, not every room on the storey.
- **Unseen structural changes follow the operation's display admission (section 4).**

### 7. Replay, and a structural document for later tools

- **Replay:** structure and its changes ride the existing initialization and operation records, so the spools, the
  objective log and `replay_game_log` carry them. Studio restores the historical structure from the recording,
  never from current map definitions. Old recordings keep their knowledge limitation.
- **A structural document, not yet an editor:** the snapshot plus regions is a reusable export of a built map's
  structure. `devtools/export_world_authoring.py` is its foundation (today a Studio `PlayerSequence` with a
  synthetic full view and bright light).
  - Load, save and build, in a native authored map, are separate future work.
  - So are props, actors and gameplay setup.

### 8. The game and the feed are separate

- **Gameplay reads the engine's own world, never the feed:** sight, choices, line of sight and movement.
- **The feed reaches the renderer only.**
  - The reducer folds the structure only when asked (`reduce_initialization` and `reduce_operation`,
    `structure=True`; default off). The native AI's folded state and Monty's view never ask, so an agent never
    learns of a door that opened out of its creatures' sight.
  - Monty drops it from every record it takes in (`monty_sandbox/player.py` `without_structure`), so no tool
    (its `events` tool returns raw records) can hand it to an agent.
  - `tests/architecture/test_structure_feed_separation.py` keeps `dnd/ai` and `monty_sandbox` free of it, apart
    from Monty's drop point; `monty_sandbox/tests/test_player.py` checks the drop.
- **Every seat's stream carries the feed, AI seats included** (the human: "it is fair all have this godlike
  data"). The backend's own agents simply do not fold it; an agent built on the SDK may.
- **Still the client's to honour:** a human's client holds the complete map, as a BG3 client does. What it draws
  of unseen changes is its presentation policy (section 6).

## Cost (preliminary backend measurement on Saltstep: projection and JSON, not wire or client cost)

| Measure | Value |
|---|---|
| Content | 946 tiles, 649 objects (about 537 architecture), 27 connectors |
| Projection | 38 ms |
| Complete cold world, verbose JSON | 1.97 MB, 91 kB gzipped |
| Tiles plus architecture | 1.73 MB, 76 kB gzipped |

To measure after building: the real initialization bytes and the client's preparation time, on Saltstep and the
XYZ buildings map.

## Steps

1. **Membership:**
   - the `architecture` item fact, set by its builders;
   - the connector rule (owner, frame, explicit flag) and the connector projection fix.

   Tests per kind, including the ladder, the wardrobe passage, a broken wall and a remnant.
2. **Projection** (section 2) and the **snapshot** in initialization, with the boundary-structure table. Tests:
   - the snapshot equals the projection of the cold world at the startup cut;
   - every referenced structure id resolves within it.
3. **Ordered changes** captured in the fold, published per operation for every seat, with timing per change. Tests:
   - a door opened and closed in one operation gives two changes, in order;
   - an architecture object deleted gives a removal, though the final world no longer has it;
   - a door opened by an unobserved actor reaches every seat as a change, and nothing changes on the observation
     path;
   - an unobserved change before an observed one never lands after it;
   - a hidden change to a wall applies before the discovery update that exposes the wall;
   - a broken door carries its `destruction_outcome` in the snapshot and in its change;
   - for every n, the snapshot plus changes 1..n equals the projection after n, across a reconnect.
4. **Regions** in the kit and prefabs, carried by the cold world. An example map: two buildings, two storeys each,
   a timber and a spiral stair, an opening, a flight landing on a roof terrace. Tests: membership, and an edit that
   keeps identity.
5. **Replay:** `replay_game_log` regenerates identical structure and changes. A Studio-style restore at operation k
   equals the live projection at k.
6. **Cost:** real initialization bytes and the client's preparation time, base against new, on Saltstep and the XYZ
   buildings map.
7. **Schema 33** (with the stair layout and ceilings if approved by then): SDKs, fold vectors and a client handoff.

## Review round 1 (client, 2 November): what changed

1. **Changes are ordered and captured during the fold,** with timing per change and defined display admission.
   No operation-end diff. Was section 3.
2. **Membership is recorded at the write boundary,** so removals and transitions are kept.
3. **The projection is specified field by field.** It now includes the tile shape fields and the boundary-structure
   table, and excludes lights, effects and residues.
4. **Connectors follow their assembly** (owner, frame, explicit flag). The fixed ladder is architecture; the
   wardrobe passage stays observed.
5. **Clarifications:** room discovery, storey selection and occlusion stay the client's, kept separate; the
   exporter is a structural-document foundation, not an editor round trip; the Saltstep numbers are preliminary.

## Review round 2 (Astra, final: ready to start)

1. **`destruction_outcome`** travels in the snapshot and in changes. Integrity and remnant state alone don't select
   the broken artwork.
2. **A discovery update that exposes a record applies its pending hidden changes first,** not only the next
   structural change.

## Reviewers (AGENTS.md)

- **Anti-slop:**
  - one world fold (`SessionProjection.world`), no second simulation or omniscient replay;
  - no new counters or connections;
  - no flood-filled rooms and no per-field gates;
  - the membership is the builders' explicit fact, not a heuristic;
  - changes come from the existing fold's write boundary, with no second retained world and no snapshot diffs;
  - concealment explicitly out (the human).
- **Anti-OOP:** records (`DisplayRegion`, the structure block) and plain selection functions over `WorldFacts`;
  no new classes with behaviour.
- **Plan tracker:** a sub-agent checks each step against this plan.
