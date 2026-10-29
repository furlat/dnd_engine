from pathlib import Path
import json,os,subprocess,sys
from statistics import median
root=Path.cwd(); out=root/'.runtime/xyz-migration/m5-gallery02';out.mkdir()
roots={'base':root/'.runtime/xyz-migration/base-690559b93a','new':root/'.runtime/xyz-migration/m5-candidate02'}
rows=[];summary={}
for case in ('wall_of_stone','fireball','cloudkill','delayed_blast_fireball','choices_caster','turn_undead','caster_steps','gust_of_wind_walk','summon_retirement'):
 for sample in range(3):
  for label,source in list(roots.items())[::1 if sample%2==0 else -1]:
   name=f'm5-candidate02-{case}-{label}-{sample}'
   with (out/(name+'.log')).open('w') as log:
    result=subprocess.run([sys.executable,str(root/'.runtime/xyz-migration/m4_gallery_cpu.py'),'--case',case,'--seats','faction','--ai-side','on','--mode','ordinary','--name',name],cwd=source,env=dict(os.environ,PYTHONPATH=str(source),PYTHONHASHSEED='0',DND_GAME_LOG_DIRECTORY=str(out/'logs'/name)),stdout=log,stderr=log)
   path=source/'.runtime/single-pass/gallery_crowd'/f'{name}.json'
   data=json.loads(path.read_text()) if path.exists() else {}
   rows.append(dict(case=case,sample=sample,tree=label,source=str(source),data=data))
   (out/'raw.json').write_text(json.dumps(rows,indent=2)+'\n')
   assert result.returncode==0 and data['status']=='passed',name
   print(name,'done',flush=True)
 selected={label:[r['data']['operations'] for r in rows if r['case']==case and r['tree']==label] for label in roots}
 failed=[]
 for index,op in enumerate(selected['base'][0]):
  if 'total_ms' not in op:continue
  for key in ('total_ms','wrapper_wall_ms','wrapper_process_cpu_ms','wrapper_main_cpu_ms'):
   values={label:[ops[index][key] for ops in batches] for label,batches in selected.items()}
   base,new=values['base'],values['new'];delta=median(new)-median(base);spread=max(base)-min(base)
   identity=f'{case}/{index}:{op["kind"]}/{key}'
   summary[identity]=dict(values=values,base_median=median(base),new_median=median(new),delta=delta,base_spread=spread,passed=delta<=spread)
   if delta>spread:failed.append(identity)
 (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
 print(case, 'passed' if not failed else {'failed':failed},flush=True)
 if failed:raise SystemExit(2)
print('passed',len(summary),flush=True)
