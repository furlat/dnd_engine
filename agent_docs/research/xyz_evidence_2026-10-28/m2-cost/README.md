# M2 cost iteration, still in progress

> Historical evidence. Qualification claims below were reopened by the 29 October review. See [current repairs](../../../XYZ_REVIEW_REPAIRS_2026-10-29.md). Superseded one-off runners, source patches, profiler dumps and recording tarballs remain recoverable from commit `59991d590f`; current maintained drivers live in `devtools/performance/` and `devtools/player_server_acceptance/`.

Baseline: `690559b93a`; candidate: the uncommitted native XYZ cut on
`a6bdc7f0d4`, CPython 3.13, WSL Linux filesystem. This evidence qualifies only
the named operations. Flight/fall, layered sensory settlement, SDKs and the
remaining migration stages are not complete.

The cost06 JSON retains three interleaved base/candidate samples for room entry,
doors and a complete AI turn. All named comparisons pass with matching workloads.
The controls JSON retains the subsequent Fireball, movement and Choices run:
Preview fails (+0.261 ms, baseline spread 0.189 ms). The movement baseline contains
a doubled sample and its spread is not accepted as a tolerance. Cost07 removes
duplicate XY→XYZ visible-cell tuple materialization and nested distance calls.
Its focused controls recover Preview and all three movement rows; raw results
are included separately.

Only baseline max-minus-min spread is the allowance. No candidate spread enlarges
it. AI UUID generation uses a separate seeded random stream, installed before
imports in both sources. Gameplay dice remain unchanged. Actual targets, reactions
and completed facts are read from each objective log after timing; matching seeds
alone are not proof of equivalent work. The original AI +15.407 ms result is
noncomparable because target tie order produced Shield in only one sample.

The room oracle summary has zero live-seat/reference-fold differences for all
twelve measured operations. It tests publication/fold agreement, not an independent
recomputation of sensory visibility. The source patch records the cost-related
files of the working cut, including cost07. It is diagnostic source context, not
a claim that the whole native coordinate migration is qualified.

Reproduce from this workspace with the frozen baseline directory:

```sh
PYTHONHASHSEED=0 uv run --no-sync python -m devtools.performance.recovery_timing \
  --base .runtime/xyz-migration/base-690559b93a --output NEW_DIRECTORY \
  --rounds 3 --case room_reentry --case ai_decision --seats faction \
  --ai-side on --identity-seed 20261028
```

Use `--case choices_caster --case caster_steps` for the focused controls and
`--case fireball` for the same-floor area control. Source is held fixed during
each run. Profiling and oracle runs are separate, not timing evidence.


Native dense lanes (three interleaved samples per source, logging on):

- Cost08 fails trap steady refresh, movement, listing and several object rows.
- Cost09 removes duplicate contact-mask work and repeated optical-plane lookup.
  First/steady trap refresh are 183.467/89.474 ms versus 191.006/94.188 baseline;
  movement is 47.996 versus 64.884 ms. Process CPU is lower by 51.510 ms. Listing
  and search remain failing, so these gains do not qualify the whole gate.
- Cost10 adds a one-plane BODY contact shortcut. Plain/hidden object listings
  pass, but trap listing is +1.243 ms (base spread .860), search +.880 ms
  (spread .268), and plain second refresh +.463 ms (spread .250). Further
  profiling targets those operations. No failed row is averaged into a pass.

Raw and summary JSON for all three are included. Frozen source directories are
`.runtime/xyz-migration/m2-transfer08`, `m2-cost09`, `m2-cost10`; each contains the
complete corresponding working source overlay on a6bdc7f0d4. The native driver
uses the current venv interpreter, source-specific cwd/PYTHONPATH and separate
log directories. Semantic counters match: 735 remembered trap effects, 1,200
plain-object contacts and 395 hidden-object contacts. These counts complement
rather than replace the separate seat/fold and gameplay checks.


M2 acceptance checkpoint:

- Cost11 removes duplicate target-cost resolution and the default no-block
  spatial-condition check from BODY admission. All trap/plain-object rows pass;
  hidden steady/listing miss by .150/.091 ms beyond their baseline spreads.
- Cost12 retains that source with the native drop/rekey work. A focused five-pair
  hidden-object repeat passes all rows; contact count is 395 in every sample.
  The repeat has larger baseline variation (steady spread 4.385 ms, listing
  4.556 ms), so this is a pass under the declared gate, not evidence that every
  individual operation became faster. Profiles showed no additional refresh work.
- Final affected Gallery run on frozen `m2-cost12`: all 22 comparisons pass,
  no workload mismatches. Room/doors, AI, Choices/Preview/command, movement and
  Fireball run with logging. AI whole turn is 398.457 vs 383.167 ms, within the
  34.472 ms base spread; this small-sample result does not prove identical speed.
- Current focused batch: 95 passes, including first-support voluntary drops,
  lost landing support at take-off, hazard ownership after support rekey,
  disabled-event/external light cleanup, Globe protection and recorded Tile facts.

`native-gate11-*`, `native-gate12-*`, `flat-gate-cost12.json` and
`m2-native-checks.txt` retain the results. No failed historical sample is deleted.
The final correctness-only rekey fixes (Globe registration, disabled-event light,
observation revisions and portal/tripwire endpoint references) do not run in
these flat timing fixtures. Wall spell geometry, complete stacked perception,
all SDK/client delivery and the full default suite remain later-stage work.
Gate F is passed for M2's listed operations; this is not whole-migration approval.

The current-source room oracle also passes: zero live-seat/reference-fold
differences at setup and all twelve operations (`room-oracle12-o1.json`).
