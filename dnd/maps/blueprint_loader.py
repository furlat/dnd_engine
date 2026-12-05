"""Loader for canonical `nd.map_blueprint.v1` JSON documents into a live `dnd_engine.GridMap`.

Implements the Backend Lowering Matrix (`plan_vertical_support_and_map_editor.md` §3.4)
with ZERO modifications to `GridMap` combat admission:
  - Canonical axes: `+X = east`, `+Y = north` (matches `CARDINAL_DELTAS` directly — no side flip!).
  - Returns `{"objects": dict[str, UUID], "connectors": dict[str, UUID], "probes": dict, "warnings": list[str]}`.
  - Explicitly downgrades/warns on blueprint constructs that exceed fixed `static_architecture.py`
    recipes or `TraversalConnectorDefinition` cardinal constraints (`quarter`/`half`/`1x1 spiral`
    -> `PASSAGE`; 3H `bank` -> `CLIFF`; arbitrary bridge dims -> upper tiles + blocked abutments).
"""
from __future__ import annotations

import math
from typing import Any
from uuid import UUID, uuid4

from dnd.content.items.door_profiles import DOOR_PROFILES
from dnd.content.items.environment_item_builders import (
    DIRECTIONAL_CHANNELS,
    OBJECT_ARMOR_CLASS_BY_MATERIAL,
    build_authored_door,
    build_cliff_face,
    build_directional_door,
    build_directional_wall,
    build_embankment,
    build_wall_torch,
    build_wood_fence,
)
from dnd.content.items.shaped_wall_builders import build_shaped_wall
from dnd.content.items.static_architecture import (
    bridge_deck_surface,
    place_bridge_abutments,
    place_timber_stairs,
)
from dnd.content.items.window_builders import place_window
from dnd.content.items.window_definitions import WINDOW_DEFINITIONS
from dnd.content.items.world_prop_builders import build_world_prop
from dnd.core.gridmap import GridMap
from dnd.core.traversal_connectors import (
    ConnectorProvocationPolicy,
    TraversalConnectorDefinition,
    TraversalConnectorKind,
)
from dnd.items.environment import DirectionalWall
from dnd.items.visual_variants import ItemVisualVariantParameters
from dnd.types.materials import Material, SurfaceAppearance, TileSurface
from dnd.types.position import WorldPosition
from dnd.types.senses import normalize_light_appearance
from dnd.core.world_edges import ElevationSurfaceKind, SlopeAxis
from dnd.types.world import CardinalDirection, LightLevel
from dnd.types.world_placement import BoundaryStructureKind

_CARD_MAP: dict[str, CardinalDirection] = {
    "east": CardinalDirection.EAST,
    "north": CardinalDirection.NORTH,
    "west": CardinalDirection.WEST,
    "south": CardinalDirection.SOUTH,
}
_STEP: dict[str, tuple[int, int]] = {
    "east": (1, 0),
    "north": (0, 1),
    "west": (-1, 0),
    "south": (0, -1),
}
_BACK: dict[str, str] = {"east": "west", "west": "east", "north": "south", "south": "north"}
_TURN_LEFT: dict[str, str] = {"east": "north", "north": "west", "west": "south", "south": "east"}
_QUARTER: dict[str, int] = {"east": 0, "north": 1, "west": 2, "south": 3}
_WOOD_SETS: frozenset[str] = frozenset({"plank_weathered", "timber_limewash", "log_hewn"})


def _rot_ccw(dx: int, dy: int, q: int) -> tuple[int, int]:
    x, y = dx, dy
    for _ in range(q % 4):
        x, y = -y, x
    return (x, y)


def _canon_seam(x: int, y: int, side: str) -> tuple[int, int, str]:
    if side == "west":
        return (x - 1, y, "east")
    if side == "south":
        return (x, y - 1, "north")
    return (x, y, side)


def build_retaining_wall(*, height_steps: int = 2, display_name: str = "Retaining Wall") -> DirectionalWall:
    """Construct a directional masonry retaining wall using `BoundaryStructureKind.RETAINING_WALL`."""
    if height_steps < 1 or int(height_steps) != height_steps:
        raise ValueError("A retaining wall requires a positive integral height in steps")
    return DirectionalWall(
        source_entity_uuid=uuid4(),
        item_id="environment.retaining_wall",
        name=display_name,
        structure_kind=BoundaryStructureKind.RETAINING_WALL,
        material=Material.STONE,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.STONE],
        vertical_extent_steps=height_steps,
        blocked_channels=DIRECTIONAL_CHANNELS,
        is_targetable=False,
        include_in_senses_objects=False,
        include_in_adjacent_senses_objects=False,
        include_in_available_object_actions=False,
        architecture=True,
    )


def _build_parapet(*, display_name: str = "Parapet") -> DirectionalWall:
    """Low 1-step stone parapet standing on top of a retaining/cliff lip (blocks movement only)."""
    return DirectionalWall(
        source_entity_uuid=uuid4(),
        item_id="environment.directional_wall",
        name=display_name,
        structure_kind=BoundaryStructureKind.WALL,
        material=Material.STONE,
        armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[Material.STONE],
        vertical_extent_steps=1,
        blocked_channels=DIRECTIONAL_CHANNELS[:1],
        architecture=True,
    )


def _round_facts(centre: tuple[int, int], radius: float, half: float = 0.09375) -> tuple[set[tuple[int, int]], list[tuple[int, int, str]]]:
    x0, y0 = centre
    m = int(math.floor(radius + half + 0.5))
    inside: set[tuple[int, int]] = set()
    for dx in range(-m, m + 1):
        for dy in range(-m, m + 1):
            if (radius - half) - math.hypot(dx, dy) >= 0.10:
                inside.add((x0 + dx, y0 + dy))
    edges: list[tuple[int, int, str]] = []
    for (x, y) in sorted(inside):
        for side, (sx, sy) in _STEP.items():
            if (x + sx, y + sy) not in inside:
                edges.append((x, y, side))
    return (inside, edges)


def _pick_host_cell(grid: GridMap, cx: int, cy: int, z: int, cside: str) -> tuple[WorldPosition, CardinalDirection] | None:
    dx, dy = _STEP[cside]
    if grid.has_tile(cx, cy, z):
        return ((cx, cy, z), _CARD_MAP[cside])
    if grid.has_tile(cx + dx, cy + dy, z):
        return ((cx + dx, cy + dy, z), _CARD_MAP[_BACK[cside]])
    return None


def _default_light_from_meta(meta: dict[str, Any], override: LightLevel | None) -> LightLevel:
    if override is not None:
        return override
    name = str(meta.get("default_light", "bright")).lower()
    if name == "darkness":
        return LightLevel.DARKNESS
    if name == "dim":
        return LightLevel.DIM_LIGHT
    return LightLevel.BRIGHT_LIGHT


def _norm_connector_id(raw: str) -> str:
    clean = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in raw.lower()).strip("._-")
    if not clean:
        clean = "link"
    return clean if clean.startswith("connector.") else f"connector.bp.{clean}"


def _register_passage(
    grid: GridMap,
    authored_id: str,
    a: WorldPosition,
    b: WorldPosition,
    cost_feet: int,
    kind: TraversalConnectorKind = TraversalConnectorKind.PASSAGE,
    bidirectional: bool = True,
    flight_run_cells: int | None = None,
) -> UUID | None:
    defn = TraversalConnectorDefinition(
        authored_id=_norm_connector_id(authored_id),
        kind=kind,
        presentation_key=f"authored.blueprint.{kind.value}",
        endpoint_positions=(a, b),
        flight_run_cells=flight_run_cells,
        movement_cost_feet=int(cost_feet),
        bidirectional=bidirectional,
        enabled=True,
        provocation_policy=ConnectorProvocationPolicy.PROVOKES_SOURCE_EXIT,
    )
    conn = grid.register_connector(defn)
    return conn.uuid if conn is not None else None


def build_blueprint(
    grid: GridMap,
    blueprint: dict[str, Any],
    *,
    default_light: LightLevel | None = None,
) -> dict[str, Any]:
    """Populate `grid` from a canonical `nd.map_blueprint.v1` dictionary.

    Pass the active map (`get_map()`) when blueprints contain native bridges/stairs/windows.
    """
    meta = blueprint.get("meta") or {}
    light = _default_light_from_meta(meta, default_light)
    default_art = str(meta.get("default_art_set", "ashlar_dressed"))

    objects: dict[str, UUID] = {}
    connectors: dict[str, UUID] = {}
    warnings: list[str] = []

    # Pre-index 4x2 native bridge surfaces
    native_bridge_surfaces: dict[tuple[int, int, int], TileSurface] = {}
    for br in blueprint.get("bridges") or ():
        if int(br.get("length", 4)) == 4 and int(br.get("width", 2)) == 2 and int(br.get("rise", 2)) == 2:
            ox, oy, oz = (int(v) for v in br["origin"])
            q = _QUARTER[str(br.get("dir", "east"))]
            bmat = "stone" if str(br.get("material", "timber")) == "stone" else "timber"
            for lx in range(4):
                for ly in range(2):
                    rx, ry = _rot_ccw(lx, ly, q)
                    native_bridge_surfaces[(ox + rx, oy + ry, oz + 2)] = bridge_deck_surface(
                        bmat, lx * 2 + ly, q  # type: ignore[arg-type]
                    )

    # 1. Tiles
    for t in blueprint.get("tiles") or ():
        sk = str(t.get("support_kind", "ground"))
        if sk in ("roof_shell", "cave_fill"):
            continue
        x, y, z = int(t["x"]), int(t["y"]), int(t["z"])
        walkable = bool(t.get("walkable", True))
        swimmable = bool(t.get("swimmable", False))
        ter = str(t.get("terrain_id", "flagstone_3d")).lower()
        is_wood = "oak" in ter or "wood" in ter or "plank" in ter or "deck" in ter
        surf = native_bridge_surfaces.get((x, y, z)) or TileSurface(
            base_material=Material.WOOD if is_wood else Material.STONE,
            appearance=SurfaceAppearance(
                appearance_key="authored.floor.red-wood-panelling-0" if is_wood else "fantasy.ground.a1"
            ),
        )
        grid.set_tile(
            x, y, z,
            fire_event=False,
            default_light=light,
            walking_cost=1 if walkable else 0,
            swimming_cost=1 if swimmable else 0,
            surface=surf,
        )

    # 2. Edges (cardinal walls/doors/windows/fences/railings + diagonal center walls)
    occupied_edge_bands: set[tuple[int, int, str, int]] = set()
    for ei, e in enumerate(blueprint.get("edges") or ()):
        side = str(e["side"])
        ex, ey, ez = int(e["x"]), int(e["y"]), int(e["z"])
        eh = int(e.get("height_steps", 2))
        ekind = str(e.get("kind", "wall"))
        art = str(e.get("art_set") or default_art)
        label = str(e.get("label") or f"edge_{ei}")
        if str(e.get("integrity", "intact")) == "destroyed" or ekind == "arch":
            continue

        if side in ("ne", "nw", "se", "sw"):
            if not grid.has_tile(ex, ey, ez):
                warnings.append(f"Skipped diagonal '{label}' at ({ex},{ey},{ez}): no host tile.")
                continue
            # Canonical +Y=north: 'nw' & 'se' cut corners along SW-NE (rising=1); 'ne' & 'sw' along NW-SE (falling=2)
            rising = side in ("nw", "se")
            fam = "redwood" if art in _WOOD_SETS else "dressed_stone"
            if art not in ("ashlar_dressed", "ashlar_gray", "plank_weathered"):
                warnings.append(f"Diagonal '{label}' art '{art}' lowered to shaped wall family '{fam}'.")
            item_id = f"environment.wall.{fam}_diagonal_{'rising' if rising else 'falling'}"
            item = build_shaped_wall(item_id, uuid4())
            item.place_on_grid((ex, ey, ez), orientation=CardinalDirection.EAST, base_height_steps=ez)
            objects[label] = item.uuid
            continue

        for b in range(ez, ez + eh):
            occupied_edge_bands.add((ex, ey, side, b))
        host = _pick_host_cell(grid, ex, ey, ez, side)
        if host is None:
            warnings.append(f"Skipped cardinal edge '{label}' at ({ex},{ey},{ez}) {side}: no adjacent tile.")
            continue
        hpos, hdir = host
        mat = Material.WOOD if art in _WOOD_SETS else Material.STONE

        if ekind == "window":
            wid = str(e.get("item_id") or "environment.window.decorative_97")
            if wid not in WINDOW_DEFINITIONS:
                wid = "environment.window.decorative_97"
            asm = place_window(wid, hpos, hdir)
            objects[label] = asm.wall.uuid
            if asm.insert is not None:
                objects[f"{label}_insert"] = asm.insert.uuid
        elif ekind == "door":
            did = str(e.get("item_id") or "")
            is_open = bool(e.get("is_open", False))
            if did and did in DOOR_PROFILES:
                provider = build_authored_door(did, is_open=is_open)
            else:
                provider = build_directional_door(is_open=is_open)
            provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez)
            objects[label] = provider.uuid
        elif ekind in ("fence", "railing"):
            look = "picket" if "picket" in str(e.get("item_id", "")).lower() else "rail"
            provider = build_wood_fence(variant=ItemVisualVariantParameters(visual_variant_id=look))
            provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez)
            objects[label] = provider.uuid
        else:
            if eh != 2:
                provider = DirectionalWall(
                    source_entity_uuid=uuid4(),
                    item_id="environment.directional_wall",
                    name="Directional Wall",
                    material=mat,
                    armor_class=OBJECT_ARMOR_CLASS_BY_MATERIAL[mat],
                    vertical_extent_steps=eh,
                    architecture=True,
                )
            else:
                provider = build_directional_wall(material=mat)
            provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=ez)
            objects[label] = provider.uuid

    # 3. Directional height faces (`cliff`, `retaining`, `bank`) + optional `parapet`
    for fi, f in enumerate(blueprint.get("faces") or ()):
        fx, fy, fz = int(f["x"]), int(f["y"]), int(f["base_z"])
        fh = int(f.get("height_steps", 2))
        fside = str(f["side"])
        fkind = str(f["kind"])
        high_z = fz + fh
        label = str(f.get("label") or f"face_{fi}")
        if grid.has_tile(fx, fy, high_z):
            hpos = (fx, fy, high_z)
            hdir = _CARD_MAP[fside]
        else:
            sdx, sdy = _STEP[fside]
            if grid.has_tile(fx + sdx, fy + sdy, fz):
                hpos = (fx + sdx, fy + sdy, fz)
                hdir = _CARD_MAP[_BACK[fside]]
            else:
                warnings.append(f"Skipped face '{label}' at ({fx},{fy},{fz}) {fside}: no high/low tile.")
                continue

        if fkind == "retaining":
            provider = build_retaining_wall(height_steps=fh)
        elif fkind == "bank":
            if fh in (1, 2):
                provider = build_embankment(height_steps=fh)
            else:
                warnings.append(f"Bank face '{label}' height={fh} exceeds embankment max 2; lowered to cliff.")
                provider = build_cliff_face(height_steps=fh)
        else:
            provider = build_cliff_face(height_steps=fh)
        provider.place_on_grid(hpos, boundary_direction=hdir, base_height_steps=fz)
        objects[label] = provider.uuid

        if f.get("parapet") and grid.has_tile(fx, fy, high_z):
            cs = _canon_seam(fx, fy, fside)
            if (cs[0], cs[1], cs[2], high_z) not in occupied_edge_bands:
                pp = _build_parapet()
                pp.place_on_grid((fx, fy, high_z), boundary_direction=_CARD_MAP[fside], base_height_steps=high_z)
                objects[f"{label}_parapet"] = pp.uuid
                occupied_edge_bands.add((cs[0], cs[1], cs[2], high_z))

    # 4. Round tower forms -> staircase cardinal walls (`facts_round`)
    for fm in blueprint.get("forms") or ():
        fid = str(fm["id"])
        cx, cy = int(fm["centre"][0]), int(fm["centre"][1])
        rad = float(fm["radius"])
        inside, ring_edges = _round_facts((cx, cy), rad)
        m_card = int(rad - 0.5)
        opening_slots: dict[tuple[int, int, str, int], str] = {}
        card_slot = {
            "e": (cx + m_card, cy, "east"),
            "n": (cx, cy + m_card, "north"),
            "w": (cx - m_card, cy, "west"),
            "s": (cx, cy - m_card, "south"),
        }
        for op in fm.get("openings") or ():
            if op.get("at") in card_slot:
                ox, oy, os = card_slot[str(op["at"])]
                opening_slots[(ox, oy, os, int(op.get("base", 0)))] = str(op["kind"])
        for sb, st in fm.get("storeys") or ((0, 2),):
            sb, st = int(sb), int(st)
            eh = max(1, st - sb)
            for (ix, iy) in inside:
                if not grid.has_tile(ix, iy, sb):
                    grid.set_tile(ix, iy, sb, fire_event=False, default_light=light)
            for ri, (rx, ry, rside) in enumerate(ring_edges):
                cs = _canon_seam(rx, ry, rside)
                if any((cs[0], cs[1], cs[2], b) in occupied_edge_bands for b in range(sb, st)):
                    continue
                op_kind = opening_slots.get((rx, ry, rside, sb))
                hdir = _CARD_MAP[rside]
                if op_kind == "door":
                    pv = build_directional_door(is_open=False)
                    pv.place_on_grid((rx, ry, sb), boundary_direction=hdir, base_height_steps=sb)
                    objects[f"{fid}_s{sb}_{ri}"] = pv.uuid
                elif op_kind in ("window", "loop"):
                    asm = place_window("environment.window.decorative_97", (rx, ry, sb), hdir)
                    objects[f"{fid}_s{sb}_{ri}"] = asm.wall.uuid
                else:
                    pv = build_directional_wall() if eh == 2 else DirectionalWall(
                        source_entity_uuid=uuid4(), item_id="environment.directional_wall",
                        vertical_extent_steps=eh, architecture=True,
                    )
                    pv.place_on_grid((rx, ry, sb), boundary_direction=hdir, base_height_steps=sb)
                    objects[f"{fid}_s{sb}_{ri}"] = pv.uuid
                for b in range(sb, st):
                    occupied_edge_bands.add((cs[0], cs[1], cs[2], b))

    # 5. Bridges
    for br in blueprint.get("bridges") or ():
        bid = str(br["id"])
        ox, oy, oz = (int(v) for v in br["origin"])
        bdir = str(br.get("dir", "east"))
        blen = int(br.get("length", 4))
        bwid = int(br.get("width", 2))
        brise = int(br.get("rise", 2))
        bmat = "stone" if str(br.get("material", "timber")) == "stone" else "timber"
        if blen == 4 and bwid == 2 and brise == 2:
            bodies = place_bridge_abutments((ox, oy, oz), material=bmat, orientation=_CARD_MAP[bdir])  # type: ignore[arg-type]
            for bi, body in enumerate(bodies):
                objects[f"{bid}_bank_{bi}"] = body.uuid
        else:
            warnings.append(
                f"Bridge '{bid}' ({blen}x{bwid}, rise={brise}) differs from native 4x2 rise=2 recipe; "
                "lowered to upper deck tiles + non-walkable abutment cells."
            )
            q = _QUARTER[bdir]
            for lx in (0, blen - 1):
                for ly in range(bwid):
                    rx, ry = _rot_ccw(lx, ly, q)
                    if grid.has_tile(ox + rx, oy + ry, oz):
                        grid.set_tile(ox + rx, oy + ry, oz, fire_event=False, default_light=light, walking_cost=0)

    # 6. Connectors (stairs, ramps, ladders, rope, lift, passage)
    for conn in blueprint.get("connectors") or ():
        cid = str(conn["id"])
        ckind = str(conn["kind"])
        cost = int(conn.get("cost_feet", 10))
        bidir = bool(conn.get("bidirectional", True))

        if ckind in ("rope", "lift", "passage"):
            ep = conn["endpoints"]
            a = (int(ep[0][0]), int(ep[0][1]), int(ep[0][2]))
            b = (int(ep[1][0]), int(ep[1][1]), int(ep[1][2]))
            tk = {
                "rope": TraversalConnectorKind.ROPE,
                "lift": TraversalConnectorKind.LIFT,
                "passage": TraversalConnectorKind.PASSAGE,
            }[ckind]
            uid = _register_passage(grid, cid, a, b, cost, kind=tk, bidirectional=bidir)
            if uid:
                connectors[cid] = uid
            continue

        sx, sy, base = (int(v) for v in conn["start"])
        cdir = str(conn["dir"])
        rise = int(conn["rise"])
        dx, dy = _STEP[cdir]
        if ckind == "straight":
            run = int(conn.get("run") or 3)
            width = max(1, int(conn.get("width", 1)))
            art = str(conn.get("art", "timber"))
            lo = min(base, base + rise)
            hi = max(base, base + rise)
            travel = cdir if rise > 0 else _BACK[cdir]
            tdx, tdy = _STEP[travel]
            ldx, ldy = _STEP[_TURN_LEFT[travel]]
            foot_x = sx if rise > 0 else sx + dx * (run - 1)
            foot_y = sy if rise > 0 else sy + dy * (run - 1)
            # Check native 2x3 rise=+2 timber flight recipe
            if width == 2 and run == 3 and rise == 2 and art == "timber" and cost == 10:
                rot_map = {"south": 0, "east": 1, "north": 2, "west": 3}
                rq = rot_map[cdir]
                off_x, off_y = _rot_ccw(0, 2, rq)
                origin = (sx - off_x, sy - off_y, base)
                orient = (CardinalDirection.EAST, CardinalDirection.NORTH, CardinalDirection.WEST, CardinalDirection.SOUTH)[rq]
                try:
                    body = place_timber_stairs(origin, authored_id=_norm_connector_id(cid), orientation=orient)
                    objects[cid] = body.uuid
                    continue
                except ValueError as exc:
                    warnings.append(f"Stair '{cid}' fell back from native place_timber_stairs ({exc}).")
            for lane in range(width):
                fx = foot_x + ldx * lane
                fy = foot_y + ldy * lane
                a_pt: WorldPosition = (fx - tdx, fy - tdy, lo)
                b_pt: WorldPosition = (fx + tdx * run, fy + tdy * run, hi)
                if 1 <= run <= 3:
                    uid = _register_passage(
                        grid, f"{cid}.lane{lane}", a_pt, b_pt, cost,
                        kind=TraversalConnectorKind.VERTICAL_STAIRS, flight_run_cells=run,
                    )
                else:
                    warnings.append(f"Stair '{cid}' run={run} > 3 lowered to PASSAGE connector.")
                    uid = _register_passage(grid, f"{cid}.lane{lane}", a_pt, b_pt, cost)
                if uid:
                    connectors[f"{cid}.lane{lane}"] = uid
        elif ckind == "ramp":
            run = int(conn.get("run") or 2 * rise)
            width = max(1, int(conn.get("width", 1)))
            ldx, ldy = _STEP[_TURN_LEFT[cdir]]
            axis = SlopeAxis.EAST_WEST if cdir in ("east", "west") else SlopeAxis.NORTH_SOUTH
            warnings.append(f"Ramp '{cid}' (0.5H/cell visual slope) approximated with integer tile RAMP flags + PASSAGE link.")
            for k in range(run):
                for lane in range(width):
                    rx, ry = sx + dx * k + ldx * lane, sy + dy * k + ldy * lane
                    if grid.has_tile(rx, ry, base):
                        grid.set_tile_elevation((rx, ry, base), height=base, surface_kind=ElevationSurfaceKind.RAMP, slope_axis=axis)
            for lane in range(width):
                a_pt = (sx - dx + ldx * lane, sy - dy + ldy * lane, base)
                b_pt = (sx + dx * run + ldx * lane, sy + dy * run + ldy * lane, base + rise)
                uid = _register_passage(grid, f"{cid}.lane{lane}", a_pt, b_pt, cost)
                if uid:
                    connectors[f"{cid}.lane{lane}"] = uid
        elif ckind in ("quarter", "half"):
            turn = str(conn.get("turn", "left"))
            d2 = _TURN_LEFT[cdir] if turn == "left" else _BACK[_TURN_LEFT[cdir]]
            d2x, d2y = _STEP[d2]
            a_pt = (sx - dx, sy - dy, base)
            if ckind == "quarter":
                b_pt = (sx + dx + 2 * d2x, sy + dy + 2 * d2y, base + rise)
            else:
                b_pt = (sx - dx + 2 * d2x, sy - dy + 2 * d2y, base + rise)
            warnings.append(f"Turning stair '{cid}' ({ckind}) lowered to PASSAGE connector (non-cardinal endpoints).")
            uid = _register_passage(grid, cid, a_pt, b_pt, cost)
            if uid:
                connectors[cid] = uid
        elif ckind == "spiral":
            well = int(conn.get("well", 1))
            a_pt = (sx - dx, sy - dy, base)
            b_pt = (sx - dx, sy - dy, base + rise)
            if well == 2:
                # 4th quadrant landing sits adjacent to entry cell along turn direction
                turn = str(conn.get("turn", "left"))
                td = _TURN_LEFT[cdir] if turn == "left" else _BACK[_TURN_LEFT[cdir]]
                tdx, tdy = _STEP[td]
                b_pt = (sx + tdx, sy + tdy, base + rise)
            warnings.append(f"Spiral stair '{cid}' (well={well}) lowered to PASSAGE connector.")
            uid = _register_passage(grid, cid, a_pt, b_pt, cost)
            if uid:
                connectors[cid] = uid
        elif ckind == "ladder":
            a_pt = (sx - dx, sy - dy, base)
            b_pt = (sx + dx, sy + dy, base + rise)
            warnings.append(f"Ladder '{cid}' lowered to PASSAGE connector (start cell separates approach & arrival by 2).")
            uid = _register_passage(grid, cid, a_pt, b_pt, cost)
            if uid:
                connectors[cid] = uid

    # 7. Attachments (mechanical lights only; cosmetic skipped)
    for att in blueprint.get("attachments") or ():
        aid = str(att["id"])
        akind = str(att["kind"])
        ax, ay, az = int(att["x"]), int(att["y"]), int(att["z"])
        if akind == "torch":
            aside = str(att["side"])
            dx, dy = _STEP[aside]
            target = (ax, ay, az) if grid.has_tile(ax, ay, az) else ((ax + dx, ay + dy, az) if grid.has_tile(ax + dx, ay + dy, az) else None)
            if target is not None:
                torch = build_wall_torch()
                torch.place_on_grid(target, orientation=_CARD_MAP[aside], base_height_steps=az)
                objects[aid] = torch.uuid
                warnings.append(f"Wall torch '{aid}' mounted tile-centered at {target} (face specificity omitted in GridMap).")
        elif akind == "beam":
            warnings.append(f"Beam attachment '{aid}' skipped (native place_overhead_beam requires exact 5-cell fantasy_f8 span).")

    # 8. Center props
    for obj in blueprint.get("objects") or ():
        oid = str(obj["id"])
        iid = str(obj.get("item_id") or "")
        ox, oy, oz = int(obj["x"]), int(obj["y"]), int(obj["z"])
        if not iid or not grid.has_tile(ox, oy, oz):
            continue
        rq = int(obj.get("rotation_quarter", 0)) % 4
        orient = (CardinalDirection.EAST, CardinalDirection.NORTH, CardinalDirection.WEST, CardinalDirection.SOUTH)[rq]
        try:
            prop = build_world_prop(iid, defer_behaviors=True)
            prop.place_on_grid((ox, oy, oz), orientation=orient)
            objects[oid] = prop.uuid
        except Exception as exc:
            warnings.append(f"Prop '{oid}' ({iid}) skipped during GridMap lowering: {exc}")

    # 9. Point / typed city lights (optional presentation color_hex & intensity; mechanical LightLevel uses radii)
    lights_out: dict[str, UUID] = {}
    for li, lt in enumerate(blueprint.get("lights") or ()):
        if not bool(lt.get("lit", True)):
            continue
        lid = str(lt.get("id") or f"light_{li}")
        cell_v = lt.get("cell")
        if isinstance(cell_v, (list, tuple)) and len(cell_v) >= 3:
            lx, ly, lz = int(cell_v[0]), int(cell_v[1]), int(cell_v[2])
        else:
            lx = int(lt.get("x", 0))
            ly = int(lt.get("y", 0))
            lz = int(lt.get("z", 0))
        if not grid.has_tile(lx, ly, lz):
            continue
        bright_ft = max(0, int(round(float(lt.get("bright_feet", 20.0)))))
        dim_ft = max(0, int(round(float(lt.get("dim_feet", 20.0)))))
        very_bright_ft = max(0, int(round(float(lt.get("very_bright_feet", 0.0)))))
        if bright_ft == 0 and dim_ft == 0 and very_bright_ft == 0:
            continue
        app = normalize_light_appearance(lt.get("appearance"), default="torch")
        chex = lt.get("color_hex")
        if not isinstance(chex, str) or len(chex) != 7 or not chex.startswith("#"):
            col_v = lt.get("color")
            if isinstance(col_v, (list, tuple)) and len(col_v) >= 3:
                cr = max(0, min(255, int(round(float(col_v[0]) * 255.0))))
                cg = max(0, min(255, int(round(float(col_v[1]) * 255.0))))
                cb = max(0, min(255, int(round(float(col_v[2]) * 255.0))))
                chex = f"#{cr:02x}{cg:02x}{cb:02x}"
            else:
                chex = None
        energy_raw = lt.get("energy")
        intensity_v = float(energy_raw) if (energy_raw is not None and float(energy_raw) > 0.0) else None
        anchor_id = str(lt.get("anchor_object_id") or "")
        anchor_uuid = objects.get(anchor_id) if anchor_id else None
        luuid = grid.add_light_source(
            position=(lx, ly, lz),
            very_bright_radius_feet=very_bright_ft,
            bright_radius_feet=bright_ft,
            dim_radius_feet=dim_ft,
            anchor_uuid=anchor_uuid,
            publish_event=False,
            appearance=app,
            color_hex=chex,
            intensity=intensity_v,
        )
        lights_out[lid] = luuid

    probes = {str(pr["name"]): tuple(int(v) for v in pr["point"]) for pr in (blueprint.get("probes") or ())}
    return {"objects": objects, "connectors": connectors, "lights": lights_out, "probes": probes, "warnings": warnings}
