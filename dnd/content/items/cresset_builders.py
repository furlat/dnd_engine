"""A mounted cresset, one real torch, and the source's adjacent receiving floor."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from dnd.blocks.base_item import WorldItem
from dnd.content.items.mounted_props import prepare_mounted_item
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemLocation
from dnd.items.cressets import CressetTorch
from dnd.items.torches import WallTorch


@dataclass(frozen=True, slots=True)
class CressetAssembly:
    holder: WorldItem
    torch: WallTorch


def place_cresset(wall_uuid: UUID, *, lit: bool = False) -> CressetAssembly:
    """Mount the holder on an actual wall and install one removable torch."""
    holder = build_world_prop("environment.furniture.cresset", supported_by_uuid=wall_uuid)
    identity = uuid4()
    torch = WallTorch(uuid=identity, source_entity_uuid=identity,
        item_id="environment.wall_torch", name="Cresset torch", removable=True, holder_uuid=holder.uuid,
        visual_variant_id="cresset_installed_torch",
        very_bright_radius_feet=10, bright_radius_feet=20, dim_radius_feet=20)
    grid = get_map()
    prepared = []
    try:
        mount = prepare_mounted_item(holder, wall_uuid)
        prepared.append(mount)
        receiver = mount.placement.position
        torch_placement = grid.prepare_object_placement(torch.uuid, receiver)
        if torch_placement is None:
            raise ValueError("Cresset torch placement was refused")
        prepared.append(torch_placement)
        composition = CressetTorch(source_entity_uuid=holder.uuid, target_entity_uuid=holder.uuid,
            torch_uuid=torch.uuid, receiving_floor=receiver)
        result = holder.add_condition(composition)
        if result is None or result.canceled or not composition.applied:
            raise ValueError("Cresset torch installation was refused")
        grid.commit_object_sections(tuple(prepared), publish=False)
    except BaseException:
        for token in prepared:
            grid.cancel_object_placement(token, "Cresset placement failed")
        holder_retired = holder.retire()
        torch_retired = (torch is None or BaseBlock.get(torch.uuid) is None or torch.retire())
        if not holder_retired or not torch_retired:
            raise RuntimeError("Cresset placement cleanup was refused")
        raise
    # Accepted placement belongs to the world even if an observer fails.
    for token in prepared:
        token.obj.synchronize_floor_placement(token.placement)
    errors = []
    for publish in (lambda: torch.light() if lit else None,
                    lambda: grid.publish_object_sections(tuple(prepared)),
                    lambda: holder.publish_location_state(ItemLocation.FLOOR)):
        try:
            publish()
        except BaseException as error:
            errors.append(error)
    if errors:
        raise BaseExceptionGroup("Cresset placement publication failed", errors)
    return CressetAssembly(holder, torch)
