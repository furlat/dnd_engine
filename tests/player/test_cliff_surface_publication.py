"""Observed tall cliff pieces reach seats, reconnect and disk-only replay."""

from dnd.content.items.environment_item_builders import build_cliff_face
from dnd.core.base_block import BaseBlock
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.core.planes import pack_planes
from dnd.entity import Entity
from dnd.types.materials import Material, TileSurface
from dnd.types.world import CardinalDirection, LightLevel
from dnd.player.world_publication import observed_faces
from dnd.world_facts import WorldFacts
from dnd.world_authoring import set_world_tile, remove_world_item
from tests.player.test_triskelion_content_publication import seats, settle


def test_lower_observer_receives_visible_stacked_cliff_faces(seats):
    runtime, external, _, _ = seats
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    start = EventQueue.event_cursor()
    Entity.update_entity_position(actor, (14, 12, 0))
    groups = {}
    for y, bands in ((10, ((0, 8),)), (12, ((0, 4), (4, 4))), (14, ((0, 2), (2, 2), (4, 4)))):
        upper = (11, y, 8)
        set_world_tile(upper, author_uuid=actor.uuid, name='Cliff top',
            surface=TileSurface(base_material=Material.STONE), default_light=LightLevel.BRIGHT_LIGHT)
        faces = []
        for base, height in bands:
            face = build_cliff_face(height_steps=height)
            face.place_on_grid(upper, boundary_direction=CardinalDirection.EAST, base_height_steps=base)
            faces.append(face.uuid)
        groups[str(bands)] = faces
    settle(seats, start)
    received = {name: sum(uid in external['party'].objects for uid in ids) for name, ids in groups.items()}
    placed = {name: len(ids) for name, ids in groups.items()}
    assert received == placed
    for faces in groups.values():
        for uid in faces:
            placement = external['party'].objects[uid].placement
            assert placement.position[2] == 8
            assert placement.top_height_steps > placement.base_height_steps
            assert not external['party'].objects[uid].item.face_appearances
            # The floor in front exists, so the owner floor alone shows no face (it is no rim over the void).
            front = (placement.position[0] + 1, placement.position[1], 0)
            assert observed_faces(WorldFacts(support_levels={front[:2]: {0}}), placement,
                                  pack_planes((placement.position,))) == ()
            # The floor in front of it, below its top, shows the face toward it.
            front = (placement.position[0] + 1, placement.position[1], 0)
            assert observed_faces(WorldFacts(), placement, pack_planes((front,))) == (CardinalDirection.EAST,)
    # A middle stack member disappears independently, with reconnect and cold
    # replay verifying the same folded removal in fixture teardown.
    start = EventQueue.event_cursor()
    removed = next(iter(groups.values()))[0]
    remove_world_item(BaseBlock.get(removed), author_uuid=actor.uuid)
    settle(seats, start)
    assert removed not in external['party'].objects
    assert all(uid in external['party'].objects for faces in list(groups.values())[1:] for uid in faces)
