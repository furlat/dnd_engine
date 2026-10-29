"""Existing Monty bridge with independent SDK frame recording for XYZ acceptance.

Run with Monty's installed SDK environment. One configured seat per process;
the player agent chooses its own actions through the existing MCP interface.
"""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

from monty_sandbox import app, player


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recording', type=Path, required=True)
    args, remaining = parser.parse_known_args()
    args.recording.mkdir(parents=True, exist_ok=False)
    consume = player.consume_record

    def recorded(owner, packet, raw, observe=player.ignore):
        consume(owner, packet, raw, observe)
        sequence = packet['cursor']['sequence']
        path = args.recording / f'{sequence:06}.json'
        if path.exists():
            assert path.read_bytes() == raw, 'Reattached frame changed'
        else:
            path.write_bytes(raw)
        (args.recording / 'result.json').write_text(json.dumps({
            'records': sequence + 1, 'final_cursor': packet['cursor'],
            'driver': 'independent Monty agent; tactics in operator journal',
        }, indent=2)+'\n')

    sys.argv = [sys.argv[0], *remaining]
    with patch.object(player, 'consume_record', recorded):
        app.main()


if __name__ == '__main__':
    main()
