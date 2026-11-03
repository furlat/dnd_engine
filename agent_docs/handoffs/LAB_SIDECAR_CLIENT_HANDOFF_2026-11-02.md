# Client handoff: the lab sidecar and its export (2 November)

- **Answers:** `NDClientGodot-refactor/agent_docs/CLIENT_TO_BACKEND_LAB_SIDECAR_2026-11-02.md` (your 18:12 revision).
- **Branch:** `opus/lab-sidecar` (from schema 33, `913b3f3b29` and the Saltstep crypt).
- **Plan:** `agent_docs/plans/LAB_SIDECAR_SCOPE_2026-11-02.md`.
- **Protocol:** the player schema is unchanged: 33, digest `736991f6712931c73d4d6f1d97be8c66fb24d7059ee288b6c90a34875d9018ee`.
  The sidecar has its own schema, `sdk/protocol/lab-sidecar-v1.schema.json`, and both SDKs decode it.

## 1. How it answers: play's code, no session

- **The spectator:** the sidecar builds the map with no game session and runs play's own projection for an audience
  with no creature. Every change runs play's operation path, so an edit's after-values are the rows play publishes
  for the same change, and the world is play's fold.
- **The probe:** a viewpoint with no body (the human: "a probe that can query sensory with specific
  range/darkvision/movement/fly etc"). Nothing is placed, nothing occupies a cell, and nobody sees it.
  - **Sight:** runs play's own sight and light view; a creature's sight now runs the same function.
  - **Checked:** on Saltstep, at four positions on four levels, a probe sees exactly the cells, with the same light,
    that a creature with the same senses publishes.
  - **Paths:** play's own path search.

## 2. Running it

    OPUS_MAP=dnd/maps/opus/regions_lab.py python -m server.lab --battlefield battlefield.xyz_test_map
    OPUS_MAP=... python -m server.lab --battlefield battlefield.xyz_test_map --export map.json   # the export, then exit

- **Choosing a map:** any battlefield id works. An opus map is `battlefield.xyz_test_map` with `OPUS_MAP` set
  before the process starts, as the server reads it. Restart the process to reload the map.
- **Lines:**
  - in: `{"id": n, "request": {"op": ...}}`;
  - out: `{"id": n, "map": "<battlefield id>: <name>", "revision": r, "request": {...}, "ok": true, "result": ...}`,
    or the same with `"ok": false, "error": "..."`.
  - **Revisions:** `revision` counts accepted changes in the order sent; a refused change does not count. Use it
    to drop late replies.
  - **Errors:** a line that is not a request gets `"id": null`.
  - **Output:** engine output goes to stderr, so stdout carries replies only.

## 3. Decoding with the SDKs

- **Calls:**
  - TypeScript: `decodeLab<Lab.Reply>('Reply', bytes)`, `decodeLab<Lab.MapExport>('MapExport', bytes)`; the types
    are in the `Lab` namespace (`lab.generated.ts`).
  - Python: `dnd_player.transport.decode_lab('Reply', raw)`; `lab_contracts.py` holds the TypedDicts.
- **Nested rows:** `StructureRows`, `StructureObject` and `PlayerWorld` are the player API's own rows, and also
  validate with `validate('StructureRows', ...)`.
- **Golden lines** from a real sidecar on `regions_lab` are in `sdk/protocol/lab-vectors/` (requests, replies and
  an export). `devtools/lab_vectors.py` rewrites them.

## 4. Requests

| `op` | Fields | `result` |
|---|---|---|
| `export` | none | `MapExport`, the snapshot as it stands (section 5) |
| `sight` | `probe` | `Seen.cells`: each visible support with its effective light |
| `path` | `probe`, `waypoints` | `Route`: `reachable` and `steps` (position, `mode`, `connector`, `connector_id`) |
| `light_add` | `light` (your id), `position`, `bright_feet`, `dim_feet`, `very_bright_feet`, `height_feet`, `anchor`, `appearance` | `Changed` |
| `light_move`, `light_remove` | `light`, (`position`) | `Changed` |
| `tile_set`, `tile_remove` | `position`, (`surface`, `default_light`) | `Changed` |
| `wall_place`, `door_place`, `window_place` | `position`, `side`, and a `kit`, `item` or `family` (as the opus kit builds them) | `Changed`, with `placed` uuids |
| `item_remove`, `item_destroy` | `item` | `Changed` |
| `object_open` | `item`, `open` | `Changed`: a door or a lidded container (a chest), by its own rule |
| `object_light` | `item`, `lit` | `Changed`: a wall or standing torch, by its own rule |

- **A probe** carries:
  - a `position`;
  - `senses` (`SenseMode` rows: Darkvision, Devils Sight, Truesight, Blindsight, Tremorsense, with ranges in feet);
  - `sight_range_cells`, by default 80: an encounter creature's reach;
  - `ordinary_sight`;
  - `movement` (`walk`, `fly`, `swim`, `burrow`: the engine's modes) and `movement_feet`, the budget one route
    spends. A flier needs a budget, as in play.
- **`Changed`:** a change replies with accepted after-values, in the export's format:
  - `structure`: the structure rows it changed. These are play's own rows for the change, the last row per record,
    with no lineage timing, as you asked.
  - `tiles_removed`, `objects_removed`, `connectors_removed`: removals by key;
  - `objects`: the named object as it now is when it is not structure, such as a chest's lid or a torch's flame;
  - `light`: the cells whose light changed, at their light now;
  - `cells`: the cells the changed structure stands on, where sight may differ, so ask again;
  - `placed`: what an edit placed.
- **Refusals:** a refused change replies with `ok: false`, for example a held-shut door, or a wall asked to open.
- **Regions** stay stable across edits, doors and destruction.
- **Lab lights only:** `light_move` and `light_remove` act on lights the lab added. An authored torch belongs to its
  object; use `object_light`.

## 5. The export (`MapExport`)

- **`world`:** the `PlayerWorld`.
- **`structure`:** the complete schema 33 `StructureRows`, from `structure_snapshot`, with regions and lookups.
- **`objects`:** every nonstructural object as a `StructureObject` row (look, state with its lights, and placement).
  Residues and concealment are per seat and not in it.
- **`connectors`:** the connectors those objects carry.
- **`lights`:** every lit emitter: id, anchor, `lab_id` (yours, for a lab light), position, base height, emission
  height, `lit`, appearance (`torch` or `neutral`) and the three ranges. An unlit torch is an object whose state
  says so.
- **`tile_light`:** each tile's default and resolved light. The engine has no map-wide ambient level: the tiles'
  default light is the map's setting.
- **Colour:** the engine has none. Resolve it from the fixture's appearance by anchor, as you proposed.

## 6. Measured (Saltstep, under load, one 100-step route across three levels)

| Request | Median | Worst | First ten → last ten steps |
|---|---|---|---|
| `sight` (darkvision, 80-cell reach) | 1.3 ms | 24.9 ms (one spike) | 2.5 → 1.2 ms |
| `light_move` (play's capture included) | 0.8 ms | 2.7 ms | 1.6 → 0.8 ms |

No drift as the history grows.

## 7. Not yet, with the reason (the plan's section 9 asks the human)

- **Sight contacts:** your request also asks for the actor and item contacts a seat there would perceive. Contacts
  read a perceiver's passive perception and knowledge, and a probe has neither yet. Until then, the objects on the
  visible cells are in your export.
- **`region(change)`:** regions are authored data, written once at initialization. Editing them goes with the
  save format.
- **`ambient(level)`:** the engine has per-tile default light and sunlight sources, but no ambient level.
- **Mover capabilities:** one mode per search. Climbing is not a mode, and per-mode speeds belong to a creature.
- **Path stop reasons:** play's search answers reachable or not. Ladders, ropes and lifts are taken only by an
  action, never on a walking path. A walk does not open a closed door.
- **Repair, and lever and device actions:** there is no repair in the engine. Levers and devices are creature
  actions with no seat-free call yet.
- **Saving a playable map (section 3), tiling intent (section 4), and actor preview records.**

## 8. Doors and destruction (3 November)

Answers `NDClientGodot-refactor/agent_docs/CLIENT_TO_BACKEND_LAB_DESTRUCTION_2026-11-03.md`, both revisions.

- **"<uuid> is not an item" is the lab's second process.** `probe.start_sidecar()` (`lab/probe.gd:65`) always starts a
  new `Sidecar`. `lab/lab.gd:263` calls it after `probe.sidecar = live_sidecar`, so when a probe start is given, edits
  go to a second build whose ids differ from the export's (ids are fresh per build).
  - **Fix on your side:** reuse `probe.sidecar` when it is valid.
  - **Checked:** with one process, every fixture is accepted on Saltstep: the belfry door opens, the F8 wall and the
    felled log are destroyed, and the standing torch goes out.
  - **To catch it next time:** every reply and the export carry `build`, the process's build id. Compare it with
    your export's.
- **Every placed object:**
  - `object_open` covers doors and lidded containers; `object_light` covers wall and standing torches;
    `item_destroy`, `item_remove` and the new `item_damage` cover everything.
  - **Refusals name their rule:** "is already destroyed", "is not destroyed by its rule", "has no hit points to
    damage", "does not open", "is not a torch", "is not an item of this world".
- **Partial damage:** `item_damage` (`item`, `amount`, `damage_type`) runs the item's own hit points, then its
  destruction. The reply's object row carries `current_hit_points` and `integrity`. The engine's stages are intact
  and destroyed, with a remnant or wreck where the item has one. A finite wall's `removed_bands` change is an
  authoring edit, not exposed yet.
- **Tiles:** removal is the rule; a tile has no destroyed state or debris.
  - `tile_remove` is refused on a cell with no tile.
  - It is refused on a tile something stands on, and the refusal names those objects (house A's (8,11,8) holds a
    long bench and a fence). Remove or destroy them first; nothing falls by itself.
- **The cascade in `Changed`:**
  - `structure` rows, as before;
  - `objects`: the named object whole, structure or not, with hit points and lights;
  - `light`: every cell whose light changed;
  - `lights` / `lights_removed`: emitters added or changed, and emitters gone (a torch put out or destroyed);
  - `cells` and the removals, as before.
  - **Neighbours:** joins and linings are drawn from neighbours' rows, which a destruction does not change (the
    joinery rule), so no neighbour rows come.
  - **Connectors:** walls and doors are edges, not connectors, so opening or breaking one changes the edge and adds
    no connector.
- **Paths after a change:** `path` reads the live grid. The walk from (17,15,6) to (24,20,4) is unreachable while the
  belfry door is shut and reachable (9 steps) once it is open. Each step now carries `elevation_feet`.
- **Flight with height (your section 6):** flight follows the human's rule for this engine: "no air positions,
  mid-air stops; flight = can I see it, no glass or force wall between, and enough movement".
  - A flight lands on a free support it can see within budget, at that support's real height.
  - It never stops in the air: (17,15,7) and (17,15,12) have no support, and the reply now says so.
  - (25,3,2) is not in sight from (17,15,6): chain waypoints through landings in sight.
- **Jump (your section 6):** `jump` (`probe`, `to`, `distance_feet`) applies play's jump landing rule for no creature.
  The landing must be within the distance (support distance, as `Jump` measures it) and reached clear by the
  transfer (`transfer_clear`, as `Jump` checks at take-off).
  - **Reply:** take-off and landing with their heights, and `drop_feet`; play applies fall damage for it.
  - **A landing with something on it is not free:** (19,15,6) holds a stone bench.
  - **Strength:** pass the distance; the creature's formula stays with the creature.
- **Speed (Saltstep, 100 changes each, in process):**

| Change | Median | Worst | First ten → last ten |
|---|---|---|---|
| `object_open` (belfry door, open/close) | 5.3 ms | 8.2 ms | 5.8 → 5.0 ms |
| `item_destroy` (100 walls) | 5.3 ms | 10.3 ms | 5.5 → 5.6 ms |
| `tile_remove` (94 free roof slabs, all there are) | 4.9 ms | 7.9 ms | 5.6 → 4.9 ms |

No growth over a session.
