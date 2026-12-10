"""Authored and runtime world atmosphere state (lighting preset, solar time, weather, wind)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

WeatherKind = Literal['clear', 'overcast', 'rain', 'storm', 'snow', 'fog', 'ash']


def _unset(value: object) -> bool:
    return value is None


class WorldWindState(BaseModel):
    """Ambient wind vector and turbulence parameters for foliage, cloth, and particle presentation."""

    model_config = ConfigDict(extra='forbid', frozen=True, allow_inf_nan=False)

    direction_deg: float = Field(
        default=35.0,
        ge=0.0,
        lt=360.0,
        description='Compass bearing in degrees from which ambient wind blows.',
    )
    strength: float = Field(
        default=0.58,
        ge=0.0,
        le=3.0,
        description='Normalized ambient wind strength (0 calm, 1 brisk, >1 gale).',
    )
    swirl: float = Field(
        default=0.65,
        ge=0.0,
        le=2.0,
        description='Turbulent swirl factor for foliage and cloth animation.',
    )


class WorldAtmosphereState(BaseModel):
    """Optional world or local-area atmosphere specification."""

    model_config = ConfigDict(extra='forbid', frozen=True, allow_inf_nan=False)

    preset_id: str | None = Field(
        default=None,
        min_length=1,
        exclude_if=_unset,
        description='Named atmosphere/lighting preset identifier (e.g. bright_noon, golden_hour, cavern_dark).',
    )
    time_of_day_hours: float | None = Field(
        default=None,
        ge=0.0,
        lt=24.0,
        exclude_if=_unset,
        description='Local solar clock time in hours [0.0, 24.0).',
    )
    weather: WeatherKind | None = Field(
        default=None,
        exclude_if=_unset,
        description='Active ambient weather mode.',
    )
    wind: WorldWindState | None = Field(
        default=None,
        exclude_if=_unset,
        description='Ambient wind direction, strength, and turbulence.',
    )


__all__ = [
    'WeatherKind',
    'WorldAtmosphereState',
    'WorldWindState',
]
