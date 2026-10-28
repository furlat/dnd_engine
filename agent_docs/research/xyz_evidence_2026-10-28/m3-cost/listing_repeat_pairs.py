import json,os,subprocess,sys
from pathlib import Path
from statistics import median
root=Path.cwd();out=root/'.runtime/xyz-migration/m3-listing-isolated04';out.mkdir()
for sample in range(3):
 for label,source in (('base','base-690559b93a'),('new','m3-table03'))[::1 if sample%2==0 else -1]:
  target=root/'.runtime/xyz-migration'/source
  env=dict(os.environ,PYTHONPATH=str(target),PYTHONHASHSEED='0',DND_GAME_LOG_DIRECTORY=str(out/'logs'/f'{label}-{sample}'))
  with (out/f'{label}-{sample}.log').open('w') as log:
   subprocess.run([sys.executable,str(root/'.runtime/xyz-migration/listing_repeat.py'),str(out/f'{label}-{sample}.json')],cwd=target,env=env,stdout=log,stderr=log,check=True)
  print(label,sample,'done',flush=True)
summary={}
for label in ('base','new'):
 reports=[json.loads((out/f'{label}-{sample}.json').read_text()) for sample in range(3)]
 summary[label]={'first':[d['rows'][0] for d in reports],'repeat_medians':[{key:median(row[key] for row in d['rows'][1:]) for key in ('wall_ms','main_cpu_ms')} for d in reports]}
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
