# Prop completion — backend and client handoff, 1 November 2026

The first batch (`209bae3448`) supplied missing prop content and appearance choices. The functional follow-up makes ladders traversable, cages usable enclosures, and cargo/market stock lootable through existing actions. It replaces the first batch’s static cage recipes. There are now 22 added native prop identities and 19 appearance selectors, plus two cage boundary component IDs. The former `environment.furniture.open_iron_cage` is removed: open and closed are states of the same iron cage. The standing torch also has a direct factory route.

The ledger covers 132 source-lineage assessment rows: 88 existing counterparts and 44 receiving validated content, selectors or interaction upgrades. These rows are not a count of separate objects.

No artwork is imported or modified. No protocol or SDK change: native `item_id`, `visual_variant_id`, integrity, `is_open`, `is_lit`, support parent and ordinary placements already carry the data. Client artwork selection remains a separate task.

## Exact source-to-content authoring

The source names below are documentation references, never runtime paths. Blank variant means the default appearance. Wrecks and animation clips belong to the same native owner; use only inspected, available source states.

| Source family | Native ID | Variant |
| --- | --- | --- |
| `created.weapon.fork` | `environment.furniture.arcane_fork` | `default` |
| `fantasy.misc.a1` | `environment.furniture.bone_pile` | `default` |
| `fantasy.misc.b12` | `environment.furniture.rough_market_stall` | `purple_canopy` |
| `fantasy.misc.b25` | `environment.furniture.low_wooden_platform` | `default` |
| `fantasy.misc.b29` | `environment.furniture.gallows` | `default` |
| `fantasy.misc.b30` | `environment.furniture.hanging_shop_sign` | `default` |
| `fantasy.misc.b31` | `environment.furniture.hanging_shop_sign` | `square_cutout` |
| `fantasy.misc.b32` | `environment.furniture.hanging_shop_sign` | `crossed_emblem` |
| `fantasy.misc.b33` | `environment.furniture.hanging_shop_sign` | `round_emblem` |
| `fantasy.misc.b34` | `environment.furniture.hanging_shop_sign` | `notched_emblem` |
| `fantasy.misc.b35` | `environment.furniture.hanging_shop_sign` | `clustered_emblem` |
| `fantasy.misc.b36` | `environment.furniture.hanging_shop_sign` | `oval_inset` |
| `fantasy.misc.b41` | `environment.furniture.pitched_tent` | `default` |
| `fantasy.misc.b42` | `environment.furniture.roofed_well` | `default` |
| `fantasy.misc.b43` | `environment.furniture.pavilion_tent` | `default` |
| `fantasy.misc.b46` | `environment.furniture.pavilion_tent` | `red` |
| `fantasy.misc.b47` | `environment.furniture.pitched_tent` | `red` |
| `fantasy.misc.b48` | `environment.furniture.lifting_frame` | `default` |
| `fantasy.misc.b49` | `environment.furniture.sailboat` | `default` |
| `fantasy.misc.b50` | `environment.furniture.cargo_boat` | `default` |
| `fantasy.misc.b51` | `environment.furniture.wooden_cage` | `default` |
| `fantasy.misc.b55` | `environment.furniture.lookout_tower` | `default` |
| `fantasy.misc.b56` | `environment.furniture.lookout_tower` | `red_banner` |
| `fantasy.misc.b59` | `environment.furniture.wooden_ladder` | `default` |
| `fantasy.misc.b7` | `environment.furniture.wooden_bench` | `blue_top` |
| `fantasy.misc.c1` | `environment.furniture.stone_forge` | `default` |
| `fantasy.misc.c12` | `environment.furniture.iron_cage` | `default` |
| `fantasy.misc.c13` | `environment.furniture.iron_cage` | `default`; author `is_open=True` |
| `fantasy.misc.c14` | `environment.architecture.circular_stone_arch` | `default` |
| `fantasy.misc.c3` | `environment.furniture.wheeled_siege_frame` | `default` |
| `fantasy.misc.c9` | `environment.container.stone_sarcophagus` | `default` |
| `fantasy.misc.d1` | `environment.furniture.hanging_banner` | `default` |
| `fantasy.misc.d2` | `environment.furniture.hanging_banner` | `long_pointed` |
| `fantasy.misc.d3` | `environment.furniture.hanging_banner` | `short_pointed` |
| `fantasy.misc.d4` | `environment.furniture.hanging_banner` | `tapered` |
| `fantasy.misc.d5` | `environment.furniture.hanging_banner` | `tattered` |
| `generated-tool-rack` | `environment.furniture.wall_rack` | `compact_tools` |
| `generated-wall-candle-holder` | `environment.wall_candle` | `default` |
| `generated-washstand` | `environment.furniture.washstand` | `default` |

Fork finish selectors additionally map `earth` → source state `preview-earth`, `stone` → `preview-stone`, and `wood` → `preview-wood` on artwork record `library:created.weapon.fork`. These are static appearance choices. `fork-cycle` is not an advertised action.

## Functional authoring and client consumption

Use these assembly recipes from `dnd/content/items/interactive_props.py`:

- `place_ladder(lower, upper, authored_id=...)`: two cardinal-adjacent real floor supports, with a 5- or 10-foot rise and a clear shaft. The existing bidirectional `LADDER` connector costs 10 feet of movement per 5-foot rise. Its owner is `environment.furniture.wooden_ladder`, its presentation key is `traversal.wooden_ladder`. The normal action checks the landing; destruction or retirement removes the route. Author the ladder before occupying its endpoints. Creating the bare item alone does not create a route.
- `place_cage(position, material="iron" | "wooden", entrance=..., is_open=False, key=None, lock_dc=15)`: one occupiable floor cell, an ordinary door on the entrance edge and bars on the other three edges. A supplied key installs the existing initially locked lock. Normal open/close, key unlock/lock, pick/force rules and gate destruction apply. Actors remain actors; they are never container contents. Creating only the gate through the direct factory is not a complete cage.
- The cage returns `gate`, `sides` and the roof position. Its three side components use `environment.cage.iron_bars` or `environment.cage.wooden_bars`; these are non-targetable fixed boundaries with sight and hand/light-weapon contact through them. They are not three extra artwork objects. A real XYZ support slab two steps above the interior closes the top and permits a roof landing. An existing roof is preserved. Breaking the gate opens the entrance and leaves sides/roof standing.

For iron cages, C12/C13 select the closed/open entrance of the same owner. Select an open entrance when `is_open` is true **or the gate integrity is destroyed**; destruction does not set `is_open=True`. The wooden cage has functional gate state, but a matching open/destroyed wooden entrance image has not been verified. Record that artwork gap or use the client’s established fallback; do not claim the iron image is a wooden state. Cage artwork/roof placement and component suppression require client composition; the backend does not pack or import sprites.

Cargo boat and the covered/pale/red/rough/green market profiles now return ordinary lidless open storage through `build_authored_item`. Authors put actual items in `chest_inventory`. Existing loot actions remove stock and destruction spills remaining stock. The purple-canopy rough stall keeps its variant. Decorative crates/counter fittings stay in the same artwork; no new depletion animation is assumed.

## Existing mechanics supplied

- `environment.furniture.roofed_well` uses the current Work Pump action to fill a carried empty waterskin with clean water. The washstand has no water-supply action.
- `environment.wall_candle` uses the current fixed-light ignite/extinguish/destruction lifecycle, with 5-foot bright and 5-foot dim radii and no very-bright radius. `place_wall_candle(wall_uuid, lit=...)` admits an actual supporting wall and receiving floor. The existing action labels still say “Wall Torch”; no new action type was introduced.
- `environment.container.stone_sarcophagus` uses the ordinary container: open, close, actual authored inventory, loot, and spill on destruction.
- `place_wall_prop(item_id, wall_uuid, variant=...)` admits the hanging sign/banner and static compact rack on the actual wall. Parent destruction uses the current attachment cascade. Client source-facing offsets still need normal artwork authoring; PNG dimensions are not native physics.
- The compact tool rack is a static appearance. It cannot be passed to `build_display_prop` because its source has no stock-depletion artwork. Existing full/partly-empty/empty racks continue to work.
- New ordinary props use the existing HP/material/footprint/blocking/destruction and debris composers; shoveability is authored per profile. Dimensions are gameplay choices in five-foot cells, not claims about measured art scale.

## Honest limits

- Sailboat, lifting frame, gallows, tower, tents, siege frame and arcane fork remain ordinary physical scenery. The cargo boat has lootable cargo, but neither boat is a vehicle. The separate ladder recipe supplies traversal; the decorative ladder painted into the tower is not an authored connector. No hauling, execution, crafting, new weapon or vehicle system was added.
- The circular stone arch uses the existing non-targetable passive-architecture path: side piers block, the center is open. It has no damage/destruction action.
- The forge body is static. A lit scene can compose the existing `environment.hearth_fire`; no forge-light assembly or crafting action is delivered here.
- New wreck renderings are not assumed merely because physics supports destruction. If source aftermath/clip artwork is absent, the client must use its established destruction fallback or record an artwork follow-up. Do not relabel intact art as a wreck.

## Corrected source associations

- B22/B23 are the existing coffin in closed/open state, not a second coffin or feed trough.
- B53 uses the existing barricade counterpart, not a new chair/blocker identity.
- Direct inspection of A1 shows bones and C9 shows a stone burial chest. The new native bone pile and sarcophagus preserve the existing ashes/bench objects rather than mutating unrelated content.
- Direct inspection of B30–36 shows a matching family of suspended emblem signs. Earlier semantic labels calling some of these gongs were corrected after inspection; no ringing behavior is inferred. Wood is an authored material choice.
- Spike colours/bloodied states, torch orientations and barrel destruction clips are existing-owner state/mapping work, not extra missing objects.

## Pipeline and validation

Authoritative implementation tracking: `PROP_BACKEND_IMPLEMENTATION_LEDGER_2026-11-01.json`. The hosted catalogue reads it on refresh. Semantic descriptions and produced-art quality checks remain separate data feeds owned by their catalogue agents.

Initial batch validation: 240 distinct targeted checks are qualified across the initial batch and corrections. The initial batch had 236 passes/four failures; after fixes, the affected mount/action/publication batch passes all 24 checks. The earlier nine-pass correction run also verifies the final bone material. Fixes supply immutable candle parenting at construction and reject absent mount parents before allocating registered owners; the remaining failure was a test using a method static props do not expose. No failure was waived. Both source reviewers found no remaining runtime issue. The full default suite was not run for this content-only change. Client artwork integration remains outstanding.

Functional follow-up: the grouped batch passed 208 checks and found five failures. The actual content issue was an overhead center prop blocking the cage floor; the roof now uses the existing XYZ support slab. Test corrections use actual connector execution for occupied landings, register the veto handler, and author the ladder before placing its user. The final nine gameplay/publication checks pass, including real door/key actions, traversal cost/removal, cargo loot/spill, reconnect and disk-only cold replay. The additional roof rollback check also passes, exercising a failure after inserting the support and preserving an existing ceiling. Anti-OOP and plan-adherence reviews found no remaining runtime issue. No core engine, protocol, SDK or artwork files changed in this follow-up.
