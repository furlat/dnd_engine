"""The one transfer check (cleanup plan M2-M5): flight, jumps and thrown bodies land where the creature could see,
past no see-through body barrier, across no floor slab (glass included, C14); centre props never block (C7)."""

from uuid import uuid4

import pytest

from dnd.actions import Jump, Move
from dnd.actions_functional import execute_available_action, get_available_actions
from dnd.core.base_block import LightLevel, MovementMode
from dnd.core.events import EventHandler, EventPhase, EventQueue, EventType, ForcedMovementEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.planes import cell_seen, cell_visible
from dnd.entity import Entity
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.types.event_facts import LandingKind
from dnd.types.materials import Material, TileSurface
from dnd.types.world import CardinalDirection, WorldEdgeChannel
from dnd.world_authoring import set_world_tile
from dnd.actions import commit_forced_movement
from dnd.spells.transmutation import FlyEffect
from tests.engine.test_xyz_supported_transfers import flight_choices, see_through_barrier, strong_entity
from tests.engine.test_remaining_walls import cast
from tests.manual.spell_regression_support import create_spell_regression_actor
from dnd.spells.wall_constructions import WallOfForce, WallOfStone


@pytest.fixture(autouse=True)
def clean_runtime():
    reset_engine_runtime()
    yield
    reset_engine_runtime()


def test_no_transfer_passes_a_glass_floor():
    """C14: a landing seen up through a glass ceiling is refused to flight, a jump and a controlled throw: a body
    crosses no floor slab, transparent ones included. From 6 ft at x 0 to 26 ft at x 2 the line crosses the 10-ft
    glass at x 0.4 and passes over the empty 20-ft level at x 1.4."""
    grid = get_map()
    grid.create_rectangle(0, 0, 3, 1, z=0)
    for x in (0, 1):
        set_world_tile((x, 0, 2), author_uuid=uuid4(), surface=TileSurface(base_material=Material.GLASS))
    grid.create_rectangle(2, 0, 1, 1, z=4)
    start, landing = (0, 0, 0), (2, 0, 4)
    actor = strong_entity('Climber', start, 'heroes', setup_actions=False)
    assert grid.raycast_clear(start, landing)
    assert not grid.transfer_clear(start, [landing], actor.uuid)[0]  # one check for flight and jumps
    event = ForcedMovementEvent(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid, start_position=start,
        end_position=landing, direction=(1, 0), intended_distance=20, actual_distance=20,
        landing_kind=LandingKind.CONTROLLED, phase=EventPhase.EFFECT)
    result = commit_forced_movement(actor, event, parent_event=event)
    assert result.canceled and actor.position == start


def test_a_jump_passes_over_a_lantern_gallery_statue():
    """C7: centre props never block a transfer; the Gallery jumps over the winged statue at (28, 12) return."""
    build_battlefield('battlefield.lantern_gallery')
    grid = get_map()
    jumper = strong_entity('Jumper', (27, 12, 0), 'heroes', setup_actions=False)
    assert grid.get_center_objects_at((28, 12, 0))
    assert grid.transfer_clear((27, 12, 0), [(29, 12, 0)], jumper.uuid)[0]


def test_a_reaction_occupying_the_landing_after_take_off_stops_the_jump_before_movement_is_paid():
    """M4: the objective check runs again after take-off reactions; a landing taken meanwhile stops the jump."""
    grid = get_map()
    grid.create_rectangle(0, 0, 4, 1, z=0)
    actor = strong_entity('Jumper', (0, 0, 0), 'heroes', setup_actions=False)
    bystander = strong_entity('Bystander', (3, 0, 0), 'heroes', setup_actions=False)
    landing = (2, 0, 0)

    def take_the_landing(event, _source):
        Entity.update_entity_position(bystander, landing)
        return event

    handler = EventHandler(name='Take the landing', source_entity_uuid=actor.uuid,
        trigger_conditions=[Trigger(event_type=EventType.STEP_MOVEMENT, event_phase=EventPhase.EFFECT,
                                    event_source_entity_uuid=actor.uuid)], event_processor=take_the_landing)
    EventQueue.add_event_handler(handler)
    try:
        Jump(source_entity_uuid=actor.uuid, end_position=landing).apply()
    finally:
        EventQueue.remove_event_handler(handler)
    assert actor.position == (0, 0, 0) and bystander.position == landing
    assert actor.action_economy.movement_spent() == 0


def dark_scene(ledge):
    grid = get_map()
    grid.create_rectangle(0, 0, 4, 1, z=0)
    grid.create_rectangle(ledge[0], ledge[1], 1, 1, z=ledge[2])
    for position in grid.get_all_tiles():
        grid.set_tile_base_light(position, LightLevel.DARKNESS)
    grid.set_tile_base_light((0, 0, 0), LightLevel.BRIGHT_LIGHT)  # the actor stands in light
    return grid


def remember(grid, actor, landing):
    """Real perception: a lamp shows the landing, then goes out; the landing stays seen, not visible."""
    lamp = grid.add_light_source(landing, bright_radius_feet=5, dim_radius_feet=0)
    Entity.update_all_entities_senses(max_distance=20)
    assert cell_visible(actor.senses.cells, landing)
    grid.remove_light_source(lamp)
    Entity.update_all_entities_senses(max_distance=20)
    assert not cell_visible(actor.senses.cells, landing) and cell_seen(actor.senses.seen, landing)


def test_a_jump_lands_on_a_remembered_ledge():
    """M4: a jump needs a known landing, seen now or before; the objective line still admits it."""
    landing = (1, 0, 2)
    grid = dark_scene(landing)
    actor = strong_entity('Jumper', (0, 0, 0), 'heroes', strength=10, setup_actions=False)
    remember(grid, actor, landing)
    result = Jump(source_entity_uuid=actor.uuid, end_position=landing).apply()
    assert result is not None and not result.canceled and actor.position == landing


def test_jump_choices_offer_a_remembered_ledge_but_no_square_never_known():
    """Schema 27 (M4): jump Choices come from the flight routes within the jump, to landings seen now or remembered,
    as the command accepts them; a dark square never seen (and out of touch) is not offered."""
    landing = (1, 0, 2)
    grid = dark_scene(landing)
    actor = strong_entity('Jumper', (0, 0, 0), 'heroes', strength=10, setup_actions=False)
    actor.register_action(Jump(source_entity_uuid=actor.uuid, template=True))
    remember(grid, actor, landing)
    row = next(row for row in get_available_actions(actor).position_actions if row.behavior_id == 'action.jump')
    offered = {target.position for target in row.valid_targets}
    assert landing in offered and (3, 0, 0) not in offered
    result = execute_available_action(actor, row, next(t for t in row.valid_targets if t.position == landing))
    assert not result.canceled and actor.position == landing


def test_flight_lands_on_a_remembered_upper_floor():
    """M3: a cross-floor landing seen before is offered and reached."""
    grid = dark_scene((2, 0, 2))
    actor = strong_entity('Flyer', (0, 0, 0), 'heroes', setup_actions=False)
    actor.add_condition(FlyEffect(source_entity_uuid=actor.uuid, target_entity_uuid=actor.uuid, flying_speed=30))
    actor.register_action(Move(source_entity_uuid=actor.uuid, template=True, movement_mode=MovementMode.FLYING))
    landing = (2, 0, 2)
    remember(grid, actor, landing)
    row = flight_choices(actor)
    selected = next(target for target in row.valid_targets if target.position == landing)
    result = execute_available_action(actor, row, selected)
    assert not result.canceled and actor.position == landing


@pytest.mark.parametrize("landing", [(4, 0, 0), (6, 0, 0)], ids=("near", "far"))
def test_a_flyer_leaves_a_railed_balcony_over_its_railing(landing):
    """Human: a creature is not trapped on a railed balcony. A body goes over any see-through barrier lower than the
    higher of its take-off and landing: the railing on the 10-ft balcony's edge stands 10-15 ft, the take-off 16 ft."""
    grid = get_map()
    grid.create_rectangle(0, 0, 8, 1, z=0)
    grid.create_rectangle(0, 0, 3, 1, z=2)
    see_through_barrier((2, 0, 2), CardinalDirection.EAST, steps=1)
    actor = strong_entity('Flyer', (1, 0, 2), 'heroes', setup_actions=False)
    assert grid.raycast_clear(actor.position, landing)
    assert grid.transfer_clear(actor.position, [landing], actor.uuid)[0]


@pytest.mark.parametrize("steps,passed", [(1, True), (4, False)], ids=("railing hopped", "glass wall"))
def test_ground_barriers_are_passed_when_lower_than_the_path(steps, passed):
    """Between two ground squares (6 ft samples) a 5-ft railing is hopped over; 20-ft glass stops the body."""
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 1, z=0)
    see_through_barrier((1, 0, 0), CardinalDirection.EAST, steps=steps)
    actor = strong_entity('Jumper', (0, 0, 0), 'heroes', setup_actions=False)
    assert bool(grid.transfer_clear(actor.position, [(3, 0, 0)], actor.uuid)[0]) is passed


def test_a_push_off_a_balcony_is_still_stopped_by_its_railing():
    """M5: a push has no sight line; the body meets the railing at its own height."""
    grid = get_map()
    grid.create_rectangle(0, 0, 5, 1, z=0)
    grid.create_rectangle(0, 0, 3, 1, z=2)
    see_through_barrier((2, 0, 2), CardinalDirection.EAST, steps=1)
    actor = strong_entity('Pushed', (2, 0, 2), 'heroes', setup_actions=False)
    assert grid.admit_forced_step((2, 0, 2), (3, 0, 0), actor.uuid) is None


@pytest.mark.parametrize("spell", [WallOfStone, WallOfForce])
def test_a_flight_from_a_platform_goes_over_a_low_spell_wall_that_a_ground_hop_cannot(spell):
    """Review (Astra): from a 40-ft platform the 6 ft line to the ground beyond a 10-ft spell wall clears it, and so
    does the body, carried at the height of the higher sample as over see-through barriers. Between two ground
    squares the same wall stops the body."""
    grid = get_map()
    grid.create_rectangle(-3, -5, 7, 11, z=0)
    grid.create_rectangle(0, -4, 1, 1, z=8)
    caster = create_spell_regression_actor("Caster", (-3, -5, 0), "heroes", spell_slots={5: 1, 6: 1})
    cast(spell, caster, start=(-2, 0, 0), end=(2, 0, 0))
    flyer = strong_entity('Flyer', (0, -4, 8), 'heroes', setup_actions=False)
    walker = strong_entity('Hopper', (0, -2, 0), 'heroes', setup_actions=False)
    assert grid.raycast_clear(flyer.position, (0, 3, 0), WorldEdgeChannel.PROPAGATION)
    assert grid.transfer_clear(flyer.position, [(0, 3, 0)], flyer.uuid)[0]
    assert not grid.transfer_clear(walker.position, [(0, 2, 0)], walker.uuid)[0]
