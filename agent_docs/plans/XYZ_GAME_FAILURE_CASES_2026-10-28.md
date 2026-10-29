# XYZ exercise map and failure-case coverage

28 October 2026. Companion to the [whole-game migration plan](XYZ_GAME_MIGRATION_PLAN_2026-10-28.md).
**Planned cases, not implemented or passing tests.** Apply the human's decided
[rule handoff](../XYZ_PLAN_REVIEW_HANDOFF_2026-10-28.md): centre-only six-foot sight,
existing support-distance, cheap flat-area membership with the specified fallback,
and support-to-support flight/jumps only. Every committed actor remains in a
Tile. The later [lean/climbing addendum](../XYZ_PLAN_LEAN_ADDENDUM_2026-10-28.md)
excludes general climbing; no gameplay choice remains open here.

The human authorized taking failure cases from section 19 of the historical
`agent_docs/MULTI_FLOOR_IMPLEMENTATION_PLAN_2026-10-13.md`, but no architecture
from that plan. The human then requested **one shared map with several actors
exercising these behaviors in a few turns**, starting from the current scene,
with holes between floors and a one-tile tower in the courtyard at Z=2.

## 1. One exercise map, preserving the original reference

Keep `connectedBuildings(3)` as the untouched reference. Create its named
**XYZ exercise** encounter variant with the following additions. This is the
main interactive/gameplay test map, not a different map for every behavior.
Both reference and exercise maps remain selectable. No change to the ten-tile
courtyard spacing, buildings, outer rim or existing stairs is needed.

| Addition | Placement and purpose |
| --- | --- |
| One-tile tower | Footprint `(8,2)`, occupying the existing courtyard landmark. Ground room at Z=0; upper room/support at Z=2; opaque roof at Z=4. It uses existing floor/boundary composers. The old courtyard point remains a lower-room landmark. |
| Tower entrances | West-facing openable door on each room. Upper east-facing glass window; north/south walls. Upper west door starts open. Different elevations can look into the upper room through the actual aperture; the roof blocks looking straight down. |
| Jump approach | Small landing pads at `(5,2,2)` and `(6,2,2)`, between A's open edge at `(3,2,2)` and the tower at `(8,2,2)`. Each required gap is ten feet. Use an existing actor/build whose actual standing-jump allowance permits it; no free run-up or waived action costs. |
| One-floor hole | Remove A's support at `(-2,3,4)`; keep `(-2,3,2)` and `(-2,3,0)`. A fall through it must land on Z=2, not pass through to ground. |
| Aligned shaft | Remove `(-1,3,4)` and `(-1,3,2)`; retain `(-1,3,0)`. Compare vision/light/cloud propagation and a longer fall. Native admission found `(0,3,2)` is an existing stair landing, so M4 shifts only this exercise shaft one tile left. |
| Ledge displacement | Upper open edge around `(3,4,4)` drops into courtyard X=4 at Z=0. A separate north-rim point around `(12,-7,2)` drops to basin ground `(12,-6,0)`; keep it away from the stair cut. |
| Door/visibility station | Use a named upper-room façade boundary in B, away from stairs, that can be wall, door or window. Set its actual native orientation during fixture admission. The exercise uses the door; other material substitutions are scripted edits on this same scene. |
| Ground/volume station | Lower and upper room cells at the same XY in B. Put ground hazards below and an aura/cloud above. Include a light source that can be moved/extinguished. |

Tower and pads require native geometry admission. Use existing physical profiles;
do not invent a bearing-graph system or let artwork dimensions define collision.
If a chosen cell conflicts with a native footprint, adjust only the exercise
addition and record the resolved coordinates. Never silently alter the reference.

The added roof and holes are physical geometry, not rendering cutaways. Hiding
walls/upper artwork must not change query results. Preserve the original 29
landmarks and add names for tower lower/upper/roof, pads, holes
and ledge landings; resolve landmarks removed by an intentional hole as probe
locations for geometry diagnostics only, never actor destinations or fictitious
walkable Tiles.

## 2. Actors and short shared sequence

Use existing creature builds and capabilities, assigned to normal seats. Roles
can share an actor when the sequence permits it; actors are not special solver
probes and do not gain extra actions. A useful initial allocation is:

| Role | Work |
| --- | --- |
| Flyer | Starts in A at Z=2; support-to-support hops cross the courtyard into the tower through its open upper door, then leave for the jumper |
| Jumper | Starts near A's upper edge, uses the small pads and jumps into the cleared tower; attempts the original over-wide courtyard jump as a rejected command case |
| Shoving actor + target | Start at A's top open edge; exercise forced departure and a real fall. Reuse one actor for the rim/drop or hole station when legal travel permits |
| Lower observer / light carrier | Occupies tower lower room or a named room point; sees the effects of holes, doors, vertical samples and moved/extinguished light |
| Native AI actor | Starts in B and pursues a disclosed cross-floor target through stairs; the first useful step may increase XY distance |
| Caster / target | Reuse a role for ground hazards, upper auras, Silence, Fireball and supported Telekinesis up/down between storeys; preserve actual spell/action budgets |

Target a roughly **four-to-six-round exercise**, with independent actors working
in parallel. The implementation must first lay out a legal action/resource
schedule; the number of rounds is a usability target, not permission to waive
movement, jump, spell or reaction costs. Avoid several actors trying to end in
the one-tile tower simultaneously. A typical order is:

1. Capture initial views. Flyer transfers from A to an admitted courtyard or B
   support. Jumper reaches the first pad. Native AI begins its stair route. Lower
   observer records light. No intermediate air position is committed.
2. Flyer enters the empty tower; door closes after entry. Jumper advances only
   as its actual action economy permits. Shove sends the ledge target into a fall.
3. Open the tower; flyer leaves, jumper can enter. Exercise the single-floor hole
   versus aligned shaft and independently change the B door/light station.
4. Ground/volume and cross-floor attack checks use remaining actors. One Fireball
   case targets creatures above and below through a hole/shaft or at the balcony.
   Separate repeated casts/reset runs cover the other openings and Telekinesis
   up/down transfers without waiving spell slots or the legal action schedule.
5. Continue legal turns to finish the interaction script or terminal match;
   replay both external seats and compare their observed outcomes.

Not every regression is a legal match action. Cancellation, malformed placement,
support replacement and hidden mutation tests use controlled operations on a
fresh copy of **the same map**. They belong in the same case runner/report, not
extra mandatory rooms or a forced sequence of impossible player actions.
Scaling and historical-format checks remain measurement/transport runs over this
fixture; they cannot be established by a single visible combat playthrough.

## 3. Measurements and report contract

For each case retain: case ID; reference/exercise scene and named edits; seed;
actor capabilities and exact start/end XYZ; real command or mutation; expected
contact/visibility/recipient/cost result; actual result; and the evidence path.
Report **not run**, **passed**, **failed**, or **explicitly adapted/own-floor fallback**.
No green cell overlay substitutes for a native-action or seat-disclosure check.

Relevant observations include movement/action debit, landing and fall damage,
reaction order, exact threat contacts, affected UUIDs, current and remembered
seat facts, emitted updates, both SDK folds and fresh-process replay. Compare
incremental perception/light with explicit full refresh after mutation, and
separately compare live seat facts with the existing Gallery seat oracle.

Time preparation, query/command settlement, publication/logging and client fold
separately; record CPU and wall time, reached/evaluated positions and temporary/
retained memory. Oracle/full-refresh work is unmeasured validation overhead.
Display a per-case row so running all actors does not hide one slow operation
inside a total round time. Static probes can exercise geometry; the native
scenario runner supplies actors, turns, events and assertions after migration.

## 4. Historical case coverage

`E` below means the shared exercise map, reset only where a test needs independent
initial state. `R` means the unmodified reference. Variants are named edits on
these maps. Keep the old IDs for traceability, not the old data structures.

| ID | Where/how to exhibit it | Required measurement or outcome |
| --- | --- | --- |
| MF01 | R/E import: overlapping supports and authored stair faces | Exact supports and existing fractional physical geometry survive; no highest-floor replacement. World grid Z remains integer. |
| MF02 | Insert an intermediate level in E; signed-Z serialization case | Existing XYZ addresses unchanged. Signed round-trip does not require underground gameplay. |
| MF03 | Native assembly admission/edit on E | Valid existing directional joins/contact loops admitted; malformed/unsupported placement rejected without partial mutation. No historical bearing-graph requirement. |
| MF04 | Tower/room slab-depth edit | Thin slab permits lower occupancy; an actually intersecting solid volume is rejected without changing the prior world. |
| MF05 | Tower lower/upper actors, items, ground effects and emitters | Independent Tile membership, light and ownership at one XY, including a flyer after landing. |
| MF06 | Occupied-height edit at a named room cell, cancellation and collision | Occupied height edit is rejected without mutation; no actor rekey or moving platform. Unoccupied admitted edits/cancellations retain exact state and resources. |
| MF07 | Same-XY transfers and suspended actor returning after support replacement | Correct destination and support identity; stale UUID/address never selects a different floor. |
| MF08 | Tall object and attached window beside an upper slab | Coherent physical coexistence and attachment; one object/damage identity. |
| MF09 | Both buildings' stairs, tower/pad edges, blocked landing/door | Correct ascent/descent/cost/axis without automatic wall/cliff climbing links. Add the existing bridge companion for the diagonal above/below corner case if tower geometry cannot expose it. |
| MF10 | Hazard and reaction exposure around an existing stair approach | Existing equal-cost safety/direct-route preference; a proposed shortcut passes actual movement admission. |
| MF11 | Paid connector alternative to a normal stair; interrupt ascent | Debit correct resources; stop at actual committed position/contact, never complete a vetoed transfer. |
| MF12 | Tower roof, one-floor hole, shaft, storey-wall and Z=1 cliff variants | Existing placement ranges block their storey, same-XY floor occlusion works, six-foot eyes see over a five-foot cliff. Use the centre height-limit table reaffirmed by the human during M3. |
| MF13 | Support-to-support flight over courtyard and into tower; boundary/solid insertion edits | A leg can cross open space without intermediate supports; only supported endpoints are committed. Inserted blockers persist through initialization/edit/replay. No old domain-record architecture. |
| MF14 | Open B door or a previously opaque floor cell | Previously blocked observer updates; incremental equals explicit full refresh after each operation. |
| MF15 | Tower/window: observer and emitter at different heights | Observer endpoints are six feet above support; declared emitters retain declared height and carried lights use six feet. Separate sight and illumination; no improper final-FOV reuse. |
| MF16 | Lower observer/light carrier, overlapping and distant emitters | Torch transfer, darkness cap, movement/removal: exact receiver deltas, chronology and bounded candidate work. |
| MF17 | Room/flyer concealment station | Ordinary/special senses, invisibility, stealth, fog and darkness preserve native contact/disclosure distinctions at supported actor locations. |
| MF18 | Tower/upper ledge with reach weapon, flyer and a device | Range plus physical access; include 10 feet across + 10 up, no through-slab threat, stair reactions, flight/jump take-off OA and safe-path domains. |
| MF19 | SDK journey on E | Choices→Preview→Command and direct Command without prior Preview choose exact locations and preserve authority. |
| MF20 | Compound targeting/vertices sharing XY across storeys | Ordered repeats and vertical vertices survive choices, inverse lookup and Python/TS/Godot helpers without deduplication. |
| MF21 | Room holes/tower, all AoE families and existing large creatures | Preview/execution recipients agree under flat per-floor membership and hole checks (or the reported own-floor fallback), with no duplicate UUID damage or bad bounds. Preserve current body/anchor semantics; do not import a new outside-anchor body-intersection system from the old case. |
| MF22 | Cloud through tower aperture, unsupported courtyard air and aligned shaft | Connected propagation can traverse legal air, but not separated/solid regions. Walking supports and movement connectors are not the propagation graph. This is cloud propagation, not an actor air position; apply the area cost/fallback policy. |
| MF23 | Stacked ground-effect station plus supported flyer endpoints | Trap/fire/ice/wet/residue trigger only actual ground contacts; take-off/landing and turn-start effects agree without committing intermediate cells. |
| MF24 | Moving aura/Silence across stair and flight routes | Direct EventQueue handlers and membership agree; verbal eligibility, suppression/removal and crossing work; no leaked handlers. |
| MF25 | Construction/summon/form-change and attached destruction/support-loss edits | Existing physical admission and fallout settle atomically. No actor on retired support; no new general load-bearing-collapse framework. |
| MF26 | Hidden upper mutation/removal while a lower observer remains | No leaked upper coordinates/content or premature memory refresh in actual player bytes; test audience union. |
| MF27 | Patch, replace, rekey a named tile; missing-base delta | Exact addressed state and all intermediate updates; SDK fold vectors agree. |
| MF28 | Replay E after movement, falls, edits and destruction | Fresh process reconstructs recorded seat state without live final-world lookup or command execution. |
| MF29 | Reset/rebuild E, fresh packaged SDK/server | No stale indexes/sources/dependencies; matching new schema accepted and incompatible schema rejected. |
| MF30 | Native AI and two independent SDK-driven player seats on E | Legal stairs, flight and cross-floor combat through a terminal match; retain and replay both saved player views. |
| MF31 | Godot on E | Exact-floor targeting, cutaway, Preview, interrupted movement and playback; presentation hiding changes no rules or knowledge. |
| MF32 | Same local task on R/E while existing other-building/rim actors and effects change, then a relevant nearby-floor change | Report phase/candidate work and retained memory; unrelated work must not multiply each local query. No new sparse-distant-floor or >64-level fixture machinery. |

The adaptations in MF03, MF13, MF21 and MF25 deliberately retain failures the
new design must avoid without adopting the old design's bearing/domain/body
systems. If the human wants those additional mechanics, they require a separate
scope decision, not a hidden checkbox imported from a rejected plan.

## 5. Additional explicit flight/jump/fall cases

| ID | Shared-map action | Required result |
| --- | --- | --- |
| XYZ33 | Flight from A across courtyard into the tower's upper doorway or to B | Choices list supports only. One transfer, support-distance cost, take-off/landing reactions, no air commit. Landing and recorded views agree. |
| XYZ34 | Flight/jump toward tower door, window or roof | Open admitted body passage succeeds; closed door, incompatible aperture and solid ceiling block the hop despite free supported endpoints. |
| XYZ35 | Jump A→pad→tower; include a permitted rise, rise above allowance and original courtyard gap | Check XYZ support-distance (including height) against current jump allowance/budget and validate passage/landing. Over-range or too-high jump rejected; interruption stays at take-off. No new high-jump physics. |
| XYZ36 | Shove/throw off upper edge/rim; drop through each hole | First support below the actual destination column; actual drop with native damage/prevention/prone and reactions. Never skip an obstructed first landing. |
| XYZ38 | Flight/jump take-off from melee reach, stair reaction, forced displacement | Leaving-reach OA at take-off; correct take-off/landing reactions, no through-floor threat or invented forced-move OA; safe paths match the disclosed threat. |
| XYZ40 | Controlled edit removes every lower support in the displacement destination column; also request an unsupported flight destination | Shove/drop with no support below, or a flight hop without a landing support, is rejected without mutation. Missing supports in intermediate crossed columns do not reject an otherwise clear supported-endpoint hop. |
| XYZ41 | Fireball with supported targets above and below through one-floor hole, aligned shaft and balcony edge | Same planar circle on each floor within support-distance reach, cross-floor opening/propagation mask, each UUID hit once; Preview/execution agree. Record same-floor and added cross-floor timings. If extra cost exceeds variation, use own-floor behavior, notify the human and mark cross-floor reach not delivered under that fallback. |
| XYZ42 | Telekinesis cast and paid repeat to tower/upper-room and lower supported destinations | Preserve 60-foot caster limits, 30-foot displacement limit including Z, visibility, clear transfer and support admission. Allied controlled landing differs from hostile saves/impact/drop damage; no duplicated fall/entry resolution. Include blocked/unsupported/too-high destination and stale repeat rejection through Choices/Preview/command. |
| XYZ43 | Ask a normal move route up a bare wall/cliff with no stair or admitted jump/flight | No automatic climbing route. No rope/ladder authoring or animation required; future explicit item/fixture transfer remains outside this delivery. |

XYZ37 (mid-air flight loss) and XYZ39 (airborne receiver) are removed by the
human's support-only rule; their IDs are not reused. Losing flight while standing
on a support leaves its location unchanged. A pre-commit transfer interruption
leaves the actor at take-off, never in air.

No case is claimed passed by this document. M0 reruns probes at six feet, records
changed answers and quickly confirms the current catalog has no sub-storey
sight blocker. The human reaffirmed the shared 2D pass plus precomputed centre
height-limit table during M3; this supersedes the former floor-opening preference.
Sight, sampling, distance, area and supported flight/jump/fall rules are
decided; **general climbing is out of scope, not an open choice**. M2–M4 deliver the shared
supported-endpoint exercise; M5 completes effect families. Early flat timing
gates apply throughout, including same-floor AoE, with final stacked and
flight-route scaling at M8. M0–M2 are complete; M3 qualification is in progress.
