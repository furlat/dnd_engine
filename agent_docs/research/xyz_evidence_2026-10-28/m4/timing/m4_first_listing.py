import cProfile,gc,json,sys
from pathlib import Path
from time import perf_counter_ns,thread_time_ns
sys.path.insert(0,str(Path.cwd()))
from devtools.performance import hidden_knowledge_timing as arena
from dnd.entity import Entity
original=Entity.get_available_actions
rows=[];profiles=[]
def listing(self,*args,**kwargs):
 if profiles: return original(self,*args,**kwargs)
 profile=cProfile.Profile()
 profile.enable()
 result=original(self,*args,**kwargs)
 profile.disable();profile.create_stats()
 profiles.extend(dict(file=f,line=l,function=n,calls=cc,total_calls=nc,self_ms=tt*1000,inclusive_ms=ct*1000)
  for (f,l,n),(cc,nc,tt,ct,_) in profile.stats.items())
 return result
Entity.get_available_actions=listing
result=arena.run_sample(['traps'],[400],'six',0,log_native=True)
Path(sys.argv[1]).write_text(json.dumps(dict(rows=rows,profile=profiles,result=result),indent=2)+'\n')
