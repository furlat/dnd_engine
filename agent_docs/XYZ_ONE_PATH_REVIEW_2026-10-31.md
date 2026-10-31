# Independent review of the XYZ implementation and one-path proposal

31 October 2026. Reviewed the main checkout at `a6a84cd14` (latest production commit
`891e897ed`). The branch is now `feature/opus-ishatmyself`; it was `feature/opus-xyz`
when this scan began. No production code or tests were edited by this review.

Sources: the [duplication study](research/XYZ_DUPLICATION_STUDY_2026-10-31.md),
[seven-step proposal](plans/XYZ_ONE_PATH_PLAN_2026-10-31.md),
[sight design](plans/XYZ_SIGHT_CORE_DESIGN_2026-10-30.md),
[physics cleanup plan](plans/XYZ_CONSISTENT_PHYSICS_CLEANUP_PLAN_2026-10-30.md),
and [current status](XYZ_STATUS_2026-10-30.md), checked against the live code and
focused reproductions. This is review feedback, not authorization to execute or
a replacement implementation plan.

## Conclusion

The concern about competing rules is justified. Shadowcasting and the old layered
snapshot have been removed, but several remaining consumers still interpret the
same scene differently. Five issues below are reproduced, including actual cold
damage on a flight that the transfer checker admits as passing over the hazard.

Opus's inventory is useful. Its proposed seven steps should be corrected before
execution: the area-contact premise is wrong, the stated source of the banded
cost is incomplete, and two reproduced disagreements are missing from its scope.
The goal of one maintained rule is sound. Deleting a fast implementation before
its replacement preserves both answers and cost would not achieve that goal.

## Reproduced findings

### 1. Flight admission and ice damage use different path heights

**Priority: high; real command and damage event reproduced.**

`GridMap._owners_clear` (`dnd/core/gridmap.py:3176`) tests transfers in the band of
the higher endpoint's 6-foot sample. This implements the accepted rule for flying
over a low spell wall. `FrigidAirZone.admits_occupancy_transition`
(`dnd/spells/wall_constructions.py:63`) instead calls `wall_support_path_contact`
(`dnd/core/wall_geometry.py:211`), which spans every band between the endpoints.
Its damage-contact calculation independently repeats that old check.

Reproduction: cast a real Wall of Ice from `(5,5,0)` towards `(9,5,0)`, destroy its
first section with fire, and fly from a support at `(5,1,8)` to `(5,6,0)`. The
residual air occupies `(5,5,0)`, `(6,5,0)` and `(7,5,0)`; the destination is outside
it. `transfer_clear` returns true. The actual `Move(...FLYING)` completes at the
destination but produces **20 cold damage** with fixed dice and a failed save.

The proposal's band-contact step must cover hazard admission and damage-contact
callers, not just movement permission. Include Wind Wall's movement use of
`wall_support_path_contact` in the caller audit too; no new Wind Wall failure is
claimed here. The body path chosen by admission must also determine which hazards
that same move traverses.

### 2. Upper cloud surfaces remain visible through an opaque ceiling

**Priority: high; live perception grant reproduced.**

`GridMap.upper_volume_sight_planes` (`dnd/core/gridmap.py:5502`) is still a separate
visibility calculation. Its route stays on the observer's support floor, it
collects boundaries only on that floor, and it never checks intervening slabs.
The clearance slopes originate at the support height, not the observer's 6-foot
eye height. It also samples target corners and centre independently of the
ordinary sight rule.

This is live: `dnd/blocks/sensory.py:2853` uses it to create
`upper_volume_surfaces`, which enter player publication.

Reproduction: on a 15-by-17 ground map, place the observer at `(0,8,0)`, a 10-foot
boundary at x=6.5, y=7..9, and cast Fog Cloud centred at `(5,8,0)`. The observer
receives six exposed upper-surface grants behind the wall. Add a continuous opaque
floor at Z=2 over the entire scene and refresh every entity's senses. **The same
six grants remain**, although the ceiling closes the line to the cloud above the
wall. Example grant: `(7,7,0)`, lower plane `(0.3076923076923077, 0, 0)`.

The status document's claim that this retained path uses the same rule is false.
The proposed replacement also needs care: a boolean raised-target result does
not by itself replace the continuous `lower_height_planes` that the client uses
to clip a partially exposed surface. Preserve that output while applying shared
blocker/height facts, or explicitly design and review a change to its meaning.
Do not silently grant an entire volume cell because one raised point is visible.

### 3. Diagonal transfers disagree with the agreed corner rule

**Priority: medium; public geometry queries reproduced.**

`flight_barriers_clear` (`dnd/core/geometry.py:9`) treats contact with a rectangle's
endpoint as intersection (`enter <= leave`). It is used by `_barriers_passed`
and `_body_passage_clear` (`dnd/core/gridmap.py:3146`, `:3191`). The ordinary
`_walk_line` accepts an exact diagonal corner when either bridge around it is
open. The cleanup plan R3 explicitly applies that corner rule to transfers too.

Reproduction: 3-by-3 ground, observer at `(0,0,0)`, destination `(2,2,0)`, one tall
transparent BODY-blocking boundary on the observer's east edge. Sight returns
true and `can_reach_between(...BODY)` returns true, but `transfer_clear` returns
false. Adding the north boundary closes both sides, and both body queries then
correctly return false.

This competing rectangle interpretation is missing from the new study and plan.
It must share the selected corner policy; merely merging the two field kernels
will not fix it. Per-access blocking can differ legitimately, but these checks
already disagree for the same BODY access.

### 4. A remote tile makes a local 4-foot light query about 19 times slower

**Priority: high for the stated performance goal; focused diagnostic, not a full
qualification run.**

`_banded_geometry` (`dnd/core/gridmap.py:5662`) builds geometry over the union of
every floor's bounds and height range after a channel revision. It embeds support
arrays, settles structured edges and packs band layers across that box.
`banded_visibility` (`dnd/core/layered_sight.py:121`) scans the full support arrays
before filtering targets by the query radius. Cropping `_frames` afterwards does
not remove either earlier cost.

Reproduction: 20-by-20 ground, one local door, a light at `(3,3,0)` with 10-foot
bright radius. Toggle the door before each timed light addition. Compare the
same setup after adding one remote support at `(250,250,4)`:

| Source height | 400 local supports | Same map plus one remote support |
| --- | ---: | ---: |
| 6 feet | 0.225 ms | 0.232 ms |
| 4 feet | 0.414 ms | 7.793 ms |

These are medians of eight samples following one warm-up, from a repeat run with
no other review test job running. An earlier run measured 0.408 versus 9.039 ms
for the 4-foot source. Light footprint counts remain identical for corresponding
door states (24 closed, 25 open). Timing covers light addition, including the
invalidated geometry preparation; removal is outside the measured span.

There are no air Tile entities, but these dense derived arrays still scale with
the bounding rectangle of empty space. The study's assertion that the extra cost
is **only** per-step height arithmetic misses this work. Optimizing those
calculations alone cannot fix this reproduction. The replacement needs bounded
preparation/target collection and local update work, with this distant-support
case in its cost checks. Keep the approved 4-foot torch height.

### 5. Blast contacts change when an unrelated second floor is added

**Priority: medium; area-contact membership reproduced, not a damage command.**

`area_object_contacts` (`dnd/core/gridmap.py:3880`) selects its implementation from
the map's total floor count. The multi-floor branch collects centre objects in
the blast's band. The single-floor branch collects all centre objects owned by
the tile without that band filter.

Reproduction: ground at x=0..2, a centre prop owned by `(1,0,0)` but raised to
base-height step 2, and a door on the west edge of `(2,0,0)`. Query a ground area
reaching x=0..1, with x=2 inside its geometric footprint. Add an unrelated support
at `(50,50,4)` and repeat the identical query:

| Contact | Ground-only map | With distant upper support |
| --- | --- | --- |
| Raised centre prop | Included | Excluded |
| Ordinary boundary door | Included | Included |

This is a real map-wide behavior switch, but **not the bug described by study F**.
The flat branch already gathers boundary contributions (`gridmap.py:3932`).
`tests/engine/test_object_attack_geometry_damage.py:142` already checks a blast
contacting an unreached door and extending through its opening after destruction.
Do not reclassify that behavior or weaken those tests on the false premise that
flat-map blasts previously ignored doors.

## Which implementations are still live

| Question | Current paths | Review assessment |
| --- | --- | --- |
| Sight, light, effect fields | `_line_fovs` chooses `_compute_directional_fovs` or `_compute_banded_fovs` | Two implementations, sharing route/edge data and covered by oracle tests. No new answer mismatch between these two reproduced here. General-path preparation has the cost defect above. |
| One line, reach, projectile passage | `_walk_line` with `line_steps`, access predicates and slab checks | Different output/eligibility needs from a whole field. The scalar and vectorized line arithmetic are separately implemented; contrary to study B, the field kernel does **not** call `line_steps`. |
| Spell-wall interception | Band crossing predicates plus wall contact geometry | Exact contact location is a legitimate additional result. Admission/hazard body-height interpretation has diverged. |
| Transparent body barriers | Rectangle intersection through `flight_barriers_clear` | Independently disagrees at corners. |
| Exposed volume surfaces | `upper_volume_sight_planes` | Live bypass with different eye height and missing slabs. |
| Walking | `_search_paths` and `_search_stacked_paths` | Same movement question with separate searches. No new route mismatch demonstrated; deleting the flat search requires proving the general one does not scan unnecessary floors or full bounds. |
| Tremorsense and connected area spread | Connected propagation/ground traversal | Connectivity is a different question from line visibility. Retain its meaning while sharing blocker data. |
| Area object contacts | Floor-count branches | Demonstrated rule switch for raised material. |

The old shadowcasting solver, old layered snapshot solver and body-corridor helper
are absent from production. The expensive intermediate-landing flight search
has not returned: flight candidates are direct landings, subsequently filtered.
Cross-floor AoE remains deferred by the user; that deferral is not duplication
to remove.

## Corrections needed in the seven-step proposal

1. Correct study F and the area-contact decision to describe the actual raised
   material discrepancy. Preserve existing door/breach coverage.
2. Add the transparent-barrier corner reproduction and the Frigid Air command
   reproduction. Enumerate every caller of the retired height/contact helper,
   including event admission and displayed damage contact.
3. Make the ceiling/eye-height correction explicit, and specify preservation of
   partially exposed volume clipping. A raised target alone is not that contract.
4. Measure preparation separately from traversal. Include a local door toggle
   and low light with remote supports. Fix full-bounds scans before claiming the
   unified kernel can replace the flat cost.
5. Replace untested claims of “free” or negligible-cost deletions with the
   relevant equivalence and cost checks. Fewer branches is not evidence of equal
   behavior or less work. Preserve local bounds in walking as well as sight.
6. Treat legacy publication fields as a separate reader audit. Check the SDK and
   client consumers, not just backend calls, before promising removal.
7. Correct study B's description of shared line generation. Avoid putting Python
   scalar `line_steps` inside every vectorized field query merely to make the
   prose literally true. Shared rules/data must retain batch execution.

The proposed anti-slop rule (“no new shortcut”, no branch on height) is too broad:
step 6 itself selects work according to the bands a line spans. The useful check
is that one authoritative rule owns those decisions, callers do not invent
geometry, and optimization preserves its answers. Anti-OOP review should also
guard against solving this with a generic solver/adapter hierarchy; none is
required by the findings.

For validation, focused regression and parity batches per change plus a full
suite on the integrated candidate would avoid seven approximately 27-minute
default-suite runs. This is a suggested adjustment to the proposal, not a claim
that an existing required check has been waived. Performance gates must keep the
same workload, reference and acceptance rule through the comparison.

## Evidence and limits

- Independently reran 240 existing tests across line-oracle, line-reach, transfer,
  layered-senses, cloud-propagation, client-followup and scene-settlement files:
  **240 passed in 41.00 seconds**.
- Reran the earlier independent descending Wind Wall publication reproduction:
  **1 passed in 11.49 seconds**. Both earlier findings (low spell-wall overflight
  admission and descending Wind Wall publication) have corrections in this tree.
  The ice damage mismatch is a different remaining consumer.
- The status records **8,427 passes, 21 expected failures**, plus Python SDK 117
  and TypeScript SDK 89, on `891e897ed`. This review did not rerun that full suite;
  the independently checked total above is 241.
- Status still reports the final Wall of Stone cast at **160.7 versus 130.4 ms**
  (+23.3%). Character-seat and AI-off timing lanes remain unqualified. The old
  Gallery map-build regression has a later recorded fix; it is not repeated as
  a current finding here. The accepted flat-area rebuild is a separate decision.
- The added corner-rule material in `tests/line_oracle.py` is uncommitted test
  code, not implementation of S4. The existing centre-line behavior should not
  be described as already replaced by it.
- Local diagnostic scripts/logs are under `/tmp/xyz_review2_{probes,ice_probe,
  contacts_probe,cost_probe}.py` and `/tmp/xyz-review2-*.log`. These are temporary
  evidence, not committed regression tests. The scenarios and observations above
  are recorded here so the findings do not depend on those files surviving.

The reviewed working tree also contained the new plan/study, unrelated producer
documents and an apparent line-ending-only modification of `wall_geometry.py`.
This review changed none of them. Its only repository addition is this document.
