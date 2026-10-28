# Bounded follow-up qualification — 28 October 2026

Implementation on `462b744d6e`, identified as `462b744d6e-bounded-working`. No client/art files changed. Full default qualification completed: **7,979 passed, 4 failed, 21 expected failures**. All four failures are corrected and pass in the **285-check focused rerun**. No uninterrupted green full-run claim is made.

## Behavior and consumers

First grouped batch: 111 passed / 5 failed, all old cabinet expectations. Corrected combined native/sensory/worker/replay batch: 112 passed. A final 53-check support/publication batch also covers the preserved zero-band boundary membership contract. SDK suites: 114 Python / 86 TypeScript. Both SDKs decoded 158 packets from 12 distinct final full-run journals; worker fixtures assert reconnect and cold disk-only replay. These counts exclude pytest's duplicate `current` symlinks, which inflated the initial count to 308 packets from 23 paths. An initial default run was deliberately interrupted at 644 passes when review found the zero-band compatibility edge; it is not a complete-suite claim.

## Cost method

Compared the previous commit with the candidate in separate source snapshots on the same Linux filesystem, using the same Python executable, fixed hash seed and always-on logging. The revisions are supplied explicitly to avoid the existing Git metadata lookup timeout; this is not a gameplay optimization. Three interleaved repetitions per case, reversing order in repetition2. No tests ran during probes. CPU covers every thread and whole-fixture totals include log drain. Logs remain in `/tmp/triskelion-bounded-cost`; raw JSON records retain their paths.

All 18 initial operation CPU ranges overlap between previous commit and candidate. Some medians are higher, so the two largest differences were investigated rather than hidden in fixture totals. Three samples are not a guarantee of equal performance.

| Case | Operation | Base median CPU ms | Candidate median CPU ms | Delta ms |
| --- | --- | ---: | ---: | ---: |
| sparse | choices_cold | 18.447 | 17.334 | -1.113 |
| sparse | choices_warm | 0.076 | 0.065 | -0.011 |
| sparse | move | 11.518 | 12.039 | +0.521 |
| sparse | choices_after_move | 14.773 | 12.961 | -1.811 |
| sparse | open_door | 13.948 | 14.017 | +0.069 |
| sparse | close_door | 9.955 | 9.457 | -0.498 |
| sparse | whole_fixture | 396.851 | 373.520 | -23.331 |
| visible-100 | choices_cold | 25.224 | 24.483 | -0.741 |
| visible-100 | choices_warm | 0.076 | 0.086 | +0.009 |
| visible-100 | move | 12.859 | 12.671 | -0.188 |
| visible-100 | choices_after_move | 19.927 | 21.347 | +1.420 |
| visible-100 | open_door | 15.005 | 15.183 | +0.178 |
| visible-100 | close_door | 11.160 | 11.808 | +0.648 |
| visible-100 | whole_fixture | 642.157 | 638.646 | -3.511 |
| remote-100 | choices_cold | 18.906 | 18.701 | -0.205 |
| remote-100 | choices_warm | 0.072 | 0.085 | +0.014 |
| remote-100 | move | 13.018 | 12.338 | -0.680 |
| remote-100 | choices_after_move | 13.548 | 12.680 | -0.868 |
| remote-100 | open_door | 15.536 | 13.378 | -2.159 |
| remote-100 | close_door | 10.843 | 9.833 | -1.010 |
| remote-100 | whole_fixture | 503.189 | 494.881 | -8.308 |

## Targeted investigation

Visible100 Choices-after-Move initially rose 1.420 ms at the median, within overlapping ranges. The profile found 112 redundant `BaseBlock.get` calls introduced while resolving contact height (5442 vs 5330 lookups). The implementation now reuses the provider already resolved for that query. The 112 new height getters used 0.023 ms profiled self-time. Admission count is unchanged at 1068. `choices-profile.json` records the before-fix trace; this does not attribute the entire median difference to those lookups.

The affected visible100 case was then repeated against the baseline:

| Operation | Base median CPU ms | Final median CPU ms | Delta ms |
| --- | ---: | ---: | ---: |
| choices_cold | 26.381 | 25.175 | -1.206 |
| choices_warm | 0.076 | 0.088 | +0.012 |
| move | 13.304 | 14.830 | +1.526 |
| choices_after_move | 19.653 | 20.578 | +0.925 |
| open_door | 15.037 | 15.024 | -0.013 |
| close_door | 11.583 | 11.906 | +0.323 |

The repeated Move median rose 1.526 ms, with candidate samples 12.027–15.193 ms versus base 13.265–13.429 ms. Its component increase was native execution. The targeted Move profile retains 24 event stores, 897 private-attribute reads, two boundary contribution queries and one contact fold on both builds. The changed contact fold used 0.098 ms cumulative vs 0.089 ms base; affected-position and boundary queries did not grow. Whole profiled operation was 23.243 ms vs 24.143 ms base. This does not establish a repeatable 1.5 ms regression in the changed code; it also is not evidence of a speedup. All final lane ranges still overlap. The measured residual differences are recorded, not waived or erased. Separate memory-work performance gates remain unchanged.

`base.json` / `candidate.json` contain the initial nine samples per side; `final-visible.json` is after removing the redundant lookup. Profile totals include instrumentation overhead and are used for attribution, not the timing gate. No further broad timing run was started.

All 28 cost/profiling logs were read through a complete `LogEnd`, with no lost batch; see `logs-checked.json`.

The final default run identifies four failures in the existing all-door destruction fixture: it paired an EAST boundary with a SOUTH footprint pose. That one-cell fixture is now aligned to EAST for the finite wide door. The corrected destruction/bounded-content/support-membership batch passes **285 tests**. No production behavior was relaxed.
