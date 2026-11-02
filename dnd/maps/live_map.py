"""A map module loaded from a file path, fresh on every build, for live editing.

OPUS_MAP names a Python file. While it is set, battlefield.xyz_test_map builds
that file's map instead of the frozen document: every build (including Restart
Game) executes the file again, so edits to it take effect without restarting the
server. The module provides:

    TITLE: str
    SIZE: tuple[int, int]                 # width, height in cells (read at server start)
    DEPLOYMENT: dict[str, list[tuple]]    # zone id ('survey', 'statue') -> ordered cells
    def build(grid) -> tuple[dict[str, WorldPosition], dict[str, UUID], tuple[DisplayRegion, ...]]
                                          # places, objects by label, display regions
"""
import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType


def path() -> Path | None:
    value = os.environ.get('OPUS_MAP')
    return Path(value) if value else None


def load() -> ModuleType:
    source = path()
    if source is None:
        raise RuntimeError('OPUS_MAP is not set')
    # Helpers the map imports (dnd.maps.opus.*) are re-imported too.
    for name in [name for name in sys.modules if name.startswith('dnd.maps.opus')]:
        del sys.modules[name]
    spec = importlib.util.spec_from_file_location('opus_live_map', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
