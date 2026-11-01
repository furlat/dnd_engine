"""Ladders and cages authored with ordinary connectors, boundaries and doors."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal
from uuid import UUID

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.items.door_profiles import DOOR_PROFILES
from dnd.content.items.environment_item_builders import build_authored_door, build_trap_lever
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.base_block import BaseBlock
from dnd.core.base_actions import Cost
from dnd.actions import entity_action_economy_cost_evaluator
from dnd.core.creature_types import DamageType
from dnd.core.events import EventPhase, EventQueue, MechanismInstallEvent
from dnd.items.environment_interactables import TrapLever
from dnd.spatial.mechanisms import FiniteTrap, LaneGeometry, TrapSave
from dnd.types.spatial_effects import SpatialEffectAnchorKind
from dnd.types.traps import TrapDamage, TrapPayload, TrapState
from dnd.core.gridmap import get_map
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy, TraversalConnectorDefinition, TraversalConnectorKind,
)
from dnd.items.environment import DirectionalDoor
from dnd.items.locks import install_lock
from dnd.types.physical_access import ContactPassage
from dnd.types.materials import TileSurface
from dnd.types.position import WorldPosition
from dnd.types.world import CardinalDirection, MovementMode, WorldEdgeChannel
from dnd.types.world_placement import (
    BoundaryStructure, BoundaryStructureKind, CARDINAL_DELTAS,
    WorldPlacementKind, WorldPlacementSpec,
)
from dnd.world_authoring import remove_world_tile, set_world_tile


def place_ladder(lower: WorldPosition, upper: WorldPosition, *, authored_id: str) -> WorldItem:
    """A five/ten-foot ladder between adjacent floor addresses, costing twice the rise.

    No air position is created. Its ordinary connector owns the movement and
    landing checks, and disappears when the ladder is destroyed or retired.
    """
    grid = get_map()
    rise = upper[2] - lower[2]
    delta = upper[0] - lower[0], upper[1] - lower[1]
    if rise not in (1, 2) or delta not in CARDINAL_DELTAS.values():
        raise ValueError("This ladder requires adjacent lower/upper supports with a five/ten-foot rise")
    for point in (lower, upper):
        floor = grid.get_tile(*point)
        if floor is None or floor.get_movement_cost(MovementMode.WALKING) <= 0:
            raise ValueError("Ladder endpoints require real walkable floors")
        if not grid.is_walkable_for(*point):
            raise ValueError("Ladder landings cannot be inside solid objects")
    if any(lower[2] < tile.height <= upper[2] for tile in grid.supports_at(*lower[:2])):
        raise ValueError("Ladder shaft cannot pass through an upper floor")
    if any(lower[2] <= height < upper[2] and band.occupant_uuid is not None
           for height, band in grid.get_tile(*lower).get_center_object_bands()):
        raise ValueError("Ladder shaft cannot pass through an occupied object band")
    orientation = next(side for side, offset in CARDINAL_DELTAS.items() if offset == delta)
    body = build_world_prop("environment.furniture.wooden_ladder")
    prepared = None
    try:
        prepared = grid.prepare_object_placement(body.uuid, lower, orientation=orientation)
        if prepared is None:
            raise ValueError("Ladder placement was refused")
        definition = TraversalConnectorDefinition(authored_id=authored_id,
            kind=TraversalConnectorKind.LADDER, presentation_key="traversal.wooden_ladder",
            endpoint_positions=(lower, upper), owner_uuid=body.uuid,
            movement_cost_feet=rise * 10, bidirectional=True, enabled=True,
            provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT)
        grid.commit_object_sections((prepared,), connector_definitions=(definition,))
    except BaseException:
        if grid.get_object_placement(body.uuid) is None:
            if prepared is not None:
                grid.cancel_object_placement(prepared, "Ladder placement rejected")
            if not body.retire():
                raise RuntimeError("Rejected ladder could not retire")
        raise
    return body


CAGE_COMPONENTS = MappingProxyType({
    "environment.cage.iron_bars": "iron",
    "environment.cage.wooden_bars": "wooden",
})


def build_cage_component(item_id: str, source_entity_uuid: UUID) -> WorldItem:
    """Fixed cage geometry. Gate damage opens an exit while the frame remains."""
    material = CAGE_COMPONENTS[item_id]
    profile = DOOR_PROFILES[f"environment.furniture.{material}_cage"]
    return WorldItem(source_entity_uuid=source_entity_uuid, item_id=item_id,
        name=f"{material.title()} cage bars", is_pickable=False, is_targetable=False,
        include_in_available_object_actions=False,
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY,
            occupies_bands=True, vertical_extent_steps=profile.vertical_extent_steps),
        boundary_structure=BoundaryStructure(structure=BoundaryStructureKind.WALL,
            material=profile.material, blocked_channels=(WorldEdgeChannel.MOVEMENT,),
            contact_passage=ContactPassage.HAND_AND_LIGHT_WEAPONS))


@dataclass(frozen=True, slots=True)
class CageAssembly:
    gate: DirectionalDoor
    sides: tuple[WorldItem, ...]
    roof: WorldPosition


def place_cage(position: WorldPosition, *, material: Literal["iron", "wooden"] = "iron",
               entrance: CardinalDirection = CardinalDirection.EAST, is_open: bool = False,
               key: BaseItem | None = None, lock_dc: int = 15) -> CageAssembly:
    """Enclose one real floor cell with three barred sides and a working gate.

    A supplied key installs the existing lock, initially locked. Otherwise the
    gate opens from either side. Breaking the gate leaves the cage frame and a
    usable exit; it does not pretend the remaining sides vanished.
    """
    if material not in ("iron", "wooden"):
        raise ValueError("Unknown cage material")
    if key is not None and is_open:
        raise ValueError("An initially locked cage must start closed")
    grid = get_map()
    dx, dy = CARDINAL_DELTAS[entrance]
    outside = position[0] + dx, position[1] + dy, position[2]
    for point in (position, outside):
        floor = grid.get_tile(*point)
        if floor is None or floor.get_movement_cost(MovementMode.WALKING) <= 0:
            raise ValueError("Cage needs its interior and exterior floor")
    if not grid.is_walkable_for(*position):
        raise ValueError("Cage interior must be clear of solid furniture")
    gate = build_authored_door(f"environment.furniture.{material}_cage", is_open=is_open)
    sides = tuple(build_cage_component(f"environment.cage.{material}_bars", gate.uuid)
                  for side in CardinalDirection if side is not entrance)
    roof = position[0], position[1], position[2] + 2
    created_roof = None
    prepared = []
    components = (gate, *sides)
    try:
        for item, side in zip(components, (entrance, *(s for s in CardinalDirection if s is not entrance)), strict=True):
            token = grid.prepare_object_placement(item.uuid, position, boundary_direction=side)
            if token is None:
                raise ValueError("Cage placement was refused")
            prepared.append(token)
        if key is not None:
            install_lock(gate, key=key, lock_dc=lock_dc)
        # A real support slab closes the top without turning an overhead center
        # prop into a blocker for the interior's floor. Existing XYZ floor rules
        # provide both a roof landing and obstruction to flying through it.
        if grid.get_tile(*roof) is None:
            try:
                set_world_tile(roof, author_uuid=gate.uuid, name="Cage roof",
                    surface=TileSurface(base_material=gate.material))
            finally:
                # Completion observers run after insertion and can raise.
                created_roof = grid.get_tile(*roof)
        grid.commit_object_sections(tuple(prepared))
    except BaseException as error:
        if grid.get_object_placement(gate.uuid) is None:
            errors = [error]
            for token in prepared:
                try:
                    grid.cancel_object_placement(token, "Cage placement rejected")
                except BaseException as cleanup_error:
                    errors.append(cleanup_error)
            if created_roof is not None and grid.get_tile(*roof) is created_roof:
                try:
                    remove_world_tile(roof, author_uuid=gate.uuid)
                except BaseException as cleanup_error:
                    errors.append(cleanup_error)
            for item in components:
                try:
                    if BaseBlock.get(item.uuid) is not None and not item.retire():
                        raise RuntimeError("Rejected cage component could not retire")
                except BaseException as cleanup_error:
                    errors.append(cleanup_error)
            if len(errors) > 1:
                raise BaseExceptionGroup("Cage placement and cleanup failed", errors)
        raise
    return CageAssembly(gate, sides, roof)


def place_crossbow_turret(position: WorldPosition, *, direction: CardinalDirection = CardinalDirection.EAST,
                           shots: int = 3) -> tuple[WorldItem, TrapLever]:
    """Fixed thirty-foot firing lane controlled from the adjacent rear tile.

    This is the existing finite dart mechanism, with a one-action, finite-charge
    lever. It hits the first recipient, allows the normal DC12 Dex avoidance,
    and deals 1d8 piercing. No autonomous targeting, rotation or reload system.
    """
    if shots < 1:
        raise ValueError("A turret must start with at least one shot")
    grid = get_map()
    dx, dy = CARDINAL_DELTAS[direction]
    rear = position[0] - dx, position[1] - dy, position[2]
    if any(grid.get_tile(*point) is None for point in (position, rear)):
        raise ValueError("Turret and rear control need actual coplanar floors")
    body = build_world_prop("environment.furniture.crossbow_turret")
    mechanism = FiniteTrap(source_entity_uuid=body.uuid, position=position, affected_positions={position},
        anchor_kind=SpatialEffectAnchorKind.WORLD_OBJECT, anchor_uuid=body.uuid,
        name="Crossbow turret", geometry=LaneGeometry(range_feet=30), direction=(dx, dy),
        avoidance=TrapSave(dc=12), payload=TrapPayload(damages=(
            TrapDamage(dice_count=1, dice_sides=8, damage_type=DamageType.PIERCING),)))
    body.perception_condition_uuid = mechanism.uuid
    control = build_trap_lever(mechanism.uuid, charges=shots)
    pull = control.use_action_templates[0]
    pull.name = "Fire Crossbow Turret"
    pull.desired_state = TrapState.ACTIVATED
    pull.costs = [Cost(name="Fire Crossbow Turret", cost_type="actions", cost=1,
        evaluator=entity_action_economy_cost_evaluator)]
    cause = MechanismInstallEvent(name="Install crossbow turret", source_entity_uuid=body.uuid,
        use_register=False)
    try:
        cause = EventQueue.publish_declaration(cause)
        if cause.canceled:
            raise ValueError("Turret installation was canceled")
        for phase in (EventPhase.EXECUTION, EventPhase.EFFECT):
            cause = cause.phase_to(phase)
            if cause.canceled:
                raise ValueError("Turret installation was canceled")
        body.place_on_grid(position, orientation=direction, parent_event=cause.uuid)
        control.place_on_grid(rear, orientation=direction, parent_event=cause.uuid)
        activation = mechanism.activate(parent_event=cause)
        if activation is None or activation.canceled or not mechanism.applied:
            raise ValueError("Turret mechanism activation was canceled")
    except BaseException as failure:
        errors = [failure]
        for item in (control, body):
            try:
                if not item.retire(parent_event=cause):
                    raise RuntimeError("Rejected turret component could not retire")
            except BaseException as cleanup:
                errors.append(cleanup)
        try:
            if not mechanism.applied:
                mechanism.discard_from_runtime_owner()
        except BaseException as cleanup:
            errors.append(cleanup)
        if len(errors) > 1:
            raise BaseExceptionGroup("Turret installation and cleanup failed", errors)
        raise
    cause.phase_to(EventPhase.COMPLETION)
    return body, control
