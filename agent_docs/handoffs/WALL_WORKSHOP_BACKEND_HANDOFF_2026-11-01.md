# Wall workshop: native geometry and client handoff — 1 November 2026

> **Superseded on `opus/saves-astra-again` (schema 31, 1 November).** Shaped walls fill their cell on the grid (`max(1, round(height / 5))` bands, blocking movement, sight, light and propagation). The finite-solid backend path, the published wall geometry for ordinary walls (`construction_geometry`, `height_profile`, `clip_bounds`, `removed_cells`) and `touched_cells` are removed; the client draws the shape from the artwork by item id and orientation. See `agent_docs/plans/SHAPED_WALLS_ONE_PATH_PLAN_2026-11-01.md`.


The user authorized finite physical geometry. The selected content now has 26
native wall profiles: 14 straight states, four diagonals and eight selected
curve-cell/state combinations. The existing two half-wall IDs are retained and
now use the same finite geometry as the rest; there are no half_profiled IDs.

## Authoring

Use `build_authored_item(id, source_uuid)` for an unplaced owner, then
`place_on_grid(position, orientation=...)`. These are center-anchored finite
solids; do not pass boundary_direction. East is the authored orientation; North
rotates local (x,y) to (-y,x). Physical thickness can overhang the anchor cell.
Only the actual anchor floor is required; overhang creates no support tiles.

For the selected mounting defaults, use `place_shaped_wall(id, position, ...)`
in dnd/content/items/static_architecture.py. Arena curves mount three steps
above that floor by default; tower/straight stock starts at the floor. An
explicit base_height_steps overrides the default. The source arena H3 offset
is normalized out of its local geometry and applied exactly once at placement.

`place_workshop_wall_run(position, family="dressed_stone"|"redwood",
design="broken"|"full_to_half", orientation=...)` places the actual three-cell
full/broken/full or full/transition/half run with independent damageable owners.
The transition is a static authored top, not an automatic damage downgrade.

`place_workshop_opening_bay(position, design="stone_window"|"redwood_door",
orientation=...)` composes finite flank walls with the existing decorative_98
window (fixed frame and hinged insert) or indoor_door_elegant. Existing opening,
size restrictions, damage and traversal rules remain authoritative. No new door
animation or leaf-sweep collision was introduced.

## Client contract: schema 29

- `construction_geometry` now also belongs to ordinary wall items with
  `construction_owner_uuid = null`; it is not restricted to spell constructions.
- Optional `height_profile`: segment positions are normalized 0..1; ring
  positions are unwrapped radians. Heights are feet above the base. Interpolate
  between ordered knots. Flat absent profiles use height_feet.
- Optional `clip_bounds`: world XY (x_min,y_min,x_max,y_max), in native cells.
  Selected curves are clipped annuli, not complete rings. Their actual radii,
  thickness and distinct source origins are retained.
- Optional `removed_cells`: explicit five-foot cells removed from that solid.
  They agree with the placement's committed removed_bands, including overhang.
- Optional placement `touched_cells` joins the object's observation/reset scope.
  These are sparse contact/index addresses, NOT covered_supports, filled cells,
  landing positions, or additional floor Tiles. Union them into the existing
  placement membership used when entered cells reset held objects. New golden
  vector: sdk/protocol/fold-vectors/world/w16_overhang_observation_membership_is_not_a_floor_support.json.
- Destruction retains the owner as ordinary nonblocking remains, removes its
  construction_geometry and touched_cells, and updates the same item identity.
- The actual top comes from height_profile when present. geometry.height_feet
  is its enclosing height bound, including for broken curves whose whole top
  stays below it. Absent a profile, the top is flat at height_feet.
  placement.top_height_steps encloses occupied bands and may round upward.
  Do not scale artwork to either enclosing bound.

Both SDK contracts and schemas are regenerated. Godot must adopt schema 29 and
consume these optional facts. No client files or artwork were changed here.

Each wall has one finish selector plus the existing optional wall_base. Bases
remain cosmetic. Cardinal per-face overlays are rejected for these finite
shapes; they remain supported by existing cardinal walls. Joins, corner films,
returns and fitted rails stay client composition, never additional game objects.

## Physical profiles

All use ordinary material defenses (stone 27 HP/AC 17; wood 18 HP/AC 15), with no
invented spells or caster ownership. Widths are authored envelopes from the
selected source; tiny fracture relief, recessed host faces and coping triangles
are not reconstructed as meshes. Source paths remain documentation only.

| Native ID | Material | Height bound (ft) | Thickness (ft) | Form |
| --- | --- | ---: | ---: | --- |
| `environment.wall.dressed_stone_intact_control` | stone | 10.175 | 1.99531 | segment |
| `environment.wall.dressed_stone_broken_a` | stone | 10.175 | 1.99531 | segment |
| `environment.wall.dressed_stone_broken_b` | stone | 10.175 | 1.99531 | segment |
| `environment.wall.dressed_stone_broken_c` | stone | 10.175 | 1.99531 | segment |
| `environment.wall.dressed_stone_half` | stone | 5 | 1.7555 | segment |
| `environment.wall.dressed_stone_half_broken` | stone | 5 | 1.7555 | segment |
| `environment.wall.dressed_stone_full_to_half` | stone | 10.175 | 1.99531 | segment |
| `environment.wall.redwood_intact_control` | wood | 10.175 | 1.7375 | segment |
| `environment.wall.redwood_broken_a` | wood | 10.175 | 1.7375 | segment |
| `environment.wall.redwood_broken_b` | wood | 10.175 | 1.7375 | segment |
| `environment.wall.redwood_broken_c` | wood | 10.175 | 1.7375 | segment |
| `environment.wall.redwood_half` | wood | 5 | 1.6359 | segment |
| `environment.wall.redwood_half_broken` | wood | 5 | 1.6359 | segment |
| `environment.wall.redwood_full_to_half` | wood | 10.175 | 1.7375 | segment |
| `environment.wall.dressed_stone_diagonal_rising` | stone | 10.175 | 1.99531 | segment |
| `environment.wall.dressed_stone_diagonal_falling` | stone | 10.175 | 1.99531 | segment |
| `environment.wall.redwood_diagonal_rising` | wood | 10.175 | 1.7375 | segment |
| `environment.wall.redwood_diagonal_falling` | wood | 10.175 | 1.7375 | segment |
| `environment.wall.tower_curve_1` | stone | 5 | 3.75 | ring |
| `environment.wall.tower_curve_1_broken` | stone | 5 | 3.75 | ring |
| `environment.wall.tower_curve_2` | stone | 5 | 3.75 | ring |
| `environment.wall.tower_curve_2_broken` | stone | 5 | 3.75 | ring |
| `environment.wall.arena_curve_1` | stone | 11.5 | 1.5 | ring |
| `environment.wall.arena_curve_1_broken` | stone | 11.5 | 1.5 | ring |
| `environment.wall.arena_curve_2` | stone | 11.5 | 1.5 | ring |
| `environment.wall.arena_curve_2_broken` | stone | 11.5 | 1.5 | ring |

Source mapping: straight suffixes match Factory wall-family-v5 stone/redwood
roles; dressed_stone is the stone family. Diagonal rising follows y=x and falling
y=-x in local coordinates (source stock is already recentered). Tower curve1/2
are the selected source cells (16,5)/(16,6); arena curve1/2 are (20,17)/(20,18).
The _broken suffix selects the supplied broken angular top. Two adjacent pieces
use consecutive local-Y anchor cells; rotate both their anchor offsets and
orientation together. Preserved historical art is not blanket new content.

## Rules and qualification

Sight/light and physical reach use the shared finite-volume intersection on
actual ray heights; existing six-foot sight samples remain. Walking/flying keep
the existing body-band rules with positive vertical overlap. Whole-cell/band
blocker flags stay false for these items; the finite shape supplies obstruction.
Existing legacy walls keep their fast band-table path. Only the selected shapes
pay the additional shape test. Placement, movement, partial cuts, damage and
retirement invalidate affected caches and light/senses notifications.

The existing target-cell rule is retained: optical/propagation queries expose
the near wall surface in the destination cell. They test the route up to entry
into that XY cell and the destination sample's height band. Material earlier
along the ray still blocks, including another part of the same owner. These
queries do not provide per-creature subcell occlusion inside that final cell.
Physical hand/body/projectile access tests the full segment under its existing
target-owner rules. No extra corner or creature-height sight samples were added.

These finite owners do not become generic mounting receivers. Existing mounted
props continue to use their cardinal wall receiver; this delivery does not
claim curved-wall banner or shelf mounting.

Volume-effect artwork keeps its existing planar lower-clip representation.
Straight top planes use the actual profile; circular top edges are chorded at
<=.004 radians for those visual planes alone (less than .00006 cell radial
error at these radii). Authoritative sight/light/collision use analytic arcs.
Raised or cut solids are filtered by the actual top sight line; the optional
lower-plane embellishment is omitted there rather than inventing downward
opaque material. This is a visual clipping limitation, not a second physics rule.

Qualification: the final grouped native/publication/replay/fold/import batch
passed 85 checks; the TypeScript SDK passed 95. The broader regression batch
had 582 passes and one window-bay appearance error, corrected and covered by
the final batch. This is focused qualification, not a new full-suite claim.
The subsequently extended partial-cut witness also passes through client
publication, reconnect and disk-only replay.

The measured warmed sight query on the same legacy scene was 0.091 ms at base
and 0.095 ms with this change, with overlapping sample ranges. A scene with six
finite walls cost 1.067 ms after batching segment-profile intersections. That
additional geometry cost remains; no broad performance gate is claimed. The
repeatable benchmark and complete measurements are in the
[physics plan](../plans/WALL_WORKSHOP_PHYSICS_PLAN_2026-11-01.md).
