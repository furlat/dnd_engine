"""Independent installed-SDK opponent; no engine or server imports."""
import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

from dnd_player import (ApiError, Follower, action_options, attach, binding_position,
    choices, connect, follow, selection_for, all_actions, binding_subject, binding_value, binding_path,
    preview, receipt, status, submit_command, wait_for_cursor)


GOALS = ((17, 0, 0), (17, -1, 2), (18, 1, 2))


EXERCISE_STEPS = {
    'Survey Imp': (
        ('action.move', (8,2,2), 'flying'),
        ('action.environment.directional_door.close', None, None),
        ('action.environment.directional_door.open', None, None),
        ('action.move', (3,3,2), 'flying'),
    ),
    'Gap Jumper': (('action.jump',(5,2,2),None), ('action.jump',(6,2,2),None),
                   ('action.jump',(8,2,2),None)),
    # Move never drops off a ledge (C8): the fighter jumps the 10 ft down to the lower floor.
    'Ledge Fighter': (('action.shove', 'Skeleton Warrior', None),
                      ('action.move',(3,4,4),None), ('action.move',(-2,2,4),None),
                      ('action.jump',(-2,3,2),None)),
    'Survey Archer': (('action.item.torch.extinguish',None,None),
                       ('action.item.torch.ignite',None,None)),
    'Tower Surveyor': (('action.item.torch.extinguish',None,None),
                       ('action.item.torch.ignite',None,None)),
}


def exercise_choice(discovered, name, stage, turns, enemies):
    steps = EXERCISE_STEPS[name]
    if stage < len(steps):
        behavior, goal, mode = steps[stage]
        for row in all_actions(discovered):
            if not row['can_afford'] or row['behavior_id'] != behavior:
                continue
            facets = {facet['key']:facet['value'] for facet in row['variant_facets']}
            if mode is not None and facets.get('movement') != mode:
                continue
            for target in action_options(discovered,row):
                if (goal is None or isinstance(goal,tuple) and tuple(binding_position(discovered,target) or ()) == goal
                        or isinstance(goal,str) and (binding_subject(discovered,target) or {}).get('name') == goal):
                    return (row,target), stage+1
        if name == 'Ledge Fighter' and behavior == 'action.move' and isinstance(goal,tuple):
            # Walk as far as today's disclosed route allows; finish the waypoint
            # on the next turn instead of asking for an unaffordable whole route.
            candidates = [(row,target) for row in all_actions(discovered)
                if row['can_afford'] and row['behavior_id']=='action.move'
                for target in action_options(discovered,row)
                if (point := binding_position(discovered,target)) is not None and point[2]==goal[2]]
            if candidates:
                return min(candidates,key=lambda pair:(
                    abs(binding_position(discovered,pair[1])[0]-goal[0])+abs(binding_position(discovered,pair[1])[1]-goal[1]),
                    binding_value(pair[1],'path_cost') or 0)), stage
        return None, stage
    if turns < 4:
        return None, stage
    # After the walkthrough, finish the encounter using offered attacks only.
    attack = choose(discovered, len(GOALS))[0]
    if attack is not None:
        return attack, stage
    # Move never drops off a ledge (C8): a creature above its enemies jumps down to them.
    movements = [(row,target) for row in all_actions(discovered)
        if row['can_afford'] and row['behavior_id'] in ('action.move', 'action.jump')
        for target in action_options(discovered,row) if binding_path(discovered,target)]
    if enemies and movements:
        distance = lambda point: min(max(abs(point[0]-goal[0]),abs(point[1]-goal[1]),abs(point[2]-goal[2]))
                                     for goal in enemies)
        # Last located enemy positions are public seat memory. The chosen route
        # must still be supplied by Choices, including any native stair legs.
        advancing = [(row,target) for row,target in movements
            if distance(binding_position(discovered,target)) < distance(binding_path(discovered,target)[0])]
        if advancing:
            return min(advancing,key=lambda pair:(distance(binding_position(discovered,pair[1])),
                                                  binding_value(pair[1],'path_cost') or 0)), stage
    return None, stage


def choose(discovered, stage):
    rows = [row for row in all_actions(discovered) if row['can_afford']]
    if os.environ['PLAYER_SEAT'] == 'Survey' and stage < len(GOALS):
        goal = GOALS[stage]
        for row in rows:
            if row['behavior_id'] not in ('action.move', 'action.traverse_connector'):
                continue
            target = next((target for target in action_options(discovered,row)
                           if tuple(binding_position(discovered,target) or ()) == goal), None)
            if target is not None:
                return (row, target), stage + 1
        # Budget may be insufficient for the entire next leg this turn. Leave
        # the route intact and retry after the ordinary turn reset.
        return None, stage
    attacks = [(row,target) for row in rows if row['performs_attack']
               for target in action_options(discovered,row)
               if (subject := binding_subject(discovered,target)) is not None
               and subject['kind'] == 'creature' and subject.get('name','').startswith('Skeleton')]
    return (min(attacks,key=lambda pair: binding_value(pair[1],'distance') or 0)
            if attacks else None), stage


async def play():
    connection = await connect(os.environ['PLAYER_URL'], os.environ['PLAYER_TOKEN'])
    output = Path(os.environ['PLAYER_OUTPUT']); output.mkdir(parents=True, exist_ok=True)
    while connection.bootstrap['status']['published_cursor'] is None:
        await connection.http.aclose()
        await asyncio.sleep(.05)
        connection = await connect(os.environ['PLAYER_URL'], os.environ['PLAYER_TOKEN'])
    await attach(connection, {'acquisition_id': str(uuid4()), 'expected_attachment_epoch': connection.bootstrap['status']['attachment_epoch']})
    count, byte_count = 0, 0
    names = {}
    located = {}
    health = {}
    async def consume(packet, raw):
        nonlocal count, byte_count
        path = output / f"{packet['cursor']['sequence']:06}.json"
        if path.exists():
            assert path.read_bytes() == raw, 'Reattachment changed a recorded frame'
            return
        groups = (packet['initialization'],) if packet['kind']=='initialization' else packet['lineages']
        for group in groups:
            for body in group.get('bodies', ()):
                if body.get('birth') is not None:
                    names[body['actor_uuid']] = body['birth']['name']
                if 'normal_hp' in body.get('body',{}):
                    health[body['actor_uuid']] = body['body']['normal_hp']
            rows = group.get('sensory_rows',{})
            for node in group.get('events',group.get('nodes',())):
                fact = node.get('fact') or {}
                if fact.get('kind')=='sensory':
                    for index in fact.get('entity_contacts_changed',()):
                        identity = rows['uuids'][rows['contact_uuid_index'][index]]
                        located[identity] = rows['contact_positions'][index]
        byte_count += len(raw)
        if byte_count > 128 * 1024 * 1024:
            raise RuntimeError('Acceptance recording quota exceeded')
        (output / f"{packet['cursor']['sequence']:06}.json").write_bytes(raw)
        count += 1
    follower = Follower(connection, consume)
    task = asyncio.create_task(follow(follower))
    commands = 0
    stages = {}
    turns = {}
    trace = []
    reconnected = False
    encounter_ended = False
    session_closed = False
    try:
        async with asyncio.timeout(120):
            while not task.done():
                current = await status(connection)
                head = current['published_cursor']
                if head is not None:
                    await wait_for_cursor(follower, head)
                if current['boundary']['lifecycle'] == 'outside_encounter':
                    encounter_ended = True
                    (output / 'encounter-ended.json').write_text(json.dumps({'cursor': follower.consumed}))
                    break
                actor = current['boundary']['input_actor_uuid']
                if actor is None or current['boundary']['lifecycle'] not in ('waiting_for_human', 'waiting_for_codex'):
                    await asyncio.sleep(.02)
                    continue
                current = await status(connection)
                revision = current['boundary']['state_revision']
                if current['boundary']['input_actor_uuid'] != actor or revision is None:
                    continue
                query = {'actor_uuid': actor, 'state_revision': revision, 'force_attack': False, 'correlation_id': str(uuid4())}
                discovered = await choices(connection, query)
                actions = discovered['choices']
                stage = stages.get(actor,0)
                selected, next_stage = (exercise_choice(actions,names[actor],stage,turns.get(actor,0),
                        [position for identity,position in located.items()
                         if position is not None and names.get(identity,'').startswith('Skeleton') and health.get(identity,1)>0])
                    if os.environ.get('PLAYER_SCENE')=='xyz_exercise' else choose(actions,stage))
                intent = {'kind': 'end_turn'}
                evidence = {'actor': actor, 'name':names.get(actor), 'action': 'end_turn', 'stage': stage}
                if selected is not None:
                    row, target = selected
                    selection = selection_for(row, [target])
                    result = await preview(connection, {'actor_uuid': actor, 'state_revision': revision,
                        'discovery_generation': actions['discovery_generation'], 'correlation_id': str(uuid4()), 'selection': selection})
                    if not result['preview']['can_confirm']:
                        raise AssertionError('Single weapon target did not complete selection')
                    evidence.update(action=row['behavior_id'], destination=binding_position(actions,target),
                                    route=result['preview'].get('selected_route'))
                    intent = {'kind': 'execute_selection', 'discovery_generation': actions['discovery_generation'], 'selection': selection}
                command = {'command_number': current['next_command_number'], 'actor_uuid': actor, 'state_revision': revision, 'intent': intent}
                pending = await submit_command(connection, command)
                # Same payload retry must never execute twice.
                await submit_command(connection, command)
                while pending['receipt']['kind'] == 'pending':
                    await asyncio.sleep(.01)
                    pending = await receipt(connection, command['command_number'])
                if pending['receipt']['kind'] != 'committed':
                    raise AssertionError(pending)
                await wait_for_cursor(follower, pending['receipt']['cursor'])
                stages[actor] = next_stage
                if selected is None:
                    turns[actor] = turns.get(actor,0) + 1
                trace.append(evidence)
                (output / 'trace.json').write_text(json.dumps(trace, indent=2))
                commands += 1
                if commands == 2 and not follower.completed:
                    # A fresh consuming SDK replays the seat after reattachment.
                    # Already saved frames must be byte-identical.
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    await connection.http.aclose()
                    connection = await connect(os.environ['PLAYER_URL'], os.environ['PLAYER_TOKEN'])
                    await attach(connection, {'acquisition_id':str(uuid4()),
                        'expected_attachment_epoch':connection.bootstrap['status']['attachment_epoch']})
                    follower = Follower(connection, consume)
                    task = asyncio.create_task(follow(follower))
                    reconnected = True
                if commands > 80:
                    raise AssertionError('Encounter did not terminate')
            if encounter_ended:
                # The operator closes the completed session after both independent
                # clients have consumed its final combat publication. Winning seats
                # report closed, not the defeated faction's terminal lifecycle.
                try:
                    await task
                except ApiError as error:
                    if error.value['code'] != 'game_closed':
                        raise
                final = await status(connection)
                assert final['boundary']['lifecycle'] == 'closed', final
                assert final['final_cursor'] == follower.consumed
                await connection.http.aclose()
                connection = await connect(os.environ['PLAYER_URL'], os.environ['PLAYER_TOKEN'])
                await attach(connection, {'acquisition_id': str(uuid4()),
                    'expected_attachment_epoch': connection.bootstrap['status']['attachment_epoch']})
                # Replay the retained prefix with a fresh follower after native
                # retirement. consume() checks every recorded byte independently.
                follower = Follower(connection, consume)
                task = asyncio.create_task(follow(follower))
                try:
                    await task
                except ApiError as error:
                    if error.value['code'] != 'game_closed':
                        raise
                assert follower.consumed == final['final_cursor']
                session_closed = True
            else:
                await task
        if os.environ.get('PLAYER_SCENE')=='xyz_exercise':
            assert all(stage==len(EXERCISE_STEPS[names[actor]]) for actor,stage in stages.items()), {names[a]:s for a,s in stages.items()}
        (output / 'result.json').write_text(json.dumps({'language': 'python', 'commands': commands,
            'records': count, 'bytes': byte_count, 'final_cursor': follower.consumed, 'terminal': follower.completed,
            'session_closed': session_closed, 'stages':{names[actor]:stage for actor,stage in stages.items()},
            'reconnected':reconnected, 'encounter_ended':encounter_ended}))
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await connection.http.aclose()


if __name__ == '__main__':
    asyncio.run(play())
