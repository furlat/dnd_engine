"""Native evidence read from a real worker's disk log after history retirement."""

from dnd.player.game_log import LogBatch, read_game_log


def logged_events(runtime, since=0):
    # Tests may wait for disk to inspect evidence; gameplay never does this.
    runtime.game_log.batches.join()
    assert runtime.game_log.failure is None
    return tuple(version.event for record in read_game_log(runtime.game_log.path)
        if isinstance(record, LogBatch) for version in record.versions if version.index >= since)
