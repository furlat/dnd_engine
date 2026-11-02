"""The structure feed (the complete map, agent_docs/plans/STATIC_MAP_ENDPOINT_SCOPE_2026-11-02.md §8) is the renderer's.
The game's readers never take it: a seat's agents know what its creatures observed, not every door that opened
out of sight (the human: "the game and this feed are two separate things"). The reducer folds it only on request
(`structure=True`); the native AI never names it; Monty drops it from every record it retains
(monty_sandbox/tests/test_player.py)."""
import inspect
from pathlib import Path

import pytest

from dnd.player.reduction import reduce_initialization, reduce_operation

ROOT = Path(__file__).resolve().parents[2]
FEED_NAMES = ('structure_changes', 'StructureStore', 'StructureRows', 'StructureChange', 'StructureObject',
              'StructureTile', 'structure=True', '.structure.', 'dnd.player.structure')


@pytest.mark.parametrize('folder', ('dnd/ai', 'monty_sandbox'))
def test_agent_readers_never_name_the_structure_feed(folder):
    paths = sorted(path for path in (ROOT / folder).rglob('*.py') if '.venv' not in path.parts)
    assert paths, folder
    # Monty's one drop point (`without_structure`) names the fields it removes; tests are no readers.
    found = [f'{path.relative_to(ROOT)}: {name}' for path in paths
             if path != ROOT / 'monty_sandbox/player.py' and 'tests' not in path.relative_to(ROOT).parts
             for name in FEED_NAMES if name in path.read_text(encoding='utf-8')]
    assert not found, found


def test_the_reducer_folds_the_structure_only_on_request():
    for function in (reduce_initialization, reduce_operation):
        assert inspect.signature(function).parameters['structure'].default is False
