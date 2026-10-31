"""Window-box settlement equals recomputing every observer (plan §7 correctness oracle).

Each case performs public operations. After each step, the observers a fact
selected (their window box meets its change box) have settled; recomputing
every registered observer from the world must change nothing they publish:
visible cells, effective light, hazards, contacts and light descriptors.
Memory (seen cells, remembered fixtures) is excluded, as the plan states.
The world grids their writers keep (combined obscurement, hazard owners) must
equal a scan of the live world at every step.
"""

import random
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Sequence
from unittest.mock import patch
from uuid import uuid4

import numpy as np
import pytest

from dnd.action_timing import reset_action_count_recorder, set_action_count_recorder
from dnd.blocks.base_item import BaseItem
from dnd.blocks.sensory import capture_senses_snapshot, spatial_senses_system
from dnd.content.items.environment_item_builders import build_directional_door
from dnd.core.base_block import BaseBlock, LightLevel
from dnd.core.base_conditions import BaseCondition
from dnd.core.condition_types import ConditionCategory, HazardFilter
from dnd.core.events import Event, EventPhase, EventType
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.spells.conjuration import FogCloudZone, SpiritGuardians
from dnd.types.senses import OBSCUREMENT_BITS
from dnd.types.world import CardinalDirection, OccupancyLayer
from tests.engine.test_senses_light_stealth import create_skeleton, reset_senses_state
from tests.engine.test_spell_families import (
    create_family_caster, create_family_target, fixed_zone_randint, reset_spell_family_state,
)


def _published(observer_uuid) -> dict:
    snapshot = capture_senses_snapshot(spatial_senses_system.senses_by_observer[observer_uuid])
    return {"visible": snapshot.visible, "light": snapshot.effective_light_levels,
            "hazards": snapshot.hazardous_cells, "entities": snapshot.entities, "objects": snapshot.objects,
            "light_sources": snapshot.light_sources}


def assert_selection_matches_every_observer_recomputed() -> None:
    """The oracle: no registered observer's published perception moves under a full recompute."""
    observers = sorted(spatial_senses_system.senses_by_observer, key=str)
    settled = {identity: _published(identity) for identity in observers}
    # Cold: no observer keeps routes, contact rows or light inputs from the settled pass, and the contact
    # table, emitter table and light snapshots are rebuilt, so a missed revision, touched set or named cell
    # cannot hide behind a reused value.
    get_map().rebuild_sight_and_light()
    spatial_senses_system.forget_kept_state()
    for identity in observers:
        spatial_senses_system.recompute_observer(identity)
    for identity in observers:
        recomputed = _published(identity)
        differing = [key for key in settled[identity] if settled[identity][key] != recomputed[key]]
        assert not differing, f"{BaseBlock.get(identity).name}: {differing}"


def _holds_ground_hazard(block: BaseBlock) -> bool:
    return any(condition.hazard_filter is not None and condition.affects_occupancy_layer(OccupancyLayer.GROUND)
               for condition in block.active_conditions.values())


def assert_world_grids_match_a_scan() -> None:
    """The writer-kept obscurement bits and hazard owners equal a scan of the live world."""
    grid = get_map()
    expected = {z: np.zeros(layer.values.shape, dtype=np.uint8)
                for z, layer in grid.cell_exists.items()}
    footprints = {condition.uuid: set(condition.affected_positions)
                  for condition in grid.get_spatial_conditions()}
    for condition in grid.get_spatial_conditions():
        value = condition.optical_obscurement_value()
        if value is None or not condition.contributions_active():
            continue
        suppressed = {cell for suppression in condition.spatial_suppressions for cell in suppression.positions}
        for x, y, z in footprints[condition.uuid] - suppressed:
            exists = grid.cell_exists[z]
            expected[z][x - exists.x0, y - exists.y0] |= OBSCUREMENT_BITS[value]
    grid.settle_obscurement_activity()
    assert grid.cell_obscurement.keys() == expected.keys()
    for z, values in expected.items():
        assert np.array_equal(grid.cell_obscurement[z].values, values), z

    reported = {}
    for z in grid.cell_exists:
        owners, xs, ys, owner_of, _, _ = grid.hazard_owners(z)
        for index, owner in enumerate(owners):
            reported.setdefault(owner.uuid, set()).update(
                (x, y, z) for x, y in zip(xs[owner_of == index].tolist(), ys[owner_of == index].tolist()))
    scanned = dict(footprints)
    tiles = grid.get_all_tiles()
    for position, tile in tiles.items():
        if _holds_ground_hazard(tile):
            scanned[tile.uuid] = {position}
    for placement in grid.iter_object_placements():
        block = BaseBlock.get(placement.object_uuid)
        if block is not None and _holds_ground_hazard(block):
            scanned[block.uuid] = set(placement.positions if placement.boundary_direction is None
                                      else (placement.position,))
    assert {identity: reported.get(identity) for identity in scanned} == scanned
    residue_tiles = {tile.uuid for tile in tiles.values() if tile.is_hazardous_for()}
    assert reported.keys() - scanned.keys() <= residue_tiles


@dataclass(frozen=True)
class SettlementCase:
    name: str
    # Builds the world; returns its observers and the steps to perform in order.
    build: Callable[[], tuple[Sequence[Entity], Sequence[Callable[[], object]]]]


def check_settlement(case: SettlementCase) -> None:
    _, steps = case.build()
    for index, step in enumerate(steps):
        step()
        try:
            assert_world_grids_match_a_scan()
            assert_selection_matches_every_observer_recomputed()
        except AssertionError as error:
            raise AssertionError(f"{case.name}, step {index}: {error}") from error


def _cause(source) -> Event:
    return Event(event_type=EventType.BASE_ACTION, source_entity_uuid=source, phase=EventPhase.EFFECT)


def _spirit_guardians_over_an_ally():
    # The ally is not excluded: the zone installed in its own group is
    # hazardous to it, and its membership conditions settle in that group.
    reset_spell_family_state(width=18, height=18)
    caster = create_family_caster(position=(5, 5, 0), spell_slots={3: 1}, faction="heroes")
    enemy = create_family_target(name="Spirit Enemy", position=(7, 5, 0), faction="monsters", hp_dice=10)
    ally = create_family_target(name="Spirit Ally", position=(6, 6, 0), faction="heroes", hp_dice=10)
    Entity.update_all_entities_senses(max_distance=30)

    def cast():
        with patch("dnd.core.dice.random.randint", side_effect=fixed_zone_randint):
            event = SpiritGuardians(source_entity_uuid=caster.uuid, template=False).apply()
        assert event is not None and not event.canceled
    return (caster, enemy, ally), (cast,)


def _fog_installed_and_removed():
    reset_senses_state(width=9, height=3)
    observers = (create_skeleton(name="Near", position=(0, 1, 0), darkvision=False),
                 create_skeleton(name="Darkvision", position=(2, 0, 0), darkvision=True),
                 create_skeleton(name="Far", position=(8, 1, 0), darkvision=False))
    for observer in observers:
        observer.update_entity_senses(max_distance=8)
    source = uuid4()
    fog = FogCloudZone(source_entity_uuid=source, position=(4, 1, 0), affected_positions={(4, 0, 0), (4, 1, 0), (4, 2, 0)})
    return observers, (lambda: fog.activate(parent_event=_cause(source)),
                       lambda: fog.deactivate(parent_event=_cause(source)))


def _walking_torch():
    reset_senses_state(width=10, height=3, default_light=LightLevel.DARKNESS)
    mover = create_skeleton(name="Torchbearer", position=(2, 1, 0), darkvision=False)
    observers = (mover, create_skeleton(name="Watcher", position=(8, 1, 0), darkvision=False),
                 create_skeleton(name="Darkvision", position=(0, 0, 0), darkvision=True))
    get_map().add_light_source(mover.position, bright_radius_feet=10, dim_radius_feet=5, anchor_uuid=mover.uuid)
    for observer in observers:
        observer.update_entity_senses(max_distance=9)
    return observers, tuple((lambda destination=destination: Entity.update_entity_position(mover, destination))
                            for destination in ((3, 1, 0), (4, 1, 0), (4, 2, 0), (3, 2, 0)))


def _center_object_placed_and_removed():
    reset_senses_state(width=8, height=3)
    observers = (create_skeleton(name="West", position=(0, 1, 0), darkvision=False),
                 create_skeleton(name="East", position=(7, 1, 0), darkvision=False))
    for observer in observers:
        observer.update_entity_senses(max_distance=8)
    crate = BaseItem(item_id="test.scoped.crate", source_entity_uuid=uuid4(), name="Crate", is_pickable=False)
    grid = get_map()
    return observers, (lambda: grid.place_object(crate.uuid, (3, 1, 0)), lambda: grid.remove_object(crate.uuid))


def _ground_hazard_on_a_tile_and_an_object():
    reset_senses_state(width=8, height=3)
    observers = (create_skeleton(name="West", position=(0, 1, 0), darkvision=False),
                 create_skeleton(name="East", position=(7, 1, 0), darkvision=False))
    for observer in observers:
        observer.update_entity_senses(max_distance=8)
    grid = get_map()
    tile = grid.get_tile(3, 0, 0)
    crate = BaseItem(item_id="test.oracle.hazard_crate", source_entity_uuid=uuid4(), name="Crate", is_pickable=False)

    def hazard(target) -> BaseCondition:
        return BaseCondition(name=f"Burning {target.name}", source_entity_uuid=uuid4(), target_entity_uuid=target.uuid,
                             condition_category=ConditionCategory.CONDITION, hazard_filter=HazardFilter.ALL)
    burning = hazard(tile)
    return observers, (lambda: tile.add_condition(burning), lambda: grid.place_object(crate.uuid, (4, 1, 0)),
                       lambda: crate.add_condition(hazard(crate)), lambda: grid.remove_object(crate.uuid),
                       lambda: tile.remove_condition(burning.name))


def _distant_observer_outside_every_window(with_far: bool = True):
    # The far watcher's window (its 3-cell reach) never meets these changes, so no
    # fact selects it; its published view must still be what a recompute gives.
    reset_senses_state(width=40, height=3, default_light=LightLevel.DARKNESS)
    mover = create_skeleton(name="Torchbearer", position=(1, 1, 0), darkvision=False)
    near = create_skeleton(name="Near", position=(4, 1, 0), darkvision=True)
    watchers = [(mover, 6), (near, 6)]
    if with_far:
        watchers.append((create_skeleton(name="Far", position=(37, 1, 0), darkvision=True), 3))
    get_map().add_light_source(mover.position, bright_radius_feet=10, dim_radius_feet=5, anchor_uuid=mover.uuid)
    for observer, reach in watchers:
        observer.update_entity_senses(max_distance=reach)
    crate = BaseItem(item_id="test.oracle.crate", source_entity_uuid=uuid4(), name="Crate", is_pickable=False)
    grid = get_map()
    return tuple(observer for observer, _ in watchers), (lambda: Entity.update_entity_position(mover, (2, 1, 0)),
                                lambda: grid.place_object(crate.uuid, (3, 1, 0)),
                                lambda: Entity.update_entity_position(mover, (2, 2, 0)),
                                lambda: grid.remove_object(crate.uuid))


def _random_play(seed: int, steps: int = 40):
    """A two-floor room in the dark with doors, a carried torch, a fog bank and a crate; each step one public
    change picked from the world as it then stands (a creature steps, a door turns, the fog comes or goes, the
    crate is placed or lifted, an upper tile is laid or lifted)."""
    rng = random.Random(seed)
    reset_senses_state(width=12, height=8, default_light=LightLevel.DARKNESS)
    grid = get_map()
    grid.create_rectangle(0, 0, 6, 8, z=2)
    grid.remove_tile(2, 3, 2)
    creatures = [create_skeleton(name=f"Walker {index}", position=position, darkvision=index % 2 == 0)
                 for index, position in enumerate(((1, 1, 0), (9, 6, 0), (4, 4, 2), (10, 1, 0)))]
    grid.add_light_source(creatures[0].position, bright_radius_feet=15, dim_radius_feet=10, anchor_uuid=creatures[0].uuid)
    doors = []
    for position, direction in (((6, 2, 0), CardinalDirection.EAST), ((6, 5, 0), CardinalDirection.EAST),
                                ((3, 6, 2), CardinalDirection.NORTH)):
        door = build_directional_door()
        door.place_on_grid(position, boundary_direction=direction)
        doors.append(door)
    for creature in creatures:
        creature.update_entity_senses(max_distance=10)
    source = uuid4()
    fog = FogCloudZone(source_entity_uuid=source, position=(8, 3, 0),
                       affected_positions={(x, y, 0) for x in (7, 8, 9) for y in (2, 3, 4)})
    fog_on = [False]
    crate = BaseItem(item_id="test.oracle.random_crate", source_entity_uuid=uuid4(), name="Crate", is_pickable=False)
    crate_at = [None]

    def free(position) -> bool:
        return grid.has_tile(*position) and not grid.get_entities_at(position) and position != crate_at[0]

    def step() -> None:
        kind = rng.choice(("move", "move", "move", "door", "fog", "crate", "tile"))
        if kind == "move":
            mover = rng.choice(creatures)
            x, y, z = mover.position
            options = [(x + dx, y + dy, z) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy)
                       and free((x + dx, y + dy, z))]
            if options:
                Entity.update_entity_position(mover, rng.choice(options))
        elif kind == "door":
            door = rng.choice(doors)
            door.close() if door.is_open else door.open()
        elif kind == "fog":
            (fog.deactivate if fog_on[0] else fog.activate)(parent_event=_cause(source))
            fog_on[0] = not fog_on[0]
        elif kind == "crate":
            if crate_at[0] is None:
                position = (rng.randrange(12), rng.randrange(8), 0)
                if free(position):
                    grid.place_object(crate.uuid, position)
                    crate_at[0] = position
            else:
                grid.remove_object(crate.uuid)
                crate_at[0] = None
        else:
            position = (rng.randrange(6), rng.randrange(8), 2)
            if grid.has_tile(*position):
                if free(position) and not any(door.position == position for door in doors):
                    grid.remove_tile(*position)
            else:
                grid.set_tile(*position)
    return creatures, tuple(step for _ in range(steps))


@pytest.mark.parametrize("seed", (1, 2, 3, 4))
def test_random_play_settlement_equals_every_observer_recomputed(seed) -> None:
    """Long random play on two floors: after every public change, no observer's published perception moves under
    a full recompute (selection, relighting, the incremental contact table and contacts all held)."""
    check_settlement(SettlementCase(f"random play {seed}", lambda: _random_play(seed)))


def test_window_selected_settlement_equals_every_observer_recomputed() -> None:
    for case in (
        SettlementCase("spirit guardians over an unexcluded ally", _spirit_guardians_over_an_ally),
        SettlementCase("fog cloud installed and removed", _fog_installed_and_removed),
        SettlementCase("walking torch", _walking_torch),
        SettlementCase("center object placed and removed", _center_object_placed_and_removed),
        SettlementCase("ground hazard on a tile and an object", _ground_hazard_on_a_tile_and_an_object),
        SettlementCase("distant observer outside every window", _distant_observer_outside_every_window),
    ):
        check_settlement(case)


def _recomputes_of_first_step(with_far: bool) -> int:
    _, steps = _distant_observer_outside_every_window(with_far)
    counts: Counter[str] = Counter()
    token = set_action_count_recorder(lambda name, value: counts.update({name: value}))
    try:
        steps[0]()  # the torchbearer's step: the far watcher's window is 30 cells away
    finally:
        reset_action_count_recorder(token)
    return counts["sensory.observer_settled"]


def test_a_change_recomputes_only_the_observers_whose_window_it_reaches() -> None:
    assert _recomputes_of_first_step(with_far=True) == _recomputes_of_first_step(with_far=False) > 0
