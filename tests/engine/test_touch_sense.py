"""Touch (human: "always be able to target next to us ... things we can touch with reach"): every creature feels what
it can touch, within 5 ft, in any light. Those squares are known for movement; a creature there is felt, unseen, so
attacks on it have disadvantage. Objects are felt the same way. Touch does not pierce invisibility or Hide."""

import pytest

from dnd.actions_functional import get_available_actions
from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.conditions import Invisible, unseen_target_disadvantage
from dnd.core.base_block import LightLevel
from dnd.core.modifiers import AdvantageStatus
from dnd.core.gridmap import get_map
from dnd.core.navigation import route_destinations
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from tests.engine.test_xyz_supported_transfers import strong_entity


@pytest.fixture(autouse=True)
def pitch_dark():
    reset_engine_runtime()
    get_map().create_rectangle(0, 0, 6, 3, z=0, default_light=LightLevel.DARKNESS)
    yield
    reset_engine_runtime()


def test_a_creature_in_the_dark_can_step_into_the_squares_it_touches():
    actor = strong_entity('Groper', (2, 1, 0), 'heroes')
    Entity.update_all_entities_senses(max_distance=20)
    destinations = set(route_destinations(actor.senses.paths))
    assert {(1, 1, 0), (3, 1, 0), (2, 0, 0), (3, 2, 0)} <= destinations
    assert (5, 1, 0) not in destinations


def test_a_neighbour_in_the_dark_is_felt_and_attacked_unseen():
    actor = strong_entity('Groper', (2, 1, 0), 'heroes')
    neighbour = strong_entity('Neighbour', (3, 1, 0), 'monsters')
    distant = strong_entity('Distant', (5, 1, 0), 'monsters')
    Entity.update_all_entities_senses(max_distance=20)
    contact = actor.senses.entities.get(neighbour.uuid)
    # Felt, not seen; touch names no special sense on the wire.
    assert contact is not None and not contact.visual and contact.special_senses == ()
    assert distant.uuid not in actor.senses.entities
    targets = {target.target_uuid for row in get_available_actions(actor).entity_actions for target in row.valid_targets}
    assert neighbour.uuid in targets
    # The attack rule: a defender the attacker does not see visually imposes disadvantage.
    modifier = unseen_target_disadvantage(neighbour.uuid, actor.uuid)
    assert modifier is not None and modifier.value is AdvantageStatus.DISADVANTAGE


def test_touch_does_not_find_an_invisible_neighbour():
    actor = strong_entity('Groper', (2, 1, 0), 'heroes')
    neighbour = strong_entity('Unseen', (3, 1, 0), 'monsters')
    neighbour.add_condition(Invisible(source_entity_uuid=neighbour.uuid, target_entity_uuid=neighbour.uuid))
    Entity.update_all_entities_senses(max_distance=20)
    assert neighbour.uuid not in actor.senses.entities


def test_touch_feels_an_object_beside_it_but_not_a_hidden_or_distant_one():
    """Human: objects count too. In the dark a creature feels the unhidden chest beside it (unseen), not a hidden
    one beside it nor one out of reach."""
    actor = strong_entity('Groper', (2, 1, 0), 'heroes')
    chests = {}
    for name, position in (('beside', (3, 1, 0)), ('hidden', (1, 1, 0)), ('distant', (5, 1, 0))):
        chests[name] = build_storage_chest(name, include_loot_all_action=False)
        chests[name].place_on_grid(position)
    chests['hidden'].set_stealth_dc(100)
    Entity.update_all_entities_senses(max_distance=20)
    contact = actor.senses.objects.get(chests['beside'].uuid)
    assert contact is not None and not contact.visual
    assert chests['hidden'].uuid not in actor.senses.objects
    assert chests['distant'].uuid not in actor.senses.objects
