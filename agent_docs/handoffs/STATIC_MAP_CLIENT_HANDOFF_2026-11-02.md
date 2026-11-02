# Client handoff: the static map, schema 33 (2 November)

- **Branch:** `opus/static-map-endpoint`.
- **Plan:** `agent_docs/plans/STATIC_MAP_ENDPOINT_SCOPE_2026-11-02.md`, with your two review rounds folded in.
- **Protocol:** player schema **33**, digest `736991f6712931c73d4d6f1d97be8c66fb24d7059ee288b6c90a34875d9018ee`. Both SDKs
  are regenerated; regenerate yours from `sdk/protocol/player-api-v1.schema.json`.
- No new endpoint, connection or counter: structure rides the initialization and operation records you already
  read.

## 1. The snapshot: `PlayerInitialization.structure` (`StructureRows`)

The complete structure at the startup cut, whatever the seat observes. Keep it in its own store:
`WorldUpdate.entered` never removes structure.

| Rows | Content |
|---|---|
| `tiles` (`StructureTile`) | `tile_uuid`, `position`, `look` (a `TileLook` id), `elevation_steps`, `surface_kind`, `slope_axis`. Light, conditions, residues and the optics flags stay on the observation path |
| `tile_looks` | the `TileLook` rows those ids name (surface with roof and appearance, name) |
| `objects` (`StructureObject`) | every architecture object: `look` (`ObjectLook`), `placement` (`ObjectPlacement`, with `removed_bands`), `state` (`ObjectState` with name, visual name, map char, `boundary_structure` id, `is_open`, `is_pickable`, `integrity`, remnant, `destruction_outcome`, `face_appearances`; no lights, effects, residues, hit points or stack) |
| `boundary_structures` | the `BoundaryStructureStatic` rows the objects name |
| `connectors` | every structural connector (`WorldConnectorState`, now with `owner_uuid`, `flight_run_cells`, `structural`) |
| `regions` (`DisplayRegion`) | the authored buildings, storeys and rooms (section 4) |

- **Architecture** is set by the builders: walls, cliffs, embankments, retaining walls, doors, fences, window walls
  and inserts, cage bars, arches, abutments, door frames, stair flight bodies, beams, skylight, waterfall ribbon,
  shaped walls, fixed ladders.
- **Not architecture:** props, containers (the wardrobe and its back), spell walls, trap hardware and loot.
- **A connector is structural when its owner or frame is** (stair flight, fixed ladder, a window or door frame),
  or when its builder flagged it (spirals, the catalog's rope and lift). The wardrobe passage stays observed with
  its cabinet. Every connector has one identity on both paths.

## 2. Changes: ordered, inside each operation

- **`PlayerLineage.structure_changes`:** the structure's changes at that group's facts, in fact order.
  - Each `StructureChange` carries `rows` (records whole, plus any tile looks or boundary structures new to you)
    and `tiles_removed`, `objects_removed`, `connectors_removed` (by key).
  - A door opened and closed in one operation is two changes.
- **Display admission:**
  - **When it applies:** a change applies before the lineage's world update `at_update`, or *with* it when
    `observed` (that update shows the same record: animate it). `at_update == len(world_updates)` means at the
    lineage's end.
  - **Carried changes:** a group that gave you no lineage passes its changes to your next lineage, at 0.
    `PlayerUpdate.structure_changes` holds the ones still pending at the operation's end: apply them at its
    settlement.
  - **The guarantee:** a hidden change always lands before any later observed change or discovery. A wall you
    discover is never shown in its old shape.
- **A seat that observed nothing still gets an operation when the structure changed.**

## 3. The game and the feed are separate (the human's rule)

- **Gameplay** (sight, choices, line of sight, movement) reads the engine's world, never the feed.
- **Every seat's stream carries it, AI seats included:** the human judged it fair that all have this god-like
  data, so there is no separate endpoint.
- **The backend's own agents don't fold it.** The native AI and Monty: the reference fold takes it only with
  `structure=True`, and Monty drops it from every record it keeps.
- **Your client holds the complete map, as a BG3 client does.** What you draw of an unseen change is your
  presentation policy.

## 4. Display regions

- **The record:** `DisplayRegion`:
  - `region_id` and `kind` (building, storey, room), with `parent_id`;
  - `cells`: footprint supports, exact XYZ;
  - `base_height_steps` to `top_height_steps`: a room's or storey's top is its ceiling, the lowest support (or a
    cavern's rock) above its floor over its footprint (the next floor, or the roof of a tall room); open sky gives
    one storey; a storey or building reaches at least its rooms' tops;
  - `members`: walls, doors, window parts, stair and bridge bodies, a cavern's rock faces, by uuid (one member
    may appear in several regions);
  - `roof_cells`: a building's roof slabs; a room lists the slabs over its footprint (its stairwells included),
    above its floor, so a roof spanning several rooms is in each and a selected room's cover can be cut. A
    cavern's cover is the ground over it (the street, the court, the belfry floor): cut it to show the crypt;
  - `openings`: stairwells and hatches, and any authored floor cell with no support (the crypt stair's well
    through the Saltstep belfry's ground floor);
  - `connectors`: authored ids. Join them to the structure's connectors through `WorldConnectorState.authored_id`;
    the structure keys connectors by `connector_uuid`.
- No flood fill, no room on actors, no room events; an outdoor support has no region.
- **Identity is stable:** a door opening or a wall breaking edits the member, not the region.
- **Authored on:** Saltstep (with the crypt: building `crypt`, storeys `crypt.cave` at 0, `crypt.halls` at −2 with
  the stair hall, crypt hall, two passages, vault and ossuary, and `crypt.tower`, the shaft from −2 up to the belfry
  floor), the house lab and the new `regions_lab` (two buildings, two storeys each, a timber and
  a spiral stair, a doorway, a flight to a roof terrace). Start the renderer on `regions_lab`: the older XYZ test
  map has no regions yet.

## 5. Known limits, by decision

- **Concealment is deferred** (the human): a secret door appears as itself in the structure.
- **Room discovery, storey selection and occlusion** are yours to keep separate. Seeing one landing should reveal
  that room, not the storey.
- **The structure export is a document foundation, not an editor round trip** (`devtools/export_world_authoring.py`).

## Cost (measured)

| Map | Content | Wire size | Server build | Decode and fold |
|---|---|---|---|---|
| Saltstep (with the crypt) | 1,044 tiles, 705 objects, 35 connectors, 32 regions | 538 kB JSON, 70 kB gzip | 15 ms | 6 ms |
| XYZ buildings | 1,382 tiles, 260 objects, 10 connectors | 324 kB JSON, 47 kB gzip | 10 ms | 3 ms |

## Acceptance

1. Saltstep's initialization carries the whole town's structure, with its regions, before you have seen most of
   it.
2. A door opened out of every seat's sight arrives as an unobserved change, and your observed state of it is
   unchanged.
3. A door opened and closed in one operation shows both states in order when you see it.
4. A broken door carries its `destruction_outcome`.
5. Reconnecting rebuilds the same structure from the initialization and the operations.
