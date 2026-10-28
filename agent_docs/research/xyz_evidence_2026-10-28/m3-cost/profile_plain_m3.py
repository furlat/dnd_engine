import sys,cProfile,json
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from devtools.performance import hidden_objects_timing as arena
from dnd.entity import Entity
from dnd.actions import Move
profiles=[];active=False

def profiled(name,fn):
 def run(*args,**kwargs):
  global active
  if active:return fn(*args,**kwargs)
  p=cProfile.Profile();active=True;p.enable()
  try:return fn(*args,**kwargs)
  finally:
   p.disable();active=False;p.create_stats()
   profiles.append(dict(name=name,functions=[dict(file=f,line=l,function=n,calls=cc,total_calls=nc,self_ms=tt*1000,inclusive_ms=ct*1000) for (f,l,n),(cc,nc,tt,ct,_) in p.stats.items()]))
 return run
Entity.update_all_entities_senses=staticmethod(profiled('refresh',Entity.update_all_entities_senses))
Move.apply=profiled('move',Move.apply)
Entity.get_available_actions=profiled('choices',Entity.get_available_actions)
arena.SERVER_CONTENT_SYSTEM_RUNTIME.install(arena.bootstrap_content_system())
result=arena.sample(200,False,'six',0,log_native=True)
Path(sys.argv[1]).write_text(json.dumps(dict(result=result,profiles=profiles),indent=2)+'\n')
