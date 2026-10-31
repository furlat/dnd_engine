# XYZ one path: client handoff (31 October)

Backend branch **`feature/opus-ishatmyself`** (on top of `feature/opus-xyz` at `a6a84cd14`, the base of the
[29 October client handoff](XYZ_CLIENT_HANDOFF_2026-10-29.md)). Repository:
`/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`. Godot has not been edited.

This branch rebuilt how the backend answers its XYZ questions (sight, light, spell effects, flights and pushes,
walking, senses, cloud surfaces): one implementation each, faster than before. **The client contract did not
change.** No field, enum, packet or fold rule is added, removed or reinterpreted; the SDKs are untouched.

## Contract

| Contract | Version |
| --- | --- |
| Transport protocol | 1 |
| Player schema | 27 (unchanged) |
| Schema digest | `8acae594baabca0058775231cc4c9a9b8da179313dab72a48e229b2748f4d865` (unchanged) |
| PlayerSequence archive | 12 |

Nothing under `sdk/`, `server/`, `dnd/player/` or `dnd/types/` changed since `a6a84cd14`. A client built for the
29 October handoff connects and folds as before.

**Evidence.** The client follow-up recordings (`tests/player/test_xyz_client_followups.py`: wind visibility on two
floors, weapon coatings, every bridge orientation and material, 28 `PlayerSequence` files) were regenerated on this
branch and on the base with the same seeded identities: **all 28 are byte-identical**. The backend's internal
captures differ only by timestamps and an internal movement field (`SpatialChangeEvent.trajectory`, not in the
player schema). Full backend suite on this branch: 8,443 passed, 0 failed.

## What a seat may see differently

All of these arrive through existing fields; the client renders what it receives.

- **Cloud upper surfaces** (`VolumeSurfaceSight.lower_height_planes`, same shape):
  - A cell's surface is granted when the line from the observer's eye (its 6 ft sample) to the top of the sphere
    over that cell is clear by the same rule as sight: walls, centres and floors in the bands it passes. A single
    roof tile over the observer no longer hides a distant cloud; a roof over the whole way still does.
  - Lower planes: each blocking edge between observer and cell gives the plane through the eye and that edge's top.
    Tops now come from the same blocking data as sight, so **spell walls (Wall of Stone, Wall of Ice, Wall of
    Force) cast lower planes like doors and walls**, a wall section with its top destroyed casts a lower one, and a
    door or wall standing from above the eye (on a storey overhead) casts none.
  - Client: no code change; expect upper surfaces behind spell walls and under single overhead tiles where none
    came before, and none hidden by doors on an upper storey.
  - Limitation: a cell whose cloud top is hidden (by a ceiling) is not granted, even where a lower part of the cloud
    would show under that ceiling.
- **Flight and jump Choices**: the rule of the 30 October correction stands: a landing is offered when the
  creature can see it, there is no see-through barrier (glass, force wall) across the body's path at the height it
  is carried, and it has the movement. Solid walls and doors count through sight. A push (no sight line) is
  stopped by any barrier at body height.
- **Hazards on moves**: a teleport (Misty Step, Dimension Door, portals) touches hazards only where it lands. A
  flight through residual cold air (a broken Wall of Ice) is hurt only where its body passes, in the band it is
  carried: a low flight through the 10-ft cold air is hurt, a high one is not.
- **Area spells and objects**: a blast touches the objects in its cells' storey (the support's level and the one
  above) on every map, flat or stacked; a prop raised above that storey is not touched.
- **Walking**: stairs that are disabled or need an action never widen a walker's options. Route costs count whole
  units per cell and stair legs their exact feet. Between routes of equal cost the one offered can differ from
  before.
- **Perception timing**: in a few traced cases a distant creature perceives a moving torch one step longer or
  shorter, so an operation can carry a handful more or fewer sensory updates (Gallery: 3 more at a turn start, 8
  in an AI turn, 10 over a walk around a corner); an AI
  creature may pick a neighbouring destination of equal value. Each update folds as before.
- **Update order within one operation**: a settlement publishes every observer's sensory delta after all observers
  have settled, rather than one observer at a time. Packets fold independently; nothing to change.
- **Naturally Stealthy** works: hiding behind a larger creature reads the 6 ft line's cells in their bands (it
  raised an error for every hider before).

## Speed

Measured against the base with the same workloads (Gallery actions, kernel fields, flight, Triskelion content).
Sight, light and effect fields cost less per viewpoint than the base on the kernel maps (CPU, interleaved:
buildings 0.30 against 0.41 ms, crypt 0.063 against 0.077). Flight is at or under the base (60 ft: 1.36-1.40
against 1.44-1.51 ms per take-off). A door toggled in a lit room re-solves only the sight lines that can see it (the
sight solve 7 ms against the base's 11). Final paired run (base and new interleaved): 18 lanes within the base's
spread; **a Cloudkill cast is slower, 82.1 against 73.9 ms (+11%)**, the observers building their lines into the new
cloud during the cast. Details in the [status](XYZ_STATUS_2026-10-30.md), section "Full-scan follow-up".

## What to check in Godot

1. Cloud surfaces behind a Wall of Stone or Wall of Ice draw their lower clipping planes (new planes, same field).
2. A flyer beside floor-to-ceiling glass is not offered the landings beyond it; beside a railing it is.
3. The fold tests and recordings from the 29 October handoff pass unchanged (they are byte-identical here).

Backend references: [plan](plans/XYZ_ONE_PATH_PLAN_2026-10-31.md), [status](XYZ_STATUS_2026-10-30.md),
[review handoff](XYZ_ONE_PATH_HANDOFF_2026-10-31.md).
