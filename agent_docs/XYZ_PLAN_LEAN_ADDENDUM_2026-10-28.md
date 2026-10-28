# XYZ decisions: lean scope, climbing and Telekinesis

28 October 2026. Supplements the earlier
[rule handoff](XYZ_PLAN_REVIEW_HANDOFF_2026-10-28.md) and is incorporated in the
[migration plan](plans/XYZ_GAME_MIGRATION_PLAN_2026-10-28.md) and
[exercise cases](plans/XYZ_GAME_FAILURE_CASES_2026-10-28.md).
Plan revision only; no production implementation.

**Later M3 clarification:** the human reaffirmed the shared 2D pass plus
precomputed height-limit table. That supersedes only this addendum's floor-gap
preference below. Six-foot centre-only samples, support-only actors and the
remaining lean scope still apply; see migration plan §4.2.

## Human decisions and relayed lean feedback

The human directly said to ignore climbing for now: ropes or wall ladders could
be a use-item interaction later, without a climbing animation. Current travel
uses stairs, height-checked jumps, support-to-support flight and falls. This
supersedes both earlier handoffs' statements that climbing remains open.

The final relayed Opus feedback asks for the leanest implementation:

- Use existing placement base/top heights to apply walls to their storey. No
  additional wall-height buckets, finite-interval ray machinery, parapet system
  or window-interval implementation.
- Prefer `2D + floor openings`. Try centre height bounds only if a named case
  fails, recording the case, result and cost. Six-foot centre-only sampling stays.
- Start with a plain Z → existing planar layer table. No mandatory compact
  level slots, >64-floor packing or sparse-distant-floor workload infrastructure.
  Additional derived packing needs a measured requirement in the chosen kernel.
- Reject occupied ground-height edits. No actor relocation/rekey or moving
  platform logic. Unoccupied edits retain the normal admission/event lifecycle.
- An AI with no known route keeps today's behavior: another target or hold.
  Do not add a new fallback solver.
- Flight cost, take-off/landing reactions and missing-support rejection are
  consequences of the decided single supported transfer, not new rule choices.
- Jump pads are two ordinary authored tiles, not a new system. Keep them for the
  exercise. Check vertical reach as well as XY using the decided support-distance
  and existing jump allowance, plus native passage/landing admission.

No actor air positions, new carrying/held-item behavior or climbing animation
requirement is introduced by ropes, jumps, flight or Telekinesis.

## Source checks relevant to the revision

The current authored profile check confirms the relayed wall-height finding:
solid architecture walls use the two-step (ten-foot) `DirectionalWall` profile.
Of 137 `WORLD_PROP_PROFILES`, the 11 with `blocks_optics=True` are two steps;
all 105 one-step profiles pass optics. Passive solid architecture uses two-step
bodies. See `dnd/items/environment.py`,
`dnd/content/items/environment_item_builders.py`,
`dnd/content/items/world_prop_builders.py` and
`dnd/content/items/passive_architecture_builders.py`.

This describes current authored content, not a permanent invariant for every
engine object or future profile. M0 needs a quick confirmation, not a broad new
low-wall project. The ten-foot rim matches a storey; a five-foot cliff example
is below the decided six-foot eye and should behave accordingly.

Telekinesis already uses supported endpoints and support-aware distances in
`dnd/spells/transmutation.py`: caster-to-target and caster-to-destination at most
60 feet, displacement at most 30 feet, visibility and clear transfer/landing.
It retains concentration/repeat-action ownership and distinct allied controlled
versus hostile impact behavior. Its `admit_airborne_transfer` helper name does
not imply an air destination or committed mid-air actor.

`tests/engine/test_telekinesis_landing.py` already checks changed support heights,
actual-drop damage and controlled allied landings. Preserve these behaviors and
extend the cases to actual stacked XYZ supports, ascent/descent, blocked or
missing landings, height limits, repeat actions and SDK selection. The existing
height tests are not evidence that the stacked-floor migration is implemented.

The human's current decisions are now settled. Implementation details are chosen
against these rules and measured cases, without reopening scope or inventing
additional spatial systems.
