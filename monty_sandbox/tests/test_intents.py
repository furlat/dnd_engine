"""Actions by name resolve to the native selection a Choices response defines, or say why not."""
from monty_sandbox.intents import options, selection


def action(name: str, index: int, target_set: int, status: str = 'available', region: dict | None = None) -> dict:
    return {'display_name': name, 'discovery_index': index, 'target_set': target_set,
            'availability_status': status, 'position_region': region}


CHOICES = {
    'subjects': [{'uuid': '9c9af048-0000-0000-0000-000000000000', 'kind': 'creature', 'name': 'Skeleton Archer'},
                 {'uuid': '3c8d4e7c-0000-0000-0000-000000000000', 'kind': 'creature', 'name': 'Imp'},
                 {'uuid': 'e8d8cbc2-0000-0000-0000-000000000000', 'kind': 'object', 'name': 'Barrel cluster'}],
    'positions': [[18, 17, 0], [20, 8, 4]],
    # Native target indices are not list offsets.
    'target_sets': [[{'kind': 'subject', 'index': 7, 'subject': 1}, {'kind': 'subject', 'index': 3, 'subject': 0},
                     {'kind': 'subject', 'index': 4, 'subject': 2}],
                    [{'kind': 'position', 'index': 11, 'position': 0}],
                    [{'kind': 'self', 'index': 0}],
                    []],
    'entity_actions': [action('Fire Bolt', 5, 0), action('Shortsword', 6, 3, 'no_valid_targets')],
    'position_actions': [action('Move', 9, 1), action('Fireball (Level 3)', 12, 3, region={'range_feet': 150})],
    'self_actions': [action('Dodge', 14, 2)],
    'object_actions': [],
}


def test_options_name_each_available_action_with_its_targets():
    assert options(CHOICES) == {'actions': {'Fire Bolt': ['3c8d4e7c', '9c9af048'], 'Move': {'places': 1},
                                            'Fireball (Level 3)': {'places': 0}, 'Dodge': 'self'},
                                'objects': {'Fire Bolt': 1}}
    assert selection(CHOICES, 'Fire Bolt', target='e8d8')['target_indices'] == [4]


def test_selection_uses_native_indices_and_says_why_not():
    assert selection(CHOICES, 'Fire Bolt', target='9c9af') == {
        'action_index': 5, 'target_indices': [3], 'extra_target_positions': []}
    assert selection(CHOICES, 'Move', at=[18, 17, 0])['target_indices'] == [11]
    assert selection(CHOICES, 'Fireball (Level 3)', at=[16, 12, 0]) == {
        'action_index': 12, 'target_indices': [], 'extra_target_positions': [[16, 12, 0]]}
    assert selection(CHOICES, 'Dodge') == {'action_index': 14, 'target_indices': [0], 'extra_target_positions': []}
    assert 'not a target' in selection(CHOICES, 'Fire Bolt', target='deadbeef')
    assert 'not a place' in selection(CHOICES, 'Move', at=[1, 1, 0])
    assert 'no_valid_targets' in selection(CHOICES, 'Shortsword', target='9c9af')
    assert 'No action named' in selection(CHOICES, 'Wish')
    assert selection(CHOICES, 'Move', toward=[20, 9, 4])['target_indices'] == [11]
    assert selection(CHOICES, 'Fire Bolt', targets=['9c9a', '3c8d', '9c9a'])['target_indices'] == [3, 7, 3]
    assert 'not a target' in selection(CHOICES, 'Fire Bolt', targets=['9c9a', 'beef'])
