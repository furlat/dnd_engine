"""Fixed window identities and coarse physical profiles, independent of artwork."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from dnd.content.items.authored_item_definitions import AuthoredItemDefinition
from dnd.core.creature_types import Size
from dnd.types.physical_access import ContactPassage
from dnd.types.materials import Material
from dnd.types.world import WorldEdgeChannel


@dataclass(frozen=True, slots=True)
class WindowDefinition:
    """One family with a parent wall and an optional, separate insert target."""

    wall: AuthoredItemDefinition
    insert: AuthoredItemDefinition | None
    wall_material: Material = Material.STONE
    wall_hit_points: int = 27
    insert_material: Material = Material.WOOD
    insert_hit_points: int = 12
    insert_blocked_channels: tuple[WorldEdgeChannel, ...] = (WorldEdgeChannel.MOVEMENT,)
    maximum_size: Size = Size.MEDIUM
    height_steps: int = 2
    wall_armor_class: int | None = None
    insert_armor_class: int | None = None
    hinged: bool = False
    insert_contact_height_feet: int = 0
    traversable: bool = True
    insert_contact: ContactPassage = ContactPassage.BLOCKED
    wall_visual_variants: tuple[str, ...] = ()
    insert_visual_variants: tuple[str, ...] = ()


def _grilled_window(code: str, *, material: Material = Material.STONE, maximum_size: Size = Size.MEDIUM) -> WindowDefinition:
    return WindowDefinition(
        wall_material=material, wall_hit_points=18 if material is Material.WOOD else 27,
        maximum_size=maximum_size, insert_material=Material.METAL if code in ("a4", "a5") else Material.WOOD,
        wall=AuthoredItemDefinition(
            item_id=f"environment.window.fantasy_{code}.wall",
            name=f"Window wall {code.upper()}",
            description="A wall surrounding a window opening, with its frame and sill.",
            tags=("environment", "window_frame"),
        ),
        insert=AuthoredItemDefinition(
            item_id=f"environment.window.fantasy_{code}.insert",
            name=f"Window grille {code.upper()}",
            description="A fixed grille in the opening, separate from the surrounding wall.",
            tags=("environment", "window_insert", "fixed_grille"),
        ),
    )


def _decorative_window(number: int, *, hinged: bool = False, retained: bool = False) -> WindowDefinition:
    return WindowDefinition(
        wall=AuthoredItemDefinition(item_id=f"environment.window.decorative_{number}.wall",
            name=f"Window {number} frame", description="Retained masonry, outer frame and sill.",
            tags=("environment", "window_frame")),
        insert=AuthoredItemDefinition(item_id=f"environment.window.decorative_{number}.insert",
            name=f"Window {number} {'retained bars' if retained else 'glazed sash'}",
            description=("Broken panes with retained bars; damaging this insert removes the remaining obstruction."
                if retained else "An inward-opening glazed sash with one ordinary Open/Close state."),
            tags=("environment", "window_insert")),
        maximum_size=Size.SMALL, hinged=hinged,
        insert_material=Material.METAL if number == 103 else Material.WOOD if retained else Material.GLASS,
        insert_hit_points=10 if retained else 12,
        insert_contact=ContactPassage.HAND_AND_LIGHT_WEAPONS if retained else ContactPassage.BLOCKED,
        insert_blocked_channels=(WorldEdgeChannel.MOVEMENT,) if retained else
            (WorldEdgeChannel.MOVEMENT, WorldEdgeChannel.PROPAGATION))


WINDOW_DEFINITIONS: Mapping[str, WindowDefinition] = MappingProxyType({
    "environment.window.decorative_99": WindowDefinition(
        wall=AuthoredItemDefinition(item_id="environment.window.decorative_99.wall",
            name="High window frame", description="A narrow high-sill masonry window; no ordinary walking passage.",
            tags=("environment", "window_frame")),
        insert=AuthoredItemDefinition(item_id="environment.window.decorative_99.insert",
            name="High window glass", description="Fixed glass contacted seven feet above the frame's floor.",
            tags=("environment", "window_insert", "fixed_glass")),
        insert_material=Material.GLASS, insert_hit_points=12, maximum_size=Size.SMALL,
        insert_contact_height_feet=7, traversable=False,
        insert_blocked_channels=(WorldEdgeChannel.MOVEMENT, WorldEdgeChannel.PROPAGATION)),
    "environment.window.decorative_98": _decorative_window(98, hinged=True),
    "environment.window.decorative_101": _decorative_window(101, retained=True),
    "environment.window.decorative_103": _decorative_window(103, retained=True),
    # Source Window97 has a 0.53-cell opening after the full insert breaks. SMALL
    # is the existing coarse aperture rule, not a certified fit to the artwork.
    # Glass and the three internal bars are one damage target; the outer oak
    # frame belongs to the retained masonry wall.
    "environment.window.decorative_97": WindowDefinition(
        wall=AuthoredItemDefinition(
            item_id="environment.window.decorative_97.wall",
            name="Window 97 masonry frame",
            description="A stone window surround with its fixed outer oak frame and sill.",
            tags=("environment", "window_frame"),
        ),
        insert=AuthoredItemDefinition(
            item_id="environment.window.decorative_97.insert",
            name="Window 97 glazed insert",
            description="Six glass panes and three internal wooden bars form one fixed, breakable insert.",
            tags=("environment", "window_insert", "fixed_glass"),
        ),
        insert_material=Material.GLASS, insert_hit_points=12, maximum_size=Size.SMALL,
        insert_blocked_channels=(WorldEdgeChannel.MOVEMENT, WorldEdgeChannel.PROPAGATION),
        # These source panes share the existing surround/aperture. Pigment and
        # resin select appearance, preserving transparent optics and one insert.
        insert_visual_variants=("resin_smeared", "feasting_fighting", "red_green",
            "green_nymphs", "snowy_peaks", "bathing_blue_nymphs", "dirty_unspecified"),
    ),
    "environment.window.fantasy_a4": _grilled_window("a4", maximum_size=Size.SMALL),
    "environment.window.fantasy_a5": _grilled_window("a5", maximum_size=Size.SMALL),
    "environment.window.fantasy_c4": _grilled_window("c4", material=Material.WOOD),
    "environment.window.fantasy_d16": _grilled_window("d16"),
    "environment.window.fantasy_d7": _grilled_window("d7"),
    "environment.window.fantasy_f16": _grilled_window("f16"),
    "environment.window.fantasy_f7": _grilled_window("f7"),
    "environment.window.fantasy_g7": WindowDefinition(
        wall=AuthoredItemDefinition(
            item_id="environment.window.fantasy_g7.wall",
            name="Empty window wall G7",
            description="A wall with an empty window opening; no insert fills the aperture.",
            tags=("environment", "window_frame", "empty_aperture"),
        ),
        insert=None, wall_material=Material.WOOD, wall_hit_points=18,
    ),
    "environment.window.fantasy_g8": _grilled_window("g8", material=Material.WOOD),
    "environment.window.fantasy_g9": WindowDefinition(
        wall_material=Material.WOOD, wall_hit_points=18, insert_blocked_channels=tuple(WorldEdgeChannel),
        wall=AuthoredItemDefinition(
            item_id="environment.window.fantasy_g9.wall",
            name="Shuttered window wall G9",
            description="A wall surrounding a shuttered window, with its frame and sill.",
            tags=("environment", "window_frame"),
        ),
        insert=AuthoredItemDefinition(
            item_id="environment.window.fantasy_g9.insert",
            name="Window shutter G9",
            description="A fixed wooden shutter filling the opening, separate from the wall.",
            tags=("environment", "window_insert", "shutter"),
        ),
    ),
})
