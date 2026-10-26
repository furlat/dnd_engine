"""Finish a bounded diagnostic outside its measured operations.

The explicit flag is used only for a tree with objective logging. Baselines
without that implementation take the ordinary close path.
"""

from dnd.player.session import close_session
from server import worker


def close_timing_runtime(runtime, *, finish_log: bool) -> dict:
    if finish_log:
        worker.finish_runtime_log(runtime)
    close_session(runtime.session)
    if not finish_log:
        return {'enabled': False}
    writer = runtime.game_log
    return {'enabled': True, 'path': str(writer.path),
        'complete': writer.finished.is_set() and writer.end is not None
            and writer.first_lost_batch is None and writer.failure is None,
        'failure': writer.failure, 'first_lost_batch': writer.first_lost_batch}
