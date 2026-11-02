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
