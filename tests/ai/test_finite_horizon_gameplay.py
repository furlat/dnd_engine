"""Real-engine regression for bounded non-damaging AI gameplay validation."""

from dnd.core.creature_types import DamageType
from dnd.core.modifiers import (
    ResistanceModifier,
    ResistanceStatus,
)
from tests.ai.support import (
    advance_native_ai_test_game,
    build_native_ai_test_game,
)
from dnd.core.values import Channel, Kind, add_modifier
from dnd.player.session import close_session
from dnd.runtime_reset import reset_engine_runtime


def test_non_damaging_match_respects_the_test_decision_budget() -> None:
    """A pathological game cannot make the AI validation test itself hang."""
    game = build_native_ai_test_game(
        "encounter.srd_goblinoid_warband",
    )
    try:
        initial_hit_points = {actor.uuid: actor.get_normal_hp() for actor in game.session.game.entities.values()}
        for actor in game.session.game.entities.values():
            for damage_type in DamageType:
                add_modifier(actor.health.damage_reduction, Channel.SELF_STATIC, Kind.RESISTANCE, ResistanceModifier(
                        source_entity_uuid=actor.uuid,
                        target_entity_uuid=actor.uuid,
                        name=f"Test immunity to {damage_type.value}",
                        value=ResistanceStatus.IMMUNITY,
                        damage_type=damage_type,
                    ))
        result = advance_native_ai_test_game(game, maximum_decisions=80)
        assert result.decision_count == 80
        assert result.terminal is False
        assert result.stopped_on_status == "decision_budget_exhausted"
        assert {actor.uuid: actor.get_normal_hp() for actor in game.session.game.entities.values()} == initial_hit_points
    finally:
        close_session(game.session)
        reset_engine_runtime()
