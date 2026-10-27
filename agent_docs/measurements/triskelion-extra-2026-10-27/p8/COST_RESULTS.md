# P8 cost and cleanup evidence — 28 October 2026

Production source: `6735f041e5`. The subsequent qualification commit changes the
active probe's warm-up and these records only. The baseline is `2ec064c4cf`.
The inactive fixture is unchanged. Both sides use real seat publication,
encoding and always-on game logging; fixture totals include log drain.

No tests ran alongside these probes. Unrelated Blender rendering and desktop Git
work were present, so wall-time improvements are not attributed to code changes.
Baseline repetitions 2/3 are compared with all three candidate repetitions; the
first baseline repetition overlapped tests. Candidate `-dirty` metadata reflects
pending documentation; `unknown` is the existing Git metadata timeout. Startup
wall time is particularly sensitive to that lookup and is not an optimization claim.

## Inactive content

All 18 request CPU medians are below baseline. Whole-fixture CPU is also below
baseline in all three cases. No inactive-content regression was observed in this
sample; these figures do not close the separate memory-work performance gates.

| Case | Operation | Base CPU ms | Candidate CPU ms | Base wall ms | Candidate wall ms |
| --- | --- | ---: | ---: | ---: | ---: |
| remote-100 | choices_cold | 27.062 | 19.360 | 24.623 | 17.351 |
| remote-100 | choices_warm | 0.209 | 0.082 | 0.209 | 0.083 |
| remote-100 | move | 19.519 | 13.669 | 19.358 | 13.388 |
| remote-100 | choices_after_move | 22.966 | 13.275 | 22.452 | 12.965 |
| remote-100 | open_door | 21.754 | 14.077 | 21.713 | 14.023 |
| remote-100 | close_door | 14.282 | 10.692 | 13.814 | 10.305 |
| remote-100 | whole_fixture | 646.156 | 524.138 | 4643.286 | 3058.454 |
| remote-100 | startup | 302.615 | 276.594 | 4201.067 | 2709.819 |
| sparse | choices_cold | 19.140 | 17.522 | 18.539 | 16.998 |
| sparse | choices_warm | 0.079 | 0.060 | 0.079 | 0.061 |
| sparse | move | 12.791 | 11.329 | 12.622 | 11.164 |
| sparse | choices_after_move | 16.501 | 13.342 | 16.112 | 12.981 |
| sparse | open_door | 15.804 | 12.465 | 15.316 | 12.255 |
| sparse | close_door | 12.265 | 10.841 | 11.734 | 10.555 |
| sparse | whole_fixture | 425.740 | 378.070 | 5016.353 | 3296.674 |
| sparse | startup | 284.140 | 259.466 | 4769.692 | 3074.977 |
| visible-100 | choices_cold | 26.576 | 25.027 | 24.331 | 22.047 |
| visible-100 | choices_warm | 0.094 | 0.070 | 0.094 | 0.071 |
| visible-100 | move | 13.433 | 13.124 | 13.285 | 12.968 |
| visible-100 | choices_after_move | 21.579 | 20.043 | 21.064 | 19.774 |
| visible-100 | open_door | 16.044 | 13.975 | 15.753 | 13.957 |
| visible-100 | close_door | 12.776 | 11.004 | 12.263 | 10.590 |
| visible-100 | whole_fixture | 735.499 | 664.521 | 4752.814 | 3565.665 |
| visible-100 | startup | 299.266 | 258.308 | 4215.780 | 3065.566 |

## Active content

The chain probe uses three warm-up cycles followed by ten measured Bind/Release
cycles, real player-facing choices, publication, encoding and log writes. Each
released phase has the same 161 registered objects, 262 owned values, 18 handlers
and zero spatial handlers. Its bound condition is gone and the fixture is free.
The initial target is incapacitated, so this lane does not time contested rolls;
native behavior tests cover the contested/escape rules.

The first glass probe failed its count-equality assertion. Diagnostics showed two
Walking Cost values created on the receiving tiles, plus one NumericalModifier
removed as action costs changed from chains to movement. This is the existing
`Tile.edit_movement_cost` lifetime: once promoted, each tile retains its value until
tile disposal. There was no gameplay change to make this assertion pass. The probe
now warms the complete glass/movement/clear cycle before comparing matching phases.
The next cycle starts and ends at 160 registered objects, 264 values, 18 handlers and
zero spatial handlers, with no added values or removed objects. Glass costs 10 ft
per destination step, cleared floor 5 ft, and HP is unchanged.

| Operation | Samples | Median CPU ms | Median wall ms |
| --- | ---: | ---: | ---: |
| Bind with chains | 10 | 26.448 | 25.697 |
| Release chains | 10 | 24.596 | 23.935 |
| cleared_choices | 3 | 20.897 | 20.638 |
| cleared_move | 3 | 12.946 | 12.967 |
| cleared_return | 3 | 14.650 | 13.957 |
| glass_choices | 3 | 22.025 | 21.450 |
| glass_move | 3 | 13.123 | 13.144 |
| glass_return | 3 | 13.934 | 13.475 |

Glass Move totals have overlapping CPU ranges: 13.078–14.327ms against
12.945–13.608ms after removal. Choices also overlap: 21.214–22.868ms against
20.696–22.287ms. The small median increments are recorded, not declared a speedup.
Component measurements are in `active-final.json`; native Move medians are 5.937 ms
with glass and 5.784 ms clear, while seat publication is 3.552 / 3.508 ms. The Choices
increment is in discovery/response; seat encoding remains about 1.15–1.17ms.

The active log is complete at604, 189 bytes. All nine inactive logs and the active
log were read through their final LogEnd record. SDK/publication evidence is
separate: 114 Python and 86 TypeScript checks, plus both decoders accepting all 148
actual packets from 11 final worker journals. Worker fixtures assert reconnect and
cold disk-only replay, including hidden connector and chain attachment disclosure.
