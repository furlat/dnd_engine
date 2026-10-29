"""Permanent floor glass: one visible terrain owner, with no injury trigger."""

from dnd.types.position import WorldPosition
from dataclasses import dataclass
from hashlib import sha256
from math import ceil, floor
from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem
from dnd.core.base_conditions import BaseCondition, Duration
from dnd.core.condition_types import ConditionCategory, DurationType
from dnd.core.content.identities import ContentDefinitionKind, ContentRef
from dnd.core.events import Event, EventQueue, ItemDestructionEvent
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.spatial.area_conditions import AreaCondition
from dnd.types.spatial_effects import SpatialEffectLayer, SpatialEffectOccupancyPolicy
from dnd.types.world import MovementMode
from dnd.types.world_placement import WorldObjectPlacement


GLASS_SHARD_REFS = MappingProxyType({q: ContentRef(
    pack_id="content.neurodragon", definition_kind=ContentDefinitionKind.CONDITION,
    content_id=f"spatial_effect.environment.glass_shards.q{q}", content_version=1,
    definition_contract_hash=sha256(f"glass293;permanent;difficult;no-injury;quarter={q}".encode()).hexdigest(),
) for q in range(4)})

@dataclass(frozen=True, slots=True)
class GlassSource:
    bounds: tuple[float, float, float, float]
    terrain_offsets: tuple[tuple[int, int], ...]
    refs: tuple[ContentRef, ...]


# Window101 uses the exact glass293 floor-only selection. Window103 has a separate
# small stained-glass deposit on its +X receiver; attached shards stay on insert.
GLASS_SOURCES = MappingProxyType({
    "glass293": GlassSource((-0.5351, 1.0964, -0.5487, 0.3958), ((0, 0), (1, 0)),
        tuple(GLASS_SHARD_REFS.values())),
    "window103": GlassSource((0.5643, 0.9122, -0.2884, 0.4045), ((1, 0),), tuple(ContentRef(
        pack_id="content.neurodragon", definition_kind=ContentDefinitionKind.CONDITION,
        content_id=f"spatial_effect.environment.window103_shards.q{q}", content_version=1,
        definition_contract_hash=sha256(f"window103;permanent;difficult;no-injury;quarter={q}".encode()).hexdigest(),
    ) for q in range(4))),
})

def glass_patch_cells(anchor: WorldPosition, quarter_turns: int = 0, *, source_key: str = "glass293") -> tuple[set[WorldPosition], set[WorldPosition]]:
    """Return actual source receivers and the separately authored terrain cells."""
    if quarter_turns not in GLASS_SHARD_REFS:
        raise ValueError("Glass rotation must be a cardinal quarter turn")
    def rotated(point: tuple[float, float]) -> tuple[float, float]:
        x, y = point
        for _ in range(quarter_turns):
            x, y = -y, x
        return x, y
    source = GLASS_SOURCES[source_key]
    x0, x1, y0, y1 = source.bounds
    corners = tuple(rotated((x, y)) for x in (x0, x1) for y in (y0, y1))
    receivers = {(anchor[0] + x, anchor[1] + y, anchor[2])
        for x in range(floor(min(p[0] for p in corners) + .5), ceil(max(p[0] for p in corners) + .5))
        for y in range(floor(min(p[1] for p in corners) + .5), ceil(max(p[1] for p in corners) + .5))}
    terrain = {(anchor[0] + int(x), anchor[1] + int(y), anchor[2])
        for x, y in map(rotated, source.terrain_offsets)}
    return receivers, terrain


def validate_glass_receivers(anchor: WorldPosition, quarter_turns: int = 0, *, source_key: str = "glass293") -> tuple[set[WorldPosition], set[WorldPosition]]:
    receivers, terrain = glass_patch_cells(anchor, quarter_turns, source_key=source_key)
    grid = get_map()
    tiles = [grid.get_tile(*p) for p in receivers]
    if any(tile is None or tile.get_movement_cost(MovementMode.WALKING) <= 0 for tile in tiles):
        raise ValueError("Glass requires every actual receiving floor")
    if len({tile.height for tile in tiles}) != 1:
        raise ValueError("Glass requires coplanar receiving floors")
    return receivers, terrain


def place_glass_shards(anchor: WorldPosition, *, parent_event: Event | None = None,
                       quarter_turns: int = 0, source_entity_uuid: UUID | None = None,
                       source_key: str = "glass293") -> AreaCondition:
    """Admit the unchanged asymmetric source and activate its finite ground patch."""
    receivers, terrain = validate_glass_receivers(anchor, quarter_turns, source_key=source_key)
    patch = _activate_glass(anchor, quarter_turns, source_entity_uuid or uuid4(),
        receivers, terrain, parent_event, source_key=source_key)
    if patch is None:
        raise ValueError("Glass installation was refused")
    return patch


def _activate_glass(anchor: WorldPosition, quarter_turns: int, source: UUID,
                    receivers: set[WorldPosition], terrain: set[WorldPosition],
                    parent_event: Event | None, *, source_key: str = "glass293") -> AreaCondition | None:
    patch = AreaCondition(source_entity_uuid=source, name="Glass shards",
        description="Broken glass makes these floor cells difficult terrain.",
        content_ref=GLASS_SOURCES[source_key].refs[quarter_turns], position=anchor, affected_positions=receivers,
        terrain_offsets={(x - anchor[0], y - anchor[1]) for x, y, _z in terrain},
        area=None, has_visible_presence=True, adds_difficult_terrain=True,
        layer=SpatialEffectLayer.GROUND_SURFACE, occupancy_policy=SpatialEffectOccupancyPolicy.OVERLAPPING,
        duration=Duration(duration=None, duration_type=DurationType.PERMANENT))
    result = patch.activate(parent_event=parent_event)
    if result is None or result.canceled or not patch.applied:
        return None
    return patch


class BreakGlassPatch(BaseCondition):
    """Selected fixed objects spill one independent patch after committed breakage."""

    creates = (AreaCondition,)
    name: str = "Glass break deposit"
    condition_category: ConditionCategory = ConditionCategory.INTERNAL
    receiving_anchor: WorldPosition
    source_placement: WorldObjectPlacement
    quarter_turns: int = 0
    attempted: bool = False

    def on_owner_placement_committed(self, event: Event) -> None:
        cause = EventQueue.get_event_by_uuid(event.parent_event) if event.parent_event is not None else None
        if (self.attempted or not isinstance(cause, ItemDestructionEvent)
                or cause.item_uuid != self.target_entity_uuid):
            return
        self.attempted = True
        # This recipe is an authored fixed receiver. Changed placement or lost
        # support cannot deposit the source at its former floor location.
        if cause.previous_placement != self.source_placement:
            return
        try:
            receivers, terrain = validate_glass_receivers(self.receiving_anchor, self.quarter_turns)
        except ValueError:
            return
        _activate_glass(self.receiving_anchor, self.quarter_turns, cause.item_uuid,
            receivers, terrain, cause)


def install_glass_break(item: BaseItem, receiving_anchor: WorldPosition, *,
                        quarter_turns: int = 0, parent_event: Event | None = None) -> None:
    """Author a fixed breakable object's floor deposit; no default glass behavior."""
    placement = get_map().get_object_placement(item.uuid)
    if (item.is_pickable or item.integrity is not ItemIntegrity.INTACT
            or item.destruction_profile is None or placement is None):
        raise ValueError("A glass deposit needs a placed fixed breakable object")
    validate_glass_receivers(receiving_anchor, quarter_turns)
    if any(isinstance(condition, BreakGlassPatch) for condition in item.active_conditions.values()):
        raise ValueError("Object already has a glass deposit")
    condition = BreakGlassPatch(source_entity_uuid=item.uuid, target_entity_uuid=item.uuid,
        receiving_anchor=receiving_anchor, source_placement=placement, quarter_turns=quarter_turns,
        duration=Duration(duration=None, duration_type=DurationType.PERMANENT))
    result = item.add_condition(condition, parent_event=parent_event)
    if result is None or result.canceled or not condition.applied:
        raise ValueError("Glass break deposit was refused")
