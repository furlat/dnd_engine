"""Exact playable scene: mutations settle every observer and every seat fold.

The oracle reads the live world independently of delivered packets. A subsequent
cold observer recompute must preserve perception; no forced refresh precedes the
check, since that would conceal a missed invalidation.
"""
from uuid import uuid4

from pydantic import TypeAdapter

from devtools.performance import seat_oracle
from dnd.core.base_block import BaseBlock
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.player.application import initialize_audiences, capture_application_operation, seat_content
from dnd.player.content_composition import ui_content_manifest
from dnd.player.facts import PlayerUpdate
from dnd.player.reduction import reduce_initialization, reduce_operation
from dnd.player.session import create_session, close_session, _operation
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.materials import Material, TileSurface
from dnd.types.world import LightLevel
from dnd.world_authoring import set_world_tile_base_light
from tests.engine.test_sensory_settlement_oracle import assert_selection_matches_every_observer_recomputed


def test_exact_exercise_mutations_match_cold_perception_and_live_seat_oracle():
    session = create_session(encounter_id='encounter.xyz_exercise')
    try:
        grid = get_map()
        catalog = ui_content_manifest()
        runtimes, initial = initialize_audiences(session, catalog)
        clients = {seat: reduce_initialization(value, content_additions=seat_content(runtimes[seat]))
                   for seat, value in initial.items()}
        audiences = session.seats | session.ai_seats
        codec = TypeAdapter(PlayerUpdate)

        def check(label):
            world = seat_oracle.live_world(session)
            for seat, audience in audiences.items():
                client = runtimes[seat].folded_state if seat in session.ai_seats else clients[seat]
                differences = seat_oracle.differences(seat_oracle.live_view(world, audience, client),
                                                      seat_oracle.client_view(client))
                assert not differences, (label, seat, differences[:6])
            assert_selection_matches_every_observer_recomputed()

        def mutate(label, operation):
            cursor = EventQueue.event_cursor()
            operation()
            updates = capture_application_operation(runtimes, _operation(session, cursor), catalog)
            for seat, update in updates.items():
                clients[seat] = reduce_operation(clients[seat], codec.validate_json(codec.dump_json(update)))
            check(label)

        check('startup')
        door = BaseBlock.get(session.battlefield.object_uuids['tower_west_2'])
        glass = BaseBlock.get(session.battlefield.object_uuids['tower_east_2_insert'])
        mutate('door closed', door.close)
        mutate('door reopened', door.open)
        mutate('glass removed', glass.destroy)
        # Fill an authored hole, then restore it. The lower support must survive.
        lower_uuid = grid.get_tile(-2, 3, 2).uuid
        mutate('hole filled', lambda: grid.set_tile(-2, 3, 4,
            default_light=LightLevel.BRIGHT_LIGHT, surface=TileSurface(base_material=Material.WOOD)))
        mutate('hole restored', lambda: grid.remove_tile(-2, 3, 4))
        assert grid.get_tile(-2, 3, 2).uuid == lower_uuid
        mover = next(iter(session.game.entities.values()))
        origin = mover.position
        destination = next(p for p in grid.get_all_tiles()
            if p[2] == origin[2] and abs(p[0]-origin[0])+abs(p[1]-origin[1]) == 1
            and not grid.get_entities_at(p))
        mutate('observer moved', lambda: Entity.update_entity_position(mover, destination))
        mutate('observer returned', lambda: Entity.update_entity_position(mover, origin))
        # A darkened upper tile changes independently of its same-XY lower tile.
        mutate('upper light changed', lambda: set_world_tile_base_light((18, 4, 2), level=LightLevel.DARKNESS, author_uuid=uuid4()))
        mutate('upper light restored', lambda: set_world_tile_base_light((18, 4, 2), level=LightLevel.BRIGHT_LIGHT, author_uuid=uuid4()))
    finally:
        close_session(session)
        reset_engine_runtime()
