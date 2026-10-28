"""A seat composes its members' observations once per settlement, as a function of their snapshots alone
(plan §3.1, §3.2): the incremental composition always equals the cold one."""

from copy import deepcopy
from uuid import UUID

import pytest

from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.content.identities import ContentDefinitionKind, ContentRef
from dnd.core.events import EventPhase, SensoryUpdateEvent
from dnd.core.sensory_fold import reduce_senses_snapshot
from dnd.player.audience import (
    AudienceComposition, AudiencePerception, ComposedContact, ComposedEffect, PlayerAudience, apply_settlement, composed_view,
)
from tests.sensory_planes import value_at
from dnd.types.senses import PerceivedContact, PerceivedLightSource, PerceivedSpatialEffect
from dnd.types.world import LightLevel
from tests.sensory_planes import cells, packed_cells


FIRST, SECOND, SUBJECT, EFFECT = (UUID(int=value) for value in (1, 2, 3, 4))
AUDIENCE = PlayerAudience((FIRST, SECOND), (FIRST, SECOND))


def delta(observer, *, initial=False, **values):
    values = packed_cells(values)
    if initial:
        values = dict(observer_position=(0, 0, 0), observer_position_changed=True,
            sense_modes_changed=True, sense_modes=[], passive_perception_changed=True,
            passive_perception=10, visual_access_changed=True, visual_access=1, **values)
    return SensoryUpdateEvent.model_validate(dict(observer_uuid=observer,
        source_entity_uuid=observer, initial=initial, use_register=False,
        phase=EventPhase.COMPLETION, **values), context=PASSIVE_EVENT_REPLAY)


def effect(positions, *, apparent=True, revision=1, **values):
    return PerceivedSpatialEffect(content_ref=ContentRef(pack_id='test.pack',
        definition_kind=ContentDefinitionKind.CONDITION, content_id='test.shared',
        content_version=1, definition_contract_hash='0'*64), name='Shared', description='',
        positions=positions, owner_revision=revision, apparent_presence=apparent, **values)


def check(rows):
    """Fold saved observations, a settlement per row (one observation or several), and compare the owned
    composition with the cold one: each member's snapshot folded on its own, then composed."""
    members = {}
    current = AudienceComposition()
    history = []
    changes = []
    for value in rows:
        settlement = value if isinstance(value, list) else [value]
        events = [SensoryUpdateEvent.model_validate_json(row.model_dump_json(), context=PASSIVE_EVENT_REPLAY)
                  for row in settlement]
        for event in events:
            members[event.observer_uuid] = reduce_senses_snapshot(event.observer_uuid, members.get(event.observer_uuid),
                                                                   event)
        public = AudiencePerception(dict(members))
        changes.append(apply_settlement(current, AUDIENCE, FIRST, events))
        assert current.perception == public
        assert current.view == composed_view(public, FIRST)
        history.append((public, deepcopy(public)))
    for retained, expected in history:
        assert retained == expected
    return current, changes


def test_shared_light_contact_ties_and_member_reset_keep_other_evidence():
    visual = PerceivedContact(position=(0, 0, 0), visual=True)
    distant = PerceivedContact(position=(4, 0, 0), visual=False)
    current, _ = check([
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)], seen_cells_added=[(0, 0, 0), (9, 0, 0)],
            effective_light_levels_changed={(0, 0, 0): LightLevel.DIM_LIGHT.value},
            hazardous_cells_changed={(0, 0, 0): False}, entity_contacts_changed={SUBJECT: visual}),
        delta(SECOND, initial=True, visible_cells_added=[(0, 0, 0)], seen_cells_added=[(0, 0, 0)],
            effective_light_levels_changed={(0, 0, 0): LightLevel.BRIGHT_LIGHT.value},
            hazardous_cells_changed={(0, 0, 0): True}, entity_contacts_changed={SUBJECT: distant}),
    ])
    # A visual holder's contact is shown before a member's later, non-visual one (no sighting order).
    assert current.view.entities[SUBJECT] == visual
    current, _ = check([
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)], seen_cells_added=[(0, 0, 0), (9, 0, 0)],
            effective_light_levels_changed={(0, 0, 0): LightLevel.DIM_LIGHT.value},
            hazardous_cells_changed={(0, 0, 0): False}, entity_contacts_changed={SUBJECT: visual}),
        delta(SECOND, initial=True, visible_cells_added=[(0, 0, 0)], seen_cells_added=[(0, 0, 0)],
            effective_light_levels_changed={(0, 0, 0): LightLevel.BRIGHT_LIGHT.value},
            hazardous_cells_changed={(0, 0, 0): True}, entity_contacts_changed={SUBJECT: distant}),
        delta(FIRST, effective_light_levels_changed={(0, 0, 0): LightLevel.BRIGHT_LIGHT.value}),
        delta(FIRST, initial=True, visible_cells_added=[(2, 0, 0)], seen_cells_added=[(2, 0, 0)]),
    ])
    assert value_at(current.view.hazardous_cells, (0, 0, 0)) == 1
    assert current.view.entities[SUBJECT] == distant
    assert cells(current.view.visible) == {(0, 0, 0), (2, 0, 0)}


def test_owner_handover_matches_the_cold_composition():
    """A cell's composed light follows its brightest member as members change and leave."""
    dim, bright = LightLevel.DIM_LIGHT.value, LightLevel.BRIGHT_LIGHT.value
    current, _ = check([
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0), (1, 0, 0)],
            effective_light_levels_changed={(0, 0, 0): dim, (1, 0, 0): dim}),
        delta(SECOND, initial=True, visible_cells_added=[(0, 0, 0), (1, 0, 0)],
            effective_light_levels_changed={(0, 0, 0): bright, (1, 0, 0): bright}),
        delta(FIRST, effective_light_levels_changed={(0, 0, 0): LightLevel.DARKNESS.value}),
        delta(SECOND, visible_cells_removed=[(0, 0, 0)]),
        delta(FIRST, visible_cells_removed=[(1, 0, 0)]),
        delta(SECOND, initial=True, visible_cells_added=[(0, 0, 0)], effective_light_levels_changed={(0, 0, 0): dim}),
    ])
    assert cells(current.view.visible) == {(0, 0, 0)}


def test_hazards_follow_owners_and_a_moving_member_match_the_cold_composition():
    """A hazard changes no cell's owner; a member's view can move past every cell the seat held."""
    dim, bright = LightLevel.DIM_LIGHT.value, LightLevel.BRIGHT_LIGHT.value
    current, _ = check([
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0), (1, 0, 0)],
            effective_light_levels_changed={(0, 0, 0): dim, (1, 0, 0): dim},
            hazardous_cells_changed={(0, 0, 0): False, (1, 0, 0): False}),
        delta(SECOND, initial=True, visible_cells_added=[(1, 0, 0)],
            effective_light_levels_changed={(1, 0, 0): bright}, hazardous_cells_changed={(1, 0, 0): False}),
        delta(FIRST, hazardous_cells_changed={(0, 0, 0): True, (1, 0, 0): True}),
        delta(SECOND, hazardous_cells_changed={(1, 0, 0): True}),
        delta(FIRST, visible_cells_removed=[(0, 0, 0), (1, 0, 0)], visible_cells_added=[(8, 3, 0), (9, 3, 0)],
            effective_light_levels_changed={(8, 3, 0): dim, (9, 3, 0): bright},
            hazardous_cells_changed={(8, 3, 0): True, (9, 3, 0): False}),
        delta(FIRST, hazardous_cells_changed={(9, 3, 0): True}),
    ])
    assert cells(current.view.visible) == {(1, 0, 0), (8, 3, 0), (9, 3, 0)}
    assert {position: value_at(current.view.hazardous_cells, position) for position in ((1, 0, 0), (8, 3, 0), (9, 3, 0))} == {
        (1, 0, 0): 1, (8, 3, 0): 1, (9, 3, 0): 1}


def test_an_effect_is_composed_from_what_its_members_see_now():
    """Only the visible part of each member's row is composed: a cell the member remembers but no longer sees is
    not shown, wherever another member looks; a found concealed effect leaves with its finder's removal."""
    current, changes = check([
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)],
            spatial_effects_changed={EFFECT: effect(((0, 0, 0), (1, 0, 0)))}),
        delta(SECOND, initial=True, visible_cells_added=[(1, 0, 0)]),
    ])
    assert current.view.spatial_effects[EFFECT].positions == ((0, 0, 0),)
    assert changes[0].effects[EFFECT][1] == ComposedEffect(effect(((0, 0, 0),)), frozenset({FIRST}))
    current, changes = check([
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)],
            spatial_effects_changed={EFFECT: effect(((0, 0, 0),), apparent=False)}),
        delta(SECOND, initial=True, visible_cells_added=[(0, 0, 0)]),
        delta(FIRST, spatial_effects_removed={EFFECT}),
    ])
    assert EFFECT not in current.view.spatial_effects
    assert changes[2].effects[EFFECT][1] is None and changes[2].retired == {EFFECT: frozenset({(0, 0, 0)})}


def test_effect_union_reset_and_reappearance_keep_compatible_values():
    current, _ = check([
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)],
            spatial_effects_changed={EFFECT: effect(((0, 0, 0),), anchor_position=(0, 0, 0))}),
        delta(SECOND, initial=True, visible_cells_added=[(1, 0, 0)],
            spatial_effects_changed={EFFECT: effect(((1, 0, 0),), anchor_position=(0, 0, 0))}),
        delta(SECOND, initial=True, visible_cells_added=[(1, 0, 0)]),
        delta(FIRST, spatial_effects_changed={EFFECT: effect(((0, 0, 0), (2, 0, 0)), revision=2)}),
        delta(SECOND, visible_cells_added=[(2, 0, 0)],
            spatial_effects_changed={EFFECT: effect(((1, 0, 0), (2, 0, 0)), revision=2)}),
    ])
    assert current.view.spatial_effects[EFFECT].positions == ((0, 0, 0), (1, 0, 0), (2, 0, 0))
    assert current.view.spatial_effects[EFFECT].owner_revision == 2


def test_a_settlement_composes_once_and_equals_its_members_folded_one_by_one():
    """One composition per settlement: the members' observations folded together give the view they give one
    by one, and the change names each record once, its member bits after the whole settlement."""
    visual = PerceivedContact(position=(0, 0, 0), visual=True)
    rows = [delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)], entity_contacts_changed={SUBJECT: visual}),
            delta(SECOND, initial=True, visible_cells_added=[(0, 0, 0)], entity_contacts_changed={SUBJECT: visual})]
    together, changes = check([rows])
    one_by_one, _ = check(rows)
    assert together.view == one_by_one.view
    (before, after), = changes[0].entities.values()
    assert before is None and after is not None and after.members == {FIRST, SECOND}
    assert changes[0].initial and cells(changes[0].visible_added) == {(0, 0, 0)}


@pytest.mark.parametrize('contact_kind', ['entity', 'object'])
@pytest.mark.parametrize('removal', ['observer_removal', 'event_only'])
def test_settlement_contact_handover_preserves_its_original_before_value(contact_kind, removal):
    visual = PerceivedContact(position=(0, 0, 0), visual=True)
    distant = PerceivedContact(position=(4, 0, 0), visual=False)
    updated = PerceivedContact(position=(2, 0, 0), visual=True)
    changed_field = 'entity_contacts_changed' if contact_kind == 'entity' else 'object_contacts_changed'
    removed_field = 'entity_contacts_removed' if contact_kind == 'entity' else 'object_contacts_removed'
    current, _ = check([[
        delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)], **{changed_field: {SUBJECT: visual}}),
        delta(SECOND, initial=True, visible_cells_added=[(4, 0, 0)], **{changed_field: {SUBJECT: distant}}),
    ]])
    expected_members = deepcopy(current.perception.members)
    events = [delta(SECOND, visible_cells_added=[(2, 0, 0)], **{changed_field: {SUBJECT: updated}})]
    if removal == 'observer_removal':
        audience, anchor, removed = PlayerAudience((SECOND,), (SECOND,)), SECOND, (FIRST,)
        del expected_members[FIRST]
    else:
        audience, anchor, removed = AUDIENCE, FIRST, ()
        events.insert(0, delta(FIRST, **{removed_field: {SUBJECT}}))
    for event in events:
        expected_members[event.observer_uuid] = reduce_senses_snapshot(
            event.observer_uuid, expected_members[event.observer_uuid], event)

    change = apply_settlement(current, audience, anchor, events, removed=removed)
    contacts = change.entities if contact_kind == 'entity' else change.objects
    expected_pair = (ComposedContact(visual, frozenset({FIRST, SECOND})),
                     ComposedContact(updated, frozenset({SECOND})))
    assert contacts == {SUBJECT: expected_pair}
    expected = AudiencePerception(expected_members)
    assert current.perception == expected
    assert current.view == composed_view(expected, anchor)

    # A later settlement removes the last holder. The already returned before
    # and after values must keep their original contacts and member sets.
    retained = deepcopy(change)
    later = delta(SECOND, **{removed_field: {SUBJECT}})
    apply_settlement(current, audience, anchor, [later])
    expected_members[SECOND] = reduce_senses_snapshot(SECOND, expected_members[SECOND], later)
    assert current.view == composed_view(AudiencePerception(expected_members), anchor)
    assert change == retained
    assert contacts == {SUBJECT: expected_pair}


def test_rejected_delta_does_not_mutate():
    current = AudienceComposition()
    apply_settlement(current, AUDIENCE, FIRST, [delta(FIRST, initial=True, visible_cells_added=[(0, 0, 0)],
        seen_cells_added=[(0, 0, 0)])])
    before = deepcopy(current)
    with pytest.raises(ValueError):
        # A delta for a member without its initial state is rejected by the shared reducer.
        apply_settlement(current, AUDIENCE, FIRST, [delta(SECOND, visible_cells_added=[(2, 0, 0)])])
    assert current == before
    apply_settlement(current, AUDIENCE, FIRST, [delta(FIRST, seen_cells_added=[(2, 0, 0)])])
    # The server keeps no seen cells: the client folds them (plan §3.2).
    assert cells(current.view.seen) == set()


@pytest.mark.parametrize('contact_kind', ['entity', 'object'])
@pytest.mark.parametrize('reverse_order', [False, True])
@pytest.mark.parametrize('first_visual', [False, True])
def test_contact_choice_prefers_sight_then_lower_observer_uuid(contact_kind, reverse_order, first_visual):
    first = PerceivedContact(position=(0, 0, 0), visual=first_visual)
    second = PerceivedContact(position=(4, 0, 0), visual=True)
    changed_field = 'entity_contacts_changed' if contact_kind == 'entity' else 'object_contacts_changed'
    rows = [delta(FIRST, initial=True, **{changed_field: {SUBJECT: first}}),
            delta(SECOND, initial=True, **{changed_field: {SUBJECT: second}})]
    current, changes = check([rows[::-1] if reverse_order else rows])
    contacts = current.view.entities if contact_kind == 'entity' else current.view.objects
    changed = changes[0].entities if contact_kind == 'entity' else changes[0].objects
    expected = first if first_visual else second
    assert contacts == {SUBJECT: expected}
    assert changed == {SUBJECT: (None, ComposedContact(expected, frozenset({FIRST, SECOND})))}


@pytest.mark.parametrize('contact_kind', ['entity', 'object'])
def test_equal_initial_contact_refresh_keeps_members_and_later_handover(contact_kind):
    first = PerceivedContact(position=(0, 0, 0), visual=True)
    second = PerceivedContact(position=(4, 0, 0), visual=False)
    updated = PerceivedContact(position=(2, 0, 0), visual=True)
    changed_field = 'entity_contacts_changed' if contact_kind == 'entity' else 'object_contacts_changed'
    removed_field = 'entity_contacts_removed' if contact_kind == 'entity' else 'object_contacts_removed'
    current, changes = check([
        [delta(FIRST, initial=True, **{changed_field: {SUBJECT: first}}),
         delta(SECOND, initial=True, **{changed_field: {SUBJECT: second}})],
        delta(FIRST, initial=True, **{changed_field: {SUBJECT: first}, removed_field: {SUBJECT}}),
        [delta(SECOND, **{changed_field: {SUBJECT: updated}}), delta(FIRST, initial=True)],
    ])
    unchanged = changes[1].entities if contact_kind == 'entity' else changes[1].objects
    handover = changes[2].entities if contact_kind == 'entity' else changes[2].objects
    contacts = current.view.entities if contact_kind == 'entity' else current.view.objects
    assert unchanged == {}
    assert handover == {SUBJECT: (ComposedContact(first, frozenset({FIRST, SECOND})),
                                 ComposedContact(updated, frozenset({SECOND})))}
    assert contacts == {SUBJECT: updated}


@pytest.mark.parametrize('contact_kind', ['entity', 'object'])
def test_initial_refresh_composes_preloaded_members_without_a_prior_view(contact_kind):
    contact = PerceivedContact(position=(0, 0, 0), visual=True)
    changed_field = 'entity_contacts_changed' if contact_kind == 'entity' else 'object_contacts_changed'
    reset = delta(FIRST, initial=True, **{changed_field: {SUBJECT: contact}})
    held = reduce_senses_snapshot(FIRST, None, reset)
    current = AudienceComposition(perception=AudiencePerception({FIRST: held}))
    # The first observation creates a view before the preloaded member resets.
    # The whole settlement nevertheless began without a composed view.
    events = [delta(SECOND, initial=True), reset]
    apply_settlement(current, AUDIENCE, FIRST, events)
    contacts = current.view.entities if contact_kind == 'entity' else current.view.objects
    assert contacts == {SUBJECT: contact}
    assert current.view == composed_view(current.perception, FIRST)


@pytest.mark.parametrize('case', ['last_source', 'older_source', 'last_removal', 'repeated_reset'])
def test_initial_light_resets_keep_existing_revision_results(case):
    old = PerceivedLightSource(source_uuid=EFFECT, revision=1, position=(0, 0, 0),
        base_height_steps=0, bright_radius_feet=10, dim_radius_feet=10, very_bright_radius_feet=0)
    moved = old.model_copy(update={'revision': 2, 'position': (2, 0, 0)})
    first = ({'light_sources_changed': {EFFECT: moved}}
        if case in ('last_source', 'repeated_reset') else {'light_sources_removed': {EFFECT: 3}})
    second = ({'light_sources_changed': {EFFECT: old}} if case == 'older_source' else
              {'light_sources_removed': {EFFECT: 3}} if case == 'repeated_reset' else {})
    current = AudienceComposition()
    apply_settlement(current, AUDIENCE, FIRST,
        [delta(FIRST, initial=True, **first), delta(SECOND, initial=True, **second)])
    resets = (FIRST, SECOND, FIRST) if case == 'repeated_reset' else (FIRST,)
    apply_settlement(current, AUDIENCE, FIRST, [delta(member, initial=True) for member in resets])
    assert current.view.light_sources == ({EFFECT: old} if case == 'older_source' else {})
    # Preserve the existing initial-reset boundary: it does not erase a composed
    # removal when no member or visible source still names that identity.
    assert current.view.light_source_removals == (
        {EFFECT: 3} if case in ('last_removal', 'repeated_reset') else {})


def test_first_view_includes_preloaded_other_members_light_sources():
    light = PerceivedLightSource(source_uuid=EFFECT, revision=1, position=(0, 0, 0),
        base_height_steps=0, bright_radius_feet=10, dim_radius_feet=10, very_bright_radius_feet=0)
    held = reduce_senses_snapshot(FIRST, None, delta(FIRST, initial=True, light_sources_changed={EFFECT: light}))
    current = AudienceComposition(perception=AudiencePerception({FIRST: held}))
    apply_settlement(current, AUDIENCE, FIRST, [delta(SECOND, initial=True)])
    assert current.view.light_sources == {EFFECT: light}
    assert current.view == composed_view(current.perception, FIRST)


def test_multi_floor_settlement_uses_final_member_values_and_survives_empty_audience():
    ground, upper = (0, 0, 0), (0, 0, 2)
    current, _ = check([
        [delta(FIRST, initial=True, visible_cells_added=[ground, upper],
               effective_light_levels_changed={ground: 1, upper: 1}),
         delta(SECOND, initial=True, visible_cells_added=[ground, upper],
               effective_light_levels_changed={ground: 2, upper: 2})],
        [delta(FIRST, effective_light_levels_changed={ground: 2, upper: 2}),
         delta(SECOND, hazardous_cells_changed={ground: True, upper: True}),
         delta(FIRST, hazardous_cells_changed={ground: True}),
         delta(SECOND, visible_cells_removed=[upper])],
        [delta(FIRST, hazardous_cells_changed={ground: False, upper: True})],
    ])
    assert value_at(current.view.hazardous_cells, ground) == 0
    assert value_at(current.view.hazardous_cells, upper) == 1
    apply_settlement(current, AUDIENCE, FIRST, (), removed=(FIRST, SECOND))
    assert cells(current.view.visible) == set()
    apply_settlement(current, AUDIENCE, FIRST, [delta(SECOND, initial=True, visible_cells_added=[upper])])
    assert cells(current.view.visible) == {upper}
    assert current.view == composed_view(current.perception, FIRST)
