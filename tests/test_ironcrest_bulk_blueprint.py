"""Tests for Wave-2 GridMap.bulk_load(), uint32 bitpacked LineStore, blueprint lowering, and Ironcrest Citadel."""
from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from uuid import uuid4

import numpy as np
import pytest

from dnd.core.base_block import BaseBlock
from dnd.core.content.battlefields import BattlefieldDefinition
from dnd.core.events import EventQueue
from dnd.core.gridmap import GridMap, get_map
from dnd.core.layered_sight import BAND_FEET, SAMPLE_FEET, LineStore, lines_clear, new_line_store, write_line_store
from dnd.core.navigation import route
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy,
    TraversalConnectorDefinition,
    TraversalConnectorKind,
)
from dnd.maps import ironcrest
from dnd.maps.blueprint_loader import build_blueprint
from dnd.scenarios.battlefield_catalog import BATTLEFIELDS, BATTLEFIELDS_BY_ID
from dnd.scenarios.encounter_compatibility import _has_cross_faction_path
from dnd.types.world import CardinalDirection, LightLevel, WorldEdgeChannel
from dnd.types.world_placement import WorldPlacementKind

_TOOLS_MAPGEN = Path(__file__).resolve().parents[2] / "tools" / "mapgen"
if str(_TOOLS_MAPGEN) not in sys.path:
    sys.path.insert(0, str(_TOOLS_MAPGEN))
import walk_graph  # noqa: E402


def _reset_world() -> None:
    GridMap.reset()
    BaseBlock._registry.clear()
    EventQueue.reset()


@pytest.fixture()
def clean_world() -> Iterator[GridMap]:
    _reset_world()
    grid = get_map()
    yield grid
    _reset_world()


def _mini_multi_floor_blueprint() -> dict:
    """Deterministic multi-storey blueprint exercising bulk_load vs legacy parity."""
    tiles = []
    # Ground at z=0 (0..9 x 0..9), shallow water at (8, 8, 0), sub-cellar at z=-2 (1..4 x 1..4), upper loft at z=2
    for x in range(10):
        for y in range(10):
            if x == 8 and y == 8:
                tiles.append({"x": x, "y": y, "z": 0, "support_kind": "ground", "walkable": True, "swimmable": True})
            elif x == 9 and y == 8:
                tiles.append({"x": x, "y": y, "z": 0, "support_kind": "ground", "walkable": False, "swimmable": True})
            else:
                tiles.append({"x": x, "y": y, "z": 0, "support_kind": "ground"})
    for x in range(1, 5):
        for y in range(1, 5):
            tiles.append({"x": x, "y": y, "z": -2, "support_kind": "ground"})
    for x in range(1, 7):
        for y in range(1, 5):
            if (x, y) in {(2, 2), (3, 2)}:
                continue
            tiles.append({"x": x, "y": y, "z": 2, "support_kind": "deck", "deck_id": "loft", "terrain_id": "floor.oak"})
    return {
        "meta": {"schema": "nd.map_blueprint.v1", "map_id": "parity_mini", "default_light": "bright", "atmosphere": {"preset": "morning"}},
        "tiles": tiles,
        "edges": [
            {"x": 4, "y": 1, "z": 0, "side": "east", "kind": "wall", "height_steps": 2},
            {"x": 4, "y": 2, "z": 0, "side": "east", "kind": "door", "height_steps": 2, "is_open": False},
            {"x": 4, "y": 3, "z": 0, "side": "east", "kind": "window", "height_steps": 2},
            {"x": 6, "y": 6, "z": 0, "side": "nw", "kind": "wall", "height_steps": 2},
        ],
        "faces": [
            {"x": 1, "y": 4, "z": 0, "base_z": 0, "side": "north", "kind": "retaining", "height_steps": 2, "parapet": True},
        ],
        "decks": [
            {"id": "loft", "z": 2, "railing": "auto", "hole_railing": False},
        ],
        "forms": [],
        "bridges": [],
        "connectors": [
            {"id": "st_loft", "kind": "straight", "start": [2, 2, 0], "dir": "east", "rise": 2, "run": 2, "width": 1, "cost_feet": 10},
            {"id": "rp_drop", "kind": "rope", "endpoints": [[1, 1, 0], [1, 1, -2]], "cost_feet": 20},
        ],
        "attachments": [],
        "objects": [
            {"id": "crate_1", "item_id": "environment.furniture.crate_stack", "x": 7, "y": 7, "z": 0, "rotation_quarter": 0},
            {"id": "cage_1", "item_id": "environment.furniture.iron_cage", "x": 2, "y": 7, "z": 0, "rotation_quarter": 1},
        ],
        "lights": [
            {"id": "lt_cellar", "cell": [2, 2, -2], "bright_feet": 15, "dim_feet": 15, "lit": True},
            {"id": "lt_pos", "pos": [6.0, 0.82, 2.0], "radius": 4.0, "color": "#ffbb66", "intensity": 2.0, "lit": True},
        ],
        "regions": [
            {"id": "galleon_demo", "kind": "building", "environment_kind": "coastal", "is_interior": True, "z": 0, "cells": [[8, 2], [8, 3]], "top_level": 4},
        ],
        "probes": [],
    }


def _populate_legacy_without_bulk(grid: GridMap, bp: dict) -> None:
    """Build a blueprint with bulk_load suppressed so legacy per-write indexing executes."""

    @contextmanager
    def _noop_bulk() -> Iterator[None]:
        grid.disable_events()
        yield

    orig_bulk = grid.bulk_load
    grid.bulk_load = _noop_bulk  # type: ignore[method-assign]
    try:
        build_blueprint(grid, bp, open_doors=True)
    finally:
        grid.bulk_load = orig_bulk  # type: ignore[method-assign]


def test_gridmap_bulk_load_matches_legacy_gridmap(clean_world: GridMap) -> None:
    bp = _mini_multi_floor_blueprint()

    legacy_grid = clean_world
    _populate_legacy_without_bulk(legacy_grid, bp)
    legacy_tiles = {
        pos: (t.walking_cost, t.swimming_cost, t.default_light, t.resolved_light_level, t.blocks_optics, t.blocks_propagation_field)
        for pos, t in legacy_grid.get_all_tiles().items()
    }
    legacy_paths = {
        (x, y, 0): pth
        for x in range(10)
        for y in range(10)
        if (pth := route(legacy_grid.compute_paths((2, 3, 0), max_distance=10), (x, y, 0))) is not None
    }
    legacy_stair_pth = route(legacy_grid.compute_paths((1, 2, 0), max_distance=6), (4, 2, 2))
    legacy_fov = frozenset(map(tuple, legacy_grid.compute_fov_cells([((3, 2, 0), 8)])[0].tolist()))
    legacy_prop = legacy_grid.connected_propagation_positions((3, 2, 0), {(x, y, 0) for x in range(2, 7) for y in range(1, 5)})

    _reset_world()
    bulk_grid = GridMap()
    with GridMap.active_instance(clean_world):
        res = build_blueprint(bulk_grid, bp, open_doors=True)
        # Verify active_instance restores cleanly after build_blueprint exits
        assert get_map() is clean_world
        assert res["regions"][0].environment_kind == "outdoor"
        assert res["regions"][0].top_height_steps == 4

    with GridMap.active_instance(bulk_grid):
        bulk_tiles = {
            pos: (t.walking_cost, t.swimming_cost, t.default_light, t.resolved_light_level, t.blocks_optics, t.blocks_propagation_field)
            for pos, t in bulk_grid.get_all_tiles().items()
        }
        assert bulk_tiles == legacy_tiles

        bulk_paths = {
            (x, y, 0): pth
            for x in range(10)
            for y in range(10)
            if (pth := route(bulk_grid.compute_paths((2, 3, 0), max_distance=10), (x, y, 0))) is not None
        }
        assert bulk_paths == legacy_paths
        assert route(bulk_grid.compute_paths((1, 2, 0), max_distance=6), (4, 2, 2)) == legacy_stair_pth

        bulk_fov = frozenset(map(tuple, bulk_grid.compute_fov_cells([((3, 2, 0), 8)])[0].tolist()))
        assert bulk_fov == legacy_fov

        bulk_prop = bulk_grid.connected_propagation_positions((3, 2, 0), {(x, y, 0) for x in range(2, 7) for y in range(1, 5)})
        assert bulk_prop == legacy_prop

        # Closed window seam (4,3,0)->(5,3,0) must NEVER leak propagation or causal Move
        assert (5, 3, 0) not in bulk_grid.connected_propagation_positions((4, 3, 0), {(4, 3, 0), (5, 3, 0)})
        assert route(bulk_grid.compute_paths((4, 3, 0), max_distance=1), (5, 3, 0)) is None
        # Retaining face parapet (1,4,0) north must block Move to (1,5,0)
        assert route(bulk_grid.compute_paths((1, 4, 0), max_distance=1), (1, 5, 0)) is None
        # Rope same-XY drop (1,1,0)->(1,1,-2) must NOT be traversed by compute_paths
        assert route(bulk_grid.compute_paths((1, 1, 0), max_distance=10), (1, 1, -2)) is None

    # Closed doors stay blocked when open_doors=False
    _reset_world()
    closed_grid = GridMap()
    build_blueprint(closed_grid, bp, open_doors=False)
    assert route(closed_grid.compute_paths((4, 2, 0), max_distance=1), (5, 2, 0)) is None


def test_active_instance_restores_on_exception(clean_world: GridMap) -> None:
    other = GridMap()
    assert get_map() is clean_world
    with pytest.raises(RuntimeError):
        with GridMap.active_instance(other):
            assert get_map() is other
            raise RuntimeError("boom")
    assert get_map() is clean_world


def test_same_xy_connectors_and_ladder_validation() -> None:
    for kind in (TraversalConnectorKind.ROPE, TraversalConnectorKind.LADDER, TraversalConnectorKind.LIFT):
        defn = TraversalConnectorDefinition(
            authored_id=f"connector.test.{kind.value}.vert",
            kind=kind,
            presentation_key=f"test.{kind.value}",
            endpoint_positions=((5, 5, 4), (5, 5, 0)),
            movement_cost_feet=15,
            bidirectional=True,
            enabled=True,
            provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT,
        )
        assert defn.endpoint_positions == ((5, 5, 4), (5, 5, 0))

    with pytest.raises(ValueError):
        TraversalConnectorDefinition(
            authored_id="connector.test.ladder.bad_span",
            kind=TraversalConnectorKind.LADDER,
            presentation_key="test.ladder",
            endpoint_positions=((1, 1, 0), (3, 1, 2)),
            movement_cost_feet=10,
            bidirectional=True,
            enabled=True,
            provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT,
        )


def test_linestore_uint32_empty_air_band_parity() -> None:
    """Rays crossing empty middle bands (zero-slab 0) match populated bands cleanly."""
    store: LineStore = new_line_store(0, 0, 12, 12, bands=12, lowest=0, slab_capacity=4)
    # Write center stop at (5,5) in low band 1 and high band 10, leaving bands 2..9 mapped to zero-slab 0
    stop = np.zeros((12, 12), dtype=bool)
    stop[5, 5] = True
    empty_cross = np.zeros((8, 12, 12), dtype=bool)
    empty_diag = np.zeros((12, 12), dtype=np.uint8)
    write_line_store(store, 1, (0, 0, 11, 11), empty_cross, stop, empty_diag)
    write_line_store(store, 10, (0, 0, 11, 11), empty_cross, stop, empty_diag)
    assert int(store.band_slot[1]) != 0
    assert int(store.band_slot[10]) != 0
    assert all(int(store.band_slot[b]) == 0 for b in range(2, 10))

    ox = np.asarray([2, 2], dtype=np.int64)
    oy = np.asarray([5, 5], dtype=np.int64)
    tx = np.asarray([8, 5], dtype=np.int64)
    ty = np.asarray([5, 5], dtype=np.int64)
    # Ray in empty air band 5 (26 ft) clears (8,5) & (5,5) without hitting low band-1 stop (5,5)
    high_feet = np.asarray([5 * BAND_FEET + 1, 5 * BAND_FEET + 1], dtype=np.int64)
    high_clear = lines_clear(store, ox, oy, high_feet, tx, ty, high_feet, {})
    assert high_clear.tolist() == [True, True]
    # Multi-Z diagonal ray from band 2 (11 ft) up to band 8 (41 ft) crosses empty air bands cleanly
    sloped_src = np.asarray([2 * BAND_FEET + 1, 2 * BAND_FEET + 1], dtype=np.int64)
    sloped_dst = np.asarray([8 * BAND_FEET + 1, 8 * BAND_FEET + 1], dtype=np.int64)
    assert lines_clear(store, ox, oy, sloped_src, tx, ty, sloped_dst, {}).tolist() == [True, True]
    # Ray along band 1 (6 ft) hits center stop at (5,5) -> blocks (8,5) and reaches target center stop behavior
    low_feet = np.asarray([1 * BAND_FEET + 1, 1 * BAND_FEET + 1], dtype=np.int64)
    low_clear = lines_clear(store, ox, oy, low_feet, tx, ty, low_feet, {})
    assert not bool(low_clear[0])
    # Multi-Z ray dipping through low band-1 stop (5,5) at midpoint x=5 hits band-1 center stop
    dip_src = np.asarray([2 * BAND_FEET + 1], dtype=np.int64)
    dip_dst = np.asarray([0 * BAND_FEET + 1], dtype=np.int64)
    assert lines_clear(
        store,
        np.asarray([2], dtype=np.int64),
        np.asarray([5], dtype=np.int64),
        dip_src,
        np.asarray([8], dtype=np.int64),
        np.asarray([5], dtype=np.int64),
        dip_dst,
        {},
    ).tolist() == [False]


@pytest.fixture(scope="module")
def ironcrest_world() -> Iterator[tuple[GridMap, dict, dict, float]]:
    _reset_world()
    bp = ironcrest.blueprint_data()
    grid = GridMap()
    t0 = time.perf_counter()
    res = build_blueprint(grid, bp, open_doors=True)
    elapsed = time.perf_counter() - t0
    yield grid, bp, res, elapsed
    _reset_world()


def test_ironcrest_loads_fast_and_compact_ram(ironcrest_world: tuple[GridMap, dict, dict, float]) -> None:
    grid, bp, res, elapsed = ironcrest_world
    assert elapsed < 10.0, f"Ironcrest load took {elapsed:.3f}s (must be < 10.0s)"
    assert grid.tile_count() > 175_000
    assert len(res["lights"]) == 299

    # Trigger both OPTICAL and PROPAGATION LineStores and assert compact uint32 RAM (< 120 MiB total)
    opt_store = grid._line_store(WorldEdgeChannel.OPTICAL, SAMPLE_FEET, tuple(sorted(grid._cell_exists)))
    prop_store = grid._line_store(WorldEdgeChannel.PROPAGATION, SAMPLE_FEET, tuple(sorted(grid._cell_exists)))
    assert opt_store is not None and prop_store is not None
    opt_mib = (opt_store.words.nbytes + opt_store.band_slot.nbytes) / (1024 * 1024)
    prop_mib = (prop_store.words.nbytes + prop_store.band_slot.nbytes) / (1024 * 1024)
    assert opt_mib + prop_mib < 120.0

    # No unknown item_id or BOUNDARY placement warnings on Wave-5 assets or cages
    assert not any("unknown item_id" in w or "boundary_direction" in w for w in res["warnings"])


def test_ironcrest_lazy_catalog_and_metadata(ironcrest_world: tuple[GridMap, dict, dict, float]) -> None:
    assert len(BATTLEFIELDS) == 24
    assert ironcrest.BATTLEFIELD_ID in BATTLEFIELDS_BY_ID
    defn = BATTLEFIELDS_BY_ID[ironcrest.BATTLEFIELD_ID]
    assert isinstance(defn, BattlefieldDefinition)
    assert defn.width == 384 and defn.height == 384

    grid, bp, res, _ = ironcrest_world
    assert res["atmosphere"] is not None
    assert res["atmosphere"].preset_id == "morning"

    # Coastal ships stay outdoor
    galleon = next(r for r in res["regions"] if r.region_id == "bld_galleon_ironwake")
    assert galleon.environment_kind == "outdoor"

    # Underground z < 0 defaults to DARKNESS cleanly
    dark_ug = grid.get_tile(168, 116, -2)
    assert dark_ug is not None
    assert dark_ug.default_light is LightLevel.DARKNESS

    # Shallow water (walkable=True, swimmable=True) uses difficult terrain walking_cost=2, swimming_cost=1
    shallow_tile = next(
        t for t in bp["tiles"]
        if t.get("swimmable") and t.get("walkable", True) and t.get("support_kind") not in ("roof_shell", "cave_fill")
    )
    t_sh = grid.get_tile(int(shallow_tile["x"]), int(shallow_tile["y"]), int(shallow_tile["z"]))
    assert t_sh is not None
    assert t_sh.walking_cost == 2 and t_sh.swimming_cost == 1

    # Pos-only lights lit & Boundary cages placed cleanly
    assert "lt_ironwake_stern" in res["lights"]
    assert "lt_ug_forge_subvault" in res["lights"]
    cage_placements = [
        p for u in res["objects"].values()
        if (p := grid.get_object_placement(u)) is not None and p.kind is WorldPlacementKind.BOUNDARY
        and "cage" in getattr(BaseBlock.get(u), "item_id", "")
    ]
    assert len(cage_placements) >= 8


def test_ironcrest_pathfinding_connectors_and_blockers(ironcrest_world: tuple[GridMap, dict, dict, float]) -> None:
    grid, bp, res, _ = ironcrest_world
    conns = list(grid.get_all_connectors())
    mover_id = uuid4()

    # 1. Every walkable stair/ramp/spiral/quarter/half/ladder/passage key traverses via GridMap.compute_paths()
    expected_keys = {
        "authored.auction114.flight",
        "authored.blueprint.vertical_stairs",
        "authored.blueprint.ramp",
        "authored.blueprint.spiral",
        "authored.blueprint.quarter",
        "authored.blueprint.half",
        "authored.blueprint.ladder",
        "authored.blueprint.passage",
    }
    seen_keys = set()
    for c in conns:
        if c.presentation_key not in expected_keys:
            continue
        a, b = c.endpoints[0].position, c.endpoints[1].position
        if grid.is_walkable_for(*a, mover_id) and grid.is_walkable_for(*b, mover_id):
            paths = grid.compute_paths(a, max_distance=max(5, c.movement_cost_feet // 5 + 2))
            if route(paths, b) is not None:
                seen_keys.add(c.presentation_key)
    assert seen_keys == expected_keys

    # 2. Non-native straight stair clears under-body walking_cost=0 and traverses landing-to-landing
    assert grid.get_tile(155, 121, 0).walking_cost == 0  # type: ignore[union-attr]
    assert grid.get_tile(155, 120, 0).walking_cost == 0  # type: ignore[union-attr]
    assert route(grid.compute_paths((155, 122, 0), max_distance=5), (155, 119, 2)) == [(155, 122, 0), (155, 119, 2)]

    # 3. Half-turn stair canonical endpoint + underground cavern traversal
    half_c = grid.get_connector(res["connectors"]["climb_ug_sewer_half"])
    assert half_c is not None
    assert {e.position for e in half_c.endpoints} == {(143, 107, -4), (142, 107, -2)}
    assert route(grid.compute_paths((143, 107, -4), max_distance=5), (142, 107, -2)) is not None

    # 4. Rope well (cn_e5b_oracle_well) is NEVER admitted to casual Move, while cellar_grate_shaft above it stays passable
    assert grid.is_walkable_for(344, 336, 6, mover_id)
    assert route(grid.compute_paths((344, 336, 6), max_distance=15), (344, 336, -4)) is None

    # 5. ALL 265 closed windows block direct transition AND have ZERO connected_propagation_positions() AoE leak
    for c in conns:
        if c.aperture is not None:
            a, b = c.endpoints[0].position, c.endpoints[1].position
            assert not grid.can_transition(a, b)
            assert b not in grid.connected_propagation_positions(a, {a, b})

    # 6. Open doors let walkers cross; walls, cliffs, towers, bridge parapets, and deck railings block; open decks & shallow water work
    assert route(grid.compute_paths((98, 72, 8), max_distance=1), (99, 72, 8)) == [(98, 72, 8), (99, 72, 8)]
    assert route(grid.compute_paths((98, 71, 8), max_distance=1), (99, 71, 8)) is None
    assert route(grid.compute_paths((96, 118, 2), max_distance=3), (96, 119, 0)) is None
    assert route(grid.compute_paths((106, 103, 4), max_distance=1), (107, 103, 4)) == [(106, 103, 4), (107, 103, 4)]
    assert route(grid.compute_paths((104, 103, 4), max_distance=4), (104, 107, 4)) is None

    # Bridge canal east walks end-to-end while side parapet blocks MOVEMENT across its boundary
    assert route(grid.compute_paths((162, 130, 0), max_distance=6), (162, 135, 0)) is not None
    parapet_uuid = next(u for k, u in res["objects"].items() if k.startswith("bridge_canal_east_parapet_"))
    assert parapet_uuid in grid.get_boundary_objects_at((163, 130, 0), CardinalDirection.EAST)
    parapet_block = BaseBlock.get(parapet_uuid)
    assert parapet_block is not None and parapet_block.get_boundary_structure().blocked_channels == (WorldEdgeChannel.MOVEMENT,)
    rail_uuid = res["objects"]["deck_acropolis_overlook_rail_111_87_north"]
    assert rail_uuid in grid.get_boundary_objects_at((111, 87, 8), CardinalDirection.NORTH)
    assert BaseBlock.get(rail_uuid).get_boundary_structure().blocked_channels == (WorldEdgeChannel.MOVEMENT,)  # type: ignore[union-attr]
    assert route(grid.compute_paths((111, 87, 8), max_distance=1), (111, 86, 8)) == [(111, 87, 8), (111, 86, 8)]
    # Cave cliff face at (107, 34, 8..10) north must block low-level walkthrough from (107,34,8) -> (107,35,8)
    assert route(grid.compute_paths((107, 34, 8), max_distance=1), (107, 35, 8)) is None

    # Shallow water traverses cleanly via compute_paths
    assert route(grid.compute_paths((96, 131, -2), max_distance=3), (96, 132, -2)) == [(96, 131, -2), (96, 132, -2)]

    # Cross-faction reachability completes fast cleanly on Ironcrest
    assert _has_cross_faction_path(
        {"party": {"p1": (155, 122, 0)}, "foes": {"f1": (155, 119, 2)}},
        {"party": "party", "foes": "foes"},
        grid,
    ) is True

    # 7. Solid Wave-5 props block entity pathfinding + walk_graph; decals remain walkable
    assert grid.is_walkable_for(140, 108, 0, mover_id)
    assert route(grid.compute_paths((139, 108, 0), max_distance=1, requesting_entity_uuid=mover_id), (140, 108, 0)) == [
        (139, 108, 0),
        (140, 108, 0),
    ]

    wg = walk_graph.build_walk_graph(bp, open_doors=True, use_cache=False)
    blocked_wg = {tuple(c) for c in wg["blocked_cells"]}
    assert (344, 336, 6) not in blocked_wg

    checked_categories: set[str] = set()
    for obj in bp["objects"]:
        aid = obj.get("asset_id", "")
        cat = next((k for k in ("stalagmite", "prop.cave.column", "coastal_juniper") if k in aid), None)
        if cat is None or cat in checked_categories:
            continue
        pos = (int(obj["x"]), int(obj["y"]), int(obj["z"]))
        neighbor = next(
            ((pos[0] + dx, pos[1] + dy, pos[2]) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
             if grid.is_walkable_for(pos[0] + dx, pos[1] + dy, pos[2], mover_id)),
            None,
        )
        if neighbor is None:
            continue
        assert not grid.is_walkable_for(*pos, mover_id)
        assert route(grid.compute_paths(neighbor, max_distance=1, requesting_entity_uuid=mover_id), pos) is None
        assert pos in blocked_wg
        checked_categories.add(cat)
        if len(checked_categories) == 3:
            break
    assert checked_categories == {"stalagmite", "prop.cave.column", "coastal_juniper"}
