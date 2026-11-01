"""The vertical showdown: a keep and a tower across a dusk courtyard, both sides deployed on every level."""
from uuid import uuid4

import pytest

from dnd.core.base_block import BaseBlock
from dnd.core.gridmap import get_map
from dnd.encounter import EncounterState
from dnd.items.torches import WallTorch
from dnd.player.session import close_session, create_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.types.event_facts import LandingKind


@pytest.fixture(autouse=True)
def world():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


STAIRS = {((2, 15, 0), (2, 11, 2)), ((3, 15, 0), (3, 11, 2)),   # keep: hall -> gallery
          ((22, 11, 0), (22, 10, 2)), ((24, 8, 2), (24, 7, 4)), ((23, 10, 4), (23, 9, 6))}   # tower spirals
# A push south from each raised edge: only the walkway's broken rail lets a body fall.
PUSHES = (((15, 10, 2), LandingKind.FALL), ((12, 10, 2), None), ((9, 11, 2), None), ((22, 12, 6), None))
DEPLOYED = sorted([('Knight', (13, 18, 0)), ('Scout', (12, 19, 0)), ('Sorcerer', (14, 19, 0)),
                   ('Goblin Archer', (10, 8, 2)), ('Goblin Archer', (10, 11, 2)), ('Skeleton Archer', (21, 8, 6)),
                   ('Shieldwing Imp', (5, 6, 2)), ('Shieldwing Imp', (6, 11, 2)), ('Ogre', (17, 12, 0)),
                   ('Cult Fanatic', (18, 10, 2))])


def test_showdown_battlefield_builds_levels_stairs_lit_torches_and_one_ledge():
    built = build_battlefield('battlefield.vertical_showdown')
    grid = get_map()
    assert {name: point for name, point in built.notable_positions.items() if not grid.has_tile(*point)} == {}
    assert {(c.endpoints[0].position, c.endpoints[1].position) for c in grid.get_all_connectors()} == STAIRS
    items = [BaseBlock.get(placement.object_uuid) for placement in grid.iter_object_placements()]
    torches = [item for item in items if isinstance(item, WallTorch)]
    assert len(torches) == 7 and all(torch.is_lit for torch in torches)
    for start, landing in PUSHES:
        assert grid.admit_forced_step(start, grid.forced_step_destination(start, (0, 1)), uuid4()) == landing, start


def test_showdown_encounter_deploys_the_party_in_the_courtyard_and_the_garrison_on_every_level():
    session = create_session(encounter_id='encounter.vertical_showdown')
    try:
        assert sorted((entity.name, entity.position) for entity in session.game.entities.values()) == DEPLOYED
        assert list(session.seats) == ['Party']
        assert session.encounter.state is EncounterState.ACTIVE
    finally:
        close_session(session)
