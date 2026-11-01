# Shaped walls and tall cliffs: client handoff (schema 31, 1 November)

Backend branch `opus/saves-astra-again` (from `features/astra-terrain` a848912fc), not merged yet. This
supersedes the geometry-consumption parts of `WALL_WORKSHOP_BACKEND_HANDOFF_2026-11-01.md` (schema 29). Wall
bases, dressings (schema 28) and roofs (schema 30) are unchanged; their handoffs still apply.

## What changed on the wire (schema 31)

| Removed | Was |
|---|---|
| `WorldObjectPlacement.touched_cells` | overhang cells of a finite wall's solid |
| `height_profile`, `clip_bounds`, `removed_cells` on the wall assembly geometry | a finite wall's broken top, cell clip and cut cells |
| `construction_geometry` on ordinary (non-spell) walls | the exact segment or ring of a shaped wall |

Spell walls (Wall of Stone, Wall of Fire and others) still publish `construction_geometry` with its owner, exactly as
before. World fold vector `w16` (overhang membership) is gone; the others are unchanged. Regenerate or reinstall the
Python and TypeScript SDKs: the protocol identity is `sdk/protocol/protocol-identity.json`. Do not keep code that
reads the removed fields.

## Shaped walls: draw from artwork

The 26 shaped walls are ordinary objects, one cell each:
- 14 straight (`environment.wall.{dressed_stone,redwood}_{intact_control,broken_a,broken_b,broken_c,half,
  half_broken,full_to_half}`);
- 4 diagonal (`..._diagonal_{rising,falling}`);
- 8 curved (`environment.wall.{tower,arena}_curve_{1,2}[_broken]`).

What the published facts give you:
- **Which art:** `item_id` and `visual_variant_id` (the lining), plus `wall_base` when set.
- **Turn:** `placement.orientation` turns the artwork. The backend no longer sends a shape, so draw the diagonal,
  curve or broken top that the artwork has for that id.
- **Height:** `placement.base_height_steps` to `top_height_steps` is the band span the wall fills. It is
  `max(1, round(top / 5 ft))` bands from its mounting. The 10-ft walls fill 2 bands; the half walls, tower curves and
  broken tower curves fill 1; the arena curves fill 2, starting 3 steps up.
- **Cuts:** `placement.removed_bands` lists bands cut away by section damage. A cut never removes every band;
  that is destruction.
- **Destroyed:** a wall reaching `integrity: destroyed` leaves its usual cleared-remains remnant.

Gameplay, for what the client shows as walkable or targetable:
- the wall's cell is not walkable in its bands, and blocks sight, light and propagation there;
- creatures can stand in neighbouring cells and walk under a raised wall (the arena curves);
- you see over a 1-band wall (eyes are at 6 ft).

## Tall and stacked cliffs

Cliff and embankment pieces with any `height_steps` place as before (`base_height_steps` and `top_height_steps` on
the placement).

- **Seen from below:** a piece whose material leaves its owner floor's storey (a tall face, or a stack piece
  hanging below its top floor) is published when an observer sees its material. That is not only when the observer
  sees the floor it is anchored to, so a creature on the ground receives the faces of a 40-ft cliff stack in front
  of it.
- **Faces:** such a hanging piece now publishes `observed_faces`, namely the face toward a floor the seat sees
  beside it below its top. Previously it published none. Its remote top floor alone still shows no face.
- **Short cliffs:** 1–2-step cliffs are published through their incident floors as before.

## Acceptance for the client

1. Shaped walls render from their artwork in every orientation and band span, including raised arena curves,
   cut walls and destroyed remnants, with no reads of the removed fields.
2. A stacked cliff (for example H2 + H2 + H4 anchored at H8) seen from the ground shows every piece with its facing
   side.
3. Spell walls still draw from their `construction_geometry`.
