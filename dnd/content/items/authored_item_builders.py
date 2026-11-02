"""Direct item builders kept separate from the cold definition ledger."""

from types import MappingProxyType
from typing import Callable, Mapping
from uuid import UUID


from dnd.core.item_properties import AdditionalDamage, ArmorPenalties
from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.blocks.equipment import (
    Armor,
    BodyArmor,
    Boots,
    Cloak,
    Gauntlets,
    Helmet,
    Shield,
    Weapon,
)
from dnd.core.modifiers import (
    AdvantageModifier,
)
from dnd.core.events import (
    Range,
    RangeType,
)
from dnd.core.values import ModifiableValue, Channel, Kind, add_modifier
from dnd.content.items.authored_item_definitions import (
    ACOLYTE_GEAR_DEFINITIONS,
    CHEST_DEFINITIONS,
    AUTHORED_WEAPON_DEFINITIONS,
    AUTHORED_WEARABLE_DEFINITIONS,
    STATIC_BLOCKER_DEFINITIONS,
    AuthoredItemDefinition,
    StaticBlockerDefinition,
    WeaponDefinition,
    WearableDefinition,
)
from dnd.items.container_traps import TRAP_DISARM_TOOLKIT_ID, build_trap_disarm_toolkit
from dnd.items.locks import KEY_ID, THIEVES_TOOLS_ID, build_key, build_thieves_tools
from dnd.items.water_fixtures import EMPTY_WATERSKIN_ID, FULL_WATERSKIN_ID, build_waterskin
from dnd.content.items.environment_item_builders import (
    CONTAINER_PROFILES,
    LIQUID_BARREL_PROFILES,
    SOLID_WALL_MATERIALS,
    build_authored_door,
    build_arcane_device,
    build_arcane_machine_gun,
    build_campfire,
    build_container,
    build_continual_light_rod,
    build_cliff_face,
    build_wood_fence,
    build_embankment,
    build_directional_door,
    build_directional_wall,
    build_fireball_cannon,
    build_hearth_fire,
    build_hunting_tapestry,
    build_liquid_barrel,
    build_storage_chest,
    build_solid_wall,
    build_trap_lever,
    build_wall_torch,
    build_wall_candle,
    build_standing_torch,
)
from dnd.content.items.chain_builders import build_chain_body
from dnd.content.items.shaped_wall_builders import SHAPED_WALL_PROFILES, build_shaped_wall
from dnd.content.items.interactive_props import CAGE_COMPONENTS, build_cage_component
from dnd.content.items.door_profiles import DOOR_PROFILES
from dnd.content.items.authored_item_definitions import POWERED_WEARABLE_DEFINITIONS, SpellWearableDefinition
from dnd.core.equipment_types import ArmorType
from dnd.core.item_types import EquippedSourceRequirement
from dnd.core.base_actions import TargetType
from dnd.items.spell_items import SpellGrantingWearable, EmberQuiverActivation
from dnd.spells.transmutation import Longstrider
from dnd.spells.abjuration import Resistance
from dnd.content.items.roster_item_definitions import ROSTER_EMBER_DEFINITIONS, ROSTER_MAUL_DEFINITION, ROSTER_WEAPON_DEFINITIONS, ROSTER_GEAR_DEFINITIONS, ROSTER_CARRIED_DEFINITIONS, ROSTER_INVENTORY_DEFINITIONS
from dnd.content.items.roster_item_definitions import ROSTER_WEAPON_APPEARANCE_DEFINITIONS, ROSTER_WEARABLE_APPEARANCE_DEFINITIONS
from dnd.content.items.roster_item_definitions import ROSTER_SILVER_LONGSWORD_DEFINITION
from dnd.content.items.window_definitions import WINDOW_DEFINITIONS
from dnd.content.items.window_builders import build_window_component
from dnd.content.items.trap_hardware_builders import TRAP_HARDWARE_PROFILES, build_trap_hardware
from dnd.content.items.ground_hardware_builders import GROUND_HARDWARE_PROFILES, build_ground_hardware
from dnd.content.items.world_prop_builders import (
    OPEN_STORAGE_PROP_IDS, WORLD_PROP_PROFILES, build_open_storage_prop, build_world_prop, build_searchable_pile,
)
from dnd.content.items.supplies import CANISTER_CONTENTS, SUPPLIES, build_glass_canister, build_supply
from dnd.content.items.passive_architecture_builders import PASSIVE_ARCHITECTURE_PROFILES, build_passive_architecture
from dnd.extensions.field_focus import build_field_kit
from dnd.items.created_items import build_goodberry
from dnd.items.divine_rewards import build_devotees_mace
from dnd.items.consumables import (
    build_assassin_poison_weapon_coat,
    build_basic_poison_weapon_coat,
    build_concentration_fire_weapon_coat,
    build_fire_weapon_coat,
    build_greater_invisibility_potion,
    build_true_seeing_potion,
    build_haste_potion,
    build_healing_potion,
    build_lightning_weapon_coat,
    build_timed_fire_weapon_coat,
)
from dnd.items.spell_items import (
    build_acid_flask,
    build_fire_bolt_scroll,
    build_fireball_scroll,
    build_hold_person_scroll,
    build_invisibility_scroll,
    build_mage_armor_scroll,
    build_magic_missile_scroll,
    build_spike_growth_scroll,
    build_wand_of_fire,
    build_wand_of_magic_missiles,
)
from dnd.spells.conjuration import build_heroes_feast_object
from dnd.items.torches import build_torch
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.core.modifiers import AdvantageStatus


ItemBuilder = Callable[[UUID, int, ItemVisualVariantParameters | None], BaseItem]


def _fixed_appearance(variant: ItemVisualVariantParameters | None) -> None:
    if variant is not None and (variant.visual_variant_id is not None
            or variant.display_name is not None or variant.face_appearances or variant.wall_base is not None):
        raise ValueError("This item recipe does not admit appearance parameters")


def build_assassin_dagger(source_entity_uuid: UUID) -> Weapon:
    """Materialize the dagger through the shared conditional-property composer."""
    return _build_weapon(AUTHORED_WEAPON_DEFINITIONS["weapon.assassin_dagger"], source_entity_uuid)


def _build_fixed_item(
    definition: AuthoredItemDefinition,
    source_entity_uuid: UUID,
    stack_count: int,
) -> BaseItem:
    if not 1 <= stack_count <= definition.max_stack:
        raise ValueError(
            f"{definition.item_id} stack_count must be between 1 and "
            f"{definition.max_stack}",
        )
    return BaseItem(
        source_entity_uuid=source_entity_uuid,
        item_id=definition.item_id,
        name=definition.name,
        description=definition.description,
        tags=list(definition.tags),
        stack_id=definition.stack_id,
        stack_count=stack_count,
        max_stack=definition.max_stack,
        visual_item_name=definition.visual_item_name,
        visual_variant_id=definition.visual_variant_id,
        equipped_visual_policy=definition.equipped_visual_policy,
    )


def _build_weapon(
    definition: WeaponDefinition,
    source_entity_uuid: UUID,
) -> Weapon:
    packets = definition.additional_damage
    if definition.extra_damage_die is not None and definition.extra_damage_type is not None:
        packets = (AdditionalDamage(definition.extra_damage_die,
            definition.extra_damage_dice_count, definition.extra_damage_type), *packets)
    weapon = Weapon(
        item_properties=definition.item_properties,
        source_entity_uuid=source_entity_uuid,
        item_id=definition.item_id,
        is_magical=definition.is_magical,
        intrinsic_owner_uuid=source_entity_uuid if definition.intrinsic else None,
        is_pickable=not definition.intrinsic,
        name=definition.name,
        description=definition.description,
        tags=list(definition.tags),
        visual_item_name=definition.visual_item_name,
        visual_variant_id=definition.visual_variant_id,
        equipped_visual_policy=definition.equipped_visual_policy,
        damage_dice=definition.damage_die,
        dice_numbers=definition.damage_dice_count,
        damage_type=definition.damage_type,
        properties=list(definition.properties),
        weapon_kind=definition.weapon_kind, material=definition.material,
        usage=definition.usage,
        range=Range(
            type=(
                RangeType.RANGE
                if definition.range_kind == "range"
                else RangeType.REACH
            ),
            normal=definition.normal_range_feet,
            long=definition.long_range_feet,
        ),
        attack_bonus=ModifiableValue(
            source_entity_uuid=source_entity_uuid,
            base=definition.attack_bonus,
            name="Attack Bonus",
        ),
        damage_bonus=ModifiableValue(
            source_entity_uuid=source_entity_uuid,
            base=definition.damage_bonus,
            name="Damage Bonus",
        ),
        extra_damage_dices=[packet.die for packet in packets],
        extra_damage_dices_numbers=[packet.count for packet in packets],
        extra_damage_bonus=[_armor_value(source_entity_uuid, "Extra Damage Bonus", 0) for _packet in packets],
        extra_damage_type=[packet.damage_type for packet in packets],
    )
    if definition.attack_disadvantage:
        add_modifier(weapon.attack_bonus, Channel.SELF_STATIC, Kind.ADVANTAGE, AdvantageModifier(
                source_entity_uuid=source_entity_uuid,
                name="Rusty Blade",
                value=AdvantageStatus.DISADVANTAGE,
            ))
    return weapon


def _armor_value(source_entity_uuid: UUID, name: str, value: int) -> ModifiableValue:
    return ModifiableValue(
        source_entity_uuid=source_entity_uuid,
        base=value,
        name=name,
    )


def _build_wearable(
    definition: WearableDefinition,
    source_entity_uuid: UUID,
) -> Armor | Shield:
    properties = definition.item_properties
    if definition.stealth_disadvantage and not any(isinstance(value, ArmorPenalties) for value in properties):
        properties = (*properties, ArmorPenalties(True, definition.strength_requirement))
    common = {
        "item_properties": properties,
        "source_entity_uuid": source_entity_uuid,
        "item_id": definition.item_id,
        "is_magical": definition.is_magical,
        "intrinsic_owner_uuid": source_entity_uuid if definition.intrinsic else None,
        "is_pickable": not definition.intrinsic,
        "name": definition.name,
        "description": definition.description,
        "tags": list(definition.tags),
        "visual_item_name": definition.visual_item_name,
        "visual_variant_id": definition.visual_variant_id,
        "equipped_visual_policy": definition.equipped_visual_policy,
    }
    if definition.wearable_kind == "shield":
        return Shield(
            **common,
            ac_bonus=_armor_value(
                source_entity_uuid,
                "Shield AC Bonus",
                definition.shield_armor_class_bonus,
            ),
        )
    item_type: type[Armor | BodyArmor | Boots | Cloak | Gauntlets | Helmet]
    if definition.wearable_kind == "boots":
        item_type = Boots
    elif definition.wearable_kind == "gauntlets":
        item_type = Gauntlets
    elif definition.wearable_kind == "helmet":
        item_type = Helmet
    elif definition.wearable_kind == "cloak":
        item_type = Cloak
    elif definition.wearable_kind == "accessory":
        item_type = Armor
    else:
        item_type = BodyArmor
    return item_type(
        **common,
        type=definition.armor_type,
        body_part=definition.body_part,
        ac=_armor_value(
            source_entity_uuid,
            "Armor Class",
            definition.armor_class,
        ),
        max_dex_bonus=_armor_value(
            source_entity_uuid,
            "Max Dex Bonus",
            definition.maximum_dexterity_bonus,
        ),
        strength_requirement=definition.strength_requirement,
        stealth_disadvantage=definition.stealth_disadvantage,
    )


def materialize_item_definition(
    definition: WeaponDefinition | WearableDefinition,
    source_entity_uuid: UUID,
    *, quantity: int = 1,
) -> Weapon | Armor | Shield:
    """Create a physical copy through the same native materializers as named content.

    Pure definition composition does not install another content registry. Named
    definitions remain deliberately dispatched by DIRECT_ITEM_BUILDERS.
    """
    if quantity != 1:
        raise ValueError(f"{definition.item_id} is not a stackable item")
    if isinstance(definition, WeaponDefinition):
        return _build_weapon(definition, source_entity_uuid)
    return _build_wearable(definition, source_entity_uuid)


def _fixed_definition_builder(
    definition: AuthoredItemDefinition,
) -> ItemBuilder:
    def build(source_entity_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        _fixed_appearance(variant)
        return _build_fixed_item(definition, source_entity_uuid, quantity)

    return build


def _weapon_definition_builder(definition: WeaponDefinition) -> ItemBuilder:
    def build(source_entity_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        _fixed_appearance(variant)
        if quantity != 1:
            raise ValueError(f"{definition.item_id} is not a stackable item")
        return materialize_item_definition(definition, source_entity_uuid, quantity=quantity)

    return build


def _wearable_definition_builder(definition: WearableDefinition) -> ItemBuilder:
    def build(source_entity_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        _fixed_appearance(variant)
        if quantity != 1:
            raise ValueError(f"{definition.item_id} is not a stackable item")
        return materialize_item_definition(definition, source_entity_uuid, quantity=quantity)

    return build


def _static_blocker_definition_builder(
    definition: StaticBlockerDefinition,
) -> ItemBuilder:
    def build(source_entity_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        _fixed_appearance(variant)
        if quantity != 1:
            raise ValueError(f"{definition.item_id} is not a stackable item")
        return WorldItem(
            source_entity_uuid=source_entity_uuid,
            item_id=definition.item_id,
            name=definition.name,
            description=definition.description,
            tags=list(definition.tags),
            visual_item_name=definition.visual_item_name,
            visual_variant_id=definition.visual_variant_id,
            equipped_visual_policy=definition.equipped_visual_policy,
            is_pickable=False,
            is_targetable=True,
            health=BaseItem.create_item_health(
                source_entity_uuid,
                definition.hit_points,
            ),
            blocks_movement=definition.blocks_movement,
            blocks_optics_field=definition.blocks_optics,
            blocks_propagation_field=definition.blocks_propagation,
            world_placement_spec=definition.placement_spec,
            destruction_profile=definition.destruction_profile,
        )

    return build


def _single_item_builder(
    item_id: str,
    builder: Callable[[UUID], BaseItem],
) -> ItemBuilder:
    def build(source_entity_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        _fixed_appearance(variant)
        if quantity != 1:
            raise ValueError(f"{item_id} is not a stackable item")
        return builder(source_entity_uuid)

    return build


def _variant_item_builder(item_id: str,
                          builder: Callable[[UUID, ItemVisualVariantParameters | None], BaseItem]) -> ItemBuilder:
    """Adapt a selected constructor in the same direct builder table."""
    def build(source_entity_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        if quantity != 1:
            raise ValueError(f"{item_id} is not a stackable item")
        return builder(source_entity_uuid, variant)
    return build


def _poison_stack_builder(builder: Callable[[UUID], BaseItem]) -> ItemBuilder:
    """Initial finite poison supplies use the item's existing stack lifecycle."""
    def build(source_entity_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        _fixed_appearance(variant)
        item = builder(source_entity_uuid)
        if not 1 <= quantity <= item.max_stack:
            raise ValueError(f"{item.item_id} quantity must be between 1 and {item.max_stack}")
        item.stack_count = quantity
        return item
    return build


def _build_goodberry(source_entity_uuid: UUID, quantity: int = 1,
                     variant: ItemVisualVariantParameters | None = None) -> BaseItem:
    _fixed_appearance(variant)
    if quantity!=1:
        raise ValueError("Individual goodberries retain exact UUIDs")
    return build_goodberry(source_entity_uuid)


def _build_healing_potion(
    source_entity_uuid: UUID,
    quantity: int = 1,
    variant: ItemVisualVariantParameters | None = None,
) -> BaseItem:
    _fixed_appearance(variant)
    return build_healing_potion(
        source_entity_uuid,
        stack_count=quantity,
    )


def _build_directional_wall(_source_entity_uuid: UUID, variant: ItemVisualVariantParameters | None) -> BaseItem:
    return build_directional_wall(variant=variant)


def _build_wood_fence(_source_entity_uuid: UUID, variant: ItemVisualVariantParameters | None) -> BaseItem:
    return build_wood_fence(variant=variant)


def _build_embankment(_source_entity_uuid: UUID) -> BaseItem:
    return build_embankment()


def _build_cliff_face(_source_entity_uuid: UUID) -> BaseItem:
    return build_cliff_face()


def _build_directional_door(_source_entity_uuid: UUID, variant: ItemVisualVariantParameters | None) -> BaseItem:
    return build_directional_door(variant=variant)


def _door_profile_builder(item_id: str) -> ItemBuilder:
    return _variant_item_builder(item_id, lambda source, variant: build_authored_door(
        item_id, source_entity_uuid=source, variant=variant))


def _chest_definition_builder(definition: AuthoredItemDefinition) -> ItemBuilder:
    def build(source_entity_uuid: UUID) -> BaseItem:
        chest = build_storage_chest(definition.name, item_id=definition.item_id,
            source_entity_uuid=source_entity_uuid, include_loot_all_action=True)
        chest.description = definition.description
        chest.tags = list(definition.tags)
        return chest
    return _single_item_builder(definition.item_id, build)


def _container_builder(item_id: str) -> ItemBuilder:
    return _single_item_builder(item_id, lambda source: build_container(item_id, source))


def _trap_hardware_builder(item_id: str) -> ItemBuilder:
    return _single_item_builder(item_id, lambda source: build_trap_hardware(
        item_id, source_entity_uuid=source))


def _ground_hardware_builder(item_id: str) -> ItemBuilder:
    return _single_item_builder(item_id, lambda source: build_ground_hardware(
        item_id, source_entity_uuid=source))


def _world_prop_builder(item_id: str) -> ItemBuilder:
    return _variant_item_builder(item_id, lambda source, variant: build_world_prop(
        item_id, source_entity_uuid=source, variant=variant))


def _glass_canister_builder(contents: str) -> ItemBuilder:
    return _single_item_builder(f"environment.container.glass_canister_{contents}",
        lambda source: build_glass_canister(contents, source_entity_uuid=source))


def _supply_builder(item_id: str) -> ItemBuilder:
    return _single_item_builder(item_id, lambda source: build_supply(item_id, source))


def _liquid_barrel_builder(item_id: str) -> ItemBuilder:
    return _single_item_builder(item_id, lambda source: build_liquid_barrel(item_id, source))


def _build_wall_torch(_source_entity_uuid: UUID) -> BaseItem:
    return build_wall_torch()


def _build_trap_lever(_source_entity_uuid: UUID) -> BaseItem:
    return build_trap_lever()


def _build_storage_chest(_source_entity_uuid: UUID) -> BaseItem:
    return build_storage_chest("Chest", include_loot_all_action=False)


def _build_fireball_cannon(_source_entity_uuid: UUID) -> BaseItem:
    return build_fireball_cannon()


def _window_component_builder(family: str, *, insert: bool) -> ItemBuilder:
    definition = WINDOW_DEFINITIONS[family].insert if insert else WINDOW_DEFINITIONS[family].wall
    assert definition is not None
    return _variant_item_builder(definition.item_id, lambda source, variant: build_window_component(
        family, insert=insert, source_entity_uuid=source, variant=variant))


def _solid_wall_builder(item_id: str) -> ItemBuilder:
    return _variant_item_builder(item_id, lambda source, variant: build_solid_wall(item_id, source, variant=variant))


def _spell_wearable_builder(definition: SpellWearableDefinition) -> ItemBuilder:
    action_type = {
        "action.item.ember_quiver": EmberQuiverActivation,
        "spell.longstrider": Longstrider,
        "spell.resistance": Resistance,
    }[definition.action_id]

    def build(actor_uuid: UUID, quantity: int = 1,
              variant: ItemVisualVariantParameters | None = None) -> BaseItem:
        _fixed_appearance(variant)
        if quantity != 1:
            raise ValueError("A wearable is one physical possession")
        action = action_type(source_entity_uuid=actor_uuid, template=True,
            alt_skip_slot=True, target_type=TargetType.SELF, include_self=True)
        return SpellGrantingWearable(item_id=definition.item_id, source_entity_uuid=actor_uuid,
            name=definition.name, visual_item_name=definition.visual_item_name,
            type=ArmorType.CLOTH, body_part=definition.slot,
            use_requirement=EquippedSourceRequirement(slot=definition.slot),
            use_action_templates=[action], charges=definition.charges, max_charges=definition.charges,
            recharge_on_long_rest=definition.recharge_on_long_rest)
    return build


def _passive_architecture_builder(item_id: str) -> ItemBuilder:
    return _single_item_builder(item_id, lambda source: build_passive_architecture(item_id, source_entity_uuid=source))


DIRECT_ITEM_BUILDERS: Mapping[str, ItemBuilder] = MappingProxyType({
    **{item_id: _single_item_builder(item_id, lambda source, item_id=item_id: build_cage_component(item_id, source))
       for item_id in CAGE_COMPONENTS},
    "environment.wall_chains.human": _single_item_builder(
        "environment.wall_chains.human", lambda source: build_chain_body("human", source)),
    "environment.wall_chains.golem": _single_item_builder(
        "environment.wall_chains.golem", lambda source: build_chain_body("golem", source)),
    **{item_id: _passive_architecture_builder(item_id) for item_id in PASSIVE_ARCHITECTURE_PROFILES},
    ROSTER_SILVER_LONGSWORD_DEFINITION.item_id: _weapon_definition_builder(ROSTER_SILVER_LONGSWORD_DEFINITION),
    **{item_id: _solid_wall_builder(item_id) for item_id in SOLID_WALL_MATERIALS},
    **{item_id: _variant_item_builder(item_id, lambda source, variant, item_id=item_id:
        build_shaped_wall(item_id, source, variant=variant)) for item_id in SHAPED_WALL_PROFILES},
    **{item_id: _weapon_definition_builder(definition) for item_id, definition in ROSTER_WEAPON_APPEARANCE_DEFINITIONS.items()},
    **{item_id: _wearable_definition_builder(definition) for item_id, definition in ROSTER_WEARABLE_APPEARANCE_DEFINITIONS.items()},
    **{item_id: _spell_wearable_builder(definition) for item_id, definition in POWERED_WEARABLE_DEFINITIONS.items()},
    **{p.wall.item_id: _window_component_builder(family, insert=False) for family, p in WINDOW_DEFINITIONS.items()},
    **{p.insert.item_id: _window_component_builder(family, insert=True) for family, p in WINDOW_DEFINITIONS.items() if p.insert is not None},
    **{item_id: _chest_definition_builder(definition) for item_id, definition in CHEST_DEFINITIONS.items()},
    **{item_id: _container_builder(item_id) for item_id in CONTAINER_PROFILES},
    **{item_id: _door_profile_builder(item_id) for item_id in DOOR_PROFILES},
    **{item_id: _trap_hardware_builder(item_id) for item_id in TRAP_HARDWARE_PROFILES},
    **{item_id: _ground_hardware_builder(item_id) for item_id in GROUND_HARDWARE_PROFILES},
    **{item_id: _world_prop_builder(item_id) for item_id in WORLD_PROP_PROFILES},
    **{item_id: _variant_item_builder(item_id, lambda source, variant, item_id=item_id:
        build_open_storage_prop(item_id, source_entity_uuid=source, variant=variant))
       for item_id in OPEN_STORAGE_PROP_IDS},
    "environment.furniture.monster_nest": _single_item_builder("environment.furniture.monster_nest",
        lambda source: build_searchable_pile(source_entity_uuid=source)),
    **{f"environment.container.glass_canister_{contents}": _glass_canister_builder(contents)
        for contents in CANISTER_CONTENTS},
    **{item_id: _supply_builder(item_id) for item_id in SUPPLIES},
    **{item_id: _liquid_barrel_builder(item_id) for item_id in LIQUID_BARREL_PROFILES},
    **{
        item_id: _fixed_definition_builder(definition)
        for item_id, definition in ACOLYTE_GEAR_DEFINITIONS.items()
    },
    **{
        item_id: _weapon_definition_builder(definition)
        for item_id, definition in AUTHORED_WEAPON_DEFINITIONS.items()
    },
    **{item_id: _weapon_definition_builder(definition)
       for item_id, definition in {**ROSTER_WEAPON_DEFINITIONS, **ROSTER_EMBER_DEFINITIONS}.items()},
    **{item_id: _weapon_definition_builder(definition)
       for item_id, definition in ROSTER_CARRIED_DEFINITIONS.items()},
    **{item_id: _wearable_definition_builder(definition)
       for item_id, definition in ROSTER_GEAR_DEFINITIONS.items()},
    **{item_id: _fixed_definition_builder(definition)
       for item_id, definition in ROSTER_INVENTORY_DEFINITIONS.items()},
    ROSTER_MAUL_DEFINITION.item_id: _weapon_definition_builder(ROSTER_MAUL_DEFINITION),
    **{
        item_id: _wearable_definition_builder(definition)
        for item_id, definition in AUTHORED_WEARABLE_DEFINITIONS.items()
    },
    **{
        item_id: _static_blocker_definition_builder(definition)
        for item_id, definition in STATIC_BLOCKER_DEFINITIONS.items()
    },
    "consumable.healing_potion": _build_healing_potion,
    "weapon.devotees_mace": _single_item_builder("weapon.devotees_mace",build_devotees_mace),
    "consumable.goodberry": _build_goodberry,
    "consumable.potion_haste": _single_item_builder(
        "consumable.potion_haste", build_haste_potion,
    ),
    "consumable.potion_greater_invisibility": _single_item_builder(
        "consumable.potion_greater_invisibility",
        build_greater_invisibility_potion,
    ),
    "consumable.potion_true_seeing": _single_item_builder(
        "consumable.potion_true_seeing", build_true_seeing_potion,
    ),
    "consumable.weapon_coat.basic_poison": _poison_stack_builder(build_basic_poison_weapon_coat),
    "consumable.weapon_coat.assassin_poison": _poison_stack_builder(build_assassin_poison_weapon_coat),
    "consumable.weapon_coat.fire": _single_item_builder(
        "consumable.weapon_coat.fire", build_fire_weapon_coat,
    ),
    "consumable.weapon_coat.lightning": _single_item_builder(
        "consumable.weapon_coat.lightning", build_lightning_weapon_coat,
    ),
    "consumable.weapon_coat.concentration_fire": _single_item_builder(
        "consumable.weapon_coat.concentration_fire",
        build_concentration_fire_weapon_coat,
    ),
    "consumable.weapon_coat.timed_fire": _single_item_builder(
        "consumable.weapon_coat.timed_fire", build_timed_fire_weapon_coat,
    ),
    "consumable.acid_flask": _single_item_builder(
        "consumable.acid_flask", build_acid_flask,
    ),
    "spell_item.scroll_fireball": _single_item_builder(
        "spell_item.scroll_fireball", build_fireball_scroll,
    ),
    "spell_item.scroll_magic_missile": _single_item_builder(
        "spell_item.scroll_magic_missile", build_magic_missile_scroll,
    ),
    "spell_item.scroll_hold_person": _single_item_builder(
        "spell_item.scroll_hold_person", build_hold_person_scroll,
    ),
    "spell_item.scroll_mage_armor": _single_item_builder(
        "spell_item.scroll_mage_armor", build_mage_armor_scroll,
    ),
    "spell_item.scroll_spike_growth": _single_item_builder(
        "spell_item.scroll_spike_growth", build_spike_growth_scroll,
    ),
    "spell_item.scroll_invisibility": _single_item_builder(
        "spell_item.scroll_invisibility", build_invisibility_scroll,
    ),
    "spell_item.scroll_fire_bolt": _single_item_builder(
        "spell_item.scroll_fire_bolt", build_fire_bolt_scroll,
    ),
    "spell_item.wand_magic_missiles": _single_item_builder(
        "spell_item.wand_magic_missiles", build_wand_of_magic_missiles,
    ),
    "spell_item.wand_fire": _single_item_builder(
        "spell_item.wand_fire", build_wand_of_fire,
    ),
    "equipment.portable_torch": _single_item_builder(
        "equipment.portable_torch", build_torch,
    ),
    "environment.campfire": _single_item_builder(
        "environment.campfire", build_campfire,
    ),
    "environment.arcane_device": _single_item_builder(
        "environment.arcane_device", build_arcane_device,
    ),
    "environment.arcane_machine_gun": _single_item_builder(
        "environment.arcane_machine_gun", build_arcane_machine_gun,
    ),
    "environment.directional_wall": _variant_item_builder(
        "environment.directional_wall", _build_directional_wall,
    ),
    "environment.cliff_face": _single_item_builder(
        "environment.cliff_face", _build_cliff_face,
    ),
    "environment.embankment": _single_item_builder(
        "environment.embankment", _build_embankment,
    ),
    "environment.wood_fence": _variant_item_builder(
        "environment.wood_fence", _build_wood_fence,
    ),
    "environment.directional_door": _variant_item_builder(
        "environment.directional_door", _build_directional_door,
    ),
    "environment.wall_torch": _single_item_builder(
        "environment.wall_torch", _build_wall_torch,
    ),
    "environment.wall_candle": _single_item_builder("environment.wall_candle", build_wall_candle),
    "environment.standing_torch": _single_item_builder(
        "environment.standing_torch", lambda source: build_standing_torch(source)),
    "environment.hearth_fire": _single_item_builder(
        "environment.hearth_fire", lambda _source: build_hearth_fire(),
    ),
    "gear.continual_light_rod": _single_item_builder("gear.continual_light_rod", build_continual_light_rod),
    "treasure.hunting_tapestry": _single_item_builder("treasure.hunting_tapestry", build_hunting_tapestry),
    EMPTY_WATERSKIN_ID: _single_item_builder(EMPTY_WATERSKIN_ID, lambda source: build_waterskin(source)),
    FULL_WATERSKIN_ID: _single_item_builder(FULL_WATERSKIN_ID, lambda source: build_waterskin(source, full=True)),
    TRAP_DISARM_TOOLKIT_ID: _single_item_builder(TRAP_DISARM_TOOLKIT_ID, build_trap_disarm_toolkit),
    THIEVES_TOOLS_ID: _single_item_builder(THIEVES_TOOLS_ID, build_thieves_tools),
    KEY_ID: _single_item_builder(KEY_ID, build_key),
    "environment.trap_lever": _single_item_builder(
        "environment.trap_lever", _build_trap_lever,
    ),
    "environment.storage_chest": _single_item_builder(
        "environment.storage_chest", _build_storage_chest,
    ),
    "environment.fireball_cannon": _single_item_builder(
        "environment.fireball_cannon", _build_fireball_cannon,
    ),
    "environment.spell_object.heroes_feast": _single_item_builder(
        "environment.spell_object.heroes_feast", build_heroes_feast_object,
    ),
    "gear.field_kit": _single_item_builder(
        "gear.field_kit", build_field_kit,
    ),
})

def build_authored_item(
    item_id: str,
    source_entity_uuid: UUID,
    *,
    quantity: int = 1,
    variant: ItemVisualVariantParameters | None = None,
) -> BaseItem:
    """Construct one migrated item through the sole direct builder table."""
    if item_id in {"consumable.arrow.ember", "consumable.arrow.frost",
                   "consumable.arrow.storm", "consumable.arrow.venom"}:
        raise ValueError(f"Retired ammunition content {item_id!r}; saved possessions must be preserved, not converted")
    try:
        builder = DIRECT_ITEM_BUILDERS[item_id]
    except KeyError as exc:
        raise KeyError(f"unknown migrated item {item_id!r}") from exc
    return builder(source_entity_uuid, quantity, variant)


__all__ = [
    "DIRECT_ITEM_BUILDERS",
    "ItemBuilder",
    "build_authored_item",
    "materialize_item_definition",
]
