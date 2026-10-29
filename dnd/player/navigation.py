"""Shared seat route advice backed by native subjective walking navigation."""

from dnd.core.gridmap import get_map
from dnd.core.navigation import admit, route, route_cost, tree_box, tree_mask, tree_plane_cells
from dnd.entity import Entity
from dnd.player.choices import ApproachStep, KnownApproachRoute
from dnd.types.physical_access import PhysicalAccess


def known_approach_routes(actor: Entity) -> tuple[KnownApproachRoute, ...] | None:
    """One search for all currently perceived creatures, never one per candidate.

    Admission is the same known-cell and free-endpoint admission as ordinary
    movement. No path through an undiscovered floor or stair is disclosed.
    """
    grid = get_map()
    if len(grid.cell_exists) <= 1:
        return None
    senses = actor.senses
    contacts = {identity: contact.position for identity, contact in senses.entities.items()
                if identity != actor.uuid}
    if not contacts:
        return ()
    reached = grid.compute_paths(actor.position, requesting_entity_uuid=actor.uuid, subjective=True,
        collision_blocked=senses.collision_blocked,
        directional_collision_blocked=senses.directional_collision_blocked,
        ignore_difficult_terrain=actor.ignore_difficult_terrain)
    tree = reached.tree
    known = tree_plane_cells(tree, {z: cells.visible for z, cells in senses.cells.items()}) | tree_plane_cells(tree, senses.seen)
    paths = admit(tree, known, tree_mask(tree, actor.end_blocked_cells(tree_box(tree))))
    answers = []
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
        answers.append(KnownApproachRoute(actor_uuid=identity,
            steps=tuple(ApproachStep(position=point, cost_feet=route_cost(reached, point)) for point in path)))
    return tuple(answers)
