"""Real stacked startup and recorded seat changes preserve exact support identity."""
from uuid import uuid4
import json

import pytest
from pydantic import TypeAdapter, ValidationError

from dnd.core.events import EventQueue, EventPhase, WorldInitializedEvent
from dnd.core.gridmap import get_map
from dnd.core.planes import plane_positions
from dnd.entity import Entity, EntityConfig
from dnd.player.audience import PlayerAudience
from dnd.player.capture import capture_interval, capture_lineages
from dnd.player.projection import SessionProjection, begin_projection, project_lineage
from dnd.player.reduction import reduce_initialization, reduce_lineage
from dnd.player.facts import PlayerInitialization, PlayerLineage, SensoryRows, WorldUpdate
from dnd.runtime_reset import reset_engine_runtime
from tests.engine.support import create_test_entity


@pytest.fixture
def stacked():
    reset_engine_runtime()
    grid = get_map()
    grid.disable_events()
    grid.create_rectangle(0, 0, 3, 3, z=0)
    grid.create_rectangle(0, 0, 3, 3, z=2)
    grid.enable_events(flush_pending=False)
    EventQueue.publish_completed_fact(WorldInitializedEvent(source_entity_uuid=uuid4(), source_entity_name='World',
        phase=EventPhase.COMPLETION, use_register=False, battlefield_id='xyz.test', battlefield_name='XYZ',
        bounds=grid.bounds, width=grid.width, height=grid.height,
        tiles=tuple(t.to_world_tile_state() for t in grid.get_all_tiles().values())))
    below = create_test_entity(name='Below', config=EntityConfig(position=(1, 1, 0)))
    above = create_test_entity(name='Above', config=EntityConfig(position=(1, 1, 2)))
    yield grid, below, above
    reset_engine_runtime()


def test_stacked_seat_json_and_reference_fold_keep_repeated_xy_distinct(stacked):
    grid, below, above = stacked
    audience = PlayerAudience((below.uuid, above.uuid), (below.uuid, above.uuid))
    native = capture_interval(name='XYZ', start_cursor=0, end_cursor=EventQueue.event_cursor(),
        observer_uuid=below.uuid, battlefield_id='xyz.test', audience=audience)
    session = SessionProjection()
    projection, packet = begin_projection(session, native)
    codec = TypeAdapter(PlayerInitialization)
    packet = codec.validate_json(codec.dump_json(packet))
    state = reduce_initialization(packet)
    assert set(state.tiles) == set(grid.get_all_tiles())
    assert set(plane_positions(state.senses.visible)) == set(grid.get_all_tiles())
    assert state.tiles[(1, 1, 0)].tile_uuid != state.tiles[(1, 1, 2)].tile_uuid
    # Transfer one observer through the native membership owner. This tests the
    # publication boundary, not path or action admission.
    cursor = EventQueue.event_cursor()
    Entity.update_entity_position(above, (2, 1, 0))
    roots = tuple(event for _, event in EventQueue.iter_events_since(cursor)
        if event.parent_lineage is None and event.phase is EventPhase.COMPLETION)
    for lineage in capture_lineages(roots, observer_uuid=below.uuid, audience=audience):
        public = project_lineage(session, projection, lineage)
        if public is not None:
            codec = TypeAdapter(PlayerLineage)
            state = reduce_lineage(state, codec.validate_json(codec.dump_json(public)))
    assert {p[2] for p in plane_positions(state.senses.visible)} == {0}
    assert {p[2] for p in plane_positions(state.senses.seen)} == {0, 2}
    assert set(state.tiles) == set(grid.get_all_tiles())  # explored upper floor remains remembered


@pytest.mark.parametrize('record', [SensoryRows, WorldUpdate])
@pytest.mark.parametrize('planes', [
    [{'z': 0}],
    [{'z': 0, 'cells': {'x0': 0, 'y0': 0, 'width': 1, 'height': 1, 'bits': 'AQ=='}},
     {'z': 0, 'cells': {'x0': 1, 'y0': 0, 'width': 1, 'height': 1, 'bits': 'AQ=='}}],
    [{'z': '2', 'cells': {'x0': 0, 'y0': 0, 'width': 1, 'height': 1, 'bits': 'AQ=='}}],
])
def test_wire_rejects_ambiguous_or_empty_plane_batches(record, planes):
    values = dict(cell_planes=planes)
    if record is WorldUpdate:
        values['occurrence'] = 0
        values['cell_planes'] = [dict(z=p['z'], **({'entered': p['cells']} if 'cells' in p else {})) for p in planes]
    with pytest.raises(ValidationError):
        TypeAdapter(record).validate_json(json.dumps(values))
