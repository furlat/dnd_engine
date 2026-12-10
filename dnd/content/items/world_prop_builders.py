"""Selected furniture profiles composed from ordinary item and terrain owners."""

from dataclasses import dataclass
from typing import Literal
from types import MappingProxyType
from uuid import UUID, uuid4

from dnd.blocks.base_item import BaseItem, WorldItem
from dnd.content.items.object_defenses import OBJECT_ARMOR_CLASS_BY_MATERIAL
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition, Duration
from dnd.core.condition_types import ConditionCategory, DurationType
from dnd.core.content.identities import ContentDefinitionKind, ContentRef
from dnd.core.events import Event
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemDestructionProfile, ItemIntegrity
from dnd.items.environment_interactables import LootAllAction, StorageChest
from dnd.core.concealment_types import ConcealedAspect
from dnd.items.concealment import install_concealment
from dnd.items.shoving import SHOVEABLE_TAG
from dnd.items.water_fixtures import DRY_TAP_TAG, WATER_PUMP_TAG
from dnd.items.visual_variants import ItemVisualVariantParameters, checked_item_variant
from dnd.spatial.area_conditions import AreaCondition
from dnd.types.materials import Material
from dnd.types.spatial_effects import SpatialEffectLayer, SpatialEffectOccupancyPolicy
from dnd.types.world_placement import WorldPlacementKind, WorldPlacementSpec


@dataclass(frozen=True, slots=True)
class WorldPropProfile:
    name: str
    description: str
    destroyed_name: str
    destroyed_description: str
    footprint_offsets: tuple[tuple[int, int], ...]
    material: Material = Material.WOOD
    hit_points: int = 18
    difficult_debris: bool = False
    vertical_extent_steps: int = 1
    destroyed_vertical_extent_steps: int = 1
    blocks_optics: bool = False
    blocks_propagation: bool = False
    blocks_movement: bool = True
    occupies_bands: bool = True
    armor_class: int | None = None
    visual_variants: tuple[str, ...] = ()
    shoveable: bool = True
    water: Literal["pump", "dry"] | None = None
    pickable: bool = False
    open_storage: bool = False       # open stock (cargo, market stalls, shelves): `build_open_storage_prop`
    static_looks: tuple[str, ...] = ()  # looks drawn without stock states: no display recipe


WORLD_PROP_PROFILES = MappingProxyType({
    # Gameplay dimensions are authored in five-foot cells, independent of image pixels.
    "environment.vegetation.groundcover": WorldPropProfile(
        "Leafy groundcover", "A low patch of leaves growing across the ground.",
        "Trampled groundcover", "Torn leaves remain on the ground.", ((0, 0),),
        material=Material.WOOD, hit_points=3, blocks_movement=False, occupies_bands=False,
        shoveable=False, visual_variants=("patch_1", "patch_2", "patch_3", "patch_4", "patch_5", "patch_6", "patch_7")),
    "environment.vegetation.grassy_shrub": WorldPropProfile(
        "Grassy shrub", "A compact clump of grass and leafy stems, below head height.",
        "Cut grassy shrub", "Cut stems lie on the passable ground.", ((0, 0),),
        material=Material.WOOD, hit_points=5, blocks_movement=False, occupies_bands=False,
        shoveable=False, visual_variants=("clump_1", "clump_2", "clump_3", "clump_4", "clump_5", "clump_6")),
    "environment.vegetation.broadleaf_tree": WorldPropProfile(
        "Broadleaf tree", "A rooted tree with a thick trunk and leafy crown.",
        "Felled broadleaf tree", "Broken wood and branches make difficult terrain.", ((0, 0),),
        hit_points=40, vertical_extent_steps=3, blocks_optics=True, blocks_propagation=True,
        difficult_debris=True, shoveable=False, visual_variants=("round_crown", "tall_crown", "spreading_crown", "autumn")),
    "environment.vegetation.conifer": WorldPropProfile(
        "Conifer", "A rooted evergreen with a dense spire of branches.",
        "Felled conifer", "Broken trunk and evergreen branches make difficult terrain.", ((0, 0),),
        hit_points=35, vertical_extent_steps=3, blocks_optics=True, blocks_propagation=True,
        difficult_debris=True, shoveable=False, visual_variants=("slender", "broad_boughs", "wide", "snow", "snow_heavy")),
    "environment.vegetation.bare_tree": WorldPropProfile(
        "Bare tree", "A leafless rooted trunk with spreading bare branches.",
        "Felled bare tree", "Splintered trunk and branches make difficult terrain.", ((0, 0),),
        hit_points=25, vertical_extent_steps=3, blocks_propagation=True, difficult_debris=True,
        shoveable=False, visual_variants=("forked", "branching", "snow")),
    "environment.vegetation.tree_stump": WorldPropProfile(
        "Tree stump", "A low rooted remainder of a tree trunk.",
        "Splintered stump", "Wood fragments leave the floor passable.", ((0, 0),),
        hit_points=15, shoveable=False, visual_variants=("cut", "leafy_broken")),
    "environment.vegetation.clipped_shrub": WorldPropProfile(
        "Clipped shrub", "A rounded shrub trimmed below standing eye height.",
        "Cut shrub", "Cut branches and leaves lie on the ground.", ((0, 0),),
        hit_points=10, blocks_propagation=True, shoveable=False),
    "environment.vegetation.low_hedge": WorldPropProfile(
        "Low hedge", "A dense low hedge occupying one garden cell.",
        "Cut hedge", "Cut branches make difficult terrain.", ((0, 0),),
        hit_points=15, blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("straight", "corner")),
    "environment.vegetation.tall_hedge": WorldPropProfile(
        "Tall hedge", "A dense tall hedge occupying one garden cell and screening sight.",
        "Cut tall hedge", "Cut branches make difficult terrain.", ((0, 0),),
        hit_points=20, vertical_extent_steps=2, blocks_optics=True, blocks_propagation=True,
        difficult_debris=True, shoveable=False, visual_variants=("straight", "corner")),
    "environment.furniture.low_stone_remnant": WorldPropProfile(
        "Low stone remnant", "Low broken masonry occupying one floor cell.",
        "Crumbled masonry", "Loose masonry makes passable difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=20, blocks_propagation=True,
        difficult_debris=True, shoveable=False, visual_variants=("irregular", "triangular", "timber_braced")),
    "environment.furniture.crystal_outcrop": WorldPropProfile(
        "Crystal outcrop", "A cluster of colored mineral crystals with no innate magical effect.",
        "Shattered crystals", "Mineral fragments make passable difficult terrain.", ((0, 0),),
        material=Material.GLASS, hit_points=12, blocks_propagation=True,
        difficult_debris=True, shoveable=False, visual_variants=("blue", "red", "purple")),
    "environment.furniture.open_stone_well": WorldPropProfile(
        "Open stone well", "A round stone well providing clean water through the existing water-draw action.",
        "Broken stone well", "Broken masonry seals the well mouth; no water can be drawn.", ((0, 0),),
        material=Material.STONE, hit_points=30, water="pump", shoveable=False),
    "environment.furniture.stone_basin": WorldPropProfile(
        "Stone basin", "A round stone basin; its red-stained appearance supplies no drinkable resource.",
        "Broken stone basin", "Broken stone fragments leave the floor passable.", ((0, 0),),
        material=Material.STONE, hit_points=20, shoveable=False, visual_variants=("empty", "red_liquid")),
    "environment.furniture.hanging_utensils": WorldPropProfile(
        "Hanging utensils", "Kitchen utensils hanging from a fixed wall bar.",
        "Fallen utensils", "Broken bar and utensils lie below the wall.", ((0, 0),),
        material=Material.METAL, hit_points=10, blocks_movement=False, occupies_bands=False, shoveable=False),
    "environment.furniture.wall_shelves": WorldPropProfile(
        "Wall shelves", "Two wall-mounted shelves holding optional real inventory.",
        "Broken wall shelves", "Broken shelves lie below the wall; their contents spill onto the floor.", ((0, 0),),
        hit_points=12, blocks_movement=False, occupies_bands=False, shoveable=False, open_storage=True),
    "environment.furniture.papers_and_ink": WorldPropProfile(
        "Papers and ink", "Loose papers and an inkpot.",
        "Ruined papers and ink", "Torn papers and spilled ink remain.", ((0, 0),),
        material=Material.FABRIC, hit_points=2, blocks_movement=False, occupies_bands=False,
        shoveable=False, pickable=True),
    "environment.furniture.tableware": WorldPropProfile(
        "Tableware", "Loose dishes and cups.",
        "Broken tableware", "Broken dishes leave the floor passable.", ((0, 0),),
        material=Material.GLASS, hit_points=3, blocks_movement=False, occupies_bands=False,
        shoveable=False, pickable=True),
    "environment.furniture.wash_basin": WorldPropProfile(
        "Wash basin", "A portable empty basin, without an automatic water supply.",
        "Broken wash basin", "Broken basin pieces leave the floor passable.", ((0, 0),),
        hit_points=8, blocks_movement=False, occupies_bands=False, shoveable=False, pickable=True),
    "environment.furniture.windmill": WorldPropProfile(
        "Windmill", "A stationary mill with its sails.",
        "Collapsed windmill", "Broken mill timbers make difficult terrain.", ((0, 0), (0, 1), (1, 0), (1, 1)),
        hit_points=50, vertical_extent_steps=4, blocks_optics=True, blocks_propagation=True,
        difficult_debris=True, shoveable=False, visual_variants=("design_1", "design_2")),
    "environment.furniture.crossbow_turret": WorldPropProfile(
        "Crossbow turret", "A fixed crossbow mechanism aimed down a lane, fired from a rear control.",
        "Broken crossbow turret", "Broken limbs and stand pieces make difficult terrain.", ((0, 0),),
        hit_points=25, vertical_extent_steps=2, difficult_debris=True, shoveable=False),
    "environment.furniture.bone_pile": WorldPropProfile(
        "Scattered bones", "A scatter of old bones and skulls on the floor.",
        "Crushed bones", "Bone fragments remain scattered across the floor.",
        ((0, 0),), material=Material.BONE, hit_points=5,
        blocks_movement=False, occupies_bands=False, shoveable=False),
    "environment.furniture.washstand": WorldPropProfile(
        "Washstand", "A wooden stand supporting a wash basin; it has no piped water supply.",
        "Broken washstand", "Broken legs and a cracked basin leave the floor passable.",
        ((0, 0),), hit_points=12),
    "environment.furniture.roofed_well": WorldPropProfile(
        "Roofed well", "A stone well with a wooden roof and a working clean-water draw mechanism.",
        "Collapsed well", "Broken masonry and roof timbers cover the sealed well mouth.",
        ((0, 0),), material=Material.STONE, hit_points=30, vertical_extent_steps=2,
        difficult_debris=True, blocks_propagation=True, shoveable=False, water="pump",
        visual_variants=("snow",)),
    "environment.furniture.pitched_tent": WorldPropProfile(
        "Pitched tent", "A small pegged canvas tent occupying two floor spaces.",
        "Collapsed tent", "Torn canvas and poles make the floor difficult terrain.",
        ((0, 0), (1, 0)), material=Material.FABRIC, hit_points=10,
        difficult_debris=True, blocks_optics=True, blocks_propagation=True, shoveable=False,
        visual_variants=("red", "olive", "charcoal", "patched")),
    "environment.furniture.pavilion_tent": WorldPropProfile(
        "Pavilion tent", "A pegged square canvas pavilion with hanging side curtains.",
        "Collapsed pavilion", "Torn curtains and poles make the floor difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.FABRIC, hit_points=15,
        vertical_extent_steps=2, difficult_debris=True, blocks_optics=True,
        blocks_propagation=True, shoveable=False, visual_variants=("red",)),
    "environment.furniture.gallows": WorldPropProfile(
        "Gallows", "A fixed timber scaffold with a crossbeam and hanging rope.",
        "Collapsed gallows", "Splintered posts and platform boards make difficult terrain.",
        ((0, 0), (1, 0)), hit_points=30, vertical_extent_steps=3,
        difficult_debris=True, shoveable=False),
    "environment.furniture.low_wooden_platform": WorldPropProfile(
        "Low wooden platform", "A low braced wooden work platform occupying two floor spaces.",
        "Broken platform", "Split boards and braces make difficult terrain.",
        ((0, 0), (1, 0)), hit_points=24, difficult_debris=True),
    "environment.furniture.lifting_frame": WorldPropProfile(
        "Lifting frame", "A stationary wooden lifting frame with a drum, chain and hook.",
        "Broken lifting frame", "Timbers and slack chain make difficult terrain.",
        ((0, 0), (1, 0)), hit_points=27, vertical_extent_steps=3,
        difficult_debris=True, shoveable=False),
    "environment.furniture.sailboat": WorldPropProfile(
        "Moored sailboat", "A stationary small wooden boat with a mast and raised sail.",
        "Broken sailboat", "Split planking, mast and canvas make difficult terrain.",
        ((0, 0), (1, 0), (2, 0)), hit_points=30, vertical_extent_steps=3,
        difficult_debris=True, shoveable=False),
    "environment.furniture.cargo_boat": WorldPropProfile(
        "Moored cargo boat", "A stationary wooden cargo boat with decorative crates.",
        "Broken cargo boat", "Broken hull planking and crates make difficult terrain.",
        ((0, 0), (1, 0), (2, 0)), hit_points=30, difficult_debris=True,
        blocks_propagation=True, shoveable=False, open_storage=True),
    "environment.furniture.lookout_tower": WorldPropProfile(
        "Lookout tower", "A fixed timber scaffold with a raised platform and a decorative side ladder.",
        "Collapsed lookout tower", "Broken posts and platform boards make difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)), hit_points=40,
        vertical_extent_steps=4, difficult_debris=True, shoveable=False,
        visual_variants=("red_banner",)),
    "environment.furniture.wooden_ladder": WorldPropProfile(
        "Wooden ladder", "A propped wooden ladder with narrow rails and evenly spaced rungs.",
        "Broken ladder", "Split rails and rungs leave the floor passable.",
        ((0, 0),), hit_points=12, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False),
    "environment.furniture.stone_forge": WorldPropProfile(
        "Stone forge", "A forge hearth with a tall stone back and shallow fire bowl.",
        "Broken forge", "Cracked masonry makes difficult terrain.",
        ((0, 0),), material=Material.STONE, hit_points=27,
        vertical_extent_steps=2, difficult_debris=True, blocks_optics=True,
        blocks_propagation=True, shoveable=False),
    "environment.furniture.wheeled_siege_frame": WorldPropProfile(
        "Wheeled siege frame", "A parked timber mechanism with large wheels and a projecting frame.",
        "Broken siege frame", "Shattered wheels and timbers make difficult terrain.",
        ((0, 0), (1, 0)), hit_points=27, vertical_extent_steps=2, difficult_debris=True),
    "environment.furniture.hanging_shop_sign": WorldPropProfile(
        "Hanging shop sign", "A round emblem board suspended from two short chains.",
        "Broken shop sign", "Fragments of the emblem board lie against the wall.",
        ((0, 0),), hit_points=8, blocks_movement=False, occupies_bands=False,
        shoveable=False, visual_variants=("square_cutout", "crossed_emblem", "round_emblem",
                                        "notched_emblem", "clustered_emblem", "oval_inset")),
    "environment.furniture.hanging_banner": WorldPropProfile(
        "Hanging banner", "A narrow blue-gray cloth banner hanging from a horizontal rod.",
        "Torn banner", "Torn cloth hangs from its rod.",
        ((0, 0),), material=Material.FABRIC, hit_points=3, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("long_pointed", "short_pointed", "tapered", "tattered")),
    "environment.furniture.arcane_fork": WorldPropProfile(
        "Arcane fork apparatus", "A fixed fork-shaped apparatus on a circular pedestal.",
        "Broken arcane fork", "Bent prongs and fragments remain on the pedestal.",
        ((0, 0),), material=Material.METAL, hit_points=18, shoveable=False,
        visual_variants=("earth", "stone", "wood")),
    "environment.furniture.rat_nest": WorldPropProfile(
        "Rat nest", "A low heap of pillows, blankets, discarded clothes and paper.",
        "Scattered rat bedding", "Scattered fabric and paper remain on the floor.",
        ((0, 0),), material=Material.FABRIC, hit_points=5, blocks_movement=False,
        occupies_bands=False, shoveable=False),
    "environment.furniture.monster_nest": WorldPropProfile(
        "Monster nest", "A low two-by-two heap of fallen furniture, rugs, clothes and refuse.",
        "Scattered nest", "Furniture scraps and fabric remain on the floor.",
        ((0, 0), (0, 1), (1, 0), (1, 1)), material=Material.FABRIC, hit_points=10,
        blocks_movement=False, occupies_bands=False, shoveable=False),
    "environment.furniture.garbage_pile": WorldPropProfile(
        "Garbage pile", "A low heap of dirt, discarded rags and refuse.",
        "Scattered refuse", "Dirt and rag scraps remain on the floor.",
        ((0, 0),), material=Material.EARTH, hit_points=5, blocks_movement=False,
        occupies_bands=False, shoveable=False),
    "environment.furniture.bed": WorldPropProfile(
        name="Wooden bed", description="A wooden bed occupying two floor spaces.",
        destroyed_name="Broken wooden bed",
        destroyed_description="Collapsed wood and bedding; passable difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), difficult_debris=True,
        visual_variants=('green_bedding', 'red_white_striped_bedding', 'blue_white_diamond_bedding'),
    ),
    "environment.furniture.table": WorldPropProfile(
        name="Wooden table", description="A small wooden table occupying one floor space.",
        destroyed_name="Broken wooden table",
        destroyed_description="Collapsed wooden fragments; the space is passable.",
        footprint_offsets=((0, 0),),
    ),
    "environment.furniture.wardrobe": WorldPropProfile(
        name='Wooden wardrobe', description='A tall closed wooden wardrobe with a solid back.',
        destroyed_name='Broken wooden wardrobe',
        destroyed_description='Broken wooden wardrobe; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
        visual_variants=('knife_slashed',),
    ),
    "environment.furniture.bookshelf": WorldPropProfile(
        name='Bookshelf', description='A tall wooden bookcase filled with decorative books.',
        destroyed_name='Broken bookshelf',
        destroyed_description='Broken bookshelf; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=22,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
        visual_variants=('small', 'large', 'execution_logs'),
    ),
    "environment.furniture.writing_desk": WorldPropProfile(
        name='Writing desk', description='A wooden writing desk with papers and an inkpot.',
        destroyed_name='Broken writing desk',
        destroyed_description='Broken writing desk; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=18,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        visual_variants=("desk",),
    ),
    "environment.furniture.bedside_stand": WorldPropProfile(
        name='Bedside stand', description='A small wooden stand for a bedside.',
        destroyed_name='Broken bedside stand',
        destroyed_description='Broken bedside stand; the remains leave passable floor.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=12,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.work_stool": WorldPropProfile(
        name='Work stool', description='A low wooden workshop stool.',
        destroyed_name='Broken work stool',
        destroyed_description='Broken work stool; the remains leave passable floor.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=8,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        visual_variants=("stool",),
    ),
    "environment.furniture.storage_shelving": WorldPropProfile(
        name='Storage shelving', description='Tall backed wooden shelves for household storage.',
        destroyed_name='Broken storage shelving',
        destroyed_description='Broken storage shelving; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=22,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
        visual_variants=("shelf",),
    ),
    "environment.furniture.ingredient_shelves": WorldPropProfile(
        name='Ingredient shelves', description='A tall wooden shelf holding decorative ingredient jars.',
        destroyed_name='Broken ingredient shelves',
        destroyed_description='Broken ingredient shelves; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=20,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
    ),
    "environment.furniture.preparation_counter": WorldPropProfile(
        name='Preparation counter', description='A low wooden preparation counter.',
        destroyed_name='Broken preparation counter',
        destroyed_description='Broken preparation counter; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=20,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
    ),
    # Its own item: the delivered bench art is two cells long (client request, 30 October).
    "environment.furniture.woodworking_bench": WorldPropProfile(
        name='Woodworking bench', description='A long, low wooden woodworking bench.',
        destroyed_name='Broken woodworking bench',
        destroyed_description='Broken woodworking bench; the remains leave difficult terrain.',
        footprint_offsets=((0, 0), (1, 0)), material=Material.WOOD, hit_points=20,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.sack_bundles": WorldPropProfile(
        name='Sack bundles', description='A group of tied cloth sacks.',
        destroyed_name='Broken sack bundles',
        destroyed_description='Broken sack bundles; the remains leave passable floor.',
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=8,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        visual_variants=('salt_sacks', 'spilled_sugar_sack', 'sacks'),
    ),
    "environment.furniture.wooden_chair": WorldPropProfile(
        name='Wooden chair', description='A wooden chair with an open back.',
        destroyed_name='Broken wooden chair',
        destroyed_description='Broken wooden chair; the remains leave passable floor.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=10,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        visual_variants=("battered", "side_lying", "chair"),
    ),
    "environment.furniture.wooden_bench": WorldPropProfile(
        name='Wooden bench', description='A low wooden bench.',
        destroyed_name='Broken wooden bench',
        destroyed_description='Broken wooden bench; the remains leave passable floor.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=18,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        visual_variants=("blue_top", "bench"),
    ),
    "environment.furniture.pottery_jar": WorldPropProfile(
        name='Pottery jar', description='A single earthenware jar.',
        destroyed_name='Broken pottery jar',
        destroyed_description='Broken pottery jar; the remains leave passable floor.',
        footprint_offsets=((0, 0),), material=Material.EARTH, hit_points=6,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.pottery_group": WorldPropProfile(
        name='Pottery jars', description='A group of earthenware jars.',
        destroyed_name='Broken pottery jars',
        destroyed_description='Broken pottery jars; the remains leave passable floor.',
        footprint_offsets=((0, 0),), material=Material.EARTH, hit_points=10,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.pottery_cluster": WorldPropProfile(
        name='Pottery stack', description='A tall stack of earthenware jars.',
        destroyed_name='Broken pottery stack',
        destroyed_description='Broken pottery stack; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.EARTH, hit_points=18,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
    ),
    "environment.furniture.barrel_cluster": WorldPropProfile(
        name='Barrel cluster', description='A group of ordinary wooden barrels.',
        destroyed_name='Broken barrel cluster',
        destroyed_description='Broken barrel cluster; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.crate_stack": WorldPropProfile(
        name='Crate stack', description='A low stack of wooden crates.',
        destroyed_name='Broken crate stack',
        destroyed_description='Broken crate stack; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=20,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        visual_variants=('snow',),
    ),
    "environment.furniture.large_crate_stack": WorldPropProfile(
        name='Large crate stack', description='A tall, tightly packed stack of wooden crates.',
        destroyed_name='Broken large crate stack',
        destroyed_description='Broken large crate stack; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=30,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
    ),
    "environment.furniture.animal_statue": WorldPropProfile(
        name='Animal statue', description='A stone animal sculpture on a round plinth.',
        destroyed_name='Broken animal statue',
        destroyed_description='Broken animal statue; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=36,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.winged_statue": WorldPropProfile(
        name='Winged statue', description='A winged stone figure on a round plinth.',
        destroyed_name='Broken winged statue',
        destroyed_description='Broken winged statue; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=36,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.stone_pedestal": WorldPropProfile(
        name='Stone pedestal', description='A slender ornamental stone pedestal.',
        destroyed_name='Broken stone pedestal',
        destroyed_description='Broken stone pedestal; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=27,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=False,
    ),
    "environment.furniture.stone_bench": WorldPropProfile(
        name='Stone bench', description='A low stone bench.',
        destroyed_name='Broken stone bench',
        destroyed_description='Broken stone bench; the remains leave difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=27,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
    ),

    'environment.furniture.clay_oven': WorldPropProfile(
        name='Unlit clay oven', description='Unlit clay oven; it gives off no light.',
        destroyed_name='Broken unlit clay oven',
        destroyed_description='Broken unlit clay oven; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.EARTH, hit_points=18,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=("oven",),
    ),
    'environment.furniture.clay_stove': WorldPropProfile(
        name='Unlit clay stove', description='Unlit clay stove; it gives off no light.',
        destroyed_name='Broken unlit clay stove',
        destroyed_description='Broken unlit clay stove; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.EARTH, hit_points=15,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.lidded_vessel': WorldPropProfile(
        name='Lidded pottery vessel', description='Lidded pottery vessel.',
        destroyed_name='Broken lidded pottery vessel',
        destroyed_description='Broken lidded pottery vessel; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.EARTH, hit_points=6,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.parked_cart': WorldPropProfile(
        name='Parked wooden cart', description='Parked wooden cart.',
        destroyed_name='Broken parked wooden cart',
        destroyed_description='Broken parked wooden cart; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0), (1, 0)), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.loaded_wagon': WorldPropProfile(
        name='Parked loaded wagon', description='Parked loaded wagon.',
        destroyed_name='Broken parked loaded wagon',
        destroyed_description='Broken parked loaded wagon; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0), (1, 0)), material=Material.WOOD, hit_points=30,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.timber_pile': WorldPropProfile(
        name='Timber pile', description='Timber pile.',
        destroyed_name='Broken timber pile',
        destroyed_description='Broken timber pile; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=22,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=("woodpile",),
    ),
    'environment.furniture.wheelbarrow': WorldPropProfile(
        name='Parked wheelbarrow', description='Parked wheelbarrow.',
        destroyed_name='Broken parked wheelbarrow',
        destroyed_description='Broken parked wheelbarrow; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.covered_market_counter': WorldPropProfile(
        name='Covered market counter', description='Covered market counter.',
        destroyed_name='Broken covered market counter',
        destroyed_description='Broken covered market counter; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        open_storage=True,
    ),
    'environment.furniture.covered_handcart': WorldPropProfile(
        name='Parked covered handcart', description='Parked covered handcart.',
        destroyed_name='Broken parked covered handcart',
        destroyed_description='Broken parked covered handcart; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.pale_market_stall': WorldPropProfile(
        name='Pale market stall', description='Pale market stall.',
        destroyed_name='Broken pale market stall',
        destroyed_description='Broken pale market stall; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        open_storage=True,
    ),
    'environment.furniture.training_dummy': WorldPropProfile(
        name='Training dummy', description='Training dummy.',
        destroyed_name='Broken training dummy',
        destroyed_description='Broken training dummy; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.grindstone': WorldPropProfile(
        name='Grindstone', description='Grindstone.',
        destroyed_name='Broken grindstone',
        destroyed_description='Broken grindstone; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.red_produce_stall': WorldPropProfile(
        name='Red produce stall', description='Red produce stall.',
        destroyed_name='Broken red produce stall',
        destroyed_description='Broken red produce stall; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        open_storage=True,
    ),
    'environment.furniture.rough_market_stall': WorldPropProfile(
        name='Rough market stall', description='Rough market stall.',
        destroyed_name='Broken rough market stall',
        destroyed_description='Broken rough market stall; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=("purple_canopy",),
        open_storage=True,
    ),
    'environment.furniture.green_market_stall': WorldPropProfile(
        name='Green market stall', description='Green market stall.',
        destroyed_name='Broken green market stall',
        destroyed_description='Broken green market stall; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        open_storage=True,
    ),
    'environment.furniture.produce_tub': WorldPropProfile(
        name='Produce tub', description='Produce tub.',
        destroyed_name='Broken produce tub',
        destroyed_description='Broken produce tub; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=10,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.hide_drying_rack': WorldPropProfile(
        name='Hide drying rack', description='Hide drying rack.',
        destroyed_name='Broken hide drying rack',
        destroyed_description='Broken hide drying rack; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=12,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=("hide_frame",),
    ),
    'environment.furniture.feed_trough': WorldPropProfile(
        name='Feed trough', description='Feed trough.',
        destroyed_name='Broken feed trough',
        destroyed_description='Broken feed trough; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=("manger",),
    ),
    'environment.furniture.notice_board': WorldPropProfile(
        name='Notice board', description='Notice board.',
        destroyed_name='Broken notice board',
        destroyed_description='Broken notice board; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=12,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.wooden_crib': WorldPropProfile(
        name='Wooden crib', description='Wooden crib.',
        destroyed_name='Broken wooden crib',
        destroyed_description='Broken wooden crib; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.small_wooden_table': WorldPropProfile(
        name='Small wooden table', description='Small wooden table.',
        destroyed_name='Broken small wooden table',
        destroyed_description='Broken small wooden table; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=12,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=("rickety",),
    ),
    'environment.furniture.red_covered_table': WorldPropProfile(
        name='Red covered table', description='Red covered table.',
        destroyed_name='Broken red covered table',
        destroyed_description='Broken red covered table; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.pale_covered_table': WorldPropProfile(
        name='Pale covered table', description='Pale covered table.',
        destroyed_name='Broken pale covered table',
        destroyed_description='Broken pale covered table; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.short_red_banner': WorldPropProfile(
        name='Short freestanding red banner', description='Short freestanding red banner.',
        destroyed_name='Broken short freestanding red banner',
        destroyed_description='Broken short freestanding red banner; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=8,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.captured_wall_banner': WorldPropProfile(
        name='Captured wall banner',
        description='A tattered red trophy banner hanging from a wall-mounted crossbar.',
        destroyed_name='Torn captured banner',
        destroyed_description='Torn cloth and broken crossbar pieces lie below the wall.',
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=8,
        vertical_extent_steps=2, blocks_movement=False, blocks_propagation=False,
        occupies_bands=False, shoveable=False,
    ),
    'environment.furniture.tall_red_banner': WorldPropProfile(
        name='Tall freestanding red banner', description='Tall freestanding red banner.',
        destroyed_name='Broken tall freestanding red banner',
        destroyed_description='Broken tall freestanding red banner; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=8,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=('tattered_captured',),
    ),
    'environment.furniture.wooden_signpost': WorldPropProfile(
        name='Wooden signpost', description='Wooden signpost.',
        destroyed_name='Broken wooden signpost',
        destroyed_description='Broken wooden signpost; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=12,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.framed_notice_board': WorldPropProfile(
        name='Framed notice board', description='Framed notice board.',
        destroyed_name='Broken framed notice board',
        destroyed_description='Broken framed notice board; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.archery_target': WorldPropProfile(
        name='Archery target', description='Archery target.',
        destroyed_name='Broken archery target',
        destroyed_description='Broken archery target; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.felled_log': WorldPropProfile(
        name='Felled log', description='Felled log.',
        destroyed_name='Broken felled log',
        destroyed_description='Broken felled log; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0), (1, 0)), material=Material.WOOD, hit_points=18,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=("mossy",),
    ),
    'environment.furniture.workshop_apparatus': WorldPropProfile(
        name='Workshop apparatus', description='Workshop apparatus.',
        destroyed_name='Broken workshop apparatus',
        destroyed_description='Broken workshop apparatus; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=18,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=('metal_tools', 'carpentry_tools'),
    ),
    'environment.furniture.alchemy_bench': WorldPropProfile(
        name='Alchemy bench', description='Alchemy bench.',
        destroyed_name='Broken alchemy bench',
        destroyed_description='Broken alchemy bench; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=18,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.anvil': WorldPropProfile(
        name='Anvil', description='Anvil.',
        destroyed_name='Broken anvil',
        destroyed_description='Broken anvil; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=30,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.cannonball_pile': WorldPropProfile(
        name='Cannonball pile', description='Cannonball pile.',
        destroyed_name='Broken cannonball pile',
        destroyed_description='Broken cannonball pile; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=24,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.unlit_crucible': WorldPropProfile(
        name='Unlit stone crucible', description='Unlit stone crucible; it gives off no light.',
        destroyed_name='Broken unlit stone crucible',
        destroyed_description='Broken unlit stone crucible; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=30,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.grave_marker': WorldPropProfile(
        name='Stone grave marker', description='Stone grave marker.',
        destroyed_name='Broken stone grave marker',
        destroyed_description='Broken stone grave marker; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=18,
        difficult_debris=True, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.slender_monument': WorldPropProfile(
        name='Slender stone monument', description='Slender stone monument.',
        destroyed_name='Broken slender stone monument',
        destroyed_description='Broken slender stone monument; the remains make the floor difficult terrain.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=30,
        difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.hay_bale': WorldPropProfile(
        name='Hay bale', description='Hay bale.',
        destroyed_name='Broken hay bale',
        destroyed_description='Broken hay bale; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=8,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.hay_bales_stacked': WorldPropProfile(
        name='Stacked hay bales', description='Stacked hay bales.',
        destroyed_name='Broken stacked hay bales',
        destroyed_description='Broken stacked hay bales; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=12,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.hay_bales_upright': WorldPropProfile(
        name='Upright hay bales', description='Upright hay bales.',
        destroyed_name='Broken upright hay bales',
        destroyed_description='Broken upright hay bales; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=12,
        difficult_debris=False, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.hay_bales_leaning': WorldPropProfile(
        name='Leaning hay bales', description='Leaning hay bales.',
        destroyed_name='Broken leaning hay bales',
        destroyed_description='Broken leaning hay bales; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=12,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
    ),
    'environment.furniture.unlit_candlesticks': WorldPropProfile(
        name='Unlit candlesticks', description='Unlit candlesticks; it gives off no light.',
        destroyed_name='Broken unlit candlesticks',
        destroyed_description='Broken unlit candlesticks; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=6,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=True,
        blocks_movement=True, occupies_bands=True,
        visual_variants=('large_candelabrum', 'black_shrine_candles'),
    ),
    'environment.furniture.spent_ashes': WorldPropProfile(
        name='Spent fire remains', description='Spent fire remains. A flat floor covering.',
        destroyed_name='Broken spent fire remains',
        destroyed_description='Broken spent fire remains; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.EARTH, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
        visual_variants=('burned_furniture',),
    ),
    'environment.furniture.red_rug': WorldPropProfile(
        name='Red rug', description='Red rug. A flat floor covering.',
        destroyed_name='Broken red rug',
        destroyed_description='Broken red rug; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=6,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.pale_rug': WorldPropProfile(
        name='Pale rug', description='Pale rug. A flat floor covering.',
        destroyed_name='Broken pale rug',
        destroyed_description='Broken pale rug; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=6,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_straw_1': WorldPropProfile(
        name='Loose straw 1', description='Loose straw 1. A flat floor covering.',
        destroyed_name='Broken loose straw 1',
        destroyed_description='Broken loose straw 1; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_straw_2': WorldPropProfile(
        name='Loose straw 2', description='Loose straw 2. A flat floor covering.',
        destroyed_name='Broken loose straw 2',
        destroyed_description='Broken loose straw 2; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_straw_3': WorldPropProfile(
        name='Loose straw 3', description='Loose straw 3. A flat floor covering.',
        destroyed_name='Broken loose straw 3',
        destroyed_description='Broken loose straw 3; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_straw_4': WorldPropProfile(
        name='Loose straw 4', description='Loose straw 4. A flat floor covering.',
        destroyed_name='Broken loose straw 4',
        destroyed_description='Broken loose straw 4; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_straw_5': WorldPropProfile(
        name='Loose straw 5', description='Loose straw 5. A flat floor covering.',
        destroyed_name='Broken loose straw 5',
        destroyed_description='Broken loose straw 5; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_straw_6': WorldPropProfile(
        name='Loose straw 6', description='Loose straw 6. A flat floor covering.',
        destroyed_name='Broken loose straw 6',
        destroyed_description='Broken loose straw 6; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_straw_7': WorldPropProfile(
        name='Loose straw 7', description='Loose straw 7. A flat floor covering.',
        destroyed_name='Broken loose straw 7',
        destroyed_description='Broken loose straw 7; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=4,
        difficult_debris=False, vertical_extent_steps=1,
        blocks_optics=False, blocks_propagation=False,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.cold_fire_pit': WorldPropProfile(
        name='Cold fire pit', description='A low ring of stones surrounding cold embers.',
        destroyed_name='Broken cold fire pit',
        destroyed_description='Broken cold fire pit; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=12,
        blocks_movement=False, occupies_bands=False,
    ),
    'environment.furniture.loose_floorboards': WorldPropProfile(
        name='Loose floorboards', description='Wooden boards lying flat on the floor.',
        destroyed_name='Broken loose floorboards',
        destroyed_description='Broken loose floorboards; the remains leave the floor passable.',
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=8,
        blocks_movement=False, occupies_bands=False,
    ),
    # Triskelion Outer Ward bodies (content push plan §4.A); fixtures built in place are not shoveable. Hit points use the DMG object table's
    # resilient values (small 10, medium 18, large 27); cloth, paper, glass and stuffed bodies get less,
    # and carved stone more, as the file's earlier statues do. Wall-side decor is nonblocking and
    # stands in the cell beside its wall, as the wall torch does. Colour, bedding and subject
    # differences are visual variants of one body. The vocabulary has no ceramic or hide: porcelain
    # uses GLASS and taxidermy FABRIC, the closest object defences.
    "environment.furniture.long_dining_table": WorldPropProfile(
        name="Long dining table", description="A long, firm wooden table for a crowded hall.",
        destroyed_name="Broken long table", destroyed_description="Split boards and trestles; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (2, 0)), hit_points=27, difficult_debris=True,
    ),
    "environment.furniture.long_bench": WorldPropProfile(
        name="Long bench", description="A long wooden bench beside a dining table.",
        destroyed_name="Broken long bench", destroyed_description="Split bench planks; the space is passable.",
        footprint_offsets=((0, 0), (1, 0), (2, 0)),
    ),
    "environment.furniture.card_table": WorldPropProfile(
        name="Card table", description="A small green-felt card table.",
        destroyed_name="Broken card table", destroyed_description="Torn felt and splinters; the space is passable.",
        footprint_offsets=((0, 0),), hit_points=10,
    ),
    "environment.furniture.card_table_stack": WorldPropProfile(
        name="Stack of card tables", description="Green-felt card tables piled on top of each other.",
        destroyed_name="Collapsed card tables", destroyed_description="Fallen tables and felt; difficult terrain.",
        footprint_offsets=((0, 0),), hit_points=27, difficult_debris=True, vertical_extent_steps=2,
    ),
    "environment.furniture.coffee_table": WorldPropProfile(
        name="Coffee table", description="A short, low table.",
        destroyed_name="Broken coffee table", destroyed_description="Splintered wood; the space is passable.",
        footprint_offsets=((0, 0),), hit_points=10, visual_variants=("battered",),
    ),
    "environment.furniture.plain_long_table": WorldPropProfile(
        name="Plain long table", description="A plain wooden table spanning two floor cells.",
        destroyed_name="Broken plain long table",
        destroyed_description="Split boards and legs; the two floor cells are passable.",
        footprint_offsets=((0, 0), (0, 1)), hit_points=18,
        visual_variants=("battered",),
    ),
    "environment.furniture.worktable": WorldPropProfile(
        name="Worktable", description="A heavy work surface for tools and oils.",
        destroyed_name="Broken worktable", destroyed_description="Split planks and scattered tools; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), hit_points=27, difficult_debris=True,
    ),
    "environment.furniture.bar_counter": WorldPropProfile(
        name="Bar counter", description="A section of a heavy wooden tavern bar.",
        destroyed_name="Smashed bar counter", destroyed_description="Splintered counter; difficult terrain.",
        footprint_offsets=((0, 0),), hit_points=27, difficult_debris=True,
        visual_variants=("straight", "end", "bar"),
        shoveable=False,
    ),
    "environment.furniture.large_desk": WorldPropProfile(
        name="Large desk", description="A huge wooden desk.",
        destroyed_name="Broken large desk", destroyed_description="Split desk and drawers; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), hit_points=27, difficult_debris=True,
    ),
    "environment.furniture.overturned_desk": WorldPropProfile(
        name="Overturned desk", description="A desk turned on its side, one leg torn off.",
        destroyed_name="Broken desk", destroyed_description="Splintered desk; difficult terrain.",
        footprint_offsets=((0, 0),), hit_points=10, difficult_debris=True,
    ),
    "environment.furniture.massive_chair": WorldPropProfile(
        name="Massive wooden chair", description="A heavy, high-backed wooden chair.",
        destroyed_name="Broken massive chair", destroyed_description="Split wood; the space is passable.",
        footprint_offsets=((0, 0),),
    ),
    "environment.furniture.restraint_chair": WorldPropProfile(
        name="Restraint chair", description="A sturdy wooden chair with guards for the neck and wrists.",
        destroyed_name="Broken restraint chair", destroyed_description="Split wood and bent guards; passable.",
        footprint_offsets=((0, 0),),
    ),
    "environment.furniture.padded_chair": WorldPropProfile(
        name="Padded chair", description="An upholstered chair.",
        destroyed_name="Broken padded chair", destroyed_description="Torn padding and wood; passable.",
        footprint_offsets=((0, 0),), hit_points=10,
    ),
    "environment.furniture.couch": WorldPropProfile(
        name="Couch", description="An upholstered couch.",
        destroyed_name="Broken couch", destroyed_description="Torn upholstery and frame; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), difficult_debris=True,
        visual_variants=("black_white_striped", "dark_green", "pink_light_blue_striped", "red_gray", "lounge"),
    ),
    "environment.furniture.cot": WorldPropProfile(
        name="Cot", description="A narrow, foul cot.",
        destroyed_name="Broken cot", destroyed_description="Torn canvas and sticks; passable.",
        footprint_offsets=((0, 0), (1, 0)), hit_points=5,
    ),
    "environment.furniture.four_poster_bed": WorldPropProfile(
        name="Four-poster bed", description="A large bed with tall corner posts.",
        destroyed_name="Collapsed four-poster bed", destroyed_description="Fallen posts and bedding; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (0, 1), (1, 1)), hit_points=27, difficult_debris=True,
        vertical_extent_steps=2, visual_variants=("red_neat", "stained_ripped", "large_comfortable"),
    ),
    "environment.furniture.dresser": WorldPropProfile(
        name="Dresser", description="A wooden chest of drawers.",
        destroyed_name="Broken dresser", destroyed_description="Split drawers; difficult terrain.",
        footprint_offsets=((0, 0),), difficult_debris=True,
    ),
    "environment.furniture.mirrored_dresser": WorldPropProfile(
        name="Dresser with mirror", description="A dresser with an attached mirror.",
        destroyed_name="Broken mirrored dresser", destroyed_description="Split wood and mirror shards; difficult terrain.",
        footprint_offsets=((0, 0),), difficult_debris=True, vertical_extent_steps=2,
        visual_variants=("mirror_smashed", "bloody_handprint"),
    ),
    "environment.furniture.armoire": WorldPropProfile(
        name="Armoire", description="A tall closed armoire with a solid back.",
        destroyed_name="Broken armoire", destroyed_description="Broken armoire; the remains leave difficult terrain.",
        footprint_offsets=((0, 0),), hit_points=24, difficult_debris=True, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True,
    ),
    "environment.furniture.cabinet": WorldPropProfile(
        name="Cabinet", description="A closed wooden cabinet with shelves.",
        destroyed_name="Broken cabinet", destroyed_description="Split shelves; difficult terrain.",
        footprint_offsets=((0, 0),), difficult_debris=True, vertical_extent_steps=2,
        visual_variants=("white_mermaid", "white_bath"),
    ),
    "environment.furniture.hat_rack": WorldPropProfile(
        name="Hat rack", description="An ornate standing hat rack.",
        destroyed_name="Broken hat rack", destroyed_description="Snapped pole; passable.",
        footprint_offsets=((0, 0),), hit_points=5, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.surplus_furniture": WorldPropProfile(
        name="Surplus furniture", description="Musty odd pieces of furniture piled together.",
        destroyed_name="Broken surplus furniture", destroyed_description="Splintered junk; difficult terrain.",
        footprint_offsets=((0, 0),), difficult_debris=True,
    ),
    "environment.furniture.unfinished_coffin": WorldPropProfile(
        name="Unfinished coffin", description="A partly assembled pine coffin frame.",
        destroyed_name="Broken coffin frame", destroyed_description="Loose pine boards; passable.",
        footprint_offsets=((0, 0), (1, 0)), hit_points=5,
    ),
    "environment.furniture.dog_hutch": WorldPropProfile(
        name="Dog hutch", description="A wooden kennel hutch.",
        destroyed_name="Broken dog hutch", destroyed_description="Splintered planks; passable.",
        footprint_offsets=((0, 0),), hit_points=10,
    ),
    "environment.furniture.bucket": WorldPropProfile(
        name="Bucket", description="A wooden bucket.",
        destroyed_name="Broken bucket", destroyed_description="Split staves; passable.",
        footprint_offsets=((0, 0),), hit_points=3, blocks_movement=False, occupies_bands=False,
        visual_variants=("pail",),
    ),
    "environment.furniture.teapot": WorldPropProfile(
        name="Teapot", description="A porcelain teapot catching drips.",
        destroyed_name="Shattered teapot", destroyed_description="Porcelain shards; passable.",
        footprint_offsets=((0, 0),), material=Material.GLASS, hit_points=2,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.metal_vat": WorldPropProfile(
        name="Metal vat", description="A large metal vat once used to hold water.",
        destroyed_name="Crumpled vat", destroyed_description="Bent metal; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=27, difficult_debris=True,
    ),
    "environment.furniture.hand_pump": WorldPropProfile(
        name="Hand pump", description="A free-standing iron hand pump.",
        destroyed_name="Broken hand pump", destroyed_description="Bent iron; passable.",
        footprint_offsets=((0, 0),), material=Material.METAL,
        shoveable=False,
        water="pump",
    ),
    "environment.furniture.wall_pump": WorldPropProfile(
        name="Wall pump", description="A broken iron pump on the wall, still dripping.",
        destroyed_name="Broken wall pump", destroyed_description="Bent pipe against the wall.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=10,
        blocks_movement=False, occupies_bands=False,
        water="dry", visual_variants=("dry", "dripping"),
    ),
    "environment.furniture.pump_faucet": WorldPropProfile(
        name="Pump faucet", description="A painted pump faucet on the wall.",
        destroyed_name="Broken faucet", destroyed_description="A twisted faucet against the wall.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=5,
        blocks_movement=False, occupies_bands=False, visual_variants=("blue_cold", "red_hot"),
        water="dry",
    ),
    "environment.furniture.privy_seat": WorldPropProfile(
        name="Privy seat", description="An alcove with a board with a hole.",
        destroyed_name="Broken privy seat", destroyed_description="Split board; passable.",
        footprint_offsets=((0, 0),), hit_points=5,
        shoveable=False,
    ),
    "environment.furniture.porcelain_toilet": WorldPropProfile(
        name="Porcelain toilet", description="A white and blue porcelain toilet.",
        destroyed_name="Shattered toilet", destroyed_description="Porcelain shards; passable.",
        footprint_offsets=((0, 0),), material=Material.GLASS, hit_points=5,
        shoveable=False,
    ),
    "environment.furniture.brass_bathtub": WorldPropProfile(
        name="Brass bathtub", description="A large ornamental brass bathtub.",
        destroyed_name="Dented bathtub", destroyed_description="Crumpled brass; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.METAL, hit_points=27, difficult_debris=True,
        visual_variants=("huge", "dry", "dripping", "huge_dry", "huge_dripping"),
        shoveable=False,
    ),
    "environment.furniture.nymph_fountain": WorldPropProfile(
        name="Nymph fountain", description="A black marble nymph pouring a foul trickle into a blood-red stone basin.",
        destroyed_name="Shattered fountain", destroyed_description="Broken marble and basin; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.STONE, hit_points=54,
        difficult_debris=True, vertical_extent_steps=2,
        shoveable=False,
    ),
    "environment.furniture.headsman_block": WorldPropProfile(
        name="Headsman's block", description="A gore-besmirched wooden block.",
        destroyed_name="Split block", destroyed_description="Split wood; passable.",
        footprint_offsets=((0, 0),),
    ),
    "environment.furniture.three_faced_statue": WorldPropProfile(
        name="Three-faced statue",
        description="A three-faced, three-armed marble statue holding a staff, a sword and a whip.",
        destroyed_name="Shattered statue", destroyed_description="Marble rubble; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.STONE, hit_points=54,
        difficult_debris=True, vertical_extent_steps=2,
        shoveable=False,
    ),
    "environment.furniture.shrine_platform": WorldPropProfile(
        name="Shrine platform", description="A marble platform crowded with black candles.",
        destroyed_name="Broken shrine", destroyed_description="Cracked marble; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.STONE, hit_points=27, difficult_debris=True,
        shoveable=False,
    ),
    "environment.furniture.armor_stand": WorldPropProfile(
        name="Armor stand", description="A stand for a full suit of armor.",
        destroyed_name="Toppled armor stand", destroyed_description="Bent frame; passable.",
        footprint_offsets=((0, 0),), material=Material.METAL,
        visual_variants=(
            "gilded_plate", "breastplate", "chain_mail", "chain_shirt", "half_plate",
            "hide", "leather", "padded", "plate", "ring_mail", "scale_mail",
            "splint", "studded_leather",
        ),
    ),
    "environment.furniture.manikin": WorldPropProfile(
        name="Wooden manikin", description="A featureless wooden manikin for hanging clothes.",
        destroyed_name="Broken manikin", destroyed_description="Split wood; passable.",
        footprint_offsets=((0, 0),), hit_points=10,
    ),
    "environment.furniture.taxidermy_large": WorldPropProfile(
        name="Stuffed animal", description="A large mounted animal.",
        destroyed_name="Torn taxidermy", destroyed_description="Hide, stuffing and frame; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.FABRIC, hit_points=10,
        difficult_debris=True, vertical_extent_steps=2,
        visual_variants=("bear", "bear_partly_eaten", "elk", "hippogriff"),
    ),
    "environment.furniture.taxidermy_long": WorldPropProfile(
        name="Stuffed lion", description="A mounted lion.",
        destroyed_name="Torn taxidermy", destroyed_description="Hide and stuffing; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.FABRIC, hit_points=10, difficult_debris=True,
    ),
    "environment.furniture.taxidermy_small": WorldPropProfile(
        name="Stuffed animal", description="A small mounted animal.",
        destroyed_name="Torn taxidermy", destroyed_description="Hide and stuffing; passable.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=5,
        visual_variants=("wolf", "giant_skunk", "small_cluster"),
    ),
    "environment.furniture.eagle_perch": WorldPropProfile(
        name="Mounted eagle", description="A stuffed eagle on a wooden perch shaped like a tree limb.",
        destroyed_name="Broken perch", destroyed_description="Snapped perch and feathers; passable.",
        footprint_offsets=((0, 0),), hit_points=5,
    ),
    "environment.furniture.dragon_skeleton": WorldPropProfile(
        name="Dragon skeleton", description="An eighteen-foot dragon skeleton hung on wires from the ceiling.",
        destroyed_name="Fallen dragon bones", destroyed_description="Scattered bones; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (2, 0), (3, 0), (0, 1), (1, 1), (2, 1), (3, 1)),
        material=Material.BONE, hit_points=27, difficult_debris=True, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.bronze_chandelier": WorldPropProfile(
        name="Bronze chandelier", description="A large unlit bronze chandelier hanging from the ceiling.",
        destroyed_name="Fallen chandelier", destroyed_description="Bent bronze; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.METAL, hit_points=18,
        difficult_debris=True, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.crystal_chandelier": WorldPropProfile(
        name="Red crystal chandelier", description="An unlit red crystal chandelier hanging from the ceiling.",
        destroyed_name="Fallen chandelier", destroyed_description="Red crystal shards; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.GLASS, hit_points=4,
        difficult_debris=True, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.wall_rack": WorldPropProfile(
        name="Wall rack", description="A rack against the wall.",
        destroyed_name="Broken wall rack", destroyed_description="Splintered rack against the wall.",
        footprint_offsets=((0, 0),), hit_points=10, blocks_movement=False, occupies_bands=False,
        visual_variants=("bardiches", "polearms", "swords", "weapons_and_armor", "practice_weapons", "tools", "compact_tools"),
        static_looks=("compact_tools",),
    ),
    "environment.furniture.tapestry": WorldPropProfile(
        name="Hanging tapestry", description="A large hunting-scene tapestry hanging on the wall.",
        destroyed_name="Shredded tapestry", destroyed_description="Torn cloth against the wall.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=5,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.rolled_tapestry": WorldPropProfile(
        name="Rolled tapestry", description="A bulky, moldy rolled tapestry.",
        destroyed_name="Shredded tapestry", destroyed_description="Torn cloth; passable.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=5,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.curtains": WorldPropProfile(
        name="Curtains", description="Curtains hanging along the wall.",
        destroyed_name="Torn curtains", destroyed_description="Shredded cloth against the wall.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=3,
        blocks_movement=False, occupies_bands=False, visual_variants=("red_frayed", "green", "red_white_striped"),
    ),
    "environment.furniture.tavern_sign": WorldPropProfile(
        name="Tavern sign", description="A sign hanging beside an inn or shop doorway.",
        destroyed_name="Broken sign", destroyed_description="Splintered sign against the wall.",
        footprint_offsets=((0, 0),), hit_points=5, blocks_movement=False, occupies_bands=False,
        visual_variants=("boot", "key", "loaf", "tankard"),
    ),
    "environment.furniture.mounted_shield": WorldPropProfile(
        name="Mounted kite shield", description="A kite shield bearing a three-spoke emblem, hung on the wall.",
        destroyed_name="Broken shield", destroyed_description="A split shield against the wall.",
        footprint_offsets=((0, 0),), hit_points=10, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.dartboard": WorldPropProfile(
        name="Dartboard", description="A dartboard on the wall.",
        destroyed_name="Broken dartboard", destroyed_description="Split cork and wood against the wall.",
        footprint_offsets=((0, 0),), hit_points=3, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.mounted_antlers": WorldPropProfile(
        name="Mounted antlers", description="Antlers and deer heads lining the wall.",
        destroyed_name="Broken trophies", destroyed_description="Fallen antlers against the wall.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=5,
        blocks_movement=False, occupies_bands=False, visual_variants=("deer_head",),
    ),
    "environment.furniture.framed_painting": WorldPropProfile(
        name="Framed painting", description="A framed painting on the wall.",
        destroyed_name="Slashed painting", destroyed_description="A slashed canvas in its frame.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=3,
        blocks_movement=False, occupies_bands=False,
        visual_variants=("santiago", "alfonsina", "vittorino", "sergi", "luciana_and_salvatrice", "the_hunt"),
    ),
    "environment.furniture.slashed_paintings": WorldPropProfile(
        name="Slashed paintings", description="Slashed and discarded paintings on the floor.",
        destroyed_name="Shredded canvas", destroyed_description="Scraps of canvas; passable.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=3,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.cresset": WorldPropProfile(
        name="Iron cresset", description="A wrought-iron holder for a torch.",
        destroyed_name="Bent cresset", destroyed_description="Bent iron against the wall.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=10,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.fireplace": WorldPropProfile(
        name="Fireplace", description="A masonry fireplace with a lintel and mantle.",
        destroyed_name="Collapsed fireplace", destroyed_description="Fallen masonry; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.STONE, hit_points=27,
        difficult_debris=True, vertical_extent_steps=2, destroyed_vertical_extent_steps=2,
        visual_variants=("large", "huge", "ornate", "grand"),
        shoveable=False,
    ),
    # EnvironmentKit live bank prop counterparts (PROPS_BACKEND.md, 5 Dec 2026).
    "environment.furniture.altar": WorldPropProfile(
        name="Stone altar", description="A carved stone altar for offerings and rites.",
        destroyed_name="Shattered altar", destroyed_description="Broken altar slabs; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=30,
        difficult_debris=True, vertical_extent_steps=2, blocks_propagation=True, shoveable=False,
    ),
    "environment.furniture.brine_tub": WorldPropProfile(
        name="Brine tub", description="A low coopered wooden tub for salting and curing.",
        destroyed_name="Smashed brine tub", destroyed_description="Split staves and spilled brine; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=14,
    ),
    "environment.furniture.bunk": WorldPropProfile(
        name="Bunk bed", description="A two-tier wooden bunk frame with straw mattresses.",
        destroyed_name="Collapsed bunk bed", destroyed_description="Splintered bunk timbers; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.WOOD, hit_points=22,
        difficult_debris=True, vertical_extent_steps=2,
    ),
    "environment.furniture.candle_stand": WorldPropProfile(
        name="Candle stand", description="A standing metal candelabrum.",
        destroyed_name="Bent candle stand", destroyed_description="Twisted metal stand; passable.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=8,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.cloth_shelf": WorldPropProfile(
        name="Cloth shelf", description="Tall wooden shelving stacked with folded bolts of cloth.",
        destroyed_name="Collapsed cloth shelf", destroyed_description="Tangled shelves and cloth; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=18,
        difficult_debris=True, vertical_extent_steps=2, open_storage=True,
    ),
    "environment.furniture.coal_bin": WorldPropProfile(
        name="Coal bin", description="A sturdy open-topped wooden bunker holding lump coal.",
        destroyed_name="Broken coal bin", destroyed_description="Shattered boards and scattered coal; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=16,
        difficult_debris=True, open_storage=True,
    ),
    "environment.furniture.counter": WorldPropProfile(
        name="Shop counter", description="A stout wooden serving or merchant counter.",
        destroyed_name="Smashed counter", destroyed_description="Splintered counter boards; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=22,
        difficult_debris=True, open_storage=True,
    ),
    "environment.furniture.cupboard": WorldPropProfile(
        name="Wooden cupboard", description="A tall enclosed wooden cupboard with hinged doors.",
        destroyed_name="Smashed cupboard", destroyed_description="Broken cupboard panels; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=22,
        difficult_debris=True, vertical_extent_steps=2, blocks_optics=True, blocks_propagation=True,
    ),
    "environment.furniture.empty_peg": WorldPropProfile(
        name="Wall peg", description="An empty wooden peg rail fixed to the wall.",
        destroyed_name="Broken wall peg", destroyed_description="Splintered pegs below the wall.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=3,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.font": WorldPropProfile(
        name="Stone font", description="A carved stone basin set on a sturdy pedestal.",
        destroyed_name="Broken font", destroyed_description="Cracked stone basin pieces; passable.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=24, shoveable=False,
    ),
    "environment.furniture.forge_hearth": WorldPropProfile(
        name="Forge hearth", description="A large hooded masonry smithy hearth and chimney.",
        destroyed_name="Collapsed forge hearth", destroyed_description="Fallen hearthstones and ash; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.STONE, hit_points=35,
        difficult_debris=True, vertical_extent_steps=2, blocks_optics=True, blocks_propagation=True, shoveable=False,
    ),
    "environment.furniture.herb_rack": WorldPropProfile(
        name="Herb rack", description="A slender wooden frame hung with bundles of drying herbs.",
        destroyed_name="Broken herb rack", destroyed_description="Snapped sticks and crushed herbs; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=6,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.jetty_pile_h1": WorldPropProfile(
        name="Short jetty piling", description="A weathered timber wharf piling driven deep into the bed.",
        destroyed_name="Splintered piling", destroyed_description="A sheared timber stub; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=28,
        vertical_extent_steps=2, blocks_propagation=True, shoveable=False,
    ),
    "environment.furniture.jetty_pile_h2": WorldPropProfile(
        name="Tall jetty piling", description="A tall weathered timber wharf piling braced above the deck.",
        destroyed_name="Splintered piling", destroyed_description="A sheared timber stub; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=35,
        vertical_extent_steps=2, blocks_propagation=True, shoveable=False,
    ),
    "environment.furniture.key_hook": WorldPropProfile(
        name="Key hook rack", description="A small iron-pegged rack for hanging keys on the wall.",
        destroyed_name="Bent key rack", destroyed_description="Twisted hooks fallen below the wall.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=5,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.lantern_rope": WorldPropProfile(
        name="Hanging rope lantern", description="A lantern slung on a length of overhead rope.",
        destroyed_name="Shattered lantern", destroyed_description="Broken glass and scorched tin; passable.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=5,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.loom": WorldPropProfile(
        name="Weaving loom", description="An upright wooden loom strung with warp threads.",
        destroyed_name="Smashed loom", destroyed_description="Tangled timbers and torn thread; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=16,
        difficult_debris=True, vertical_extent_steps=2, blocks_propagation=True,
    ),
    "environment.furniture.loose_flag": WorldPropProfile(
        name="Loose flagstone", description="A slightly shifted paving flagstone lying flat on the floor.",
        destroyed_name="Cracked flagstone", destroyed_description="Broken paving chips; passable.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=12,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.market_cross": WorldPropProfile(
        name="Market cross", description="A stepped carved stone pillar marking a town square.",
        destroyed_name="Toppled market cross", destroyed_description="Fallen stone shaft pieces; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=35,
        difficult_debris=True, vertical_extent_steps=2, blocks_propagation=True, shoveable=False,
    ),
    "environment.furniture.market_stall": WorldPropProfile(
        name="Market stall", description="A wide awning-covered wooden vendor stall.",
        destroyed_name="Collapsed market stall", destroyed_description="Torn canvas and broken poles; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.WOOD, hit_points=20,
        difficult_debris=True, vertical_extent_steps=2, blocks_propagation=True, open_storage=True, shoveable=False,
    ),
    "environment.furniture.notice": WorldPropProfile(
        name="Posted notice", description="A pinned sheet of parchment notice hanging on the wall.",
        destroyed_name="Torn notice", destroyed_description="Shredded parchment scraps below the wall.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=3,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.peel_rack": WorldPropProfile(
        name="Baker's peel rack", description="Long-handled wooden oven peels racked against the wall.",
        destroyed_name="Broken peel rack", destroyed_description="Snapped wooden shafts; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=8,
        vertical_extent_steps=2, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.pew": WorldPropProfile(
        name="Wooden pew", description="A long bench pew for a chapel or hall.",
        destroyed_name="Splintered pew", destroyed_description="Broken bench boards; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=16,
    ),
    "environment.furniture.quench_trough": WorldPropProfile(
        name="Quench trough", description="A heavy smithy trough filled with cooling water.",
        destroyed_name="Cracked quench trough", destroyed_description="Broken trough and spilled water; passable.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=20, shoveable=False,
    ),
    "environment.furniture.salt_baskets": WorldPropProfile(
        name="Salt baskets", description="Woven baskets heaped with coarse salt.",
        destroyed_name="Spilled salt baskets", destroyed_description="Torn wicker and spilled salt; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=8, open_storage=True,
    ),
    "environment.furniture.salt_pan": WorldPropProfile(
        name="Salt pan", description="A broad, shallow metal brine evaporation pan.",
        destroyed_name="Buckled salt pan", destroyed_description="Warped metal sheeting; passable.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=18, shoveable=False,
    ),
    "environment.furniture.small_bed": WorldPropProfile(
        name="Small bed", description="A narrow wooden bed frame with folded bedding.",
        destroyed_name="Broken small bed", destroyed_description="Splintered rails and torn cloth; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=14,
    ),
    "environment.furniture.spinning_wheel": WorldPropProfile(
        name="Spinning wheel", description="A wooden treadle spinning wheel for yarn.",
        destroyed_name="Broken spinning wheel", destroyed_description="Snapped spokes and frame; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=8,
    ),
    "environment.furniture.standard": WorldPropProfile(
        name="Standing banner standard", description="A tall freestanding pole bearing a cloth standard.",
        destroyed_name="Broken standard", destroyed_description="Snapped pole and torn banner; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=10,
        vertical_extent_steps=2, blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.staves": WorldPropProfile(
        name="Barrel staves", description="A propped stack of rough-split wooden barrel staves.",
        destroyed_name="Scattered staves", destroyed_description="Splintered wood strips; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=10, blocks_propagation=True,
    ),
    "environment.furniture.stone_steps_k0": WorldPropProfile(
        name="Low stone steps", description="A short cut-stone step block rising slightly above the floor.",
        destroyed_name="Crumbled stone steps", destroyed_description="Broken step masonry; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=25,
        difficult_debris=True, blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.stone_steps_k1": WorldPropProfile(
        name="Mid stone steps", description="A medium cut-stone flight block.",
        destroyed_name="Crumbled stone steps", destroyed_description="Broken step masonry; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=30,
        difficult_debris=True, blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.stone_steps_k2": WorldPropProfile(
        name="Tall stone steps", description="A full-height cut-stone step block.",
        destroyed_name="Crumbled stone steps", destroyed_description="Broken step masonry; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=35,
        difficult_debris=True, vertical_extent_steps=2, blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.straw": WorldPropProfile(
        name="Straw stack", description="A tall, loosely piled stack of dried straw.",
        destroyed_name="Scattered straw", destroyed_description="Trampled straw heaps; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.VEGETATION, hit_points=5, difficult_debris=True,
    ),
    "environment.furniture.tally_board": WorldPropProfile(
        name="Tally board", description="A notched wooden ledger board hung on the wall.",
        destroyed_name="Split tally board", destroyed_description="Cracked board scraps below the wall.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=4,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.tan_pit": WorldPropProfile(
        name="Tanning pit", description="A timber-lined tannery soaking pit set into the floor.",
        destroyed_name="Ruined tanning pit", destroyed_description="Broken curbing and sludge; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=20,
        difficult_debris=True, blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.tomb": WorldPropProfile(
        name="Stone tomb", description="A heavy carved masonry altar-tomb.",
        destroyed_name="Cracked tomb", destroyed_description="Fallen tomb slabs; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0)), material=Material.STONE, hit_points=35,
        difficult_debris=True, blocks_propagation=True, shoveable=False,
    ),
    "environment.furniture.tool_rack": WorldPropProfile(
        name="Tool rack", description="A wooden strip hung with hand tools on the wall.",
        destroyed_name="Broken tool rack", destroyed_description="Fallen rack and tools below the wall.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=10,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.trapdoor": WorldPropProfile(
        name="Wooden trapdoor", description="A hinged timber hatch set flush with the floor.",
        destroyed_name="Smashed trapdoor", destroyed_description="Splintered hatch planks; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=15,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.trough": WorldPropProfile(
        name="Wooden trough", description="A long planked water or stable trough.",
        destroyed_name="Broken trough", destroyed_description="Split trough planks; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=14,
    ),
    "environment.furniture.weapon_rack": WorldPropProfile(
        name="Standing weapon rack", description="A tall freestanding wooden frame holding racked weapons.",
        destroyed_name="Smashed weapon rack", destroyed_description="Broken wooden rails; passable.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=14,
        vertical_extent_steps=2, blocks_propagation=True,
    ),
    "environment.furniture.well": WorldPropProfile(
        name="Village well", description="A broad stone well with timber roof frame and working clean-water draw.",
        destroyed_name="Collapsed well", destroyed_description="Fallen masonry sealing the well; difficult terrain.",
        footprint_offsets=((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.STONE, hit_points=35,
        difficult_debris=True, vertical_extent_steps=2, blocks_propagation=True, shoveable=False, water="pump",
    ),
    "environment.furniture.wool_baskets": WorldPropProfile(
        name="Wool baskets", description="Woven baskets piled with raw unspun wool.",
        destroyed_name="Spilled wool baskets", destroyed_description="Torn wicker and tufts of wool; passable.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=8, open_storage=True,
    ),
    "environment.furniture.workbench": WorldPropProfile(
        name="Workbench", description="A sturdy planked craftsman's workbench.",
        destroyed_name="Broken workbench", destroyed_description="Splintered workbench timbers; difficult terrain.",
        footprint_offsets=((0, 0),), material=Material.WOOD, hit_points=20, difficult_debris=True,
    ),
    "environment.furniture.street_lamppost": WorldPropProfile(
        name="Street lamppost", description="A tall iron swan-neck street lamppost with a glazed oil lantern.",
        destroyed_name="Toppled lamppost", destroyed_description="Bent iron shaft and shattered lantern glass.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=14,
        vertical_extent_steps=2, shoveable=False,
    ),
    "environment.furniture.wall_bracket_lantern": WorldPropProfile(
        name="Wall bracket lantern", description="A glazed oil lantern hung from a wrought-iron wall bracket.",
        destroyed_name="Shattered wall lantern", destroyed_description="Twisted iron bracket and broken glass below the wall.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=6,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.iron_brazier": WorldPropProfile(
        name="Standing iron brazier", description="A banded iron tripod fire bowl holding hot coals.",
        destroyed_name="Overturned brazier", destroyed_description="Scattered embers and a dented iron tripod.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=16,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.arcane_lamppost": WorldPropProfile(
        name="Arcane lamppost", description="A stone-and-iron lamppost crowning a glowing violet crystal orb.",
        destroyed_name="Shattered arcane post", destroyed_description="Cracked pedestal and dull crystal shards.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=18,
        vertical_extent_steps=2, shoveable=False,
    ),
    "environment.furniture.street_bollard": WorldPropProfile(
        name="Street bollard", description="A stout carved stone post guarding a sidewalk corner from carts.",
        destroyed_name="Broken bollard", destroyed_description="Sheared stone bollard stub and rubble.",
        footprint_offsets=((0, 0),), material=Material.STONE, hit_points=24,
        shoveable=False,
    ),
    "environment.furniture.drain_grate": WorldPropProfile(
        name="Storm drain grate", description="A flat heavy iron gutter grate set flush into street paving.",
        destroyed_name="Buckled drain grate", destroyed_description="Broken iron bars over a dark culvert slot.",
        footprint_offsets=((0, 0),), material=Material.METAL, hit_points=20,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.shop_awning": WorldPropProfile(
        name="Shop awning", description="A sloped canvas shopfront awning braced above a street door.",
        destroyed_name="Torn shop awning", destroyed_description="Ripped canvas cloth and snapped wooden poles.",
        footprint_offsets=((0, 0),), material=Material.FABRIC, hit_points=8,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("red_white", "green", "blue"),
    ),
    # ---- Dec 2026 plain content rows (tree sizes, city dressing, church/temple props, snow, siege) ----
    # Tree maturity sizes (`tree_sizes.md`)
    "environment.vegetation.broadleaf_tree_young": WorldPropProfile(
        "Young broadleaf tree", "A slender rooted sapling with a compact leafy crown.",
        "Felled young tree", "Cut timber and branches leave the floor passable.", ((0, 0),),
        material=Material.WOOD, hit_points=15, vertical_extent_steps=2,
        blocks_optics=False, blocks_propagation=False, difficult_debris=False, shoveable=False,
    ),
    "environment.vegetation.broadleaf_tree_mature": WorldPropProfile(
        "Mature broadleaf tree", "A tall, broad-crowned rooted tree with a heavy trunk.",
        "Felled mature tree", "Massive trunk and limbs make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=60, vertical_extent_steps=4,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.bare_tree_mature": WorldPropProfile(
        "Mature bare tree", "A tall leafless rooted trunk with wide skeletal branches.",
        "Felled bare tree", "Heavy splintered limbs make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=35, vertical_extent_steps=4,
        blocks_optics=False, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    # City dressing Round 1 & Round 2 (`city_dressing_kit.md`)
    "environment.furniture.pentice": WorldPropProfile(
        "Pentice", "A sloped tiled eave shelter bracketed to a street facade.",
        "Collapsed pentice", "Broken tiles and snapped brackets clutter the gutter.", ((0, 0),),
        material=Material.WOOD, hit_points=10, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("clay", "clay_end_l", "clay_end_r", "slate", "slate_end_l", "slate_end_r"),
    ),
    "environment.furniture.window_box": WorldPropProfile(
        "Window box", "A narrow timber planter fixed beneath a window sill.",
        "Smashed window box", "Spilled soil and splintered boards lie along the wall.", ((0, 0),),
        material=Material.WOOD, hit_points=4, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("herbs", "upper"),
    ),
    "environment.furniture.door_hood": WorldPropProfile(
        "Door hood", "A bracketed pitched canopy shielding a doorway from rain.",
        "Broken door hood", "Splintered roof boards fallen beneath the lintel.", ((0, 0),),
        material=Material.WOOD, hit_points=10, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("timber", "slate"),
    ),
    "environment.furniture.hoist_beam": WorldPropProfile(
        "Hoist beam", "A projecting upper-storey timber gantry beam with a pulley block.",
        "Snapped hoist beam", "A broken pulley beam hangs from the wall.", ((0, 0),),
        material=Material.WOOD, hit_points=15, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.timber_porch": WorldPropProfile(
        "Timber porch", "A post-supported open wooden porch sheltering a cottage entrance.",
        "Collapsed porch", "Broken porch posts and roof shingles make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=25, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.wall_shrine": WorldPropProfile(
        "Wall shrine", "A small recessed street shrine mounted to a masonry facade.",
        "Shattered wall shrine", "Broken stonework and wax litter the wall base.", ((0, 0),),
        material=Material.STONE, hit_points=15, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("unlit",),
    ),
    "environment.furniture.wall_fountain": WorldPropProfile(
        "Wall fountain", "A carved stone basin fed by a wall spout.",
        "Broken wall fountain", "Cracked stonework blocks the spout.", ((0, 0),),
        material=Material.STONE, hit_points=30, vertical_extent_steps=2,
        shoveable=False, water="pump",
    ),
    "environment.furniture.cellar_hatch": WorldPropProfile(
        "Cellar hatch", "A sloped timber bulkhead hatch over street cellar steps.",
        "Smashed cellar hatch", "Broken hatch planks cover the cellar lip.", ((0, 0),),
        material=Material.WOOD, hit_points=18, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.scaffold": WorldPropProfile(
        "Timber scaffold", "An open frame of lashed construction poles and plank walkways.",
        "Collapsed scaffold", "Tangled poles and broken planks make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=15, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
        visual_variants=("top",),
    ),
    "environment.furniture.hitching_rail": WorldPropProfile(
        "Hitching rail", "A horizontal timber bar set on two posts for tying mounts.",
        "Broken hitching rail", "Splintered rail posts leave the space passable.", ((0, 0),),
        material=Material.WOOD, hit_points=10, vertical_extent_steps=1, shoveable=False,
    ),
    "environment.furniture.pillory": WorldPropProfile(
        "Pillory", "A standing wooden frame with hinged collar and wrist boards.",
        "Smashed pillory", "Broken frame timbers leave the square passable.", ((0, 0),),
        material=Material.WOOD, hit_points=18, vertical_extent_steps=2, shoveable=False,
    ),
    "environment.furniture.stocks": WorldPropProfile(
        "Stocks", "A low timber frame and bench with hinged ankle cutouts.",
        "Broken stocks", "Splintered boards leave the floor passable.", ((0, 0),),
        material=Material.WOOD, hit_points=15, vertical_extent_steps=1, shoveable=False,
    ),
    "environment.furniture.wayside_shrine": WorldPropProfile(
        "Wayside shrine", "A freestanding carved stone roadside shrine pedestal.",
        "Toppled wayside shrine", "Broken stone fragments make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=35, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.wayside_cross": WorldPropProfile(
        "Wayside cross", "A tall weathered stone cross planted beside a road.",
        "Broken wayside cross", "Shattered stone segments make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=35, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.hitching_ring": WorldPropProfile(
        "Hitching ring", "A forged iron ring bolted into a wall for tying mounts.",
        "Bent hitching ring", "A broken iron staple left in the mortar.", ((0, 0),),
        material=Material.METAL, hit_points=12, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.boot_scraper": WorldPropProfile(
        "Boot scraper", "A low wrought-iron bar fixed beside a doorstep.",
        "Bent boot scraper", "Twisted iron scrap at the wall edge.", ((0, 0),),
        material=Material.METAL, hit_points=10, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.wall_trough": WorldPropProfile(
        "Wall trough", "A carved stone watering trough set flush against a wall.",
        "Cracked wall trough", "Broken basin stone spills water across the cobbles.", ((0, 0),),
        material=Material.STONE, hit_points=30, vertical_extent_steps=1,
        shoveable=False, water="pump",
    ),
    "environment.furniture.mounting_block": WorldPropProfile(
        "Mounting block", "A stepped stone block for mounting horses.",
        "Chipped mounting block", "Stone rubble leaves the lane passable.", ((0, 0),),
        material=Material.STONE, hit_points=30, vertical_extent_steps=1, shoveable=False,
    ),
    "environment.furniture.washing_line": WorldPropProfile(
        "Washing line", "A high rope strung with hanging laundry overhead.",
        "Cut washing line", "Fallen rope and damp cloth lie on the cobbles.", ((0, 0),),
        material=Material.FABRIC, hit_points=4, vertical_extent_steps=3,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("end", "seg"),
    ),
    "environment.furniture.bunting": WorldPropProfile(
        "Festival bunting", "An overhead line of painted cloth pennants.",
        "Torn bunting", "Shredded cloth pennants litter the lane.", ((0, 0),),
        material=Material.FABRIC, hit_points=4, vertical_extent_steps=3,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("end", "seg"),
    ),
    # Church furniture (`temple_kit.md` §3–4, `shared_props`)
    "environment.furniture.altar_freestanding": WorldPropProfile(
        "Freestanding altar", "A broad dressed-stone high altar spanning two tiles.",
        "Shattered altar", "Broken altar slabs make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.STONE, hit_points=40, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.church_pew_single": WorldPropProfile(
        "Short church pew", "A single-tile carved wooden congregation bench.",
        "Smashed pew", "Splintered pew boards make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=15, vertical_extent_steps=1,
        difficult_debris=True,
    ),
    "environment.furniture.church_pew_double": WorldPropProfile(
        "Church pew", "A two-tile carved wooden congregation bench.",
        "Smashed church pew", "Splintered pew timbers make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=18, vertical_extent_steps=1,
        difficult_debris=True,
    ),
    "environment.furniture.font_octagonal": WorldPropProfile(
        "Octagonal font", "A carved stone baptismal font on a stepped plinth.",
        "Broken font", "Cracked basin stone and spilled water remain.", ((0, 0),),
        material=Material.STONE, hit_points=35, vertical_extent_steps=2, shoveable=False,
    ),
    "environment.furniture.pulpit": WorldPropProfile(
        "Carved pulpit", "An elevated wooden preaching tub with side steps.",
        "Collapsed pulpit", "Broken oak panels and steps make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=30, vertical_extent_steps=3,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.lectern_eagle": WorldPropProfile(
        "Eagle lectern", "A cast brass reading desk shaped like a spread-winged eagle.",
        "Toppled lectern", "Bent brass metalwork lies across the floor.", ((0, 0),),
        material=Material.METAL, hit_points=30, vertical_extent_steps=2,
    ),
    "environment.furniture.rood_screen_bay": WorldPropProfile(
        "Rood screen bay", "A tall carved timber lattice screen dividing nave from chancel.",
        "Broken rood screen", "Splintered tracery makes difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=25, vertical_extent_steps=3,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.rood_screen_door": WorldPropProfile(
        "Rood screen archway", "The central carved gate bay of a wooden rood screen.",
        "Broken rood archway", "Splintered screen beams make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=25, vertical_extent_steps=3,
        blocks_movement=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.choir_stalls": WorldPropProfile(
        "Choir stalls", "Paired high-backed carved oak choir seating.",
        "Smashed choir stalls", "Broken stall woodwork makes difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=30, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.bishops_chair": WorldPropProfile(
        "Bishop's chair", "A tall canopied oak cathedra for the presiding cleric.",
        "Broken bishop's chair", "Splintered oak tracery lies on the floor.", ((0, 0),),
        material=Material.WOOD, hit_points=20, vertical_extent_steps=2,
    ),
    "environment.furniture.sacred_fire_bowl": WorldPropProfile(
        "Sacred fire bowl", "A bronze ritual tripod brazier holding glowing coals.",
        "Overturned fire bowl", "Cold ash and bent bronze litter the flagstones.", ((0, 0),),
        material=Material.METAL, hit_points=25, vertical_extent_steps=1, shoveable=False,
    ),
    # `shared_church` standalone prop (`church_kit.md`)
    "environment.furniture.church_bell": WorldPropProfile(
        "Church bell", "A heavy cast-bronze bell suspended in a timber belfry yoke.",
        "Cracked church bell", "Split bronze and shattered yoke timbers remain.", ((0, 0),),
        material=Material.METAL, hit_points=40, vertical_extent_steps=2, shoveable=False,
    ),
    # `shared_temple` live props only (`temple_kit.md` §3–4; excludes ref-only arch modules)
    "environment.furniture.cult_plinth": WorldPropProfile(
        "Cult plinth", "A molded stone pedestal built to elevate a statue or brazier.",
        "Broken cult plinth", "Chipped stone blocks make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=45, vertical_extent_steps=1,
        difficult_debris=True, shoveable=False, visual_variants=("limestone", "marble"),
    ),
    "environment.furniture.cult_plinth_wide": WorldPropProfile(
        "Wide cult plinth", "A broad 2x2 molded stone sanctuary pedestal.",
        "Broken wide plinth", "Shattered masonry slabs make difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        material=Material.STONE, hit_points=80, vertical_extent_steps=1,
        difficult_debris=True, shoveable=False, visual_variants=("limestone", "marble"),
    ),
    "environment.furniture.menhir": WorldPropProfile(
        "Standing menhir", "A weathered rough-hewn megalith planted in the turf.",
        "Shattered menhir", "Heavy stone shards make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=60, vertical_extent_steps=1,
        difficult_debris=True, shoveable=False, visual_variants=("ft45", "ft55", "ft65"),
    ),
    "environment.furniture.menhir_tall": WorldPropProfile(
        "Tall menhir", "A towering weathered standing stone blocking line of sight.",
        "Toppled tall menhir", "Massive broken megalith blocks make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=80, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("ft72", "ft80"),
    ),
    "environment.furniture.menhir_fallen": WorldPropProfile(
        "Fallen menhir", "A toppled mossy megalith resting across two tiles.",
        "Crushed menhir", "Low stone fragments remain on the ground.", ((0, 0), (1, 0)),
        material=Material.STONE, hit_points=60, vertical_extent_steps=1,
        blocks_movement=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.ring_stone": WorldPropProfile(
        "Circle ring stone", "One weathered megalith of an ancient standing-stone ring.",
        "Broken ring stone", "Megalith rubble makes difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=65, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=tuple(f"k{i:02d}" for i in range(16)),
    ),
    "environment.furniture.dolmen": WorldPropProfile(
        "Stone dolmen", "A massive megalithic capstone raised on rough stone uprights.",
        "Collapsed dolmen", "Heavy collapsed boulders make difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        material=Material.STONE, hit_points=100, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.altar_stone": WorldPropProfile(
        "Altar stone", "A rough-hewn megalithic offering slab spanning two tiles.",
        "Cracked altar stone", "Split stone slabs make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.STONE, hit_points=60, vertical_extent_steps=1,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.offering_stone": WorldPropProfile(
        "Offering stone", "A flat weathered boulder hollowed for offerings.",
        "Broken offering stone", "Shattered stone chunks leave the ground passable.", ((0, 0),),
        material=Material.STONE, hit_points=40, vertical_extent_steps=1, shoveable=False,
    ),
    "environment.furniture.idol_post": WorldPropProfile(
        "Carved idol post", "A tall weathered timber totem carved with stylized faces.",
        "Toppled idol post", "Split carved timber makes difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=20, vertical_extent_steps=3,
        difficult_debris=True, shoveable=False, visual_variants=("face", "four_faces", "twin"),
    ),
    "environment.furniture.grove_shrine": WorldPropProfile(
        "Grove shrine", "A small timber-roofed woodland shrine post.",
        "Collapsed grove shrine", "Broken roof shakes and posts remain.", ((0, 0),),
        material=Material.WOOD, hit_points=25, vertical_extent_steps=3,
        difficult_debris=True, shoveable=False,
    ),
    # Winter / Snow props (`snow_props.md`)
    "environment.furniture.snowdrift": WorldPropProfile(
        "Snowdrift", "A wind-packed bank of snow covering a single tile.",
        "Scattered snow", "Trampled slush leaves the ground clear.", ((0, 0),),
        material=Material.ICE, hit_points=5, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("small",),
    ),
    "environment.furniture.snowdrift_w2": WorldPropProfile(
        "Wide snowdrift", "A wind-packed snow bank spanning two tiles.",
        "Scattered snow", "Trampled slush leaves the ground clear.", ((0, 0), (1, 0)),
        material=Material.ICE, hit_points=8, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.snowdrift_long": WorldPropProfile(
        "Long snowdrift", "A deep snow bank piled along three tiles.",
        "Scattered snow", "Trampled slush leaves the ground clear.", ((0, 0), (1, 0), (2, 0)),
        material=Material.ICE, hit_points=10, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.snowdrift_wall": WorldPropProfile(
        "Wall snowdrift", "Snow banked up against the base of a wall or doorway.",
        "Cleared snowdrift", "Shoveled slush remains along the plinth.", ((0, 0),),
        material=Material.ICE, hit_points=5, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("wall_low", "wall_high", "door"),
    ),
    "environment.furniture.snowdrift_fence": WorldPropProfile(
        "Fence snowdrift", "Drifted snow piled along a fence line.",
        "Cleared snowdrift", "Trampled slush remains along the rails.", ((0, 0),),
        material=Material.ICE, hit_points=5, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.icicles": WorldPropProfile(
        "Eave icicles", "A fringe of sharp icicles hanging beneath a roofline.",
        "Shattered icicles", "Crushed ice shards melt on the ground.", ((0, 0),),
        material=Material.ICE, hit_points=2, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("eave_slate", "eave_clay", "eave_thatch"),
    ),
    "environment.furniture.sled": WorldPropProfile(
        "Wooden sled", "A low timber cargo sled on curved runners.",
        "Broken sled", "Splintered runners leave the floor passable.", ((0, 0),),
        material=Material.WOOD, hit_points=5, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False,
    ),
    # Siege engines (`siege_spec.md` — plain DMG bodies with idiomatic `visual_variants` state, zero new firing system!)
    "environment.furniture.ballista": WorldPropProfile(
        "Ballista", "A heavy timber torsion bolt-thrower mounted on a 2x2 frame.",
        "Wrecked ballista", "Splintered arms and slack sinew make difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        material=Material.WOOD, hit_points=50, armor_class=15, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
        visual_variants=("ready", "loaded", "spent"),
    ),
    "environment.furniture.cannon": WorldPropProfile(
        "Cannon", "A cast-iron wheeled field cannon on a heavy carriage.",
        "Ruined cannon", "Broken carriage wheels and cracked iron make difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        material=Material.METAL, hit_points=75, armor_class=19, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
        visual_variants=("ready", "loaded", "spent"),
    ),
    "environment.furniture.mangonel": WorldPropProfile(
        "Mangonel", "A heavy wheeled wooden throwing engine spanning 2x2 tiles.",
        "Wrecked mangonel", "Shattered frame timbers make difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        material=Material.WOOD, hit_points=100, armor_class=15, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
        visual_variants=("ready", "loaded", "spent"),
    ),
    "environment.furniture.force_ballista": WorldPropProfile(
        "Force ballista", "An arcane-crystal mounted torsion ballista on a 2x2 frame.",
        "Wrecked force ballista", "Shattered frame and dull crystal shards make difficult terrain.",
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        material=Material.WOOD, hit_points=50, armor_class=15, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
        visual_variants=("ready", "charging", "spent"),
    ),
    "environment.furniture.trebuchet": WorldPropProfile(
        "Trebuchet", "A towering counterweight siege engine occupying a 3x3 base.",
        "Collapsed trebuchet", "Massive shattered timbers make difficult terrain.",
        tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)),
        material=Material.WOOD, hit_points=150, armor_class=15, vertical_extent_steps=4,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("ready", "loaded", "spent"),
    ),
    "environment.furniture.lightning_spire": WorldPropProfile(
        "Lightning spire", "A copper-coiled arcane pylon humming with static.",
        "Shattered lightning spire", "Twisted coils and broken stone make difficult terrain.", ((0, 0),),
        material=Material.METAL, hit_points=45, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
        visual_variants=("ready", "charging", "spent"),
    ),
    # Misc intact `shared_props` furniture missing server rows
    "environment.furniture.drying_rack": WorldPropProfile(
        "Drying rack", "A timber frame strung with drying hides, fish, or laundry.",
        "Broken drying rack", "Fallen poles leave the floor passable.", ((0, 0),),
        material=Material.WOOD, hit_points=10, vertical_extent_steps=1,
    ),
    "environment.furniture.high_table": WorldPropProfile(
        "High table", "A long elevated banquet hall table.",
        "Smashed high table", "Broken oak planks make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=25, vertical_extent_steps=1, difficult_debris=True,
    ),
    # --- Audit drop 6-7 Dec 2026: SA dread furniture (`dungeon_props_SA.md`) ---
    "environment.furniture.guillotine": WorldPropProfile(
        "Guillotine", "A towering timber execution frame fitted with a weighted iron blade.",
        "Wrecked guillotine", "Splintered upright beams and a bent blade make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=35, vertical_extent_steps=3, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.iron_maiden": WorldPropProfile(
        "Iron maiden", "A hinged spiked iron torture sarcophagus standing upright.",
        "Ruined iron maiden", "Cracked iron shells and bent spikes litter the floor.", ((0, 0),),
        material=Material.METAL, hit_points=45, vertical_extent_steps=2, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.gibbet": WorldPropProfile(
        "Gibbet", "A tall post suspending an iron prisoner cage overhead.",
        "Collapsed gibbet", "Fallen iron bars and broken timber make difficult terrain.", ((0, 0),),
        material=Material.METAL, hit_points=35, vertical_extent_steps=3, difficult_debris=True,
        shoveable=False, visual_variants=("swaying",),
    ),
    "environment.furniture.stretching_rack": WorldPropProfile(
        "Stretching rack", "A heavy timber frame with windlass rollers and shackled chains.",
        "Smashed rack", "Broken beams and loose chains make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=27, vertical_extent_steps=1, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.breaking_wheel": WorldPropProfile(
        "Breaking wheel", "A spoked wagon wheel mounted atop a sturdy execution post.",
        "Shattered wheel", "Splintered spokes and post remains litter the floor.", ((0, 0),),
        material=Material.WOOD, hit_points=20, vertical_extent_steps=2, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.meat_hook_rack": WorldPropProfile(
        "Meat hook rack", "An iron-and-timber gantry hung with forged butcher hooks.",
        "Toppled hook rack", "Tangled hooks and bent iron frame litter the floor.", ((0, 0),),
        material=Material.METAL, hit_points=27, vertical_extent_steps=2, difficult_debris=True,
    ),
    "environment.furniture.spiked_chair": WorldPropProfile(
        "Spiked chair", "A harsh interrogation chair studded with iron spikes and straps.",
        "Smashed spiked chair", "Broken iron-studded planks make difficult terrain.", ((0, 0),),
        material=Material.METAL, hit_points=22, vertical_extent_steps=1, difficult_debris=True,
    ),
    "environment.furniture.torture_press": WorldPropProfile(
        "Torture press", "A massive screw-driven wooden pressing frame weighted with iron.",
        "Collapsed press", "Shattered timber beams make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=30, vertical_extent_steps=2, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.skull_rack": WorldPropProfile(
        "Skull rack", "A grim wooden timber frame stacked with weathered skulls.",
        "Scattered skull rack", "Broken slats and rolling skulls cover the floor.", ((0, 0),),
        material=Material.BONE, hit_points=12, vertical_extent_steps=2, difficult_debris=True,
    ),
    "environment.furniture.throne": WorldPropProfile(
        "Throne", "An imposing high-backed seat of authority raised on a low plinth.",
        "Shattered throne", "Broken throne fragments make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=40, vertical_extent_steps=2, blocks_propagation=True,
        difficult_debris=True, shoveable=False, visual_variants=("stone", "wood", "gold", "obsidian"),
    ),
    "environment.furniture.open_grave": WorldPropProfile(
        "Open grave", "A freshly dug earthen burial pit rimmed by mounded soil.",
        "Collapsed grave", "Slumped dirt fills the shallow excavation.", ((0, 0), (1, 0)),
        material=Material.EARTH, hit_points=18, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.grave_fence": WorldPropProfile(
        "Grave fence", "A low wrought-iron burial plot enclosure.",
        "Bent grave fence", "Twisted iron pickets make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.METAL, hit_points=22, vertical_extent_steps=1, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.ossuary": WorldPropProfile(
        "Ossuary", "A tiered bone alcove packed neatly with ancient skulls and femurs.",
        "Collapsed ossuary", "Spilled bones and cracked stone make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.STONE, hit_points=30, vertical_extent_steps=1, blocks_propagation=True,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.skull_pile": WorldPropProfile(
        "Skull pile", "A loose mound of bleached skulls heaped on the floor.",
        "Scattered skulls", "Crushed bone fragments remain passable.", ((0, 0),),
        material=Material.BONE, hit_points=5, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.rubble_heap": WorldPropProfile(
        "Rubble heap", "A rough pile of broken masonry and fallen stone.",
        "Cleared rubble", "Loose gravel and dust cover the stone.", ((0, 0),),
        material=Material.STONE, hit_points=15, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.scattered_arms": WorldPropProfile(
        "Scattered arms", "Discarded shields, notched blades, and splintered spear shafts.",
        "Shattered scrap", "Broken metal and wood remain passable.", ((0, 0),),
        material=Material.METAL, hit_points=8, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.chains_and_bones": WorldPropProfile(
        "Chains and bones", "Rusted shackles tangled among skeletal remains.",
        "Broken chains", "Snapped links and bone splinters litter the floor.", ((0, 0),),
        material=Material.METAL, hit_points=8, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    # --- Audit drop: SB monuments & ritual (`monuments_SB.md`) ---
    "environment.furniture.column": WorldPropProfile(
        "Stone column", "A full-height carved ashlar column supporting ceiling spans.",
        "Broken column", "A jagged column drum surrounded by fallen stone makes difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=60, vertical_extent_steps=2, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.pillar": WorldPropProfile(
        "Stone pillar", "A stout structural masonry pillar rising two levels high.",
        "Shattered pillar", "Cracked blocks and dust make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=65, vertical_extent_steps=2, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("square", "octagonal", "obsidian"),
    ),
    "environment.furniture.obelisk": WorldPropProfile(
        "Obelisk", "A tall tapered monolith inscribed with solemn markings.",
        "Shattered obelisk", "A fractured obelisk stump and fallen capstone make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=75, vertical_extent_steps=3, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("stone", "obsidian", "skulls"),
    ),
    "environment.furniture.standing_stones": WorldPropProfile(
        "Standing stones", "A weathered cluster of ancient upright monoliths.",
        "Toppled stones", "Fallen weathered slabs make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=70, vertical_extent_steps=2, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.knight_statue": WorldPropProfile(
        "Knight statue", "A carved stone effigy of an armored knight upon a plinth.",
        "Shattered knight statue", "The broken stone torso lies across its pedestal.", ((0, 0),),
        material=Material.STONE, hit_points=50, vertical_extent_steps=2, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.hooded_statue": WorldPropProfile(
        "Hooded statue", "A solemn robed statue peering from beneath a deep stone cowl.",
        "Shattered hooded statue", "The fallen stone figure rests across its plinth.", ((0, 0),),
        material=Material.STONE, hit_points=50, vertical_extent_steps=2, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("obsidian",),
    ),
    "environment.furniture.gargoyle": WorldPropProfile(
        "Gargoyle statue", "A crouched winged gargoyle carved from grim stone.",
        "Shattered gargoyle", "Crumbled stone wings and pedestal shards litter the cell.", ((0, 0),),
        material=Material.STONE, hit_points=45, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.altar_skull": WorldPropProfile(
        "Skull altar", "A grim sacrificial altar adorned with carved skulls and wax tapers.",
        "Ruined skull altar", "Broken stone and spilled wax make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=40, vertical_extent_steps=2, blocks_propagation=True,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.idol_altar": WorldPropProfile(
        "Idol altar", "A stepped stone shrine crowned by a carved pagan idol.",
        "Toppled idol altar", "Shattered idol fragments make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=40, vertical_extent_steps=2, blocks_propagation=True,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.altar_obsidian": WorldPropProfile(
        "Obsidian altar", "A polished dark volcanic-glass altar etched with ember channels.",
        "Cracked obsidian altar", "Razor-sharp black glass shards make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=50, vertical_extent_steps=1, blocks_propagation=True,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.shrine_obsidian": WorldPropProfile(
        "Low obsidian shrine", "A compact dark-stone offering shrine carved with ancient runes.",
        "Shattered obsidian shrine", "Dark glass fragments litter the floor.", ((0, 0),),
        material=Material.STONE, hit_points=45, vertical_extent_steps=1, blocks_propagation=True,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.mausoleum_shrine": WorldPropProfile(
        "Mausoleum shrine", "A towering enclosed stone reliquary monument.",
        "Ruined mausoleum shrine", "Collapsed masonry blocks make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=65, vertical_extent_steps=2, blocks_optics=True,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.skull_pyramid": WorldPropProfile(
        "Skull pyramid", "A stacked ceremonial pyramid of grinning skulls.",
        "Scattered skull pyramid", "Spilled skulls roll across the floor.", ((0, 0),),
        material=Material.BONE, hit_points=10, vertical_extent_steps=1, difficult_debris=True,
    ),
    "environment.furniture.ritual_circle": WorldPropProfile(
        "Ritual circle", "A broad 2x2 carved arcane circle inlaid flush with the floor.",
        "Defaced ritual circle", "Scored and cracked stone disrupts the inscription.",
        ((0, 0), (1, 0), (0, 1), (1, 1)), material=Material.STONE, hit_points=30,
        vertical_extent_steps=1, blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.skull_pedestal": WorldPropProfile(
        "Skull pedestal", "A carved stone pedestal displaying a horned skull.",
        "Broken pedestal", "Cracked stone fragments make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=25, vertical_extent_steps=1, difficult_debris=True,
    ),
    "environment.furniture.skull_posts": WorldPropProfile(
        "Skull posts", "A cluster of grim boundary stakes topped with skulls.",
        "Broken skull posts", "Splintered stakes and skulls litter the ground.", ((0, 0),),
        material=Material.WOOD, hit_points=15, vertical_extent_steps=2, difficult_debris=True,
    ),
    "environment.furniture.pillar_brazier": WorldPropProfile(
        "Pillar brazier", "A carved stone pedestal supporting a glowing iron fire bowl.",
        "Toppled pillar brazier", "Scattered embers and cracked stone make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=35, vertical_extent_steps=1, difficult_debris=True,
        shoveable=False, visual_variants=("stone", "obsidian"),
    ),
    "environment.furniture.votive_rack": WorldPropProfile(
        "Votive candle rack", "A tiered wrought-iron stand flickering with prayer candles.",
        "Overturned votive rack", "Bent iron and melted wax cover the floor.", ((0, 0),),
        material=Material.METAL, hit_points=15, vertical_extent_steps=1,
    ),
    "environment.furniture.wall_sconce": WorldPropProfile(
        "Wall brazier sconce", "A heavy bracketed fire sconce bolted to the wall.",
        "Broken wall sconce", "Twisted metal and cold ash lie beneath the mount.", ((0, 0),),
        material=Material.STONE, hit_points=15, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "obsidian"),
    ),
    "environment.furniture.gong": WorldPropProfile(
        "Ceremonial gong", "A resonant suspended gong hanging within a tall frame.",
        "Collapsed gong", "A dented disc and shattered frame make difficult terrain.", ((0, 0),),
        material=Material.METAL, hit_points=30, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False, visual_variants=("bronze", "obsidian"),
    ),
    "environment.furniture.chime_rack": WorldPropProfile(
        "Chime rack", "A tall ceremonial hanger suspending four tuned bronze bells.",
        "Broken chime rack", "Fallen bells and snapped beams litter the floor.", ((0, 0),),
        material=Material.WOOD, hit_points=20, vertical_extent_steps=2,
        difficult_debris=True, visual_variants=("swaying",),
    ),
    "environment.furniture.bell_frame": WorldPropProfile(
        "Bell frame", "A heavy timber belfry frame holding a cast-bronze bell.",
        "Collapsed bell frame", "Cracked beams and a fallen bell make difficult terrain.", ((0, 0),),
        material=Material.METAL, hit_points=40, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.cauldron": WorldPropProfile(
        "Cast-iron cauldron", "A dark cast-iron cauldron heated over glowing coals.",
        "Cracked cauldron", "Split iron plates and spilled brew coat the floor.", ((0, 0),),
        material=Material.METAL, hit_points=27, vertical_extent_steps=1,
        difficult_debris=True, visual_variants=("tripod", "hanging", "bubbling"),
    ),
    # --- Audit drop: SC treasure & alchemy (`treasure_chests_SC_R4.md`) ---
    "environment.furniture.coin_pile": WorldPropProfile(
        "Coin pile", "A glittering heap of gold and silver coins.",
        "Scattered coins", "Loose coins gleam across the stones.", ((0, 0),),
        material=Material.METAL, hit_points=10, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.treasure_hoard": WorldPropProfile(
        "Treasure hoard", "A lavish mound of gold coin, goblets, gems, and coffers.",
        "Ransacked hoard", "Scattered metal and overturned coffers remain.", ((0, 0),),
        material=Material.METAL, hit_points=25, vertical_extent_steps=1, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.gold_chalices": WorldPropProfile(
        "Gold chalices", "A neat grouping of ornate ceremonial gold goblets.",
        "Crushed chalices", "Flattened gilt vessels litter the cell.", ((0, 0),),
        material=Material.METAL, hit_points=8, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False,
    ),
    "environment.furniture.golden_idol": WorldPropProfile(
        "Golden idol", "A gleaming gilded statue standing upon a stepped plinth.",
        "Toppled golden idol", "A dented gilded effigy rests beside its cracked base.", ((0, 0),),
        material=Material.METAL, hit_points=40, vertical_extent_steps=2, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.gilded_crest": WorldPropProfile(
        "Gilded wall crest", "An ornate gilded heraldic plaque mounted high on the wall.",
        "Fallen wall crest", "A bent heraldic plaque lies below the wall.", ((0, 0),),
        material=Material.METAL, hit_points=12, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.gilded_mirror": WorldPropProfile(
        "Gilded wall mirror", "A tall beveled mirror framed in gilded filigree.",
        "Shattered wall mirror", "Silvered glass shards litter the floor below.", ((0, 0),),
        material=Material.GLASS, hit_points=6, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.gem_casket": WorldPropProfile(
        "Gem casket", "A display pedestal cradling an open jeweled casket.",
        "Smashed gem casket", "Splintered lacquer and broken stone litter the floor.", ((0, 0),),
        material=Material.STONE, hit_points=20, vertical_extent_steps=1,
    ),
    "environment.furniture.crown_display": WorldPropProfile(
        "Crown display", "A velvet-draped stand presenting a regal gilded crown.",
        "Overturned crown display", "A fallen stand and torn velvet lie on the floor.", ((0, 0),),
        material=Material.WOOD, hit_points=12, vertical_extent_steps=1,
    ),
    "environment.furniture.sword_in_stone": WorldPropProfile(
        "Sword in stone", "A greatsword driven deep into a weathered mossy boulder.",
        "Fractured sword stone", "Split stone rubble surrounds the bent blade.", ((0, 0),),
        material=Material.STONE, hit_points=45, vertical_extent_steps=1, shoveable=False,
    ),
    "environment.furniture.treasure_table": WorldPropProfile(
        "Treasure table", "A heavy table laid out with glittering relics and coin pouches.",
        "Smashed treasure table", "Broken planks and scattered trinkets litter the floor.", ((0, 0),),
        material=Material.WOOD, hit_points=18, vertical_extent_steps=1, difficult_debris=True,
    ),
    "environment.furniture.reliquary": WorldPropProfile(
        "Reliquary", "A gilded glass-and-stone shrine housing sacred relics.",
        "Shattered reliquary", "Broken glass and gilt shards cover the ground.", ((0, 0),),
        material=Material.METAL, hit_points=22, vertical_extent_steps=1,
    ),
    "environment.furniture.alchemy_still": WorldPropProfile(
        "Alchemy still", "A coiled copper alembic and condenser flask rack.",
        "Shattered alchemy still", "Crushed copper coils and glass shards spill across the floor.", ((0, 0),),
        material=Material.METAL, hit_points=18, vertical_extent_steps=2,
        difficult_debris=True, visual_variants=("steaming",),
    ),
    "environment.furniture.armillary": WorldPropProfile(
        "Armillary sphere", "Nested engraved brass celestial rings mounted on a stand.",
        "Bent armillary sphere", "Twisted brass rings lie flattened on the floor.", ((0, 0),),
        material=Material.METAL, hit_points=18, vertical_extent_steps=2,
    ),
    "environment.furniture.telescope": WorldPropProfile(
        "Brass telescope", "A tripod-mounted astronomical refracting telescope.",
        "Broken telescope", "Bent brass tubing and shattered lenses litter the cell.", ((0, 0),),
        material=Material.METAL, hit_points=12, vertical_extent_steps=2,
    ),
    "environment.furniture.copper_vats": WorldPropProfile(
        "Copper brewing vats", "Twin riveted copper alchemical vats linked by pipes.",
        "Ruptured copper vats", "Dented vats and spilled residue make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.METAL, hit_points=35, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.dark_mirror": WorldPropProfile(
        "Dark standing mirror", "A towering obsidian-framed mirror with a smoky glass pane.",
        "Shattered dark mirror", "Jagged black glass shards make difficult terrain.", ((0, 0),),
        material=Material.GLASS, hit_points=12, vertical_extent_steps=2, blocks_optics=True,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.stone_table_set": WorldPropProfile(
        "Set stone banquet table", "A heavy carved stone table laid with goblets and platters.",
        "Cracked stone table", "Broken stone slabs make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.STONE, hit_points=40, vertical_extent_steps=1,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.obsidian_lectern": WorldPropProfile(
        "Obsidian lectern", "A carved volcanic-glass reading stand edged with runes.",
        "Shattered obsidian lectern", "Black glass fragments cover the floor.", ((0, 0),),
        material=Material.STONE, hit_points=27, vertical_extent_steps=1,
    ),
    "environment.furniture.obsidian_anvil": WorldPropProfile(
        "Obsidian anvil", "A heavy forged anvil seated on a banded obsidian block.",
        "Cracked obsidian anvil", "Split stone and gouged iron remain.", ((0, 0),),
        material=Material.METAL, hit_points=55, vertical_extent_steps=1, shoveable=False,
    ),
    "environment.furniture.candle_ledge": WorldPropProfile(
        "Wall candle ledge", "A narrow stone wall shelf lined with melted pillar candles.",
        "Broken candle ledge", "Fallen stone and wax lie beneath the wall.", ((0, 0),),
        material=Material.STONE, hit_points=12, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.wall_drape": WorldPropProfile(
        "Wall drape", "A tall pleated fabric drapery suspended down a wall panel.",
        "Torn wall drape", "Shredded cloth lies folded against the wall foot.", ((0, 0),),
        material=Material.FABRIC, hit_points=5, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    # --- Audit drop: SD leftovers (`leftovers_SD.md`) ---
    "environment.furniture.war_wagon": WorldPropProfile(
        "War wagon", "A reinforced timber-and-iron supply wagon built for rough trails.",
        "Wrecked war wagon", "Splintered boards and broken wheels make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=45, vertical_extent_steps=1,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.spiked_roller": WorldPropProfile(
        "Spiked roller", "A heavy timber barricade drum studded with iron spikes.",
        "Shattered spiked roller", "Broken logs and bent spikes make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=30, vertical_extent_steps=1,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.wood_shed": WorldPropProfile(
        "Wood shed", "A compact pitched-roof timber storage and drying shed.",
        "Collapsed wood shed", "A heap of splintered boards makes difficult terrain.", ((0, 0), (1, 0)),
        material=Material.WOOD, hit_points=40, vertical_extent_steps=2,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.rope_fence": WorldPropProfile(
        "Rope fence", "Wooden stanchion posts linked by taut hemp rope along a run.",
        "Cut rope fence", "Toppled posts and slack rope leave the cell passable.", ((0, 0),),
        material=Material.WOOD, hit_points=8, vertical_extent_steps=1,
    ),
    "environment.furniture.wainscot_panel": WorldPropProfile(
        "Wainscot panel", "A fitted lower-wall wooden panelling section spanning one cell.",
        "Splintered wainscot", "Broken trim boards pile at the wall foot.", ((0, 0),),
        material=Material.WOOD, hit_points=10, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.obsidian_forge": WorldPropProfile(
        "Obsidian forge", "A towering volcanic-glass foundry hearth veined with embers.",
        "Collapsed obsidian forge", "Shattered black stone and cold slag make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=65, vertical_extent_steps=3,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.obsidian_workbench": WorldPropProfile(
        "Obsidian workbench", "A stout dark-stone smithing and enchanting bench.",
        "Broken obsidian workbench", "Split black slabs and scattered tools make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=40, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.shrine_post": WorldPropProfile(
        "Shrine post", "A carved wayside timber-and-stone shrine marker.",
        "Broken shrine post", "Fallen carved timber litters the ground.", ((0, 0),),
        material=Material.WOOD, hit_points=18, vertical_extent_steps=2,
    ),
    "environment.furniture.wheel_shrine": WorldPropProfile(
        "Obsidian wheel shrine", "A ringed obsidian ritual monument set on a carved base.",
        "Shattered wheel shrine", "Black glass fragments make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=50, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.grave_mounds": WorldPropProfile(
        "Grave mounds", "Weathered earthen burial mounds topped with small stones.",
        "Leveled grave mounds", "Disturbed soil remains passable.", ((0, 0), (1, 0)),
        material=Material.EARTH, hit_points=18, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    # --- Audit drop: obsidian architectural props (`obsidian.md`) ---
    "environment.furniture.obsidian_bridge": WorldPropProfile(
        "Obsidian bridge span", "A flush obsidian girder bridge segment spanning a chasm.",
        "Broken bridge span", "Fractured black stone girder remains.", ((0, 0),),
        material=Material.STONE, hit_points=80, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("span", "end"),
    ),
    "environment.furniture.fan_steps": WorldPropProfile(
        "Grand fan steps", "A sweeping 3x2 semicircular three-riser stairway.",
        "Cracked fan steps", "Chipped and worn curved masonry steps.",
        ((0, 0), (1, 0), (2, 0), (0, -1), (1, -1), (2, -1)),
        material=Material.STONE, hit_points=90, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "obsidian"),
    ),
    "environment.furniture.fan_steps_quarter": WorldPropProfile(
        "Quarter fan steps", "A curving 2x2 corner stair quadrant with three risers.",
        "Cracked quarter steps", "Chipped corner masonry steps.",
        ((0, 0), (1, 0), (0, -1), (1, -1)),
        material=Material.STONE, hit_points=70, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "obsidian"),
    ),
    "environment.furniture.crypt_stair_mouth": WorldPropProfile(
        "Crypt stair mouth", "An arched descending stone stair shaft opening below floor level.",
        "Collapsed stair mouth", "Fallen arch stones choke the descending shaft.", ((0, 0), (1, 0)),
        material=Material.STONE, hit_points=80, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "obsidian"),
    ),
    # --- Audit drop: R1 rigged traps (`traps_R1.md`) ---
    "environment.trap.pit": WorldPropProfile(
        "Pit trap", "A hinged counterweighted trapdoor concealing a deep drop shaft.",
        "Jammed pit trap", "Broken trapdoor leaves hang loose over the pit edge.", ((0, 0),),
        material=Material.STONE, hit_points=25, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "obsidian"),
    ),
    "environment.trap.flame_jet.wall": WorldPropProfile(
        "Wall flame jet", "A shuttered wall nozzle wired to vent sheets of flame.",
        "Wrecked wall flame jet", "Scorched, jammed shutter plates remain in the wall.", ((0, 0),),
        material=Material.METAL, hit_points=25, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "iron"),
    ),
    "environment.trap.flame_jet.floor": WorldPropProfile(
        "Floor flame jet", "A grated floor vent designed to erupt with fire.",
        "Wrecked floor flame jet", "Bent, soot-blackened grates clog the vent.", ((0, 0),),
        material=Material.METAL, hit_points=25, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("iron", "stone"),
    ),
    "environment.trap.floor_saw": WorldPropProfile(
        "Floor saw trap", "A recessed two-cell track driving a spinning toothed blade.",
        "Wrecked floor saw", "A snapped saw disc wedges fast in its track.", ((0, 0), (1, 0)),
        material=Material.METAL, hit_points=30, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("iron", "stone"),
    ),
    "environment.trap.slot_scythe": WorldPropProfile(
        "Slot scythe trap", "A narrow two-cell floor slot housing a sweeping pendulum scythe.",
        "Wrecked slot scythe", "A bent scythe blade jams the floor channel.", ((0, 0), (1, 0)),
        material=Material.METAL, hit_points=30, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("iron", "stone"),
    ),
    "environment.trap.blade_pillar": WorldPropProfile(
        "Spinning blade pillar", "A rotating column bristling with whirling iron blades.",
        "Wrecked blade pillar", "A seized pillar with snapped blades makes difficult terrain.", ((0, 0),),
        material=Material.METAL, hit_points=45, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("stone", "iron"),
    ),
    "environment.trap.lightning_coils": WorldPropProfile(
        "Lightning coils", "Twin copper-wound arcane tesla pylons crackling with charge.",
        "Shattered lightning coils", "Fused copper coils and cracked insulators remain.", ((0, 0), (1, 0)),
        material=Material.METAL, hit_points=35, vertical_extent_steps=2,
        difficult_debris=True, shoveable=False,
    ),
    "environment.trap.lava_plate": WorldPropProfile(
        "Obsidian lava plate", "A glowing recessed volcanic-stone grate pulsing with molten heat.",
        "Cooled lava plate", "Dark cracked basalt seals the vent.", ((0, 0),),
        material=Material.STONE, hit_points=35, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    # --- Audit drop: R5 ambient rigs & R6 portals (`ambient_portals_R5R6.md`, `cages_portals.md`) ---
    "environment.furniture.hanging_censer": WorldPropProfile(
        "Hanging censer", "A heavy pierced-metal incense burner swaying on chains.",
        "Fallen censer", "A dented censer and spilled ash lie on the floor.", ((0, 0),),
        material=Material.METAL, hit_points=12, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.iron_ring_chandelier": WorldPropProfile(
        "Iron ring chandelier", "A wrought-iron wheel chandelier swaying with burning tapers.",
        "Fallen chandelier", "Bent iron rings and wax puddles litter the floor.", ((0, 0),),
        material=Material.METAL, hit_points=18, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.arcane_crystal_stand": WorldPropProfile(
        "Arcane crystal stand", "A levitating crystal slowly spinning above a carved pedestal.",
        "Shattered crystal stand", "Dull crystal shards surround the broken base.", ((0, 0),),
        material=Material.STONE, hit_points=30, vertical_extent_steps=2, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.orrery_pedestal": WorldPropProfile(
        "Orrery pedestal", "A gleaming brass clockwork planetary model rotating overhead.",
        "Smashed orrery", "Tangled brass rings and broken gears cover the floor.", ((0, 0),),
        material=Material.METAL, hit_points=25, vertical_extent_steps=2, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.glow_well_dome": WorldPropProfile(
        "Glowing well dome", "A domed stone font pulsing with luminescent turquoise water.",
        "Cracked glow well", "Darkened water drains through the broken basin.", ((0, 0),),
        material=Material.STONE, hit_points=40, vertical_extent_steps=1,
        difficult_debris=True, shoveable=False, water="basin",
    ),
    "environment.furniture.arcane_lantern": WorldPropProfile(
        "Arcane lantern stand", "A tall stand housing a spinning radiant blue arcane core.",
        "Broken arcane lantern", "Shattered glass and a dull frame remain.", ((0, 0),),
        material=Material.METAL, hit_points=18, vertical_extent_steps=2,
    ),
    "environment.furniture.magic_mirror": WorldPropProfile(
        "Magic mirror", "An ornate standing mirror shimmering with a swirling arcane surface.",
        "Shattered magic mirror", "Dim glass shards litter the base of the frame.", ((0, 0),),
        material=Material.GLASS, hit_points=14, vertical_extent_steps=2, blocks_optics=True,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.obsidian_shrine": WorldPropProfile(
        "Ember obsidian shrine", "A tall carved obsidian altar housing a rotating ember heart.",
        "Ruined obsidian shrine", "Black glass rubble surrounds extinguished cinders.", ((0, 0),),
        material=Material.STONE, hit_points=55, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.lava_obelisk": WorldPropProfile(
        "Lava obelisk", "A towering fractured obsidian spire glowing with molten veins.",
        "Collapsed lava obelisk", "Cooled dark rock shards make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=75, vertical_extent_steps=3,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.blood_fountain": WorldPropProfile(
        "Blood fountain", "A grim carved stone basin overflowing with crimson liquid.",
        "Cracked blood fountain", "Broken stone channels spill across the floor.", ((0, 0),),
        material=Material.STONE, hit_points=45, vertical_extent_steps=1,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.portal_arch": WorldPropProfile(
        "Portal archway", "A towering two-cell runed archway framing a planar threshold.",
        "Collapsed portal arch", "Inert carved arch stones make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.STONE, hit_points=90, vertical_extent_steps=3,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "obsidian"),
    ),
    "environment.furniture.portal_arch_wall": WorldPropProfile(
        "Wall portal arch", "A runed blind archway recessed against a wall face.",
        "Collapsed wall portal", "Cracked runed arch stones lie along the wall.", ((0, 0),),
        material=Material.STONE, hit_points=75, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.ritual_circle_portal": WorldPropProfile(
        "Ritual circle portal", "A one-cell glowing candle-ringed planar teleportation circle.",
        "Broken portal circle", "Smudged runes and knocked-over candles remain.", ((0, 0),),
        material=Material.STONE, hit_points=35, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    # --- Audit drop: dungeon finish (`dungeon_finish.md`) & bandit lean-to (`bandit_tents.md`) ---
    "environment.furniture.arched_curtain": WorldPropProfile(
        "Arched wall curtain", "A tall draped arch curtain hanging cleanly along a wall edge.",
        "Torn arched curtain", "Shredded fabric piles at the wall foot.", ((0, 0),),
        material=Material.FABRIC, hit_points=5, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.stone_bench_lamp": WorldPropProfile(
        "Stone bench with lamp", "A carved stone seat beside an integrated hooded streetlamp.",
        "Broken stone bench lamp", "Cracked masonry and shattered lantern glass remain.", ((0, 0),),
        material=Material.STONE, hit_points=30, vertical_extent_steps=2, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.cage_wagon": WorldPropProfile(
        "Prisoner cage wagon", "A heavy wheeled wooden wagon fitted with a barred iron cell.",
        "Wrecked cage wagon", "Splintered axles and bent bars make difficult terrain.", ((0, 0), (1, 0)),
        material=Material.METAL, hit_points=50, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.well_obsidian": WorldPropProfile(
        "Obsidian well", "A carved obsidian well curb fitted with a wrought-iron winch crane.",
        "Collapsed obsidian well", "Fractured black stones seal the well shaft.", ((0, 0),),
        material=Material.STONE, hit_points=45, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False, water="pump",
    ),
    "environment.furniture.spiral_stair_mouth_iron": WorldPropProfile(
        "Iron spiral stair mouth", "An iron-arched descending spiral shaft below floor level.",
        "Collapsed stair mouth", "Bent iron framing chokes the opening.", ((0, 0),),
        material=Material.METAL, hit_points=70, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.lean_to_shelter": WorldPropProfile(
        "Lean-to shelter", "A sloped hide-and-canvas wilderness camp shelter braced with brush.",
        "Collapsed lean-to", "Fallen poles, hide, and brush make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=10, vertical_extent_steps=2,
        difficult_debris=True, blocks_optics=True, blocks_propagation=True, shoveable=False,
    ),
    # --- Audit drop: R2/R3 triggers & drawbridge (`triggers_passages_R2R3.md`) ---
    "environment.wall_lever": WorldPropProfile(
        "Wall lever", "A heavy throw lever bolted onto a wall face to operate mechanisms.",
        "Broken wall lever", "A snapped handle hangs useless from the bracket.", ((0, 0),),
        material=Material.METAL, hit_points=15, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("stone", "iron"),
    ),
    "environment.drawbridge": WorldPropProfile(
        "Timber drawbridge", "A chained counterweighted wooden drawbridge spanning three cells.",
        "Shattered drawbridge", "Broken planks hang from slack iron chains.", ((0, 0), (1, 0), (2, 0)),
        material=Material.WOOD, hit_points=90, vertical_extent_steps=3,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("timber",),
    ),
    # --- Wave 2 parity: forest_pack woodland flora & trees (13 live shared_props pieces) ---
    "environment.vegetation.alpine_larch": WorldPropProfile(
        "Alpine larch", "A tall mountain conifer with tiered needle boughs and furrowed bark.",
        "Felled alpine larch", "Splintered larch trunk and needle boughs make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=35, vertical_extent_steps=4,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("autumn",),
    ),
    "environment.vegetation.alpine_larch_autumn": WorldPropProfile(
        "Autumn alpine larch", "A tall mountain larch whose deciduous needles burn golden-amber.",
        "Felled autumn larch", "Fallen trunk and scattered golden needles make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=35, vertical_extent_steps=4,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.ancient_oak": WorldPropProfile(
        "Ancient oak", "A gnarled broad-crowned oak rooted deep with heavy sprawling limbs.",
        "Felled ancient oak", "Massive split boughs and oak timber make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=60, vertical_extent_steps=5,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.beech_tree": WorldPropProfile(
        "Beech tree", "A smooth-barked woodland beech rising into a dense leafy canopy.",
        "Felled beech tree", "Broken beech trunk and heavy branches make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=45, vertical_extent_steps=5,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.silver_birch": WorldPropProfile(
        "Silver birch", "A slender pale-barked birch crowned with delicate fluttering leaves.",
        "Felled silver birch", "Snapped pale timber and twigs make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=30, vertical_extent_steps=4,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
        visual_variants=("tall",),
    ),
    "environment.vegetation.silver_birch_tall": WorldPropProfile(
        "Tall silver birch", "A lofty white-barked birch reaching high into the forest canopy.",
        "Felled tall birch", "A long fallen white trunk and branches make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=35, vertical_extent_steps=5,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.bramble_bush": WorldPropProfile(
        "Bramble bush", "A tangled thicket of thorny stems and wild woodland berries.",
        "Cleared brambles", "Cut thorny stems remain scattered as difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=10, vertical_extent_steps=1,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.woodland_fern": WorldPropProfile(
        "Woodland fern", "A arching rosette of damp forest fern fronds.",
        "Trampled fern", "Crushed fern fronds lie flat on the passable forest floor.", ((0, 0),),
        material=Material.WOOD, hit_points=4, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
        visual_variants=("large",),
    ),
    "environment.vegetation.woodland_fern_large": WorldPropProfile(
        "Large woodland fern", "A broad waist-high cluster of lush spreading fern fronds.",
        "Trampled large fern", "Flattened fronds litter the passable ground.", ((0, 0),),
        material=Material.WOOD, hit_points=6, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.vegetation.wildflower_tuft": WorldPropProfile(
        "Wildflower tuft", "A bright patch of meadow grass dotted with wild woodland blossoms.",
        "Crushed wildflowers", "Torn stems and bruised petals lie across the passable earth.", ((0, 0),),
        material=Material.WOOD, hit_points=2, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.mossy_boulder_cluster": WorldPropProfile(
        "Mossy boulder cluster", "A half-buried cluster of weathered fieldstones carpeted in green moss.",
        "Shattered mossy boulders", "Split stone fragments make difficult terrain.", ((0, 0),),
        material=Material.STONE, hit_points=30, vertical_extent_steps=1,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.mossy_oak_stump": WorldPropProfile(
        "Mossy oak stump", "A broad ancient oak stump furred with damp velvet moss and shelf fungi.",
        "Splintered oak stump", "Rotted wood chips and bark fragments leave the ground passable.", ((0, 0),),
        material=Material.WOOD, hit_points=18, vertical_extent_steps=1,
        blocks_propagation=True, shoveable=False,
    ),
    "environment.vegetation.mushroom_cluster": WorldPropProfile(
        "Mushroom cluster", "A damp fairy-ring cluster of woodland caps sprouting from humus.",
        "Crushed mushrooms", "Pulped fungal caps stain the passable forest floor.", ((0, 0),),
        material=Material.WOOD, hit_points=2, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    # --- Wave 2 parity: harbor_ships & maritime props (11 live shared_props pieces) ---
    "environment.furniture.fishing_smack": WorldPropProfile(
        "Fishing smack", "A sturdy coastal fishing boat rigged with gaff spar and coiled nets.",
        "Wrecked fishing smack", "Stove-in hull planks and tangled rigging make difficult terrain.",
        ((-1, 0), (0, 0), (1, 0)),
        material=Material.WOOD, hit_points=45, vertical_extent_steps=4,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.cargo_barge": WorldPropProfile(
        "Cargo barge", "A broad flat-bottomed harbor lighter stacked with tarped trade freight.",
        "Sunk cargo barge", "Splintered gunwales and scattered freight make difficult terrain.",
        ((-1, 0), (0, 0), (1, 0)),
        material=Material.WOOD, hit_points=55, vertical_extent_steps=2,
        blocks_propagation=True, difficult_debris=True, shoveable=False, open_storage=True,
    ),
    "environment.furniture.merchant_sloop": WorldPropProfile(
        "Merchant sloop", "A swift single-masted coastal merchantman moored along the quay.",
        "Wrecked merchant sloop", "Shattered hull timbers and fallen spars make difficult terrain.",
        ((-1, 0), (0, 0), (1, 0)),
        material=Material.WOOD, hit_points=65, vertical_extent_steps=6,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.boarding_gangplank": WorldPropProfile(
        "Boarding gangplank", "A cleated timber brow bridged from quay to ship rail.",
        "Splintered gangplank", "Broken boards leave the pier edge open.", ((0, 0),),
        material=Material.WOOD, hit_points=20, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.dock_crane": WorldPropProfile(
        "Dock crane", "A heavy timber harbour jib crane with geared winch drum and cargo hook.",
        "Collapsed dock crane", "Snapped boom timbers and tangled chains make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=40, vertical_extent_steps=5,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.ship_anchor": WorldPropProfile(
        "Ship anchor", "A heavy forged-iron admiralty anchor with timber stock and fluke ring.",
        "Broken ship anchor", "A bent iron shank and cracked stock lie across the deck.", ((0, 0),),
        material=Material.METAL, hit_points=40, vertical_extent_steps=1, shoveable=False,
    ),
    "environment.furniture.ship_capstan": WorldPropProfile(
        "Ship capstan", "A waist-high iron-banded timber drum used to haul heavy anchor cables.",
        "Shattered capstan", "Broken whelps and pawls leave the deck passable.", ((0, 0),),
        material=Material.WOOD, hit_points=30, vertical_extent_steps=1,
        blocks_propagation=True, shoveable=False,
    ),
    "environment.furniture.ship_mast": WorldPropProfile(
        "Ship mast", "A towering pine mainmast rigged with crosstrees, shrouds, and furled canvas.",
        "Broken ship mast", "A splintered mast stump and tangled cordage make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=60, vertical_extent_steps=6,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.ship_mast_broken": WorldPropProfile(
        "Broken ship mast", "A sheared jagged mast trunk draped in torn sailcloth and slack stays.",
        "Splintered mast stump", "Shattered timber and severed rigging make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=35, vertical_extent_steps=3,
        blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.ship_wheel": WorldPropProfile(
        "Ship helm wheel", "A spoked oak steering wheel mounted on a brass-bound binnacle stand.",
        "Smashed ship wheel", "Snapped spokes and a split binnacle leave the helm deck passable.", ((0, 0),),
        material=Material.WOOD, hit_points=18, vertical_extent_steps=2, shoveable=False,
    ),
    "environment.furniture.rope_coil": WorldPropProfile(
        "Coiled hawser", "A neat Flemish coil of tarred hemp mooring line resting on the planking.",
        "Severed rope coil", "Frayed lengths of hemp twine lie scattered across the ground.", ((0, 0),),
        material=Material.FABRIC, hit_points=6, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=True, pickable=True,
    ),
    # --- Wave 2 parity: decorative siege ammunition props (2 live shared_props pieces) ---
    "environment.furniture.trebuchet_stone": WorldPropProfile(
        "Trebuchet stone", "A rough-hewn limestone siege boulder shaped for counterweight engines.",
        "Cracked siege stone", "Split limestone shards lie harmlessly on the ground.", ((0, 0),),
        material=Material.STONE, hit_points=25, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=True,
    ),
    "environment.furniture.ballista_bolt": WorldPropProfile(
        "Ballista bolt", "A heavy iron-tipped hardwood siege quarrel fletched in thin timber.",
        "Snapped ballista bolt", "A splintered bolt shaft lies on the passable floor.", ((0, 0),),
        material=Material.WOOD, hit_points=5, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=True, pickable=True,
    ),
    # --- Wave 4 parity: C3 curved galleon kit, Ravenna coastal props & underground portals (15 classes / 22 pieces) ---
    "environment.furniture.galleon_bow": WorldPropProfile(
        "Galleon forecastle bow", "A curved carvel-planked galleon bow section with sculpted beakhead and walkable forecastle deck.",
        "Shattered galleon bow", "Stove-in stempost timbers and splintered bow planking make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=120, vertical_extent_steps=3,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.galleon_bow_wreck": WorldPropProfile(
        "Wrecked galleon bow", "A broken-backed galleon bow section listing with fractured ribs and torn planking.",
        "Collapsed galleon bow wreck", "Shattered bow ribs and waterlogged planks make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=80, vertical_extent_steps=3,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.galleon_mid_side": WorldPropProfile(
        "Galleon midship hull side", "A heavy oak midship bulwark and tumblehome gunwale pierced with bronze gunports.",
        "Breached galleon hull side", "Splintered bulwark rails and broken framing make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=100, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.galleon_mid_side_wreck": WorldPropProfile(
        "Wrecked galleon hull side", "A stove-in midship hull section exposing jagged oak frames and torn wales.",
        "Collapsed galleon hull wreck", "Rotted ribs and jagged planking make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=70, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.galleon_stern": WorldPropProfile(
        "Galleon sterncastle", "A towering gilded sterncastle with glazed captain's gallery, quarterdeck, and warm amber taffrail lantern.",
        "Ruined galleon sterncastle", "Collapsed stern timbers, shattered gallery glass, and a broken lantern make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=140, vertical_extent_steps=5,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.galleon_stern_wreck": WorldPropProfile(
        "Wrecked galleon sterncastle", "A listing, shattered galleon sterncastle with dark empty gallery frames and a snapped lantern stanchion.",
        "Collapsed sterncastle wreck", "Splintered transom planks and fallen quarterdeck beams make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=90, vertical_extent_steps=4,
        blocks_movement=False, occupies_bands=False, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.galleon_deck_plank": WorldPropProfile(
        "Galleon deck planking", "A caulked oak main-deck planking section bridging the galleon waist.",
        "Splintered deck planking", "Broken oak deck boards make the span difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=60, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.galleon_cabin_bulkhead": WorldPropProfile(
        "Galleon cabin bulkhead", "A panelled oak captain's cabin bulkhead framed with brass fittings and companionway doors.",
        "Smashed cabin bulkhead", "Broken timber panelling leaves the quarterdeck open.", ((0, 0),),
        material=Material.WOOD, hit_points=80, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.galleon_mast_tall": WorldPropProfile(
        "Tall galleon mainmast", "A towering pine mainmast stepped with fighting top, braced yardarms, standing rigging, and fluttering pennants.",
        "Felled galleon mainmast", "A snapped mast spar and tangled ratlines make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=90, vertical_extent_steps=7,
        blocks_optics=True, blocks_propagation=True, blocks_movement=False, occupies_bands=False,
        difficult_debris=True, shoveable=False,
    ),
    "environment.vegetation.umbrella_pine": WorldPropProfile(
        "Mediterranean umbrella pine", "A tall coastal stone pine with furrowed russet trunk and a broad parasol crown of dense needles.",
        "Felled umbrella pine", "A fallen pine trunk and heavy resinous boughs make difficult terrain.", ((0, 0),),
        material=Material.WOOD, hit_points=50, vertical_extent_steps=5,
        blocks_optics=True, blocks_propagation=True, difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.driftwood_log": WorldPropProfile(
        "Sun-bleached driftwood log", "A salt-scoured silvery timber trunk washed high onto the coastal sand.",
        "Splintered driftwood", "Dry weathered wood fragments lie scattered across the sand.", ((0, 0),),
        material=Material.WOOD, hit_points=20, vertical_extent_steps=1,
        blocks_propagation=True, blocks_movement=False, occupies_bands=False,
        difficult_debris=True, shoveable=False,
    ),
    "environment.furniture.dune_fence": WorldPropProfile(
        "Coastal dune fence", "A weathered chestnut-paling sand-trap fence angled against the sea wind.",
        "Collapsed dune fence", "Broken slats and loose wire lie half-buried in the drift sand.", ((0, 0),),
        material=Material.WOOD, hit_points=12, vertical_extent_steps=1,
        blocks_propagation=True, blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.dune_boardwalk": WorldPropProfile(
        "Coastal dune boardwalk", "A weathered timber plank duckboard laid across soft foredune sand.",
        "Broken dune boardwalk", "Split pine planks sink unevenly into the sand.", ((0, 0),),
        material=Material.WOOD, hit_points=24, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.culvert_arch": WorldPropProfile(
        "Vaulted drainage culvert arch", "A recessed masonry waterfront culvert archway fitted with heavy wrought-iron bars letting daylight pierce underground.",
        "Collapsed culvert arch", "Fallen voussoir stones and bent iron bars clutter the culvert mouth.", ((0, 0),),
        material=Material.STONE, hit_points=90, vertical_extent_steps=2,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
    "environment.furniture.retaining_grate_window": WorldPropProfile(
        "Retaining-wall grate window", "A recessed arched cellar ventilation window barred with forged iron crossbars set into masonry.",
        "Smashed grate window", "Cracked voussoir stones and bent grate bars frame the widened opening.", ((0, 0),),
        material=Material.STONE, hit_points=60, vertical_extent_steps=1,
        blocks_movement=False, occupies_bands=False, shoveable=False,
    ),
})

# Existing passive spatial-condition wire contract; no source or asset audit.
DEBRIS_CONTENT_REF = ContentRef(
    pack_id="content.neurodragon", definition_kind=ContentDefinitionKind.CONDITION,
    content_id="spatial_effect.environment.furniture_debris", content_version=1,
    definition_contract_hash="a74aa0ee0fa241101b5c7d3b2551d6386e4817a8ae5ad5e5cadbc4a15d5fdeb0",
)


class DestructionDebris(BaseCondition):
    """An item's shared behavior owns one ordinary difficult-terrain region."""
    creates = (AreaCondition,)

    name: str = "Destruction debris"
    condition_category: ConditionCategory = ConditionCategory.INTERNAL
    requires_intact_item: bool = False

    def on_owner_placement_committed(self, event: Event) -> None:
        if self.target_entity_uuid is None:
            return
        owner = BaseBlock.get(self.target_entity_uuid)
        if not isinstance(owner, BaseItem):
            return
        child = next((condition for _, identity in self.linked_conditions
                      if isinstance(condition := BaseCondition.get(identity), AreaCondition)), None)
        placement = get_map().get_object_placement(owner.uuid)
        if placement is None or owner.integrity is not ItemIntegrity.DESTROYED:
            if child is not None:
                child.deactivate(parent_event=event)
            return
        positions = set(placement.positions)
        # This fixed region's origin is a deterministic covered cell. The item
        # retains its own canonical anchor; this is not another item placement.
        origin = min(positions)
        if child is not None:
            previous_origin = child.position
            child.position = origin
            try:
                child.change_footprint(positions, parent_event=event)
            except BaseException:
                child.position = previous_origin
                raise
            return
        child = AreaCondition(
            source_entity_uuid=owner.uuid, name="Furniture debris",
            description="Broken furniture makes these floor spaces difficult terrain.",
            content_ref=DEBRIS_CONTENT_REF, position=origin, affected_positions=positions,
            layer=SpatialEffectLayer.GROUND_SURFACE,
            occupancy_policy=SpatialEffectOccupancyPolicy.OVERLAPPING,
            adds_difficult_terrain=True, requires_intact_item=False,
            duration=Duration(duration=None, duration_type=DurationType.PERMANENT),
        )
        result = child.activate(parent_event=event)
        if result is not None and not result.canceled and child.applied:
            self.add_linked_condition(child.uuid, child.uuid)


def settle_world_prop(item: BaseItem, parent_event: Event | None = None) -> None:
    """Install authored behavior and settle its actual committed placement."""
    profile = WORLD_PROP_PROFILES.get(item.item_id)
    if profile is None:
        return
    if not profile.difficult_debris or any(
            isinstance(condition, DestructionDebris) for condition in item.active_conditions.values()):
        return
    condition = DestructionDebris(
        source_entity_uuid=item.uuid, target_entity_uuid=item.uuid,
        duration=Duration(duration=None, duration_type=DurationType.PERMANENT),
    )
    result = item.add_condition(condition, parent_event=parent_event)
    if result is not None and not result.canceled and condition.applied:
        # Cold worlds already committed placement before publishing their first
        # fact. Settle from the real condition application, without replaying a
        # placement or inventing a previous destruction.
        condition.on_owner_placement_committed(result)


def _profile_tags(profile: WorldPropProfile) -> list[str]:
    return ["furniture", profile.material.value, *((SHOVEABLE_TAG,) if profile.shoveable else ()),
            *((WATER_PUMP_TAG if profile.water == "pump" else DRY_TAP_TAG,) if profile.water else ())]


def _checked_variant(item_id: str, profile: WorldPropProfile,
                     variant: ItemVisualVariantParameters | None) -> ItemVisualVariantParameters:
    return checked_item_variant(item_id, profile.visual_variants, variant)


def _container_body(item_id: str, profile: WorldPropProfile, variant: ItemVisualVariantParameters, *,
                    source_entity_uuid: UUID | None, is_open: bool,
                    supported_by_uuid: UUID | None = None, fill_looks: tuple[str, str, str] | None = None,
                    display_capacity: int = 1, has_lid: bool = True) -> StorageChest:
    """One profiled body that holds contents: the prop's name, footprint, blocking, material and debris."""
    placement = WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=profile.occupies_bands,
        vertical_extent_steps=profile.vertical_extent_steps, footprint_offsets=profile.footprint_offsets)
    aftermath = WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=False,
        vertical_extent_steps=profile.destroyed_vertical_extent_steps, footprint_offsets=profile.footprint_offsets)
    body = StorageChest(source_entity_uuid=source_entity_uuid or uuid4(), item_id=item_id,
        supported_by_uuid=supported_by_uuid,
        name=variant.display_name or profile.name, description=profile.description,
        visual_item_name=profile.name, visual_variant_id=variant.visual_variant_id,
        tags=[*_profile_tags(profile), "container"], is_targetable=True, is_open=is_open,
        blocks_movement=profile.blocks_movement, blocks_optics_field=profile.blocks_optics,
        blocks_propagation_field=profile.blocks_propagation,
        armor_class=(profile.armor_class if profile.armor_class is not None
                     else OBJECT_ARMOR_CLASS_BY_MATERIAL[profile.material]),
        world_placement_spec=placement, use_action_templates=[], fill_looks=fill_looks,
        has_lid=has_lid,
        display_capacity=display_capacity,
        destruction_profile=ItemDestructionProfile(name=profile.destroyed_name,
            description=profile.destroyed_description, placement_spec=aftermath))
    body.chest_inventory.source_entity_uuid = body.uuid
    body.use_action_templates.append(LootAllAction(source_entity_uuid=body.uuid, source_item_uuid=body.uuid,
        template=True, semantic_key="action.environment.storage_chest.loot_all"))
    body.health = body.create_item_health(body.uuid, profile.hit_points)
    settle_world_prop(body)
    return body


def build_searchable_prop(item_id: str, *, dc: int = 13,
                          skill: Literal["perception", "investigation"] = "perception",
                          source_entity_uuid: UUID | None = None,
                          variant: ItemVisualVariantParameters | None = None) -> StorageChest:
    """One profiled body (a desk, a false-backed wardrobe, loose boards) holding contents Search Inside frees.

    It keeps the prop's body and art, plus a lid; the caller puts the contents in its inventory.
    """
    profile = WORLD_PROP_PROFILES[item_id]
    body = _container_body(item_id, profile, _checked_variant(item_id, profile, variant),
                           source_entity_uuid=source_entity_uuid, is_open=False)
    install_concealment(body, ConcealedAspect.CONTENTS, dc, skill=skill)
    return body


OPEN_STORAGE_PROP_IDS = frozenset(item_id for item_id, profile in WORLD_PROP_PROFILES.items() if profile.open_storage)


def build_open_storage_prop(item_id: str, *, source_entity_uuid: UUID,
                             variant: ItemVisualVariantParameters | None = None,
                             supported_by_uuid: UUID | None = None) -> StorageChest:
    """Cargo and market stock use existing inventory/loot without invented fill artwork.

    Crates/counter fittings remain part of the body. The author supplies actual
    contents; emptying them does not claim a new visual-depletion state.
    """
    profile = WORLD_PROP_PROFILES[item_id]
    if not profile.open_storage:
        raise ValueError("This prop has no authored open-storage recipe")
    return _container_body(item_id, profile, _checked_variant(item_id, profile, variant),
        source_entity_uuid=source_entity_uuid, is_open=True, has_lid=False, supported_by_uuid=supported_by_uuid)


def build_display_prop(item_id: str, *, look: str | None = None, capacity: int = 1,
                       source_entity_uuid: UUID | None = None,
                       supported_by_uuid: UUID | None = None) -> StorageChest:
    """One rack, stand or wall mount whose pieces are taken with the ordinary loot actions.

    Its art follows what is left: `<look>_full`, `<look>_partly_empty` and `<look>_empty` (or
    plain `full`, `partly_empty`, `empty` without a look). The caller puts the pieces in it.
    """
    profile = WORLD_PROP_PROFILES[item_id]
    if look in profile.static_looks:
        raise ValueError(f"The {look} look is static (no stock states); use build_world_prop or place_wall_prop")
    _checked_variant(item_id, profile, ItemVisualVariantParameters(visual_variant_id=look) if look else None)
    prefix = f"{look}_" if look else ""
    return _container_body(item_id, profile, ItemVisualVariantParameters(), source_entity_uuid=source_entity_uuid,
        is_open=True, supported_by_uuid=supported_by_uuid,
        fill_looks=(f"{prefix}full", f"{prefix}partly_empty", f"{prefix}empty"),
        display_capacity=capacity, has_lid=False)


def build_searchable_pile(item_id: str = "environment.furniture.monster_nest", *,
                          source_entity_uuid: UUID | None = None, dc: int = 13) -> StorageChest:
    """A lidless pile with actual optional stock and one fixed source appearance."""
    if item_id not in {"environment.furniture.rat_nest", "environment.furniture.monster_nest",
                       "environment.furniture.garbage_pile"}:
        raise ValueError("A searchable pile requires an authored pile body")
    body = _container_body(item_id, WORLD_PROP_PROFILES[item_id], ItemVisualVariantParameters(),
        source_entity_uuid=source_entity_uuid, is_open=True, has_lid=False)
    install_concealment(body, ConcealedAspect.CONTENTS, dc)
    return body


_PROP_PLACEMENT_CACHE: dict[tuple[bool, int, tuple[tuple[int, int], ...]], WorldPlacementSpec] = {}
_PROP_DESTRUCTION_CACHE: dict[str, ItemDestructionProfile] = {}


def _cached_prop_placement_spec(
    occupies_bands: bool,
    vertical_extent_steps: int,
    footprint_offsets: tuple[tuple[int, int], ...],
) -> WorldPlacementSpec:
    key = (occupies_bands, vertical_extent_steps, footprint_offsets)
    spec = _PROP_PLACEMENT_CACHE.get(key)
    if spec is None:
        spec = _PROP_PLACEMENT_CACHE[key] = WorldPlacementSpec(
            kind=WorldPlacementKind.CENTER,
            occupies_bands=occupies_bands,
            vertical_extent_steps=vertical_extent_steps,
            footprint_offsets=footprint_offsets,
        )
    return spec


def _cached_prop_destruction_profile(item_id: str, profile: WorldPropProfile) -> ItemDestructionProfile:
    cached = _PROP_DESTRUCTION_CACHE.get(item_id)
    if cached is None:
        cached = _PROP_DESTRUCTION_CACHE[item_id] = ItemDestructionProfile(
            name=profile.destroyed_name,
            description=profile.destroyed_description,
            placement_spec=_cached_prop_placement_spec(
                False,
                profile.destroyed_vertical_extent_steps,
                profile.footprint_offsets,
            ),
        )
    return cached


def build_world_prop(
    item_id: str, *, source_entity_uuid: UUID | None = None,
    hit_points: int | None = None, integrity: ItemIntegrity = ItemIntegrity.INTACT,
    defer_behaviors: bool = False, variant: ItemVisualVariantParameters | None = None,
    supported_by_uuid: UUID | None = None, architecture: bool = False,
) -> WorldItem:
    """Compose one selected physical profile, without placing or breaking it. A prop is furniture unless its builder
    fixes it into the map's structure (a ladder that owns its connector)."""
    profile = WORLD_PROP_PROFILES[item_id]
    hp = profile.hit_points if hit_points is None else hit_points
    if hp < 1:
        raise ValueError("Furniture hit points must be positive")
    variant = _checked_variant(item_id, profile, variant)
    source = source_entity_uuid or uuid4()
    placement = _cached_prop_placement_spec(
        profile.occupies_bands, profile.vertical_extent_steps, profile.footprint_offsets
    )
    item = WorldItem(
        source_entity_uuid=source, item_id=item_id, name=variant.display_name or profile.name,
        supported_by_uuid=supported_by_uuid,
        visual_item_name=profile.name, visual_variant_id=variant.visual_variant_id,
        description=profile.description, tags=_profile_tags(profile),
        is_pickable=profile.pickable, is_targetable=True, architecture=architecture,
        blocks_movement=profile.blocks_movement,
        blocks_optics_field=profile.blocks_optics, blocks_propagation_field=profile.blocks_propagation,
        health=BaseItem.create_item_health(source, hp), integrity=integrity,
        armor_class=(profile.armor_class if profile.armor_class is not None
                     else OBJECT_ARMOR_CLASS_BY_MATERIAL[profile.material]),
        world_placement_spec=placement,
        destruction_profile=_cached_prop_destruction_profile(item_id, profile),
    )
    if not defer_behaviors:
        settle_world_prop(item)
    return item


def build_broken_chair(*, source_entity_uuid: UUID | None = None) -> WorldItem:
    """The source's side-lying ruined chair starts destroyed, without a break event."""
    return build_world_prop("environment.furniture.wooden_chair", source_entity_uuid=source_entity_uuid,
        integrity=ItemIntegrity.DESTROYED, variant=ItemVisualVariantParameters(visual_variant_id="side_lying"))
