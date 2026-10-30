"""Engine semantic tests for grid, tiles, terrain, and pathfinding."""

from uuid import UUID, uuid4

import pytest
from pydantic import Field

from dnd.action_timing import reset_action_timing_recorder, set_action_timing_recorder
from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec
from dnd.blocks.sensory import capture_senses_snapshot
from dnd.core.aoe import AoEShape, Cone, Cylinder, Line, Sphere, objective_footprint
from dnd.core.base_block import BaseBlock, MovementMode
from dnd.core.base_conditions import BaseCondition
from dnd.core.concealment_types import concealment
from dnd.core.condition_types import ConditionCategory, HazardFilter
from dnd.core.content.identities import ContentDefinitionKind, ContentRef
from dnd.core.base_object import BaseObject
from dnd.core.base_tiles import (
    difficult_terrain_factory,
    floor_factory,
    wall_factory,
    water_factory,
)
from dnd.core.events import Event, EventHandler, EventPhase, EventQueue, EventType, SpatialChangeEvent
from dnd.core.geometry import circle_positions, supercover_line
from dnd.core.gridmap import get_map
from dnd.core.life_types import LifeState
from dnd.core.creature_types import DamageType
from dnd.core.modifiers import NumericalModifier
from dnd.core.values import ModifiableValue, Channel, Kind, add_modifier
from dnd.actions import Jump, Move, Shove
from dnd.entity import Entity
from dnd.game import Game
from dnd.items.environment import DirectionalWall
from dnd.monsters.bestiary import create_skeleton as _create_skeleton
from dnd.spatial.area_conditions import AreaCondition
from dnd.types.spatial_effects import (
    SpatialEffectLayer,
    SpatialEffectOccupancyPolicy,
    SpatialEffectTriggerKind,
)
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from tests.engine.support import reset_combat_state, search_tables
from dnd.core.navigation import has_route, route, route_count
from dnd.core.planes import plane_contains as cell_in


_grid_game: Game | None = None


def create_skeleton(*args, **kwargs) -> Entity:
    """Create and explicitly deploy one skeleton for grid tests."""
    if _grid_game is None:
        raise RuntimeError("reset_grid_state must precede entity creation")
    entity = _create_skeleton(*args, **kwargs)
    entity.compose_entity()
    _grid_game.deploy_entity(entity, entity.position)
    return entity


class PerceptionBoost(BaseCondition):
    """Test condition that raises passive perception through the skill system."""

    name: str = "Perception Boost"
    boost_amount: int = 10

    def _apply(
        self,
        declaration_event: Event,
    ) -> tuple[list[tuple[UUID, UUID]], list[UUID], list[UUID], list[UUID], Event | None]:
        assert self.target_entity_uuid is not None
        target = Entity.get(self.target_entity_uuid)
        if target is None:
            return [], [], [], [], None

        skill = target.skill_set.get_skill("perception")
        modifier_uuid = add_modifier(skill.skill_bonus, Channel.SELF_STATIC, Kind.VALUE, NumericalModifier.create(
                source_entity_uuid=self.source_entity_uuid,
                name="Perception Boost",
                value=self.boost_amount,
            ))
        effect_event = declaration_event.phase_to(EventPhase.EFFECT)
        return [(skill.skill_bonus.uuid, modifier_uuid)], [], [], [], effect_event


_ENTRY_CLEANUP_CONTENT_REF = ContentRef(
    pack_id="test.grid_pathfinding",
    definition_kind=ContentDefinitionKind.CONDITION,
    content_id="condition.spatial.entry_cleanup",
    content_version=1,
    definition_contract_hash="0" * 64,
)


class EntryCleanupZone(AreaCondition):
    """Test area with terrain, hazard identity, and one entry handler."""

    name: str = Field(default="Entry Cleanup Zone")
    content_ref: ContentRef = Field(default=_ENTRY_CLEANUP_CONTENT_REF)
    position: tuple[int, int, int]
    layer: SpatialEffectLayer = Field(default=SpatialEffectLayer.FIELD)
    occupancy_policy: SpatialEffectOccupancyPolicy = Field(
        default=SpatialEffectOccupancyPolicy.OVERLAPPING,
    )
    trigger_kinds: frozenset[SpatialEffectTriggerKind] = Field(
        default_factory=lambda: frozenset({SpatialEffectTriggerKind.ENTER}),
    )
    area: AoEShape = Sphere(radius_feet=5)
    adds_difficult_terrain: bool = Field(default=True)
    hazard_filter: HazardFilter = Field(default=HazardFilter.ALL)

    def _create_zone_entry_handler(self) -> EventHandler:
        """Create a no-op spatial entry handler for cleanup assertions."""
        return EventHandler(
            name="Entry Cleanup Handler",
            source_entity_uuid=self.source_entity_uuid,
            trigger_conditions=[],
            event_processor=lambda event, _source_uuid: event,
        )


def reset_grid_state(width: int = 8, height: int = 8, x: int = 0, y: int = 0) -> None:
    """Clear global state and create a rectangular floor grid."""
    global _grid_game
    reset_combat_state()
    EventQueue.set_combat_log_callback(None)
    BaseObject._registry.clear()
    BaseBlock._registry.clear()
    ModifiableValue._registry.clear()
    get_map().create_rectangle(x, y, width, height, z=0)
    _grid_game = Game()


def test_eb_11_001_tiles_are_grid_stored_blocks_with_uuid_lookup() -> None:
    """EB-11-001: GridMap owns tile positions and UUID lookup."""
    reset_grid_state(width=1, height=1)
    grid = get_map()

    tile = grid.set_tile(3, 4, 0, name="Marble Floor")

    assert tile.position == (3, 4, 0)
    assert grid.get_tile(3, 4, 0) is tile
    assert grid.get_tile_by_uuid(tile.uuid) is tile
    assert grid.has_tile(3, 4, 0)
    assert grid.bounds == (0, 0, 3, 4)
    assert "visible" not in tile.model_dump()
    assert tile.blocks_optics is False
    assert tile.blocks_propagation_field is False

    grid.remove_tile(3, 4, 0)

    assert grid.get_tile(3, 4, 0) is None
    assert grid.get_tile_by_uuid(tile.uuid) is None


def test_eb_11_002_tile_movement_modes_define_walkability() -> None:
    """EB-11-002: movement mode costs determine tile passability."""
    reset_grid_state(width=1, height=1)

    floor = floor_factory((0, 0, 0))
    wall = wall_factory((1, 0, 0))
    water = water_factory((2, 0, 0))
    difficult = difficult_terrain_factory((3, 0, 0))

    assert floor.get_movement_cost(MovementMode.WALKING) == 1
    assert floor.get_movement_cost(MovementMode.FLYING) == 1
    assert floor.get_movement_cost(MovementMode.SWIMMING) == 0

    assert wall.get_movement_cost(MovementMode.WALKING) == 0
    assert wall.get_movement_cost(MovementMode.FLYING) == 0

    assert water.get_movement_cost(MovementMode.WALKING) == 0
    assert water.get_movement_cost(MovementMode.SWIMMING) == 1

    assert difficult.get_movement_cost(MovementMode.WALKING) == 2
    assert difficult.get_movement_cost(MovementMode.FLYING) == 1


def test_eb_11_003_dijkstra_paths_sum_tile_costs_and_can_ignore_difficult_terrain() -> None:
    """EB-11-003: path distances are terrain-cost totals, not step counts."""
    reset_grid_state(width=5, height=1)
    grid = get_map()
    difficult_tile = grid.get_tile(2, 0, 0)
    assert difficult_tile is not None
    add_modifier(difficult_tile.edit_movement_cost(MovementMode.WALKING), Channel.SELF_STATIC, Kind.VALUE, NumericalModifier.create(
            source_entity_uuid=difficult_tile.uuid,
            name="Difficult Terrain",
            value=1,
        ))

    distances, paths = search_tables(grid.compute_paths((0, 0, 0), movement_mode=MovementMode.WALKING))
    easy_distances, _ = search_tables(grid.compute_paths(
        (0, 0, 0),
        movement_mode=MovementMode.WALKING,
        ignore_difficult_terrain=True,
    ))

    assert distances[(1, 0, 0)] == 1
    assert distances[(2, 0, 0)] == 3
    assert distances[(4, 0, 0)] == 5
    assert paths[(4, 0, 0)] == [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0)]
    assert easy_distances[(4, 0, 0)] == 4


def test_eb_11_012_diagonal_cost_return_and_exact_max_distance_match() -> None:
    """EB-11-012: diagonal tie-break epsilon stays out of max-distance pruning."""
    reset_grid_state(width=2, height=2)
    grid = get_map()

    distances, paths = search_tables(grid.compute_paths((0, 0, 0), movement_mode=MovementMode.WALKING))
    limited_distances, limited_paths = search_tables(grid.compute_paths(
        (0, 0, 0),
        max_distance=1,
        movement_mode=MovementMode.WALKING,
    ))

    assert distances[(1, 0, 0)] == 1
    assert distances[(0, 1, 0)] == 1
    assert distances[(1, 1, 0)] == 1
    assert paths[(1, 1, 0)] == [(0, 0, 0), (1, 1, 0)]

    assert (1, 0, 0) in limited_distances
    assert (0, 1, 0) in limited_distances
    assert limited_distances[(1, 1, 0)] == 1
    assert limited_paths[(1, 1, 0)] == [(0, 0, 0), (1, 1, 0)]


def test_eb_11_021_diagonal_transitions_need_one_cardinal_bridge_route() -> None:
    """EB-11-021: diagonal movement needs at least one passable bridge route."""
    reset_grid_state(width=2, height=2)
    grid = get_map()

    assert grid.can_transition((0, 0, 0), (1, 1, 0))

    east_wall = DirectionalWall(
        item_id='test.grid.directionalwall',
        source_entity_uuid=uuid4(),
        blocked_channels=(WorldEdgeChannel.MOVEMENT,),
    )
    east_wall.place_on_grid(
        (0, 0, 0),
        boundary_direction=CardinalDirection.EAST,
    )
    one_bridge_distances, one_bridge_paths = search_tables(grid.compute_paths(
        (0, 0, 0),
        movement_mode=MovementMode.WALKING,
    ))

    assert not grid.can_transition((0, 0, 0), (1, 0, 0))
    assert grid.can_transition((0, 0, 0), (0, 1, 0))
    assert grid.can_transition((0, 0, 0), (1, 1, 0))
    assert one_bridge_distances[(1, 1, 0)] == 1
    assert one_bridge_paths[(1, 1, 0)] == [(0, 0, 0), (1, 1, 0)]

    north_wall = DirectionalWall(
        item_id='test.grid.directionalwall',
        source_entity_uuid=uuid4(),
        blocked_channels=(WorldEdgeChannel.MOVEMENT,),
    )
    north_wall.place_on_grid(
        (0, 0, 0),
        boundary_direction=CardinalDirection.NORTH,
    )
    no_bridge_distances, no_bridge_paths = search_tables(grid.compute_paths(
        (0, 0, 0),
        movement_mode=MovementMode.WALKING,
    ))

    assert not grid.can_transition((0, 0, 0), (1, 0, 0))
    assert not grid.can_transition((0, 0, 0), (0, 1, 0))
    assert not grid.can_transition((0, 0, 0), (1, 1, 0))
    assert (1, 1, 0) not in no_bridge_distances
    assert (1, 1, 0) not in no_bridge_paths


def test_eb_11_013_negative_coordinate_tiles_are_reachable() -> None:
    """EB-11-013: negative grid bounds are valid pathfinding bounds."""
    reset_grid_state(width=4, height=1, x=-2, y=0)
    grid = get_map()

    assert grid.bounds == (-2, 0, 1, 0)
    assert grid.has_tile(-2, 0, 0)
    assert grid.has_tile(-1, 0, 0)
    assert grid.has_tile(0, 0, 0)
    assert grid.can_transition((-2, 0, 0), (-1, 0, 0))

    distances, paths = search_tables(grid.compute_paths((-2, 0, 0), movement_mode=MovementMode.WALKING))
    edge_distances, edge_paths = search_tables(grid.compute_paths((-1, 0, 0), movement_mode=MovementMode.WALKING))

    assert distances[(1, 0, 0)] == 3
    assert paths[(1, 0, 0)] == [(-2, 0, 0), (-1, 0, 0), (0, 0, 0), (1, 0, 0)]
    assert (0, 0, 0) in edge_distances
    assert edge_paths[(0, 0, 0)] == [(-1, 0, 0), (0, 0, 0)]
    assert edge_distances[(-2, 0, 0)] == 1
    assert edge_paths[(-2, 0, 0)] == [(-1, 0, 0), (-2, 0, 0)]


def test_eb_11_004_move_action_converts_tile_cost_units_to_feet() -> None:
    """EB-11-004: Move action costs use terrain costs times 5 feet."""
    reset_grid_state(width=5, height=1)
    grid = get_map()
    difficult_tile = grid.get_tile(2, 0, 0)
    assert difficult_tile is not None
    add_modifier(difficult_tile.edit_movement_cost(MovementMode.WALKING), Channel.SELF_STATIC, Kind.VALUE, NumericalModifier.create(
            source_entity_uuid=difficult_tile.uuid,
            name="Difficult Terrain",
            value=1,
        ))
    entity = create_skeleton(name="Mover", position=(0, 0, 0), faction="heroes")
    Entity.update_all_entities_senses(max_distance=20)

    move = Move(source_entity_uuid=entity.uuid, end_position=(4, 0, 0))
    event = move.apply()

    movement_cost = next(cost.cost for cost in move.costs if cost.cost_type == "movement")
    assert movement_cost == 25
    assert event is not None
    assert not event.canceled
    assert entity.position == (4, 0, 0)
    assert entity.action_economy.movement_remaining() == 5


def test_eb_11_005_occupants_and_objects_block_walkable_tiles_polymorphically() -> None:
    """EB-11-005: tiles stay walkable while occupants or objects can block an entity."""
    reset_grid_state(width=4, height=1)
    grid = get_map()
    mover = create_skeleton(name="Mover", position=(0, 0, 0), faction="heroes")
    blocker = create_skeleton(name="Blocker", position=(1, 0, 0), faction="monsters")
    Entity.update_all_entities_senses(max_distance=20)

    assert grid.is_walkable(1, 0, 0)
    assert not grid.is_walkable_for(1, 0, 0, mover.uuid)
    assert grid.identify_blocker_at((1, 0, 0), mover.uuid) == blocker.name
    assert grid.is_walkable_for(1, 0, 0, blocker.uuid)

    boulder = BaseItem(
        item_id='test.grid.boulder',
        source_entity_uuid=uuid4(),
        name="Boulder",
        is_pickable=False,
        blocks_movement=True,
    )
    grid.place_object(boulder.uuid, (2, 0, 0))

    assert grid.is_walkable(2, 0, 0)
    assert not grid.is_walkable_for(2, 0, 0, mover.uuid)
    assert grid.identify_blocker_at((2, 0, 0), mover.uuid) == "Boulder"

    grid.remove_object(boulder.uuid)
    assert grid.is_walkable_for(2, 0, 0, mover.uuid)


def test_eb_11_015_dead_entities_become_non_blocking_for_paths() -> None:
    """EB-11-015: dead entities stay positioned but no longer block walking."""
    reset_grid_state(width=5, height=1)
    grid = get_map()
    mover = create_skeleton(name="Mover", position=(0, 0, 0), faction="heroes")
    blocker = create_skeleton(name="Blocker", position=(2, 0, 0), faction="monsters")
    Entity.update_all_entities_senses(max_distance=20)

    assert blocker.blocks_walking(requesting_entity_uuid=mover.uuid) is True
    assert not grid.is_walkable_for(2, 0, 0, mover.uuid)
    assert not has_route(mover.senses.paths, (2, 0, 0))
    assert not has_route(mover.senses.paths, (4, 0, 0))
    assert blocker.uuid in mover.senses.entities

    blocker.receive_damage(blocker.get_hp() + 5, DamageType.BLUDGEONING, mover.uuid)

    assert blocker.health.life_state is LifeState.DEAD
    assert blocker.non_blocking is False
    assert blocker.blocks_walking(requesting_entity_uuid=mover.uuid) is False
    assert grid.is_walkable_for(2, 0, 0, mover.uuid)
    assert blocker.uuid not in mover.senses.entities
    assert mover.senses._paths_dirty is True

    mover.get_available_actions()

    assert mover.senses._paths_dirty is False
    assert route(mover.senses.paths, (2, 0, 0)) == [(0, 0, 0), (1, 0, 0), (2, 0, 0)]
    assert route(mover.senses.paths, (4, 0, 0)) == [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0)]


def test_eb_11_006_boundary_structures_block_edges_and_emit_exact_facts() -> None:
    """EB-11-006: one placed side blocks its edge, not its owner Tile."""
    reset_grid_state(width=4, height=1)
    grid = get_map()
    cursor = EventQueue.event_cursor()

    wall = DirectionalWall(
        item_id='test.grid.directionalwall',
        source_entity_uuid=uuid4(),
        blocked_channels=(WorldEdgeChannel.MOVEMENT,),
    )
    wall.place_on_grid(
        (1, 0, 0),
        boundary_direction=CardinalDirection.EAST,
    )

    events = [
        event
        for _, event in EventQueue.iter_events_since(cursor)
        if isinstance(event, SpatialChangeEvent)
        and event.event_type == EventType.SPATIAL_OBJECT_PLACED
        and event.phase == EventPhase.DECLARATION
    ]
    event = events[-1] if events else None

    assert grid.is_walkable(1, 0, 0)
    assert not grid.can_transition((1, 0, 0), (2, 0, 0))
    assert not grid.can_transition((2, 0, 0), (1, 0, 0))
    assert grid.can_transition((1, 0, 0), (0, 0, 0))
    assert event is not None
    assert event.directional_position == (1, 0, 0)
    assert event.directional_directions == ["east"]
    assert event.directional_channels == [WorldEdgeChannel.MOVEMENT]
    assert event.placement == grid.get_object_placement(wall.uuid)
    assert event.object_boundary_structure == wall.get_boundary_structure()
    assert {(1, 0, 0), (2, 0, 0)} <= event.get_affected_positions()


def test_eb_11_007_optical_topology_is_shared_and_propagation_is_independent() -> None:
    """EB-11-007: sight/light share optics; movement and propagation do not."""
    reset_grid_state(width=4, height=3)
    grid = get_map()
    screen = DirectionalWall(
        item_id='test.grid.screen',
        source_entity_uuid=uuid4(),
        name="Screen",
        blocked_channels=(
            WorldEdgeChannel.OPTICAL,
            WorldEdgeChannel.PROPAGATION,
        ),
    )
    screen.place_on_grid(
        (1, 1, 0),
        boundary_direction=CardinalDirection.EAST,
    )

    assert grid.can_transition((1, 1, 0), (2, 1, 0))
    assert (2, 1, 0) not in set(grid.compute_fov((1, 1, 0), max_distance=3))
    assert (2, 1, 0) not in set(grid.compute_light_fov((1, 1, 0), max_distance=3))
    assert (2, 1, 0) not in set(grid.compute_propagation_fov((1, 1, 0), max_distance=3))
    assert (0, 1, 0) in set(grid.compute_fov((1, 1, 0), max_distance=3))


def test_center_object_channels_are_independent_public_facts() -> None:
    """Center cover, optical opacity, and propagation can vary independently."""
    reset_grid_state(width=4, height=2)
    grid = get_map()
    actor = create_skeleton(
        name="Channel Observer",
        position=(0, 0, 0),
        faction="heroes",
    )
    transparent_cover = BaseItem(
        item_id='test.grid.transparent_cover',
        source_entity_uuid=uuid4(),
        name="Transparent Cover",
        is_pickable=False,
        blocks_movement=True,
    )
    opaque_curtain = BaseItem(
        item_id='test.grid.opaque_curtain',
        source_entity_uuid=uuid4(),
        name="Opaque Curtain",
        is_pickable=False,
        blocks_optics_field=True,
    )
    blast_screen = BaseItem(
        item_id='test.grid.blast_screen',
        source_entity_uuid=uuid4(),
        name="Blast Screen",
        is_pickable=False,
        blocks_propagation_field=True,
    )
    transparent_cover.place_on_grid((1, 0, 0))
    opaque_curtain.place_on_grid((2, 0, 0))
    blast_screen.place_on_grid((3, 0, 0))

    assert not grid.is_walkable_for(1, 0, 0, actor.uuid)
    assert not grid.is_blocking_optics(1, 0, 0)
    assert not grid.is_blocking_propagation(1, 0, 0)

    assert grid.is_walkable_for(2, 0, 0, actor.uuid)
    assert grid.is_blocking_optics(2, 0, 0)
    assert not grid.is_blocking_propagation(2, 0, 0)

    assert grid.is_walkable_for(3, 0, 0, actor.uuid)
    assert not grid.is_blocking_optics(3, 0, 0)
    assert grid.is_blocking_propagation(3, 0, 0)


def test_eb_11_022_fov_cache_invalidates_when_vision_blockers_change() -> None:
    """EB-11-022: cached FOV cannot survive changed vision topology."""
    reset_grid_state(width=6, height=3)
    grid = get_map()

    first_fov = set(grid.compute_fov((0, 1, 0), max_distance=6))
    first_revision = grid.optical_revision
    assert (5, 1, 0) in first_fov

    # A 10-ft wall: an owner under 5 ft does not block a 6 ft line (C2).
    wall = WorldItem(
        item_id='test.grid.vision_cache_wall',
        source_entity_uuid=uuid4(),
        name="Vision Cache Wall",
        is_pickable=False,
        blocks_optics_field=True,
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=True,
                                                vertical_extent_steps=2),
    )
    grid.place_object(wall.uuid, (2, 1, 0))

    second_fov = set(grid.compute_fov((0, 1, 0), max_distance=6))

    assert grid.optical_revision > first_revision
    assert (5, 1, 0) not in second_fov
    assert (1, 1, 0) in second_fov


def test_eb_11_023_propagation_cache_reuses_results_and_invalidates_on_blockers() -> None:
    """EB-11-023: AoE propagation caches follow physical blocker revisions."""
    reset_grid_state(width=6, height=3)
    grid = get_map()
    computed: list[str] = []

    def record(phase: str, _started: float) -> None:
        if phase == "grid.compute_propagation_fov.cache_miss_ms":
            computed.append(phase)

    token = set_action_timing_recorder(record)
    try:
        check_propagation_cache(grid, computed)
    finally:
        reset_action_timing_recorder(token)


def check_propagation_cache(grid, computed: list[str]) -> None:
    first_fov = grid.compute_propagation_fov((0, 1, 0), max_distance=6)
    first_revision = grid.propagation_revision
    first_fov.append((99, 99, 0))
    second_fov = grid.compute_propagation_fov((0, 1, 0), max_distance=6)

    assert len(computed) == 1
    assert (99, 99, 0) not in second_fov
    assert (5, 1, 0) in second_fov

    wall = WorldItem(
        item_id='test.grid.propagation_cache_wall',
        source_entity_uuid=uuid4(),
        name="Propagation Cache Wall",
        is_pickable=False,
        blocks_propagation_field=True,
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=True,
                                                vertical_extent_steps=2),
    )
    grid.place_object(wall.uuid, (2, 1, 0))
    third_fov = grid.compute_propagation_fov((0, 1, 0), max_distance=6)

    assert grid.propagation_revision > first_revision
    assert len(computed) == 2
    assert (5, 1, 0) not in third_fov


def test_eb_11_017_forced_movement_and_jump_respect_directional_blockers() -> None:
    """EB-11-017: push movement and Jump both consult directional blockers."""
    reset_grid_state(width=4, height=3)
    grid = get_map()
    actor = create_skeleton(name="Actor", position=(1, 1, 0), faction="heroes")
    wall = DirectionalWall(
        item_id='test.grid.directional_force_wall',
        source_entity_uuid=uuid4(),
        name="Directional Force Wall",
        blocked_channels=(
            WorldEdgeChannel.MOVEMENT,
            WorldEdgeChannel.PROPAGATION,
        ),
    )
    wall.place_on_grid(
        (1, 1, 0),
        boundary_direction=CardinalDirection.EAST,
    )
    Entity.update_all_entities_senses(max_distance=20)

    final_pos, distance, blocked, blocker_name = Shove.calculate_final_position(
        start=(1, 1, 0),
        direction=(1, 0),
        distance_feet=10,
        target_uuid=actor.uuid,
    )

    assert final_pos == (1, 1, 0)
    assert distance == 0
    assert blocked is True
    assert blocker_name == "obstacle"
    assert not grid.can_transition((1, 1, 0), (2, 1, 0), actor.uuid)

    jump = Jump(source_entity_uuid=actor.uuid, template=True)
    assert cell_in(capture_senses_snapshot(actor.senses).visible, (3, 1, 0))
    assert not grid.raycast_clear((1, 1, 0), (3, 1, 0), channel=WorldEdgeChannel.PROPAGATION)
    assert (3, 1, 0) not in jump.get_valid_positions()

    jump_attempt = Jump(source_entity_uuid=actor.uuid, end_position=(3, 1, 0))
    declaration = jump_attempt._create_declaration_event(use_register=False)
    assert declaration is not None
    validated = jump_attempt._admit(declaration, actor.action_scan(subjective=False))

    assert validated.canceled is True
    assert validated.status_message is not None
    assert "blocked" in validated.status_message.lower()


def test_eb_11_008_hazards_can_be_excluded_from_safe_paths() -> None:
    """EB-11-008: hazard-aware pathfinding treats dangerous cells as blocked."""
    reset_grid_state(width=3, height=2)
    grid = get_map()
    entity = create_skeleton(name="Pathfinder", position=(0, 0, 0), faction="heroes")
    hazard_tile = grid.get_tile(1, 0, 0)
    assert hazard_tile is not None
    hazard = BaseCondition(
        name="Burning Ground",
        source_entity_uuid=uuid4(),
        target_entity_uuid=hazard_tile.uuid,
        condition_category=ConditionCategory.CONDITION,
        hazard_filter=HazardFilter.ALL,
    )
    hazard_tile.add_condition(hazard)

    normal_distances, normal_paths = search_tables(grid.compute_paths(
        (0, 0, 0),
        requesting_entity_uuid=entity.uuid,
        walk_in_danger=True,
    ))
    safe_distances, safe_paths = search_tables(grid.compute_paths(
        (0, 0, 0),
        requesting_entity_uuid=entity.uuid,
        walk_in_danger=False,
    ))

    assert grid.is_position_hazardous_for(1, 0, 0, entity.uuid)
    assert normal_paths[(2, 0, 0)] == [(0, 0, 0), (1, 0, 0), (2, 0, 0)]
    assert (2, 0, 0) in safe_distances
    assert (1, 0, 0) not in safe_paths[(2, 0, 0)]
    assert normal_distances[(2, 0, 0)] == 2
    assert safe_distances[(2, 0, 0)] == 2


def test_eb_11_014_hidden_hazard_perception_change_recomputes_safe_paths() -> None:
    """EB-11-014: hidden hazards become safe-path blockers after perception changes."""
    reset_grid_state(width=5, height=3)
    grid = get_map()
    observer = create_skeleton(name="Observer", position=(0, 1, 0), faction="heroes")
    trap_tile = grid.get_tile(2, 1, 0)
    assert trap_tile is not None

    base_perception = observer.get_passive_perception()
    hidden_trap = BaseCondition(
        name="Hidden Trap",
        source_entity_uuid=uuid4(),
        target_entity_uuid=trap_tile.uuid,
        condition_category=ConditionCategory.CONDITION,
        hazard_filter=HazardFilter.ALL,
        concealment=concealment(base_perception + 5),
    )
    trap_tile.add_condition(hidden_trap)
    Entity.update_all_entities_senses(max_distance=20)

    destination = (4, 1, 0)
    initial_path = route(observer.senses.paths, destination)
    assert (2, 1, 0) in initial_path
    assert not grid.is_position_hazardous_for(2, 1, 0, observer.uuid)
    assert route_count(observer.senses.safe_paths) == 0
    assert observer.senses._paths_dirty is False

    observer.add_condition(
        PerceptionBoost(
            source_entity_uuid=observer.uuid,
            target_entity_uuid=observer.uuid,
            boost_amount=10,
        )
    )

    assert hidden_trap.concealment is not None
    assert observer.get_passive_perception() > hidden_trap.concealment.dc
    assert grid.is_position_hazardous_for(2, 1, 0, observer.uuid)
    assert observer.senses._paths_dirty is True
    assert route_count(observer.senses.safe_paths) == 0

    observer.get_available_actions()

    recomputed_path = route(observer.senses.paths, destination)
    safe_path = route(observer.senses.safe_paths, destination)
    assert (2, 1, 0) in recomputed_path
    assert (2, 1, 0) not in safe_path
    assert observer.senses._paths_dirty is False


def test_eb_11_009_geometry_and_aoe_are_grid_aware_where_needed() -> None:
    """EB-11-009: pure geometry feeds AoE shapes, which then consult the grid."""
    reset_grid_state(width=5, height=3)
    grid = get_map()
    grid.set_tile(
        2,
        1, 0,
        walking_cost=0,
        flying_cost=0,
        blocks_optics=True,
        blocks_propagation=True,
        name="Wall",
    )
    caster = create_skeleton(name="Caster", position=(0, 1, 0), faction="heroes")
    target = create_skeleton(name="Behind Wall", position=(3, 1, 0), faction="monsters")

    assert circle_positions((1, 1), radius=1) == {
        (1, 1),
        (0, 1),
        (2, 1),
        (1, 0),
        (1, 2),
    }
    assert supercover_line((0, 0), (3, 2))[0] == (0, 0)
    assert supercover_line((0, 0), (3, 2))[-1] == (3, 2)

    sphere = objective_footprint(Sphere(radius_feet=15), (1, 1, 0), caster.position)
    cylinder = objective_footprint(Cylinder(radius_feet=15), (1, 1, 0), caster.position)

    assert (3, 1, 0) not in sphere and target.uuid in grid.get_entities_at((3, 1, 0))
    assert (3, 1, 0) in cylinder


def test_eb_11_018_area_condition_cone_and_line_use_directional_geometry() -> None:
    """EB-11-018: direct area conditions map direction into AoE geometry."""
    reset_grid_state(width=10, height=5)
    source_uuid = uuid4()

    direct_cone = objective_footprint(Cone(length_feet=30), (8, 2, 0), (2, 2, 0))
    direct_line = objective_footprint(Line(length_feet=30, width_feet=5), (8, 2, 0), (2, 2, 0))

    generic_cone_zone = AreaCondition(
        source_entity_uuid=source_uuid,
        content_ref=_ENTRY_CLEANUP_CONTENT_REF,
        position=(2, 2, 0),
        layer=SpatialEffectLayer.FIELD,
        occupancy_policy=SpatialEffectOccupancyPolicy.OVERLAPPING,
        area=Cone(length_feet=30),
        area_aim_offset=(1, 0),
    )
    generic_line_zone = AreaCondition(
        source_entity_uuid=source_uuid,
        content_ref=_ENTRY_CLEANUP_CONTENT_REF,
        position=(2, 2, 0),
        layer=SpatialEffectLayer.FIELD,
        occupancy_policy=SpatialEffectOccupancyPolicy.OVERLAPPING,
        area=Line(length_feet=30, width_feet=5),
        area_aim_offset=(1, 0),
    )

    assert (3, 2, 0) in direct_cone
    assert (5, 2, 0) in direct_cone
    assert (1, 2, 0) not in direct_cone
    assert (2, 2, 0) in direct_line
    assert (8, 2, 0) in direct_line
    assert (2, 3, 0) not in direct_line

    assert generic_cone_zone._compute_affected_positions() == direct_cone
    assert generic_line_zone._compute_affected_positions() == direct_line


def test_eb_11_020_area_removal_cleans_handlers_terrain_and_tile_references() -> None:
    """EB-11-020: removing an area clears every world fact it owns."""
    reset_grid_state(width=6, height=3)
    grid = get_map()
    caster = create_skeleton(name="Zone Caster", position=(0, 1, 0), faction="heroes")
    zone = EntryCleanupZone(
        source_entity_uuid=caster.uuid,
        position=(2, 1, 0),
    )

    cause = Event(
        name="Entry cleanup cause",
        event_type=EventType.BASE_ACTION,
        phase=EventPhase.EFFECT,
        source_entity_uuid=caster.uuid,
    )
    completion = zone.activate(parent_event=cause)
    assert completion is not None and not completion.canceled

    affected_positions = set(zone.affected_positions)
    center_tile = grid.get_tile(2, 1, 0)
    assert center_tile is not None
    assert affected_positions == {(2, 1, 0), (1, 1, 0), (3, 1, 0), (2, 0, 0), (2, 2, 0)}
    assert center_tile.get_movement_cost(MovementMode.WALKING) == 2
    assert len(zone.spatial_handler_uuids) == 1
    assert zone.spatial_handler_uuids[0] in EventQueue._handler_positions
    for pos in affected_positions:
        tile = grid.get_tile(*pos)
        assert tile is not None
        assert tile.get_conditions()[zone.uuid] is zone
        assert grid.is_position_hazardous_for(*pos, caster.uuid)
        assert EventQueue.get_spatial_handlers_at(pos)

    assert zone.move_zone((4, 1, 0), parent_event=completion)
    moved_positions = set(zone.affected_positions)
    moved_center = grid.get_tile(4, 1, 0)
    assert moved_center is not None
    assert zone.position == (4, 1, 0)
    assert moved_positions != affected_positions
    assert center_tile.get_movement_cost(MovementMode.WALKING) == 1
    assert zone.uuid not in center_tile.get_conditions()
    assert moved_center.get_movement_cost(MovementMode.WALKING) == 2
    assert moved_center.get_conditions()[zone.uuid] is zone
    assert EventQueue.get_spatial_handlers_at((4, 1, 0))

    assert zone.deactivate(parent_event=completion)

    assert not grid.has_spatial_condition(zone.uuid)
    assert center_tile.get_movement_cost(MovementMode.WALKING) == 1
    assert moved_center.get_movement_cost(MovementMode.WALKING) == 1
    assert zone.spatial_handler_uuids == []
    for pos in affected_positions | moved_positions:
        tile = grid.get_tile(*pos)
        assert tile is not None
        assert zone.uuid not in tile.get_conditions()
        assert EventQueue.get_spatial_handlers_at(pos) == []


def test_eb_11_010_walkability_is_derived_from_the_mode_cost() -> None:
    """EB-11-010: GridMap walkability is derived from the selected mode cost."""
    reset_grid_state(width=2, height=1)
    grid = get_map()
    tile = grid.get_tile(1, 0, 0)
    assert tile is not None

    assert tile.get_movement_cost(MovementMode.WALKING) == 1
    assert grid.is_walkable(1, 0, 0)

    add_modifier(tile.edit_movement_cost(MovementMode.WALKING), Channel.SELF_STATIC, Kind.MAX, NumericalModifier.create(
            source_entity_uuid=tile.uuid,
            name="Closed",
            value=0,
        ))
    assert not grid.is_walkable(1, 0, 0)


def test_eb_11_011_explicit_object_move_replaces_old_grid_membership() -> None:
    """EB-11-011: explicit movement keeps one authoritative placement."""
    reset_grid_state(width=4, height=1)
    grid = get_map()
    crate = BaseItem(
        item_id='test.grid.crate',
        source_entity_uuid=uuid4(),
        name="Crate",
        is_pickable=False,
    )

    grid.place_object(crate.uuid, (1, 0, 0))
    grid.move_object(crate.uuid, (2, 0, 0))

    assert grid.get_object_position(crate.uuid) == (2, 0, 0)
    assert crate.uuid not in grid.get_objects_at((1, 0, 0))
    assert crate.uuid in grid.get_objects_at((2, 0, 0))


def test_eb_11_016_raw_object_removal_clears_item_floor_location_state() -> None:
    """EB-11-016: GridMap removal clears floor location without destroying items."""
    reset_grid_state(width=4, height=1)
    grid = get_map()
    observer = create_skeleton(name="Observer", position=(0, 0, 0), faction="heroes")
    raw_item = BaseItem(item_id='test.grid.raw_floor_item', source_entity_uuid=uuid4(), name="Raw Floor Item")
    raw_item.place_on_grid((1, 0, 0))
    Entity.update_all_entities_senses(max_distance=20)

    raw_tile_uuid = raw_item.tile_uuid
    assert raw_tile_uuid is not None
    assert grid.get_object_position(raw_item.uuid) == (1, 0, 0)
    assert raw_item.uuid in observer.senses.objects

    grid.remove_object(raw_item.uuid)

    assert grid.get_object_position(raw_item.uuid) is None
    assert raw_item.uuid not in grid.get_objects_at((1, 0, 0))
    assert raw_item.uuid not in observer.senses.objects
    assert raw_item.tile_uuid is None
    assert raw_item.get_position() is None
    assert BaseBlock.get(raw_item.uuid) is raw_item

    lifecycle_item = BaseItem(item_id='test.grid.lifecycle_floor_item', source_entity_uuid=uuid4(), name="Lifecycle Floor Item")
    lifecycle_item.place_on_grid((2, 0, 0))
    assert lifecycle_item.tile_uuid is not None

    lifecycle_item.destroy()

    assert grid.get_object_position(lifecycle_item.uuid) is None
    assert lifecycle_item.tile_uuid is None
    assert lifecycle_item.owner_uuid is None
    assert lifecycle_item.stored_in_uuid is None
    assert BaseBlock.get(lifecycle_item.uuid) is None


if __name__ == "__main__":
    tests = [
        test_eb_11_001_tiles_are_grid_stored_blocks_with_uuid_lookup,
        test_eb_11_002_tile_movement_modes_define_walkability,
        test_eb_11_003_dijkstra_paths_sum_tile_costs_and_can_ignore_difficult_terrain,
        test_eb_11_012_diagonal_cost_return_and_exact_max_distance_match,
        test_eb_11_021_diagonal_transitions_need_one_cardinal_bridge_route,
        test_eb_11_013_negative_coordinate_tiles_are_reachable,
        test_eb_11_004_move_action_converts_tile_cost_units_to_feet,
        test_eb_11_005_occupants_and_objects_block_walkable_tiles_polymorphically,
        test_eb_11_015_dead_entities_become_non_blocking_for_paths,
        test_eb_11_006_directional_borders_block_transitions_and_emit_metadata,
        test_eb_11_007_directional_channels_are_independent,
        test_eb_11_022_fov_cache_invalidates_when_vision_blockers_change,
        test_eb_11_017_forced_movement_and_jump_respect_directional_blockers,
        test_eb_11_008_hazards_can_be_excluded_from_safe_paths,
        test_eb_11_014_hidden_hazard_perception_change_recomputes_safe_paths,
        test_eb_11_009_geometry_and_aoe_are_grid_aware_where_needed,
        test_eb_11_018_zone_control_cone_and_line_use_directional_geometry,
        test_eb_11_020_zone_removal_cleans_spatial_handlers_terrain_and_markers,
        test_eb_11_010_walkability_is_cost_driven_not_the_legacy_flag,
        test_eb_11_011_replacing_object_position_removes_old_grid_membership,
        test_eb_11_016_raw_object_removal_clears_item_floor_location_state,
    ]

    for test in tests:
        test()
        print(f"{test.__name__}: PASS")
