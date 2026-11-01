## Latest continuation: finite wall geometry, schema 29

The selected workshop wall profiles and run/opening helpers are implemented.
Adopt the optional construction geometry and placement membership additions
described in the [wall workshop handoff](WALL_WORKSHOP_BACKEND_HANDOFF_2026-11-01.md).
Both SDKs are updated. That document records the 26 exact native IDs, geometry
units, arena mounting height, destruction/cuts, validation and measured costs.
Earlier schema 28 and pending-work notes below describe their individual batches.
Dispenser destruction and the captured banner are complete as recorded next;
the older optional-request list is superseded for those two items.

## Client content continuation — dispenser and captured banner

The healing dispenser (`environment.arcane_device`) now has 27 HP, AC 17 and
ordinary object targeting/damage. At zero HP its existing owner remains with
`integrity=destroyed` and no healing action. Its intact Arcana requirement and
5 HP healing amount are unchanged. Use the already registered dispenser wreck.

New native ID: `environment.furniture.captured_wall_banner`. Author it with
`place_wall_prop(id, wall_uuid)`. This is the wall-mounted red trophy cloth,
separate from the unchanged freestanding `tall_red_banner/tattered_captured`.
It publishes `supported_by_uuid`, the adjacent floor receiver, cardinal mounting
orientation and normal intact/destroyed integrity. It has 8 HP and a two-step
visual extent; it never occupies walkable bands or blocks the receiving tile.
Damage to it or destruction of its supporting wall leaves its floor remnant.

Client binding still needed: map the new ID to the captured wall banner and
its `wall_captured_tattered` wreck source, not the freestanding wreck. The
Factory source is `deliveries/selected-banner-wreck-v5-candidate/source_capture/RELOCATED_SOURCE_BANK.json`.
Keep the source mount transform for the intact cloth and the H0 receiver for
its remnant. No artwork is moved by this backend change. No schema/SDK change.

# Environment appearances and original client requests — 1 November 2026

## Current follow-up: upper walls over open air

The required face-publication issue in the client's current
`agent_docs/HANDOFF_TO_BACKEND_2026-11-01.md` is fixed on `features/astra-terrain`.
The schema remains **28**; no SDK regeneration or new client field is needed.

- When a boundary's owning support is visible and the opposite incident cell
  has no floor at that exact Z, its outer face is now disclosed too. A floor
  below or above that cell does not suppress the exterior finish.
- If both incident cells have supports at that Z, each face still requires its
  own visible incident support. An unseen opposite room's finish stays hidden.
- Adding/removing the neighbouring floor refreshes the affected boundary through
  the existing world index. No new visibility solver, air tiles or map-wide scan.
- The same observed-face set drives appearance, residue and update metadata.
  Camouflage still publishes only its fake appearance, and hidden objects still
  require the existing observation gate. A face that becomes hidden retains the
  client's previous memory; it does not receive unseen paint changes.

The client should continue consuming disclosed `face_appearances` normally. The
provided two-storey exterior case no longer needs a bare-wall visual fallback
when its owner support is visible and the outside has no same-height support.

Validation: **62 focused checks passed**, covering all cardinal orientations,
upper support configurations, hidden faces/objects, camouflage, initial wire and
cold replay, neighbouring support edits, re-entry/finish removal, existing object
look/stamp behavior and the native appearance/glass/rubble publication replay.
The boundary-definition architecture check and both source reviews pass. No
claim of a new full-suite or renderer run.

Optional requests remain separate:

- `environment.arcane_device` still has no health/destruction profile. No healing
  gameplay change is bundled with this publication fix.
- `environment.furniture.hanging_banner` already has `place_wall_prop` support,
  but it is not the captured banner requested here. That artwork currently maps
  to `environment.furniture.tall_red_banner`, variant `tattered_captured`, with a
  freestanding physical recipe. Its specific wall-mount request remains open.
- The `opus/vertical-map` maps have not been adopted.

The human's Factory wall workshop is queued in the environment appearance plan:
physical half/broken wall states and supported assemblies first; actual diagonal
and curve representation requires review of the supplied geometry. Existing
wall-base/film fields are reused. No workshop implementation is included here.

---

Backend branch: `features/astra-terrain`. Neutral public names were committed in
backend `0dafa8f26e` and Godot `0fa1b336f`. The subsequent backend implementation
adds owner bases, one wall finish and 36 passive dressing choices, forwards real
cliff heights, and defines door swing. It imports no artwork and implements no
new rendering or physics system.

## Contract adoption

Player schema **28**, protocol **1**. Rebuild/reinstall the generated Python or
TypeScript SDK and adopt the generated contract through the client's normal
import workflow. Existing schema-27 identity checks must not be bypassed.
The current identity is in `sdk/protocol/protocol-identity.json`.

`ObjectLook.wall_base` is optional and nullable:

| Value | Rendering meaning |
|---|---|
| absent / null | Existing content's previous rendering behavior |
| `none` | No optional trim kit |
| `dark-timber` | Dark timber skirting |
| `redwood` | Redwood skirting |
| `gray-stone` | Gray stone plinth |
| `pale-stone` | Pale stone plinth |

The selection belongs to the boundary owner, not its separate faces. It does
not change the physical material, health, supports, movement, sight, actions or
destruction behavior. `none` cannot remove an intrinsic foundation from an
unrelated original sprite. Window parents own the selection; their independently
animated inserts reject it. Secret-door camouflage carries its own selection,
which is all an undiscovered seat receives.

Follow the existing **full replacement** rule for ObjectLook: when a look row
arrives, absent/null `wall_base` resets the previous selection to legacy behavior;
an absent look row retains the last look. `none` is an explicit value, not null.
There is no second field in ObjectState or its packed columns. Native snapshots,
FloorItem, split/join, cold projection and objective-log serialization carry it.
A changed look now defeats re-entry suppression even when ObjectState stayed
equal; otherwise a change made out of sight could remain stale after re-entry.

Example native authoring:

```python
wall = build_solid_wall("environment.wall.fantasy_a1", source_uuid,
    variant=ItemVisualVariantParameters(
        wall_base="redwood",
        face_appearances=(FaceAppearance(face=CardinalDirection.WEST,
            appearance=SurfaceAppearance(
                appearance_key="authored.wall_lining.gray_painted_stone_faceted",
                decorations=(SurfaceDecoration(
                    appearance_key="authored.stencil.candle-soot"),))),)))
```

These are the existing constructors/types, not a new endpoint. Applicable
boundary builders validate the base; unrelated recipes reject it.

## Finish and dressing choices

`authored.wall_lining.gray_painted_stone_faceted` is distinct from the existing
coursed `authored.wall_lining.gray_painted_stone`. Existing whole-object versus
per-face appearance precedence is unchanged. All 51 old dressings and four
frieze decorations remain admitted. The existing registries now carry passive
human descriptions: `WALL_DRESSINGS` maps keys to a small profile containing
description and fixed-transform restriction; `FLOOR_DRESSINGS` keeps its existing
placement profile and adds description. Neither depends on producer files.

New wall keys (zero decoration offset/turn and zero containing appearance turn):

- `authored.stencil.`: `moss-footing`, `mineral-bloom`, `rust-weeping`,
  `candle-soot`, `rain-runnels`, `ivy-climber`, `lichen-islands`, `torn-notice`,
  `chalk-ward`, `prison-tallies`, `claw-scores`, `surface-web-fan`,
  `surface-web-curtain`, `faded-frieze`.
- `authored.decal.`: `candle-soot`, `damp-streaks`, `wall-crack`, `watermark`.

Each uses its named, receiver-qualified film layout. The two candle-soot keys
are different supplied designs. Producer UV anchors are not public offsets;
the existing older spans retain world-planar tangent offsets. The exact fitted
`heavy_cobweb` restriction is unchanged.

New ground choices use `floor_dressing_surfaces` and its centered, finite grid
footprint. Apply the returned surfaces through ordinary world authoring. Each
fragment keeps its offset to the single shared patch; do not repeat the whole
motif in every receiving tile. Missing supports, different heights, old web
wall contacts and ceramic-fungus receiver restrictions retain their checks.

| Ground key | Width × depth, in tiles |
|---|---|
| `authored.decal.dirt-scuff` | 0.8 × 0.6 |
| `authored.decal.moss-damp` | 0.8 × 0.8 |
| `authored.decal.plaster-chips` | 0.8 × 0.8 |
| `authored.decal.shoe-scuffs` | 0.7 × 0.5 |
| `authored.decal.soot` | 1 × 1 |
| `authored.decal.straw` | 0.8 × 0.8 |
| `authored.decal.wax-drips` | 0.4 × 0.6 |
| `authored.decal.wine-spill` | 0.7 × 0.7 |
| `authored.stencil.mud-bootprints`, `cart-ruts`, `autumn-leaves`, `straw-chaff`, `spilled-grain`, `candle-wax-pools`, `cold-ash`, `faded-floor-sigil`, `drag-scuffs`, `wine-ring-spill` | 1 × 1 each; every slug uses the `authored.stencil.` prefix |

These are passive appearance layers. No slipperiness, live residue, magic, Web
hazard, loot or damage is installed. Actual floor material and support remain
the author's existing values.

## Original required client requests

`build_cliff_face(height_steps=...)` now accepts positive integral heights;
omitting the argument preserves the previous two-step default. The XYZ scene
forwards each authored row height. Use the published base/top span to select
the delivered one-, three- or four-step cliff instead of assuming two steps.

Door swing is relative to the owning support and `boundary_direction`:

| Boundary direction | Outward side | Inward side |
|---|---|---|
| east | neighboring +X cell | owner cell |
| north | neighboring +Y cell | owner cell |
| west | neighboring −X cell | owner cell |
| south | neighboring −Y cell | owner cell |

This convention is now documented in the native enum and generated wire schema.
Camera rotation does not redefine it. There is no swept leaf collision model.
The optional dispenser wreck and wall-mounted captured banner requests remain
outside this delivery.

## Remaining client and artwork work

Consume the owner-level selector and compose only qualified wall bodies, bases,
corners and exposed-port returns. Follow the parent's placement and damage state.
Headers have no base. A joined neighbor suppresses an exposed-end return even if
its base style differs; unknown topology must not be treated as objective empty
space. Use the client's disclosed/remembered topology, not hidden world data.

Select exact F1/F8 profile, receiver, role and ESWN sources. Combined corners
replace straight pieces. Do not double-rotate the saved return orientation.
Register the new finish/films through the existing client art workflow only
after their actual receiver mappings are qualified. Producer geometry, hashes,
masks, UVs, broad attempted-pair arrays and source roles are not backend runtime
fields or allowlists. The producer's 1 November addendum marks the documented
wall/base repairs as reviewed. Matching-source film retargeting, exact receiver
qualification and runtime adoption remain separate; registration here does not
certify the faceted family's artwork.

The [producer input](../TRISKELION_AESTHETICS_BASES_WALLS_STENCILS_HANDOFF_2026-11-01.md)
contains the source-packet locations and outstanding art gates. The
[hosted catalogue](http://localhost:8798/TERRAIN_CONTENT_INDEX_2026-10-31.html)
separates native content from current client mappings. No new artwork was moved
into either repository by this backend implementation.

## Validation

Results are recorded in the [implementation plan](../plans/ENVIRONMENT_APPEARANCE_CONTENT_PLAN_2026-11-01.md).
Client acceptance should cover both faces independently, omitted/null/none bases,
isolated/joined/corner/opening structures in every orientation, unseen changes
followed by re-entry, hidden door camouflage, window parent destruction, and
the actual one-/three-/four-step cliff selection. Backend tests do not certify
these client visuals.
