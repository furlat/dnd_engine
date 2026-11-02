"""The finite white-mermaid cabinet: chest, false back, hook, and jug."""

from dnd.types.position import WorldPosition
from dataclasses import dataclass
from uuid import uuid4

from dnd.content.items.environment_item_builders import build_authored_door, build_control_lever
from dnd.content.items.world_prop_builders import build_searchable_prop
from dnd.core.concealment_types import ConcealedAspect
from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorSwing, ItemLocation
from dnd.core.creature_types import Size
from dnd.core.traversal_connectors import ApertureTraversal, ConnectorProvocationPolicy, TraversalConnectorDefinition, TraversalConnectorKind
from dnd.items.cabinet_passages import CabinetPassage
from dnd.items.concealment import install_concealment
from dnd.items.environment import DirectionalDoor
from dnd.items.environment_interactables import ControlLever, StorageChest
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.controls import ControlLink
from dnd.types.physical_access import ContactPassage
from dnd.types.world import CardinalDirection, MovementMode, WorldEdgeChannel
from dnd.types.world_placement import CARDINAL_DELTAS


@dataclass(frozen=True, slots=True)
class CabinetAssembly:
    body: StorageChest
    back: DirectionalDoor
    hook: ControlLever
    jug: ControlLever


def place_cabinet_passage(position: WorldPosition, *,
                          back_direction: CardinalDirection = CardinalDirection.EAST,
                          discovery_dc: int = 13) -> CabinetAssembly:
    """One occupied body cell with its back on the far edge and jug at its front.

    The front floor is the jug's coarse hand-contact receiver. The hook is in
    the body cell; an open lid admits hands while the back still blocks walking.
    Callers supply these floor cells, without a room or a new support layer.
    """
    grid = get_map()
    dx, dy = CARDINAL_DELTAS[back_direction]
    front = position[0] - dx, position[1] - dy, position[2]
    rear = position[0] + dx, position[1] + dy, position[2]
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
    back = build_authored_door("environment.door.indoor_door_shabby_plain", architecture=False,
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
            back_uuid=back.uuid, actuator_uuids=(hook.uuid, jug.uuid), front_required=True,
            removed_look="white_mermaid_secret_removed")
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


@dataclass(frozen=True, slots=True)
class WardrobeAssembly:
    body: StorageChest
    back: DirectionalDoor
    hook: ControlLever


def place_wardrobe_passage(position: WorldPosition, *,
                           back_direction: CardinalDirection = CardinalDirection.NORTH,
                           discovery_dc: int = 13) -> WardrobeAssembly:
    """Independent fronts and hidden back; both must open for a Small passage.

    Source's .542-cell width admits the existing Small coarse aperture policy.
    The .126H floor/.131H sill are a sub-step threshold on three H0 receivers,
    not a raised playable floor. Full-scale source geometry retains those values.
    """
    grid = get_map()
    dx, dy = CARDINAL_DELTAS[back_direction]
    front, rear = (position[0] - dx, position[1] - dy, position[2]), (position[0] + dx, position[1] + dy, position[2])
    tile = grid.get_tile(*position)
    if tile is None or any((other := grid.get_tile(*cell)) is None or other.height != tile.height
            or other.get_movement_cost(MovementMode.WALKING) <= 0 or grid.get_entities_at(cell)
            or any(other.get_center_object_bands()) for cell in (front, position, rear)):
        raise ValueError("Wardrobe requires three clear coplanar walking receivers")
    body = build_searchable_prop("environment.furniture.wardrobe", dc=discovery_dc)
    body.visual_variant_id = "wardrobe116.back_closed"
    body.blocks_optics_field = body.blocks_propagation_field = True
    body.contact_passage = ContactPassage.BLOCKED
    back = build_authored_door("environment.door.wardrobe116.back", source_entity_uuid=body.uuid,
        swing=DoorSwing.INWARD, architecture=False)
    back.open_blocked_channels = (WorldEdgeChannel.MOVEMENT,)
    back.closure_clearance_uuid = body.uuid
    hook = build_control_lever(ControlLink(target_item_uuid=back.uuid, target_kind="door"))
    hook.name, hook.visual_variant_id = "Wardrobe hook", "wardrobe116.hook"
    hook.request_only = True
    hook.requires_open_container_uuid = body.uuid
    prepared = []
    try:
        install_concealment(back, ConcealedAspect.PRESENCE, discovery_dc)
        install_concealment(hook, ConcealedAspect.PRESENCE, discovery_dc)
        composition = CabinetPassage(source_entity_uuid=body.uuid, target_entity_uuid=body.uuid,
            back_uuid=back.uuid, actuator_uuids=(hook.uuid,), front_required=True,
            closed_look="wardrobe116.back_closed", passage_look="wardrobe116.back_open",
            removed_look="wardrobe116.back_removed")
        result = body.add_condition(composition)
        if result is None or result.canceled or not composition.applied:
            raise ValueError("Wardrobe assembly was refused")
        for item, boundary in ((body, None), (back, back_direction), (hook, None)):
            token = grid.prepare_object_placement(item.uuid, position, boundary_direction=boundary,
                orientation=back_direction)
            if token is None:
                raise ValueError("Wardrobe placement was refused")
            prepared.append(token)
        definition = TraversalConnectorDefinition(authored_id=f"connector.wardrobe.{uuid4().hex}",
            kind=TraversalConnectorKind.PASSAGE, presentation_key="authored.wardrobe116.passage",
            endpoint_positions=(position, rear), movement_cost_feet=0,
            aperture=ApertureTraversal(frame_uuid=back.uuid, maximum_size=Size.SMALL, requires_open=True),
            enabled=True, bidirectional=True, provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
        grid.commit_object_sections(tuple(prepared), connector_definitions=(definition,),
            clear_receivers=(front, position, rear))
    except BaseException:
        if grid.get_object_placement(body.uuid) is not None:
            raise
        for token in prepared:
            grid.cancel_object_placement(token, "Wardrobe placement rejected")
        for item in (body, back, hook):
            if BaseBlock.get(item.uuid) is item and not item.retire():
                raise RuntimeError("Rejected wardrobe component could not retire")
        raise
    for token in prepared:
        token.obj.synchronize_floor_placement(token.placement)
    return WardrobeAssembly(body, back, hook)
