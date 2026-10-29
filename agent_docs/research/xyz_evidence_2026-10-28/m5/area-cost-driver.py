from pathlib import Path
from statistics import median
from time import perf_counter_ns,process_time_ns
import json
from dnd.core.gridmap import get_map
from dnd.core.aoe import Sphere,objective_footprint
from dnd.runtime_reset import reset_engine_runtime
from dnd.maps.xyz_buildings import build_xyz_buildings
rows=[]
for fixture in ('hole','exercise'):
 for pair in range(5):
  for floor_only in ((True,False) if pair%2==0 else (False,True)):
   reset_engine_runtime();grid=get_map()
   if fixture=='hole':
    for z in (0,2,4):grid.create_rectangle(0,0,9,3,z=z)
    grid.remove_tile(2,1,2);grid.remove_tile(2,1,4)
    origin=(1,1,0)
   else:
    build_xyz_buildings(grid,exercise=True);origin=(-3,3,2)
   shape=Sphere(radius_feet=20,propagation='connected')
   for label in ('cold','repeat'):
    wall=perf_counter_ns();cpu=process_time_ns()
    answer=objective_footprint(shape,origin,origin,floor_only=floor_only)
    cpu=(process_time_ns()-cpu)/1e6;wall=(perf_counter_ns()-wall)/1e6
    rows.append(dict(fixture=fixture,pair=pair,own_floor=floor_only,phase=label,wall_ms=wall,cpu_ms=cpu,receivers=len(answer),levels=sorted({p[2] for p in answer})))
reset_engine_runtime()
p=Path('.runtime/xyz-migration/m5-area-cost01.json');p.write_text(json.dumps(rows,indent=2)+'\n')
for fixture in ('hole','exercise'):
 for phase in ('cold','repeat'):
  for own in (True,False):
   selected=[r for r in rows if r['fixture']==fixture and r['phase']==phase and r['own_floor']==own]
   print(fixture,phase,'own floor' if own else 'cross floor', 'wall',median(r['wall_ms'] for r in selected),'cpu',median(r['cpu_ms'] for r in selected),'receivers',selected[0]['receivers'])
