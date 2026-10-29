"""Digest stamps for re-entry (player schema 16): a record re-entering a seat's perception travels whole only
when its value is not the one the seat holds; otherwise the seat keeps it as it holds it.

Recorded events in, the seat's world updates and client worlds out. A kept record must leave the client exactly
as a whole send would, and the seat's stamps must be restorable from the updates it received.
"""

from dataclasses import replace
from uuid import uuid4

from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.cells import mask_positions
from dnd.core.effect_types import ObservedChangeRef
from dnd.core.events import EventPhase, SpatialChangeEvent, SpatialChangeType, WorldModifiedEvent
from dnd.core.item_types import ItemConcentrationSlot, ItemRemnantState
from dnd.player.audience import PlayerAudience
from dnd.player.capture import CompletedLineage
from dnd.player.facts import PlayerState
from dnd.player.projection import SessionProjection, begin_projection, project_lineage
from dnd.player.reduction import reduce_initialization, reduce_lineage
from dnd.player.stamp_replay import replay_world_stamps
from dnd.player.world_stamps import WorldStamps
from dnd.player.world_columns import unpack_object_rows
from dnd.types.residues import ObjectResidueState
from dnd.types.senses import PerceivedContact
from dnd.types.world import CardinalDirection, LightLevel
from dnd.types.world_placement import BoundaryStructure, BoundaryStructureKind
from dnd.types.materials import Material
from tests.player.test_projection_local_world import initial, item, objective, placed, sensory


def lineages_of(start, events):
    """Each event its own lineage."""
    return tuple(CompletedLineage(generation=start.generation, observer_uuid=start.observer_uuid, root=event,
        events=(event,), objective_rows=(objective(index, event),), start_cursor=index, end_cursor=index + 1,
        audience=start.audience) for index, event in enumerate(events, start=start.end_cursor))


def project(start, lineages, *, stamps=True):
    """The lineages projected: the seat's projection, its initialization, the client world after each, each
    packet's world updates and every update the seat received. Without `stamps` the seat holds none at each
    lineage (a seat restored without them)."""
    session = SessionProjection()
    projection, public = begin_projection(session, start)
    states, packets = [reduce_initialization(public)], []
    received = list(public.world_updates)
    for lineage in lineages:
        if not stamps:
            projection.world_stamps = WorldStamps()
        packet = project_lineage(session, projection, lineage)
        states.append(states[-1] if packet is None else reduce_lineage(states[-1], packet))
        packets.append(packet.world_updates if packet is not None else ())
        received.extend(packets[-1])
    return projection, public, states, packets, received


def walk(start, events):
    """`walk_lineages` of each event as its own lineage."""
    return walk_lineages(start, lineages_of(start, events))


def walk_lineages(start, lineages):
    """The client worlds after each lineage and each packet's world updates. Every client world equals the one a
    seat without stamps (every re-entry whole) holds, and the stamps restored from the updates the seat received
    equal its live ones."""
    projection, public, states, packets, received = project(start, lineages)
    assert states == project(start, lineages, stamps=False)[2]
    assert replay_world_stamps(PlayerState(generation=public.generation, observer_uuid=public.observer_uuid,
        world=public.world, audience=public.audience), received) == projection.world_stamps
    return states, packets


def world(state):
    return state.tiles, state.objects, state.object_members



def kept_cells(update):
    return [(x, y, plane.z) for plane in update.cell_planes
            for x, y in mask_positions(plane.tiles_unchanged)]

def light(observer, cell, level):
    return SpatialChangeEvent.model_validate(dict(source_entity_uuid=observer, use_register=False,
        phase=EventPhase.COMPLETION, change_type=SpatialChangeType.LIGHT_CHANGED, position=cell,
        light_level_map={f"{cell[0]},{cell[1]},{cell[2]}": level.value}), context=PASSIVE_EVENT_REPLAY)


def renamed(observer, obj, name):
    after = obj.model_copy(update={'item': obj.item.model_copy(update={'name': name})})
    return WorldModifiedEvent.model_validate(dict(source_entity_uuid=observer, use_register=False,
        phase=EventPhase.COMPLETION, object_uuid=obj.item.item_uuid, before=obj, after=after),
        context=PASSIVE_EVENT_REPLAY)


def seen(cell):
    return PerceivedContact(position=cell, visual=True, special_senses=())


def box_scene():
    """A box on a cell the seat sees, in its contact."""
    box = placed(item('Box'), (1, 0, 0))
    return box, initial((box,), ((1, 0, 0),), {box.item.item_uuid: seen((1, 0, 0))})


def test_an_unwritten_tile_and_object_reenter_kept_and_leave_the_client_as_a_whole_send():
    box, start = box_scene()
    identity = box.item.item_uuid
    observer = start.observer_uuid
    events = (sensory(observer, visible_cells_removed=[(1, 0, 0)], object_contacts_removed={identity}),
              sensory(observer, visible_cells_added=[(1, 0, 0)], object_contacts_changed={identity: seen((1, 0, 0))}))
    states, packets = walk(start, events)
    update, = packets[1]
    assert kept_cells(update) == [(1, 0, 0)] and not any(plane.tile_columns is not None for plane in update.cell_planes)
    assert update.objects_unchanged == (identity,) and update.objects is None
    assert world(states[2]) == world(states[0])
    # A seat without stamps (restored without them) is sent both whole, as before stamps.
    whole, = project(start, lineages_of(start, events), stamps=False)[3][1]
    assert any(plane.tile_columns is not None for plane in whole.cell_planes) and [row.item_uuid for row in unpack_object_rows(whole.objects)] == [identity]


def test_a_record_written_while_unseen_reenters_whole():
    box, start = box_scene()
    identity = box.item.item_uuid
    observer = start.observer_uuid
    states, packets = walk(start, (
        sensory(observer, visible_cells_removed=[(1, 0, 0)], object_contacts_removed={identity}),
        light(observer, (1, 0, 0), LightLevel.DIM_LIGHT),
        renamed(observer, box, 'Crate'),
        sensory(observer, visible_cells_added=[(1, 0, 0)], object_contacts_changed={identity: seen((1, 0, 0))}),
    ))
    update, = packets[3]
    assert not kept_cells(update) and any(plane.tile_columns is not None for plane in update.cell_planes) and not update.objects_unchanged
    assert [row.item_uuid for row in unpack_object_rows(update.objects)] == [identity]
    assert states[4].tiles[(1, 0, 0)].resolved_light is LightLevel.DIM_LIGHT
    assert states[4].objects[identity].item.name == 'Crate'


def test_a_change_seen_in_view_reenters_whole_and_one_that_leaves_the_value_does_not():
    """A keyed change that alters the record drops its stamp (the seat holds the stamped value with the change); a
    write that leaves the value as stamped keeps it."""
    box, start = box_scene()
    identity = box.item.item_uuid
    observer = start.observer_uuid
    states, packets = walk(start, (
        light(observer, (1, 0, 0), LightLevel.DIM_LIGHT),
        light(observer, (2, 0, 0), LightLevel.BRIGHT_LIGHT),
        sensory(observer, visible_cells_removed=[(1, 0, 0)], object_contacts_removed={identity}),
        sensory(observer, visible_cells_added=[(1, 0, 0)], object_contacts_changed={identity: seen((1, 0, 0))}),
    ))
    update, = packets[3]
    assert any(plane.tile_columns is not None for plane in update.cell_planes) and not kept_cells(update)
    assert update.objects_unchanged == (identity,)
    assert world(states[4]) == world(states[2])


def test_a_change_seen_in_view_then_undone_unseen_reenters_whole():
    """The seat holds the changed value: the record written back to its stamped value is not what the seat has."""
    box, start = box_scene()
    identity = box.item.item_uuid
    observer = start.observer_uuid
    states, packets = walk(start, (
        light(observer, (1, 0, 0), LightLevel.DIM_LIGHT),
        sensory(observer, visible_cells_removed=[(1, 0, 0)], object_contacts_removed={identity}),
        light(observer, (1, 0, 0), LightLevel.BRIGHT_LIGHT),
        sensory(observer, visible_cells_added=[(1, 0, 0)], object_contacts_changed={identity: seen((1, 0, 0))}),
    ))
    update, = packets[3]
    assert any(plane.tile_columns is not None for plane in update.cell_planes) and not kept_cells(update)
    assert states[4].tiles[(1, 0, 0)].resolved_light is LightLevel.BRIGHT_LIGHT


def test_a_write_published_late_never_vouches_for_the_record():
    """A version folded before the seat is told of it (an observed source, published at its member's sensory
    child): a keyed change of another field in between leaves the seat without the earlier write, and the record
    re-enters whole."""
    start = initial((), ((1, 0, 0),), {})
    observer = start.observer_uuid
    cost = SpatialChangeEvent.model_validate(dict(source_entity_uuid=observer, use_register=False,
        phase=EventPhase.COMPLETION, change_type=SpatialChangeType.TILE_CHANGED, position=(1, 0, 0),
        tile_walking_cost=5), context=PASSIVE_EVENT_REPLAY)
    dim = light(observer, (1, 0, 0), LightLevel.DIM_LIGHT)
    child = sensory(observer, visible_cells_removed=[(1, 0, 0)]).model_copy(update={'observed_changes': (
        ObservedChangeRef(source_event_uuid=cost.uuid, source_index=2, field='paths', owner_uuid=observer),),
        'parent_lineage': dim.lineage_uuid, 'parent_event': dim.uuid})
    dim = dim.model_copy(update={'children_lineages': [child.lineage_uuid]})
    back = sensory(observer, visible_cells_added=[(1, 0, 0)])
    lineages = (CompletedLineage(generation=start.generation, observer_uuid=observer, root=dim, events=(dim, child),
                    objective_rows=(objective(2, cost), objective(3, dim), objective(4, child)), start_cursor=2,
                    end_cursor=5, observed_sources=(cost,)),
                CompletedLineage(generation=start.generation, observer_uuid=observer, root=back, events=(back,),
                    objective_rows=(objective(5, back),), start_cursor=5, end_cursor=6))
    states, packets = walk_lineages(start, lineages)
    update, = packets[1]
    assert any(plane.tile_columns is not None for plane in update.cell_planes) and not kept_cells(update)
    assert states[2].tiles[(1, 0, 0)].walking_cost == 5


def test_a_record_written_and_written_back_unseen_reenters_unchanged():
    """The digest is of the value, not its history: a seat learns nothing of writes it did not see."""
    box, start = box_scene()
    identity = box.item.item_uuid
    observer = start.observer_uuid
    crate = box.model_copy(update={'item': box.item.model_copy(update={'name': 'Crate'})})
    states, packets = walk(start, (
        sensory(observer, visible_cells_removed=[(1, 0, 0)], object_contacts_removed={identity}),
        light(observer, (1, 0, 0), LightLevel.DIM_LIGHT),
        renamed(observer, box, 'Crate'),
        light(observer, (1, 0, 0), LightLevel.BRIGHT_LIGHT),
        renamed(observer, crate, 'Box'),
        sensory(observer, visible_cells_added=[(1, 0, 0)], object_contacts_changed={identity: seen((1, 0, 0))}),
    ))
    update, = packets[5]
    assert not any(plane.tile_columns is not None for plane in update.cell_planes) and kept_cells(update) == [(1, 0, 0)]
    assert update.objects_unchanged == (identity,) and update.objects is None
    assert world(states[6]) == world(states[0])


def test_an_object_the_client_dropped_unobserved_travels_whole_when_seen_again():
    box, start = box_scene()
    identity = box.item.item_uuid
    observer = start.observer_uuid
    states, packets = walk(start, (
        sensory(observer, visible_cells_removed=[(1, 0, 0)], object_contacts_removed={identity}),
        # The cell re-enters with the box out of contact: the client drops what it held there.
        sensory(observer, visible_cells_added=[(1, 0, 0)]),
        sensory(observer, object_contacts_changed={identity: seen((1, 0, 0))}),
    ))
    assert identity not in states[2].objects
    update, = packets[2]
    assert [row.item_uuid for row in unpack_object_rows(update.objects)] == [identity] and not update.objects_unchanged
    assert states[3].objects[identity] == states[0].objects[identity]


def test_other_observing_members_need_the_object_whole():
    """An object row's members are exact: the box comes back seen by the seat's other member, not the first."""
    box, start = box_scene()
    identity, first, second = box.item.item_uuid, start.observer_uuid, uuid4()
    member = sensory(second, initial=True, observer_position=(8, 0, 0), observer_position_changed=True,
        sense_modes_changed=True, sense_modes=[], passive_perception_changed=True, passive_perception=10,
        visual_access_changed=True, visual_access=1)
    events = (*(event for _, event in start.admitted), member)
    start = replace(start, end_cursor=len(events), objective_rows=tuple(objective(i, e) for i, e in enumerate(events)),
        admitted=tuple(enumerate(events)), world_interval=replace(start.world_interval, events=tuple(enumerate(events))),
        audience=PlayerAudience(controlled=(first,), observers=(first, second)))
    states, packets = walk(start, (
        sensory(first, visible_cells_removed=[(1, 0, 0)], object_contacts_removed={identity}),
        sensory(second, visible_cells_added=[(1, 0, 0)], object_contacts_changed={identity: seen((1, 0, 0))}),
    ))
    assert states[0].object_members[identity] == 0b01
    update, = packets[1]
    assert [row.item_uuid for row in unpack_object_rows(update.objects)] == [identity] and not update.objects_unchanged
    assert states[2].object_members[identity] == 0b10


def test_a_face_newly_seen_or_a_view_disclosed_field_needs_the_object_whole():
    """A face the seat's last row did not show needs its residues; a concentration slot (mapped to the seat's
    disclosed lineages as the update is emitted) always travels. A remnant is compared as disclosed."""
    soot = ObjectResidueState(condition_uuid=uuid4(), residue_id='test.soot', description='Soot',
                              faces=(CardinalDirection.EAST,))
    wall = placed(item('Wall').model_copy(update={'boundary_structure': BoundaryStructure(
        structure=BoundaryStructureKind.WALL, material=Material.STONE, blocked_channels=()),
        'surface_residues': (soot,)}), (1, 0, 0), direction=CardinalDirection.EAST)
    ruin = placed(item('Ruin').model_copy(update={'remnant_state': ItemRemnantState(door_open=True)}), (4, 0, 0))
    altar = placed(item('Altar').model_copy(update={'concentration_slots': (ItemConcentrationSlot(
        slot_uuid=ruin.item.item_uuid, cast_lineage_uuid=wall.item.item_uuid, spell_name='Light'),)}), (5, 0, 0))
    walls, ruins, altars = wall.item.item_uuid, ruin.item.item_uuid, altar.item.item_uuid
    start = initial((wall, ruin, altar), ((1, 0, 0), (4, 0, 0), (5, 0, 0)), {ruins: seen((4, 0, 0)), altars: seen((5, 0, 0))})
    observer = start.observer_uuid
    states, packets = walk(start, (
        sensory(observer, visible_cells_removed=[(1, 0, 0), (4, 0, 0), (5, 0, 0)], object_contacts_removed={ruins, altars}),
        # The wall comes back through its east face, which the seat's last row of it did not show.
        sensory(observer, visible_cells_added=[(2, 0, 0), (4, 0, 0), (5, 0, 0)],
                object_contacts_changed={ruins: seen((4, 0, 0)), altars: seen((5, 0, 0))}),
    ))
    update, = packets[1]
    # The remnant names no attachment the seat lacks: it is as the seat holds it.
    assert {row.item_uuid for row in unpack_object_rows(update.objects)} == {walls, altars}
    assert update.objects_unchanged == (ruins,)
    assert states[2].objects[walls].item.surface_residues == (soot,)
