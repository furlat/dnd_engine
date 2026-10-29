# Triskelion backend content handoff

The XYZ branch restores the bridge banks and playable space below platform113. See the [29 October feature-branch handoff](XYZ_TRISKELION_CONTENT_HANDOFF_2026-10-29.md) for exact recipes, selectors, evidence and remaining qualification. The schema-24 delivery and limitations below are historical; functional physical hatch115 remains unimplemented.

This is the backend delivery for the [authorized plan](plans/TRISKELION_READY_ASSETS_BACKEND_PLAN_2026-10-27.md).
No Godot files, artwork, room layouts or asset packs were changed. Final qualification
results are recorded in the plan. The [source reconciliation](TRISKELION_BACKEND_COVERAGE_2026-10-27.csv)
lists all 586 audit rows, their construction paths, selectors, evidence and remaining
client/source work. Its rows are source parts and frames, not 586 gameplay entities.

The current bounded follow-up uses schema 24 below. This opening qualification
record describes the preceding schema 21 delivery.
Focused native/worker/replay/reconnect checks pass; both SDKs decode the 21 actual
worker packets. SDK suites pass 114 Python and 86 TypeScript checks. The full
default run finished with 7,886 passed, three failures and 21 expected failures.
All three failures are corrected and pass together in a 30-check focused rerun;
the mounting/factory fixes also passed their broader 59-check batch. No known
failure remains. The plan records the original failures and verification without
claiming an uninterrupted green full run. Bridges remain unsupported below.

## 28 October bounded follow-up — schema 24

All eight corrected backend entries are implemented and qualified. Full default:
7,979 passed / 4 failed / 21 expected failures; the four old door-fixture failures
were corrected and pass in the 285-check rerun. SDK suites pass 114 Python / 86
TypeScript; both decode 158 packets from 12 distinct worker journals with reconnect
and cold replay. [Detailed results and targeted cost profiles](measurements/triskelion-extra-2026-10-27/bounded-2026-10-28/RESULTS.md)
retain the original failures and measurement limits. Bridges 42/43 and functional
through-floor hatch 115 remain deferred.
No Godot or artwork files changed. Portable items remain inventory-only while carried.

Use **protocol 1/player schema 24** and the regenerated SDK exports. There are no
new wire fields. The semantic change is that a boundary owner can occupy several
contiguous edges: `covered_supports` contains every owner-side Tile, all using
`boundary_direction`. The opposite incident cell belongs to each edge. Use this
footprint for placement, visibility/reset membership and hit areas; do not reduce
a boundary to `position`. One object UUID still identifies one state/damage target.

| Content | Backend entry and consumer facts |
| --- | --- |
| Door92 | `place_door92(position, direction)` / `environment.door.triskelion_92`: one double-hinged door over four edges, one Open/Close state and HP pool. Anchor is the first edge; span proceeds counterclockwise from its boundary direction. Opening, breaking and retiring update all edges. Existing double-hinged mechanism drives both drawn leaves. |
| Window99 | `place_window("environment.window.triskelion_99", ...)` produces `.wall` and `.insert` identities. Glass has a 7ft authored contact point above placement base; reach uses actor support elevation. Sight passes through glass, propagation requires breaking it. There is **no ordinary traversal even after glass breaks**; destroying the frame clears the edge. This is the explicit high-sill policy, without vertical ray/body simulation. |
| Floorboard175 | `build_floorboard_cache()` returns `cover` and `chest`. Populate chest loot before placing the cover. The existing loose-floorboards identity is a searchable/openable container: discover, open, retrieve the actual chest, then open/loot it in inventory. Closed cover blocks known-target attacks and stale commands. Breaking the cover spills the intact chest with its loot. No cavity floor or held graphics. |
| Waterfall311 | `place_waterfall_ribbon(lip_position, orientation=...)` now takes the **lip** Tile, not the lower receiver. `triskelion.waterfall311.ribbon` hangs three steps below that lip: source H0 aligns to `top_height_steps`, never added twice. Terrain can drop 40ft or have no receiving Tile; no floor/drop depth is created by the appearance. Complete art coverage is a separate composition choice. |
| Platform113 | Existing sixteen `deck_cell_a/b` Tile appearances include their posts/joists. New `triskelion.platform113.edge_fascia` / `.corner_fascia` decorations select eight edge strips and four corners. A corner replaces its two strips. Source bodies/finishes are drawn from Tile elevation minus two steps. The sixteen elevated Tiles supply the walkable top. |
| Skylight109 | `place_skylight(position, ceiling_height_steps=...)` publishes `triskelion.skylight109.opening`: one passive 6×6 perimeter with a 4×4 empty center, selecting ring plus independent visual shaft. Outer minimum anchor is `position`; inner minimum is local (1,1), center (2.5,2.5). Source frame modules sit at authored ceiling height. No opaque diagnostic posts, ground removal, emitted light or roof traversal. |
| Corner web299 | `triskelion.wall_dressing.corner_cobweb` on the adjoining faces of two authored walls, using ordinary `face_appearances`. Each wall owns/discloses its selected face; clip/compose the source across those faces. No F10/material requirement or gameplay Web condition. |
| Handprints300 | `triskelion.wall_dressing.bloody_handprint_palm` and `.bloody_handprint_drag` through ordinary face decorations. Independent of physical wall material; opposite-face disclosure remains private. |

The white-mermaid cabinet also now requires **front open AND back open/absent**
for passage. Jug activation can open the back while the front remains closed;
that still blocks the route. Body `is_open` selects the front pose, while
`white_mermaid_secret_open` / `white_mermaid_secret_removed` select back state.
Do not infer front opening from the back variant. Destroying the body clears the
route. Closing either obstructing part while occupied is rejected.

Optional undercroft/roof play, height-dependent occlusion and vertical targeting
remain later XYZ work. These do not hold the bounded platform/skylight content.
The producer confirmed that two middle shelves in the old cabinet obstructed the
route and supplied the [passage source bank](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/additional-assets-ready-2026-10-27/spatial-followup-2026-10-27/openings/cabinet-passage-v1/SOURCE_BANK.json>).
Use this derivative from the initial closed state; shelves must not disappear
only when the back opens. It retains the existing selectors, so no additional
backend identity/state is needed. The producer's measured route is about 0.624
cells wide by 1.105H; those source dimensions do not add a new actor-fit/step gate
to the coarse gameplay model. The original shelfed bank remains a separate source.
The [visual follow-up](TRISKELION_VISUAL_SCOPE_HANDOFF_2026-10-28.md) records this
response and the remaining producer queue.

## Earlier implementation push: P4–P7

The supported implementation is committed as `6735f041e5`. P8 qualification is
complete: final content 80 checks, world/log 34 checks, SDK 114 Python / 86 TypeScript,
and both decoders accepting 148 packets from 11 worker journals. The default run
had 7,938 passes and 25 failures; all named failures have passing focused corrections.
It was not rerun in full. Inactive costs show no observed regression; active chain
and warmed glass cleanup remain stable. See the [cost evidence](measurements/triskelion-extra-2026-10-27/p8/COST_RESULTS.md).
That delivery used **protocol 1/player schema 23**, superseding schema22.
The current follow-up above uses schema24. No Godot or artwork files changed.

Portable props are **inventory-only while carried**. Their item identity, stock
and appearance facts support inventory display and world placement after a drop;
they do not request hand attachments, holding poses or carried-prop rendering.
The human explicitly excludes that graphical work. Existing weapon rendering is
outside this request. Wall-chain condition attachments below are separate.

### Chains and VFX

`place_wall_chains(wall_uuid, profile="human" | "golem")` in
`dnd/content/items/chain_builders.py` mounts on the exact painted-redwood F8 face
and its neighboring floor. Human cuffs admit Small/Medium; golem cuffs admit
Large. Those are authored gameplay sizes, not certification of arbitrary rigs.
Bind with chains costs one action and contests Athletics against the target's
better Athletics/Acrobatics; ties fail. Incapacitated targets have no opposition.
Release chains costs a helper one action. The prisoner gets Force chains/Slip
chains, DC15, through the existing physical-restraint actions. Movement away,
fixture loss and terminal target retirement release this exact owned restraint;
other independent restraints survive. It is Restrained, not Paralyzed.

The bound condition publishes `ConditionState.fixture_uuid` only when the fixture
is visually observed. Replace state on update: omitted UUID clears the rendered
attachment even if the controlled prisoner remains known. The fixture uses
`human_matching_idle` / `human_bound_reference`, or the corresponding `golem_`
keys. Use the producer's matching idle and attachment references, not the old
unmatched chain art. Cuff routing and deformation on actual creature rigs remain
client/VFX work; no procedural chain solver is implied.

### Openings and wardrobe

- `place_window("environment.window.triskelion_98", position, direction)`:
  real frame plus glass sash, inward80° source sweep, ordinary Open/Close.
  Closed glass blocks movement/propagation and permits sight. Open/broken insert
  admits the native Small aperture. Do not render the obsolete outward sweep.
- Window101/103 use the corresponding `place_window` families with active
  retained muntins/lead. Then call `place_window_shards(assembly)` to author the
  independent floor deposit. 101 reuses the glass293 floor-only source (plain transparent Window101 glass): six actual
  receivers, two difficult cells. 103 uses its own one-receiver ground selection;
  attached fragments remain on the insert. No injury trigger. Floor admission
  failure preserves the already accepted window; retirement preserves shards.
- `place_door95` authors the retained chewed leaf with HP10 and a Tiny-only crawl
  connector at double terrain cost, plus hand/light-weapon reach. Normal opening
  clears the leaf. The jagged source ceilingH.144–.443 is approximated by the
  native Tiny size gate, not an exact per-body clearance calculation.
- `place_wardrobe_passage` adds the searchable wardrobe, concealed back and
  interior hook. Open Chest admits the hook; discovery and Toggle Lever open the
  back. Both front and back must be open to clear the body passage. Occupancy
  rejects closure; destroying the body clears its components. The back retains
  a Small aperture and normal walking cannot bypass it. Source .542-cell width,
  1.132H opening and .126/.131H floor/sill remain in artwork; native supports are
  three coplanar cells with a sub-step threshold approximation. Larger actors
  may enter the cleared body cell, but cannot traverse the Small back aperture.
  Front `is_open` and `wardrobe116.back_closed/back_open` select independent
  components, including front-closed/back-open. The fixed/front_pair/back_hook
  derivative now supplies that composition; the old combined-state art limit
  is cleared. The earlier white-mermaid cabinet remains supported.

Aperture connector `frame_uuid` is recorded and subjectively disclosed. The
wardrobe route, including its removal UUID, is not published just because its
floor cells are visible. Ordinary action discovery uses the same frame contacts.

### Client delta added during qualification

`place_door91` now admits one independent fixed masonry owner,
`triskelion.door91.frame`, with both ordinary leaves. It uses the source's four
local cells(0,−1),(0,0),(0,1),(0,2): solid H2 outer piers and clear central opening.
Render frame_-1/0/1/2 from that owner's anchor/orientation, independently of leaf
state; add no extra boundary-half-cell offset to the source module registration.
The recipe validates all frame and leaf receiver floors at one height and clear
outer piers, including changes during admission. Opening, destruction or retirement
of either leaf preserves the masonry. Leaves retain existing swing behavior;
the recipe still returns its two leaf objects and publishes the fixed owner as
an ordinary world object. No generic assembly graph was added.

The white-mermaid cabinet now derives `white_mermaid_secret_open` only for an
intact open back, and `white_mermaid_secret_removed` for destroyed/absent back.
The wardrobe analog is `wardrobe116.back_removed`. These are ordinary current
body appearances, including after direct back retirement; fresh observation,
reconnect and replay need no local transition history or private UUID association.
Concealed controls retain ordinary disclosure. Independent component artwork is
producer/client work; do not draw the intact swung back for the removed key.

### Water and finite architecture

`river_surface` authors one swimming surface (walking0/swimming1), key
`triskelion.river310.surface`; source flow is −X at quarter0. There is no second
playable bed, diving/current force or ten-foot depth simulation. `place_river_arch`
uses solid piers and two real water receivers; its baked −.36328125X source offset
must not be applied twice. `dry_trench` authors eight 4×2 lower dry supports,
default depth2, key `triskelion.trench312.dry_lower_bed`; depth is an author choice.

`place_timber_stairs` needs two H0 lower landings and two H2 upper landings around
its unchanged 2×3 flight. At orientation EAST, lower endpoints are anchor+(0/1,3)
and upper endpoints anchor+(0/1,−1). It creates two native vertical-stair routes
costing25ft for the full flight; no intermediate stops/triggers. Source draw
origin is min anchor+(.5,−2.5,0), with twelve fractional risers; do not add H2 a
second time. Retiring the owner normally removes both connectors. A pre-existing
connector-removal veto can retain a stale record; the owner gate prevents its
use. Cancellation-safe connector retirement remains a shared lifecycle limitation.

`place_waterfall_ribbon` now takes only the lip receiver, with its three-step
appearance hanging below it. Select `triskelion.waterfall311.ribbon` from the
placement top, matching sourceH−3→0. Terrain depth and any receiving floor are
independent. The source remains15ft; visual coverage of the entire40ft drop and
falling damage are separate.

`place_wall_pump(wall_uuid, dripping=True)` mounts the broken dry-resource pump;
visual dripping does not make it a working water supply. Source outward normal
is+Y; the mounting recipe supplies its orientation. The independently authored
`triskelion.water313.pump_puddle` floor dressing is1×1 on the exact receiving
floor; use `floor_dressing_surfaces` before item placement and preserve the floor's
physical data when writing it. Source impact is local(0,+.275,H0). Bathtub keys
`dry/dripping` and `huge_dry/huge_dripping` select airborne and parent-local basin
water. The basin receiver is curved at sourceH.1151, never floor dressing. These
appearances add no Wet, continuous flow or fill clock.

### Remaining spatial limits

Bridges42/43 and functional hatch115 remain deferred by the human. A playable
undercroft, simultaneous upper/lower space at the same XY, roof traversal,
height-dependent occlusion and vertical targeting remain later work. The eight
bounded entries and cabinet repair are implemented as documented above; the old
wide-door, high-window, floorboard and skylight recipe failures no longer block
them. The current46-row ledger records43 implemented /3 deferred XYZ entries.

## Earlier additional checkpoint: P0–P3

The [46-row additional plan](plans/TRISKELION_EXTRA_ASSETS_BACKEND_PLAN_2026-10-27.md)
and [coverage ledger](TRISKELION_EXTRA_ASSETS_BACKEND_COVERAGE_2026-10-27.csv) now
qualified P0–P3 at that earlier checkpoint. The P4–P7 section above supersedes
its implementation status; this historical record does not certify all46 rows.
Use **protocol 1/player schema 22** for this checkpoint. Schema21 below describes
the preceding delivery. No Godot files or artwork were changed.

New portable forms are `environment.container.glass_canister_grain_alcohol`,
`environment.container.glass_canister_witch_hazel` and
`environment.container.glass_canister_cotton`. `is_open` chooses the lid endpoint;
`visual_variant_id` is the named fill or `empty`, derived from actual supply stock.
The optional cotton moonstone is real concealed stock and does not keep the
canister visually full after cotton is taken. Destroyed integrity selects the
supplied empty remnant; refused spill remains accessible logical stock, not
visually embedded glass contents. The latest producer admission supplies empty break13samples/1000ms and
empty/filled lids7samples/500ms. Client elapsed-motion integration remains
separate from the backend endpoint behavior; no filling/spilling animation is supplied. No chemistry, poison or healing action is implied.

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

## Preceding delivery: schema 21 adoption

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
