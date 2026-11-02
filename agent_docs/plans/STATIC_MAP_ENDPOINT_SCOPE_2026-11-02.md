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

### 1. Architecture membership: explicit, from the builders

- **Rule:** an object is architecture when its builder says so. A cold item fact `architecture: bool` is set by:
  - the boundary structures (walls, cliffs, embankments, retaining walls, doors, fences, window walls and inserts);
  - passive architecture (arches, abutments, door frames, stair flight bodies, beams, skylight);
  - shaped walls.
- **Everything else stays on the observation path:** actors, loot, inventories, containers, furniture props,
  spell walls (`construction_owner_uuid`), trap hardware and effects.
- **Tiles:** every tile is structure, through its static look only (`TileStatic`/`TileLook`: surface, name, roof,
  elevation kind). Light, conditions and residues stay observed.
- **Connectors:** all are structure (stairs, ladders, ropes, lifts, apertures). `project_world_connector` keeps
  `owner_uuid` and `flight_run_cells`.
- **Ambiguous cases, decided here:**
  - a fence is architecture (a boundary FENCE);
  - a fireplace, barrels and a wall banner are props, not architecture;
  - a hinged window insert is architecture, through its frame.
- **Concealment is ignored for now** (the human). Known gap: a secret door appears as itself in the structure, and
  `camouflage` is not applied there.

### 2. Snapshot: inside initialization, at the existing startup cut

- `PlayerInitialization` gains `structure`: the architecture selection of `SessionProjection.world` at the startup
  cut. It holds the tile statics, architecture object looks, states and placements, the connectors and the regions
  (section 4).
- It uses the same records and look de-duplication as today, so there is no second vocabulary.
- **Same cut as initialization, so there is no new attach point:** spool record 0 holds both.

### 3. Edits: inside each operation, for every seat

- Each `PlayerUpdate` (operation) gains `structure_edits`: architecture records whose after-value changed in that
  operation's fold, whether or not the seat observed it.
  - The source is the fold's own written set (`_Written`) filtered to architecture: created, removed or changed
    tiles, objects and connectors.
  - A seat that observed nothing still gets a packet when structure changed: the worker's "has something to
    publish" test includes edits.
- **Ordering contract:** the operation is the unit.
  - The snapshot is the world at the startup cut, and operation n's edits are exactly its interval's fold. Same
    interval, same spool record, so nothing is missing or doubled across reconnects: catch-up replays records
    1..head as today.
  - Inside an operation, an edit carries the seat's public occurrence of the `WorldUpdate` that observed the same
    record, or none. The client applies an observed edit at that moment (its animation) and the rest at the end of
    the operation.
  - This is one state transition with timing attached, never two mutations.
  - No new counter: transport sequence, inner event cursor and generation keep their roles (agent map, sections 2–3).
- **Observation is unchanged:** `WorldUpdate.entered` still replaces only the seat's knowledge and never deletes
  structure. The structure is a separate store.

### 4. Display regions: authored in the kit and prefabs, carried by the cold world

- **The record:** `DisplayRegion`:
  - a stable authored id;
  - kind: building, storey or room;
  - parent;
  - footprint cells (exact XYZ, split levels allowed);
  - vertical extent;
  - member references: boundary and cover objects (walls, roof slabs by position), openings, stairwells and
    connector ids;
  - partial membership where a wall or roof spans regions.
- **No room on actors, no room events, no flood fill.** An outdoor support has no region.
- **The source:**
  - `Site` gains a region scope used by `lined_house`, `plain_room` and direct `room`/`deck`/`roof` calls;
  - each building records its storeys and rooms with the cells and pieces it builds;
  - `build` resolves labels to the runtime uuids it already returns.
  - Kit gaps to close: the spiral returns no uuid, a window records only its wall, a bridge records only one body.
- **The carrier:** `WorldInitializedEvent.regions` (authored map data) → `WorldFacts.regions` → `structure.regions`.
  - Regions keep their identity when a door opens or a wall breaks; the member objects carry the edit.
  - A map-authoring edit may replace a region explicitly.
  - References are cells and object uuids. A replaced tile changes uuid but not cell.
- **Older maps** (xyz buildings, the showdown) keep no regions until authored; their probe names are not
  membership.

### 5. Policy: complete availability, presentation by the client

The backend sends the complete structure. Proposed client presentation, BG3-like:
- exterior architecture is drawn;
- a region of kind room or storey stays concealed until any of its cells is in the seat's own knowledge (the
  exploration record is the client's observed cells; the server keeps only digests);
- an unseen edit updates the complete map at once, and whether a remembered view shows it is the client's choice;
- no history subsystem.

### 6. Replay and the map-making app

- **Replay:** structure and edits ride the existing initialization and operation records, so the spools, the
  objective log and `replay_game_log` carry them unchanged in kind. Studio restores the historical structure from
  the recording, never from current map definitions. Old recordings keep their knowledge limitation.
- **Map documents:** snapshot plus regions is a complete map document. `export_world_authoring` writes it to a
  file from any built map. A future editor loads and saves the same records, and the engine builds from them.

## Cost (measured on Saltstep, before the player wire's look de-duplication and columns)

| Measure | Value |
|---|---|
| Content | 946 tiles, 649 objects (about 537 architecture), 27 connectors |
| Projection | 38 ms |
| Complete cold world, verbose JSON | 1.97 MB, 91 kB gzipped |
| Tiles plus architecture | 1.73 MB, 76 kB gzipped |

To measure after building: the real initialization bytes and the client's preparation time, on Saltstep and the
XYZ buildings map.

## Steps

1. **Membership:** the `architecture` fact set by its builders, and the connector projection fix. Tests per kind,
   including the ambiguous cases.
2. **Snapshot** in initialization from `SessionProjection.world`. Test: snapshot equals the architecture selection
   of the cold world at the startup cut.
3. **Edits** per operation for every seat, with occurrence timing. Tests:
   - a door opened by an unobserved actor reaches every seat as an edit and changes nothing on the observation path;
   - the boundary: the snapshot plus edits 1..n equals the selection after n, for every n, across a reconnect.
4. **Regions** in the kit and prefabs, carried by the cold world. Example: a new opus map with two buildings, two
   storeys each, a timber and a spiral stair, an opening, and a flight landing on a roof terrace. Tests: membership
   and an edit that keeps identity.
5. **Replay:** `replay_game_log` regenerates identical structure. An Studio-style restore at operation k equals the
   live selection at k.
6. **Cost:** initialization bytes and preparation, base against new.
7. **Schema 33** (with the stair layout and ceilings if approved by then): SDKs, fold vectors, a client handoff.

## Reviewers (AGENTS.md)

- **Anti-slop:**
  - one world fold (`SessionProjection.world`), no second simulation or omniscient replay;
  - no new counters or connections;
  - no flood-filled rooms and no per-field gates;
  - the membership is the builders' explicit fact, not a heuristic;
  - concealment explicitly out (the human).
- **Anti-OOP:** records (`DisplayRegion`, the structure block) and plain selection functions over `WorldFacts`;
  no new classes with behaviour.
- **Plan tracker:** a sub-agent checks each step against this plan.
