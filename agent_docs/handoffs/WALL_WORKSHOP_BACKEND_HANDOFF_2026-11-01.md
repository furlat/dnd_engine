# Wall workshop backend content — 1 November 2026

Two native profiles now use the ordinary wall lifecycle:

| Native ID | Material | Height | Default appearance |
| --- | --- | --- | --- |
| `environment.wall.dressed_stone_half` | stone | 1 step / 5 ft | `authored.wall_lining.damp_dressed_stone` |
| `environment.wall.redwood_half` | wood | 1 step / 5 ft | `authored.wall_lining.painted_red_wood_panelling` |

Both are factory items. Their real one-band boundaries stop walking and allow
six-foot sight above. Stone uses 27 HP/AC17; redwood uses 18 HP/AC15. Destruction
clears the boundary normally. Bases and face finishes are the existing schema28
choices. Map each to the matching Factory `half` source; they are not variants
of a full-height collision body. Do not scale the full-wall artwork down.

The selected opening assemblies already use existing gameplay owners. Example
for a stone bay on the EAST boundary of `(x,y,z)` (author floors first):

```python
for offset in (-1, 1):
    wall = build_solid_wall("environment.wall.fantasy_f8", source_uuid,
        variant=ItemVisualVariantParameters(visual_variant_id="authored.wall_lining.damp_dressed_stone"))
    wall.place_on_grid((x, y + offset, z), boundary_direction=CardinalDirection.EAST)
window = place_window("environment.window.decorative_98", (x, y, z), CardinalDirection.EAST,
    wall_variant=ItemVisualVariantParameters(visual_variant_id="authored.wall_lining.damp_dressed_stone"))
```

For the redwood door bay, use the same two flanking owners with
`environment.wall.fantasy_g1` and `authored.wall_lining.painted_red_wood_panelling`.
The middle owner is `build_authored_door("environment.door.indoor_door_elegant")`
on `(x,y,z)`'s EAST edge. Its normal Open/Close action, HP and destruction remain.
Rotate the run's offsets and boundary direction together for other headings.

Window frame/insert remain independent native owners; ordinary aperture size
rules remain. There is no extra gameplay entity for a shoe, lining, frame film,
optional base or material join. Straight/L stone-plaster joins are existing
cardinal walls with separately authored face appearances. Client composition
selects the joined artwork from those actual adjacent owners.

The human has now authorized physical geometry for the other selected shapes:
jagged full/half broken tops, full-to-half ramps, finite-thickness diagonals and
tower/arena arc segments. These are active implementation work. Their native
IDs, physical profiles and qualification will be recorded here when completed.
The earlier “keep exact geometry unsupported” fallback is superseded by this
explicit authorization. Source colour corrections in Factory0.5.1 change no
physical dimensions. No artwork enters backend runtime.
