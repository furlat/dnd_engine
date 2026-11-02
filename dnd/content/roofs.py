"""Roof authoring with ordinary horizontal slabs and client-owned pitch."""

from collections.abc import Iterable
from typing import Literal
from uuid import UUID, uuid4

from dnd.core.events import EventQueue
from dnd.core.gridmap import get_map
from dnd.types.materials import Material, TileSurface, support_surface_opaque
from dnd.types.position import PlanarPosition, WorldPosition
from dnd.types.roof import RoofDefinition, RoofFeature
from dnd.world_authoring import remove_world_tile, set_world_tile


def place_roof(footprint: Iterable[PlanarPosition], *, eave_z: int,
               material: Material = Material.WOOD,
               openings: Iterable[PlanarPosition] = (),
               form: Literal["flat", "gable", "hip"] = "flat",
               ridge_axis: Literal["x", "y"] | None = None,
               covering: Literal["thatch", "clay", "slate", "plank", "shingle"] | None = None,
               gable_finish: Literal["timber", "lining"] | None = None,
               features: Iterable[RoofFeature] = (),
               author_uuid: UUID | None = None) -> tuple[WorldPosition, ...]:
    """Create one roof, preserving floors below and refusing occupied addresses.

    Openings omit the slab; no hatch actuator is created. Pitched roofs block
    across the same horizontal plane as flat roofs but offer no landing surface.
    Their visual slopes never become filled cells or native movement ramps.
    """
    roof = RoofDefinition(footprint=tuple(footprint), eave_z=eave_z, openings=tuple(openings), form=form,
                          ridge_axis=ridge_axis, covering=covering, gable_finish=gable_finish, features=tuple(features))
    surface = TileSurface(base_material=material, roof=roof)
    if not support_surface_opaque(surface):
        raise ValueError("The first roof helper requires an opaque material")
    grid = get_map()
    if any(grid.has_tile(x, y, roof.eave_z) for x, y in roof.footprint):
        raise ValueError("Roof footprint, including openings, requires free eave-level addresses")
    holes = set(roof.openings)
    cells = tuple((x, y, roof.eave_z) for x, y in roof.footprint if (x, y) not in holes)
    author = author_uuid or uuid4()
    cost = 1 if roof.form == "flat" else 0
    created = {}
    try:
        with EventQueue.batch_on_event_callbacks():
            for cell in cells:
                try:
                    set_world_tile(cell, author_uuid=author, name="Roof", surface=surface,
                                   walking_cost=cost, flying_cost=cost, require_empty=True)
                finally:
                    # Completion hooks may raise after the insertion itself.
                    if (tile := grid.get_tile(*cell)) is not None and tile.surface is surface:
                        created[cell] = tile
            if any(grid.has_tile(x, y, roof.eave_z) for x, y in holes):
                raise ValueError("Roof opening became occupied during authoring")
    except BaseException as error:
        errors = [error]
        with EventQueue.batch_on_event_callbacks():
            for cell, tile in reversed(created.items()):
                if grid.get_tile(*cell) is tile:
                    try:
                        remove_world_tile(cell, author_uuid=author)
                    except BaseException as cleanup_error:
                        errors.append(cleanup_error)
        if len(errors) > 1:
            raise BaseExceptionGroup("Roof placement and cleanup failed", errors)
        raise
    return cells
