# XYZ client follow-ups — 30 October 2026

Authorized scope: repair Wind Wall impact publication and finish Bridges42/43
appearance authoring from the client handoff `XYZ_BACKEND_FOLLOWUPS_2026-10-30.md`.
Hatch115 remains deferred. Wet runoff belongs to Factory. Broad performance
work remains stopped; preserve the completed flight correction.

1. Carry Wind Wall's fractional contact XY and the intersected height through
   native interception, event recording and player publication. Define units,
   preserve native interception eligibility, and disclose only a contact whose
   exact XYZ support is perceived. Update generated SDK/schema contracts.
2. Author the registered finite timber deck/girder and stone cuts using existing
   surface/item appearance and orientation fields. Keep the four physical bank
   owners, eight deck supports and open underside. No new assembly protocol,
   collision objects, copied artwork or changes to facing buildings.
3. Check public attack packets and replay at ground/upper floors, stacked XY and
   hidden contacts; keep native ordinary/large missile and near-miss coverage.
   Check both bridge materials and orientations, above/below traversal and
   published appearance. Deliver compact real recordings and a client handoff.
4. Human update: consumable coatings replace the previous coating family member.
   Reuse atomic condition replacement so refusal preserves the old contribution;
   preserve intrinsic properties and spell enchantments. Test Fire ↔ Lightning,
   actual hit damage and observer item effects, plus refused application/removal.
5. Run focused engine/publication/replay and SDK checks, review and commit.

Plan adherence is tracked by a read-only sub-agent. Anti-slop and anti-OOP
reviewers check the plan and final changes. Tests target observable output,
not private implementation. No broad timing rerun is requested or implied.

## Delivery qualification

Completed in the commit containing this document, on `feature/xyz3d` in the main
engine checkout. The final combined run passed **346 tests in 150.73 seconds**,
including the 19 new native/publication/worker cases, existing wall and bridge
movement checks, condition lifecycle, inventory actions, log/replay and Python
SDK tests. The TypeScript SDK build and **87 tests** passed. Both SDK decoders
accepted all **56 actual packet/sequence members** from the current recordings.
Protocol export reports 389 definitions and 1956 fields, player schema 26.
`git diff --check` passed. No full-suite or broad timing qualification is claimed.

The combined command was:

```bash
PYTHONPATH=.:sdk/python/src \
XYZ_CLIENT_RECORDINGS=.runtime/xyz-client-followups/recordings \
uv run --no-sync python -m pytest -q \
  tests/player/test_xyz_client_followups.py \
  tests/engine/test_remaining_walls.py tests/engine/test_xyz_content.py \
  tests/engine/test_xyz_supported_transfers.py tests/engine/test_static_architecture.py \
  tests/engine/test_condition_lifecycle.py tests/engine/test_condition_silent_removal.py \
  tests/player/test_tile_field_updates.py tests/player/test_game_log.py \
  tests/player/test_game_log_encoding.py tests/player/test_game_replay.py \
  tests/player/test_protocol_schema_review.py \
  tests/manual/test_131_inventory_use_actions_legacy_contract.py \
  tests/manual/test_134_stackable_usable_item_legacy_contract.py sdk/python/tests
(cd sdk/player-typescript && npm test)
```

Anti-OOP review accepted the existing prepared condition transaction, the
coating-family data declaration and the final item snapshot refresh at delayed
removal completion. The latter fixes an observed client fold bug: the old
removal's intermediate after-value had overwritten the new coating's effect
identity. The final folded item now retains exactly the native active owners.
Anti-slop review and the scope tracker found no blocking scope issue. Their
below-deck publication qualification is explicit in the client handoff.

Remaining client work: adopt schema 27 (see the [XYZ client handoff](../XYZ_CLIENT_HANDOFF_2026-10-29.md)), consume Wind Wall contact Z, bind the
finite bridge compositions and replay the delivered samples. Fresh observers
below a bridge still cannot receive central-span surface art from an unseen
upper floor; this delivery adds no underside perception. Hatch115 stays
deferred. Existing late-veto consumable charging stays unchanged. No Godot or
Factory files, artwork, or broader performance work changed.
