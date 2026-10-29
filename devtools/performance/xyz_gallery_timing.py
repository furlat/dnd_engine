"""Use the original Gallery operation span for paired wall/process/main CPU.

Run this file with cwd/PYTHONPATH pointing at the measured source tree. The
identity stream and wrapper span match the first M4/M5 CPU samples.
"""
import random
import json
import sys
import uuid
from pathlib import Path
from time import perf_counter_ns, process_time_ns, thread_time_ns

sys.path.insert(0, str(Path.cwd()))
generator = random.Random(20261028)
uuid.uuid4 = lambda: uuid.UUID(int=generator.getrandbits(128), version=4)

from devtools.performance import gallery_crowd as gallery

original = gallery.Measurement._run
original_report = gallery.Measurement.report


def measured(self, operation):
    wall, cpu, thread = perf_counter_ns(), process_time_ns(), thread_time_ns()
    try:
        return original(self, operation)
    finally:
        self.query_cpu = {'wrapper_wall_ms': (perf_counter_ns()-wall)/1e6,
            'wrapper_process_cpu_ms': (process_time_ns()-cpu)/1e6,
            'wrapper_main_cpu_ms': (thread_time_ns()-thread)/1e6}


def report(self):
    result = {**original_report(self), **self.query_cpu}
    if self.profiler is not None:
        self.profiler.create_stats()
        result['profile_functions'] = [
            {'file': file, 'line': line, 'function': name, 'calls': calls,
             'self_ms': own * 1000, 'inclusive_ms': total * 1000}
            for (file, line, name), (_, calls, own, total, _) in self.profiler.stats.items()
        ]
    return result


gallery.Measurement._run = measured
gallery.Measurement.report = report

if __name__ == '__main__':
    wall, cpu, main = perf_counter_ns(), process_time_ns(), thread_time_ns()
    gallery.entry()
    whole = {'wall_ms': (perf_counter_ns()-wall)/1e6,
             'process_cpu_ms': (process_time_ns()-cpu)/1e6,
             'main_thread_cpu_ms': (thread_time_ns()-main)/1e6}
    name = sys.argv[sys.argv.index('--name')+1]
    path = gallery.OUTPUT/(name+'.json')
    data = json.loads(path.read_text())
    data['whole'] = whole
    path.write_text(json.dumps(data, indent=2)+'\n')
