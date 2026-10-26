"""Copy the final external-seat prefix; reconnect retention owns its originals."""
import json
import logging
from pathlib import Path
from uuid import UUID

from server.recording import Recording


logger = logging.getLogger(__name__)


def write_manifest(path: Path, manifest: dict) -> None:
    pending = path.with_suffix('.json.partial')
    pending.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    pending.replace(path)


def archive_player_spools(recording: Recording, epoch: UUID, directory: Path) -> bool:
    """Called after native retirement, off the event loop. Copy failure is nonfatal."""
    destination = directory / str(epoch) / 'players'
    manifest = {'game_epoch': str(epoch), 'complete': False, 'audiences': {
        seat: {'file': spool.path.name, 'record_count': spool.record_count,
               'assigned_record_count': spool.assigned_count,
               'committed_bytes': spool.committed_bytes, 'copied': False}
        for seat, spool in recording.audiences.items()}}
    try:
        destination.mkdir(parents=True, exist_ok=False)
    except OSError:
        logger.exception('Cannot create player archive for game %s', epoch)
        return False
    status = destination / 'manifest.json'
    try:
        # A crash or disk failure during the copy leaves an explicitly incomplete archive.
        write_manifest(status, manifest)
        for seat, spool in recording.audiences.items():
            row = manifest['audiences'][seat]
            try:
                with spool.path.open('rb') as source, (destination / spool.path.name).open('xb') as target:
                    remaining = spool.committed_bytes
                    while remaining:
                        chunk = source.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise OSError('Committed player recording is truncated')
                        target.write(chunk)
                        remaining -= len(chunk)
                row['copied'] = True
            except OSError as error:
                row['error'] = str(error)
                logger.exception('Cannot archive player recording %s for game %s', seat, epoch)
        manifest['complete'] = all(row['copied'] and row['record_count'] == row['assigned_record_count']
            for row in manifest['audiences'].values())
        write_manifest(status, manifest)
    except OSError:
        logger.exception('Cannot finish player archive manifest for game %s', epoch)
        return False
    return manifest['complete']
