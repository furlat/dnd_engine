"""Shared archive location, without importing native game records in the host."""
import os
from pathlib import Path
import subprocess


GAME_LOG_DIRECTORY = Path(os.environ.get('DND_GAME_LOG_DIRECTORY',
    str(Path(__file__).resolve().parents[1] / '.runtime' / 'game-logs')))


def game_code_revision() -> str:
    """Builds may supply their revision; source installs identify only their own checkout."""
    supplied = os.environ.get('DND_BUILD_REVISION')
    if supplied:
        return supplied
    source = Path(__file__).resolve().parents[1]
    if not (source / '.git').exists():
        return 'unknown'
    try:
        return subprocess.check_output(
            ['git', '-C', str(source), 'describe', '--always', '--dirty'],
            text=True, stderr=subprocess.DEVNULL, timeout=5).strip() or 'unknown'
    except (OSError, subprocess.SubprocessError):
        return 'unknown'
