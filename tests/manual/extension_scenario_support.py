"""Test-only actors and scenes for extension behavior regressions."""

from dnd.blocks.base_item import UsableItem
from dnd.core.base_actions import AvailableActionInfo
from dnd.entity import Entity
from dnd.extensions.field_focus import (
    DeployFieldFocus,
    build_field_kit,
)
from dnd.game import Game
from dnd.monsters.bestiary import create_goblin as _create_goblin


def create_goblin(*args, **kwargs) -> Entity:
    """Create and explicitly deploy one goblin in the prepared test world."""
    entity = _create_goblin(*args, **kwargs)
    entity.compose_entity()
    Game().deploy_entity(entity, entity.position)
    return entity


def create_field_medic(
    name: str = "Field Medic",
    position: tuple[int, int] = (1, 1, 0),
    faction: str = "heroes",
) -> Entity:
    medic = create_goblin(name=name, position=position, faction=faction)
    medic.register_action(
        DeployFieldFocus(source_entity_uuid=medic.uuid, template=True),
    )
    medic.loot_item(
        build_field_kit(medic.uuid),
    )
    return medic


def create_field_training_scene() -> tuple[Entity, Entity, UsableItem]:
    medic = create_field_medic()
    ally = create_goblin(name="Field Ally", position=(2, 1, 0), faction="heroes")
    floor_kit = build_field_kit(medic.uuid)
    floor_kit.place_on_grid((1, 2, 0))
    Entity.update_all_entities_senses(max_distance=20)
    return medic, ally, floor_kit


def find_action_info(actions, template_name: str) -> AvailableActionInfo:
    for action_info in actions.all_actions:
        if action_info.template_name == template_name:
            return action_info
    raise AssertionError(f"{template_name} was not discovered")


def find_item_action(
    actions,
    action_name: str,
    item_uuid,
) -> AvailableActionInfo:
    return find_action_info(actions, f"{action_name}__item_{item_uuid}")


def inventory_item_named(entity: Entity, name: str) -> UsableItem:
    for item in entity.inventory.items.values():
        if item.name == name:
            assert isinstance(item, UsableItem)
            return item
    raise AssertionError(f"{entity.name} does not carry {name}")
