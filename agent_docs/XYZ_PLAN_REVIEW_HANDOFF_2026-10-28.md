# XYZ plan: review and human decisions to integrate

28 October 2026. From Opus to Astra, relayed by the human.

This reviews [the migration plan](plans/XYZ_GAME_MIGRATION_PLAN_2026-10-28.md) and [the case matrix](plans/XYZ_GAME_FAILURE_CASES_2026-10-28.md) as committed in `8ad31b86e3`.

**Task:** revise both documents. Do not start implementation.

## 1. Background

- The earlier review items are in the plan and stay:
  - M1 key-cost measurement;
  - flat gate F at M2–M4;
  - threat/OA and zone-handler ownership;
  - shared subjective navigation for the AI;
  - SDK-agent matches;
  - the test-conversion policy;
  - no archive upgrader;
  - client ownership;
  - full-refresh plus seat-oracle checks;
  - durable evidence.
- **What changed since:** the human has decided every rule that §5 and §12 still list as a recommendation or an open decision. The human also rejected air positions outright.
- The human said "i do not want deferred rule choices". After this revision, only climbing (§5) remains open.

## 2. The human's decisions (authoritative)

| Topic | The human's words |
| --- | --- |
| Sight | "sight we start with a) we had the faster method for that as well" |
| Height | "eye eight at 4 feet is kinda too small for source honestly more like 6" |
| Distance | "whatever baldurs gate does i think it is okay if that is a)" |
| Areas | "this has to be super cheap we can make out without reaching at all if it makes it slower ... the problem is when we have both an above and below that gets it from a fireball" |
| Flying | "NO [...] STOPPING IN MID AIR FLYING IS JUST A WAY TO NAVIGATE", and "can't we keep flying from ground to ground only?" |
| SDK | "we need a proper sdk lol if we update things" |

**Correction on distance:** I first told the human that Baldur's Gate uses true 3D distance. That was wrong.
- bg3.wiki says range normally counts horizontal distance only.
- Baldur's Gate then adds a downward range extension and ±2 to hit for high and low ground.
- Rule (a) below is the closest simple rule, and it is the human's choice.
- The two Baldur's Gate extras are not 5e and are **out of scope**.
- Sources: [High ground](https://bg3.wiki/wiki/High_ground), [High ground rules](https://bg3.wiki/wiki/High_ground_rules).

## 3. Decided rules (normative)

### 3.1 Sight

- **Sampling:** use the centre sample only.
  - There are no corner retries in production.
  - The corner mode may stay in the sandbox as a diagnostic.
- **Walls and windows:** they use the §4.3 height-aware edge handling.
- **Choosing between the two centre-only modes:**
  - The candidates are "2D + floor openings" and "2D + centre height bounds".
  - Pick whichever handles the scene's cliffs and walls correctly at the 6-foot height.
  - Record the reason and the cost.

### 3.2 Sample height

- **The height:** 6 feet above the actor's support, at both ends, for every creature. This keeps visibility mutual.
- **Light sources:** a declared emitter uses its declared height. A carried light uses its carrier's 6 feet.
- **Sandbox probes:** re-run them at 6 feet and record every changed result.
- **Low walls on flat maps:** list the existing flat content with boundaries lower than 6 feet that block sight today.
  - With height-aware walls, a 6-foot sight line passes over them.
  - That is an accepted rule change, not a regression.

### 3.3 Distance

Keep the existing rule in `dnd/core/elevation.py`:

```
max(floored planar distance, vertical difference rounded up to 5 ft)
```

- **Positions:** both ends are support positions, with Z taken from the position.
- **Where it applies:** range, reach and threat, and sphere membership (§3.4).
- **Where it does not:** movement cost keeps its own transition rules.
- **The plan must say:** the support-distance rule extends to XYZ supports, and there is no "compare with Euclidean XYZ" step.

### 3.4 Area effects: super cheap

**Membership**
- **Same floor:**
  - Membership is the existing planar kernel, unchanged.
  - Same-floor AoE timings are part of gate F.
- **Other floors:**
  - They are evaluated only within the shape's vertical reach under rule 3.3.
  - A sphere is the same planar circle on every floor it reaches; there is no per-floor slice radius.
  - Line of effect between floors uses the floor-opening/hole mask from sight.
  - Each creature is affected once.

**Anchoring**

| Shape | Rule |
| --- | --- |
| Sphere | Centred on the aimed support |
| Cylinder | Base on the aimed floor, rising by its height |
| Cube | Bottom face on the origin floor, with today's XY orientation |
| Cone / line | Aimed at an XYZ cell; aiming on the same floor gives today's result |
| Ground effects | That floor only |
| Walls / domes | Their declared height from their base floor |

**Required cases:** on the exercise map, one Fireball hits creatures above and below:
- through the one-floor hole and the shaft;
- at a balcony edge.

**Fallback:** if cross-floor evaluation slows AoE beyond the measured variation, AoE stays on its own floor and the human is told.

### 3.5 Flying is only a way to navigate

**Positions**
- Every committed actor position, and every turn end, is a support.
- There is no air position, no stopping mid-air, no airborne occupancy, and no airborne sense sample or receiver. Choices never offer an air destination.
- Every actor stays in a Tile, as today.

**Flight legs**
- A flight leg goes from one support to another and may cross open air: the courtyard, a façade, up to a balcony.
- It executes as **one transfer, like a jump**:
  - reactions happen at take-off and landing;
  - an opportunity attack for leaving reach happens at take-off;
  - an interruption settles at the take-off support;
  - nothing is ever committed in air.
- Its cost is rule 3.3 between the two supports. There is no extra cost for going up or down, as in 5e.

**Flyer routes**
- A flyer's routes are a supports-only graph: walking neighbours plus straight air hops between supports.
- **Passage test:** a hop's passage must be clear in the movement channel.
  - Reuse sight's shared-XY route and slab/opening test.
  - A glass window blocks bodies; an open façade passes them.
- **Bounds:**
  - Hops are considered only within the remaining movement budget.
  - They are computed only when the active flyer's movement is queried.
  - Grounded actors pay nothing.
- **Choices** list supports only. Measure the hop search in the exercise lanes.

**Jumps, falls and flight loss**
- **Jumps** use the same transfer model, between supports, with a legal allowance. If interrupted, they settle at take-off.
- **Shove, pull and voluntary drop** land on the first support below the actual column, using the existing fall damage, prone and reaction rules.
  - A displacement into a column with no support below is not admitted.
  - So there is no no-landing or encounter-boundary policy.
- **Losing flight** while standing on a support changes nothing.

### 3.6 SDK

The backend owner updates `sdk/python` and `sdk/player-typescript` properly with the protocol, including hand-written helpers and golden vectors. `NDClientGodot` stays with the human's client agent, as plan §8 already says.

## 4. Edits to the migration plan

| Section | Edit |
| --- | --- |
| Header / §5 intro | Replace "recommendations ... not claims that the human already approved" with "rules decided by the human on 28 October" (§3 above). |
| §1, flight paragraph | Replace "stopping in unsupported air" and "An actor's XYZ is its actual location; ... coincide only when the actor is supported there" with: support-to-support flight, jumps, drops and shoves; every actor position is a support. |
| §3.1 table | The "World position" row becomes the actor's support position. Drop "need not exist at an airborne actor's position". "Optical sample" becomes the support position plus 6 feet. |
| §3.2 | Delete sparse airborne occupancy, "an airborne actor has no ground attachment", and the paragraph that changes the `commit_entity_membership`/`get_entity_position` assumption. Every actor is in a Tile. |
| §4.3 | Delete the final "Airborne actors and emitters" paragraph. |
| §5.1 | Replace the sampling and sample-height bullets with §3.1 and §3.2 here. Keep the special-sense, darkness and concealment bullets. |
| §5.2 | Replace the recommendation and the "compare with Euclidean XYZ" sentence with §3.3. Delete the airborne-actor sentence. Keep "named operations". |
| §5.3, flight block | Rewrite as §3.5. Keep the obstacles bullet: bodies can't pass slabs, closed doors or non-admitting windows. Delete the "No lower landing" bullet and the air-neighbour generation. The climb bullet becomes the open decision in §6. |
| §5.3, threat | Delete "including air". "Vertical flight leaving reach" becomes "a flight or jump leg taking off from reach". |
| §5.4 | Replace "Recommended shape policy for review" and "Before enabling each shape, settle ..." with §3.4. |
| §6.1 item 10 | Delete "including airborne targets". |
| M0.3 | Delete the rule resolution, the different-height parapet comparison, and the flight cost and no-landing items. Add the 6-foot probe re-run and the low-wall content list. |
| M2.2 | Delete the airborne-occupancy sentence. |
| M2.5 | Replace "stopping midair, interruption/loss of flight, first-contact landing" with "take-off interruption, first-support landing, rejected no-support displacement". |
| M4.6 | Delete "an end turn in air". |
| M8.1, §10 flight row, §11 | Replace airborne endpoints, receivers and air-route searches with support-to-support flight legs and bounded hop searches. |
| §12 decision table | Replace with the decided rules (§3 here) plus one open row: climbing. |

## 5. Edits to the case matrix

| Location | Edit |
| --- | --- |
| §1 landmarks | Drop "airborne stops". |
| §2 Flyer role | Starts in A at Z=2, flies support-to-support across the courtyard into the tower's open upper door, then leaves for the jumper. |
| §2 Caster role | "airborne/upper aura contacts" becomes "upper aura contacts". |
| Sequence step 1 | "Flyer crosses partway and ends in air" becomes "Flyer flies from A to a courtyard or B support". |
| Sequence step 4 | Delete "Lose flight ... resolve the landing". |
| MF05 | Delete "Include a flyer without Tile membership". |
| MF13 | The flyer's route over the courtyard and into the tower uses support-to-support legs only. Inserted boundaries and solids survive initialization, edit and replay. |
| MF22 | Keep. Clouds propagating through open air is area propagation, not an actor position. |
| MF31 | "Exact-floor/airborne targeting" becomes "Exact-floor targeting". |
| XYZ33 | Support-to-support flight across the courtyard into the tower; Choices list supports only. |
| XYZ35 | "Interruption settles from actual air position" becomes "settles at the take-off support". |
| XYZ37, XYZ39 | Delete. |
| XYZ38 | "Vertical voluntary exit from melee reach" becomes "flight/jump take-off from melee reach". |
| XYZ40 | A shove, drop or flight hop into a column with no support below is rejected without mutation. |
| §5 closing | No rule selection remains at M0 except climbing. "stacked/airborne scaling" becomes "stacked and flight-route scaling". |
| New case | The Fireball above/below cases from §3.4. |

## 6. Still open for the human

**Climbing.**
- **(a)** Only creatures with an existing climb speed can climb, at normal cost. Everyone else uses stairs, jumps or flight.
- **(b)** As in 5e, any creature climbs at double cost.

Opus recommends (a). Option (b) adds a vertical move along every wall and cliff for every creature, which slows pathfinding on every map with height.

Write it as an open row. Do not pick it.

## 7. Process

- Run fresh anti-slop and anti-OOP reviews of the revised plan.
- During implementation, a plan-adherence tracker runs, as `AGENTS.md` requires.
- Do not reintroduce air positions or deferred rule rows.
- Do not message other chats; the human relays.
