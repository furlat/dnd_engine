# XYZ data contract — feature-branch schema 25

**Review correction (29 October):** live schemas and reference folds are implemented,
but full migration acceptance remains open. The four shared golden-vector families
now use XYZ, including independent stacked-cell examples. Revision `fda91f9ec3`
passes the complete default suite (8,190 passed, 21 expected failures), 115 Python
SDK tests and 87 TypeScript SDK tests. Independent terminal-match evidence is
recorded separately. Performance and Godot acceptance remain open; see
[the review worklist](XYZ_REVIEW_REPAIRS_2026-10-29.md).

The backend and generated Python/TypeScript SDKs use **schema 25**. Godot migration
belongs to the client owner and has not been performed or qualified here.
Schema-24 clients are rejected by the existing handshake.

## Coordinates and ownership

`dnd/types/position.py` declares plain `WorldPosition = tuple[int,int,int]` and
`PlanarPosition = tuple[int,int]`. Native world positions have no implicit Z.
Existing authored single-support inputs convert using their actual height at
the builder boundary. `Tile.position[2]` owns support elevation; Tile UUID remains
identity. Placement anchor/support positions become XYZ; footprint offsets,
cardinal directions, camera offsets, planar boxes and array coordinates stay XY.
Existing removed bands remain `(x,y,absolute_height)`, not a fourth coordinate.

Keep `core.view`, `core.cells`, `CellLayer`, `CellRows`, planar geometry and
supercover route coordinates XY. Their caller selects Z. `GridMap` keeps a plain
Z-to-layer mapping, exact XYZ tile/entity/condition keys, and explicit column
queries for physical placement/landing. No canonical floor or actor air space.

Native route legs crossing a connector retain its UUID. Execution uses the
existing traversal command and costs; action-cost connectors remain explicit
actions. The existing route result may carry exact positions, with the planar
search result kept private to its selected plane. No second movement executor.

## Packed cells

`CellMask`, `CellValues` and `RowBits` retain their existing bytes and planar
ordering. `PlaneMask = {z: integer, cells: CellMask}` tags independent footprints
and retirement masks. A support-set is a tuple of nonempty `PlaneMask` records,
unique and increasing in Z; no cells is `[]`. Within each plane order remains X,
then Y; bit order remains least-significant first. Negative Z is representable.

Owner-level batches avoid repeating unrelated UUID and object rows:

| Owner | New cell batch | Fields retained once outside the batch |
| --- | --- | --- |
| `WorldUpdate.cell_planes` | `{z, entered, tiles_unchanged, tile_columns, resolved_light}` | occurrence, static rows, object/connector/content rows and removals |
| `SensoryRows.cell_planes` | `{z, cells, light_levels, hazards}` | UUID/contact/effect/light-source tables and observer membership |
| Effect footprint, patch additions/removals and retired cells | tuple of `PlaneMask` | effect UUID/content/state |

Each cell batch keeps the current empty-field omission rules. A wholly empty
batch is omitted. `TileColumns.cells` is planar within its batch; the redundant
`elevation_steps` column has been removed. Compatibility
height fields, if still published, derive from owning Z. Scalar tile changes and
all other position-bearing rows carry XYZ.

For sensory `RowBits`, concatenate plane tables in increasing Z, retaining the
existing per-plane X/Y/value order. Offsets derive from the current packet's
table counts. They are not persistent floor slots. A fact's row references
address that concatenated table; UUID row references are unaffected.

The world reducer first unions entered **XYZ** cells, resets only those cells,
then applies shared object/connector rows once. Never run a complete WorldUpdate
again per plane: that repeats removals and can erase another floor. Static and
remembered state keys include Z. Multi-observer union preserves distinct floors.

## Golden examples

For supports `(4,7,0)`, `(5,7,0)`, `(4,7,2)`, the exact packed JSON is:

```json
[
  {"z":0,"cells":{"x0":4,"y0":7,"width":2,"height":1,"bits":"Aw=="}},
  {"z":2,"cells":{"x0":4,"y0":7,"width":1,"height":1,"bits":"AQ=="}}
]
```

Removing/re-entering only `(4,7,0)` sends the one-cell mask at Z=0. `(4,7,2)`
survives. Visibility from one observer at each height unions to both cells.
With lower light value 1 and upper value 3, two sensory batches each contain the
one-cell mask and the respective `CellValues.values` byte (`AQ==`, `Aw==`).
Visible-row indexes are lower=0, upper=1; `RowBits(start=0,bits="Ag==")` names
only upstairs. A lower-floor removal must not remove upper light or effect state.

`tests/engine/test_xyz_cell_contract.py` checks packed sets;
`tests/player/test_xyz_plane_publication.py` checks producer/reducer updates.
Shared golden files `world/w15` and `sensory/v9` demonstrate separate same-XY
identities, removal, re-entry and lighting. The backend golden consumers pass.
Earlier M4 recordings exercise scripted worker operations; they are not evidence
of the required autonomous terminal SDK games. Independent reasoning-agent games have since passed (see the review-repair
record). Godot consumption remains a separate client acceptance check.

## Live activation and archives

The feature branch advances the player schema to 25 and regenerates
Python/TypeScript models and schema identity together. Handwritten SDK cell
keys and eligibility maps now include Z; the backend reference fold is migrated. Reject old-schema connections using
the existing version boundary. Objective event/snapshot schemas migrate with
native data. Archive envelopes now explicitly distinguish XYZ: `PlayerSequence`
version **10**, `RecordedSequence` version **8**, objective `LogHeader` version
**2**. Objective framing remains `DNDGAME\x01`; no frame-layout change is needed.
The header is admitted before its snapshots. Version-1 logs (including earlier
unreleased XYZ checkpoints) are rejected with their recorded `code_commit` and
matching-dependency guidance; replay them under that revision. Older standalone
sequences use their existing recorded provenance.
No archive conversion, parallel runtime service or live save/resume is added.

## Key experiment

[Raw paired samples](research/xyz_evidence_2026-10-28/m0/key-cost.json) compare
1,600 XY and XYZ keys: lookup, insertion/removal, occupancy changes, actual public
EventQueue registration/reads/removal and fresh production planar visibility with
support-table reads. Key/table storage rises by 8 bytes per support; the dict's
capacity is unchanged. Isolated operations cost several microseconds more per
1,600 keys. The fresh visibility/read operation measured 0.168 ms for both.

Choose plain XYZ tuples. These results justify trying the representation, not
whole-game performance acceptance. M2 must still pass real flat Gallery, Choices,
movement, visibility, trap, AoE and logging lanes; a failing lane is profiled.

## M4 map selection and shared route advice

The normal catalog exposes `battlefield.xyz_buildings` / `encounter.xyz_buildings`
and `battlefield.xyz_exercise` / `encounter.xyz_exercise`. The first preserves the
1,382-support, 29-probe reference; the second adds the tower, pads and holes.
Catalog previews carry XYZ cells/objects, an XY `origin` (negative here), and
`default_floor_z`. A null default means **only the listed supports exist**; do not
fill the missing courtyard floors or stair holes. Preview stairs are labelled
with their existing assembly asset kinds.

`ActionSelection.extra_target_positions` requires three exact integers. Extra
positions, eligibility keys, route points and all selected aims preserve Z.
Normal Move previews use native path costs; one flight hop may cost many feet.

When the seat knows supports on another floor, Choices may include
`approach_routes` to currently perceived **enemies**. Each row names an
`actor_uuid` and `{position, cost_feet}` steps; `position` is an index into this
same response's `positions` table. It is not a raw XYZ tuple. Costs accumulate
along native subjective walking routes up to a 120-foot advisory lookahead.
Every step is observed or remembered, and connectors must have been observed at
their current revision. This limit does not limit action eligibility or movement.
Execute only commands offered by Choices. Omitted advice means no query was
needed; an empty list means no admitted route was found. Neither suppresses
ordinary walking. Hidden extra floors must not enable advice or disclose geometry.

The human explicitly deferred cross-floor AoE on 29 October. Production areas
remain on their own floor; this is now the requested delivery scope. Explicitly heighted walls and volumes
retain their physical bands. Ranged targeting, sight, light and supported
transfers already cross floors.

## Client integration checklist

Use exact XYZ for tile dictionaries, actors, effects, eligibility, picks and
commands. Two visible supports at the same XY must remain separately selectable;
choose the rendered support or an explicit viewed floor, never an arbitrary first
entry. Scene cutaways and layer transparency are presentation controls and do not
change the server's perception or hidden geometry.

Floor elevation is `position.z * 5` feet. Placement `base_height_steps` and
`top_height_steps` are absolute physical bounds, not offsets to add to Z again.
A mounted object can have a support below its physical base. Preserve that
separation when rendering walls, windows and objects; do not double elevation.

Fold all cell planes into one update before applying shared identity rows once.
Journal/reconnect state must retain XYZ keys and the packet's concatenated row
index convention. Reject malformed two-coordinate native positions instead of
silently choosing Z0. Existing archive logs keep their original schema/commit;
this migration does not rewrite archives.

The sight algorithm remains shared **2D traversal + precomputed centre height
limits**, with six-foot creature samples. No client-side ray or angle solver is
required; authoritative sight/light arrive in the Z-tagged batches.
