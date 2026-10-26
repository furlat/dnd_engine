# Stage 2a: AI inputs, log readers and test disposition

Date: 2026-10-26. Source references below are to trusted base `f065ed5b03`.
Scope: preparation and shadow seats under the [memory and game-log plan](plans/MEMORY_AND_GAME_LOG_PLAN_2026-10-26.md).
The shadow seats do not change the AI's decision source or turn order. This document is an input census,
not qualification of stage 2b or later stages. Stage 1 measurements remain separate.

## Policy inputs

The active bundled policy is `dnd/ai/policies/basic.py`. Its candidate builder is at lines 402–452;
the metric computations and suppression rules are at 455–923. The custom tactical policy is already
authorized for deletion and does not justify additional inputs for the bundled policy.

| Input read by basic | Seat source or disposition |
| --- | --- |
| Active actor; round | `PlayerState.current_actor_uuid`, `round_number` (`facts.py:1562–1563`). |
| Actor HP, maximum HP, faction, dead, controlled, position, visible/remembered | `PlayerState.actors`, `viewing_audience` and senses. Apply the human's seat memory rule. The old `healing_blocked` read at `basic.py:575` is deleted by decision 4. |
| Current turn identity, for bounded per-turn policy memory | `basic.py:343` reads epoch `turn_execution_id`, falling back to round/turn index. The wire already carries `PlayerNode.turn_execution_id` (`facts.py:1032`), but the reference fold does not retain it (`reduction.py:563–567`). Retain the current disclosed identity during the stage 2b fold; do not read it from live engine context. |
| Action identity, affordability, costs, damage profile, fixed healing, setup/target/world profiles, spell metadata | Already on `PlayerAction`, which inherits `AvailableActionMetadata` (`choices.py:91`, `core/base_actions.py:2869–2999`). |
| Movement destination, normal/safe routes and costs, hazards, opportunity attacks | Already on `ChoiceBindingData` and its subject/position bindings (`choices.py:32–78`). Resolve response-local position/subject indexes. |
| Tags, semantic identity, guaranteed healing effects, setup benefit scores and active setup keys | Derivable from the public action metadata. `_semantic_input` (`action_semantics.py:1802–1969`) reads only that metadata. Its current annotation is `AvailableActionInfo`, but none of those reads requires its private execution template. |
| AoE affected creature identities | **Absent from Choices.** `_row_entity_facts` (`basic.py:524–539`) consumes `target.affected_entity_uuids`; damage/control and friendly-fire scores depend on them. These identities are already present in `PlayerSelectionPreview` (`choices.py:113–126`). The human accepted use of the same selection Preview call as an external seat. Its cost must be measured. |

The turn-memory row key and deterministic tie-break can be built from disclosed action/selection
identities. They do not require the old epoch's live execution-authority map.

The old AI calls `get_available_actions(..., legal_only=True)` (`decision_epoch.py:146–150`), while
seat discovery keeps unavailable rows and sets `include_aoe_preview=False` (`session.py:341`). Both
default to `target_filter="enemies"` (`actions_functional.py:275–294`). Filter unavailable menu rows
before scoring. AoE aim bindings are still supplied; the optional affected identities/positions are
deferred (`entity.py:6967–6992`, `7311–7334`). Do not restore eager private discovery under the AI.

The basic policy does **not** read epoch economy/capabilities, object/tile collections, combat logs,
damage affinities, creature type, concentration or effect protections. The live capability builder
(`decision_epoch.py:439–521`) is therefore not justified by missing basic-policy inputs. This does not
authorize deleting tests of the engine's underlying discovery/profile behavior.

## INTERNAL condition reads

The old actor projector copies every condition key (`knowledge_reduction.py:48–60`); seat bodies
filter INTERNAL memberships (`player/bodies.py:478–479`).

Basic reads condition keys only to suppress an already active setup (`basic.py:751–762`). Current
matching keys come from:

- `RecklessAttacking` (`action_semantics.py:1123–1125`);
- `DivineEminenceActive` and `LeadershipAura` (`monsters/traits.py:1315`, `1404`);
- `GreaterInvisibilityEffect` and `HasteEffect` (`items/consumables.py:910`, `1063`).

None is INTERNAL: their condition classes inherit the ordinary category, whose default is
`CONDITION` (`core/base_conditions.py:543–546`). No additional basic-policy loss was found.

The movement guard compares all condition names and keys (`movement_revalidation.py:163–176`),
so INTERNAL changes can currently stop movement. Removing that guard is already decision 2.
No special INTERNAL facts should be added to the AI seat.

## Readers of accumulated `PlayerState.combat_log_appends`

| Reader | Stage 2b change |
| --- | --- |
| `dnd/player/reduction.py:887–891` | Validate with next expected index; retain only the latest batch. |
| `tests/player/test_emitted_update_replica.py:105–106`, `223–225` | Check next index against projection and continuity within the latest batch, rather than treating the held tuple as all history. |
| `devtools/player_server_acceptance/replay.py:169` | Report the next index as the total standalone-entry count. Its transcript processing already reads each packet separately. |
| `devtools/performance/memory_owners.py:146–147` | Measure the retained batch and identify it as such. This tool was restored for stage 1; it is not a base production reader. |

Other source matches construct, pass through or inspect individual update batches. These include
`server/worker.py:220–228`, `player/application.py:166`, `player/recorded.py:26–42`, SDK contracts,
Gallery publication, acceptance transcript processing and sandbox packet consumers. They do not
require accumulated reducer history. No protocol field or packet payload needs changing.

## Test disposition for stage 2d

The plan's approximate file count is not an instruction to delete that number of files. Several
files with AI/subjective names also contain engine discovery, geometry, ownership and replay tests.
Use the following actual paths and preserve behavior coverage before removing old fixtures.

| File | Disposition |
| --- | --- |
| `tests/manual/test_40_unified_agent_protocol.py` | Delete with the explicitly rejected observation protocol. |
| `tests/ai/test_custom_tactical_policy.py` | Delete with `custom_ai/tactical`. |
| `tests/manual/test_50_movement_revalidation.py` | Delete with the AI-only movement continuation guard and its hooks. |
| `tests/ai/test_event_knowledge.py` | Delete old reducer/projector/guard fixtures. First port doorway memory, reacquisition, shared observers and camouflaged-door scenarios to seat facts. Drop obsolete resistance/healing-blocked leaks and the old memory rule assertions. |
| `tests/ai/test_affordance_transport.py` | Delete if old epoch transport is removed; Choices owns the surviving public selection contract. |
| `tests/ai/test_decision_epoch_values.py` | Retire old epoch projection tests if that contract is removed; preserve public outcome and route-exposure value checks through Choices. |
| `tests/ai/test_authored_action_semantics.py` | Adapt to public metadata if semantic derivation remains; otherwise preserve the behavior-relevant meaning checks on new candidate scoring. |
| `tests/manual/test_42_action_semantics.py` | Same decision as semantic derivation. Remove obsolete epoch transport/validation tests, not underlying authored metadata coverage by accident. |
| `tests/manual/test_42_action_semantics_hashing.py` | Keep only if the semantic hashing code remains; otherwise delete with it. |
| `tests/manual/test_31_subjective_runtime_epochs.py` | **Mixed: do not delete whole.** Retire old epoch binding/cache/factoring assertions. Keep native AoE, movement, jump, visibility and profile behavior, porting the checks that currently pass through an epoch. Native discovery examples begin at lines 1017, 1028, 1038, 1060, 1138, 1154, 1178 and 1202. |
| `tests/manual/test_43_ai_runtime_performance.py` | **Mixed: do not delete whole.** Remove obsolete tile-projector cases at 241/267 and epoch representation cases at 325–449 when their code goes. Keep event callbacks, FOV/geometry, Fireball roll evidence and movement/path-cache behavior. |
| `tests/ai/test_basic_policy.py` | Rewrite its scenarios using PlayerState and public menu/preview data. Preserve recovery, stable scoring, useful attacks, setup suppression, movement progress and concentration behavior. |
| `tests/manual/test_151_native_ai_execution.py` | Rewrite native execution/assignment scenarios onto sessions and seat commands. Remove forgery checks specific to obsolete epoch-authority objects; retain exact-selection rejection and memory isolation behavior. |
| `tests/ai/support.py`, `tests/ai/test_finite_horizon_gameplay.py` | Give the fixture a session and capture every boundary; preserve the finite decision-budget case. |
| `tests/engine/test_chain_lightning_selection.py` | Preserve native cases; port the AI branch-selection check at line 143 onto public selections/previews. |
| `tests/engine/test_entity_destination_selection.py` | Preserve native landing/cost cases; port the AI selection check at line 60. |
| `tests/engine/test_recorded_world_facts.py` | Preserve native saved-world, door and hazard behavior. Replace observation-type/projector oracles with seat/world facts; lines 83/103 already test native world reconstruction directly. |
| `tests/engine/test_bg3_spell_integrated_encounter.py` | Preserve behavior; replace the knowledge-system summoning fixture with session composition. |
| `tests/engine/test_summoning_lifecycle.py` | Preserve lifecycle, control-loss and rebind cases; replace old knowledge-owner wiring. |
| `tests/engine/test_summoning_autonomous_turns.py` | Preserve attacks and hostile control-loss behavior using the caster's seat and the freshly opened hostile seat. |
| `tests/engine/test_summon_controller_ownership.py` | Preserve ownership/admission/revocation cases. Replace the old independent AI summon expectation at line 73 with shared caster control; replace stale AIKnowledge admission failures with real new-seat admission failures. |
| `tests/engine/test_summon_caster_defeat.py` | Preserve all defeat/cleanup cases and adjust controller ownership assertions to the chosen model. |
| `tests/architecture/test_ai_import_direction.py` | Update/preserve import and shared-command boundaries; add the agreed transitive data-import check. |

Keep `tests/ai/test_instrumentation.py`, `test_policy_registry.py` and `test_policy_specification.py`
unless the implementation actually removes the code each covers. Keep the native controller boundary
tests in `tests/manual/test_24_built_in_controllers.py`, the combat-log tests in
`test_28_subjective_observation_stream.py`, and the event batching tests in
`test_36_seamless_subjective_runtime.py`; their names do not make them old knowledge-path tests.

## Shadow acceptance and timing

`tests/player/test_ai_shadow_seats.py` opens the same audience as an AI shadow and an external mirror.
It compares their folded state after startup, damage, movement and controller boundaries, including
sheets and content; it also checks that worker publications contain external seats only. The live AI
still reads its old knowledge path. The existing full-capture oracle is retained for every projection,
while its returned-packet comparisons are limited to external seats.

Validation on 26 October: 28 distinct cases passed across the shadow, foreign-sensory, application,
emitted-replica, summon-audience, startup-disclosure and HUD-operation files. The standalone-log fixture
initially used an original AI observer as a fabricated temporary member. It now creates an unowned
temporary body, preserving its exact expected log and leaving shadow capture active. The shadow and
summon-audience rerun passed 11 cases in 5.05 s; the first shadow/foreign-sensory run passed 11 in 10.72 s.
Tests used `UV_PROJECT_ENVIRONMENT="$HOME/.cache/dnd-engine/venv" uv run --no-sync python -m pytest`;
sources were under `/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`, with dependencies on the Linux filesystem.

### Comparison at actual AI decisions

`devtools/performance/memory_ai_inputs.py` temporarily observes the existing
`SubjectiveAIStateProjector.project_decision` call. At each actual policy decision it saves the old AI's
and matching shadow seat's active actor, round, actor identities/names, HP/maxHP/temporary HP, faction,
control, death state, position, contact state, semantic condition keys and healing flag. Each difference
has its factual values, actor name and field path. Unknown differences remain `unexpected` in the report;
they do not fail an all-input equality gate.

A turn-start classification requires more than a pending turn-start event: the tool copies that
`AudienceRuntime` and catches it up using the existing capture and reducer over the already completed
roots. Only a field that then matches the old AI is attributed to delayed capture. The copy never replaces
the live seat, calls no session operation/publisher, and verifies the native cursor is unchanged. INTERNAL
classification checks actual recorded condition categories. Missing seats are classified as pending stage
2c only when the recorded actor has a summon origin.

Executed on 26 October:

```sh
UV_PROJECT_ENVIRONMENT="$HOME/.cache/dnd-engine/venv" uv run --no-sync python -m devtools.performance.memory_ai_inputs \
  --scenario expiring_dodge --boundaries 24 --seed 0 \
  --output .runtime/memory-game-log/stage2a-inputs-expiring-dodge.json
```

The small real skirmish ran 14 AI decisions over rounds 1–3: four first decisions of turns and ten
post-action decisions. Both goblins began with a one-round Dodge condition. The report found:

- six uncaptured turn-start differences: four active-actor changes and the two Dodge expirations;
- 24 condition-key differences consisting only of filtered INTERNAL markers;
- 56 already accepted healing-flag omissions (four known actors across 14 decisions);
- **zero unexpected differences** in this run.

The full per-decision facts and pending-event evidence are in the ignored JSON path above. This does not
claim runtime coverage of every hidden-contact or summon-control scenario. Those known differences remain
listed in the census, and stage 2c is still required. It is not a performance measurement.

`tests/player/test_ai_input_diagnostic.py` passed two cases (10.65 s): a real decision run verifies the
expired condition is identified, and planted HP/condition differences verify that an unrelated mismatch
is not mislabeled as a turn-start or INTERNAL difference. No policy or production code changed for this
diagnostic.

Shadow timing is separate from the stage 1 baseline and is not run concurrently with it. From the
repository root, after baseline measurement finishes:

```sh
UV_PROJECT_ENVIRONMENT="$HOME/.cache/dnd-engine/venv" uv run --no-sync python -m devtools.performance.recovery_timing \
  --base .runtime/memory-game-log/trusted-base --source . \
  --output .runtime/memory-game-log/stage2a-shadow --rounds 3 \
  --case caster_steps --case fireball --case ai_decision --seats faction character --ai-side on
```

The parent stage runner owns the final timing selection and records. Until those results are recorded,
the shadow cost is unqualified.
Known accepted input changes and the Preview decision do not waive a timing regression.
