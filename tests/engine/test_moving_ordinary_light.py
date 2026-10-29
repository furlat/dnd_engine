"""Moving ordinary sight preserves every committed light observation."""

from dataclasses import replace
from uuid import uuid4

import pytest

from dnd.blocks.sensory import capture_senses_snapshot
from dnd.core.base_block import LightLevel
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.items.environment import DirectionalWall
from dnd.player.event_record import decode_event, encode_event
from dnd.spells.conjuration import FogCloudZone
from dnd.types.senses import SenseMode, SensesType
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from tests.engine.test_senses_light_stealth import create_skeleton, reset_senses_state
from tests.engine.test_sensory_initial_replay import sensory_since
from dnd.core.planes import plane_contains as cell_in
from dnd.core.sensory_fold import reduce_senses_snapshot


@pytest.mark.parametrize("obscured", [False, True])
def test_moving_torch_observations_equal_public_full_refresh(obscured):
    reset_senses_state(width=10, height=3, default_light=LightLevel.DARKNESS)
    grid = get_map()
    mover = create_skeleton(name="Ordinary observer", position=(2, 1, 0), darkvision=False)
    target = create_skeleton(name="Light frontier", position=(5, 1, 0), darkvision=False)
    if obscured:
        FogCloudZone(source_entity_uuid=uuid4(), position=(0, 1, 0), affected_positions={(0, 1, 0)}).activate(
            parent_event=None)
    grid.add_light_source(mover.position, bright_radius_feet=5,
        dim_radius_feet=5, anchor_uuid=mover.uuid)
    mover.update_entity_senses(max_distance=3)
    replayed = capture_senses_snapshot(mover.senses)
    assert target.uuid not in replayed.entities
    assert not cell_in(replayed.visible, target.position)

    for destinations, expected_contact in ((((3, 1, 0), (4, 1, 0)), True), (((3, 1, 0), (2, 1, 0)), False)):
        cursor = EventQueue.event_cursor()
        for destination in destinations:
            Entity.update_entity_position(mover, destination)
        updates = sensory_since(mover.uuid, cursor)
        assert updates
        for event in updates:
            replayed = reduce_senses_snapshot(mover.uuid, replayed, decode_event(encode_event(event)))
        current = capture_senses_snapshot(mover.senses)
        assert replayed == current
        assert (target.uuid in current.entities) is expected_contact
        assert cell_in(current.visible, target.position) is expected_contact

        # Explicit public refresh resolves the complete native field. It may
        # materialize navigation, but must not correct the committed perception.
        refresh_cursor = EventQueue.event_cursor()
        mover.update_entity_senses(max_distance=3)
        refreshed = capture_senses_snapshot(mover.senses)
        assert replace(current, paths_dirty=False) == replace(refreshed, paths_dirty=False)
        assert sensory_since(mover.uuid, refresh_cursor) == ()
        replayed = refreshed


@pytest.mark.parametrize('nonvisual', (False, True))
def test_moving_light_preserves_incident_contacts_across_boundary_coverage(nonvisual):
    reset_senses_state(width=18, height=4, default_light=LightLevel.DARKNESS)
    grid = get_map()
    mover = create_skeleton(name='Boundary observer', position=(2, 1, 0), darkvision=False)
    if nonvisual:
        mover.senses.sense_modes = [SenseMode(sense_type=SensesType.BLINDSIGHT, range_feet=15)]
    # Opposite owners contribute to the same route with different channels.
    # Shift coverage past both, retain one, then return from a disjoint field.
    for x, side, channel in ((1, CardinalDirection.EAST, WorldEdgeChannel.OPTICAL),
                            (2, CardinalDirection.WEST, WorldEdgeChannel.PROPAGATION),
                            (5, CardinalDirection.WEST, WorldEdgeChannel.OPTICAL),
                            (12, CardinalDirection.EAST, WorldEdgeChannel.PROPAGATION)):
        wall = DirectionalWall(source_entity_uuid=mover.uuid, item_id='test.moving_incident_wall',
            blocked_channels=(channel,))
        wall.place_on_grid((x, 2, 0), boundary_direction=side)
    grid.add_light_source(mover.position, bright_radius_feet=10,
        dim_radius_feet=5, anchor_uuid=mover.uuid)
    mover.update_entity_senses(max_distance=3)
    replayed = capture_senses_snapshot(mover.senses)
    prior = []
    for destination in ((3, 1, 0), (4, 1, 0), (5, 1, 0), (6, 1, 0), (13, 1, 0), (12, 1, 0), (11, 1, 0), (4, 1, 0)):
        saved = capture_senses_snapshot(mover.senses)
        prior.append((saved, replace(saved, objects=dict(saved.objects))))
        cursor = EventQueue.event_cursor()
        Entity.update_entity_position(mover, destination)
        updates = sensory_since(mover.uuid, cursor)
        assert updates
        for event in updates:
            replayed = reduce_senses_snapshot(mover.uuid, replayed, decode_event(encode_event(event)))
        current = capture_senses_snapshot(mover.senses)
        assert replace(replayed, paths_dirty=False) == replace(current, paths_dirty=False)
        refresh_cursor = EventQueue.event_cursor()
        mover.update_entity_senses(max_distance=3)
        refreshed = capture_senses_snapshot(mover.senses)
        assert replace(current, paths_dirty=False) == replace(refreshed, paths_dirty=False)
        assert sensory_since(mover.uuid, refresh_cursor) == ()
        assert all(snapshot == frozen for snapshot, frozen in prior)
        replayed = refreshed
