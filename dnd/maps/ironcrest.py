"""Lazy blueprint loader for the 384x384 Grand Ironcrest Citadel showcase map."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID

from dnd.core.content.battlefields import BattlefieldDefinition, BattlefieldPreview
from dnd.core.gridmap import GridMap
from dnd.maps.blueprint_loader import build_blueprint
from dnd.types.atmosphere import WorldAtmosphereState
from dnd.types.display_regions import DisplayRegion
from dnd.types.position import WorldPosition
from dnd.types.world import LightLevel

BATTLEFIELD_ID = "battlefield.ironcrest_citadel_showcase"
TITLE = "Grand Ironcrest Citadel Showcase"
BLUEPRINT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "golden" / "ironcrest_citadel_showcase.json"


def blueprint_data(path: Path | None = None) -> dict[str, Any]:
    """Read and parse the Ironcrest canonical blueprint JSON on demand (zero import-time I/O)."""
    source = path or BLUEPRINT_PATH
    return json.loads(source.read_text(encoding="utf-8"))


def battlefield_definition() -> BattlefieldDefinition:
    """Return compact static catalog metadata for lazy `BATTLEFIELDS_BY_ID` lookup."""
    return BattlefieldDefinition(
        battlefield_id=BATTLEFIELD_ID,
        title=TITLE,
        origin=(0, 0),
        width=384,
        height=384,
        light_level="bright",
        tags=("large-map", "multi-floor", "underground", "stairs", "cliffs", "bright"),
        capabilities=("bright-light", "stacked-supports", "vertical-stairs"),
        atmosphere=WorldAtmosphereState(preset_id="morning"),
        preview=BattlefieldPreview(default_floor_z=None, cells=(), objects=()),
    )


def build_ironcrest(
    grid: GridMap,
    *,
    default_light: LightLevel | None = None,
    open_doors: bool = False,
    cold_wall_torches: bool = False,
    blueprint_path: Path | None = None,
) -> tuple[dict[str, WorldPosition], dict[str, UUID], tuple[DisplayRegion, ...], dict[str, Any]]:
    """Build Ironcrest Citadel onto `grid` via `build_blueprint` and return probes, objects, regions, and summary."""
    blueprint = blueprint_data(blueprint_path)
    built = build_blueprint(
        grid,
        blueprint,
        default_light=default_light,
        open_doors=open_doors,
        cold_wall_torches=cold_wall_torches,
    )
    probes: dict[str, WorldPosition] = {
        name: (int(coords[0]), int(coords[1]), int(coords[2]))
        for name, coords in built["probes"].items()
        if len(coords) >= 3
    }
    objects: dict[str, UUID] = dict(built["objects"])
    regions: tuple[DisplayRegion, ...] = tuple(built["regions"])
    return probes, objects, regions, built
