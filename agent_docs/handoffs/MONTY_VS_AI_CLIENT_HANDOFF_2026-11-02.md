# Client handoff: Monty-vs-AI backend session (2 November)

- **Branch:** `feature/opus-monty-vs-ai`, merged into `features/astra-terrain`.
- **Protocol:** player schema **31**, unchanged from `TERRAIN_BRANCH_CLIENT_HANDOFF_2026-11-01.md`. Nothing to regenerate.
- **What changed:**
  - which walls a seat is sent;
  - the values (not the fields) of condition keys in choices;
  - one new authored encounter.

## 1. Upper-storey walls are published when seen from below

**Before.** A boundary on an upper storey was published only through its owner floor: the floor it stands on,
or the exterior-face rule (owner floor visible, far cell over air). From the ground you never see a tower's upper
floors, so the tower's upper walls never reached a ground seat.
- The engine's sight saw them, the seat's world lacked them.
- An attack at a creature behind them was offered, then cancelled at declaration with no reason.

**Now.** A boundary above Z 0 whose outer cell at its storey has no support (an upper storey's exterior wall, a
ledge's parapet) is seen through samples of its material, like the tall cliffs of the terrain handoff (section 4).
For the client:
- **A wall without its floor.** A seat can receive such a wall without ever receiving its owner floor. Draw it from
  its placement (`position`, `boundary_direction`, `base_height_steps` to `top_height_steps`). Do not wait for, or
  infer, the floor.
- **Outer face.** `observed_faces` lists the outer face when the seat sees a floor in the outer column below the
  wall's top. It also does so, as before, when the owner floor is visible. Often it is the only face listed.
- **The client's mirror of the face rule** must take the same extension. `presentation/world.gd`
  `residue_observed_faces` mirrors the backend's incident-support rule (owner support → opposite face; next cell at
  the same height → direction face). Over air that next cell is never a support, so add the backend's case:
  - the direction face is also observed when its next cell at the support's height has no tile;
  - and a floor in that next column below the wall's top is in `visible`.
  - Backend source: `dnd/player/world_publication.py` `observed_faces`.
- **The lining fallback should rarely fire now.** `presentation/wall_appearances.gd` `unobservable_faces` names an
  upper storey's exterior over open air as a face that cannot get its lining. Seen from below it now arrives with its
  `face_appearances`. The fallback stays for faces still out of sight.
- **From the inner side** (the side of its own floor) such a wall still arrives through that floor, as before.
- **Unchanged:** ordinary walls seen through their floors.
- **Inside as well as outside.** On the showdown 130 of 196 boundaries qualify, and about 210 of 260 on the XYZ
  building maps. Expect many more walls to arrive while a seat stands on the ground beside buildings.

## 2. Condition keys in choices are content ids

`target_effect_profile.branches[].condition_semantic_keys` and the self-setup `active_condition_semantic_keys` now
carry the ids conditions report as their semantic key:
- `condition.paralyzed`, `condition.spell.hold_person`, `condition.prone`, …
- before: legacy class paths such as `dnd.conditions.Paralyzed`.

Same fields, new values. They now match the `semantic_key` / `behavior_id` of the conditions the client already
receives on bodies. Two exceptions keep their old class-path keys (no content declaration): the Entangle and Black
Tentacles restraints. The client does not read these fields today (`git grep` of NDClientGodot at its HEAD), so
this is informational.

## 3. New authored content

`encounter.vertical_showdown` on `battlefield.vertical_showdown`: a party against a garrison on ledges and a tower.
- The authored catalog's content digest changes; refresh `authoring/server_ids.json` as for any new encounter.
- The client branch `opus/vertical-showdown` has its `tools/play.py` scenario from the paused showdown work.

## 4. Gameplay changes with no client work

- **Damage floor:** a damage or healing roll totals at least 0. An unarmed strike at Strength 6 rolling 1 used to
  crash the game.
- **Native AI:** prices falls and never takes a lethal one. After striking a creature that still stands it holds its
  place, unless its strongest attack lacked a target there. It explores where it has not been. It does not re-apply a
  condition a target already has.

## Acceptance

1. On the showdown, a party member on the ground sees the tower's upper walls and ledge parapets with their outer
   faces, without the floors behind them.
2. An attack at a creature behind those walls is no longer offered when the walls block it (no offered-then-cancelled
   action).
3. Choices still parse and display; condition keys compare equal to the conditions on bodies.
4. `encounter.vertical_showdown` loads after the catalog refresh.
