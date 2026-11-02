# Production player contract

Schema 33: the structure feed (`agent_docs/plans/STATIC_MAP_ENDPOINT_SCOPE_2026-11-02.md`). `PlayerInitialization.structure`
is the complete structure at the startup cut, whatever the seat observes: every tile's static row, look and shape,
every architecture object (look, placement, structural state), every structural connector, the boundary structures
and tile looks they name, and the authored display regions. `PlayerLineage.structure_changes` and
`PlayerUpdate.structure_changes` carry its ordered changes: each applies before (or with, when `observed`) its
lineage's world update `at_update`; a change of a group that gave the seat no lineage leads its next lineage, one
still pending applies at the operation's settlement. Keep it in its own store: `WorldUpdate.entered` never removes
structure. `WorldConnectorState` gains `owner_uuid`, `flight_run_cells` and `structural`. The structure is the
renderer's; the backend's agent readers never fold it (the reference fold takes it only with `structure=True`).

Schema 32: `ObjectState.face_appearances` carries every authored face of an object the seat receives (camouflage
shows its disguise's); a row's appearances replace the held ones whole. `RoofDefinition` gains optional
`covering` (thatch, clay, slate, plank, shingle), `gable_finish` (timber, lining) and `features` (chimney or dormer,
`{kind, cell, side}`, on a covered footprint cell), omitted when absent. Shaped walls stand on their measured grid
fit (straight pieces are boundary walls); no field changes for them.

Shaped walls (schema 31): the schema-29 finite-wall fields are removed. `ObjectPlacement.touched_cells`,
and `height_profile`, `clip_bounds` and `removed_cells` on the wall assembly geometry, served only a
backend finite-solid path that is gone: a shaped wall (diagonal, curved, broken top) is an ordinary object
filling its cell, published with no `construction_geometry`, and its artwork draws the shape (item id and
orientation). Spell walls keep their geometry. World fold vector w16 (overhang membership) is removed.
See `agent_docs/plans/SHAPED_WALLS_ONE_PATH_PLAN_2026-11-01.md`.

Roof addition (schema 30): `TileSurface.roof` optionally carries the shared
authored footprint, eave Z, openings, form and ridge axis. Tile presence remains
authoritative after edits. See the [roof client handoff](../../agent_docs/handoffs/ROOF_AUTHORING_CLIENT_HANDOFF_2026-11-01.md)
and world fold vector w17. Both SDKs include the regenerated value type.

`player-api-v1.schema.json` is exported directly from existing native/player type
owners and the finite `server/protocol.py` envelopes. Its generated field ledger lists the current public roots,
shared definitions and source owners. `protocol-identity.json` binds
protocol 1 and player schema 33 to the exact canonical schema digest in `protocol-identity.json`.

- `openapi.json`: actual HTTP paths, request/response types, identity headers,
  finite errors and SSE record types. Also served at the running host's `/openapi.json`.
- `field-ledger.json`: each reachable field, required/default shape and source owner.
- The Python and TypeScript packages carry the same schema and digest.

## Environment appearance owners (schema 28)

`ObjectLook.wall_base` optionally selects one cosmetic base for a boundary owner:
`none`, `dark-timber`, `redwood`, `gray-stone`, or `pale-stone`. Missing/null uses
legacy rendering; `none` explicitly suppresses optional trim. Face finishes stay
independent. This value changes no material, support, collision, health or action.
Window inserts do not own bases. An undiscovered secret door publishes only its
camouflage's base.

Object looks are complete replacement records: when a new look arrives, an
omitted/null base clears the previous selection to legacy behavior. No look row
means retain the previous look. `ObjectState`/packed state columns have no second
base field. Re-observation publishes a changed look even when physical state is
unchanged. Python and TypeScript exports include the new field; upgrade the
client identity to schema 28 through its usual contract import.

`DoorSwing.OUTWARD` opens toward the neighboring cell in the owner's
`placement.boundary_direction`; `INWARD` opens toward the owning support cell.
The convention rotates with that boundary, independently of camera orientation.
It describes the leaf artwork; no swept collision area is implied. Cliff
placements use the actual authored `base_height_steps`/`top_height_steps`, not
a fixed two-step height.

Content keys, examples and remaining client composition work are in the
[environment appearance handoff](../../agent_docs/handoffs/ENVIRONMENT_APPEARANCE_CLIENT_HANDOFF_2026-11-01.md).

## XYZ (schema 27)

Start client integration with the [consolidated XYZ client handoff](../../agent_docs/XYZ_CLIENT_HANDOFF_2026-10-29.md);
its first section lists what schema 27 changed.

Native positions, aim/route fields, authored deployments and SDK eligibility keys
are XYZ. Packed world/sensory/footprint cells use Z-tagged planar batches.
See [the current contract and client handoff](../../agent_docs/XYZ_WIRE_CONTRACT_2026-10-28.md)
for exact ordering, reset rules, map IDs and shared `approach_routes` advice.
Python/TypeScript are updated here; Godot remains a separate owner. Rebuild the
SDK and restart the server together. Do not bypass the identity check.

The maintained golden examples under `fold-vectors/` now use XYZ and plane-tagged
cell batches. Their four generators keep hand-authored expectations. World w15
and sensory v9 cover lower/upper cells at the same XY, independent removal,
re-entry and light values. Python backend folds test every file; the SDKs share
this wire schema. An `ApproachStep.position` is an index into the enclosing
Choices `positions` table. Advice uses known floors and hostile contacts only,
with a 120-foot route-cost lookahead; absence of advice never prohibits an
otherwise offered move.

The older sections below record earlier schema changes. Their historical XY
examples are not current coordinate definitions; current generated models and
the XYZ handoff take precedence.

## Multi-edge boundary owners (schema 24)

A boundary object may own multiple contiguous collinear edges. Its existing
`covered_supports` lists every owner-side Tile; `boundary_direction` applies to
each. One UUID/state/damage target spans all those edges (Door92). Membership,
visibility and removal/reset logic must include both incident cells of each edge,
not just the canonical anchor. No fields were added; the handshake changes for
this semantic expansion. Both generated SDKs carry the new identity.

## Physical attachments and aperture disclosure (schema 23)

`ConditionState.fixture_uuid` optionally identifies the wall-chain fixture of a
`Bound by wall chains` condition. It is omitted while that fixture is outside the
seat's current visual contacts, including when a controlled prisoner is blind.
Replace the condition state on each body update: omission clears the attachment.
The condition remains Restrained and may still offer Force/Slip chains. Never
infer paralysis, a creature animation, or a hidden fixture from that condition.

`WorldConnectorState.frame_uuid` optionally names an aperture's actual frame.
A route is disclosed only when both endpoint cells and that frame are observed;
visible floor cells alone cannot reveal a concealed wardrobe back. Reacquisition
can resend the route, and disclosed removal uses ordinary `connectors_removed`.
The relationship also survives the objective log and cold replay. Ordinary stairs
without an aperture omit the field. This does not introduce a new command.

## Authored surfaces and wall faces (schema 21)

`TileSurface.appearance` and `SurfaceLayer.appearance` select a finish with
`appearance_key`, `quarter_turns` (counterclockwise, default 0), and finite
`decorations`. Each decoration carries its design key, local `anchor_offset`
and quarter-turn rotation. Draw only its fragment inside the receiving tile or
wall face; adjacent records can name different fragments of the same patch.
Surface decorations sit above the ordered physical layers. Layer `coverage`
defaults to `full`; `narrow_strip` is centred and 0.6 cell wide, and `threshold`
is a full-cell covering with a 0.6-cell port at local north. These values change
appearance only; physical materials, support, movement and hazards remain their
ordinary facts. Replacing a tile appearance uses a new tile UUID.

`ObjectState.face_appearances` (and its sparse `ObjectColumns` column) carries
`{face, appearance}` for every authored cardinal face of the object, seen or
not (schema 32; before it, only observed faces): a face's look is part of the
object's appearance, like its `wall_base`. Each object row's appearances replace
the held ones whole. Camouflage is applied before disclosure: an unfound
disguise sends its own faces' looks. Empty appearance fields are
omitted. The backend reference fold implements these rules; both SDKs decode
the regenerated values. Protocol stays 1; the schema identity becomes 21.
No Godot renderer changes are included in this backend work.

## Caster defeat (schema 18)

The existing `SpatialFact.terminal_cause` enum now includes `caster_defeated`.
All eight existing summon families depart when their original caster becomes
DYING/STABLE at zero HP or DEAD, including a previously released hostile Fey.
The ordinary audience, spatial and sensory facts revoke control and presence;
clients must consume these facts rather than infer removal from caster HP.
Existing concentration cleanup can still report `sustain_lost` when it retires
the body first. This adds no new field, command or reducer. Protocol remains 1;
both SDKs carry the regenerated schema and ordinary compatibility checks.

## Summon control (introduced in schema 17)

Human and Codex summons share their caster's current seat. Operations carry an
ordered `AudienceFact` (`kind: "audience"`) with the new controlled actors,
observers and membership revision. Apply it at its position in the event stream;
never apply the final membership retrospectively to earlier facts. Observer
removal can carry an embedded sensory delta. Losing control removes active
private sheets and controls but does not mean the body died. Native AI and
released hostile Fey continue through autonomous boundaries.

`waiting_for_codex` is an external input boundary with the same command,
attachment and catch-up requirements as `waiting_for_human`. Bootstrap returns
the current audience. Historical initialization plus operations reconstructs
membership for reconnect. Both SDKs decode and validate these values; gameplay
state reduction belongs to the backend reference reducer and consuming client.

## Event-native publication (schema 16)

The server keeps no per-seat client state: each update is built from the session's one world and actor
fold, event by event. A settlement's senses arrive as one composed `SensoryFact` per seat, with member
bitsets on multi-observer seats; bodies arrive as body records (birth, change rows, item records), each
loadout named by content id; static values (tile and object looks, boundary structures, effect content,
visual loadouts) are sent once per seat; the combat log is rendered once per distinct disclosure.
Position rows may carry a free-aim `position_region` and no listed cells: the client aims a cell and
preview validates it. The complete client specification is
[the schema-16 handout](../../agent_docs/GODOT_CLIENT_SCHEMA_16_HANDOUT_2026-10-19.md).

The 20 October backend handoff adds optional facts to schema 16; both SDKs carry
the updated digest, so adoption must update the existing identity handshake.
Earlier recordings retain their empty/default values.

- `SpellFact.damage_types` carries the selected cast element even on a miss.
  A Prismatic recipient application carries its actual `prismatic_roll` and
  `prismatic_colors`; each colour's saving throw has the corresponding
  `effect_id`, and its actual damage/condition outcomes descend from that save.
- `ActionFact.target_position` carries an accepted payload throw destination
  when disclosed. The explosion retains its real area centre/geometry, and
  Vitriolic Sphere publishes its resolved initial footprint.
- Existing condition and item membership rows now carry the actual retained
  grant/enchantment owners and selected condition operands. `ready` records
  the dragon's free-breath allowance; `parent_condition_uuid` identifies the
  real Frenzied parent. No consumer should reconstruct an owner from a name,
  cast level, nearby actor or elapsed turns.
- `DamageResultFact.components` contains attributed native components joined
  by `source_damage_uuid`, with their actual source identity, damage type,
  incoming amount and amount after affinity. These amounts precede packet-wide
  reductions and HP allocation: they are **not independent applied HP losses**.
  The packet's `applied_damage` remains authoritative. A source that the seat
  cannot identify has null source identity fields; an entirely blocked packet
  does not emit a positive applied-damage result.

The existing effective-handler route also retains emitted-only class features,
including Blessed Healer and Destroy Undead, with their real trigger and emitted
lineages. Capture includes children produced after a parent save completes,
bounded to the captured operation; cold replay retains the same causal links.

## Shared cells, rows and references (schema 15)

Each group's cells travel once. `SensoryRows` holds three row tables: `cells`
(the rows of the visible and seen lists, in cell order), `light_levels` and
`hazards` (the distinct (cell, value) pairs, by cell, then value, as layers).
A sensory fact's five cell lists are `RowBits` `{start, bits}` subsets of those
rows (row `8 * start + i` is bit `i` of the base64url `bits`); a value list
leaves out 0 at a cell the same fact adds to view (the fold reads 0 there).
A fact names its `observer` as an index into `uuids`. Contact rows are
columns (`contact_positions`, `contact_visual` bits, `contact_special_senses`);
light sources are `LightRow`s naming `uuids`. Sighting cell lists are
`CellMask`s, unpacked in cell order. A node names its resolution as an index
into its group's `resolutions` (`{lineage, application_id?}`, the seat's
lineage index); a spell application names the seat's lineage index;
`version_rows` is two columns. A world update's changed resolved light is one
`CellValues`. Default-valued fields of nodes, observations, sightings and facts
are left out. `agent_docs/GODOT_CLIENT_FOLD_SCHEMA_15_2026-10-18.md` lists the
delta; `dnd/player/reduction.py` is the reference fold.

## Shared sensory rows (schema 14)

A seat with many observers receives the same perceived values in many
observers' sensory facts. Each group (`PlayerLineage`, and the
`PlayerInitialization`) now carries `sensory_rows` (`SensoryRows`): its
distinct values, each once, as columns. `uuids` holds every identity a keyed
row or a removed list names. Contact row i is `uuids[contact_uuid_index[i]]`
perceived as `contacts[i]`; sighting row i is the effect
`uuids[sighting_uuid_index[i]]` seen as `sightings[i]`; light removal row i is
the source `uuids[light_removal_uuid_index[i]]` gone at
`light_removal_revisions[i]`; `light_sources[i]` is a `PerceivedLightSource`
(it carries its `source_uuid`). A `SensoryFact` names rows of its own group by
index: `entity_contacts_changed` / `object_contacts_changed` contact rows,
`spatial_effect_sightings` sighting rows, `light_sources_changed` light sources,
`light_sources_removed` light removal rows, and `entity_contacts_removed`,
`object_contacts_removed`, `spatial_effects_removed` indices into `uuids`. A
one-observer seat has the same shape. A sensory field holding its default
(an empty list or map, `false`, `null`) is left out; decoding restores the
default. `dnd/player/reduction.py:sensory_changes` is the reference resolution.

## Packed cells (schema 13)

A set of map cells is one `CellMask` `{x0, y0, width, height, bits}`: cell
`(x0 + i, y0 + j)` is bit `i * height + j` of the base64url `bits`, least
significant bit first in each byte. The box is the set's bounding box, so an
empty set has width and height 0. Per-cell values are a `CellValues`
`{cells, values}`: one byte per cell of `cells`, in that bit order. The sensory
cell fields (`visible_cells_added` / `_removed`, `seen_cells_added`,
`effective_light_levels_changed`, `hazardous_cells_changed`, a light level or
0 / 1) use these forms. An empty one is left out of the update: its default is the
empty value. The native sensory event no longer carries objective or ambient
light maps.

## Patches and occurrence identities (schema 12)

A seat receives what it does not hold yet, as patches against its own fold
(`dnd/player/reduction.py` is the reference reducer):

- `PlayerObservation` carries `changes` (`ActorChanges`) against the seat's body
  of `actor_uuid`; against an absent body every field is present. An unchanged
  re-acquisition carries no body fields.
- Items: `VisualItem` is a loadout layer `(slot, item_uuid, item_id, is_lit)` and
  `controlled_items` are item uuids. `ItemPatch` rows (on observations and on
  `EquipmentFact`) carry the components the seat lacks or holds otherwise:
  `ItemLook` for an item equipped on any observed body, `ItemProfile` and
  `ItemState` for a controlled inventory. `EquipmentFact.changes` is a body patch.
- The HUD is a `PlayerHUDPatch` against the seat's last display: its revision,
  the initiative and sheet order when they changed, and `SheetPatch` rows.
- `SensoryFact` carries `spatial_effect_sightings` and, once per effect and seat
  (again only when it changed), `spatial_effect_content` (content_ref, name,
  description). `observed_changes` is no longer sent.
- Combat-log entries (`PlayerLogEntry`) have no nested copies; an entry's
  children are composed from its node's `children_lineages` (a child lineage
  without its own entry contributes its children's), and a multi-entity entry's
  `target_entry_indices` index those children. `PlayerLineage.root` is an index
  into `events`.
- Versions are identified by the seat's occurrence index (`VersionRow.source_index`)
  and lineages by the occurrence index of their first version the seat received;
  nodes, version rows, observations, world updates and fact references carry
  these integers instead of uuids. Uuids inside shared values (a condition's
  `event_uuid`, concentration slots, application and resolution references)
  remain opaque attributes.

Saved `PlayerSequence` packets are schema 8 (schema 15's rows).

## Antimagic removal (schema 11)

Antimagic Field and its live suppression-provider UUID fields were removed from
condition/item presentation states, visual items and floor items. The
`SpellSuppression.antimagic` discriminator was removed; ordinary Globe clipping
records remain. Current clients must use the schema-11 identity. Native
RecordedSequence schema 2 and public PlayerSequence schema 5 are unchanged.
The exact preceding contract is archived under
[`recordings/pre-antimagic-removal`](recordings/pre-antimagic-removal/README.md).
The native offline event reader accepts named empty retired metadata on its
concrete model fields, preserves opaque context and explicitly rejects active
retired suppression. See the
[engine implementation handoff](../../agent_docs/SPELL_CATALOG_REPAIR_AND_ANTIMAGIC_REMOVAL_HANDOFF_2026-10-16.md)
for the complete field list and qualification. Earlier schema notes below remain
historical contract documentation.

Disclosed floor items and visible equipment preserve their native light radii;
equipment also preserves `is_lit`. The dim radius extends beyond the bright
radius. These fields describe already disclosed items, not a registry of hidden
inventory or spell light sources. Portable ignition/extinguishing publish item
after-values so activation follows the same causal player stream.

## Optical observations (schema 9)

`SensoryFact.light_sources_changed` and `light_sources_removed` publish active
optical sources that contribute to an observer's currently visible cells. The
source observation contains its independent optical `source_uuid`, monotonic
`revision`, actual `position`, supporting `base_height_steps`, the native
very-bright/bright/dim radii in feet, `appearance` (`torch` or `neutral`), and
`actor_anchored`. The last field states the actual anchor class; it supplies no
actor identity or invented rendering height. Dim radius extends beyond bright,
as in the existing item contract. Clients may calibrate native light radius,
colour and intensity from these descriptors; no new client light solver is
required.

An optical position is permitted even when the emitter is offscreen or hidden.
`anchor_entity_uuid` is supplied only for the observer itself or an already
visually perceived entity; `anchor_item_uuid` only for an already visually
perceived world object. Private carried-item IDs are never substituted for the
independent source ID. Current live observations publish compact emitter
descriptors with an empty `affected_tiles` map. The optional map remains readable
for archived schema-9 diagnostic recordings; current clients do not use it for
rendering. Source membership still requires a real contribution to a currently
visible cell, including when the source itself is offscreen.

Source observations change when position, native revision, elevation or activation
changes, including when another source keeps the aggregate MAX unchanged. A
distinct optical-observation event handles this case; it does not manufacture
a gameplay light-change callback or alter Hidden/perception rules. Source
removals carry the source revision, retained in
`SensesSnapshot.light_source_removals`; current sources reside in
`SensesSnapshot.light_sources`. Missing fields default empty for archived replay.

Audience composition selects the newest revision across all observer source
rows and removal records. Equal-revision rows combine already-disclosed anchor
identities and retain archived diagnostic maps when present. A same-revision observer removal means
local loss of view and does not erase another observer's surviving row; a newer
removal excludes older source rows. Do not combine an old position with a new
footprint. The Python reference composition is `dnd/player/audience.py`.

Ordinary native light/world events update the existing tile `resolved_light`
and `default_light` fields through `WorldUpdate` tile patches. Compact emitter
observations do not create a second per-observer illumination map.
`resolved_light` is objective native MAX/cap illumination;
`senses.light_levels` is the observer's effective level and can include
darkvision. `default_light` is actual ambient illumination, independent of the
listed sources. Hidden remembered cells retain their last observation. Silent
setup light registrations are described by the current emitter record; they do
not retroactively rewrite an earlier world snapshot. Historical null defaults
mean unavailable data, not an authoritative darkness value. Replay consumes
captured values and never consults the live grid.

The exact preceding schema/identity is archived under
`recordings/pre-light-observations/`. It remains an explicit offline contract;
schema-8 peers are not silently admitted by a schema-9 session.

Focused qualification is in `tests/player/test_optical_light_observations.py`
(real torch commands, privacy, unchanged-MAX updates, optical obstruction,
darkness caps/ambient values, audience revisions and cold replay), plus both
SDKs' `test_light_observations`/`light-observations.test` admission tests. The
real paired Hide recording uses extinguish/Hide/ignite/movement commands: the
same Hidden UUID persists at levels 2 and 3 and the server removes it at level 4.
This qualifies authoritative data and replay, not native rendered appearance.

Qualification on 14 October 2026: the bounded Python SDK/player/sensory suite
passed 181 tests, and the TypeScript SDK passed 63. Both new real schema-9
audience journals passed 119 strict Godot reduction/shared-compiler checks each;
the separate command-outcome qualifier passed 45 checks. The Studio inventory
now selects `hide-light-schema9-seed3` (14 operations, both audiences); its prior
schema-8 recording remains offline. The saved descriptor's `compiled_at_ms`
excludes Studio inspection pauses, so consumers resolve bookmarks by original
operation sequence. An initially failing qualifier was preserved: it had
incorrectly treated a remembered, currently unseen tile as current darkness.
No original packet or outcome was rewritten.

Container contents are keyed by container UUID independently of floor placement.
`WorldUpdate.contents` replaces the disclosed direct stock; `contents_changed`
updates those children. Either may name a carried container with no floor object
row. The reference fold keeps these in `PlayerState.container_contents`: absence
means never disclosed, an empty tuple means observed empty. Closing, concealment
or loss of observation stops updates and retains last-disclosed stock. Show stock
only through currently accessible open/broken ancestors. Pickup must not erase it.

Schema22 also permits an existing held `ItemRecord.look` to be sent again when
its appearance changes, such as a canister becoming empty or being refilled.
Replace that look; omission retains the previously received look. Existing packet
fields and endpoints are unchanged. A portable container uses ordinary source-item
Open/Close/Search/Loot actions, with current holder/contact revalidated.

Discovered `action.environment.storage_chest.loot` rows identify one child with
`loot_item_uuid` and the chest with `source_item_uuid`. Submit the original row's
discovery index and its admitted self target through ordinary preview/execute;
there is no separate loot endpoint. Native inventory transfer revalidates source
membership, hand contact and capacity. Loot All retains its existing partial
capacity behavior. Both source contents and controlled inventory update from
the same recorded operation, including fully merged stacks.

`ActionSelection.prefer_safe` defaults to `true`. Set it to `false` to request
the engine's normal movement route. Use the same selection for preview and
execution; `selected_route` reports the actual path and policy, including the
existing fallback when a safe route is unavailable.

## Client handoff: event-associated tile field updates

The production server now sends complete `WorldUpdate.tiles` for newly disclosed
tiles and tile identity replacements. Changes to already remembered tiles arrive
in `WorldUpdate.tile_changes`, associated with the same `event_uuid` as before.
This applies to both initialization and later lineages. No events or intermediate
light changes are merged. Native mutable history is unchanged.

For example, a known tile becoming dim is represented by this field update:

```json
{
  "event_uuid": "8a4e06e1-a2c0-4e87-bd34-7c571ae752fa",
  "tiles": [],
  "objects": [],
  "objects_removed": [],
  "connectors": [],
  "tile_changes": [
    {"position": [47, 20], "changes": {"resolved_light": 2}}
  ]
}
```

The example assumes no disclosed connectors; that existing field keeps its
complete replacement semantics. Object handling also keeps its existing meaning.

Apply the update when its event is folded in source order: admitted observations,
then that event's world update, then its committed fact. Within the world update,
install full tiles first, then apply each field update to the remembered tile at
its position. Retain previous snapshots by creating a new tile value. An unknown
position is an invalid base: fail consumption instead of inventing a partial tile
or silently dropping the change. A tile discovered earlier in the same operation
is a valid base; a future discovery is not. Existing animation/binding staging
must not pre-apply future `tile_changes`.

Use the generated `WorldTileChanges` type. Its fields match the changeable fields
of `WorldTileState`; `position`, `tile_uuid` and `elevation_steps` cannot occur inside `changes` (a tile's Z is its
position: a support that moves is replaced at the new position).
Omitted fields retain their previous value. Explicit `false`, `0` and empty
arrays replace the prior value. Only `slope_axis` permits explicit `null`.
Nested `surface` and collection values replace the whole field; there is no
recursive merge. Treat an omitted `tile_changes` collection as empty (its schema
default); the current server emits it. Do not use truthiness to select updates.

For a validated update, the tile-only part of a client reducer can be as small as:

```ts
for (const tile of update.tiles) {
  tiles.set(`${tile.position[0]},${tile.position[1]}`, tile);
}
for (const row of update.tile_changes ?? []) {
  const key = `${row.position[0]},${row.position[1]}`;
  const previous = tiles.get(key);
  if (!previous) throw new Error('Tile field update requires an already known tile');
  tiles.set(key, {...previous, ...row.changes});
}
```

Here `tiles` is the current fold's owned lookup. If the client retains historical
map containers, its existing snapshot ownership rules still apply. Run this at
the event boundary, not once after flattening all lineages. Apply a sequence such
as bright→dim→dark in order, including when the same cell changes more than once.

Rebuild/reinstall the SDK used by the frontend and restart the server from this
checkout. Both SDKs remain transport/schema packages; client reduction belongs
to the consuming application. The schema-8 identity at that checkpoint was:

```json
{
  "protocol_version": 1,
  "player_schema_version": 8,
  "schema_digest": "4fcef8c815c27300a97cea497a73db210948ac2d36eb45848fc7f3234b7f5afb"
}
```

An old SDK rejects the new identity. Do not bypass that check. Separately,
`PlayerSequence` saved files now use schema version 5; this is not the HTTP player
schema version. The new server uses this Python implementation without a C++
module or build step.

Client acceptance should cover first discovery, repeated light changes, tile
replacement, explicit clears, hidden changes followed by rediscovery, missing
bases, cold replay and reconnect without applying a record twice. Server tests
also verify that a missing base in a later seat prevents every seat's current
state and committed admission metadata from advancing.

NDClient has not been changed here. Its remaining performance work is incremental
visibility membership, updating observer/light selection for affected cells and
removing duplicate reduction. These need no extra server information.

Measured Gallery command 50 carries 37 full tiles plus 214 light-field updates:
107,069 bytes versus 185,291 bytes in the equivalent previous representation
(42.2% fewer bytes). The 214 changed rows occupy 10,914 bytes instead of 89,238.
Across the entire 100-record route, bytes decrease from 6,301,170 to 5,189,849
(17.6%). These are byte savings, not demonstrated latency improvements. Exact
same-record expansion preserves all 237 world-event tile states and all 100
canonical reduced packet states without sorting causal arrays or changing IDs.
Current timings and limitations are recorded in the movement rework plan,
checkpoint 32, and the local performance preview.

Regenerate these exports only after a real type-owner change:

```sh
uv run --no-sync python -m devtools.export_player_protocol
```

Then update declarations with `devtools/generate_player_python.py` and
`sdk/player-typescript/tools/generate.mjs`. Their fixed-array adaptation is a
code-generator compatibility step only; runtime validation uses the unchanged
2020-12 schema. Do not edit generated types or introduce a second gameplay model.
The Python generator passes `--no-use-closed-typed-dict` (validated with
datamodel-code-generator 0.83.0) to retain standard-library TypedDict declarations
and the SDK's existing runtime dependencies.

The earlier documents in `agent_docs/server-api-v1/` preserve the planning record,
including disclosure and causal semantics. Their design overlays have been removed;
their labelled old captures are not the current API schema. Current end-to-end
examples are exact records produced by `devtools/player_server_acceptance/run.py`.

## Client handoff: shared choices and selected AoE previews (schema 8)

The normal server worker now returns `PlayerChoices`, with shared `subjects`,
`positions`, and `target_sets`. Every action keeps its complete metadata and a
`target_set` reference. There is no `valid_targets` tree on the wire. Eligibility
belongs to the current actor, action variant and discovery generation; tile
updates do not permanently tag cells with spells. Equal ordered sets are shared
across variants. Exact legal aims remain complete.

Each binding is one of:

- `subject`: a subject reference, native selection `index`, and optional contact
  `position` reference. The subject retains UUID, creature/object kind and label.
  A wall stays an object target even when several objects occupy one cell.
- `position`: a legal aim/endpoint reference and native selection `index`.
- `self`: a native selection `index` with no subject or coordinate.

Contact position, distance, path cost and branch continuation are binding data;
never attach them to the shared subject. Submit `action.discovery_index` and
binding `index`, **not** table offsets. Repeated binding indices in an ordered
selection are meaningful for spells allowing repeated recipients.

The Python helpers use snake_case and the TypeScript equivalents camelCase:
`all_actions`, `action_options`, `binding_subject`, `binding_position`,
`binding_value`, `binding_path`, `secondary_options`, `next_options`,
`preview_positions`, `selection_for`, `position_eligibility`. These look up shared
values without expanding the old tree. Build the optional inverse position index
once when needed for a new choices snapshot; it includes primary options only.
Keep UI selection state separately. Both SDKs validate structure once and then
check local references in a bounded pass. They do not install JSON defaults or
freeze decoded dictionaries/objects. Treat shared results as read-only.

Sparse pair-data defaults: omitted nullable fields mean `null` (including
`distance`, `path_cost`, `safe_path_cost`, `path`, `safe_path`, `extra_target_uuids`,
`secondary_set` and subject `position`); omitted `is_path_hazardous` means `false`;
omitted exposure collections mean empty. An explicit empty path remains empty.
An absent/null `secondary_set` inherits the action's primary pool; a reference to
an empty set offers no secondary choices. Use the helper, not truthiness: set
reference zero is valid. Secondary indices are scoped to their primary and can
name different subjects in another branch.

A TypeScript subject or wall selection, after `choices()` admits the response:

```ts
import {allActions, actionOptions, bindingSubject, bindingPosition,
  selectionFor, secondaryOptions, nextOptions, previewPositions,
  positionEligibility} from '@neurodragon/player-sdk';

const domains = answer.choices;
const action = allActions(domains).find(row => row.discovery_index === chosenActionIndex)!;
const options = actionOptions(domains, action);
const target = options.find(option => bindingSubject(domains, option)?.uuid === chosenSubjectUuid)!;
const contact = bindingPosition(domains, target); // action-specific wall/creature contact
const selection = selectionFor(action, [target]);
// Execute with the original discovery_generation and current state_revision.
```

AoE choices mark `area_preview: "deferred"`; they omit every aim's affected-cell
and recipient arrays. This is different from a computed empty blast. Pick a legal
position binding from `actionOptions`. For local prediction, `action.aiming`
contains native shape geometry at `reference_target`, `origin_mode`, and
`propagation`. With `origin_mode: "aim"`, move the center/origin to the selected
coordinate. With `"fixed"`, retain the exported center/origin; directional cones,
lines and cubes derive their new direction from selected aim minus that origin.
Use the exact exported dimensions. `range_origin` describes range measurement
and can differ from the area origin, for example with an item-sourced action.
A null descriptor means local prediction is unavailable; request Preview.

Predict only against already disclosed geometry. Walls, propagation and unknown
cells can make local highlights approximate. Recipients additionally depend on
`area_include_self`, `area_target_filter`, `area_include_dead` and current public
perception facts. The subject table is not the AoE recipient universe. Predict
geometry alone if those facts cannot support recipient highlighting. Send only
the normal native selection; never send predicted hit cells as authority.

The existing `preview()` endpoint returns one selected subjective result:
`area_preview: "computed"`, `geometry`, affected position references and
`affected_entity_uuids`/`affected_entity_names`. Computed-empty arrays mean the
selected area contains no disclosed recipients. A valid direct command works
without calling Preview; its internal selection check does not compute optional
subjective effects before native execution.

**Every Preview has its own domains.** Resolve `next_target_set`, `next_positions`
and `affected_positions` against that Preview. Its offset zero has no connection
to Choices offset zero. This supports landing/path cells absent from Choices:

```ts
const offered = reply.preview;
const continuation = nextOptions(offered);
const landings = previewPositions(offered);
const exactArea = previewPositions(offered, true);
// Append continuation[i].index or landings[i] to the original ordered selection.
// Retain the selected action's discovery index and generation.
```

Compound cases:

| Input | Client behavior |
|---|---|
| Repeated Magic Missiles / rays | Preserve `num_projectiles`, `allow_same_target`, `allocation_completion`; `selectionFor(action, [a, a, b])` retains order/repeats. Preview supplies exact effective completion. |
| Chain Lightning | After a primary, use `secondaryOptions(domains, action, primary)` and Preview for the chosen prefix. Secondary-only subjects never become primary options. |
| Acid Splash or another coupled pair | Individual membership does not prove pair legality; preserve the ordered prefix and Preview's confirmation/reason. |
| Entity then destination | Choose the subject; use Preview's own `next_positions`; submit the chosen coordinate in `extra_target_positions`. |
| Wall/path | Keep all selected vertices in order and use each new Preview's legal next positions and `can_confirm`. |
| Safe movement | Use the same `prefer_safe` for preview and command. Present `selected_route` as the exact selected route; binding paths remain selectable lookup data. |
| Self/no-input action | Select the offered self binding's index, including index zero; no synthetic subject/position is needed. |

Keep request identity checks: game/epoch/audience, actor, state revision,
force-attack, correlation and discovery generation. For previews, also match the
selected action, ordered target prefix, extra positions and route preference.
Pending seat queries may supersede one another and an in-flight result can still
arrive; discard obsolete results. A prefetched choices result may be retained
while animation catches up, but do not activate it against an older displayed
state. No request-per-frame or mandatory preview handshake is introduced.

Deployment: restart the normal Python server from this checkout and rebuild or
reinstall the updated player SDK in the frontend. Schema 8 deliberately rejects
an old schema 7 SDK at the existing identity handshake. Migrate selection code
from `valid_targets` and `next_targets` to the helpers above, preserve the existing
tile-field reducer migration, and remove repeated validation/normalization after
SDK admission. Native/AI rich discovery remains available internally. Saved
`PlayerSequence` schema stays 5 because these query types are not saved sequence
records. NDClient has not been edited here; no C++ build is needed.

First actual Gallery comparison: choices 55 shrank from 2,399,276 to 267,836 bytes
(88.8%), preserving 4,199 primary option occurrences using 1,347 positions,
142 subjects and 8 shared sets. Coarse dispatch was 301.59 → 172.28 ms; Python SDK
admission was 38.23 → 5.32 ms. This is one diagnostic query, not a stable latency
distribution or a browser measurement. Further results and limits belong in the
[current implementation plan](../../agent_docs/PLAYER_ACTION_DISCOVERY_REWORK_PLAN_2026-10-13.md).

Final ordinary-worker choices request samples in the matching Gallery observer
order are **188.55 / 193.21 / 191.11 ms**, versus **362.25 ms** before this rework.
The final Python SDK admission sample is **5.31 ms**. These client-timed samples
retain measurement probes and establish no browser latency or percentile. The
separate movement target remains unmet. Live HTTP exercises six-recipient
Fireball, A→B→A missiles and a wall whose second vertex comes from Preview;
all six audience streams pass cold SDK/native replay. See the plan's section 10
for source checks, scaling, retained allocations and remaining native costs.
