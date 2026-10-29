"""Tutorial tests for runtime identity and registries."""

from uuid import UUID, uuid4

from dnd.core.base_block import BaseBlock
from dnd.core.base_object import BaseObject
from dnd.core.gridmap import GridMap, get_map
from dnd.core.values import ModifiableValue
from dnd.entity import Entity, EntityConfig
from tests.manual.runtime_fixture_support import compose_and_deploy


class TutorialMarker(BaseObject):
    """Concrete marker object used to demonstrate registry behavior."""


class TutorialToken(BaseObject):
    """Second concrete object used to demonstrate typed lookup."""


def reset_identity_state() -> None:
    """Clear the global runtime indexes touched by these identity examples."""
    GridMap.reset()
    BaseObject._registry.clear()
    ModifiableValue._registry.clear()
    BaseBlock._registry.clear()
    Entity._entity_registry.clear()


def test_first_runtime_object_prints_inspection_output(capsys) -> None:
    """The first manual example prints the runtime identity it creates."""
    reset_identity_state()

    source_id = uuid4()
    marker = TutorialMarker(source_entity_uuid=source_id, name="door marker")

    source_state = "stored" if marker.source_entity_uuid == source_id else "missing"
    lookup_state = (
        "same live object"
        if TutorialMarker.get(marker.uuid) is marker
        else "different object"
    )

    inspection_lines = [
        f"created object: {marker.name}",
        f"uuid type: {type(marker.uuid).__name__}",
        f"source relationship: {source_state}",
        f"lookup result: {lookup_state}",
        f"registry entries: {len(BaseObject._registry)}",
    ]

    print("\n".join(inspection_lines))

    expected_lines = [
        "created object: door marker",
        "uuid type: UUID",
        "source relationship: stored",
        "lookup result: same live object",
        "registry entries: 1",
    ]
    assert isinstance(marker.uuid, UUID)
    assert inspection_lines == expected_lines
    assert capsys.readouterr().out.splitlines() == expected_lines


def test_registered_object_prints_lookup_contract(capsys) -> None:
    """A tutorial object prints successful and rejected typed lookup."""
    reset_identity_state()
    source_id = uuid4()

    marker = TutorialMarker(
        source_entity_uuid=source_id,
        name="door marker",
    )

    lookup_state = (
        "same live object"
        if TutorialMarker.get(marker.uuid) is marker
        else "different object"
    )

    other_marker_type = TutorialToken(source_entity_uuid=source_id)
    try:
        TutorialMarker.get(other_marker_type.uuid)
    except ValueError as exc:
        assert "is not a TutorialMarker" in str(exc)
        wrong_type_state = "rejected TutorialToken UUID"
        wrong_type_actual = str(exc).rsplit(", but ", 1)[-1]
    else:
        raise AssertionError("TutorialMarker accepted the wrong registry type")

    readout_lines = [
        f"marker lookup: {lookup_state}",
        f"marker name: {marker.name}",
        f"source stored: {marker.source_entity_uuid == source_id}",
        f"wrong-family lookup: {wrong_type_state}",
        f"wrong-family actual: {wrong_type_actual}",
    ]

    print("\n".join(readout_lines))

    expected_lines = [
        "marker lookup: same live object",
        "marker name: door marker",
        "source stored: True",
        "wrong-family lookup: rejected TutorialToken UUID",
        "wrong-family actual: TutorialToken",
    ]
    assert TutorialMarker.get(marker.uuid) is marker
    assert readout_lines == expected_lines
    assert capsys.readouterr().out.splitlines() == expected_lines


def test_pending_object_prints_publication_states(capsys) -> None:
    """A pending tutorial object prints when registry lookup can see it."""
    reset_identity_state()
    source_id = uuid4()

    pending_marker = TutorialMarker(
        source_entity_uuid=source_id,
        name="pending door marker",
        use_register=False,
    )

    before_publish_found = TutorialMarker.get(pending_marker.uuid) is not None

    pending_marker.add_to_register()
    after_publish_found = TutorialMarker.get(pending_marker.uuid) is pending_marker

    pending_marker.remove_from_register()
    after_remove_found = TutorialMarker.get(pending_marker.uuid) is not None

    readout_lines = [
        f"object: {pending_marker.name}",
        f"before publish: found={before_publish_found}, use_register=False",
        f"after publish: found={after_publish_found}, use_register=True",
        f"after remove: found={after_remove_found}, use_register={pending_marker.use_register}",
        f"registry entries: {len(BaseObject._registry)}",
    ]

    print("\n".join(readout_lines))

    expected_lines = [
        "object: pending door marker",
        "before publish: found=False, use_register=False",
        "after publish: found=True, use_register=True",
        "after remove: found=False, use_register=False",
        "registry entries: 0",
    ]
    assert readout_lines == expected_lines
    assert TutorialMarker.get(pending_marker.uuid) is None
    assert capsys.readouterr().out.splitlines() == expected_lines


def test_registry_families_print_separate_lookup_surfaces(capsys) -> None:
    """Objects, values, and blocks print their separate lookup families."""
    reset_identity_state()
    source_id = uuid4()

    value = ModifiableValue(source_entity_uuid=source_id, name="tutorial value")
    block = BaseBlock(source_entity_uuid=source_id, name="tutorial block")

    readout_lines = [
        f"value family lookup: {ModifiableValue.get(value.uuid).name}",
        f"root object lookup for value: {BaseObject.get(value.uuid)}",
        f"block family lookup: {BaseBlock.get(block.uuid).name}",
        f"value lookup for block uuid: {ModifiableValue.get(block.uuid)}",
        (
            "registry sizes: "
            f"values={len(ModifiableValue._registry)}, "
            f"blocks={len(BaseBlock._registry)}, "
            f"root={len(BaseObject._registry)}"
        ),
    ]

    print("\n".join(readout_lines))

    expected_lines = [
        "value family lookup: tutorial value",
        "root object lookup for value: None",
        "block family lookup: tutorial block",
        "value lookup for block uuid: None",
        "registry sizes: values=1, blocks=1, root=0",
    ]
    assert ModifiableValue.get(value.uuid) is value
    assert BaseObject.get(value.uuid) is None

    assert BaseBlock.get(block.uuid) is block
    assert ModifiableValue.get(block.uuid) is None
    assert readout_lines == expected_lines
    assert capsys.readouterr().out.splitlines() == expected_lines


def test_entity_creation_prints_actor_position_and_map_lookup(capsys) -> None:
    """Entity creation prints actor, block, position, and map lookup surfaces."""
    reset_identity_state()
    hero_id = uuid4()

    get_map().create_rectangle(0, 0, 6, 7, z=0)

    hero = compose_and_deploy(Entity.create(
        source_entity_uuid=hero_id,
        name="Hero",
        config=EntityConfig(position=(2, 3, 0)),
    ))

    creation_lines = [
        f"created actor: {hero.name} at {hero.position}",
        f"entity lookup: {Entity.get(hero_id) is hero}",
        f"block lookup: {BaseBlock.get(hero_id) is hero}",
        f"position index count: {len(get_map().get_entities_at((2, 3, 0)))}",
        f"map position: {get_map().get_entity_position(hero_id)}",
    ]

    print("\n".join(creation_lines))

    expected_creation_lines = [
        "created actor: Hero at (2, 3, 0)",
        "entity lookup: True",
        "block lookup: True",
        "position index count: 1",
        "map position: (2, 3, 0)",
    ]
    assert hero.uuid == hero_id
    assert Entity.get(hero_id) is hero
    assert BaseBlock.get(hero_id) is hero
    assert hero.uuid in get_map().get_entities_at((2, 3, 0))
    assert get_map().get_entity_position(hero_id) == (2, 3, 0)
    assert creation_lines == expected_creation_lines

    Entity.update_entity_position(hero, (4, 5, 0))

    movement_lines = [
        f"moved actor: {hero.name} to {hero.position}",
        f"senses position: {hero.senses.position}",
        f"old cell contains hero: {hero.uuid in get_map().get_entities_at((2, 3, 0))}",
        f"new cell contains hero: {hero.uuid in get_map().get_entities_at((4, 5, 0))}",
        f"map position: {get_map().get_entity_position(hero_id)}",
    ]

    print("\n".join(movement_lines))

    expected_movement_lines = [
        "moved actor: Hero to (4, 5, 0)",
        "senses position: (4, 5, 0)",
        "old cell contains hero: False",
        "new cell contains hero: True",
        "map position: (4, 5, 0)",
    ]
    assert hero.position == (4, 5, 0)
    assert hero.senses.position == (4, 5, 0)
    assert hero.uuid not in get_map().get_entities_at((2, 3, 0))
    assert hero.uuid in get_map().get_entities_at((4, 5, 0))
    assert get_map().get_entity_position(hero_id) == (4, 5, 0)
    assert movement_lines == expected_movement_lines
    assert capsys.readouterr().out.splitlines() == (
        expected_creation_lines + expected_movement_lines
    )


def test_value_registry_lookup_prints_owned_transient_and_missing(capsys) -> None:
    """Value registry lookup prints owned, transient and missing records."""
    reset_identity_state()
    source_id = uuid4()

    owned = ModifiableValue(source_entity_uuid=source_id, name="owned")
    transient = ModifiableValue(source_entity_uuid=source_id, name="transient", use_register=False)
    missing_id = uuid4()

    readout_lines = [
        f"owned lookup: {ModifiableValue.get(owned.uuid) is owned}",
        f"transient lookup: {ModifiableValue.get(transient.uuid)}",
        f"missing lookup: {ModifiableValue.get(missing_id)}",
    ]
    print("\n".join(readout_lines))

    expected_lines = [
        "owned lookup: True",
        "transient lookup: None",
        "missing lookup: None",
    ]
    assert readout_lines == expected_lines
    assert capsys.readouterr().out.splitlines() == expected_lines
