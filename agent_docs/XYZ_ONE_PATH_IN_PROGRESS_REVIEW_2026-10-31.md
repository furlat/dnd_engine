# Review while the one-path implementation is in progress

31 October 2026, main checkout, `feature/opus-ishatmyself`. Reviewed the body-band
commit `ae976d7e1`, line-engine commit `7a181c525`, and subsequent transfer commit
`9bbc8ec1e`. The author committed the cloud-surface work as `5039e70a9` during the
scan and is still editing. This report is a checkpoint, not final qualification.
No implementation, tests, branches or existing documents were changed by this
review. The diagnostic programs are in `/tmp/xyz_review3_*.py`.

## Assessment

The revised direction is materially better than the original seven-step plan.
The earlier review's factual corrections are accepted. Sight, effects and light
now use one batched route-and-height query; the old flat/general field dispatch
is deleted. Transfers now use its corner rule, replacing rectangle intersection.
The implementation is making real progress, but the body-band fix is incomplete
and the new route precomputation has a large cold-query cost on sparse maps.

Do not discard this work. Correct the cases below before calling the relevant
steps complete. The retained scalar per-access reader and the volume-surface
output still need the planned consistency checks; sharing a module name alone
does not prove that their rules agree.

## 1. Frigid Air now misses a flight inside the cold volume

Source: `dnd/spells/wall_constructions.py:63`, `:81`, and
`dnd/core/wall_geometry.py:211`.

The new `body_bands(..., arc=True)` places a ground-to-ground flight in band 1,
which contains its 6-foot sample. Frigid Air still passes its support footprint,
at Z=0, as the admitted **bands** to `wall_support_path_contact`. That helper
filters the supplied positions by the carried band, finds no positions at Z=1,
and reports no contact. Physical bands and ownership supports have been mixed.

Reproduction: cast Wall of Ice, destroy its first section with fire, then fly
from `(5,1,0)` to `(5,6,0)`. The residual air has base Z=0, height 10 feet and
supports `(5,5,0)`, `(6,5,0)`, `(7,5,0)`. The transfer succeeds with **zero cold
damage**, even though its chosen 6-foot body line crosses that 10-foot volume.
The same fixed dice and failed Constitution save used in the preceding review
are retained. This is distinct from the high flight that correctly avoids it.

Required correction: derive the admitted physical bands from the hazard's
contributing support columns, respecting suppression, as the spell-wall reader
does. Cover both entry admission and damage-contact selection. Add both positive
and negative cases: through the volume hurts; over it does not.

## 2. Controlled forced transfers still publish the wrong body path

Source: `dnd/actions.py:401`, inside `commit_forced_movement`.

Move and Jump propagate the new `arc` fact into the position-change event, but
the CONTROLLED/IMPACT branch of forced movement does not. Its admission uses
`transfer_clear`, which carries the body over lower barriers; its emitted
`SpatialChangeEvent` defaults to `arc=False`, so hazards inspect the whole
endpoint height span again.

Reproduction: the same shattered ice wall; allied Telekinesis caster on
`(4,1,4)`, allied target at `(5,1,4)`, controlled landing at `(5,6,0)`. This is
within the spell's 30-foot displacement. The landing is outside the cold area,
`transfer_clear` passes and Telekinesis completes, but the target takes **20 cold
damage**. The emitted position events all have `arc=False`. Being allied removes
Telekinesis's hostile impact damage from this observation.

This persisted on the reread after the transfer/corner commit. Propagate the
admitted movement kind through every direct-transfer commit, including controlled
and thrown bodies; preserve the distinct ground/fall behavior of shoves. Do not
derive it later from an actor's abilities or current flying condition.

## 3. Route precomputation grows cubically even for two targets

Source: `dnd/core/layered_sight.py:71` (`route_geometry`) and `:113` (`lines_clear`).

`route_geometry(radius)` creates routes to every endpoint in the radius's whole
quadrant and retains offsets, crossing fractions and centre fractions. The query
then selects its actual target rows. The LRU limits the number of tables to 16,
but neither radius nor retained bytes is bounded. The old route selection
computed only requested endpoints beyond its table radius of 80.

Public-query reproduction: only two supports, `(0,0,2)` and `(R,0,2)`, and
`compute_fov((0,0,2), R)`. Both supports are visible; there are no other targets.

| R (cells) | First query | Retained route table | Routes constructed |
| --- | ---: | ---: | ---: |
| 30 | 6.47 ms | 1.23 MiB | 961 |
| 80 | 47.54 ms | 22.19 MiB | 6,561 |
| 100 | 85.93 ms | 43.06 MiB | 10,201 |

These are diagnostic single first-use measurements, not a paired performance
gate. Byte counts are the actual retained arrays, excluding temporary arrays and
the map store. The allocation problem follows directly from the shapes:
O(R squared) endpoints, each padded to O(R) steps. A batch limit on requested
targets does not bound this preparation. Warm timings hide it.

Keep one route rule, but bound reuse by bytes/radius and generate only requested
route shapes when a complete table would be wasteful. This does not require
another visibility algorithm. Include first-use and changing-radius workloads,
not just traversal with ready tables.

## 4. Local refresh still depends on the world's highest band

Source: `GridMap._line_store` and `_refresh_line_store` (around
`dnd/core/gridmap.py:5549`). The store spans the global XY box and every band from
zero to the highest support/blocker/source. Each dirty XY rectangle is refreshed
through **all** those bands, even if only a ground door changed. Growing the box
or band count also replaces and refreshes the entire store.

The old distant-support example is substantially improved. However, the claim
that a local write/query never depends on distant content is not yet true.
Repeat the 20-by-20 ground, local door and 4-foot light with 10-foot radius. Add
one support outside the query at `(30,30,Z)`:

| Remote support Z | Median light add after door toggle |
| --- | ---: |
| None | 0.44 ms |
| 4 | 0.43 ms |
| 20 | 0.75 ms |
| 80 | 2.49 ms |

Eight samples after one warm-up; identical footprint counts for each door state.
Z=80 is deliberately a height-scaling stress case (400 feet), not a claim about
typical room heights. There are only two support levels in every remote case.
Dirty-band tracking and local storage/preparation must match the revised cost
model, or the document must state the remaining global dependence honestly.

## Checks and remaining work

The focused batch on the line-engine stage passed **147 tests with 3 strict
expected failures**, covering the line oracle (including random write sequences),
transfer rules, spatial crossing candidates and channel declarations. That batch
also includes the high-flight Frigid Air case, which now passes. It does not
cover either hazard failure above. The author subsequently committed corner and
ceiling fixes; do not read that earlier test count as their final qualification.

A subsequent focused rerun of `test_xyz_one_rule.py`, `test_xyz_transfer_rules.py`
and `test_cloud_propagation.py` passed **38 tests in 12.46 seconds** on the evolving
working tree after `5039e70a9`, including further uncommitted work. This is useful
progress evidence, not a full-suite result for a fixed final commit.

The full suite and paired performance matrix remain end-of-plan work. This review
does not qualify those gates or revive already resolved findings as new failures.
