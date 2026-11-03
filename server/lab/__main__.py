"""The lab sidecar (agent_docs/plans/LAB_SIDECAR_SCOPE_2026-11-02.md): one built map, answering JSON lines.

    OPUS_MAP=<map.py> python -m server.lab --battlefield battlefield.xyz_test_map [--export <path>]

Each line in is `{"id": n, "request": {"op": ...}}`; each line out is `{"id": n, "map": ..., "revision": r,
"request": {...}, "ok": true, "result": ...}` or the same with `"ok": false, "error": ...`. Engine output goes to stderr, so stdout carries replies only. `--export`
writes the map export once and exits.
"""
import argparse
import contextlib
import sys
from pathlib import Path

from pydantic import ValidationError

from server.lab.lab import Lab, answer, export, open_lab
from server.lab.model import Envelope, Reply


def serve(lab: Lab, line: str) -> Reply:
    """One request line's reply, naming the map, the accepted revision after it and the request: a line that is not
    a request, or a request the engine refuses, is an error."""
    loaded = f'{lab.world.battlefield_id}: {lab.world.battlefield_name}'
    try:
        envelope = Envelope.model_validate_json(line)
    except ValidationError as error:
        return Reply(id=None, map=loaded, build=lab.build, revision=lab.revision, ok=False, error=str(error))
    try:
        result = answer(lab, envelope.request)
        return Reply(id=envelope.id, map=loaded, build=lab.build, revision=lab.revision, request=envelope.request, ok=True, result=result)
    except Exception as error:
        return Reply(id=envelope.id, map=loaded, build=lab.build, revision=lab.revision, request=envelope.request, ok=False,
                     error=f'{type(error).__name__}: {error}')


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog='python -m server.lab', description='The lab sidecar: one built map, answering JSON lines.')
    parser.add_argument('--battlefield', required=True, help='battlefield id (an opus map: battlefield.xyz_test_map '
                                                             'with OPUS_MAP set)')
    parser.add_argument('--export', type=Path, help='write the map export to this path and exit')
    args = parser.parse_args(argv)
    replies = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        lab = open_lab(args.battlefield)
        if args.export is not None:
            args.export.write_text(export(lab).model_dump_json(), encoding='utf-8')
            return
        for line in sys.stdin:
            if line.strip():
                replies.write(serve(lab, line).model_dump_json() + '\n')
                replies.flush()


if __name__ == '__main__':
    main()
