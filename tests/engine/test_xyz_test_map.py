"""The single-character XYZ test map builds every visibility case and stays a live encounter."""
import pytest

from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import get_map
from dnd.encounter import EncounterState
from dnd.player.session import close_session, create_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.types.materials import Material
from dnd.types.world_placement import BoundaryStructureKind


@pytest.fixture(autouse=True)
def world():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def test_test_map_builds_rooms_stairs_shaft_bridge_gully_and_probes():
    built = build_battlefield('battlefield.xyz_test_map')
    grid = get_map()
    assert {name: point for name, point in built.notable_positions.items() if not grid.has_tile(*point)} == {}
    connectors = grid.get_all_connectors()
    assert {(c.endpoints[0].position, c.endpoints[1].position) for c in connectors} == {
        ((2, 7, 0), (2, 3, 2)), ((3, 7, 0), (3, 3, 2)),          # cliff stairs
        ((10, 13, 0), (10, 9, 2)), ((11, 13, 0), (11, 9, 2)),    # house: ground -> first
        ((14, 13, 2), (14, 9, 4)), ((15, 13, 2), (15, 9, 4))}    # house: first -> second
    assert all(grid.connector_supports_are_current(c) for c in connectors)
    for z in (0, 2, 4):                                          # three storeys over the same XY
        assert grid.has_tile(9, 11, z) and grid.has_tile(16, 11, z)
    assert not grid.has_tile(12, 11, 2) and not grid.has_tile(12, 11, 4) and grid.has_tile(12, 11, 0)
    assert all(grid.has_tile(x, y, 2) for x in (22, 23) for y in range(4, 8))   # bridge deck
    assert all(grid.has_tile(x, y, 0) for x in (22, 23) for y in (5, 6))        # walkable gully under it
    assert sum(name.startswith('low_prop_') for name in built.object_uuids) == 6
    assert all(grid.has_tile(x, y, 6) for x in (4, 5) for y in (14, 15))       # tower roof Fly can land on


def test_test_map_encounter_has_one_controlled_sorcerer_and_a_petrified_opponent():
    session = create_session(encounter_id='encounter.xyz_test_map')
    try:
        names = {entity.name: entity for entity in session.game.entities.values()}
        assert 'Petrified Commoner' in names and 'Tower Surveyor' in names
        assert 'Petrified' in names['Petrified Commoner'].active_conditions
        assert list(session.seats) == ['Survey']
        assert session.encounter.state is EncounterState.ACTIVE
    finally:
        close_session(session)


def test_test_map_has_earth_banks_and_a_rail_then_picket_fence_run():
    """Client requests: the gully's banks are what the client draws as bank art (earth, a 2-step rise anchored at its
    one upper support, earth on both landings) and a straight wood fence run shows both looks."""
    built = build_battlefield('battlefield.xyz_test_map')
    grid = get_map()
    items = [BaseBlock.get(identity) for identity in built.object_uuids.values()]
    banks = [item for item in items if item.item_id == 'environment.embankment']
    assert len(banks) == 19
    for bank in banks:
        structure = bank.get_boundary_structure()
        assert (structure.structure, structure.material) == (BoundaryStructureKind.EMBANKMENT, Material.EARTH)
        placement = grid.get_object_placement(bank.uuid)
        assert placement.position[2] == 2 and bank.vertical_extent_steps == 2
        assert grid.get_tile(*placement.position).surface.base_material is Material.EARTH
    fences = sorted((item for item in items if item.item_id == 'environment.wood_fence'), key=lambda item: item.position)
    assert [fence.visual_variant_id for fence in fences] == ['rail'] * 4 + ['picket'] * 4
    assert all(fence.get_boundary_structure().structure is BoundaryStructureKind.FENCE for fence in fences)
