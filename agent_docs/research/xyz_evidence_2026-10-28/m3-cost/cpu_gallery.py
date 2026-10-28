import sys
from pathlib import Path
from time import perf_counter_ns, thread_time_ns, process_time_ns
sys.path.insert(0, str(Path.cwd()))
from devtools.performance import gallery_crowd as gallery
original_run, original_report = gallery.Measurement.run, gallery.Measurement.report

def run(self, operation):
    wall, cpu, process = perf_counter_ns(), thread_time_ns(), process_time_ns()
    try:
        return original_run(self, operation)
    finally:
        self.request_cpu = {'wall_ms': (perf_counter_ns()-wall)/1e6,
                            'main_cpu_ms': (thread_time_ns()-cpu)/1e6,
                            'process_cpu_ms': (process_time_ns()-process)/1e6}

def report(self):
    return dict(original_report(self), request_cpu=self.request_cpu)

gallery.Measurement.run = run
gallery.Measurement.report = report
gallery.entry()
