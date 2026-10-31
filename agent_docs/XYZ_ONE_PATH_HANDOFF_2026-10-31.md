# XYZ one path: handoff for review (31 October, evening)

Branch `feature/opus-ishatmyself`, commits `87a7ccb43` to `029d0b61e` after the [full scan](XYZ_FULL_SCAN_2026-10-31.md)
(reviewed up to `689a6c0f4` and the uncommitted frames). Numbers, ledger and open items: [status](XYZ_STATUS_2026-10-30.md),
section "Full-scan follow-up". Plan: [one path](plans/XYZ_ONE_PATH_PLAN_2026-10-31.md).

## What changed

| Area | Now | Commit |
| --- | --- | --- |
| Line store layout | per band and cell 18 slots: the entry bit of each ENTRY_STEPS step, then the stop of the cell that step leaves; row stride the height rounded to 32 | `d4f3b09fb`, `72d23fa38` |
| `lines_clear` | every line of every origin read in one pass: origin cell + kept store code + band (`step_bands`); no per-origin frames, no origin loop | `d4f3b09fb` |
| Centre stops | the stop of cell k is read through step k + 1's code at the band of cell k's centre (no exclusion mask, one code table) | `3c18cf9ec` |
| Kept tables | route geometry and store codes zero-allocated, filled by bands of radius up to the largest reach asked; one code table per store stride | `d4f3b09fb`, `cf4afff0f` |
| `step_bands` | crossing lines sorted by boundaries crossed; each pass a leading slice | `fa620e48b` |
| Senses lines | `frame_routes` (frame cells from the kept geometry); `_route_lines` dense rows, one OR-reduce; `_frame_lines` the same rows | `1eb41f062`, `cf4afff0f` |
| Cloud surfaces | grant: `lines_clear` to the sphere's top over the cell; lower planes: the store's band words (`_edge_tops`, `_shadow_planes`), runs starting above the eye make none | `fd2fdfcf9`, `d4f3b09fb`, `36059a4d6` |
| Line-store notes | none without a store; covered boxes merge | `fd2fdfcf9` |
| Walking extent | grows only by stair legs a walker takes (`_walking_legs`), by the budget left | `fd2fdfcf9` |
| Route positions | one array decoder; paths decoded by plane `divmod` | `fd2fdfcf9`, `d4f3b09fb` |
| Body lines | one store of the barriers' edges in every occupied band, one `lines_clear` call | `fa620e48b`, `aa333861f` |

## Checks to repeat

- The full scan's reproductions (`/tmp/xyz_review4_checks.py cloud|dirty|extent`, `/tmp/xyz_review4_mapping_bench.py`)
  and the three from the evening note: doors 40 ft overhead (`test_doors_on_a_storey_overhead_leave_a_cloud_top_below_them_seen`),
  first sight query cost (radius 10: 4.6 ms CPU, +11 MB), menu paths (144 paths 0.154 ms, base 0.103).
- `tests/engine/test_line_oracle.py` (the scalar oracle) and the focused XYZ batch.
- G3: `test_a_cresset_by_a_hole_lights_what_its_flame_sees`; light footprint parity script in the status (824 cases, 0 differences).

## Open, recorded in the status

- Flight's body-barrier collection per take-off (flight 60 ft lane +54% on `fa620e48b`): a kept store cannot answer
  subjective queries without a second path.
- `_walk_line` per-pair access reads (reach, shots): the same route geometry and corner rule, per access predicates.
- Long reach (80 cells): two reads per step, about 1.5 times base per origin; game reaches at par or faster.
- Round step zones / turn start / room re-entry: workload differences traced, accepted in the harness.
