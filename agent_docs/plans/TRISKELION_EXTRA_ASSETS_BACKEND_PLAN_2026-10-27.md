# Triskelion additional content, ground conditions and functional chains

29 October XYZ follow-up: the human requested recovery of platform113 undercroft and bridges42/43. They are implemented on `feature/xyz3d` under M6 of the [XYZ migration plan](XYZ_GAME_MIGRATION_PLAN_2026-10-28.md), with qualification recorded there. See the [content handoff](../XYZ_TRISKELION_CONTENT_HANDOFF_2026-10-29.md). The previous single-floor holds below are historical, not current blockers on that branch; physical hatch115 remains unimplemented.

Status: the eight bounded follow-ups and cabinet front/back correction are implemented and qualified on 28 October. Coverage is 43 implemented / 3 deferred XYZ entries.
Baseline: `2ec064c4cf`, branch `codex/memory-and-game-log`, player schema 21.
This follows the completed [ready-assets backend plan](TRISKELION_READY_ASSETS_BACKEND_PLAN_2026-10-27.md).

The [producer handoff](../TRISKELION_EXTRA_ASSETS_PRODUCER_HANDOFF_2026-10-27.md)
records the original artwork requests and the subsequently supplied producer
response. Its intake clears the canister empty/remnant and wardrobe through-passage
source holds, and qualifies the initial chain references. Implementation follows
the phases below; no message has been sent to another chat by this agent.

## 1. Goal and human direction

### 28 October correction: ordinary backend work versus later XYZ

The human challenged the remaining blockers and asked for two practical groups.
This supersedes earlier source-fit and full-geometry completion gates below;
those paragraphs retain the history of the previous delivery, not authority to
reimpose the same requirements. Implementation now follows this classification, as recorded below.

**Finish with the current backend — eight entries:**

| Entry | Remaining bounded work; no full XYZ dependency |
| --- | --- |
| Waterfall311 | Anchor the nonblocking appearance at the lip independently of the receiving floor/drop depth. A 40ft terrain drop and a 15ft source ribbon are different facts. The current exact-three-step admission is recipe code, not an engine height limit. Complete visual coverage is client/artwork work; falling/current physics is not required. |
| Platform113 | Finish the ordinary raised deck assembly and its fascia/support presentation. The sixteen upper supports already supply the playable top. Do not require a playable undercroft or independent collision objects for every drawn post. |
| Corner web299 | Author a passive corner decoration using adjoining wall faces. Exact F10 artwork fitting is not a prerequisite for backend appearance/disclosure. |
| Handprints300 | Author wall-face palm/drag appearances using the existing decoration facts. A particular named wall material is not a gameplay prerequisite. |
| Door92 | Extend the wide door's ordinary Open/Close and destruction consistently across its multiple boundary edges. Current one-Tile boundary ownership is real missing code, not an XYZ dependency. Do not infer additional independent-leaf controls or HP rules solely from asset decomposition. |
| Window99 | Author the insert's elevated contact point and apply existing support-height reach rules, with an explicit high-sill traversal policy. This is bounded contact/placement work; exact body-height/vertical-ray simulation can wait. |
| Floorboard175 | A discoverable/openable cover controls authoritative access to the actual chest and loot. Covered targets must reject known-target/stale commands as well as remain concealed. No second playable floor, fall simulation or detailed displaced-board simulation is required. |
| Skylight109 | Author the static ring/open center and visual shaft using ordinary coarse opening/placement facts. The earlier all-opaque-prism test rejects that recipe, not skylights in general. The source carrier/H2 arrangement is diagnostic; do not require every diagnostic component to become an opaque native body. |

**Defer with the later spatial/XYZ work — three entries:** bridges42/43, explicitly
postponed by the human, and functional hatch115 between upper and lower space at
the same XY. Bridges remain deferred by that direction; the failed solid-bank
recipe is not proof that all coarse opening compositions are impossible.

The deferred capabilities also include a playable undercroft below platform113,
above/below roof play through skylight109, height-dependent sight/propagation and
vertical targeting. They do not hold the bounded platform/skylight definitions.
Static hatch artwork can be described separately; a usable through-floor route
must have a real destination and support transition.

Windows already select movement, optics and propagation independently. This is
an existing way to author a coarse opening. It does not by itself make one solid
surface block below a ray while admitting another ray above it; that is the real
height-sensitive distinction to keep with later spatial work.

Read-only anti-slop, anti-OOP and plan-adherence reviews checked this correction
against the code and source intent. They found no reason to demand full XYZ for
the eight bounded entries. No new asset-fit certification, carried-prop rendering,
rooms, creature roster or general spatial solver is added to the current scope.

The [28 October visual handoff](../TRISKELION_VISUAL_SCOPE_HANDOFF_2026-10-28.md)
is prepared for the human to forward. It records existing producer deliveries and
in-progress work, avoids duplicate requests, and asks for confirmation of the
white-mermaid cabinet's actual passage clearance behind its retained shelves.
The source/art question does not hold the eight backend follow-ups.

28 October implementation: all eight definitions/recipes are in place, with the
white-mermaid cabinet requiring an open front as well as open/absent back.
Door92 is one ordinary double-hinged damage/state owner over four contiguous
edges, rather than independently controlled leaves. Existing boundary membership,
contacts, publication and event affected positions cover the full footprint.
Window99 uses a 7ft contact offset with support-height reach and no ordinary
traversal after glass break; frame destruction clears the edge. Floorboard175
uses the existing searchable container, containing a real pickable chest whose
loot is populated before publication; retrieve it before opening in inventory.
Waterfall placement now takes only the lip receiver. Platform fascia is surface
decoration; skylight is a passive perimeter/shaft selection. Schema24 records the
boundary-ownership semantic change without adding wire fields. Read-only
anti-OOP, anti-slop and adherence reviews completed; their sensory merge and
post-admission receiver findings were corrected before final validation.
The [current handoff](../TRISKELION_BACKEND_HANDOFF_2026-10-27.md) gives the exact
selectors, placement datums and consumer behavior. Qualification completed:
full default **7,979 passed / 4 failed / 21 expected failures**; all four failures
were the old door-destruction fixture's perpendicular footprint pose. Aligning
that fixture to its boundary plane passed the **285-check correction batch**.
Earlier combined batch: 112 passes; final support/publication batch: 53 passes. SDKs
passed 114 Python / 86 TypeScript; both decoded 158 packets from 12 distinct journals.
No known failure remains; this is not an uninterrupted green default run.
[Qualification and targeted cost profiles](../measurements/triskelion-extra-2026-10-27/bounded-2026-10-28/RESULTS.md)
record higher medians and overlapping ranges, the removed redundant lookup,
and native Move attribution. No separate memory-work timing gate is waived.
The producer subsequently supplied an independently admitted cabinet passage
derivative after proving the two old middle shelves obstructed it; the handoff
selects that source throughout the lifecycle without adding backend states.

27 October execution steering: the human requested an implementation push across
remaining P4–P7, followed by combined qualification. Do not stop to run a separate
suite for every asset. Only the plan's bounded feasibility proofs interrupt
implementation; tests, SDK decoding, timing and integration checks are batched
when the supported content is implemented. This supersedes per-slice test cadence,
not the scope or correctness requirements.

Human clarification during this push: portable props are inventory content.
Pickup/drop/stock semantics do not authorize hand attachments, holding poses or
carried-prop rendering. No such graphical work is requested or implemented.
Keep this explicit in the client/producer handoff. Functional wall chains remain
the separately authorized condition-owned fixture/VFX feature.

The human also explicitly added the client's two 27 October delta requests:
Door91's fixed complementary masonry must have a real independent placed owner,
admitted with the ordinary leaves and validated against its outer pier floors;
and the cabinet must publish a distinct destroyed/absent-back appearance instead
of reusing the intact-open sprite. Preserve concealed controls and normal swing
behavior. Use existing finite assembly and derived-appearance mechanisms, not a
new assembly graph or protocol. Anti-OOP/plan-adherence reviewers confirm this
bounded design; add grouped native and worker/replay checks after the current
full-suite run. These are two additional repairs, not new46-row requirements.

Add as much of the remaining reviewed artwork as the backend can support through
real content, conditions and finite assemblies. Deliver small supported groups
without waiting for unrelated spatial limitations. The human explicitly keeps
this backend-only, asks us to read the adventure, and permits useful gameplay
extensions beyond it. Functional chains that can bind characters and monsters
are expressly wanted, with a future VFX handoff.

The adventure supplies intent, inventory and described behavior. The source art
supplies actual shapes, receivers and available appearances. Current code supplies
capabilities. Keep those three kinds of evidence distinct. A new rule below is a
proposed game-design choice, not something recovered from a source manifest.

The human clarified that the chain attachment belongs in the condition's state.
The condition owns its exact fixture and target; publish the necessary state for
VFX. Do not create a parallel attachment registry or scene graph.

This plan adds no rooms, campaign encounters, creature roster, artwork, client
renderer or general movement/sensory/fluid/structural system. Small actions and
conditions required by the selected content are in scope. A new engine-wide
spatial capability is a separate proposal, not an automatic prerequisite for
shipping the other content. Previously removed hallucinations and spells stay
removed. Earlier memory-work performance gates remain separate.

## 2. Sources and corrections established before implementation

- [Producer index](http://127.0.0.1:8796/triskelion-environment-2026-10-23/production/extra-assets-index-2026-10-27/?scope=without_backend)
  and its [46-row work list](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/extra-assets-index-2026-10-27/BACKEND_WORK.csv>).
  The index audited this exact baseline: 8 missing, 36 partial, 2 unsupported;
  another 68 have counterparts and 2 joining kits are client-only. These count
  original requirements, not the previous ledger's 586 source parts/frames.
- Original supplied book page extracts are preserved under
  [source-pages](</mnt/c/Users/tommaso/Documents/Dev/triskelion-recovery-20261023/backend-before/agent_docs/triskelion-outerward-floor-00/source-pages>).
  Read these as source text only; no stopped-worktree implementation is adopted.
- Current content owners: `dnd/content/surfaces.py`,
  `dnd/content/items/{world_prop_builders,window_definitions,window_builders,paired_doors,static_architecture,cabinet_builders}.py`,
  `dnd/items/{environment,environment_interactables,locks,concealment}.py`,
  `dnd/spatial/{area_conditions,environmental_conditions,restraints,jaws}.py`.
- The human supplied the [additional producer delivery](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/additional-assets-ready-2026-10-27/HANDOFF.md>).
  Its later `SOURCE_ADMISSIONS.json` and named independent reviews qualify the
  source scope despite historical pending flags in author packets. Companion
  inventories cover 41 of these 46 requirements; water-related198/310/311/313/314
  retain their existing sources and backend work. Additional bridge render cuts
  preserve the original physical owners and unresolved backend limitation.
  Latest motion admissions supersede earlier prototype holds for Window98,
  canister lids/break, wardrobe operation and matching chain idles; native
  mechanics and client elapsed-motion integration remain separate gates.

### Book evidence that changes the content design

| Source | What it establishes | Plan consequence |
| --- | --- | --- |
| R53, page 15 | Smashed mirror glass covers the floor. No glass damage, save or movement rule is supplied. | A glass ground condition is an intentional addition. Proposed first rule: difficult terrain, no automatic injury. |
| R12, page 8 | Rat nest of pillows, blankets, clothing and paper; droppings on the floor. Disease belongs to the rats' attacks. | Do not create a disease aura or invent nest treasure. Preserve a reusable pile body. |
| R20, page 9 | Rags/dirt/garbage hide a living centipede. | Creature hiding uses actor concealment, not an animal inserted into container inventory. No creature spawn is part of this delivery. |
| R41, page 13 | The monster's nest holds actual treasure. | A real searchable, lidless inventory is required for this form. Retain the source stock as an optional authored example, not the contents of every nest. |
| R6/page 6 and R17/page 9 | Wall rings can hold prisoners; chains/manacles line the execution room. | Functional binding expands that premise as requested. The book supplies no bind/escape DC. |
| R52/page 15 and R62/page 19 | Twisting an interior wardrobe hook or the cabinet jug opens the secret route between them. | The wardrobe must eventually support a real passage. A shallow hidden-compartment artwork state does not prove passage clearance. |
| R38, page 12 | An unlocked small chest under a loose board contains 101 silver pieces. | Two separate owners and concealed access; use the corrected bounded cover/chest composition without requiring a playable cavity. |
| R65, page 20 | Three sealed canisters hold grain alcohol, witch hazel and cotton; cotton hides a 75-gold moonstone. | Real container contents and hidden gem; no invented chemical effects. |
| R5/page 6, R27/page 10, R62/page 19, R65/page 20 | Broken pumps can still drip; some taps are dry; one bath drips into a teapot, another does not work. | Preserve authored dry/dripping distinctions without turning all fixtures into working water sources. |
| R24, pages 9–10 | The fountain has green foul water and a weak trickle. | Static basin fill can be the existing fountain's default art. Poison and fluid simulation are not implied. |
| R7/page 6, R37/page 12, R68/page 20 | H2 auction platform and hatch; skylight connects to a garden above; approximately 10-foot-deep river and a 40-foot waterfall. | Preserve these facts while declaring which height/traversal aspects the current engine can actually represent. |

R41's example stock is 62 copper, 32 silver and 8 gold pieces; 14 spoons, 10 butter
knives, 4 forks, a crane brooch and a bloodstone bull's-eye lantern. The lantern's
directional illumination remains an existing separate gap; adding its inventory
identity does not implement that light behavior.

Other audit corrections:

- Door91's independent-leaf art is now delivered and reviewed within its original
  complementary arch. Update the current handoff's old source hold when accepting
  that delivery; surrounding receivers and client integration remain separate.
- The long plain table122 and battered long table160 are genuinely two-cell
  bodies. The producer's one-cell `small_wooden_table` match is insufficient.
- Window108 contains a blue-nymph design and a separate dirty unspecified R65
  design. The latter is not a dirty version of the nymphs.
- Window101/103 retain bars/remnants. Window97's whole-insert destruction cannot
  stand in for those initial states.
- Glass293 is asymmetric around its source anchor, extending approximately
  X[-0.5351,1.0964], Y[-0.5487,0.3958]. Preserve that anchor and all actual receiving
  cells; do not reduce it to a centered one-cell patch.

## 3. Complete coverage of the remaining 46 requirements

Phases below are implementation order, not claims that every row is deliverable.
`Proof` means a small native capability check before committing to its recipe.
Each full source ID appears once here; multi-form rows remain one requirement.

| Source ID | Content and concrete backend treatment | Phase |
| --- | --- | --- |
| triskelion-01-42 | Timber bridge: retain known bank/deck sight limitation and unsupported status. | P7 hold |
| triskelion-01-43 | Stone bridge: same limitation; do not restore the rejected recipe. | P7 hold |
| triskelion-02-92 | Four-cell doorway with two rigid two-cell leaves; prove multi-edge ownership per leaf. | P7 proof |
| triskelion-02-93 | Barred-door appearance, real existing side-specific lock/bar and Open/Close. | P1 |
| triskelion-02-94 | Skull appearance on the existing ordinary shabby wooden door. | P1 |
| triskelion-02-95 | Chewed lower opening: admit actual retained door and a chosen coarse aperture rule. | P5 |
| triskelion-02-96 | Burned-working appearance; retain existing door behavior and health. | P1 |
| triskelion-02-98 | Hinged glass sash attached to the existing frame, with ordinary Open/Close and aperture. | P5 |
| triskelion-02-99 | High small thick-glass window; explicit reach/sill/size qualification. | P5 proof |
| triskelion-02-100 | Resin glass appearance through the fixed-glass profile. | P1 |
| triskelion-02-101 | Initially broken panes, retained bars and floor shards; separate retained-insert profile. | P5 |
| triskelion-02-103 | Initially broken stained glass, retained lead/bars, remnants and floor shards. | P5 |
| triskelion-02-104 | Feasting/fighting stained-glass appearance. | P1 |
| triskelion-02-105 | Red/green stained-glass appearance. | P1 |
| triskelion-02-106 | Green-nymph stained-glass appearance. | P1 |
| triskelion-02-107 | Mountain stained-glass appearance. | P1 |
| triskelion-02-108 | Blue nymphs and separately admitted dirty unspecified glass. | P1 |
| triskelion-02-109 | Finite skylight ring/aperture and optical-shaft selection; actual roof receiver proof. | P7 proof |
| triskelion-02-110 | Existing two-cell arch composition with the river source selection; banks qualify separately. | P6 |
| triskelion-02-113 | Real H2 platform deck/support recipe; distinguish supported upper deck from undercroft. | P7 proof |
| triskelion-02-114 | Finite two-by-three timber flight between H0/H2 landings using whole-flight traversal. | P6 |
| triskelion-02-115 | Physical platform hatch; same-XY support and open-state source gaps remain explicit. | P7 proof |
| triskelion-02-116 | Cabinet already complete; add wardrobe-specific hook/back passage after clearance proof. | P5 |
| triskelion-03-122 | Rickety one-cell selector plus ordinary two-cell plain table profile. | P1 |
| triskelion-03-133 | Side-lying chair selected with actual destroyed integrity and passable remains. | P1 |
| triskelion-03-160 | Battered chair/coffee-table selectors; battered form of the same two-cell table122. | P1 |
| triskelion-04-175 | Loose-board/chest access composition; prove the negative-depth cavity separately. | P7 proof |
| triskelion-04-184 | Small portable glass containers, real contents, independent lids and hidden moonstone. | P3 |
| triskelion-05-198 | Dry/dripping bathtub parent selectors; no new water source. | P6 |
| triskelion-07-248 | Functional wall-chain fixture, exact bound condition, bind/release/escape and VFX state. | P4 |
| triskelion-09-287 | One-cell rat-nest body, correct materials; no default loot or disease. | P3 |
| triskelion-09-288 | Two-by-two monster nest with real searchable lidless inventory. | P3 |
| triskelion-09-289 | One-cell refuse body; existing actor Hide behavior is separate from optional item stock. | P3 |
| triskelion-09-291 | One-cell tableware floor dressing. | P1 |
| triskelion-09-292 | One-cell scattered-token/coin dressing; ordinary loot remains separate content. | P1 |
| triskelion-09-293 | Persistent glass ground condition with finite art/terrain footprint and one lifetime. | P2 |
| triskelion-09-294 | One-cell droppings dressing; no automatic disease. | P1 |
| triskelion-09-295 | Dog accessories: passive ensemble plus ordinary removable paired-class items where art supports them. | P3 |
| triskelion-09-297 | Slime-trail decoration; no inferred slippery/oil effect. | P1 |
| triskelion-09-299 | Exact corner/heavy web appearances on qualified wall receivers. | P1 |
| triskelion-09-300 | Wall handprints plus the separately fitted furniture-top selection. | P1 |
| triskelion-10-310 | River surface: real swimming terrain and visual selection; depth/current remain distinct limits. | P6 |
| triskelion-10-311 | Waterfall backdrop/drop selection on a finite observed receiver; no fictitious floor. | P6 proof |
| triskelion-10-312 | Finite lowered dry trench tiles, independently of bridge support. | P6 |
| triskelion-10-313 | Parent-attached drip and separate receiver puddle; mechanical Wet only if explicitly selected. | P6 |
| triskelion-10-314 | Existing fountain default basin fill; add a selector only if an actual alternative is needed. | P1 |

## 4. What conditions and other content are actually needed

| Concern | Existing owner | Required addition or deliberate limit |
| --- | --- | --- |
| Glass underfoot | `AreaCondition`, ground surface, terrain cost and indexed observation | New content definition/recipe. Proposed difficult terrain; identity and footprint own art and mechanics together. |
| Chain-bound creature | `SpatialRestraintSource`, shared `Restrained`, exact-source escape actions | New fixture composition and explicit Bind/Release actions. Persist fixture identity in the bound condition's published state. |
| Nest/refuse search | `StorageChest`, contents concealment, Search Inside, Loot and destruction spill | Lidless content recipe with correct body/stock. Terrain is normal by default; any difficult-pile choice is explicit data with a linked existing area condition. |
| Hidden creature in refuse | `Hide`/`Hidden` and ordinary actor perception | Qualify existing concealment in a small fixture. No actor stored as inventory or new monster-nest spawner. |
| Canister contents | Ordinary inventory, `StorageChest`, `is_open`, contents concealment | Three content selections; portable-container discovery/publication needs a focused fix if current floor assumptions fail. |
| Broken window | Existing insert integrity, boundary channels and aperture traversal | Explicit retained-bar initial profile and honest subsequent destruction. Glass patch can be composed once when requested. |
| Wardrobe passage | Existing door, control, concealment and local body geometry | One-hook wardrobe recipe. Extract only genuinely shared cabinet admission/clearance behavior. |
| Drips and foul water | Existing parent variants and surface decorations | Visual selection first. Existing `WetSurface` adds Wet plus freeze/electrify/vaporize interactions, so it is not a neutral decoration substitute. |
| Other existing hazards | Fire, Wet, Ice, Oil, electrified water, GrayMold/Coughing | Reuse only where the selected content calls for their actual rules. No new disease, poison, hallucination or Web condition follows from dirty artwork alone. |

These additions use existing ECS owners and ordinary composition functions.
Do not introduce a class per prop, a second content registry, a general assembly
framework, global prop scans or a new condition-tick loop.

## 5. Implementation phases and acceptance

Execution record: the [46-row ledger](../TRISKELION_EXTRA_ASSETS_BACKEND_COVERAGE_2026-10-27.csv)
tracks every requirement. P0 starts from unchanged code at `2ec064c4cf` with the
selected surface/window/content/cabinet/restraint/publication tests and the
existing logging-enabled `devtools.performance.triskelion_content` fixture.
P1 first boundary: ordinary content factories and native placement → observed
appearance/state, preserving movement, optics and whole-insert destruction.
Inputs are selected door/window variants and floor decorations; expected outputs
are distinct disclosed designs with unchanged physical behavior and replay.

P0 result: **79 selected tests passed in 58.11s**. The unchanged cost fixture's
nine samples (three each sparse/visible100/remote100) passed with logging enabled;
see [baseline report](../measurements/triskelion-extra-2026-10-27/baseline.json).
Source and uv environment are recorded in each sample. First repetition overlapped
the end of the selected test run; repetitions two/three did not. Imports are
excluded and filesystem delays remain visible in wall time, so use component CPU
and same-workload repetitions when investigating a candidate regression.

P1 first batch: the twelve requirements94/96/291/292/294/297/100/104–108 now have
authored selectors in the existing door, glass-insert and floor-dressing data.
**34 selected checks pass in 45.28s**, including ordinary native door actions,
glass attacks from both sides, passive terrain, actual worker packets, spool
reconnect and cold objective-log replay. Physical and plan-adherence review found
no issue. No schema/SDK, renderer or animation change is included. The remaining
P1 profiles/receiver authoring follows separately.

P1 second batch adds Door93's actual side-specific bar and inventory-independent
lock appearance; one two-cell plain/battered table body; rickety/battered furniture;
a cold destroyed-chair recipe; and the exact mirrored-dresser handprint variant.
The heavy web selects the painted redwood face of F8; invalid wall families are
rejected. **26 native/cold checks and 32 combined native/publication checks pass**
(22.45s and 42.06s). The latter includes spools and cold replay. A fixture initially
placed the web behind the closed door; moving its receiver into the observer's
visible cells corrected the test without weakening visibility.

Source review retains two partial rows: corner299's nonplanar silk fits an F10
body that is not admitted; two F1 faces cannot replace it. Wall handprints300
have no qualified named wall receiver; only the literal mirrored-dresser top is
admitted. Neither needs a new generic attachment system. Fountain314 reconciles
to the existing nymph fountain's canonical static basin fill. All 19 P1 rows have
an explicit disposition; the two source/receiver holds do not delay P2.

P2 adds one finite `AreaCondition` glass owner: all six rotated source receivers
are visible fragments, while the two authored core cells carry difficult terrain.
An explicit-cell area has no inferred sphere; sparse visible fragments retain the
source anchor without disclosing hidden terrain. Overlaps charge movement once,
with no damage or trigger. Initial placement and selected fixed-object breaks use
the same factory. Break deposits follow the accepted committed-placement seam;
changed placement/support or rejected activation cannot undo destruction or
schedule a retry. The independent floor patch survives remnant retirement.
**13 glass checks pass in 19.55s**, including real walking, rejection, overlap,
removal, partial visibility, accepted break, worker packets, reconnect and cold
replay. **47 surrounding terrain/spatial/publication checks pass in 34.33s**.
No public schema change. Logging-enabled content costs are qualified together at
P8, including the active region; no new timing acceptance is claimed here.

P3 adds portable grain-alcohol, witch-hazel and cotton canisters, optional real
hidden moonstone stock, the three paired dog supplies and passive ensemble, and
passable rat/monster/refuse piles. The monster nest is a fixed-look lidless
searchable container; no default treasure, disease or creature spawn is added.
Lids and inventory-derived fill are independent. Direct transfers/refills update
filled/empty appearance without an extra lid action. Rejected spill preserves
actual stock; a broken contents-free visual remnant is not a deletion of refused
stock. Nested spills use the current carrier position. Ordinary retirement of
stocked containers is rejected; existing admitted disintegration preserves or
retires each child before removing its storage.

The required portable-container seam keeps flat cold stock records with exact
parent/owner indexes. Initial materialization seeds descendants; routine changes
write only affected owners/items. Disclosure follows accessible open/unconcealed
ancestors from sight or control, and closed/hidden contents remain private.
Reference memory stores last-disclosed contents separately from floor placement.
Inventory ItemRecord looks can be replaced when the fill changes, using the existing
wire fields. **Player schema 22** marks these consumer semantics; both SDK exports
and the [backend handoff](../TRISKELION_BACKEND_HANDOFF_2026-10-27.md) are updated.

Qualification: **142 surrounding checks pass in 14.95s**, and the final combined
native/publication/Python-SDK batch has 135 passes in 43.56s plus one test-fixture
construction failure. That fixture was corrected and its complete nested-resource/
retirement cold-replay test passes in 1.87s. Earlier refill evidence exposed and
fixed the inventory-look sent-once assumption. **86 TypeScript SDK checks pass**; both
SDKs decode all 112 actual packets from nine distinct worker journals. The worker
fixtures also prove private contents, spool reconnect and disk-only replay.
Reviewers cleared the bounded content, publication and lifetime corrections.
P8 retains inactive-content and active-region cost measurement and the integrated
default-suite gate. The garbage body adds no concealment benefit to an actor;
ordinary Hide still needs its normal admissible surroundings, and the R20
centipede/cover composition is not authored here.

### Account-switch checkpoint — 27 October 2026

The human requested a stop and remaining-work summary for an account switch.
P0–P3 are committed; HEAD is `8df1991401` on `codex/memory-and-game-log`.
P4 is implemented in the working tree but **not committed or fully qualified**.
Resume this checkout; do not reset or recreate the completed phases.

P4 adds `dnd/items/wall_chains.py`, `dnd/content/items/chain_builders.py`,
content catalog/factory entries, exact F8 painted-redwood mounting, one fixture's
linked bound condition, Bind/Release/Force/Slip actions and optional published
`ConditionState.fixture_uuid`. Human hardware admits Small/Medium; golem hardware
admits Large as authored gameplay (the clay source does not prove production fit).
A cold reverse index routes visibility updates only for affected fixtures;
condition state owns the relationship. An unseen fixture reference is cleared,
and reacquisition restores it without changing the native condition. Canceled
binding cleans up its own already-admitted Restrained child. Helper Release does
not reapply the initial cuff-size gate after the prisoner grows.

Seven native chain checks pass (`/tmp/dnd-p4-native-final.txt`). The real worker
Bind/Release/Escape, blind controlled-prisoner anchor loss/reacquisition, spool
reconnect and cold replay case passes (`/tmp/dnd-p4-targeted.txt`; its earlier
native callback failure is corrected in the seven-check rerun). The preceding
13-check native/existing publication batch passed (`/tmp/dnd-p4-initial.txt`).
Protocol exports and both generated SDKs now carry schema 23; all 86 TypeScript
SDK checks pass (`/tmp/dnd-p4-ts-tests.txt`). The broader native/publication/schema/audience/Python-SDK batch completed during
the stop checkpoint: **184 passed in 78.65s** (`/tmp/dnd-p4-regression.txt`),
with journals at `/tmp/dnd-p4-qualified-journals`. Direct decoding of these
new worker journals through both SDKs is still needed. Source diff whitespace
check passes. Final P4 ledger/VFX handoff and commit remain. The anti-OOP review returned two
specific fixes at the stop: (1) if target.add_condition raises before bound.applied,
clear that exact reserved fixture link without unlinking an already-committed
application; (2) avoid emitting a whole body twice when prisoner and fixture first
enter sight at the same occurrence (normal entry plus attachment refresh). These
are not yet fixed or retested. The tracker found no further source blocker; its
older matching-idle hold statement is superseded by the source intake below.

New producer `MOTION_DELIVERY.json` / `MOTION_ADMISSIONS.json` supersede older
source holds in this document: matching human/golem idle chain banks are admitted;
Window98 now has reviewed **inward 80-degree** operating motion; wardrobe116 has
corrected operating geometry and unoccluded independent fixed/front-pair/back-hook
banks, including the formerly missing front-closed/back-open combination.
Reconcile the older phase/producer-handoff wording when resuming. Geometry and
native access still require P5 proofs. The producer's untracked completion note
is source intake; do not confuse it with backend completion.

Remaining phases: P5 windows98/99/101/103, Door95 and wardrobe passage; P6 water,
river arch, finite trench/stair/backdrop recipes; P7 bounded Door92/skylight/
platform/hatch/floorboard proofs (42/43 bridges retain their recorded failure);
P8 focused logging-enabled cost qualification, integrated suite, all 46 ledger
statuses, SDK/consumer handoff and reviewable commits. Existing baseline logs
under `agent_docs/measurements/triskelion-extra-2026-10-27/baseline-logs/` are local
diagnostics and must not be included in commits. No client/artwork files changed.

### Combined implementation push — P4–P7 (before final P8 fixes)

At the human's request, the remaining supported code was implemented before
running one combined behavior batch. New sources: chain fixtures/bound conditions,
damaged openings, finite terrain; existing owners compose windows98/101/103,
wardrobe116, river arch, mounted pumps, waterfall ribbon and two-lane stairs.
There is no new general spatial solver, room, roster or artwork. The ledger now
has 35 implemented, 4 partial and 7 unsupported requirements; implementation status
is separate from final P8 qualification and client/source adoption.

The reviewer caught a shared cabinet bug in the first batch: clearing all height
bands removed the frame's hand contact and closure footprint. Keeping the original
lower-band removal fixes cabinet and wardrobe access. The next combined batch
completed90 passes, with two errors confined to newly written proof fixtures
(a caller omitted actor-aware walking, and a test item omitted its required ID).
Those are corrected for the default integrated run. This is not a claim that the
first batch passed. Existing chain/native/worker/reconnect/cold-replay checks are
included in the90.

Review fixes also revalidate connector identities after admission callbacks and
preserve a committed window on publication failure. `place_window_shards` is an
explicit independent authoring operation: rejected floor admission cannot undo an
accepted window. Window101 uses the P2 source; Window103 has its own finite source.
Both survive later window retirement. Concealed wardrobe routes required an
actual typed frame relationship in recorded connector facts. Schema23 therefore
adds optional `WorldConnectorState.frame_uuid` alongside condition `fixture_uuid`.
Publication requires observed frame and endpoint cells, including reacquisition;
changes/removals cannot leak a never-disclosed route UUID. Native traversal already
requires the frame's subjective contact. No hidden live lookup or parsing of IDs.
Both SDKs were regenerated. TypeScript86 tests pass and both SDKs decode145 actual
packets from 11 worker journals. The final secrecy regression and fresh full suite
are running; these earlier packet totals do not certify an unrun case.

Source corrections: Window98 swings inward80°, not outward. Wardrobe's corrected
independent fixed/front_pair/back_hook delivery covers front-closed/back-open.
Human and golem matching-idle chain references are delivered; arbitrary creature
rig fit remains VFX work. Stairs retain2×3 extent and fractional risers, with two
25ft whole-flight lanes and real H0/H2 supports. Their draw origin is separately
recorded in the handoff. The waterfall is15ft source ribbon only. Trench defaults
to authored depth2 with one reusable dry-bed selection. Platform qualifies its
sixteen H2 deck tiles only; no lower undercroft/support/hatch claim.

P7 stopping evidence is recorded per row: Door92's two-cell rigid leaf conflicts
with single-Tile boundary ownership; high Window99 contact lacks a high-sill rule;
skylight carriers still block H2 optics; hatch lacks open art and a valid same-XY
lower destination. Negative floorboard chest placement works, but unguarded floor
contact exposes it: actual board-owned cover/access/support behavior remains
unimplemented. The bridges retain their existing optical failure. No failed proof
was replaced by a cosmetic gameplay claim. Shared connector-removal veto can
retain a stale unusable record after owner retirement; ordinary stair cleanup is
covered, cancellation-safe cleanup is not claimed.

Read-only anti-OOP, antislop/source and plan-adherence agents reviewed the push.
Their actionable source findings were fixed. They ran no tests. Remaining P8:
complete default suite and focused fixes, logging-enabled inactive/active cost
qualification without overlapping tests, final ledger/evidence update and commits.

### P8 qualification checkpoint — implementation `6735f041e5`

The supported P4–P7 batch and the two requested client deltas are committed.
Portable props remain inventory-only: no hand attachments, carrying poses or new
holding system. The implementation uses existing pickup/drop and inventory.

The default suite completed with **7,938 passed, 25 failed and 21 expected
failures** (2,299.62s), not an uninterrupted green run. Twenty failures were the
same outdated connector-field assertion, one was the authored-factory census,
two were ordinary-door contact presentation (clear/jammed), one was the Divine
Intervention chest's content owner, and one was the new wardrobe connector
publication case. See the retained output for the exact names. The first correction batch had 137 passes and 2
failures: direct cabinet-back retirement and the wardrobe route. Those exposed
real missing behavior and were fixed, not dismissed as expectations.

Direct composers now preserve frozen native connector values in capture and the
objective log, and fold completed additions/changes/removals into the world.
Concealed aperture frames still gate player disclosure. The pure projection has
no runtime-owner lookup, and old stripped connector records remain ignored.
Cabinet back retirement now reaches the body through the existing committed
placement callback. Retiring the whole body suppresses reindexing while its
already-admitted component retirement commits. This replaces an incorrect
COMPLETION listener: that event phase deliberately does not dispatch handlers.

Final grouped content qualification: **80 passed in 35.85s**, covering cabinet,
Door91, openings/terrain, static architecture, ordinary-door looks and real worker
publication/reconnect/cold replay. The preceding connector/world-authoring batch
had 86 passes and 2 whole-cabinet retirement failures; those are fixed and covered
in the final 80. **34 world-fold/log/archive/encoding checks passed in 25.53s**.
Both SDK suites pass (Python 114, TypeScript 86), and both decode all **148 packets
from 11 final worker journals**. The final worker tests also exercise concealed
route updates, chain attachment loss/reacquisition and both requested client deltas.
All previously reported default-suite failures now have passing focused checks;
the full default suite was not repeated after those fixes.

Evidence is retained under
[`measurements/triskelion-extra-2026-10-27/p8`](../measurements/triskelion-extra-2026-10-27/p8).
The default suite's repeated Git metadata timeout is environmental; selected
reruns supplied a truthful DND_BUILD_REVISION label. That avoids metadata waits,
not engine work. Cost qualification uses the original unchanged inactive fixture
and a separate logging-enabled chain/glass probe, with no tests run alongside.
Cost results are complete: all 18 inactive request CPU medians and all 3 whole-
fixture CPU medians are below the recorded baseline. No inactive regression was
observed. Chain Bind/Release medians are 26.448/24.596ms CPU including publication
and logging; ten measured released phases have stable ownership. Glass Move is
13.123 ms versus 12.946 ms after removal, with overlapping sample ranges. The complete
glass/movement cycle is stable after warming native tile-cost promotion. The first
unwarmed count assertion failed and its diagnostics are retained. No gameplay
change was needed. All 10 cost logs have a complete final record. See the
[P8 cost report](../measurements/triskelion-extra-2026-10-27/p8/COST_RESULTS.md).

The requested implementation push landed as one reviewed code/SDK/test checkpoint,
with qualification records following separately; it did not use the originally
planned per-phase commit subdivision. Source reviews and the combined behavior
checks above cover the resulting patch. No client/artwork files changed. Remaining
work is the explicitly partial/unsupported content listed in the ledger and client
schema/artwork/VFX adoption, rather than unfinished supported backend recipes.
The earlier memory-work performance gates remain separate and unwaived.

### P0 — Establish the working intake

Use this checkout and the existing schema/SDK generation process. Carry all 46
rows into the follow-up coverage record with source selection, code path, state,
validation and any remaining hold. Record original book facts and deliberate
extensions. Do not edit producer/client files or regenerate unrelated catalogs.

Confirm baseline using the relevant existing surface, item, window, cabinet,
restraint and worker tests. Record one focused content-cost baseline using the
existing fixture, with logging enabled. No broad benchmark matrix or repeated
checksum exercise is needed for appearance-only changes.

### P1 — Finish the appearances and ordinary profiles

Ship the 12 straightforward requirement entries first: doors94/96, floor291/292/
294/297, and fixed glass100/104–108. Add93 using the existing bar state; the bar is
present only while barred, and its fixed ledges belong to the jamb. Preserve
side-specific manual access. No separate bar entity or new lock action.

For intact glass, explicitly retain the current transparent optical rule and
whole-insert destruction policy. Source resin/stained opacity alone does not
authorize a new vision algorithm. Source rest-state qualification does not
qualify a new destruction animation.

Extend the existing furniture data for122/133/160. Use one ordinary two-cell
table profile shared by plain/battered looks, with explicit table defenses and
passable broken remains; do not inherit a workbench's stronger HP/debris merely
because its footprint matches. Worn furniture stays intact unless its authored
starting state is destroyed. The broken chair must actually be destroyed.

Admit299/300 with their real receivers: wall marks use observed wall faces,
corner webs require their two walls, and the fitted tabletop handprint belongs
to the specific furniture appearance. Do not project tabletop marks onto a
floor or count a partly covered requirement as finished. Fountain314 can be
reconciled as the existing canonical fountain's default static fill.

Acceptance: actual factory/recipe construction selects the new data; native
placement and ordinary actions preserve the old physics; permitted seat facts,
replay and SDK decoding retain the selections. Opposite wall faces remain private.

### P2 — Glass as an owned ground condition

Proposed rule: visible, permanent difficult terrain on the authored floor cells,
without automatic damage, saves, bleeding or footwear exceptions. The source
book has no injury rule. This is a deliberate small extension supporting the
human's tile-condition direction; additional injury can be added later as a
separate reviewed rule.

Use the existing ground-surface `AreaCondition` path and a glass content identity.
Validate actual supports and source-local bounds/rotation. A sparse edge of a
sprite touching a tile is not automatically proof that the whole tile deserves
movement cost: author the affected cell set explicitly and keep it consistent
with the chosen rendered patch. Preserve the source anchor.

The condition owns terrain and appearance together. Removing or changing its
footprint clears both. No independent permanent `SurfaceDecoration` survives it.
For initial glass in a room, the recipe creates the patch directly. For selected
breakable objects, create it only from an accepted break once; rejected damage,
replay or reconnect must not create another patch. Do not globally add shards to
every glass item or alter Window97's settled destruction policy.

Acceptance: ordinary walking pays difficult-terrain cost once even with overlap;
non-affected cells keep their costs; removal restores prior terrain; opposite
visibility, disappearance/re-entry, cold replay and reconnect agree. Repeated
creation/removal leaves no modifiers, handlers or descriptions behind. This does
not add a new Sweep/Clean action unless separately wanted.

### P3 — Piles, small portable content and real hidden stock

Piles287/288/289 retain 1×1, 2×2 and 1×1 footprints and their low source bodies.
Proposed default: passable, nonblocking normal terrain. The book describes no
terrain penalty. Use actual mixed material/defense choices, not the default
wooden blocking furniture profile. Rat/refuse forms may be passive or receive
explicit authored item stock; neither has automatic treasure or disease.

The monster-nest form uses a lidless ordinary container with Search Inside and
real items. Existing display mode suppresses lid actions; preserve a fixed nest
appearance if no depletion art exists. Do not invent full/partial/empty sprites.
Use the established content Search default DC13 as an explicit adaptation where
needed, not a quoted book rule. Searching or looting must conserve stock across
destruction, moves and replay. Do not create the R20 centipede in this lane; test
only the capability to hide a normal actor around the selected refuse if already
supported. Any additional creature-concealment rule is recorded separately.

Canister184 is one ordinary small glass container family, not the wearable back
canister. Compose the three source contents with independent `is_open` and real
inventory; use existing contents concealment for the cotton's moonstone. Public
names, variants and closed descriptions cannot reveal the gem. No poison,
healing or alcohol buff is inferred. Preserve the three source inventory/world
appearances and small nonblocking dimensions. No new canister subclass.

Derive filled/empty presentation from actual remaining inventory. The original
three filled forms now have an additive producer delivery with qualified
`empty-closed`, `empty-open`, two empty inventory appearances and a contents-free
`broken-empty-remnant`. Select those actual states; the empty/remnant source hold
is cleared. Do not keep showing removed cotton/liquid or store a second fill-state
boolean. Preserve the original small body and the remnant's one-cell H0 receiver;
all eight glass parts and the original lid are accounted for, independently of loot.

Prove portability through actual pickup, carried Open/Close/Search/Loot, drop,
nested storage and break/spill. Current `StorageChest.set_open` publishes FLOOR
and `contents_visible_to` expects a floor contact: fix those existing seams if
needed before claiming portable containers work. Opening the outer cabinet must
not recursively disclose unopened/hidden inner contents. Glass destruction can
use the P2 recipe where authored. The settled remnant is supplied; elapsed opening
and destruction motion were initially unqualified. The later producer admission
now covers empty break13samples/1000ms and empty/filled lids7samples/500ms;
client elapsed-motion integration remains separate from backend behavior.

Dog accessories295 have a combined one-cell example and three paired-class
selections. Provide the passive ensemble and ordinary pickup/loot units at the
granularity the source actually supports. No separate six-item visual ownership
claim from a combined image, dog AI or feeding system. More granular artwork is
a VFX/art request if independently removable pieces are desired.

Acceptance: native choices expose only accessible contents; exact item quantities
and ownership survive transfer, nested reveal, rejected spill and replay. Existing
containers, racks and inventory publication remain unchanged for ordinary cases.

### P4 — Functional wall chains and condition-owned VFX state

This is explicitly requested new content. Proposed first rules:

- One fixture binds one exact creature in its adjacent receiving cell. Both
  characters and monsters are eligible; apply native condition admission and
  an authored cuff/fixture size range, without a humanoid-only filter.
- Bind costs one action, requires actual hand access to fixture and target, and
  contests the user's Athletics against the target's better Athletics/Acrobatics.
  A tie leaves the target unbound. An incapacitated target needs no opposing
  roll. Contested binding is otherwise the default: friendship or shared control
  does not establish consent. A later explicit consent choice may waive the
  contest; this phase adds no inferred willingness state. Revalidate both
  identities, positions and occupancy at commit.
- The bound source applies ordinary nonmagical `Restrained`: zero voluntary speed,
  attack disadvantages and Dexterity-save disadvantage through the existing
  condition. Hold Person/Monster apply `Paralyzed`, which also removes agency and
  grants stronger attack consequences; copying that whole spell would be a
  different gameplay choice. No concentration or automatic repeat saving throw.
- Escape costs one action, choosing Athletics or Acrobatics against authored DC15.
  An adjacent helper can Release with one action. Ordinary attacks can break the
  fixture using an explicitly authored metal object profile. A lock/key extension
  is optional later; it is not required for the first functioning fixture.
- Destroying/retiring the fixture, terminal target removal, successful escape or
  release removes only this source. A successful native displacement outside the
  receiving cell ends the binding; this is the proposed simple release policy,
  not a physical chain-length or pulling simulation. Other restraints survive.

Compose a mounted physical fixture with one exact source condition and its target
membership. Reuse `SpatialRestraintSource`, shared `Restrained` ownership and
source-specific escape actions. `JawTrap` is a lifetime precedent, not a base for
automatic capture, trap damage or invented trap states. There is no existing
Grapple action to call; use ordinary skill-check primitives for the proposed bind.
Install no actor-enter handler that captures someone merely walking past chains.

The bound condition stores the owning fixture reference; the containing actor
record already establishes the target. Extend its typed **published condition
state** with the needed fixture reference, disclosed only when that observer may
know the fixture. Derive it from the exact existing owner, with no second mutable
attachment store. Event ancestry alone cannot restore this relationship after
reconnect. Regenerate protocol and SDKs normally if the public shape changes;
do not promise this phase is wire-neutral.
Disclosure/reacquisition must update the permitted reference even when the
underlying bound condition has not changed. Do not expose a hidden fixture to
make the visual link convenient.

VFX handoff: fixture/condition content identity, disclosed anchor reference,
target actor, condition lifetime, bind success/failure, release/escape/break and
visibility/reacquisition behavior. Define mount-local and actor attachment intent
with the asset/VFX producer when rendering is undertaken. The backend does not
author a chain simulation, bone animation or renderer. No other chat is contacted
as part of this plan.

Producer intake supplies fixture-local anchors and two straight-mounted reference
poses: six-link human with 0.064-cell cuffs and ten-link golem with 0.264-cell cuffs.
Both are clay bodies normalized to H1.42, not proof of production actor scale,
all-monster fit or clearance during actions. Original idle uses six links and
0.05-cell cuffs; the later matching-idle delivery now supplies the selected
occupied designs. Never change cuffs/link count on Bind or Release. Corner idle
does not qualify corner occupancy, and named redwood receivers do not certify all
walls. Measured rest-curve arcs must not become gameplay reach limits. These are
VFX qualifications, not new condition owners or a universal fitting prerequisite.

Acceptance: real Choices→Command bind/escape/release, blocked access, rejected
admission, two attempted users, overlapping restraint sources, fixture destruction,
displacement and terminal cleanup. A reconnect or newly observing seat can draw
the correct attachment from retained condition state without guessing from logs;
an unseen fixture is not disclosed. Repeated bind/release leaves no registrations.

### P5 — Windows, damaged openings and wardrobe passage

Window98: compose the existing frame, one glazed `DirectionalDoor` sash and the
existing aperture connector. Closed glass blocks movement/propagation and allows
sight; opening clears only the sash. Current doors hardcode band occupancy, while
window inserts share the frame's boundary without occupying its bands. Add a
narrow authored door-insert placement option and exact parent support; no glass
subclass or new Open action. Validate the actual inward swing receiver (latest producer correction: 80° inward).

Window101/103: author explicit initial retained-insert profiles. Missing panes
clear their glass obstruction while retained bars still determine passage/contact;
outer frame and sill remain. Subsequent damage must remove the actual targeted
remaining insert before an aperture is cleared. Compose the specified floor
fragments through P2 with real neighboring support. Do not relabel the intact
Window97 profile with `insert_destroyed=True` and lose the retained bars.
The remaining insert starts active with an explicit material, HP and channel
profile; its later destruction can use the existing clear-remnant outcome.
No new multi-stage damage system is required for these authored starting states.

Door95: source removes lower timber but keeps straps. Define the coarse size and
hand-access rule from its measured opening; use the existing aperture connector
and contact profile if they can express it. A changed look alone cannot prove
crawling, sight through the gap or lower HP. The book supplies no numerical rule.
Record the chosen coarse approximation and test actual allowed/denied users.

Window99: the source aperture lies at H1.24–1.78 with width0.46 and thick panes.
Existing aperture data has a maximum size, but no high-sill reach policy. First
prove a bounded reach/height admission using current actor/support data; otherwise
keep unsupported interactions unavailable until the contact proof passes.
Current contact uses the insert's base height, and an attached insert shares its
frame's base. Disabling traversal alone therefore does not establish correct
melee/manual reach to the high glass.
Do not grant Window97's ground-access Small passage by accident. Any extension to
shared reach semantics needs its own narrow review and regression evidence.

Wardrobe116: preserve the completed cabinet. Author the wardrobe's front
doors/clothes and one concealed interior hook, exact back door and real route.
Passage requires both front and back open: the front doors are physical
obstructions, not merely an inventory-access state. Opening the wardrobe alone
does not open the passage. Reuse the cabinet's
admission/clearance/publication invariants, not its white-mermaid selector or
two-actuator assumptions. The new producer passage derivative supplies three
qualified endpoints while preserving the original shallow-compartment source.
Its aperture is 0.542 cell wide and 1.132H high, with internal floor H0.12569 and
rear sill H0.13128. Preserve those dimensions, back swing100° and front swings
±105°, including the rear neighboring receiver. The missing source-clearance
hold is cleared; native actor fit, sill traversal, front/back clearance and real
route continuation remain to be proved. Source endpoints do not certify native
traversal or elapsed opening/destruction motion.
The original three combined states omitted front closed/back open. The later
independent fixed/front_pair/back_hook delivery clears that source hold. Qualify
its independent composition and native obstruction; do not auto-close the back.

Acceptance: each opening's retained pieces, channels, size/height access and
destruction agree with native movement and actions; hidden mechanism facts stay
hidden. Ordinary windows/doors/cabinet remain covered. Atomic placement and action
rejection leave no partial assembly or unearned clearance.

### P6 — Water appearances and bounded terrain/traversal content

Drips198/313 use authored dry/dripping parent variants and an exact floor receiver
for puddles. Water inside a curved elevated tub is parent-local appearance, not
floor dressing. The existing wall-pump recipe needs real wall mounting like the
rack/cresset recipe; admitting that family must preserve its actual footprint.
Keep the book's broken-but-dripping pump distinct from the working clean-water
pump. No continuous water production or teapot-fill clock is implied.

If interactive puddles are later selected, use existing WetSurface with its real
Wet, freeze, electrify and vaporize behavior. The first delivery can publish the
visual puddles without that added rules package; no new fluid system is needed.

River110 arch uses the existing two-cell opening geometry with its measured source
registration and actual piers. The current `place_opening` requires walking on
every receiving tile, so add a finite river recipe that validates solid pier
supports and swimming/water receivers in the two opening cells instead. Preserve
the source translation exactly once; bed/bank depth is a separate qualification.
River310 can author real water tiles with walking
disabled and swimming enabled, plus the flow appearance. The engine has one
support height per XY; this qualifies swimming at the surface, not a separately
stored bed ten feet below, diving or current forces. Preserve the book's depth in
content documentation without representing a second playable layer.

Trench312 can have a finite patch of lowered dry tiles with ordinary elevation
and transitions. Its reviewed kit is eight dry bed receivers; choose depth as
authored data since the book does not specify it. Do not place a simultaneous
bridge support above the same XY or claim this resolves the bridge bank issue.

Stairs114 retain their full two-by-three source flights and twelve fractional
risers. Use actual H0/H2 landings and ordinary whole-flight connector movement,
with measured route cost and one lane per physical lane. The vertical-stair kind
currently requires adjacent endpoints; a bounded flight recipe may extend that
admission to its exact finite endpoint shape. This provides atomic whole-flight
traversal, with no stops or per-tread triggers. Do not rescale the art or disguise
the connection as an unrelated passage solely to bypass validation.

Waterfall 311 is primarily a backdrop. Prove a finite visible edge/receiver can
select it through existing appearance/placement facts without creating support
or blocking volume. If those facts cannot express a vertical backdrop honestly,
retain that exact publication gap; do not invent a giant solid prop. The 40-foot
book drop exceeds the reviewed H−3→H0 ribbon, approximately 15 feet. Deliver that
qualified lip/ribbon without stretching it or claiming the complete drop.
Neither the backdrop nor its source context implements falling/current damage.

Acceptance: supported terrain changes real move/swim choices and costs; exact
stair endpoints traverse and invalid landings fail atomically. Appearance-only
water does not change mechanics. Hidden terrain and remote emitters are not leaked.

### P7 — Bounded follow-ups and deferred spatial work (28 October correction)

The human correction replaces the old full-source-geometry proof gates. The
implemented behavior is detailed at the top of this plan and in the current
handoff; prior failed proofs remain in historical validation records only.

| Item | Current backend behavior / deferred work |
| --- | --- |
| Door92 | One ordinary double-hinged owner across four contiguous edges. One state/HP identity; native admission, contact, publication, destruction and retirement cover its full footprint. |
| Skylight109 | Passive twenty-cell ring surrounding a4×4 open center and selecting a visual shaft. Existing ground remains; no mandatory opaque diagnostic carriers, roof floor, light emission or cross-floor route. |
| Platform113 | Sixteen raised deck supports with complete deck/post appearances and perimeter fascia decorations. No requirement for per-post collision. Playable undercroft/functional hatch defer. |
| Hatch115 | Functional through-floor traversal deferred until real upper/lower same-XY destinations and support transitions exist. No new asset request in this delivery. |
| Floorboard175 | Searchable/openable cover contains an actual retrievable chest and its loot. Native ownership/contact blocks covered or stale commands. Destruction spills the intact chest. No required cavity floor, falling or displaced-board simulation. |
| Window99 | Elevated7ft contact through existing support-height reach. Glass destruction leaves the high sill non-traversable; frame destruction clears the edge. Full vertical targeting remains deferred. |
| Bridges42/43 | Deferred by human direction. The rejected solid-bank recipe does not establish a blanket impossibility for coarse openings. |

Corner-web and handprint face selections, plus lip-only waterfall placement,
complete the other bounded work. None requires artwork-fit certification to
publish its backend facts. Read-only anti-slop, anti-OOP and adherence reviews
remain required; their concrete findings were incorporated in this batch.

### P8 — Qualification, commits and handoff

Commit reviewable slices after their relevant checks, rather than one combined
content/mechanics change. Follow HOW_TO_TEST.md: real input, observer-visible
output and lifecycle evidence. Extend existing useful tests instead of asserting
private helper layouts or writing one test per cosmetic key.

For behavior slices: native action/placement rejection, destruction and removal;
ordinary seat choices/commands; visibility and concealment; log capture and cold
replay; reconnect; Python/TypeScript decoding. Regenerate public contracts only
when the facts actually change, including the condition-state addition for chains.

Measure cost with logging enabled: sparse and dense inactive content, one active
glass region, repeated chain bind/release and ordinary move/Choices. Measure request
and CPU cost, handler/modifier ownership after cleanup. If a lane slows, stop and
profile that operation's cause; do not hide it in an aggregate or launch a broad
unrelated timing run. Pure inactive decorations should add no per-turn work.

At integration, run the default suite once, fix and rerun affected failures, and
report full-run and focused-rerun results separately. Check the generated SDKs
and actual delivered packets when the wire changes. Update all 46 dispositions
with implemented/partial/blocked and exact outstanding work. Update the backend
handoff and add the chain VFX section. Never equate a source count or catalog entry
with gameplay completion.

## 6. Design choices and limits to keep visible

These are proposed defaults for this implementation plan, not recorded answers
to the earlier premature questionnaire:

- Glass: difficult terrain, no injury. Book is descriptive; the human suggested a
  tile condition. Optional injury needs its own numerical rule.
- Piles: passable normal terrain by default; real searchable contents where
  authored, with no disease, automatic monsters or invented treasure.
- Chains: functional physical restraint as requested; proposed contested Bind,
  DC15 Escape and helper Release rules above. `Restrained` keeps the victim able
  to act, unlike Hold's `Paralyzed`. Exact size/fit profile is authored explicitly.
- Canisters: portable real containers; source contents are inert supplies and
  actual hidden treasure. No chemistry effects.
- Wet puddles, dangerous slime, active webs, currents and creature-spawning nests
  are possible later content choices; appearance alone does not select them.
- A window aperture size, high-sill access, a two-cell door owner, hatch fall
  behavior and usable roof/underfloor layers must be qualified before claiming
  those rows complete. They do not block the earlier slices.

## 7. Reviews

Required same-task reviewers:

- **Anti-slop / physical review:** `cost_antislop`, checking source geometry,
  smallest sufficient content changes, and explicit capability limits.
- **Anti-OOP review:** `cost_antioop`, checking ECS ownership, existing composition,
  condition-state publication, lifecycle and absence of duplicate systems.
- **Plan adherence / source coverage:** `cost_plan_tracker`, checking all 46 IDs,
  book facts versus deliberate extensions, phase order and remaining decisions.

All three reviewed the draft. Coverage review verified all 46 source IDs once
each and found no scope omission. Anti-OOP review required explicit consent
handling and inventory-derived canister depletion; both are incorporated.
Physical review required high-window contact qualification, the skylight's actual
carrier bodies and the waterfall's 15-foot art versus 40-foot book distinction;
all are incorporated. The river recipe's water-receiver admission, retained-window
insert profile and floorboard's existing negative-base placement are also explicit.
No implementation or runtime qualification is claimed by these source reviews.
During implementation the plan tracker remains active, as AGENTS.md requires.
Reviews use code and supplied sources; no other chat is read or messaged.

The producer-response intake was also reviewed by all three. Physical review
required both wardrobe fronts and back to gate passage and qualification of the
front-closed/back-open combination. Anti-OOP review identified matching idle
artwork missing for both occupied cuff derivatives. Those corrections are above.
Coverage review confirmed all 46 requirements remain, with 41 in the new companion
inventories and five water-related entries retaining their existing sources.
This was a document/source review, with no new runtime test or implementation claim.
