from pathlib import Path
import json, os, subprocess, sys
from statistics import median
root=Path.cwd(); out=root/'.runtime/xyz-migration/native-m5-candidate02';out.mkdir()
roots={'base':root/'.runtime/xyz-migration/base-690559b93a','new':root/'.runtime/xyz-migration/m5-candidate02'}
assert roots['new'].name == 'm5-candidate02'
print({key:str(value) for key,value in roots.items()},flush=True)
rows=[]
for case in ('traps','objects_plain','objects_hidden'):
 for sample in range(3):
  for tree,source in roots.items():
   name=f'{case}-{tree}-{sample}';path=out/f'{name}.json'
   env=dict(os.environ,PYTHONPATH=str(source),PYTHONHASHSEED='0',DND_GAME_LOG_DIRECTORY=str(out/'logs'/name))
   if case=='traps':cmd=[sys.executable,'-m','devtools.performance.logging_cost','--case','traps','--output',str(path)]
   else:
    program='from devtools.performance.hidden_objects_timing import sample, bootstrap_content_system, SERVER_CONTENT_SYSTEM_RUNTIME; import json,sys; from pathlib import Path; SERVER_CONTENT_SYSTEM_RUNTIME.install(bootstrap_content_system()); Path(sys.argv[1]).write_text(json.dumps(sample(200, '+str(case=='objects_hidden')+", 'six', 0, log_native=True)))"
    cmd=[sys.executable,'-c',program,str(path)]
   result=subprocess.run(cmd,cwd=source,env=env,capture_output=True,text=True)
   (out/f'{name}.log').write_text(result.stdout+result.stderr)
   if result.returncode:raise RuntimeError(name+': '+result.stderr[-2000:])
   data=json.loads(path.read_text());
   if case=='traps': assert Path(data['source']).resolve()==source.resolve(), (data['source'],source)
   rows.append(dict(case=case,tree=tree,source=str(source),sample=sample,data=data))
   (out/'raw.json').write_text(json.dumps(rows,indent=2)+'\n');print(name,'done',flush=True)
comparisons={}
for case in ('traps','objects_plain','objects_hidden'):
 selected={label:[r['data']['result']['traps/six/400'] if case=='traps' else r['data'] for r in rows if r['case']==case and r['tree']==label] for label in roots}
 for key in selected['base'][0]:
  if key=='logging':continue
  values={label:[r[key] for r in data] for label,data in selected.items()}
  if key in ('remembered','perceived'):
   comparisons[case+'/'+key]={'values':values,'passed':len(set(values['base']+values['new']))==1};continue
  base,new=values['base'],values['new'];delta=median(new)-median(base);spread=max(base)-min(base)
  comparisons[case+'/'+key]={'values':values,'base_median':median(base),'new_median':median(new),'delta':delta,'base_spread':spread,'passed':delta<=spread}
for key in ('wall_ms','process_cpu_ms','main_thread_cpu_ms'):
 values={label:[r['data']['elapsed'][key] for r in rows if r['case']=='traps' and r['tree']==label] for label in roots}
 base,new=values['base'],values['new'];delta=median(new)-median(base);spread=max(base)-min(base)
 comparisons['traps/whole/'+key]={'values':values,'base_median':median(base),'new_median':median(new),'delta':delta,'base_spread':spread,'passed':delta<=spread}
(out/'summary.json').write_text(json.dumps(comparisons,indent=2)+'\n')
print(json.dumps(comparisons,indent=2))
