# Implementation plan: 22 SRD spells, levels 4–9

15 October 2026. **Implementation completed; validation and independent reviews recorded below.** The human requested this plan in the existing spell worktree and subsequently requested detailed summoned-creature plans as well. The human instructed “ok let’s go” after reviewing the plan and requested the previous batch be committed first. Plan recommendations are now implementation defaults under that authorization; they are not attributed to individual human answers. **Human correction accepted:** Summon Dragon uses existing Multiattack for Rends, followed by a condition/handler granting Breath as a free action; no combined-outcome API or AI evaluator expansion. Decision 2 records the approved direction.

Worktree: `/home/tommaso/.codex/worktrees/spells-rank-one-two/dnd_engine`, branch `codex/spells-rank-one-two`. The previous 36-spell batch is committed there as `c72980091a5`. The completed 22-spell batch remains an uncommitted working-tree change for review. Companion inventory: [rank-1/2 audit](../SRD_LEVEL_4_9_RANK_1_2_AUDIT_2026-10-15.md). Earlier implementation reference: [36-spell plan](BG3_STYLE_RANK_1_2_SPELL_IMPLEMENTATION_PLAN_2026-10-15.md).

## Water Myrmidon correction — 27 October 2026

The human explicitly requested keeping BG3 Healing Vapours, removing only Water
Myrmidon's invented Poisoned-condition immunity, retaining poison damage immunity,
and testing and committing the fix. No new action is authorized or needed.

- Requested behavior: a Water Myrmidon can become Poisoned through normal condition
  admission; its existing Vapours then damages nearby creatures instead of healing.
- Boundary/input: summon the real body with Conjure Elemental, apply a native
  Poisoned condition, then invoke its registered Healing Vapours action.
- Expected output: with a fixed 2d8 total of 4, nearby ally and enemy each lose 4 HP;
  the Myrmidon loses none because poison damage immunity remains. Unpoisoned
  Vapours still heals everyone by 4 HP. Other Myrmidon immunities stay unchanged.
- Implementation: override only Water Myrmidon's condition-immunity data; leave
  the action, other bodies, clients, SDKs and protocol unchanged.
- Validation: reproduce the bug with the actual summon before fixing it; run the
  affected summon and handler-ownership tests after the fix; update the handoff.
- Reviews: same-task plan tracker checks scope, anti-slop reviewer checks evidence
  and test value, anti-OOP reviewer checks data-only composition and boundaries.
- Status: implemented and reviewed. The new actual-summon poison case failed
  before the production edit at native condition admission (`poison.applied` was
  false; 1 failed in 7.09s). After the one-line data fix, both affected files pass:
  **112 passed in 15.22s**. Plan adherence, anti-slop and anti-OOP reviews found no
  issues. This correction supersedes the original Water Myrmidon adaptation.
- Validation command: `UV_PROJECT_ENVIRONMENT=/home/tommaso/.cache/dnd-engine/venv
  PYTHONDONTWRITEBYTECODE=1 uv run --no-sync python -m pytest -q
  tests/engine/test_high_level_spell_summons.py
  tests/engine/test_spell_handler_ownership_regressions.py` (one shell command).
  Source: `/mnt/c/Users/tommaso/Documents/Dev/dnd_engine`; prepared WSL uv environment.
  These are focused content checks, not a new full-suite or performance qualification.

## Scope and source policy

- Exactly **22 new spell roots**: one rank 1 and 21 rank 2 from the audit. By level: **5 / 4 / 5 / 3 / 2 / 3**. Creature recipes, granted actions, portable delivery modes and condition identities do not count as additional spells.
- Eligible spell identities and spell dependencies must be in **SRD 5.1 or SRD 5.2**. Preference for their implementation: **documented shipped BG 3 adaptation > 5.1 > 5.2**. BG 3 is not another eligible spell list. No mods, cut spells or renamed non-SRD spells.
- Feeblemind/Befuddlement is one identity. Implement the preferred 5.1 Feeblemind profile, not two roots. Five selected roots are new in 5.2: Charm Monster, Aura of Life, Vitriolic Sphere, Summon Dragon and Power Word Heal.
- Reuse native ECS entities, conditions, actions, areas, items and summon lifecycle. New concrete content and narrow hooks at existing owners are permitted in the proposed design. No generic spell interpreter, new controller system, global effect manager or attack scheduler.
- **No NDClient work**, artwork, UI, direct player possession of summons, flight/hovering project, world calendar, planar world simulator or unrelated spell implementation. Native server choices/projections and necessary generated SDK contract maintenance remain engine work.
- The human forbade non-SRD **spells**; that does not establish a blanket ban on BG 3-derived **creatures or monster actions**. The old audit's phrase “SRD forms” left the exact roster unresolved. Decision 1 explicitly proposes the bodies and loadouts below; no silent roster restriction or expansion.
- Existing unrelated non-SRD roots remain untouched. Exposing legacy Black Tentacles or implementing the excluded Maze, Fire Storm, Meteor Swarm, Dominate spells, etc. is outside this plan.

Sources: [official SRD 5.1](https://media.wizards.com/2023/downloads/dnd/SRD_CC_v5.1.pdf), [official SRD 5.2](https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.pdf). The repository audit is pinned to 5.2; do not silently replace it with 5.2.1. BG 3 links accompany each affected card. Wiki values are evidence, not permission to copy documented bugs or to claim unspecified behavior is verified.

## Inventory

Classes below follow the selected profile's SRD ancestry. Relevant 5.2 list differences are stated explicitly; they do not create duplicate spells. Wizard/Sorcerer may share implementation, but remain separate learning lists.

| Level | Spell | Rank | Preferred profile | Classes / access |
| --- | --- | ---: | --- | --- |
| 4 | Charm Monster | 1 | 5.2 | Bard, Druid, Sorcerer, Warlock, Wizard |
| 4 | Aura of Life | 2 | 5.2 | Cleric, Paladin |
| 4 | Phantasmal Killer | 2 | BG 3 | Wizard; 5.2 also Bard |
| 4 | Resilient Sphere | 2 | BG 3 | Wizard |
| 4 | Vitriolic Sphere | 2 | 5.2 | Sorcerer, Wizard |
| 5 | Antilife Shell | 2 | 5.1 | Druid |
| 5 | Conjure Elemental | 2 | BG 3 lifecycle; proposed BG 3 bodies | Druid, Wizard |
| 5 | Dispel Evil and Good | 2 | BG 3 | Cleric, Paladin |
| 5 | Summon Dragon | 2 | 5.2 | Wizard; 5.2 Draconic Sorcerer access is source context only, not a current class-feature grant |
| 6 | Blade Barrier | 2 | BG 3 | Cleric |
| 6 | Flesh to Stone | 2 | BG 3 | Warlock, Wizard in 5.1; Druid, Sorcerer, Wizard in 5.2 |
| 6 | Freezing Sphere | 2 | BG 3, both delivery modes | Wizard; 5.2 also Sorcerer |
| 6 | Irresistible Dance | 2 | BG 3 | Bard, Wizard |
| 6 | Planar Ally | 2 | BG 3 lifecycle; restricted loadouts | Cleric |
| 7 | Arcane Sword | 2 | 5.1 | Bard, Wizard |
| 7 | Delayed Blast Fireball | 2 | 5.1 | Sorcerer, Wizard |
| 7 | Forcecage | 2 | 5.1 | Bard, Warlock, Wizard |
| 8 | Feeblemind | 2 | 5.1 | Bard, Druid, Warlock, Wizard |
| 8 | Holy Aura | 2 | 5.1 | Cleric |
| 9 | Foresight | 2 | 5.1 | Bard, Druid, Warlock, Wizard |
| 9 | Weird | 2 | 5.1 | Wizard; 5.2 also Warlock |
| 9 | Power Word Heal | 2 | 5.2 | Bard, Cleric |

Current audit baseline: 166 catalog roots, 168 native roots overall, 45 implemented level-4–9 SRD identities. Completing these additions would yield **188 catalog / 190 native roots**, including **67 level-4–9 SRD identities**. This is an inventory forecast, not a test assertion or completion claim.

The rank-2 estimate assumes bounded adaptations are agreed. Exact SRD Whelm/Earth Glide, full arbitrary force-construction physics or a calendar would exceed that estimate. Summon Dragon remains **rank 2** with the human-requested condition/handler composition. Its Multiattack and granted Breath retain separate ordinary profiles; a combined preview or outcome protocol is not a prerequisite. The decision register makes the actual boundaries visible.

## Native ownership and integration points

| Concern | Existing owner and reference | Bounded work this plan permits |
| --- | --- | --- |
| Casting, concentration, protection | `dnd/actions.py`: `SpellAction`, `SpellEvent`; `dnd/spells/spell_utils.py`; `dnd/spells/abjuration.py` | Ordinary spell composition, retained cast data, explicit emission position, native admission/commit |
| Conditions and cure tags | `dnd/core/base_conditions.py`, `dnd/conditions.py`; `condition_definitions.py` | Distinct spell condition IDs with semantic immunity/cure aliases; source-owned modifiers |
| Moving auras / areas | `dnd/spatial/memberships.py`: MembershipAreaCondition; `area_conditions.py`: area base; Spirit Guardians, Protection fields, Silence | Exact membership leases, faction filtering, contact timing, suppression clipping |
| Walls and crossing | `dnd/spells/wall_fields.py`, `wall_constructions.py`, `dnd/core/wall_geometry.py`, `dnd/core/gridmap.py`; Wind Wall / Wall of Force / Wall of Thorns | Local boundary predicates, d 10 field packets and concrete cage geometry; no new general construction engine |
| Temporary items | `dnd/items/created_items.py`: `CreatedItemsLifetime`, Goodberry and Flame Blade | Real item payloads, current holder/location, prepared retirement, committed detonation |
| Summoning | `dnd/spells/summoning.py`, `dnd/summoning/{forms,system,conditions}.py`, `dnd/types/summoning.py` | Three families, authored recipes, explicit rest lifetime and family replacement at existing independent-owner seam |
| Creature actions | `dnd/monsters/spell_summons.py`, `dnd/monsters/traits.py`: `NaturalAttack`, `MultiattackAction` | Concrete body factories, local traits/actions and a dragon cadence condition granting one free Breath after Multiattack |
| Healing/max HP | `dnd/blocks/health.py`, Harm, `LifeDrainReduction` | Prevent additional max-HP loss at its actual mutation owners; native healing; precise cure hooks |
| Checks and surprise | `dnd/entity.py`: ability/skill bonuses and `roll_d20`; `dnd/encounter.py` | Passive surprise-prevention fact; Counterspell's raw check moved to existing CHECK pipeline |
| Public engine surface | `dnd/spells/catalog_content.py`, `content_metadata.py`, content definitions; `server/worker` and player contracts | Root identities, facets, authoritative choices, previews, events and normal generated contract maintenance |

Spell modules own spell rules. Proposed `dnd/monsters/elemental_summons.py`, `planar_summons.py` and `draconic_summons.py` own concrete creature content; these are **new files**, not current implementations. Low-level passive cast/body data belongs below spell and creature composition. Content installers compose these dependencies above both. No spell-school module imports a higher-level installer; no late imports, `getattr` dispatch or circular imports.

Do not infer a complete casting snapshot from `EffectOrigin`: it retains identity/lineage/levels/position, not caster UUID, selected casting source, attack bonus, DC or growth dice. Store those explicit passive fields where needed. Do not reuse `SpellGrantingItem` for thrown spell payloads: it normally rebinds casting to the current user. Retain original caster and power; rebase only delivery position and native parent events.

Suppression and retirement are different operations. While suppressed, contributions disappear as native rules require, clocks continue using native duration rules, and nothing is accidentally cured/dismissed/detonated. Any special expiration-while-suppressed behavior is a named decision below. Rejected preparations leave the prior effect/item/summon in place; exact-once consequences follow committed removal, never removal preparation.

## Work order after decisions and implementation authorization

**Phase A — qualify baseline and record profiles.** Read `RECOVERY_PLAN.md`, this plan and `HOW_TO_TEST.MD`. Start the AGENTS-required plan-adherence subagent when implementation starts. Use the recorded recommended defaults for this authorized implementation; consult the human only if a necessary behavior exceeds those recommendations or the agreed scope. Record baseline failures once; preserve the 36-spell changes. Confirm class-list policy and selected creature roster; author data rather than new frameworks.

**Phase B — ordinary roots and control.** Charm Monster, Vitriolic Sphere, Weird, Holy Aura, Aura of Life, Phantasmal Killer, Irresistible Dance, Flesh to Stone, Feeblemind, Power Word Heal, Foresight, Dispel Evil and Good. Land narrow prevention/cure/check hooks alongside the first consumer and tests. No stand-alone “cleanup” phase.

**Phase C — spatial effects and remote actions.** Blade Barrier, Antilife Shell, Resilient Sphere, Arcane Sword, Forcecage. Exercise real movement, travel, action admission and construction retirement, not just directly attached conditions.

**Phase D — retained payloads.** Freezing Sphere and Delayed Blast Fireball. Implement real item/field lifecycles, transfer and postcommit detonation. Share only already-needed passive payload fields or delivery helpers; do not invent a universal grenade framework.

**Phase E — summons and bodies.** Conjure Elemental, Planar Ally, Summon Dragon. Build the agreed recipes and all specified actions, not just cast shells. Qualify rest/recast lifecycle before adding forms. Make each form take native autonomous turns. A missing body/loadout is unfinished work, not a completed spell hidden behind a menu option.

**Phase F — interaction qualification and review.** Run the specified focused and affected-owner suites, native transport tests and normal repo checks once the final batch is stable. Anti-slop and anti-OOP subagents review the complete change; plan-adherence subagent checks scope and completion. Fix findings, rerun affected checks, then update the implementation record and engine handoff. No commits, PRs or client work are implied by this planning request.

## Spell cards: level 4

### Charm Monster

**Rule profile.** 5.2, Action, 30 feet, visible creature, Wisdom save; advantage if caster/allies are fighting it. Non-concentration, one hour/600 native rounds. Failed save applies a creature-general charm; damage from caster or allies ends it. One additional target per slot above 4. The 5.2 text imposes no extra target-to-target spacing rule.

**Implementation / placement.** `dnd/spells/enchantment.py`: `CharmMonster`, distinct `CharmMonsterEffect`. Compose the Charm Person/Animal Friendship charm mechanics, preserving source-specific prevention of attacks against the charmer and source-owned damage removal. Remove Humanoid eligibility; do not copy Charm Person's older multi-target spacing. Identity `spell.charm_monster`; condition identity below `condition.spell.charm_monster.*`. Friendly status is represented through the existing charm relationship; no new player-control/AI allegiance system.

**Setup and acceptance.** Use the existing rank-one-two combatant/Encounter setup: Humanoid, Beast, Dragon, Undead and immune creature; allied and third-party damage sources. Force saves to verify combat advantage, one recipient at slot 4 and six at slot 9, independently saved recipients, visibility/range and exact source. Caster/ally damage clears only this cast's charm; unrelated hostile damage does not. Validate long duration, no concentration replacement and repeat-cast ownership.

**Awkward interactions / references.** Charmed immunity, native Calm Emotions **clearing/prevention**, eligible Protection from Evil and Good and its source-creature filter; Greater Restoration/Power Word Heal recognition of separate charm identities. Current CalmedEffect removes/prevents control; do not resurrect a removed charm after Calm ends. Do not replace the target's controller or grant dialogue behavior. No remaining spell-specific decision beyond the common class/source policy.

### Aura of Life

**Rule profile.** 5.2, Action, concentration up to ten minutes/100 rounds, moving 30-foot emanation. Caster and allies have necrotic resistance and cannot suffer additional max-HP reduction. An ally at 0 HP starting its turn there heals 1 HP. No revival of dead entities; no restoration of preexisting lost maximum HP.

**Implementation / placement.** `dnd/spells/abjuration.py`: caster-owned `AuraOfLifeZone` using `MembershipAreaCondition`; recipient lease `AuraOfLifeProtection` adds necrotic resistance and a passive prevention fact. Query that fact at **Harm reduction admission and LifeDrainReduction creation AND add_reduction**. A condition-admission immunity by itself misses existing Life Drain increments. Keep this query in the low recipient/Health ownership layer; no Health import of a spell class. Target-turn-start healing uses the recipient's native heal path and checks alive/downed and active membership at delivery.

**Setup and acceptance.** Caster, allied downed creature at 25 feet, enemy downed creature, dead ally and ally outside 30 feet; move caster across the boundary. Show 1 HP exactly at eligible turn start, no repeated heal at another actor's start and no dead-body healing. Apply Harm and Life Drain before entry, while inside and after exit: existing loss persists, further increments are blocked inside, normal reductions resume outside. Use an existing Life Drain owner to prove mutation prevention.

**Awkward interactions / references.** Spirit Guardians moving leases, Protection from Poison affinity, Harm and Wight Life Drain, Aid, No Healing/Chill Touch, Antimagic clipping and concentration loss. Resistance does not stack into immunity. Decision 16 resolves the source's “an ally” wording for a downed caster and ordinary countdown semantics.

### Phantasmal Killer

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Phantasmal_Killer): Action, 60 feet, initial Wisdom save, concentration ten turns; immobilizing fear-style condition, attack/check disadvantage and 4d10 psychic per turn, +1d10 per higher slot. The wiki establishes per-turn damage but not every save/damage boundary: **Decision 4** proposes an explicit 5.1-derived recovery order, not a claimed verified BG 3 sequence.

**Implementation / placement.** `dnd/spells/illusion.py`: own `PhantasmalKillerEffect`, retained caster/DC/slot/origin, independent control and turn handler. Reuse Dissonant Fear's movement denial/attack-check penalties and Phantasmal Force's retained-source periodic delivery, without its adaptive damage-type behavior. Native Frightened immunity/cure aliases must recognize this distinct spell condition. Never install generic Frightened plus another unowned permanent immobilizer.

**Setup and acceptance.** Caster and two nonimmune targets plus fear-immune target. Force initial success/failure, later fail then success; drive actual target turn boundaries. Assert the agreed 4d10/5d10 timing once per boundary and no tick after cure/concentration ending. Caster ability/DC changes after casting do not change stored power. Test caster death, overlapping casters and duplicate event delivery.

**Awkward interactions / references.** Heroism prevention/clearing, Calm Emotions, eligible Protection from Evil and Good, Mind-affecting save context, temporary Antimagic suppression, damage affinity and concentration checks caused by psychic damage. Do not copy BG 3 immunity/save-bonus bugs. Its immobilization is an explicit BG 3 adaptation; Weird below uses ordinary 5.1 Frightened instead.

### Resilient Sphere

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Otiluke%27s_Resilient_Sphere): Action, 30 feet, concentration **three turns**, Dexterity save for enemies, willing allies bypass save, no Huge-or-larger target. Half movement, invulnerability, **occupant cannot cast spells or deal damage**, and a spell/interaction boundary. **Decision 3** defines incoming healing, self effects, ongoing effects and item/action channels; the source does not fully settle them.

**Implementation / placement.** `dnd/spells/evocation.py`: `ResilientSphereEffect` on one creature, no physical pushable sphere entity. Compose source-owned speed modifier, native invulnerability at damage admission, and explicit source/recipient effect and action predicates at existing admission owners. Sanctuary and the current spell protection checks are references, not interchangeable rule profiles. Invulnerability cannot be implemented as resistance. Local condition behavior must catch natural attacks, spell attacks, breath/save effects, non-damage hostile conditions and hybrid packets; do not create an Antimagic area around the creature.

**Setup and acceptance.** Friendly and hostile targets, Huge target and normal target. Show ally no save, hostile save success/failure, legal half-speed movement, and expiration on exactly the third turn. Run the Decision 3 matrix through real actions: weapon, spell attack, save burst, breath, ongoing acid, hostile control, incoming healing, self heal and consumable use. Verify no resource costs on a rejected outward action and correct paid attempted effects at the existing outer cast boundary.

**Awkward interactions / references.** Death Ward, Power Word Kill, existing DoT, concentration maintained by occupant, forced movement, Antimagic, Dispel Magic and Disintegrate's force-creation interaction. The BG 3 condition model does not automatically inherit a wall's destruction behavior; Decision 3 states its chosen destruction policy explicitly. No wholesale Globe/Antimagic rewrite.

### Vitriolic Sphere

**Rule profile.** 5.2, Action, 150 feet, 20-foot-radius sphere, Dexterity save. Failure: 10d4 acid now and 5d4 at the end of the target's next turn. Success: half initial damage only. Higher slots add **2d4 to initial damage only** per slot above 4. Instantaneous; delayed residue is not concentration.

**Implementation / placement.** `dnd/spells/evocation.py`: root burst using Fireball's native AoE/save delivery and own `VitriolicResidue` using Acid Arrow's retained-source delayed delivery. Each failed recipient owns a separate 5d4 packet and exact deadline. A later successful cast does not clear someone else's existing residue. No invented persistent acid surface.

**Setup and acceptance.** Three creatures in the burst with failed/successful/immune saves and one outside. Fix rolls: assert 10d4 versus half, then exactly 5d4 only on failed recipients at their own next turn end. Upcast at 5 and 9 verifies 12d4/20d4 initial and unchanged 5d4 later. Affinities are evaluated separately on both deliveries, including a resistance gained in between.

**Awkward interactions / references.** Acid Arrow delayed packets, Evasion save behavior, Sphere/Globe protection, Antimagic suppression, death, caster absence, concurrent residue from two casters and secondary concentration checks. The timed packet's original DC/source cannot be rebound to the current recipient or caster stats. No remaining source-profile doubt.

## Spell cards: level 5

### Antilife Shell

**Rule profile.** 5.1, Action, self, moving ten-foot-radius shell, concentration up to one hour/600 rounds. Non-Construct/non-Undead creatures cannot pass or reach through it; spells and ranged/reach weapon attacks can pass. If the caster's movement would force an affected creature through the shell, the spell ends.

**Implementation / placement.** `dnd/spells/abjuration.py`: moving boundary owner with requester-aware crossing predicate, composed from Wind Wall crossing checks and moving aura geometry. It is not a solid opaque tile ring and does not grant allied immunity. Inspect **each committed caster movement leg/sweep**, including forced movement, not merely old/new recipient membership; crossing can occur with unchanged final membership. No new pathfinder. Decision 9 states initial occupants, movement-through-occupants and magical travel semantics.

**Setup and acceptance.** Caster, living ally, living enemy, Undead and Construct on opposite sides. Drive normal and forced movement into/out of shell; excluded creature types cross normally. Test ranged and reach attacks/casts across it. Move or push caster past a living creature, including a route whose final membership is unchanged: shell ends on the first qualifying sweep. Test canceled movement and suppressed boundary.

**Awkward interactions / references.** Wind Wall's channel-specific crossing, Spirit Guardians relocation, Thunderwave/Shove, Misty Step/Dimension Door, Forcecage, summons of each creature type and overlapping shells. Do not generalize a creature crossing block into blocking arrows, light or all teleportation.

### Conjure Elemental

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Conjure_Elemental): Action, visible unoccupied position within 60 feet, no concentration, until long rest, one active family per caster. Slot 5 has four elemental choices; slot 6+ has four myrmidon choices with no further numeric slot scaling. Decision 1 proposes all eight bodies below rather than implying they already exist.

**Implementation / placement.** `dnd/spells/summoning.py`: family root and form facet; `dnd/summoning/forms.py` authored eligibility/recipe IDs; new `dnd/monsters/elemental_summons.py` for body/action composition. Extend the existing prepared independent-owner path for caster-owned family replacement and an explicit `UNTIL_LONG_REST` lifetime. `sustain=NONE` plus arbitrary duration_rounds does not implement either requirement. Preserve old summon on rejected form/placement/birth/owner admission; retire old one only when new birth can commit.

**Creature work.** The appendix specifies HP, AC, scores, movement, affinities, action packets, local statuses/surfaces, recharge, AI and tests for **four elementals plus four myrmidons**. BG 3 body actions are native monster actions, not extra public spell roots. Do not import non-SRD spells to fill a loadout. Do not accidentally add SRD Air Form/Whelm/Earth Glide to BG 3 bodies.

**Setup and acceptance.** Use the real Game/Encounter/SummoningSystem fixture in `test_bg3_spell_summons.py`, not a factory call alone. Cast every form, advance autonomous allied turns, test a meaningful attack and each special action. Slot 5 rejects myrmidon; slot 6 exposes correct choices; slot 9 has no unintended buff. Recast succeeds once and rejected recast keeps old body. Long rest, defeat, caster death, independent-encounter transfer and Antimagic follow explicitly tested native policy.

**Awkward interactions / references.** Conjure Animals lifecycle, Spiritual Weapon independent owner, Flaming Sphere fields, elemental surface contacts, Silence/visibility/travel restrictions and buff/cure eligibility of Elementals. Form combat techniques add real content work; cast-shell success alone is insufficient.

### Dispel Evil and Good

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Dispel_Evil_and_Good): Action, self, concentration ten turns; attacks by Aberrations, Celestials, Elementals, Fey, Fiends and Undead have disadvantage against caster. Granted touch Action Break Enchantment removes eligible source-owned charm/fear. No tabletop Dismissal/planar return branch. Decision 17 recommends that successful Break Enchantment ends the sustaining spell, using 5.1 where BG 3 documentation is incomplete.

**Implementation / placement.** `dnd/spells/abjuration.py`: own protection condition and granted `BreakEnchantment` action through `ConcentrationActionMarker`. Reuse Protection from Evil and Good source-creature eligibility and prepared control-removal batches. Six creature types are the selected BG 3 profile, not an accidental expansion of 5.1's five. The Break Enchantment wiki documents its literal-Frightened-only behavior as a bug: use semantic aliases for separate spell conditions. No possession owner exists; do not invent a possession system or advertise curing an unrepresented state.

**Setup and acceptance.** Each listed creature type plus Humanoid attacking caster; normal attack/save distinctions. Apply charm/fear from eligible and ineligible sources, including Dissonant Whispers, Fear and Phantasmal Killer. Break only eligible effects at touch range, preserve other effects, spend Action once, and test owner ending according to Decision 17. A rejected removal must not leave a half-cleared control batch.

**Awkward interactions / references.** Protection from Evil and Good, Calm Emotions, Heroism, Power Word Heal, source defeat/unavailable source metadata, hybrid weapon spells and Antimagic suppression. Store enough source-creature provenance at admission to avoid making old effects incurable when their source dies.

### Summon Dragon

**Rule profile.** 5.2, Action, visible unoccupied space within 60 feet, concentration one hour/600 rounds. Draconic Spirit uses slot-scaled statistics and retained caster accuracy/DC. The caster separately chooses shared resistance and breath damage from Acid/Cold/Fire/Lightning/Poison. The body resists **all five**, not only the chosen breath element. Multiattack is floor(slot/2) Rends **AND** Breath Weapon.

**Implementation / placement.** `dnd/spells/summoning.py`, authored forms and proposed `dnd/monsters/draconic_summons.py`. Extend passive `SpellSummonParameters` only with concrete missing casting/choice data. Shared resistance is a caster-owned lease linked to this spell, cleaned on dismissal, replacement, defeat and concentration end; no lingering buff after body loss. Use a typed breath/resistance selection, not a misleading existing facet named `side` or a color-dependent invented damage table.

**Creature work.** Use existing `MultiattackAction` for the slot-scaled Rends. A body-owned cadence condition/handler grants **one free Breath action after the first paid Multiattack of that dragon turn**. That Breath is an ordinary native cone/save action with no additional Action/Bonus Action/Reaction cost and a consumed-once allowance. The normal controller finishes the Rends before selecting the granted Breath and aims it separately. Keep separate ordinary attack and save profiles; no mixed-outcome API, composite action or AI evaluator expansion. Native Multiattack uses equipped slots: author exact bound intrinsic Rend weapon data for its slot, retained accuracy, 10ft reach and damage; merely adding a NaturalAttack action to the creature does not wire it into Multiattack. This is native creature data, not a lootable item. Their action provenance remains separate from the creation spell. Decision 2 records the human's approved sequence and the remaining initiative/choice details.

**Setup and acceptance.** Slot 5/6/7/8/9 bodies, all five breath types and all five shared-resistance choices, including different choices on one cast. Assert exact HP/AC and 2/3/3/4/4 Rends for one Action, followed by one granted Breath for zero further action-economy cost. Primary Rend target dying does not erase the allowance. Reject free Breath before the paid Multiattack and after consumption/own turn end; repeated child attacks or a second Multiattack that turn cannot issue another allowance. Test normal native AI discovering and using the free action, ally collateral, DC/accuracy retention, summon death/concentration cleanup and every resistance.

**Awkward interactions / references.** NaturalAttack, native cone damage/save events, Flaming Sphere retained DC, existing Fly movement, Wet/Ice/Fire exposure, creature-type wards and antimagic. Autonomous allied AI is the prior approved engine model; it differs from the SRD's default-Dodge-unless-commanded clause and must be described as that adaptation.

## Spell cards: level 6

### Blade Barrier

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Blade_Barrier): Action, 60-foot cast range, line up to 120 feet, concentration 60 turns, 6d10 slashing, Dexterity half, difficult terrain. Retain caster DC; BG 3's DC 15/3/10 inconsistencies are documented bugs. Use SRD wall height/width where the BG 3 planar description is silent: twenty feet high, five feet thick, within supported floor geometry. Decision 7 settles cast/entry/turn cadence.

**Implementation / placement.** `dnd/spells/evocation.py` plus existing `dnd/spells/wall_fields.py` field composition. `BladeBarrierZone` uses `WallFieldZone`/`WallDamageSpec` and native difficult terrain. `WallDamageSpec.die` currently permits only 6/8: extend that existing literal to admit 10 and qualify 6d10 through normal preview/delivery, rather than creating another damage-spec class. Wall of Thorns is a damage/terrain reference, not a reason to add opaque optics or its piercing damage. The zone is permeable; no solid wall/blocking construction. Do not inherit `TURN_END` merely because it is another field's default.

**Setup and acceptance.** Cast through an occupied tile, walk through, enter twice in one turn and start the next turn inside. Force saves and measure damage boundaries according to Decision 7. Test half damage, slashing resistance, actual movement cost, line-length and placement rejection, crossing from either side and concentration retirement. Larger or irregular chains outside native wall constraints are not silently accepted.

**Awkward interactions / references.** Wall of Thorns, Wind Wall, overlapping Blade Barriers, forced movement, Freedom of Movement's terrain protection, Antimagic clipping and Globe protections evaluated at actual field/source positions. Do not turn difficult terrain into a stacking speed-halving debuff.

### Flesh to Stone

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Flesh_to_Stone): Action, 60 feet, Constitution save, concentration; **four total failed saves**, with restrained stages after initial failure and subsequent failures, then Petrified. Do not substitute the tabletop three-failure/three-success counter. Decision 5 resolves repeat-success behavior and permanent completion versus full-duration maintenance; BG 3's documented permanence conflicts with its tooltip and is listed as a bug.

**Implementation / placement.** `dnd/spells/transmutation.py`: own staged condition retains DC and consecutive stage state. Compose Restrained penalties with a stage field, not three independent lingering conditions. On agreed final success of the transformation, apply a source-tagged native Petrified lease and detach or sustain it according to Decision 5. Concentration loss before completion clears stages.

**Native Petrified qualification.** Existing `Petrified` applies control/all-type resistance and Poisoned-condition immunity. It does **not** fully implement its description's poison-damage/disease immunity. Add the missing poison damage immunity at that native condition owner if required by the agreed transform; do not claim a nonexistent disease simulator. Retain cure tags so Greater Restoration and suppression target the correct spell-owned transform.

**Setup and acceptance.** Initial success; initial fail plus three subsequent fails; success at each intermediate stage; concentration ending at each stage and after completion. Prove exact restrained penalties, no premature Petrified, completed native defenses, Poisoned immunity versus poison damage, Greater Restoration cleanup and no orphan stage after cure. Test flesh eligibility explicitly rather than treating every Construct as automatically made of flesh.

**Awkward interactions / references.** Restrained, native Petrified, Greater Restoration, Freedom of Movement, Calm Emotions (not a cure), Antimagic, caster death and concentration replacement. Source-specific tagging must preserve unrelated petrification from another owner.

### Freezing Sphere

**Rule profile.** [BG 3 launch](https://bg3.wiki/wiki/Otiluke%27s_Freezing_Sphere_(Launch)) and [portable sphere](https://bg3.wiki/wiki/Otiluke%27s_Conveniently_Portable_Freezing_Sphere): Action, immediate 60-foot launch or create one sphere on an ally within five feet; 10d6 cold, Constitution half, 20-foot-radius explosion and ten-turn ice. Portable sphere can be hurled with an Action to 60 feet and explodes on throw or after ten turns. BG 3 adds no higher-slot damage; do not mix in 5.1's 300-foot/60-foot-radius/40-foot throw profile.

**Implementation / placement.** `dnd/spells/evocation.py`, real item in `dnd/items/created_items.py`. One root with delivery facet, native created-item ownership, retained caster/DC/slot/origin, current holder or floor position and native cold/ice contacts. Item transfer changes location/usable actor, not caster or power. Acid Flask is an action/delivery reference only, not its fixed DC or user-rebound source.

**Lifecycle.** Prepare item retirement and capture the delivery center; detonate only after committed retirement, guarded exactly once. Do not explode in `prepare_removal_state` or `publish_removal_effect`, which can be canceled. Decision 8 defines destruction, suppression at deadline and caster death/rest handling. No duplicate portable spell identity.

**Setup and acceptance.** Immediate launch versus identical portable damage; transfer to a low-INT ally, transfer again, drop, inventory full, throw at valid/invalid range, timed explosion in hand and on floor, destruction, owner removal veto and repeated event delivery. Assert one explosion, original DC/source and current location. Verify ten-turn ice, Wet/cold/fire interactions and no damage upcast.

**Awkward interactions / references.** CreatedItemsLifetime, Goodberry lifetime and transfer, native elemental contacts, Fire/Ice/Steam, Sphere/Globe, Antimagic, source absence and objects caught in explosion. Frozen-water swimming entrapment is 5.1 behavior, not part of this BG 3 profile.

### Irresistible Dance

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Otto%27s_Irresistible_Dance): Action, 30 feet, concentration ten turns, **no initial save**, later Wisdom recovery saves, unable to move/use Actions, attackers have advantage, target attacks and Dexterity saves have disadvantage; Charmed-immune creatures are immune. Decision 6 settles recovery phase and Bonus Action/Reaction channels, which wiki wording does not fully specify.

**Implementation / placement.** `dnd/spells/enchantment.py`: separate `IrresistibleDanceEffect` with charm-immunity/cure semantics, source-owned speed/action availability and roll modifiers. Hideous Laughter supplies native agency/cure patterns, not automatic permission to deny every channel. Do not compose Paralyzed: no automatic melee crits or automatic Strength/Dexterity save failures. Do not copy the old BG 3 missing-repeat-save bug.

**Setup and acceptance.** Nonimmune and charm-immune targets; check no initial save/event, native action/movement rejection and the agreed bonus/reaction behavior. Dexterity save rolls with disadvantage rather than autofailure; Strength save normal. Attack against dancer gains advantage without automatic critical. Drive later fail/success and concentration ending. Exercise a real Counterspell or opportunity reaction under the agreed channel policy.

**Awkward interactions / references.** Charm immunity, Calm Emotions, Protection from Evil and Good source filtering, Power Word Heal, Freedom of Movement (does not wholesale cure dance), Antimagic and duplicate advantage sources. Application to a creature with no meaningful legs is not a new animation/body system.

### Planar Ally

**Rule profile.** [BG 3](https://bg3.wiki/wiki/Planar_Ally): Action, 60 feet, no concentration, until long rest, one active family per caster; Deva, Djinni and Cambion choices. No bargaining, service payment, planar navigation or upcast benefit. Native autonomous allied control follows the earlier summon model.

**Implementation / placement.** `dnd/spells/summoning.py`, existing form/recipe tables and proposed `dnd/monsters/planar_summons.py`; share the concrete rest/family ownership seam required by Conjure Elemental. The appendix defines all three proposed bodies, equipment semantics, spell lists and monster-action adaptations. Decision 1 is mandatory because exact BG 3 loadouts include **non-SRD spells**; those cannot be imported or renamed into allowed dependencies.

**Proposed bounded loadouts.** Deva keeps melee, Concussive Smash and existing Revivify; omit Wrathful Smite. Djinni keeps melee, Sweetplum Gales monster action, existing level-4 Thunderwave and Misty Step; omit Drunken Inhale. Cambion substitutes actual existing Charm Person and Scorching Ray for Fiendish Charm/Rays of Fire with their real SRD numbers; a proposed Draining Kiss adaptation is separately described, not asserted as exact BG 3. These proposals need discussion, not automatic acceptance.

**Setup and acceptance.** Cast each form through the real lifecycle, take autonomous turns, show meaningful legal use of every retained action, local resource/recharge and no caster slot charged for an innate creature cast. Recasing one form replaces the other only on committed birth; another caster's ally is independent. Test long rest, defeat, source death policy, healing/revival and type wards.

**Awkward interactions / references.** Conjure Animals, native natural attacks, caster-origin spell grants, summon inventory/loot retirement, revived allied entities, source-owned charm relationships, Antimagic and encounter transfer. No nested summons or rebinding a summon to its dead immediate summoner is added.

## Spell cards: level 7

### Arcane Sword

**Rule profile.** 5.1, Action, 60 feet, concentration ten rounds. Create a force sword and immediately make a melee spell attack against a creature within five feet of its anchor for 3d10 force. Later Bonus Action moves sword up to twenty feet to a visible spot and repeats the attack. No autonomous body, HP, inventory sword or extra creature turn. Higher slots add no damage.

**Implementation / placement.** `dnd/spells/evocation.py`: caster-owned sword anchor/condition plus granted repeat action. Reuse concentration repeat actions and `EntityDestinationSelection` where it can represent both anchor and victim truthfully. The attack uses caster spell attack modifiers/source but the **sword's** position for reach, line of effect, cover and Globe/Antimagic boundary. `SpellEvent.effect_source_position` already exists; bind it explicitly and revalidate anchor/target after movement. Generic root validation still assumes caster geometry; a narrow remote-origin path is required, not bypassing all validation. Spiritual Weapon strike is only a formula reference: its autonomous natural attack is not this action.

**Setup and acceptance.** Initial hit/miss/critical, attacker beyond normal caster melee reach but victim within five feet of sword, later twenty-foot movement measured from old anchor, target after movement, blocked sight/cover and protected victim. Show one initial Action/slot and one Bonus Action per repeat, no summon entity in initiative, and correct disappearance on concentration end. Decision 10 resolves movement-only/repeat-with-no-legal-victim and source-protection semantics.

**Awkward interactions / references.** Call Lightning repeat action ownership, Moonbeam reposition, native spell attack events, Foresight/Blur target modifiers, Wall of Force, Counterspell only on the root cast as the existing repeated-effect model specifies, and source/anchor Antimagic. Do not charge another slot for each repeat.

### Delayed Blast Fireball

**Rule profile.** 5.1, Action, 150 feet, concentration up to ten rounds; glowing bead, no immediate damage. Base 12d6 plus 1d6 per slot above 7, **+1d6 at each caster turn end while undetonated**. On spell end explode twenty-foot radius, Dexterity half, propagation around corners; damage objects and ignite unworn/uncarried flammables. Touch requires Dexterity save: failure ends/detonates; success allows throw up to forty feet, detonating on collision. Decision 11 defines touch/throw economy and ending under suppression.

**Implementation / placement.** `dnd/spells/evocation.py`; a visible bead item/field with native contact/use action and original caster/DC/lineage/growth retained. Reuse native connected propagation, object damage and ignition, plus created-item retirement where the bead becomes held. Growth remains tied to original caster END, even after transfer. Store growth count, deadline, current location and detonation-consumed state; no replacement of caster clock with holder clock.

**Commit discipline.** Any concentration release/expiry/damage break prepares exact removal and retains cause/payload. Commit retirement first; fire the explosion from committed membership/removal publication (`on_membership_changed` seam), with one consumed guard. Preparation and publication-before-commit may be vetoed. A canceled concentration removal neither explodes nor retires the bead. A postcommit observer failure cannot produce a second explosion.

**Setup and acceptance.** Cast gives no damage; caster END increases base exactly once, other turn boundaries do not. Release, natural expiry, failed concentration, caster defeat and touching failed save each detonate once. Successful pickup/forty-foot throw, transfer/drop and collision preserve growth/DC. Canceled removal, repeated publication and suppressed contributions cannot fabricate explosions. Validate around-corner creature/object damage and ignition restrictions.

**Awkward interactions / references.** Fireball, Glyph's retained source, CreatedItemsLifetime, Wind Wall/solid-wall propagation, Wet/Fire/Oil/Steam, damage to original caster causing reentrancy and Antimagic. This is a new concrete payload owner, not “already done by Goodberry.”

### Forcecage

**Rule profile.** 5.1, Action, 100 feet, one hour/600 rounds, **no concentration and no initial save**. Invisible immobile barred cube up to twenty-foot side or solid box up to ten-foot side. Completely enclosed creatures trapped; partly enclosed/oversize creatures displaced outside. Walking/ethereal escape blocked. Magical escape requires Charisma save; failure **wastes the paid spell/effect**. Dispel Magic cannot remove it. Decision 12 covers supported geometry, bars, formation and destructive interactions.

**Implementation / placement.** `dnd/spells/evocation.py` plus concrete force construction in `wall_constructions.py`/`wall_geometry.py`. Existing dome/straight-panel geometry does not already implement cube fitting and ejection; `WallRing` lacks those preparation functions. Author one axis-aligned square perimeter with explicit interior/ceiling semantics on the supported floor, prepared displacement and committed ownership. Reuse admission/retirement rather than occupancy tile hacks.

**Travel.** Add a local inside-to-outside gate to the native **paid** admitted transfer path. Dimension Door already publishes `PortalTransferEvent` inside paid application. **Misty Step currently directly updates position**: migrate it narrowly to that existing path, preserving its range/visibility/cost rules. Failed CHA escape consumes the attempted Action/Bonus Action/slot but commits no relocation; a discovery-only rejection cannot satisfy that. The magical-exit clause overrides the solid box's ordinary spell-boundary rejection for a supported transfer attempt: let it reach the paid CHA gate, rather than blocking it free at discovery/propagation. Qualify both success and failure from inside the **sealed box** as well as the barred cage. No post-position-change rollback trick.

**Disintegrate.** The general 5.1 Disintegrate rule destroys a Large-or-smaller force creation or a ten-foot-cube portion of a Huge-or-larger one. Forcecage has no Dispel immunity exception to that rule. Plan a qualified force-section removal/breach, not Wall of Force's special automatic whole-root destruction and not blanket Disintegrate immunity.

**Setup and acceptance.** Both shapes; fitting creature, edge/partial creature, oversize and blocked ejection destinations. Reject impossible formation atomically. Walking, missile, reach/spell paths and visibility per Decision 12. Both Misty Step and Dimension Door with failed/successful CHA; resources paid on failed escape. Test internal relocation, entering from outside, overlapping cages, Dispel Magic resistance, qualified Disintegrate breach, expiry and suppression.

**Awkward interactions / references.** Wall of Force, Wind Wall channel distinctions, Antimagic transfer veto, existing Banishment/Dimension Door atomic admission, physical occupant footprint limitations and invisible construction projection. Arbitrary rotations, subinch collision and multiple-floor prisons are not native and must not be smuggled into this batch.

## Spell cards: level 8

### Feeblemind

**Rule profile.** Preferred 5.1 identity (5.2 Befuddlement is the same inventory entry): Action, 150 feet, instant **4d6 psychic on either save outcome**, Intelligence save; failure sets Intelligence and Charisma to 1 and blocks spellcasting and magic-item activation. Ordinary weapon attacks remain available. Persistent, no concentration; every thirty days a recovery save. Heal and Greater Restoration cure it; Wish is not implemented by this plan. Decision 13 covers the absent calendar.

**Implementation / placement.** `dnd/spells/enchantment.py`: retained DC/source and source-owned score constraints plus spell/magic-item admission fact. Tag the effect for ability-score-reduction cures and give Heal an explicit low-level cure semantic; current Heal only clears Blinded/Deafened. Do not make evocation import the enchantment root. Deny active magic-item use, not passive equipment bonuses or nonmagical consumables.

**Score composition.** `ModifiableValue` constraints currently choose the lowest minimum/highest maximum; blindly adding min=max 1 may not win competing constraints. Test ordinary scores, enhancement items and simultaneous score constraints. Add a narrowly specified score-setting precedence at the current value owner only if needed; no string-name branch or permanent base-stat mutation. On cure every removed modifier belongs to this exact effect.

**Setup and acceptance.** Successful save still takes 4d6; failed save takes damage and scores become 1. A high-INT caster loses cast discovery and execution; an existing magic-item action is rejected after application; ordinary melee/ranged weapon and mundane item actions stay legal. Heal and Greater Restoration restore precisely the previous score composition and availability. Caster death/long rest do not prematurely cure the target. Test retained DC on the agreed recovery entry.

**Awkward interactions / references.** Bane/ability modifiers, existing magic-item action ownership, innate spells versus monster breath, Calm Emotions not curing it, Antimagic suppress/resume without altering base stats, immunity to psychic damage versus immunity to the control effect (damage immunity alone is not a blanket save immunity). No language/dialogue simulator.

### Holy Aura

**Rule profile.** 5.1, Action, concentration ten rounds; choose a fixed set of creatures within thirty feet on cast. Each sheds dim light five feet, gains advantage on all saves, and imposes disadvantage on incoming attacks. A Fiend/Undead that **hits** an affected target with a melee attack makes Constitution save or is Blinded until the spell ends. The selected set is not a continuously refreshed moving aura.

**Implementation / placement.** `dnd/spells/abjuration.py`: one cast owner with recipient protection leases, native light source, save advantage and incoming attack disadvantage. Retaliation uses confirmed-hit `ATTACK`/hybrid `CAST_SPELL` handlers and per-lineage dedup like Fire Shield, not `DamageAppliedEvent`: a qualifying zero-damage hit still counts. **Do not copy Fire Shield's five-foot cutoff**; ten-foot-reach melee qualifies. Blindness is a native immunity-aware spell-owned lease with this concentration lineage and retained caster DC.

**Setup and acceptance.** Chosen ally inside thirty feet and unchosen ally there; chosen ally leaves and remains protected, newcomer stays unprotected. Force advantage saves and normal canceled advantage. Fiend/Undead melee hit/miss, ten-foot reach, zero damage, ranged hit and noneligible creature. Exactly one CON save on a hybrid melee spell hit, no duplicate child-attack retaliation. Blind ends with spell and respects immunity.

**Awkward interactions / references.** Bless/Foresight save advantage, Blur/True Seeing (this is not an illusion to bypass), Fire Shield interception, existing light/Darkness, Sanctuary and Antimagic clipping. Concurrent casts are independently owned; one ending does not remove another caster's lease.

## Spell cards: level 9

### Foresight

**Rule profile.** 5.1: touch willing creature, non-concentration, eight hours/4800 native rounds; advantage on attacks, checks and saves; incoming attacks have disadvantage; cannot be surprised. Caster's new Foresight ends their previous one. The source has **one-minute casting time**; Decision 14 must select a supported casting-time adaptation or separately scoped channeling, not silently treat it as an Action.

**Implementation / placement.** `dnd/spells/divination.py`: source-owned recipient effect and caster replacement owner. Add advantage at attack, all save, **Ability.check_bonus and actual skill-bonus owners**, not generic ability modifier_bonus (which would leak into unrelated derived values). Add passive surprise prevention below spells and consult it at both encounter initial reaction lockout and first-turn skip. Existing `CombatantState.surprised` is a flag, not a removable condition.

**Counterspell integration.** Current lower-slot Counterspell uses raw `random.randint`. Route that specific ability check through `Entity.ability_check_bonus(None, selected_source_ability)` and native `roll_d20(RollType.CHECK, parent_event=...)`. Preserve existing casting-source selection, DC and slot/reaction policy. No new D 20 ability-name event field is needed merely for Foresight.

**Setup and acceptance.** Actual weapon/spell attacks, ability-only check, skill check, saves and incoming attacks; conflicting advantage/disadvantage cancels once. Surprised combatant retains initial reaction and takes its first turn. Lower-slot Counterspell receives Foresight advantage; automatic higher-slot counter remains automatic. Recast to a different ally ends only old same-caster lease; another caster's lease survives. Native duration and suppression restore without permanent flags.

**Awkward interactions / references.** True Strike, Bless, Haste, Hideous Laughter agency, Counterspell, surprise initialization versus later grants, encounter transfer and rest-time semantics. No prediction AI or future-event simulation.

### Weird

**Rule profile.** 5.1, Action, 120 feet, thirty-foot-radius sphere, concentration ten rounds. All creatures in area make initial Wisdom save or become Frightened. At each affected creature's turn end, Wisdom save: **success ends effect before damage; failure takes 4d10 psychic**. No forced Dash, no BG 3 immobilization and no later aura entrants. No upcast damage.

**Implementation / placement.** `dnd/spells/illusion.py`: area cast applies independent spell-specific fear leases retaining DC/source. Compose native Frightened with **allow_retreat=True** or its exact non-approach step predicate, plus a local turn-end save/damage handler. The default native Frightened uses zero speed while its source is visible and would violate this profile; sideways/away movement must remain legal while approaching is rejected. Phantasmal Killer is a retained-packet reference, not the rule profile; Fear spell's compelled Dash is not appropriate. Exact source visibility/context still controls native frightened attack/check disadvantage.

**Setup and acceptance.** Ally/enemy initial recipients, successful save, failed save, immune target and later entrant. At next target END: successful recovery takes no damage; failure takes exactly 4d10 and continues. Show normal permitted movement rather than immobilization or mandatory Dash. Cure one recipient while others continue; caster concentration ends all same-cast leases.

**Awkward interactions / references.** Frightened, Heroism, Calm Emotions, eligible Protection from Evil and Good, separate fear identities and Power Word Heal, Antimagic and retained DC. Initial success never admits a damage-only lingering lease. No remaining profile doubt.

### Power Word Heal

**Rule profile.** 5.2, Action, sixty feet, verbal only, one creature; full current maximum HP, ends Charmed, Frightened, Paralyzed, Poisoned and Stunned. If Prone, recipient may use its **Reaction** to stand. No Blinded/Deafened/Petrified cure and no resurrection. Decision 15 selects optional-reaction behavior without NDClient click-to-accept work.

**Implementation / placement.** `dnd/spells/evocation.py`: native healing plus prepared removal of those five semantic condition families, including separate spell-specific charms/fears. Healing prevention affects HP recovery, not automatically the independent cures. Use native agency and reaction-budget admission for standing. `StandUp.model_post_init` rewrites costs to half movement, so passing reaction costs to its constructor is insufficient. Add a narrow configured cost path or concrete reaction-stand action that reuses its legal stand operation; never remove Prone directly to bypass agency/costs.

**Setup and acceptance.** Living creature at 0 HP with all five statuses, prone, available reaction; full HP and only specified statuses removed. Declined/unavailable reaction leaves Prone and no movement spent. Standing spends recipient reaction, not caster reaction, and zero movement. Test No Healing, dead target, unrelated blindness/deafness/petrification and separately owned fear/charm effects. Cure/stand order must allow newly cured agency but reject a still-blocking unrelated effect.

**Awkward interactions / references.** Heal, Greater Restoration's cure batches, native Stand Up, reaction toggles, Phantasmal Killer/Dance eligibility via tags and out-of-turn action ownership. Do not turn an optional reaction into a mandatory free stand by omission.

## Summoned creatures: detailed proposed implementation

This is part of the spell implementation, not a later cosmetic task. The proposed roster contains **twelve body recipes**: eight Conjure Elemental forms, three Planar Ally forms, one scaled Draconic Spirit. Dragon damage/resistance choices are passive parameters, not twenty-five duplicated creature classes. **Decision 1** covers the BG 3 body/loadout proposal, including documented gaps and adaptations. It does not authorize non-SRD spells.

### Shared creature construction and lifecycle

- Compose each `EntityConfig` from ordinary `HealthConfig`, `EquipmentConfig`, ability scores, creature type, size, senses, native action economy and concrete actions/conditions. Use fixed max-HP composition as in the existing spell-summon bodies, not a temporary-HP overlay. AC is the authored final body AC; do not add DEX twice. XP/progression rewards for spell-created bodies follow existing summon policy.
- Form recipes have stable content IDs, action/condition dependencies, faithful provenance and explicit adaptation notes. BG 3-derived creature recipes are not mislabeled as exact SRD stat blocks. `SummonForm.minimum_slot`/family eligibility is authoritative in discovery and execution. Existing form selection is cumulative; if BG 3 higher slots replace rather than merely unlock choices, use a local allowed-form filter instead of changing every summon family.
- Ordinary movement is WALKING. Enable FLYING only through supported native grants/actions; use its normal map obstruction, landing and cost rules. The BG 3 Fly action's eighteen-meter target range is not proof of a permanent sixty-foot free-hover speed. Decision 1 proposes walk 30/fly 60 for the forms explicitly granted Fly, as a labeled native movement adaptation. Other forms retain walk 30; Water's existing swimming eligibility may be authored, but no generic swimming-speed overhaul. Draconic Spirit has exact swim 30/walk 30 and fly 60.
- No direct player-control promise: bodies join the caster's faction/party relationship and take native autonomous AI turns. Their actions, outcomes, target eligibility, movement and recharge must be visible to native AI. A body that only attacks when a test directly calls a private method has not passed.
- Base BG 3 bodies use PB 4; their power is their own authored stats, **not caster DC**. Only Draconic Spirit inherits caster PB/attack/DC. Where a technique publishes a fixed save DC, retain that value unless a source identifies it as a bug; otherwise use the explicit authored body source shown below. Do not silently apply caster DC to every summon.
- Bound armaments are summon-owned equipment/attack data and retire with the body; no farmable +3 flails, maces or scimitars. Prefer real native equipped weapon data for armed forms so mainhand attacks and opportunity reactions work, with an explicit cannot-disarm fact if the current action supports disarm. Mixed elemental rider packets remain native typed damage. For unarmed forms, explicitly configure the existing opportunity reaction to use their designated native basic strike; current generic opportunity reaction assumes `MELEE_MAIN`, so an unequipped NaturalAttack alone does not establish that feature. Qualify this narrow reaction routing rather than pretending it already works.
- Rest-sustained families need explicit `UNTIL_LONG_REST` representation in summon rules/owner composition; the current `duration_rounds:int` is insufficient. Extend the existing independent caster owner, one condition per family, to prepare replacement and retirement atomically. Conjure Elemental and Planar Ally coexist; a same-family recast replaces; different casters remain independent.
- Proposed native cleanup policy for discussion in Decision 1: caster defeat/death or explicit dismissal retires independent family bodies, as the prior approved spell-summon model does; losing ordinary concentration does not. Dragon ends on concentration/body defeat. Long rest retires the two BG 3 families and their inventory/areas; a short rest refreshes only authored short-rest uses. Every own area/local control lease has a documented lifetime on source retirement; do not leave detached fields accidentally.
- Antimagic uses existing summon suppression/contribution rules. Test that suppressed body/action/fields and shared caster resistance agree; no duplicate birth on resumption and no accidental concentration/recast replacement. Encounter transfer uses native immediate-summoner membership requirements, not a new nested rebinding system.

### Numerical body recipes

Scores are STR / DEX / CON / INT / WIS / CHA. BG 3 values are Balanced/summoned variants, not Explorer/Tactician multipliers or hostile NPC variants. Size differences from SRD creatures are explicit rather than accidentally normalized. Native ordinary saves use these score modifiers unless a listed proficiency is authored.

| Form / family | HP | AC | Scores | Type / size | PB, initiative and movement proposal |
| --- | ---: | ---: | --- | --- | --- |
| Air Elemental / Conjure Elemental 5 | 90 | 15 | 14/20/14/6/10/6 | Elemental, Tiny | PB 4; DEX initiative+5; walk 30/fly 60 |
| Earth Elemental / Conjure Elemental 5 | 126 | 17 | 20/8/20/5/10/5 | Elemental, Large | PB 4; initiative−1; walk 30 |
| Fire Elemental / Conjure Elemental 5 | 102 | 13 | 11/17/16/6/10/7 | Elemental, Tiny | PB 4; initiative+3; walk 30 |
| Water Elemental / Conjure Elemental 5 | 114 | 14 | 18/14/18/5/10/8 | Elemental, Medium | PB 4; initiative+2; walk 30, swim 30 proposal |
| Air Myrmidon / Conjure Elemental 6+ | 117 | 18 | 18/14/14/9/10/10 | Elemental, Small | PB 4; DEX+2 and authored+2 initiative; walk 30/fly 60 |
| Earth Myrmidon / Conjure Elemental 6+ | 127 | 18 | 18/10/17/8/10/10 | Elemental, Medium | PB 4; initiative 0; walk 30 |
| Fire Myrmidon / Conjure Elemental 6+ | 123 | 18 | 13/18/15/9/10/10 | Elemental, Small | PB 4; DEX+4 and authored+4 initiative; walk 30/fly 60 |
| Water Myrmidon / Conjure Elemental 6+ | 127 | 18 | 18/14/16/8/10/10 | Elemental, Medium | PB 4; DEX+2 and authored+2 initiative; walk 30/fly 60, swim 30 proposal |
| Deva / Planar Ally 6+ | 136 | 21 | 18/18/18/17/20/20 | Celestial, Medium | PB 4; DEX+4 and authored+4 initiative; walk 30/fly 60 |
| Djinni / Planar Ally 6+ | 161 | 19 | 21/15/22/15/16/20 | Elemental, Medium | PB 4; initiative+2; walk 30, **no Fly** |
| Cambion / Planar Ally 6+ | 82 | 14 | 18/18/16/14/12/16 | Fiend, Medium | PB 4; initiative+4; walk 30/fly 60 |
| Draconic Spirit / Summon Dragon 5+ | 50+10×(slot−5) | 14+slot | 19/14/17/10/14/14 | Dragon, Large | caster PB; initiative policy Decision 2; walk 30/fly 60/swim 30 |

Numerical sources: [Air](https://bg3.wiki/wiki/Conjure_Elemental:_Air_Elemental), [Earth](https://bg3.wiki/wiki/Conjure_Elemental:_Earth_Elemental), [Fire](https://bg3.wiki/wiki/Conjure_Elemental:_Fire_Elemental), [Water](https://bg3.wiki/wiki/Conjure_Elemental:_Water_Elemental), [Air Myrmidon](https://bg3.wiki/wiki/Conjure_Elemental:_Air_Myrmidon), [Earth Myrmidon](https://bg3.wiki/wiki/Conjure_Elemental:_Earth_Myrmidon), [Fire Myrmidon](https://bg3.wiki/wiki/Conjure_Elemental:_Fire_Myrmidon), [Water Myrmidon](https://bg3.wiki/wiki/Conjure_Elemental:_Water_Myrmidon), [Deva](https://bg3.wiki/wiki/Planar_Ally:_Deva), [Djinni](https://bg3.wiki/wiki/Planar_Ally:_Djinni), [Cambion](https://bg3.wiki/wiki/Planar_Ally:_Cambion); Draconic Spirit is the official 5.2 p.166 block.

### Defenses, senses and body traits

**Known gap, not existing support:** `Health.preview_damage_components`/`get_resistance` currently resolve amount+damage type without attack-magical classification. A blanket B/P/S resistance modifier does not implement **nonmagical-attack-only** resistance. Decision 1 recommends carrying existing attack magical provenance into native damage resolution/preview through a small passive classification input, defaulting ordinary calls consistently. Test mundane sword versus Magic Weapon sword, magical natural attack, spell physical damage and unclassified hazard. Do not inspect random parent-event names or apply one context to every mixed packet. This shared gap increases the work beyond merely authoring stats.

| Body | Defenses established by BG 3 creature pages or official spirit block | Senses / additional treatment |
| --- | --- | --- |
| Air Elemental / Air Myrmidon | Resist nonmagical B/P/S, Lightning, Thunder; Poison damage immune | BG 3 Ethereal means cannot be shoved/thrown, **not** ethereal-plane travel. Air Myrmidon permanently armed. |
| Earth Elemental | BG 3 page does not settle affinities | Proposed 5.1 fallback: nonmagical B/P/S resistance, Poison damage immunity, Thunder vulnerability; explicitly pending Decision 1, not verified BG 3 values. |
| Fire Elemental | Fire damage immune | BG 3 Ethereal physical-manipulation restriction. Do not automatically import every SRD resistance. |
| Water Elemental | Resist nonmagical B/P/S and Acid | No automatic BG 3 flight grant or imported SRD Whelm. |
| Earth Myrmidon | Resist nonmagical B/P/S; Poison damage immune | Permanently armed. |
| Fire Myrmidon | Resist nonmagical B/P/S; Fire and Poison damage immune | Ethereal restriction, permanently armed; existing Hellish Rebuke reaction 2d10. |
| Water Myrmidon | Resist nonmagical B/P/S and Acid; Poison damage immune | Ethereal restriction, permanently armed. Poisoned-condition immunity is a separate question from poison damage immunity. |
| Deva | Resist nonmagical B/P/S and Radiant | WIS and CHA save proficiency: both+9. No invented Magic Resistance merely because the SRD Deva has it. |
| Djinni | Lightning and Thunder damage immune; **Prone and Hideous Laughter immune** per BG 3 body source | CHA casting source, DC 17; no blanket charm immunity or imported Air Form/flight from SRD Djinni. |
| Cambion | Resist nonmagical B/P/S, Fire, Lightning, Cold, Poison | STR/CON/INT/CHA save proficiency: +8/+7/+6/+7. Final AC 14 already includes its BG 3 blessing; do not add it twice. |
| Draconic Spirit | Resist Acid, Cold, Fire, Lightning, Poison; immune Charmed, Frightened, Poisoned | Blindsight 30, Darkvision 60, passive Perception 12. Shared resistance is one independent choice for caster. |

Defense sources are the corresponding BG 3 creature pages, which sometimes provide more detail than spell-variant pages: [Air Elemental](https://bg3.wiki/wiki/Air_Elemental), [Earth Elemental](https://bg3.wiki/wiki/Earth_Elemental), [Fire Elemental](https://bg3.wiki/wiki/Fire_Elemental), [Water Elemental](https://bg3.wiki/wiki/Water_Elemental), [Air Myrmidon](https://bg3.wiki/wiki/Air_Myrmidon), [Earth Myrmidon](https://bg3.wiki/wiki/Earth_Myrmidon), [Fire Myrmidon](https://bg3.wiki/wiki/Fire_Myrmidon), [Water Myrmidon](https://bg3.wiki/wiki/Water_Myrmidon), [Deva](https://bg3.wiki/wiki/Deva), [Djinni](https://bg3.wiki/wiki/Djinni), [summoned Cambion](https://bg3.wiki/wiki/Cambion_(Planar_Ally)).

The BG 3 sources inspected do not consistently specify senses or every condition immunity. Proposed explicit fallback under Decision 1: four base elementals use SRD 5.1 Darkvision 60 and the condition lists below where represented; myrmidons use authored Darkvision 60; Air, Earth and Fire Myrmidons retain Poisoned immunity as a labeled adaptation, while Water Myrmidon has none per the 27 October correction; Deva uses SRD Darkvision 120 and Charmed/Exhaustion/Frightened immunity; Djinni uses SRD Darkvision 120; Cambion uses Darkvision 60. Do not claim those fallback/adapted traits were verified on the BG 3 summon page. Native perception and invisibility/darkness tests must distinguish ordinary Darkvision from Blindsight/True Seeing. Unsupported Exhaustion/Grappled/etc. tags are not a promise to implement those systems.

| Explicit fallback condition immunity / senses | Proposed bodies |
| --- | --- |
| Exhaustion, Grappled, Paralyzed, Petrified, Poisoned, Prone, Restrained, Unconscious; Darkvision 60, passive Perception 10 | Air, Fire and Water Elemental, following their 5.1 blocks |
| Exhaustion, Paralyzed, Petrified, Poisoned, Unconscious; Darkvision 60/Tremorsense 60, passive Perception 10 | Earth Elemental 5.1 fallback; native Tremorsense support must be qualified, otherwise an explicit omitted sense |
| Poisoned; Darkvision 60, passive Perception 10 | Air, Earth and Fire Myrmidons as labeled engine adaptation; no blanket imported base-elemental Prone immunity |
| No condition immunity; Darkvision 60, passive Perception 10 | Water Myrmidon per the 27 October correction; poison damage immunity remains |
| Charmed, Exhaustion, Frightened; Darkvision 120, passive Perception 19 with Perception/Insight proficiency | Deva 5.1 sensory/condition fallback |
| **Prone/Hideous Laughter immunity from BG 3**; Darkvision 120, passive Perception 13 sensory fallback | Djinni without adding its SRD spell suite; qualify distinct laughter identity/native Prone alias |
| No added condition immunity; Darkvision 60, passive Perception 11 | Cambion body adaptation |

Summoned existence provenance does not turn every creature attack into a cast of its summoning spell. Creation `EffectOrigin`/`SummonOrigin` stay on existence/lifetime/shared-resistance owners. Natural attacks and intrinsic monster actions use the **body as damage actor**, with their actual native action/magical classification and concrete action origin; their summon-origin record remains separate. Own innate SRD spells use their **own spell IDs/levels**, body's casting source and ordinary SpellEvent/protection rules. Draconic Rend retains the original caster's numerical spell-attack bonus but is the spirit's native attack; current spirit/target advantage applies, not future changes to the original caster's buffs. Do not tag every fist, kiss or breath with the parent summoning spell's level so Globe treats it as that spell. Qualify magical armament/Angelic Weapon provenance and each natural attack's `magical` flag explicitly; do not infer it solely from “summoned.” Shared resistance remains caster-owned.

Intrinsic breath/monster techniques should compose **BaseAction plus native AoE/save/damage events**, not subclass SpellAction merely for convenience. Globe's current SpellEvent blocker treats even BASE_ACTION SpellEvent variants as levelled spell traffic; setting `is_spell=False` or an ACTION origin alone does not avoid that path. Use the real native non-spell owner, or explicitly review/test a necessary origin-aware admission correction; no quiet bypass of every protection. Counterspell sees real creature spellcasts, not every native fist/breath. Tests distinguish summon existence suppression, magical intrinsic effects and actual SRD spell traffic.

**Do not add unsupported tabletop traits by accident.** Air/Water Form sharing creature space cannot be obtained from `gaseous_body` or `non_blocking=True`; end-position occupancy is independently enforced. Whelm needs captured UUIDs/capacity/escape/carry/suffocation owners that do not exist. Earth Glide needs material-filtered traversal and burrowing costs beyond current walking fallback. The proposed **BG 3 loadouts below replace these tabletop traits**. If the human instead selects exact SRD bodies, pause that affected form and replan those owners; no pretending generic Move(BURROWING) supplies them.

### Conjure Elemental: four base bodies

All attacks below consume one Action unless marked otherwise. Multiattacks contain two individually resolved native melee attack children, not one combined damage roll; they pay the Action once. Each of the four base Multiattacks has **Recharge: Per turn**: one use per body's turn, with a native per-turn-use resource/lease reset on that body's boundary. Haste/additional Actions permit other legal strikes, not a second Multiattack that turn. The conditional shocked/prone/burning/chilled bonus **doubles damage dice only, leaving flat STR bonuses unchanged**; native critical dice and each packet's affinity are then resolved independently. Weapon accuracy is an authored body rule and uses the ordinary native attack/target modifiers: proposed PB 4+STR for unarmed physical strikes (Air+6, Earth+9, Fire+4, Water+8), with any BG 3-specific accuracy override to be verified and recorded rather than inferred from displayed damage. Do not confuse attack damage flats with accuracy. Each base form has a BA sixty-foot **Elemental Warp**, composed from native paid teleport with visible unoccupied destination and native travel/protection gates; no extra spell root or unrestricted position update.

**Air Elemental.** Gushing Air: two independently saved jets to a selected target within 60 ft, each 2d6+1 Thunder, DEX DC 15 half. Proposed same-target allocation uses existing repeat-target action support; independent allocations are not silently implied. Primordial Gales: self radius 13 ft,2d6 Lightning, STR save using authored INT DC 10, half on success; failed recipient gains two-turn Shocked. Multiattack: two hits, each 2d4+2 Slashing plus 2d4 Lightning; against designated Shocked, each becomes **4d4+2 Slashing plus 4d4 Lightning**, not a doubled flat or global Lightning vulnerability. Has Fly and designated strike opportunity reaction. Native radius uses exact distance on the current grid, not silently rounded 15 ft.

References: [Gushing Air](https://bg3.wiki/wiki/Gushing_Air), [Primordial Gales](https://bg3.wiki/wiki/Primordial_Gales), [Multiattack](https://bg3.wiki/wiki/Multiattack_(Air_Elemental)), native repeated attacks, Shocking Grasp reaction denial, native modifiers and elemental contacts. **Tests:** two jets with different save outcomes; friendly collateral from Gales; Shocked blocks reaction/penalizes DEX checks/saves then expires; extra dice only for Multiattack while Shocked, unchanged flat, critical stacking; Lightning resistance and Wet composition; flight blockage and Warp paid Forcecage failure. Haste allows a subsequent basic strike but rejects a second same-turn Multiattack. Native AI must use ranged jets when melee is unavailable.

**Earth Elemental.** Soil-Clogged Slam: radius 3 ft impact burst, **separate melee attack against each creature including allies, excluding self**, hit 2d6+6 Bludgeoning and native Prone **with no save** as the source notes; creates two-turn Mud radius 3 ft. Reuse native per-affected-entity attack allocation on one impact center, not a single-target attack with decorative mud. On a 5 ft grid this may frequently hit only one cell; do not quietly enlarge it or drop its recipient semantics. Seismic Strike: self radius 13 ft,4d6 Bludgeoning, DEX authored INT DC 9 half; failure pushes 10 ft through native forced movement and admits three-turn Trembling Legs (source specifies separate CON recovery/application context; recommended same-action CON DC 9 for the rider). Multiattack: two hits each 2d4+5 Bludgeoning, **4d4+5** against native Prone. No flight, no Earth Glide; Warp supplies relocation.

References: [Soil-Clogged Slam](https://bg3.wiki/wiki/Soil-Clogged_Slam), [Seismic Strike](https://bg3.wiki/wiki/Seismic_Strike), Thunderwave/Shove, Prone, native difficult terrain. **Tests:** Slam per-recipient hit/miss/critical, ally collateral if represented within footprint, self exclusion, no Prone save and immunity; occupancy-safe Seismic push against wall/creature; independent damage/push/rider saves; Mud movement cost and expiry; double damage ceases after Stand Up; Trembling Legs score/speed restore exactly; base Earth affinity fallback, including Thunder vulnerability, is tested only if approved.

**Fire Elemental.** Smouldering Touch: radius 3 ft impact burst with **separate melee attack per creature including allies, excluding self**, hit 2d6 Fire, two-turn Burning and two-turn small fire patch radius 3 ft. Preserve per-recipient allocation within the native grid footprint. Erupting Cinder: range 60/radius 10 ft damage burst,4d6 Fire, DEX DC 11 half; its **fire patch is radius 7 ft, one turn,1d4 Fire**, distinct from burst radius 10 ft. Multiattack: two hits each 2d4 Bludgeoning+2d4 Fire; **4d4 Bludgeoning+4d4 Fire** against Burning targets only. No Fly in the inspected summon variant; Warp and walk are its movement. Fire immunity does not grant immunity to enemy control conditions.

References: [Smouldering Touch](https://bg3.wiki/wiki/Smouldering_Touch), [Erupting Cinder](https://bg3.wiki/wiki/Erupting_Cinder), FireSurface, native ignition and Wet. **Tests:** per-recipient confirmed hit/miss/crit, self exclusion and legal ally collateral; Burning ticks/exact duration, Wet prevents/extinguishes, fire on Oil and water produces native contacts, correct B/P/S and Fire packets with different defenses, no effect-specific damage multiplication leaking into fire-surface ticks. Qualify Touch's two-turn radius 3 patch and Cinder's one-turn radius 7 patch separately; neither inherits FireSurface's default 2d4 indefinitely.

**Water Elemental.** Slam: radius 3 ft impact burst, separate attack per creature including allies/excluding self; hit fixed 5 Bludgeoning+2d6 Cold and **Chilled for two turns, no save**, setting up its own Multiattack; small water patch radius 3 ft. Winter's Breath: twenty-foot cone,4d6 Cold, CON authored STR DC 16 half; ice patch two turns; Burning targets rapidly cooled gain three-turn Brittle on the specified save. Capture pre-cooling Burning eligibility before native cold contacts remove it. Multiattack: two hits each 2d4+4 Bludgeoning+2d4 Cold; against Chilled each becomes **4d4+4 Bludgeoning+4d4 Cold**, with independent Cold vulnerability afterward, not a doubled flat or a bonus against every Wet creature. No Fly. Existing swim eligibility may be set to 30 under Decision 1; no Whelm, shared occupancy or suffocation system.

References: [Slam](https://bg3.wiki/wiki/Slam_(Water_Elemental)), [Winter's Breath](https://bg3.wiki/wiki/Winter%27s_Breath), [Multiattack](https://bg3.wiki/wiki/Multiattack_(Water_Elemental)), native water/ice contacts, cone spells and Chill Touch's retained turn-handler pattern (not its no-healing rule). **Tests:** Slam burst per-recipient attacks/self exclusion and no-save Chilled on hit, immunity and miss; cone avoids targets behind origin, CON half, Burning removed/Brittle applied only to eligible recipient, ice slip/terrain expiry, water→lightning exposure, conditional dice-only bonus versus Wet-only, unchanged flat and critical/Cold-vulnerability composition, swim eligibility and blocked Warp. Fixed 5 physical damage must remain a packet even when no die is rolled.

### Conjure Elemental: four myrmidons

Myrmidons do not inherit wild-shape level scaling, hostile NPC extra attacks or usable loot. Their armaments are concrete bound weapon data at the authored final bonuses. Each has the same BA 60 ft Elemental Warp. Air/Fire/Water have supported Fly; Earth does not. Do not add two attacks to every Action merely because a generic hostile creature or Wild Shape wiki lists Extra Attack.

**Air Myrmidon.** Bound flail: hit 1d8+7 Bludgeoning+1d8 Lightning, proposed accuracy+11 (STR 4+PB 4+weapon 3). Electrified Flail adds 1d10 Lightning and on hit CON DC 13 or native Stunned for two turns. Raging Vortex: Action, range 60 ft, **radius 20 ft**, ten-turn field dealing 2d8 Bludgeoning per turn and Silence while inside; **one active Vortex per myrmidon**, prepared replacement preserves old field if new admission fails. Tick phase remains proposed entry+turn-start once per recipient turn, retained membership Silence, explicitly held by Decision 1. Invisibility self once/short rest uses the existing SRD Invisibility root with ordinary attack/cast break rules. Tenacity deals max(STR modifier,1)=4 Bludgeoning on a qualifying melee miss, once per attack, not a fake hit or on Sanctuary rejection.

References: [Electrified Flail](https://bg3.wiki/wiki/Electrified_Flail), [Raging Vortex](https://bg3.wiki/wiki/Raging_Vortex), SilenceZone, existing Invisibility, native on-hit/on-miss event owners. **Tests:** mainhand mixed packets/critical; Stun save success/immunity/cure; Vortex enter/exit Silence and per-turn damage with no duplicate enter tick; short-rest Invisibility refresh; Tenacity miss damage without hit riders; no Tenacity on canceled attack; body retirement removes its owned Vortex per chosen native cleanup policy.

**Earth Myrmidon.** Grounded Thunder Strike: hit fixed 9 Bludgeoning+3d10 Thunder, proposed unarmed accuracy+8; on hit CON DC 13 or native Prone for two turns. Sludgy Sling: self radius 10 ft,2d6 Bludgeoning, DEX DC 13 and **three-turn Mud**; source does not establish half on save, so proposed success prevents damage rather than copying another AoE's half flag. Burrow: BA plus 20 ft movement, destination≤40 ft, impact radius 10ft2d8 Bludgeoning, DEX DC 13; compose a paid destination transfer plus native landing AoE, **not Earth Glide**. Muck to Metal: movement cost 17 ft, four-turn self+2 AC and−20 ft speed; source bugs/cost rounding noted. Recommended use exact numeric cost where native feet support it, otherwise discuss grid rounding before coding.

References: [Grounded Thunder Strike](https://bg3.wiki/wiki/Grounded_Thunder_Strike), [Sludgy Sling](https://bg3.wiki/wiki/Sludgy_Sling), [Burrow](https://bg3.wiki/wiki/Burrow_(Earth_Myrmidon)), [Muck to Metal](https://bg3.wiki/wiki/Muck_to_Metal). **Tests:** Prone save, mixed packets, Mud expiry; Burrow charges both costs once, invalid landing/Forcecage rejection no free blast, arrival clipping/ally collateral; Muck AC/speed modifiers restore and cannot stack itself to infinite AC. No traversal through arbitrary walls/material is promised by the relocation adaptation.

**Fire Myrmidon.** Bound scimitar: hit 1d6+7 Slashing+1d6 Fire; proposed finesse accuracy+11 (DEX 4+PB 4+weapon 3). Scorching Strike adds 1d10 Fire; hit CON DC 13 or two-turn Burning. Cinderous Swipe: cone 17 ft, normal armament packet+2d6 Fire, DEX authored body INT DC 11 half; area packet is not both an automatic melee hit and another full damage roll. Immolation: Action, own concentration three turns, native Haste-style+2 AC/DEX-save advantage/speed and extra Action, with native lethargy on end; exact speed adaptation held in Decision 1. Existing Hellish Rebuke reaction 2d10 Fire and ordinary OA compete for one reaction. No caster concentration is consumed by the creature's self buff.

References: [Scorching Strike](https://bg3.wiki/wiki/Scorching_Strike), [Cinderous Swipe](https://bg3.wiki/wiki/Cinderous_Swipe), [Immolation](https://bg3.wiki/wiki/Myrmidon%27s_Immolation), Haste/HasteLethargyEffect, Hellish Rebuke. **Tests:** finesse accuracy and typed rider crits; Burning/Wet; cone half and no duplicate target hit; Immolation bonus and ending/concentration failure; additional action pays normal attack costs, no infinite activation; one reaction across rebuke/OA and no off-source spell slot charge.

**Water Myrmidon.** Bound trident: hit 1d6+7 Piercing+1d6 Cold, proposed accuracy+11 (STR 4+PB 4+weapon 3). Hiemal Strike adds 1d10 Cold, CON DC 13 or two-turn Chilled. Explosive Icicle: Action, three range 60 ft projectiles, **each rolls a separate ranged spell attack against every creature in its radius 7 ft burst, including allies/excluding self**,3d8 Cold per hit; summoned version uses **INT accuracy+3** (PB 4−1), with native modifiers, not caster/STR accuracy. Creates two-turn radius 7 ft ice. Proposed same-center allocation reuses existing repeated **per-affected-entity** attack scope (three applications to each recipient); **do not** assume independent AoE-center selection already exists or reduce explosions to single-target rays. Healing Vapours: Action, self radius 30 ft, all nearby creatures heal 2d8; if the myrmidon is Poisoned, instead deal 2d8 Poison. Creates **three-turn water**; does not exclude enemies by fiat. No druid wild-shape healing scaling.

References: [Hiemal Strike](https://bg3.wiki/wiki/Hiemal_Strike), [Explosive Icicle](https://bg3.wiki/wiki/Explosive_Icicle), [Healing Vapours](https://bg3.wiki/wiki/Healing_Vapours), native repeated-per-area allocation, healing/ice/water. **Tests:** Chilled affinities and Wet→Frozen transition if approved; adjacent enemy+ally inside each burst, self exclusion, per-ray/per-recipient hit/miss/crit and INT+3 accuracy, two-turn ice; Vapours ally and enemy healing, No Healing, three-turn water, Poisoned alternate branch and poison damage immunity. The 27 October correction removes Water Myrmidon Poisoned-condition immunity through its body data, retaining poison damage immunity and ordinary condition admission; no action exception is needed.

### Concrete new creature conditions and field adapters

These are explicitly **new small content owners**, not claims that all BG 3 statuses exist already. Use native immunity/cure tags and modifiers rather than name dispatch. Default periodic damage phase below is an authored adaptation where source says only “per turn”; Decision 1 approves it together with the loadout. Reuse existing native Prone/Stunned/Haste/Silence semantics; do not globally rewrite those conditions to match every BG 3 tooltip.

| New local content | Proposed native effect / lifetime | Owner and tests |
| --- | --- | --- |
| Shocked | Two target turns; no reactions; disadvantage DEX ability/skill checks and DEX saves | Elemental condition in creature module; exact expiry/cure and no penalty to other abilities; Multiattack queries its semantic fact |
| Trembling Legs | Three turns;−1DEX score,−8 ft speed as published | Source-owned numerical modifiers; actual native speed rounding is explicit; restore with other modifiers still active |
| Burning | Two turns,1d4 Fire at target start; Wet prevents/removes; Help/healing-potion clearing only if approved | Native damage packets and exact source leases; do not add fire vulnerability to express Multiattack doubling |
| Chilled | Two turns, Cold vulnerability/Fire resistance; Wet transition to Frozen is separate | Native affinities; stacking with Wet and immunity resolves once; explicit atomic replacement |
| Frozen adaptation | Proposed one-turn native incapacitating/restrained control for Chilled+Wet; source-specific condition | **Unverified detailed BG 3 profile: held under Decision 1.** If not approved, omit transition and say so, do not advertise complete BG 3 Chilled |
| Brittle | Three turns, vulnerability Bludgeoning/Thunder and 2d6 Cold at target start; only rapid-cooled Burning recipients | Stored power/source; every packet affinity separately; no general cold vulnerability |
| Mud patch | Per-action lifetime: Slam two turns, Sludgy Sling three; source-owned difficult-terrain footprint | Existing environmental area/movement cost; no opaque wall or mud physics |
| Dazed | Two turns, WIS-save disadvantage, no reactions, removes actual DEX contribution to AC; Help cure proposal | Native Equipment AC contribution seam must remove capped/applied DEX, not subtract raw DEX again from heavy armor; narrow fact and tests |
| Raging Vortex | Ten-turn physical field+membership Silence, documented 20 ft radius, one field per body; proposed entry/start cadence | Existing AreaCondition source and prepared replacement; cadence remains a source uncertainty |
| Transmuted to Steel | Four turns,+2 AC,−20 ft speed, movement-funded activation | Exact source modifier cleanup, nonstacking self refresh/rejection and cost tests |

The statuses are based on the linked action pages and their condition descriptions; missing mechanics are stated as proposals. **Do not expand into a general BG 3-status port.** Only implement a local status if its approved creature action needs it. Existing native Wet, Prone, Stunned, Haste, Silence, elemental contacts and healing remain their own owners.

### Planar Ally: exact bounded loadout proposals

**Deva.** Final body above; bound mace melee accuracy proposed+8, reach 5 ft, hit 1d6+4 Bludgeoning+4d8 Radiant. Mainhand Attack at will. Concussive Smash uses the same packet once/short rest and on confirmed hit CON **DC 18** or two-turn Dazed: BG 3 hybrid weapon branch is 8+PB 4+STR 4+2=18, rather than calling 16 the verified hybrid formula. Author that value on this concrete action; no unrelated global hybrid-DC rewrite. Revivify uses the **existing SRD spell root**, once/long rest; keep native target/time/revival rules, not BG 3's global corpse-selection UI or unlimited-revival exploit. Supported Fly and existing Help; no hostile Deva 162 HP/Extra Attack variant. **Wrathful Smite is outside SRDs and omitted**, with no replacement invented solely to retain fear. No imported Change Shape, Commune, Raise Dead or other SRD-Deva dependencies simply because another edition's stat block lists them.

Source: [BG 3 summoned Deva](https://bg3.wiki/wiki/Planar_Ally:_Deva), [mace/action data](https://bg3.wiki/wiki/Deva), [Concussive Smash](https://bg3.wiki/wiki/Concussive_Smash), [hybrid DC rule](https://bg3.wiki/wiki/Dice_rolls#Save_DCs). **Placement:** `planar_summons.py`, bound-item recipe and native spellcasting grant. **AI/setup:** adjacent enemy plus low-HP/downed ally; native AI can choose melee, eligible revival, fly or Help using existing subjective observations. Script legal Revivify if the AI does not prioritize it naturally; do not claim the heuristic is perfect. **Tests:** typed mace crit, Radiant resistance, Daze DC 18 success/failure and heavy/light armor AC, short-rest refresh, one legitimate revival with no caster slot use, body removal retires mace without loot, and Fiend/Undead interaction with Holy Aura/Protection wards.

**Djinni.** Final body above; bound scimitar proposed accuracy+10 (STR 5+PB 4+weapon 1), reach 5 ft, hit 1d6+6 Slashing+2d10 Poison. CHA source DC 17/attack+9. **Thunderwave is actual SRD root at slot 4, at will**, therefore 5d8 under its native upcast rule, not a generic NPC page's base 2d8 display. Misty Step is actual SRD root, BA, native 30 ft range; the BG 3 variant's sixty-foot travel display is not silently grafted onto that spell. Sweetplum Gales is a permitted BG 3 **monster action**, range 60 ft/radius 10 ft, three-turn enemy-only field, STR DC 15 or native Restrained while inside; proposed entry/start recheck and immediate exit release. Source permits **multiple simultaneous Gales per Djinni**: each area has its own three-turn owner/leases; do not copy Vortex's single-field replacement rule. No Fly. **Drunken Inhale is a non-SRD spell and omitted**, not reintroduced as an identically functioning “breath.”

Source: [summoned Djinni](https://bg3.wiki/wiki/Planar_Ally:_Djinni), [body/scimitar and About Djinn immunities](https://bg3.wiki/wiki/Djinni), [Sweetplum Gales](https://bg3.wiki/wiki/Sweetplum_Gales), [excluded Drunken Inhale](https://bg3.wiki/wiki/Drunken_Inhale). **Placement:** `planar_summons.py`; ordinary innate spell resources plus local membership field. **AI/setup:** two adjacent enemies near an ally, enemy crossing the field and blocked path requiring legal Misty Step. **Tests:** native Thunderwave damage/save/push/object rules at 4, no slot drain from caster, Lightning/Thunder immunity, **Prone/Hideous Laughter immunity without blanket Charmed immunity**, poison-resistant targets, restrained cure/immunity/exit, **two Gales centers with independent 3 turn expiry/leases**, field source retirement, paid Misty Step gate and no flight movement choice. No intoxication/dialogue system.

**Cambion.** Final body above; proposed CHA casting source DC 15/attack+7. BG 3 Fiendish Charm and Rays of Fire are explicitly **non-SRD spell identities**. Proposed substitutions are actual **Charm Person** (slot 1,30 ft, Humanoid only, combat save advantage) and **Scorching Ray** (slot 2,120 ft, three rays of 2d6 Fire), with real existing identities/numbers. These differ from BG 3's 60 ft charm and three 3d6 rays and must be labeled as adaptations. Give ordinary innate at-will resources as the proposed BG 3 no-slot combat model, not shared caster slots. Draining Kiss is a BG 3 monster action: proposed Action at 30 ft, WIS DC 15, failed save 5d10+5 Psychic, no half on success unless verified; requires this Cambion's active Charm Person lease and ends that exact charm after its damage. That prerequisite substitution is explicit Decision 1, not “Fiendish Charm under another name.” Supported Fly; no unlisted weapon loadout invented to fill the menu.

Source: [summoned Cambion](https://bg3.wiki/wiki/Planar_Ally:_Cambion), [body](https://bg3.wiki/wiki/Cambion_(Planar_Ally)), [Fiendish Charm](https://bg3.wiki/wiki/Fiendish_Charm), [Rays of Fire](https://bg3.wiki/wiki/Rays_of_Fire), [Draining Kiss](https://bg3.wiki/wiki/Draining_Kiss). **Placement:** `planar_summons.py`, existing root grants and own kiss action. **AI/setup:** enemy Humanoid plus non-Humanoid enemy and ally source of charm. **Tests:** three 2d6 rays, correct CHA accuracy, Humanoid eligibility, caster/source-owned charm prerequisite (another ally's charm cannot fuel kiss), save/damage/cure order, charm immunity, Psychic immunity still follows the agreed consumption rule, passive AC 14/Mage Armor interaction, flight and source cleanup. If this adapted kiss is not wanted, omit it explicitly; do not import a banned spell to make it work.

### Summon Dragon: Draconic Spirit

**Exact body.** Large Dragon, STR 19/DEX 14/CON 17/INT 10/WIS 14/CHA 14. AC 19/20/21/22/23 and HP 50/60/70/80/90 at slots 5–9. Walk 30, Fly 60, Swim 30; Blindsight 30, Darkvision 60, passive Perception 12. PB equals original caster PB. All five elemental resistances; Charmed/Frightened/Poisoned condition immunity. No imported young/adult dragon breath recharge, legendary resistance, frightful presence, bite/claw/tail suite or extra elemental Rend rider.

**Actions.** Rend: native melee attack, reach 10, **original caster's selected-source spell attack bonus**, hit 1d6+4+slot Piercing; ordinary native hit/crit/target defense events. Breath: every creature in 30 ft cone, DEX retained caster DC,2d6 chosen element, half on success. The element is chosen at cast, not opportunistically switched after seeing targets. Existing Multiattack performs2/3/3/4/4 Rends at slots5/6/7/8/9 for one Action; its condition grants **one subsequent free Breath** during that dragon turn. A standalone Breath without that allowance, if exposed, retains its normal Action cost. No unlimited zero-cost Breath template remains on the body.

**Concrete condition/handler.** Body-owned `DraconicBreathCadence` records whether the allowance was issued this native turn and whether it remains available. Listen to this body's exact paid outer Multiattack `ActionEvent` (`EventType.BASE_ACTION`, EFFECT, native behavior identity/source UUID and `action_economy_spent`); ignore child ATTACK events and rejected/unpaid casts. EFFECT is emitted before the Rend loop, but native controller discovery resumes only after that loop returns, so the separate Breath is then available without any scheduler. A later EFFECT handler may still cancel that root: retain its exact grant lineage and use native root CANCEL handling to revoke that pending grant/action and its issued state, without clearing any other root's allowance. Do not register a COMPLETION handler: EventQueue skips gameplay handlers there. Grant one exact action UUID using existing condition/action ownership patterns; consume the allowance at the outer Breath admission/cost seam once, not per AoE recipient. Keep the issued-this-turn fact after consumption so another Multiattack cannot regrant it. Expire unused allowance/reset at the body's own turn boundary; remove its exact action/handler with the owning body/condition and respect suppression. A dead Rend victim stops remaining Rends under existing Multiattack behavior but does not erase an otherwise legal free Breath. Preserve normal agency/range/visibility/area requirements explicitly even though this Breath has no action-economy cost.

**AI and preview reuse.** Multiattack keeps the existing repeated melee-attack profile. The granted Breath keeps the existing cone/save profile and ordinary native target selection. Native AI discovers it after Multiattack and can spend the one allowance using its normal action loop. Each preview describes its actual action; Multiattack's description states that it grants the free Breath. Aggregate scoring/preview of a hypothetical combined action is not required. **Summon Dragon stays rank 2.** Remove the earlier mixed-outcome/SDK/AI-contract expansion from this spell's scope.

**Shared resistance.** A separate caster lease of exactly one chosen type, active only while its spell/body owner exists and contributions are unsuppressed. Breath and shared type are independent. Example: Fire breath with caster Poison resistance, while body still resists all five. Do not copy a generic spell body damage choice into both fields automatically.

**Testing / AI.** Real autonomous turns at scaling thresholds: one Action spent on native Multiattack, real two/three/four Rend events, then ordinary AI selects the granted free Breath and each cone recipient saves. Assert one allowance after the first paid Multiattack, zero further action/reaction cost, no regrant from children/duplicate delivery/a second same-turn Multiattack, single consumption across multiple AoE recipients and own-turn expiry. Preview changes nothing. Include rejected/unpaid Multiattack and a deterministic later-EFFECT veto after the cadence handler: the paid cost may remain spent, but the canceled root leaves no free Breath or stale issued state. Also test invalid Breath aim, primary-target death, body defeat/suppression/incapacitation, Foresight/Blur/Sphere/Globe and ally collateral; normal invalid-choice admission must not consume the allowance. Verify retained DC/accuracy, current body emission and separate ordinary profiles. Cross breath/shared choices and native movement cases as above. Caster down/death, concentration replacement, body defeat and canceled replacement must clean or preserve shared resistance with owner state.

### Creature acceptance matrix

| Boundary | Required observable scenario |
| --- | --- |
| Birth | Each agreed form is discoverable at correct slot, materializes once through SummoningSystem, has exact final HP/AC/type/size and joins native initiative/faction |
| Basic offense | Each form takes an autonomous turn against a real target; native legal hit/miss/critical/save and affinities are observed, with one intended resource cost |
| Special offense/support | Every authored special action gets at least one legal public execution and its meaningful alternate outcome: save/immunity, range, blocked travel, healing prevention, recharge or source prerequisite |
| Defense | Mundane and magical B/P/S distinguished; listed elemental affinities and condition immunities; Darkvision/Blindsight versus invisibility/darkness; wrong creature type not protected by a ward |
| Movement | Supported walk/fly/swim choices, occupied/blocked destinations, no illegal free hover/burrow, teleport paid failures and field entry/exit |
| Ownership | Same-family committed replacement, rejected replacement, different family/caster independence; concentration/rest/defeat/dismiss cleanup and encounter transfer |
| AI | Real Advance turns exercise the action choices; outcome facts use subjective recipients and no hidden defenses; scripted special-action execution is separate from claims of AI tactical preference |
| Public surface | Form and damage/resistance facets, creature actions and inventory/fields are projected through existing server choices/events; previews are pure and stale/unauthorized choices fail |

## Remaining decisions: one numbered register

These are the **only decision numbers** in this plan. Spell cards refer to them by number. Recommendations are not individual user answers. The latest instruction authorizes implementing the recommended defaults. Source uncertainties remain distinguished from confirmed rules; escalate only a concrete scope/architecture departure that cannot be handled by those defaults.

1. **Summon roster, combat loadouts and bounded body adaptations.** Recommend all eight BG 3 Conjure Elemental bodies and all three BG 3 Planar Ally bodies in the appendix, plus the official Draconic Spirit, using native autonomous allied AI. This makes creature content a substantial part of the batch. Keep permitted BG 3 monster actions; exclude Wrathful Smite, Drunken Inhale, Fiendish Charm and Rays of Fire as non-SRD spells. Deva simply loses Wrathful Smite; Djinni loses Drunken Inhale; Cambion uses real Charm Person/Scorching Ray and the explicitly adapted kiss prerequisite. Confirm whether that is preferable to a smaller SRD-body roster; **a smaller roster is a scope/profile change, not already chosen**. Recommend authoring the appendix's explicit numeric and senses/immunity fallbacks, native Prone/Stun/Haste behavior, ordinary supported flight, bound equipment/no loot, exact conditional nonmagical defenses, native caster-death cleanup and labeled grid-size/cadence adaptations. The unverified Earth affinity, Vortex cadence, Chilled→Frozen details, attack accuracy overrides and unusual movement costs must be pinned or explicitly accepted as the proposed adaptations before those actions are coded. Source-verified Vortex radius 20/single-field, Slam no-Prone-save and icicle per-recipient explosions are **not** open questions to replace with convenient invented rules. Recommend a one-turn native Frozen control only if the human wants that BG 3 combo; otherwise explicitly omit that transition instead of inventing an exception. No SRD Whelm/Earth Glide/Air Form port, no full BG 3 status engine. Conditional damage provenance and the required local status/field owners are real bounded additions; if their exact form exceeds the agreed budget, re-rank/re-scope the affected creatures openly rather than shipping empty loadouts.

2. **Summon Dragon: attack sequence decided by the human; remaining initiative/choice details.** **Approved direction:** use existing Multiattack for floor(slot/2) Rends; a condition/handler grants Breath as a free action after the first paid Multiattack of the dragon turn. One allowance, consumed once and expired on own turn end. Rends and Breath use their ordinary separate targeting, outcome profiles and AI discovery; no combined action, mixed-outcome metadata, AI evaluator rewrite or associated SDK/schema change. Summon Dragon remains rank2. Retain the existing Multiattack primary target; choose Breath's cone aim when that separate action is used. Remaining recommendations: SRD immediately-after-caster initiative if existing order supports narrow insertion, otherwise normal autonomous summon initiative as an explicit adaptation; supported native60ft Fly/swim30; independent breath/shared-resistance typed choices. The small choice-facet representation, if needed, is separate from the rejected combined-outcome proposal; do not disguise a return to that proposal as a prerequisite for free Breath.

3. **Resilient Sphere interaction matrix.** Verified: three-turn invulnerability, half speed, enemy DEX/ally bypass, occupant cannot cast spells or deal damage. Recommendation: prohibit **all occupant spellcasting including self Cure Wounds**, outward attacks/damage and effects crossing either direction, including incoming healing/control; allow harmless native movement, Dodge, Dash/Disengage/Stand Up and self-only mundane item interaction. A self healing potion or already attached self effect may operate if it does not cross the boundary and casts no spell; already attached ongoing effects keep their clocks but cannot deal damage while invulnerability is active. No blanket cleansing or automatic concentration break for occupant. Instant-kill effects crossing boundary are rejected, not treated as damage. Existing self conditions remain and can expire/cure under their own rules. Allow native Dispel Magic; qualify Disintegrate as explicit destruction of this force sphere using its general force-creation rule, ending the effect without damage to occupant. Antimagic suppresses the condition/boundary temporarily; no separate rolling/pushable sphere body. This is an explicit bounded engine matrix where BG 3 docs are incomplete, not claimed source certainty. Confirm it before implementation. Tests must distinguish rejected self healing spell from permitted self mundane potion.

4. **Phantasmal Killer save/damage cadence.** BG 3 sources establish per-turn psychic damage and fear-style immobilization but not the complete phase/order. Recommend initial WIS save, then at target END a retained-DC WIS recovery save; success ends without that tick, failure deals 4d10(+upcast) and continues. This uses 5.1's save-before-damage ordering with BG 3's damage scaling/control, labeled as fallback. Do not accidentally deal damage on application plus another tick the same turn or omit repeated saves.

5. **Flesh to Stone completion and recovery.** Four total failures is verified BG 3; tooltip/permanence is disputed/documented as a bug. Recommend initial CON failure gives stage 1, three later target-END failures advance to Petrified; any repeat success clears the staged process. After completed fourth failure, detach the final tagged Petrified effect from concentration and keep it until an eligible cure; before completion, losing concentration clears stages. This is a deliberate bounded permanent-result adaptation, not an assertion that every BG 3 patch behaves identically. Recommend fixing native Petrified's missing poison-damage immunity at its existing owner, with no new disease simulation. Confirm flesh eligibility and completion persistence together.

6. **Irresistible Dance channels and recovery.** Verified BG 3 text says unable to use Actions or Move and later WIS saves; Bonus Actions/Reactions are not fully established by the cited pages. Recommend deny Actions and voluntary movement, preserve Bonus Actions/Reactions unless another native condition blocks them, and save at target END. That follows the narrower documented behavior and avoids importing Hideous Laughter's full-turn denial or Paralyzed's automatic failures/criticals. Charmed immunity still rejects the effect. If complete incapacitation is desired, choose it explicitly instead of inheriting it by convenience.

7. **Blade Barrier exposure schedule.** Recommend cast-time damage for occupants, then entering or starting a turn in the field, maximum once per recipient turn across entry/start contacts from the same wall; separate casts remain independent. Retain 6d10/DEXhalf and caster DC. Source documents field damage but does not settle every same-turn contact in this engine; this cadence is an authored adaptation. Do not inherit Wall of Thorns TURN_END accidentally. Confirm whether cast exposure counts toward that turn's contact gate; recommendation yes.

8. **Freezing Sphere payload ending and suppression.** Recommend ten original-caster native turn intervals, independent of holder transfers; the timer keeps running while suppressed. At deadline retire the sphere exactly once; if its center is suppressed, produce no magical blast and no deferred explosion on leaving Antimagic. Throw/destruction outside suppression consumes and explodes once at current impact/location; rejected retirement consumes nothing. Recommend caster death/rest cleanly retire an unthrown sphere using the same ending policy, rather than retaining an unowned item forever; this is an explicit native-lifetime adaptation. Distinguish administrative shutdown/failed birth (no blast) from gameplay destruction. Confirm suppression/death/rest cases, which the BG 3 portable-page summary does not fully establish.

9. **Antilife Shell occupied formation and travel.** Recommend no damage/ejection on cast; initially enclosed living creatures may remain but cannot cross the boundary. Boundary blocks ordinary/forced affected-creature crossings from either direction; Constructs/Undead bypass. Caster movement that sweeps the shell through an affected creature ends it before that crossing would trap/push the creature. Canceled movement does not end it. Magic teleport does not cross the physical boundary and remains legal unless another ward rejects it. Ranged/reach weapon and spell paths remain legal. This avoids adding an unsupported “teleport counts as walking through every intervening tile” exception.

10. **Arcane Sword remote geometry and movement-only action.** Recommend authoritative sword anchor for reach/cover/line-of-effect/recipient protection; original caster supplies current native spell attack modifiers and selected source. Initial attack is part of cast. Repeat Bonus Action may move up to 20 ft to a visible legal anchor even if no victim is attacked; an optional victim within 5 ft is then attacked. Current entity+destination selection may need an optional-entity branch for movement-only repeats; use its existing authoritative validation rather than creating a summon body. Suppression at sword anchor disables attack; suppression at caster prevents using a magical granted action under native rules. No independent autonomous attack or second slot cost.

11. **Delayed Blast Fireball touch/throw and ending policy.** Recommend caster-END growth includes casting turn, exactly as 5.1 says. A native Action touches/handles the visible bead; failed DEX immediately ends/detonates after committed owner retirement; success offers same-Action throw up to 40 ft or leaves a held payload. Later throw uses Action. Merely walking near the point is not touching. This preserves the source branch without building a generic collision simulator. Concentration release/loss and natural expiry outside Antimagic explode once; suppressed clocks continue, and a spell ending while its bead is suppressed retires without blast or deferred release. Dispel Magic is a spell-ending cause and therefore detonates if not suppressed; administrative rollback/shutdown is not a gameplay ending. Original caster remains growth/DC/source owner after pickup. Confirm this source/engine boundary before coding.

12. **Forcecage shape, bars, size and destructive interaction.** Recommend axis-aligned maximum 20 ft cage or 10 ft box on the current floor, using selected shape/size and existing construction projection; no rotations/subinch physics/multiple floors. Use native Size nominal space for the **formation fitting check only**, not a new global multi-tile creature-occupancy system. Plan outward displacement to fully exterior legal positions before commit; impossible ejection rejects formation atomically. Barred form blocks creature walking/reach across the perimeter but permits native ranged-projectile/spell/vision channels; box blocks all crossing spell/matter channels while remaining visually transparent as invisible force. This is a declared coarse bars adaptation. Both forms gate paid inside-to-outside magic with CHA and cannot be dispelled. General Disintegrate creates a qualified 10 ft breach in the larger cage or destroys a sufficiently small box/creation; do not inherit Wall of Force's whole-root destruction for every size. A breached geometry must actually permit escape, and remaining sections retain owner/lifetime. If this section/breach work does not fit the existing construction owner without a new spatial subsystem, mark Forcecage rank 3 and discuss before implementing; do not quietly make it invulnerable or remove the barred form.

13. **Feeblemind's thirty-day recovery.** The engine has rounds/rest, no world-calendar owner; thirty rests are not necessarily thirty days. Recommend persistent effect plus exact Heal/Greater Restoration cures, and an explicit GM/native elapsed-time recovery operation that performs the retained-DC INT save when externally adjudicated thirty days have passed. It must not be a free player action or an invented rest counter. If no external time adjudication is acceptable, decide whether to authorize a separate time-owner task or explicitly omit the thirty-day branch as an engine adaptation; do not silently shorten it to combat rounds. Until chosen, this recovery behavior remains unresolved and must not be reported fully implemented.

14. **Foresight's one-minute cast and long duration.** Recommend an explicit **Action casting adaptation** for this tactical engine, preserving eight-hour/4800 native-round duration and one same-caster active effect. There is no existing one-minute cast scheduler; do not invent ten-round channeling or an out-of-combat-only prohibition simply to appear rules exact. If preserving long casting is required, re-rank/replan that capability before coding. Native round/rest progression is not a new wall-clock calendar; document how the existing engine ages long-duration effects rather than promising real-time eight-hour scheduling.

15. **Power Word Heal optional Reaction stand without acceptance UI.** Recommend a **persistent standard recipient reaction toggle registered before the spell**, alongside ordinary reaction setup in `dnd/player/session.py`, `dnd/scenarios/encounter_assembler.py` and summon composition, with one stable semantic identity such as `reaction.stand_when_healed`. Native session toggles require a registered handler UUID; a handler first created and auto-fired inside the heal cannot honor a pre-disabled preference. Power Word Heal publishes a narrow post-heal/post-cure stand offer to that existing reaction owner; introduce only the passive offer/event data actually needed at the native reaction seam. Default automatic when enabled, Prone and legally able after cures; disabled/unavailable leaves Prone. It consumes recipient Reaction and zero movement and respects remaining agency blocks, including No Healing cases with independent successful cures. No NDClient click-to-accept work. Add a narrow reaction-cost stand configuration because current StandUp initialization overwrites passed costs. Verify pre-cast disabling through the real session reaction command. If explicit per-cast acceptance is desired instead, choose a persistent native offer/window before implementing; do not promise both immediate automation and a nonexistent temporary-toggle preference.

16. **Aura of Life caster and time edges.** Recommend resistance/max-HP prevention for caster+allies, but start-turn 1 HP only for allied recipients as the 5.2 wording says. Native caster incapacitation ends concentration, so do not invent a special self-revival exception for a downed concentrating caster. Existing native duration progression supplies 100 rounds; no ten-minute wall-clock scheduler. Keep preexisting max-HP loss and gate future mutations only. This is mostly a confirmation of a literal source/native reading rather than a request for a new system.

17. **Break Enchantment ending.** BG 3 protection and granted action are documented; the exact action's concentration-ending behavior is not fully established in the inspected summary. Recommend successful eligible Break Enchantment ends Dispel Evil and Good, using 5.1's explicit rule. No valid eligible effect means no advertised executable cure; rejected prepared removal must leave original protection/controls intact. Keep six BG 3 protection types including Aberration and semantic fear aliases; do not copy documented BG 3 exclusions/condition-name bugs.

## Tests, setups and validation lanes

Follow [HOW_TO_TEST.MD](../../HOW_TO_TEST.MD). Every test starts with requested behavior, caller boundary, input and observable result. Use the smallest real owner that proves the effect, then integrated turn/worker tests for multi-owner behavior. Do not test private call order, object layouts or fixed spell census as a substitute for gameplay. Do not add 22 superficial “root exists” tests and call the work qualified.

### Existing fixtures and references to read before writing tests

| Need | Actual current test reference |
| --- | --- |
| Combatants, save outcomes, native control and buffs | `tests/engine/test_bg3_rank_one_two_spells.py`; `tests/manual/spell_regression_support.py` |
| Moving fields, suppression and elemental contacts | `tests/engine/test_bg3_spell_fields.py`; `test_antimagic_retained_contributions.py` |
| Temporary items and retained source | `tests/engine/test_bg3_spell_items_and_repeats.py` |
| Confirmed hits, hybrid spell attacks and source packets | `tests/engine/test_bg3_spell_hit_riders.py` |
| Game/Encounter/SummoningSystem and autonomous bodies | `tests/engine/test_bg3_spell_summons.py`; `test_summoning_lifecycle.py` |
| Real mixed-system encounter turn progression | `tests/engine/test_bg3_spell_integrated_encounter.py` |
| Walls, movement, owner veto and retirement commit | `tests/engine/test_wall_of_fire.py`; `test_remaining_walls.py`; `test_wall_retirement_commit.py` |
| Paid travel and atomic positioning | `tests/engine/test_banishment_dimension_door.py` |
| Pure preview, actor authority, stale choices and repeat/item actions | `tests/player/test_bg3_spell_transport.py`; `test_compact_choices.py` |
| Spell learning / class list | `tests/progression/test_bg3_sorcerer_spell_learning.py` |
| Counterspell and healing legacy contracts | `tests/manual/test_50_counterspell_engine_contract.py`; `test_136_healing_spell_legacy_contract.py` |
| Composition/import policy | `tests/architecture/test_spell_catalog_composition.py` |

There is no `tests/engine/conftest.py` or `tests/server` directory to inherit fictional fixtures from. Reuse local named setup helpers where useful. Use fixed native dice faces/forced-save support and real turn boundaries; no probability assertions, sleeps, network calls or monkeypatching implementation internals merely to prove a constant.

### Proposed test files and coverage ownership

These filenames are proposed additions, not files that currently exist. Split by behavior only where it keeps scenarios readable; no requirement to create every file if existing nearby suites are clearer.

| Proposed file | Spell/owner acceptance cases |
| --- | --- |
| `tests/engine/test_high_level_spell_controls.py` | Charm Monster; Killer; Dance; Flesh to Stone; Weird; Feeblemind damage, constraints, admission and cures |
| `tests/engine/test_high_level_spell_support.py` | Aura of Life; Holy Aura; Foresight; Dispel Evil and Good; Power Word Heal; max-HP/check/surprise/stand integration |
| `tests/engine/test_high_level_spell_fields.py` | Blade Barrier; Antilife Shell; Sphere matrix; Arcane Sword anchors; Forcecage formation, channels and paid escape |
| `tests/engine/test_high_level_spell_payloads.py` | Vitriolic residue; Freezing Sphere; Delayed Blast Fireball source, timers, transfer and exact-once committed ending |
| `tests/engine/test_high_level_spell_summons.py` | Three roots and twelve approved bodies; lifecycle, creature action/resource/AI and shared dragon resistance |
| `tests/player/test_high_level_spell_transport.py` | Typed facets, multi-target/remote/portable actions, dragon's granted free Breath availability/consumption, caster authority, stale choice, preview purity and record/replay |
| `tests/progression/test_high_level_spell_learning.py` | Newly exposed roots at correct class levels under existing progression policy; source-list differences documented, no new Draconic subclass feature grant |

### Required cross-spell scenarios

- **Control/cure encounter:** cast Killer, Weird, Dance and Charm Monster on separate real recipients; Heroism/Calm Emotions/Protection immunity and clearing/prevention; Break Enchantment source filtering; Power Word Heal cures exactly its listed semantic states; Greater Restoration cures Feeblemind/Petrified and Heal cures Feeblemind, **not Petrified**. Do not expect every charm/fear cure to remove an unrelated root owner or another caster's effect.
- **Protection/boundary encounter:** Globe, Antimagic, Sphere and Forcecage with weapon/spell/natural/breath packets. Exercise emission at sword, field and item positions, not just caster position. Misty Step and Dimension Door paid failed/successful escapes, and a new summon attempting Elemental Warp. No hidden-blocker details leak in previews/errors.
- **Health encounter:** Aura of Life plus existing Life Drain owner, Harm, Aid and No Healing; PWH cures independent from HP recovery. A zero-damage Holy Aura melee hit still causes the Fiend/Undead save; a ranged hit does not. A ten-foot-reach melee hit qualifies once.
- **Elemental encounter:** Water/Ice/Fire/Oil/Steam and Wet with Vitriolic/Freezing/Delayed Blast packets and approved body techniques. Typed resistance/vulnerability applies per native packet, not duplicated by preview or a combined roll. New statuses cannot globally change existing spell damage outside their declared semantics.
- **Ownership/retirement encounter:** old summon or condition survives rejected replacement; successful replacement has one body; canceled concentration removal cannot detonate a bead; repeated committed publication cannot explode twice; transfer retains original DC/clock; caster/source defeat and encounter transfer obey explicit owner policies. Long rest removes the two independent summon families and their bound items/areas as agreed.
- **Native autonomous combat:** each summon root produces a body that acts through real Advance. Dragon uses ordinary Multiattack, then discovers and uses the condition-granted free Breath, with one total Action spent and separate normal profiles/recipient sets. Test the spent-Action state still exposes a legal free Breath, single allowance consumption and own-turn expiry. Every special creature action also has deterministic public execution coverage; tactical AI preference and action legality are separate claims.

### Native server/contract acceptance

Use real worker choice/preview/command dispatch from the current player transport tests. Cover each new **shape of behavior**, not a transport test for every constant: multi-target Charm Monster, sword entity+destination, two Sphere modes/real item throw, cage form/size, summon form and dragon two-element choices, granted Break Enchantment, optional reaction stand and dragon's condition-granted free Breath with its normal AoE preview. Preview must not roll, spend, unlock an allowance, grow, birth, move or detonate. Stale or unauthorized choices fail; record/replay uses authoritative events rather than materializing a second summon.

Catalog/condition/action definitions must resolve actual dependencies and stable IDs. Native descriptors explain approved adaptations and do not expose internal planning labels to players. Use the repo's actual class learning sources and selected version-list facts; the inventory table is not permission to invent extra subclasses or rework progression. Reuse existing contracts for dragon Multiattack/free Breath; no mixed-outcome field or associated SDK/schema generation is planned. Any independently necessary, approved choice-facet change follows existing generators and validation. Do not hand-edit protocol fingerprints or bump a schema number by guess. Existing contract shape changes must be explained explicitly, with no NDClient implementation.

In particular, current Draconic Sorcerer progression is the 5.1 line with Draconic Presence at 18, not the 5.2 subclass feature granting Summon Dragon. Wizard access is in scope; a new Sorcerer subclass grant is **not** silently included. Listed 5.2 additions/removals on other class lists are source context, not authorization to replace existing edition-specific progression.

### Commands and baseline discipline

Run in the Linux worktree, using the existing environment:

```bash
UV_PROJECT_ENVIRONMENT=/home/tommaso/.cache/dnd-engine/venv uv run --no-sync python -m pytest tests/engine/test_high_level_spell_controls.py tests/engine/test_high_level_spell_support.py tests/engine/test_high_level_spell_fields.py tests/engine/test_high_level_spell_payloads.py tests/engine/test_high_level_spell_summons.py
UV_PROJECT_ENVIRONMENT=/home/tommaso/.cache/dnd-engine/venv uv run --no-sync python -m pytest tests/player/test_high_level_spell_transport.py tests/progression/test_high_level_spell_learning.py
UV_PROJECT_ENVIRONMENT=/home/tommaso/.cache/dnd-engine/venv uv run --no-sync python -m pytest tests/engine/test_bg3_rank_one_two_spells.py tests/engine/test_bg3_spell_fields.py tests/engine/test_bg3_spell_hit_riders.py tests/engine/test_bg3_spell_items_and_repeats.py tests/engine/test_bg3_spell_summons.py tests/engine/test_bg3_spell_integrated_encounter.py
```

These first two commands apply **after** the proposed files exist. Add the specifically affected-owner suites listed above and repository-prescribed architecture/type/contract checks. Use existing SDK validation commands from their package configuration when contracts change; do not invent script names. After focused acceptance passes, one broader engine/architecture/regression run establishes integration. Repeat only after edits, failures or unresolved concerns justify it.

The previous 36-spell implementation recorded 155 new tests and a broad engine run with 2971 passed/120 baseline deselected, plus SDK/type baselines. Those are historical results, **not this plan's validation**. Recheck baseline once when implementing. The archived `test_solid_walls.py` collection problem and other known failures must be recorded honestly; do not alter unrelated tests to make a broad run green or quietly treat deselected tests as passing.

## Required reviews and completion record

- **Plan-adherence reviewer when implementation starts:** maintain 22-root plus approved-body/action coverage; check scope at batch boundaries, report drifting into unrelated engine cleanup or protocol/client projects, and prevent a cast shell being counted complete without its agreed mechanics/tests. This is required by `AGENTS.md`; it is not a new cross-chat communication permission.
- **Anti-slop reviewer:** verify every declared rule/source, no banned spell dependency or renamed bypass, honest numerical/timing adaptations, no meaningless test counts, no silent omission of portable/touch/escape/compound branches, and no imaginary fixtures/contracts.
- **Anti-OOP reviewer:** verify entities remain data plus native composers, correct lifetime/commit owners, import DAG/no late imports, no type/name-dispatch cheats, no manager/scheduler framework, retained source/protection correctness, exact conditional damage and truthful native AI/preview semantics.
- Review the **final implementation**, not just this plan. Fix actionable findings, rerun affected tests and document any human-approved deviations before claiming completion. Handoff lists all 22 roots, approved forms, native action/condition IDs, server-facing facets, exact adaptations, remaining limitations and validation results; no frontend implementation.

**Completed plan reviews:** anti-slop reviewer **PASS for planning completeness**; anti-OOP reviewer **PASS for native ownership/composition**, both after reviewing the saved draft and verifying repairs. Their findings changed actual plan details: Sphere's no-spellcasting rule; Weird/Calm semantics; wall-fields d 10 support; paid sealed-box escape; recipient-toggle lifetime; no unapproved Draconic progression grant; summon attack provenance; per-recipient elemental bursts, dice-only/per-turn Multiattacks, Vortex/Gales lifecycles, Deva DC and Djinni immunities. No consequential plan finding remains open beyond the explicitly recorded human decisions and capability qualification.

These are **plan reviews**, not authorization to implement or evidence that gameplay works. The register retains17 numbered entries. Decision2's attack sequencing is now decided by the human as recorded above; other unresolved choices remain pending. All22 spell cards,12 proposed body recipes and their acceptance coverage were checked against the audit; relative document links and the single decision register were checked. No gameplay tests were run for this Markdown-only task, and no22-spell implementation is claimed.

**Focused amendment reviews: PASS (anti-slop and anti-OOP).** The reviewers verified the human-requested existing Multiattack→condition-granted free Breath composition, ordinary profiles, exact turn/action ownership and removal of combined-outcome/schema/AI expansion. Anti-slop also verified canceled-root cleanup and the real-turn test of free Breath after the Action budget reaches zero. Summon Dragon remains rank 2. This amendment changes no other spell's design; no implementation or gameplay testing occurred.



## Implementation record

- Previous36-spell batch committed first as `c72980091a5`; focused pre-commit acceptance:157 passed in36.34s and clean whitespace check.
- Implement all22 roots and12 proposed bodies using the plan recommendations, preserving BG3 >5.1 >5.2 and SRD-only spell identities/dependencies.
- Dragon uses existing Multiattack plus one condition-granted free Breath; no combined-outcome changes.
- Foresight uses the recommended Action casting adaptation; Feeblemind remains persistent with native GM-triggered30-day recovery, no calendar.
- Power Word Heal uses the recommended pre-registered native automatic reaction toggle; no click-to-accept UI.
- Summon roster/loadout omissions and actual SRD substitutions follow Decision1. The optional Chilled→Frozen transition is omitted under Decision1; retain native Wet/Chilled affinities. No global status port.
- Defaults are engineering choices under the human's instruction to proceed, not invented explicit answers.
- PhasesA–F complete: implementation, native contract exports, handoff, independent reviews and final acceptance are recorded below.


### Final implementation record

All22 spell roots and12 creature bodies are implemented in the requested worktree. The previous36-spell batch is committed as `c72980091a5`; the new22-spell change remains uncommitted for review. No NDClient files were changed. The exact Godot/engine handoff is [GODOT_HIGH_LEVEL_22_SPELL_HANDOFF_2026-10-15.md](../GODOT_HIGH_LEVEL_22_SPELL_HANDOFF_2026-10-15.md).

Completed work follows the spell cards: separate exact-source controls/cures and strongest periodic fear cadence; native health/prevention facts; shared Holy Aura cast lifetime; remote Sword anchor attacks and compound preview admission; prepared concentration fields; fully admitted Forcecage ejections/sections and paid travel; retained portable/delayed payload items with atomic ending and administrative cleanup; all approved elemental, Myrmidon, planar and Dragon bodies/loadouts.

Dragon uses ordinary Multiattack followed by one separate condition-granted free Breath. Native save bursts retain ordinary saving-throw profiles and existing attack categorization for autonomous selection; no mixed-outcome API or AI evaluator redesign. Conditional nonmagical B/P/S resistance receives each native attack's actual magical classification; fixed damage remains fixed on criticals and mixed packets retain their own affinity/save amounts. New summon support declarations have explicit content dependencies in the SRD5.1 adaptation pack, with the Dragon creature in5.2; this preserves one-way pack/import dependencies without importing a content installer into runtime modules.

Public discovery partitions each cached variant by its own target type: portable Freezing Sphere remains reachable beside launch, and a floor bead exposes paid pickup/throw choices. Sword's chosen anchor must actually reach the selected victim. Native stand offers now complete and retain an explicit passive record/capture contract. The closing typing pass adds explicit absent-actor/recipient/placement guards, states the existing transform position capability and retains admitted wall objects directly; it does not change registry signatures or introduce checker bypasses. Source-only templates remain data composers; no new payload/summon manager or frontend model was introduced.

Existing affected expectations were updated for their actual new contract: Misty Step relocations parent beneath the paid PortalTransfer child; Petrified has Poison damage immunity plus its ordinary other-damage resistance; the summon-form acceptance map includes the three new families. These are deliberate behavioral changes required by the cards, not exclusions introduced to hide regressions.

**Inventory:**188 composed public catalog roots /190 native roots overall (including existing uncatalogued Entangle and Black Tentacles), of which187 native roots match the SRD union.67 native SRD spells are levels4–9. The source preference and exclusion of non-SRD new spell dependencies remain intact.

**Independent final reviews:** anti-slop **PASS**, anti-OOP **PASS**, plan adherence **PASS**. The reviewers checked the final repairs and observed focused passing results. Their qualification does not mean exhaustive tabletop rules coverage or a clean archived/full-repository suite. The tracker identified five final card-level checks, all now authored and separately passed: actual lower-slot Counterspell CHECK under Foresight; both supported paid teleport methods in both Forcecage forms; mundane/Magic Weapon B/P/S classification; public throw/Break Enchantment/Sword follow-ups; authoritative Dragon record round-trip and passive replay with no second body/event creation.

### Validation and reproducibility

- Focused acceptance initially passed255 cases in86.80s across the five new engine modules, worker/progression files and affected Misty Step/standard-condition/summon lifecycle suites. This includes existing affected tests; it is not255 newly written tests.
- A further seven explicit Deva Revivify, native Rebuke/OA sharing and five-element Dragon cases passed. The final finite card checks passed11 selected cases. These overlap other acceptance files and are not added to an inflated unique total.
- Expanded final focused acceptance: **268 passed,89.09s**, recorded in `/tmp/high-level-spells-focused-final.log`. This is new-feature plus affected-owner acceptance, not268 new tests.
- Broad engine run: **3,112 passed,120 deselected,382.73s**. It retains the prior documented engine exclusions below and ignores archived `test_solid_walls.py` at collection. This broad run preceded the closing type declarations and missing-actor/destination guards. The final affected acceptance and active architecture suites were rerun after those repairs; the broad run is not represented as a second run on the closing delta.
- Player/progression/Python SDK lane: **499 passed,106.99s**, ignoring `tests/player/test_application_review.py`, which still imports archived `game.runtime_protocol`. Later new public follow-up/replay assertions are covered in expanded focused acceptance.
- Active TypeScript player SDK: **63 passed**, zero failures. Native protocol exports regenerated through the active `devtools.export_player_protocol`, Python TypedDict generator and `sdk/player-typescript/tools/generate.mjs`; schema remains9,321 definitions/1,707 fields, digest `63c41fd68b001186dc11660cb00d6ddb76d4df7d827765947b18e3156e4761e6`.
- Full architecture attempt: **65 passed /18 failures** in stale archived-server/import, frozen recovery-evidence and legacy hygiene checks. Active import/DAG/discovery/catalog gates: **35 passed,5 documented legacy cases deselected,26.73s**. No unrelated evidence hashes or archived modules were changed to force green results.
- Configured Python type check: `uv run --no-sync pyright --outputjson`, **92 diagnostics in 323 files**, exactly matching all **92 diagnostics in 320 files** from committed baseline `c72980091a5`. Comparison by relative file, diagnostic rule and message gives **zero new diagnostics**, zero unmatched baseline diagnostics. All three new production modules are included. The baseline was checked from a temporary read-only Git archive with the same configuration/interpreter; no ignores or checker configuration changes. Raw results: `/tmp/high-level-spells-pyright-final.json`, `/tmp/high-level-spells-pyright-baseline.json`; comparison: `/tmp/high-level-spells-pyright-comparison.json`. This is a no-regression type result, not a clean-repository type claim. The active TypeScript test command also compiles with `tsc`.
- `devtools/generate_typescript_sdk.py` is the old SDK generator and fails on missing archived `server.api_models`, including `--sdk-only`. It was not rewritten; the active player protocol workflow above succeeded.
- Formatting/static-name checks cover newly authored files. Final `git diff --check`: **PASS**.

Broad engine exclusions remain exactly the previous batch's documented names: `real_door`, `test_door_close_still_rejects_an_occupied_opening_and_retains_swing`, `test_eb_04_005`, `test_eb_04_007`, `test_eb_04_008`, `test_fireball_spreads_around_open_doorway_within_original_radius`, `test_connected_reference_l_wall_and_corridor`, `test_hand_operated_door_requires_nearby_contact`, and `test_cold_furniture_publishes_birth_then_owned_dynamics_and_replays_after_reset`.

Reproduce expanded acceptance with the first plan command plus `tests/player/test_high_level_spell_transport.py tests/progression/test_high_level_spell_learning.py tests/engine/test_misty_step.py tests/engine/test_standard_conditions.py tests/engine/test_summoning_lifecycle.py`, using the stated UV environment and `-q --assert=plain --tb=short`. The exact broad-lane exclusion expression is documented above; deselected/ignored tests are not counted as passing.

### Explicit limits and decisions retained

All seventeen recommendations were used as engineering defaults under the human's proceed instruction, with the human's explicit Dragon correction overriding the old combined-attack proposal. The optional Frozen transition is omitted; native Wet/Chilled/Brittle interactions remain. Forcecage exposes fixed maximum20-ft cage/10-ft box forms, no independent size selection. Feeblemind recovery stays GM-triggered at30days rather than introducing a calendar. Foresight casts as an Action. PWH uses the pre-registered recipient toggle, not a confirmation UI.

Evasion and Dispel Magic have no current engine implementation and were not silently added or claimed as verified interactions. No new Draconic Sorcerer subclass grant, RP/DM simulator, BG3-wide status port, autonomous-policy redesign or multi-floor work was included. Current native AI execution is qualified; optimal tactical choice for every utility/offensive permutation is not claimed.


## Subsequent human-requested anti-slop review of all 58 spells

A fresh critical review found defects missed by the original acceptance, and repaired them within the approved scope. The [complete audit](../SPELL_58_ANTISLOP_REVIEW_2026-10-15.md) records every finding, all 58 root dispositions and all 12 body checks. The final combined spell/player/progression run passes **483 tests**; active architecture gates pass **36 tests** with 5 unchanged legacy deselections; typing has **zero new diagnostics** against the existing 92-diagnostic baseline. Both reviewers and the plan tracker passed the closing repairs. Original validation above remains historical evidence, including its documented baseline exclusions. No new commit, NDClient work or framework expansion was made for this review.
