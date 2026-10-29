# XYZ migration: client handoff

Backend branch: **`feature/xyz3d`**. The 29 October code checkpoint was
**`5eced7ad47`**; the 30 October direct-flight correction described below is also included.
Repository: `/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`.
The former XYZ worktree is preserved, detached at `d6b1a9b9c8`.

The backend now supports multiple playable floors at the same XY, through the
normal session, Choices, Preview, commands and replication interfaces. The
Python and TypeScript SDKs and shared fold examples have been migrated. Godot
has not been edited or qualified by this backend work.

The human stopped the broad performance work, then authorized the narrow
30 October direct-flight correction. This handoff delivers the
implemented contract for client integration; it does not claim that the
remaining performance failures have been fixed or waived.
Measured costs, remaining limitations and explicitly qualified hypotheses are
in [XYZ_SLOWDOWNS_AND_LIMITATIONS_2026-10-29.md](XYZ_SLOWDOWNS_AND_LIMITATIONS_2026-10-29.md).

## Version and source files

| Contract | Version |
| --- | --- |
| Transport protocol | 1 |
| Player schema | **25** |
| PlayerSequence archive | 10 |
| RecordedSequence archive | 8 |
| Objective LogHeader | 2 |

Use the identity in [protocol-identity.json](../sdk/protocol/protocol-identity.json)
together with [the generated schema](../sdk/protocol/player-api-v1.schema.json).
Its current digest is
`d4a969b7a73ea45ba72d5dc0f88320533dfd1e439345379be9ede1a2221d27cd`.
The generated Python and TypeScript packages carry the same identity.
Schema-24 clients are rejected; keep the handshake check enabled and restart
the backend with the matching client build. Do not reinterpret old XY state as
XYZ by silently adding zero.

[openapi.json](../sdk/protocol/openapi.json) contains the existing HTTP routes
and envelopes. [field-ledger.json](../sdk/protocol/field-ledger.json) identifies
the owner of every public field. Historical XY examples later in the protocol
README describe older schemas; the current generated types and this handoff
take precedence.

Old objective logs are rejected before decoding their snapshots, with their
recorded code revision and matching-dependency guidance. Replay old logs under
that revision. This work adds no archive converter or live session migration.
Objective framing remains `DNDGAME\x01`.

## Position, height and sparse floors

- World positions are **`[x, y, z]`**, three exact integers. Tile dictionaries,
  actor positions, contacts, effects, route points, eligibility keys, selected
  aims and outgoing commands must preserve Z. `(4,7,0)` and `(4,7,2)` are two
  independent supports with independent Tile UUIDs.
- One Z step is **five feet**. The reference buildings use floors at Z=0, 2 and
  4: zero, ten and twenty feet. Z is elevation, not a storey ordinal.
- Only authored supports exist. Do not allocate air Tiles or select a single
  canonical floor for an entire XY column. Negative coordinates are valid.
- Planar masks, their origins and dimensions, map preview `origin`, cardinal
  directions and footprint offsets remain XY. Their owner supplies Z.
- Placement `base_height_steps` and `top_height_steps` are **absolute physical
  bounds**. Do not add the owning support's Z a second time. A wall or mounted
  object can have a canonical support below its physical base.
- Preserve published native orientation. The playground source's north/south
  labels were converted by the backend importer; do not apply that conversion
  again in the client.

## Fold updates across all planes

The existing `CellMask`, `CellValues` and `RowBits` encodings remain planar.
The enclosing records supply the floor:

| Owner | Plane record |
| --- | --- |
| `WorldUpdate.cell_planes` | `z`, `entered`, `tiles_unchanged`, `tile_columns`, `resolved_light` |
| `SensoryRows.cell_planes` | `z`, `cells`, `light_levels`, `hazards` |
| Effect footprints, patch masks and retired cells | `PlaneMask {z, cells}` |

Planes are unique and ordered by increasing Z. Within a plane, preserve the
existing X/Y cell order and least-significant-bit-first packing. Empty plane
batches are omitted. `TileColumns` no longer has a separate elevation column;
its owning plane is the elevation. Scalar position-bearing rows are XYZ.

Apply these fold rules:

1. Collect entered **XYZ** cells from every plane and reset only those cells.
2. Apply each plane's tile and light fields to that plane.
3. Apply shared object, connector, identity and removal rows **once per update**.
   Replaying the whole WorldUpdate once per plane would repeat removals and
   erase unrelated floors.
4. Keep seen/remembered state, residues, effects and reconnect/journal keys in
   XYZ. A lower cell leaving view or being removed must not erase its upper
   counterpart.
5. Resolve sensory row references against the concatenation of this packet's
   plane cell tables in increasing Z. `RowBits` offsets are packet-local, not
   persistent floor slots. UUID-table references keep their existing meaning.

Backend reference owners are [world_reduction.py](../dnd/player/world_reduction.py)
and [reduction.py](../dnd/player/reduction.py). The shared
[fold-vectors](../sdk/protocol/fold-vectors) cover bodies, groups, world and
sensory state. In particular, port these unchanged expectations:

- [World w15](../sdk/protocol/fold-vectors/world/w15_removing_one_floor_preserves_the_other_at_the_same_xy.json):
  independent same-XY floors, removal and re-entry.
- [Sensory v9](../sdk/protocol/fold-vectors/sensory/v9_same_xy_cells_have_independent_visibility_and_light.json):
  independent visibility and lighting at the same XY.

For example, `(4,7,0)`, `(5,7,0)` and `(4,7,2)` pack as:

```json
[
  {"z":0,"cells":{"x0":4,"y0":7,"width":2,"height":1,"bits":"Aw=="}},
  {"z":2,"cells":{"x0":4,"y0":7,"width":1,"height":1,"bits":"AQ=="}}
]
```

## Selection, movement and rendering

Pick an exact support: either the rendered floor hit or an explicitly selected
viewing layer. Two visible supports at one XY must remain separately selectable.
Cutaways, transparency and hiding walls are presentation operations; they do
not change authoritative visibility, blockers or what the seat knows.

Use the existing Choices and Preview interfaces. Response-local position and
target references still refer to that response's tables; the entries now
contain XYZ. `ActionSelection.extra_target_positions` carries actual XYZ
triples. Preserve the discovery generation and existing stale-reference checks.
Draw Preview's admitted paths and costs instead of deriving cost from the
number of rendered segments.

**30 October flight correction:** flight offers one direct transfer to a
currently visible supported destination, within the remaining flight budget
and with free landing. Ordinary geometry reuses visibility; only transparent
BODY barriers and existing force/wind crossing rules get extra passage checks.
It no longer plans intermediate landings to go around obstacles. Visibility
changes refresh the result. This
uses the existing Choices, Preview, Move and route fields; no SDK/schema or
client interface change is needed. Walking's remembered-cell rules are unchanged.

Walking uses native stair/connector routes. Flying and jumping transfer between
existing floor positions: **actors never acquire a mid-air game position**.
An animation may interpolate, but must finish at the server's actual landing.
Falls, forced movement and Telekinesis likewise use the published result; do
not invent intermediate actor Tiles. General climbing is not implemented.

Choices can include `approach_routes` for currently perceived enemies when
the seat knows another floor. Each step's `position` is an index into the
same Choices `positions` table, and `cost_feet` is cumulative. The 120-foot
lookahead limits advice only. Missing or empty advice must not disable an
otherwise offered Move. Connector knowledge and ordinary command admission
remain authoritative.

Sight and light are supplied by the server. Sight uses shared 2D traversal plus
precomputed centre height limits, with six-foot creature samples. There is no
client ray solver to implement. Decks, holes, windows, doors and cliffs affect
the server's results; a visual cutaway does not make an opaque deck transparent
to the rules.

**Cross-floor AoE is deferred by the human.** Ordinary areas remain on their
own floor. Explicitly heighted walls/volumes keep their physical bands. Ranged
targeting, sight, light and support-to-support movement can cross floors. Do not
duplicate an ordinary AoE circle onto every visible floor in the client.

## Playable maps and assets

Use the normal catalog encounter selection:

| Encounter | Battlefield | Purpose |
| --- | --- | --- |
| `encounter.xyz_buildings` | `battlefield.xyz_buildings` | Reference facing buildings, 1,382 supports, 29 probes and ten native stair transfers |
| `encounter.xyz_exercise` | `battlefield.xyz_exercise` | Reference plus tower, jumping pads, floor holes, shaft and upper door/window cases |

The map preview has XY origin `(-14,-10)`, width 46, height 25 and
`default_floor_z=null`. **Null means only the listed supports exist.** Filling
the preview rectangle with a default floor would close the holes and invent
supports. Read the catalog/builders for current deployments and use Choices
for each actor's actual abilities.

The exercise adds tower supports at `(8,2,2)` and `(8,2,4)`, jump pads at
`(5,2,2)` and `(6,2,2)`, and removes supports at `(-2,3,4)`, `(-1,3,2)` and
`(-1,3,4)`. These give concrete upper/lower and through-hole checks without
changing the reference map. Source: [xyz_buildings.py](../dnd/maps/xyz_buildings.py).

The reference floor appearances are `triskelion.floor.red-wood-panelling-0`
and `fantasy.ground.a1`. Consume the authored appearance, not only its physical
base material. Keep the existing wall/door/window/stair asset selectors and
their orientation and physical-height data.

Two Triskelion limitations are lifted by native XYZ geometry:

- **Execution terrace / platform113:** lower supports remain playable beneath
  the sixteen upper deck supports at Z+2. Keep the existing deck/fascia/corner
  selectors. The complete source body is drawn from upper Tile Z minus two
  steps because its posts and joists are already present in the artwork.
- **Timber/stone bridges42/43:** banks are physical bodies below a walkable
  deck; the central span stays open underneath. Native geometry is implemented.
  Their proposed bridge art keys are deliberately omitted because those assets
  are not registered in the client. Import/register the producer delivery using
  the client's ASSETS.md before binding them. Do not turn individual art cuts
  into extra gameplay objects.

Exact selectors, dimensions and producer delivery locations are in the
[Triskelion content handoff](XYZ_TRISKELION_CONTENT_HANDOFF_2026-10-29.md).
The bridge fixture `dnd/maps/xyz_bridge.py` is a regression fixture, not a new
catalog encounter. Physical hatch115 remains unimplemented; closed artwork and
the existing magical Portal hatch do not imply a working physical hatch.
No new carrying/holding system or held-item rendering is part of this migration.

## Client acceptance and backend status

The client integration should demonstrate:

- Both same-XY floors survive folding, reconnect and journal replay, including
  removing/re-entering just one floor and keeping different light values.
- Upper and lower actors, objects, effects and destinations can be selected
  independently; emitted commands contain the chosen Z.
- The two catalog maps render at their actual heights, preserving holes and
  negative XY coordinates. Walls and mounted objects receive elevation once.
- Stairs, a floor-to-floor flight/jump, falling and a door/window change agree
  with server Preview and resulting state. Floor viewing controls do not grant
  hidden information.
- Terrace/bridge upper and lower spaces render independently, with bridge art
  registration handled separately from geometry.
- Existing flat-map play still works, and client fold/render costs are measured
  separately from server timings.

Evidence is qualified by source:

| Source | Verified result |
| --- | --- |
| `fda91f9ec3` | Full default suite: 8,190 passed, 21 expected failures; Python SDK: 115 passed; TypeScript build and 87 tests passed |
| `5eced7ad47` | Preserves the final optimization: skip secondary-target discovery when no extras are selected; affected session/Choices/allocation/spell tests: 34 passed, one expected failure |

The complete suite has not been rerun after that last small change. It changes
no wire fields. Spirit Guardians' regression fix is committed. Thirteen Gallery
faction/AI-on cases pass on the latest measured source, but the complete timing
matrix is unfinished. The failed complete-turn median remains 8.51 s versus
6.52 s at base; this failure remains open. The old full-map flight graph cost
about 456 ms; its first direct-flight replacement still cost 34.8 ms because it
retraced ordinary BODY geometry. The final visibility/exception correction
measures 3.64 ms for the actor's fresh 120-foot native query with visibility
already computed (661 reached supports; rule/output intentionally changed).
[Samples and validation](research/xyz_evidence_2026-10-28/review/flight-visibility-2026-10-30.json)
record 145 passing focused tests and distinguish native queries from client
costs. Jumping and forced displacement retain their prior strict BODY checks. Broader performance work remains stopped; no failure is waived.

For detailed wire ownership, use the [XYZ contract](XYZ_WIRE_CONTRACT_2026-10-28.md).
For retained failures, tests and uncompleted qualification, use the
[review record](XYZ_REVIEW_REPAIRS_2026-10-29.md). Client integration can consume
this implemented contract; this document is not a merge/release approval.
