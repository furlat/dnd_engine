"""Concentration replacement reserves distinct nearest returns without eviction."""

from uuid import uuid4

import pytest

from dnd.conditions import Concentrating
from dnd.core.base_block import PreparedConditionApplication
from dnd.core.gridmap import get_map
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.runtime_reset import reset_engine_runtime
from dnd.spells.abjuration import BanishedCondition


@pytest.mark.parametrize("z", [0, 2])
def test_two_banished_returns_reserve_destinations_without_displacing_occupants(z):
    reset_engine_runtime(grid_size=(8, 8))
    try:
        game = Game()
        if z:
            get_map().create_rectangle(0, 0, 8, 8, z=z)
        def actor(position):
            result = Entity.create(uuid4(), "Actor", config=EntityConfig(position=position))
            result.compose_entity()
            game.deploy_entity(result, position)
            return result
        caster = actor((1, 1, z))
        first, second = actor((2, 3, z)), actor((3, 2, z))
        first_gone = BanishedCondition(source_entity_uuid=caster.uuid, target_entity_uuid=first.uuid)
        second_gone = BanishedCondition(source_entity_uuid=caster.uuid, target_entity_uuid=second.uuid)
        first.add_condition(first_gone)
        second.add_condition(second_gone)
        occupant_a, occupant_b = actor((2, 3, z)), actor((3, 2, z))
        actor((2, 4, z))
        old = Concentrating(source_entity_uuid=caster.uuid, target_entity_uuid=caster.uuid,
                            spell_name="Banishment")
        caster.add_condition(old)
        old.add_linked_condition(first.uuid, first_gone.uuid)
        old.add_linked_condition(second.uuid, second_gone.uuid)
        incoming = Concentrating(source_entity_uuid=caster.uuid, target_entity_uuid=caster.uuid,
                                 spell_name="New concentration")
        result = caster.prepare_condition_application(incoming)
        assert isinstance(result, PreparedConditionApplication)
        reserved = incoming.prepared_removal_occupancies()
        assert len(reserved) == len(set(reserved)) == 2
        assert not set(reserved) & {(2, 3, z), (3, 2, z)}
        with caster.condition_removal_scope():
            caster.commit_condition_application(result)
            caster.publish_condition_application(result)
        assert first.is_deployed and second.is_deployed
        assert first.position != second.position
        assert first.position[2] == second.position[2] == z
        assert get_map().get_entities_at((2, 3, z)) == {occupant_a.uuid}
        assert get_map().get_entities_at((3, 2, z)) == {occupant_b.uuid}
        assert caster.active_conditions["Concentrating"] is incoming
    finally:
        reset_engine_runtime()
