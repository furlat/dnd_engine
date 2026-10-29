import random,sys,uuid
from pathlib import Path
from time import perf_counter_ns,process_time_ns,thread_time_ns
sys.path.insert(0,str(Path.cwd()))
generator=random.Random(20261028)
uuid.uuid4=lambda:uuid.UUID(int=generator.getrandbits(128),version=4)
from devtools.performance import gallery_crowd as gallery
original=gallery.Measurement._run
original_report=gallery.Measurement.report
def measured(self,operation):
 wall,cpu,thread=perf_counter_ns(),process_time_ns(),thread_time_ns()
 try:return original(self,operation)
 finally:
  self.query_cpu={'wrapper_wall_ms':(perf_counter_ns()-wall)/1e6,
    'wrapper_process_cpu_ms':(process_time_ns()-cpu)/1e6,'wrapper_main_cpu_ms':(thread_time_ns()-thread)/1e6}
def report(self):return {**original_report(self),**self.query_cpu}
gallery.Measurement._run=measured
gallery.Measurement.report=report
gallery.entry()
