# XYZ client follow-ups — backend delivery, 30 October 2026

This delivery addresses Wind Wall publication, Bridges42/43 appearance selection
and the human's added consumable-coating replacement rule. Hatch115 stays
deferred; wet runoff belongs to Factory. No Godot files or artwork were changed.
The broader XYZ timing work remains stopped.

## Wind Wall and contract admission

`AttackFact.projectile_deflection_position` is now `[fractional_x, fractional_y,
intercepted_z_band]`, or absent. All components use five-foot grid units; Z is an
integer **support/physical band**, not feet and not an interpolated projectile
altitude. It is selected inside the native contact calculation. The existing
conservative endpoint-height-band interception rule remains; this is not a new
3D ray solver. Fractional XY is preserved. Publication rounds only XY and checks
that exact XYZ support against the perceived wall and visible cells. Seeing the
same XY on another floor does not disclose the contact.

Client: use this contact's Z instead of the victim's elevation, retaining the
normal visual treatment of a projectile relative to its support anchor. Do not
append zero or substitute a target floor. Ground and upper-floor recordings,
plus a hidden upper contact, are included below.

Admission changes: **player schema 26**, protocol version remains 1. Both SDKs
and the protocol schema/identity are regenerated. Private `RecordedSequence`
is version **9**, public saved `PlayerSequence` is **11**, objective `LogHeader`
is **3**. Earlier recordings must use their recorded code revision/dependencies;
there is no implicit upgrade of old two-component contact points.

## Bridges42/43

The reusable `bridge_deck_surface(material, cell, quarter_turns)` authors eight
finite surface selectors per material. The separate `build_xyz_bridge` fixture
uses them and accepts all four cardinal orientations. Cell index is `2*x + y`
for local `(0,0), (0,1), …, (3,1)`; local +X is the crossing direction.

The complete mapping is [bridge-compositions.json](xyz-client-followups-2026-10-30/bridge-compositions.json).
It is client authoring input, not a new runtime protocol or collision registry:

| Existing field | Selection and placement |
| --- | --- |
| `TileSurface.appearance.appearance_key` | `triskelion.entrance.timber-bridge-cell-0` through `-7`, or `stone-bridge-cell-0` through `-7` |
| `appearance.quarter_turns` | East 0, north 1, west 2, south 3; rotate all visual members together |
| Timber surface members | `timber-deck-((x+y)%2)` at deck Z; `girders-cell-(2*x+y)` at deck Z−0.4 |
| Stone surface member | `stone-cell-(2*x+y)` at deck Z−2; this full cut includes its stone bank at end cells |
| Timber bank `visual_item_name` | `triskelion.entrance.timber-abutment`; existing near/far inward facing is retained |
| Stone bank `visual_item_name` | Exact `stone-cell-0`, `-1`, `-6`, `-7`; orientation is the assembly orientation, because these are already distinct finite cuts |

All abbreviated art IDs above start with `triskelion.entrance.`. No obsolete
`stone-abutment` or `stone-deck` resource is requested. Native geometry remains
four bank bodies, eight deck supports and an open central underside. Fractional
girder offsets are artwork only. The facing-buildings map is unchanged.

Client: bind those surface compositions and bank art. When a stone bank and
upper surface both select the same cut, render one instance for the same art ID,
world XYZ anchor and orientation; retain it while either source is known under
the client's existing visibility/remembered-world policy. Avoid a generic floor
sprite over the selected finite deck.

Visibility limit: a fresh observer below the deck receives the visible bank
objects, including their exact art selections. It does **not** receive upper
surface selectors for the central span/girders while those supports are hidden.
Those selectors are available after observing the upper floor. This delivery
does not add underside-surface perception or disclose an unseen floor; complete
fresh-below rendering of the central span remains a separate publication gap.

## Coating replacement

Applying a consumable coating replaces the existing consumable coating on that
weapon. The six existing fire/lightning/timed/concentration/poison coating
definitions declare that replacement family as data. The ordinary prepared
condition transaction admits the new effect and old removal before committing.
If either admission is refused, the old coating remains. Existing use-action
cost timing is unchanged: a late condition veto can still consume the new dose.
Successful replacement retires the previous damage contribution, handlers and
duration ownership, and publishes the updated item effects. Unrelated intrinsic
properties and spell enchantments are not replacement candidates.

Client: consume the new item-effects membership normally. Retire the old visual
when its effect UUID disappears. No simultaneous coating material composition
or Factory work is needed. The old Studio recording remains historical evidence.

## Evidence and reproduction

The focused tests in `tests/player/test_xyz_client_followups.py` execute native
attacks/coating actions and exercise serialized player capture/replay. Bridge
worker cases additionally exercise real seat publication, spool reconnect and
objective-log replay. They cover both materials, all four rotations in native
publication, and actors on stacked supports. Coating cases cover both orders,
actual hit damage, a foreign witness's item effects and application/removal vetoes
with Magic Weapon retained.

Selected recordings live beside the composition mapping:

- `wind-z0-visible.player.json`, `wind-z2-visible.player.json` and
  `wind-z2-hidden.player.json`: fractional contact X=10.5, with exact-floor
  disclosure or suppression. These are unaltered `PlayerSequence` payloads
  (initialization plus lineages), not Studio journal envelopes.
- `coating-lightning-to-fire-accepted.player.json` and
  `coating-fire-to-lightning-accepted.player.json`: the real replacement and
  following hit, observed by a witness. Same `PlayerSequence` format.
- The bridge worker journals (`bridge-timber.journal.json`, `bridge-stone.journal.json`) are no longer kept in
  git; regenerate them with the command below. The schema-27 SDK matches are in
  [xyz-schema-27](xyz-schema-27/sdk-matches-2026-10-31.tar.gz).

Full native captures, all refusal/rotation variants and uncompressed worker
journal arrays are available locally under
`.runtime/xyz-client-followups/recordings/`; regenerate them with:

```bash
XYZ_CLIENT_RECORDINGS=.runtime/xyz-client-followups/recordings \
PYTHONPATH=. uv run --no-sync python -m pytest -q tests/player/test_xyz_client_followups.py
```

The worker files `bridge-timber.journal.json` and `bridge-stone.journal.json`
contain actual `InitializationResponse`/`PlayerOperation` records, in order,
for both audience IDs. Split by `cursor.audience_id` and retain `cursor.sequence`
when importing into a client journal.

Validation: **346 focused tests passed**, including the 19 new cases and Python
SDK checks; TypeScript build and **87 tests passed**. Both SDK decoders accepted
all 56 current recorded packet/sequence members. Exact scope and commands are in
[the plan](plans/XYZ_CLIENT_FOLLOWUPS_2026-10-30.md#delivery-qualification). No full
default suite or broad timing qualification is claimed for this delivery.
