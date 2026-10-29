"""Until M5 qualifies spells, stacked maps cannot silently execute flat effects."""
from dnd.actions_functional import get_available_actions, register_spell, preview_available_selection
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.evocation import FireBolt
from tests.manual.spell_regression_support import create_spell_regression_actor


def test_multilevel_restriction_is_shared_by_discovery_preview_and_execution():
    reset_engine_runtime()
    try:
        grid = get_map()
        grid.create_rectangle(0,0,4,2,z=0)
        caster = create_spell_regression_actor('Caster',(0,0,0),'heroes')
        enemy = create_spell_regression_actor('Enemy',(2,0,0),'monsters')
        register_spell(caster, FireBolt)
        Entity.update_all_entities_senses(max_distance=20)
        row = next(row for row in get_available_actions(caster).all_actions if row.behavior_id=='spell.fire_bolt')
        target = next(target for target in row.valid_targets if target.target_uuid==enemy.uuid)
        assert preview_available_selection(caster,row,(target,)).can_confirm
        grid.set_tile(3,1,2)
        assert not any(row.valid_targets for row in get_available_actions(caster).all_actions
                       if row.behavior_id=='spell.fire_bolt')
        preview = preview_available_selection(caster,row,(target,))
        assert not preview.can_confirm and 'multiple support heights' in preview.reason
        health, actions = enemy.get_normal_hp(), caster.action_economy.actions.normalized_score
        result = FireBolt(source_entity_uuid=caster.uuid,target_entity_uuid=enemy.uuid).apply()
        assert result is not None and result.canceled
        assert enemy.get_normal_hp() == health
        assert caster.action_economy.actions.normalized_score == actions
    finally:
        reset_engine_runtime()
