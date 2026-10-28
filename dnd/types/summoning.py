"""Passive choices and provenance for temporary creature existence."""

from dnd.types.position import WorldPosition

from enum import Enum
from types import MappingProxyType
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from dnd.core.content.recipes import ContentRecipe
from dnd.core.condition_types import DurationType
from dnd.core.creature_types import DamageType


class SummonFamily(str, Enum):
    SPIRITUAL_WEAPON = "spiritual_weapon"
    FLAMING_SPHERE = "flaming_sphere"
    ELEMENTAL = "elemental"
    PLANAR_ALLY = "planar_ally"
    DRAGON = "dragon"
    ANIMALS = "animals"
    FEY = "fey"
    FIEND = "fiend"


class DragonColor(str, Enum):
    BLACK = "black"
    BLUE = "blue"
    GREEN = "green"
    RED = "red"
    WHITE = "white"


DRAGON_COLOR_DAMAGE = MappingProxyType({
    DragonColor.BLACK: DamageType.ACID,
    DragonColor.BLUE: DamageType.LIGHTNING,
    DragonColor.GREEN: DamageType.POISON,
    DragonColor.RED: DamageType.FIRE,
    DragonColor.WHITE: DamageType.COLD,
})


class SummonManifestation(str, Enum):
    SPELL_CONSTRUCT = "spell_construct"
    NATURAL = "natural"
    FEY_SPIRIT = "fey_spirit"
    FIEND = "fiend"


class SummonSustain(str, Enum):
    NONE = "none"
    EXISTENCE = "existence"
    CONTROL = "control"


class SummonDepartureCause(str, Enum):
    EXPIRED = "expired"
    DISMISSED = "dismissed"
    DEFEATED = "defeated"
    CASTER_DEFEATED = "caster_defeated"
    SUSTAIN_LOST = "sustain_lost"
    CLOSED = "closed"


class SummonSelection(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    family: SummonFamily
    form_id: str = Field(min_length=1)
    cast_at_level: int = Field(ge=1, le=9)
    target_position: WorldPosition


class SummonRules(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    duration_rounds: int = Field(gt=0)
    duration_type: DurationType = DurationType.ROUNDS
    sustain: SummonSustain


class SummonApplication(BaseModel):
    """Passive native cast routing; replay never resolves its runtime identities."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    selection: SummonSelection
    binding_uuid: UUID
    action_uuid: UUID


class SummonOrigin(BaseModel):
    """Immutable origin; contains no copied creature state or controller."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    summoner_uuid: UUID
    cast_lineage_uuid: UUID
    recipe: ContentRecipe
    form_id: str = Field(min_length=1)
    manifestation: SummonManifestation
    existence_condition_uuid: UUID
    control_condition_uuid: UUID | None = None


class TerminalOwnerRelease(BaseModel):
    """Exact ending existence owner, never an unrestricted force flag."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entity_uuid: UUID
    existence_condition_uuid: UUID
    cause: SummonDepartureCause
    parent_event_uuid: UUID | None = None

    @property
    def mandatory(self) -> bool:
        return self.cause is not SummonDepartureCause.DISMISSED
