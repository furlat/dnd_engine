# M3 — Native layered sight, light and seat settlement

> Historical evidence. Qualification claims below were reopened by the 29 October review. See [current repairs](../../../XYZ_REVIEW_REPAIRS_2026-10-29.md). Superseded one-off runners, source patches, profiler dumps and recording tarballs remain recoverable from commit `59991d590f`; current maintained drivers live in `devtools/performance/` and `devtools/player_server_acceptance/`.

28 October 2026. Production baseline `690559b93a`; M2 checkpoint `ab8b256994`.
Native integration is shared XY traversal plus the human-confirmed precomputed
centre height coefficients. Six-foot receivers; fixed emitters retain their
heights. No runtime angle/ray solver or corner retries.

## Correctness and retained state

The 97-check native batch passes. The subsequent 38-check sensory/support/fold
batch adds cold geometry/illumination comparisons, including moving/toggling
lights, intermediate doors, holes, material changes, effect removal, and retired
planes. Cold checks clear FOV and prepared geometry, re-read transit owners,
reconstruct ordinary illumination and emitter slot words, and re-register the
observer. They compare illumination contributions, resolved light, footprints,
slot words, subjective snapshots and serialized-event folds. No cold diagnostic
runs in normal settlement or in timings.

The independent finite-face reference agrees on floor intersections in closed,
aligned-hole and staggered-hole fixtures; this is not evidence that the chosen
2D wall approximation equals arbitrary 3D geometry. Declared low and carried
six-foot emitters have distinct, tested height coefficients. Water/glass support
opacity and unchanged flat routing are separate facts.

`gallery-seat-oracle.json` records 12 room/movement/door operations, live-seat
versus reference-fold equality, zero differences. This correctness run is not a
timing sample. SDKs and the playable catalog remain M4 work.

`native-table.json`: 29 probes, 1,382 supports and 256 boundaries. Median fresh
prepared solve **0.149 ms**; median cold preparation + solve **1.577 ms**. The
single-origin snapshots retain about 222 KB of NumPy data; the full-scene snapshot
is 448,500 bytes with eight height coefficients. These are prepared-array bytes,
not a claim about total process memory. Clear/reset release the snapshot; the
occupied-scene reset also releases the old GridMap (weak-reference check).
Last-upper-support retirement returns to flat dispatch with zero prepared bytes.

`native-settlement.json` reports the distinct domain workload with 29 actors,
one carried emitter and a mutable upper door; it is not an SDK game. Initial
all-observer refresh is 476.9 ms. An unchanged repeat is 71.4 ms; a repeat after
floor editing is 384.9 ms because navigation is invalidated. Actor/light mutations
are about 29–31 ms; door changes 45–47 ms; floor changes 37 ms. Profile attribution
in `native-refresh-attribution.json` puts most cold refresh work in native
navigation (878 of 1191 profiled milliseconds), not the table. Full stacked
navigation scaling still belongs to M4/M8; no whole-game 0.149 ms claim is made.
The original script called all repeats steady; the retained report corrects
those labels without changing raw times.

## Flat timing gate and failures retained

Source snapshots are local frozen overlays: `m3-sight01` before the table switch,
`m3-table02` with table/cache integration, and `m3-table03` adding the unchanged-row
contact shortcut. Table changes do not execute on the flat kernel. Later edits
add only diagnostics/tests/documentation. CPython 3.13, WSL Linux source tree,
interleaved source processes, logging enabled; Gallery UUID seed 20261028.

- `gallery-room-first.json`: all 12 room/movement/door timings pass baseline
  spread. `gallery-controls-first.json`: AI, movement and Fireball pass; Choices
  miss and command initially fail (+16.5 and +15.3 ms).
- Profiles found no consistent added hot path in those two Gallery operations.
  `choices-cpu-repeat.json` / `choices-cpu-summary.json` preserve a base/M2/M3
  three-source repeat. All four operation comparisons pass: miss +1.47 ms within
  8.92 ms baseline spread; command -1.65 ms. The added CPU wrapper includes
  schema bookkeeping outside `total_ms`: its absolute CPU is **not** the CPU span
  of `total_ms`, and only equal wrapper spans are compared.
- The Choices workload has one intentional rule difference: base has 660 target
  rows, M2/M3 658, all with 125 action rows in the timing fixture. The separate
  causal capture has 115 action rows in all three sources (the same 660/658
  target counts); it is not the timed fixture. `choices-target-difference.json`
  identifies two old jumps through a movement-blocking statue; removing that
  statue restores both. Base used propagation, the approved transfer uses BODY.
  M2 and M3 normalized Choices match. Base is not labelled an identical target
  workload, and this is not attributed to sight/perception.
- `dense-first-*`: 21/23 pass, including all 400-trap rows and whole process/main
  CPU. Plain steady refresh fails (+1.27 ms); hidden listing misses by 0.02 ms
  beyond baseline spread. Profiles retain the actual call attribution.
- The exact unchanged-row shortcut avoids re-sorting equal contact tables.
  `objects-after-row-shortcut-*`: steady refresh 23.53 vs 23.65 ms; hidden listing
  17.19 vs 17.38 ms. Other rows pass except plain listing, +0.448 ms against
  0.399 ms spread. That failure remains in the report.
- `listing-isolated-repeat.json` narrows that listing to the same populated world:
  first-call medians 21.90/22.33 ms (base/new), within 1.15 ms baseline spread;
  main CPU 22.12/22.18 ms. Twenty repeated listings per source/sample give medians
  19.30/19.11 ms and main CPU 19.32/19.01 ms. First calls are kept separately from
  repeated calls. The profiles and focused repeat find no repeatable excess
  beyond measured baseline variation; no candidate spread or timing waiver is
  used.

This closes M3's affected flat gate and named sensory cases. It does not close
M4–M8, SDK/client delivery, full default tests, whole-game memory/replay, or final
stacked scaling. The user's zero-flat-regression requirement remains in force.
