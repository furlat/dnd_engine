import cProfile,gc,json,sys
from pathlib import Path
from time import perf_counter_ns,thread_time_ns
sys.path.insert(0,str(Path.cwd()))
from devtools.performance import hidden_knowledge_timing as arena
from dnd.entity import Entity
original=Entity.get_available_actions
rows=[];profiles=[]
def listing(self,*args,**kwargs):
 for sample in range(12):
  gc.collect()
  profile=cProfile.Profile() if sample==11 else None
  wall,cpu=perf_counter_ns(),thread_time_ns()
  if profile is not None:profile.enable()
  result=original(self,*args,**kwargs)
  if profile is not None:
   profile.disable();profile.create_stats()
   profiles.extend(dict(file=f,line=l,function=n,calls=cc,total_calls=nc,self_ms=tt*1000,inclusive_ms=ct*1000)
    for (f,l,n),(cc,nc,tt,ct,_) in profile.stats.items())
  else:rows.append(dict(index=sample,wall_ms=(perf_counter_ns()-wall)/1e6,main_cpu_ms=(thread_time_ns()-cpu)/1e6))
 return result
Entity.get_available_actions=listing
result=arena.run_sample(['traps'],[400],'six',0,log_native=True)
Path(sys.argv[1]).write_text(json.dumps(dict(rows=rows,profile=profiles,result=result),indent=2)+'\n')
