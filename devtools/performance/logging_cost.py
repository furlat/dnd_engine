"""One failing workload, including startup and writer drain, for cost iterations.

Invoke this file with PYTHONPATH and cwd set to the source being measured. Its
stable fixture calls also work against the frozen pre-iteration candidate.
Process CPU includes all threads; do not add it to main-thread CPU.
"""

import argparse
from functools import partial
import json
import os
from pathlib import Path
import time

from devtools.performance import gallery_crowd, hidden_knowledge_timing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=('traps', 'fireball'), required=True)
    parser.add_argument('--logging', choices=('on', 'off'), default='on')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.case == 'fireball' and args.logging == 'off':
        parser.error('Gallery uses the source tree\'s normal logging behavior')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    wall, process_cpu, main_cpu = time.perf_counter(), time.process_time(), time.thread_time()
    if args.case == 'traps':
        result = (hidden_knowledge_timing.run_sample(['traps'], [400], 'six', 0, log_native=True)
            if args.logging == 'on' else hidden_knowledge_timing.run_sample(['traps'], [400], 'six', 0))
    else:
        gallery_args = argparse.Namespace(case='fireball', mode='ordinary', ai_side='on',
            seats='faction', oracle=None, turns=24, memory_owners=False,
            output=args.output.with_suffix('.gallery.json'))
        # Gallery's CLI enters through the real worker bootstrap (including its
        # collection policy). Calling run directly leaves automatic GC enabled
        # and can charge a full-heap collection to an arbitrary startup function.
        gallery_crowd.worker.main = partial(gallery_crowd.run, gallery_args)
        gallery_crowd.worker.run_process()
        result = json.loads(gallery_args.output.read_text())
    elapsed = {'wall_ms': (time.perf_counter() - wall) * 1000,
        'process_cpu_ms': (time.process_time() - process_cpu) * 1000,
        'main_thread_cpu_ms': (time.thread_time() - main_cpu) * 1000}
    report = {'case': args.case, 'source': str(Path.cwd()),
        'revision': os.environ.get('DND_BUILD_REVISION'), 'logging': args.logging,
        'scope': 'Complete fixture: setup, play and writer drain; CPU excludes imports.',
        'elapsed': elapsed, 'result': result}
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'case': args.case, 'elapsed': elapsed}), flush=True)


if __name__ == '__main__':
    main()
