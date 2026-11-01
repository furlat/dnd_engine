# Prop completion — backend and client handoff, 1 November 2026

The backend adds 23 native content IDs and 19 appearance selectors across new and existing profiles. The existing standing torch also becomes available through `build_authored_item`. The implementation ledger covers 132 object-source lineages: 93 have existing counterparts and 39 receive new content or appearance authoring. These are assessment rows, not 132 missing objects or 39 new gameplay objects.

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
| `fantasy.misc.c13` | `environment.furniture.open_iron_cage` | `default` |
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

## Existing mechanics supplied

- `environment.furniture.roofed_well` uses the current Work Pump action to fill a carried empty waterskin with clean water. The washstand has no water-supply action.
- `environment.wall_candle` uses the current fixed-light ignite/extinguish/destruction lifecycle, with 5-foot bright and 5-foot dim radii and no very-bright radius. `place_wall_candle(wall_uuid, lit=...)` admits an actual supporting wall and receiving floor. The existing action labels still say “Wall Torch”; no new action type was introduced.
- `environment.container.stone_sarcophagus` uses the ordinary container: open, close, actual authored inventory, loot, and spill on destruction.
- `place_wall_prop(item_id, wall_uuid, variant=...)` admits the hanging sign/banner and static compact rack on the actual wall. Parent destruction uses the current attachment cascade. Client source-facing offsets still need normal artwork authoring; PNG dimensions are not native physics.
- The compact tool rack is a static appearance. It cannot be passed to `build_display_prop` because its source has no stock-depletion artwork. Existing full/partly-empty/empty racks continue to work.
- New ordinary props use the existing HP/material/footprint/blocking/destruction and debris composers; shoveability is authored per profile. Dimensions are gameplay choices in five-foot cells, not claims about measured art scale.

## Honest limits

- Boats, lifting frame, gallows, tower, ladder, tents, siege frame and arcane fork are static scenery. This pass adds no vehicle, hauling, execution, climbing, weapon, interior-room or extra playable-deck system. Their normal physical and destruction behavior is available.
- Closed and permanently open iron cage are two fixed physical recipes for the same cage family, because an appearance selector cannot change collision. The open recipe is passable; the closed recipe blocks the cell. No containment, binding or interactive cage-door action is claimed.
- The circular stone arch uses the existing non-targetable passive-architecture path: side piers block, the center is open. It has no damage/destruction action.
- The forge body is static. A lit scene can compose the existing `environment.hearth_fire`; no forge-light assembly or crafting action is delivered here.
- New wreck renderings are not assumed merely because physics supports destruction. If source aftermath/clip artwork is absent, the client must use its established destruction fallback or record an artwork follow-up. Do not relabel intact art as a wreck.

## Corrected source associations

- B22/B23 are the existing coffin in closed/open state, not a second coffin or feed trough.
- B53 uses the existing barricade counterpart, not a new chair/blocker identity.
- Direct inspection of A1 shows bones and C9 shows a stone burial chest. The new native bone pile and sarcophagus preserve the existing ashes/bench objects rather than mutating unrelated content.
- Direct inspection of B30–36 shows a matching family of suspended emblem signs. Earlier semantic labels calling B33/B34 gongs are uncertain; no ringing behavior is inferred. Wood is an authored material choice.
- Spike colours/bloodied states, torch orientations and barrel destruction clips are existing-owner state/mapping work, not extra missing objects.

## Pipeline and validation

Authoritative implementation tracking: `PROP_BACKEND_IMPLEMENTATION_LEDGER_2026-11-01.json`. The hosted catalogue reads it on refresh. Semantic descriptions and produced-art quality checks remain separate data feeds owned by their catalogue agents.

Validation: 240 distinct targeted checks are qualified across the initial batch and corrections. The initial batch had 236 passes/four failures; after fixes, the affected mount/action/publication batch passes all 24 checks. The earlier nine-pass correction run also verifies the final bone material. Fixes supply immutable candle parenting at construction and reject absent mount parents before allocating registered owners; the remaining failure was a test using a method static props do not expose. No failure was waived. Both source reviewers found no remaining runtime issue. The full default suite was not run for this content-only change. Client artwork integration remains outstanding.
