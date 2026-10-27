# Triskelion backend work: ready assets and retired spells

Status: B0–B5 implemented and reviewed; bridge assemblies remain unsupported under
the explicit B4 native-limit fallback. B6 qualification is complete: the full run
passed 7,886 checks; all three failures were corrected and passed their focused
rerun. The 21 expected failures remain unchanged. Exact results are recorded below.
Baseline: `012005b62a`, `codex/memory-and-game-log`. The original audit made
no gameplay edits or runtime qualification claims. Results are recorded below
as each slice is implemented. A source match is not a gameplay qualification.

## 1. Scope and current baseline

The human asks what backend work is necessary to use the ready assets, and
explicitly excludes client work. The deliverable is reusable authored content,
truthful placement/physics, real local interactions where the artwork depicts
them, and sufficient observable backend facts. Room construction, campaign
content, artwork processing and renderer work are outside this audit.

Additional human scope, 27 October: remove **Aegis Spark** and **Necrotic Bless**
because they repeatedly require exceptions. B0 below is a separate removal slice
alongside the asset work; it does not authorize removing other custom content or
redesigning spell mechanics. The human subsequently requested standard Bless for
the support role and Bane for the enemy debuff. Removal/replacement is planned,
not implemented in this audit.

Evidence:

- [Current gap report](/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot/agent_docs/TRISKELION_BACKEND_GAPS_2026-10-27.md)
  and its [586-row source inventory](/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot/agent_docs/TRISKELION_BACKEND_GAPS_2026-10-27.csv).
- The selected 27 October compact destruction package: 134 starts in 66 families.
  The report's **128/134 counts artwork-to-state matches**, not working gameplay.
  Its six exceptional poses are reconciled below, without creating six new owners.
- The [closed content push](CONTENT_PUSH_OPUS_PLAN_2026-10-23.md), especially its
  24 October closing record, supersedes missing-capability claims in the
  [earlier broad plan](TRISKELION_BACKEND_CONTENT_PLAN_2026-10-23.md).
- Current code and the source manifests referenced by each CSV row. Asset export
  readiness does not settle physical receiver, collision or destruction holds.

Already implemented in this baseline: searchable furniture, inventory-driven
display depletion, locks/keys/bars, concealed doors, container traps, Shove Object,
removable wall torches, the interactive alcove curtain, waterskin filling,
ElectricFloor, GrayMold and Coughing. Reuse these. The closed push records R49
darts as DC 13 Dexterity against 4d4 piercing, success zero; hallucinations were
removed. Neither decision is reopened here.

No new movement, sensory, support, structural-collapse or fluid system is proposed.
Keep one active support per XY; do not add multi-Z to fit bridge/stair artwork.
The memory/performance work's remaining timing gaps stay open independently.

## 2. Complete asset coverage at the backend boundary

Counts below are source rows, including parts and frames, not required entities.
The CSV totals 586 rows; its wall-lining domain includes three empty-doorway parts.

| Inventory group | Remaining backend treatment |
| --- | --- |
| 29 floor-finish rows | Explicit appearance selection over the existing physical surface; B1. |
| 70 fitted-covering rows | Covering family/layer selection on existing floor support; B1. Geometry roles do not become 70 entities. |
| 167 wall-lining rows | Applied finishes/trim selected independently per wall face where required; B1/B2. |
| 10 floor + 45 wall dressing rows | Static decoration selection and placement on the actual receiver; B1. Old webs, stains and fungus are not active effects. |
| 6 directed junctions + 3 empty-doorway parts | Existing boundary composition. Only an authored opening/assembly marker where placement intent is otherwise absent; B4. No new junction mechanics. |
| 6 arch components | Explicit one-/two-cell assembly identity, anchor, orientation and span, with actual pier/clearance geometry; B4. |
| 2 beam appearances | One finite beam family with clean/singed variants and real end receivers; B4. |
| 5 timber/stone bridge components | Unsupported: native height-independent sight/propagation cannot represent the required banks and deck; B4 fallback and evidence below. |
| 5 permanent entrance dressings + 1 reused earth source | Static bone scatter, cobbles, leaves, pebbles, timber trash via B1; no new backend work for the existing earth selection. |
| 1 GrayMold eruption row | Existing `spatial_effect.environment.gray_mold` and activation evidence; no new backend hazard. |
| 10 spiral-stair source/receiver rows | Authored spiral selection using existing `presentation_key`; validate endpoints/support separately in B4. |
| 218 Door91 source samples | One design with real two-cell geometry and native door transitions; B3. |
| 2 Window97 render layers | One window assembly with a glass physical profile and selected break behavior; B3. |
| 6 compact poses flagged by report | See corrections below; B2/B5 cover the remaining requirements. |

The other compact starts already have family/state matches. Validate their real
builders, contents and destruction in the qualification slice; do not call the
matching count proof that their physical profiles are correct. The four fireplace
aftermaths and mounted receivers are known physical gaps among existing matches.
The secret-stone door's supplied open pose remains not swing-qualified. That
source qualification hold does not require changing the backend door mechanism
and is not resolved by this backend-only plan.

Six-pose corrections:

- `coffin/part-assembled`: use `environment.furniture.unfinished_coffin`, already
  defined at `world_prop_builders.py:832`. No extra container state or backend ID.
- `manikin/concealed_green_bulging`: the independent
  `environment.door.alcove_curtain` owns concealment. Select the green/bulging
  appearance on that curtain/assembly; no new manikin condition or hidden creature.
- `mounted_antlers/deer_head`: admit a visual variant on the existing profile,
  after confirming its unchanged physical envelope; B2.
- `cabinet/white-mermaid-secret-open`: distinct false-back state and passage; B5.
- `cresset/holding-lit` and `/holding-unlit`: actual installed torch and light;
  B5. These are not independent cosmetic toggles.

## 3. Backend slices

### B0. Remove Aegis Spark and Necrotic Bless

Remove these spells from live content, including their exclusive implementation,
registration, grants and special cases. This is deletion of the content, not a
catalog visibility toggle or a rename.

Current dependency map:

| Content | Removal sites |
| --- | --- |
| Aegis Spark | `dnd/extensions/aegis_spark.py`: spell, exclusive effect and `AegisTrainingFeature`; their registrations and grant dependency in `dnd/content_system/action_definitions.py` and `condition_definitions.py`; dedicated metadata, composition row and Aegis-specific validation in `spell_catalog_composition.py`. |
| Necrotic Bless | `dnd/spells/necromancy.py:710`: spell implementation; identity/catalog metadata in `dnd/spells/catalog_content.py`; import and grant in `dnd/monsters/bestiary.py:868`. Replace that grant with ordinary Bless and Bane, following the human's requested support/enemy roles. |
| Backend catalogs and authoring metadata | Remove exclusive icon-import mappings and regenerate affected backend catalog/icon outputs. Remove active references in exports, fixtures and current guidance; old historical reports are not live registrations and need no wholesale rewrite. |
| Tests | Remove spell-only behavior cases and Aegis-only scene/training helpers. Update import/bootstrap assertions, preset expectations and legacy migration manifests. Preserve general import-DAG, grant/revocation, target-visibility, Sanctuary, concentration and per-recipient log coverage using retained content where that behavior is still required. Inspect consumers of shared test helpers before deleting them. |

`NecroticBless` uses ordinary `BlessEffect` and `BaneEffect`; those remain.
Likewise, target-effect profiles, normal class/feature spell grants, the remaining
extension content and the generic catalog composition owner remain wherever
other live content uses them. Delete code made exclusively unnecessary by these
two removals, without replacing their special cases with new generic machinery.

The current Necrotic Bless selects Bless for undead and Bane for living targets,
regardless of faction. Its only production grant found is the skeleton warlock.
Give that actor the existing `Bless` and `Bane` spells from `enchantment.py` as
separate choices: the normal ally/self selector for Bless and enemy selector for
Bane. Use their normal levels, targeting, saves, slots and concentration; do not
recreate a mixed cast, preserve the old fixed four-target rule, or add an AI
special case. Port useful support tests to Bless and enemy-debuff tests to Bane.

**Boundary/input:** cold content bootstrap and catalogs, ordinary actor/preset
construction, action discovery, existing save/load and objective replay paths.
**Expected output:** neither spell nor the exclusive Aegis grant/effect is
registered, offered or referenced by a live grant; the skeleton warlock's retained
spells plus ordinary Bless/Bane work; imports and retained generic behaviors
remain valid. Previously recorded references must not be silently rewritten to
another spell or cause saved data to be deleted; use the existing missing-content
handling where applicable, without inventing a compatibility framework.

Run focused catalog/import, affected preset, spell and publication tests, followed
by the default suite because the removed roots participate in shared bootstrap.
Check actual registry/catalog and constructed actors, rather than asserting only
that names disappeared from source text. No frontend or artwork removal is part
of this backend slice.

### B1. Floor appearances, coverings and permanent dressing

`dnd/types/materials.py:24-42` currently contains only material and description
for each layer, and material/layers/description for `TileSurface`. All layers
already travel through `TileLook` (`dnd/player/facts.py:1105` and
`world_publication.py:304`), but there is no explicit design selector.

Add optional typed appearance data to the existing surface/layer values, with
stable keys for finishes and covering families, and bounded static decoration
placement where a localized patch needs its own anchor/orientation. Preserve
`base_material`, physical layer materials, movement costs and hazard owners.
Use the existing surface ordering; do not add a material enum per colour or
spawn a condition/entity for every stain or carpet corner. Permanent dressing
must not create blood residue, Web restraint, GrayMold exposure or extra lights.

Author all selected palettes/designs as data. Keep rendering subdivisions and
pixel/mask data out of engine facts. The source fitted carpets require an
existing floor, have zero physical height and create no walkable support; the
damp/web dressing likewise explicitly declares no hazard or movement behavior.

**Boundary/acceptance:** construct two physically identical stone tiles with
different finishes and a fabric covering, publish/replay their different looks,
and retain identical movement/physical behavior. Replacing a surface must follow
`set_world_tile` and its new tile identity; a `TileLook` cannot silently mutate
under an old tile UUID. Localized dressing remains finite and does not duplicate
across neighboring receivers or reconnect.

### B2. Item design parameters and independent wall faces

`ItemVisualVariantParameters` and the published `visual_variant_id` already
exist. Prop builders use them. Solid-wall, authored-door and window builders do
not expose them (`environment_item_builders.py:179,199,383`,
`window_builders.py:20,64`). Extend those existing construction paths and their
selected recipes, preserving the old defaults and validating admitted designs.
Do not create a second catalog/build pipeline or require every animation frame
to have a backend identity. The general item factory currently takes only ID
and quantity; ensure the actual authoring recipe passes the new parameters.

One whole-object variant cannot describe two differently finished sides of a
shared wall. Add passive face-specific finish/dressing selections to the existing
item presentation path; structural material, blocked channels, HP and destruction
remain owned by the wall. Filter face data using observed faces, as object
residues already do (`world_publication.py:66,108`). Apply camouflage before
disclosing the object's own appearances; a finished secret door must not reveal
its identity or the unobserved room's lining.

Small data additions in this slice: `deer_head` on mounted antlers and the green
bulging curtain appearance on the existing curtain/assembly. Static wall and
floor trim belongs in these selectors, not another interactive prop class.

**Boundary/acceptance:** explicit design survives construction, cold facts,
destruction and seat replay; ordinary defaults remain unchanged. Two observers
on opposite wall sides receive only their permitted face data. Curtain opening
reveals the real manikin through existing optics, and never changes passability.

### B3. Physical profiles and real mounting

| Case | Concrete work and qualification |
| --- | --- |
| Four fireplace aftermaths | `build_world_prop` and `_container_body` hardcode destroyed extent 1 (`world_prop_builders.py:1143,1209`). Delivered large/huge/ornate/grand remains reach 1.674632/1.839295/1.726903/1.965188 H and propose extent 2. Add an authored per-profile aftermath extent rather than raising every prop. Preserve or explicitly decide their passable/difficult-debris policy; height alone does not settle blocking. Do not add a second fire: `environment.hearth_fire` already owns it. |
| Wall racks and cressets | Current profiles are CENTER props. `supported_by_uuid` currently requires both items to occupy the same BOUNDARY/base (`gridmap.py:3483`); it cannot simply attach these props to any wall. Add a concrete mounting recipe and validate the actual wall plus receiving floor. Preserve display inventory/depletion and the logical footprint; choose attachment lifetime explicitly. Cresset rubble lands on the existing adjacent `[1,0]` floor in its source orientation, not on an invented support. |
| Door91 | Human-selected composition, 27 October: two adjacent ordinary one-tile doors, with a modified Open/Close action operating on the pair. Reuse normal single-leaf door placement and boundary mutations; no separate double-door mechanism or multi-cell boundary owner. The pair opens/closes together after joint admission; a rejected action changes neither leaf. The original artwork's nominal two-cell opening and conservative 1.463-cell owner-bound gap are source evidence, not navigation guarantees; the human is discussing matching per-leaf artwork with its creator. Qualify the selected leaves, pivots, retained frame and broken states against native geometry. |
| Window97 | Add a glass profile to `WINDOW_DEFINITIONS` and use the existing wall/insert/aperture composer. Current inserts are grilles or a wooden shutter, and `insert_blocks_optics` currently selects either movement-only or all blocked channels. Glass needs an explicit channel profile that can preserve sight while blocking physical propagation. Source distinguishes glass-only breakage (three bars remain) from full-insert removal; select the real damage target, material defenses, size gate and broken state before claiming a match. Glass/opaque render layers are not automatically two damage targets. Current windows are fixed; hinges are outside this supplied fixed-window slice. |

**Boundary/acceptance:** actual native placement, open/close or break commands
produce matching support/blocked-channel/remnant facts. Validate every Door91
edge and retained frame; breaking glass cannot silently make remaining bars
passable. Failed placement must leave no partial assembly. Mounted displays
conserve their real inventory when looted or destroyed.

Door91's paired action holds exact leaf references resolved during construction
and checks both leaves before changing either. It uses the existing door
transitions for each edge; it does not add per-step pair scans, a shared-health
system or a new door-mechanism enum. Verify opening/closing both, rejection with
one leaf held shut, and operation after one leaf is destroyed without restoring
that leaf. The paired action is still to be implemented and tested; the approved
direction does not claim the current art or code is already qualified.

### B4. Arches, beams, bridges and stairs

Publish assembly selection through existing world objects/connector facts;
use a passive authored owner for architectural appearance where no owner exists.
No general scene graph or alternate map format. Existing placement provides
anchor, orientation and height; define only the missing family/span data.

- **Arches/empty doorways:** explicitly author opening intent and one-/two-cell
  span. Piers and retained walls define coarse collision; the arch exporter’s
  `blocking=false` does not certify gameplay clearance. Do not guess arch intent
  from a destroyed wall or any empty boundary, or make the header block the path.
- **Beam:** one 4.9-cell finite beam at logical H2, with five-cell projected
  footprint and two specified terminal bearings. Keep it non-walkable and
  validate both supporting wall ends; the single-parent attachment field does
  not establish those two bearings. Clean/singed are appearances. Destructible
  or simulated load-bearing beams are not required by this static asset slice.
- **Bridges:** timber and stone assemblies cross a two-cell gap, two cells wide,
  with walking tops at H2. The proposed composition is real walkable top tiles
  and finite appearance owners, with the source's approaches/banks; it is not
  yet qualified. The source forbids filling the open vault with a support prism.
  Prove that native raised tiles/retaining boundaries preserve the required
  opening for sight and propagation. Excluding playable underpasses does not
  resolve that physical question. If existing support rules cannot represent
  this faithfully, keep the assembly unsupported instead of filling the space
  or adding a new solver. Do not put blocking furniture on the deck or create
  extra active supports for girders/vaults. The source bridges are nonbreakable;
  the stone v5 appearance requires its specific retained-bank profile.
- **Spiral stairs:** `TraversalConnectorDefinition.presentation_key` and the
  published connector already carry design selection (`traversal_connectors.py:89`).
  Author a spiral key and real endpoints/landing supports; no new selector field.
  The two finite source bodies are 2×2, with H0→H2 and H−2→H0 treads. Treads are
  not new support layers. The eight clipped receiver rows are specific to one
  room and are not independent stair types. Selecting exit art does not implement
  cross-map session transfer; that remains separate from these reusable parts.

**Boundary/acceptance:** construction/export exposes the authored family and
placement; native walking/crossing succeeds on the intended path and is rejected
where piers/banks actually block. A rendering marker must not invent traversal
or support. Native single-surface limitations remain explicit.

### B5. Stateful cabinet passage and cresset composition

**False back:** compose cabinet/wardrobe, the real passage and exact hook/jug
actuators. Existing `ControlLink`, door transitions, locks and concealment provide
the primitives. Searchable contents alone do not create a passage. The generic
cabinet catalog entry is an inert prop; even `StorageChest.set_open` only changes
its lid, leaving its blocking body in place. Opening a door behind that body
therefore does not establish a usable route.

Use bounded local geometry changes for the selected assembly, keeping cabinet
lid and passage-back states distinct. Reuse normal action admission, discovery
and topology publication; no room-name switches or global furniture scans.
Existing separate owners' `is_open` may express the two states; add an observable
assembly association only if needed to select the combined pose. Do not publish
undiscovered target links. The source says twisting either actuator **opens** the
back, not merely unlocks it. Closing/reset, interior-hook access, shelf clearance
and destruction behavior still need to be selected for this composition.

**Cresset:** compose the holder with an exact existing removable `WallTorch`.
Derive empty/holding-unlit/holding-lit from actual presence and `is_lit`; the
torch remains the sole light owner. Taking it must leave and republish the empty
holder, transfer one torch with its lit state, and settle light at the correct
location. Use existing visual/state fields where sufficient; do not add a
parallel boolean or inventory that can disagree with the real torch. Validate
the mounting in B3. Reinsertion was excluded from the closed content push;
source states do not silently authorize building it now. Holder destruction
must have an explicit torch/light outcome.

**Boundary/acceptance:** real player commands open a traversable secret route,
with separate lid/back facts and no hints for an undiscovered actuator. Light,
extinguish and Take Torch change both the correct physical owner and the holder
appearance once; no duplicate items/lights, dangling link or false empty state.

### B6. Qualification of the selected content

The definition of backend-ready is: a real construction path selects the asset,
placement matches its admitted geometry, available interactions change actual
state, and ordinary observable facts/replay contain sufficient selection data.
Neither a catalog ID nor a fabricated presentation row satisfies this boundary.

- Build small reusable fixtures by family, not Triskelion rooms. Use real native
  constructors/actions and authored materials, orientations, states and stock.
- Check new surface/face values through event snapshots, objective log/replay,
  seat projection, reconnect and generated SDK decoding. The added surface/face
  fields require the normal protocol/schema generation; reusing an existing
  variant or `presentation_key` alone does not. Renderer implementation is excluded.
- Preserve camouflage, hidden contents, observed-face limits and exact-child
  inventory transfers. Keep static metadata in existing cold records.
- Follow HOW_TO_TEST.MD: requested behavior, boundary, input and outcome per
  slice; reproduce real failures before fixes and avoid private-layout tests.
- Before a behavior slice, use paired focused timings on the current unchanged
  backend: ordinary move/Choices, the selected interaction, dense visible props,
  and many unrelated remote props. Separate native work, publication/encoding
  and total CPU where logging contributes. Profile a reproduced regression at
  its cause; no broad timing matrix or new numeric threshold is prescribed.
- Repeat relevant lifecycle cases for destruction/removal/reconnect; no extra
  per-step scans or cumulative registrations from static appearance data.

## 4. Order and decisions

1. B0 removes the two unwanted spells in its own reviewable slice and validates
   their catalog/grant dependencies. It has no dependency on artwork decisions.
2. B1/B2 appearance authoring and narrow existing-ID additions unlock most art.
3. B3 fireplace/mounting corrections; prove Door91 and Window97 compositions
   before counting those designs as supported.
4. B4 static architecture recipes, preserving existing support rules.
5. B5 stateful assemblies after their local rules are concrete.
6. B6 checks accompany each content slice; final coverage reconciles the selected source
   list against working fixtures, not just names.

The human has settled the interaction choices in §6: passable fireplace rubble,
whole-insert Window97 destruction, cabinet open/close/access/clearance rules,
and cresset torch drop without reinsertion. The bridge open-volume composition
is a technical proof still to do, not a settled capability. Source dimensions
are resolved from the supplied manifests, rather than delegated back as vague
questions.

This is a reviewable backend work plan, not approval to invent missing gameplay.
No new actions are justified solely by artwork. No room layout, new creatures,
hallucinations, exploration mode or new engine system is added to this scope.
The existing skeleton warlock grant replacement is explicitly included in B0.

## 5. Reviews and evidence limits

Same-task reviewers: `cost_plan_tracker` reconciles source coverage and scope;
`cost_antislop` checks physical claims and minimal work; `cost_antioop` checks
existing owners, local state and publication. They read current code and supplied
documents; they did not inspect other chats or run runtime tests. Plan adherence
tracking, anti-slop and anti-OOP review remain required during implementation.

Document reviews completed. The scope review reconciled all 586 rows and asked
that the secret-stone pose hold remain explicit; it is recorded above. The
anti-OOP review found no actionable corrections. The physical/anti-slop review
required qualifying Door91's owner-bound gap and the unproven bridge open-volume
composition; both are explicit above. Their earlier source findings also
corrected the stale broad plan, Window97 destruction distinction,
CENTER/boundary attachment assumption and cabinet clearance.

### Physical evidence pointers

All paths below are under
`/mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/`.
The CSV supplies the full per-source paths; these pointers identify the physical
claims above without importing artwork into the backend.

| Relative source path | Relevant fields |
| --- | --- |
| `compact-destruction-batch-2026-10-26/delivery-2026-10-27/INDEX.json` | `/starts/55` through `/starts/58`: `source_review_record/exact_review_gate/physical_qualification/state_contract_review_holds/0` contains `current_extent_steps`, `proposed_extent_steps`, `actual_native_height`. |
| `openings-next/double-door91/prototype/manifest.json` and `SOURCE_GEOMETRY_AND_BEARINGS.json` in the same directory | `/assets/0/qualification` states nominal two-cell opening; `/actual_pose_owner_extents/2/minimum_between_owner_Y_bounds` gives the 1.463 bound and the accompanying qualification excludes a navigation guarantee. The selected animation bank is `full-bank/bank-export/manifest.json` under `double-door91`. |
| `openings-next/windows97-108/plain97-break-source/STATE_OWNERSHIP_AND_CLEARANCE.json` | `/modes/0` glass-only versus `/modes/1` full-insert; `glass_only_retains_internal_barriers`, `endpoint_clear_subregions`, `clearance_qualification`. Selected appearance manifest: sibling `plain97-cie-v1/manifest.json`. |
| `wall-linings/style-expansion/burnt-room68/beam-design-v2/manifest.json` | `/assets/0` and `/assets/1`: `finite_span_native_X`, `bounds_native_XYH`, `support_bearing_polygons_native_xyz`, `mount_contacts`. |
| `entrance-bridges/manifest.json` and `README.md` | `/runtime_selection/stone` identifies the finite selected owner and required bank profile; `/assets/8/metadata/physical_grid_cells` identifies the eight stone walking/landing cells. README records finite timber/stone construction. |
| `open-arches/manifest.json` | Header `/assets/2` and `/assets/3`: `contacts`, `required_support_roles`, `gameplay_binding`; selected combined artwork is in `combined-visual-v2/manifest.json`. |
| `openings-next/stair-exits111-112/native-export-v1/manifest.json` and sibling `runtime-receiver-v2/manifest.json` | Finite up/down geometry versus the room-specific clipped receiver rows; neither adds a cross-map session implementation. |

## 6. Implementation record — 27 October

The human authorized implementing this plan. Subsequent choices are settled:

- Fireplace rubble remains passable difficult terrain at the corrected height.
- Window97 destruction removes the whole insert, including its three bars.
- Either discovered cabinet actuator opens the back; normal closing is allowed.
  The interior hook requires the cabinet lid to be open. Opening clears the
  passage; cabinet destruction clears it too.
- Cresset destruction drops the real torch with its current lit state. No
  reinsertion feature is included.

B0 passed qualification. The initial cold-catalog and warlock-grant acceptance cases
failed on the old code (2 failures, 7.92 s), as required. The exclusive spell
implementations and registrations are removed, and the warlock grants normal
Bless and Bane. Shared profiles/effects and replay codecs are retained.
The external icon manifest has advanced beyond the importer's pinned source;
the three retired rows were removed from the existing reviewed backend ledger
and its Python module regenerated using the existing renderer. Artwork and
other bindings were not changed.

B0 results: 7,753 passed, 21 expected failures in 1,270.61 seconds on the default
suite. Its one warning is the existing transport-review fixture passing an empty
tuple where VersionRows is expected; no failure was suppressed. The focused
ports passed 179 checks; the two additional warlock native-cast checks passed
after correcting the test's discovery-field selection. Anti-OOP and anti-slop
reviews found no blocking production issue; the tracker confirmed retained
generic coverage. No runtime compatibility alias or client change was needed.
Raw output: `/tmp/triskelion-backend-2026-10-27/b0-default-suite.log`.

B1/B2 drafting uses a separate source directory while the tested B0 checkout
remains fixed. Wide floor decorations use existing TileSurface records clipped
to each receiver, sharing an authored contact/rotation instead of creating
entities or revealing an unseen anchor tile. The focused baseline tool covers
sparse, visible-prop and remote-prop scenes before integration.


B1/B2 implementation is now in the main checkout: all selected floor finishes,
fitted covering palettes/shapes and permanent dressing; independent wall-face
finishes; typed variants through the existing item factory; deer-head and green
curtain selections. Static floor patches are clipped to actual receivers. Old
webs require actual wall-foot contacts; fungal joints require the matching
exposed ceramic tile and orientation. Native tile replacement retains physical
parameters and creates the required new identity. Wall appearances are disclosed
only on observed faces after camouflage, with unseen face memory retained.

The first focused batch passed 107 checks after correcting a test to use the
shared placement method. The native timing fixture caught an undefined selector
in the generic door constructor; that production bug is corrected and included
in the default-factory regressions. Review also caught original boundary labels
being frozen after breakage; ordinary destroyed labels are preserved again.
Python SDK/backend checks passed 130; TypeScript SDK checks passed 86. The wire
uses player schema 21 (protocol 1); schema/types/identity files were regenerated.
`ObjectLook` never carries undisclosed faces. The protocol README documents
receiver clipping, covering shapes, and observed-face replacement semantics.
No Godot file changed.

The fixed nine-case timing comparison initially showed about 1–2 ms extra in
remote-prop door operations, spread across native/publication/logging rather
than more events or larger seat packets. Three fresh alternating baseline/
candidate pairs in identical isolated source locations did not reproduce that
broad gap: whole-fixture CPU median 489.44→483.89ms; Open 13.17→11.37ms;
Close 8.62→9.09ms with overlapping ranges 8.09–9.11 and 8.43–9.20ms. This is focused
content evidence, not qualification of the earlier memory work's open gates.
Raw baseline, candidate and paired records are committed in
[the measurement record](../measurements/TRISKELION_CONTENT_B1_B2_2026-10-27.json).

The broader B1/B2 native/window/architecture/bootstrap batch passed 278 with one
factory failure: two single tool constructors had missed the new variant
adapter. Both now use the existing single-item adapter; the full public-item
construction check and 19 boundary tests pass (20 checks, 2.31 s). No changed
expectation concealed this failure. Anti-slop review found no blocker; the
anti-OOP audit supplied the default-label correction above. B1/B2 are qualified
for this checkpoint; B3–B6 remain in progress.


B3 is implemented and qualified: 499 focused native checks pass in 19.90 s in the
main checkout (draft run 499/12.32 s). All four fireplace variants leave height 2
passable difficult rubble on their original supports. Window97 uses a glass
insert (existing glass AC 13, insert HP 12), transparent to optics and blocking
movement/propagation until the whole insert breaks. The retained masonry uses
the existing SMALL aperture rule; this is a coarse native rule for the supplied
0.53-cell opening, not an actor-to-mesh clearance certification.

Door91 consists of two ordinary elegant wooden leaves with exact reciprocal
references. Its existing Open/Close actions admit both leaves before either
changes; both commit before any boundary EFFECT observer runs. Locked leaves,
root-action veto, either leaf's boundary veto and admission mutation leave both
unchanged. Publication callback errors retain the accepted pair and publish both
facts. Breaking one leaf does not restore or damage it when using the other.
The native boundary prepare/commit/publication split also fixes ordinary doors'
previous change-before-veto behavior. The per-leaf artwork remains unqualified.

Rack/cresset mounting records the exact intact WALL parent and places the
nonblocking one-cell body on the actual adjacent coplanar floor. Parent breakage
uses the existing attachment cascade. Real rack loot/depletion and destruction
conserve stock on that floor. The floor cell is the drop/remnant receiver, not
a replacement artwork pivot: intact drawing uses the published wall parent.
Cresset source normal +X and rack source normal −Y have explicit rotations.
B5 will add the installed torch; no reinsertion is included.

B3 evidence: paired-door, mounting, debris, structural-profile, existing window,
window-attack and environment-destruction checks; log
`/tmp/triskelion-backend-2026-10-27/b3-main-qualification.log`.


B4's supported recipes use the existing item factory and finite placement:
arches/doorways have blocking piers and clear opening cells, beams validate two
exact F8 bearings, and spiral stairs use actual connector traversal. Five
passive owner IDs appear in the ordinary UI inventory. Actual arch capture,
seat encoding and replay preserve identity and placement.

Historical draft evidence: 71 combined B4/cabinet/control/paired-door checks
passed, including 20 architecture cases and an eight-owner inventory. That
draft's bridge qualification was rejected by the later height-independent
sight finding below. Its three bridge-only owners and false qualification
cases were removed. Current supported architecture has 14 passing cases;
those historical bridge passes do not qualify either bridge assembly.


B5 is integrated. The cabinet's body, lid, false back and concealed actuators
retain their ordinary owners. Real seat publication hides all undiscovered
mechanism owners. Closing checks the exact restored body volume after admission
callbacks; body geometry settles before boundary EFFECT observers. Review
reproduced and corrected both late-occupant races and a false-back disclosure.
Opening the lid alone does not open the passage. Original ControlLever and
paired-door behavior remain covered.

Cresset presence/lit appearance derives from its exact WallTorch; accepted
holder destruction converts it to one portable floor torch before publishing.
Ordinary Take remains vetoable, preserves state on rejection, and transfers
light to the carrier. Drop→pickup→move→extinguish and supporting-wall breakage
are covered. Joint construction leaves no partially placed assembly. Accepted
state and light facts are completed even if an EFFECT observer raises. An
arbitrary injected condition-removal refusal retains native refusal policy
and reports an error; no general forced-cleanup policy was added.
Final isolated cresset qualification: 67 passed in 2.56 seconds.

Main integration passed 110 native checks. Two new worker fixtures initially
used an out-of-reach door and a DC already met by the trained fighter's passive
Perception; correcting those inputs produced 2 passes in 12.08 seconds. They
exercise actual Choices→Command paired-door opening, permitted wall faces,
surface replacement, glass/rubble, Search discovery, cabinet passage, torch
light/take/destruction, delivered seat reduction and cold disk-only replay.
The delivered JSON packets are retained for SDK validation. Reconnect, SDK
qualification and content timing diagnostics are completed below; the final
default-suite result remains pending.


B4 bridge qualification correction: the initial bridge checks were insufficient.
The gap-facing retaining-wall test proved bank blocking but did not distinguish
lower volume from ordinary H2 gameplay sight. Native `world_edge_contribution_allows`
uses vertical intervals only for movement; optical/propagation blocking is XY-only.
Thus the same boundary makes H2 deck→landing sight/propagation false while H2
walking remains true. Center/tile blockers have the same dimensional limit.
Following B4's explicit fallback, both bridge assemblies are unsupported. The
attempted constructor, three bridge-only passive owner IDs and false qualification
cases are removed. No new solver or approximation is introduced. Five source
component rows are marked `backend_unsupported_native_limit`; the native probe is
`measurements/TRISKELION_BRIDGE_LIMIT_2026-10-27.json`. Arches, beams and spiral
stairs remain in scope and implemented. Earlier bridge-pass claims above are
superseded by this finding, not accepted as physical qualification.


Final B5 review also corrected exact component-retirement validation and
attempt-all cleanup after a child publication exception; both failures were
reproduced through native retirement and the cabinet's 13 cases now pass.
Combined-art component roles use existing visual_variant_id values
(cabinet_false_back, cabinet_hook, cabinet_jug, cresset_installed_torch), avoiding
generic duplicate art without adding relationships or schema fields. Worker
checks confirm these role facts only after permitted disclosure. The final
worker/cabinet/cresset batch passes 39 checks in 15.49 seconds, including real
spool cursor reconnect and complete disk-log replay. The remaining supported
architecture batch passes 14 checks; bridge qualification remains rejected.


B6 focused cost evidence is recorded in
`measurements/TRISKELION_CONTENT_FINAL_2026-10-27.json`. The unchanged baseline
fixture was run in alternating fresh /tmp source copies against B0 a9167a2338,
with actual logging and whole-process CPU through writer drain. The first
visible-100 samples showed approximately 2–3 ms higher request CPU/wall time.
Event counts and delivered bytes were identical. Targeted profiles found no
extra Move or FOV work; door preparation adds bounded checks. Instrumented
game-thread/process/writer timings and repeated-operation blocks did not
reproduce the broad gap: setup log payloads are exactly 2,178,200 bytes on both
builds, and final visible-prop Open/Close medians overlap baseline. Warm Move
medians were 12.41/13.48 ms at base and 11.62/13.18 ms at final in two independent
blocks. Original slower samples are retained; no speed-up or broad performance
acceptance is claimed. The earlier memory-work timing gates remain open.

Final protocol export retains schema21 digest
`6d1fee1c278b3e76911b2a945eaea6d2ea4037a139b1539835e119f987cbee97`.
Python SDK tests pass114; TypeScript tests pass86. Actual worker packet decoding
is checked separately from schema-shaped fixtures.


The ongoing default run found two early audit failures: its expected public-item
family set omitted the five new passive architecture profiles, and mounting
recomputed a boundary's incident cell instead of calling `boundary_sides`.
The family expectation now includes the new profiles; mounting reuses the
canonical helper without changing geometry. The affected59 checks pass in
6.51 seconds. Python and TypeScript each decode all21 final worker packets.
At the human's request the handoff, coverage ledger and focused qualification
are committed now so client integration can proceed; the full run continues.

Final B6 qualification: the default suite completed with 7,886 passed, three
failed and 21 expected failures in 1,667.73 seconds. The first two failures and
their fixes are recorded above. The third was the item-field partition audit:
it assumed every published item field belonged to inventory/equipment records,
but the new boundary-face appearances intentionally travel through observed
world state. The guard now requires that field in FloorItem, ObjectState and
ObjectColumns and keeps exhaustive, disjoint coverage of the native item fields.
No runtime or schema change was needed; putting unfiltered faces in an inventory
profile would bypass their observed-face disclosure boundary.

All three original failures, plus the patch-field, face/surface appearance and
actual worker publication/replay/reconnect cases, pass together: 30 checks in
11.82 seconds. The mounting fix's broader 59-check rerun is recorded above.
These are a completed full run followed by focused verification of its fixes,
not a claim that the original full run had no failures. No known failure remains.
The sole full-run warning is the existing transport-review VersionRows fixture
warning already present at B0. Logs are
`/tmp/triskelion-backend-2026-10-27/final-default-suite.log` and
`/tmp/triskelion-backend-2026-10-27/final-failure-rerun.log`.
Supported backend content and schema 21 are ready for client adoption. The five
bridge component rows remain unsupported, and the source-art holds in the handoff
remain open; neither is concealed by the test result.
