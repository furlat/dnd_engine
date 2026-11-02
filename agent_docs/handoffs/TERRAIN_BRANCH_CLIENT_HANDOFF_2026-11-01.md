# Terrain branch: full client handoff (schema 31, 1 November)

Backend branch `opus/saves-astra-again`: `features/astra-terrain` (a848912fc) plus the cleanup recorded in
`agent_docs/plans/ASTRA_RANGE_CLEANUP_PLAN_2026-11-01.md`. Not merged yet. Protocol 1, **player schema 31**, digest in
`sdk/protocol/protocol-identity.json` (`97ffd69a…`). The client's last adopted backend was schema 27: adopt 28 to 31
together, from the regenerated Python or TypeScript SDK, never by hand-editing generated types.

This is the one entry point. The older handoffs it names stay valid except where marked superseded.

## 1. Which documents still apply

| Document | Status |
|---|---|
| `ENVIRONMENT_CONTENT_RENAME_2026-10-31.md` and `ENVIRONMENT_CONTENT_ID_RENAMES_2026-10-31.json` | Valid: neutral `authored.*` keys and renamed item ids on the wire (no aliases) |
| `ENVIRONMENT_APPEARANCE_CLIENT_HANDOFF_2026-11-01.md` (schema 28) | Valid: wall bases, finishes, dressings, cliff heights, door swing |
| `ROOF_AUTHORING_CLIENT_HANDOFF_2026-11-01.md` (schema 30) | Valid |
| `PROP_BACKEND_COMPLETION_CLIENT_HANDOFF_2026-11-01.md`, `PROP_CENSUS_CLIENT_HANDOFF_2026-11-01.md` | Valid, with the wall-mount corrections in section 6 |
| `FACTORY_COMPLETION_BACKEND_HANDOFF_2026-11-01.md` (cliffs and banks) | Valid, except "a contact may have no observed wall-face finishes": see section 4 |
| `WALL_WORKSHOP_BACKEND_HANDOFF_2026-11-01.md` (schema 29) | **Superseded**: see section 3 and `SHAPED_WALLS_AND_CLIFFS_CLIENT_HANDOFF_2026-11-01.md` |

## 2. Schema 28 and 30 (unchanged by the cleanup)

- **Schema 28:**
  - `ObjectLook.wall_base`: absent or null means legacy, otherwise `none`, `dark-timber`, `redwood`, `gray-stone`
    or `pale-stone`. It is an owner-level choice, and the full-replacement rule applies.
  - The faceted gray finish and 36 passive dressings (wall and floor keys) are listed in the appearance handoff.
  - `build_cliff_face(height_steps=…)`: use the published base/top span to pick the 1-, 3- or 4-step cliff art.
  - The door swing convention is relative to the owner and `boundary_direction`.
- **Schema 30:** `TileSurface.roof` (footprint, eave Z, openings, form, ridge axis), shared by a roof's slabs. Tile
  presence stays authoritative (fold vector `w17`).

## 3. Schema 31: shaped walls are drawn from artwork

Removed from the wire; do not implement them:
- `WorldObjectPlacement.touched_cells`;
- `height_profile`, `clip_bounds` and `removed_cells` on the wall assembly geometry;
- `construction_geometry` on ordinary walls.

Spell walls keep their `construction_geometry` exactly as before. Fold vector `w16` is gone.

The 26 shaped walls (14 straight, 4 diagonal, 8 curved) are ordinary one-cell objects:
- **Which art:** `item_id`, lining (`visual_variant_id`), `wall_base`, and `placement.orientation` (four turns, and
  with rising/falling ids the eight diagonal headings). The diagonal's ±45° placement matrices, bounds and overhang
  and the curves' ports come from the Factory packet (`ASSET_FACTORY_WALL_WORKSHOP_CLIENT_HANDOFF_2026-11-01.md`),
  not from the backend.
- **Height:** `placement.base_height_steps` to `top_height_steps` is the band span it fills: 10-ft walls 2 bands,
  half walls and tower curves 1, arena curves 2 starting 3 steps up.
- **Damage:** `placement.removed_bands` gives cut bands; a cut never removes every band. Destruction leaves the
  usual remnant.

**Known fidelity mismatch (the human's decision):** a shaped wall blocks movement, sight, light and propagation over
its whole cell in its bands. The art shows notches in broken tops, the empty halves of a diagonal cell and the
inside of a curve. In game those gaps do not pass sight or bodies, unless a whole band is cut. This departs from the
Factory production note ("do not keep a contradictory full-height slab"). Draw the art as delivered; do not open
gameplay gaps on the client.

## 4. Cliffs and banks

- **Placement:** a cliff or bank uses its existing placement fields. `position` is the owner anchor, which may be
  above the segment's top. `base_height_steps`/`top_height_steps` is the material span. Derive a segment's height
  from its span, not from a published tile at its top (the cliff handoff explains the `cliff_support_keys` issue).
- **Seen from below:** a piece whose material leaves its owner's storey (a tall face, or a stack piece hanging below
  its top floor) is published when its material is seen, so a ground observer receives every piece of an H2 + H2 + H4
  stack anchored at H8.
- **Faces (new):** such a piece now publishes `observed_faces`, the face toward a floor the seat sees beside it below
  its top. Its remote top floor alone shows none.
- **Short cliffs:** 1–2-step cliffs are published through their incident floors, as before Astra's change. They are
  no longer separate sense contacts.

## 5. Exterior wall faces over open air

A wall's outer face is published when its owner floor is visible and the far cell at the same height has no support
(an upper storey's exterior over air). Unchanged from `4de434f5f4`.

## 6. Props and mounts

- **Ladders:** `place_ladder` gives a real `LADDER` connector (10 ft of movement per 5-ft rise). Presentation key
  `traversal.wooden_ladder`.
- **Cages:** `place_cage` gives a gate (an ordinary door: lock, key, pick, force), bars on three edges
  (`environment.cage.{iron,wooden}_bars`, see-through, hand/light-weapon contact) and a roof slab two steps up. Each
  part keeps its own lifetime. Show the open entrance when the gate is open or destroyed.
- **Open stock:** the cargo boat, market stalls and wall shelves are lidless open storage with real inventory.
- **Wall mounts:**
  - `place_wall_prop` mounts signs, banners, hanging utensils, wall shelves and the rack in its static look
    (`compact_tools`) only.
  - A rack in a stocked look is `place_wall_rack`, with full, partly-empty and empty art.
  - The cresset (`place_empty_cresset`, or `place_cresset` with its torch) and the pump (`place_wall_pump`, dripping or
    dry) have their own recipes.
  - The candle (`place_wall_candle`) uses the fixed-light lifecycle. Its action labels still say "Wall Torch".
- **Crossbow turret:** `place_crossbow_turret` gives a fixed body, a 30-ft lane trap, and a rear lever whose action is
  "Fire Crossbow Turret" (one action, finite shots).
- **Limits:** not vehicles, crafting, hauling or new animations. Wreck art is not assumed where the source has none.

## 7. Acceptance

1. Adopt schema 31 through the regenerated SDK, and handshake on 31.
2. Shaped walls: every id in every orientation and band span, including raised arena curves, cut and destroyed walls;
   no reads of the removed fields.
3. A cliff stack seen from the ground shows every piece with its facing side, and short cliffs still show from their
   floors.
4. Wall bases, dressings, roofs and exterior faces as in their handoffs.
5. Props: ladder traversal, cage gate states, stocked racks against static racks, open market stock, turret firing.
6. Spell walls still draw from `construction_geometry`.
