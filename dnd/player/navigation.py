"""Shared seat route advice backed by native subjective walking navigation."""

from dnd.core.gridmap import get_map
from dnd.core.navigation import admit, route, route_cost, tree_box, tree_mask, tree_plane_cells
from dnd.entity import Entity
from dnd.player.choices import ApproachStep, KnownApproachRoute, PlayerChoices
from dnd.types.physical_access import PhysicalAccess


def add_known_approach_routes(actor: Entity, choices: PlayerChoices) -> PlayerChoices:
    """One search for all currently perceived creatures, never one per candidate.

    Admission is the same known-cell and free-endpoint admission as ordinary
    movement. No path through an undiscovered floor or stair is disclosed.
    """
    senses = actor.senses
    if not any(z != actor.position[2] and layer.values.any() for z, layer in senses.seen.items()):
        return choices
    grid = get_map()
    contacts = {identity: contact.position for identity, contact in senses.entities.items()
                if identity != actor.uuid and actor.is_enemy_of(identity)}
    if not contacts:
        return choices
    reached = grid.compute_paths(actor.position, max_distance=24, requesting_entity_uuid=actor.uuid, subjective=True,
        collision_blocked=senses.collision_blocked,
        directional_collision_blocked=senses.directional_collision_blocked,
        ignore_difficult_terrain=actor.ignore_difficult_terrain)
    tree = reached.tree
    known = tree_plane_cells(tree, {z: cells.visible for z, cells in senses.cells.items()}) | tree_plane_cells(tree, senses.seen)
    paths = admit(tree, known, tree_mask(tree, actor.end_blocked_cells(tree_box(tree))))
    # Advice has a 120-foot lookahead, independent of this turn's budget. Failure
    # to find a route is not a prohibition: the policy retains ordinary movement.
    answers = []
    positions = list(choices.positions)
    indexes = {point: index for index, point in enumerate(positions)}
    for identity, (x, y, z) in contacts.items():
        candidates = []
        for dx, dy in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
            destination = x+dx, y+dy, z
            cost = route_cost(paths, destination)
            if cost is not None and grid.can_reach_between(destination, (x,y,z),
                    PhysicalAccess.WEAPON, actor.uuid, subjective=True):
                candidates.append((cost, destination))
        if not candidates:
            continue
        _, destination = min(candidates)
        path = route(paths, destination)
        steps = []
        for point in path:
            if point not in indexes:
                indexes[point] = len(positions)
                positions.append(point)
            steps.append(ApproachStep(position=indexes[point], cost_feet=route_cost(reached, point)))
        answers.append(KnownApproachRoute(actor_uuid=identity, steps=tuple(steps)))
    return choices.model_copy(update={'positions': tuple(positions), 'approach_routes': tuple(answers)})
