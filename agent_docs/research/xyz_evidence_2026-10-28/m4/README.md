# M4 playable maps — backend qualification complete

> Historical evidence. Qualification claims below were reopened by the 29 October review. See [the status doc](../../../XYZ_STATUS_2026-10-30.md). Superseded one-off runners, source patches, profiler dumps and recording tarballs remain recoverable from commit `59991d590f`; current maintained drivers live in `devtools/performance/` and `devtools/player_server_acceptance/`.

Branch `feature/xyz3d`, working implementation after `64a234cf52`, 29 October.
The native and Gallery flat performance gates pass as detailed below. This is
the M4 backend checkpoint, not the complete XYZ migration. M5–M8 remain open;
Godot belongs to the human's client agent.

## Independent SDK journeys

The two `*-sdk-log.tar.gz` archives contain the independently received JSON
frames, each player's action/Preview trace and receipt, the cohort result, and
the production objective log. Server credentials and server configuration are
excluded. Extract either archive into a temporary directory, then run:

```sh
uv run --no-sync python -m devtools.player_server_acceptance.xyz_replay \
  /tmp/xyz-recordings/xyz_exercise \
  /tmp/xyz-recordings/xyz_exercise/objective.dndlog \
  --output /tmp/xyz-exercise-replay.json
```

Use `xyz_buildings` for the reference archive. The saved replay JSON compares
every external publication with the actual independent player's fold, not
only the final state. TypeScript decoded the same 411 frames; see its receipt.

| Match | Expedition frames / commands | Survey frames / commands | Outcome |
| --- | --- | --- | --- |
| Reference buildings | 85 / 17 | 85 / 10 | Combat ended; both seats reattached |
| Tower/hole exercise | 114 / 40 | 127 / 23 | Combat ended; both seats reattached |

Native AI is the opposing controller in both matches. The exercise trace covers
flight into and out of the tower, door close/open, three short-gap jumps, a
balcony shove/fall, a voluntary floor-hole drop, torch off/on and ordinary attacks.
The actual first exercise operation discloses the forced 20-foot fall from
`(3,4,4)` to `(4,4,0)`; its native damage and landing facts are in the saved frames.
Native transfer tests separately check resource use, first-support selection,
reactions, blocked landings, interruption and rejection without mutation.

These matches have `encounter_ended=true` and `terminal=false`: surviving players
remain outside the encounter. The owned server shutdown finalizes the objective
log. This is not evidence for the later terminal-stream/archive lifecycle gate.

The archives contain fresh `m4-live06` recordings after all checkpoint fixes.
Both matches completed, both players reattached, TypeScript decoded all 411
frames, and fresh objective replay matched every publication.

## Timing provenance and current repair

The initial ignored directory named `native-m4-playable01` accidentally ran
`m3-table02`, as both the runner and JSON source fields show. Its 22/23 passing
rows must not be described as M4 qualification. Its failed trap-listing row
prompted the correctly sourced `m4-trap-listing01` profile of `m4-playable01`.
That confirmed extra Jump BODY work (roughly +1.3 ms cold, +0.3 ms warm).
The attempted runner correction `native-m4-playable02` missed the full source
path as well and was stopped and marked invalid. `native-m4-playable03`
explicitly selected frozen `m4-playable02`, checked the source in the result,
and passed 22/23 rows: cold trap listing remained +0.424 ms against 0.233 ms
baseline spread. Neither invalid run is qualification evidence.

An empty-boundary allocation shortcut alone did not remove the warm regression.
The next change batches the native transfer predicate for Jump discovery. It
reuses cell/side answers only within one fixed-source flat query and then
discards them. Endpoint occupancy and crossing checks remain per landing;
ordinary admission, Preview, execution and takeoff checks remain authoritative.
Cross-floor contact bands are never shared between destinations.

Three corrected focused pairs (`m4-trap-listing03`) measured warm medians of
5.82 ms base / 5.69 ms candidate. Cold medians were 14.49 / 15.25 ms, within that
run's 2.21 ms base spread, but with enough variation to require the ordinary
full-fixture gate on the frozen final candidate. No blanket waiver is implied.

The first-call profile then showed Jump filtering itself faster, with cold
navigation still doing NumPy intersection work for all 400 condition footprints.
The next change rejects footprints whose existing `CellLayer.box` is disjoint
from the route box before allocating comparison arrays. It adds no retained
index or cache. Frozen `m4-playable03` is tested by `native-m4-playable04`.
That ordinary native run passes **23/23** comparisons, including whole-fixture
CPU. Trap listing medians are 15.038 ms base / 13.786 ms candidate; first refresh
193.928 / 181.167 ms. Raw results, profiles, runners and source history are in
`timing/`. The native pass does not replace the Gallery gate.

The first M4 Gallery run failed before measuring because its saved deployment
fixture still used XY tuples. Only its explicitly flat Lantern Gallery seed and
crowd deployment inputs were converted to XYZ at Z=0, preserving its roster and
gameplay workload. The normal constructors regenerate the fixture's existing
content identities. A direct Fireball smoke passes. Frozen `m4-playable04` has
the same engine as `m4-playable03` plus this fixture correction; its paired
Gallery run executes all workloads successfully. Its initial three pairs found
three timing failures: Fireball and two room-entry operations. The failed raw
measurements are kept untracked under `.runtime/xyz-evidence-untracked/` (same path).

The expanded 159-check batch found one real architecture failure: Move's
connector leg called `TraverseConnector.apply` directly. It now uses the
existing `Entity.perform` entry. The 13-check stair/admission rerun and the
57-check transfer/navigation batch pass. Both SDK recordings still match
fresh replay at all 411 publications after the BODY optimization.

Focused operation profiles found Fireball's excess in thread/queue waiting,
not a slower native sensory solve. Room reentry did unnecessary absent-marker
lookups for every merged light. It now clears only the intersection of actual
removal markers and current light sources; a public-fold test covers restoring
one source while another stays retired. No cache or new retained owner was added.

Five alternating paired repeats against the original baseline measure every
Fireball and room-entry operation, with wall, main-thread CPU and process CPU
over the same operation interval. All **52/52** comparisons pass the existing
baseline-spread gate. Fireball total medians: 155.710 ms baseline / 151.603 ms
candidate; process CPU: 155.397 / 151.015 ms. Some room-entry medians remain
higher within measured spread; this is measured qualification, not a claim of
identical costs. Raw samples, profiles and the wrappers are retained in `timing/`.
The unchanged Choices, caster-movement and AI lanes passed the broader run.

The final affected batch passes **160 tests** (`native-final.txt`); Python SDK
115 and TypeScript SDK 87 passed. Existing flat ordinary-light fixtures still
need explicit-Z setup conversion in M6/M7; this is not a full-default-suite pass.
Read-only anti-OOP review confirmed the BODY batch and marker cleanup ownership
and equivalence. Anti-slop review found no additional M4 correctness blocker.
Terminal archive lifecycle and Godot acceptance remain open.
