# Whole-game XYZ migration

Date: 28 October 2026. Branch: `feature/xyz3d`.

Status: implementation proposal, grounded in production source at `20631b0472`
and the current uncommitted playground. **The production migration has not
started.** Writing this plan does not select unresolved gameplay rules or
qualify the playground as a production replacement.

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

The first playable map includes direct flight between storeys, stopping in
unsupported air, jumping between valid destinations, voluntary drops and being
pushed/thrown off a height. These are discrete game movements, not continuous
rigid-body physics. An actor's XYZ is its actual location; a Tile's XYZ is a
support surface. The two coincide only when the actor is supported there.

This does not add a live-game save/resume system, continuous physics, new creature
body-volume rules, procedural room generation or a new artwork pipeline.
Existing movement, spell and condition rules remain the starting point. Climbing
is a stated proposal below, not a hidden requirement for a new animation system.

## 2. What the experiments prove—and do not prove

The current connected scene has 1,382 supports, three occupied support heights,
six stair assemblies, ten authored links and 29 named probes. Its original
stair-free counterpart has 1,402 supports and 25 probes.

The most recent comparison uses the same original 25 observer positions,
alternates the two documents, and takes 40 warm samples per observer and case.
The following are **solver kernel medians**, not complete game-turn timings:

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
| World position | Integer `(x,y,z)`; Z is the actor/object anchor's actual height in five-foot steps |
| Tile/support position | Integer `(x,y,z)` at the support top; it need not exist at an airborne actor's position |
| Tile UUID | Existing durable support identity; retain it |
| XY projection | Explicit `(x,y)` for planar kernels and indexes that intentionally combine heights |
| Footprint offset / cardinal direction | XY displacement, unless that specific feature declares a vertical vector |
| AoE aim / destination / contact / route endpoint | Full XYZ position |
| Optical sample | Actual world position plus declared relative sample height; never relative to a fictitious floor below a flyer |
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
points to XYZ. Ground items, ground effects, connector endpoints and support
references identify exact supports. Entity occupancy is indexed sparsely at
actual XYZ whether or not a Tile exists there. Grounded membership additionally
references the exact supporting Tile; an airborne actor has no ground attachment.
Do not create an air Tile or a second flight-specific actor/world manager.

Entity position remains authoritative actor data; spatial indexes and supported
Tile membership are maintained by the same commit. This changes the current
`commit_entity_membership`/`get_entity_position` assumption that every actor must
be found inside a Tile. It is a required M2 change, not a later flight extension.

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

Derive column and boundary interval indexes from placements so a tall wall
anchored downstairs can obstruct upstairs. Do not isolate object bands inside
one floor's Tile and thereby make the same wall disappear on another floor.
Do not copy one object into several authoritative placements to make it visible.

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
their publication together, including contact state and optional support
attachment. Keep rollback on failed commits. No direct position
assignment in connector execution, teleport or forced movement.

Changing a support's Z changes its coordinate key. The existing tile-elevation
event must carry old/new positions, validate the destination, rekey indexes,
update affected membership/references and publish consistently. Preserve current
rejections for anchored objects/connectors unless a complete relocation is
explicitly supported. Occupants must either move with the accepted support edit
or cause a pre-commit rejection; they cannot retain an orphaned old address.

The initial authoring implementation may reject occupied height edits rather
than add moving platforms. Removal likewise uses existing admission/support-loss
behavior; it must not silently choose another support underneath.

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

For cross-floor bit masks, use compact occupied-level slots and an explicit
slot-to-Z mapping. Do not shift bits by raw world Z or impose a hidden 64-floor
ceiling. Additional words handle additional occupied levels. Revisions must
invalidate prepared data when the mapping changes.

Avoid allocating `full_map_width × full_map_height × every_possible_Z`. Start
with existing planar boxes for occupied levels, clipped to query windows. Measure
sparse distant floors before adding a more elaborate layout.

### 4.2 Shared XY routes and height preparation

Reuse production supercover/entry rules and their route tables. For a source,
build the projected XY traversal once; evaluate relevant receiver levels using
arrays over those routes. A one-plane query uses the existing planar kernel
without paying for cross-level preparation it does not need.

For a floor at absolute height H, a source sample at S and target sample at T,
the candidate uses `f=(H-S)/(T-S)` and tests the slab at
`sourceXY + f*(targetXY-sourceXY)` when `0 < f < 1`. Equal-height samples take
the planar path. Keep floor seams closed under the documented sampling rule.

The optional corner mode first tries the centre, then source corners offset by
`(1-f)*cornerOffset`. **One consistent source point must clear every crossed
slab.** Taking the best corner separately at each slab would invent a bent ray.
Range stays tied to the declared origin/target, not whichever corner is closer.

Cache small coefficients/prepared geometry with explicit owners and dependencies;
do not precompute every source × target × height × point combination. The
playground's per-source-level crossing arrays add about 72 KB on its fixed map;
that is not evidence they remain bounded on arbitrary games. Prepare relevant
levels/windows on demand and measure retained and temporary allocations.

### 4.3 Obstruction channels and invalidation

Vision/light, physical propagation and movement remain distinct channels.
Transparent glass can pass sight and block movement and a spell's physical
propagation. Opening or breaking an object changes its existing channel facts.

Before accepting the fast sensory candidate, cover tall walls, an intervening
third-floor wall, low parapets, real window intervals and architecture outside
either endpoint floor. Start with height-bucketed existing edge contributions
and shared array checks. Where a route needs a finite interval test, batch that
test over the shared XY crossings. Do not route all queries through the slow
Python geometric reference.

If the approximation intentionally differs from finite geometry, record the
specific observable behavior and seek a gameplay decision. Missing an entire
intermediate building is not an acceptable undocumented approximation.

Extend current cache read dependencies with the levels/slabs/intervals actually
read. A floor hole on an intermediate level can change a result whose endpoints
are on other levels. Initially, conservative invalidation of cross-floor entries
over the affected XY window is acceptable; ordinary plane-local results should
retain local invalidation. Benchmark door/floor edits, not just static queries.

Retain existing observer/owner cleanup. Reset, retirement, removed levels and
ended effects must release their prepared arrays and remembered descriptors.

Airborne actors and emitters are receiver/source candidates at their actual XYZ,
even when no Tile exists there and their Z is absent from the support-level
table. Evaluate those sparse point rows through the same prepared geometry.
Perception/targeting/illumination must not require a visible floor under an actor.
Ground-cell masks remain support facts; do not fabricate cells to publish a
flying contact or to make an aura affect it.

## 5. Gameplay rules to preserve or decide explicitly

The coordinate migration is settled in direction. The following production
policies are **recommendations for this plan**, not claims that the human already
approved every rule. Resolve them at M0, before M2 fixes their representation,
with named examples; do not block the
writing of this plan on them.

### 5.1 Sight and light

- Recommended candidate: height-bounded shared-2D sight, with centre + four
  source corners for the cliff-lip floor test. Keep centre-only available in
  the comparison harness until its cost/behavior is accepted. This does not
  introduce wall-corner peeking.
- Recommended light emission: centre/declared emitter sample and the same
  channel-aware slab/edge visibility machinery, without granting a torch the
  observer's ability to lean toward a tile corner.
- Retain production bright/dim ranges, source suppression, darkness,
  concealment, darkvision and special senses. A green geometric probe is not
  equivalent to perceiving a target.
- Use existing declared source heights where available. Where none exists,
  make the initial sample-height rule explicit (the playground uses four feet
  above support). Do not derive an exact body/eye height from creature size
  without an authored rule. Different-height samples belong in preparation keys.
- Audit each special sense's existing optical/propagation behavior. In
  particular, ground-connected sensing must not cross an isolated upper floor
  merely because XY matches. Do not add a new acoustic simulation.

### 5.2 Distance and range

Current rules differ: ordinary geometry uses **floored Euclidean XY distance**;
`support_distance_feet` uses `max(planar distance, rounded vertical difference)`;
ordinary movement admits diagonals with its own cost rules. The sandbox's
Euclidean XYZ distance is another rule.

Recommended compatibility default: preserve existing flat results and extend
ordinary support-based range with the existing support-distance rule. Keep
movement cost governed by its own transitions. Compare this explicitly with
Euclidean XYZ on vertical shots before selecting the cross-floor rule. Do not
replace every distance calculation with one new norm.
For an airborne actor use the actual endpoint Z in the selected formula, never
a supporting-floor lookup. Reusing the arithmetic of `support_distance_feet`
does not preserve that helper's old requirement that every position has a Tile.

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

- **Flight:** a flyer can cross from one upper room through the open courtyard
  to another storey without stairs, ascend/descend, and end a turn in open air.
  Flight navigation generates only the air neighbors needed by that query,
  bounded by movement budget and explicit encounter/search limits. Grounded
  queries pay no air-node preparation cost. No persistent lattice of air Tiles
  and no separate flight pathfinder. Resolve vertical/diagonal step cost and
  clearance at M0; use the same movement/discovery/command owner for everyone.
- **Obstacles:** flying and jumping cross actual slabs, window openings and
  finite walls. An open façade admits a transfer; an opaque ceiling cannot be
  bypassed because the endpoints are free. A window passing light does not
  automatically admit a body. Size clearance retains the current physical
  access rules rather than introducing new body-volume physics.
- **Jump:** validate existing jump ability, expenditure and landing rules, then
  carry an explicit airborne trajectory between destinations. Intermediate air
  need not have support. Reactions/interruption settle from the actual current
  position, not from a fictitious tile below it. A successful jump is not a
  persistent flight ability. The ten-tile courtyard is not automatically within
  an ordinary creature's jump range; use a named short-gap variant for positive
  cases and the unmodified gap for a rejected over-range case.
- **Voluntary drop / shove / throw:** crossing a ledge can leave support. Admit
  the displacement through air, then resolve downward collision to the **first
  physical contact/landing below**. Do not skip an obstructed/occupied upper
  landing and pass through it to a convenient deeper Tile. Use actual drop
  height with the existing fall damage, prone, prevention and reaction rules.
  Retain forced-movement opportunity-attack exemptions; do not treat a shove
  as an ordinary paid step. Exercise existing displacement actions; this does
  not require a new Throw command or artwork animation.
- **Flight loss:** losing Fly/hover eligibility, a movement interruption and an
  incapacitation settle through their actual existing condition rules. Where
  those rules require a fall, resolve it from the current airborne XYZ. Do not
  silently snap the actor to the last supported origin.
- **No lower landing:** the authored playable scene has basin ground beneath
  these cases. A separate boundary fixture must define the accepted outcome
  when no support/contact exists below: explicit encounter-boundary handling
  or unresolved fall state until that handling, never invented ground or an
  unbounded search. Settle that policy at M0 before admitting such moves.
- **Climb proposal:** include ledge ascent where current capability and physical
  access allow it, through the same movement owner and existing climb costs or
  checks. Whether new unaided ledge-climb admission belongs in M4 is a human
  choice; flight, jump and fall coverage must not wait for it.

Teleport, banishment/return, remains and summoning still validate their own
destination/contact rules. Existing AIR/UNDERGROUND remain contact categories,
not substitutes for actual altitude or permission to cross solid geometry.

#### Melee threat and opportunity attacks

Migrate `Senses.get_threathened_positions` and its uses in `entity.py` (safe paths,
reaction exposure and close pressure). Its current flat square/visibility/range
filter is insufficient. Evaluate actual candidate XYZ positions, including air,
using the selected range metric plus physical weapon access; a walking detour
does not establish melee reach through a floor.

Require cases for reach from a balcony into the courtyard, no threat through a
solid slab, vertical flight leaving reach, stair-leg interruption, and safe paths
using the same disclosed threat domain. Keep the existing voluntary/forced
provocation policies. Extend candidate filtering, not a full air-volume scan.

### 5.4 Areas, ground effects and cover

Move `objective_footprint`, Preview and execution together so they use the same
XYZ footprint. Preserve the three existing propagation modes: line of effect,
connected propagation and ignore barriers. Height membership and obstruction
are separate filters.

Recommended shape policy for review:

| Shape/effect | XYZ extension |
| --- | --- |
| Sphere | Slice its declared envelope at receiving heights; a horizontal slice at the origin retains today's circle |
| Cylinder | Existing XY circle plus its declared vertical extent from the selected base |
| Cube | Declared extent on three axes; preserve current XY orientation and make vertical anchoring explicit |
| Cone / line | Aim includes Z; evaluate candidate receiver points against the directed shape in batches; same-height case preserves today's envelope |
| Ground residue / spikes / oil / ice | Membership on exact support cells; no automatic application to every floor in a column |
| Ground-connected spread | Existing ground-neighbor policy with exact support identities; stairs do not automatically make every material flow vertically |
| Volumes / walls / domes | Existing declared geometry with absolute vertical extent, not an infinite XY extrusion |

Before enabling each shape, settle its vertical origin/sample convention with a
small visible example. The engine currently projects several genuinely 3D
shapes into 2D, so mechanical tuple changes cannot determine these rules.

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
| Physical geometry | `types/world_placement.py`, `core/world_edges.py`, `core/presentation_geometry.py` | Exact supports plus shared physical intervals, orientation and support admission |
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
   access rather than confusing it with path distance. For an unknown or
   unreachable target use a defined fallback without revealing hidden stairs.
7. Godot interaction currently rejects a target sharing the actor's XY and
   performs local XY range/alignment filters. Upstairs targets must reach native
   choice/Preview validation instead of being rejected locally.
8. Rendering already adds elevation fields. Converting position to XYZ must not
   add support elevation twice. Creature contact category is not another Z.
9. Current retired-event memory fixes must survive. Do not retain a whole
   history or every prior prepared level arrangement to simplify the migration.
10. Melee threat/OA and safe-path exposure consume the same exact XYZ candidates
    and physical-access rules, including airborne targets and stair legs.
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
including affected Choices/AI/publication/logging phases. Use same-source
fixtures and M0's measured variation; a repeatable slower lane blocks that stage
unless explicitly waived. A number merely written in a report is not a pass.
Stop expansion and profile the failing lane instead of deferring it to M8.

### M0 — Freeze behavior, scene and baseline

1. Preserve current sandbox and this plan in reviewable checkpoints when
   implementation is authorized. Freeze the exact scene's plain-data export.
2. Record existing flat and elevated-map behavior, current protocol identities,
   named gameplay fixtures and the relevant timing lanes on the same machine.
3. Resolve the production sensory default, sample height, cross-floor range and
   shape anchoring proposals in section 5 with small visual examples, including
   different-height creatures at a parapet. Resolve flight cost/clearance and
   no-landing boundary policy too, before M2. Maintain a short decision table;
   these are real gameplay choices, not invented blockers.
4. Record the source/environment location. Separate WSL `/mnt/c` I/O from engine
   CPU, setup from queries, and answer-cache hits from fresh results.

Exit: reproducible baseline, frozen scene, explicit first production rules. No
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
2. Admit stacked supports, exact occupancy and shared physical interval lookup.
   Include sparse unsupported airborne occupancy; support attachment is optional
   for a flyer, mandatory for grounded contact. No air Tiles.
3. Adapt navigation while retaining the flat fast path and native transition
   rules. Execute connected routes through existing commands, not direct jumps.
4. Cover failed commits, simultaneous same-XY actors, doors at landings, blocked
   destinations, removed supports, connector costs and entry/exit reactions.
5. Extend flight/jump/forced displacement and falling through the same movement
   owner. Qualify ceiling obstruction, stopping midair, interruption/loss of
   flight, first-contact landing and threat/OA candidates in native cases.

Exit: native domain commands can move through a small stacked scene and preserve
flat paths, costs and reaction order. **Gate F passes.** This is not yet the
complete game delivery.

### M3 — Integrate layered sight, light and seat state

1. Convert planar world/observer array ownership and packed fact production.
2. Integrate the chosen shared-XY height policy into existing sensory settlement,
   preserving special senses, illumination, concealment and contact resolution.
3. Handle intermediate/tall physical blockers and real window/channel behavior.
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
6. Include direct upper-floor flight across the courtyard, an end turn in air,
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
   delivered in M4. Preserve normal condition, action economy and ownership rules.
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

1. Qualify final stacked/airborne workloads and their scaling in section 11.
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
| Geometry | Opaque deck versus hole; tall/intermediate wall; low wall; open/closed door; glass; all rotations; different wall faces |
| Sight | Ground↔upper floor, same-XY vertical relation, facing open rooms, cliff-edge adjacent lower tile, all 29 landmarks |
| Light | Source above/below deck, moved/extinguished emitter, door/window changes, darkness/obscurement and existing special senses |
| Movement | Existing diagonal behavior, safe/risky routes, ascent/descent, native connector costs/actions, occupied/missing landing, interruption and replanning |
| Flight / jump / fall | Unsupported airborne endpoints, direct floor-to-floor flight, ceilings, short-gap jump and interruption, voluntary drop, throw/shove off height, first-contact landing, flight loss and no-ground boundary |
| Threat / opportunity attacks | Balcony reach, no threat through slabs, vertical voluntary exit, stair-leg reactions, forced-move exemptions and matching safe-path threat domains |
| Targeting | Same-XY other-floor actor selectable; out-of-range rejected; Preview and execution use identical footprints; no hidden-floor knowledge leak |
| AI | Reaches upper target via stairs even when initially moving farther in XY; uses same Choices/Preview/session path as a player |
| Areas | All existing shape families, cross-floor boundaries, propagation modes, partial barrier destruction, no duplicate target damage |
| Conditions | Lower-floor oil/spikes do not affect upper occupant; genuine intersecting volumes do; entry/exit happens once across a connector |
| Direct zone handlers | EventQueue position dispatch matches membership for moving auras, Silence, Spirit Guardians/Spike Growth; no stale listeners after movement/suppression/removal |
| Displacement | Teleport, summon, shove/pull, jump/fall, banishment return and death/drop select exact supports |
| Audience | Multiple controlled observers; discovery and retirement on one level do not erase/leak another |
| Lifecycle | Raise/remove support under accepted policy; add/remove level; door/effect edits invalidate relevant cached results; reset releases prepared state |
| Protocol | XYZ coordinates and planar batches survive Python/TS/Godot folds; stale response-local refs still fail correctly |
| Persistence | New log and reconnect/replay agree with live seat state; old records handled by their declared version |
| Content/client | Exact facing-buildings map playable; bridge above/below; camera rotation, floor picking, cutaway, correct height applied once |

Flat-map parity distinguishes unchanged horizontal scenes from pre-existing
elevated scenes whose old optics ignored height. Record intentional corrected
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
- Sparse distant floors and noncontiguous Z values; many occupied levels beyond
  one packed word; many light sources and observers; repeated dynamic edits.
- Movement with equal reachable counts as well as the connected map where stairs
  expose more nodes. Count reached supports and route work next to time.
- A real session on the exact map with AI and logging enabled, plus Gallery and
  the existing fixed-world memory lane.
- The shared exercise's per-actor flight, jump, fall and effect operations; sparse
  airborne receivers and bounded air-route searches. Grounded lanes must not pay
  for air preparation they never request. Report each operation as well as rounds.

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

The subsequent Opus review prompted this revision: early M1 key measurements;
M2–M4 flat timing gates; threat/OA and direct zone-handler ownership; shared
subjective navigation rather than an AI-only solver; SDK-agent terminal matches;
test-conversion policy; removal of archive-upgrader/parallel-runtime scope;
explicit backend/client ownership; full-refresh plus seat-oracle checks; and a
durable evidence checkpoint. Direct flight, jumping and falls now belong in the
first playable delivery. The human authorized the historical failure checklist
and then requested the shared tower/holes/multi-actor exercise map. Revised
draft review completed after those changes. Anti-slop found no remaining
blocking issue. Anti-OOP requested two clarifications, now incorporated: M2 must
bring forward the flat producer/consumer plumbing required to run its actual
timing gate, and airborne ranges use actual endpoint Z without a support lookup.

### Decisions still needed before their implementation stage

| Decision | Recommendation | Needed by |
| --- | --- | --- |
| Production sensory sampling | Shared 2D height bounds; corner floor retries for sight, centre for emitters; qualify real wall bands | M0, before M2 |
| Sample height without authored height | Compare explicit four-foot prototype with declared creature/emitter heights at a parapet; do not silently make a small creature and giant identical or infer an exact height from size alone | M0, before M2 |
| Cross-floor range | Existing support-distance extension for compatibility; compare Euclidean XYZ visibly before choosing | M0, before M2 |
| Vertical AoE origin/anchoring | Shape-specific slices in section 5.4; Preview and execution share one rule | M0, before M2 |
| Flight step costs and clearance | Discrete XYZ moves through current movement owner; select vertical/diagonal costs and finite query limits explicitly | M0, before M2 |
| Fall with no contact below | Explicit encounter-boundary handling; no phantom Tile or unbounded search | M0, before M2 |
| New unaided ledge-climb admission | Include existing valid climb capabilities/costs; adding new admission is optional and must not delay flight/jump/fall | M0, before M2 |

These recommendations are written down so the implementation cannot quietly
make them by accident. They are not requests to interrupt this planning task.
The exact facing-buildings map, true stacked supports, retention policy and
avoidance of the historical XYZ architecture are already requested decisions.
The failure checklist is now authorized as cases only; flight/jump/fall coverage
and the shared exercise variant are included in the requested planning scope.

Completion means: the exact scene is playable through the normal game; existing
content and rules work with XYZ; backend, SDKs and Godot agree; logs/reconnect/
replay remain usable; flat performance and bounded memory pass; and any remaining
approximation or regression is explicitly accepted. A new tuple alias, a green
sandbox image, or successful type generation alone does not complete migration.
