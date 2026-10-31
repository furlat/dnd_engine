# Neutral names for authored environment content

The human requested removal of the adventure name from both visible content names and technical artwork selectors. The backend on `features/astra-terrain` and the matching Godot authoring checkout now use neutral names. Mechanical profiles, artwork pixels, source measurements and protocol field shapes are unchanged.

The [rename mapping](ENVIRONMENT_CONTENT_ID_RENAMES_2026-10-31.json) records old and new selectors and moved source files. The main namespace is `authored.*`; retaining a separate appearance namespace avoids changing the client's existing `environment.*` object classification.

- Window IDs use `environment.window.decorative_<number>`.
- The wide double and chewed doors use `environment.door.wide_double` and `environment.door.chewed_wood`.
- Door leaf variants use `paired_leaf_left` and `paired_leaf_right`.
- The statue uses `environment.furniture.three_faced_statue`, displayed as “Three-faced statue”.
- The shield frieze uses `black_emblem_shield_frieze`; the mounted shield description refers to a three-spoke emblem.
- Backend authoring modules are `dnd.content.terrain` and `dnd.content.items.supplies`.

Client authoring resource keys, their reference values and affected source filenames change together. Wall-finish prefix checks and active authoring scenarios use the new selectors. The client content snapshot is regenerated from the changed backend.

Original producer paths, measurement files, `source_asset_id` / `required_receiver_asset_id` / `receiver_asset_ids` relationships, and historical recordings retain their actual source identities. They are evidence and storage references, not newly published content names. Historical delivery importers still read that original vocabulary: a reimport must apply the supplied mapping to its emitted public IDs and authoring references before adoption. This work does not add a second runtime lookup or a legacy-ID alias layer.

Use the changed backend and client authoring together and restart consumers that cached the old definitions. Old recorded sessions retain old selectors; replay against the renamed art catalog is not qualified by this migration.

## Validation

- Both source reviews completed; the conditional stone-arch key, two tooling module references and eight nested bank names found by review were corrected.
- Affected backend/content/publication and Python SDK batch: **215 passed**. The first invocation stopped at collection because the SDK source directory was absent from `PYTHONPATH`; no tests ran in that invocation.
- TypeScript SDK appearance admission: **3 passed**, with its normal schema-format notices.
- Godot environment and characters builds: **zero errors and zero warnings**. These were scoped builds; the unchanged abilities domain was not rebuilt or requalified.
- Initial focused Godot batch: appearance fold **27 passed**, glass **220 passed**; four fungal-receiver failures and three platform-fixture failures led to the corrections below. After correction, the focused rerun passed **503 surface checks** and **124 platform/waterfall checks** with no script errors or engine errors. All four selected client suites now pass (**874 checks** total).
- The fungal receiver lists retain producer source IDs, matching the source identity fields used by the existing compositor. The platform render check explicitly translates four old selector names in its loaded fixture; the original recorded ZIP and its geometry remain unchanged. This is a test fixture adaptation, not runtime recording compatibility.
- Sol independently validated the offline HTML/JSON content index, including filters, source links, CSV export and mobile layout. Proposed November wall bases/stencils are listed only as upcoming content.

No full game-suite or performance qualification is claimed for this naming-only change. The human requested the coordinated rename checkpoint on 1 November; subsequent wall-base/stencil implementation is separate.
