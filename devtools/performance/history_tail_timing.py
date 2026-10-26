"""Retained-history tail reads with retirement disabled, without native gameplay or logging.

Run this same diagnostic against each source tree in fresh, interleaved processes.
Construction is excluded; every read consumes the same final 64 event versions.
This isolates the plan's tail-access gate from complete-game timing lanes.
"""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

from dnd.core.events import Event, EventPhase, EventQueue, EventType


def measure(size: int, reads: int) -> dict:
    EventQueue.reset()
    owner = uuid4()
    for _ in range(size):
        Event(source_entity_uuid=owner, event_type=EventType.BASE_ACTION, phase=EventPhase.COMPLETION)
    end = EventQueue.event_cursor()
    first = end - 64
    expected = tuple(EventQueue.iter_events_since(first))
    assert len(expected) == 64 and expected[0][0] == first and expected[-1][0] == end - 1
    # Warm only the iterator, keeping the whole source history throughout.
    for _ in range(100):
        tuple(EventQueue.iter_events_since(first))
    started = perf_counter_ns()
    for _ in range(reads):
        rows = tuple(EventQueue.iter_events_since(first))
    elapsed = perf_counter_ns() - started
    assert rows == expected and EventQueue.event_cursor() == end
    assert EventQueue.get_event_index(EventQueue.get_events_chronological()[0].uuid) == 0
    EventQueue.reset()
    return {'history_versions': end, 'tail_versions': 64, 'reads': reads,
        'mean_read_ms': elapsed / reads / 1_000_000}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reads', type=int, default=3000)
    args = parser.parse_args()
    result = {'retirement': 'off', 'scope': 'queue iterator only; no gameplay or logger',
        'samples': [measure(size, args.reads) for size in (128, 8192, 65536)]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
