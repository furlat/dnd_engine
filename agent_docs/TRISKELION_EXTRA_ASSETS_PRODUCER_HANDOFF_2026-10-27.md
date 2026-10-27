# Additional Triskelion assets: requests for the producer

27 October 2026. Original request prepared for the human; the human subsequently
supplied the producer response reviewed below. No message has been sent by this agent.
Backend baseline: `2ec064c4cf`, player schema 21. The
[additional-content plan](plans/TRISKELION_EXTRA_ASSETS_BACKEND_PLAN_2026-10-27.md)
is written; its new gameplay is not implemented yet.

Most reviewed assets can proceed through backend authoring without more artwork.
The concrete source gaps below are the exceptions. Preserve completed sources,
physical scale, materials and native registration; use the existing delivery
format and export pipeline. This is not a request to rebuild the 46-entry list.

Source paths below are relative to the
[Triskelion production directory](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production>).
If a requested state has since been delivered, point to that exact packet instead
of producing another version.

## Received response: 27 October

The supplied [producer response](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/additional-assets-ready-2026-10-27/HANDOFF.md>)
and its `PRODUCER_DELIVERY.json`, `SOURCE_ADMISSIONS.json`, selected source records
and independent reviews resolve the immediate endpoint requests as follows.
Paths in this table are relative to that response's directory. This is a source
intake; backend implementation and client adoption have not occurred.

| Request | Received source | Backend consequence and remaining limit |
| --- | --- | --- |
| Canister184 | `props/canister184-empty-remnant/SOURCE_BANK.json`: `empty-closed`, `empty-open`, `broken-empty-remnant`, plus two empty inventory appearances. `structures/reviews/canister184/INDEPENDENT_GATE.json` passes this scope. | Clear the empty/remnant source hold. Same 0.134-cell body diameter and 0.219H closed height; eight glass parts and the original lid rest within one H0 cell. No contents/gem are baked in. P3 still implements portable inventory, depletion and spill; elapsed motion is not supplied. |
| Wardrobe116 | `openings/wardrobe-passage-v1/STATIC_BANK_CANDIDATE.json`: front closed, front open/back closed, front open/back open. `structures/reviews/wardrobe116/INDEPENDENT_GATE.json` passes the source endpoints and finite floor example. | Clear the missing through-passage source hold. The aperture is 0.542 cell wide × 1.132H high; internal floor is H0.12569 and rear sill H0.13128. Back swing is 100°, front leaves ±105°. P5 must still qualify actor fit, sill access, neighboring clearance and the real route. No opening/destruction motion is supplied. |
| Chains248 | `chains/ATTACHMENT_PROPOSAL.json` and `chains/reviews/FINAL_ATTACHMENT_REVIEW.json`: corrected human and ten-link golem references, local ownership/anchors and lifecycle intent. | The requested initial attachment proposal is delivered. Only two straight-mounted clay poses at normalized H1.42 are demonstrated. Production actor fit, action clearance and matching idle derivatives remain unqualified; see the follow-up below. P4 retains condition-owned attachment state. |
| Bridges42/43, additional delivery | `structures/bridge-onecell-v1/FINAL_DELIVERY.json`, with `structures/BRIDGE_ONECELL_ADMISSION.json` and `openings/bridge-onecell-independent-review/INDEPENDENT_FINAL_GATE.json`: 19 actual one-cell render banks, 76 views. | Source cuts preserve original physical owners/supports; they do not create 19 independent gameplay bodies. The backend bank/deck optical-query limitation remains unchanged. |
| Doors93–96, additional delivery | `openings/door-motion-v1/MOTION_BANK_CANDIDATE.json`: 24 samples over the original 800ms clock, 85° inward motion, separate fixed/moving owners. | Record as an exported motion candidate; independent clip review and runtime adoption remain separate. No outward, rebarring or destruction clip is supplied. P1/P5 backend scope is unchanged. |
| Window98, additional prototype | `openings/window-motion-prototype-v1/SOURCE_MASTER.json` and `MOTION_CLOCK.json`. | Three phases and a proposed 800ms clock only. Full motion remains held by source-face validation; static endpoints remain available. Do not treat this as a completed operating bank. |

Several immutable author packets still say review pending or `ready:false`.
The later `SOURCE_ADMISSIONS.json` and exact independent gates establish the
bounded source acceptance; they do not change runtime readiness or certify motion.
Wardrobe traversal needs both front and back open. Front closed/back open is not
one of the three combined reference states; qualify that reachable combination
using the independent components before requesting more artwork or changing rules.

The four companion inventories (`props/manifest.json`, `openings/DELIVERY.json`,
`structures/INVENTORY.json`, `other/DELIVERY.json`) cover **41 distinct entries**
from our 46-row work list. The remaining five are bathtub198 and water310/311/
313/314. Their existing source records remain in the original index; the response
reports water animation handled by client shaders. Their backend appearance,
receiver and terrain work remains in P1/P6. No entry is silently dropped.
The nearby `client-joining-handoff-2026-10-27/HANDOFF.md` and
`joining-completion-2026-10-27/CLIENT_HANDOFF.md` describe a separate client
adoption delivery using existing gameplay owners, not another backend content list.

### Remaining producer follow-up for functional chains

Keep the hardware identical across occupied and unoccupied states. Original idle
uses six links and a 0.05-cell cuff bore; the human reference uses six links and
0.064-cell cuffs, while the golem uses ten links and 0.264-cell cuffs. Supply
matching unoccupied references for whichever of these derived fixtures is selected
for production, preserving its cuffs, link count, scale and mounting. The existing
generic instruction to return either derivative to original idle would change its
hardware. No new animation bank is requested here.

Corner occupancy, other receiver materials and other creature/action fits are not
demonstrated. The measured chain arcs are rest curves, not maximum reach rules.
These limits do not invalidate the initial attachment proposal or require a
universal fitting system before backend work begins.

## Original requests and rationale

The following describes the request answered above; resolved source gaps should
not be requested again.

### 1. Canister184: empty states and break aftermath

Current packet: `props/glass-canister184-static-v1/ART_PACKET_V3_163.json`.
It supplies alcohol, witch hazel and cotton, each open/closed, on the same small
glass body. No empty form is qualified; new destruction is explicitly deferred.

Please supply:

- Empty, intact canister with the lid closed and open, at the same scale and
  registration as the existing six appearances. Include the corresponding
  inventory appearance using the existing item-art delivery convention.
- A settled broken/remnant appearance with the surviving lid and glass clearly
  accounted for. Identify its actual floor receiver extent. A full destruction
  animation is secondary; a truthful endpoint is the immediate content need.
- Clear ownership of vessel, lid and contents so an emptied or broken container
  does not keep drawing the removed contents. Preserve the existing hidden-gem
  treatment: the moonstone must not appear while it remains concealed in cotton.

Backend intent: a portable real container. Lid state and remaining inventory
select the appearance; contents transfer/spill as actual items. No new chemistry
effects are implied. Do not bake spilled loot or a still-hidden gem into the
container remnant. We will determine the exact independently visible loot needs
from the item catalog rather than requesting a new icon collection here.

### 2. Wardrobe116: a real passage through the opened back

Current packet: `props/older-wardrobe-static-v1/STATIC_ART_PACKET.json` and
`static-v1/SOURCE_MANIFEST.json`. Existing secret-open art describes a shallow
hidden compartment and explicitly does not qualify a route. The book's R52
wardrobe hook opens a secret door to R62; the backend plan implements that route.

Please extend or qualify the existing large false-back form with:

- Ordinary front closed, front open/back closed, and front open/back open states.
- An actual continuous opening through the body when the back is open, with
  measured width, height, depth, sill and remaining shelf/frame obstruction.
- The real interior hook and back hinge/pivot, plus the back's open extent and
  required neighboring clearance. Keep the front and back independently owned.
- A finite placement example showing the receiving floors and passage clearance;
  preserve honest scale rather than shrinking the body to imply a route.

Keep the existing shallow-compartment design if it remains useful; identify the
passage-capable derivative separately. Do not add another mermaid/jug actuator:
that belongs to the already implemented cabinet side. Start with qualified
endpoints and clearance; motion/destruction coverage should remain explicitly
listed rather than inferred from the endpoints.

### 3. Chains248: attachment material for functional binding and VFX

Current packet: `props/wall-restraints248-static-v1/ART_PACKET_163.json`.
It supplies two static wall-hardware selections. The human now wants chains that
can actually bind characters and monsters, so this is a deliberate gameplay
extension rather than a correction to that finished static delivery.

Prepare an initial attachment/VFX proposal using the existing hardware:

- Identify the fixed wall attachment and movable chain/cuff parts, their local
  pivots/attachment points, rest pose and useful reach at native scale.
- Show an idle/unoccupied fixture and a readable occupied/bound example, including
  one character and a compatible monster example if existing source bodies permit.
  Record which body shapes/sizes are actually demonstrated.
- Propose how release/escape and fixture break remove or release the visible
  connection. Reuse existing pieces where possible. Start with reference states
  and attachment information before producing a large set of body-specific clips.

The proposed mechanics use **Restrained**: the target cannot voluntarily move but
can still act. An entirely frozen/paralyzed actor pose would not express that
rule. Exact bind/escape numbers do not affect the source-art request.

The backend's bound condition will own the target and fixture reference, and
publish the permitted fixture reference in its condition state. VFX must be
reconstructible from the active state after reconnect or re-entry into view;
it cannot depend only on having watched the initial bind event. Field names and
the new protocol version are not finalized yet.

This request supplies art and attachment intent for a later VFX implementation.
It does not ask the asset producer to implement a client tether solver, condition
system, shared attachment registry or complete animation bank for every creature.

## Conditional requests: avoid work ahead of unresolved integration

| Asset | Source gap | When to proceed |
| --- | --- | --- |
| Hatch115 | `terrain/auction-platform113-115-modular-v2/source-v2/MODULE_SOURCE_MANIFEST.json` explicitly supplies a closed-only leaf (`opening_supported:false`). Functional use needs a real open endpoint, hinge, swing/clearance and visible aperture/underside with the existing frame. | Endpoint/hinge design can be discussed now; extensive motion waits for the backend's H2 support/open-hatch proof. Preserve the existing H0 registration with H2 already in the leaf geometry. New art alone cannot solve the support issue. |
| Dog accessories295 | Current packet has three paired-class selections and a combined one-cell example. Individual removal of all six logical pieces is not established by those images. | Only if we choose independent single-piece pickup: export the existing bowl/chew/brush pieces independently at unchanged scale, with the matching inventory presentation. The passive ensemble and paired units do not require this work. |
| Windows98/101/103 and new glass looks | Reviewed static states do not establish opening clocks or every destruction outcome. Backend101/103 will retain their real muntins/lead until those remaining inserts are destroyed. | Confirm already qualified motion/remnant packets first. Request only the missing outcome once the exact damage owner is settled; do not substitute glass-only breakage for removal of the remaining bars/frame. |

## Finished assets and engine issues that require no producer redo

- **Door91:** the new independent-leaf delivery resolves the old missing-art hold
  within the complementary paired arch. Preserve its left/right ownership,
  four frame modules and measured swing receivers. No replacement export asked.
- **Glass scatter293:** reuse the reviewed floor-only scatter. We will give it a
  ground-condition lifetime. Its asymmetric source anchor and receiver bounds
  remain authoritative; no centered crop, new patch or injury animation is needed.
- **Tables122/160:** preserve the actual two-cell long-table geometry. Correcting
  the backend's one-cell match is our work.
- **Bridges42/43, Door92, high window99 and skylight109:** their current backend
  limitations concern height-sensitive queries, multi-edge ownership, reach or
  actual support admission. Existing source measurements are sufficient to begin
  those proofs. Do not resize or simplify reviewed geometry to conceal the gaps.
- **Floorboard175:** preserve the real negative-depth cavity and board-rest
  receiver. Backend authoring must test the existing negative-base placement path;
  no flattening/replacement source is requested now.
- **River/stairs/trench:** retain the actual dimensions and module ownership.
  Backend traversal/terrain decisions are separate from source review.
- **Waterfall311:** the reviewed H−3→H0 lip/ribbon is approximately 15 feet; the
  book describes a 40-foot drop. The current plan uses the qualified ribbon.
  No stretch, repetition or full-height replacement is requested now.
- **Fountain314:** use the reviewed static foul-water fill. The separate unreviewed
  flow/trickle loop is not a prerequisite for the static content addition.
- Most remaining appearance entries need only existing backend selectors/profiles.
  Source-rest readiness and animation readiness should continue to be reported
  separately.

## Return information

For each completed request, provide the existing-format source/delivery path,
exact available states, component ownership and source-local registration, relevant
receiver/clearance measurements, and the review's remaining limitations. Separate
new geometry from a re-export of existing parts. Use the established camera and
channel package needed by the current client; no new delivery schema is requested.

The backend team will select content identities, implement actions/conditions,
qualify native interactions and publish the client/VFX contract. The producer's
delivery does not need to modify backend or Godot files.
