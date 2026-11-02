"""Loopback MCP service with persistent Monty sessions and existing player SDK calls."""
import argparse
import asyncio
from contextlib import asynccontextmanager, AsyncExitStack
from dataclasses import dataclass, field
from functools import wraps
import json
from pathlib import Path
import time
from typing import Any
from uuid import uuid4

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic_monty import AsyncMonty, AsyncMontySession, MontyCrashedError, MontyError, MontyRuntimeError

from monty_sandbox import player as game
from monty_sandbox import workspace
from monty_sandbox.observe import Observer, ignore, journal, summary
from monty_sandbox.toolkit import Toolkit, selected_sources, validate_bundle, validate_source


GUIDE = """Persistent Python workspace (a Monty subset): no files, network or third-party imports. Variables and
functions persist. Only printed output and the final expression reach you: return small selections.
Helpers that await must be `async def`. Generator expressions evaluate as lists: [x for x in xs if c][0], not next().
Join with open_session(seat=...) or join_game(session_id, seat) and keep the game_ref; every game function takes it.

Playing (await each):
  game_view(g, after=-1) -> round, acting ('name id'), yours, resources, creatures (rows under 'columns': name, id,
    faction, hp, max_hp, at [x, y, z], feet from the acting actor, noticed_by, conditions), fallen, log, cursor.
    z is in 5-ft steps. noticed_by: who perceives it now, by any sense; empty = its last known place.
    Pass the last cursor as `after` to get only new log lines; traits come only with after=-1.
  game_options(g) -> actions: the acting actor's available actions with creature target ids, 'self' or {places};
    objects: how many object targets each has.
  game_do(g, action, target=id | targets=[id, ...] | at=[x, y, z] | toward=id or [x, y, z]) -> done, receipt,
    log, cancelled, or a reason. targets: one id per dart or ray, in order, repeats allowed. toward = the action's
    reachable place nearest a creature's last known place, or a place.
  game_end_turn(g) -> receipt, log.  game_wait(g, timeout_seconds=20) -> at your next input, the end, or timeout.
Each creature you control takes its own turn ('acting'); allies appear in options too, so check factions.
A committed receipt can carry a cancelled action: it did nothing (see cancelled). Noticing is not seeing: a heard
creature can be targeted, yet a wall you do not know of can stop the action.

Raw protocol, when the helpers are not enough:
  game_list(), game_read(g) (status, cursor, audience, counts, recent commands), game_events(g, after=-1, limit=16),
  game_choices(g, force_attack=False), game_preview(g, actor_uuid, state_revision, discovery_generation, selection),
  game_act(g, actor_uuid, state_revision, intent) -> receipt, observation, outcome; game_receipt(g) resolves a saved
  unresolved command.
- Act for status.boundary.input_actor_uuid when it is in audience.controlled (it may be a new summon). Never infer
  control from a name, faction or creation; revocation can leave a creature alive.
- Choices: entity_/position_/self_/object_actions; each action's target set is choices['target_sets'][action
  ['target_set']]; a binding (kind subject, position or self) references choices['subjects'] / ['positions'].
  Optional fields (distance, hazards, exposures) may be omitted. Keep shared values read-only.
- Selection = {action_index: discovery_index, target_indices: [binding index, ...], extra_target_positions: []}:
  native indexes, never list offsets. Targets are ordered and may repeat. A primary's secondary_set overrides its
  pool (absent inherits, explicit empty has none). A position action with a position_region takes a coordinate in
  extra_target_positions. Intents: {kind: 'execute_selection', discovery_generation, selection}, {kind: 'end_turn'}.
- Preview (can_confirm, next_target_set, affected and next positions) indexes its own subjects and positions, never
  Choices'. Deferred AoE areas are computed by Preview. A valid direct command needs no Preview.
- Rediscover after any state change. world_updates: apply each tile change in event order; omitted fields stay,
  null clears. Data is only this seat's view.

Executes and sessions: each execute needs a unique request_id; after a transport failure retry the SAME id and code
or use wait_execution (an accepted snippet never reruns). A failed snippet may already have acted: check receipts.
execute(..., save_as='name') saves successful source; export_tools(session_id, names) exports it, and
open_session(toolkit=bundle) loads it into a NEW empty workspace (no globals, records or connections; imports run
without game callbacks; source can hold data literals, so inspect a bundle and pick its dependencies). Sessions outlive MCP reconnections, not service restarts. Closing a session or archiving a
finished game (archive_game; reads stay, actions are refused) does not free the server seat. To resume a seat in a
fresh session pass its last status.attachment_epoch: open_session(seat=..., expected_attachment_epoch=...); a stale
epoch fails. Resume catches up records and the command counter; never replay commands. A new match has a new epoch.
"""


@dataclass
class Execution:
    code: str
    save_as: str | None = None
    task: asyncio.Task | None = None
    started: float = field(default_factory=time.monotonic)
    stdout: str = ''
    stdout_truncated: bool = False
    host_calls: int = 0
    answer: dict | None = None


@dataclass
class Sandbox:
    monty: AsyncMontySession
    stack: AsyncExitStack
    label: str
    games: dict[str, workspace.GameEntry] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)
    runs: dict[str, Execution] = field(default_factory=dict)
    lifecycle: asyncio.Lock = field(default_factory=asyncio.Lock)
    broken: bool = False
    closed: bool = False


def require_idle(sandbox: Sandbox) -> None:
    if sandbox.closed or sandbox.broken:
        raise ValueError('Session is closed or unusable')
    if any(not run.task.done() for run in sandbox.runs.values()):
        raise ValueError('Session busy; wait for its existing execution')


async def execute_code(sandbox: Sandbox, run: Execution, observe: Observer = ignore) -> None:
    def printed(stream: str, text: str):
        remaining = 4000 - len(run.stdout)
        run.stdout += text[:remaining]
        run.stdout_truncated |= len(text) > remaining
        if remaining > 0:
            observe({'kind': 'stdout', 'text': text[:remaining]})

    def counted(name, fn):
        async def call(*args, **kwargs):
            run.host_calls += 1
            if run.host_calls > 128:
                raise ValueError('Host call budget reached for this execution')
            game_ref = kwargs.get('game_ref', args[0] if args else None)
            entry = sandbox.games.get(game_ref)
            context = {} if entry is None else {'game_ref': game_ref, 'seat': entry.seat}
            observe({**context, 'kind': 'host_call', 'name': name, 'args': args, 'kwargs': kwargs})
            try:
                result = await fn(*args, **kwargs)
            except Exception as error:
                observe({**context, 'kind': 'host_error', 'name': name, 'error': str(error)[:2000]})
                raise
            observe({**context, 'kind': 'host_result', 'name': name, 'result': summary(name, result)})
            return result
        return call

    callbacks = {name: counted(name, fn) for name, fn in workspace.callbacks(sandbox.games).items()}
    try:
        async with asyncio.timeout(45):
            value = await sandbox.monty.feed_run(run.code, external_lookup=callbacks, print_callback=printed)
        try:
            encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError):
            run.answer = {'state': 'failed', 'error':
                'Final value is not JSON-compatible. Store it in the REPL and return a JSON-compatible selection.'}
            return
        run.answer = ({'state': 'completed', 'result': value, 'result_truncated': False}
            if len(encoded) <= 12000 else {'state': 'completed', 'result_preview': encoded[:12000],
                'result_truncated': True, 'hint': 'Value remains in REPL if assigned; return a smaller selection'})
        if run.save_as is not None:
            sandbox.sources[run.save_as] = run.code
            run.answer['saved_as'] = run.save_as
    except MontyRuntimeError as error:
        try:
            raise error.exception()
        except (MemoryError, TimeoutError):
            sandbox.broken = True  # Monty says discard after terminal resource failures.
        except Exception:
            pass
        run.answer = {'state': 'failed', 'error': str(error)[:4000]}
    except MontyCrashedError as error:
        sandbox.broken = True
        run.answer = {'state': 'failed', 'error': str(error)[:4000]}
    except MontyError as error:
        run.answer = {'state': 'failed', 'error': str(error)[:4000]}
    except Exception as error:
        sandbox.broken = True
        run.answer = {'state': 'failed', 'error': f'{type(error).__name__}: {str(error)[:4000]}'}
    finally:
        if run.answer is not None:
            run.answer.update(session_usable=not sandbox.broken, elapsed_seconds=round(time.monotonic()-run.started, 3))
            run.answer['recent_receipts'] = {ref: [row['receipt'] for row in entry.live.commands[-4:]]
                for ref, entry in sandbox.games.items() if entry.live is not None}
            observe({'kind': 'execution_done', 'answer': run.answer, 'host_calls': run.host_calls})


async def execution_result(run: Execution, request_id: str, wait_ms: int) -> dict:
    if not 0 <= wait_ms <= 10000:
        raise ValueError('wait_ms must be between 0 and 10000; poll longer runs with wait_execution')
    if wait_ms:
        await asyncio.wait({run.task}, timeout=wait_ms / 1000)
    return {'request_id': request_id, **(run.answer or {'state': 'pending'}),
        'stdout': run.stdout, 'stdout_truncated': run.stdout_truncated, 'host_calls': run.host_calls}


def create_mcp(seats: dict[str, dict[str, str]], observe: Observer = ignore) -> MCPServer:
    sessions: dict[str, Sandbox] = {}
    opening = asyncio.Lock()
    pool: AsyncMonty | None = None

    async def close(sandbox: Sandbox):
        for run in sandbox.runs.values():
            if not run.task.done():
                run.task.cancel()
        await asyncio.gather(*(run.task for run in sandbox.runs.values()), return_exceptions=True)
        for entry in sandbox.games.values():
            if entry.live is not None:
                await game.close_player(entry.live)
        await sandbox.stack.aclose()

    @asynccontextmanager
    async def lifespan(server):
        nonlocal pool
        async with AsyncMonty(max_processes=4, request_timeout=10) as active_pool:
            pool = active_pool
            try:
                yield {}
            finally:
                for sandbox in sessions.values():
                    await close(sandbox)

    mcp = MCPServer('D&D Monty Sandbox', instructions=GUIDE, lifespan=lifespan)

    def boundary(tool):
        """What crosses to the agent. Monty refuses with ValueError, and MCP passes only a ToolError's text to the
        model (any other exception reads as a bare "Error executing tool"). The journal records the characters
        the agent sent and read on every call: the cost side of a session (monty_sandbox.costs)."""
        @wraps(tool)
        async def answer(**arguments):
            sent = len(json.dumps(arguments, ensure_ascii=False, default=str))
            reply = {'kind': 'mcp_reply', 'name': tool.__name__, 'session_id': arguments.get('session_id'),
                'sent_chars': sent}
            try:
                result = await tool(**arguments)
            except ValueError as error:
                observe({**reply, 'refused': True, 'read_chars': len(str(error))})
                raise ToolError(str(error)) from error
            observe({**reply, 'session_id': reply['session_id'] or result.get('session_id'),
                'read_chars': len(json.dumps(result, ensure_ascii=False, default=str))})
            return result
        return answer

    def session(session_id: str) -> Sandbox:
        if session_id not in sessions:
            raise ValueError('Unknown session_id; open_session returns one')
        return sessions[session_id]

    async def attach_game(sandbox: Sandbox, session_id: str, seat: str,
                          expected_attachment_epoch: str | None = None) -> dict:
        if seat not in seats or len(sandbox.games) >= 8:
            raise ValueError('Unknown seat or eight-game workspace capacity reached')
        game_ref = str(uuid4())
        def emit(event):
            observe({'agent': sandbox.label, 'seat': seat, 'session_id': session_id, 'game_ref': game_ref, **event})
        player = None
        try:
            player = await game.open_player(seats[seat]['url'], seats[seat]['credential'], emit,
                expected_attachment_epoch=expected_attachment_epoch)
            observation = await game.read_game(player)
            identity = {key: observation['status'][key] for key in ('game_id', 'game_epoch', 'audience_id')}
            entry = workspace.GameEntry(game_ref, seat, identity, player.packets, player)
            sandbox.games[game_ref] = entry
            observation.update(workspace.describe(entry))
            emit({'kind': 'game_joined', 'observation': observation})
            return {'game_ref': game_ref, 'observation': observation}
        except BaseException:
            if player is not None:
                await game.close_player(player)
            raise

    @mcp.tool()
    @boundary
    async def open_session(seat: str | None = None, toolkit: Toolkit | None = None,
                           expected_attachment_epoch: str | None = None) -> dict[str, Any]:
        """Create an empty agent REPL, optionally load explicit source tools, then optionally join a seat."""
        if seat is None and expected_attachment_epoch is not None:
            raise ValueError('Resuming an attachment requires an explicit seat')
        sources = validate_bundle(toolkit)
        session_id = str(uuid4())
        label = seat or 'agent-' + session_id[:8]

        def emit(event):
            observe({'agent': label, 'seat': seat, 'session_id': session_id, **event})

        emit({'kind': 'mcp_call', 'name': 'open_session'})
        async with opening:
            if len(sessions) >= 4:
                raise ValueError('Four-session trial capacity reached; close a session first')
            if seat is not None and seat not in seats:
                raise ValueError('Unknown configured seat')
            stack = AsyncExitStack()
            sandbox = None
            try:
                monty = await stack.enter_async_context(pool.checkout(limits={
                    'max_memory': 128 * 1024 * 1024, 'max_feed_duration_secs': 5,
                    'max_turn_duration_secs': 2, 'max_recursion_depth': 100,
                    'max_suspensions': 10000, 'max_total_sleep_secs': 5}))
                sandbox = Sandbox(monty, stack, label)
                async with asyncio.timeout(45):
                    for source in sources:
                        await monty.feed_run(source['code'], external_lookup={}, print_callback=lambda stream, text: None)
                        sandbox.sources[source['name']] = source['code']
                joined = {'game_ref': None, 'observation': None} if seat is None else await attach_game(
                    sandbox, session_id, seat, expected_attachment_epoch)
                observation = joined['observation']
                sessions[session_id] = sandbox
                emit({'kind': 'session_open', 'observation': observation})
                return {'session_id': session_id, 'seat': seat, 'guide': GUIDE,
                    'available_seats': list(seats), 'loaded_tools': list(sandbox.sources),
                    'games': [workspace.describe(entry) for entry in sandbox.games.values()], **joined}
            except BaseException:
                if sandbox is not None:
                    await close(sandbox)
                else:
                    await stack.aclose()
                raise

    @mcp.tool()
    @boundary
    async def join_game(session_id: str, seat: str) -> dict[str, Any]:
        """Attach another configured game/seat to the same agent REPL. Returns an explicit game_ref."""
        sandbox = session(session_id)
        async with sandbox.lifecycle:
            require_idle(sandbox)
            async with opening:
                observe({'kind': 'mcp_call', 'name': 'join_game', 'agent': sandbox.label,
                    'seat': seat, 'session_id': session_id})
                return await attach_game(sandbox, session_id, seat)

    @mcp.tool()
    @boundary
    async def archive_game(session_id: str, game_ref: str) -> dict[str, Any]:
        """Close a finished game's connection; retain its frozen observation and records for analysis."""
        sandbox = session(session_id)
        async with sandbox.lifecycle:
            require_idle(sandbox)
            entry = workspace.lookup(sandbox.games, game_ref)
            result = await workspace.archive(entry)
            observe({'kind': 'game_archived', 'agent': sandbox.label, 'seat': entry.seat,
                'session_id': session_id, 'game_ref': game_ref, 'observation': result})
            return result

    @mcp.tool()
    @boundary
    async def export_tools(session_id: str, names: list[str]) -> dict[str, Any]:
        """Export named, explicitly saved source blocks in the requested order. No heap or history."""
        sandbox = session(session_id)
        if sandbox.closed or sandbox.lifecycle.locked() or any(not run.task.done() for run in sandbox.runs.values()):
            raise ValueError('Session busy or closed; wait before exporting saved sources')
        result = selected_sources(sandbox.sources, names)
        observe({'kind': 'mcp_call', 'name': 'export_tools', 'agent': sandbox.label,
            'session_id': session_id, 'sources': names})
        return result

    @mcp.tool()
    @boundary
    async def execute(session_id: str, request_id: str, code: str, wait_ms: int = 1000,
                      save_as: str | None = None) -> dict[str, Any]:
        """Run Python in a persistent sandbox. Retry identical request_id/code safely; poll pending runs with wait_execution."""
        sandbox = session(session_id)
        def emit(event):
            observe({'agent': sandbox.label, 'session_id': session_id, 'request_id': request_id, **event})

        emit({'kind': 'mcp_call', 'name': 'execute', 'retry': request_id in sandbox.runs, 'code': code[:32768]})
        if request_id in sandbox.runs:
            run = sandbox.runs[request_id]
            if run.code != code or run.save_as != save_as:
                raise ValueError('request_id already used with different code or save_as')
            return await execution_result(run, request_id, wait_ms)
        if not 1 <= len(request_id) <= 128:
            raise ValueError('request_id must be 1 to 128 characters')
        if len(code) > 32768:
            raise ValueError('code must be at most 32768 characters')
        if not 0 <= wait_ms <= 10000:
            raise ValueError('wait_ms must be between 0 and 10000; poll longer runs with wait_execution')
        require_idle(sandbox)
        if sandbox.lifecycle.locked():
            raise ValueError('Session is changing its game attachments')
        if save_as is not None:
            validate_source(save_as, code)
            if save_as not in sandbox.sources and len(sandbox.sources) >= 16:
                raise ValueError('Sixteen saved-source capacity reached')
        if len(sandbox.runs) >= 128:
            raise ValueError('Trial session execution budget reached')
        run = Execution(code, save_as=save_as)
        sandbox.runs[request_id] = run
        run.task = asyncio.create_task(execute_code(sandbox, run, emit), name=f'monty:{session_id}:{request_id}')
        return await execution_result(run, request_id, wait_ms)

    @mcp.tool()
    @boundary
    async def wait_execution(session_id: str, request_id: str, wait_ms: int = 1000) -> dict[str, Any]:
        """Read a submitted execution without rerunning it. Results survive MCP reconnects."""
        sandbox = session(session_id)
        observe({'kind': 'mcp_call', 'name': 'wait_execution', 'agent': sandbox.label,
            'session_id': session_id, 'request_id': request_id})
        if request_id not in sandbox.runs:
            raise ValueError('Unknown request_id in this session')
        return await execution_result(sandbox.runs[request_id], request_id, wait_ms)

    @mcp.tool()
    @boundary
    async def close_session(session_id: str) -> dict[str, Any]:
        """Close only this sandbox and its player connection. Already committed actions remain committed."""
        sandbox = session(session_id)
        async with sandbox.lifecycle:
            sandbox.closed = True
            sessions.pop(session_id)
            observe({'kind': 'mcp_call', 'name': 'close_session', 'agent': sandbox.label, 'session_id': session_id})
            await close(sandbox)
            observe({'kind': 'session_closed', 'agent': sandbox.label, 'session_id': session_id})
        return {'closed': session_id}

    return mcp


def main():
    parser = argparse.ArgumentParser(description='Loopback-only MCP/Monty player trial')
    parser.add_argument('--seats', type=Path, required=True, help='Private JSON mapping aliases to url and credential')
    parser.add_argument('--port', type=int, default=18892)
    parser.add_argument('--events', type=Path, help='New operator-only JSONL trace file')
    args = parser.parse_args()
    create_mcp(json.loads(args.seats.read_text()), ignore if args.events is None else journal(args.events)).run(transport='streamable-http',
        host='127.0.0.1', port=args.port, stateless_http=True, json_response=True)


if __name__ == '__main__':
    main()
