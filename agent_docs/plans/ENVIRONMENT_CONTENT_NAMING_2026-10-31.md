# Neutral environment content names

The human requested an HTML index of walls, tiles, props and traps, separated by artwork origin, and then explicitly chose to remove the adventure name from both visible names and technical IDs. This is content authoring. Gameplay, geometry, solvers and artwork pixels stay as authored.

## Scope and execution

1. Inventory existing IDs and their backend/client references. Use `authored.` for the authored appearance namespace; give embedded adventure-specific item/variant names neutral replacements. This preserves current prefix-based client classification; `environment.` would reclassify existing architecture. Check collisions before writing.
2. Rename the backend declarations, emitted selectors, callers, current SDK examples/tests and active content fixtures together. Remove the name from active module/helper names where practical. Historical reports and original producer/source paths remain accurate evidence.
3. Update Godot's matching authoring IDs and reference values, existing presentation consumers and active scenarios. Preserve unrelated local changes. Do not move/recreate artwork or rewrite source provenance. Physical source filenames are storage references, not published content identities. Historical delivery importers retain their source vocabulary; record the offline rename needed after reimport instead of pretending their raw sources have changed.
4. Finish the HTML catalogue against the renamed definitions; retain verified vendor/derived/local attribution and exact source links. Include traps, destruction behavior and visual-state availability.
5. Run one batch of affected backend content/publication and SDK checks; validate client authoring references with its existing build tooling and catalogue filters/data. Record actual outcomes and any remaining incompatibility. No broad performance work, new registry or runtime compatibility dispatch.

## Observable acceptance

- New content/menu/appearance facts use neutral IDs and visible names; their mechanical profiles are unchanged.
- Matching Godot selectors resolve the renamed IDs to the same existing artwork and state banks.
- No replacement ID collides with an existing different identity.
- The offline HTML index searches/filters walls, tiles, props and traps, separates artwork provenance, and reports destruction from backend facts rather than inferred artwork.
- Old session recordings/source delivery evidence are not rewritten as if they had always used new IDs. A migration mapping documents the change; this rename does not promise old recorded content IDs resolve against the new client.

## Reviews

- Anti-slop reviewer: check the rename is bounded, complete at publication/client boundaries, and preserves provenance and current work.
- Anti-OOP reviewer: check this remains a data/name change with no new abstraction, parallel lookup path, late imports or gameplay branch.
- Plan-adherence sub-agent: track the five steps during implementation and flag scope drift or disproportionate validation.

Status: complete; the human requested commitment on 1 November. Source reviews passed after the bounded reference corrections. Validation: 215 affected Python checks, 3 TypeScript appearance checks, 874 focused Godot checks, and both affected presentation domains rebuilt with zero errors/warnings. The first Python run stopped at collection for a missing SDK source path; corrected client reruns address the two concrete failures documented in the handoff. No broad timing or full-game-suite claim.

Sol delivered the independently validated offline HTML/JSON index: 479 backend rows, including 37 trap entries, with a separate artwork-availability appendix. See [the catalogue](../handoffs/TERRAIN_CONTENT_INDEX_2026-10-31.html) and [the naming handoff](../handoffs/ENVIRONMENT_CONTENT_RENAME_2026-10-31.md).

The subsequently supplied [November wall-base/stencil handoff](../TRISKELION_AESTHETICS_BASES_WALLS_STENCILS_HANDOFF_2026-11-01.md) describes a separate content-authoring batch. Its optional base field, faceted wall key and 36 new dressing choices have not been implemented by this naming pass. Asset source pieces, masks, profile IDs, hashes and bake coordinates remain outside backend runtime data.
