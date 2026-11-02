"""Actions by name, from the seat's own Choices: what an agent can do now, and the selection for one of them.

Pure functions over a Choices response. `game_do` resolves a name and a target the agent read from `game_view`
(a creature id prefix, or a place) into native indices, so an agent never handles target-set offsets itself.
"""

GROUPS = ('entity_actions', 'position_actions', 'self_actions', 'object_actions')


def rows(choices: dict) -> list[dict]:
    return [action for group in GROUPS for action in choices.get(group, [])]


def options(choices: dict) -> dict:
    """Each available action: its target creature ids (8 characters), 'self', or how many places. Object targets
    (walls, crates, torches) are only counted, under 'objects'; game_do still takes an object's id."""
    available, objects = {}, {}
    for action in rows(choices):
        if action['availability_status'] != 'available':
            continue
        bindings = choices['target_sets'][action['target_set']]
        subjects = [choices['subjects'][binding['subject']] for binding in bindings if binding['kind'] == 'subject']
        creatures = [subject['uuid'][:8] for subject in subjects if subject['kind'] == 'creature']
        places = sum(binding['kind'] == 'position' for binding in bindings)
        name = action['display_name']
        if len(creatures) < len(subjects):
            objects[name] = len(subjects) - len(creatures)
        available[name] = (creatures if subjects else 'self' if any(binding['kind'] == 'self' for binding in bindings)
            else {'places': places})
    return {'actions': available, 'objects': objects}


def nearest_place(choices: dict, bindings: list[dict], goal: list[int]) -> list[int] | None:
    """Of an action's places, the one closest to `goal` (5-ft steps on each axis), then the cheapest."""
    places = [binding for binding in bindings if binding['kind'] == 'position']
    if not places:
        return None
    best = min(places, key=lambda binding: (max(abs(a - b) for a, b in zip(choices['positions'][binding['position']], goal)),
                                            binding.get('path_cost', 0)))
    return choices['positions'][best['position']]


def selection(choices: dict, action: str, target: str | None = None, at: list[int] | None = None,
              toward: list[int] | None = None, targets: list[str] | None = None) -> dict | str:
    """The native selection for an action name and a target id prefix, several (`targets`, in order, repeats allowed:
    each dart or ray), a place [x, y, z], or the reachable place nearest to `toward`; or why there is none."""
    named = [row for row in rows(choices) if row['display_name'] == action]
    if not named:
        return f'No action named {action!r} now; see game_options'
    row = named[0]
    if row['availability_status'] != 'available':
        return f'{action} is {row["availability_status"]}'
    bindings = choices['target_sets'][row['target_set']]
    if toward is not None:
        at = nearest_place(choices, bindings, toward)
        if at is None:
            return f'{action} has no place to go'
    if target is not None or targets is not None:
        indices = []
        for wanted in [target] if target is not None else targets:
            found = [binding['index'] for binding in bindings if binding['kind'] == 'subject'
                     and choices['subjects'][binding['subject']]['uuid'].startswith(wanted)]
            if not found:
                return f'{wanted} is not a target of {action} now'
            indices.append(found[0])
        extra = []
    elif at is not None:
        found = [binding['index'] for binding in bindings if binding['kind'] == 'position'
                 and choices['positions'][binding['position']] == list(at)]
        indices, extra = (found[:1], []) if found else ([], [list(at)])
        if not found and not row.get('position_region'):
            return f'{list(at)} is not a place {action} can reach now'
    else:
        indices = [binding['index'] for binding in bindings if binding['kind'] == 'self'][:1]
        extra = []
    return {'action_index': row['discovery_index'], 'target_indices': indices, 'extra_target_positions': extra}
