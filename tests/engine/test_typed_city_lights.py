"""Tests for typed city light appearances, optional presentation tints, fixture builders, and blueprint lowering."""
from __future__ import annotations

from uuid import uuid4

import pytest

from dnd.content.items.environment_item_builders import (
    LIGHT_FIXTURE_PRESETS,
    build_hearth_fire,
    build_lit_prop,
    build_wall_candle,
)
from dnd.core.gridmap import get_map
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.maps.blueprint_loader import build_blueprint
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.senses import (
    LIGHT_APPEARANCES,
    SenseMode,
    SensesType,
    normalize_light_appearance,
    wire_light_appearance,
)
from dnd.types.world import LightLevel


@pytest.fixture(autouse=True)
def _clean_runtime():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def _make_dark_floor(w: int = 12, h: int = 12):
    grid = get_map()
    for x in range(w):
        for y in range(h):
            grid.set_tile(x, y, 0, fire_event=False, default_light=LightLevel.DARKNESS)
    return grid


def test_normalize_and_wire_projection_preserves_schema_33_literals():
    assert len(LIGHT_APPEARANCES) == 14
    for app in LIGHT_APPEARANCES:
        assert normalize_light_appearance(app) == app
        assert wire_light_appearance(app) in ("torch", "neutral")
    assert normalize_light_appearance("campfire") == "hearth"
    assert normalize_light_appearance("cool") == "moonlight"
    assert normalize_light_appearance("unknown_bogus", default="streetlamp") == "streetlamp"
    assert wire_light_appearance("streetlamp") == "torch"
    assert wire_light_appearance("forge") == "torch"
    assert wire_light_appearance("arcane") == "neutral"
    assert wire_light_appearance("moonlight") == "neutral"
    assert wire_light_appearance("alchemical") == "neutral"


def test_typed_light_source_preserves_mechanical_light_level_and_senses():
    grid = _make_dark_floor()
    src_id = grid.add_light_source(
        position=(5, 5, 0),
        bright_radius_feet=15,
        dim_radius_feet=15,
        appearance="arcane",
        color_hex="#9f7eff",
        intensity=3.8,
        publish_event=False,
    )
    src = grid._light_sources[src_id]
    assert src.appearance == "arcane"
    assert src.color_hex == "#9f7eff"
    assert src.intensity == pytest.approx(3.8)
    # Mechanical light level strictly follows bright/dim radii regardless of color_hex/appearance.
    assert grid.get_tile(5, 5, 0).resolved_light_level is LightLevel.BRIGHT_LIGHT
    assert grid.get_tile(9, 5, 0).resolved_light_level is LightLevel.DIM_LIGHT

    game = Game()
    try:
        observer = Entity.create(uuid4(), "Watcher", config=EntityConfig(position=(6, 5, 0)))
        observer.senses.sense_modes = [SenseMode(sense_type=SensesType.DARKVISION, range_feet=60)]
        observer.compose_entity()
        game.deploy_entity(observer, (6, 5, 0))
        observer.update_entity_senses(max_distance=8)
        perceived = observer.senses.light_sources[src_id]
        assert perceived.appearance == "arcane"
        assert perceived.color_hex == "#9f7eff"
        assert perceived.intensity == pytest.approx(3.8)
    finally:
        game.close()


def test_build_lit_prop_ignite_extinguish_lifecycle():
    grid = _make_dark_floor()
    expected = {
        "environment.furniture.candle_stand": "candle",
        "environment.furniture.lantern_rope": "lantern",
        "environment.furniture.bronze_chandelier": "chandelier",
        "environment.furniture.crystal_chandelier": "chandelier",
        "environment.furniture.fireplace": "hearth",
        "environment.furniture.forge_hearth": "forge",
        "environment.furniture.stone_forge": "forge",
        "environment.standing_torch": "streetlamp",
        "environment.furniture.street_lamppost": "streetlamp",
        "environment.furniture.wall_bracket_lantern": "lantern",
        "environment.furniture.iron_brazier": "brazier",
        "environment.furniture.arcane_lamppost": "arcane",
    }
    assert set(LIGHT_FIXTURE_PRESETS.keys()) == set(expected.keys())
    for idx, (item_id, exp_app) in enumerate(expected.items()):
        pos = ((idx % 8) + 1, 2 + (idx // 8) * 2, 0)
        prop = build_lit_prop(item_id)
        assert prop.appearance == exp_app
        assert not prop.is_lit
        prop.place_on_grid(pos)
        prop.light()
        assert prop.is_lit
        assert prop._light_source_uuid is not None
        ls = grid._light_sources[prop._light_source_uuid]
        assert ls.appearance == exp_app
        assert ls.color_hex == prop.color_hex
        assert grid.get_tile(*pos).resolved_light_level in (LightLevel.BRIGHT_LIGHT, LightLevel.VERY_BRIGHT)
        prop.put_out()
        assert not prop.is_lit

    assert build_wall_candle(uuid4()).appearance == "candle"
    assert build_hearth_fire().appearance == "hearth"
    with pytest.raises(KeyError):
        build_lit_prop("environment.furniture.not_a_light")


def test_blueprint_loader_lowers_typed_city_lights():
    grid = get_map()
    bp = {
        "meta": {"schema": "nd.map_blueprint.v1", "map_id": "city_light_test", "default_light": "darkness"},
        "tiles": [{"x": x, "y": y, "z": 0, "support_kind": "ground"} for x in range(8) for y in range(8)],
        "lights": [
            {
                "id": "lamp_main",
                "pos": [2.0, 1.0, 2.0],
                "cell": [2, 2, 0],
                "color": [1.0, 0.706, 0.353],
                "bright_feet": 20.0,
                "dim_feet": 15.0,
                "energy": 4.2,
                "appearance": "streetlamp",
                "lit": True,
            },
            {
                "id": "unlit_lamp",
                "pos": [6.0, 1.0, 6.0],
                "cell": [6, 6, 0],
                "appearance": "arcane",
                "lit": False,
            },
        ],
    }
    res = build_blueprint(grid, bp)
    assert "lamp_main" in res["lights"]
    assert "unlit_lamp" not in res["lights"]
    ls = grid._light_sources[res["lights"]["lamp_main"]]
    assert ls.appearance == "streetlamp"
    assert ls.color_hex == "#ffb45a"
    assert ls.intensity == pytest.approx(4.2)
    assert grid.get_tile(2, 2, 0).resolved_light_level is LightLevel.BRIGHT_LIGHT
