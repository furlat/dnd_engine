# Prop backend completion — 1 November 2026

The human authorized implementing every prop without a backend counterpart,
plus straightforward affordances using existing mechanics and artwork. They
also asked for the HTML catalogue to track the implementation pipeline.

## Scope and workflow

1. Reconcile the inspected prop source families in
   `agent_docs/asset_semantics/props.json` against real content builders and
   current client declarations. Unresolved image mappings are not proof of a
   missing native object. Preserve separate original/variant/wreck/clip records.
   Record every assessed family in the JSON implementation ledger, including
   existing counterparts and concrete next actions.
2. Implement missing ordinary prop profiles, appearance choices and assemblies
   with the existing content composers. Choose explicit physical profiles,
   footprint/support, mounting, blocking and destruction behavior. Record
   authored gameplay dimensions as such; never claim guessed measurements came
   from the artwork. Reuse existing objects where their physical/interaction
   behavior matches; do not create duplicate owners because a source has another
   filename or palette. No artwork files or producer geometry enter runtime.
3. Add useful simple affordances using existing actions/composers (ordinary
   container access/search/loot, mounted or supported items, light controls,
   existing actuators or destruction). Do not implement all five speculative
   ideas per asset. Inventory-only handling stays inventory-only. New vehicle,
   crane, climbing, crafting, animation or other gameplay systems are outside
   this pass; the prop itself can still receive an honest static counterpart.
4. Push implementation in coherent batches, then validate through real factory,
   placement/action, destruction and observed-state/cold-replay boundaries.
   Verify invalid placement has no partial owner, and that easy affordances
   actually appear and work. Use existing tests, no per-artwork test loop.
5. Keep `PROP_BACKEND_IMPLEMENTATION_LEDGER_2026-11-01.json` current throughout.
   The catalogue's assigned Sol agent owns HTML/JSON integration; the backend
   implementer owns ledger/code. Statuses distinguish assessment, existing
   counterpart, implementation, validation and remaining client art selection.
   Stencils remain separately counted; no expansion into ground-family work.
6. Write exact client mappings/handoff for added IDs, variants and states.
   Separate implemented mechanics from unregistered client art. Commit only
   owned changes and preserve ongoing semantic annotations and unrelated tests.

## Reviews

Anti-slop review checks scope, duplicate objects, unsupported claims and actual
useful behavior. Anti-OOP review checks existing ECS data/composer reuse, import
direction and absence of parallel systems. A plan-adherence sub-agent tracks
progress and flags detours. No new system or animation requirement is hidden in
an ordinary content entry.

## Observable acceptance

Input is a real authored item/assembly creation and normal game actions. Output
is valid placement, advertised existing actions with their expected state/stock
changes, appropriate destruction and the correct observed native identity and
appearance. The ledger links each completed family to those current definitions
and validation, while secondary artwork never becomes an extra object count.

Status: complete for the delivered source census. The initial 132-family subset
was insufficient and prompted the full audit below. Its 46 omitted source
records now have counterparts through 20 native profiles (dcaa81631d), with
catalogue coverage committed in cfeee9c2d9. Client artwork binding and future
source additions remain separate from this completed backend census. Ground
research remains separate.

## Human correction: make the props interactable

After the first batch, the human asked whether ladders and cages were merely
scenery and explicitly said: “don't be lazy but make the world interactable”.
The static-only choice is superseded for content that existing composers can
make useful. Continue implementation, then run one grouped validation batch.

- A placed ladder joins actual lower and upper supports with the existing
  `LADDER` traversal connector. Movement spends the authored cost; occupied
  landings are refused; breaking/removing the ladder removes its route.
- A cage has a real interior floor, barred boundary sides and an ordinary
  open/close door, with optional existing lock mechanics. Its open/closed art
  follows actual state. Actors can enter, be enclosed, escape through an open
  door or leave after destruction. Do not represent creatures as inventory.
- Revisit other new static entries for bounded existing interactions, such as
  lootable cargo and stocked stalls, rather than treating missing new systems
  as a reason to omit ordinary existing actions.
- Keep the same no-new-engine-system/no-new-animation constraint. A recipe may
  compose existing spatial, container, light, lock or control owners. Explicit
  authoring of endpoints/components is ordinary content, not a blocker.
- Anti-slop tracker and anti-OOP reviewer review this follow-up. Update the
  ledger and client handoff to supersede the first batch's static limitations.

Initial batch (`209bae3448`): reconciled 132 source-lineage work units, 93 existing counterparts and 39 with
new content or selectors. Added 23 native IDs, 19 appearance selectors and the
existing standing-torch direct factory route. The ledger preserves static-only
limits and corrected coffin, barricade, bones, sarcophagus and emblem evidence.
The catalogue now reads implementation, semantic and produced-art quality JSON
on load/manual refresh and every 30 seconds while visible. The quality audit is
a separate human-requested visual assessment, not a backend completion gate.

Anti-OOP and anti-slop reviews found no remaining runtime issue after removing
the duplicate barricade, enabling the low tent optical body, using bone material
and correcting passive-arch ledger claims. The first grouped batch had 236 passes
and four failures. Fixes supply candle parenting during immutable construction,
reject absent mount parents before allocating registered owners, and correct a
test that called a usable-item method on static WorldItem. The first correction
run passed nine checks and exposed the missing-parent allocation leak; after its
fix the affected mount/action/publication batch passed all 24 checks. The final
bone profile also passed. All 240 distinct targeted checks are qualified across
these runs; no failure was waived. The full default suite was not run for this
content-only batch. No new protocol, SDK, gameplay class or artwork was added.

## Functional follow-up outcome

The human correction is implemented with existing content composers. Ladder
owners supply bidirectional traversal with actual floor/landing checks and
retirement removes their connector. Iron/wooden cages have occupiable interiors,
ordinary gates and optional locks, three fixed barred sides and an XYZ roof
support. Gate destruction opens an exit while the frame remains. C12/C13 share
the iron cage owner; the redundant permanently-open cage ID is removed. Cargo
boat and five market fixture IDs now provide actual lootable inventory.

Prior-batch accounting: 22 added native prop IDs, two cage boundary component IDs and
19 appearance selectors; 88 existing and 44 tested source-lineage rows. Components
are not additional art families. Wooden cage open/destroyed entrance art remains
unverified and is explicitly a client/artwork gap, not invented source coverage.

The functional grouped run passed 208 checks and failed five. One real content
issue used an overhead center prop as a cage roof, which blocked the floor under
current collision rules. Replacing it with the existing XYZ support slab fixes
the interior without changing the engine. Test corrections check occupied landing
execution, register the veto handler, author the ladder before its actor and use
the actual entity-position API. The affected nine gameplay/publication checks
then passed, including reconnect and disk-only replay. The additional roof rollback
test passes after using the real pre-completion hook (completion facts never invoke
EventHandlers). Anti-OOP and adherence reviews are clear. No full default suite or
new performance claim; no core engine, protocol, SDK or artwork changes.

## Coverage correction requested by the human

The human clarified that the original task was simple: index every prop and
identify each missing backend counterpart. The filtered semantic scope omitted
flora, trees, stone objects and some generated fixtures. The previous 22-ID
addition qualifies that implementation batch only; it does not close the task.

- Sol accounts for every entry in the full environment catalogue/source inventory,
  including items outside the original category filter. Every actual prop receives
  its backend ID/variant/placement recipe or a concrete missing-content result.
  Destruction states, components and non-props are identified explicitly; a
  fixture cannot disappear behind a secondary-art label without its owner/use.
- Root implements missing content with existing composers and useful existing
  actions. Trees/rocks/plants are part of this prop pass. Artwork paths/pixels stay
  in documentation and client authoring, never in runtime definitions.
- Preserve earlier work. Extend the implementation ledger and correct catalogue
  completion counts rather than replacing evidence with a second claimed total.
- The existing anti-slop/adherence and anti-OOP reviewers cover this correction.
  Push a coherent implementation batch, then run the applicable grouped checks.

## Complete-census content batch

The delivered counterpart audit supplies 46 omitted source entries: 13 flora,
9 stone fixtures, 15 trees/hedges, a broken stump, 5 interior fittings and 3
animated props. Collapse palettes/shapes sharing authored coarse physics into
finite variants. Add actual destroyable bodies, water collection for the blue
well, lootable mounted shelves, mounted utensils, and inventory-only small
papers/tableware. The three shadow/destruction sources belong to tree owners.
A windmill or ballista body does not imply a new milling, aiming or ammunition
system. Dimensions/HP are explicitly gameplay authoring, not pixel measurements.
Qualify the batch through native factory, action, mounting and damage plus
publication/replay. Keep client bindings and missing wreck artwork separate.

The census batch is implemented: 46 source entries map to 20 new native profiles.
The turret recipe uses the existing finite trap and rear lever, with three shots
and an action cost; it does not introduce autonomous targeting. The initial
grouped run passed 25 checks and found one misplaced-observer test fixture.
The corrected tests and turret publication/retirement follow-up pass; the final
census/client/replay batch passed 10 checks in 14.27 seconds. Rejected placement
revealed Health assigned after TrapLever construction; supplying Health during
construction fixes the actual modifier ownership leak. ArcaneDevice uses the
same correction. No full-suite or timing-regression claim.
