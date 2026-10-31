# M0 baseline and M1 key evidence

28 October 2026. Baseline `690559b93a`, frozen with `git archive` into
`.runtime/xyz-migration/base-690559b93a`. Source and uv environment are on the
WSL Linux filesystem, CPython 3.13, locked dependencies. Live player schema 24:
`90c4a0af83231e3c597d05f2574d3fa1e483746a4dfdc71701eedef39fddd41d`.
This is a baseline subset, not a completed XYZ performance gate.

## Measurements

| Lane | Baseline median | Initial max-minus-min variation |
| --- | ---: | ---: |
| Gallery Fireball, AI on, faction seat | 153.618 ms | 12.488 ms |
| Gallery first caster move | 35.199 ms | 2.081 ms |
| Choices miss / hit | 143.822 / 0.126 ms | 5.240 / 0.012 ms |
| Preview / command | 5.831 / 88.487 ms | 0.030 / 3.184 ms |
| AI complete turn | 403.635 ms | 35.703 ms |
| 400 traps, six observers, first native refresh | 187.092 ms | 9.778 ms |
| 400 traps, complete fixture CPU incl. logging drain | raw `traps-*.json` | imports excluded |
| Six-foot floor-openings, no stairs / connected | 0.104 / 0.107 ms | fresh answers, prepared scene |

Three samples per real-game lane are initial variability evidence. Preserve
paired fixed-input samples at each implementation gate. Candidate noise must
not increase its allowance: `recovery_timing` now uses baseline spread only.
Recheck ambiguous lanes in isolation; these samples are not a blanket allowance.
The full existing benchmark inventory remains required for affected/final gates.

`gallery.json` retains startup/setup, every operation phase, workload signatures,
all three samples and log status. Its five lanes are Fireball, caster steps,
Choices caster (miss/hit/Preview/command), room re-entry with door close/open,
and AI decision. `character-control.json` adds character-seat Choices with AI off.
All commands completed successfully. `objects.json` preserves the original
varying-seed run; **its across-round spread is not noise tolerance**.
`objects-fixed-seed.json` repeats seed 0 three times for that purpose. These
object/trap fixtures measure native arena operations and objective logging, not
seats. Gallery supplies actual session/seat coverage.

## Reproduction

Use the frozen source as cwd/PYTHONPATH, the prepared uv Python, `PYTHONHASHSEED=0`,
`DND_BUILD_REVISION=690559b93a`, and a disposable `DND_GAME_LOG_DIRECTORY`.

```sh
python -m devtools.performance.recovery_timing --source BASE --output OUT --rounds 3 --case fireball --case caster_steps --case choices_caster --case room_reentry --case ai_decision --seats faction --ai-side on
python -m devtools.performance.recovery_timing --source BASE --output CONTROL --rounds 3 --case choices_caster --seats character --ai-side off
python -m devtools.performance.hidden_objects_timing --counts 200 --factions six --rounds 3 --log-native --output OBJECTS
python -m devtools.performance.logging_cost --case traps --output TRAPS
```

Repeat the last command in three fresh processes. Fixed-seed objects use the
same module's public `sample(200, hidden, 'six', 0, log_native=True)` three times
per `hidden` value after normal content bootstrap; no fixture code is changed.

The new probe/key scripts run from this feature checkout:

```sh
uv run --no-sync python -m devtools.performance.xyz_probes --output PROBES
uv run --no-sync python -m devtools.performance.xyz_key_cost --output KEYS
```

`probes-six-feet.json` (kept untracked under `.runtime/xyz-evidence-untracked/`): 54 observers across frozen no-stairs/connected scenes,
40 alternating warm samples per eye height, complete changed-cell sets and
landmark lists. All 54 masks are unchanged at six feet. Ten named tests cover
five/ten-foot cliffs, wall/glass/door channels, closed deck, aligned holes and
adjacent sight below a cliff. All pass; no height-bounds fallback is justified.
Current profile audit confirms 137 props, all optical blockers at two steps and
no one-step optical blocker.

`key-cost.json`: 100 alternating samples of equal XY/XYZ key workloads, public
queue registration/lookup/removal and fresh native planar visibility followed by
support-table reads. The real kernel/read operation is 0.168 ms for both key
forms. Isolated dictionary operations add several microseconds per 1,600 keys;
tuple storage adds eight bytes each. Plain XYZ tuples are the initial choice,
subject to actual full-operation gates at M2. No compact IDs or layer slots added.

## Behavioral checks

Initial native Telekinesis landing, ordinary moving light, sensory origin,
sandbox and packed-contract batch: 121 passed. The sandbox default then changed
to six feet; its two historical four-foot corner/angle diagnostics now explicitly
request four feet, preserving those tests' geometry and expected outcomes.
The post-default sandbox/contract batch and editor production build pass.
No production native gameplay or live protocol has changed at M0/M1.
