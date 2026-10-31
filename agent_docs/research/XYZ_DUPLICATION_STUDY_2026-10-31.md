# XYZ duplication study (31 October)

Read-only study of `feature/opus-xyz` at `a6a84cd14`: every place where one question is answered by more than one
code path, and every fallback to older behaviour, with what is safe to unify. No tests or timings were run for it;
costs quoted are from earlier measurements on this branch. I built or kept every one of these. The rule they break
is the codebase's own: one implementation per question.

**Corrected by [Astra's review](../XYZ_ONE_PATH_REVIEW_2026-10-31.md); the [plan](../plans/XYZ_ONE_PATH_PLAN_2026-10-31.md)
follows the corrections.** F: flat-map blasts do collect doors (edge contributions); the real switch is raised material
(band filter). B: the field kernel does not call `line_steps`; it has its own vectorised arithmetic. A: the banded
kernel's extra cost is mainly whole-map preparation and whole-array target scans, not per-step arithmetic. Missed
here: Frigid Air entry and damage contact still use fallback 1 (an admitted flight takes cold damage); transfers'
see-through barriers use a rectangle test with a different corner rule; fallback 3 is a live bug (no slabs, eye at
support height). "Free" deletions below were untested claims.

## 1. Two answers to one question

| # | Question | The two paths | Same answers today? | Safe to unify? | What unifying needs |
|---|---|---|---|---|---|
| A | What a line from a source reaches (sight, effects, light) | `_compute_directional_fovs` (one band, the 6 ft sample on one floor) and `_compute_banded_fovs` (any height, any floors), chosen per request in `_line_fovs` (`gridmap.py:5614`), with the window test `_one_plane_window` and its ground-only shortcut (`:5635`) | Yes: the parity tests hold them equal | Yes, by deleting the one-band kernel | The banded kernel must be as fast. Both already share the route table (`supercover_routes`) and per-band crossing layers (`prepare_bands`); the banded one is slower only per step: it computes each step's band and gathers a word per step, where the one-band kernel reads one precomputed bit. A light at 4 ft pays that today (Wall of Stone +30 ms). Design: per request, the bands its lines actually span decide which crossing frames it reads; a target whose source and sample share a band reads that band's frame directly, in the same code. Gate: flat-map sight per origin and every Gallery lane at today's one-band cost. |
| B | One pair's line (shots, weapon reach, missile interception, `raycast_clear`) | `_walk_line` steps the line in Python per pair; the field kernels (A) solve whole fields | Yes: the line-oracle tests hold them equal | Partly | The per-pair walk carries per-access rules (contact passage per weapon/hand/body, the deflection point) the field kernel cannot express, so the walk stays the one per-pair path. What can be unified is the line itself: both should read `line_steps` (they do) and nothing else re-derives it. Low priority. |
| C | Walking routes | `_search_paths` (one floor, `gridmap.py:5864`) and `_search_stacked_paths` (several floors, `:5944`), chosen by floor count (`:5804`) | Yes: the stacked search is a superset (the same plane inputs plus vertical steps and stairs) | Yes, by deleting `_search_paths` | Flat-map walking must not slow down: the stacked search allocates per-plane arrays and, with stairs, reads the whole map. Gate: flat walking route cost at today's. |
| D | Which spell walls a segment may touch | One floor: tiles at the start's floor; several: `supports_at` every floor (`gridmap.py:2834`) | Yes (one floor: the same tiles) | Yes, delete the branch | Nothing; cost negligible. |
| E | An object's contact supports and origins | One-floor shortcuts in `_object_contact_supports` (`:3763`) and `manual_object_contact_origins` (`:3796`); a many-floor-only height check in contact distance (`:3868`) | Yes (with one floor the many-floor code reduces to the shortcut) | Yes, delete the branches | Nothing; cost negligible. |
| F | Which objects an area blast contacts | `area_object_contacts` (`gridmap.py:3893`): one floor collects **centre objects only**; several floors also collect **boundary objects** (walls, doors) beside reached cells and stop at blocking cells | **No** | Yes, with one rule | The same Fireball treats a door differently depending on whether the map has a second floor. Decided: the many-floor rule everywhere (a blast touches the walls and doors at its edge and stops at blocking cells); the one-floor branch is deleted. |
| G | Senses: objects seen across floors | Many-floor-only loops in the contact table (`sensory.py:2637`, `:2668`) | Yes (with one floor every contact is on the receiver's floor; the loop does nothing) | Yes, delete the guards | Nothing. |
| H | Tremorsense spread | Many-floor-only neighbour scan in `connected_propagation_positions` (`gridmap.py:7311`) | Yes | Yes, delete the branch | Nothing. |

## 2. Fallbacks to older behaviour

| # | Fallback | Where | Safe to remove? |
|---|---|---|---|
| 1 | A walking body against a spell wall checks every height between the ends ("the conservative endpoint height band") | `wall_support_path_contact` (`wall_geometry.py:211`) | Yes: give walking and pushes the band they carry the body in (their own band), as transfers now do (Astra fix), so one band-contact function serves line and body. Same answers for same-floor walking. |
| 2 | Legacy hint fields on boundary changes | `_boundary_event_metadata` (`gridmap.py:4248`), written at 5 publication sites | Only after a reader search: remove if nothing reads them. |
| 3 | A volume's top (a Darkness sphere's surface) has its own per-pair visibility | `gridmap.py:5505` (upper volume sight planes) | Candidate: express it as the line kernel's question to a raised target. Lower priority. |
| 4 | Stale text: `compute_propagation_fov_cells` says flat and layered maps behave differently | `gridmap.py:7261` | Yes: the code uses the one rule; only the docstring is old. |
| 5 | Areas stay on their origin floor ("the measured M5 fallback") | `aoe.py:237` | No: a decided deferral (cross-floor areas), the human's to lift. |

Outside geometry and movement the word "legacy" also marks compatibility seams (skills, armour class, the default
spellcasting ability, content recovery); they are not part of this problem.

## 3. Order (executed by [the one-path plan](../plans/XYZ_ONE_PATH_PLAN_2026-10-31.md))

1. The free deletions first, each its own commit with the existing tests: D, E, G, H, fallback 4.
2. F with the many-floor rule.
3. Fallback 1 (one band-contact function), then 2 after the reader search.
4. C behind its flat walking gate.
5. A last: make the banded kernel fast, measured lane by lane against today's one-band cost, then delete the
   one-band kernel and the window test. If the gate cannot be met, stop and show the numbers; never keep two kernels.

Every step: a short plan with the anti-slop and anti-OOP reviewers (AGENTS.md), the existing parity tests, the full
suite before its commit.
