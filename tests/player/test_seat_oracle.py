"""The E0 seat tooling (EVENT_NATIVE_PUBLICATION_PLAN_2026-10-18 §5): Gallery Crowd seat layouts and O1.

O1 compares a seat's client fold with a reference read from the live engine. These cases plant a known fault
in an otherwise folded client and require O1 to name it: a body or an object drawn where nothing stands
(a ghost), a body value that drifted, a body or a tile the client lost, an ended effect or a removed connector
still shown, and the two a re-entered cell retires: an object kept at its old placement, and a construction's
suppressed cell. Other differences the head has are not asserted here; the gallery oracle runs list them.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
import random
from uuid import uuid4

import pytest

from devtools.performance import gallery_crowd, seat_oracle
from dnd.core.events import WorldConnectorState
from dnd.core.traversal_connectors import ConnectorProvocationPolicy, TraversalConnectorKind
from dnd.core.planes import plane_positions as mask_positions
from dnd.core.presentation_geometry import SpherePresentationGeometry
from dnd.player.application import initialize_audiences, seat_content
from dnd.player.content_composition import ui_content_manifest
from dnd.player.facts import PlayerObject, PlayerState
from dnd.player.reduction import reduce_initialization
from dnd.player.session import close_session, create_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.senses import PerceivedSpatialEffect
from dnd.types.spell_suppression import SpellSuppression
from dnd.types.world_placement import WorldObjectPlacement, WorldObjectSupport, placement_support_cells


@pytest.mark.parametrize('layout,expected', [
    ('faction', {'amber': 4, 'blue': 26}),
    ('character', {**{f'amber.{member}': 1 for member in ('unit_1', 'ally_1', 'ally_2', 'ally_3')},
                   **{f'blue.crowd_{index}': 1 for index in range(1, 27)}}),
    ('batch:5', {'amber': 4, 'blue.1': 5, 'blue.2': 5, 'blue.3': 5, 'blue.4': 5, 'blue.5': 5, 'blue.6': 1}),
])
def test_gallery_seat_layouts_give_every_member_one_seat(layout, expected):
    request, slots = gallery_crowd.start_request(False, {}, layout)
    assert request.assignments is not None and request.recipe is not None
    seats = {row.seat_id: len(row.controlled) for row in request.assignments}
    assert seats == expected
    assert set(request.audience_ids) == set(slots) == set(expected)
    controlled = sorted(address for row in request.assignments for address in row.controlled)
    roster = sorted((slot.roster_slot_id, member.member_id) for slot in request.recipe.roster_slots
                    for member in slot.roster.members)
    assert controlled == roster
    assert all(slots[row.seat_id] == slot for row in request.assignments for slot, _ in row.controlled)


@pytest.fixture
def session():
    state = random.getstate()
    random.seed(0)
    # A bright room split by a wall with an open door: placed objects (wall faces, the door) are in view.
    value = create_session(battlefield_id='battlefield.visibility_doorway_open')
    try:
        yield value
    finally:
        close_session(value)
        reset_engine_runtime()
        random.setstate(state)


def senses(client: PlayerState):
    assert client.senses is not None
    return client.senses


def enemy(client: PlayerState):
    """A body the seat sees that it does not control."""
    return next(actor for identity, actor in client.actors.items()
        if identity in senses(client).entities and not client.viewing_audience.controls(identity))


def ghost(client: PlayerState) -> tuple[str, str, str | None]:
    body = enemy(client)
    identity = uuid4()
    client.actors[identity] = replace(body, uuid=identity)
    return 'actors', str(identity), None


def drifted_hit_points(client: PlayerState) -> tuple[str, str, str | None]:
    body = enemy(client)
    client.actors[body.uuid] = replace(body, normal_hp=body.normal_hp - 1)
    return 'actors', str(body.uuid), 'body.normal_hp'


def lost_body(client: PlayerState) -> tuple[str, str, str | None]:
    body = enemy(client)
    del client.actors[body.uuid]
    return 'actors', str(body.uuid), ''


def lost_tile(client: PlayerState) -> tuple[str, str, str | None]:
    position = next(iter(mask_positions(senses(client).visible)))
    del client.tiles[position]
    return 'tiles', seat_oracle.key(position), ''


def held_in_view(client: PlayerState) -> PlayerObject:
    return next(obj for obj in client.objects.values() if placement_support_cells(obj.placement)
                & set(mask_positions(senses(client).visible)))


def ghost_object(client: PlayerState) -> tuple[str, str, str | None]:
    """A copy of a held object in view, under an identity nothing in the world has."""
    held = held_in_view(client)
    identity = uuid4()
    client.objects[identity] = replace(held, item=replace(held.item, item_uuid=identity),
                                       placement=held.placement.model_copy(update={'object_uuid': identity}))
    return 'objects', str(identity), None


def kept_object(client: PlayerState) -> tuple[str, str, str | None]:
    """A held object shown at its old placement on a re-entered cell, although it now stands elsewhere."""
    held = held_in_view(client)
    position = next(cell for cell in sorted(mask_positions(senses(client).visible))
                    if cell not in placement_support_cells(held.placement))
    support = WorldObjectSupport(position=position, tile_uuid=client.tiles[position].tile_uuid)
    placement = WorldObjectPlacement.model_validate({**held.placement.model_dump(), 'position': position,
        'tile_uuid': support.tile_uuid, 'covered_supports': (support,), 'removed_bands': ()})
    client.objects[held.item.item_uuid] = replace(held, placement=placement)
    return 'objects', str(held.item.item_uuid), 'placement.position'


def stale_suppression(client: PlayerState) -> tuple[str, str, str | None]:
    """A perceived provider's suppressed cell still on a held object after the cell re-entered view (the world
    has no such suppression)."""
    held = held_in_view(client)
    position = min(placement_support_cells(held.placement) & set(mask_positions(senses(client).visible)))
    provider = uuid4()
    effect = PerceivedSpatialEffect(content_ref=client.content[0].ref, name='Protecting zone', description='',
                                    positions=(position,), area_geometry=SpherePresentationGeometry(center=position,
                                                                                                    radius_feet=5))
    client.senses = replace(senses(client), spatial_effects={**senses(client).spatial_effects, provider: effect})
    row = SpellSuppression(provider_uuid=provider, positions=(position,))
    client.objects[held.item.item_uuid] = replace(held, item=replace(held.item, construction_suppressions=(
        *held.item.construction_suppressions, row)))
    return 'objects', str(held.item.item_uuid), 'item.construction_suppressions'


def stale_effect(client: PlayerState) -> tuple[str, str, str | None]:
    """An effect the client still shows on a visible cell after it ended."""
    position = next(iter(mask_positions(senses(client).visible)))
    identity = uuid4()
    effect = PerceivedSpatialEffect(content_ref=client.content[0].ref, name='Ended zone', description='',
                                    positions=(position,))
    client.senses = replace(senses(client), spatial_effects={**senses(client).spatial_effects, identity: effect})
    return 'effects', str(identity), None


def stale_connector(client: PlayerState) -> tuple[str, str, str | None]:
    """A connector the client holds between two visible cells, which the world does not have."""
    first, second = sorted(mask_positions(senses(client).visible))[:2]
    identity = uuid4()
    client.connectors[identity] = WorldConnectorState(connector_uuid=identity, authored_id='ladder.gone',
        kind=TraversalConnectorKind.LADDER, presentation_key='ladder', endpoints=(first, second),
        support_tile_uuids=(client.tiles[first].tile_uuid, client.tiles[second].tile_uuid),
        endpoint_elevations_feet=(0, 0), movement_cost_feet=5, bidirectional=True, enabled=True,
        provocation_policy=ConnectorProvocationPolicy.DOES_NOT_PROVOKE)
    return 'connectors', str(identity), None


@dataclass(frozen=True)
class Fault:
    name: str
    plant: Callable[[PlayerState], tuple[str, str, str | None]]


FAULTS = (Fault('ghost body', ghost), Fault('drifted hit points', drifted_hit_points),
          Fault('lost body', lost_body), Fault('lost tile', lost_tile), Fault('ghost object', ghost_object),
          Fault('stale effect', stale_effect), Fault('stale connector', stale_connector),
          Fault('object kept after its cell re-entered', kept_object),
          Fault('stale suppression on a re-entered cell', stale_suppression))


@pytest.mark.parametrize('fault', FAULTS, ids=lambda fault: fault.name)
def test_o1_names_a_fault_planted_in_the_client_fold(session, fault):
    runtimes, initializations = initialize_audiences(session, ui_content_manifest())
    seat, initial = next(iter(initializations.items()))
    audience = session.seats[seat]

    def o1(client: PlayerState) -> list[dict]:
        return seat_oracle.differences(seat_oracle.live_view(seat_oracle.live_world(session), audience, client),
                                       seat_oracle.client_view(client))

    # The start record, as worker.start sends it with the seat's admitted content.
    client = reduce_initialization(initial, content_additions=seat_content(runtimes[seat]))
    before = o1(client)
    # On the untouched fold O1 reports at most E1's stale initial light (the startup fold lacks LIGHT_CHANGED).
    assert {seat_oracle.signature(row) for row in before} <= {'tiles:field:resolved_light'}, fault.name
    planted = fault.plant(client)
    assert planted in {(row['category'], row['key'], row.get('field')) for row in o1(client)}, fault.name


def test_o4_names_knowledge_the_seat_was_never_given(session):
    """O4 bounds a seat's whole held state, memory included: a body the seat never perceived, carrying a value
    no record sent, is a leak O4 names, although O1 (current perception only) cannot see it."""
    runtimes, initializations = initialize_audiences(session, ui_content_manifest())
    seat, initial = next(iter(initializations.items()))
    client = reduce_initialization(initial, content_additions=seat_content(runtimes[seat]))
    base = seat_oracle.leaves(seat_oracle.held_view(client))
    assert seat_oracle.knowledge_leaks(base, seat_oracle.leaves(seat_oracle.held_view(client))) == []

    body = enemy(client)
    identity = uuid4()
    client.actors[identity] = replace(body, uuid=identity, last_visual_position=None, temporary_hp=body.temporary_hp + 7)
    leaked = seat_oracle.knowledge_leaks(base, seat_oracle.leaves(seat_oracle.held_view(client)))
    assert ('actors', str(identity), 'body.temporary_hp', str(body.temporary_hp + 7)) in leaked
    current = seat_oracle.differences(seat_oracle.live_view(seat_oracle.live_world(session), session.seats[seat], client),
                                      seat_oracle.client_view(client))
    assert all(row['key'] != str(identity) for row in current)
