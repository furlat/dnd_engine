# Roof authoring helper — 1 November 2026

The user relayed the client's requested first helper: footprint cells, eave Z,
material, explicit hatch openings, flat/gable/hip form and ridge axis. Backend
owns physics; client chooses the 57 vendor pieces, slopes, ridges and cutaway.
This is separate from the completed finite-wall work and the Factory cliff fix.

## Bounded implementation

- `place_roof` accepts that data and creates ordinary Tiles at eave Z, omitting
  openings. It preserves lower floors. Validate the entire request and reject
  occupied eave addresses before writing; rollback new cells on authoring failure.
- Opaque roofs block sight/light/effects across their horizontal slab, including
  from above. They do not block the entire storey. Flat roofs are walkable and
  landable. Gable/hip roofs are not walkable or landable; pitch is presentation.
  Use existing slab and movement rules, not new shape/raycast/movement systems.
- Add an optional immutable `RoofDefinition` to `TileSurface`: footprint, eave Z,
  openings, form, ridge axis. Material remains the surface's `base_material`.
  All cells of a roof share the same surface. Existing tile-look publication
  deduplicates this value. Adjacent roof groups retain their distinct footprints.
- This is authored layout, not a new owner or a promise that missing Tiles exist.
  Runtime Tile changes remain authoritative. The client must not reconstruct
  unobserved floor facts or hidden contents from roof metadata. Generic elevation
  edits must reject moving one tagged cell without replacing its authored layout.
- No art paths, vendor IDs, tile transition work, sloped walking, climbing,
  roof damage simulation, or hatch actuator/animation. Openings are real holes;
  this helper does not claim a newly functional closable hatch.
- Bump player schema and regenerate both SDKs. Update one client handoff with
  the exact fields and example. Ordinary non-roof surface serialization stays
  unchanged apart from the negotiated protocol identity.

## Acceptance and review

Batch-check flat landing, pitched landing rejection, upper/lower slab sight and
light, real holes, unchanged lower supports, distinct adjacent groups, invalid
input without mutation, rollback and stale elevation rejection. Use actual
worker publication and cold replay for the metadata and both SDK validations.
No new per-query solver work is introduced; geometry is the existing Tile set.

The required anti-OOP reviewer has reviewed the representation and identified
the stale generic elevation seam, included above. The plan-adherence/anti-slop
reviewer checks the finite helper and excludes additional roof gameplay. Both
review the finished implementation. Record actual results before completion.

## Implemented and qualified

`dnd/content/roofs.py:place_roof` creates ordinary roof Tiles and returns their
XYZ addresses. `dnd/types/roof.py:RoofDefinition` validates and canonicalizes
unique strict-integer cells, an opening subset that leaves at least one slab,
and the form/axis relationship. Material stays on TileSurface. Empty-address
admission is checked across outer authoring callbacks; GridMap also rechecks
its original Tile identity after native admission. Cleanup only owns this
helper's exact shared-surface Tiles and includes failure at batch-context exit.
Generic elevation edits reject stale roof metadata. No solver was changed.

First native/publication batch: 15 passed, three fixture failures (missing
slope_axis argument; incorrect pre-completion callback phase/removal API; packet
world_updates nesting). Six physics combinations already passed: all forms,
with and without a real opening, checked in both sight directions, propagation,
light, walking and supported flight landing.

Grouped qualification: 213 passed and one packet-inspection failure because
empty tile_looks is omitted on the wire. That inspection now reads optional
rows correctly; the corrected real-seat/reconnect/disk-only replay test passes.
After the admission/rollback review fixes, the complete roof-authoring, existing
world-modification and import-direction batch passes: 87 checks. It includes
current-cell/later-cell/opening callback conflicts, partial insertion rollback,
fatal batch observer rollback, stale height rejection and foreign Tile survival.
The TypeScript SDK suite passes all 96 checks, including roof admission. Python
SDK, schema equality and golden world folds are included in the 213 passing
checks. No full-suite or browser-rendering claim is made.

Schema 30 and both SDKs are regenerated. Digest:
93bfd37c52329490bb1d6eeb616f91647a72122fd6b5d6d30975fe962ec8fa25.
New golden vector w17 confirms authored footprint metadata does not recreate an
opening or removed roof slab and does not erase the lower floor. Ordinary
non-roof surfaces still omit the roof field entirely.

Both required reviews completed. The anti-OOP reviewer identified and verified
the reentrant admission and batch-exit cleanup fixes; no blocker remains. The
plan-adherence reviewer confirmed the exact client request and bounded scope.
TileLook deduplicates shared data per seat; native per-Tile logs still contain
the full surface value. No new per-query roof work or roof registry exists.
The client adoption entry point is
../handoffs/ROOF_AUTHORING_CLIENT_HANDOFF_2026-11-01.md.
