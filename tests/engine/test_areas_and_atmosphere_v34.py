"""Protocol Schema 34 tests: AreaDefinition, areas_by_cell, AREA_ENTERED/AREA_LEFT, per-seat projection, and atmosphere."""
from __future__ import annotations

from uuid import uuid4

from dnd.core.content.battlefields import BattlefieldDefinition
from dnd.core.events import (
    AreaEnteredEvent,
    AreaLeftEvent,
    EventPhase,
    EventQueue,
    EventType,
    WindExposureEvent,
    WorldInitializedEvent,
)
from dnd.core.gridmap import get_map
from dnd.entity import Entity
from dnd.maps.blueprint_loader import build_blueprint
from dnd.player.audience import PlayerAudience
from dnd.player.facts import AreaTransitionFact, PlayerInitialization, PlayerNode, PlayerWorld, StructureRows, VersionRows
from dnd.player.projection import _project_fact
from dnd.player.reduction import apply_player_fact, composed_values, reduce_initialization
from dnd.runtime_reset import reset_engine_runtime
from dnd.types.atmosphere import WorldAtmosphereState, WorldWindState
from dnd.types.display_regions import AreaDefinition, DisplayRegion, index_areas_by_cell
from dnd.world_facts import WorldFacts, apply_world_fact, world_areas_at


def test_area_definition_and_world_facts_indexing() -> None:
    atmo = WorldAtmosphereState(
        preset_id="golden_hour",
        time_of_day_hours=17.5,
        weather="clear",
        wind=WorldWindState(direction_deg=42.0, strength=0.65, swirl=0.4),
    )
    bf = BattlefieldDefinition(
        battlefield_id="battlefield.area_atmo_test",
        title="Area Atmosphere Test",
        atmosphere=atmo,
    )
    assert bf.atmosphere == atmo

    inn = AreaDefinition(
        region_id="bld_flagon_inn",
        kind="building",
        name="The Flagon Inn",
        cells=((1, 1, 0), (2, 1, 0)),
        base_height_steps=0,
        top_height_steps=4,
        environment_kind="indoor",
        acoustic_preset="timber_tavern",
        ambience_cue="amb.tavern.hearth",
        atmosphere_override=WorldAtmosphereState(preset_id="warm_hearth"),
        description_id="bld_flagon_inn",
        source_mode="manual",
        tags=("role:inn", "warm"),
    )
    assert isinstance(inn, DisplayRegion)
    assert index_areas_by_cell((inn,)) == {(1, 1, 0): ("bld_flagon_inn",), (2, 1, 0): ("bld_flagon_inn",)}

    world = WorldFacts()
    init_event = WorldInitializedEvent(
        source_entity_uuid=uuid4(),
        phase=EventPhase.COMPLETION,
        use_register=False,
        battlefield_id="battlefield.area_atmo_test",
        battlefield_name="Area Atmosphere Test",
        bounds=(0, 0, 5, 5),
        width=6,
        height=6,
        tiles=(),
        regions=(inn,),
        atmosphere=atmo,
    )
    apply_world_fact(world, init_event)
    assert world.atmosphere == atmo
    assert world_areas_at(world, (1, 1, 0)) == ("bld_flagon_inn",)
    assert world_areas_at(world, (4, 4, 0)) == ()


def test_wind_exposure_optional_direction_deg() -> None:
    evt_default = WindExposureEvent(source_entity_uuid=uuid4(), wind_speed_mph=20, use_register=False)
    assert evt_default.direction_deg is None
    evt_dir = WindExposureEvent(source_entity_uuid=uuid4(), wind_speed_mph=25, direction_deg=225.0, use_register=False)
    assert evt_dir.direction_deg == 225.0


def test_gridmap_area_transitions_and_per_seat_projection() -> None:
    reset_engine_runtime()
    try:
        grid = get_map()
        bp = {
            "meta": {
                "schema": "nd.map_blueprint.v1",
                "map_id": "area_move_test",
                "wind_dir_deg": 90.0,
                "wind_strength": 0.5,
                "wind_swirl": 0.3,
            },
            "tiles": [
                {"x": x, "y": 0, "z": 0, "support_kind": "ground"} for x in range(5)
            ] + [
                {"x": 2, "y": 0, "z": 4, "support_kind": "roof_shell", "building_id": "tavern", "roof_form": "gable"},
            ],
            "edges": [],
            "faces": [],
            "decks": [],
            "forms": [],
            "bridges": [],
            "connectors": [],
            "attachments": [],
            "objects": [],
            "lights": [],
            "regions": [
                {
                    "id": "tavern",
                    "name": "Hearth Tavern",
                    "kind": "building",
                    "z": 0,
                    "is_interior": True,
                    "cells": [[2, 0], [3, 0]],
                    "tags": ["role:inn"],
                },
            ],
            "spawns": [],
            "probes": [],
        }
        built = build_blueprint(grid, bp)
        assert len(built["regions"]) == 1
        assert built["regions"][0].roof_cells == ((2, 0, 4),)
        assert built["regions"][0].environment_kind == "indoor"
        assert grid.areas_at((2, 0, 0)) == ("tavern",)
        assert grid.areas_at((0, 0, 0)) == ()

        hero = Entity.create(source_entity_uuid=uuid4(), name="Hero")
        hero.position = (0, 0, 0)
        grid.commit_entity_membership(hero.uuid, None, (0, 0, 0))
        bystander_uuid = uuid4()
        cursor_before = EventQueue.event_cursor()

        # Move from outdoor (0,0,0) -> tavern (2,0,0)
        hero.position = (2, 0, 0)
        grid.commit_entity_membership(hero.uuid, (0, 0, 0), (2, 0, 0))
        grid.publish_entity_membership(hero.uuid, (0, 0, 0), (2, 0, 0))

        # Move within tavern (2,0,0) -> (3,0,0): NO area transition!
        mid_cursor = EventQueue.event_cursor()
        hero.position = (3, 0, 0)
        grid.commit_entity_membership(hero.uuid, (2, 0, 0), (3, 0, 0))
        grid.publish_entity_membership(hero.uuid, (2, 0, 0), (3, 0, 0))

        # Leave tavern (3,0,0) -> (4,0,0)
        leave_cursor = EventQueue.event_cursor()
        hero.position = (4, 0, 0)
        grid.commit_entity_membership(hero.uuid, (3, 0, 0), (4, 0, 0))
        grid.publish_entity_membership(hero.uuid, (3, 0, 0), (4, 0, 0))

        entered_events = [
            ev for idx, ev in EventQueue.iter_events_since(cursor_before)
            if idx < mid_cursor and isinstance(ev, AreaEnteredEvent)
        ]
        intra_events = [
            ev for idx, ev in EventQueue.iter_events_since(mid_cursor)
            if idx < leave_cursor and isinstance(ev, (AreaEnteredEvent, AreaLeftEvent))
        ]
        left_events = [
            ev for _, ev in EventQueue.iter_events_since(leave_cursor)
            if isinstance(ev, AreaLeftEvent)
        ]
        assert len(entered_events) == 1
        assert entered_events[0].event_type is EventType.AREA_ENTERED
        assert entered_events[0].area_id == "tavern"
        assert entered_events[0].environment_kind == "indoor"
        assert intra_events == []
        assert len(left_events) == 1
        assert left_events[0].event_type is EventType.AREA_LEFT
        assert left_events[0].area_id == "tavern"

        # Per-seat projection: controller sees transition, blind bystander does not!
        from dnd.player.projection import NO_BODIES_STEP, NativeKeys
        from dnd.player.static_sent import StaticSent

        ctrl_audience = PlayerAudience(controlled=(hero.uuid,), observers=(hero.uuid,), revision=0)
        blind_audience = PlayerAudience(controlled=(bystander_uuid,), observers=(bystander_uuid,), revision=0)
        keys = NativeKeys(versions={}, lineages={})

        fact_ctrl = _project_fact(
            entered_events[0], ctrl_audience, {}, None, (), set(), set(), set(), None, keys,
            NO_BODIES_STEP, StaticSent(), StaticSent(), None, None,
        )
        assert isinstance(fact_ctrl, AreaTransitionFact)
        assert fact_ctrl.transition == "entered"
        assert fact_ctrl.area_id == "tavern"
        assert fact_ctrl.previous_position == (0, 0, 0)

        fact_blind = _project_fact(
            entered_events[0], blind_audience, {}, None, (), set(), set(), set(), None, keys,
            NO_BODIES_STEP, StaticSent(), StaticSent(), None, None,
        )
        assert fact_blind is None

        # Reduction folds structure.areas, atmosphere, and area_transitions cleanly!
        init = PlayerInitialization(
            generation=uuid4(),
            observer_uuid=hero.uuid,
            world=PlayerWorld(
                battlefield_id="battlefield.area_move_test",
                battlefield_name="Area Move Test",
                bounds=(0, 0, 4, 0),
                width=5,
                height=1,
                atmosphere=built["atmosphere"],
            ),
            nodes=(PlayerNode(occurrence=0, phase=EventPhase.COMPLETION, fact=fact_ctrl),),
            version_rows=VersionRows(occurrences=(0,), lineages=(0,)),
            end_cursor=1,
            world_updates=(),
            audience=ctrl_audience,
            structure=StructureRows(regions=built["regions"]),
        )
        state = reduce_initialization(init, structure=True)
        assert state.atmosphere == built["atmosphere"]
        assert "tavern" in state.structure.areas
        assert state.area_transitions == (fact_ctrl,)
        assert state.actor_areas[hero.uuid] == ("tavern",)

        fact_left = _project_fact(
            left_events[0], ctrl_audience, {}, None, (), set(), set(), set(), None, keys,
            NO_BODIES_STEP, StaticSent(), StaticSent(), None, None,
        )
        assert isinstance(fact_left, AreaTransitionFact)
        apply_player_fact(state, fact_left, composed_values(init.sensory_rows))
        assert hero.uuid not in state.actor_areas
        assert len(state.area_transitions) == 2
    finally:
        reset_engine_runtime()
