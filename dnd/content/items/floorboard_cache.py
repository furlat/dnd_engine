"""Loose Floorboard175 containing a real, retrievable chest."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from dnd.content.items.environment_item_builders import build_storage_chest
from dnd.content.items.world_prop_builders import build_searchable_prop
from dnd.items.environment_interactables import StorageChest


@dataclass(frozen=True, slots=True)
class FloorboardCache:
    cover: StorageChest
    chest: StorageChest


def build_floorboard_cache(*, discovery_dc: int = 13,
                          source_entity_uuid: UUID | None = None) -> FloorboardCache:
    """Populate the chest before placing the cover to publish the whole inventory.

    Search Inside discovers the cache; opening the boards permits retrieving
    the chest. The chest is then an ordinary inventory container. While covered
    it has no world contact, so remembered attacks/actions cannot bypass the lid.
    Breaking the boards spills the chest without destroying its contents.
    """
    owner = source_entity_uuid or uuid4()
    cover = build_searchable_prop("environment.furniture.loose_floorboards",
        dc=discovery_dc, source_entity_uuid=owner)
    chest = build_storage_chest("Hidden chest", include_loot_all_action=True,
        item_id="environment.chest.fantasy_a1", source_entity_uuid=owner, is_pickable=True)
    if not cover.chest_inventory.add_item(chest):
        chest.retire()
        cover.retire()
        raise ValueError("Floorboard cache could not contain its chest")
    return FloorboardCache(cover, chest)
