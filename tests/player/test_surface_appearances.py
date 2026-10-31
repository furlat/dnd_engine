"""Authored static finishes and finite patches survive native facts and seat replay."""

from dataclasses import replace
from uuid import uuid4

import pytest

from dnd.content.items.environment_item_builders import build_directional_wall
from dnd.content.surfaces import (FLOOR_COVERINGS, FLOOR_DRESSINGS, FLOOR_FINISHES, build_floor_surface,
    floor_dressing_surfaces, with_floor_layer)
from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.events import WorldInitializedEvent
from dnd.core.gridmap import get_map
from dnd.player.capture import WorldInterval
from dnd.player.projection import SessionProjection, begin_projection
from dnd.player.recorded import RecordedSequence, project_sequence
from dnd.player.reduction import decode_player_sequence, encode_player_sequence, reduce_initialization
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.materials import Material
from dnd.types.world import CardinalDirection
from dnd.world_authoring import project_world_object, project_world_tile, set_world_tile
from tests.player.test_projection_local_world import initial


@pytest.fixture
def floors():
    reset_engine_runtime(grid_size=(5, 5))
    yield get_map()
    reset_engine_runtime()


def write_surface(grid, position, surface):
    tile = project_world_tile(grid.get_tile(*position))
    return set_world_tile(position, author_uuid=uuid4(), surface=surface, name=tile.name,
        blocks_optics=tile.blocks_optics, blocks_propagation=tile.blocks_propagation,
        walking_cost=tile.walking_cost, flying_cost=tile.flying_cost,
        swimming_cost=tile.swimming_cost, burrowing_cost=tile.burrowing_cost,
        default_light=tile.default_light,
        elevation_surface_kind=tile.surface_kind, slope_axis=tile.slope_axis)


def native_initial(grid, visible):
    start = initial((), visible, {})
    world, sense = (event for _, event in start.admitted)
    assert isinstance(world, WorldInitializedEvent)
    world = world.model_copy(update={"tiles": tuple(project_world_tile(tile)
        for tile in grid.get_all_tiles().values()), "bounds": grid.bounds,
        "width": grid.width, "height": grid.height})
    events = ((0, world), (1, sense))
    return replace(start, admitted=events, world_interval=WorldInterval(events=events))


def test_finishes_and_coverings_change_looks_without_changing_physics(floors):
    first, second = (1, 1, 0), (2, 1, 0)
    original = project_world_tile(floors.get_tile(*first))
    marble = build_floor_surface("authored.floor.gray-marble-0")
    ceramic = build_floor_surface("authored.newfloor.clean-white-tile-0", covering="authored.covering.blue")
    changed = write_surface(floors, first, marble)
    write_surface(floors, second, ceramic)
    assert changed.after.tile_uuid != original.tile_uuid
    assert changed.after.model_dump(exclude={"tile_uuid", "surface"}) == original.model_dump(exclude={"tile_uuid", "surface"})
    assert marble.base_material is ceramic.base_material is Material.STONE
    assert ceramic.layers[0].material is Material.FABRIC
    start = native_initial(floors, (first, second))
    recorded = RecordedSequence(initialization=start, lineages=())
    restored = RecordedSequence.model_validate_json(recorded.model_dump_json(), context=PASSIVE_EVENT_REPLAY)
    sequence = project_sequence(restored)
    state, lineages = decode_player_sequence(encode_player_sequence(sequence))
    assert not lineages
    assert state.tiles[first].surface == marble
    assert state.tiles[second].surface == ceramic
    assert sum(len(update.tile_looks) for update in sequence.initialization.world_updates) == 2


def test_all_selected_floor_designs_and_covering_palettes_are_constructible():
    assert len(FLOOR_FINISHES) == 29
    assert len(FLOOR_COVERINGS) == 5
    for key, material in FLOOR_FINISHES.items():
        surface = build_floor_surface(key)
        assert surface.base_material is material
        assert surface.appearance.appearance_key == key
        for covering in FLOOR_COVERINGS:
            covered = with_floor_layer(surface, covering)
            assert covered.base_material is material
            assert covered.layers[-1].material is Material.FABRIC
            assert covered.layers[-1].appearance.appearance_key == covering


def test_loose_floor_dressing_is_passive_and_survives_seat_replay(floors):
    keys = ("authored.floor_dressing.metal_tableware", "authored.floor_dressing.coins_and_tokens",
        "authored.floor_dressing.droppings", "authored.floor_dressing.slime_trail")
    positions = ((1, 1, 0), (1, 2, 0), (2, 1, 0), (2, 2, 0))
    receivers = {p: project_world_tile(floors.get_tile(*p)) for p in positions}
    for position, key in zip(positions, keys, strict=True):
        surface, = floor_dressing_surfaces(receivers, key, position).values()
        changed = write_surface(floors, position, surface)
        assert changed.after.walking_cost == changed.before.walking_cost
        assert not changed.after.condition_names and not changed.after.residues
    replay, _ = decode_player_sequence(encode_player_sequence(project_sequence(
        RecordedSequence(initialization=native_initial(floors, positions), lineages=()))))
    assert tuple(replay.tiles[p].surface.appearance.decorations[0].appearance_key for p in positions) == keys


def test_wide_patch_publishes_only_visible_receiver_fragment_and_does_not_repeat(floors):
    for position in tuple(floors.get_all_tiles()):
        write_surface(floors, position, build_floor_surface("authored.floor.damp-dressed-stone-0",
            covering="authored.covering.blue"))
    receivers = {position: project_world_tile(tile) for position, tile in floors.get_all_tiles().items()}
    key = "authored.floor_dressing.damp_mould"
    surfaces = floor_dressing_surfaces(receivers, key, (2.0, 2.0, 0), quarter_turns=1)
    for position, surface in surfaces.items():
        event = write_surface(floors, position, surface)
        assert not event.after.condition_names and not event.after.residues
        assert event.after.walking_cost == event.before.walking_cost
        assert event.after.elevation_steps == event.before.elevation_steps
    visible = (1, 2, 0)
    start = native_initial(floors, (visible,))
    _projection, public = begin_projection(SessionProjection(), start)
    state = reduce_initialization(public)
    assert set(state.tiles) == {visible}
    fragment, = state.tiles[visible].surface.appearance.decorations
    assert fragment.appearance_key == key and fragment.anchor_offset == (1.0, 0.0)
    assert fragment.quarter_turns == 1
    assert (2, 2, 0) not in state.tiles
    replay, _ = decode_player_sequence(encode_player_sequence(project_sequence(
        RecordedSequence(initialization=start, lineages=()))))
    assert replay == state
    current = {position: project_world_tile(tile) for position, tile in floors.get_all_tiles().items()}
    again = floor_dressing_surfaces(current, key, (2.0, 2.0, 0), quarter_turns=1)
    assert all(len(surface.appearance.decorations) == 1 for surface in again.values())


def test_patch_rejects_missing_or_uneven_receivers_without_mutation(floors):
    receivers = {position: project_world_tile(tile) for position, tile in floors.get_all_tiles().items()}
    original = dict(receivers)
    key = "authored.stencil.mud_tracked"
    with pytest.raises(ValueError, match="every receiving"):
        floor_dressing_surfaces(receivers, key, (0.0, 0.0, 0))
    uneven = {**receivers, (2, 2, 0): receivers[2, 2, 0].model_copy(update={"elevation_steps": 1})}
    with pytest.raises(ValueError, match="coplanar"):
        floor_dressing_surfaces(uneven, key, (2.0, 2.0, 0))
    assert receivers == original


def test_fungal_joints_require_matching_ceramic_and_do_not_survive_replacement(floors):
    position = (2, 2, 0)
    finish = "authored.newfloor.clean-white-tile-1"
    key = "authored.fungal_joints.ceramic_bound.purple-fungus-joints-1"
    write_surface(floors, position, build_floor_surface(finish, quarter_turns=1))
    receivers = {position: project_world_tile(floors.get_tile(*position))}
    with pytest.raises(ValueError, match="matching ceramic"):
        floor_dressing_surfaces(receivers, key, position, quarter_turns=0)
    surface = floor_dressing_surfaces(receivers, key, position, quarter_turns=1)[position]
    write_surface(floors, position, surface)
    replaced = write_surface(floors, position, build_floor_surface("authored.floor.gray-marble-0"))
    assert replaced.after.surface.appearance.decorations == ()
    with pytest.raises(ValueError, match="matching ceramic"):
        floor_dressing_surfaces({position: replaced.after}, key, position, quarter_turns=1)


def test_narrow_covering_and_threshold_are_explicit_and_rotatable(floors):
    base = build_floor_surface("authored.floor.gray-marble-0")
    for x, shape in enumerate(("full", "narrow_strip", "threshold")):
        write_surface(floors, (x, 1, 0), with_floor_layer(base, "authored.covering.red_lush",
            coverage=shape, quarter_turns=1))
    public = project_sequence(RecordedSequence(initialization=native_initial(floors, ((0, 1, 0), (1, 1, 0), (2, 1, 0))),
        lineages=()))
    state, _ = decode_player_sequence(encode_player_sequence(public))
    assert [state.tiles[x, 1, 0].surface.layers[0].coverage for x in range(3)] == ["full", "narrow_strip", "threshold"]
    assert all(state.tiles[x, 1, 0].surface.layers[0].appearance.quarter_turns == 1 for x in range(3))
    assert all(state.tiles[x, 1, 0].walking_cost == 1 for x in range(3))


@pytest.mark.parametrize("kind,anchor", [("edge", (2.0, 1.3, 0)), ("corner", (1.55, 1.55, 0))])
def test_old_web_uses_its_actual_wall_foot_receiver(floors, kind, anchor):
    for position in tuple(floors.get_all_tiles()):
        write_surface(floors, position, build_floor_surface("authored.floor.red-wood-panelling-0"))
    walls = []
    for x in range(1, 4):
        wall = build_directional_wall()
        wall.place_on_grid((x, 0, 0), boundary_direction=CardinalDirection.NORTH)
        walls.append(project_world_object(wall, floors.get_object_placement(wall.uuid)))
    if kind == "corner":
        wall = build_directional_wall()
        wall.place_on_grid((0, 1, 0), boundary_direction=CardinalDirection.EAST)
        walls.append(project_world_object(wall, floors.get_object_placement(wall.uuid)))
    receivers = {position: project_world_tile(tile) for position, tile in floors.get_all_tiles().items()}
    key = f"authored.floor_dressing.old_web_{kind}"
    with pytest.raises(ValueError, match="actual wall feet"):
        floor_dressing_surfaces(receivers, key, anchor)
    surfaces = floor_dressing_surfaces(receivers, key, anchor, walls=walls)
    assert surfaces and all(surface.appearance.decorations[0].appearance_key == key for surface in surfaces.values())
    for position, surface in surfaces.items():
        event = write_surface(floors, position, surface)
        assert event.after.surface == surface
        assert event.after.walking_cost == event.before.walking_cost
    visible = min(surfaces)
    state, _ = decode_player_sequence(encode_player_sequence(project_sequence(RecordedSequence(
        initialization=native_initial(floors, (visible,)), lineages=()))))
    assert state.tiles[visible].surface == surfaces[visible]
    if kind == "edge":
        with pytest.raises(ValueError, match="continuous"):
            floor_dressing_surfaces(receivers, key, anchor, walls=(walls[0], walls[2]))
        cut = walls[1].model_copy(update={"placement": walls[1].placement.model_copy(
            update={"removed_bands": ((2, 0, 0),)})})
        with pytest.raises(ValueError, match="continuous"):
            floor_dressing_surfaces(receivers, key, anchor, walls=(walls[0], cut, walls[2]))


def test_new_floor_films_are_finite_passive_layers_on_the_selected_xyz_support(floors):
    new_keys = (
        "authored.decal.dirt-scuff", "authored.decal.moss-damp", "authored.decal.plaster-chips",
        "authored.decal.shoe-scuffs", "authored.decal.soot", "authored.decal.straw",
        "authored.decal.wax-drips", "authored.decal.wine-spill", "authored.stencil.autumn-leaves",
        "authored.stencil.candle-wax-pools", "authored.stencil.cart-ruts", "authored.stencil.cold-ash",
        "authored.stencil.drag-scuffs", "authored.stencil.faded-floor-sigil", "authored.stencil.mud-bootprints",
        "authored.stencil.spilled-grain", "authored.stencil.straw-chaff", "authored.stencil.wine-ring-spill")
    assert len(FLOOR_DRESSINGS) == 35 and all(p.description for p in FLOOR_DRESSINGS.values())
    position = (2, 2, 2)
    floors.set_tile(*position)
    original = project_world_tile(floors.get_tile(*position))
    below = project_world_tile(floors.get_tile(2, 2, 0))
    for key in new_keys:
        receivers = {position: project_world_tile(floors.get_tile(*position)), (2, 2, 0): below}
        result = floor_dressing_surfaces(receivers, key, position)
        assert set(result) == {position}
        changed = write_surface(floors, position, result[position])
        assert changed.after.model_dump(exclude={"tile_uuid", "surface"}) == original.model_dump(exclude={"tile_uuid", "surface"})
        assert not changed.after.condition_names and not changed.after.residues
    assert project_world_tile(floors.get_tile(2, 2, 0)) == below
    replay, _ = decode_player_sequence(encode_player_sequence(project_sequence(
        RecordedSequence(initialization=native_initial(floors, (position,)), lineages=()))))
    assert tuple(d.appearance_key for d in replay.tiles[position].surface.appearance.decorations) == new_keys
    # The half-cell offset crosses a missing upper support even though a lower tile exists there.
    with pytest.raises(ValueError, match="every receiving"):
        floor_dressing_surfaces({position: original, (3, 2, 0): below}, "authored.stencil.cart-ruts", (2.5, 2, 2))
