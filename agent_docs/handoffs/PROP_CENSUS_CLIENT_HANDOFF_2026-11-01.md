# Full-census prop mappings — 1 November 2026

46 source entries map to 20 new native families. Exact selectors:

| Source | Native ID | Variant |
| --- | --- | --- |
| `fantasy.flora.a1` | `environment.vegetation.groundcover` | `patch_1` |
| `fantasy.flora.a2` | `environment.vegetation.groundcover` | `patch_2` |
| `fantasy.flora.a3` | `environment.vegetation.groundcover` | `patch_3` |
| `fantasy.flora.a4` | `environment.vegetation.groundcover` | `patch_4` |
| `fantasy.flora.a5` | `environment.vegetation.groundcover` | `patch_5` |
| `fantasy.flora.a6` | `environment.vegetation.groundcover` | `patch_6` |
| `fantasy.flora.a7` | `environment.vegetation.groundcover` | `patch_7` |
| `fantasy.flora.b1` | `environment.vegetation.grassy_shrub` | `clump_1` |
| `fantasy.flora.b2` | `environment.vegetation.grassy_shrub` | `clump_2` |
| `fantasy.flora.b3` | `environment.vegetation.grassy_shrub` | `clump_3` |
| `fantasy.flora.b4` | `environment.vegetation.grassy_shrub` | `clump_4` |
| `fantasy.flora.b5` | `environment.vegetation.grassy_shrub` | `clump_5` |
| `fantasy.flora.b6` | `environment.vegetation.grassy_shrub` | `clump_6` |
| `fantasy.tree.a1` | `environment.vegetation.broadleaf_tree` | `round_crown` |
| `fantasy.tree.a2` | `environment.vegetation.broadleaf_tree` | `tall_crown` |
| `fantasy.tree.a3` | `environment.vegetation.broadleaf_tree` | `spreading_crown` |
| `fantasy.tree.c1` | `environment.vegetation.broadleaf_tree` | `autumn` |
| `fantasy.tree.d1` | `environment.vegetation.conifer` | `slender` |
| `fantasy.tree.d2` | `environment.vegetation.conifer` | `broad_boughs` |
| `fantasy.tree.d3` | `environment.vegetation.conifer` | `wide` |
| `fantasy.tree.e1` | `environment.vegetation.bare_tree` | `forked` |
| `fantasy.tree.e3` | `environment.vegetation.bare_tree` | `branching` |
| `fantasy.tree.a4` | `environment.vegetation.tree_stump` | `cut` |
| `fantasy.treetrunkbroken` | `environment.vegetation.tree_stump` | `leafy_broken` |
| `fantasy.tree.b1` | `environment.vegetation.clipped_shrub` | default |
| `fantasy.tree.b2` | `environment.vegetation.low_hedge` | `straight` |
| `fantasy.tree.b3` | `environment.vegetation.low_hedge` | `corner` |
| `fantasy.tree.b4` | `environment.vegetation.tall_hedge` | `straight` |
| `fantasy.tree.b5` | `environment.vegetation.tall_hedge` | `corner` |
| `fantasy.stone.a9` | `environment.furniture.low_stone_remnant` | `irregular` |
| `fantasy.stone.a10` | `environment.furniture.low_stone_remnant` | `triangular` |
| `fantasy.stone.a11` | `environment.furniture.low_stone_remnant` | `timber_braced` |
| `fantasy.stone.a16` | `environment.furniture.crystal_outcrop` | `blue` |
| `fantasy.stone.a21` | `environment.furniture.crystal_outcrop` | `red` |
| `fantasy.stone.a22` | `environment.furniture.crystal_outcrop` | `purple` |
| `fantasy.stone.a6` | `environment.furniture.open_stone_well` | default |
| `fantasy.stone.a7` | `environment.furniture.stone_basin` | `empty` |
| `fantasy.stone.a8` | `environment.furniture.stone_basin` | `red_liquid` |
| `generated-hanging-utensils` | `environment.furniture.hanging_utensils` | default |
| `generated-papers-and-ink` | `environment.furniture.papers_and_ink` | default |
| `generated-tableware` | `environment.furniture.tableware` | default |
| `generated-wall-shelves` | `environment.furniture.wall_shelves` | default |
| `generated-wash-basin` | `environment.furniture.wash_basin` | default |
| `vendor-package.animations-animated-tiles-windmill1` | `environment.furniture.windmill` | `design_1` |
| `vendor-package.animations-animated-tiles-windmill2` | `environment.furniture.windmill` | `design_2` |
| `vendor-package.animations-props-turret1` | `environment.furniture.crossbow_turret` | default |

Use `build_authored_item(id, source_uuid, variant=ItemVisualVariantParameters(visual_variant_id=selector))` for selected appearances. Mount utensils and shelves with `place_wall_prop(id, wall_uuid)`. Shelves use ordinary lidless inventory/loot and spill their actual stock on destruction. The blue open well uses the existing Work Pump water-draw action; the red basin supplies no drinkable resource. Papers, tableware and the portable wash basin can be picked up as ordinary inventory. No held-object system was added.

Bodies, HP, blocking and debris are authored gameplay profiles, not recovered pixel geometry. Tall trees use one occupied trunk/crown cell through three height bands; short greenery remains passable. Hedge corners are appearance variants over the same one-cell garden body, not inferred cardinal edge walls. Client rendering must respect these declared footprints.

The windmill has a targetable, destructible stationary body and no milling simulation. The turret has an optional functional recipe: `place_crossbow_turret(position, direction=EAST, shots=3)` adds the existing finite dart mechanism and a rear lever. Its Fire Crossbow Turret action costs one action and one charge, fires along 30 feet, stops at the first creature or barrier, and applies the existing DC12 Dexterity avoidance against 1d8 piercing. Destroying the body removes the mechanism and disables the control. There is no autonomous targeting, rotation or reload system. Bind the existing mechanism firing events and lever state; no new animation was created. Tabletop attachment is not implemented: loose small props can be placed on a floor or held in inventory. Wall mounts have an actual parent; generic static art is not a proof of a mount.

Tree shadows/destruction clips belong to the matching tree owner, not additional native objects. A remnant exists natively even where the original source has no wreck sprite; the client must choose an appropriate supplied remnant or request artwork. No new animations or artwork were created.

Validation and commit status are recorded in the implementation ledger.

The blue stone source is authored as a clean-water well/basin. Drinkability is a deliberate gameplay choice, not a fact inferred from its blue pixels. The red source supplies no inferred blood, poison or magical effect.

Validation: native census, client content follow-ups and turret cold replay
passed together (10 checks). The earlier grouped content batch passed 25 checks
with one observer-position fixture correction subsequently passing. The blue
well's clean water is an authored gameplay choice and uses existing WorkPump.
