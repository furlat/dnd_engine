# Native history reader census — 2026-10-25

Status: static classification and implementation reconciliation complete. The frozen baseline and deliverable-1 inventories below preserve their original counts and callsites. Final reader lifetimes, retirement admission and fixed-world acceptance are recorded in [Stage C/D reconciliation](#stage-cd-reconciliation--2026-10-26), including its final Stage E evidence.

## Historical deliverable-1 reconciliation

- `actor_sheets.publish_actor_sheets`: removed its LP Event-existence lookup; the existing generation check and stored latest sheet remain authoritative. This removes one reader call.
- `Concentrating.publish_owner_state`: replaced its LP lookup with the last committed immutable condition/stats/item values on the existing owner. Its current-publication commit verification remains a CR lookup. This removes one reader call.
- `Encounter._turn_identity_observers`: replaced the turn-range scan with a current-turn witness union accumulated through the existing passive storage callback. `_start_turn_witnesses` reads only the immediately committed final start version, then subsequent versions arrive through the callback; startup departure witnesses are also preserved. This replaces one T call with one CR call, not a retained-history requirement.
- No native events have been retired by deliverable 1. AI prefix/bootstrap, capture defaults, current causal readers, cold-loader snapshots and EventQueue indexing remain classified requirements for the later archive/retirement stages. Their earlier classification is not an assertion that implementation is finished.

At this intermediate gate, the same scanner had **84 reader calls** and zero unclassified callsites; runtime retirement qualification was still pending. The later archive/retirement stage reran that exact scanner and completed the qualification recorded in the final reconciliation below.

Scope: the memory-growth/event-retirement plan's reader gate. No gameplay code or tests were changed to produce this ledger. The audit parsed all **359 Python files / 191,069 lines** under `dnd/`, then read the relevant implementations and callers. Server, SDK, devtools, tests and external content-pack code are outside these counts. The parent audit covers their application/recording boundaries separately.

## Results and counting rules

| Inventory | Exact count |
| --- | ---: |
| Native-history/child/presentation method-call expressions | **86**, in **25 files**, grouped below into **66 functions** |
| Scalar `event_cursor()` call expressions | **37**, in **31 functions** |
| Files containing either kind of call | **32** |
| Reader API/helper definitions, separate from callsites | **18** |
| Direct native storage attributes | **60** occurrences: **37 reads**, **23 mutations** |
| Child-link/presentation property and field attributes | **30** occurrences: **6 property reads**, **22 carried-field reads**, **2 field writes** |
| Additional carried `_effective_handler_presentations` attributes | **6**: **2 reads**, **4 writes** |
| Aliased EventQueue imports / bound reader-method references | **0 / 0** |
| Unclassified inventoried calls/storage/child accesses | **0** |

These counts are overlapping views of the same code, **not additive counts of independent retention owners**. For example, a method call, its definition and its internal dictionary read are three different inventory units. AST attributes on the left of dictionary assignment or in `.append/.clear/.set/.reset` are mutations, even where Python's attribute node has `Load` context. The prior review's “74 reads/19 files” is not the current census definition or result.

Reach labels:

- **CR**: current causal resolution, including groups, deferred handlers, preflight/commit/cancel cleanup and application capture. A parent reaching completion or a public action returning does **not** prove all descendants/consumers are finished.
- **T**: current turn across several application operations.
- **LP**: previous committed publication, potentially many turns old.
- **P**: arbitrary earlier prefix, including cold bootstrap at cursor zero.
- **S**: initial world/session construction before startup capture.
- **scalar**: cursor/index value only; it does not retain an Event by itself.
- **detached**: carried values/IDs already copied into a record; no native history lookup is required once evidence is complete.

The substantive older-history dependencies are sheet publication validation, concentration's previous publication comparison, current-turn witness collection, new AI-assignment bootstrap and capture's zero-checkpoint defaults. The gameplay ancestry readers below use current causal graphs in their current in-`dnd` call paths. This does not grant an arbitrary external caller permission to pass a retired native event back into a live mutator.

## Reproducible enumeration

Run this read-only scanner from the repository root. It parses source rather than importing the engine, prints each definition/call/access with its containing function, and separates scalar calls. The tables below add the semantic classification from source inspection.

```python
import ast
from collections import Counter
from pathlib import Path

readers = {
    "get_event_by_uuid", "iter_events_since", "get_event_history",
    "get_events_by_lineage", "get_event_index", "get_events_chronological",
    "get_events_by_type", "get_events_by_phase", "get_events_by_source",
    "get_events_by_target", "is_first_at_phase", "get_parent_event",
    "get_children_events", "child_links", "handler_presentations",
    "_collect_child_combat_logs", "event_cursor",
}
storage = {
    "_all_events", "_events_by_uuid", "_event_indexes_by_uuid",
    "_events_by_lineage", "_lineage_children", "_dispatched_presentations",
    "_events_by_type", "_events_by_phase", "_events_by_source",
    "_events_by_target", "_pending_event_batch",
}
carried = {
    "children_events", "lineage_children_events", "children_lineages",
    "effective_handler_presentations", "_effective_handler_presentations",
}
counts = Counter()
for path in sorted(Path("dnd").rglob("*.py")):
    tree = ast.parse(path.read_text())
    parents = {child: node for node in ast.walk(tree)
               for child in ast.iter_child_nodes(node)}
    def scope(node):
        parts = []
        while node in parents:
            node = parents[node]
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                parts.append(node.name)
        return ".".join(reversed(parts)) or "<module>"
    for node in ast.walk(tree):
        kind = None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in readers | {"effective_handler_presentations"}:
                kind = "definition"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in readers:
                kind = "cursor-call" if node.func.attr == "event_cursor" else "reader-call"
                counts[node.func.attr] += 1
        elif isinstance(node, ast.Attribute):
            if node.attr in storage:
                kind = "storage-access"
            elif node.attr in carried:
                kind = "carried-access"
        if kind:
            print(kind, path, node.lineno, scope(node), ast.unparse(node).splitlines()[0], sep="\t")
print(dict(sorted(counts.items())))
```

Cross-checks used in addition to the AST list:

```bash
rg -n 'EventQueue|_all_events|_events_by_|_event_indexes_by_uuid|_lineage_children|_dispatched_presentations|_pending_event_batch' dnd
rg -n 'capture_(context|interval|lineage|lineages)\(|CaptureCheckpoint\(|current_source_event_cursor\(' dnd
rg -n 'children_events|lineage_children_events|children_lineages|effective_handler_presentations' dnd
```

All `EventQueue` names used outside direct attribute access were checked: the only such executable uses are the existing dynamic cold-loader slot walk in `content_system/pack_loader.py`. There are no aliased imports or reader methods saved as callable attributes in `dnd/`. String-named queue slots in that loader are listed separately below; plain method-name search misses them. Literal child field names used for serialization/copying were checked against the carried-field paths. Ordinary event payload reads and scalar parent/lineage IDs are not counted as history readers unless they resolve back into native storage. The census enumerates native-read sites and relevant helper entrypoints, not every transitive caller of broad mutators such as `phase_to` or `model_copy`.

## Native reader callsites

Every one of the 86 call expressions appears below. Multiple calls in a function are grouped with their exact lines. “Required before retirement” refers to the point at which native retirement is enabled, not a claim that every listed gameplay reader must be rewritten.

| File / function | Exact reads | Reach | Last consumer / purpose | Required before retirement |
| --- | --- | --- | --- | --- |
| [dnd/actor_sheets.py:97](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/actor_sheets.py:97)<br>`publish_actor_sheets` | `97: EventQueue.get_event_by_uuid(previous.event_uuid)` | LP | Next sheet publication, potentially turns later; current sheet value already lives in PublishedSheet. | Remove native-UUID presence dependency; retain generation and previous sheet facts. |
| [dnd/ai/runtime/knowledge_system.py:39](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/ai/runtime/knowledge_system.py:39)<br>`_advance` | `39: EventQueue.iter_events_since(knowledge.source_cursor)` | P / CR | Open assignments advance at batch dispatch/read; a NEW assignment cold-folds from cursor 0. | Advance open assignments before retirement. New assignments stream objective archive prefix + contiguous native tail through existing consume; no global shared seed. |
| [dnd/blocks/base_item.py:476](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/base_item.py:476)<br>`BaseItem.publish_location_state` | `476: EventQueue.get_event_by_uuid(completion.uuid)` | CR | Finally after registering this location-state completion; records concentration owner publication. | Keep this operation's completion until finally/capture; copy comparison facts, not native event, into concentration state. |
| [dnd/blocks/base_item.py:1617](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/base_item.py:1617)<br>`UsableItem.commit_prepared_charge` | `1617: EventQueue.get_event_history(prepared.uuid)` | CR | Current prepared item-use transaction; terminal/idempotence check and owning action's finally. | Retain prepared lineage through action cleanup; no in-dnd later-turn reuse found. Retired stale preparations must not silently look fresh. |
| [dnd/blocks/health.py:815](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/health.py:815)<br>`Health._record_temporary_hit_points` | `815: EventQueue.get_event_by_uuid(parent_event)` | CR | Temporary HP publication uses supplied current parent for attribution. | Keep causal parent through publication and capture. |
| [dnd/blocks/sensory.py:588](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/sensory.py:588)<br>`emit_sensory_update_delta` | `588: EventQueue.get_event_index(cause_event.uuid)` | CR / cursor | Stamp sensory delta's current cause index. | Preserve absolute event indexes; cause stays until sensory settlement/capture. |
| [dnd/blocks/sensory.py:1345](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/sensory.py:1345)<br>`SpatialSensesSystem._settle_recorded` | `1345: EventQueue.get_events_by_lineage(lineage)`<br>`1357: EventQueue.get_event_by_uuid(root_uuid)` | CR | Open-group settlement uses completes_after lineages and root to publish sensory facts. | Do not retire group roots/children before settlement and resulting capture. |
| [dnd/blocks/sensory.py:1527](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/sensory.py:1527)<br>`SpatialSensesSystem.__call__` | `1527: EventQueue.get_event_by_uuid(event.parent_event)` | CR | Current light fact's geometry parent determines when observers settle. | Retain parent through geometry completion and sensory settlement. |
| [dnd/blocks/sensory.py:2999](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/sensory.py:2999)<br>`SpatialSensesSystem._hazard_positions_for` | `2999: EventQueue.get_event_by_uuid(event.parent_event)` | CR | Current light fact's parent supplies changed hazard cells. | Retain cause through sensory reduction; archive detached results. |
| [dnd/conditions.py:387](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:387)<br>`has_attacked_processor` | `387: EventQueue.is_first_at_phase(event)` | CR | Same-lineage phase de-duplication while HasAttacked handler resolves current attack. | Keep current lineage's prior phases; no whole-turn archive scan required. |
| [dnd/conditions.py:1109](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:1109)<br>`residue_fear_origin` | `1109: entry.get_parent_event()`<br>`1115: parent.get_children_events()`<br>`1122: parent.get_parent_event()` | CR | Walk current entry/movement ancestry and child steps to derive residue origin. | Keep causal movement graph through residue application; persisted origin is position data. |
| [dnd/conditions.py:1269](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:1269)<br>`Frightened._remove` | `1269: event.get_parent_event()` | CR | Current condition-removal parent distinguishes replacement fear source. | Retain removal/replacement graph through teardown. |
| [dnd/conditions.py:2183](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:2183)<br>`Concentrating.publish_owner_state` | `2183: EventQueue.get_event_by_uuid(self._last_publication_uuid)`<br>`2204: EventQueue.get_event_by_uuid(publication.uuid)` | LP + CR | 2183 compares previous committed owner state, potentially turns later; 2204 confirms this call's publication. | Replace latest-event lookup with detached previous condition/stats/item facts; keep immediate commit confirmation until finally. |
| [dnd/conditions.py:2581](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:2581)<br>`Hidden._apply` | `2581: declaration_event.get_parent_event()` | CR | Creation derives cast lineage from current application parent; later behavior keeps lineage identity. | Keep current applying graph; long-lived scalar lineage identity does not pin native cast. |
| [dnd/conditions.py:2670](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:2670)<br>`hidden_reveal_processor` | `2670: event.get_parent_event()` | CR | Current light/reveal parent supplies removal attribution. | Keep current reveal cause through publication. |
| [dnd/conditions.py:2774](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:2774)<br>`InvisibilityEffect._apply` | `2774: declaration_event.get_parent_event()` | CR | Creation derives cast lineage from current application parent; later behavior keeps lineage identity. | Keep current applying graph; long-lived scalar lineage identity does not pin native cast. |
| [dnd/conditions.py:2909](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:2909)<br>`GreaterInvisibilityEffect._apply` | `2909: declaration_event.get_parent_event()` | CR | Creation derives cast lineage from current application parent; later behavior keeps lineage identity. | Keep current applying graph; long-lived scalar lineage identity does not pin native cast. |
| [dnd/content/characters/progression.py:393](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/characters/progression.py:393)<br>`_publish_level_change` | `393: EventQueue.get_event_by_uuid(completed.uuid)` | CR | Immediately confirm completion registration before returning. | Retain current completion through confirmation. |
| [dnd/content/characters/progression.py:499](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/characters/progression.py:499)<br>`remove_last_class_level` | `499: EventQueue.child_links(parent_event)` | CR | Current reversal copies parent's accumulated child links into completion. | Freeze links after all reversal children, before graph retirement. |
| [dnd/core/base_actions.py:2709](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_actions.py:2709)<br>`BaseAction._apply_action` | `2709: EventQueue.child_links(declaration_event)`<br>`2811: EventQueue.get_event_history(prepared_item_charge.uuid)` | CR | 2709 carries declaration links into execution; 2811 finally cancels unfinished prepared item charge. | Keep action + prepared-charge graph through finally, callbacks, capture and record acknowledgement. |
| [dnd/core/base_block.py:1379](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_block.py:1379)<br>`BaseBlock._cancel_prepared_condition_removals` | `1379: EventQueue.get_event_by_uuid(effect.parent_event)` | CR | Cancellation of this transaction's prepared removal resolves its application parent. | Keep prepared removal ancestry until cancellation completes. |
| [dnd/core/base_block.py:1962](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_block.py:1962)<br>`BaseBlock.publish_condition_application` | `1962: EventQueue.get_event_by_uuid(completion.uuid)` | CR | Finally confirms this condition-application completion and stamps publication cursor. | Keep immediate completion; detach last-publication comparison facts; use absolute cursor. |
| [dnd/core/base_block.py:1975](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_block.py:1975)<br>`BaseBlock.release_involuntary_sustain` | `1975: EventQueue.get_event_by_uuid(loss.parent_event_uuid)` | CR | Current loss record resolves damage/defeat parent for concentration/summon release. | Retain causal loss graph through deferred sustain cleanup. |
| [dnd/core/events.py:465](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:465)<br>`Event.model_post_init` | `465: EventQueue.get_event_by_uuid(self.parent_event)` | CR | New event inherits current parent's resolution/turn identity; passive replay bypasses this. | Keep causal parent during native construction; do not hydrate archive through active publication. |
| [dnd/core/events.py:531](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:531)<br>`Event.phase_to` | `531: EventQueue.child_links(self)`<br>`537: EventQueue.get_event_by_uuid(self.parent_event)`<br>`544: EventQueue.get_event_by_uuid(child_uuid)`<br>`550: EventQueue.child_links(self)`<br>`569: temp_event._collect_child_combat_logs()` | CR | Completion normalizes parent/children and collects descendant logs; children may publish after a parent's terminal phase. | Retain entire unresolved capture group, not merely nonterminal versions; detach final links/logs before retirement. |
| [dnd/core/events.py:635](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:635)<br>`Event.get_children_events` | `635: EventQueue.child_links(self)`<br>`635: EventQueue.get_event_by_uuid(child_event)` | CR helper | Return latest child lineage versions, or resolve UUID links; called by completion evidence and residue origin. | Retain caller's causal graph until its last consumer; archived children must use detached record graph, not this native helper. |
| [dnd/core/events.py:649](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:649)<br>`Event.get_parent_event` | `649: EventQueue.get_event_by_uuid(self.parent_event)` | CR helper | Prefer latest parent-lineage version, fallback UUID; callers listed in this census. | Retain current parent lineage; no cross-turn in-dnd helper callsites found. |
| [dnd/core/events.py:674](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:674)<br>`Event._collect_child_combat_logs` | `674: events[-1]._collect_child_combat_logs()`<br>`677: EventQueue.child_links(self)`<br>`678: EventQueue.get_event_by_uuid(child_uuid)`<br>`692: lineage_events[-1]._collect_child_combat_logs()` | CR helper | Recursively gather descendant logs during Event.phase_to completion. | Keep descendant lineage versions/logs until parent's final log and capture are materialized. |
| [dnd/core/events.py:701](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:701)<br>`Event.effective_handler_presentations` | `701: EventQueue.handler_presentations(self)` | CR / detached helper | Property delegates to queue for a stored event; copied/detached values carry their own tuple. | Freeze latest presentation tuple before removing UUID/presentation indexes. |
| [dnd/core/events.py:711](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:711)<br>`Event.model_copy` | `711: EventQueue.handler_presentations(self)` | CR / detached helper | Every Event copy implicitly asks for current presentation evidence. | Ensure archived/detached copies already carry final evidence; queue fallback for detached copies reads no missing history. |
| [dnd/core/events.py:732](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:732)<br>`Event.post` | `732: EventQueue.child_links(self)` | CR | New modified version carries current lineage child links. | Keep same-resolution links until final capture. |
| [dnd/core/events.py:1885](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1885)<br>`EventQueue._replay_deferred` | `1885: cls.get_event_by_uuid(group.root_uuid)` | CR | Open-group deferred handlers run with group's stored root. | No retirement while group/deferred handler list is live. |
| [dnd/core/events.py:2374](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2374)<br>`EventQueue._record_handler_result` | `2374: cls.child_links(dispatched)` | CR | Handler result receives dispatched event's current child links before storage. | Retain dispatched version and late-child index until handler output/capture. |
| [dnd/core/events.py:2469](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2469)<br>`EventQueue._store_event` | `2469: cls.get_event_by_uuid(event.parent_event)` | CR / cursor | New child resolves parent identity/grants and indexes its absolute append position. | Preserve live ancestry; move indexes together and assign monotonic absolute positions. |
| [dnd/core/events.py:4564](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:4564)<br>`PortalTransferEvent.completion_position_observer_evidence` | `4564: self.get_children_events()` | CR | Completion reads entry children to retain who actually witnessed arrival, including reaction movement. | Keep movement/entry graph through completion evidence and detached capture. |
| [dnd/core/events.py:4683](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:4683)<br>`ForcedMovementEvent.completion_position_observer_evidence` | `4683: EventQueue.child_links(self)`<br>`4684: EventQueue.get_event_by_uuid(child_uuid)` | CR | Completion reads entry children to retain who actually witnessed arrival, including reaction movement. | Keep movement/entry graph through completion evidence and detached capture. |
| [dnd/core/events.py:4753](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:4753)<br>`StepMovementEvent.completion_position_observer_evidence` | `4753: EventQueue.child_links(self)`<br>`4754: EventQueue.get_event_by_uuid(child_uuid)` | CR | Completion reads entry children to retain who actually witnessed arrival, including reaction movement. | Keep movement/entry graph through completion evidence and detached capture. |
| [dnd/core/events.py:5473](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:5473)<br>`TakeDamageEvent.model_post_init` | `5473: EventQueue.get_event_by_uuid(self.parent_event)` | CR | Current damage inherits source item/attack facts from parent. | Retain current attack parent during construction. |
| [dnd/core/gridmap.py:3822](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/gridmap.py:3822)<br>`GridMap.cancel_object_placement` | `3822: EventQueue.get_event_by_uuid(prepared.effect.uuid)` | CR | Current placement preflight cancellation checks whether effect was registered. | Keep transaction effect until commit/cancel closes. |
| [dnd/core/gridmap.py:4222](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/gridmap.py:4222)<br>`GridMap.cancel_object_removals` | `4222: EventQueue.get_event_by_uuid(effect.uuid)` | CR | Current removal preflight cancellation checks whether effects were registered. | Keep transaction effects until commit/cancel closes. |
| [dnd/encounter.py:1150](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/encounter.py:1150)<br>`Encounter._turn_identity_observers` | `1150: EventQueue.iter_events_since(max(0, cursor - 1))` | T | Turn end and active-combatant leave gather all identity witnesses since turn start. | Accumulate current turn's witness set on publication; clear at turn transition. Do not keep earlier operations' bodies for closure. |
| [dnd/entity.py:1774](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/entity.py:1774)<br>`Entity.compose_entity` | `1774: EventQueue.get_event_by_uuid(prepared.event.uuid)` | CR / startup | Exception path distinguishes registered birth from uncommitted preparation for rollback. | Keep birth transaction through rollback/publication; detach startup births after initial capture/recording. |
| [dnd/items/property_composition.py:36](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/items/property_composition.py:36)<br>`_unseen_strike` | `36: EventQueue.get_event_by_uuid(event.parent_event)` | CR | Current damage parent identifies original attack/source item. | Retain attack graph through modifier dispatch. |
| [dnd/items/torches.py:355](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/items/torches.py:355)<br>`Torch.extinguish` | `355: EventQueue.get_event_by_uuid(parent_event)` | CR | Current supplied parent used for flame-removal/location publication. | Keep current extinguish graph through publication. |
| [dnd/items/torches.py:689](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/items/torches.py:689)<br>`WallTorch.put_out` | `689: EventQueue.get_event_by_uuid(parent_event)` | CR | Current supplied parent used for flame-removal/location publication. | Keep current extinguish graph through publication. |
| [dnd/monsters/spell_summon_actions.py:1144](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/monsters/spell_summon_actions.py:1144)<br>`ElementalContactBurst._apply.fixed` | `1144: EventQueue.get_event_by_uuid(boundary.parent_event)` | CR | Temporary damage handler inspects current contact attack parent. | Keep current attack through handler invocation; remove temporary handler registry ownership after attack. |
| [dnd/monsters/spell_summon_actions.py:2024](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/monsters/spell_summon_actions.py:2024)<br>`ElementalMultiattackBonus._apply.extra` | `2024: EventQueue.get_event_by_uuid(boundary.parent_event)`<br>`2033: EventQueue.get_event_by_uuid(ancestor.parent_event)` | CR | Current attack walks parent chain to matching multiattack before adding damage. | Keep current multiattack graph through bonus handler. |
| [dnd/monsters/spell_summon_actions.py:2502](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/monsters/spell_summon_actions.py:2502)<br>`MyrmidonStrikeDice._apply.append` | `2502: EventQueue.get_event_by_uuid(boundary.parent_event)` | CR | Current damage's attack parent identifies strike behavior. | Keep current attack graph through bonus handler. |
| [dnd/player/capture.py:292](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:292)<br>`capture_interval` | `292: EventQueue.iter_events_since(start_cursor)` | requested interval / P default | Copies requested interval; absent context starts actor-fact fold at zero even when start_cursor > 0. | Live callers supply persistent context. Reject retired native intervals explicitly; use disk reader for historical capture. |
| [dnd/player/capture.py:443](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:443)<br>`_retained_body` | `443: EventQueue.child_links(event, end_cursor=end_cursor)` | CR capture | Freeze links bounded by capture end cursor into detached event. | Keep late-child/index evidence until detached body is complete. |
| [dnd/player/capture.py:562](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:562)<br>`advance_capture` | `562: EventQueue.iter_events_since(checkpoint.cursor)` | CR incremental / P default | Fold checkpoint tail; pending root records survive operations until causal root closes. | Keep uncaptured tail/open graph; preserve checkpoint. Fresh zero checkpoints need startup-only or explicit archive source. |
| [dnd/player/capture.py:684](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:684)<br>`_lineage_versions` | `684: EventQueue.get_events_by_lineage(identity)`<br>`685: EventQueue.get_event_index(event.uuid)` | CR capture helper | Read all retained versions and indexes for roots/children in _lineage_graph. | Keep complete open graph/version range until capture; use absolute indexes, fail on missing required history. |
| [dnd/player/capture.py:721](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:721)<br>`_lineage_graph` | `721: EventQueue.child_links(event, end_cursor=context.end_cursor)`<br>`730: EventQueue.get_event_by_uuid(identity)` | CR capture | Walk completed/canceled roots including children emitted after parent completion. | Capture group remains pinned until every required version/link/presentation is detached; root completion alone insufficient. |
| [dnd/player/session.py:222](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:222)<br>`create_session` | `222: EventQueue.iter_events_since(0)` | S (prefix 0) | Collect startup EntityBornEvent values before initializing audiences. | Allow only before startup retirement; detach/release Session.births after startup recording/capture. |
| [dnd/player/session.py:300](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:300)<br>`create_authored_session` | `300: EventQueue.iter_events_since(0)` | S (prefix 0) | Collect authored-world startup births before initializing audiences. | Same startup boundary; no later runtime full-prefix read. |
| [dnd/player/session.py:466](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:466)<br>`_operation` | `466: EventQueue.iter_events_since(start_cursor)` | CR | After mutation collect current interval's terminal roots for application capture. | Retire after operation construction, shared capture/projection, AI consumption and recording acknowledgement. |
| [dnd/spatial/area_conditions.py:644](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/area_conditions.py:644)<br>`SpatialCondition.activate` | `644: EventQueue.get_event_by_uuid(effect.parent_event)` | CR | After group/change settlement complete original condition application parent. | Keep application graph through activation and post-group completion. |
| [dnd/spatial/area_conditions.py:855](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/area_conditions.py:855)<br>`SpatialCondition.remove_from_runtime_owner` | `855: EventQueue.get_event_by_uuid(prepared_removal_effect.parent_event)` | CR | After spatial removal settlement complete prepared removal's parent. | Keep removal graph through final removal publication. |
| [dnd/spatial/restraints.py:242](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/restraints.py:242)<br>`preserve_spatial_restraint` | `242: EventQueue.get_event_by_uuid(event.parent_event)` | CR | Current removal parent distinguishes replacement from source retirement. | Keep replacement/removal ancestry until teardown decision. |
| [dnd/spatial/trap_payloads.py:27](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/trap_payloads.py:27)<br>`retreat_after_saved_entry` | `27: entry.get_parent_event()` | CR | Walk current ancestors to entry; derive forced retreat destination. | Retain entry/movement graph until retreat publishes. |
| [dnd/spatial/triggers.py:204](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/triggers.py:204)<br>`Tripwire._apply.crossed` | `204: EventQueue.get_event_by_uuid(event.parent_event)` | CR | Current entry's step parent determines segment crossing. | Retain current movement parent through trap dispatch. |
| [dnd/spells/abjuration.py:3847](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/abjuration.py:3847)<br>`AntilifeShellZone.relocate_anchor` | `3847: EventQueue.get_event_by_uuid(parent_event.parent_event)` | CR | Current movement's parent distinguishes portal transfer while relocating live shell. | Keep current movement/portal graph; original cast body is not read here. |
| [dnd/spells/evocation.py:907](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/evocation.py:907)<br>`Fireball._apply_target_applications.resolve` | `907: EventQueue.get_event_history(effect_event.uuid)`<br>`937: EventQueue.get_event_history(effect_event.uuid)` | CR | Read current cast's latest phase/cancellation before/after target applications. | Keep cast lineage until all recipients, group settlement and cancellation/finalization complete. |
| [dnd/summoning/system.py:400](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/summoning/system.py:400)<br>`SummoningSystem.prepare_condition_removal` | `400: EventQueue.get_event_by_uuid(involuntary_loss.parent_event_uuid)`<br>`403: EventQueue.get_events_by_lineage(damage.parent_lineage)` | CR | Loss record resolves current damage and whether owning damage lineage completed. | Keep defeat/damage graph through deferred summon/condition cleanup. |
| [dnd/summoning/system.py:480](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/summoning/system.py:480)<br>`SummoningSystem._resolve` | `480: EventQueue.get_event_by_uuid(event.parent_event)` | CR | Current life-state change resolves caster-defeat parent for dismissal. | Keep defeat graph through dismissal publication. |
| [dnd/summoning/system.py:532](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/summoning/system.py:532)<br>`SummoningSystem._settled` | `532: EventQueue.get_event_by_uuid(receipt.removal_event_uuid)` | CR | Deferred removal receipt resolves current removal event before combatant departure. | Keep removal graph through receipt settlement and departure; terminal phase alone insufficient. |

### Call-count reconciliation

| Method | Calls |
| --- | ---: |
| `_collect_child_combat_logs` | 3 |
| `child_links` | 12 |
| `get_children_events` | 2 |
| `get_event_by_uuid` | 42 |
| `get_event_history` | 4 |
| `get_event_index` | 2 |
| `get_events_by_lineage` | 3 |
| `get_parent_event` | 8 |
| `handler_presentations` | 2 |
| `is_first_at_phase` | 1 |
| `iter_events_since` | 7 |
| **Total native reader calls** | **86** |

## Reader definitions and API semantics

Definitions are not additional callsites. The five whole-history filter helpers have no `dnd/` callers; they still need explicit retained-window semantics or an explicit disk-history entrypoint once pruning exists. Leaving their names/docs implying full native history would hide truncation from future callers.

| Definition | Current behavior / required disposition |
| --- | --- |
| [dnd/core/events.py:622](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:622) `Event.get_children_events` | Current child graph resolver; direct lineage and UUID paths both inventoried. |
| [dnd/core/events.py:638](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:638) `Event.get_parent_event` | Current parent resolver; latest parent lineage preferred over original parent UUID. |
| [dnd/core/events.py:652](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:652) `Event._collect_child_combat_logs` | Current completion's recursive log collector; final log must be detached before child versions disappear. |
| [dnd/core/events.py:697](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:697) `Event.effective_handler_presentations` | Property wrapper; its six property reads and implicit Event.model_copy path are inventoried. |
| [dnd/core/events.py:1953](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1953) `EventQueue.event_cursor` | Scalar append position currently equals retained list length; must become absolute. |
| [dnd/core/events.py:1968](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1968) `EventQueue.iter_events_since` | Native interval iterator currently indexes from zero; retained-base translation and explicit stale-interval rejection required. |
| [dnd/core/events.py:1975](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1975) `EventQueue.get_event_index` | UUID to absolute source position; keep positions stable while retained. |
| [dnd/core/events.py:1980](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1980) `EventQueue.get_events_by_lineage` | Retained lineage versions; complete open groups must stay available. |
| [dnd/core/events.py:2383](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2383) `EventQueue.get_event_by_uuid` | Native lookup only; older-state dependencies must be removed before pruning. |
| [dnd/core/events.py:2388](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2388) `EventQueue.handler_presentations` | Native stored object gets latest queue evidence; detached object uses carried tuple. |
| [dnd/core/events.py:2400](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2400) `EventQueue.child_links` | Native late-child/index merge or carried-list fallback; index/child pruning must be coordinated. |
| [dnd/core/events.py:2978](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2978) `EventQueue.get_events_chronological` | Zero dnd callers; sorts retained list, optionally filters timestamps. Clarify retained scope or use archive for full history. |
| [dnd/core/events.py:3004](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3004) `EventQueue.get_event_history` | All retained versions of UUID's lineage; four current transaction/cast callsites. |
| [dnd/core/events.py:3021](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3021) `EventQueue.get_events_by_type` | Zero dnd callers; returns mutable type-index list. Clarify retained scope. |
| [dnd/core/events.py:3026](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3026) `EventQueue.get_events_by_phase` | Zero dnd callers; returns mutable phase-index list. Clarify retained scope. |
| [dnd/core/events.py:3031](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3031) `EventQueue.get_events_by_source` | Zero dnd callers; returns mutable source-index list. Clarify retained scope. |
| [dnd/core/events.py:3036](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3036) `EventQueue.get_events_by_target` | Zero dnd callers; returns mutable target-index list. Clarify retained scope. |
| [dnd/core/events.py:3041](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3041) `EventQueue.is_first_at_phase` | Prior versions of the current lineage enforce one trigger per phase. |

## Scalar cursor callsites

These 37 reads retain no native event. All require a monotonic absolute append cursor after pruning; comparisons, ranges and observer cause indexes must retain their current meaning. The exact function/line list is included so a list-length implementation cannot survive unnoticed.

| File / function | Lines | Purpose / last consumer |
| --- | --- | --- |
| [dnd/actions.py:380](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/actions.py:380) `commit_forced_movement` | 380, 410 | Bracket this movement's published interval. |
| [dnd/actions.py:913](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/actions.py:913) `Move._apply` | 913, 1082 | Movement interval/publication boundary. |
| [dnd/actions.py:3755](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/actions.py:3755) `Jump._apply` | 3755, 3845 | Jump interval/publication boundary. |
| [dnd/ai/runtime/state_projection.py:185](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/ai/runtime/state_projection.py:185) `current_source_event_cursor` | 185 | Pure cursor wrapper; no dnd callsites found. |
| [dnd/core/base_block.py:1965](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_block.py:1965) `BaseBlock.publish_condition_application` | 1965 | Stamp current condition publication's source cursor. |
| [dnd/core/events.py:1627](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1627) `EventQueue._run_handler` | 1627, 1631 | Count events emitted by one handler; direct list-slice dependency is in storage table. |
| [dnd/core/events.py:2215](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2215) `EventQueue.preflight` | 2215, 2221 | Assert veto-only preflight published no events. |
| [dnd/encounter.py:979](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/encounter.py:979) `Encounter._skip_surprised_turn` | 979 | Stamp skipped turn's start for witness collection. |
| [dnd/encounter.py:1067](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/encounter.py:1067) `Encounter.start_turn` | 1067 | Stamp active turn start; witness accumulator replaces later history scan. |
| [dnd/player/application.py:42](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/application.py:42) `initialize_audiences` | 42 | Startup capture end. |
| [dnd/player/capture.py:287](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:287) `capture_interval` | 287 | Validate requested interval against current append end. |
| [dnd/player/capture.py:646](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:646) `capture_context` | 646 | Default context end when caller omits it. |
| [dnd/player/session.py:136](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:136) `_start_session.capture` | 136 | Stamp session-start capture boundary. |
| [dnd/player/session.py:336](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:336) `_player_choices_for_transport` | 336, 355 | Assert discovery leaves event stream unchanged. |
| [dnd/player/session.py:407](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:407) `_retained_row` | 407 | Validate retained discovery/selection row against current source boundary. |
| [dnd/player/session.py:463](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:463) `_operation` | 463 | Operation end cursor. |
| [dnd/player/session.py:505](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:505) `execute_player_action` | 505 | Operation start cursor. |
| [dnd/player/session.py:545](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:545) `equip_player_item` | 545 | Operation start cursor. |
| [dnd/player/session.py:556](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:556) `unequip_player_item` | 556 | Operation start cursor. |
| [dnd/player/session.py:566](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:566) `prepare_player_spells` | 566 | Operation start cursor. |
| [dnd/player/session.py:578](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:578) `study_player_spell_mastery` | 578 | Operation start cursor. |
| [dnd/player/session.py:590](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:590) `toggle_player_handler` | 590 | Operation start cursor. |
| [dnd/player/session.py:603](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:603) `end_player_turn` | 603 | Operation start cursor. |
| [dnd/player/session.py:610](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/session.py:610) `advance_controller` | 610 | Operation start cursor. |
| [dnd/scenarios/battlefield_catalog.py:1414](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/scenarios/battlefield_catalog.py:1414) `build_battlefield` | 1414 | Cold-build cursor invariant. |
| [dnd/scenarios/battlefield_catalog.py:1492](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/scenarios/battlefield_catalog.py:1492) `_validate_cold_world` | 1492 | Require initial empty native world. |
| [dnd/spatial/portals.py:143](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/portals.py:143) `Portal.transfer` | 143 | Portal operation/group interval. |
| [dnd/spells/conjuration.py:580](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/conjuration.py:580) `MistyStep._apply` | 580 | Teleport operation/group interval. |
| [dnd/spells/conjuration.py:4212](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/conjuration.py:4212) `DimensionDoor._apply` | 4212 | Teleport operation/group interval. |
| [dnd/spells/conjuration.py:4597](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/conjuration.py:4597) `HeroesFeastSource._apply` | 4597 | Condition/source publication interval. |
| [dnd/spells/necromancy.py:1817](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/necromancy.py:1817) `HarmSource._apply` | 1817 | Condition/source publication interval. |

## Direct native storage access

All 60 attribute occurrences are in `dnd/core/events.py`. **R** means a read; **W** means a mutation. Assignment to a dictionary slot and container methods are classified by operation rather than AST attribute context. Readers overlap the callsite table; mutations are included to make all owners and hidden index dependencies explicit.

Queue storage declarations (not reads): `_events_by_lineage` 1360, `_lineage_children` 1363, `_dispatched_presentations` 1365, `_events_by_uuid` 1366, `_event_indexes_by_uuid` 1367, type/phase/source/target indexes 1368–1371, `_all_events` 1372, `_pending_event_batch` 1420.

| Function | Every access (line, R/W, attribute) | Reach / last consumer | Required before retirement |
| --- | --- | --- | --- |
| [dnd/core/events.py:631](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:631) `Event.get_children_events` | `631 R EventQueue._events_by_lineage` | **CR**. Latest child versions; last consumer is completion observer evidence or residue application. | Retain child lineages until causal capture finishes. |
| [dnd/core/events.py:645](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:645) `Event.get_parent_event` | `645 R EventQueue._events_by_lineage` | **CR**. Latest parent version for current ancestry callers. | Retain current parent lineage through those callers. |
| [dnd/core/events.py:666](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:666) `Event._collect_child_combat_logs` | `666 R EventQueue._events_by_lineage`<br>`682 R EventQueue._events_by_lineage` | **CR**. Latest logged descendant version, recursively, during parent completion. | Detach final log tree before deleting lineage buckets. |
| [dnd/core/events.py:1628](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1628) `EventQueue._run_handler` | `1628 R cls._all_events`<br>`1678 R cls._all_events`<br>`1681 R cls._dispatched_presentations`<br>`1695 R cls._events_by_uuid`<br>`1698 W cls._dispatched_presentations` | **CR / scalar**. Before/after handler append range; read current presentation and UUID identity, write final evidence. | Use absolute cursor range or explicit retained-base translation; no retirement inside handler. Freeze evidence before pruning presentation map. |
| [dnd/core/events.py:1920](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1920) `EventQueue.batch_on_event_callbacks` | `1920 W cls._pending_event_batch`<br>`1927 R cls._pending_event_batch`<br>`1929 W cls._pending_event_batch` | **CR batch**. Context-local event list dispatched at outermost finally; list retains bodies until callbacks return. | Drain batch (including AI) before retirement; reset is a write, not a historical query. |
| [dnd/core/events.py:1955](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1955) `EventQueue.event_cursor` | `1955 R cls._all_events` | **scalar**. Returns len(_all_events). | Separate absolute append cursor from retained list length. |
| [dnd/core/events.py:1971](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1971) `EventQueue.iter_events_since` | `1971 R cls._all_events`<br>`1972 R cls._all_events` | **requested interval**. Indexes native list by absolute-looking cursor, currently zero-based list offset. | Add retained-base translation; reject requests preceding retained range. |
| [dnd/core/events.py:1977](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1977) `EventQueue.get_event_index` | `1977 R cls._event_indexes_by_uuid` | **scalar lookup**. Maps event UUID to stream index for current capture and sensory stamping. | Indexes remain absolute and disappear only after last native consumer. |
| [dnd/core/events.py:1982](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1982) `EventQueue.get_events_by_lineage` | `1982 R cls._events_by_lineage` | **lineage API**. Returns tuple of lineage's stored versions. | Bound to retained graph; missing history cannot pass as complete capture. |
| [dnd/core/events.py:2077](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2077) `EventQueue.register` | `2077 R cls._events_by_uuid` | **CR**. Existing-UUID membership prevents duplicate/current-version publication. | Retain active version identities until publication closes; do not keep historical bodies for this check. |
| [dnd/core/events.py:2124](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2124) `EventQueue.invoke_admitted_system_effect` | `2124 R cls._events_by_uuid` | **CR**. Requires this admitted current effect to exist before system dispatch. | Retire only after effect dispatch and callbacks close. |
| [dnd/core/events.py:2345](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2345) `EventQueue.register_completion_sequence` | `2345 R cls._events_by_uuid`<br>`2356 R cls._pending_event_batch` | **CR batch**. Checks each new completion's UUID and pending-batch context before ordered storage/dispatch. | Keep sequence and pending batch intact until callbacks/capture finish. |
| [dnd/core/events.py:2366](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2366) `EventQueue._record_handler_result` | `2366 R cls._events_by_uuid` | **CR**. Checks current result identity before extending links/storing it. | Keep current dispatched/result versions through storage. |
| [dnd/core/events.py:2385](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2385) `EventQueue.get_event_by_uuid` | `2385 R cls._events_by_uuid` | **UUID API**. Returns indexed native version, if present. | Keep only required live graph versions; callers with older obligations change as main census specifies. |
| [dnd/core/events.py:2395](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2395) `EventQueue.handler_presentations` | `2395 R cls._events_by_uuid`<br>`2396 R cls._dispatched_presentations` | **CR / detached**. Uses queue evidence only when argument is the indexed native object. | Copy final tuple onto detached values before pruning both UUID and presentation owners. |
| [dnd/core/events.py:2408](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2408) `EventQueue.child_links` | `2408 R cls._event_indexes_by_uuid`<br>`2409 R cls._lineage_children`<br>`2412 R cls._event_indexes_by_uuid`<br>`2414 R cls._event_indexes_by_uuid` | **CR / detached**. Looks up version index, late-child list and indexes for bisect; absent native version returns its carried lists. | Prune child UUID/index references together after final capture; never leave bisect keys pointing at removed UUID indexes. |
| [dnd/core/events.py:2448](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2448) `EventQueue._store_event` | `2448 R cls._events_by_uuid`<br>`2482 W cls._events_by_lineage`<br>`2483 W cls._events_by_uuid`<br>`2486 W cls._lineage_children`<br>`2491 W cls._events_by_type`<br>`2492 W cls._events_by_phase`<br>`2493 W cls._events_by_source`<br>`2496 W cls._events_by_target`<br>`2498 R cls._all_events`<br>`2498 W cls._event_indexes_by_uuid`<br>`2499 W cls._all_events`<br>`2500 R cls._pending_event_batch` | **CR / storage**. Duplicate check, per-index append, absolute-looking index assignment from len(list), and pending-batch routing. | Assign monotonic absolute index; remove retired versions from every owner in lockstep after consumers finish. |
| [dnd/core/events.py:2934](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2934) `EventQueue.reset` | `2934 W cls._all_events`<br>`2935 W cls._events_by_uuid`<br>`2936 W cls._event_indexes_by_uuid`<br>`2937 W cls._events_by_type`<br>`2938 W cls._events_by_phase`<br>`2939 W cls._events_by_source`<br>`2940 W cls._events_by_target`<br>`2941 W cls._events_by_lineage`<br>`2942 W cls._lineage_children`<br>`2943 W cls._dispatched_presentations`<br>`2963 W cls._pending_event_batch` | **mutation only**. Clears containers/context at generation reset; no historical query. | Reset new cursor/base state too; reset-only cleanup does not bound a running game. |
| [dnd/core/events.py:2989](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2989) `EventQueue.get_events_chronological` | `2989 R cls._all_events` | **historical API; zero dnd callers**. Sorts all stored events; optional timestamp filtering. | Make retained-window semantics explicit or use disk history for full-game queries; no silent full-history claim. |
| [dnd/core/events.py:3013](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3013) `EventQueue.get_event_history` | `3013 R cls._events_by_uuid`<br>`3018 R cls._events_by_lineage` | **lineage API**. Resolve any version to lineage then sort that lineage's versions. | Current callers are current transaction/cast only; retain complete current lineage until their cleanup. |
| [dnd/core/events.py:3023](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3023) `EventQueue.get_events_by_type` | `3023 R cls._events_by_type` | **historical API; zero dnd callers**. Return stored type bucket by reference. | Specify retained-window behavior; avoid whole-history fallback or retained body lists for replay. |
| [dnd/core/events.py:3028](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3028) `EventQueue.get_events_by_phase` | `3028 R cls._events_by_phase` | **historical API; zero dnd callers**. Return stored phase bucket by reference. | Same retained-window/API boundary as type query. |
| [dnd/core/events.py:3033](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3033) `EventQueue.get_events_by_source` | `3033 R cls._events_by_source` | **historical API; zero dnd callers**. Return stored source bucket by reference. | Same retained-window/API boundary as type query. |
| [dnd/core/events.py:3038](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3038) `EventQueue.get_events_by_target` | `3038 R cls._events_by_target` | **historical API; zero dnd callers**. Return stored target bucket by reference. | Same retained-window/API boundary as type query. |
| [dnd/core/events.py:3051](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:3051) `EventQueue.is_first_at_phase` | `3051 R cls._events_by_lineage` | **CR**. Walk prior versions of current lineage until this version or earlier same phase. | Retain current lineage while duplicate phase checks remain possible. |

## Child and presentation properties / carried fields

These 30 AST attribute occurrences include the six property reads that invoke `EventQueue.handler_presentations` indirectly. Carried child IDs and public projection nodes are separated from native body resolution.

| File / function | Every attribute occurrence | Reach, last consumer and required treatment |
| --- | --- | --- |
| [dnd/content/characters/progression.py:500](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/characters/progression.py:500) `remove_last_class_level` | `500 completed.children_events (Store)`<br>`501 completed.lineage_children_events (Store)` | W, CR: write accumulated links onto the current reversal completion; IDs only. Freeze after reversal children before capture. |
| [dnd/core/events.py:628](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:628) `Event.get_children_events` | `628 self.children_lineages (Load)`<br>`630 self.children_lineages (Load)` | R, CR: carried child-lineage IDs select native lineage buckets; last consumers are completion evidence/residue application. |
| [dnd/core/events.py:664](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:664) `Event._collect_child_combat_logs` | `664 self.children_lineages (Load)`<br>`665 self.children_lineages (Load)` | R, CR: carried child-lineage IDs drive native recursive log lookup; finish parent log before graph retirement. |
| [dnd/core/events.py:1681](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1681) `EventQueue._run_handler` | `1681 presented.effective_handler_presentations (Load)` | Property R, CR: current presentation evidence before appending handler's own evidence; final tuple must be detached. |
| [dnd/core/events.py:2375](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2375) `EventQueue._record_handler_result` | `2375 result.children_events (Load)`<br>`2375 result.lineage_children_events (Load)` | R, CR: compare current result links with current dispatch links before storing. |
| [dnd/core/events.py:2411](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2411) `EventQueue.child_links` | `2411 event.children_events (Load)`<br>`2411 event.lineage_children_events (Load)`<br>`2416 event.children_events (Load)`<br>`2416 event.lineage_children_events (Load)`<br>`2418 event.children_events (Load)`<br>`2418 event.lineage_children_events (Load)` | R, CR/detached: fallback or merge carried UUID lists with native late-child IDs. Lists carry identities, not native children; freeze them before removing the native source. |
| [dnd/player/capture.py:213](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:213) `_safe_to_detach` | `213 event.effective_handler_presentations (Load)` | Property R, CR capture: tests whether event has handler evidence before selecting detachment path; complete evidence before retirement. |
| [dnd/player/capture.py:358](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:358) `_event_header` | `358 event.lineage_children_events (Load)`<br>`359 event.children_events (Load)`<br>`360 event.children_lineages (Load)`<br>`365 event.effective_handler_presentations (Load)` | R + property R, CR capture: copies UUID/lineage lists and final presentation tuple into plain retained header. |
| [dnd/player/capture.py:722](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:722) `_lineage_graph` | `722 event.lineage_children_events (Load)`<br>`741 event.children_lineages (Load)` | R, CR capture: native child IDs/current link identity drive complete causal traversal; retain graph until this walk is complete. |
| [dnd/player/event_record.py:160](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/event_record.py:160) `encode_event` | `160 event.effective_handler_presentations (Load)` | Property R, detached recording (or native input): serialize final presentation values. Encode before native retirement or encode an already-complete detached value. |
| [dnd/player/projection.py:979](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/projection.py:979) `_content_attributions` | `979 event.effective_handler_presentations (Load)` | Property R, detached projection: read carried handler content facts; no native retention once capture supplied final tuple. |
| [dnd/player/projection.py:1599](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/projection.py:1599) `_leave_event` | `1599 event.effective_handler_presentations (Load)`<br>`1605 event.children_lineages (Load)` | Property/field R, detached projection: read carried presentations and child-lineage IDs to construct public lineage. |
| [dnd/player/projection.py:1853](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/projection.py:1853) `_public_occurrences` | `1853 node.children_lineages (Load)`<br>`1859 node.children_lineages (Load)` | Field R, public projected nodes: walk already-built child-lineage IDs; no native queue lookup. |
| [dnd/player/reduction.py:711](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/reduction.py:711) `parent_lineages` | `711 node.children_lineages (Load)` | Field R, public projected nodes: derive parent relations from carried child IDs; no native queue lookup. |
| [dnd/player/reduction.py:822](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/reduction.py:822) `lineage_branch` | `822 node.children_lineages (Load)` | Field R, public projected nodes: traverse projected child IDs; no native queue lookup. |

The six direct carried-private-tuple accesses are also classified; none introduces another native storage lookup:

| File / function | Access | Last consumer / disposition |
| --- | --- | --- |
| [dnd/core/events.py:711](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:711) `Event.model_copy` | W `copied._effective_handler_presentations` | Copy current final evidence into the new value; source queue lookup is in the 86-call table. |
| [dnd/core/events.py:1700](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1700) `EventQueue._run_handler` | W `presented._effective_handler_presentations` | Carry evidence on unstored result; indexed native result uses separate queue presentation owner. |
| [dnd/core/events.py:2396](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2396) `EventQueue.handler_presentations` | R at **2396, 2397** `event._effective_handler_presentations` | Default native tuple / detached tuple; detached readers continue without queue ownership. |
| [dnd/player/capture.py:365](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:365) `_event_header` | W `header._effective_handler_presentations` | Freeze tuple during capture. |
| [dnd/player/event_record.py:206](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/event_record.py:206) `decode_event` | W `event._effective_handler_presentations` | Restore tuple from disk for passive replay; no native registration/history dependency. |

The private tuple's declaration at `core/events.py:380` is not an access.

## Helper entrypoints and zero-cursor paths

This table makes the important wrappers explicit, including paths that do not contain the leaf queue method name themselves.

| Wrapper / caller | Exact source path | Reach / last consumer | Required treatment |
| --- | --- | --- | --- |
| Capture checkpoint default | [dnd/player/capture.py:149](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:149); cursor default **150** | New `CaptureCheckpoint` starts at **0**. | Startup-only default, or caller supplies maintained checkpoint; never silently clamp it to retained base. |
| `capture_interval` absent context | [dnd/player/capture.py:315](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:315) | Constructs `CaptureCheckpoint(generation)`, then folds from zero to `end_cursor` even if interval's `start_cursor` is nonzero. | Require maintained context for post-startup live capture, or use explicit disk historical path. |
| `capture_lineages` absent context | [dnd/player/capture.py:698](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:698) | Constructs fresh zero checkpoint before capturing requested roots. | Same; changing only the requested roots does not make this incremental. |
| `capture_lineage` convenience wrapper | [dnd/player/capture.py:591](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:591), call **599** | Has no context argument and always takes `capture_lineages`' zero-checkpoint fallback. No dnd callsites of this wrapper found. | Add explicit supported context/source semantics or reject retired-prefix use; do not leave a misleading live convenience path. |
| Startup application | [dnd/player/application.py:43](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/application.py:43), calls **44, 46** | One fresh checkpoint, shared context; startup interval intentionally starts at zero. | Finish initialization + durable startup capture before first retirement. |
| Normal application operation | [dnd/player/application.py:91](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/application.py:91), call **98** | Uses existing session checkpoint and supplies `context` to all seat captures. | Preserve this shared incremental path; finish all seat projections before retiring source. |
| `capture_context` | [dnd/player/capture.py:635](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:635), helpers **654, 674** | Calls `_lineage_graph` for roots, then `advance_capture` from passed checkpoint. Dnd callers: application **44, 91**, capture defaults **315, 698**. | Preserve interleaved root groups/pending records and make missing required interval explicit. |
| `_lineage_versions` | [dnd/player/capture.py:683](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:683), callers **720, 733, 742** | Helper resolves both native lineage versions and source indexes during `_lineage_graph`. | Keep entire current graph until walk completes; no index/child dangling references. |
| Retained-body chain | [dnd/player/capture.py:415](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:415), **420, 430, 443** | `_retained_event -> _cached_body -> _retained_body -> child_links`; callers **309, 330, 813, 816**. | Finalize carried links/presentations before record leaves native boundary. Cache is operation context, not archive substitute. |
| Native event copy | [dnd/core/events.py:703](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:703), read **711** | All Event `model_copy` uses implicitly freeze presentation evidence; broad mutator callsites are not separately counted as native-read expressions. | Copy while required native presentation evidence exists; later detached copy uses its carried tuple. |
| Movement completion evidence | [dnd/core/events.py:528](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:528) | `Event.phase_to` invokes the event's completion-evidence override; overrides read native entry children at **4564, 4683–4684, 4753–4754**. | Movement completion and capture must precede graph retirement. |
| Turn witness closure | [dnd/encounter.py:675](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/encounter.py:675), **1123 -> 1150** | Active combatant leave and turn end call `_turn_identity_observers`, which scans from turn start. | Replace scan with current turn's accumulated witness IDs before retiring earlier operations of that turn. |
| AI advance paths | [dnd/ai/runtime/knowledge_system.py:34](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/ai/runtime/knowledge_system.py:34), **62, 75 -> 39** | Batch callback, new assignment, and explicit knowledge read all call `_advance`. New `AIKnowledge.source_cursor` defaults zero at [dnd/ai/runtime/knowledge_reduction.py:162](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/ai/runtime/knowledge_reduction.py:162). | Open assignment incrementality stays. New assignment streams archived prefix + native tail using same controlled entities and `consume`; preserve contiguity and remembered knowledge. |
| Residue-origin helper | [dnd/residues.py:177](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/residues.py:177) -> [dnd/conditions.py:1102](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/conditions.py:1102) | One in-dnd caller passes current entry. Helper derives persistent position data from current graph. | Keep current movement graph until origin extracted; original movement body need not survive with condition. |
| Trap retreat helper | [dnd/spatial/mechanisms.py:171](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/mechanisms.py:171), [dnd/spatial/jaws.py:161](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/jaws.py:161) -> [dnd/spatial/trap_payloads.py:20](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/trap_payloads.py:20) | Two callers pass current trap/entry cause; helper walks to current entry then emits retreat. | Keep causal graph through retreat publication, including deferred current-group calls. |
| Diagnostic cursor wrapper | [dnd/ai/runtime/state_projection.py:183](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/ai/runtime/state_projection.py:183) | `current_source_event_cursor` returns scalar cursor; zero dnd callers. | Preserve absolute diagnostic/replay correlation; no historical body owner. |

`capture_interval`, `capture_lineages` and `capture_context` have no other in-`dnd` callsites than those listed. External test/devtool/server use of their default signatures must be reconciled by the owning implementation before changing the interface; it is not included in the dnd-only counts.

## String-selected queue readers in cold content loading

This is a real access path missed by a method-call-only census. It is **cold bootstrap/import rollback**, not a repeated-turn scan.

| File / function | Exact access | Reach / last consumer | Required treatment |
| --- | --- | --- | --- |
| [dnd/content_system/pack_loader.py:81](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content_system/pack_loader.py:81) `_EVENT_QUEUE_STATE_ATTRIBUTES` | History slot string names **82–91**; context tuple **120–124** includes pending batch at **122**. | Defines slots read by the dynamic protection/snapshot helpers. | Include new absolute cursor/retained-base fields when introduced; keep existing cold-state guard complete. |
| [dnd/content_system/pack_loader.py:866](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content_system/pack_loader.py:866) `_engine_runtime_attribute_specs` | **879–882** enumerate `(EventQueue, attribute)`. | Carries queue identity indirectly into generic helpers. | Do not mistake absence of literal `EventQueue._all_events` for absence of access. |
| [dnd/content_system/pack_loader.py:886](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content_system/pack_loader.py:886) `_require_cold_engine_runtime` | Generic `getattr(owner, name)` **899**; context `getattr(EventQueue, name)` **913** and `.get()` **916**. | Called at **740** before pack execution; rejects live native slots. | Maintain cold guard when storage representation changes; no gameplay-history pin needed. |
| [dnd/content_system/pack_loader.py:824](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content_system/pack_loader.py:824) `_snapshot_engine_runtime` | Attribute helper **827**; context read **832, 835** and clone/token **836, 842**. | Called at **747**, after cold guard; snapshot lasts through content import validation/rollback. | New cursor/base state participates in same snapshot if introduced. |
| [dnd/content_system/pack_loader.py:933](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content_system/pack_loader.py:933) `_snapshot_runtime_attribute` | Dynamic read **937**, original ref **941**, clone **942**, token **943**. | Clones container structure for cold-import rollback; native objects would remain object refs, but live loading is guarded. | Keep this cold-only; no separate runtime archive owner is justified. |
| [dnd/content_system/pack_loader.py:964](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content_system/pack_loader.py:964) `_engine_runtime_mutations` | Dynamic read **970**, state token **971**, context value read **977**. | Called at **794** to compare import output with cold snapshot. | Include introduced queue scalars/slots in existing protection set. |
| [dnd/content_system/pack_loader.py:995](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content_system/pack_loader.py:995) `_restore_engine_runtime` | **998–1004** restore original containers/contexts. | Mutation, not history query; exception rollback ends cold-loader snapshot lifetime. | Preserve exact rollback of new cursor/base state; do not retain this snapshot during games. |

`_clone_runtime_state` (**1047**) and `_runtime_state_token` (**1072**) recursively process the values handed to these helpers; neither discovers additional gameplay history. This ledger records the existing dynamic loader code, not a proposal to introduce more reflective access.

## Historical Stage B exit gate and retirement handoff

At the initial audit, Stage B's **classification** requirement was met by this source inventory: no inventoried reader was left with unknown reach. Classification alone did **not** mark Stage B complete. The following implementation/evidence requirements were handed to later stages; their completed reconciliation is recorded below:

1. Replace the **LP** sheet/concentration dependencies and **T** turn-witness scan with the existing owners' bounded current facts; preserve publication de-duplication and identity witnesses, including leave/death during a turn. Do not replace them with a map that grows once per event.
2. Reconcile every row against the implementation and updated source positions. All current-resolution rows keep an explicit last consumer; zero-cursor entrypoints and dynamic private accesses remain visible. The 86/37 counts are a baseline, not a hardcoded target after repairs.
3. Assign the **P** paths to the already-planned archive work: new AI assignments fold the exact controlled tuple's archived objective prefix plus native tail; post-startup live capture uses its maintained checkpoint/context. Mark these **pending Stage C**, not “safe because normally called at startup.”
4. Complete the separate objective-event-family ledger, baseline/repaired owner slopes and numeric acceptance budget required by the plan. This reader census supplies no retained-byte ranking.
5. Before Stage D enables any retirement, qualify absolute cursors/indexes, all-index deletion, late-child/presentation detachment, batch/group/capture completion and archive acknowledgement. No unresolved current graph, pending consumer, failed archive write or required native interval may be discarded. Old native interval requests fail explicitly; full-game history comes from disk.

The last native consumer is the maximum of gameplay cleanup, group/deferred settlement, log/presentation construction, shared capture, seat projection and currently open AI consumption. Durable recording must then acknowledge that exact complete prefix before the next mutation can make its retirement safe. Client connectivity/acknowledgement is not a native-history consumer gate.

Source review found no in-dnd cross-round ancestry scan in the authored spell/action/condition readers listed above. That finding supports current causal graph retention; it does not prove an arbitrary fixed tail length is safe. An unresolved graph can cross operation boundaries, and a new assignment legitimately needs the full archived past.

## Separate source finding from the first measurement cohort

While this ledger was being prepared, the parent measurement identified accumulating discovery actions. The following producer path is source-verified and belongs to the already-authorized transient-owner repairs; it is **not another history-reader call** and is excluded from all counts above.

- [dnd/entity.py:7110](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/entity.py:7110) `Entity.observed_world_use_sources` calls each observed item's `get_use_actions` during discovery.
- [dnd/items/environment_interactables.py:624](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/items/environment_interactables.py:624) `StorageChest.get_use_actions` constructs `lid_action(...)`, where **623** selects `CloseChestAction` or `OpenChestAction`. At **632**, each accessible pickable child also gets a new `LootItemAction`.
- [dnd/items/environment.py:346](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/items/environment.py:346) and **355**, `DirectionalDoor.get_use_actions`, construct new close/open action templates.
- These constructors omit `use_register=False`. [dnd/core/base_object.py:146](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_object.py:146) defaults it to true and **173–174** retain each new instance in the strong registry.
- [dnd/blocks/base_item.py:1445](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/blocks/base_item.py:1445) `bind_dynamic_use_action` only binds provider metadata and returns the object (**1452–1458**); it does not release the registry owner.

The discovery result's useful lifetime is the current offered selection/validation. The registry currently outlives that result. Repair constructor/ownership behavior and preserve legitimate action selection; merely freeing the discovery list cannot release the registry reference. The variable factory explains why searching only literal `OpenChestAction(` call text missed this producer. Numerical measurements belong to the baseline report; this ledger claims only the verified source path.

## Limits

This is static classification, not a game/replay run or a proof of maximum causal-group size. It does not inspect arbitrary external pack source or alter public API callers outside `dnd/`. No blanket “retain one round,” arbitrary tail length, native whole-prefix fallback, new world-state system, or per-event tombstone map follows from this census. Required live condition/item/knowledge state stays with its existing owner; historical bodies can disappear only after the consumers above and complete recording finish.

## Stage C/D reconciliation — 2026-10-26

This section records the implementation snapshot after archive/replay qualification
and native retirement admission. The baseline tables and deliverable-1 count above
remain unchanged. The exact scanner printed above was rerun over the current
**362 Python files under `dnd/`**; no engine imports or game runs were performed
for this reconciliation. These scanner counts were captured when Stage D
integration and Stage E measurement were being qualified; their final evidence
is recorded at the end of this section. Static classification alone is not an
acceptance result.

| Same inventory unit | Current count |
| --- | ---: |
| Native-history/child/presentation method-call expressions | **94**, in **25 files**, grouped into **73 functions** |
| Scalar `event_cursor()` call expressions | **41**, in **14 files / 33 functions** |
| Files containing either kind of call | **32** |
| Reader API/helper definitions in the original scanner set | **18** |
| Direct native storage attributes in the original scanner set | **71**, all in `dnd/core/events.py` |
| Child/presentation carried attributes excluding the private tuple | **35** |
| Additional carried `_effective_handler_presentations` attributes | **6** |
| Aliased EventQueue imports / bound reader-method references | **0 / 0** |
| Unclassified inventoried calls/storage/child accesses | **0** |

The 94 calls comprise `get_event_by_uuid` 44, `child_links` 13,
`iter_events_since` 10, `get_parent_event` 8, `get_event_history` 4,
`get_events_by_lineage` 4, `get_event_index` 3, `_collect_child_combat_logs` 3,
`get_children_events` 2, `handler_presentations` 2, and `is_first_at_phase` 1.
Scalar cursor calls remain separate. The new retirement APIs are deliberately
listed separately below rather than silently expanding the baseline scanner.

The delta from deliverable 1 is **84 + 12 added calls - 2 removed calls = 94**.
The two removed calls were the startup birth-history scans in
`create_session` and `create_authored_session`; sessions no longer retain a
duplicate startup Event tuple. Existing current-resolution readers retain their
earlier classification. Handler/store implementations now have `_active` helpers
under dispatch guards; the renamed scopes do not add historical dependencies.

| Added reader / current location | Reach and actual lifetime |
| --- | --- |
| [knowledge_system.py:83](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/ai/runtime/knowledge_system.py:83), `_initial_rows` | **P on disk, CR native tail.** A new assignment consumes its exact controlled tuple's archived prefix followed by the retained native tail in one existing `AIKnowledge.consume` call. Ordinary `_advance` remains incremental. |
| [events.py:1687](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:1687), `_run_handler_active` | **CR.** The current handler's newly emitted interval now uses absolute indexed iteration instead of slicing the old zero-based list. Its copied presentation evidence is finalized before retirement. |
| [events.py:2011](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/events.py:2011), `retirement_limit` | **CR retirement guard.** Scans only the retained candidate prefix to preserve complete lineages, late child edges and interleaved causal components. It does not read an archived prefix or create a retained history copy. |
| [capture.py:580](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:580), `_objective_body` | **CR to detached archive.** Freezes child links through the requested end cursor before native deletion. |
| [capture.py:617](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/capture.py:617), `iter_objective_events` | **CR to detached archive.** Streams every source version in the bounded requested native interval; the host must commit those encoded values before acknowledgement. |
| [retirement.py:46](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/retirement.py:46), `retire_recorded_history` | **CR pending capture.** The lineage lookup and source-index lookup at line 49 pin each checkpoint's unresolved root. The interval iteration at line 58 preserves origin/resolution/turn identifiers still read by the native tail. These are **three** call expressions. |
| [abjuration.py:3664](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/abjuration.py:3664), `HolyAuraEffect._apply.hit` | **CR weak de-duplication.** Resolves the canonical stored attack version, because a deferred handler argument may be a temporary copy. The weak value survives while the queue owns the current causal component and disappears with that component. |
| [evocation.py:4906](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/evocation.py:4906), `FireShieldEffect._apply.retaliate` | **CR weak de-duplication**, with the same canonical-version lifetime. No full prior-turn scan or permanent lineage-ID set. |
| [summoning/system.py:159](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/summoning/system.py:159), `create_summon`; [line 348](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/summoning/system.py:348), `_commit` | **CR admission/de-duplication.** The first lookup rejects an unavailable native parent; the second stores only a weak reference to the canonical committed cast. These are **two** calls. Current summon provenance remains passive UUID data on its live owner. |

### Retirement and detached-reader boundary

The original scanner excludes `retained_start`, `retirement_limit` and
`retire_before`. A separate AST pass found their three definitions and **four
calls**: `retire_before` calls `retirement_limit`; `retire_recorded_history`
calls all three. `retained_start` is a scalar boundary; `retirement_limit`
reads current native indexes; `retire_before` deletes the accepted prefix.
The new `_require_settled_retirement` guard refuses dispatch, batch, preflight,
pre-completion or open-group retirement. The application also limits retirement
by shared capture, pending roots, open AI consumers and the acknowledged source
cursor. All-index deletion preserves monotonically increasing absolute source
addresses. It never rehydrates native objects from disk.

The additional direct storage accesses are those guards, causal closure checks
and all-index deletion. Storage remains
inside `events.py`. Ordered type/phase/source/target indexes and the chronological
store are deques; UUID, source-index, lineage, late-child and handler-presentation
entries leave together. Cold-loader snapshots explicitly clone/tokenize/restore
the new deques, scalar cursor state and dispatch context; Dice weak indexes also
have explicit snapshot handling. They remain cold-loader validation state, not
a running-game history owner.

Native `iter_events_since` rejects intervals before the retained base; UUID and
lineage lookups cannot recover retired bodies and preserve their existing
optional/empty result. A proposed blanket unavailable-parent rejection was
withdrawn after the native Spare the Dying fixture demonstrated a legitimate
prepared life-state completion publishing sensory children before its own
parent UUID is stored. An opaque UUID plus the current indexes cannot distinguish
that prepared parent from a retired one. Specific current-transaction APIs such
as summoning admission and prepared-charge commit reject unavailable inputs;
there is no universal stale-parent-UUID rejection or permanent UUID tombstone
index. Passive archive decoding bypasses native admission. The chronological/type/phase/
source/target helpers describe retained history only. Full-game callers use the
archive. Capture convenience calls with a fresh zero checkpoint consequently
fail after startup retirement instead of silently producing incomplete history.

Five extra carried-field reads belong to the recorded capture path: cached bodies
and lineage traversal can read detached child lists, and
`capture_recorded_context` rebuilds batch-local relationships from recorded
values. These are not new queue reads. Handler-presentation tuples and condition,
roll, world and observer facts are detached before archival. Offline observer/
union replay consume the disk prefix without populating EventQueue.

### Live identifiers and remaining qualification

Projection pruning retains only source/public-number mappings still referenced
by current condition/item application facts, current summon/concentration/origin
lineages, current turn identities and pending causal inputs. A bounded
`condition_applications` map records each current membership's application
occurrence: the native owner stamps `applied_source_event_cursor` after its
application publication, so the initial frozen body can lack the stamp that a
later duration update exposes. Committed removal releases that map entry.
Terminal actor release removes the actor fold; learned names remain separately
available for log presentation. A scalar retired public cursor preserves
standalone-log ordering after occurrence maps are pruned.

The server's sent spatial-content IDs follow the existing client remembered-cell
rule, including concealed cells, explicit retired cells and volume-only current
sightings, and are released at complete group boundaries. Clients keep their
existing learned descriptor cache: older original-seat recordings can omit a
descriptor on reentry because their producer never pruned sent IDs. Optional
client-cache pruning was withdrawn to preserve those recordings; partial
`state_before_event` folds retain their existing semantics. Owned spatial
attribution additionally respects actual live owners and raw member observations.
Light removal revisions remain necessary while any current raw observer still
holds an older emitter row; a per-seat-only absence check is insufficient.
Runtime cleanup considers all game entities, including suspended observers, seat
members/composed views and open AI snapshots at a fully closed, caught-up boundary.
Current tombstone keys are candidates even when cold AI bootstrap reconstructed
them after the native revision entry had already been deleted. Archived evidence
is never rewritten by these current-owner cleanups.

The functional Stage C prerequisite has separate evidence for committed-prefix
failure handling, cold AI parity and disk-only original/individual/union
playback. This census does not replace that evidence. Final implementation review
also accepted the Stage D evidence for real archive acknowledgement, pending
parents and late children, long-lived conditions/items across operations,
reconnect/catch-up and client reducer parity with server pruning enabled.

The first Stage E soak met the byte target but exposed 400 abandoned modifier
registry entries between equivalent rounds 7 and 55 (235 to 635 total entries);
it was not accepted as a structural plateau. After exact
condition-owned modifier and turn-cost teardown fixes, the corrected 50 measured
rounds reported **0.004165 MiB/round**, with typed registry, queue, projection,
capture, game and light counters unchanged at equivalent modulo-six game states.
This is a fixed-world result, with native action/actor/source-count parity; full
packet and client-state parity have their separate Gallery and cold replay
evidence. The
implementation agents supplied the execution results; this census work ran
static inspection only. External content-pack callers remain outside the census
and must obey the retained native API boundary.

