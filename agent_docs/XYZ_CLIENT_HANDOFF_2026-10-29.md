# XYZ migration: client handoff

Backend branch: **`feature/opus-xyz`**, player schema 27 (31 October).
Repository: `/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`.

The backend supports multiple playable floors at the same XY through the normal session, Choices, Preview,
commands and replication interfaces. The Python and TypeScript SDKs and shared fold examples are migrated. Godot
has not been edited or qualified by this backend work.

This handoff delivers the implemented contract for client integration. The timing gates run after it; the current
status, the last suite run, the timing failures and the per-failure ledger are in
[XYZ_STATUS_2026-10-30.md](XYZ_STATUS_2026-10-30.md).

## Schema 27 (31 October): one Z, one physics

Backend branch **`feature/opus-xyz`**. It now includes the XYZ test map (`opus/xyz-test-map`, which the client
pinned at `c25259c44`). Versions are in the table below.

**Every Z is read from a position.** Two fields that repeated one are gone:
- `WorldTileChanges.elevation_steps`. A tile's Z is its position. A support that moves is replaced at its new
  position, so the client receives the whole tile there, never a changed Z.
- `anchor_elevation_steps` on `SpatialEffectSighting`, `SightingChanges` and `SpellSuppression`. Use
  `anchor_position[2]`; a sphere's `center[2]`; a wall's `area_geometry.base_height_steps`.
- `BodyReleaseRegion.elevation_steps`. Its positions carry their Z (the release's floor).

A payload naming any of them is rejected (Python and TypeScript tests pin the tile case).

**Jump Choices** come from the flight routes within the jump's distance and list landings you see or remember, as
the command already accepted. `PositionRegion.candidate_source` gains the value `transfer`.

**Evidence:** the five `.player.json` recordings in [xyz-client-followups-2026-10-30](xyz-client-followups-2026-10-30) are regenerated at PlayerSequence 12; two complete SDK matches, `xyz_buildings` and `xyz_exercise`, are in [sdk-matches-2026-10-31.tar.gz](xyz-schema-27/sdk-matches-2026-10-31.tar.gz) (each seat's frames, trace and result). In the exercise the ledge fighter now jumps down its 10-ft ledge (C8).

**Map and content notes:**
- Ground under open stairs: the floor under an open-sided flight is published; no creature stops inside the
  flight, walking or flying.
- Cliff anchor: every one-sided cliff edge (and every embankment) is anchored at its **upper** support, facing the
  drop. On `xyz_buildings` all 106 cliff edges were anchored below before.
- Embankments: `environment.embankment` is the earth face of a 1- or 2-step rise
  (`boundary_structure {structure: embankment, material: earth}`). On the XYZ test map the gully's banks are 19
  embankments, each a 2-step rise with earth on both landings and one upper support; the niche (a pit) and the cliff
  west of it stay cliffs.
- Fences: `environment.wood_fence`, 5 ft, stops bodies but not sight or effects; look `rail` (default) or `picket`
  in `visual_variant_id`. The test map has a straight run, four rail then four picket.
- Woodworking bench: its own two-cell item, `environment.furniture.woodworking_bench`. The one-cell preparation
  counter no longer has a `woodworking_bench` look.
- Spell areas and walls still stay on their anchor floor (your request 3: nothing changes).
- Object reach counts raised material height: the window-99 grille at 7 ft is 10 ft away from the floor beside it.
- Drop Prone is unchanged (not granted; the engine stands prone creatures up on its own).
- The SDK expires idle connections at 2 s; the server keeps them 30 s (the keep-alive race).

**What a player sees change** (cleanup plan §4; C12, the corner rule, is not built yet):
- C1: walls and edges are tested where a line crosses them: from a floor on a 10-ft wall you see and shoot the
  ground outside.
- C2: a remote tile no longer changes local sight; props under 5 ft no longer block a 6 ft line.
- C3: Fire Bolt from a cliff top hits a basin target it sees; reach up to a creature on a 5-ft slab above is legal.
- C4: lights shine from their own height: a floor torch lights down through a hole, a light on an upper floor
  leaves the floor below unlit.
- C5: walking avoids a Wall of Force it can see.
- C6: flight takes remembered landings; a failed landing is offered again only next turn.
- C7: the Gallery jumps over the statue and chair return; jumps cancel at take-off like flight.
- C8: Move never drops off a ledge; a shove off any height lands on the first support below.
- C9: range edges measure support distance (floored planar distance or height difference): sight radius and torch
  ring edges move by about one ring.
- C10: tremorsense needs ground connectivity on every map.
- C11: at an exact corner between two blockers, reach and projectiles pass exactly when sight and spells pass.
- C13: missile interception no longer triggers when the line passes above the wall.
- C14: flight, jumps and controlled throws cannot pass through a glass floor.
- See-through barriers: a body goes over a see-through barrier (a railing, a fence, low glass) lower than its path,
  so a flyer leaves a railed balcony; floor-to-ceiling glass still stops it. A push meets a railing at body height.
- Spell walls read one way by every line: what sight sees past, shots pass.
- A flight or jump goes over a spell wall lower than its path (the band of the higher 6 ft sample), as over a see-through barrier; a ground hop over a 10-ft Wall of Force is still stopped.
- A missile's deflection contact can be in the air (a descending arrow meets a ground Wind Wall at Z 1): it is sent when the seat perceives the wall and sees its square in that column. Draw it at that Z; it is no support.
- Touch: every creature feels what it can touch within 5 ft in any light, creatures and objects. A felt creature is
  a non-visual contact naming no special sense (attacks on it have disadvantage); invisible or hidden things are not
  felt. In the dark, adjacent creatures now appear as such contacts.
- Dimension Door lists only supports the caster sees within 500 ft and refuses any other destination before
  payment.

## Version and source files

| Contract | Version |
| --- | --- |
| Transport protocol | 1 |
| Player schema | **27** |
| PlayerSequence archive | 12 |
| RecordedSequence archive | 10 |
| Objective LogHeader | 4 |

Use the identity in [protocol-identity.json](../sdk/protocol/protocol-identity.json)
together with [the generated schema](../sdk/protocol/player-api-v1.schema.json).
Its current digest is
`8acae594baabca0058775231cc4c9a9b8da179313dab72a48e229b2748f4d865`.
The generated Python and TypeScript packages carry the same identity.
Schema-26 clients are rejected; keep the handshake check enabled and restart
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
| `encounter.xyz_test_map` | `battlefield.xyz_test_map` | One flying character: three-storey house, shaft, a bridge over a gully between earth embankments, a cliff with a niche, a tower with a flat roof, 5-ft props, a rail and picket fence run |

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

The status doc holds the evidence: what each step changed, the tests whose expectations moved and the rule that
moved them, and the timing method and results as they land.

For detailed wire ownership, use the [XYZ contract](XYZ_WIRE_CONTRACT_2026-10-28.md).
Client integration can consume this implemented contract; this document is not a merge/release approval.
