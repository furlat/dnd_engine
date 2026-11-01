# Factory completion: backend readiness and fixes — 1 November 2026

The human requested checking the consolidated Factory client handoff, then
explicitly directed: “all issues to be fixed after you are done checking”.
Work in the main engine checkout on features/astra-terrain. No artwork imports
or client implementation belong to this backend follow-up. Material transitions
remain deferred by the human.

## Audit boundary and result

Input: NDClientGodot/agent_docs/ASSET_FACTORY_CLIENT_COMPLETION_HANDOFF_2026-11-01.md
and its selected delivery INDEX.json, ground selections, ceramic/context metadata,
and the updated HANDOFF_TO_BACKEND_2026-11-01.md. Current engine: 3fa22d4df6.

1. Tall/stacked cliffs: NOT READY. Arbitrary positive heights and stacked physical
   placements work, but a lower observer does not receive visible cliff pieces.
   A real worker/seat fixture with three outward-facing placements (H8, H4+H4,
   H2+H2+H4), all anchored at H8, receives zero of six objects. The source report's
   larger tower map is supporting context, not a map to adopt.
2. A1/C7/C9 swing labels: ready. DoorSwing.OUTWARD already means the neighboring
   cell in boundary_direction. Corrected source labels replace the client's old
   inversion; no backend convention change.
3. Six Desert remembered rests: ready. The six native IDs, mechanism, is_open,
   swing and destruction/rest state are already published.
4. Gatehouse continuation stock: ready for client composition with existing
   stone walls and doors. Source origins/canvas/pivots are not backend fields.
5. H1/H2 earth bank/cliff corner: existing embankment/cliff owners, materials,
   directions and spans provide the composition inputs. No combined corner
   entity or invisible support should be invented. The cliff publication fix
   below must cover its boundary lifecycle too.
6. Four passive ground layers: the selected backend keys exactly match
   ENTRANCE_LAYERS and with_floor_layer. They change appearance without adding
   support, blocking, hazards or material transitions.
7. Ceramic records: source replacements/conditional reveals/marked entrances
   retain existing content keys. No new backend material or selector needed.
8. Optional bases: existing wall_base and face appearance selectors carry the
   requested choices. Fitted returns and omitted join trim are client composition.

Initial grouped run: 373 existing appearance/door/surface/publication checks pass;
the new real-seat cliff readiness witness fails (0/6 received). Temporary audit
fixture: /tmp/test_factory_backend_readiness.py. This is a focused check, not a
full-suite or Factory art-test claim.

## Fix and acceptance

- Trace the cliff observation failure through native sensory candidates and
  recorded world publication. Repair material observation at its actual vertical
  span, not solely the supporting floor's height. Respect walls, intervening
  slabs, range, darkness and concealment; do not disclose unseen far-side faces.
- Use the existing line/band kernel for any necessary surface queries. Do not
  introduce a second visibility solver, air Tiles, actors in air, global rebuilds
  per observer, or unconditional publication of a whole cliff stack.
- Keep ordinary floor/wall contact paths and their costs intact. Batch the added
  surface queries and scope them to relevant placed boundaries. Preserve native
  ownership, independent stack-piece lifetimes and existing action eligibility.
- The existing sensory facts must carry observation into the cold publisher and
  replay. No live map lookup inside player projection. Check whether existing
  contact/placement facts suffice before adding any wire field.
- Verify exact anchor/base/top publication for all stack pieces, including
  upper pieces whose source anchor is higher than their own top. Publish no
  invented walkable cells or undisclosed roof contents. Record client-side
  source positioning requirements in the backend handoff.
- Batch native sight, actual seat/delta/re-entry/cold replay and legacy
  appearance/door tests. Include all cardinal sides, hidden far sides, middle
  pieces, intervening blockers, darkness and removal. Measure the added boundary
  observation cost and a same-input legacy control; do not rerun until noise
  masks a regression.
- Record results, update the client handoff/catalogue if backend data changes,
  commit owned files. Keep unrelated existing edits untouched.

## Required reviews

The plan-adherence/anti-slop reviewer checks the eight delivery categories,
finite scope, no fake completion or art-to-backend leakage, and useful batch
validation. The anti-OOP reviewer checks data ownership, DAG imports, shared
line math, observation grants and invalidation. Both review the concrete fix
before completion. No unrelated refactor or new terrain system is authorized.

## Result

Implemented native observation at the actual material bands for tall/offset
boundaries, using the shared line store and finite-wall correction. Cliffs and
banks now participate in ordinary object senses while remaining untargetable.
Existing contacts carry the result to the cold seat publisher; no wire fields
or client artwork enter this fix. Anchor-only fallback and face grants no longer
expose a hanging segment from its remote supporting floor.

Surface samples use the observer-facing incident column. Illumination comes
from a real incident receiver floor, following the existing volume-surface
policy; this does not introduce light samples or walkable Tiles in air. Range,
fog, invisibility, concealment and nonvisual contact rules remain enforced.
Surface contact evidence is retried when nearby upper geometry changes, even
when the ordinary floor view stays the same.

Validation:
- Original readiness witness failed 0/6; after the fix all six pieces reach a
  real seat, reconnect and disk-only replay.
- First extended batch: 56 passed, three failures. The downward fixture placed
  the observer directly over its own occluding slab; the intended balcony case
  now has enough horizontal separation. The dynamic ceiling case uses the
  single-tile mutation boundary (bulk rectangle authoring requires settlement).
  The third failure omitted the fixture's mandatory z argument. All corrected.
- Grouped native/shared-line/appearance/publication batch: 307 passed.
- After batching clear material samples: 22 focused cliff, cold-replay and
  incremental/full-rebuild oracle checks passed. Coverage includes cardinal
  faces, stack identity/removal, darkness, vertical range, downward sight,
  intervening walls/slabs, upper-only edits, source fog and blindsight.
- Anti-OOP review caught and corrected empty-array dtype, nonvisual preservation,
  vertical range and remote-anchor face disclosure. Plan adherence review passed.

Timing: devtools/bench_cliff_contacts.py, one 24×16 ground plane, six ordinary
walls or six H8 faces, one observer, fixed 20 recomputes per block. Independent
process medians were base legacy 1.394 ms, candidate legacy 1.523 ms; the final
batched candidate legacy was 1.556 ms. The cliff scene formerly published zero
contacts at 1.197 ms; it publishes all six at 2.578 ms before batching and
1.933 ms after. These are full warm observer settlements, not raw ray timings,
and the broken zero-contact baseline is not equivalent functionality.

A fixed five-block same-process alternating comparison of the two changed
sensory methods (identical ordinary-wall world, grid and caches; baseline from
3fa22d4df6) measured 1.453 ms base versus 1.515 ms candidate. Block ranges overlap
(base 1.367–1.645, candidate 1.395–1.560 ms). This isolates the changed methods
from process drift but is not a whole-game zero-regression certificate. No
broad timing gate is claimed or waived. No repeated samples were selected away.

The relayed roof-helper request has a separate bounded plan:
ROOF_AUTHORING_HELPER_PLAN_2026-11-01.md; its contract is not part of this cliff
repair's schema-29 compatibility claim.
