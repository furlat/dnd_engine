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
        difficult_debris=True, shoveable=False, visual_variants=("slender", "broad_boughs", "wide")),
    "environment.vegetation.bare_tree": WorldPropProfile(
        "Bare tree", "A leafless rooted trunk with spreading bare branches.",
        "Felled bare tree", "Splintered trunk and branches make difficult terrain.", ((0, 0),),
        hit_points=25, vertical_extent_steps=3, blocks_propagation=True, difficult_debris=True,
        shoveable=False, visual_variants=("forked", "branching")),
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
        difficult_debris=True, blocks_propagation=True, shoveable=False, water="pump"),
    "environment.furniture.pitched_tent": WorldPropProfile(
        "Pitched tent", "A small pegged canvas tent occupying two floor spaces.",
        "Collapsed tent", "Torn canvas and poles make the floor difficult terrain.",
        ((0, 0), (1, 0)), material=Material.FABRIC, hit_points=10,
        difficult_debris=True, blocks_optics=True, blocks_propagation=True, shoveable=False,
        visual_variants=("red",)),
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
        visual_variants=("gilded_plate",),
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
        name="Tavern sign", description="A sign showing a pale yellow bear skull on blue.",
        destroyed_name="Broken sign", destroyed_description="Splintered sign against the wall.",
        footprint_offsets=((0, 0),), hit_points=5, blocks_movement=False, occupies_bands=False,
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
    placement = WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=profile.occupies_bands,
        vertical_extent_steps=profile.vertical_extent_steps, footprint_offsets=profile.footprint_offsets)
    aftermath = WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=False,
        vertical_extent_steps=profile.destroyed_vertical_extent_steps, footprint_offsets=profile.footprint_offsets)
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
        destruction_profile=ItemDestructionProfile(
            name=profile.destroyed_name, description=profile.destroyed_description,
            placement_spec=aftermath,
        ),
    )
    if not defer_behaviors:
        settle_world_prop(item)
    return item


def build_broken_chair(*, source_entity_uuid: UUID | None = None) -> WorldItem:
    """The source's side-lying ruined chair starts destroyed, without a break event."""
    return build_world_prop("environment.furniture.wooden_chair", source_entity_uuid=source_entity_uuid,
        integrity=ItemIntegrity.DESTROYED, variant=ItemVisualVariantParameters(visual_variant_id="side_lying"))
