> **Asset repair addendum — 1 November.** The marked wall/base source artifacts are repaired and independently reviewed within the documented scope. Selected packet: `/mnt/c/Users/tommaso/Documents/assets/AssetsFactory/deliveries/2026-11-01-wall-artifact-repairs-v1/HANDOFF.md`; preview: http://127.0.0.1:8810/evidence/modular-wall-bases-2026-10-31/gallery-v7/ . This supersedes the in-progress artifact note below. Old face-bound films still require matching-source retargeting; backend data and runtime adoption remain separate.

# Production handoff: wall looks, optional bases and surface stencils

Requested by the user after review of modular-wall-bases gallery V6. Prepared 1 November 2026 from the 31 October authoring work. This is an implementation handoff, **not an implemented backend change or blanket artwork approval**.

## Outcome and current coverage

Let an environment author independently choose a wall finish, optional base style, and ordered permanent wall/floor decorations. Preserve the existing physical owner, material, elevation and gameplay. The renderer selects the appropriate straight, corner, end and opening pieces from the authored kit.

The actual backend checkout was inspected, rather than this chat's older worktree:

- Backend: `/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`, branch `features/astra-terrain`, HEAD `8c5ec8732f874002f70d9898b60278a9f877334a`.
- Client reference: `/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot`, HEAD `dd916e48aacc9074bb13d09a32b01a6e7460829e`.
- `BACKEND_SNAPSHOT.json` records the inspected file hashes. Concurrent production work may advance these checkouts; rebase the implementation against those changes.

| Requested capability | Already present | Required work |
|---|---|---|
| Wall looks and different finishes on opposite faces | `visual_variant_id`, `face_appearances`, `SurfaceAppearance`; 25 wall-look keys | Reuse these fields. Add the separately requested faceted gray look; consume the corrected source mappings. |
| Optional wall base | No dedicated selector | Add one optional passive owner-level selector, proposed name `wall_base`; carry it through the existing presentation/publication path. |
| Wall stencils | Ordered `SurfaceDecoration` rows; 34 registered wall dressings, plus four existing friezes | Add missing catalog entries and their actual qualified receiver profiles. Preserve existing selectors and restrictions. |
| Floor stencils | The same decoration value; 17 registered floor dressings, finite-patch placement/validation | Add missing entries using their authored extent/receiver data. Preserve support/elevation and wall-contact checks. |

**Counts are different things:** the wall inventory contains 138 source states in 18 named material families; these include geometry roles, profile variants and special receiving contexts. They are not 138 new server objects. The stencil union contains 87 logical dressing choices: 51 already registered and 36 proposed additions. Four already registered wall friezes remain additional independent decoration choices and are listed in `FRIEZE_CATALOG.json`. The 71-profile retargeting corpus is only a source subset: several profiles belong to one logical span/corner design, while other existing dressings are outside that corpus.

**Naming migration in progress:** production's `agent_docs/plans/ENVIRONMENT_CONTENT_NAMING_2026-10-31.md` requests neutral public `authored.*` names. The IDs shown as existing below are the actual inspected code snapshot, not a request to reverse that rename. Inventories retain audited/source IDs and provide `proposed_public_key` for the neutral name; production must reconcile these with its collision-checked final mapping. For new selectors, the proposed public names are `authored.wall_lining.gray_painted_stone_faceted`, `authored.stencil.<new motif>` and `authored.decal.<existing generated decal>`. Historical producer IDs/paths stay unchanged. This packet installs no aliases, migration dispatch or second naming system.

## A. Optional wall bases

Add a small optional `wall_base` value to the existing visual authoring value carried by a boundary owner. Proposed values:

| Value | Meaning |
|---|---|
| omitted / `null` | Preserve the previous content's rendering behavior. Do not silently migrate every old wall to a new trim. |
| `none` | Explicitly no optional base. Render a complete wall, without base rails or exposed-port returns. |
| `dark-timber` | Dark walnut moulded skirting. |
| `redwood` | Redwood moulded skirting. |
| `gray-stone` | Dressed gray stone plinth. |
| `pale-stone` | Dressed pale limestone plinth. |

The source kit is currently two-sided: choose **one style for the boundary owner**, independently of its per-face finishes. Different base materials on the two faces would need additional qualified face-separated trim; the current packet does not promise that combination. This constraint is about available art, not a reason to hardcode bases to wall colours.

`none` suppresses this optional kit. It cannot remove an intrinsic structural foundation from an unrelated original wall sprite. The new no-base receiver sources are complete bodies; do not produce them by hiding arbitrary old wall pixels.

Proposed authoring payload, **not accepted by the present backend**:

```json
{
  "wall_base": "redwood",
  "face_appearances": [
    {
      "face": "west",
      "appearance": {
        "appearance_key": "authored.wall_lining.blue_white_diamonds",
        "decorations": [
          {"appearance_key": "authored.stencil.candle-soot"}
        ]
      }
    }
  ]
}
```

Only the face/appearance/decoration structure is already implemented; the base field and the example's new stencil registration are proposed. Preserve the current precedence between whole-object visual variants and explicit face finishes.

The backend validates a supported boundary owner and known base value. It does not create an extra item, collision slab, support Tile, health pool or material layer. A stone-looking plinth on a wooden wall does not change the wall's damage rules. Forward the selection through real builders; do not merely add a field to a DTO that nobody consumes.

Client composition responsibilities:

- Select the measured F1/F8 profile, beaded fit where applicable, role, rotation, elevation and actual exposed faces. Headers have no base. Do not stretch a profile to a different wall thickness.
- Use combined corners in place of the replaced straight pieces. Do not draw all three overlapping bodies.
- Include the selected full-width return only at an exposed physical port. Omit it where another wall/structure closes that port at the same elevation, even if that neighbor has no base or a different base style. A style change alone is not an exposed wall end.
- Use the client's disclosed/remembered topology policy: unknown neighbors are not automatically empty. Do not query hidden objective neighbors to choose trim and thereby reveal them.
- Apply the parent's placement and turn once. Saved `x_negative` returns are already oriented; do not rotate them twice. Follow `role_ports` and the delivered port vectors, not screen-left assumptions.
- Follow the real parent assembly's damage/removal state. This packet supplies static intact trim, not independently simulated or freshly authored destruction debris.

Source kit: 64 base assets plus 24 selected exposed-port returns, each in ESWN. `BASE_STYLE_CATALOG.json` lists exact IDs; it does not imply every material/profile combination passed human review.

## B. All wall looks, including the two gray variants

Reuse `WALL_LININGS` and the existing per-face authoring path. `WALL_LOOK_COVERAGE.csv` maps every current source state to its logical appearance key, profile, role, exact source scene/hash, current client definition where present and qualification.

`WALL_LOGICAL_CATALOG.json` additionally accounts for **all 25 existing backend wall-look keys plus the proposed faceted look**. The three carved-face looks and four friezes sit outside the 138-state repair corpus; they remain existing choices, with their current client references preserved. Their inclusion in the catalog is not a claim that this repair pass re-rendered them.

- Corrected `white_plaster_v2` and `ochre_plaster_v2` sources implement the existing `triskelion.wall_lining.white_plaster` and `...ochre_plaster` choices. They do not need new structural item IDs.
- Keep `triskelion.wall_lining.gray_painted_stone` as the existing coursed treatment.
- Add **`authored.wall_lining.gray_painted_stone_faceted`** for the separately retained faceted treatment, aligned with production's naming migration. The inventory's corresponding pre-migration logical key is `triskelion.wall_lining.gray_painted_stone_faceted`. Do not overwrite or alias the two gray choices. The new faceted key is not registered at the audited backend snapshot; the source remains separately qualified/held as recorded in the inventory.
- Preserve the distinction between F1 red wood panelling and the F8 painted-red-wood look. They already map to separate backend look keys.
- Preserve the ceramic exposed and `with_matching_header` receiving contexts as distinct client source selections. A source role/context suffix is not another backend finish key.
- Keep the four existing friezes selectable above an independently chosen lining. Do not collapse them into the wall-base selector.

Existing backend authoring example:

```json
{
  "face_appearances": [
    {"face": "east", "appearance": {"appearance_key": "triskelion.wall_lining.red_wallpaper"}},
    {
      "face": "west",
      "appearance": {
        "appearance_key": "triskelion.wall_lining.white_plaster",
        "decorations": [
          {"appearance_key": "triskelion.wall_dressing.white_blood_high_impact"}
        ]
      }
    }
  ]
}
```

This establishes an accepted backend data shape, not universal client/art compatibility. Choose a real authored receiver rather than applying a wall print to an arbitrary door leaf. Secret-door camouflage already has its own appearance path; preserve that separation when carrying base choices too.

## C. Describe and select wall and floor stencils

Reuse `SurfaceAppearance.decorations` and `SurfaceDecoration`. They already provide a stable appearance key, finite two-component `anchor_offset`, quarter turns and ordered composition. Do not add a parallel stencil binding system or a runtime object for painted marks.

The attached logical catalog provides every dressing's key, receiver domain, authoring description, existing/new status and source references. Register the missing 36 entries: **14 new wall motifs, 10 new floor motifs, and 12 pre-existing generated decals** that are not registered in these backend dressing registries. The latter are not requests for new artwork. Retain all 51 existing dressing keys, including those outside the 71-profile retargeting corpus.

Use producer/profile data for dimensions and placement. Names are not enough to infer a footprint or wall contact requirement. Compiled IDs such as `motif.on.receiver`, ESWN image names and span-left/middle/right source roles are client/source addresses; they must not become additional server content keys. Reuse proven aliases in the catalog; do not merge similarly named soot, damp or web designs without a source equivalence record.

The 24 new motif choices are:

| Wall motifs | Intended visible mark |
|---|---|
| `moss-footing` | Local creeping moss at the wall foot. |
| `mineral-bloom` | Broken chalky salt/mineral deposits. |
| `rust-weeping` | Local rust-coloured drips below fittings. |
| `candle-soot` | A local soot fan above a candle position. |
| `rain-runnels` | Uneven weathering trails. |
| `ivy-climber` | Surface-clinging climbing foliage. |
| `lichen-islands` | Scattered crusty lichen colonies. |
| `torn-notice` | Torn notice/paper remnants. |
| `chalk-ward` | A worn chalk ward, visual only. |
| `prison-tallies` | Local scratched tally groups. |
| `claw-scores` | Superficial claw scoring, not structural damage. |
| `surface-web-fan` | A flat web fan bound to the receiver surface. |
| `surface-web-curtain` | Surface-bound web strands, not a blocking web volume. |
| `faded-frieze` | Worn decorative paint remnants. |

| Floor motifs | Intended visible mark |
|---|---|
| `mud-bootprints` | Tracked muddy footprints. |
| `cart-ruts` | Ground-surface wheel tracks. |
| `autumn-leaves` | A local scatter of leaves. |
| `straw-chaff` | Loose straw/chaff scatter. |
| `spilled-grain` | Grain scattered around a spill. |
| `candle-wax-pools` | Irregular pooled wax marks. |
| `cold-ash` | A localized cold ash patch. |
| `faded-floor-sigil` | Worn painted/chalk floor sigil, visual only. |
| `drag-scuffs` | Dragged-object scuffs on the surface. |
| `wine-ring-spill` | Wine rings and spill marks. |

All these slugs have producer prefix `factory.stencil.` and proposed public prefix `authored.stencil.`. The catalog also lists the 12 producer `created.decal.*` IDs and the legacy `triskelion.*` selections explicitly, alongside proposed neutral public keys. Four friezes use their existing wall-lining keys in decoration rows; preserve this admitted behavior through the coordinated rename.

### Placement and compatibility contracts

For floors, reuse `floor_dressing_surfaces`: a finite patch is clipped into disjoint fragments across actual support cells at the same physical elevation. Preserve the authored material/support; do not fill holes or jump stairs. Keep the old web edge/corner wall-contact checks and exact ceramic-bound fungus restrictions. A larger motif must not be stamped in full into every covered tile.

For walls, the current Godot consumer is more restrictive than the backend's general value type. Exact baked films require their authored receiver and face; the current single-film path rejects nonzero offsets and nonzero turns. Existing three-cell wall spans use **world-planar tangent offsets**, not `(horizontal UV, height)` coordinates. Do not use `anchor_offset[1]` to invent vertical sliding.

The producer's wall UV anchors/extents belong to the bake/projection recipe. They are not public world offsets. Free wall-height placement, arbitrary scale, arbitrary opacity, tint, and arbitrary rotation are not delivered by merely adding registry keys. First author/qualify another projection or implement and verify a compatible shared consumer if these controls are later required. For this handoff use the existing, supported transforms and named qualified layouts.

Every selectable entry needs its logical key, domain, human description, actual finite extent/anchor profile, supported receiver classes and exceptions, and ordered layer meaning. Descriptions are passive content descriptions. Moss does not add slippery terrain; a painted sigil does not cast a spell; blood pigment does not create a live residue effect; surface webs do not install a Web hazard.

The older fitted `heavy_cobweb` retains its exact wall/lining restriction. It is not the same asset as the new flat web motifs. Do not broaden it solely because the new motifs have many receiver pairings.

Use only admitted source/receiver pairs with matching parent hashes. Keep explicit unreadable/incompatible pair exclusions. Do not promise automatic scatter from this packet: the source corpus marks that qualification false. Ground textures may contain three source layouts, but the selected pairing banks do not thereby provide three admitted layouts for every receiver.

`STENCIL_RECEIVER_PAIRS.csv` preserves the exact historical pair identities and exclusion flags. The broad `receivers` array in `STENCIL_PROFILES.json` is an inventory of attempted pairings, **not an allowlist**. Even an unexcluded historical pair needs its present parent hash and art gate checked. For two existing backend entries, `triskelion.entrance.bone-scatter` and `triskelion.floor_dressing.dog_accessories`, this inventory has no producer/client mapping. Their existing backend placement declarations are preserved, but source recovery is still needed before claiming client readiness; do not request replacement artwork solely from that missing mapping.

## Implementation touchpoints and validation

Implement in small steps using the existing value types/builders:

1. Register the separate faceted wall key and missing dressing choices in `dnd/content/items/wall_appearances.py` and `dnd/content/surfaces.py`, using actual source constraints. Add descriptions to the existing content-authoring/catalog surface used by aesthetics; this inventory is input to that integration, not a second runtime registry.
2. Add the optional base choice to `dnd/items/visual_variants.py`; validate it only for applicable boundary recipes. Forward it through `environment_item_builders.py`, relevant `window_builders.py` wall parents and secret-door camouflage. Do not put a wall base on the independently animated insert by accident.
3. Carry it through the actual owner snapshot in `dnd/blocks/base_item.py`, `ItemPresentationState` in `dnd/core/item_types.py`, the appropriate `FloorItem`/`ObjectLook`/`ObjectState`/change fact path in `dnd/player/facts.py`, and publication/reduction in `dnd/player/world_publication.py` and `world_reduction.py`. Include `dnd/player/world_columns.py` split/join/column packing so transport cannot drop the value. Choose the appropriate existing look/state route rather than duplicating the field in every type indiscriminately. Include `dnd/core/concealment_types.py:Camouflage`: an undiscovered secret door publishes the camouflage's base, not the hidden real base. Avoid dropping the value in sparse updates, cold hydration, saved worlds or replay.
4. Regenerate protocol/schema/client artifacts using the project's current export workflow and version policy. Do not hand-edit generated SDK files or assume an old schema version from another handoff. The Godot authoring/composition side needs a base domain/selector consumer; that is client work, not a shader inference from colour.
5. Qualify exact client look/role/receiver mappings independently of backend key registration. Unknown keys/unsupported owner types must produce a clear authoring diagnostic. Never silently substitute the familiar F8 wall, a brown base or an approximate receiver.

Extend existing tests rather than building a parallel harness:

- `tests/engine/test_boundary_appearances.py`: base omitted/none/four values; both gray looks distinct; builders including window parent and camouflage; reject unknown/inapplicable selections; HP/AC/material/blocking/support/actions unchanged.
- `tests/player/test_face_appearances.py`: opposite-face visibility and remembered finishes remain separate; no hidden-face or hidden-neighbor leakage; retain base through snapshots, sparse changes, logs/cold reconstruction, including clearing a previously selected base to `none`.
- `tests/player/test_surface_appearances.py`: stencil catalog acceptance, order, supported transforms, finite patch coverage at real XYZ, receiver requirements and persistence. Assert the negative cases as well as round trips.
- Use the existing architecture/bounded-follow-up tests for parent/insert ownership and unchanged passage/support. Do not redefine stairs or cliff contacts.
- Client/art controls: actual isolated, joined, corner and opening structures; base present and absent; all ESWN; show the floors with and without front walls. Check parent registration, unsupported internal caps, pattern continuity and subpixel source ownership, not just one attractive overview.

## Source packets, readiness and active artifacts

Factory root: `/mnt/c/Users/tommaso/Documents/assets/AssetsFactory`.

- `deliveries/2026-10-31-modular-wall-bases-v2/`: `BANK.json`, `MOUNTS.json`, `HANDOFF.md` — 64 optional base sources.
- `deliveries/2026-10-31-wall-base-end-and-border-repair-v3/`: `PORT_RETURN_BANK.json`, `PORT_RETURN_SELECTION.json`, `WALL_RECEIVERS.json`, `MOUNTS_ADDENDUM.json`, `ADMISSION.json`, `HANDOFF.md` — selected V4b exposed returns and 21 repaired plaster bodies. Earlier flat-cap trials in the packet are held, not selected.
- `evidence/modular-wall-bases-2026-10-31/CURRENT_WALL_RECEIVERS.json`: exact current 138 receiver selections.
- `evidence/wall-finish-continuity-2026-10-31/grounded-finishes/selected-films154-v1/MANIFEST.json`: historical 71-profile/154-receiver pairing inventory. It includes per-pair exclusions; a filename match is insufficient after parent geometry changes.
- `library/authored/wall-stencil-material-art-v1/MOTIFS_V8.json`: current 14 new wall material motifs and bake intent. `library/authored/surface-stencils-v3/MOTIFS.json` retains the ten new floor motifs and older layout sources; do not restore its superseded wall artwork.

**Active human feedback reopens the marked art scope.** The V6 blue/white-diamond end-base chips, corner miter and coping artifacts are being repaired under `evidence/modular-wall-bases-2026-10-31/artifact-followup-2026-10-31/`. Raw Blender renders reproduce them, so they are not just browser crop/CIE effects. The coping repair applies to the shared printed-wall source cause across 42 states. Neither repaired candidates nor old matching films are automatically admitted by this document.

The 21 changed plaster sources need their bound films resampled. Any newly changed printed source also needs matching geometry/normal/depth/owner fields and reprojected films. Faceted-family art remains separately qualified. Keep registration, source review, art review, human approval and runtime adoption as separate statuses. Backend schema/catalog work can proceed while these exact art gates close.

## Attached inventories

Inventories are in `agent_docs/audits/triskelion-aesthetics-20261101/` and the Factory source folder `/mnt/c/Users/tommaso/Documents/assets/AssetsFactory/evidence/aesthetics-backend-handoff-2026-10-31/`. They are metadata/evidence; no artwork or runtime bindings were changed. Public naming is being migrated concurrently; follow the production rename map cited above.

- `BACKEND_SNAPSHOT.json` / `BACKEND_CURRENT_KEYS.json`: reproducible inspected code snapshot and currently registered keys.
- `BASE_STYLE_CATALOG.json`: proposed base values, exact base/return source IDs, and omission/none semantics.
- `WALL_LOOK_COVERAGE.csv`: all 138 source-role mappings and qualifications.
- `WALL_LOGICAL_CATALOG.json`: all 25 existing wall-look choices plus the proposed faceted variant, including existing carved looks outside the repair corpus.
- `STENCIL_LOGICAL_CATALOG.json` / `.csv`: 87 logical dressing choices, descriptions and existing/new status.
- `FRIEZE_CATALOG.json`: four existing frieze decoration choices.
- `STENCIL_PROFILES.json`: 71 source profiles, actual receiver-pair references/exclusions and mounting examples. Examples are evidence, not a promise of arbitrary placement.
- `STENCIL_RECEIVER_PAIRS.csv`: individual historical pair IDs and explicit exclusions; not a current runtime allowlist.
- `build_catalogs.py`: read-only inventory builder. `describe_catalogs.py` adds handoff descriptions and the frieze appendix. Run in that order to refresh the audit; review count/key changes before treating a later snapshot as this one.

Implementation is complete when aesthetics can enumerate/select these choices, persisted values reach the correct observed client owner, and the client resolves only exact qualified sources without altering physics or exposing hidden state. This handoff itself does not declare that implementation complete.
