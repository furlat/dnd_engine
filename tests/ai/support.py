"""Authored sessions for bounded AI gameplay tests, capturing every boundary."""

from dataclasses import dataclass

from dnd.ai.feedback import NativeAIDecisionOutcome
from dnd.ai.instrumentation import AIInstrumentation, BoundedAIInstrumentationSink
from dnd.ai.policies.basic import BASIC_POLICY_ID
from dnd.ai.runtime.controller import NativeAIController
from dnd.core.content.encounters import EncounterRecipe, RosterControllerKind
from dnd.encounter import EncounterState
from dnd.player.application import AudienceRuntime, capture_application_operation, initialize_audiences
from dnd.player.content_composition import UIContentManifest, ui_content_manifest
from dnd.player.session import Session, advance_controller, create_authored_session
from dnd.runtime_reset import reset_engine_runtime
from dnd.scenarios.encounter_catalog import encounter_recipe


@dataclass(frozen=True, slots=True)
class NativeAITestGame:
    session: Session
    catalog: UIContentManifest
    audiences: dict[str, AudienceRuntime]
    controllers: tuple[NativeAIController, ...]
    instrumentation_sinks: tuple[BoundedAIInstrumentationSink, ...]


@dataclass(frozen=True, slots=True)
class NativeAITestRun:
    decision_count: int
    terminal: bool
    stopped_on_status: str


def build_native_ai_test_game(encounter_id: str, *, maximum_decisions_per_turn: int = 32) -> NativeAITestGame:
    """Use the normal session composer with every authored side controlled by AI."""
    reset_engine_runtime()
    original = encounter_recipe(encounter_id)
    slots = tuple(slot.model_copy(update={
        'controller_defaults': slot.controller_defaults.model_copy(update={
            'controller': RosterControllerKind.AI, 'policy_id': BASIC_POLICY_ID,
            'member_overrides': ()})}) for slot in original.roster_slots)
    recipe = EncounterRecipe.create(encounter_id=original.encounter_id, title=original.title,
        roster_slots=slots, battlefield_id=original.battlefield_id, deployment=original.deployment,
        opening_policy=original.opening_policy, notable_positions=original.notable_positions, tags=original.tags)
    sinks = []

    def factory(**fields):
        sink = BoundedAIInstrumentationSink(maximum_timings=4096, maximum_events=2048)
        sinks.append(sink)
        return NativeAIController.create(**fields, instrumentation=AIInstrumentation(sink=sink),
            maximum_decisions_per_turn=maximum_decisions_per_turn)

    session = create_authored_session(recipe, ai_controller_factory=factory)
    catalog = ui_content_manifest()
    audiences, _ = initialize_audiences(session, catalog)
    return NativeAITestGame(session, catalog, audiences, session.ai_controllers, tuple(sinks))


def advance_native_ai_test_game(game: NativeAITestGame, *, maximum_decisions: int) -> NativeAITestRun:
    """Count actual policy resolutions; turn-start publication spends no decision."""
    if maximum_decisions < 1:
        raise ValueError('maximum_decisions must be positive')
    decisions = 0
    # A wholly incapacitated world may advance turns without making a decision.
    # Bound that distinct failure mode without reporting it as a decision count.
    for _ in range(maximum_decisions * 4 + 2 * len(game.session.game.entities)):
        encounter = game.session.encounter
        if encounter.state is EncounterState.ENDED:
            return NativeAITestRun(decisions, True, 'encounter_ended')
        controller = encounter.get_current_controller()
        feedback = controller.assignment.feedback
        previous_id = feedback[-1].decision_id if feedback else None
        operation = advance_controller(game.session)
        capture_application_operation(game.audiences, operation, game.catalog)
        feedback = controller.assignment.feedback
        if (feedback and feedback[-1].decision_id != previous_id
                and feedback[-1].outcome is not NativeAIDecisionOutcome.LIMIT_REACHED):
            decisions += 1
        if encounter.state is EncounterState.ENDED:
            return NativeAITestRun(decisions, True, 'encounter_ended')
        if decisions == maximum_decisions:
            return NativeAITestRun(decisions, False, 'decision_budget_exhausted')
    return NativeAITestRun(decisions, False, 'boundary_budget_exhausted')
