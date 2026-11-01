# Backend readiness for the Factory completion delivery

The eight categories in the client's `ASSET_FACTORY_CLIENT_COMPLETION_HANDOFF_2026-11-01.md`
have been checked. The missing backend work was observation/publication of tall
and stacked cliffs; that fix is now implemented and tested. No Godot or artwork
files changed. Material transitions remain deferred.

## Cliffs and banks

Cliffs/banks now emit normal object contacts when their actual material is
visible, even if their source support is much higher. Full H8, H4+H4 and
H2+H2+H4 pieces retain independent identities and lifetimes. The real-seat test
receives all six objects and reproduces their independent removal from spools
and a disk-only game log. Cardinal views, darkness, fog, range, intervening walls
and ceilings, and upper-only blocker changes have native coverage.

Use each object's existing placement:

- `position`: source/owner support anchor; it may be above this segment's top.
- `base_height_steps` / `top_height_steps`: actual material span.
- `boundary_direction`: the owning edge.
- `covered_supports`: ownership, not a request to invent or reveal floor cells.

The client's current `cliff_support_keys` lookup at segment top height is not
valid for a middle segment anchored on H8 but ending at H4. Retain the published
source owner, derive the segment's height from its span, and apply the Factory
source-origin shift once. Do not require an already-published Tile at the
segment's top. Observing a cliff is not permission to publish its unseen upper
floor or contents. A contact may therefore have no observed wall-face finishes.

Use the Factory's full/top/middle/bottom and seven-phase material selection
rules. Those source choices remain client presentation; no asset filenames,
stack-role IDs or renderer calibration were added to the engine.

## Other delivery categories

| Category | Backend status / client adoption |
|---|---|
| A1/C7/C9 door labels | Existing outward convention is correct. Remove the client's old compensating inversion when adopting corrected banks. |
| Six Desert remembered rests | Existing door ID, mechanism, open state, swing and destruction state suffice. |
| Gatehouse continuation stock | Existing wall/door composition; source pivots/canvas/origins stay client-side. |
| Earth H1/H2 bank corner | Existing independent bank/cliff owners and spans; use the new contact delivery. |
| Four ground layers | Existing `authored.entrance.reuse.cobbles`, `pebbles`, `trash_timber`, `leaves` remain passive surface layers. |
| Ceramic records | Existing selectors retained; matching-header reveals and marked-entrance binding are client composition. |
| Optional wall bases | Existing `wall_base` and face appearances; select exposed returns and omit joined trim in the client. |

Cliff repair requires no schema/SDK change. Grouped validation: 307 checks;
after the sample batching optimization, 22 focused native/publication/replay/
incremental-oracle checks. This is not a full-suite or Factory-art qualification.
Exact cost evidence and remaining limits are in the
[readiness plan](../plans/FACTORY_COMPLETION_BACKEND_READINESS_PLAN_2026-11-01.md).

The subsequently requested roof helper is also implemented. Its optional
TileSurface metadata advances the combined delivery to schema 30; see the
[roof client handoff](ROOF_AUTHORING_CLIENT_HANDOFF_2026-11-01.md).
