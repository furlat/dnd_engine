# Triskelion visual follow-up for the asset producer

29 October update: `feature/xyz3d` now supports the bridge banks and playable platform113 undercroft. See the [XYZ content handoff](XYZ_TRISKELION_CONTENT_HANDOFF_2026-10-29.md). It reuses the existing artwork; no additional asset production is requested. Functional physical hatch115 remains unimplemented. The earlier scope below describes the pre-XYZ delivery.

28 October 2026. Prepared for the human to forward. No message has been sent.
This corrects the backend scope and adds one cabinet clarification; it does not
restart the existing artwork queue or require another asset catalogue.

## Current scope

The backend has implemented its bounded work for waterfall311, platform113, web299,
handprints300, Door92, Window99, skylight109 and floorboard175. Exact artwork fit,
a complete waterfall image and optional playable space beneath platforms/above
roofs are not prerequisites for that backend work. The earlier backend handoffs
overstated those dependencies.

Bridges42/43 and the functional through-floor hatch115 are deferred. No new
bridge/hatch artwork is requested by this follow-up. Full above/below play,
vertical occlusion and falling mechanics are separate later work.

**Portable items are inventory-only while carried.** Existing inventory icons
and ground representations are sufficient. No held bodies, grips, hand poses,
character sheets or equipment-rendering work. Adaptive chain VFX also remains
outside this producer request. Water/fountain animation stays shader-owned.

## Cabinet clarification resolved by the producer

Producer response received28 October: the original two middle shelf boards
obstructed the route. The [passage derivative](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/additional-assets-ready-2026-10-27/spatial-followup-2026-10-27/openings/cabinet-passage-v1/SOURCE_BANK.json>)
removes only those two boards throughout every state and retains existing
selectors. Select that bank from the initial closed state, not only after opening
its back. Current backend front_required gating already matches the open-front
AND open/absent-back route. This closes the clarification below; no duplicate
cabinet export or additional backend mechanism is requested. Original source
measurements/independent review are linked in the producer's addendum.

### Original clarification retained for context

The new independent cabinet source supplies fixed body/shelves, front pair,
back and jug, including back-absent views. Its package handoff explicitly says
that shelves remain fixed and that it does not certify a walk-through passage.
The backend cabinet clears its route when the front is open and the back is open/absent. These two facts need reconciliation; lack of certification alone is
not evidence that every existing source pose is obstructed.

Please check the existing source first and identify the actual clear route with
the front open and the false back open or absent. Report which front/back states
clear the route. The backend now gates the route on both open front doors and an open/absent back.
Do not change closed front-door geometry to imitate that backend behavior. If it is already usable, point to those source
states and clearance measurements; no replacement export is needed. If fixed
parts physically obstruct that route, supply a passage-capable derivative using
the cabinet's existing design/scale, with ordinary closed, back-open and
back-absent selections. Preserve independent front/back selection. Do not swap in
the separate wardrobe116 or invent an interior hook mesh merely because the
backend has a logical hook interaction. Keep that logical interaction on the backend/client side; this request does not
require new visible hook geometry.

The committed backend distinguishes `white_mermaid_secret_open` from
`white_mermaid_secret_removed`; it must not draw an intact back for the removed
state. Static reusable parts/endpoints are enough for this clarification; no new
animation bank is requested here. Preserve the original cabinet source alongside
any derivative.

Source: [cabinet group handoff](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/additional-assets-ready-2026-10-27/spatial-followup-2026-10-27/openings/cabinet-independent-parts-v1/HANDOFF.md>).

## Reuse existing assets for the eight backend follow-ups

| Content | Visual direction |
| --- | --- |
| Waterfall311 | Keep the existing lip/ribbon and its source height. Backend placement will separate the lip anchor, ribbon extent and terrain drop. A 40ft gameplay drop does not demand a 40ft raster export. Any continuous full-height water appearance belongs to the client shader work; no new water raster bank is requested. |
| Platform113 | Reuse the sixteen complete deck source bodies, including their existing fascia/posts. Their top height is baked into the source: preserve the documented tile-height-minus-two registration. A separate gameplay blocker for every drawn post or a playable undercroft is not required for adoption. |
| Skylight109 | Reuse the static ring/open center and visual shaft. Keep the actual opening clear. Diagnostic carrier/floor arrangements do not create a requirement for additional gameplay bodies or a whole-building export. Roof/garden traversal and physical sky-light propagation are deferred. |
| Door92 | Keep the existing source dimensions, hinge ownership and closed/open endpoints. Extending ordinary backend operation across the wide opening is our work. No shrinking, conversion into four independent doors or new controls requested. |
| Window99 | Keep the existing high-pane/sill geometry and source contact measurements. Elevated contact authoring is backend work; no ground-height replacement window is requested. |
| Floorboard175 | Reuse the existing closed/open board, actual chest and cavity artwork. Backend cover state will govern discovery and access. No held-board representation, playable cavity or falling animation is needed. |
| Web299 / handprints300 | Continue the receiver-fitting work already in the production addendum and return its selected source routes when ready. Backend passive corner/wall appearances can proceed independently. Do not create another fitting/export job from this note. |

## Already received — do not remake

The latest production-addendum admissions identify these as ready for their
stated source scope, even where older package prose still says candidate:

- Shared retained masonry/oak `common_outer46` for Window97, resin100 and stained104–108.
- Independent white-mermaid cabinet parts and back-absent views. The route-clearance question above is separate from their admitted source quality.
- Cotton, grain alcohol, witch hazel and moonstone standalone ground representations.

The earlier delivery also supplies Window98 inward motion, wardrobe116 independent
parts/motion, Window101/103 cleared-insert outcomes and matching chain idle
references. Their client adoption is separate from source production.

Use [the current admissions](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/additional-assets-ready-2026-10-27/spatial-followup-2026-10-27/production-addendum/SOURCE_ADMISSIONS.json>)
and [production-addendum handoff](</mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/additional-assets-ready-2026-10-27/spatial-followup-2026-10-27/production-addendum/HANDOFF.md>)
for the exact selected banks and remaining qualifications. No client-adoption claim
is implied by this receipt.

## Existing queue — continuation, not new requests

The producer already lists the remaining door colour/operation corrections,
Door91's other native swing, supported-pose destruction and Door93 bar changes,
canister break extensions, corner-web/wall-handprint fits, ordinary wardrobe
break and marked-dresser aftermath. Continue that existing queue without
restarting completed exports. In particular, the latest Door93/94/96 colour
correction supersedes the earlier broad inward-motion readiness claim.

Ordinary wardrobe operation remains conditional on an actual backend action;
this note does not invent one. Do not add six independent dog-accessory pickups.

Please return links to already delivered or newly completed source banks and a
short statement of remaining visual limitations. Backend mechanics and content
IDs remain our responsibility; no backend/client code edits or new delivery
schema are requested from the producer.
