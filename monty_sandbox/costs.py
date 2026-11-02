"""What a session cost against what it played, from the operator journal. Read-only; never touches a game.

Cost is MCP round trips and the characters the agent sent and read (characters / 4 approximates tokens). A round
trip also makes the agent reread its conversation: reread_chars is the lower bound where each call rereads every
earlier Monty exchange of its session (the agent's own reasoning only adds to it), so it grows with the square of
the calls. Play is committed game commands and ended turns. The ratios compare sessions, maps and Monty versions.
"""
import argparse
from collections.abc import Iterable
import json
from pathlib import Path


# The host functions that submit a command, and the receipt kind each reports.
RECEIPTS = {'game_act': lambda result: (result.get('receipt') or {}).get('kind'),
            'game_do': lambda result: result.get('receipt'), 'game_end_turn': lambda result: result.get('receipt')}


def session_costs(events: Iterable[dict]) -> dict[str, dict]:
    sessions: dict[str, dict] = {}

    def tally(session_id: str) -> dict:
        return sessions.setdefault(session_id, {'mcp_calls': 0, 'executes': 0, 'refused': 0,
            'failed_executes': 0, 'host_calls': 0, 'sent_chars': 0, 'read_chars': 0, 'reread_chars': 0,
            'commands': 0, 'turns_ended': 0})

    for event in events:
        if event.get('session_id') is None:
            continue
        row = tally(event['session_id'])
        kind = event['kind']
        if kind == 'mcp_reply':
            row['mcp_calls'] += 1
            row['executes'] += event['name'] == 'execute'
            row['refused'] += event.get('refused', False)
            row['reread_chars'] += row['sent_chars'] + row['read_chars']
            row['sent_chars'] += event['sent_chars']
            row['read_chars'] += event['read_chars']
        elif kind == 'execution_done':
            row['failed_executes'] += event['answer']['state'] == 'failed'
        elif kind == 'host_call':
            row['host_calls'] += 1
            # game_act(game_ref, actor_uuid, state_revision, intent): the intent by keyword or as the fourth argument.
            intent = event['kwargs'].get('intent', event['args'][3] if len(event['args']) > 3 else None)
            row['turns_ended'] += (event['name'] == 'game_end_turn'
                                   or event['name'] == 'game_act' and (intent or {}).get('kind') == 'end_turn')
        elif kind == 'host_result' and event['name'] in RECEIPTS:
            row['commands'] += RECEIPTS[event['name']](event['result']) == 'committed'
    for row in sessions.values():
        for name, count in (('per_command', row['commands']), ('per_turn', row['turns_ended'])):
            row[name] = None if not count else {'executes': round(row['executes'] / count, 2),
                **{key: round(row[key] / count) for key in ('read_chars', 'sent_chars', 'reread_chars')}}
    return sessions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('journal', type=Path, help='An operator events.jsonl')
    args = parser.parse_args()
    with args.journal.open() as handle:
        print(json.dumps(session_costs(json.loads(line) for line in handle), indent=2))


if __name__ == '__main__':
    main()
