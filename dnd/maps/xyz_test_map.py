"""Single-character XYZ test map for floor visibility, occlusion and layered picking.

Cases: a three-storey house with two rooms per floor, internal stairs and a
one-cell shaft; a timber bridge over a walkable gully between two raised earth embankments;
a cliff with a ledge, a niche and stairs; a solid three-storey tower block with a flat roof that Fly can land on; a
row of 5 ft props; a wood fence run, rail then picket. The encounter's one opponent stands petrified on the top
floor.

Same document convention as xyz_buildings: the source names the +Y side 'south';
native NORTH is +Y. The JSON is plain map data.
"""
import json
from pathlib import Path
from uuid import UUID

from dnd.content.items.static_architecture import bridge_deck_surface, place_bridge_abutments
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.content.battlefields import BattlefieldDefinition, BattlefieldPreview
from dnd.core.gridmap import GridMap
from dnd.maps import live_map
from dnd.maps.xyz_buildings import ROTATIONS, build_document, document_preview
from dnd.types.display_regions import DisplayRegion
from dnd.types.position import WorldPosition
from dnd.types.world import CardinalDirection, LightLevel


SOURCE = Path(__file__).with_suffix('.json')


def scene_data() -> dict:
    return json.loads(SOURCE.read_text())


def bridge_deck_cells(row: dict) -> tuple[tuple[WorldPosition, int], ...]:
    """Each deck support of one bridge row with its local cell index, rotated as place_bridge_abutments does."""
    cells = []
    for x in range(4):
        for y in range(2):
            dx, dy = x, y
            for _ in range(row['rotation']):
                dx, dy = -dy, dx
            cells.append(((row['x'] + dx, row['y'] + dy, row['z'] + 2), x * 2 + y))
    return tuple(cells)


def battlefield_definition() -> BattlefieldDefinition:
    if live_map.path() is not None:
        module = live_map.load()
        return BattlefieldDefinition(
            battlefield_id='battlefield.xyz_test_map', title=module.TITLE,
            origin=(0, 0), width=module.SIZE[0], height=module.SIZE[1],
            tags=('xyz', 'live'), capabilities=('stacked-supports', 'vertical-stairs', 'bright-light'),
            preview=BattlefieldPreview(default_floor_z=None, cells=(), objects=()))
    document = scene_data()
    document['floors'] = document['floors'] + [dict(x=x, y=y, z=z, material='wood')
        for row in document['bridges'] for (x, y, z), _ in bridge_deck_cells(row)]
    return BattlefieldDefinition(
        battlefield_id='battlefield.xyz_test_map',
        title='XYZ test map: rooms, bridge, cliff and tower',
        origin=(0, 0), width=26, height=20,
        tags=('xyz', 'stairs', 'cliffs', 'three-storey', 'test'),
        capabilities=('stacked-supports', 'vertical-stairs', 'bright-light'),
        preview=document_preview(document))


def build_xyz_test_map(grid: GridMap, *, default_light: LightLevel = LightLevel.BRIGHT_LIGHT
                       ) -> tuple[dict[str, WorldPosition], dict[str, UUID], tuple[DisplayRegion, ...]]:
    """The named places, the objects by label and the display regions: a live opus map's, none for the document."""
    if live_map.path() is not None:
        return live_map.load().build(grid)
    document = scene_data()
    probes, objects = build_document(grid, document, default_light=default_light)
    for index, row in enumerate(document['bridges']):
        orientation = ROTATIONS[row['rotation']]
        for (x, y, z), cell in bridge_deck_cells(row):
            grid.set_tile(x, y, z, fire_event=False, default_light=default_light,
                surface=bridge_deck_surface(row['material'], cell, row['rotation']))
        bodies = place_bridge_abutments((row['x'], row['y'], row['z']),
                                        material=row['material'], orientation=orientation)
        for bank, body in enumerate(bodies):
            objects[f'bridge_{index}_bank_{bank}'] = body.uuid
    for index, row in enumerate(document['low_props']):
        item = build_world_prop(row['item'], defer_behaviors=True)
        item.place_on_grid((row['x'], row['y'], row['z']), orientation=CardinalDirection.NORTH)
        objects[f'low_prop_{index}'] = item.uuid
    return probes, objects, ()
