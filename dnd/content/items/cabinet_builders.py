"""The finite white-mermaid cabinet: chest, false back, hook, and jug."""

from dataclasses import dataclass

from dnd.content.items.environment_item_builders import build_authored_door, build_control_lever
from dnd.content.items.world_prop_builders import build_searchable_prop
from dnd.core.concealment_types import ConcealedAspect
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemLocation
from dnd.items.cabinet_passages import CabinetPassage
from dnd.items.concealment import install_concealment
from dnd.items.environment import DirectionalDoor
from dnd.items.environment_interactables import ControlLever, StorageChest
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.controls import ControlLink
from dnd.types.physical_access import ContactPassage
from dnd.types.world import CardinalDirection
from dnd.types.world_placement import CARDINAL_DELTAS


@dataclass(frozen=True, slots=True)
class CabinetAssembly:
    body: StorageChest
    back: DirectionalDoor
    hook: ControlLever
    jug: ControlLever


def place_cabinet_passage(position: tuple[int, int], *,
                          back_direction: CardinalDirection = CardinalDirection.EAST,
                          discovery_dc: int = 13) -> CabinetAssembly:
    """One occupied body cell with its back on the far edge and jug at its front.

    The front floor is the jug's coarse hand-contact receiver. The hook is in
    the body cell; an open lid admits hands while the back still blocks walking.
    Callers supply these floor cells, without a room or a new support layer.
    """
    grid = get_map()
    dx, dy = CARDINAL_DELTAS[back_direction]
    front = position[0] - dx, position[1] - dy
    rear = position[0] + dx, position[1] + dy
    tile = grid.get_tile(*position)
    if tile is None or any(grid.get_tile(*cell) is None or grid.get_tile(*cell).height != tile.height
                           for cell in (front, rear)):
        raise ValueError("Cabinet passage requires three coplanar floor cells")
    if grid.get_entities_at(position):
        raise ValueError("Cabinet passage is occupied")
    body = build_searchable_prop("environment.furniture.cabinet", dc=discovery_dc,
        variant=ItemVisualVariantParameters(visual_variant_id="white_mermaid"))
    body.blocks_optics_field = body.blocks_propagation_field = True
    body.contact_passage = ContactPassage.BLOCKED
    back = build_authored_door("environment.door.indoor_door_shabby_plain",
        variant=ItemVisualVariantParameters(display_name="Cabinet back", visual_variant_id="cabinet_false_back"))
    back.closure_clearance_uuid = body.uuid
    hook = build_control_lever(ControlLink(target_item_uuid=back.uuid, target_kind="door"))
    jug = build_control_lever(ControlLink(target_item_uuid=back.uuid, target_kind="door"))
    hook.name, jug.name = "Cabinet hook", "Cabinet jug"
    hook.visual_variant_id, jug.visual_variant_id = "cabinet_hook", "cabinet_jug"
    hook.request_only = jug.request_only = True
    hook.requires_open_container_uuid = body.uuid
    components = (body, back, hook, jug)
    prepared = []
    try:
        install_concealment(back, ConcealedAspect.PRESENCE, discovery_dc)
        for actuator in (hook, jug):
            install_concealment(actuator, ConcealedAspect.PRESENCE, discovery_dc)
        composition = CabinetPassage(source_entity_uuid=body.uuid, target_entity_uuid=body.uuid,
            back_uuid=back.uuid, actuator_uuids=(hook.uuid, jug.uuid))
        applied = body.add_condition(composition)
        if applied is None or applied.canceled or not composition.applied:
            raise ValueError("Cabinet composition was refused")
        for item, cell, boundary in ((body, position, None), (back, position, back_direction),
                                     (hook, position, None), (jug, front, None)):
            token = grid.prepare_object_placement(item.uuid, cell, boundary_direction=boundary,
                orientation=back_direction)
            if token is None:
                raise ValueError("Cabinet placement was refused")
            prepared.append(token)
        grid.commit_object_sections(tuple(prepared), publish=False)
    except BaseException:
        for token in prepared:
            grid.cancel_object_placement(token, "Cabinet placement failed")
        for item in components:
            if BaseBlock.get(item.uuid) is not None and not item.retire():
                raise RuntimeError("Cabinet placement cleanup was refused")
        raise
    # The composition is now committed. Publication failures must retain it.
    for token in prepared:
        token.obj.synchronize_floor_placement(token.placement)
    grid.publish_object_sections(tuple(prepared))
    body.publish_location_state(ItemLocation.FLOOR)
    return CabinetAssembly(body, back, hook, jug)
