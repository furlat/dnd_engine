"""Authored door families; physical composition is independent of their media."""

from dataclasses import dataclass
from types import MappingProxyType

from dnd.core.item_types import DoorMechanism
from dnd.types.physical_access import ContactPassage
from dnd.types.materials import Material
from dnd.types.world import WorldEdgeChannel


@dataclass(frozen=True, slots=True)
class DoorProfile:
    name: str
    material: Material
    mechanism: DoorMechanism
    hit_points: int
    supports_jammed_remnant: bool = True
    vertical_extent_steps: int = 2
    closed_channels: tuple[WorldEdgeChannel, ...] = tuple(WorldEdgeChannel)
    contact_passage: ContactPassage = ContactPassage.STRUCTURAL
    armor_class: int | None = None
    visual_variants: tuple[str, ...] = ()
    footprint_offsets: tuple[tuple[int, int], ...] = ((0, 0),)


DOOR_PROFILES = MappingProxyType({
    "environment.furniture.iron_cage": DoorProfile("Iron cage door", Material.METAL,
        DoorMechanism.SINGLE_HINGED, 27, supports_jammed_remnant=False,
        closed_channels=(WorldEdgeChannel.MOVEMENT,), contact_passage=ContactPassage.HAND_AND_LIGHT_WEAPONS,
        visual_variants=("domed",)),
    "environment.furniture.wooden_cage": DoorProfile("Wooden cage door", Material.WOOD,
        DoorMechanism.SINGLE_HINGED, 18, supports_jammed_remnant=False,
        closed_channels=(WorldEdgeChannel.MOVEMENT,), contact_passage=ContactPassage.HAND_AND_LIGHT_WEAPONS,
        visual_variants=("domed",)),
    "environment.door.wide_double": DoorProfile("Large double door", Material.WOOD,
        DoorMechanism.DOUBLE_HINGED, 18, supports_jammed_remnant=False,
        footprint_offsets=((0, 0), (0, 1), (0, 2), (0, 3))),
    "environment.door.wardrobe116.back": DoorProfile("Wardrobe back", Material.WOOD,
        DoorMechanism.SINGLE_HINGED, 18, supports_jammed_remnant=False),
    "environment.door.chewed_wood": DoorProfile("Chewed wooden door", Material.WOOD,
        DoorMechanism.SINGLE_HINGED, 10, supports_jammed_remnant=False,
        closed_channels=(WorldEdgeChannel.MOVEMENT,), contact_passage=ContactPassage.HAND_AND_LIGHT_WEAPONS),
    **{f"environment.door.{pack}_a1": DoorProfile(
        f"{pack.title()} double door", Material.WOOD, DoorMechanism.DOUBLE_HINGED, 18)
        for pack in ("fantasy", "desert")},
    **{f"environment.door.{pack}_c{index}": DoorProfile(
        f"{pack.title()} iron lift gate {index}", Material.METAL, DoorMechanism.LIFT, 27,
        closed_channels=(WorldEdgeChannel.MOVEMENT,))
        for pack in ("fantasy", "desert") for index in (1, 3, 5)},
    **{f"environment.door.desert_c{index}": DoorProfile(
        f"Desert wooden door {index}", Material.WOOD, DoorMechanism.SINGLE_HINGED, 18)
        for index in (7, 9)},
    **{f"environment.door.indoor_door_{style}": DoorProfile(
        f"{style.replace('_', ' ').title()} indoor door", Material.WOOD,
        DoorMechanism.SINGLE_HINGED, 18, supports_jammed_remnant=False,
        visual_variants=(("paired_leaf_left", "paired_leaf_right") if style == "elegant"
                         else ("cabinet_false_back", "iron_skull", "burned_working", "barred", "unbarred")
                         if style == "shabby_plain" else ()))
        for style in ("shabby", "shabby_plain", "shabby_battens", "shabby_patched",
                      "elegant", "elegant_three_panel")},
    # A curtain across an alcove (R49's hides a manikin): it hides what is behind and lets anyone
    # through; it draws aside with no swing.
    "environment.door.alcove_curtain": DoorProfile("Curtain", Material.FABRIC, DoorMechanism.LIFT, 3,
        supports_jammed_remnant=False, closed_channels=(WorldEdgeChannel.OPTICAL,),
        visual_variants=("concealed_green_bulging",)),
    # A stone door set flush in a wall: to those who haven't found it, closed and intact, it is the wall it is set
    # in (`build_secret_door`).
    "environment.door.secret_stone": DoorProfile("Secret stone door", Material.STONE, DoorMechanism.SINGLE_HINGED,
        40, supports_jammed_remnant=False, visual_variants=("sinking",)),
    # Audit drop (6-7 Dec 2026): stone, iron, palisade, obsidian, and secret bookshelf doors/gates.
    # Sliding slabs (`stone_slab`, `obsidian_slab`) use non-swinging LIFT mechanism like `alcove_curtain`;
    # client animates their lateral shift from `shared_inserts/asset.json` motion_rig metadata.
    "environment.door.stone_panel": DoorProfile("Stone panel door", Material.STONE,
        DoorMechanism.SINGLE_HINGED, 40, supports_jammed_remnant=False),
    "environment.door.stone_rune": DoorProfile("Runed stone door", Material.STONE,
        DoorMechanism.SINGLE_HINGED, 45, supports_jammed_remnant=False),
    "environment.door.stone_slab": DoorProfile("Sliding stone slab", Material.STONE,
        DoorMechanism.LIFT, 50, supports_jammed_remnant=False),
    "environment.door.stone_rune_pair": DoorProfile("Runed stone double door", Material.STONE,
        DoorMechanism.DOUBLE_HINGED, 55, supports_jammed_remnant=False),
    "environment.door.iron_plate": DoorProfile("Iron plate door", Material.METAL,
        DoorMechanism.SINGLE_HINGED, 40, supports_jammed_remnant=False),
    "environment.door.iron_strap": DoorProfile("Iron-strapped door", Material.METAL,
        DoorMechanism.SINGLE_HINGED, 32, supports_jammed_remnant=False),
    "environment.door.iron_hatch": DoorProfile("Iron hatch door", Material.METAL,
        DoorMechanism.SINGLE_HINGED, 32, supports_jammed_remnant=False),
    "environment.door.palisade_stake": DoorProfile("Palisade double gate", Material.WOOD,
        DoorMechanism.DOUBLE_HINGED, 27, supports_jammed_remnant=False),
    "environment.door.obsidian_rune": DoorProfile("Runed obsidian door", Material.STONE,
        DoorMechanism.SINGLE_HINGED, 60, supports_jammed_remnant=False),
    "environment.door.obsidian_slab": DoorProfile("Sliding obsidian slab", Material.STONE,
        DoorMechanism.LIFT, 65, supports_jammed_remnant=False),
    "environment.door.obsidian_rune_pair": DoorProfile("Runed obsidian double door", Material.STONE,
        DoorMechanism.DOUBLE_HINGED, 70, supports_jammed_remnant=False),
    "environment.door.obsidian_grate": DoorProfile("Obsidian lift grate", Material.STONE,
        DoorMechanism.LIFT, 50, supports_jammed_remnant=False,
        closed_channels=(WorldEdgeChannel.MOVEMENT,), contact_passage=ContactPassage.HAND_AND_LIGHT_WEAPONS),
    "environment.door.bookshelf_secret": DoorProfile("Secret bookshelf door", Material.WOOD,
        DoorMechanism.SINGLE_HINGED, 18, supports_jammed_remnant=False),
})
