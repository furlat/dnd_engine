"""The structure feed (agent_docs/plans/STATIC_MAP_ENDPOINT_SCOPE_2026-11-02.md): every seat holds the complete
structure, whatever it observes, from its initialization's snapshot and each operation's ordered changes.

Boundary: native world edits -> worker packets -> a renderer's fold (`structure=True`); the seats' observed folds
(the agents' view) never hold it. The fixture also reconnects every seat from its spools and replays the game log.
"""
import json
from uuid import uuid4

from dnd.content.items.environment_item_builders import build_directional_door, build_directional_wall
from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.entity import Entity
from dnd.player.reduction import reduce_initialization, reduce_operation
from dnd.player.structure import structure_snapshot
from dnd.types.world import CardinalDirection
from server.protocol import InitializationResponse, PlayerOperation
from tests.player.test_triskelion_content_publication import seats, settle

__all__ = ['seats']


def renderer_structures(context):
    """Each seat's structure, folded from its packets as a renderer folds them."""
    runtime, _, _, packets = context
    seat_of = {str(publication.cursor.audience_id): seat for seat, publication in runtime.publications.items()}
    states = {}
    for packet in packets:
        seat = seat_of[packet['cursor']['audience_id']]
        if 'initialization' in packet:
            value = InitializationResponse.model_validate_json(json.dumps(packet))
            states[seat] = reduce_initialization(value.initialization, content_additions=value.content_additions,
                                                 structure=True)
        else:
            states[seat] = reduce_operation(states[seat], PlayerOperation.model_validate_json(json.dumps(packet)),
                                            structure=True)
    return {seat: state.structure for seat, state in states.items()}


def check_structures(context):
    """Every seat's folded structure is the projection of the session's world, now."""
    runtime = context[0]
    world = next(iter(runtime.audiences.values())).session.world
    expected = structure_snapshot(world, set())
    for seat, store in renderer_structures(context).items():
        assert store.tiles == {row.position: row for row in expected.tiles}, seat
        assert store.objects == {row.look.item_uuid: row for row in expected.objects}, seat
        assert store.connectors == {row.connector_uuid: row for row in expected.connectors}, seat
        assert store.regions == {row.region_id: row for row in expected.regions}, seat
        named = {row.state.boundary_structure for row in store.objects.values()} - {None}
        assert named <= store.boundary_structures.keys(), seat
        assert {row.look for row in store.tiles.values()} <= store.tile_looks.keys(), seat


def changes_since(context, prior, seat):
    """A seat's structure changes in the packets after `prior`, in order, with their lineage's update count."""
    runtime, _, _, packets = context
    audience = str(runtime.publications[seat].cursor.audience_id)
    found = []
    for packet in packets[prior:]:
        if packet['cursor']['audience_id'] != audience:
            continue
        operation = PlayerOperation.model_validate_json(json.dumps(packet))
        found += [(change, len(lineage.world_updates)) for lineage in operation.lineages
                  for change in lineage.structure_changes]
        found += [(change, None) for change in operation.structure_changes]
    return found


def door_states(changes, identity):
    return [row.state for change, _ in changes for row in change.rows.objects if row.look.item_uuid == identity]


def far_cell():
    """A floor cell out of both seats' sight (the party at (12, 12), the opponent at (26, 26))."""
    return max((cell for cell in get_map().get_all_tiles() if cell[2] == 0),
               key=lambda cell: min(max(abs(cell[0] - 12), abs(cell[1] - 12)), max(abs(cell[0] - 26), abs(cell[1] - 26))))


def test_every_seat_holds_the_complete_structure_and_its_agents_none(seats):
    check_structures(seats)
    runtime, external, _, _ = seats
    start = EventQueue.event_cursor()
    wall = build_directional_wall()
    wall.place_on_grid((14, 14, 0), boundary_direction=CardinalDirection.EAST)
    settle(seats, start)
    check_structures(seats)
    # The seats' observed folds (what their agents read) take no structure.
    assert all(not state.structure.tiles and not state.structure.objects for state in external.values())


def test_a_door_opened_and_closed_in_one_operation_is_two_ordered_changes(seats):
    start = EventQueue.event_cursor()
    door = build_directional_door()
    door.place_on_grid((13, 12, 0), boundary_direction=CardinalDirection.EAST)
    settle(seats, start)
    prior, start = len(seats[3]), EventQueue.event_cursor()
    door.open()
    door.close()
    settle(seats, start)
    for seat in seats[0].publications:
        assert [state.is_open for state in door_states(changes_since(seats, prior, seat), door.uuid)] == [True, False]
    check_structures(seats)


def test_a_door_out_of_every_sight_reaches_every_seat_unobserved(seats):
    cell = far_cell()
    start = EventQueue.event_cursor()
    door = build_directional_door()
    door.place_on_grid(cell, boundary_direction=CardinalDirection.EAST)
    settle(seats, start)
    prior, start = len(seats[3]), EventQueue.event_cursor()
    door.open()
    settle(seats, start)
    runtime, external, _, _ = seats
    for seat in runtime.publications:
        changes = changes_since(seats, prior, seat)
        assert [state.is_open for state in door_states(changes, door.uuid)] == [True], seat
        assert all(not change.observed for change, _ in changes), seat
        assert door.uuid not in external[seat].objects, seat     # its observation is unchanged
    check_structures(seats)


def test_a_deleted_wall_is_a_removal_though_the_world_no_longer_has_it(seats):
    start = EventQueue.event_cursor()
    wall = build_directional_wall()
    wall.place_on_grid((14, 13, 0), boundary_direction=CardinalDirection.NORTH)
    settle(seats, start)
    prior, start = len(seats[3]), EventQueue.event_cursor()
    assert wall.retire()
    settle(seats, start)
    for seat in seats[0].publications:
        assert any(wall.uuid in change.objects_removed for change, _ in changes_since(seats, prior, seat)), seat
    check_structures(seats)


def test_a_broken_door_carries_its_destruction_outcome(seats):
    start = EventQueue.event_cursor()
    door = build_directional_door()
    door.place_on_grid((13, 13, 0), boundary_direction=CardinalDirection.EAST)
    settle(seats, start)
    prior, start = len(seats[3]), EventQueue.event_cursor()
    door.destroy()
    settle(seats, start)
    for seat in seats[0].publications:
        last = door_states(changes_since(seats, prior, seat), door.uuid)[-1]
        outcome = door.to_item_presentation_state().destruction_outcome
        assert last.integrity is ItemIntegrity.DESTROYED and outcome is not None and last.destruction_outcome == outcome
    check_structures(seats)


def test_every_change_is_timed_within_its_lineage(seats):
    prior, start = len(seats[3]), EventQueue.event_cursor()
    for cell in ((14, 11, 0), far_cell()):
        door = build_directional_door()
        door.place_on_grid(cell, boundary_direction=CardinalDirection.EAST)
        door.open()
    settle(seats, start)
    for seat in seats[0].publications:
        for change, updates in changes_since(seats, prior, seat):
            if updates is None:
                assert change.at_update == 0 and not change.observed     # pending to the operation's settlement
            else:
                assert 0 <= change.at_update <= updates
                assert not change.observed or change.at_update < updates


def positions_in_operation(context, prior, seat, identity):
    """In the seat's packets after `prior`: each change of `identity` and each world update showing it, as (packet,
    lineage, index) display positions (a pending change: after every lineage of its packet)."""
    runtime, _, _, packets = context
    audience = str(runtime.publications[seat].cursor.audience_id)
    changes, sightings = [], []
    for number, packet in enumerate(packets[prior:]):
        if packet['cursor']['audience_id'] != audience:
            continue
        operation = PlayerOperation.model_validate_json(json.dumps(packet))
        for at, lineage in enumerate(operation.lineages):
            changes += [(number, at, change.at_update) for change in lineage.structure_changes
                        if any(row.look.item_uuid == identity for row in change.rows.objects)]
            sightings += [(number, at, index) for index, update in enumerate(lineage.world_updates)
                          if update.objects is not None and identity in update.objects.item_uuids]
        changes += [(number, len(operation.lineages), 0) for change in operation.structure_changes
                    if any(row.look.item_uuid == identity for row in change.rows.objects)]
    return changes, sightings


def test_a_hidden_change_lands_before_the_discovery_that_shows_it(seats):
    cell = far_cell()
    start = EventQueue.event_cursor()
    door = build_directional_door()
    door.place_on_grid(cell, boundary_direction=CardinalDirection.EAST)
    settle(seats, start)
    runtime = seats[0]
    actor = runtime.session.game.entities[runtime.publications['party'].boundary.input_actor_uuid]
    prior, start = len(seats[3]), EventQueue.event_cursor()
    door.open()                                                    # out of the party's sight
    Entity.update_entity_position(actor, cell)                     # then the party stands at it
    settle(seats, start)
    changes, sightings = positions_in_operation(seats, prior, 'party', door.uuid)
    assert changes and sightings
    assert changes[0] <= sightings[0]
    check_structures(seats)


def test_any_prefix_of_the_stream_rebuilds_the_structure_as_it_was(seats):
    """A reconnecting client folds the initialization and records 1..n again: after every operation n, that fold
    is the world's projection as it stood then."""
    runtime = seats[0]
    world = next(iter(runtime.audiences.values())).session.world
    marks = [(len(seats[3]), structure_snapshot(world, set()))]
    wall = build_directional_wall()
    door = build_directional_door()
    for step in (lambda: wall.place_on_grid((15, 14, 0), boundary_direction=CardinalDirection.EAST),
                 lambda: door.place_on_grid((15, 13, 0), boundary_direction=CardinalDirection.EAST),
                 lambda: (door.open(), wall.retire())):
        start = EventQueue.event_cursor()
        step()
        settle(seats, start)
        marks.append((len(seats[3]), structure_snapshot(world, set())))
    for count, expected in marks:
        prefix = (seats[0], seats[1], seats[2], seats[3][:count])
        for seat, store in renderer_structures(prefix).items():
            assert store.objects == {row.look.item_uuid: row for row in expected.objects}, (seat, count)
            assert store.tiles == {row.position: row for row in expected.tiles}, (seat, count)
            assert store.connectors == {row.connector_uuid: row for row in expected.connectors}, (seat, count)
