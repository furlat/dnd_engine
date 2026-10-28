"""Fixed-scene formula/table comparison; full point output is diagnostic only."""
from dataclasses import replace
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from mapeditor.flat_solvers import CORNER_OFFSETS, prepare_flat, flat_visibility, projected_floor_limits, corner_floor_limits
from mapeditor.solvers import prepare, reference, shared_xy


def main():
    root = Path('mapeditor/artifacts')
    document = json.loads((root/'annotated-fixture.json').read_text())
    geometry = prepare(document, .8)
    prep=[]
    for _ in range(11):
        start=perf_counter();flat=prepare_flat(geometry,.8);prep.append((perf_counter()-start)*1000)
    policies=('floor_gaps','height_formula','height_limits','height_corners')
    rows=[]
    for index,probe in enumerate(document['probes']):
        origin=np.array(probe['point'],dtype=float);origin[2]+=.8
        exact=shared_xy(geometry,origin,30)
        times={name:[] for name in policies};results={}
        for iteration in range(31):
            for policy in policies[iteration%len(policies):]+policies[:iteration%len(policies)]:
                start=perf_counter();visible=flat_visibility(flat,origin,30,.8,policy);elapsed=(perf_counter()-start)*1000
                if iteration:times[policy].append(elapsed)
                results[policy]=visible
        assert np.array_equal(results['height_formula'],results['height_limits'])
        # Independent floor-face oracle, rather than conflating it with 2D wall differences.
        source_level=int(np.searchsorted(flat.levels,probe['point'][2]))
        floor_only=replace(geometry,faces=[face for face in geometry.faces if face[0]==2])
        expected=reference(floor_only,origin,30)
        actual=projected_floor_limits(flat,np.ones(len(geometry.positions),dtype=bool),origin,30,source_level)
        assert np.array_equal(actual,expected),f'floor oracle differs for observer{index+1}'
        centre_range=np.linalg.norm(geometry.targets-origin,axis=1)<=30
        corner_expected=expected.copy()
        exact_corners=exact.copy()
        for offset in CORNER_OFFSETS:
            source=origin.copy();source[:2]+=offset
            corner_expected |= reference(floor_only,source,1000)
            exact_corners |= shared_xy(geometry,source,1000)
        corner_expected &= centre_range
        exact_corners &= centre_range
        corner_actual=corner_floor_limits(flat,np.ones(len(geometry.positions),dtype=bool),origin,30,source_level)
        assert np.array_equal(corner_actual,corner_expected),f'corner floor oracle differs for observer{index+1}'
        rows.append({'observer':index+1,'name':probe['name'],
                     'corner_reference_differences':{'extra':int(np.count_nonzero(results['height_corners'] & ~exact_corners)),
                                                     'missing':int(np.count_nonzero(exact_corners & ~results['height_corners']))},
                     'median_ms':{k:median(v) for k,v in times.items()},
                     'differences':{k:{'extra':int(np.count_nonzero(v & ~exact)),
                                       'missing':int(np.count_nonzero(exact & ~v))} for k,v in results.items()},
                     'targets':{k:[i+1 for i,p in enumerate(document['probes']) if v[geometry.positions.index(tuple(p['point']))]] for k,v in results.items()}})
    result={'tiles':len(geometry.positions),'observers':len(rows),'flat_prepare_ms':median(prep[1:]),
            'table_shape':flat.crossing_fractions.shape,'table_bytes':flat.crossing_fractions.nbytes,'corner_offset_table_bytes':flat.corner_crossings.nbytes,
            'median_ms':{k:median(r['median_ms'][k] for r in rows) for k in policies},
            'total_differences':{k:{kind:sum(r['differences'][k][kind] for r in rows) for kind in ('extra','missing')} for k in policies},
            'corner_reference_differences':{kind:sum(r['corner_reference_differences'][kind] for r in rows) for kind in ('extra','missing')},
            'checks':'formula/table agree on all25observers; centre and five-source floor gates match scalar face oracle on all25',
            'rows':rows}
    (root/'height-corner-results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
    for i in (0,6,21):print(json.dumps(rows[i]))


if __name__=='__main__':
    main()
