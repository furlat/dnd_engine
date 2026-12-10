"""Neutral static and built-map checks for exact encounter recipes."""

from __future__ import annotations

from collections.abc import Mapping
import heapq

from dnd.core.base_block import BaseBlock
from dnd.core.content.battlefields import BattlefieldDefinition
from dnd.core.content.encounters import (
    EncounterCompatibilityCode,
    EncounterCompatibilityIssue,
    EncounterCompatibilityPhase,
    EncounterCompatibilityReport,
    EncounterCompatibilitySeverity,
    EncounterRecipe,
)
from dnd.core.gridmap import GridMap
from dnd.types.position import WorldPosition
from dnd.core.world_edges import (
    progressive_elevation_transition, transition_axis, world_edge_contribution_allows,
)
from dnd.types.world import MovementMode, WorldEdgeChannel


ResolvedRosterPositions = dict[str, dict[str, WorldPosition]]


def resolve_encounter_positions(
    recipe: EncounterRecipe,
) -> tuple[
    ResolvedRosterPositions,
    tuple[EncounterCompatibilityIssue, ...],
]:
    """Resolve every member role through its selected neutral zone."""
    zones = {
        zone.zone_id: zone for zone in recipe.deployment.zones
    }
    resolved: ResolvedRosterPositions = {}
    issues: list[EncounterCompatibilityIssue] = []
    for roster_slot in recipe.roster_slots:
        zone = zones[roster_slot.deployment_zone_id]
        explicit = {
            role_slot.role: role_slot.position
            for role_slot in zone.role_slots
        }
        selected_roles = {
            member.deployment_role
            for member in roster_slot.roster.members
        }
        claimed_explicit_positions = {
            position
            for role, position in explicit.items()
            if role in selected_roles
        }
        fallback_positions = tuple(
            position
            for position in zone.ordered_slots
            if position not in claimed_explicit_positions
        )
        fallback_index = 0
        positions: dict[str, WorldPosition] = {}
        for member in roster_slot.roster.members:
            position = explicit.get(member.deployment_role)
            if position is None and fallback_index < len(fallback_positions):
                position = fallback_positions[fallback_index]
                fallback_index += 1
            if position is None:
                issues.append(EncounterCompatibilityIssue(
                    code=EncounterCompatibilityCode.MISSING_ROLE_SLOT,
                    severity=EncounterCompatibilitySeverity.HARD,
                    message=(
                        f"Deployment {recipe.deployment.deployment_id!r} "
                        f"has no slot for role "
                        f"{member.deployment_role!r}."
                    ),
                    roster_slot_id=roster_slot.roster_slot_id,
                    member_id=member.member_id,
                ))
                continue
            positions[member.member_id] = position
        resolved[roster_slot.roster_slot_id] = positions
    return resolved, tuple(issues)


def check_encounter_compatibility(
    recipe: EncounterRecipe,
    battlefield: BattlefieldDefinition,
    *,
    available_character_ids: frozenset[str] = frozenset(),
) -> EncounterCompatibilityReport:
    """Run deterministic checks that do not construct engine state."""
    issues: list[EncounterCompatibilityIssue] = []
    if (
        recipe.battlefield_id != battlefield.battlefield_id
        or recipe.deployment.battlefield_id != battlefield.battlefield_id
    ):
        issues.append(EncounterCompatibilityIssue(
            code=EncounterCompatibilityCode.BATTLEFIELD_MISMATCH,
            severity=EncounterCompatibilitySeverity.HARD,
            message=(
                f"Encounter/deployment target "
                f"{recipe.battlefield_id!r}/"
                f"{recipe.deployment.battlefield_id!r}, not "
                f"{battlefield.battlefield_id!r}."
            ),
        ))

    capabilities = set(battlefield.capabilities)
    zones = {
        zone.zone_id: zone for zone in recipe.deployment.zones
    }
    for roster_slot in recipe.roster_slots:
        roster = roster_slot.roster
        zone = zones[roster_slot.deployment_zone_id]
        capacity = zone.max_members or len(zone.ordered_slots)
        if len(roster.members) > capacity:
            issues.append(EncounterCompatibilityIssue(
                code=EncounterCompatibilityCode.MEMBER_CAPACITY,
                severity=EncounterCompatibilitySeverity.HARD,
                message=(
                    f"Roster {roster_slot.roster_slot_id!r} has "
                    f"{len(roster.members)} members but zone "
                    f"{zone.zone_id!r} has capacity {capacity}."
                ),
                roster_slot_id=roster_slot.roster_slot_id,
            ))
        for capability in sorted(
            set(roster.required_battlefield_capabilities) - capabilities,
        ):
            issues.append(EncounterCompatibilityIssue(
                code=EncounterCompatibilityCode.MISSING_CAPABILITY,
                severity=EncounterCompatibilitySeverity.HARD,
                message=(
                    f"Roster {roster.roster_id!r} requires absent "
                    f"battlefield capability {capability!r}."
                ),
                roster_slot_id=roster_slot.roster_slot_id,
            ))
        for capability in sorted(
            set(roster.forbidden_battlefield_capabilities) & capabilities,
        ):
            issues.append(EncounterCompatibilityIssue(
                code=EncounterCompatibilityCode.FORBIDDEN_CAPABILITY,
                severity=EncounterCompatibilitySeverity.HARD,
                message=(
                    f"Roster {roster.roster_id!r} forbids battlefield "
                    f"capability {capability!r}."
                ),
                roster_slot_id=roster_slot.roster_slot_id,
            ))
        for member in roster.members:
            source = member.source
            if (
                source.kind == "owned_character"
                and str(source.character_id) not in available_character_ids
            ):
                issues.append(EncounterCompatibilityIssue(
                    code=EncounterCompatibilityCode.MISSING_CHARACTER,
                    severity=EncounterCompatibilitySeverity.HARD,
                    message=(
                        f"Character {source.character_id} was not resolved "
                        "before encounter construction."
                    ),
                    roster_slot_id=roster_slot.roster_slot_id,
                    member_id=member.member_id,
                ))

    positions, position_issues = resolve_encounter_positions(recipe)
    issues.extend(position_issues)
    active_positions = [
        (
            roster_slot_id,
            member_id,
            position,
        )
        for roster_slot_id, member_positions in positions.items()
        for member_id, position in member_positions.items()
    ]
    coordinates = [row[2] for row in active_positions]
    if len(coordinates) != len(set(coordinates)):
        issues.append(EncounterCompatibilityIssue(
            code=EncounterCompatibilityCode.DUPLICATE_SPAWN,
            severity=EncounterCompatibilitySeverity.HARD,
            message="Two active encounter members share a spawn coordinate.",
        ))
    for roster_slot_id, member_id, position in active_positions:
        x, y, _ = position
        ox, oy = battlefield.origin
        if not (ox <= x < ox + battlefield.width and oy <= y < oy + battlefield.height):
            issues.append(EncounterCompatibilityIssue(
                code=EncounterCompatibilityCode.OUT_OF_BOUNDS_SPAWN,
                severity=EncounterCompatibilitySeverity.HARD,
                message=(
                    f"Member {member_id!r} resolves outside the battlefield."
                ),
                roster_slot_id=roster_slot_id,
                member_id=member_id,
                position=position,
            ))
    return EncounterCompatibilityReport(
        encounter_recipe_digest=recipe.recipe_digest,
        battlefield_id=battlefield.battlefield_id,
        deployment_id=recipe.deployment.deployment_id,
        phase=EncounterCompatibilityPhase.STATIC,
        issues=tuple(issues),
        admitted=not any(
            issue.severity is EncounterCompatibilitySeverity.HARD
            for issue in issues
        ),
    )


def check_built_encounter_compatibility(
    static_report: EncounterCompatibilityReport,
    recipe: EncounterRecipe,
    grid: GridMap,
) -> EncounterCompatibilityReport:
    """Extend static preflight with occupancy and traversability checks."""
    if not static_report.admitted:
        return static_report.model_copy(update={
            "phase": EncounterCompatibilityPhase.BUILT,
        })
    issues = list(static_report.issues)
    positions, _ = resolve_encounter_positions(recipe)
    for roster_slot_id, member_positions in positions.items():
        for member_id, position in member_positions.items():
            if not grid.is_walkable_for(position[0], position[1], position[2]):
                issues.append(EncounterCompatibilityIssue(
                    code=EncounterCompatibilityCode.BLOCKED_SPAWN,
                    severity=EncounterCompatibilitySeverity.HARD,
                    message=(
                        f"Member {member_id!r} resolves to a blocked spawn."
                    ),
                    roster_slot_id=roster_slot_id,
                    member_id=member_id,
                    position=position,
                ))
            if grid.get_entities_at(position):
                issues.append(EncounterCompatibilityIssue(
                    code=EncounterCompatibilityCode.OCCUPIED_SPAWN,
                    severity=EncounterCompatibilitySeverity.HARD,
                    message=(
                        f"Member {member_id!r} resolves to an occupied spawn."
                    ),
                    roster_slot_id=roster_slot_id,
                    member_id=member_id,
                    position=position,
                ))

    if not _has_cross_faction_path(
        positions,
        {
            slot.roster_slot_id: slot.faction_id
            for slot in recipe.roster_slots
        },
        grid,
    ):
        issues.append(EncounterCompatibilityIssue(
            code=EncounterCompatibilityCode.UNREACHABLE_FACTIONS,
            severity=EncounterCompatibilitySeverity.HARD,
            message=(
                "No traversable relationship exists between hostile "
                "encounter factions."
            ),
        ))
    return static_report.model_copy(update={
        "phase": EncounterCompatibilityPhase.BUILT,
        "issues": tuple(issues),
        "admitted": not any(
            issue.severity is EncounterCompatibilitySeverity.HARD
            for issue in issues
        ),
    })


def _has_cross_faction_path(
    positions: Mapping[str, Mapping[str, WorldPosition]],
    faction_by_roster_slot: Mapping[str, str],
    grid: GridMap,
) -> bool:
    roster_slots = tuple(positions)
    hostile_pairs = tuple(
        (first, second)
        for index, first in enumerate(roster_slots)
        for second in roster_slots[index + 1:]
        if faction_by_roster_slot[first] != faction_by_roster_slot[second]
    )
    if not hostile_pairs:
        return True
    # Avoid unbounded full-map Dijkstra allocations (max_distance=None) on giant multi-level maps.
    is_large_map = grid.tile_count() > 20_000 or grid.width * grid.height > 64_000
    for first, second in hostile_pairs:
        for first_position in positions[first].values():
            for second_position in positions[second].values():
                if is_large_map:
                    span = (
                        abs(first_position[0] - second_position[0])
                        + abs(first_position[1] - second_position[1])
                        + abs(first_position[2] - second_position[2]) * 5
                    )
                    max_dist: int | None = max(40, span * 3 + 20)
                else:
                    max_dist = None
                if grid.get_path(first_position, second_position, max_distance=max_dist) is not None:
                    return True
    return any(
        _has_interactable_topology_path(
            grid,
            first_position,
            second_position,
        )
        for first, second in hostile_pairs
        for first_position in positions[first].values()
        for second_position in positions[second].values()
    )


def _has_interactable_topology_path(
    grid: GridMap,
    start: WorldPosition,
    end: WorldPosition,
) -> bool:
    """Return connectivity after treating closed open-state objects as usable.

    A closed door is not a permanently disconnected battlefield: combatants
    can reach and open it. This pure topology walk ignores only blockers that
    explicitly expose a closed spatial-open state, while retaining terrain,
    walls, and all other cell/directional blockers.
    """
    if not _topology_cell_walkable(grid, start) or not _topology_cell_walkable(grid, end):
        return False

    def _heuristic(pos: WorldPosition) -> int:
        return max(abs(pos[0] - end[0]), abs(pos[1] - end[1])) + abs(pos[2] - end[2])

    pending: list[tuple[int, int, WorldPosition]] = [(_heuristic(start), 0, start)]
    visited = {start}
    while pending:
        _, steps, current = heapq.heappop(pending)
        if current == end:
            return True
        next_steps = steps + 1
        for dx, dy in (
            (-1, -1),
            (-1, 0),
            (-1, 1),
            (0, -1),
            (0, 1),
            (1, -1),
            (1, 0),
            (1, 1),
        ):
            for support in grid.supports_at(current[0] + dx, current[1] + dy):
                candidate = support.position
                if candidate in visited:
                    continue
                if not _topology_transition_allows(grid, current, candidate):
                    continue
                visited.add(candidate)
                heapq.heappush(pending, (next_steps + _heuristic(candidate), next_steps, candidate))
        for connector in grid.get_connectors_at(current):
            if not connector.enabled or not grid.connector_supports_are_current(connector):
                continue
            first, second = connector.endpoints
            candidate = (second.position if current == first.position else
                         first.position if connector.bidirectional else None)
            if candidate is None or candidate in visited or not _topology_cell_walkable(grid, candidate):
                continue
            # This preflight asks whether the authored route can be opened, not
            # whether a particular actor can afford its action or movement cost.
            if connector.aperture is not None and not _topology_transition_allows(grid, current, candidate):
                continue
            visited.add(candidate)
            heapq.heappush(pending, (next_steps + _heuristic(candidate), next_steps, candidate))
    return False


def _topology_transition_allows(
    grid: GridMap,
    from_position: WorldPosition,
    to_position: WorldPosition,
) -> bool:
    if not _topology_cell_walkable(grid, to_position):
        return False
    dx = to_position[0] - from_position[0]
    dy = to_position[1] - from_position[1]
    if max(abs(dx), abs(dy)) != 1:
        return False
    if dx == 0 or dy == 0:
        return _topology_cardinal_transition_allows(
            grid,
            from_position,
            to_position,
        )
    source = grid.get_tile(*from_position)
    destination = grid.get_tile(*to_position)
    if source is None or destination is None or source.height != destination.height:
        return False
    bridges = (
        (from_position[0] + dx, from_position[1], from_position[2]),
        (from_position[0], from_position[1] + dy, from_position[2]),
    )
    return any(
        _topology_cell_walkable(grid, bridge)
        and _topology_cardinal_transition_allows(
            grid,
            from_position,
            bridge,
        )
        and _topology_cardinal_transition_allows(
            grid,
            bridge,
            to_position,
        )
        for bridge in bridges
    )


def _topology_cell_walkable(
    grid: GridMap,
    position: WorldPosition,
) -> bool:
    tile = grid.get_tile(*position)
    if tile is None or tile.blocks_walking():
        return False
    for object_uuid in grid.get_objects_at(position):
        block = BaseBlock.get(object_uuid)
        if block is None or not block.blocks_walking():
            continue
        if block.get_spatial_open_state() is False:
            continue
        return False
    return True


def _topology_cardinal_transition_allows(
    grid: GridMap,
    from_position: WorldPosition,
    to_position: WorldPosition,
) -> bool:
    if (
        abs(to_position[0] - from_position[0])
        + abs(to_position[1] - from_position[1])
        != 1
    ):
        return False
    if grid.get_tile(*from_position) is None or grid.get_tile(*to_position) is None:
        return False
    edge = grid.get_world_edge(from_position, to_position)
    if edge.elevation_delta_steps != 0 and not progressive_elevation_transition(
        edge.source_height_steps, edge.source_surface_kind, edge.source_slope_axis,
        edge.destination_height_steps, edge.destination_surface_kind, edge.destination_slope_axis,
        transition_axis(from_position, to_position),
    ):
        return False
    for contribution in (*edge.exit_contributions, *edge.entry_contributions):
        provider = BaseBlock.get(contribution.provider_uuid)
        if provider is not None and provider.get_spatial_open_state() is False:
            continue
        if not world_edge_contribution_allows(
            contribution, WorldEdgeChannel.MOVEMENT,
            source_height=edge.source_height_steps, destination_height=edge.destination_height_steps,
            movement_mode=MovementMode.WALKING,
        ):
            return False
    return True


__all__ = [
    "ResolvedRosterPositions",
    "check_built_encounter_compatibility",
    "check_encounter_compatibility",
    "resolve_encounter_positions",
]
