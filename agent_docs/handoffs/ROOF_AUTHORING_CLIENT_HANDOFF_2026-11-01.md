# Roof helper: backend → client

The first roof helper is implemented. Roofs use ordinary horizontal slabs at
eave Z. **An opaque pitched roof blocks sight, light and propagation from above
and below, like a ceiling.** Its visual slopes and ridge do not create native
slopes or occupied air cells. Flat roofs remain walkable/landable; gable and hip
roofs are not walkable or landable.

## Authoring

```python
from dnd.content.roofs import place_roof
from dnd.types.materials import Material

cells = place_roof(
    ((x, y) for x in range(8, 13) for y in range(4, 8)),
    eave_z=4,                 # native five-foot steps: 20 feet
    material=Material.WOOD,
    openings=((10, 6),),     # an actual hole; no Tile at this roof height
    form="gable",
    ridge_axis="x",
)
```

The helper returns created XYZ cells. It preserves lower floors, rejects any
existing eave-level Tile anywhere in the footprint (including openings), and
rolls back its new cells if authoring fails. Opaque materials are supported;
transparent glass/water roofs are outside this initial helper.

Openings are empty slab cells, **not a newly implemented closable hatch**.
There is no hatch action, animation, ladder or automatic traversal connector.
An unbroken slab closes that position physically. Hatch115's interactive
through-floor feature remains separate.

## Player schema 30

New optional `TileSurface.roof: RoofDefinition | null`. Absent on ordinary tiles.
The existing TileLook carries the surface and deduplicates one shared roof look
per seat. Each physical roof Tile still has its own UUID and XYZ address.

| Data | Meaning |
|---|---|
| `surface.base_material` | Existing physical material. |
| `surface.roof.footprint` | Sorted unique world `[x,y]` cells, including declared openings. |
| `surface.roof.eave_z` | Height of the horizontal slab, in five-foot steps. |
| `surface.roof.openings` | Sorted subset of the footprint omitted by the helper. |
| `surface.roof.form` | `flat`, `gable`, or `hip`. |
| `surface.roof.ridge_axis` | World `x` or `y` for pitched roofs; null for flat. |

Adjacent roof groups have distinct footprints even when material/form match.
The definition describes the authored roof shape. Actual Tile updates remain
authoritative: never restore a removed slab or invent a supported floor from
the footprint. A declared hole has no Tile at eave Z. Geometry metadata contains
no interior contents or lower-floor grants. Apply the client's ordinary
visibility/memory rules when drawing the known roof.

The client chooses among the 57 vendor pieces, positions slopes/ridges and
hides the roof when the view cuts into the interior. No vendor IDs, art paths,
capture geometry or sprite selection tables were added to the backend.

Both SDK contracts are regenerated. Protocol digest:
`93bfd37c52329490bb1d6eeb616f91647a72122fd6b5d6d30975fe962ec8fa25`.
Update the client handshake to schema 30 together with adoption.

New shared fold vector:
`sdk/protocol/fold-vectors/world/w17_roof_layout_does_not_recreate_missing_slabs.json`.
It verifies deduplicated layout across two slabs, an explicit hole, independent
lower-floor identity and a later removed roof slab that stays removed.

Native queries continue to read the existing Tile/slab and movement data; roof
metadata adds no ray kernel, route search, registry or per-query roof traversal.
Native per-Tile log records still repeat their surface values; TileLook
deduplication is a seat-wire property, not a claim of native log interning.

Validation results are recorded in the
[roof helper plan](../plans/ROOF_AUTHORING_HELPER_PLAN_2026-11-01.md).
The separate [Factory completion handoff](FACTORY_COMPLETION_BACKEND_HANDOFF_2026-11-01.md)
covers cliffs, doors, banks, ground layers, ceramics and wall bases.
