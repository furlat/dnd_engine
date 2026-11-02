"""Fixed windows composed of ordinary items and a state-checked passage."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.glass import place_glass_shards
from dnd.spatial.area_conditions import AreaCondition
from dnd.items.environment import DirectionalDoor
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.content.items.wall_appearances import checked_boundary_variant
from dnd.content.items.window_definitions import WINDOW_DEFINITIONS, WindowDefinition
from dnd.content.items.object_defenses import OBJECT_ARMOR_CLASS_BY_MATERIAL
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorSwing, ItemDestructionProfile, ItemIntegrity
from dnd.core.traversal_connectors import (
    ApertureTraversal, ConnectorProvocationPolicy, TraversalConnectorDefinition,
    TraversalConnectorKind,
)
from dnd.types.physical_access import ContactPassage
from dnd.types.position import WorldPosition
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from dnd.types.world_placement import BoundaryStructure, BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec


def build_window_component(
    family: str, *, insert: bool = False, source_entity_uuid: UUID,
    supported_by_uuid: UUID | None = None, destroyed: bool = False,
    variant: ItemVisualVariantParameters | None = None,
) -> WorldItem | DirectionalDoor:
    profile = WINDOW_DEFINITIONS[family]
    definition = profile.insert if insert else profile.wall
    if definition is None:
        raise ValueError(f"{family} has no insert")
    selected = checked_boundary_variant(definition.item_id,
        profile.insert_visual_variants if insert else profile.wall_visual_variants, variant, bases=not insert)
    material = profile.insert_material if insert else profile.wall_material
    armor_class = profile.insert_armor_class if insert else profile.wall_armor_class
    channels = profile.insert_blocked_channels if insert else (WorldEdgeChannel.MOVEMENT,)
    arguments = dict(
        source_entity_uuid=source_entity_uuid, supported_by_uuid=supported_by_uuid,
        contact_height_offset_feet=profile.insert_contact_height_feet if insert else 0,
        item_id=definition.item_id, name=selected.display_name or definition.name, description=definition.description,
        visual_item_name=definition.visual_item_name or (definition.name if selected.display_name is not None else None),
        visual_variant_id=selected.visual_variant_id or definition.visual_variant_id,
        wall_base=selected.wall_base, face_appearances=selected.face_appearances,
        tags=list(definition.tags), is_pickable=False, is_targetable=True, architecture=True,
        include_in_adjacent_senses_objects=True,
        armor_class=(armor_class if armor_class is not None
                     else OBJECT_ARMOR_CLASS_BY_MATERIAL[material]),
        health=BaseItem.create_item_health(source_entity_uuid,
            profile.insert_hit_points if insert else profile.wall_hit_points),
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY,
            occupies_bands=not insert, vertical_extent_steps=profile.height_steps),
        boundary_structure=BoundaryStructure(structure=BoundaryStructureKind.WALL,
            material=material, blocked_channels=channels,
            contact_passage=profile.insert_contact if insert else ContactPassage.HAND_AND_LIGHT_WEAPONS),
        destruction_profile=ItemDestructionProfile(
            name=f"Broken {definition.name.lower()}",
            description="Broken fragments remain without obstructing the passage.",
            placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY,
                occupies_bands=False, vertical_extent_steps=1),
            boundary_structure=BoundaryStructure(structure=BoundaryStructureKind.WALL,
                material=material, blocked_channels=(), contact_passage=ContactPassage.CLEAR)),
        integrity=ItemIntegrity.DESTROYED if destroyed else ItemIntegrity.INTACT,
    )
    if insert and profile.hinged:
        arguments.pop("boundary_structure")
        return DirectionalDoor(**arguments, material=material, blocked_channels=channels,
            closed_contact_passage=profile.insert_contact, swing=DoorSwing.INWARD)
    return WorldItem(**arguments)


@dataclass(frozen=True, slots=True)
class WindowAssembly:
    wall: WorldItem
    insert: WorldItem | DirectionalDoor | None


def place_window(
    family: str, position: WorldPosition, direction: CardinalDirection, *,
    source_entity_uuid: UUID | None = None, wall_destroyed: bool = False,
    insert_destroyed: bool = False,
    wall_variant: ItemVisualVariantParameters | None = None,
    insert_variant: ItemVisualVariantParameters | None = None,
) -> WindowAssembly:
    """Compose one authored assembly; failed placement leaves no live fragment."""
    profile: WindowDefinition = WINDOW_DEFINITIONS[family]
    checked_boundary_variant(profile.wall.item_id, profile.wall_visual_variants, wall_variant)
    if profile.insert is None and insert_variant is not None:
        raise ValueError(f"{family} has no insert to select an appearance for")
    if profile.insert is not None:
        checked_boundary_variant(profile.insert.item_id, profile.insert_visual_variants, insert_variant, bases=False)
    dx, dy = {CardinalDirection.NORTH: (0, 1), CardinalDirection.SOUTH: (0, -1),
              CardinalDirection.EAST: (1, 0), CardinalDirection.WEST: (-1, 0)}[direction]
    destination = (position[0] + dx, position[1] + dy, position[2])
    source_uuid = source_entity_uuid or uuid4()
    wall = build_window_component(family, source_entity_uuid=source_uuid, destroyed=wall_destroyed,
        variant=wall_variant)
    insert = (build_window_component(family, insert=True, source_entity_uuid=source_uuid,
        supported_by_uuid=wall.uuid, destroyed=wall_destroyed or insert_destroyed, variant=insert_variant)
        if profile.insert is not None else None)
    grid = get_map()
    try:
        # An upper window may face a void. Only real supports admit a passage.
        source_tile = grid.get_tile(*position)
        if source_tile is None:
            raise ValueError("window requires an owner support")
        if profile.hinged:
            # Inward source sweep stays in the owner-side receiver, at the sill.
            if (grid.get_entities_at(position)
                    or any(source_tile.get_center_object_bands())):
                raise ValueError("Hinged sash requires a clear coplanar inward receiver")
        connector = None if wall_destroyed or not profile.traversable or not grid.has_tile(*destination) else TraversalConnectorDefinition(
            authored_id=f"connector.window.{wall.uuid.hex}", kind=TraversalConnectorKind.PASSAGE,
            presentation_key="window", endpoint_positions=(position, destination),
            movement_cost_feet=0, aperture=ApertureTraversal(
                frame_uuid=wall.uuid, maximum_size=profile.maximum_size),
            bidirectional=True, enabled=True,
            provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
        components = (wall,) if insert is None else (wall, insert)
        placements = grid.place_object_assembly(tuple(item.uuid for item in components), position,
            direction, connector_definition=connector)
        for item, placement in zip(components, placements, strict=True):
            item.synchronize_floor_placement(placement)
        return WindowAssembly(wall, insert)
    except BaseException:
        if grid.get_object_placement(wall.uuid) is None and not wall.retire():
            raise RuntimeError("Rejected window could not retire")
        raise


def place_window_shards(assembly: WindowAssembly) -> AreaCondition:
    """Author the independent floor deposit beside an already placed broken window.

    Admission is separate from the retained insert: rejected floor terrain never
    undoes an accepted window, and later window retirement does not erase shards.
    """
    source_key = {"environment.window.decorative_101.wall": "glass293",
        "environment.window.decorative_103.wall": "window103"}[assembly.wall.item_id]
    placement = get_map().get_object_placement(assembly.wall.uuid)
    if placement is None:
        raise ValueError("Window shards require the placed source frame")
    quarter = {CardinalDirection.EAST: 0, CardinalDirection.NORTH: 1,
        CardinalDirection.WEST: 2, CardinalDirection.SOUTH: 3}[placement.boundary_direction]
    return place_glass_shards(placement.position, quarter_turns=quarter,
        source_key=source_key, source_entity_uuid=assembly.wall.source_entity_uuid)
