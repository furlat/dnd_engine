# XYZ data contract — M1

Status: specified and packed-set prototype tested; live protocol remains schema
24 until the coordinated producer/consumer migration. Do not send these new
records to an existing schema-24 client.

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
batch is omitted. `TileColumns.cells` is planar within its batch; remove the
redundant `elevation_steps` column when live activation occurs. Compatibility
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

`tests/engine/test_xyz_cell_contract.py` checks the packed-set portion. M3 adds
actual producer/reducer checks for these examples; M4 runs identical vectors
through both SDKs and supplies them to the human's Godot agent. Those are pending,
not implied by the M1 codec check.

## Live activation and archives

Advance the player schema once producer/consumer changes are complete; regenerate
Python/TypeScript models and schema identity together. Update handwritten cell
keys, folds and eligibility maps as well. Reject old-schema connections using
the existing version boundary. Objective event/snapshot schemas migrate with
native data; old logs retain their recorded commit and replay under that revision.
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
