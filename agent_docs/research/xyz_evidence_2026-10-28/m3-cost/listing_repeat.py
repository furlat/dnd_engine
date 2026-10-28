import gc,json,sys
from pathlib import Path
from time import perf_counter_ns,thread_time_ns
sys.path.insert(0,str(Path.cwd()))
from devtools.performance import hidden_objects_timing as arena
from dnd.entity import Entity
original=Entity.get_available_actions
rows=[]
def listing(self,*args,**kwargs):
 for sample in range(21):
  gc.collect()
  wall,cpu=perf_counter_ns(),thread_time_ns()
  result=original(self,*args,**kwargs)
  rows.append({'index':sample,'wall_ms':(perf_counter_ns()-wall)/1e6,'main_cpu_ms':(thread_time_ns()-cpu)/1e6})
 return result
Entity.get_available_actions=listing
arena.SERVER_CONTENT_SYSTEM_RUNTIME.install(arena.bootstrap_content_system())
result=arena.sample(200,False,'six',0,log_native=True)
Path(sys.argv[1]).write_text(json.dumps({'scope':'Isolated plain-object listing first call and 20 repeats; gc before each call; same populated world','rows':rows,'perceived':result['perceived']},indent=2)+'\n')
