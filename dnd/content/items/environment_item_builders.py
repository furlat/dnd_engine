"""Direct constructors for authored world objects used by battlefields."""

from dataclasses import dataclass, replace
from types import MappingProxyType
from uuid import UUID, uuid4
from typing import Literal, Sequence

from dnd.core.base_actions import Cost
from dnd.core.concealment_types import Camouflage, ConcealedAspect
from dnd.actions import SpellAction
from dnd.blocks.base_item import BaseItem, UsableItem
from dnd.core.base_conditions import Duration
from dnd.core.condition_types import DurationType
from dnd.core.creature_types import DamageType
from dnd.core.gridmap import get_map
from dnd.core.item_types import DoorSwing, ItemDestructionProfile
from dnd.content.items.door_profiles import DOOR_PROFILES
from dnd.content.items.object_defenses import OBJECT_ARMOR_CLASS_BY_MATERIAL
from dnd.core.events import (
    Event,
    EventPhase,
    SpatialEffectInteractionEvent,
    ItemDestructionEvent,
)
from dnd.items.concealment import install_concealment
from dnd.items.visual_variants import ItemVisualVariantParameters, checked_item_variant
from dnd.content.items.wall_appearances import WALL_LININGS, checked_boundary_variant
from dnd.items.environment import (
    DIRECTIONAL_CHANNELS,
    DirectionalDoor,
    DirectionalWall,
    WALL_MAP_CHAR,
    wall_structure,
)
from dnd.items.environment_interactables import (
    ActivateDeviceAction,
    ArcaneDevice,
    CookAction,
    ControlLever,
    LeverLink,
    LootAllAction,
    PullLeverAction,
    RestAction,
    StorageChest,
    TrapLever,
)
from dnd.items.spell_items import SpellGrantingItem
from dnd.items.torches import StandingTorch, WallTorch
from dnd.residues import BLOOD_RESIDUE, DREAD_RESIDUE, POISON_RESIDUE, ResidueProfile, deposit_residues
from dnd.spatial.area_conditions import SpatialCondition
from dnd.spatial.environmental_conditions import OilSurface, WetSurface
from dnd.spatial.ignition import resolve_interaction
from dnd.core.ground import ground_footprint
from dnd.spells.conjuration import GreaseZone
from dnd.spells.evocation import ContinualFlameCondition, Fireball
from dnd.spells.enchantment import Sleep
from dnd.types.materials import Material
from dnd.types.senses import LightAppearance
from dnd.types.traps import TrapState
from dnd.types.material_deposits import MaterialDepositSource
from dnd.types.world import OccupancyLayer, WorldEdgeChannel
from dnd.types.world_placement import BoundaryStructure, BoundaryStructureKind, WorldPlacementKind, WorldPlacementSpec
from dnd.types.spatial_effects import (
    SpatialEffectInteractionIntensity,
    SpatialEffectInteractionOperation,
)


@dataclass(frozen=True, slots=True)
class LiquidSpillProfile:
    """Authored contents; the existing surface or residue owns all mechanics."""

    name: str
    material: Literal["oil", "water", "grease"] | ResidueProfile
    amount: int = 1
    radius_cells: int = 1


LIQUID_BARREL_PROFILES = MappingProxyType({
    "environment.blocker.oil_barrel": LiquidSpillProfile("Oil", "oil"),
    "environment.blocker.water_barrel": LiquidSpillProfile("Water", "water"),
    "environment.blocker.grease_barrel": LiquidSpillProfile("Grease", "grease"),
    "environment.blocker.blood_barrel": LiquidSpillProfile("Blood", BLOOD_RESIDUE, amount=5),
    "environment.blocker.poison_barrel": LiquidSpillProfile("Poison", POISON_RESIDUE),
    "environment.blocker.dread_blood_barrel": LiquidSpillProfile("Dread Blood", DREAD_RESIDUE),
})

_LIQUID_SURFACES: dict[
    Literal["oil", "water", "grease"], type[OilSurface] | type[WetSurface] | type[GreaseZone]
] = {
    "oil": OilSurface, "water": WetSurface, "grease": GreaseZone,
}


class LiquidBarrel(BaseItem):
    """One physical container composes its authored material on destruction."""
    creates = tuple(_LIQUID_SURFACES.values())

    spill_profile: LiquidSpillProfile = LIQUID_BARREL_PROFILES["environment.blocker.oil_barrel"]

    def _on_destroy(self, parent_event: Event | None) -> None:
        if not isinstance(parent_event, ItemDestructionEvent):
            raise ValueError("A liquid spill requires its item destruction event")
        placement = parent_event.previous_placement
        if placement is None:
            return
        spill_position = placement.position
        positions = ground_footprint(spill_position, self.spill_profile.radius_cells)
        if not positions:
            return
        deposit_source = MaterialDepositSource(
            deposit_uuid=parent_event.lineage_uuid, origin=spill_position,
            radius_cells=self.spill_profile.radius_cells,
        )
        material = self.spill_profile.material
        if isinstance(material, ResidueProfile):
            deposit_residues(material, {position: () for position in sorted(positions)},
                source_entity_uuid=self.uuid, parent_event=parent_event,
                amount=self.spill_profile.amount, deposit_source=deposit_source)
            return

        surface = _LIQUID_SURFACES[material](
            # Mundane grease has no caster. The destroyed item owns attribution,
            # so Grease's existing caster exemption cannot exempt the attacker.
            source_entity_uuid=self.uuid if material == "grease" else parent_event.source_entity_uuid,
            position=spill_position,
            affected_positions=positions,
            deposit_source=deposit_source,
            affected_occupancy_layers=frozenset({OccupancyLayer.GROUND}),
            duration=Duration(duration=None, duration_type=DurationType.PERMANENT),
            tags=set(),
        )
        # Spilling is not a new mixing rule. Leave incompatible ground owners
        # untouched; the existing material owner still arbitrates same-kind overlap.
        surface.affected_positions = {
            position for position in positions
            if all(isinstance(incumbent, SpatialCondition) and incumbent.content_ref == surface.content_ref
                   for incumbent in get_map().get_spatial_conditions_at(position, layer=surface.layer))
        }
        if not surface.affected_positions:
            surface.discard_from_runtime_owner()
            return
        activation = surface.activate(parent_event=parent_event)
        if activation is None or activation.canceled or not surface.applied:
            return
        if material != "oil" or DamageType.FIRE not in parent_event.damage_types:
            return

        interaction = SpatialEffectInteractionEvent(
            source_entity_uuid=parent_event.source_entity_uuid,
            source_entity_name=parent_event.source_entity_name,
            target_entity_uuid=surface.uuid,
            operation=SpatialEffectInteractionOperation.IGNITE,
            positions=tuple(sorted(surface.affected_positions)),
            intensity=SpatialEffectInteractionIntensity.STRONG,
            damage_type=DamageType.FIRE,
            source_object_uuid=self.uuid,
            source_item_id=self.item_id,
            parent_event=parent_event.uuid,
            phase=EventPhase.DECLARATION,
        )
        resolve_interaction(interaction)


# Preserve the old public constructor name without a second behavior class.
OilBarrel = LiquidBarrel


@dataclass(frozen=True, slots=True)
class SolidWallProfile:
    name: str
    material: Material


SOLID_WALL_PROFILES = MappingProxyType({
    "environment.wall.fantasy_a1": SolidWallProfile("Fantasy A1 Wall", Material.STONE),
    "environment.wall.fantasy_c1": SolidWallProfile("Fantasy C1 Wall", Material.WOOD),
    "environment.wall.fantasy_d1": SolidWallProfile("Fantasy D1 Wall", Material.STONE),
    "environment.wall.fantasy_d8": SolidWallProfile("Fantasy D8 Wall", Material.STONE),
    "environment.wall.fantasy_f1": SolidWallProfile("Fantasy F1 Wall", Material.STONE),
    "environment.wall.fantasy_f8": SolidWallProfile("Fantasy F8 Wall", Material.STONE),
    "environment.wall.fantasy_g1": SolidWallProfile("Fantasy G1 Wall", Material.WOOD),
    "environment.wall.stone_damp": SolidWallProfile("Damp Stone Wall", Material.STONE),
    "environment.wall.palisade_stake": SolidWallProfile("Stake Palisade Wall", Material.WOOD),
    "environment.wall.obsidian_runed": SolidWallProfile("Runed Obsidian Wall", Material.STONE),
    "environment.wall.iron_vault": SolidWallProfile("Iron Vault Wall", Material.METAL),
    "environment.wall.iron_railing": SolidWallProfile("Iron Railing", Material.METAL),
    "environment.wall.balustrade_stone": SolidWallProfile("Stone Balustrade", Material.STONE),
    "environment.wall.balustrade_obsidian": SolidWallProfile("Obsidian Balustrade", Material.STONE),
    "environment.wall.parapet_obsidian_spiked": SolidWallProfile("Spiked Obsidian Parapet", Material.STONE),
})

# Existing authoring callers can still enumerate material by native identity.
SOLID_WALL_MATERIALS = MappingProxyType({key: row.material for key, row in SOLID_WALL_PROFILES.items()})


def solid_wall_name(item_id: str) -> str:
    return SOLID_WALL_PROFILES[item_id].name


def build_solid_wall(item_id: str, source_entity_uuid: UUID, *,
                     variant: ItemVisualVariantParameters | None = None) -> DirectionalWall:
    """Compose the selected physical height on the ordinary wall lifecycle."""
    profile = SOLID_WALL_PROFILES[item_id]
    selected = checked_boundary_variant(item_id, WALL_LININGS, variant)
    return DirectionalWall(source_entity_uuid=source_entity_uuid, item_id=item_id,
        name=selected.display_name or profile.name, material=profile.material,
        visual_item_name=profile.name if selected.display_name else None,
        visual_variant_id=selected.visual_variant_id,
        wall_base=selected.wall_base, face_appearances=selected.face_appearances,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[profile.material], architecture=True)


def build_secret_door(item_id: str = "environment.door.secret_stone", *, dc: int = 15,
                      swing: DoorSwing = DoorSwing.OUTWARD,
                      looks_like: str = "environment.wall.fantasy_a1",
                      variant: ItemVisualVariantParameters | None = None,
                      camouflage_variant: ItemVisualVariantParameters | None = None) -> DirectionalDoor:
    """A door set flush in a wall: closed, a party that hasn't noticed or searched it out is shown the wall it is
    set in (its look, name and glyph, and a wall's structure of the door's own channels), nothing else."""
    if looks_like not in SOLID_WALL_PROFILES:
        raise ValueError("A secret door requires a full-height cardinal wall disguise")
    material = SOLID_WALL_MATERIALS[looks_like]
    shown = checked_boundary_variant(looks_like, WALL_LININGS, camouflage_variant)
    door = build_authored_door(item_id, swing=swing, variant=variant)
    install_concealment(door, ConcealedAspect.CAMOUFLAGE, dc, shows=Camouflage(item_id=looks_like,
        name=shown.display_name or solid_wall_name(looks_like), map_char=WALL_MAP_CHAR,
        visual_variant_id=shown.visual_variant_id, wall_base=shown.wall_base, face_appearances=shown.face_appearances,
        boundary_structure=wall_structure(material, door.blocked_channels)))
    return door


def build_directional_wall(
    *,
    display_name: str = "Directional Wall",
    blocked_channels: tuple[WorldEdgeChannel, ...] = DIRECTIONAL_CHANNELS,
    material: Material = Material.STONE,
    variant: ItemVisualVariantParameters | None = None,
) -> DirectionalWall:
    """Construct one breakable directional wall from direct topology facts."""
    selected = checked_boundary_variant("environment.directional_wall", WALL_LININGS, variant)
    return DirectionalWall._create_bulk_wall(
        item_id="environment.directional_wall",
        name=selected.display_name or display_name,
        visual_item_name=display_name if selected.display_name else None,
        visual_variant_id=selected.visual_variant_id,
        wall_base=selected.wall_base,
        face_appearances=selected.face_appearances,
        blocked_channels=blocked_channels,
        material=material,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[material],
    )


WOOD_FENCE_LOOKS = ("rail", "picket")


def build_wood_fence(*, variant: ItemVisualVariantParameters | None = None) -> DirectionalWall:
    """A 5-ft wooden fence on one boundary side: it stops bodies, not sight or effects. Its look is rail (horizontal
    planks, the default) or picket (vertical slats)."""
    selected = checked_item_variant("environment.wood_fence", WOOD_FENCE_LOOKS, variant)
    return DirectionalWall._create_bulk_wall(
        item_id="environment.wood_fence",
        name="Wood Fence",
        visual_variant_id=selected.visual_variant_id or WOOD_FENCE_LOOKS[0],
        structure_kind=BoundaryStructureKind.FENCE,
        blocked_channels=(WorldEdgeChannel.MOVEMENT,),
        material=Material.WOOD,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.WOOD],
        vertical_extent_steps=1,
    )


def build_cliff_face(*, display_name: str = "Cliff Face", height_steps: int = 2) -> DirectionalWall:
    """Construct an opaque cliff face; its authored height bounds each channel."""
    if height_steps < 1 or int(height_steps) != height_steps:
        raise ValueError("A cliff face requires a positive integral height in steps")
    return DirectionalWall._create_bulk_wall(
        item_id="environment.cliff_face",
        name=display_name,
        structure_kind=BoundaryStructureKind.CLIFF,
        vertical_extent_steps=height_steps,
        blocked_channels=DIRECTIONAL_CHANNELS,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.STONE],
        is_targetable=False,
        include_in_senses_objects=False,
        include_in_adjacent_senses_objects=False,
        include_in_available_object_actions=False,
    )


def build_embankment(*, height_steps: int = 2) -> DirectionalWall:
    """An earth bank: the face of a 1- or 2-step rise. Like a cliff face it blocks within its height; above it a line
    is clear. A taller drop is a cliff."""
    if height_steps not in (1, 2):
        raise ValueError("An embankment rises 1 or 2 steps; a taller drop is a cliff")
    return DirectionalWall._create_bulk_wall(
        item_id="environment.embankment",
        name="Embankment",
        structure_kind=BoundaryStructureKind.EMBANKMENT,
        blocked_channels=DIRECTIONAL_CHANNELS,
        material=Material.EARTH,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.EARTH],
        vertical_extent_steps=height_steps,
        is_targetable=False,
        include_in_senses_objects=False,
        include_in_adjacent_senses_objects=False,
        include_in_available_object_actions=False,
    )


def build_directional_door(
    *,
    display_name: str = "Directional Door",
    blocked_channels: tuple[WorldEdgeChannel, ...] = DIRECTIONAL_CHANNELS,
    is_open: bool = False,
    variant: ItemVisualVariantParameters | None = None,
) -> DirectionalDoor:
    """Construct one fixed directional door from direct topology facts."""
    selected = checked_boundary_variant("environment.directional_door", (), variant)
    return DirectionalDoor(
        source_entity_uuid=uuid4(),
        item_id="environment.directional_door",
        name=selected.display_name or display_name,
        visual_item_name=display_name if selected.display_name else None, visual_variant_id=selected.visual_variant_id,
        wall_base=selected.wall_base, face_appearances=selected.face_appearances,
        blocked_channels=blocked_channels,
        is_open=is_open,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.WOOD],
        architecture=True,
    )


def build_wall_torch() -> WallTorch:
    """Construct one fixed wall-mounted light source."""
    item = WallTorch(
        source_entity_uuid=uuid4(),
        item_id="environment.wall_torch",
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.WOOD],
        is_targetable=True,
        destruction_profile=ItemDestructionProfile(name="Broken Wall Torch"),
    )
    item.health = item.create_item_health(item.uuid, 5)
    return item


def build_standing_torch(source_entity_uuid: UUID | None = None) -> StandingTorch:
    """Construct one fixed freestanding light source (its own identity as the source unless an author is given)."""
    item = StandingTorch(
        source_entity_uuid=source_entity_uuid or uuid4(),
        item_id="environment.standing_torch",
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.WOOD],
        is_targetable=True,
        destruction_profile=ItemDestructionProfile(name="Broken Standing Torch"),
    )
    item.health = item.create_item_health(item.uuid, 5)
    return item


def build_wall_candle(source_entity_uuid: UUID, *, supported_by_uuid: UUID | None = None) -> WallTorch:
    """A small fixed candle using the existing ignite, extinguish and destruction lifecycle."""
    identity = uuid4()
    return WallTorch(uuid=identity, source_entity_uuid=source_entity_uuid, item_id="environment.wall_candle",
        supported_by_uuid=supported_by_uuid,
        name="Wall candle", description="A candle in a fixed metal wall holder.",
        tags=["light", Material.METAL.value], very_bright_radius_feet=0,
        bright_radius_feet=5, dim_radius_feet=5, flame_height_feet=6, appearance="candle",
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.METAL], is_targetable=True,
        destruction_profile=ItemDestructionProfile(name="Broken candle holder"),
        health=BaseItem.create_item_health(identity, 3))


def build_hearth_fire() -> WallTorch:
    """Construct one fire burning in a fireplace, as an exposed fixed flame."""
    return WallTorch(
        source_entity_uuid=uuid4(), item_id="environment.hearth_fire", name="Hearth fire",
        bright_radius_feet=20, dim_radius_feet=20, is_targetable=False, flame_height_feet=1,
        appearance="hearth",
    )


@dataclass(frozen=True, slots=True)
class LightFixturePreset:
    """Authoritative ignite/extinguish profile for fixed city & interior light fixtures."""
    item_id: str
    name: str
    description: str
    appearance: LightAppearance
    bright_radius_feet: int
    dim_radius_feet: int
    very_bright_radius_feet: int = 0
    flame_height_feet: int = 5
    material: Material = Material.METAL
    hit_points: int = 8
    broken_name: str = "Broken Light Fixture"
    targetable: bool = True
    default_color_hex: str | None = None
    default_intensity: float | None = None


LIGHT_FIXTURE_PRESETS: MappingProxyType[str, LightFixturePreset] = MappingProxyType({
    "environment.furniture.candle_stand": LightFixturePreset(
        item_id="environment.furniture.candle_stand", name="Candle Stand",
        description="A freestanding tall iron candelabrum holding wax tapers.",
        appearance="candle", bright_radius_feet=10, dim_radius_feet=10, flame_height_feet=5,
        material=Material.METAL, hit_points=6, broken_name="Bent Candle Stand",
        default_color_hex="#ffd08a", default_intensity=2.0,
    ),
    "environment.furniture.lantern_rope": LightFixturePreset(
        item_id="environment.furniture.lantern_rope", name="Hanging Lantern",
        description="A hooded oil lantern suspended from braided rope.",
        appearance="lantern", bright_radius_feet=15, dim_radius_feet=15, flame_height_feet=7,
        material=Material.METAL, hit_points=5, broken_name="Shattered Lantern",
        default_color_hex="#ffbf6b", default_intensity=3.2,
    ),
    "environment.furniture.bronze_chandelier": LightFixturePreset(
        item_id="environment.furniture.bronze_chandelier", name="Bronze Chandelier",
        description="A ringed bronze chandelier ringed with warm tallow candles.",
        appearance="chandelier", bright_radius_feet=20, dim_radius_feet=20, flame_height_feet=8,
        material=Material.METAL, hit_points=12, broken_name="Fallen Bronze Chandelier",
        default_color_hex="#ffd596", default_intensity=3.6,
    ),
    "environment.furniture.crystal_chandelier": LightFixturePreset(
        item_id="environment.furniture.crystal_chandelier", name="Crystal Chandelier",
        description="A multi-tiered faceted crystal chandelier diffusing bright light.",
        appearance="chandelier", bright_radius_feet=25, dim_radius_feet=20, very_bright_radius_feet=5,
        flame_height_feet=8, material=Material.GLASS, hit_points=8, broken_name="Shattered Crystal Chandelier",
        default_color_hex="#ffe2b0", default_intensity=4.2,
    ),
    "environment.furniture.fireplace": LightFixturePreset(
        item_id="environment.furniture.fireplace", name="Fireplace",
        description="A stone-hooded hearth throwing warm crackling firelight across the room.",
        appearance="hearth", bright_radius_feet=20, dim_radius_feet=20, very_bright_radius_feet=5,
        flame_height_feet=2, material=Material.STONE, hit_points=40, broken_name="Collapsed Fireplace",
        targetable=False, default_color_hex="#ff7f2a", default_intensity=4.6,
    ),
    "environment.furniture.forge_hearth": LightFixturePreset(
        item_id="environment.furniture.forge_hearth", name="Forge Hearth",
        description="A deep coal forge glowing hot orange beneath its chimney hood.",
        appearance="forge", bright_radius_feet=15, dim_radius_feet=15, very_bright_radius_feet=5,
        flame_height_feet=3, material=Material.STONE, hit_points=45, broken_name="Ruined Forge Hearth",
        targetable=False, default_color_hex="#ff5a1f", default_intensity=5.0,
    ),
    "environment.furniture.stone_forge": LightFixturePreset(
        item_id="environment.furniture.stone_forge", name="Stone Forge",
        description="A smithy's masonry forge filled with glowing embers.",
        appearance="forge", bright_radius_feet=15, dim_radius_feet=15, very_bright_radius_feet=5,
        flame_height_feet=3, material=Material.STONE, hit_points=45, broken_name="Ruined Stone Forge",
        targetable=False, default_color_hex="#ff5a1f", default_intensity=4.8,
    ),
    "environment.standing_torch": LightFixturePreset(
        item_id="environment.standing_torch", name="Street Lamp Post",
        description="A fixed freestanding lamp pole lighting a street or courtyard.",
        appearance="streetlamp", bright_radius_feet=20, dim_radius_feet=20, very_bright_radius_feet=0,
        flame_height_feet=8, material=Material.METAL, hit_points=10, broken_name="Broken Lamp Post",
        default_color_hex="#ffb45a", default_intensity=4.2,
    ),
    "environment.furniture.street_lamppost": LightFixturePreset(
        item_id="environment.furniture.street_lamppost", name="Street Lamppost",
        description="A tall iron swan-neck street lamppost with a glazed oil lantern.",
        appearance="streetlamp", bright_radius_feet=20, dim_radius_feet=20, very_bright_radius_feet=0,
        flame_height_feet=9, material=Material.METAL, hit_points=14, broken_name="Toppled Lamppost",
        default_color_hex="#ffb45a", default_intensity=4.2,
    ),
    "environment.furniture.wall_bracket_lantern": LightFixturePreset(
        item_id="environment.furniture.wall_bracket_lantern", name="Wall Bracket Lantern",
        description="A glazed oil lantern hung from a wrought-iron wall bracket.",
        appearance="lantern", bright_radius_feet=15, dim_radius_feet=15, very_bright_radius_feet=0,
        flame_height_feet=7, material=Material.METAL, hit_points=6, broken_name="Shattered Wall Lantern",
        default_color_hex="#ffbf6b", default_intensity=3.2,
    ),
    "environment.furniture.iron_brazier": LightFixturePreset(
        item_id="environment.furniture.iron_brazier", name="Standing Iron Brazier",
        description="A banded iron tripod fire bowl holding hot coals.",
        appearance="brazier", bright_radius_feet=20, dim_radius_feet=20, very_bright_radius_feet=5,
        flame_height_feet=4, material=Material.METAL, hit_points=16, broken_name="Overturned Brazier",
        default_color_hex="#ff8c2b", default_intensity=4.0,
    ),
    "environment.furniture.arcane_lamppost": LightFixturePreset(
        item_id="environment.furniture.arcane_lamppost", name="Arcane Lamppost",
        description="A stone-and-iron lamppost crowning a glowing violet crystal orb.",
        appearance="arcane", bright_radius_feet=20, dim_radius_feet=20, very_bright_radius_feet=0,
        flame_height_feet=10, material=Material.STONE, hit_points=18, broken_name="Shattered Arcane Post",
        default_color_hex="#9f7eff", default_intensity=3.8,
    ),
})


def build_lit_prop(
    item_id: str,
    *,
    source_entity_uuid: UUID | None = None,
    appearance: LightAppearance | None = None,
    color_hex: str | None = None,
    intensity: float | None = None,
    supported_by_uuid: UUID | None = None,
) -> WallTorch:
    """Build an ignitable/extinguishable fixed light fixture reusing the canonical `WallTorch` lifecycle."""
    preset = LIGHT_FIXTURE_PRESETS.get(item_id)
    if preset is None:
        raise KeyError(f"Unknown light fixture preset item_id={item_id!r}; expected one of {sorted(LIGHT_FIXTURE_PRESETS)}")
    identity = uuid4()
    return WallTorch(
        uuid=identity,
        source_entity_uuid=source_entity_uuid or uuid4(),
        item_id=preset.item_id,
        supported_by_uuid=supported_by_uuid,
        name=preset.name,
        description=preset.description,
        tags=["light", preset.material.value],
        very_bright_radius_feet=preset.very_bright_radius_feet,
        bright_radius_feet=preset.bright_radius_feet,
        dim_radius_feet=preset.dim_radius_feet,
        flame_height_feet=preset.flame_height_feet,
        appearance=appearance if appearance is not None else preset.appearance,
        color_hex=color_hex if color_hex is not None else preset.default_color_hex,
        intensity=intensity if intensity is not None else preset.default_intensity,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[preset.material],
        is_targetable=preset.targetable,
        destruction_profile=ItemDestructionProfile(name=preset.broken_name),
        health=BaseItem.create_item_health(identity, preset.hit_points) if preset.targetable else None,
    )


def build_continual_light_rod(source_entity_uuid: UUID) -> BaseItem:
    """A torch-sized metal rod shining with Continual Flame; placed by a wall it lights the room, and it
    can be picked up, its light covered while carried."""
    rod = BaseItem(source_entity_uuid=source_entity_uuid, item_id="gear.continual_light_rod",
        name="Continual-light rod", description="A torch-sized metal rod shining with a heatless flame.",
        tags=["light", Material.METAL.value], weight=2)
    flame = ContinualFlameCondition(source_entity_uuid=rod.uuid, target_entity_uuid=rod.uuid)
    result = rod.add_condition(flame)
    if result is None or result.canceled or not flame.applied:
        raise RuntimeError("Continual Flame could not be installed on the rod")
    return rod


def build_hunting_tapestry(source_entity_uuid: UUID) -> BaseItem:
    """One of R23's valuable hunting-scene tapestries, taken down off its wall hooks."""
    return BaseItem(source_entity_uuid=source_entity_uuid, item_id="treasure.hunting_tapestry",
        name="Hunting tapestry", description="A large, finely woven hunting-scene tapestry.",
        tags=["treasure", Material.FABRIC.value], weight=20)


def build_campfire(source_entity_uuid: UUID) -> UsableItem:
    """Construct one fixed campfire with direct rest/cook behaviors."""
    item_id = "environment.campfire"
    actions = [
        RestAction(
            source_entity_uuid=source_entity_uuid,
            template=True,
            semantic_key="action.environment.campfire.rest",
        ),
        CookAction(
            source_entity_uuid=source_entity_uuid,
            template=True,
            semantic_key="action.environment.campfire.cook",
        ),
    ]
    campfire = UsableItem(
        source_entity_uuid=source_entity_uuid,
        item_id=item_id,
        name="Campfire",
        description="A fixed camp object that supports resting and cooking.",
        is_pickable=False,
        map_char="*",
        use_action_templates=actions,
    )
    return campfire


def build_arcane_device(
    source_entity_uuid: UUID,
    *,
    heal_amount: int = 5,
) -> ArcaneDevice:
    """Construct one Arcana-gated healing device directly."""
    if heal_amount < 0:
        raise ValueError("arcane device heal_amount cannot be negative")
    item_id = "environment.arcane_device"
    action = ActivateDeviceAction(
        source_entity_uuid=source_entity_uuid,
        heal_amount=heal_amount,
        template=True,
        semantic_key="action.environment.arcane_device.activate",
    )
    identity = uuid4()
    device = ArcaneDevice(
        uuid=identity, health=BaseItem.create_item_health(identity, 27),
        source_entity_uuid=source_entity_uuid,
        item_id=item_id,
        is_targetable=True,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.STONE],
        destruction_profile=ItemDestructionProfile(
            name="Broken healing dispenser",
            description="A shattered stone font; its healing sockets no longer function.",
        ),
        use_action_templates=[action],
    )
    return device


def build_spell_device(
    *,
    item_id: str,
    name: str,
    spell_templates: Sequence[SpellAction],
    charges: int = -1,
    source_entity_uuid: UUID | None = None,
    scroll_cast_level: int = 1,
    hit_points: int = 32,
    concentration_capacity: int = 2,
    armor_class: int = 19,
) -> SpellGrantingItem:
    """Compose a fixed body identity with independently authored spell grants."""
    device = SpellGrantingItem(
        source_entity_uuid=source_entity_uuid or uuid4(),
        item_id=item_id,
        name=name,
        scroll_cast_level=scroll_cast_level,
        charges=charges,
        max_charges=charges,
        is_pickable=False,
        is_consumable=False,
        is_targetable=True,
        concentration_capacity=concentration_capacity,
        armor_class=armor_class,
        destruction_profile=ItemDestructionProfile(name=f"Broken {name}"),
        use_action_templates=list(spell_templates),
    )
    device.health = device.create_item_health(device.uuid, hit_points)
    return device


def build_authored_door(item_id: str, *, swing: DoorSwing = DoorSwing.OUTWARD,
                        is_open: bool = False, destruction_outcome: Literal["clear", "jammed"] = "clear",
                        hit_points: int | None = None, source_entity_uuid: UUID | None = None,
                        variant: ItemVisualVariantParameters | None = None,
                        architecture: bool = True) -> DirectionalDoor:
    """Compose a family through the existing boundary, use and damage contracts. A door is map architecture unless
    its builder composes it into furniture (a cabinet's or wardrobe's back)."""
    profile = DOOR_PROFILES[item_id]
    selected = checked_boundary_variant(item_id, profile.visual_variants, variant)
    if destruction_outcome not in ("clear", "jammed"):
        raise ValueError("Door destruction outcome must be clear or jammed")
    if destruction_outcome == "jammed" and not profile.supports_jammed_remnant:
        raise ValueError("This door family has no authored jammed outcome")
    hp = profile.hit_points if hit_points is None else hit_points
    if hp < 1:
        raise ValueError("Door hit points must be positive")
    owner = source_entity_uuid or uuid4()
    door = DirectionalDoor(source_entity_uuid=owner, item_id=item_id,
        health=BaseItem.create_item_health(owner, hp),
        armor_class=(profile.armor_class if profile.armor_class is not None
                     else OBJECT_ARMOR_CLASS_BY_MATERIAL[profile.material]),
        name=selected.display_name or profile.name, material=profile.material, mechanism=profile.mechanism,
        visual_item_name=profile.name if selected.display_name else None, visual_variant_id=selected.visual_variant_id,
        wall_base=selected.wall_base, face_appearances=selected.face_appearances,
        swing=swing, is_open=is_open, vertical_extent_steps=profile.vertical_extent_steps,
        world_placement_spec=WorldPlacementSpec(kind=WorldPlacementKind.BOUNDARY,
            occupies_bands=True, vertical_extent_steps=profile.vertical_extent_steps,
            footprint_offsets=profile.footprint_offsets),
        blocked_channels=profile.closed_channels, closed_contact_passage=profile.contact_passage, is_targetable=True,
        architecture=architecture,
        destruction_profile=ItemDestructionProfile(
            name=f"Broken {profile.name}", outcome=destruction_outcome, placement_spec=WorldPlacementSpec(
                kind=WorldPlacementKind.BOUNDARY, occupies_bands=True,
                vertical_extent_steps=profile.vertical_extent_steps, footprint_offsets=profile.footprint_offsets),
            boundary_structure=BoundaryStructure(structure=BoundaryStructureKind.DOOR,
                material=profile.material,
                blocked_channels=(WorldEdgeChannel.MOVEMENT,) if destruction_outcome == "jammed" else ())))
    return door


def build_arcane_machine_gun(
    source_entity_uuid: UUID,
    *,
    spell_templates: Sequence[SpellAction] | None = None,
    charges: int = -1,
) -> SpellGrantingItem:
    """Construct the arcane body with an aimed Sleep grant by default."""
    if spell_templates is None:
        spell_templates = [Sleep(
            source_entity_uuid=source_entity_uuid,
            caster_level=1,
            cast_at_level=1,
            cast_origin="source_item",
            target_sector_degrees=45,
            template=True,
            semantic_key="spell.sleep",
        )]
    return build_spell_device(
        source_entity_uuid=source_entity_uuid,
        item_id="environment.arcane_machine_gun",
        name="Arcane Machine Gun",
        spell_templates=spell_templates,
        charges=charges,
    )


def build_trap_lever(
    trap_condition_uuid: UUID | None = None,
    *,
    charges: int = 1,
    allow_activation: bool = False,
    pull_name: str = "Pull Lever",
    pull_state: TrapState = TrapState.DEACTIVATED,
    pull_costs: tuple[Cost, ...] = (),
) -> TrapLever:
    """Build a finite pull-only or explicitly reversible trap control; its pull action's name, the state it sets
    and its costs are the caller's (a trigger such as a turret's fire control sets ACTIVATED for an action)."""
    item_id = "environment.trap_lever"
    identity = uuid4()
    lever = TrapLever(
        uuid=identity, source_entity_uuid=identity,
        health=BaseItem.create_item_health(identity, 10),
        item_id=item_id,
        is_targetable=True,
        destruction_profile=ItemDestructionProfile(name="Broken Trap Lever"),
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.METAL],
        charges=charges,
        allow_activation=allow_activation,
        use_action_templates=[],
    )
    if trap_condition_uuid is not None:
        lever.use_action_templates.append(PullLeverAction(
            source_entity_uuid=lever.uuid,
            trap_condition_uuid=trap_condition_uuid,
            template=True,
            semantic_key="action.environment.trap_lever.pull",
            name=pull_name,
            desired_state=pull_state,
            costs=list(pull_costs),
        ))
    return lever


def build_control_lever(link: LeverLink, *, is_engaged: bool = False) -> ControlLever:
    """Construct a reusable handle connected to one placed light or door."""
    item = ControlLever(
        source_entity_uuid=uuid4(),
        item_id="environment.control_lever",
        is_targetable=True,
        destruction_profile=ItemDestructionProfile(name="Broken Control Lever"),
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.METAL],
        link=link,
        is_engaged=is_engaged,
    )
    item.health = item.create_item_health(item.uuid, 10)
    return item


@dataclass(frozen=True, slots=True)
class ContainerProfile:
    name: str
    description: str
    material: Material
    hit_points: int
    footprint_offsets: tuple[tuple[int, int], ...] = ((0, 0),)
    visual_variants: tuple[str, ...] = ()


# Triskelion Outer Ward containers (content push plan §4.A); locks arrive with §4.E.
CONTAINER_PROFILES = MappingProxyType({
    "environment.container.footlocker": ContainerProfile(
        "Footlocker", "A sturdy wooden footlocker.", Material.WOOD, 18),
    "environment.container.iron_bound_chest": ContainerProfile(
        "Iron-bound chest", "A heavy wooden chest bound with iron bands.", Material.WOOD, 27),
    "environment.container.huge_iron_chest": ContainerProfile(
        "Huge iron chest", "A huge iron chest.", Material.METAL, 27, ((0, 0), (1, 0))),
    "environment.container.iron_box": ContainerProfile(
        "Small iron box", "A small iron box.", Material.METAL, 10),
    "environment.container.long_wooden_box": ContainerProfile(
        "Long wooden box", "A long, shallow wooden box.", Material.WOOD, 10),
    "environment.container.coffin": ContainerProfile(
        "Pine coffin", "A cheap pine coffin with its lid.", Material.WOOD, 10, ((0, 0), (1, 0)),
        visual_variants=("obsidian",)),
    "environment.container.stone_sarcophagus": ContainerProfile(
        "Stone sarcophagus", "A carved stone burial chest with a fitted lid.", Material.STONE, 30,
        ((0, 0), (1, 0)), visual_variants=("obsidian",)),
    "environment.container.barrel": ContainerProfile(
        "Barrel", "A closed wooden barrel or cask.", Material.WOOD, 18),
    "environment.container.chest": ContainerProfile(
        "Wooden chest", "A sturdy wooden chest with a hinged lid.", Material.WOOD, 18),
    "environment.container.strongbox": ContainerProfile(
        "Iron-bound strongbox", "A compact iron-bound strongbox for valuables.", Material.METAL, 27),
    # Dungeon pack loot chests (`treasure_chests_SC_R4.md`, 6 Dec 2026)
    "environment.container.domed_chest": ContainerProfile(
        "Domed wooden chest", "A banded domed timber treasure chest with a hinged lid.", Material.WOOD, 18),
    "environment.container.iron_domed_chest": ContainerProfile(
        "Domed iron chest", "A heavy domed iron treasure chest with reinforced straps.", Material.METAL, 30),
    "environment.container.runed_iron_chest": ContainerProfile(
        "Runed iron chest", "An iron treasure chest etched with glowing arcane runes.", Material.METAL, 35),
    "environment.container.gold_chest": ContainerProfile(
        "Gilded chest", "An ornate gilded treasure chest fit for a royal vault.", Material.METAL, 30),
    "environment.container.obsidian_chest": ContainerProfile(
        "Obsidian chest", "A carved volcanic-glass chest veined with ember seams.", Material.STONE, 40),
})


def build_storage_chest(
    display_name: str,
    *,
    include_loot_all_action: bool,
    is_open: bool = False,
    item_id: str = "environment.storage_chest",
    source_entity_uuid: UUID | None = None,
    material: Material = Material.WOOD,
    hit_points: int = 18,
    footprint_offsets: tuple[tuple[int, int], ...] = ((0, 0),),
    description: str = "",
    tags: Sequence[str] = (),
    is_pickable: bool = False,
    fill_looks: tuple[str, str, str] | None = None,
    fill_item_ids: frozenset[str] | None = None,
) -> StorageChest:
    """Construct one fixed container; callers own its exact contents."""
    placement = WorldPlacementSpec(kind=WorldPlacementKind.CENTER, occupies_bands=False,
        vertical_extent_steps=1, footprint_offsets=footprint_offsets)
    chest = StorageChest(
        source_entity_uuid=source_entity_uuid or uuid4(),
        item_id=item_id,
        name=display_name,
        description=description,
        tags=list(tags),
        is_targetable=True,
        destruction_profile=ItemDestructionProfile(name=f"Broken {display_name}", placement_spec=placement),
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[material],
        is_open=is_open,
        is_pickable=is_pickable, fill_looks=fill_looks, fill_item_ids=fill_item_ids,
        use_action_templates=[],
        world_placement_spec=placement,
    )
    chest.chest_inventory.source_entity_uuid = chest.uuid
    if include_loot_all_action:
        action = LootAllAction(
            source_entity_uuid=chest.uuid,
            source_item_uuid=chest.uuid,
            template=True,
            semantic_key="action.environment.storage_chest.loot_all",
        )
        chest.use_action_templates.append(action)
    chest.health = chest.create_item_health(chest.uuid, hit_points)
    return chest


def build_container(item_id: str, source_entity_uuid: UUID) -> StorageChest:
    """Compose one profiled container with a loot-all action and no contents."""
    profile = CONTAINER_PROFILES[item_id]
    return build_storage_chest(profile.name, include_loot_all_action=True, item_id=item_id,
        source_entity_uuid=source_entity_uuid, material=profile.material,
        hit_points=profile.hit_points, footprint_offsets=profile.footprint_offsets,
        description=profile.description, tags=("environment", "container", "breakable", profile.material.value))


def build_fireball_cannon(
    *,
    charges: int = 3,
    spell_templates: Sequence[SpellAction] | None = None,
    range_feet: int = 225,
    target_sector_degrees: float | None = 45,
) -> SpellGrantingItem:
    """Construct the cannon body; custom grants retain their own targeting data."""
    minimum_cast_level = 3 if spell_templates is None else 1
    if spell_templates is None:
        spell_templates = [Fireball(
            source_entity_uuid=uuid4(),
            caster_level=5,
            cast_at_level=3,
            cast_origin="source_item",
            alt_range=range_feet,
            target_sector_degrees=target_sector_degrees,
            template=True,
            semantic_key="spell.fireball",
        )]
    return build_spell_device(
        item_id="environment.fireball_cannon",
        name="Fireball Cannon",
        scroll_cast_level=minimum_cast_level,
        charges=charges,
        spell_templates=spell_templates,
    )


def build_liquid_barrel(item_id: str, source_entity_uuid: UUID, *, radius_cells: int | None = None) -> LiquidBarrel:
    """Compose an authored barrel body and its independent ground aftermath."""
    profile = LIQUID_BARREL_PROFILES[item_id]
    if radius_cells is not None:
        if radius_cells < 0:
            raise ValueError("Liquid spill radius cannot be negative")
        profile = replace(profile, radius_cells=radius_cells)
    return LiquidBarrel(
        source_entity_uuid=source_entity_uuid,
        item_id=item_id,
        name=f"{profile.name} Barrel",
        description=f"A barrel filled with {profile.name.lower()}.",
        spill_profile=profile,
        is_pickable=False,
        is_targetable=True,
        health=BaseItem.create_item_health(source_entity_uuid, 12),
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.WOOD],
        destruction_profile=ItemDestructionProfile(
            name=f"Broken {profile.name} Barrel",
            description=f"A shattered barrel that has spilled its {profile.name.lower()}."),
        map_char="O",
        blocks_movement=True,
        blocks_optics_field=False,
        blocks_propagation_field=False,
    )


def build_oil_barrel(source_entity_uuid: UUID, *, radius_cells: int | None = None) -> LiquidBarrel:
    """Keep the existing authored oil constructor and content identity."""
    return build_liquid_barrel("environment.blocker.oil_barrel", source_entity_uuid, radius_cells=radius_cells)


__all__ = [
    "build_arcane_device",
    "build_arcane_machine_gun",
    "build_campfire",
    "build_cliff_face",
    "build_control_lever",
    "build_directional_door",
    "build_directional_wall",
    "build_fireball_cannon",
    "build_liquid_barrel",
    "build_oil_barrel",
    "build_spell_device",
    "build_storage_chest",
    "build_standing_torch",
    "build_trap_lever",
    "build_wall_torch",
]
