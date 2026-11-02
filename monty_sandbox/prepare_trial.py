"""Write private configs for a fresh trial using the existing acceptance fixture."""
import argparse
import json
from pathlib import Path
import secrets

from devtools.player_server_acceptance.fixtures import configuration
from dnd.content.characters.premades import CLERIC_PREMADE_ID
from dnd.core.content.encounters import (AuthoredCreatureRosterSource, EncounterDeploymentSpec,
    EncounterDeploymentZone, EncounterRecipe, EncounterRosterRecipe, PremadeCharacterRosterSource,
    RosterControllerKind, RosterSpellGrant)
from dnd.core.content.registration import get_content_declaration
from dnd.monsters.bestiary_content import BESTIARY_CREATURE_RECIPES_BY_ID
from dnd.player.audience import SeatAssignment
from dnd.scenarios.encounter_catalog import encounter_recipe
from dnd.spells.summoning import ConjureAnimals
from server.config import SeatCredential, ServerConfig


def summoner_duel_configuration(directory: Path, seed: int) -> ServerConfig:
    """Equal creator builds with an explicit encounter-only beast summon grant."""
    config = configuration('two_sides', directory)
    original = config.recipe
    slots = tuple(slot.model_copy(update={
        'controller_defaults': slot.controller_defaults.model_copy(update={'controller': RosterControllerKind.CODEX}),
        'roster': EncounterRosterRecipe.create(roster_id=slot.roster.roster_id, title=slot.roster.title,
            members=(slot.roster.members[0].model_copy(update={
                'display_name': slot.roster.title + ' summoner',
                'source': PremadeCharacterRosterSource(premade_id=CLERIC_PREMADE_ID),
                'scenario_setup_effects': (RosterSpellGrant(
                    spell_refs=(get_content_declaration(ConjureAnimals).ref,), caster_level=5),),
            }),)),
    }) for slot in original.roster_slots)
    deployment = EncounterDeploymentSpec.create(deployment_id='deployment.monty_summoners',
        title='Mirrored summoners', battlefield_id=original.battlefield_id, zones=(
            EncounterDeploymentZone(zone_id='amber', ordered_slots=((4, 7, 0),)),
            EncounterDeploymentZone(zone_id='blue', ordered_slots=((10, 7, 0),))))
    recipe = EncounterRecipe.create(encounter_id='encounter.monty_summoners', title='Monty summoner duel',
        battlefield_id=original.battlefield_id, deployment=deployment, roster_slots=slots,
        opening_policy=original.opening_policy)
    return config.model_copy(update={'game_id': 'monty-summoners', 'test_seed': seed, 'recipe': recipe,
        'assignments': tuple(SeatAssignment(row.seat_id, row.controlled[:1]) for row in config.assignments)})


def encounter_configuration(encounter_id: str, directory: Path, seed: int) -> ServerConfig:
    """An authored encounter as recorded: each human participant is a seat for an agent; every other slot keeps
    its own controller (native AI)."""
    recipe = encounter_recipe(encounter_id)
    seats = sorted({slot.controller_defaults.participant_name for slot in recipe.roster_slots
                    if slot.controller_defaults.controller is RosterControllerKind.HUMAN})
    return ServerConfig(game_id=encounter_id.removeprefix('encounter.'), encounter_id=encounter_id,
        credentials=tuple(SeatCredential(seat_id=seat, token=secrets.token_urlsafe(32)) for seat in seats),
        spool_directory=directory / 'spool', test_seed=seed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path('.runtime/monty-player-demo'))
    parser.add_argument('--game-port', type=int, default=18891)
    parser.add_argument('--seed', type=int, default=2)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--duel', action='store_true', help='One externally controlled skeleton on each side')
    mode.add_argument('--summoner-duel', action='store_true', help='Identical Codex clerics with a scenario Conjure Animals grant')
    mode.add_argument('--encounter', metavar='ID', help='An authored encounter: its human participants are agent seats')
    args = parser.parse_args()
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    config = (encounter_configuration(args.encounter, directory, args.seed) if args.encounter else
        summoner_duel_configuration(directory, args.seed) if args.summoner_duel else
        configuration('two_sides' if args.duel else 'human_vs_ai', directory).model_copy(update={
            'game_id': 'monty-trial', 'test_seed': args.seed}))
    if args.duel:
        original = config.recipe
        slots = tuple(slot.model_copy(update={'roster': EncounterRosterRecipe.create(
            roster_id=slot.roster.roster_id, title=slot.roster.title, members=(slot.roster.members[0].model_copy(update={
                'display_name': slot.roster.title + ' duelist',
                'source': AuthoredCreatureRosterSource(recipe=BESTIARY_CREATURE_RECIPES_BY_ID['skeleton'])}),))})
            for slot in original.roster_slots)
        recipe = EncounterRecipe.create(encounter_id=original.encounter_id, title='Monty agent duel',
            battlefield_id=original.battlefield_id, deployment=original.deployment, roster_slots=slots,
            opening_policy=original.opening_policy)
        config = config.model_copy(update={'recipe': recipe, 'assignments': tuple(
            SeatAssignment(row.seat_id, row.controlled[:1]) for row in config.assignments)})
    seats = {row.seat_id: {'url': f'http://127.0.0.1:{args.game_port}', 'credential': row.token}
        for row in config.credentials}
    for name, value in (('game.json', config.model_dump_json(indent=2)),
                        ('seats.json', json.dumps(seats, indent=2))):
        path = directory / name
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(value)
    print(f'Private trial configuration: {directory}')


if __name__ == '__main__':
    main()
