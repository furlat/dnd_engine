# Whole-game XYZ migration

Date: 28 October 2026. Branch: `feature/xyz3d`.

Status: implementation authorized on 28 October; M0–M4 backend complete; M5 combat/effect migration next, from clean
checkpoint `690559b93a`. Production baseline remains `20631b0472`, with
playground/evidence checkpoint `8ad31b86e3`. The rules below incorporate the human's decisions of 28 October
from the [review handoff](../XYZ_PLAN_REVIEW_HANDOFF_2026-10-28.md).
The later [lean addendum and climbing decision](../XYZ_PLAN_LEAN_ADDENDUM_2026-10-28.md)
also apply: general climbing is out of scope for now. No gameplay rule remains
open in this plan. The later implementation authorization does not qualify the
playground as a production replacement or waive the flat timing gates.

The human requested this plan, then explicitly requested that **the exact
facing-buildings playground become a playable game map**. That map is a required
delivery below, not an optional demonstration. Smaller fixtures support diagnosis;
they do not replace it.
The subsequent request adds one shared exercise variant with floor holes, a
1×1 courtyard tower at Z=2 and several actors demonstrating behaviors in a short
legal turn sequence. Preserve the original reference as well as that variant.

The historical XYZ plan is rejected and is not an architectural source for this
work. On 28 October the human explicitly authorized reusing its **failure cases
only**. The [case-to-scene matrix](XYZ_GAME_FAILURE_CASES_2026-10-28.md) translates
all MF01–MF32 outcomes into current fixtures without importing old architecture.
This plan starts with the current code, the human's first principles, and
the experiments documented in [the playground README](../../mapeditor/README.md)
and [visual exploration notes](../research/XYZ_VISUAL_EXPLORATION_NOTES_2026-10-28.md).

## 1. Result we are building

Replace objective map addresses `(x, y)` with `(x, y, z)`, where one Z step is
five feet. Multiple supports may occupy the same XY. A creature standing on a
bridge and one underneath it occupy different cells, can move independently,
and receive the correct perception, choices, effects and updates.

Keep the useful 2D machinery. A floor is still processed with planar arrays;
projected routes are shared across receiver heights. Add bounded height checks
and explicit connections between supports. Do not create a dense voxel world,
a separate game engine per floor, or a second authoritative spatial system.

The finished change covers the engine, content, session commands, player seats,
AI, protocol, Python and TypeScript SDKs, Godot's SDK and presentation, reconnect,
recording and passive replay. It must preserve ordinary flat-map behavior and
speed. More reachable tiles or additional receivers are real extra work and
must be measured separately from migration overhead.

The first playable map includes support-to-support flight between storeys,
jumps, voluntary drops and being pushed/thrown off a height. **Every committed
actor position and every turn end is a support Tile.** Flight is a way to
navigate between supports, as one transfer like a jump. There are no actor air
positions, mid-air stops, airborne occupancy, airborne sight receivers or air
destinations in Choices. This is a deliberate rule, not a deferred feature.

This does not add a live-game save/resume system, continuous physics, new creature
body-volume rules, procedural room generation or a new artwork pipeline.
Existing movement, spell and condition rules remain the starting point. General
wall/cliff climbing is out of scope. Future ropes or wall ladders can provide
explicit use-item/interact transfers; do not add them or climbing animations as
a migration prerequisite.

## 2. What the experiments prove—and do not prove

The current connected scene has 1,382 supports, three occupied support heights,
six stair assemblies, ten authored links and 29 named probes. Its original
stair-free counterpart has 1,402 supports and 25 probes.

The most recent comparison uses the same original 25 observer positions,
alternates the two documents, and takes 40 warm samples per observer and case.
The following are **solver kernel medians**, not complete game-turn timings:

These are historical playground results at its former four-foot setting. They
do not qualify the now-decided six-foot rule. M0 records a fresh six-foot run
and changed answers; the corner row is diagnostic history only.

| Operation | No stairs | With stairs | Interpretation |
| --- | ---: | ---: | --- |
| 2D + floor openings | 0.109 ms | 0.108 ms | Little stair overhead |
| 2D + centre height bounds | 0.123 ms | 0.124 ms | Little stair overhead |
| Height bounds, centre + four source corners | 0.223 ms | 0.225 ms | Corner retries have a measurable cost |
| Movement, 150-foot budget | 0.088 ms | 0.184 ms | Median reached cells: 256 → 563 |
| Movement, 300-foot budget | 0.154 ms | 0.428 ms | Median reached cells: 504 → 1,382 |

Preserved raw evidence: [stairs comparison](../research/xyz_evidence_2026-10-28/stairs-cost-comparison.json).
The [evidence note](../research/xyz_evidence_2026-10-28/README.md) records the
original local source and limitations. Preserve it with the sandbox baseline;
this is an existing run, not a new production qualification measurement.

The earlier ground-only production comparison was about 0.115 ms for packed
arrays / 0.122 ms for tuples on 646 tiles. This is a different workload from
1,382–1,402 stacked supports. It is useful context, not a demonstrated whole-game
speedup. The approximately 0.002 ms cached-answer lane is also a different case.

The sandbox proves independent XYZ supports, cheap shared XY work, useful floor
occlusion, and explicit stair connectivity. It does **not** qualify:

- Production light settlement, concealment, special senses, contacts or seat memory.
- Production eight-direction movement, action costs, reactions, hazards or occupancy.
- All finite-height wall/window interactions. Fast modes currently share a
  centre-based 2D wall pass; source corners retry floor crossings only.
- Every intermediate wall or solid volume. Endpoint-floor wall masks alone are
  not a complete rule for a tall obstacle or a wall on a third level.
- Body clearance for stairs, physical bridge girders/undersides, or free flight.
- Full command, AI, publication, logging, SDK and rendering costs.

Production import must account for a convention difference: production NORTH is
`(0,+1)` in `dnd/types/world_placement.py`; the sandbox's edge named `south`
addresses the `+Y` boundary. Convert boundaries explicitly; do not copy side
strings as if they were identical conventions.

## 3. Coordinate and ownership contract

### 3.1 Coordinates are data, with explicit meanings

| Value | Final meaning |
| --- | --- |
| World position | Actor's exact support position `(x,y,z)`, with Z in five-foot steps; placed objects retain their support anchor and separate physical bands |
| Tile/support position | Integer `(x,y,z)` at the support top; every committed actor position identifies one |
| Tile UUID | Existing durable support identity; retain it |
| XY projection | Explicit `(x,y)` for planar kernels and indexes that intentionally combine heights |
| Footprint offset / cardinal direction | XY displacement, unless that specific feature declares a vertical vector |
| AoE aim / destination / contact / route endpoint | Full XYZ position |
| Optical sample | Support position plus 6 feet at both ends for every creature; declared emitters use declared height and carried lights use the carrier's 6 feet |
| Object base/top height | Existing absolute physical vertical interval, independent of support identity |
| Occupancy layer | Existing GROUND/AIR/UNDERGROUND contact category; not a numerical Z coordinate |
| Camera orientation / asset facing | Existing presentation/orientation data; not a substitute for elevation |

Use plain tuples, existing data records and free functions. Introduce explicit
type aliases where they remove ambiguity; do not build a coordinate class
hierarchy. Do not globally replace every two-integer tuple: many are directions,
image coordinates, bounds, local offsets or genuinely planar routes.

`Tile.position.z` becomes the sole writable support-height authority. Retire the
independently writable `Tile.height`. A temporarily retained read accessor or
published compatibility field must be derived from Z, never independently set.
An existing elevated tile becomes `(old_x, old_y, old_height)`, not `(x,y,0)`.
Convert dependent entity/object/connector references using their actual support.

Z storage may use signed integers; initial authored examples remain Z >= 0 as
discussed. Do not import the playground's 0..24 limit or add underground gameplay
as a prerequisite.

### 3.2 One world, several supports per XY

`GridMap` retains ownership. Its tile map becomes XYZ keyed and its UUID index
points to XYZ. Entity membership, ground items, ground effects, connector
endpoints and support references identify exact supports. Preserve the current
`commit_entity_membership`/`get_entity_position` requirement that every actor is
in a Tile. Entity position and Tile membership change in the same commit.
Flight/jump passage can cross space without support; only take-off and landing
supports are actor locations. Do not introduce air Tiles or a separate flight
actor/world manager.

XY-column queries are explicit derived queries, used for height intersection,
landing selection and physical placement. An ambiguous XY lookup must never
silently select the top, bottom or first floor. Old XY-only entry points may be
adapted at a declared legacy-content boundary where the support is unambiguous;
normal game execution must not use that fallback.

There is no canonical walkable floor per XY. A support is real or absent; an
upper floor does not erase the lower one. Conversely, an address in empty air
does not automatically create a walkable Tile.

Current `_support_columns` in `GridMap` is an XY spatial scan index keyed by X
and a Y chunk. Its name does not mean that a vertical support index already
exists. Keep these responsibilities explicit when migrating it.

### 3.3 Physical volumes are not support addresses

`WorldObjectPlacement` remains authoritative for object geometry. Its supporting
Tile references gain XYZ; its XY footprint offsets stay XY. Absolute base/top
bands and already three-component removed-band coordinates keep their existing
physical meanings. Do not accidentally turn them into four-component values.

Keep using placements' existing base/top height bands and physical contribution
lookups. Filter blockers by their own storey/height range; do not build another
interval index, wall-height bucket system or per-window aperture solver for this
migration. Preserve one object identity and existing attachment/channel rules;
do not copy an object into several authoritative floor placements.

Floor support and opacity are separate facts. The initial wooden floors/decks
are opaque slabs with explicit holes. A floor slab does not imply an infinite
solid column beneath it: that would fill the ground under a bridge. Terrain,
cliff faces and solid architecture must use their declared physical geometry.
Audit water and existing special surfaces before deriving slab behavior from
all Tiles indiscriminately.

Placement, reorientation, opening, breakage and removal update the same derived
indexes through existing commits. A wall spanning two levels must be one
physical obstruction with consistent visibility and damage state.

### 3.4 Position and height edits remain transactions

Migrate `Entity.update_entity_position`, `GridMap.commit_entity_membership` and
their publication together, including contact state and exact support
membership. Keep rollback on failed commits. No direct position
assignment in connector execution, teleport or forced movement.

Changing an unoccupied support's Z changes its coordinate key. Validate the new
position and update its indexes through the existing event lifecycle. Preserve
current rejection rules for attached objects/connectors.

**Reject a height edit under any creature before mutation.** Do not carry actors,
rekey their resident state, or implement moving platforms. Cancellation or a
collision at the requested height leaves the previous world intact. Ground
removal/support-loss remains governed by existing admitted displacement and
landing rules, with no actor left on a retired support.

Height changes currently invalidate movement only. Under XYZ, floor/volume
changes also invalidate affected sight, light, propagation, contacts and choices.

## 4. Keep planar data fast

### 4.1 Arrays and packed cell facts

Keep `CellLayer(x0,y0,values)` planar. Its owning world/observer collection selects
Z once outside the inner kernel, for example a mapping from Z to existing layer
values. Retain planar bit order and vectorized operations.

At boundaries that can contain several floors, publish explicit Z-tagged planar
batches. Each batch carries the existing packed mask/value payload and its Z;
order batches deterministically by Z. A deletion, entered-cell reset, visibility
mask and tile column must retain the same plane identity as its cells. Empty
results remain unambiguous. Row tables containing positions use XYZ, and
`RowBits` still refers to rows in that specific table.

This is a data-format change, not a new layer-manager framework. Specify the
concrete wire records and cross-language golden examples in M1, before live
protocol activation. Do not expand packed cells into thousands of JSON tuples
merely to add Z.

Use a plain **Z → existing planar layer** table. There is no mandatory compact
level-slot table, slot-to-Z remapping or many-word floor packing. Do not add
special >64-floor or sparse-distant-floor machinery/workloads for a scenario
this game does not have. Add a derived slot representation only if the selected
kernel measurably needs it; record that evidence before accepting the extra data.
Keep existing planar boxes, clipped to the query window, and avoid allocating
a full XYZ volume.

### 4.2 Shared XY routes and height preparation

Reuse production supercover/entry rules and their route tables. For a source,
build the projected XY traversal once; evaluate relevant receiver levels using
arrays over those routes. A one-plane query uses the existing planar kernel
without paying for cross-level preparation it does not need.

The human clarified during M3 that the intended integration is **2D + the
precomputed centre height-limit table**, as tested in the playground. This
supersedes the lean handoff's preference for a gap anywhere along the XY route.
Keep centre-only six-foot samples. Reuse one shared 2D wall pass, then read
slab occupancy at the table's fraction `f=(slab-source)/(target-source)`.
There are no runtime angle calculations, full 3D rays or corner retries.

Record table preparation, fresh kernel, full settlement and retained memory
separately. The playground's ~0.128 ms prepared kernel is not comparable to
native preparation plus settlement. The first M3 candidate's ~1.9 ms fresh
geometric query rebuilt native geometry and used repeated route gathers; it is
failed integration evidence, not acceptance. Use existing revisions for bounded
prepared geometry, with one replaceable snapshot per channel. Do not retain a
source × receiver × slab expansion of target associations; the small height
coefficient table and existing owner/receiver arrays suffice.

### 4.3 Obstruction channels and invalidation

Vision/light, physical propagation and movement remain distinct channels.
Transparent glass can pass sight and block movement and a spell's physical
propagation. Opening or breaking an object changes its existing channel facts.

Current authored solid walls and sight-blocking props are one storey tall:
two steps / ten feet. One-step props already pass sight. Use each placement's
existing `base_height_steps`/`top_height_steps` to apply its blockers to its own
storey. Doors/windows retain their existing open/closed and channel behavior.
No additional height-bucketed edge machinery, finite-interval ray tests,
parapet subsystem or window-interval implementation is required.

The standard rim is ten feet (Z=2). A five-foot cliff variant (Z=1) is below a
six-foot eye; seeing over it follows the decided rule. Verify that example
without turning it into a new low-wall geometry system.

Evaluate approximations against the decided rules and named cases, recording
their observable results. Reject a candidate that violates those rules rather
than inventing another deferred rule choice. Missing an entire intermediate
building is not an acceptable undocumented approximation.

Extend current cache read dependencies with the levels/slabs/placements actually
read. A floor hole on an intermediate level can change a result whose endpoints
are on other levels. Initially, conservative invalidation of cross-floor entries
over the affected XY window is acceptable; ordinary plane-local results should
retain local invalidation. Benchmark door/floor edits, not just static queries.

Retain existing observer/owner cleanup. Reset, retirement, removed levels and
ended effects must release their prepared arrays and remembered descriptors.

## 5. Gameplay rules decided by the human on 28 October

These rules are normative, as relayed in the review handoff. Implement and
measure them; do not reopen them as deferred choices. The subsequent human
decision excludes general climbing for now, as recorded in section 12.

### 5.1 Sight and light

- **Centre sample only.** No production corner retries. Use the human-confirmed
  2D pass plus precomputed centre height-limit table from section 4.2.
  Walls/windows use their existing storey ranges and channel facts.
- **Six feet above support at both ends, for every creature.** This fixed rule
  keeps sampling mutual. Do not substitute per-size eye heights or the previous
  four-foot playground setting.
- A declared light emitter uses its declared height; a carried light uses the
  carrier's six feet. Source height is part of preparation inputs, not another
  actor location. Keep optical and physical-propagation channel rules distinct.
- At M0 rerun the sandbox probes at six feet and record every changed result.
  Make a quick check of the content audit: current solid walls and all sight-
  blocking props are ten feet; one-step props already pass sight. There is no
  current low-wall blocker needing migration. Confirm that fact at M0; do not
  invent affected content or launch a new low-wall subsystem.
- Retain production bright/dim ranges, source suppression, darkness,
  concealment, darkvision and special senses. A green geometric probe is not
  equivalent to perceiving a target.
- Audit each special sense's existing optical/propagation behavior. Ground-
  connected sensing must not cross an isolated upper floor merely because XY
  matches. Do not add a new acoustic simulation.

### 5.2 Distance and range

Extend the existing `dnd/core/elevation.py` support-distance rule to XYZ supports:

```text
max(floored planar distance in feet, vertical difference rounded up to 5 feet)
```

Both endpoints are support positions; take Z directly from those positions.
This rule applies to range, reach, threat and sphere membership. There is no
Euclidean-XYZ comparison or deferred metric decision. Movement keeps its own
transition costs; the explicit flight-hop cost in section 5.3 uses this formula.

The handoff corrects the earlier Baldur's Gate explanation. The authority for
this game is the human's selected formula above; do not import high-ground
attack bonuses or a downward range extension. Both are out of scope.

Range, geometric AoE membership, line of effect and movement cost remain named
operations. Matching their units does not make them interchangeable.

### 5.3 Movement, connectors and existing displacement

Preserve production eight-direction admission, diagonal corner rules, cost
rounding, predecessor/tie behavior, terrain modes, safe routes, occupancy and
remembered collisions on flat maps. The sandbox's cardinal float-cost Dijkstra
is evidence of connectivity, not the production replacement.

Build navigation over exact supports with ordinary planar neighbors plus
admitted transitions. Existing slopes/progressive elevation remain supported;
do not require a stair link for an ordinary step the current game permits.
Sharing XY alone never connects heights.

Route legs crossing a named connector retain that connector's identity and
execute through the existing traversal command, revalidation, reactions,
resource debit and final commit. A movement-only stair can participate in a
route whose execution expands those legs. A connector requiring an action,
bonus action or interaction remains an explicit action decision; do not smuggle
its cost into a walking-budget edge. Current commands/choices should expose
that distinction rather than adding a parallel movement executor.

Keep the existing fast flat search for uniform local costs. Use the required
weighted search for connected components that need it. Search bounds must
account for nonlocal/cheap connectors; the existing assumption that movement
budget bounds an XY rectangle is not universally valid once such links join it.

#### Flight, jumping and falling are first-playable requirements

**Positions and execution:** every committed actor position is a support Tile.
A flight leg connects two supports and may cross the open courtyard or an open
façade to another storey. It executes as **one transfer, like a jump**. Reactions
happen at take-off and landing; an opportunity attack for leaving reach happens
at take-off. An interruption settles at the take-off support. Nothing is ever
committed in air. Choices offer supports only.

Use the existing transaction order: take-off reactions, revalidate capability,
passage and destination, one supported-position commit, then landing reactions.
A veto before commit leaves the actor at take-off; an effect after a completed
landing applies there and does not rewind the actor to its origin.

A flight leg costs the section 5.2 support-distance between its endpoints, with
no additional ascent/descent surcharge. The flyer route is a supports-only graph:
ordinary walking neighbors plus straight air hops between supports. Hops are
considered only within the remaining movement budget and computed only when the
active flyer's movement is queried. Grounded actors pay no hop-search cost.
Reuse the existing movement/discovery/command owner; no air-neighbor lattice,
new occupancy index or flight-only actor system.

**Passage:** reuse sight's shared-XY route and slab/opening test for the movement
channel. Check the actual swept passage, not final sight eligibility: transparent
glass can block a body, a closed slab/door blocks it, an open façade admits it.
Do not reuse six-foot visual sampling as permission to pass body-blocking geometry.
Retain current physical-access/size admission rather than inventing body physics.
Revalidate the landing and passage through the existing transfer lifecycle.

**Jumps:** same supported-endpoint transfer model, using the actor's legal jump
allowance and existing expenditure rules. Interruption leaves it at take-off.
Use the decided support-distance rule, including Z, when comparing a destination
with the actor's existing jump allowance and movement budget; validate passage
and landing too. A reachable XY alone does not authorize an arbitrarily high
jump. Preserve the current jump ability/modifiers, not a new ballistic or high-
jump subsystem. Test a permitted rise and a rise beyond allowance. Use the short-
gap pads for success and the original courtyard for over-range rejection.
No take-off or landing rule creates an air state.

**Shove, pull, throw and voluntary drop:** a ledge displacement lands on the
first support below its actual destination column, with existing fall-damage,
prone, prevention and reaction rules. Do not skip an obstructed/occupied first
landing for a convenient deeper floor. A displacement into a column with no
support below is rejected without mutation. There is no unresolved fall state
or encounter-boundary policy to design. Use existing displacement actions; no
new Throw command or artwork animation is required. Preserve forced-movement
opportunity-attack exemptions.

**Flight loss:** losing flight while standing on a support changes no location.
A transfer interrupted by loss of eligibility stays at take-off. No mid-air
fall or hover state exists.

**Climbing:** ignore general climbing for this migration, including automatic
wall/cliff neighbor generation based on a climb speed. Stairs, legal jumps,
flight transfers and falls cover current travel. A rope or wall ladder could
later supply an explicit use-item/interact transfer through existing connector
execution. That is future authored content, not a new climbing system or a
required animation. The two jump pads remain ordinary map tiles.

**Telekinesis:** preserve its existing supported-transfer behavior rather than
create a new vertical spell mode. In `dnd/spells/transmutation.py`, destination
selection and execution already use supported endpoints, 60-foot caster-to-
target/destination limits and a 30-foot displacement limit via support distance.
They reuse `GridMap.admit_airborne_transfer` and `commit_forced_movement`; despite
the helper's name, this does not authorize a committed air position.

Migrate those shared calls and the spell's XYZ selection together. Retain allied
controlled landing, hostile saving throw/impact and actual-drop damage behavior,
concentration/repeat-action ownership, costs and authoritative revalidation.
Do not make hostile telekinesis spend a flight movement budget or give an allied
controlled descent ordinary hostile-impact damage. Existing tests in
`tests/engine/test_telekinesis_landing.py` cover changed support heights and landing
damage; they are evidence for existing semantics, not yet proof of two supports
at the same XY. Extend them to stacked supports, an upward legal transfer, a
lower landing, blocked passage, unsupported destination and a Z difference that
exceeds the spell limit. Keep Choices/Preview/command and both SDKs consistent.
Where an old fixture raises occupied ground to arrange its initial state, author
the height before deploying the actor instead. Do not exempt tests from the new
occupied-height rejection or change their landing/damage expectations wholesale.

Teleport, banishment/return, remains and summoning retain their own destination
validation, always ending at an exact support. Existing AIR/UNDERGROUND contact
categories are not actor altitudes or permission to leave Tile membership.

#### Melee threat and opportunity attacks

Migrate `Senses.get_threathened_positions` and its uses in `entity.py` (safe paths,
reaction exposure and close pressure). Its current flat square/visibility/range
filter is insufficient. Evaluate candidate XYZ **supports** with the section 5.2
metric and physical weapon access; a walking detour cannot establish reach
through a floor.

Require balcony reach into the courtyard, no threat through a solid slab,
flight/jump take-off from reach, stair-leg interruption, and safe paths using
the same disclosed threat domain. Keep voluntary/forced provocation policies
and take-off/landing reactions. Do not enumerate or publish air targets.

### 5.4 Areas, ground effects and cover

Move `objective_footprint`, Preview and execution together so they use the same
XYZ footprint. Preserve the three existing propagation modes: line of effect,
connected propagation and ignore barriers. Height membership and obstruction
are separate filters.

**Membership:** same-floor areas use today's planar kernels unchanged; their
fresh-result timings are part of gate F. Other floors are considered only within
the shape's vertical reach under section 5.2. A sphere repeats the **same planar
circle** on every reached floor; no per-floor radius slices or volumetric sphere
solver. Cross-floor line of effect reuses sight's floor-opening/hole mask with
physical-propagation channel blockers. Affect each creature once, even when
several floor/volume records contact it.

| Shape/effect | Decided anchoring and footprint |
| --- | --- |
| Sphere | Center on the aimed support; existing planar circle on each floor within vertical reach |
| Cylinder | Base on the aimed floor, rising by its declared height; existing planar circle |
| Cube | Bottom face on the origin floor; today's XY orientation and planar footprint |
| Cone / line | Aim at an XYZ cell; same-floor aiming gives today's result; retain the planar footprint on eligible floors and apply cross-floor opening/propagation checks |
| Ground residue / spikes / oil / ice | That floor only; exact support contacts |
| Ground-connected spread | Existing ground-neighbor policy on exact supports; no automatic vertical material flow via stairs |
| Walls / domes | Declared height measured from their base floor |

**Required exercise cases:** one Fireball reaches creatures above and below
through the one-floor hole, the aligned shaft, and at a balcony edge. Preview
and execution use the same membership/propagation and deduplicate recipients.

**Decided fallback:** if cross-floor AoE evaluation adds cost beyond measured
variation, restrict AoE to its own floor and tell the human with the failing
lane and cost. Do not waive the regression silently or retain a slow geometric
fallback. Mark the cross-floor cases as not delivered under the selected
own-floor fallback; do not call them passes. This policy is already decided,
not another deferred approval step.

Connected propagation is not the movement graph: an action-cost teleport is
not an opening for fire or gas. Staged destruction must still let a blast reach
new recipients after it destroys a barrier, without applying damage twice to
the same UUID across several contacted supports/volume bands.

Keep current cover, line-of-effect and perception eligibility rules. Audit their
height inputs explicitly; do not quietly turn geometric visibility into a new
cover system or claim full silhouette-based D&D visibility.

## 6. Whole-game change inventory

File names below identify owners, not a request to rewrite each subsystem.

| Area | Primary source | Required migration |
| --- | --- | --- |
| Tile/world ownership | `core/base_tiles.py`, `core/gridmap.py`, `entity.py` | XYZ keys, one elevation authority, exact membership and atomic changes |
| Planar primitives | `types/cells.py`, `core/cells.py`, `core/view.py`, `core/geometry.py`, `core/navigation.py` | Preserve XY kernels; explicit Z ownership and position/offset separation |
| Physical geometry | `types/world_placement.py`, `core/world_edges.py`, `core/presentation_geometry.py` | Exact supports plus existing placement bands, orientation and support admission |
| Navigation and displacement | `core/navigation.py`, `core/traversal_connectors.py`, `actions.py`, `entity.py` | Multi-support routes through native action semantics; landing, costs and reactions |
| Perception and illumination | `blocks/sensory.py`, `core/sensory_fold.py`, `types/senses.py`, GridMap light/FOV owners | Layered cells, contacts, light settlement, special senses and invalidation |
| Combat/areas | `core/aoe.py`, `spatial/area_reach.py`, actions and spell effect owners | XYZ aim/range/footprint/Preview, staged breakage, target deduplication |
| Conditions/traps/environment | `spatial/area_conditions.py`, `environmental_conditions.py`, `memberships.py`, `triggers.py`, `ground.py` | Exact support footprints, crossing/ground/volume distinction, entry/exit once |
| Position-indexed event handlers | `core/events.py`: `EventQueue._spatial_handlers_by_position` and register/update/remove/dispatch paths | XYZ handler keys; Spike Growth, Spirit Guardians, auras and direct triggers agree with geometric membership; no stale listeners after movement/removal |
| Object systems | Placement, mechanisms, portals, restraints, inventories and remains | Exact anchor/support references; no held-item graphics or carrying subsystem |
| Authored content | `core/content/battlefields.py`, `encounters.py`, `character_deployment.py`, `scenarios/*`, `content/items/static_architecture.py` | XYZ deployment, duplicate checks, previews, connectors and compositions |
| Player facts and memory | `player/facts.py`, `world_columns.py`, `world_reduction.py`, `world_stamps.py`, `world_digests.py`, `audience.py` | Z-tagged packed facts, independent remembered cells, object/effect retirement |
| Player commands/choices | `player/commands.py`, `choices.py`, `selection.py`, `choice_projection.py`, `session.py` | All target/destination/extra positions; response-local references and paths |
| AI | `ai/seat_policy.py`, `ai/policies/basic.py` | XYZ keys and stair-aware progress from seat-visible information |
| Events/replay/logging | Event records, `player/capture.py`, `history.py`, `recorded.py`, `game_log.py`, `game_replay.py`, server archive/spool owners | Typed schemas, exact snapshots and bounded retention; no live-resume feature |
| Protocol and SDKs | `server/protocol.py`, `devtools/export_player_protocol.py`, `sdk/python`, `sdk/player-typescript`, `sdk/protocol` | Versioned schema, generators, handwritten key/fold helpers and vectors |
| Godot | `sdk/*`, `presentation/world.gd`, `interaction.gd`, `ground_overlay.gd`, `movement_media.gd`, `spell_placement.gd`, `native_source_lights.gd`, `placement.gd` | Independent floors, picking, rendering, motion, effects, lights, journal/reconnect |

Paths starting with `core`, `types`, `player`, `spatial`, `blocks`, `ai`,
`content` or `scenarios` above are under `dnd/`. Godot is the separate
`NDClientGodot` repository. Its work must be coordinated against the new contract;
no Godot source is changed by writing this plan.

### 6.1 Specific traps that must have acceptance evidence

1. Sensory `_pack_cells` currently packs observer key + X + Y into int64.
   Do not append Z by overflowing it. Use compact support/plane indexes or
   explicit columns with checked ranges; preserve deterministic ordering.
2. Seeing empty ground must not erase a remembered object upstairs. Static
   stamps, current values, entered-cell resets and retirement all need Z.
3. An audience controlling actors on several levels must combine discoveries
   without merging their same-XY supports or leaking undiscovered floors.
4. Choice tables, extra target positions, ordered wall vertices, Preview-local
   references and route candidates all carry independent coordinate contracts.
5. TypeScript `positionEligibility()` currently keys `${x},${y}`. Generating
   three-component types does not fix that handwritten key.
6. AI `_key` destructures XY, and `_progress` rewards decreasing XY distance.
   A necessary first step toward stairs can increase that distance. Obtain
   progress/route cost through a session query available to **any seat**, backed
   by existing subjective `GridMap.compute_paths` / `path_search` and its
   disclosure rules. First reuse existing Choices/path facts; extend the shared
   query only if necessary. No AI-only solver over PlayerState and no privileged
   objective-map read. `can_reach_between(..., subjective=True)` is a straight
   physical-access test, not a navigation solver; retain it for contact/weapon
   access rather than confusing it with path distance. If no known route exists,
   keep today's behavior: choose another target or hold. No new fallback solver
   or undisclosed-stair exploration rule.
7. Godot interaction currently rejects a target sharing the actor's XY and
   performs local XY range/alignment filters. Upstairs targets must reach native
   choice/Preview validation instead of being rejected locally.
8. Rendering already adds elevation fields. Converting position to XYZ must not
   add support elevation twice. Creature contact category is not another Z.
9. Current retired-event memory fixes must survive. Do not retain a whole
   history or every prior prepared level arrangement to simplify the migration.
10. Melee threat/OA and safe-path exposure consume the same exact XYZ candidates
    and physical-access rules, including flight/jump take-off and stair legs.
11. EventQueue's position-indexed handlers are a separate owner from a condition's
    membership set. Both must change together; inspect actual handler dispatch
    for moving auras, Silence, ground triggers and removal.

## 7. Required playable map: the exact playground scene

Author it through the existing battlefield/encounter catalogs, with a proposed
ID `battlefield.xyz_facing_buildings`. It must appear in normal game selection
and use normal sessions, turns, player commands, AI and logs. The sandbox
endpoint is not its runtime engine.

Source layout: `connectedBuildings(3)` in `mapeditor/src/model.ts`. Freeze a
plain-data export ([preserved reference](../research/xyz_evidence_2026-10-28/connected-buildings.json))
so the native builder and sandbox can be compared
without running TypeScript inside the backend. Keep the no-stairs variant as
a control. Do not regenerate the layout procedurally during each test.

| Part | Exact intended layout |
| --- | --- |
| Basin ground | X -10..27, Y -6..10, Z 0 |
| Four-tile outer rim | Outer bounds X -14..31, Y -10..14, Z 2; exclude the basin interior |
| Building A | X -5..3, Y -1..5; supports at Z 0, 2, 4 |
| Building B | X 14..22, Y -1..5; supports at Z 0, 2, 4 |
| Facing façades | Open toward one another; ten intervening courtyard columns |
| Other room boundaries | Existing three-sided walls, ten feet per storey, same openings/orientation as source |
| Building A stairs | Broad flights at (-4,0,0) and (0,0,2), source rotation 0 |
| Building B stairs | Spiral flights at (16,0,0) and (20,3,2), source rotation 0 |
| Basin access | Broad stairs at (7,-6,0), rotation 0; and (10,10,0), rotation 2 |
| Shafts / cliff openings | Preserve the source's removed upper supports and cut cliff faces |
| Landmarks | All 29 named probes with their exact XYZ coordinates |

Preserve negative X/Y coordinates. After geometry import, compare the 1,382
supports, 256 boundary entries, six assemblies and ten links by position and
meaning. Counts alone are not proof. Native composition may represent one
boundary with a different number of objects; compare resolved geometry instead
of forcing object-count equality.

The 29 probes become encounter notable positions and deterministic deployment/
diagnostic locations, not 29 mandatory live actors with artificial senses.
Provide a playable encounter recipe using existing creatures, with deployment
on both buildings and the courtyard/rim. Include an AI that must use stairs.
Provide a diagnostic recipe that places a normal observer/target at selected
landmarks for direct comparisons. Do not author new creature mechanics for it.

Use existing walls, wooden floors, cliff, broad-stair and spiral-stair content
and presentation keys. The baseline's facing façades remain empty. Separate
variants add a wall, glass window, closed/open door and opaque deck/hole at named
locations, so each edit's effect can be compared without changing the baseline.

The native game's diagonal routes and connector costs govern gameplay. Preserve
the authored stair geometry; verify the sandbox's 25-foot broad and 20-foot
spiral costs against native definitions rather than quietly overriding native
rules. Consequently the sandbox's 120/110-foot building routes are not automatic
native route-cost expectations.

The separate bridge scene also becomes a regression fixture: one creature above,
one below at the same XY. Finish native physical support/side geometry using
existing profiles where needed; do not claim the playground's deck-only model
qualifies an entire bridge asset. This does not change the exact facing-buildings
map by adding a new bridge into its courtyard.

The [case-to-scene matrix](XYZ_GAME_FAILURE_CASES_2026-10-28.md) defines named
edits on one shared exercise map: a tower with upper door/window and roof,
short-jump approach pads, a one-floor hole, aligned shaft, ledge, light/hazard
stations, and several ordinary actors working in parallel. Each case
records the exact operation, expected observable result and measurement boundary.
Do not alter the baseline to fit every case simultaneously. Static probe colors
cover only geometry; native actions, seat bytes, SDK matches and replay cover
the gameplay and delivery failures. A roughly four-to-six-round legal exercise
is the target; malformed edits, reset/replay and scaling use controlled runs of
the same map rather than forcing every assertion into one combat transcript.

## 8. Protocol, replay and client delivery

Current independent versions at the audited source:

| Contract | Current version |
| --- | ---: |
| Live player schema | 24 |
| PlayerSequence | 9 |
| RecordedSequence | 7 |
| Objective LogHeader | 1 |
| Entity snapshot / analytics evidence | Separately versioned envelopes |

Check these again when implementing; select the next versions then. Bumping the
live schema alone does not migrate archived events or snapshots.

New XYZ sessions use a coordinated backend/SDK/Godot contract. Finish existing
sessions before changing that installation, or explicitly restart them. Do not
mix formats in one epoch or silently drop Z for an old client. Preserve the
current exact-version/digest negotiation.

Old archives remain unchanged. `LogHeader.code_commit` already records the
source revision: replay an old objective log with that revision and its matching
dependencies. The new runtime does not promise to decode every old schema.
**No archive upgrader, migration converter or maintained parallel runtime is
part of this work unless the human requests one.** For legacy formats without
that header use their existing provenance; do not invent one. Never append zero
to every historical tuple or rerun old commands under new spatial rules.

New XYZ logs, player sequences, reconnect spools and Godot journals must round-trip
through their actual readers. Passive objective replay reconstructs seat
initializations, updates and state. Choices and Preview are live queries, not
responses captured by the current objective log or player operation spool;
preserve separate query fixtures when comparing those responses. Replay does not
restore a live game worker; `Start` currently has no resume-from-log contract.

All games remain logged and kept until manually deleted, as previously chosen.
Preserve background compression/I/O and the current bounded handoff; do not
reintroduce GIL-heavy worker serialization or unbounded copied event histories.

Godot handoff includes the concrete schema, golden fold vectors, regenerated
contract artifacts, handwritten helper changes, sample XYZ streams, the playable
map recipe and all currently known deviations. It includes:

- XYZ cell keys and Z-tagged packed folds, audience memory and journal replay.
- Picking an exact support when several project to one screen location, with
  active-level/cutaway control sufficient to inspect each floor.
- Actor/prop elevation once, correct sprite ordering and independently rendered
  lower/upper floors; hiding artwork does not alter backend visibility.
- Native eligible targets and Preview for vertical attacks, movement routes,
  spell placement, light origins and connector animation endpoints.
- Existing assets and directions. No held-item rendering or new carrying system.

**Ownership:** this backend task owns `dnd_engine`, its Python/TypeScript SDKs,
backend evidence and the handoff files. The human's designated **Godot/client
agent** owns all changes in `NDClientGodot`, including its handwritten SDK and
presentation scripts. This plan does not authorize the backend agent to edit
that repository. A change of owner requires direct human instruction. No
cross-chat messaging is implied; provide the handoff for the human to propagate.

Separate M4 backend qualification from M4 Godot qualification so backend work
can be verified without pretending the client has been delivered. Whole-game
completion still requires the client's real consuming test.

## 9. Implementation sequence and acceptance gates

Make reviewable commits by cohesive behavior. Do not land all stages in one
large commit and attempt to explain performance afterwards. Each stage records
its source, changed behavior, focused checks and cost result. Tests follow
`HOW_TO_TEST.MD`: observable inputs/outputs, batch validation, no private-layout
tests that merely mirror the implementation.

**Test conversion policy:** existing flat-test helpers may add their explicitly
declared base Z at the fixture input, including `create_test_entity` and spell
regression builders. Elevated fixtures use their actual authored support. There
is no production `z=0` fallback to keep old tests green. Classify each failure
as setup/API conversion, an explicitly accepted rule change, or a regression.
Change expected output only with a recorded behavioral reason; never regenerate
all expected transcripts or golden data wholesale.

**Flat timing gate F:** M2, M3 and M4 each must pass paired existing-flat lanes
for Gallery, visibility, hidden objects, the 400-trap first refresh and movement,
plus same-floor AoE, including affected Choices/AI/publication/logging phases. Use same-source
fixtures and M0's measured variation; a repeatable slower lane blocks that stage
unless explicitly waived. A number merely written in a report is not a pass.
Stop expansion and profile the failing lane instead of deferring it to M8.

### M0 — Freeze behavior, scene and baseline

1. Preserve current sandbox and this plan in reviewable checkpoints when
   implementation is authorized. Freeze the exact scene's plain-data export.
2. Record existing flat and elevated-map behavior, current protocol identities,
   named gameplay fixtures and the relevant timing lanes on the same machine.
3. Apply the decided section 5 rules. Rerun all sandbox probes at six feet;
   record changed answers and both floor-opening and centre-height-table costs.
   The human selected the centre table during M3 (§4.2), superseding M0's
   original floor-opening preference. Quickly confirm the content
   audit that no sub-storey sight blocker exists. Climbing is excluded, not an
   unresolved choice. Do not reopen rules or add a no-landing policy.
4. Record the source/environment location. Separate WSL `/mnt/c` I/O from engine
   CPU, setup from queries, and answer-cache hits from fresh results.

Exit: reproducible baseline, frozen scene, six-foot probe deltas and low-wall
check under the already decided production rules. No
claim of compatibility based only on a sandbox screenshot or kernel number.
Checkpoint the plans, visual notes, sandbox source/tests and cited raw timing
evidence in Git before beginning production implementation. Keep copied media,
dependencies and disposable screenshots ignored. A citation to an ignored local
JSON alone is not durable evidence; retain a small versioned evidence directory.

### M1 — Define data and wire examples without changing gameplay

1. Add explicit world-position versus planar-coordinate types in dependency-low
   modules. Classify the existing tuples by meaning; do not mass-replace them.
2. Specify one Z-tagged packed-cell contract and golden examples for two cells
   sharing XY, updates/removals and an audience viewing both.
3. Define support elevation ownership, object interval interpretation, route-leg
   identity and snapshot/version changes. Regenerate contract artifacts on the
   feature branch when complete; activate the live schema as a coordinated unit.
4. Keep transitional conversion at named boundaries and require unambiguous
   support data. No permanent `z=0` defaults in native spatial methods.
5. Before M2 chooses hot key representation, run paired flat-map key-cost
   measurements for tile lookup, entity occupancy/membership, senses/path tables
   and EventQueue's zone-handler index. Include hash/lookups, insertion/removal,
   memory and an actual flat operation so microbenchmarks do not select a design
   on their own. Compare XY base with XYZ tuples; consider internal compact IDs
   only if measured, retaining XYZ at game boundaries and one authority.

Exit: reviewers can trace one XYZ cell through engine data, wire, both SDKs and
Godot's planned folds. XY vectors and offsets retain their meaning. Key overhead
is measured before the representation is spread across the engine; unexplained
flat-operation regression stops that choice.

### M2 — Migrate support ownership and native movement

Implement in smaller coherent cuts: tile/index ownership; entity and placement
commits; connector/displacement endpoints; then navigation and condition-member
lookup. Bring each producer and its consumers together rather than leave mixed
tuple lengths inside a running subsystem.
Bring forward the minimum flat-path command, event, sensory, reference-fold and
publication/logging plumbing whenever a changed position reaches those callers.
M2 must run actual flat Gallery/Choices operations for gate F; it cannot defer
all their coordinate changes to M3/M4 and call a broken flat lane untestable.
Full stacked settlement remains M3 and SDK/client delivery remains M4.

1. Convert authored single-support maps using each tile's real old elevation.
2. Admit stacked supports, exact Tile occupancy and existing placement-band
   lookups by storey. Every actor remains attached to its exact support, including flyers.
3. Adapt navigation while retaining the flat fast path and native transition
   rules. Execute connected routes through existing commands, not direct jumps.
4. Cover failed commits, simultaneous same-XY actors, doors at landings, blocked
   destinations, removed supports, connector costs and entry/exit reactions.
5. Extend support-to-support flight/jump/forced displacement through the same
   movement owner. Qualify ceiling obstruction, take-off interruption, first-
   support landing, rejected no-support displacement and threat/OA candidates.
   Measure budget-bounded hop search only on queried flyers.

Exit: native domain commands can move through a small stacked scene and preserve
flat paths, costs and reaction order. **Gate F passes.** This is not yet the
complete game delivery.

### M3 — Integrate layered sight, light and seat state

1. Convert planar world/observer array ownership and packed fact production.
2. Integrate the chosen shared-XY height policy into existing sensory settlement,
   preserving special senses, illumination, concealment and contact resolution.
3. Apply existing placement-height ranges and door/window channel behavior.
   Add no independent wall/window-interval system.
4. Migrate layer-sensitive memory, static stamps, retirement and audience merging.
5. Benchmark flat and stacked static queries, actor movement, emitter movement,
   doors and floor edits; release prepared state on reset/removal.
6. After each operation in the mutation variants, compare incremental sensory/
   light state with the existing explicit full-refresh check, including an
   intermediate door/slab that previously blocked a view. Reuse the pattern in
   `tests/engine/test_moving_ordinary_light.py` and
   `test_sensory_movement_origin.py`. Pair it with Gallery's
   `devtools/performance/seat_oracle.py` for live-seat/fold equality and disclosure.
   They are distinct checks: the Gallery seat oracle alone does not force a
   cold sensory recomputation. Run these checks outside timed measurements.

Exit: no floor aliases or information leaks; flat semantic comparisons pass;
incremental-versus-full and seat comparisons pass after every variant operation;
**gate F passes**. Cross-floor accepted examples pass and costs are attributed. A five-ray
reference remains a diagnostic, not a production fallback hiding a slow path.

### M4 — First playable delivery: the exact buildings map

This is the first whole-stack milestone, before the long tail of spells and
content. Do not substitute a generic two-room proof for the requested map.

1. Add the section 7 battlefield and encounter recipes through the existing
   catalogs. Author the same floors, open façades, rim, stairs and landmarks.
   Add the shared exercise variant with tower, holes and parallel actor roles
   from the case matrix; keep the original scene available for comparison.
2. Migrate command, Choices and Preview position fields and response-local maps.
3. Backend owner updates Python/TypeScript SDKs and delivers the section 8
   handoff. The human-designated client agent updates Godot's SDK, folds,
   targeting, floor selection, picking, rendering and movement. Coordinate the
   matching feature-branch contract; do not claim the other owner's work is done.
4. Fix AI identity and progress using disclosed seat connectivity; validate the
   case where its first useful move goes away from a target in XY.
5. Play through movement, stair transfers, a ranged attack between storeys,
   a landing door, lighting change, reconnect and replay using normal sessions.
   Capture a basic new-format log here; full archive qualification is M7.
6. Include supported upper-floor flight across the courtyard into the tower,
   short-gap jump, voluntary drop and being forced off a balcony/cliff, with
   actual landing, damage, resource use and reactions. The native path must
   appear in Choices/Preview/commands and the selected seat's saved view.
7. Run the native AI and independent Python-SDK agents through terminal matches
   on this map (the existing Codex/Monty player integration where available).
   Include a match with native AI and two independently driven player seats;
   preserve and fresh-process replay both player views. Do not substitute a
   direct-engine bot or manual Godot session for this backend-only proof.

Backend exit: live SDK matches, native AI, recorded views and **gate F** pass.
Client exit: the human can select and play the exact familiar map in Godot and
its consumer/journal checks pass. Report these exits independently. Existing
production maps still work. Unmigrated vertical spell behavior is explicitly
unsupported on this feature branch, not falsely marked complete or shipped.
Enforce that limit consistently through ordinary Choices, Preview and command
validation; the initial encounter uses qualified actions. Merely documenting a
limitation while allowing an action to execute with flattened XY is not enough.

### M5 — Complete combat, effects and exceptional movement

1. Migrate each area shape and its presentation, footprint identity/cache,
   Preview, targeting, recipients and execution together.
2. Migrate ground fields, persistent volumes, traps, crossing triggers, connected
   propagation and staged barrier destruction by shared owner families.
3. Complete summons, teleports, returns, remains, item drops and remaining
   effect-specific interactions with the flight/jump/fall behavior already
   delivered in M4, explicitly including the existing Telekinesis cast and paid
   repeat transfer, allied/hostile landing and height-sensitive limits. Preserve normal condition, action economy and ownership rules.
4. Check all existing sense and targeting variants against overlapping supports.
   Add no alternative AI-only targeting or action path.

Exit: the gameplay matrix in section 10 passes. No mechanic silently uses a
flattened map, and ordinary flat spell outcomes remain compatible.

### M6 — Complete authored content and map authoring boundaries

1. Convert remaining map/encounter builders, deployment zones, previews, notable
   positions, duplicate-placement tests and content identities.
2. Requalify stairs, bridges, walls, doors, windows, cliffs, hatches and existing
   assemblies with upper/lower supports. Preserve orientation and asset keys.
3. Update existing authoring/server operations to take explicit XYZ and return
   useful rejection reasons for unsupported placement. Do not create a room
   generator or a new map-editing service as a prerequisite.
4. Keep the playground useful for comparison; native scene import/export is
   plain data with declared coordinate conversion, not a TypeScript dependency.

Exit: current content loads, the exact playable map is catalog content, and
authored elevated maps preserve their intended supports and physical profiles.

### M7 — Complete persistence and whole-game qualification

1. Qualify new objective logs, recorded sequences, player frames, reconnect and
   Godot journal replay with stacked-floor state and removed/changed geometry.
2. Verify old-log rejection/version messaging under the new runtime and document
   replay from its recorded commit. Do not implement archive conversion.
3. Run the default suite, SDK/fold conformance, named scenarios and Gallery parity
   after focused checks pass. Audit mismatches before changing expectations.
4. Run fixed-world memory/retirement checks and the changing-world Gallery lane.
   Include repeated level/door/effect changes and observer/controller cleanup.

Exit: behavior, persistence and memory evidence is complete. Timing approval is
still separate; passing tests does not waive a slower lane.

### M8 — Final performance decision and coordinated rollout

1. Qualify final stacked and support-to-support flight-route workloads and their
   scaling in section 11.
   Flat performance was already gated at M2–M4; rerun affected flat lanes only
   where later changes warrant it. M8 must not be the first flat timing gate.
2. For a failing lane, stop broad repetition, identify its actual hot work,
   change one cause and rerun that lane before returning to the whole matrix.
3. Complete anti-OOP and anti-slop reviews, clean up temporary conversion paths,
   publish the client handoff and document existing-session/version handling
   according to section 8. Build no maintained prior-version runtime service.

Exit: all acceptance gates pass, or a named remaining regression/approximation
has an explicit human waiver. No blanket waiver is implied by this plan.

## 10. Behavioral acceptance matrix

Use fixtures with visible outcomes, then cover shared behavior families. Avoid
writing one repetitive test per decorative asset.

| Family | Required observable cases |
| --- | --- |
| Identity | Two Tiles, actors, items and effects at one XY remain independent; moving/removing one does not alter the other |
| Geometry | Opaque deck/hole; storey-height walls from existing placement ranges; Z=1 cliff below six-foot eye; doors/glass and native channel states; rotations and wall faces |
| Sight | Ground↔upper floor, same-XY vertical relation, facing open rooms, cliff-edge adjacent lower tile, all 29 landmarks |
| Light | Source above/below deck, moved/extinguished emitter, door/window changes, darkness/obscurement and existing special senses |
| Movement | Existing diagonal behavior, safe/risky routes, ascent/descent, native connector costs/actions, occupied/missing landing, interruption and replanning |
| Flight / jump / fall | Supports-only Choices, direct floor-to-floor hops, ceilings, short-gap jump, take-off interruption, drop/shove/throw to first support below, no-support rejection, flight loss on support leaves location unchanged |
| Threat / opportunity attacks | Balcony reach, no threat through slabs, flight/jump take-off from reach, stair-leg reactions, forced-move exemptions and matching safe-path threat domains |
| Targeting | Same-XY other-floor actor selectable; out-of-range rejected; Preview and execution use identical footprints; no hidden-floor knowledge leak |
| AI | Reaches upper target via stairs even when initially moving farther in XY; uses same Choices/Preview/session path as a player |
| Areas | Same-floor planar kernels unchanged; same-radius cross-floor Fireball through holes/shaft and at balcony, propagation modes, staged breakage, no duplicate target damage; explicitly report own-floor fallback if cross-floor cost fails |
| Conditions | Lower-floor oil/spikes do not affect upper occupant; genuine intersecting volumes do; entry/exit happens once across a connector |
| Direct zone handlers | EventQueue position dispatch matches membership for moving auras, Silence, Spirit Guardians/Spike Growth; no stale listeners after movement/suppression/removal |
| Displacement | Teleport, summon, shove/pull, height-checked jump/fall, Telekinesis cast/repeat allied and hostile landings, return and death/drop select exact supports |
| Audience | Multiple controlled observers; discovery and retirement on one level do not erase/leak another |
| Lifecycle | Reject occupied support-height changes without mutation; admitted unoccupied edits/removal and level/door/effect changes invalidate their existing data; reset releases prepared state |
| Protocol | XYZ coordinates and planar batches survive Python/TS/Godot folds; stale response-local refs still fail correctly |
| Persistence | New log and reconnect/replay agree with live seat state; old records handled by their declared version |
| Content/client | Exact facing-buildings map playable; bridge above/below; camera rotation, floor picking, cutaway, correct height applied once |

Flat-map parity preserves existing horizontal content: the content audit finds
no current sub-storey sight blockers to change. Separate pre-existing elevated
scenes whose old optics ignored height. Record intentional corrected
outcomes for the latter; neither pretend they are regressions nor silently
regenerate all expected transcripts.

## 11. Performance and memory acceptance

The goal remains current 2D performance for current 2D work. No global slowdown
allowance has been granted. Establish measured paired variability at M0; a
repeatable regression outside that variation fails its lane unless waived.

Measure separately:

1. Cold process/import, map construction and initial prepared geometry.
2. Fresh-result sensory/path kernels versus genuine unchanged-result cache hits.
3. Actor movement, door/window/floor edits and light updates, including invalidation.
4. Choices, Preview and AI decision; full session command/turn settlement.
5. Projection/fold, encoding, log handoff/compression and total process CPU.
6. HTTP/transport and Godot fold/render timings, not mixed into a kernel figure.
7. Retained and peak temporary memory, bytes per active support/observer/effect,
   log size and fixed-world growth after warmup.

Workloads:

- Existing flat maps at unchanged node counts and content, including the lanes
  used in the memory/log work and the 400-trap first refresh.
- The frozen exact scene with and without stairs, using identical probe sets.
- Equal-support-count flat versus stacked maps, plus 1/3/6 occupied-level
  variants, so representation overhead is separated from added receivers.
- Real scene light sources/observers and repeated dynamic edits. Do not add
  sparse-distant-floor or >64-level workload machinery without a measured need.
- Movement with equal reachable counts as well as the connected map where stairs
  expose more nodes. Count reached supports and route work next to time.
- A real session on the exact map with AI and logging enabled, plus Gallery and
  the existing fixed-world memory lane.
- The shared exercise's per-actor flight, jump, drop and effect operations;
  budget-bounded support-hop searches only for queried flyers. Grounded lanes
  pay no hop preparation cost. Report each operation as well as rounds.
- Same-floor AoE fresh-result lanes in gate F, then the added cross-floor cost
  on the hole/shaft/balcony Fireball cases. Apply the decided own-floor fallback
  when the extra cost exceeds measured variation; record and tell the human.

Use CPU and wall time together. A cost moved into another Python thread is not
removed work, and logging must not reintroduce the previous GIL contention.
Do not average a badly regressed lane into an aggregate pass. Profile the cause
instead of rerunning hour-long broad matrices while an obvious gap remains.

The all-flat path must avoid useless per-floor allocation/dispatch. Stacked cost
should track evaluated supports, relevant crossings and reachable transitions;
it need not be numerically identical when stairs triple the reachable region.
Reject unbounded source-level × receiver-level × slab storage and accumulation
of old revision/answer caches even if the first static benchmark is fast.

## 12. Reviews, decisions and completion record

Required reviewers are **anti-OOP** and **anti-slop**. The implementation must
also have a plan-adherence tracking subagent, as required by `AGENTS.md`.
They review the actual changes and evidence, not only a checklist.

Anti-OOP review covers one authority for support/position/geometry, plain data,
dependency direction, reuse of planar operations, and absence of per-floor
engine/controller hierarchies or duplicate coordinate/dispatch systems.

Anti-slop review covers exact user scope, the actual playable map, preservation
of production semantics, honest timing/completeness claims, usable client
delivery, and no invented artwork/physics prerequisites.

The initial code audits identified the ownership, cache, AI, packed-mask, range,
orientation, protocol and Godot issues incorporated above. Both required draft
reviews completed on 28 October. Their corrections are incorporated: passive
replay reconstructs seat state rather than uncaptured live Preview responses;
and M4's temporarily unavailable vertical mechanics must be rejected consistently
by ordinary discovery/Preview/commands, not merely mentioned in documentation.
Neither reviewer found a remaining blocking issue in the revised plan. This
review qualifies the plan's coverage, not an unimplemented production system.

The earlier Opus performance/process corrections remain: M1 key measurements;
M2–M4 flat timing gates; threat/OA and zone handlers; shared subjective navigation;
SDK-agent terminal matches; test-conversion policy; no archive upgrader or
maintained parallel runtime; explicit client ownership; full-refresh plus
seat-oracle checks; and durable evidence. M2 brings forward the flat plumbing
needed to run its real timing gate.

The human's later [rule handoff](../XYZ_PLAN_REVIEW_HANDOFF_2026-10-28.md)
**supersedes the mid-air expansion in checkpoint `8ad31b86e3`**. That expansion
was an assistant error. It is removed from this plan, the exercise matrix and
recovery notes; it was never implemented. Fresh anti-OOP and anti-slop review of
this support-only revision completed on 28 October. Both reviewers found no
remaining required correction against the handoff. They checked Tile membership,
transfer interruption and landing order, the fixed sensory/range/area rules,
exercise cases, early gates and SDK/client ownership. This is a fresh plan
review, not a claim of implemented or measured production behavior.

The later lean/climbing/Telekinesis revision also received fresh anti-OOP and
anti-slop reviews on 28 October. Both found no required correction. The source
checks support the current authored-height findings and existing Telekinesis
limits/landing behavior. The revision removes the remaining open climbing row,
extra wall/packing machinery and new AI fallback; no production code changed.

### Decided rules and scope

| Topic | Decided rule |
| --- | --- |
| Sight | Centre only at six feet; shared 2D pass plus precomputed height-limit table, as clarified during M3; no production corner retries |
| Creature samples | Six feet above both supports for every creature; mutual sampling |
| Light samples | Declared emitter height; carried light uses carrier's six feet |
| Distance | Existing support-distance rule: max(floored planar feet, vertical feet rounded up to five); range/reach/threat/sphere membership |
| Areas | Existing planar kernel on own floor; same circle/footprint on eligible reached floors with hole/propagation checks; decided own-floor fallback if extra cost exceeds variation |
| Shape anchoring | Sphere aimed support; cylinder base aimed floor; cube bottom origin floor; cone/line XYZ aim; ground effects own floor; walls/domes declared height from base |
| Flight | Support-to-support transfer implies support-distance cost with no ascent surcharge and bounded supports-only hop search |
| Flight/jump reactions | Consequence of one supported transfer: take-off/landing reactions, leaving-reach OA at take-off, interruption stays at take-off |
| Drop/shove/pull | Supported-transfer rule implies first support below the actual column and no-support rejection without mutation |
| SDK ownership | Backend updates Python and TypeScript SDKs, handwritten helpers and golden vectors; human's client agent owns Godot |
| Climbing | Out of scope for now; future rope/wall-ladder interactions are explicit authored transfers, not automatic climbing routes |
| Occupied support height | Reject without mutation; no moving platforms or resident rekey |
| AI with no known route | Existing behavior: another target or hold |
| Layer representation | Plain Z → existing planar layer; extra slots/caches only after a measured kernel need |
| Telekinesis | Preserve supported destinations and current costs/limits/save/landing semantics while extending them to exact XYZ |

There are no open gameplay-rule choices in this plan. The latest direct human
climbing decision supersedes the older handoff's open-climbing row. The lean
addendum removes unnecessary wall/slot/fallback machinery; it does not reopen
support-only flight or any other settled rule.

The exact map and shared tower/holes exercise remain required. Historical cases
are authorized as failure checklists only, never architecture. Complete native,
SDK and client validation under these rules, retain bounded memory, pass early
flat timing gates and report the predetermined AoE fallback honestly if used.
A tuple alias, green sandbox image or generated types alone do not complete the
migration.

### Implementation record — 28 October

The human authorized proceeding through the complete migration, with minimal
3D regressions and zero existing 2D benchmark regressions. M0/M1 are complete;
M2 has passed its native behavior and flat Gate F checkpoint (details below). Baseline is clean `690559b93a`, CPython 3.13 via the
locked uv environment, source and measurements on the WSL Linux filesystem.
The mandatory plan tracker and both required reviewers are active. No gameplay
rule is reopened and no timing regression is waived.

M0 evidence and reproduction commands are in the
[baseline record](../research/xyz_evidence_2026-10-28/m0/README.md).
All 54 fixed probes have identical answers at four/six feet; ten named cases
pass with floor openings. The current profile audit confirms no one-step
optical blocker. Native/sandbox/codec batch: 121 passes; after the sandbox
default changed to six feet, its historical geometric diagnostics explicitly
retain four feet and the 60-check sandbox/codec batch plus editor build pass.

M1 adds plain world/planar aliases and a tagged planar-mask codec without
changing live schema 24. The [wire contract](../XYZ_WIRE_CONTRACT_2026-10-28.md)
specifies owner batches, row ordering, removals, light/audience examples,
route identity and activation/archive handling. The final admission codec also
rejects repeated/reversed/empty planes. Paired key measurements choose plain XYZ
tuples: the actual fresh planar visibility/support-read operation is unchanged
at about 0.168 ms; isolated dictionary and tuple memory costs are recorded.
That prototype does not qualify M2 or waive its whole-game timing gate.
Anti-OOP review's batch-canonicality correction is incorporated. Anti-slop
review's baseline-only tolerance, character-seat/AI-off control and fixed-seed
hidden-object repetitions are incorporated. Native production migration begins
after this checkpoint.

M2 prerequisite: occupied-height edits now reject before declaration and
revalidate after admission callbacks, without moving an actor. Same-height
no-ops remain allowed. Telekinesis/Misty Step/cloud fixtures now author support
before deployment or movement rather than raising occupied ground. The full
height-edit consumer batch passes (369 checks). Anti-OOP review passed. This
small rule cut does not yet change native coordinate ownership or qualify M2.


M2 working-tree progress (not qualified or committed): exact XYZ Tile/actor
ownership and per-Z planar sensory/navigation arrays are implemented. The native
sensory events, reference fold and player `cell_planes` producer/consumer now
carry exact floors; shared object/contact/connector records remain outside the
plane loops. Public protocol activation is schema 25; generated SDKs remain
pending M4 and this branch is not ready for a client handoff.

The focused native/support/packed-wire/publication batch passes 24 checks. It
includes two supports at the same XY, independent actor contacts/light, recorded
sensory-fold equality, a two-observer startup through capture, projection, JSON
and the client reference fold, and retirement of only the departed floor's
visibility while preserving explored memory. A direct Entity transfer in these
checks proves membership/publication, not movement admission. A real flat
session also reaches a human turn and completes Choices → Preview → Move.
At this earlier checkpoint Gallery's actor-free authored map built; the later
worker and timing results below supersede that checkpoint's status. Native
cross-floor routing/transfers, full stacked sensory settlement,
SDK delivery, the exact playable map and remaining stages are still pending.

The legacy single-support authoring adapter resolves the one actual support in
an authored XY column and rejects ambiguous stacked columns. Native GridMap and
commands have no implicit Z. The plane-batch review caught missing strict/order/
nonempty validation and one old XY event-grant lookup; both were corrected.

M2 subsequent working-tree evidence: Gallery now executes the actual flat
Fireball (15 targets, 416 damage, 571 event versions), Choices/Preview/command,
movement, room doors and AI turn. A dropped Z in connected area propagation was
found and fixed before timing; the earlier fast single-target Fireball is invalid
performance evidence. Ordinary walking routes now retain the selected stair
command/revision/digest and execute its native transfer once. The focused batch
passes 29 checks, including independent movement grants and take-off cancellation,
connector disablement and a newly occupied landing. Flight/jump/fall are still
unfinished; these stair checks do not qualify the full native movement cut.

**Gate F failed** on the first complete paired M2 progress run. Raw evidence:
`.runtime/xyz-migration/flat-gate-m2-progress/result.json` (three interleaved
samples per tree, AI on, source held fixed during the run). Room entry/door rows
regress by 1.598–5.359 ms beyond their own baseline spreads. The original full AI
turn 379.440 → 394.847 ms is **noncomparable**, not a qualified regression: random
UUID tie order changed the selected target, producing a Shield reaction in one
baseline sample and ten extra event versions. Actual objective logs establish
that difference. A dedicated seeded UUID stream now runs before imports in both
sources, separately from gameplay dice; completed actions, targets and reactions
are checked from objective logs after timing.
Other named lanes are within measured baseline variation; this does not waive
the failing lanes. Candidate spread is never used to enlarge the allowance.

Profiles `xyz-m2-room-profile-01.json` and `xyz-m2-room-base-profile-01.json`
(each tree's `.runtime/single-pass/gallery_crowd/`) attribute the room gap to
sensory contacts/cell publication/event construction and seat publication,
not mainly path search. Expansion is paused for this cost iteration. The first
change shares the exact contact row comparison between added/removed evidence,
retains Z in its identity, and validates plane ordering/emptiness in one pass.
The subsequent cost06 run recovers all twelve room operations (candidate medians
0.058–5.904 ms below baseline) and the matching AI turn (376.408 → 374.194 ms).
It has three interleaved samples per source, with no workload mismatches. The
changes remove duplicate contact sorting, planar array copies, repeated packed
composition and intermediate member ranking. Composition now patches final
member snapshots and ranks each changed floor once per settlement; no additional
retained cache is introduced. The focused batch passes 61 checks, with a later
29-check audience batch also covering repeated multi-floor member updates,
hazards, removal of all members and re-entry. Exact authored stair costs, zero-
cost stairs after movement exhaustion and occupied intermediate landings are
covered. All twelve room operations have zero O1 live-seat/reference-fold
differences; this is publication/fold agreement, not an independent sensory solve.

Cost06 controls recover Fireball and Choices miss/hit/command. Preview remains
slower by 0.261 ms against 0.189 ms baseline spread. The movement control includes
a roughly doubled baseline sample, so its inflated spread is not accepted as
qualification. Profiles attribute Preview's extra work to duplicate visible-cell
tuple materialization and nested distance calls. Cost07 removes those costs and
rechecks Preview plus clean movement before further movement implementation.
Raw results and diagnostic source context for the cost-related files are preserved in the
[M2 cost evidence](../research/xyz_evidence_2026-10-28/m2-cost/README.md).
No M2 completion, SDK handoff, zero-flat-regression or stacked-sensory completion
claim is made.


Subsequent native timing and movement checkpoint (still M2, uncommitted): cost07
passes Preview and clean movement controls. Cost08 exposes dense trap/object
regressions. Source profiles attribute refresh/movement to repeated XYZ contact
mask gathers and per-shadowcast-cell floor lookups. Cost09 fuses the gathers,
adds their one-contact path, hoists the optical plane per fresh solve and fills
constant floor heights once. All dense refresh/movement rows recover, as does
whole trap process CPU (2923.531 → 2872.021 ms). Listing/search remain slower.
Cost10 simplifies BODY passage on a genuinely single-level map; object listings
recover, but trap listing/search and plain-object second refresh still fail.
Their raw interleaved results, including failures, are preserved in the same
cost-evidence directory. No timing waiver or M2 exit is claimed.

Native support-to-support flight and Jump now commit one landing, with take-off
revalidation and no air occupancy. The bounded flyer search traces only support
hops that could improve a route within budget. Shove lands on the first actual
support below the destination column; an occupied/missing landing leaves the
target at origin. Existing action-attempt expenditure is separate from rejected
displacement. A post-landing effect or later flight loss does not rewind a
completed transfer. Existing physical owner bands admit BODY, weapon/window and
projectile policies separately; same-floor weapon contact keeps its previous
path. Threat candidates cover disclosed floors within reach.

The transfer corridor is an implementation approximation: project XY once,
interpolate the existing one-step contact band across each crossed cell, and
read existing owner base/top bands. Adjacent terminal slabs are the selected
landing contact; same-XY transfers cannot pass through them. This closes the
named staggered-holes failure (an opening elsewhere on a floor is not passage)
without creating air positions or a new persistent interval/index system.
Source review found no required correction. The 82-check native/publication
batch passes, including real flight take-off OA and Jump allowance/resource/
interruption cases. Jump and cross-height threat command fixtures explicitly
supply already-perceived landing cells; they do not qualify M3 perception.
Those pending checks are resolved by the acceptance checkpoint below.
Wall spell geometry and the later-stage paths remain unqualified; the rekey hooks
alone do not qualify their complete gameplay.


M2 acceptance checkpoint:

- Cost11 removes duplicate target-cost resolution and the default no-block
  spatial-condition check from BODY admission. All trap/plain-object rows pass;
  hidden steady/listing miss by .150/.091 ms beyond their baseline spreads.
- Cost12 retains that source with the native drop/rekey work. A focused five-pair
  hidden-object repeat passes all rows; contact count is 395 in every sample.
  The repeat has larger baseline variation (steady spread 4.385 ms, listing
  4.556 ms), so this is a pass under the declared gate, not evidence that every
  individual operation became faster. Profiles showed no additional refresh work.
- Final affected Gallery run on frozen `m2-cost12`: all 22 comparisons pass,
  no workload mismatches. Room/doors, AI, Choices/Preview/command, movement and
  Fireball run with logging. AI whole turn is 398.457 vs 383.167 ms, within the
  34.472 ms base spread; this small-sample result does not prove identical speed.
- Current focused batch: 95 passes, including first-support voluntary drops,
  lost landing support at take-off, hazard ownership after support rekey,
  disabled-event/external light cleanup, Globe protection and recorded Tile facts.

`native-gate11-*`, `native-gate12-*`, `flat-gate-cost12.json` and
`m2-native-checks.txt` retain the results. No failed historical sample is deleted.
The final correctness-only rekey fixes (Globe registration, disabled-event light,
observation revisions and portal/tripwire endpoint references) do not run in
these flat timing fixtures. Wall spell geometry, complete stacked perception,
all SDK/client delivery and the full default suite remain later-stage work.
Gate F is passed for M2's listed operations; this is not whole-migration approval.

The current-source room oracle also passes: zero live-seat/reference-fold
differences at setup and all twelve operations (`room-oracle12-o1.json`).


M3 algorithm correction during implementation: the human asked, “didn't we say
we were going to use 2d plane + table to read from angles covering?” The agent
had followed the later lean text and integrated floor gaps instead. Source
inspection confirmed the separate playground coefficient-table implementation.
M3 now integrates that intended table approach; existing floor-gap candidate
results remain diagnostic and do not qualify the chosen rule. The 32-check
mutation batch and 92-check native batch pass on that earlier candidate; they
must be rerun for the table rule. Flat room/doors pass, but the first menu and
command controls regress by 16.476/15.347 ms beyond base variation and are being
profiled. No timing waiver or M3 completion is claimed.


M3 checkpoint: native shared-2D/centre-table sight, light and multi-plane sensory
settlement are qualified for the named cases and affected flat gate. See
[the complete evidence and preserved failures](../research/xyz_evidence_2026-10-28/m3-cost/README.md).
The native batch has 97 passes; the strengthened cold-light/fold batch has 38.
Gallery's 12 room/door operations have zero live-seat/fold differences.
The exact scene's prepared geometry is 0.149 ms median, cold preparation+solve
1.577 ms; prepared arrays peak at 448,500 bytes and clear/reset retire them.
These are geometry-only times. With 29 observers, complete domain mutations
are 29–47 ms; cold full refresh is dominated by navigation. M4/M8 still need
full stacked route/scaling and game timings.

The failed first flat measurements and their profiles/repeats are retained.
Equal contact-row tables now skip sorting. Focused repeats recover the two
dense regressions and the Gallery Choices/command failures within measured
baseline variation, with CPU spans labelled. No waiver. The baseline Choices
has two extra jump targets through a movement-blocking statue because its old
check used propagation; M2/M3 use the human-approved BODY transfer rule. This
approved behavior change is explicitly distinguished from identical workload.
M4 begins with the exact playable catalog, SDKs and native/SDK session journeys;
no Godot implementation or whole-game completion is claimed.

### M4 progress — 29 October (history; final qualification below)

The exact native reference and tower/hole exercise are authored in the ordinary
catalog. Protocol 25 and both generated SDKs now carry XYZ and packed planes.
The strict extra-position command and handwritten eligibility keys are updated.
The native preview preserves holes and negative XY bounds. Legacy authored
deployments were converted using their actual built supports, not an assumed
zero height. All 44 authored encounters assemble through the normal assembler.

Two independent installed-Python-SDK players and native AI finished both matches
(`.runtime/xyz-migration/m4-live05`), with both player seats reattaching. The
reference has 85 publications per seat; the exercise 114/127. Fresh objective-log
replay matches every saved player state; TypeScript also decodes all 411 frames.
These are completed combats (`encounter_ended=true`, `terminal=false`), not proof
of the later terminal-stream/archive lifecycle gate. The owned server closes
and finalizes the log after the encounter. No Godot completion is implied.

The exercise records flight into/out of the tower, door close/open, three jumps,
a 20-foot balcony shove/fall, a voluntary drop through the single hole, torch
extinguish/ignite, and normal attacks. Real execution exposed two fixed bugs:
flight discovery priced a multi-cell hop as five feet, and replay rejected an
omitted empty `MovementEvent.connector_legs`.

The AI’s old direct-distance progress cannot navigate A Z2→B Z2 (down, across,
up). Current Choices only cover this turn’s budget, so §6.1(6)’s permitted shared
query extension is necessary. `approach_routes` runs one existing subjective
walking search on stacked maps, with ordinary known-path/free-endpoint admission.
AI scores its offered endpoints along those routes. Flat worlds skip the query;
no AI-private pathfinder or geometric stair-goal fallback was introduced.
Native senses remember observed connector UUID/revisions, shared by ordinary
Move and advice, so seeing endpoints at different times cannot invent a stair
or disclose an unseen rewiring/cost change. Free steps retain forward ordering;
walking advice does not replace flight/jump scoring.

M4 temporarily rejects spells on multiple support heights through shared family
admission; scripted avoidance of unqualified M5 spells does not count as a guard.
M5 will remove this guard as the spell families are qualified. Existing flat
spell lanes still run.

The latest combined native/map/log/AI/catalog/import batch passed 147 checks;
Python SDK 115 and TypeScript SDK 87 passed. Later free-leg/flight and connector
knowledge cases are included in the checkpoint’s final evidence batch. The
M4 flat Gate F is not yet qualified. The first broad runner named
`native-m4-playable01` accidentally still selected `m3-table02`; its 22/23
passing rows are M3-source diagnostic evidence, not an M4 gate. The separate
`m4-trap-listing01` correctly selected frozen `m4-playable01` and confirmed a
repeatable Jump/BODY listing CPU increase (about 1.3 ms cold, 0.3 ms warm).
That shared physical-clearance work is being optimized before a corrected
M4 comparison against original `690559b93a`. No regression is waived and M4
is not yet marked complete.

The first correction (`native-m4-playable02`) also missed the full source path
and was stopped as invalid. The correctly sourced `native-m4-playable03`
against frozen `m4-playable02` passed 22/23 rows: cold listing remained +0.424 ms
against 0.233 ms baseline spread. Jump now batches its native BODY predicate
with query-local flat cell/side reuse, while keeping every candidate's shared
admission and fresh Preview/execution checks. The remaining cold profile led to
skipping condition footprints outside the route query using their existing bounds;
`native-m4-playable04` measures that frozen `m4-playable03`. See the durable
[M4 evidence](../research/xyz_evidence_2026-10-28/m4/README.md), which preserves
the SDK recordings and the distinction between failed and pending gates.

### M4 backend qualification — 29 October

The final affected native/map/AI/log/catalog/architecture batch passes 160 tests.
Both independently controlled SDK matches rerun on final source (`m4-live06`):
85/85 and 114/127 publications, both seats reattached, both combats completed.
Fresh objective replay matches all 411 publications; TypeScript decodes them all.
Python SDK 115 and TypeScript SDK 87 checks pass. Credential-free recordings,
replay receipts, tests and timing evidence are versioned in the M4 evidence folder.

The correctly sourced native gate passes 23/23 comparisons. The broad Gallery
run executes all cases but initially fails Fireball and two room-entry timing
rows. Focused profiles attribute Fireball's excess to queue/thread waiting and
identify avoidable absent-removal-marker lookups in room entry. Intersecting
actual removal markers with current light sources removes that redundant work.
The five-pair targeted follow-up passes 52/52 operation wall/main/process CPU
comparisons against original baseline spread. Fireball totals are 155.710 ms
base / 151.603 ms candidate. Room-entry medians include small increases within
measured baseline spread; no regression is waived. Failed samples and the
successful repeat are both retained. Unchanged AI, Choices and caster-step
lanes pass the broad comparison. Shared 2D traversal plus the centre height-limit
table remains the sensory design; none of these fixes substitutes 3D rays.

Anti-OOP review accepts the local BODY predicate reuse and light-marker cleanup.
Anti-slop review finds no additional correctness blocker. M4 backend is complete;
Godot acceptance, complete spells/effects, terminal archive lifecycle, the full
default suite, memory and final stacked scaling remain M5–M8. The old flat-light
test fixtures still needing explicit-Z setup conversion are recorded, not hidden
as a full-suite pass.

### M5 progress — own-floor area fallback selected

The initial correct-by-construction connected-spread candidate repeatedly queried
existing table-backed propagation from reached cells to seed other floors.
Five paired footprint measurements show ~90.985 ms cold / 89.839 ms repeat on
the native exercise, versus 0.671 / 0.431 ms with its own-floor flood. The
candidate is removed; the already-decided own-floor AoE fallback applies.
The human has been informed. Cross-floor Fireball hole/shaft/balcony damage is
**not delivered**, rather than a passing cross-floor test. Sight/light keep the
shared 2D routes and centre height-limit table; flight, jump and ranged targeting
remain cross-floor. Source, raw samples and limitations are in
[the M5 evidence](../research/xyz_evidence_2026-10-28/m5/README.md).

M5 implementation is in progress: explicit XYZ effect anchors, shape overrides,
teleports and physical wall boundaries are being migrated; the temporary M4
spell guard is removed in this unqualified working tree. Forty-eight focused
area/Preview/staged-breakage checks and seven Telekinesis/teleport checks pass.
Further zone, wall, summon/return/drop, SDK and affected flat timing qualification
remain required before the M5 checkpoint.


M5 later working checkpoint: 334 combined checks now pass, including real
upper-caster Disintegrate, independent upper/lower wall bands, stale public
Telekinesis repeat rejection, stair zone entry/exit, native flee-route costs,
upper summon death/dismissal drops and reserved returns. The source review also
found and corrected remaining XY-only combat distances, two aura position fields,
spell payload coordinates and moving-field translation. Python/TypeScript SDKs
are regenerated and pass 115/87 tests. `m5-candidate01` is frozen for the paired
cost gate; M5 is still **in progress**, not qualified. Full default tests, fresh
recorded games and memory remain outstanding. See the M5 evidence for commands
and limits; historical intermediate fixture failures are retained under `.runtime`.


### M5 backend qualification — 29 October

M5 combat/effects now uses exact XYZ anchors, targets, memberships and physical
wall bands, under the selected own-floor AoE fallback recorded above. Native
casts cover upper Disintegrate, Telekinesis cast/repeat limits and stale landings,
teleports, summons/loot/returns, ordinary remains/revival, connector zone entry,
flee route costs, moving Guardians and suppression cleanup. Sparse upper fields
recompute their shapes on all stacked-world anchor moves; fully suppressed
attached fields keep their lifetime without memberships. A live AI diagonal
balcony shove exposed a cardinal-edge dispatch error, now fixed and covered by
clear/occupied/missing first-landing cases in both directions.

Qualification: 334 combined checks earlier, 134 final affected checks, then 73
checks after the last publication-copy optimization; SDK suites 115 Python /87
TypeScript. Both live two-seat/native-AI encounters complete and reconnect;
replay matches all 331 recorded publications, also decoded by TypeScript.
These are encounter-completion recordings, not M7 terminal-session proof.

Cost: 88/88 Gallery and 23/23 native trap/object comparisons pass. Added moving-
aura lanes initially fail; profiles locate per-cell publication and repeated
floor/merge work, not the sensory height table. Bulk gathers, per-row floor
selection and single-plane evidence reuse close those gaps: five alternating
pairs on final candidate06 pass 56/56 Guardian/Gust metrics. Failed samples are
retained and no regression is waived. See the M5 evidence README for source
provenance, commands and the final live recording's one performance-only delta.

M5 backend is complete. M6 content/authoring and fixture conversion starts next;
M7 whole-suite/persistence/memory and M8 stacked scaling/handoff remain open.
Godot remains with the client owner. Sight/light still use shared 2D traversal
plus the precomputed centre height-limit table, with six-foot samples.
