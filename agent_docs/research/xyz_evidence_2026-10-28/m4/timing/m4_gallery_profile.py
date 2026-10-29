import cProfile,json,random,sys,uuid
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
generator=random.Random(20261028)
uuid.uuid4=lambda:uuid.UUID(int=generator.getrandbits(128),version=4)
output=Path(sys.argv[1]);sys.argv=[sys.argv[0],*sys.argv[2:]]
from devtools.performance import gallery_crowd as gallery
original=gallery.Measurement._run
profiles=[]
def profiled(self,operation):
 profile=cProfile.Profile();profile.enable()
 try:return original(self,operation)
 finally:
  profile.disable();profile.create_stats()
  profiles.append([dict(file=f,line=l,function=n,calls=cc,total_calls=nc,self_ms=tt*1000,inclusive_ms=ct*1000)
   for (f,l,n),(cc,nc,tt,ct,_) in profile.stats.items()])
gallery.Measurement._run=profiled
try:gallery.entry()
finally:output.write_text(json.dumps(dict(source=str(Path.cwd()),operations=profiles),indent=2)+'\n')
