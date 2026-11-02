# Scope: the lab sidecar (2 November)

- **Request:** the client's `NDClientGodot-refactor/agent_docs/CLIENT_TO_BACKEND_LAB_SIDECAR_2026-11-02.md`. The new
  renderer's Geometry Lab, which grows into the map editor, has no game session; it asks the backend for the
  map, sight with light, paths, light edits and structure edits, from a local process that holds one map.
- **The human's words:** "proceed implementing those features in a way that can help the client then we can even
  use those request as a way to improve more locally things". Away mode: backend questions are decided here and
  recorded; product questions wait in section 9.
- **The human, on viewers:** "it should more be a probe that can query sensory with specific
  range/darkvision/movement/fly etc and see what it would be seen from that perspective". A first draft placed a
  real creature per viewer. That was wrong: a body occupies a cell, blocks the paths asked about and is seen by
  other viewers, and it measured 45 ms per step on Saltstep, mostly move events and the body's own path rebuild.
- **Branch:** `opus/lab-sidecar`, from `e8f66c29de` (schema 33, the Saltstep crypt regions).

- **The client's revision (18:12, commit `850e24d77` in NDClientGodot-refactor):** every reply names its inputs
  (the map, an accepted-change revision, the request); `sight` instead of `fov`; paths through waypoints with
  the mover's real capabilities; lights with an anchor, an emission height and three ranges; edits reply with
  accepted after-values, not `StructureChange` lineage indices; `region(change)`; export connectors of
  nonstructural objects. Section 4 follows it; what it cannot follow yet is in section 9.

## 1. The rule: the lab asks play's code, never a copy

Every answer comes from the code play runs: the same build, sight, light, path search, capture, world fold and
structure projection. The sidecar adds no rule. Where play's code was shaped around a creature or a session, this
work makes the part the lab needs public and play keeps calling it (one path).

## 2. What exists (found, with file references)

| Need | Play's code | Gap |
|---|---|---|
| Build a map with no session | `reset_engine_runtime`, `build_battlefield(id)`; opus maps through `OPUS_MAP` and `battlefield.xyz_test_map` | none |
| The world and structure as play projects them | `initialize_recorded_audiences` (`dnd/player/application.py`) starts each audience's projection and returns its `PlayerInitialization`, structure snapshot included. `capture_recorded_operation` captures an operation's roots (`capture_context`, `capture_lineages`) and runs `project_lineages`, which folds the session world and gives every seat its `StructureChange` rows. Neither needs a game session; an audience may have observers and no creature | an operation's roots are found inside the session's `_operation` (`dnd/player/session.py`) |
| Sight with light and senses | `SpatialSensesSystem` (`dnd/blocks/sensory.py`) over `dnd/core/view.py`: per observer and plane, `_sight_scope` reads the creature (position, sense modes, sight range, visual access, ordinary sight), then `_wall_fov_routes` and `_view` build its optical rows with their effective light, which is what it publishes | the scope and the view hold the creature itself, though the view uses it only as a cache key |
| Lights | `GridMap.add_light_source` (anchor optional), `move_light_source` (what a carried torch calls), `remove_light_source`, `light_source_rows()` (active emitters); a `LIGHT_CHANGED` fact names each cell whose resolved light changed (`light_level_map`) | no colour field; no ambient level |
| Paths | `GridMap.compute_paths` (walking or flying, no entity needed); `route` and `route_connector_commands` in `dnd/core/navigation.py` | one mode per search; no reason for stopping; ladders only through the traverse action |
| Edits | `dnd/world_authoring.py` (`set_world_tile`, `remove_world_tile`, `place_world_item`, `remove_world_item`); a window is an assembly (`place_window`: wall and insert); doors open and close; `BaseItem.destroy` | no repair |
| Rows | `StructureRows`, `ObjectLook`, `ObjectState`, `ObjectPlacement`, `PlayerWorld`, `StructureChange`: every one has a `$defs` entry, which both SDKs decode by name (`decode('StructureRows', …)`) | lights have no seat-free row |

## 3. Shape

- **Package `server/lab/`** (an empty `__init__.py`; nothing imports it):
  - `model.py`: the requests (one closed pydantic union on `op`), the replies and the export document;
  - `lab.py`: the `Lab` record and one function per request;
  - `__main__.py`: `python -m server.lab --battlefield <id> [--export <path>]`.
- **`Lab` is play's records, held:** the spectator audience's `AudienceRuntime` (its projection state, the capture
  checkpoint, the session projection with the folded world), the content catalog, the initialization, and the
  lab-added lights by the client's ids. No methods, no wrappers; uuids, never engine handles.
- **Dispatch:** one `match` on the request type in `__main__`. Every edit kind is its own `op`.
- **Transport:** JSON lines over stdin and stdout. Engine prints go to stderr (`contextlib.redirect_stdout`, as the
  worker does), so stdout carries replies only. A change that fails partway is still captured, so the spectator
  never skips a published fact.
- **Choosing a map:** `--battlefield <id>`, with `OPUS_MAP=<file>` in the environment and `battlefield.xyz_test_map`
  for an opus map, exactly as the server does (the catalog reads `OPUS_MAP` at import). Restarting reloads the map.
- **Encoding and decoding:** the export and the replies are pydantic JSON; their nested rows are the protocol's own
  types. The sidecar publishes its own schema, `sdk/protocol/lab-sidecar-v1.schema.json`, generated from its
  models with the protocol rows they nest, and both SDKs get generated types and a decoder by name for it (the
  human: "we need a proper sdk lol if we update things"; a side agent flagged that the wrapper, lights, sight and
  path replies would otherwise be hand-parsed). The player schema stays at 33 with its digest unchanged, so play's
  clients and servers are not re-pinned for a lab-only interface.
- **Lines:** `{"id": n, "request": {"op": ...}}` in; `{"id": n, "ok": true, "result": ...}` or `{"id": n, "ok":
  false, "error": ...}` out (`id` is null for a line that is not a request).

## 4. Requests

- **The spectator:** at start, the lab builds the map, installs the content system as the worker does, and starts
  play's projection for one audience with an observer id and no creature (`initialize_recorded_audiences`). Every
  request that changes the world then runs play's operation path over its own interval: its roots (the public
  `operation_roots`, section 5), `capture_recorded_operation`, and the spectator's `PlayerUpdate`. Its structure
  changes are play's rows by construction, and the session world is play's fold.
- **`export` / `snapshot`** (one function; `--export <path>` writes it once and exits). It returns:
  - `world` (`PlayerWorld`);
  - `structure` (`StructureRows`: `structure_snapshot` of the session world, regions included; at startup this is
    the initialization's own);
  - `objects`: every object that is not structure, with its `look`, `state` (its lights included) and `placement`,
    built by the code that builds structure rows (a shared `presented_object`, which `structure_object` strips).
    Residues and concealment are per seat and not in it;
  - `connectors`: the connectors nonstructural objects carry (a wardrobe's passage);
  - `lights`: every emitter, from `GridMap.light_source_rows()` and the new public `GridMap.light_source(uuid)`: its
    id, anchor, position, base height, emission height, lit, appearance (`torch` or `neutral`: the engine has no
    colour) and three radii. An unlit torch is an object whose state says it is not lit;
  - `tile_light`: each tile's default and resolved light, from the session world.
- **A probe** is data: a position, sense modes (`SenseMode` rows: darkvision, devil's sight, truesight,
  blindsight, tremorsense and their ranges), a sight range in cells (the human named it: "range"; by default an
  encounter creature's, `PERCEPTION_REACH_CELLS`, 80, which the encounter assembler now names), ordinary sight,
  a movement mode (walk or fly) and a movement budget in feet. It has no body: nothing is placed, nothing occupies
  a cell, nobody sees it.
- **`sight(probe)`:** each visible support with its effective light, by play's own view (section 5). Contacts are
  not in it yet (section 9).
- **`path(probe, waypoints)`:** `compute_paths` from the probe's position through each waypoint in turn, with its
  mode (walk, fly, swim, burrow: the engine's) and one budget the legs spend (`budget_feet / 5`, as play converts
  it), and no requester. Reply: each step's position, its mode (the probe's, or the connector's kind when the step
  takes one) and the connector (uuid and authored id; its walk path is in the export's connector row), or
  `reachable: false` with the steps so far. Play's search gives no reason for stopping (section 9).
- **`light_add(id, position, bright, dim, very_bright, height, anchor, appearance)`, `light_move(id, position)`,
  `light_remove(id)`:** the grid's own calls, for lab-added lights only (an authored torch belongs to its object);
  an anchored light follows its anchor; `light_move` is what a carried torch does on every step. Reply: the cells
  the interval's light facts name (`operation_light`, beside `operation_roots`), with their light now.
- **Every reply names its inputs:** the loaded map, the revision (one more per accepted change, in the order sent;
  a refused change does not count) and the request.
- **Edits, one op each:** `tile_set`, `tile_remove` (`set_world_tile`, `remove_world_tile`); `wall_place`,
  `door_place` (`place_world_item` with the kit's builders); `window_place` (`place_window`); `item_remove`
  (`remove_world_item`); `item_destroy`. The uuid-to-item lookup is one `dnd` function (`world_item`), so
  `server.lab` has no type checks.
- **Interacting with objects** (the human: "lab should allow opening/closing interacting with objects as well"):
  `object_open` (a door or a lidded container: `set_world_item_open`) and `object_light` (a wall or standing torch:
  `set_world_item_lit`). Both are rooted as authored edits in `dnd/world_authoring.py` and run the object's own
  rule, the one play's sensors use without a creature (`request_open`, `set_open`, `light`, `put_out`): a held-shut
  door stays closed and the reply says it refused. Pulling a lever, activating a device and looting are creature
  actions (section 9).
- **Every change replies with** accepted after-values in the export's format: the structure rows it changed (play's
  own rows from the spectator's update, each record's last, with removals by key; no lineage timing outside an
  operation), the named object as it now is when it is not structure (a chest's lid, a torch's flame), the cells
  whose light changed, the cells the changed structure stands on (sight there may differ: ask again), and what an
  edit placed.
- **Regions do not change on an edit** (play writes them only at initialization; section 9).

## 5. Local improvements this work makes

- **`operation_roots(start, end)`** (`dnd/player/session.py`): an interval's terminal root versions in completion order,
  taken out of `_operation`, which calls it.
- **`presented_object`** (`dnd/player/structure.py`): an object's look, state and placement, shared by the structure
  rows and the export's objects.
- **Sight from a viewpoint, not a creature** (`dnd/blocks/sensory.py`, `dnd/types/senses.py`):
  - `SightProbe`, a frozen record of what an observer's sight reads: origin, sense ranges, sight range, visual
    access, ordinary sight.
  - Scopes and views carry a viewpoint key (a uuid) instead of the creature object. A creature's scope is built
    from the probe read off the creature (`_observer_probe`), with its uuid as the key, once per settlement
    instead of once per plane.
  - The creature stages (contacts, concealment, publication) look the creature and its senses up by that key.
  - `SpatialSensesSystem.probe_view(probe)` runs the same `_wall_fov_routes` and `_view` for every plane and
    returns each view's optical rows with their effective light, as a creature publishes them. It runs no
    contacts, keeps no field and publishes nothing.
  - Checked on Saltstep: at six positions on four levels, a probe with a creature's position and senses sees the
    creature's published cells exactly, with the same light; 2.0 ms per step against 45 ms for a placed creature.

Gaps found and not filled are listed in section 9.

## 6. Tests (HOW_TO_TEST: the boundary is the sidecar's requests and replies)

- **Export (`regions_lab`, Saltstep):** the structure is play's initialization structure; every world object that is
  not structure appears once in `objects`; the lights are the grid's emitters.
- **Edits keep the structure:** after placing a wall, opening and closing a door (two ordered changes), destroying a
  door and removing a tile, the initialization folded with every reply's changes (`reduce`, `structure=True`) is the
  session world's structure snapshot.
- **Probe and creature agree:** a probe with a creature's position and senses sees exactly the cells, with the same
  light, that the creature publishes.
- **Darkvision:** in Saltstep's dark crypt, a darkvision probe sees cells a probe without it does not.
- **Torch past a probe:** a light moved step by step past a probe in a dark place changes the cells it sees lit.
- **Path:** on `regions_lab`, a walk from inside the east house through two waypoints takes the spiral's connector
  (the buildings are not joined upstairs, and a walk does not open a closed door); a flier's path is a take-off
  and a landing.
- **Objects:** a chest opens and closes, a torch goes out and is relit (its light cells in the reply), a wall does
  not open and the revision does not count the refusal.
- **SDKs:** both decode every golden line and the export by name (`sdk/protocol/lab-vectors`, written by
  `devtools/lab_vectors.py` from a real sidecar), and refuse a line off the schema.
- **Process:** one subprocess test sends a few JSON lines and reads the replies.
- **Measured, not gated:** `fov` and `light_move` per step on Saltstep over a 100-step route (medians, worst, and
  whether the time drifts as the history grows). The numbers go into the handoff.

## 7. Out of scope

- Saving an edited map (the client's section 3).
- Tiling intent (the client's section 4: they send the mapping first).
- Characters' actor rows.
- Ambient level, light colour, repair and path stop reasons (section 9).

## 8. Reviewers

- **Anti-slop reviewer** (round 1 folded in: the fold is play's operation path, not an interval re-fold; edit ops
  named by their real calls; light cells read from the facts; dropped options; regions on edit moved to section 9):
  every function answers a request or is play's code made public. No second sight, light, path or fold rule; no
  option nobody asked for; no defensive layers; no checksums.
- **Anti-OOP reviewer** (round 1 folded in: `Lab` holds play's records, one op per edit, the item lookup in `dnd`,
  `OPUS_MAP` only from the environment, `redirect_stdout`): `Lab` is data and the requests are functions; no class
  hierarchy, no request objects with behaviour, no manager or registry classes. Imports follow the DAG; no late
  imports, no `TYPE_CHECKING`, no `getattr` tricks.
- **Plan-adherence tracker:** checks the diff against this plan at each milestone (export and FOV; path and lights;
  edits) and flags drift or time sunk into details.

## 9. For the human (product questions, batched)

- **Saving a map:** what is a map document? Play's maps are Python builders (the kit's pieces are code), and the
  XYZ JSON has no lights, regions or looks. The options are a document of the engine's built state, or of the
  kit's authored intent.
- **Ambient:** the engine has per-tile default light and sunlight sources, but no map-wide ambient level. The
  client's `ambient(level)` needs one.
- **Light colour:** the engine's lights have an appearance (torch or neutral), not a colour.
- **Paths:** the search returns reachable or not, with one mode per search. Ladders, ropes and lifts are taken only by
  the traverse action, never on a walking path.
- **Regions on edits:** play writes regions only at initialization. Should an editor's added tile or wall join a
  room?
- **Repair:** there is no repair in the engine.
- **Creature actions on objects:** pulling a lever, activating a device, looting and cooking exist only as actions a
  creature performs (a lever toggles inside `ToggleLeverAction`). Should the engine get seat-free calls for them, as
  doors, chests and torches have?
- **Sight contacts:** the client asks for the actor and item contacts a seat there would perceive. Contacts read a
  perceiver's passive perception and knowledge (hidden things, camouflage); a probe has neither. Proposal: the
  probe carries a passive perception and a faction, and the contact stage runs for a key like a creature's.
- **Region authoring (`region(change)`):** regions are authored data in the kit and written once at initialization.
  Editing them belongs with the save format (the first question).
- **Mover capabilities:** the engine's paths have one mode per search (walk, fly, swim, burrow); climbing is not a
  mode, and per-mode speeds are a creature's.
- **Colour (the client asks which):** the engine has none; resolve it from the fixture's appearance by anchor, as
  the client proposes.
- **History in a long lab session:** play retires settled history by the encounter's turn; the lab has no turn and
  keeps its history (measured in section 6).
