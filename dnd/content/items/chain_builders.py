"""Two finite chain hardware profiles on their measured redwood wall receiver."""

from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem, UsableItem
from dnd.content.items.mounted_props import prepare_mounted_item
from dnd.content.items.object_defenses import OBJECT_ARMOR_CLASS_BY_MATERIAL
from dnd.core.base_block import BaseBlock
from dnd.core.creature_types import Size
from dnd.core.gridmap import get_map
from dnd.items.wall_chains import BindChains, ChainFixture, ReleaseChains
from dnd.types.materials import Material
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec


# Mechanical admission is authored gameplay, not a claim that reference clay fits all actors.
CHAIN_SIZES = {"human": frozenset({Size.SMALL, Size.MEDIUM}), "golem": frozenset({Size.LARGE})}


def build_chain_body(profile: str, source_entity_uuid: UUID, *, wall_uuid: UUID | None = None) -> UsableItem:
    if profile not in CHAIN_SIZES:
        raise ValueError("Select the human or golem chain hardware")
    identity = uuid4()
    return UsableItem(uuid=identity, source_entity_uuid=source_entity_uuid,
        item_id=f"environment.wall_chains.{profile}", name=f"Wall chains ({profile} cuffs)",
        description="Mounted iron chains. An adjacent creature can bind or release one prisoner.",
        visual_item_name="Wall chains", visual_variant_id=f"{profile}_matching_idle",
        is_pickable=False, is_targetable=True, tags=[Material.METAL.value, "restraint"],
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.METAL],
        health=BaseItem.create_item_health(identity, 10), supported_by_uuid=wall_uuid,
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=False, vertical_extent_steps=2),
        use_action_templates=[BindChains(source_entity_uuid=identity, template=True),
            ReleaseChains(source_entity_uuid=identity, template=True)])


def place_wall_chains(wall_uuid: UUID, *, profile: str = "human") -> UsableItem:
    """Admit the exact wall and floor before installing the reusable fixture."""
    item = build_chain_body(profile, uuid4(), wall_uuid=wall_uuid)
    prepared = None
    try:
        prepared = prepare_mounted_item(item, wall_uuid)
        fixture = ChainFixture(source_entity_uuid=item.uuid, target_entity_uuid=item.uuid,
            receiving_cell=prepared.placement.position, receiving_height=prepared.placement.base_height_steps,
            allowed_sizes=CHAIN_SIZES[profile], profile=profile, child_removal_policy="none")
        result = item.add_condition(fixture)
        if result is None or result.canceled or not fixture.applied:
            raise ValueError("Chain fixture installation was refused")
        if not get_map().validate_prepared_object_placement(prepared):
            raise ValueError("Chain mount changed during installation")
    except BaseException:
        if prepared is not None:
            get_map().cancel_object_placement(prepared, "Chain mounting rejected")
        if BaseBlock.get(item.uuid) is item and not item.retire():
            raise RuntimeError("Rejected chain mounting could not be retired")
        raise
    get_map().commit_object_placement(prepared)
    return item
