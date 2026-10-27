# Triskelion backend content: reuse, local rules and excluded systems

Status: planning and source/code inspection only, 23 October 2026. No gameplay
implementation, migration, merge or performance qualification has been performed.

Current-state note, 27 October: this is the original planning record. The
[closed content push](CONTENT_PUSH_OPUS_PLAN_2026-10-23.md) supersedes its capability
and decision gaps, including the later removal of hallucinations. For the current
backend-only ready-assets audit, use the
[27 October plan](TRISKELION_READY_ASSETS_BACKEND_PLAN_2026-10-27.md).

## 1. Requested outcome and evidence boundary

Study the Outer Ward floor's required backend content, identify conditions and
interactions, and rank implementation from visual variants to genuinely new
systems. Build reusable content through the existing backend owners. Exclude
new systems that would expand the optimized movement, sensory or targeting
algorithms. Bounded event/fact additions for selected interactions are allowed;
they must use existing routing and audience ownership. This document is a proposal for that work,
not permission to implement every item it inventories.

Inspected baseline: `feature/rules-checking`, commit `1f044792b1`, in
`/mnt/c/users/tommaso/documents/dev/dnd_engine`. The working tree was clean at the
start of this planning pass.

The human stopped the other implementation and explicitly permits ignoring it.
**No code from the stopped worktree is accepted or imported.** Its documentation
is a source brief, not proof of current support or prior approval. In particular,
this checkout has no Triskelion map, special door releases, searchable furniture,
Triskelion coughing condition or chest-opening traps.

Source documents are under
`/home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/`:

- [Backend requirements](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/BACKEND_IMPLEMENTATION_HANDOFF.md>)
- [Book transcription](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/SOURCE_TRANSCRIPTION.md>)
- [Rules/conversions ledger](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/RULES.md>)
- [Content index](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/CONTENT_INDEX.md>)
- [Artwork brief](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/ASSETS_TO_AUTHOR.md>) and [placement reference](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/PLACEMENT_REFERENCE.md>)
- [Audio requirements](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/AUDIO_HANDOFF.md>) and [deferred creatures](</home/tommaso/.codex/worktrees/triskelion-backend/dnd_engine/agent_docs/triskelion-outerward-floor-00/CREATURE_INVENTORY.md>)

The [content inventory](../TRISKELION_BACKEND_CONTENT_INVENTORY_2026-10-23.md)
accounts for all 68 rooms, the 59 previously named treasure records, additional
source stock, audio and deferred creature dependencies. Its purpose is coverage;
the implementation order below follows shared mechanics, not room order.

The [5e conversion pass](../TRISKELION_5E_CONVERSIONS_2026-10-23.md) now supplies
concrete proposed saves, trap damage/durations, discovery and magic mappings.
The human explicitly included hallucinations and excluded **any multi-Z system
in this work**. Use one battlemap per floor and native within-map elevation.
No source-described combat requires simultaneously active floors. Separate
floor transitions are a session boundary, not a reason to add stacked supports.

## 2. Ranking and scope

Rank describes the work required, not whether it already exists or is approved.
An item can contain an inexpensive static body and an excluded active effect.
Never present the body alone as an implemented version of that effect.

| Rank | Meaning | Proposed treatment |
| --- | --- | --- |
| R0 — visual/descriptive | Existing mechanics and physical facts are unchanged; select art, name, prose or surface decoration. | First. Use ordinary visual variants or architecture. No runtime rule is added. |
| R1 — authored composition | New identity, material, footprint, equipment parameters, finite contents, ordinary door/window/light or existing condition composition. | First. Author data using current builders and lifecycles. Validate physical differences; an iron chest is not a wooden-chest reskin. |
| R2 — bounded local behavior | A missing action, state transition or condition built on existing command/condition/spatial-event owners. | Proposed next, after its rules are settled. Work occurs for the selected object or affected occupants, not every prop on every move. |
| R3 — unresolved rules or compatibility | Source edition, gameplay, publication or physical semantics are not specified well enough for faithful implementation. | Record the specific decision. Keep descriptive content separate; do not invent mechanics or bury a conversion in code. |
| R4 — new systems / hot-path expansion | Multi-Z/stacked supports, new physical perception solver, campaign clock, fluid/current simulation, passive discovery sweep or global content scan. | Excluded. Native heights, stairs, swimming and falls are not new systems. A private transient cue is not a physical perception solver. |

Adding ordinary content still has a cost: more nearby objects, lights or active
conditions create legitimate existing work. R0/R1 does not mean zero runtime
cost. Measure representative density before calling the result fast.

## 3. Current reusable owners and their limits

These are source-inspected capabilities, not a claim that new Triskelion cases
have passed tests.

| Concern | Current owner | Limit relevant to this plan |
| --- | --- | --- |
| Ordinary props | [`WorldPropProfile`, `build_world_prop`](../../dnd/content/items/world_prop_builders.py) | Material, HP, defenses, rotated footprints, vertical bands, movement/optical/propagation flags and destruction. Does not automatically give a prop storage or interactions. |
| Visual variants | [`ItemVisualVariantParameters`](../../dnd/items/visual_variants.py), [`FloorItem`](../../dnd/player/facts.py) | Existing `visual_variant_id` supports unchanged mechanics. Use a distinct content definition when semantic/physical facts change. |
| Items and equipment | [`authored_item_builders.py`](../../dnd/content/items/authored_item_builders.py) | Fixed items, weapons, wearables and explicit builders. Reuse these rather than a new content interpreter or per-room factory. |
| Finite contents | [`Inventory`](../../dnd/blocks/inventory.py), [`StorageChest`, exact-child loot](../../dnd/items/environment_interactables.py) | Transfers, stacks, lid visibility and destruction spill exist. General hidden search, locks and on-open traps do not. Chest builder currently uses wood defenses/18 HP. |
| Client contents | [`ContainerContents`, `ContentsChange`](../../dnd/player/facts.py), [`world_publication.py`](../../dnd/player/world_publication.py) | Observed contents and removals already publish. Unknown contents are distinct from an observed empty container. Display depletion should follow actual inventory. |
| Doors and controls | [`DirectionalDoor`](../../dnd/items/environment.py), [`ControlLever`](../../dnd/items/environment_interactables.py), [`ControlLink`](../../dnd/types/controls.py) | Open/close, destruction and direct door/light control exist. Lock/key, one-sided bar, discovery and release prerequisites are missing. |
| Placement | [`WorldPlacementSpec`](../../dnd/types/world_placement.py), [`GridMap`](../../dnd/core/gridmap.py), [`world_authoring.py`](../../dnd/world_authoring.py) | Exact supports, occupied bands, orientation, transactional placement/movement and local invalidation. One support Tile per XY; multi-cell props require equal support elevation. |
| Windows and passages | [`window_builders.py`](../../dnd/content/items/window_builders.py), [`traversal_connectors.py`](../../dnd/core/traversal_connectors.py) | Existing size-gated apertures can use a door as their frame; qualify the chewed-door composition. Window inserts are currently fixed, so hinged state is a bounded local extension. |
| Height and material | [`elevation.py`](../../dnd/core/elevation.py), [`TileSurface`](../../dnd/types/materials.py), native elevation/riser APIs | Tile heights, aligned stairs/ramps and ledge falls already exist. The platform hatch needs local support-transition qualification, not another floor. Raised nonblocking props are supported; raised blocking props do not automatically permit walking beneath them. |
| Water | [`water_factory`](../../dnd/core/base_tiles.py), [`Swim`](../../dnd/actions.py) | Static water/swimming and extra movement cost without swim speed exist. Depth/current/submersion are absent; forced ledge-fall admission currently requires ground, so falling into water is a specific gap. WetSurface effects are not implicit in water terrain. |
| Lights/darkness | Existing torch/campfire builders; [`DarknessZone`](../../dnd/spells/conjuration.py) | Existing light/obscurement ownership is reusable. Source-specific dispelling and directional fuelled lantern behavior are separate gaps. |
| Local hazards | [`AreaCondition`](../../dnd/spatial/area_conditions.py), [`EventQueue`](../../dnd/core/events.py) | ENTER/LEAVE routing is indexed by positions. TURN_START/END hooks are not a reason to register a handler on every decoration. |
| Trap lifecycle | [`FiniteTrap`](../../dnd/spatial/mechanisms.py), [`TrapPayload`](../../dnd/types/traps.py) | Existing finite trap uses saves; condition payload currently supports Poisoned. Four attacks and paralysis are new bounded behavior. d3 is excluded by shared Dice/Damage contracts too. |
| Conditions and cures | [`conditions.py`](../../dnd/conditions.py), [`condition_types.py`](../../dnd/core/condition_types.py), [`abjuration.py`](../../dnd/spells/abjuration.py) | Paralyzed, curse/ability-reduction tags, reversible modifiers and removal exist. Source-specific triggers and long-term progression do not follow automatically. |
| Spell-granting items | [`SpellGrantingItem`](../../dnd/items/spell_items.py) | Several spell templates, charge costs and depletion exist. Does not define missing spells, old-edition powers or a multi-inscription scroll's consumption rule. |
| Authoring export | [`export_world_authoring.py`](../../devtools/export_world_authoring.py) | Existing whole-authoring export uses ordinary world facts. It deliberately bypasses player secrecy and is not a player feed. No parallel map-editor data model is needed. |

Fixed `supported_by_uuid` attachments are boundary assemblies: they require the
same placed boundary and parent destruction destroys the child. They are not a
shortcut for removable shields, a pipe on a table, a chest under a bed or a
wire-suspended dragon skeleton.

## 4. Shared implementation packages

### P1 — bodies, variants, equipment and exact finite stock (R0/R1)

Author reusable content definitions for genuine form differences: corpses/bones,
taxidermy, threefold statue, nymph fountain, partial coffins, rolled/hanging
tapestries, dressers, four-posters, baths/toilets, pump bodies, hearths, bar,
containers, tools and displays. A room supplies position/orientation/initial
state, not a new behavior class. A statue/fountain should have one coherent
gameplay owner unless independently breakable/interactable parts justify more.

Select explicit materials and intact/destroyed profiles. Bones are not masonry;
stuffed trophies are not stone statues; huge iron storage is not ordinary wood.
If the current material vocabulary cannot honestly represent a material, record
the approximation or decision instead of silently assigning mechanics.

Use surface/architectural dressing for wallpaper, mouldings, faces, stains,
recesses, cobwebs and empty fittings that need no independent selection. No extra
entity, condition, light or turn hook merely because the source mentions a detail.

Finite items belong to exact owners. Keep coin/token counts as stacks and useful
equipment as recoverable native items. Do not spawn thousands of coin entities,
duplicate stock across matching displays, merge distinct boxes or put a room's
entire scattered/hidden hoard in the first chest. Looting/destruction must conserve
quantities, including contents inside contents.

The 59 prior treasure names are an inventory checklist, not an adopted catalog.
Historical weapons and magic follow the explicit 5e conversion pass. Ordinary
valuables need identity/value/stack data. Missing native spell/attunement support
remains visible as a gap. Vinegar labeled healing never receives a healing effect.

### P2 — searchable storage and recoverable displays (R1/R2)

Reuse actual inventory and exact-child looting. Extend the appropriate existing
item/action owner for searchable desks, remains, racks, floorboards, pillow/boot
caches and nested canisters. Keep physical footprint independent of storage:
making a desk searchable must not turn it into a chest-shaped obstacle.

Where concealment is needed, propose an **explicit local search interaction**.
The proposed conversion reveals physical caches/mechanisms as ordinary observable
state, using current observer access. Do not add passive searches to movement or sensory discovery.
An examine action, successful reveal, lock release, lid opening and loot transfer
are different transitions; combine only if the chosen gameplay explicitly says so.

Removable shield/armor displays should publish their actual contents becoming
empty. Client art chooses loaded/empty presentation from those facts; no second
server-side display inventory or visual-only copy. A decorative silhouette is
not another recoverable shield. Under-bed boxes keep distinct inventories and an
authored visual relation, with bounded reveal/extraction. This does not require
subcell stacked collision. Nested inventory access/publication still needs work:
current chest access expects floor contact and action aggregation is direct-child.

### P3 — locks, bars and furniture-operated secret passage (R2/R3)

Use explicit passive lock/key/release state and shared actions on the existing
door/container owners. Parameters identify actual item instances or authored key
identities, access side and exact linked passage. No room-ID/display-name checks
and no general puzzle scripting engine.

Required cases: southern bar of room 14; locked furniture/doors in the source;
room 52 interior hook and room 62 mermaid jug operating the same false-back passage;
matching keys, absent keys and destroyed owners. Lock picking/disarm tools, DCs,
costs and failure/retry policy are proposed in the 5e conversion pass, separately
from the rejected implementation's choices.

Ordinary open/close and destruction continue through native door/topology events.
Hidden mechanisms must not appear as actionable hints before their chosen reveal
condition. Search/release/open need honest public facts; if existing facts cannot
represent the chosen behavior, enumerate a minimal contract addition before
implementation. Do not export hidden key matches or trap contents to all clients.

### P4 — actual barricade displacement (R2/R3)

Room 63 describes two couches and three chairs. Reuse admitted object movement
for the affected pieces. Define user-selected or explicitly authored valid
destinations, action costs and rollback policy. Never move a prop through a wall,
overlap occupied bands, conjure clearance or simply unlock the door while the
furniture still obstructs it. No generic autonomous furniture-moving planner.

`GridMap.move_object` validates replacement placement, not the transit route.
The selected action must admit the full footprint's displacement through existing
crossing rules, for example one explicit adjacent displacement at a time. A legal
destination across a wall is not an admitted furniture move. If the required
physical admission cannot use current bounded queries, exclude that behavior
instead of adding a new movement/support solver.

### P5 — water and ordinary supplies (R1/R2/R3)

Only room 28 has the working clean-water pump. A bounded collect/fill interaction
can produce/transfer ordinary water using existing inventory. Use the selected
vessel's remaining capacity; no new reservoir or depletion simulation is required
for this source-described working supply. No hydration,
plumbing network, drainage, spreading liquid or renewable market simulation.

Other fixtures retain their source state: room 5 broken pumps but drips;27 dry;
24 foul trickle;47 failed drains;62 scarce drip into teapot;65 inert hot/cold
faucets. No invented poison, disease or healing. Food, clothing, soap and towels
can be finite stock; any consumption effect needs an existing authored behavior
or a separately specified rule. Static river cells can use existing water and
Swim; this is not a fluid-simulation requirement. Do not add WetSurface's combat
modifiers merely because a tile contains water.

### P6 — existing lights and local environmental rules (R1/R2/R3)

Author lights only where source says they exist and are lit. Two surviving rods
in room 4 do not mean eight lights; room 7's three torches are not stated lit;
room 64's dozens of candles do not establish dozens of active emitters. Rod radii
and magical properties need an explicit conversion. Ordinary burn/destruction
uses the existing owner, not a duplicate always-on source.

Room 14 darkness can reuse `DarknessZone`. The 5e pass explicitly proposes
second-level permanent darkness removed by Daylight. Light and Continual Flame
do not remove it. No executable Dispel Magic implementation was found; that
remains a native spell gap, not a special-case room action.

Room 15 needs a local entered-cell save/damage condition, authored safe carpet
cells and explicit equipment modifiers. Existing ElectrifiedWater is not a valid
reskin: it adds Wet, different damage/timing and surface reactions. Room 26 needs
a local disturbance affecting all occupants currently present and a timed
Coughing condition. Existing GasCloud is not a valid reskin either. See section 5.

### P7 — container traps (R2/R3)

Build shared on-opening trigger integration around existing container, trap,
action/attack and condition lifecycles. Configure room 49 darts and room 53 needle
as separate payloads; do not make one room-specific chest class per trap.

The 5e pass proposes four actual +5 attacks for room 49, each 1d4 piercing, with
ordinary attack events, reactions and source attribution. This explicitly
converts the old d3; shared Dice/Damage contracts need no new die value.
Room 53 becomes DC 13 Constitution, Paralyzed up to one minute, repeat save at
turn-end; initial success negates. This intentionally replaces source save-half
and exploration-turn duration. It does not add Poisoned or damage.

The proposed traps have one activation each. Committed opening spends it;
rejected/canceled opening spends nothing. Destruction disarms it. Closing/looting
never rearms. The conversion document specifies search/disarm and retry rules;
these are explicit adaptations, not source-proven old-edition behavior.

### P8 — converted magic items and deferred source mechanics (R1/R2/R3)

Follow the 5e pass: historical weapon profiles; Potion of Heroism from temporary
HP/Bless; proposed finite Light/Daylight wand; standard protection cloak/boots;
three separately consumable scrolls. Reuse native item/condition owners. Identify,
Prestidigitation and standard attunement remain concrete support gaps; no new
magic-item framework or complete attunement system is part of this lane.

The complete idol curse, week-long book study, probabilistic
exploration-turn searching/sorting, resale economy, emotion sensing and addiction
are outside the proposed implementation phases. A local touch-penalty condition
is technically feasible, but shipping just that does not implement the idol.
Keep any deliberately reduced variant a human decision with honest labeling.

### P9 — hallucination exposure and private cue delivery (R2, included)

Use an indexed area exposure tracker, a separate actor-owned 24-hour condition
(both INTERNAL through native condition visibility),
and a typed transient cue projected only to the controlling audience. The
[conversion pass](../TRISKELION_5E_CONVERSIONS_2026-10-23.md#4-hallucinations-included-local-condition-and-private-cues)
defines exposure, re-entry, intervals, rest/time skips, cure and hearing policy.
Add retained payload/event codec and ordinary player fact/SDK support; keep false
sounds out of physical sensory sources, contacts, target choices and occupancy.
No global timer, scan of all furniture, fake creature or public source leak.

## 5. Condition and interaction requirements

| Source | Trigger and authoritative state | Required interactions / unresolved rules | Rank |
| --- | --- | --- | --- |
| R02 cold | Described increasing discomfort near southwest hearth. | Explicitly no damage. Inspect prose is enough for this lane; continuous proximity narration is not required. | R0; proximity feature excluded |
| R14 darkness | Permanent authored area; removal ends that area's effect. | Proposed second-level darkness with Daylight removal; native light/obscurement cleanup must agree. Dispel Magic remains a missing spell. | R1/R2; missing spell R3 |
| R15 electrical floor | Enter exposed cell: DC 13 Dexterity; failure 1d4 lightning, success none. Carpet safe. | Source metal armor −4 / protective footwear +2 retained as explicit local modifiers. No paralysis or Wet; safe carpet mask is authored, not movable in this lane. | R2 |
| R26 gray mold | Disturbance exposes all present occupants not already resolved during this stay. DC 13 Constitution; failure 1d6 rounds Coughing. | Re-entry permits a new save. No damage, Poisoned status, attack penalty or suffocation. Additional wandering check remains excluded. | R2 |
| R49 darts | Committed opening: four +5 attacks, each 1d4 piercing. | Native outcomes/reactions/critical hits/HP/death and causal owner. One activation; no d3 contract change. | R2 |
| R53 needle | Committed opening: DC 13 Constitution, failure Paralyzed up to one minute; repeat at turn-end. | Native immunity/removal; no damage or Poisoned. Success negates/ends, explicitly replacing source save-half duration. | R2 |
| R64 touch | Proposed DC 13 Wisdom; failure −1 attack rolls/saves for 1d4 days. | CURSE, reversible modifiers and Remove Curse; not Bane. Full idol remains excluded, even though this primitive is bounded. | Local primitive R2; complete feature R3/R4 |
| R64 removal | Weight progression begins when idol leaves the room, not merely when lifted. Intent to return permits carrying; abandonment elsewhere produces 2–5 Strength loss, minimum 3, over 1d4 days. | No weight-rate or intent predicate supplied. Inventory admission limits do not implement increasing carried weight. Return prevents further evil; source does not clearly cancel touch penalty immediately. STR loss ends on return or specified cures. Native Remove Curse/Greater Restoration offer pieces, not the whole state machine. | R4, excluded |
| R65 fungus | Third owner turn-end: DC 13 Constitution poison save. Failure: 24 h; every 30 min d6=1–2 gives random direction/d12 cue. | P9 and 5e pass specify local time, rest skip, private publication, cure and hearing policies. No real source/door/creature and no sensory algorithm change. | R2, included |

All new conditions must remove their own modifiers/registrations cleanly on
expiry, cure, owner removal and runtime reset. Magical/nonmagical classification
and existing antimagic interactions must be selected from the actual rule, not
inherited accidentally from a convenient parent condition. Do not make a
poison-save category imply poison damage or an unrelated Poisoned condition.

## 6. Existing verticality, separate maps and excluded systems

Static floor/material/boundary data, current height steps, existing ramps/risers,
windows and ordinary prop footprints are R1 composition after source/art review.
Room 7's +10 ft platform is not inherently a new vertical system if represented by
current single-surface supports. Stair art must match actual blocked envelope and
landing cells, not a decorative two-by-two placeholder. **Multi-Z is excluded
from this work, including as a fallback for a difficult prop or opening.**

| Requirement | Representation and boundary |
| --- | --- |
| Platform/stairs | Existing Tile heights and aligned STAIRS/RAMP transitions, with native retaining boundaries. One support per XY. |
| R37 skylight into the garden | Opening art and authored illumination. It does not require multiple supports at an XY or a concurrently simulated garden map. |
| R35 suspended inert dragon | Raised static, explicitly nonblocking prop with `base_height_steps`. Existing height-aware range is usable. Blocking center props still affect all bands; do not promise an underpass by changing height alone. No wire/support simulation. |
| Under-bed boxes | Separate inventories, authored visual placement and bounded reveal/extraction. Qualify nested access without sub-five-foot stacked collision. |
| R51 chewed door | Qualify the existing size-gated aperture with the door as frame. Author conservative size/optical/contact facts; no subcell hole solver. |
| Hinged windows | Local open/closed insert state using current boundary publication. A full DirectionalDoor cannot simply overlap the retained frame's occupied bands. |
| R07 platform hatch | R2 qualification candidate, not an existing feature. Source says a hatch in the +10 ft platform, not a lower-floor destination. A local action may change the one active support and resolve affected occupants through native falling, only if placement/topology/publication can be kept transactional. No second simultaneous floor or new support solver. Leave active hatch behavior unsupported if that proof fails. |
| River/swimming | Existing water terrain and Swim. No depth/current/submersion simulation. WetSurface's combat modifiers are not automatic. |
| Falls | Existing ledge fall damage is usable. Current forced-fall admission requires walkable ground; water landings need specific qualification. No general claim that changing tile height automatically resolves falling. |

Source audit: R03, R21, R33, R44 and R67 stairs connect named separate maps;
R68 reaches the inner ward at ground level. R37's skylight is an architectural
opening. R38 goblins may flee upstairs for help, and a wandering result may bring
a creature from an adjacent level, but neither specifies simultaneous cross-floor
combat/LOS. They can be future boundary exits/arrivals. The described hearing and
reinforcement links (12/13, 35/43/67, 50/61, 58/60) are within this floor.
This audit covers the supplied ground-floor source, not unseen books for other
floors. It does not implement map loading or invent reinforcement timings/rosters.

The following are outside this lane:

- Multi-Z/stacked floors, simultaneous floor simulation, general underpasses or
  support/suspension simulation. Other-floor content/loading is separate work.
- New exact diagonal/subcell collision or a new chewed-hole solver. Existing
  aperture composition is a bounded qualification, not permission for either.
- Fluid flow, currents, vertical submersion and waterfall simulation. Ordinary
  water/swimming/collecting supplies remain allowed.
- Passive hidden-object discovery and new physical sound/visibility processing.
  P9 private transient cues are included through existing audience routing.
- New campaign clock/calendar/scheduler, per-prop global turn/move listeners,
  automatic mood/addiction simulation or economy/search-time subsystem.
- A new directional-light/fuel simulation for the bull's-eye lantern. Ordinary
  light is not an equivalent implementation of its beam/fuel behavior.
- Creature spawning, random encounters, rescues/dialogue/quests and other-floor
  content. Their requirements stay in the inventory instead of disappearing.

**Separate playable-session gap:** current encounter recipes require at least
two roster slots (`core/content/encounters.py:916`), and normal combat ends at one
conscious faction (`encounter.py:1418`). The handoff's single-explorer completion
policy is not in this baseline. Content authoring/export can proceed, but do not
claim a persistent solo exploration session is implemented. Any explicit session
policy change requires its own narrow decision and validation; do not add dummy
enemies or alter combat ending as incidental map content work.

## 7. Scalable authoring and client contract

Use existing content definitions/builders, passive map placement values and
native action/condition composition. Repeated content varies by authored data:
identity, visual variant where appropriate, material, defenses, occupied cells,
orientation, initial state, exact contents and explicit links to other owners.
No new registry framework, behavior DSL, renderer binding layer, room dispatcher
or broad item inheritance hierarchy.

Separate four facts in authoring/review:

1. What the source actually specifies, including counts and rules.
2. The selected native representation and any explicit conversion.
3. The physical placement/interaction supported by current owners.
4. What the client can actually observe and render from published facts.

Resolve links once during construction to exact owners. Keep static metadata out
of repeated gameplay scans. Never use room labels, substrings like `hide`, sprite
names or display names to decide damage, conductivity, inventory or unlocking.

State transitions must pass through existing mutations so placement, light,
inventory, action discovery and public events stay consistent. Clients should
receive ordinary identities, current observable state and causal transitions.
For any missing public lock/reveal/actuator state, list the exact missing fields
before a minimal schema change; do not assume a backend boolean is client support.
Use ordinary protocol generation and both SDK checks if a contract does change.

The existing complete-authoring export is suitable for editor inspection; player
feeds retain normal secrecy. Do not rebuild the stopped map as an alternative
runtime or require an accepted editor to invent backend physical semantics.

## 8. Proposed implementation sequence

No phase begins automatically from this planning task. R4 is not a promised
future phase. Unresolved R3 behavior does not block independent R0/R1 content.

| Phase | Work | Exit evidence |
| --- | --- | --- |
| 0 — review concrete conversion | Use the 5e pass for saves, traps, discovery and magic; review remaining compatibility gaps and inferred source counts; decide solo-session scope separately. | Proposed authored changes remain visible. No full attunement/missing-spell/multi-Z implementation smuggled into a content primitive. |
| 1 — content primitives | P1 identities, truthful physical profiles, finite stock and existing light/door/window composition. Small representative authored scenes before floor assembly. | Native creation/placement, pickup/equip/container conservation, intact/destruction and client-visible facts for each materially different family. |
| 2 — reusable local interactions | P2 storage/search, P3 locks/releases, P4 barricade and P5 pump, in independent slices. | Each implemented family works across its intended consumers; full lifecycle and secrecy, not one room-specific hardcoded example. |
| 3 — local hazards, traps and hallucinations | P6 floor/mold/darkness; P7 darts/needle; P8 supported item effects; P9 exposure/private cues with ordinary codec/SDK work. | Correct recipients, native effects/cures, elapsed duration exactly once, private delivery/reconnect, no duplicate activation and paired timings. |
| 4 — selected floor integration | Compose reviewed content into source-reviewed geometry. Do not adopt stopped placements/stock blindly. Reconcile required exact counts, wall relations, readable passages and supported art dimensions. | Source coverage ledger, finite inventories, map reachability, representative real player commands and ordinary authoring export. Full playable solo flow only if its separate gap was resolved. |

A shared primitive is qualified across consumers. A generic storage/search/lock
feature is not complete because one demonstration chest works. Scope names must
match actual supported families, with unsupported cases called out explicitly.

## 9. Observable validation and performance plan

Follow [HOW_TO_TEST.md](../../HOW_TO_TEST.md). Before code changes, record each
slice's requested behavior, public/native boundary, input and observable outcome.
Use ordinary character creation for meaningful player fixtures; do not replace
specialized builds with generic premades.

Representative checks:

- Object identity/material/footprint and correct native breakage; decorations
  stay inert. Multi-cell props clear every occupied support on removal.
- Exact finite stacks and nested inventories survive open/loot/move/destruction;
  repeated actions cannot duplicate treasure. Distinct boxes remain distinct.
- Locked/open/revealed/spent states are different; wrong side/key or canceled
  operation preserves state. Secret contents remain unknown until disclosed.
- Displays actually lose recoverable items. Searching a corpse does not make it
  a combatant. Broken furniture does not leave invisible blocking geometry.
- Barricade movement checks each real footprint and failed displacement cannot
  falsely open a route. Door transitions update native sight/movement as usual.
- Room 15 safe carpet, exposed cells and equipment modifiers; room 26 every present
  occupant, no re-roll merely for a move within the same exposure episode.
- Four distinct dart outcomes and needle initial/repeat saves; normal immunity,
  cure, action denial, expiry and destruction/cancellation behavior where chosen.
- Darkness/light changes and cleanup use actual owner state. No content-only
  test may weaken established visibility or spell rules to make a scene pass.
- Hallucination exit persistence, reset/re-entry/cure, two controlled audiences,
  unaffected witnesses, rest/time skips and reconnect without replayed cues.
  Fake cues must not become targetable entities or public world sound sources.
- Existing elevations/stairs/swimming and supported falls stay native. Hatch,
  chewed door and hinged windows need focused admission/publication proof; no
  additional simultaneously active Z layer is allowed to satisfy a fixture.
- A few actual HTTP commands and both SDK reductions prove publication/reconnect
  for new state; detached recorded facts must not depend on live native owners.

Before implementing a behavior batch, measure the **unchanged accepted baseline**
on existing comparable scenes and the proposed representative content density.
Do not report stopped-worktree numbers as this branch's baseline.

| Measurement | Purpose |
| --- | --- |
| Ordinary movement and Choices with no nearby special content | Protect the existing common path. |
| Same local scene with many unrelated remote props/conditions | Detect newly introduced global scans/listeners. |
| Dense furnishings, exact stock and active lights | Separate necessary visible/output cost from avoidable repeated work. |
| Selected open/search/unlock/loot/control command | Price bounded new interactions, including publication and JSON. |
| Entry into electric floor/mold; several present occupants | Price local trigger/effect/sensory work and correct recipient count. |
| Hallucination exposure, cue, cure and bulk rest skip | Price actor-local state and audience projection; verify unrelated actors/props add no new scan and skipped time creates no synthetic-turn backlog. |
| Destruction, barricade movement and light switch | Check bounded invalidation and transition spikes. |
| Repeated commands plus a longer retained history | Detect content-induced history, registration, allocation or payload growth. |

Keep native execution, worker dispatch, sensory/capture/projection, JSON,
payload bytes, SDK decode and actual transport clocks separate. Cold construction
and `/mnt/c` import time are separate from gameplay. Record machine load, sample
count and paired distributions; do not chase ~1 ms busy-machine noise or infer
p 95 from a few samples. No numerical regression budget is invented here.

Acceptance is no reproducible unexplained common-path regression, no added
per-step work proportional to unrelated content, and no large unexplained
transition lag. If a feature needs a new hot-path system, move it to excluded
scope rather than undertaking an optimization/rewrite to justify it.

## 10. Decisions left explicit

These are planning questions, not permission requests for ongoing code work.

- Source counts versus layout capacity: the old ledger reports reductions
  36→12 beds in 48, 8→4 in 53 and27→14 in 55. Those are not source facts, and this
  session does not reapprove them. Likewise selected bardiche/armory/table-stack
  counts and random treasure outcomes must be separately identified.
- The 5e pass now proposes saves/DCs, trap attacks/durations, repeated exposure,
  one-shot/rearm, discovery/costs and item mappings. Remaining native gaps include
  missing spells, attunement, half cover, silver-resistance interaction and lantern
  beam/fuel; they are not solved by names or implied by line-of-effect blocking.
- False-back release versus opening, physical
  clearance, which keys exist on this floor and which are creature-carried.
- Native vessel capacity support for collect/fill, source-proven lit states and
  physical/art dimensions for apertures, windows and hatch qualification.
- Whether any explicitly reduced version of an excluded source feature is wanted.
  Default here is to keep it unsupported, not silently approximate it.
- Whether a persistent creature-free exploration session belongs in a separate
  backend task. The floor's content plan does not authorize changing defeat rules.

## 11. Reviews and completion record

Required reviewers for implementation: an adherence agent tracks the whole slice;
an anti-slop reviewer checks scope/source truth and coverage; an antiOOP/ECS
reviewer checks passive data, ownership/lifecycle and import direction. These are
collaboration subagents, not other chat threads.

For this planning pass, `triskelion_interactions_review` inspected current
object/action owners and serves as anti-slop reviewer;
`triskelion_conditions_review` inspected conditions/events and serves as
antiOOP/ECS reviewer; `triskelion_source_inventory` checked the source inventory,
conversions and excluded creature/audio requirements. Their document reviews
found the shared d3 contract gap, replacement-placement versus transit distinction
and several source inventory details. These are incorporated explicitly. All
68 room rows and all 59 named treasure keys were reconciled. No tests or
benchmarks were run for this documentation-only pass.

Revision after human feedback: hallucinations are included as P9; a concrete 5e
conversion pass replaces broad conversion questions; native swimming, falls,
raised props, stairs and heights are recognized. The cross-floor source audit
supports separate battlemaps. Multi-Z and fluid simulation are explicitly out.
The same reviewers checked this revision. Antislop review corrected two false
reuse claims: silver resistance bypass and half-cover bonuses are missing native
behavior. AntiOOP review replaced a proposed special cure hook with existing
poison-family aliases/tags and clarified INTERNAL visibility for both exposure
and hallucination state. Source review found no remaining substantive mismatch.
All 68 rooms/59 treasure keys and local document links were rechecked; no runtime
tests or benchmarks were run because this remains documentation-only work.
