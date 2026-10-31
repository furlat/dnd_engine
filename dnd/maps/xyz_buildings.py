"""The frozen facing-buildings playground authored through native map owners.

The source names the +Y side 'south'; native NORTH is +Y. The conversion is
explicit here. The JSON is plain map data, with no editor/runtime dependency.
"""
import json
from pathlib import Path
import re
from uuid import UUID

from dnd.content.items.environment_item_builders import (
    build_cliff_face, build_directional_door, build_directional_wall, build_embankment, build_wood_fence,
)
from dnd.content.items.window_builders import place_window
from dnd.core.content.battlefields import BattlefieldDefinition, BattlefieldPreview, BattlefieldPreviewCell, BattlefieldPreviewObject
from dnd.content.items.static_architecture import place_spiral_stairs, place_timber_stairs
from dnd.core.gridmap import GridMap
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import Material, SurfaceAppearance, TileSurface
from dnd.types.position import WorldPosition
from dnd.types.world import CardinalDirection, LightLevel


SOURCE = Path(__file__).with_suffix('.json')
DIRECTIONS = {'east': CardinalDirection.EAST, 'south': CardinalDirection.NORTH,
              'west': CardinalDirection.WEST, 'north': CardinalDirection.SOUTH}
DELTAS = {'east': (1, 0), 'south': (0, 1), 'west': (-1, 0), 'north': (0, -1)}
OPPOSITE = {CardinalDirection.EAST: CardinalDirection.WEST, CardinalDirection.NORTH: CardinalDirection.SOUTH,
            CardinalDirection.WEST: CardinalDirection.EAST, CardinalDirection.SOUTH: CardinalDirection.NORTH}
ROTATIONS = (CardinalDirection.EAST, CardinalDirection.NORTH, CardinalDirection.WEST, CardinalDirection.SOUTH)


def scene_data(*, exercise: bool = False) -> dict:
    document = json.loads(SOURCE.read_text())
    if not exercise:
        return document
    # The planned (0,3) shaft conflicts with an upper stair landing. Only this
    # exercise addition shifts left; the frozen reference stays unchanged.
    holes = {(-2, 3, 4), (-1, 3, 2), (-1, 3, 4)}
    document['floors'] = [row for row in document['floors']
                          if (row['x'], row['y'], row['z']) not in holes]
    for x, y, z in ((8, 2, 2), (8, 2, 4), (5, 2, 2), (6, 2, 2)):
        document['floors'].append(dict(x=x, y=y, z=z, material='wood'))
    for z in (0, 2):
        for side, kind in (('west', 'door'), ('north', 'wall'), ('south', 'wall'),
                           ('east', 'window' if z else 'wall')):
            document['edges'].append(dict(x=8, y=2, z=z, side=side, kind=kind,
                height=2, open=bool(z), label=f'tower_{side}_{z}'))
    document['edges'].append(dict(x=14, y=4, z=2, side='west', kind='door',
        height=2, open=False, label='upper_b_door'))
    for name, point in (
        ('Tower lower', (8,2,0)), ('Tower upper', (8,2,2)), ('Tower roof', (8,2,4)),
        ('Jump pad west', (5,2,2)), ('Jump pad east', (6,2,2)),
        ('Single hole landing', (-2,3,2)), ('Shaft landing', (-1,3,0)),
        ('Balcony departure', (3,4,4)), ('Balcony landing', (4,4,0)),
        ('Rim departure', (12,-7,2)), ('Rim landing', (12,-6,0)),
        ('Upper B door', (14,4,2)), ('Lower B field', (18,4,0)), ('Upper B field', (18,4,2))):
        document['probes'].append(dict(name=name, point=point))
    return document


def document_preview(document: dict) -> BattlefieldPreview:
    """The map preview of a plain scene document (floors, edges, stair props)."""
    return BattlefieldPreview(default_floor_z=None,
        cells=tuple(BattlefieldPreviewCell(position=(row['x'],row['y'],row['z']),
            terrain='floor', walkable=True) for row in document['floors']),
        objects=tuple(BattlefieldPreviewObject(position=(row['x'],row['y'],row['z']),
            kind=row['kind'], label=row.get('label', row['kind']),
            blocked_directions=(DIRECTIONS[row['side']].value.lower(),),
            is_open=row.get('open') if row['kind']=='door' else None)
            for row in document['edges']) + tuple(
                BattlefieldPreviewObject(position=(row['x'],row['y'],row['z']),
                    kind='stairs', label=row['asset']) for row in document['props']))


def battlefield_definition(*, exercise: bool = False) -> BattlefieldDefinition:
    return BattlefieldDefinition(
        battlefield_id='battlefield.xyz_exercise' if exercise else 'battlefield.xyz_buildings',
        title='XYZ buildings: tower and holes' if exercise else 'XYZ facing buildings',
        origin=(-14, -10), width=46, height=25,
        tags=('xyz', 'stairs', 'cliffs', 'three-storey'),
        capabilities=('stacked-supports', 'vertical-stairs', 'bright-light'),
        preview=document_preview(scene_data(exercise=exercise)))


def build_xyz_buildings(grid: GridMap, *, exercise: bool = False,
                        default_light: LightLevel = LightLevel.BRIGHT_LIGHT) -> tuple[dict[str, WorldPosition], dict[str, UUID]]:
    """Preserve all 1,382 supports and ten native stair transfers in the reference."""
    return build_document(grid, scene_data(exercise=exercise), default_light=default_light)


def build_document(grid: GridMap, document: dict, *,
                   default_light: LightLevel = LightLevel.BRIGHT_LIGHT) -> tuple[dict[str, WorldPosition], dict[str, UUID]]:
    """Place a plain scene document's floors, boundary edges and stairs; return its probes and objects."""
    for row in document['floors']:
        wood = row['material'] == 'wood'
        grid.set_tile(row['x'], row['y'], row['z'], fire_event=False, default_light=default_light,
            surface=TileSurface(base_material=Material.WOOD if wood else Material.EARTH,
                appearance=SurfaceAppearance(appearance_key=(
                    'authored.floor.red-wood-panelling-0' if wood else 'fantasy.ground.a1'))))
    objects = {}
    for index, row in enumerate(document['edges']):
        position = row['x'], row['y'], row['z']
        direction = DIRECTIONS[row['side']]
        if row['kind'] in ('cliff', 'embankment'):
            # A one-sided rise is anchored at its upper support, so the edge names the solid side above the drop.
            dx, dy = DELTAS[row['side']]
            top = row['z'] + row['height']
            position = (row['x'], row['y'], top) if grid.has_tile(row['x'], row['y'], top) else (row['x']+dx, row['y']+dy, top)
            direction = direction if position[:2] == (row['x'], row['y']) else OPPOSITE[direction]
        if not grid.has_tile(*position):
            dx, dy = DELTAS[row['side']]
            position = row['x']+dx, row['y']+dy, row['z']
            direction = OPPOSITE[direction]
        if not grid.has_tile(*position):
            position = row['x'], row['y'], row['z']+row['height']
            direction = DIRECTIONS[row['side']]
        label = row.get('label', f'boundary_{index}')
        if row['kind'] == 'window':
            assembly = place_window('environment.window.decorative_97', position, direction)
            objects[label] = assembly.wall.uuid
            if assembly.insert is not None:
                objects[f'{label}_insert'] = assembly.insert.uuid
            continue
        if row['kind'] == 'door':
            provider = build_directional_door(is_open=row['open'])
        elif row['kind'] == 'cliff':
            provider = build_cliff_face(height_steps=row['height'])
        elif row['kind'] == 'embankment':
            provider = build_embankment(height_steps=row['height'])
        elif row['kind'] == 'fence':
            provider = build_wood_fence(variant=ItemVisualVariantParameters(visual_variant_id=row.get('look', 'rail')))
        else:
            provider = build_directional_wall()
        provider.place_on_grid(position, boundary_direction=direction, base_height_steps=row['z'])
        objects[label] = provider.uuid
    for index, row in enumerate(document['props']):
        position = row['x'], row['y'], row['z']
        authored_id = f'connector.xyz.stairs{index}'
        orientation = ROTATIONS[row['rotation']]
        if row['asset'] == 'broad_stairs':
            item = place_timber_stairs(position, authored_id=authored_id, orientation=orientation)
            objects[f'stairs_{index}'] = item.uuid
        elif row['asset'] == 'spiral_stairs':
            place_spiral_stairs(position, authored_id=authored_id, direction='up',
                               movement_cost_feet=20, orientation=orientation)
        else:
            raise ValueError(f"Unsupported reference assembly: {row['asset']}")
    probes = {re.sub(r'[^a-z0-9]+', '_', row['name'].lower()).strip('_'): tuple(row['point'])
              for row in document['probes']}
    return probes, objects
