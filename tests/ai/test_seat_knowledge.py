"""The AI's ordinary seat remembers only disclosed facts and replays those facts cold."""

from contextlib import contextmanager
from collections.abc import Iterator
from dataclasses import dataclass, field
from uuid import uuid4

from dnd.actions import MovementEvent
from dnd.actions_functional import execute_by_index, get_available_actions, setup_standard_actions
from dnd.blocks.health import HealthConfig, HitDiceConfig
from dnd.content.items.environment_item_builders import build_secret_door
from dnd.core.base_object import PASSIVE_EVENT_REPLAY
from dnd.core.creature_types import DamageType
from dnd.core.dice import fixed_dice_faces
from dnd.core.events import EventPhase, EventQueue
from dnd.entity import Entity, EntityConfig
from dnd.game import Game
from dnd.player.audience import PlayerAudience
from dnd.player.capture import capture_interval, capture_lineages
from dnd.player.projection import SessionProjection, begin_projection, project_lineage
from dnd.player.recorded import RecordedSequence, project_sequence
from dnd.player.reduction import reduce_initialization, reduce_lineage
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.battlefield_catalog import build_battlefield
from dnd.types.world import CardinalDirection


@contextmanager
def scene(battlefield: str = "battlefield.open_floor_bright") -> Iterator[Game]:
    reset_engine_runtime()
    build_battlefield(battlefield)
    game = Game()
    try:
        yield game
    finally:
        game.close()
        reset_engine_runtime()


def actor(game: Game, name: str, position: tuple[int, int], *, compose: bool = True) -> Entity:
    entity = Entity.create(uuid4(), name, config=EntityConfig(
        position=position, faction=name,
        health=HealthConfig(hit_dices=[HitDiceConfig(hit_dice_value=10, hit_dice_count=4, mode="maximums")]),
    ))
    setup_standard_actions(entity)
    if compose:
        entity.compose_entity()
        game.deploy_entity(entity, position)
    return entity


def move(entity: Entity, position: tuple[int, int]) -> MovementEvent:
    available = get_available_actions(entity)
    action, target = next((row, target) for row in available.all_actions
                          if row.behavior_id == "action.move"
                          for target in row.valid_targets if target.position == position)
    result = execute_by_index(entity, action.template_name, target.index, available=available)
    assert isinstance(result, MovementEvent) and not result.canceled
    return result


@dataclass
class Seat:
    audience: PlayerAudience
    initial: object
    shared: object
    projection: object
    state: object
    cursor: int
    captures: list = field(default_factory=list)

    def capture(self):
        terminal = {}
        for _, event in EventQueue.iter_events_since(self.cursor):
            if event.parent_lineage is None and event.phase in (EventPhase.COMPLETION, EventPhase.CANCEL):
                terminal[event.lineage_uuid] = event
        for captured in capture_lineages(tuple(terminal.values()), observer_uuid=self.audience.observers[0],
                                         audience=self.audience):
            packet = project_lineage(self.shared, self.projection, captured)
            if packet is not None:
                self.state = reduce_lineage(self.state, packet)
            self.captures.append(captured)
        self.cursor = EventQueue.event_cursor()
        return self.state


def open_seat(*observers, battlefield_id='battlefield.open_floor_bright'):
    identities = tuple(actor.uuid for actor in observers)
    audience = PlayerAudience(identities, identities)
    initial = capture_interval(name='seat knowledge', start_cursor=0, end_cursor=EventQueue.event_cursor(),
                               observer_uuid=identities[0], audience=audience, battlefield_id=battlefield_id)
    shared = SessionProjection()
    projection, packet = begin_projection(shared, initial)
    return Seat(audience, initial, shared, projection, reduce_initialization(packet), EventQueue.event_cursor())


def test_brief_doorway_observation_retains_last_seen_facts_and_replays():
    with scene('battlefield.visibility_doorway_open') as game:
        observer = actor(game, 'Observer', (5, 7, 0))
        subject = actor(game, 'Subject', (8, 4, 0))
        seat = open_seat(observer, battlefield_id='battlefield.visibility_doorway_open')
        assert subject.uuid not in seat.state.actors
        move(subject, (8, 10, 0))
        state = seat.capture()
        assert subject.uuid not in state.senses.entities
        remembered = state.actors[subject.uuid]
        # The doorway cell is still visible after the creature leaves it.
        assert remembered.last_visual_position is None
        assert remembered.normal_hp == 40
        saved = RecordedSequence(initialization=seat.initial, lineages=tuple(seat.captures)).model_dump_json()
    replay = project_sequence(RecordedSequence.model_validate_json(saved, context=PASSIVE_EVENT_REPLAY))
    cold = reduce_initialization(replay.initialization)
    for packet in replay.lineages:
        cold = reduce_lineage(cold, packet)
    assert cold == state
    assert Entity.get_all_entities() == []


def test_hidden_changes_are_disclosed_on_reacquisition():
    with scene('battlefield.visibility_doorway_open') as game:
        observer = actor(game, 'Observer', (5, 7, 0))
        subject = actor(game, 'Subject', (8, 7, 0))
        seat = open_seat(observer, battlefield_id='battlefield.visibility_doorway_open')
        move(subject, (8, 4, 0))
        before = seat.capture()
        assert subject.uuid not in before.senses.entities
        subject.receive_damage(7, DamageType.FORCE, source_entity_uuid=subject.uuid)
        subject.health.add_temporary_hit_points(8, subject.uuid)
        hidden = seat.capture()
        assert hidden.actors[subject.uuid].normal_hp == before.actors[subject.uuid].normal_hp
        subject.action_economy.reset_all_costs()
        move(subject, (8, 7, 0))
        current = seat.capture().actors[subject.uuid]
        assert current.normal_hp == subject.get_normal_hp() == 33
        assert current.temporary_hp == 8
        assert current.armor_class == subject.ac_bonus().normalized_score


def test_shared_observers_keep_the_actor_visible_to_either():
    with scene('battlefield.visibility_doorway_open') as game:
        first = actor(game, 'First', (5, 7, 0))
        second = actor(game, 'Second', (10, 7, 0))
        subject = actor(game, 'Subject', (8, 7, 0))
        seat = open_seat(first, second, battlefield_id='battlefield.visibility_doorway_open')
        assert seat.state.entity_members[subject.uuid] == 3
        move(first, (5, 4, 0))
        state = seat.capture()
        assert subject.uuid in state.senses.entities
        assert state.entity_members[subject.uuid] == 2
        assert state.actors[subject.uuid].normal_hp == 40


def test_camouflaged_door_is_a_wall_until_search_reveals_it():
    with scene() as game:
        observer = actor(game, 'Observer', (5, 5, 0))
        door = build_secret_door(dc=15)
        door.place_on_grid((5, 5, 0), boundary_direction=CardinalDirection.EAST)
        observer.update_entity_senses()
        seat = open_seat(observer)
        seen = seat.state.objects[door.uuid].item
        assert seen.name == 'Fantasy A1 Wall' and seen.is_open is None
        available = get_available_actions(observer)
        search = next(row for row in available.all_actions if row.template_name == 'Search')
        with fixed_dice_faces(20):
            execute_by_index(observer, search.template_name, 0, available=available)
        found = seat.capture().objects[door.uuid].item
        assert found.name == 'Secret stone door' and found.is_open is False


def test_new_camouflaged_door_is_noticed_by_passive_perception():
    with scene() as game:
        observer = actor(game, 'Observer', (5, 5, 0))
        seat = open_seat(observer)
        door = build_secret_door(dc=5)
        door.place_on_grid((5, 5, 0), boundary_direction=CardinalDirection.EAST)
        observer.update_entity_senses()
        assert seat.capture().objects[door.uuid].item.name == 'Secret stone door'
