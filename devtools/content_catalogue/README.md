# Content catalogue refresh

Run from the repository root, using Python with the project's Pydantic 2 dependency:

```sh
uv run python devtools/content_catalogue/refresh.py
python devtools/content_catalogue/serve.py --port 8798
```

Open <http://localhost:8798/TERRAIN_CONTENT_INDEX_2026-10-31.html>. The server uses only the standard library and binds to loopback. Stop it with Ctrl+C. Choose another `--port` if one is already running.

`refresh.py` updates the tracked HTML/JSON catalogue snapshots from current backend declarations, the prop implementation ledger, and validated semantic/quality/ground-transition JSON. It preserves the existing renderer, annotations, member-state corrections and source inventory. Required helpers are `refresh_backend_props.py` and `_backend_rows.py`; the latter retains only the old generator's backend extraction stage. No `/tmp` files, client checkout, external artwork folders or artwork imports are needed. The existing tracked catalogue is the baseline; this is an incremental refresh, not a new artwork audit.

The hosted page rereads the ledger and exact `/asset_semantics/props.json`, `/asset_semantics/quality.json` and `/asset_semantics/ground_transitions.json` feeds on load, manual refresh and every 30 seconds while visible. Live updates enrich existing rows and the pipeline; new backend profile additions require the refresh command. JSON/HTML on disk and offline mode are snapshots from the last successful command. A failed/in-flight live read preserves the last good data. Source semantic files, implementation ledger and backend are read-only inputs.

Counts are calculated from current backend content and ledger records on refresh; removed identities and component keys do not remain extra prop families. Semantic identity coverage has its own denominator and may lag native content. Quality flags describe produced artwork states separately from backend completion. See the source handoffs for client integration limits.

The Ground transitions tab reads directed family-pair coverage and actual piece/orientation evidence. Unrecorded cells remain unreviewed; not-found claims require a completed documented search. Overlays, masks and stencils stay distinct from standalone transition kits. The server also exposes `/ground-example?piece=ID&sample=N`, restricted to existing PNG/WebP/JPEG paths explicitly declared in that study’s piece samples; it accepts no caller-provided filesystem path. Offline mode shows the snapshot and source image links.

`connection_kind` and `structural_connections` remain separate domains: structural/geometry joins never fill flat material coverage. Where supplied, `matrix_family_ids` selects the flat-family matrix; all source families and their counterpart evidence remain available in the study details. CSV includes the connection domain.

Negative matrix labels read “Not found in searched scope”. They require an explicit completed review of that directed pair plus completed-scope coverage of every indexed member in both families. The drilldown and CSV retain scope, limitations, uncertainty and member IDs; endpoints alone never establish absence. Grouped source previews are available at `/ground-contact-sheets/`, with the exact evidence index at `/ground-contact-sheets/index.json`. These previews do not establish world scale or material compatibility.

The Full prop coverage tab reads the read-only `prop_counterpart_audit.json` census. Counts explicitly refer to assessed source records; source states/components and non-props stay separate. Display groups use exact declared native-owner sets or proven `original_id` lineage, retaining every variant/source name. Current implementation-ledger entries override historical missing findings through exact `library:` artwork IDs; the source finding, pending validation and client follow-up remain visible and exported. Source artwork previews are restricted to exact PNG/WebP/JPEG evidence paths in the audit via `/prop-audit-example?record=ID&sample=N`. No source audit file is rewritten.
