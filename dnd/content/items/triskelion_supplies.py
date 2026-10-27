"""Ordinary supplies, paired dog accessories and portable glass canisters."""

from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem
from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.core.concealment_types import ConcealedAspect
from dnd.items.concealment import install_concealment
from dnd.items.environment_interactables import StorageChest
from dnd.types.materials import Material


# name, description, pounds, gold value. These supplies add no spell effects.
SUPPLIES = MappingProxyType({
    "gear.grain_alcohol": ("Grain alcohol", "An ordinary measure of grain alcohol.", 0.1, 0),
    "gear.witch_hazel": ("Witch hazel", "An ordinary measure of witch hazel.", 0.1, 0),
    "gear.cotton": ("Cotton", "A small bundle of cotton.", 0.05, 0),
    "treasure.moonstone": ("Moonstone", "A moonstone worth 75 gold pieces.", 0.01, 75),
    "gear.dog_bowls_pair": ("Pair of dog bowls", "Two ceramic feeding bowls, carried as one pair.", 2.0, 0),
    "gear.rawhides_pair": ("Pair of rawhides", "Two rolled rawhides, carried as one pair.", 0.5, 0),
    "gear.dog_brushes_pair": ("Pair of dog brushes", "Two rough wooden brushes, carried as one pair.", 0.5, 0),
})
CANISTER_CONTENTS = MappingProxyType({
    "grain_alcohol": "gear.grain_alcohol",
    "witch_hazel": "gear.witch_hazel",
    "cotton": "gear.cotton",
})


def build_supply(item_id: str, source_entity_uuid: UUID) -> BaseItem:
    name, description, weight, value = SUPPLIES[item_id]
    return BaseItem(source_entity_uuid=source_entity_uuid, item_id=item_id, name=name,
        description=description, weight=weight, value=value, tags=["supply"],
        visual_item_name=name)


def build_glass_canister(contents: str, *, source_entity_uuid: UUID | None = None,
                          include_moonstone: bool = False) -> StorageChest:
    """One source vessel with a real lid, real fill and optional concealed treasure."""
    if contents not in CANISTER_CONTENTS or (include_moonstone and contents != "cotton"):
        raise ValueError("Canisters hold grain alcohol, witch hazel or cotton; cotton may hide a moonstone")
    source = source_entity_uuid or uuid4()
    name = f"Glass canister of {contents.replace('_', ' ')}"
    body = build_storage_chest(name, include_loot_all_action=True,
        item_id=f"environment.container.glass_canister_{contents}", source_entity_uuid=source,
        material=Material.GLASS, hit_points=2,
        description="A small glass canister with a removable lid.", tags=("container", "glass"),
        is_pickable=True, fill_looks=(contents, contents, "empty"),
        fill_item_ids=frozenset({CANISTER_CONTENTS[contents]}))
    body.weight = .25
    body.visual_item_name = "Glass canister"
    # The two equal filled looks deliberately require no unprovided partial art.
    if not body.chest_inventory.add_item(build_supply(CANISTER_CONTENTS[contents], body.uuid)):
        raise ValueError("Canister cannot accept its authored supply")
    if include_moonstone:
        if not body.chest_inventory.add_item(build_supply("treasure.moonstone", body.uuid)):
            raise ValueError("Cotton canister cannot accept its authored treasure")
        install_concealment(body, ConcealedAspect.CONTENTS, 13)
    return body
