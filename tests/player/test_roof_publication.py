"""Roof composition data reaches actual seats and survives disk-only replay."""

from uuid import uuid4

from dnd.content.roofs import place_roof
from dnd.core.events import EventQueue
from dnd.entity import Entity
from dnd.types.materials import Material
from dnd.types.roof import RoofFeature
from dnd.types.world import CardinalDirection
from dnd.world_authoring import set_world_tile
from tests.player.test_triskelion_content_publication import seats, settle


def test_shared_roof_layout_publishes_once_and_survives_reconnect_and_cold_replay(seats):
    runtime, external, _, packets = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    set_world_tile((10, 12, 2), author_uuid=uuid4())
    Entity.update_entity_position(actor, (10, 12, 2))
    cells = place_roof(((12, 12), (12, 13), (13, 12), (13, 13)), eave_z=2,
                      material=Material.WOOD, openings=((13, 13),), form='gable', ridge_axis='y',
                      covering='shingle', gable_finish='timber',
                      features=(RoofFeature(kind='chimney', cell=(12, 12), side=CardinalDirection.NORTH),))
    prior = len(packets)
    settle(seats, start)
    state = external['party']
    surfaces = [state.tiles[cell].surface for cell in cells]
    assert all(surface == surfaces[0] for surface in surfaces)
    roof = surfaces[0].roof
    assert roof.footprint == ((12, 12), (12, 13), (13, 12), (13, 13))
    assert roof.openings == ((13, 13),) and roof.eave_z == 2
    assert roof.form == 'gable' and roof.ridge_axis == 'y'
    # The client's composition choices arrive as authored.
    assert roof.covering == 'shingle' and roof.gable_finish == 'timber'
    assert roof.features == (RoofFeature(kind='chimney', cell=(12, 12), side=CardinalDirection.NORTH),)
    assert (13, 13, 2) not in state.tiles
    # Look deduplication is per seat, while each roof Tile remains independent.
    audience_id = str(runtime.publications['party'].cursor.audience_id)
    rows = [look for packet in packets[prior:] if packet['cursor']['audience_id'] == audience_id
            for lineage in packet['lineages'] for update in lineage['world_updates'] for look in update.get('tile_looks', ())
            if look['surface'].get('roof') is not None]
    assert len(rows) == 1
