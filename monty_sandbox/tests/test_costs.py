"""A session's play is counted from every host function that submits a command."""
from monty_sandbox.costs import session_costs


def call(name: str, args=(), kwargs=None) -> dict:
    return {'session_id': 's', 'kind': 'host_call', 'name': name, 'args': list(args), 'kwargs': kwargs or {}}


def result(name: str, value: dict) -> dict:
    return {'session_id': 's', 'kind': 'host_result', 'name': name, 'result': value}


def test_commands_and_turns_count_across_act_do_and_end_turn():
    journal = [
        call('game_act', ['g', 'actor', 'revision', {'kind': 'execute_selection'}]),
        result('game_act', {'receipt': {'kind': 'committed'}}),
        call('game_act', ['g', 'actor', 'revision'], {'intent': {'kind': 'end_turn'}}),
        result('game_act', {'receipt': {'kind': 'committed'}}),
        call('game_do', ['g', 'Fire Bolt'], {'target': '9c9af048'}),
        result('game_do', {'done': False, 'receipt': 'rejected'}),
        call('game_do', ['g', 'Move'], {'toward': '9c9af048'}),
        result('game_do', {'done': True, 'receipt': 'committed'}),
        call('game_end_turn', ['g']),
        result('game_end_turn', {'receipt': 'committed'}),
        {'session_id': 's', 'kind': 'mcp_reply', 'name': 'execute', 'sent_chars': 100, 'read_chars': 400},
        {'session_id': 's', 'kind': 'mcp_reply', 'name': 'execute', 'sent_chars': 100, 'read_chars': 400},
    ]
    row = session_costs(journal)['s']
    assert (row['commands'], row['turns_ended'], row['executes'], row['host_calls']) == (4, 2, 2, 5)
    assert row['reread_chars'] == 500 and row['per_turn'] == {
        'executes': 1.0, 'read_chars': 400, 'sent_chars': 100, 'reread_chars': 250}
