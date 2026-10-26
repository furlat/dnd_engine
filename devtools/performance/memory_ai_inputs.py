"""Report old AI versus shadow-seat facts at every actual native AI decision.

This is a diagnostic, not a timing lane or an equality gate. The old projector
and policy run unchanged. A copied seat may catch up through the existing
capture path to identify precisely which differences are uncaptured turn-start
effects; the copy is never installed in the running session.
"""

import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import random
import sys
from uuid import UUID

from dnd.ai.runtime.state_projection import SubjectiveAIStateProjector
from dnd.conditions import Dodging
from dnd.content_system.bootstrap import bootstrap_content_system
from dnd.content_system.runtime import SERVER_CONTENT_SYSTEM_RUNTIME
from dnd.core.base_conditions import Duration
from dnd.core.condition_types import ConditionCategory, DurationType
from dnd.core.events import EventPhase, EventQueue, EventType
from dnd.core.life_types import LifeState
from dnd.player.application import capture_application_operation, initialize_audiences
from dnd.player.content_composition import ui_content_manifest
from dnd.player.session import Operation, advance_controller, close_session, create_session, end_player_turn
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.cells import cell_in


MISSING = '<not disclosed>'


def old_inputs(world):
    """The world fields used by basic, in a plain comparison shape."""
    return {'active_actor': world.session.active_entity_uuid,
        'round': world.current_epoch.round_number,
        'actors': {identity: {'name': actor.name, 'normal_hp': actor.normal_hp,
            'maximum_hp': actor.max_hp, 'temporary_hp': actor.temporary_hp,
            'faction': actor.faction, 'controlled': actor.controlled, 'dead': actor.is_dead,
            'position': actor.position, 'contact': actor.knowledge_state.value,
            'condition_keys': sorted(actor.condition_semantic_keys or ()),
            'healing_blocked': actor.healing_blocked}
            for identity, actor in world.known_entities.items()}}


def seat_inputs(state):
    """Use the selected seat memory rule; no live engine values enter these facts."""
    contacts = state.senses.entities if state.senses is not None else {}
    audience = state.viewing_audience
    return {'active_actor': str(state.current_actor_uuid) if state.current_actor_uuid is not None else None,
        'round': state.round_number,
        'actors': {str(identity): {'name': actor.name, 'normal_hp': actor.normal_hp,
            'maximum_hp': actor.maximum_hp, 'temporary_hp': actor.temporary_hp,
            'faction': actor.faction, 'controlled': audience.controls(identity),
            'dead': actor.life_state is LifeState.DEAD, 'position': actor.last_visual_position,
            'contact': 'visible' if audience.controls(identity) or identity in contacts else 'remembered',
            'condition_keys': sorted(member.state.semantic_key for member in actor.conditions
                if member.state is not None), 'healing_blocked': MISSING}
            for identity, actor in state.actors.items() if actor.present}}


def compare_inputs(old, shadow, *, state, internal_keys, caught_up=None):
    """List factual differences; a known classification requires matching evidence."""
    differences = []

    def append(path, before, after, *, identity=None, field=None):
        if before == after:
            return
        old_actor = old['actors'].get(identity, {})
        shadow_actor = shadow['actors'].get(identity, {})
        caught_actor = caught_up['actors'].get(identity, {}) if caught_up is not None else {}
        caught = ((bool(caught_actor) if field == 'presence' else caught_actor.get(field, MISSING))
            if identity is not None else caught_up.get(path, MISSING)) \
            if caught_up is not None else MISSING
        classification = 'unexpected'
        if field == 'healing_blocked':
            classification = 'healing_blocked_removed'
        elif caught_up is not None and before == caught:
            classification = 'turn_start_not_captured'
        elif field == 'condition_keys' and set(before or ()) - set(after or ()) \
                and set(before or ()) - set(after or ()) <= internal_keys.get(identity, set()) \
                and not set(after or ()) - set(before or ()):
            classification = 'internal_conditions_filtered'
        elif identity is not None and shadow_actor == {} and UUID(identity) in state.actors \
                and not state.actors[UUID(identity)].present:
            classification = 'departed_actor_removed'
        elif old_actor.get('contact') == 'remembered' and field in {
                'normal_hp', 'maximum_hp', 'temporary_hp', 'dead', 'condition_keys'} \
                and (before is None or field == 'condition_keys' and not before):
            classification = 'seat_retains_last_seen_values'
        elif field == 'position' and state.senses is not None:
            contact = state.senses.entities.get(UUID(identity))
            if contact is not None and not contact.visual and before == contact.position:
                classification = 'seat_position_requires_sight'
            elif old_actor.get('contact') == 'remembered' and before is not None and after is None \
                    and cell_in(state.senses.visible, before) and contact is None:
                classification = 'seat_clears_seen_empty_position'
        differences.append({'path': path, 'entity_uuid': identity,
            'name': old_actor.get('name', shadow_actor.get('name')),
            'old': before, 'shadow': after, 'caught_up': caught,
            'classification': classification})

    for field in ('active_actor', 'round'):
        append(field, old[field], shadow[field])
    for identity in sorted(old['actors'].keys() | shadow['actors'].keys()):
        before, after = old['actors'].get(identity, {}), shadow['actors'].get(identity, {})
        if not before or not after:
            append(f'actors.{identity}.presence', bool(before), bool(after), identity=identity, field='presence')
            continue
        for field in before:
            append(f'actors.{identity}.{field}', before[field], after[field], identity=identity, field=field)
    return differences


def catch_up_turn_start(runtime, catalog, pending):
    """Read pending completed roots through a copy of the same capture/reducer."""
    if not any(event.event_type is EventType.TURN_START and event.phase is EventPhase.COMPLETION
               and not event.canceled for _, event in pending):
        return None
    roots = tuple(event for _, event in pending if event.parent_lineage is None
        and event.phase in (EventPhase.COMPLETION, EventPhase.CANCEL))
    copied = deepcopy(runtime, {id(runtime.content_catalog): runtime.content_catalog})
    cursor = EventQueue.event_cursor()
    operation = Operation(start_cursor=runtime.capture.cursor, end_cursor=cursor, roots=roots)
    capture_application_operation({'diagnostic': copied}, operation, catalog)
    if EventQueue.event_cursor() != cursor:
        raise RuntimeError('Diagnostic capture unexpectedly changed native history')
    return seat_inputs(copied.folded_state)


@contextmanager
def observe_decisions(session, runtimes, catalog, rows):
    """Temporarily observe the real decision seam, restoring it even on failure."""
    original = SubjectiveAIStateProjector.project_decision

    def observed(projector, actor, context, *, reason):
        decision = original(projector, actor, context, reason=reason)
        world = decision.world
        controller = session.encounter.get_controller_for(actor.uuid)
        knowledge = session.ai_knowledge.knowledge[controller.uuid]
        runtime = runtimes.get(world.session.session_id)
        row = {'decision': len(rows) + 1, 'actor_uuid': str(actor.uuid), 'actor_name': actor.name,
            'seat': world.session.session_id, 'reason': reason.value, 'round': context.round_number,
            'turn_execution_id': str(context.turn_execution_id), 'native_cursor': EventQueue.event_cursor()}
        if runtime is None or runtime.folded_state is None:
            summoned = knowledge.actors[actor.uuid].summon_origin is not None
            row['differences'] = [{'path': 'seat', 'old': world.session.session_id, 'shadow': MISSING,
                'classification': 'summon_seat_pending_stage2c' if summoned else 'unexpected'}]
        else:
            pending = tuple(EventQueue.iter_events_since(runtime.capture.cursor))
            row['captured_cursor'] = runtime.capture.cursor
            row['pending_events'] = [{'cursor': index, 'type': event.event_type.value,
                'phase': event.phase.value, 'name': event.name} for index, event in pending]
            internal = {str(identity): {fact.state.semantic_key for fact in body.conditions
                if fact.category is ConditionCategory.INTERNAL and fact.state is not None}
                for identity, body in knowledge.actors.items()}
            row['old_inputs'] = old_inputs(world)
            row['shadow_inputs'] = seat_inputs(runtime.folded_state)
            caught_up = catch_up_turn_start(runtime, catalog, pending)
            row['differences'] = compare_inputs(row['old_inputs'], row['shadow_inputs'],
                state=runtime.folded_state, internal_keys=internal, caught_up=caught_up)
        rows.append(row)
        return decision

    SubjectiveAIStateProjector.project_decision = observed
    try:
        yield
    finally:
        SubjectiveAIStateProjector.project_decision = original


def run(args):
    random_state = random.getstate()
    random.seed(args.seed)
    session = create_session()
    rows = []
    report = {'status': 'running', 'scenario': args.scenario, 'seed': args.seed,
        'source': str(Path(__file__).resolve()), 'python': sys.version,
        'scope': 'Actual decision input diagnostic; no policy changes and no timing qualification.'}
    try:
        if args.scenario == 'expiring_dodge':
            for audience in session.ai_seats.values():
                for identity in audience.controlled:
                    actor = session.game.entities[identity]
                    actor.add_condition(Dodging(source_entity_uuid=identity, target_entity_uuid=identity,
                        duration=Duration(duration=1, duration_type=DurationType.ROUNDS)))
        catalog = ui_content_manifest()
        runtimes, _ = initialize_audiences(session, catalog)
        with observe_decisions(session, runtimes, catalog, rows):
            for _ in range(args.boundaries):
                operation = advance_controller(session)
                capture_application_operation(runtimes, operation, catalog)
                if operation.boundary is not None and operation.boundary.status == 'waiting_for_human':
                    actor = session.encounter.get_current_entity()
                    operation = end_player_turn(session, actor.uuid)
                    capture_application_operation(runtimes, operation, catalog)
                elif operation.boundary is not None and operation.boundary.status == 'encounter_ended':
                    break
        report['status'] = 'reported'
    except BaseException as error:
        report.update(status='failed', error_type=type(error).__name__, error=str(error))
        raise
    finally:
        close_session(session)
        reset_engine_runtime()
        random.setstate(random_state)
        report['decisions'] = rows
        report['decision_count'] = len(rows)
        report['classifications'] = dict(Counter(diff['classification'] for row in rows for diff in row['differences']))
        report['unexpected'] = [dict(decision=row['decision'], actor_name=row['actor_name'], **diff)
            for row in rows for diff in row['differences'] if diff['classification'] == 'unexpected']
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps({key: value for key, value in report.items() if key != 'decisions'}))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario', choices=('skirmish', 'expiring_dodge'), default='expiring_dodge')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--boundaries', type=int, default=24)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    SERVER_CONTENT_SYSTEM_RUNTIME.install(bootstrap_content_system())
    run(args)


if __name__ == '__main__':
    main()
