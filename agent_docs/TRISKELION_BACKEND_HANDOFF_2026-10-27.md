# Triskelion backend content handoff

This is the backend delivery for the [authorized plan](plans/TRISKELION_READY_ASSETS_BACKEND_PLAN_2026-10-27.md).
No Godot files, artwork, room layouts or asset packs were changed. Final qualification
results are recorded in the plan. The [source reconciliation](TRISKELION_BACKEND_COVERAGE_2026-10-27.csv)
lists all 586 audit rows, their construction paths, selectors, evidence and remaining
client/source work. Its rows are source parts and frames, not 586 gameplay entities.

Client adoption can proceed for the supported content and schema 21 selectors.
Focused native/worker/replay/reconnect checks pass; both SDKs decode the 21 actual
worker packets. SDK suites pass 114 Python and 86 TypeScript checks. The full
default run finished with 7,886 passed, three failures and 21 expected failures.
All three failures are corrected and pass together in a 30-check focused rerun;
the mounting/factory fixes also passed their broader 59-check batch. No known
failure remains. The plan records the original failures and verification without
claiming an uninterrupted green full run. Bridges remain unsupported below.

## Additional asset follow-up: P0–P3

The [46-row additional plan](plans/TRISKELION_EXTRA_ASSETS_BACKEND_PLAN_2026-10-27.md)
and [coverage ledger](TRISKELION_EXTRA_ASSETS_BACKEND_COVERAGE_2026-10-27.csv) now
qualify P0–P3. P4–P8 remain in progress; this is not completion of all 46 rows.
Use **protocol 1/player schema 22** for this checkpoint. Schema21 below describes
the preceding delivery. No Godot files or artwork were changed.

New portable forms are `environment.container.glass_canister_grain_alcohol`,
`environment.container.glass_canister_witch_hazel` and
`environment.container.glass_canister_cotton`. `is_open` chooses the lid endpoint;
`visual_variant_id` is the named fill or `empty`, derived from actual supply stock.
The optional cotton moonstone is real concealed stock and does not keep the
canister visually full after cotton is taken. Destroyed integrity selects the
supplied empty remnant; refused spill remains accessible logical stock, not
visually embedded glass contents. Source elapsed opening/destruction animation
remains unqualified. No chemistry, poison or healing action is implied.

Consumer changes using existing packet fields:

- Keep `WorldUpdate.contents`/`contents_changed` keyed by container UUID, even
  without a floor object. A carried container can receive these rows.
- Whole contents replace that container's direct stock; keyed changes modify it.
  Closing or losing access retains last-disclosed memory, but does not grant
  continued sight. Closed or hidden ancestors prevent nested disclosure. Pickup
  must not erase known contents. Absent entry means never disclosed; empty means
  observed empty.
- Replace `ItemRecord.look` when present on an already known held item; omission
  retains it. A refill or depletion can change the look while identity stays fixed.
- Open/Close/Search Inside/Loot use ordinary advertised actions and commands.
  No new command endpoint is required.

Piles `rat_nest`, `monster_nest`, `garbage_pile` use the existing furniture namespace
and 1×1/2×2/1×1 normal passable footprints. The monster nest is searchable and
lidless with a fixed look, actual optional stock and no auto-spawn or invented
loot. Refuse supplies no new cover/Hide rule. Dog artwork is either
`triskelion.floor_dressing.dog_accessories` or three paired pickups
`gear.dog_bowls_pair`, `gear.rawhides_pair`, `gear.dog_brushes_pair`; it is not six
independent visual owners.

P2 glass uses `spatial_effect.environment.glass_shards.q0` through `.q3`: use the
published source anchor and orientation with the six fragment receivers; only
two authored core cells impose difficult terrain, with no injury. Selected fixed
object breaks opt in; Window97 does not globally start spawning glass. See the
plan for P1 variants and the two explicitly partial wall-decoration rows.

P3 qualification covers 142 surrounding checks,135 final-batch passes plus the
corrected nested-resource fixture's passing rerun,86 TypeScript SDK checks, and
112 actual packets from nine journals decoded in both SDKs. Those journals also
pass reconnect and cold replay. Performance and the final integrated suite are
P8 gates; none of the earlier memory-work timing gaps is waived here.

## Contract adoption

Use **protocol 1, player schema 21**, with the generated schema and identity in
`sdk/protocol/`. Python and TypeScript contracts are regenerated. A client pinned
to schema 20 must adopt the new identity and fields before connecting.
The [protocol README](../sdk/protocol/README.md) specifies the field semantics:

- `TileSurface.appearance` and `SurfaceLayer.appearance` carry design keys,
  quarter-turn rotation and bounded decorations. Physical materials still
  determine physical behavior. Coverings are ordered layers on existing support.
- `SurfaceLayer.coverage` distinguishes full cells, centered narrow strips and
  thresholds. Corner/edge/cap artwork composition remains a client responsibility.
- `ObjectState.face_appearances` and the corresponding sparse column disclose
  only observed wall faces, after camouflage. Replace appearances for observed
  faces, clearing omitted ones; retain remembered unseen faces. Do not put these
  values in a globally shared static object-look cache.
- Replacing a tile appearance uses the existing tile-replacement operation and
  a new tile UUID. Empty optional appearance values remain omitted.

The new assemblies use existing item, placement, open/closed, integrity, light
and connector facts. They add no command kind or client-specific action.

Combined-art components have explicit existing-field role selections:
`cabinet_false_back` on the back door, `cabinet_hook`/`cabinet_jug` on the
controls, and `cresset_installed_torch` on the installed torch. These identify
parts of the combined cabinet/cresset artwork instead of generic duplicate
door/lever/torch art. Their logical owners remain available for actions. Taking
or dropping the installed torch creates the ordinary portable-torch appearance.
No new public parent association or scene graph is introduced.

## Construction and gameplay

All paths below are backend modules. Construction requires the receiving floors,
walls and supports described by each recipe; none constructs a campaign room.

| Content | Construction and observable result |
| --- | --- |
| Floors, coverings and permanent floor dressing | `dnd.content.surfaces`: `build_floor_surface`, `with_floor_layer`, `floor_dressing_surfaces`. Static decoration creates no Web, blood residue, mould hazard or light. Old-web placement checks actual wall feet; fungal joints require the matching exposed ceramic tile and rotation. |
| Wall finishes and decoration | Existing wall/door/window builders and `build_authored_item(..., variant=...)` accept `ItemVisualVariantParameters`. Whole-object designs use `visual_variant_id`; independently finished sides use `face_appearances`. Keys live in `dnd.content.items.wall_appearances`. |
| Deer head and covered manikin | `deer_head` is admitted on `environment.furniture.mounted_antlers`. `concealed_green_bulging` belongs to `environment.door.alcove_curtain`; the real manikin remains behind the ordinary curtain. |
| Unfinished coffin | Use the existing `environment.furniture.unfinished_coffin`. The source entry needs a client remap, not another coffin state. |
| Fireplace aftermath | Large/huge/ornate/grand fireplace rubble has extent 2 and remains passable difficult terrain. Existing hearth fire remains its sole fire owner. |
| Mounted racks | `dnd.content.items.mounted_props.place_wall_rack` validates the exact supporting wall and adjacent coplanar receiving floor. The published parent wall identifies the mounting; the floor anchor receives debris. Real inventory, depletion and spill behavior are retained. |
| Door91 | `dnd.content.items.paired_doors.place_door91(position, direction)` creates two adjacent ordinary elegant-door leaves with `triskelion_91_left/right` variants. Either existing Open/Close action operates both after joint admission. Each leaf retains independent health; a destroyed leaf is never restored by operating its partner. |
| Window97 | `place_window("environment.window.triskelion_97", position, direction)` creates the masonry wall and transparent glass insert. Glass has AC 13 and 12 HP; sight passes, movement and propagation do not. Breaking destroys the whole insert including all three bars. The remaining masonry sill uses the native Small aperture/climb rule until the frame is destroyed. |
| Arches and Doorway89 | `dnd.content.items.static_architecture.place_opening` selects a one-/two-cell stone arch or the two-cell empty doorway. A finite passive owner has blocking piers and cleared opening bands. Header/pier/hardware source parts are not separate gameplay owners. |
| Overhead beams | `place_overhead_beam` validates two distinct intact F8 damp-stone terminal bearings and existing floors. The five-cell projected beam is fixed at H2, nonblocking and nonwalkable. Clean/singed select appearance; there is no structural-collapse simulation. |
| Timber/stone bridge | **Unsupported under the existing spatial contract.** A filled-bank boundary at H0–H2 also blocks ordinary H2 deck/landing sight and propagation, because those queries ignore wall height. Omitting it makes the bank falsely hollow. The attempted recipe and bridge owner IDs were removed; no approximation or new solver is shipped. |
| Spiral stairs | `place_spiral_stairs` validates the finite shaft, lower entrance and adjacent upper continuation. Existing `presentation_key` selects up/down source art; ordinary connector traversal changes the real endpoint. Room-specific receiver masks are not reusable stair types. Cross-map transfer is outside this delivery. |
| False-back cabinet | `dnd.content.items.cabinet_builders.place_cabinet_passage` composes a real chest, back door and concealed hook/jug controls. Either discovered control opens the back; the hook requires an open lid. The lid and back are independent. An occupied passage cannot close; opening the back or destroying the cabinet clears the route. |
| Cresset | `dnd.content.items.cresset_builders.place_cresset(wall_uuid, lit=...)` composes a holder and one real removable WallTorch. Holder variants are derived: `holding_unlit`, `holding_lit`, `empty`. Light/extinguish/Take Torch use existing actions. Destruction drops one portable torch on the receiving floor, preserving its light; taking it transfers the light to its carrier. No reinsertion is implemented. |

The architecture's passive owners are also admitted by the existing item factory
and UI inventory. Use the placement recipes for complete geometry and receiver
validation; constructing an unplaced owner alone does not establish an arch or beam.

## Content removals

Aegis Spark, its exclusive effect/training grant, and Necrotic Bless are removed
from live content and catalogs. The skeleton warlock receives ordinary Bless and
Bane with their ordinary ally/enemy targeting, slots, saves and concentration.
There is no replacement mixed spell or AI exception. Historical recordings are
not rewritten to another spell and no saved data is deleted.

## Evidence boundaries and remaining work

Both bridge assemblies remain a backend technical hold, covering five source
component rows. The [native capability probe](measurements/TRISKELION_BRIDGE_LIMIT_2026-10-27.json)
records the conflict. Resolving it needs separately authorized spatial work or
an explicitly accepted approximation; this plan requires neither to be invented.

Door91's native paired-door behavior is implemented; matching per-leaf artwork
is still being discussed with its creator. The old whole-door animation bank is
not proof of the new leaves' pivots, swing or collapse poses. The existing
secret-stone door's source open pose remains unqualified. The compact source retains motion/penetration review holds for the cabinet,
unfinished coffin, covered manikin and deer head (INDEX starts 30, 12, 74 and 81).
Recovered cresset starts 43/44 remain review-only, not production-ready, with no
exact review gate. Backend lifecycle and placement checks do not clear these
artwork qualifications.

The compact package's 128/134 matching count was never gameplay qualification.
The six exceptional selections are reconciled above, and native prop
construction/destruction, contents, mounting and stateful behavior have their
own checks. Pixel-level mesh clearance is not inferred from coarse collision.

Client work consists of adopting schema 21 and selecting/composing artwork from
these published facts. It was explicitly excluded from this backend task.
Earlier memory-work performance gates remain separate; content timings do not
close or waive them.
