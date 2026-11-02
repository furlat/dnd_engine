"""The agent's situation: its seat's own records folded with the engine's player fold, rendered small.

Nothing here reads the game: the records are what the seat already received, and the fold is the one the native AI
seats use (`dnd.player.reduction`). Only what an agent prints reaches its context, so the view is compact rows with
one header instead of repeated keys.
"""
from collections.abc import Sequence
import json
import re

from dnd.core.condition_types import DurationType
from dnd.core.life_types import LifeState
from dnd.player.facts import PlayerActor, PlayerState
from dnd.player.reduction import reduce_initialization, reduce_operation
from server.protocol import InitializationResponse, PlayerOperation


CREATURE_COLUMNS = ('name', 'id', 'faction', 'hp', 'max_hp', 'at', 'feet', 'noticed_by', 'conditions')
MARKUP = re.compile(r'\{[^{}:]+:([^{}]*)\}')
# One line per step (own steps, observed steps); each move also logs its summary line, so these are dropped.
STEP = re.compile(r' steps to |^[^()]+ \(\d+, \d+, \d+\) → \(\d+, \d+, \d+\)$')
LOG_LIMIT = 30


def fold(state: PlayerState | None, records: Sequence[dict]) -> PlayerState | None:
    """Fold records in order onto `state` (None before the initialization record)."""
    for record in records:
        if 'initialization' in record:
            initial = InitializationResponse.model_validate_json(json.dumps(record))
            state = reduce_initialization(initial.initialization, content_additions=initial.content_additions)
        else:
            state = reduce_operation(state, PlayerOperation.model_validate_json(json.dumps(record)))
    return state


def record_log(record: dict) -> list[str]:
    """A record's log lines in the game's own order (each at its completion; see the lineage handoff R8)."""
    return ([node['combat_log']['compact'] for lineage in record.get('lineages', [])
             for node in lineage['events'] if node.get('combat_log')] +
            [row['entry']['compact'] for row in record.get('combat_log_appends', [])])


def standing_trait(condition) -> bool:
    """Permanent with no removal trigger: it never changes, so the per-turn rows leave it out."""
    state = condition.state
    return (state is not None and state.duration is not None
            and state.duration.duration_type is DurationType.PERMANENT and not state.removal_triggers)


def feet(origin, target) -> int | None:
    if origin is None or target is None:
        return None
    return 5 * max(abs(a - b) for a, b in zip(origin, target))


def short(actor: PlayerActor | None) -> str | None:
    return None if actor is None else f'{actor.name} {str(actor.uuid)[:8]}'


def collapse(lines: list[str]) -> list[str]:
    """Consecutive repeats ("moves outside current perception" four times) as one line with a count."""
    runs: list[list] = []
    for line in lines:
        if runs and runs[-1][0] == line:
            runs[-1][1] += 1
        else:
            runs.append([line, 1])
    return [line if count == 1 else f'{line} (x{count})' for line, count in runs]


def log_lines(records) -> list[str]:
    """Readable log lines: markup stripped, per-step lines dropped, repeats collapsed."""
    return collapse([line for record in records for line in map(lambda text: MARKUP.sub(r'\1', text),
        record_log(record)) if not STEP.search(line)])


def command_outcome(records: Sequence[dict], command_number: int) -> dict:
    """What one command did, from its own records: its log lines and any of its actions the game cancelled (a
    cancelled action has no log line, so without this a committed receipt reads as success)."""
    own = [record for record in records if record.get('command_number') == command_number]
    cancelled = [{'action': node['fact'].get('name') or node['fact']['kind'], 'phase': node['cancellation']['phase'],
                  'economy_spent': node['cancellation']['action_economy_spent'],
                  'reason': node['cancellation']['outcome_code']}
                 for record in own for lineage in record.get('lineages', []) for node in lineage['events']
                 if node.get('canceled') and node.get('cancellation') and node.get('fact')]
    return {'log': log_lines(own), 'cancelled': cancelled}


def noticed_by(state: PlayerState, observers, members: int) -> list[str]:
    """The seat's observers who perceive a creature now, by any sense (bit i: observers[i]); empty: its last known
    place. Noticing is not seeing: a heard creature can be targeted, yet a wall the seat does not know of can stop
    the action at declaration (game_act's outcome then lists it as cancelled)."""
    return [state.actors[observer].name if observer in state.actors else str(observer)[:8]
            for index, observer in enumerate(observers) if members >> index & 1]


def situation(state: PlayerState, records: Sequence[dict], after: int = -1) -> dict:
    """Round, who acts, the acting actor's resources, every creature the seat knows, and log lines after `after`."""
    controlled = set() if state.audience is None else set(state.audience.controlled)
    observers = () if state.audience is None else state.audience.observers
    acting = state.actors.get(state.current_actor_uuid)
    here = None if acting is None or acting.uuid not in controlled else acting.last_visual_position
    creatures, fallen = [], []
    for actor in state.actors.values():
        if actor.life_state is LifeState.DEAD or not actor.present:
            fallen.append(actor.name)
            continue
        at = actor.last_visual_position
        creatures.append([actor.name, str(actor.uuid)[:8], actor.faction, actor.normal_hp, actor.maximum_hp,
            None if at is None else list(at), feet(here, at),
            None if actor.uuid in controlled else noticed_by(state, observers, state.entity_members.get(actor.uuid, 0)),
            [condition.name for condition in actor.conditions if not standing_trait(condition)]
            + ([] if actor.life_state is LifeState.ALIVE else [actor.life_state.value])])
    creatures.sort(key=lambda row: (row[6] is None, row[6] or 0))
    sheet = None if state.hud_snapshot is None or acting is None else next(
        (row for row in state.hud_snapshot.sheets if row.actor_uuid == acting.uuid), None)
    lines = log_lines(record for record in records if record['cursor']['sequence'] > after)
    view = {'cursor': records[-1]['cursor']['sequence'] if records else -1, 'round': state.round_number,
        'acting': short(acting), 'yours': acting is not None and acting.uuid in controlled,
        'resources': None if sheet is None else {row.key: [row.current, row.maximum]
            for row in sheet.resources if row.maximum},
        'columns': CREATURE_COLUMNS, 'creatures': creatures, 'fallen': fallen,
        'log': lines[-LOG_LIMIT:], 'log_omitted': max(0, len(lines) - LOG_LIMIT)}
    if after < 0:
        view['traits'] = {short(actor): names for actor in state.actors.values()
            if (names := [condition.name for condition in actor.conditions if standing_trait(condition)])}
    return view
