"""Discovered creature-plus-landing choices reach the ordinary native command."""
import pytest

from dnd.actions_functional import execute_available_action, get_available_actions, get_extra_position_options, register_spell
from dnd.player.choice_projection import project_choices, project_selection_preview
from dnd.actions_functional import preview_available_selection
from dnd.core.events import EventQueue
from dnd.spells.transmutation import Telekinesis
from tests.engine.test_telekinesis_landing import scene as scene


def choice(caster, target, behavior):
    choices = get_available_actions(caster)
    row = next(row for row in choices.entity_actions if row.behavior_id == behavior)
    recipient = next(option for option in row.valid_targets if option.target_uuid == target.uuid)
    return choices, row, recipient


def test_discovered_initial_and_repeat_require_and_pay_for_one_selected_landing(scene):
    caster, target = scene
    target.faction = caster.faction
    register_spell(caster, Telekinesis)
    for behavior, destination in (("spell.telekinesis", (7, 2, 0)), ("action.spell.telekinesis.move", (8, 2, 0))):
        caster.action_economy.reset_all_costs()
        _, row, recipient = choice(caster, target, behavior)
        assert row.position_selection is not None and row.position_selection.kind == "entity_destination"
        cursor = EventQueue.event_cursor()
        options = get_extra_position_options(caster, row, recipient)
        assert destination in options and (20, 2, 0) not in options and caster.position not in options
        assert EventQueue.event_cursor() == cursor
        with pytest.raises(ValueError, match="destination"):
            execute_available_action(caster, row, recipient)
        assert caster.action_economy.actions.normalized_score == 1
        result = execute_available_action(caster, row, recipient, extra_target_positions=[destination])
        assert result is not None and not result.canceled
        assert target.position == destination
        assert caster.action_economy.actions.normalized_score == 0
        assert caster.action_economy.spell_slot_5.normalized_score == 1


def test_discovered_destination_revalidates_after_target_moves(scene):
    caster, target = scene
    target.faction = caster.faction
    register_spell(caster, Telekinesis)
    _, row, recipient = choice(caster, target, "spell.telekinesis")
    destination = (4, 3, 0)
    assert destination in get_extra_position_options(caster, row, recipient)
    target.move((12, 2, 0))
    result = execute_available_action(caster, row, recipient, extra_target_positions=[destination])
    assert result is not None and result.canceled
    assert target.position == (12, 2, 0)
    assert caster.action_economy.actions.normalized_score == 1
    assert caster.action_economy.spell_slot_5.normalized_score == 2


def test_seat_preview_uses_native_landing_options_without_spending(scene):
    caster, target = scene
    target.faction = caster.faction
    register_spell(caster, Telekinesis)
    available, row, recipient = choice(caster, target, 'spell.telekinesis')
    compact = project_choices(available, caster.position)
    public = next(row for row in compact.entity_actions if row.behavior_id == 'spell.telekinesis')
    assert public.position_selection.kind == 'entity_destination'
    cursor = EventQueue.event_cursor()
    for points in ((), ((7, 2, 0), (8, 2, 0)), ((20, 2, 0),)):
        preview = preview_available_selection(caster, row, (recipient,), extra_target_positions=points)
        assert not project_selection_preview(preview).can_confirm
    preview = preview_available_selection(caster, row, (recipient,), extra_target_positions=((7, 2, 0),))
    assert project_selection_preview(preview).can_confirm
    assert EventQueue.event_cursor() == cursor and caster.action_economy.actions.normalized_score == 1
