"""Six ordinary walls versus six H8 cliffs: full warm observer recomputes."""

import json
from statistics import median
from time import perf_counter_ns
from uuid import uuid4
from dnd.blocks.sensory import spatial_senses_system
from dnd.content.items.environment_item_builders import build_cliff_face, build_directional_wall
from dnd.core.gridmap import get_map
from dnd.entity import EntityConfig
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.world import CardinalDirection
from tests.engine.support import create_test_entity

def bench(cliffs):
    reset_engine_runtime()
    grid=get_map()
    grid.create_rectangle(0,0,24,16,z=0)
    for y in range(2,14,2):
        if cliffs:
            grid.set_tile(12,y,8)
            item=build_cliff_face(height_steps=8)
            item.place_on_grid((12,y,8), boundary_direction=CardinalDirection.WEST,base_height_steps=0)
        else:
            item=build_directional_wall()
            item.place_on_grid((12,y,0), boundary_direction=CardinalDirection.WEST)
    observer=create_test_entity(name='Observer',config=EntityConfig(position=(4,8,0)))
    rounds=[]
    first=None
    for repeat in range(6):
        total=0
        for i in range(20):
            spatial_senses_system.register_observer(observer.uuid,observer.senses)
            start=perf_counter_ns()
            observer.update_entity_senses(max_distance=20)
            total+=perf_counter_ns()-start
        if repeat: rounds.append(total/20/1e6)
        else: first=total/20/1e6
    return {'scene':'cliffs' if cliffs else 'legacy_walls','contacts':len(observer.senses.objects), 'warmup_ms':first,'blocks_ms':rounds,'median_ms':median(rounds)}
if __name__ == '__main__':
    print(json.dumps([bench(False), bench(True)], indent=2))
    reset_engine_runtime()
