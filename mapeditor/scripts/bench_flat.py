"""Measure named 2D approximation policies on the saved playground scene."""
import json
from pathlib import Path
from statistics import median
from time import perf_counter
import numpy as np
from mapeditor.solvers import prepare, shared_xy
from mapeditor.flat_solvers import prepare_flat, flat_visibility

path = Path('mapeditor/artifacts/annotated-fixture.json')
document = json.loads(path.read_text())
start = perf_counter();g = prepare(document, .8);base_prepare = (perf_counter()-start)*1000
start = perf_counter();flat = prepare_flat(g, .8);extra_prepare = (perf_counter()-start)*1000
policies = ('flat_layers','floor_gaps','ledge_near')
rows=[]
for index, probe in enumerate(document['probes']):
    origin=np.array(probe['point'],dtype=float);origin[2]+=.8
    exact=shared_xy(g, origin, 30)
    results={};times={}
    for policy in policies:
        samples=[]
        for repeat in range(21):
            start=perf_counter();visible=flat_visibility(flat,origin,30,.8,policy);elapsed=(perf_counter()-start)*1000
            if repeat:samples.append(elapsed)
        results[policy]=visible
        times[policy]=median(samples)
    rows.append({'observer':index+1,'name':probe['name'],'median_ms':times,
                 'counts':{name:int(mask.sum()) for name,mask in results.items()},
                 'difference_from_point':{name:{'extra':int(np.count_nonzero(mask & ~exact)),'missing':int(np.count_nonzero(exact & ~mask))} for name,mask in results.items()},
                 'targets':{name:[i+1 for i,p in enumerate(document['probes']) if mask[g.positions.index(tuple(p['point']))]] for name,mask in results.items()},
                 'own_column_other_floors':{name:[g.positions[i] for i in np.flatnonzero(mask) if g.positions[i][:2]==tuple(probe['point'][:2]) and g.positions[i][2]!=probe['point'][2]] for name,mask in results.items()}})
report={'tiles':len(g.positions),'base_prepare_ms':base_prepare,'flat_prepare_ms':extra_prepare,
        'median_ms':{name:median(row['median_ms'][name] for row in rows) for name in policies},'rows':rows}
(path.parent/'flat-iterations.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2))
for i in (0,6,21): print(json.dumps(rows[i]))
