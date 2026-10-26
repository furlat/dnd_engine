# Triskelion: proposed 5e conversions and bounded implementation

Planning revision, 23 October 2026. Companion to the
[content plan](plans/TRISKELION_BACKEND_CONTENT_PLAN_2026-10-23.md) and
[complete inventory](TRISKELION_BACKEND_CONTENT_INVENTORY_2026-10-23.md).
No gameplay changes have been implemented.

The human requested a 5e pass and explicitly included hallucinations. **No
multi-Z system will be added in this work.** Use one battlemap per floor with
existing within-map heights, stairs and ramps. Water collection does not require
fluid simulation. These are scope decisions, not unresolved technical options.

## 1. Conversion basis

Use 2014 fifth-edition/SRD 5.1 terminology for this content pass. This matches
existing primitives such as the HP-pool Sleep implementation; it does not start
an engine-wide edition migration. Standard-item conversions and adventure-specific
rules are distinguished below. Proposed DCs, repeat policies and substitutions
are authored encounter choices, not claims that the SRD specifies this adventure.

Fifth-edition trap guidance permits authored attack bonuses, saves and damage;
it does not convert an old thief level into a modern attack bonus automatically.
The proposed small damage hazards below retain their role rather than scaling
all source damage up to a generic trap severity table.
[Official 2014 trap guidance](https://www.dndbeyond.com/sources/dnd/basic-rules-2014/running-the-game).

Native rolls, condition cleanup, attacks, reactions, immunity checks and
publication remain authoritative. A new payload must not apply silent direct HP
changes or bypass cancellation. Never infer equipment properties from names/art.

## 2. Hazards, saves, traps and discovery

These are concrete proposed conversion rules for the implementation plan:

| Content | Proposed 5e rule | Native work and deliberate differences |
| --- | --- | --- |
| R15 electrical floor | DC 13 Dexterity save when entering an exposed cell; failure 1d4 lightning, success no damage. Carpet cells are safe. Preserve source equipment modifiers: metal armor −4; leather boots or equivalent protection +2; both apply when both are present. | R2 local entry effect, no paralysis. Use explicit equipment facts and local save modifiers. No new material simulation, Wet effect or global conductivity lookup. The safe-cell mask is authored; movable carpet is not added in this lane. Stationary occupants are not damaged every turn. |
| R26 gray mold | On entry/disturbance, resolve DC 13 Constitution saves for all present occupants who have not saved during their current continuous stay. Failure causes Coughing for 1d6 rounds; success avoids it. | R2 nonmagical condition and poison-save context. Exit resets exposure eligibility; movement inside the room does not reroll. No damage, Poisoned status, attack penalty or suffocation. A failed creature can finish coughing while still present; it does not automatically restart. |
| R49 four darts | Four separate ranged trap attacks at +5; each hit deals 1d4 piercing. Resolve through ordinary attacks, including critical hits and applicable reactions. | R2 opening trigger/attack payload. Explicitly converts 1d3 to 1d4 and old fourth-level-thief accuracy to +5. This avoids extending the shared Dice/Damage/event/SDK contracts for d3. Expected damage per ordinary hit rises from 2 to 2.5. |
| R53 poison needle | The first committed opening of the armed locker exposes the opener. DC 13 Constitution save; failure causes Paralyzed for up to 1 minute, with a repeat save at each affected turn-end; success ends/prevents it. | R2 nonmagical poison context plus existing Paralyzed lifecycle. This deliberately replaces old 2d6+2 exploration turns and save-half duration. No invented piercing/poison damage or added Poisoned condition. Existing paralysis immunity still applies. |
| R65 spores | Third owner turn-end spent continuously in the room: DC 13 Constitution poison save. Failure causes 24 hours of intermittent auditory hallucinations. | R2, included. Entry itself is not a tick. Full exposure, duration, cure and private delivery policies are in section 4. |
| R64 idol touch | Proposed DC 13 Wisdom save; failure retains the source's −1 attacks/saves for 1d4 days; magical curse, removable by Remove Curse. | This converts the save, not the whole idol. Progressive weight, intent to return and abandonment penalties remain excluded; do not ship only touch and call the idol complete. Day duration can use the same explicit elapsed-duration principle as hallucinations without a calendar. |
| Hidden caches/mechanisms | Selected local Search: DC 13 Wisdom (Perception) to notice concealment/trap signs; selected Examine: DC 13 Intelligence (Investigation) where understanding a mechanism matters. Do not demand both for ordinary loot. | R2. Exact inspection of an obvious exposed hiding place can reveal it without a roll. No automatic passive sweep on movement. A revealed physical cache/mechanism becomes ordinary observable world state; only observers with existing access receive it. Contents remain hidden until access permits them. |
| Ordinary locks | Correct key unlocks. Otherwise DC 15 Dexterity with thieves' tools and required proficiency; unsuccessful picking leaves the lock unchanged. | R2 shared lock action. This is the standard 2014 lock baseline, not inherited from the rejected implementation. Higher DCs require individually authored justification. |
| Disarm | A discovered darts/needle mechanism: DC 13 Dexterity using thieves' tools, adding applicable tool proficiency. Failure leaves it armed; opening still triggers it. | R2 authored disarm rule. Search, examine, pick and disarm each cost one action; retries cost another action. No new jam, escalating DC or automatic failure-trigger rule. Existing engine costs remain for ordinary open, loot and key use. |

The standard lock requires tool proficiency and a DC 15 Dexterity check;
2014 thieves' tools add proficiency to appropriate trap/lock checks.
[Official 2014 equipment](https://www.dndbeyond.com/sources/dnd/basic-rules-2014/equipment).
Searching and interpreting a trap are separate uses of Perception and
Investigation in the [official trap guidance](https://www.dndbeyond.com/sources/dnd/basic-rules-2014/running-the-game).

For the two container traps, the proposed authored charge is **one activation**.
This is an explicit adaptation where the source does not define rearming:
the dart activation contains all four attacks, not four separate openings.
Commit the armed→spent transition with the actual opening; canceled/rejected
opens consume nothing, even after save/attack preparation. Closing, looting and
reconnecting do not rearm. Destruction before opening destroys the mechanism
without firing it. Destroyed owners still follow normal contents-spill rules.

## 3. Equipment, light and magic

| Source content | Proposed conversion | Scope / actual baseline limitation |
| --- | --- | --- |
| Bardiche / guisarme / awl pike | Use native glaive / halberd / pike mechanics respectively; preserve source art/names. | R1 reskin of explicit weapon profiles. Gilding/crests do not grant magic. +1 leather uses native armor parameters. Silver dagger identity is supported, but silver-based resistance bypass is not; no combat-defense expansion is authorized incidentally. |
| R38 bar | Proposed half cover: +2 AC and Dexterity saves against applicable attacks/effects. | Bar body/collision R1; half-cover behavior is a concrete R3 gap. Native blocked line-of-effect is not a partial-cover query. Replaces old +4 missile AC, but no new cover algorithm is authorized in this lane. [2014 cover rules](https://www.dndbeyond.com/sources/dnd/basic-rules-2014/combat). |
| Light rods | Existing light owner, proposed 20 ft bright/20 ft dim for each remaining rod. | R1 authored light profile; only source-proven active rods emit. This radius is a conversion choice, not a recovered source number. |
| R14 permanent darkness | Permanent authored DarknessZone, treated as second-level darkness for removal. Daylight removes the zone through the native removal path. Light and Continual Flame do not remove it. | R1/R2 explicit conversion from the source's old removal list. Existing darkness/light behavior must be verified rather than adding room-specific exceptions to every spell. Dispel Magic is a native implementation gap; not secretly substituted by a room action. |
| R61 Super-Heroism potion | Standard Potion of Heroism mechanics: 10 temporary HP and Bless without concentration for 1 hour. Preserve orange color/buttery taste as a reskin. | R2 composition of existing consumption, temporary HP and Bless. Not the Heroism spell. Expiry removes only this potion's remaining HP grant, never a later replacement. Same-effect stacking remains native. |
| R63 Protection +2 cloak | Standard 5e Cloak of Protection: +1 AC and saves, requires attunement. | Effect parameters are R1; native attunement was not found, so complete standard-item behavior remains R3. No full attunement system is added in this lane and no silent equipped-only bypass is claimed. The +2→+1 power change is explicit. |
| R64 Boots of Elvenkind | 2014 silent footsteps and advantage on Stealth checks relying on moving silently. | R1/R2 qualification of existing equipped modifiers and check context. No generic advantage on every Stealth check and no new sound-propagation solver. Audio presentation must respect the item where footsteps are emitted. |
| R61 Wand of Illumination | Proposed adventure-specific 5e wand: preserve 84 finite charges; Light costs 1, Daylight costs 3; native spell targeting/durations, no recharge. | R1/R2 SpellGrantingItem composition. This is an authored replacement, not a standard 5e item or a claim about unprovided old powers. No blindness/beam powers invented. |
| R49 three-inscription pillow scroll | Convert Affect Normal Fires to Prestidigitation; retain Identify and Sleep. Each inscription is separately consumed. | Three native spell-scroll items in the same pillow cache replace the source's one parchment as an explicit inventory adaptation. Sleep is executable; Identify and Prestidigitation are missing. R3 for those spells; a prose-only Thaumaturgy event is not working fire control. Do not ship partial Prestidigitation labeled complete. |
| R33 red book | Preserve the stated week's study and 200 XP reward in the content record. No promised learned spell. | Timed study/XP interaction stays deferred. A prose book is not an implemented reward system. |
| R41 bull's-eye lantern | Retain standard 60 ft bright cone plus 60 ft dim, with one pint oil lasting 6 hours. | Directional light/fuel is unqualified; do not silently replace its beam with an isotropic light. A new lighting solver remains excluded. |
| Vinegar, mood ring, addictive leaf | Vinegar never heals; color/leaf descriptions and finite loot remain data. | No emotion detector, addiction subsystem or merchant simulation added. |

Sources: [Darkness](https://www.dndbeyond.com/spells/2058-darkness),
[Daylight](https://www.dndbeyond.com/spells/2060-daylight),
[Potion of Heroism](https://www.dndbeyond.com/magic-items/4709-potion-of-heroism),
[Cloak of Protection](https://www.dndbeyond.com/magic-items/4607-cloak-of-protection),
[2014 Boots of Elvenkind](https://www.dndbeyond.com/sources/dnd/basic-rules-2014/magic-items),
[Prestidigitation's fire option](https://www.dndbeyond.com/spells/2213-prestidigitation),
[2014 equipment including the bullseye lantern](https://www.dndbeyond.com/sources/dnd/basic-rules-2014/equipment).
These sources establish the referenced standard rules; proposed adventure-specific
wand charges, light radii and hazard DCs above are design choices.

## 4. Hallucinations: included local condition and private cues

Use an internal exposure tracker only while inside the indexed fungus area.
On the third owner turn-end, save once for that continuous stay. Exit removes the
exposure tracker; re-entry starts a new exposure. Success prevents another save
until leaving. Failure installs a separate actor-owned, nonmagical hallucination
condition which survives exit and destruction of the fungus. An already affected
actor does not stack or refresh the condition on re-entry. Cure while still inside
does not immediately reroll; leaving and returning permits fresh exposure.

Duration is 24 hours: 14,400 six-second rounds. Every 30 minutes (300 rounds),
roll d6; 1–2 produces one cue chosen from the source d12 table with a random
direction. These are internal perceptions: Deafened and Silence do not suppress
them. An unconscious/sleeping actor receives no audible cue, while the condition
continues aging. There is no burst of missed sounds on waking or reconnecting.
These hearing/re-entry policies are explicit authored choices where the source
is silent.

Make this explicitly a poison-family affliction using the existing
`immunity_names=("Poisoned",)` and `ConditionTag.POISON`, without installing
Poisoned's attack/check penalties. Supply native poison saving-throw context,
including the existing protection checks' `condition_context="Poisoned"`, and a
structured cause/effect identity for this hazard. This reuses condition immunity,
restoration-family removal and poison-tag cures rather than adding a special
spell hook. A poison tag alone would not make Lesser Restoration remove it;
the existing family alias is the relevant reuse. Test Lesser/Greater Restoration,
Protection from Poison, Lay on Hands and Heroes' Feast through their actual
native paths. Poison-damage immunity alone is not blanket condition immunity.
Expiry and owner removal use ordinary cleanup.

Use one authoritative condition-local elapsed-duration path. Owner-turn
progression consumes one round; do not also subscribe to ROUND_END.
Explicit rest/time advancement consumes elapsed rounds once without replaying
synthetic turns. Proposed rest conversion is 1 hour for a completed short rest
and 8 hours for a completed long rest unless the actual operation supplies elapsed
time. `RestCompletedEvent` currently supplies rest kind, not elapsed hours: this
is a bounded adapter to implement, not existing campaign-time support. If a
duration was already advanced by ordinary turns, it must not also be subtracted
as a rest skip. Bulk skips update counters/expiry without producing past unheard
cues. No wall-clock timers, calendar, global scheduler or off-map simulation.

Minimal publication work:

1. One typed transient personal-audio event carries listener UUID, cue identity
   and direction. It has no physical source coordinate, fungus identity or fake
   entity. Register its retained payload and event codec normally.
2. One corresponding player fact is projected only to audiences controlling the
   listener, using existing control ownership. Merely seeing the affected actor
   never discloses the cue. Do not label its payload as a fake enemy or expose a
   truth flag that tells an agent which sounds to ignore.
3. Ordinary protocol generation, both SDKs and existing event cursors carry it;
   client playback consumes it once. Do not create another audio history/queue
   or inject it into physical sound, sight, targeting or world occupancy.
4. Mark both exposure tracker and hallucination lifetime INTERNAL using existing
   condition visibility. Ordinary condition bodies can identify a condition to
   observers even when its duration is private; they are not automatically
   owner-only. Generic logs/attribution must not disclose the hidden affliction
   or fungus to another controller. No new owner-status UI is required for cue
   delivery, and presentation is not a promise that players cannot infer a cause.

Existing owners: [area entry indexing](../dnd/spatial/area_conditions.py),
[target-filtered events](../dnd/core/events.py),
[condition lifecycle](../dnd/entity.py),
[audience control membership](../dnd/player/audience.py),
[capture](../dnd/player/capture.py),
[projection](../dnd/player/projection.py),
[event codec](../dnd/player/event_record.py).
Names of new event/fact types are implementation choices, not a new framework.

Future qualification must include two separately controlled affected actors,
unaffected witnesses, exit/re-entry, cure/expiry, duplicate elapsed advancement,
rest skips, native reset, controller handoff, cursor/reconnect deduplication,
and no added normal movement cost proportional to unrelated actors/props.
Only affected actors own timer state; no idle prop participates in a global scan.
