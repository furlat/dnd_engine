"""Explicit game contexts in an agent workspace; archives have no connection."""
from collections.abc import Sequence
from dataclasses import dataclass
import json

from dnd.player.facts import PlayerState

from monty_sandbox import intents, player, view


@dataclass
class GameEntry:
    game_ref: str
    seat: str
    identity: dict
    records: Sequence[dict]
    live: player.Player | None
    archived: dict | None = None
    # The records folded so far (`view.fold`), caught up only when the agent asks for its view.
    state: PlayerState | None = None
    folded: int = 0


def describe(entry: GameEntry) -> dict:
    return {'game_ref': entry.game_ref, 'seat': entry.seat, 'identity': entry.identity,
        'mode': 'live' if entry.live is not None else 'archived', 'record_count': len(entry.records)}


def lookup(games: dict[str, GameEntry], game_ref: str) -> GameEntry:
    if game_ref not in games:
        raise ValueError('Unknown game_ref in this agent session')
    return games[game_ref]


def require_live(games: dict[str, GameEntry], game_ref: str) -> player.Player:
    entry = lookup(games, game_ref)
    if entry.live is None:
        raise ValueError('Archived game is read-only; no live authority remains')
    return entry.live


async def read(entry: GameEntry) -> dict:
    observation = entry.archived if entry.live is None else await player.read_game(entry.live)
    return {**observation, **describe(entry)}


async def archive(entry: GameEntry) -> dict:
    if entry.live is not None:
        if entry.live.unresolved is not None:
            raise ValueError('Resolve the pending command before archiving')
        observation = await player.read_game(entry.live)
        if observation['status']['boundary']['lifecycle'] not in ('terminal', 'failed', 'closed'):
            raise ValueError('Only a finished game can be archived')
        await player.close_player(entry.live)
        entry.records = tuple(entry.records)
        entry.archived = json.loads(json.dumps(observation))
        entry.live = None
    return await read(entry)


def callbacks(games: dict[str, GameEntry]) -> dict:
    async def list_games():
        return {'games': [describe(entry) for entry in games.values()]}

    async def read_game(game_ref: str):
        return await read(lookup(games, game_ref))

    async def events(game_ref: str, after: int = -1, limit: int = 16):
        entry = lookup(games, game_ref)
        return {**player.events(entry.records, after, limit), 'game_ref': game_ref}

    async def choices(game_ref: str, force_attack: bool = False):
        return await player.discover(require_live(games, game_ref), force_attack)

    async def preview(game_ref: str, actor_uuid: str, state_revision: str,
                      discovery_generation: int, selection: dict):
        return await player.preview_action(require_live(games, game_ref), actor_uuid,
            state_revision, discovery_generation, selection)

    async def act(game_ref: str, actor_uuid: str, state_revision: str, intent: dict):
        result = await player.act(require_live(games, game_ref), actor_uuid, state_revision, intent)
        entry = lookup(games, game_ref)
        result['observation'].update(describe(entry))
        result['outcome'] = view.command_outcome(entry.records, result['receipt']['command_number'])
        return result

    async def options(game_ref: str):
        response = await player.discover(require_live(games, game_ref))
        return {'game_ref': game_ref, 'actor': response['choices']['entity_uuid'][:8],
            **intents.options(response['choices'])}

    async def do(game_ref: str, action: str, target: str | None = None, at: list[int] | None = None,
                 toward: str | list[int] | None = None, targets: list[str] | None = None):
        if isinstance(toward, str):
            await situation(game_ref)
            state = lookup(games, game_ref).state
            known = [actor.last_visual_position for actor in state.actors.values()
                     if str(actor.uuid).startswith(toward) and actor.last_visual_position is not None]
            if not known:
                return {'done': False, 'reason': f'No known place for {toward}'}
            toward = list(known[0])
        response = await player.discover(require_live(games, game_ref))
        choices = response['choices']
        chosen = intents.selection(choices, action, target, at, toward, targets)
        if isinstance(chosen, str):
            return {'done': False, 'reason': chosen}
        result = await act(game_ref, choices['entity_uuid'], response['state_revision'], {
            'kind': 'execute_selection', 'discovery_generation': choices['discovery_generation'], 'selection': chosen})
        return {'done': result['receipt']['kind'] == 'committed' and not result['outcome']['cancelled'],
            'receipt': result['receipt']['kind'], **result['outcome']}

    async def end_turn(game_ref: str):
        live = require_live(games, game_ref)
        boundary = (await player.read_game(live))['status']['boundary']
        result = await act(game_ref, boundary['input_actor_uuid'], boundary['state_revision'], {'kind': 'end_turn'})
        return {'receipt': result['receipt']['kind'], **result['outcome']}

    async def receipt(game_ref: str):
        result = await player.resolve_receipt(require_live(games, game_ref))
        result['observation'].update(describe(lookup(games, game_ref)))
        return result

    async def situation(game_ref: str, after: int = -1):
        entry = lookup(games, game_ref)
        if entry.live is not None:
            await player.read_game(entry.live)
        records = entry.records
        entry.state, entry.folded = view.fold(entry.state, records[entry.folded:]), len(records)
        return {**view.situation(entry.state, records, after), 'game_ref': game_ref}

    async def wait(game_ref: str, timeout_seconds: float = 20):
        result = await player.wait_game(require_live(games, game_ref), timeout_seconds)
        return {**result, **describe(lookup(games, game_ref))}

    return {'game_list': list_games, 'game_read': read_game, 'game_events': events,
        'game_choices': choices, 'game_preview': preview, 'game_act': act,
        'game_receipt': receipt, 'game_wait': wait, 'game_view': situation, 'game_options': options,
        'game_do': do, 'game_end_turn': end_turn}
