"""Serve the handoff catalogue and its read-only source JSON feeds."""
import argparse
import json
import os
import re
from urllib.parse import parse_qs, urlsplit, unquote
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'agent_docs'


class CatalogueHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / 'handoffs'), **kwargs)

    def translate_path(self, path):
        resource = path.split('?', 1)[0]
        if resource in ('/asset_semantics/props.json', '/asset_semantics/quality.json', '/asset_semantics/ground_transitions.json', '/asset_semantics/prop_counterpart_audit.json'):
            return str(ROOT / resource.lstrip('/'))
        if resource in ('/ground-contact-sheets', '/ground-contact-sheets/'):
            return str(ROOT / 'asset_semantics/ground_contact_sheets')
        if resource.startswith('/ground-contact-sheets/'):
            name = unquote(resource[len('/ground-contact-sheets/'):])
            folder = ROOT / 'asset_semantics/ground_contact_sheets'
            allowed = {'README.md', 'index.json'} | {p.name for p in folder.glob('*.png')}
            if name in allowed and '/' not in name and '\\' not in name:
                return str(folder / name)
            return str(ROOT / '_unavailable_ground_evidence')
        if resource == '/prop-audit-example':
            try:
                query = parse_qs(urlsplit(path).query)
                audit = json.loads((ROOT / 'asset_semantics/prop_counterpart_audit.json').read_text())
                entry = next(r for r in audit['entries'] if r['library_id'] == query['record'][0])
                index = int(query['sample'][0])
                if index < 0:
                    raise ValueError('Negative evidence index')
                raw = entry['source_evidence'][index]
                if os.name == 'nt':
                    raw = re.sub(r'^/mnt/([a-z])/', lambda m: m[1].upper()+':/', raw)
                elif re.match(r'^[A-Za-z]:[\\/]', raw):
                    raw = '/mnt/'+raw[0].lower()+'/'+raw[3:].replace('\\', '/')
                image = Path(raw)
                if image.is_absolute() and image.suffix.lower() in {'.png', '.webp', '.jpg', '.jpeg'} and image.is_file():
                    return str(image)
            except (OSError, ValueError, KeyError, IndexError, StopIteration, TypeError):
                pass
            return str(ROOT / '_unavailable_prop_audit_evidence')
        if resource == '/ground-example':
            # Only exact image samples declared by the ground study are exposed.
            # No path supplied by an HTTP caller is ever opened.
            try:
                query = parse_qs(urlsplit(path).query)
                study = json.loads((ROOT / 'asset_semantics/ground_transitions.json').read_text())
                piece = next(p for p in study['pieces'] if p['id'] == query['piece'][0])
                index = int(query['sample'][0])
                if index < 0:
                    raise ValueError('Negative sample index')
                raw = piece['samples'][index]['path']
                if os.name == 'nt':
                    raw = re.sub(r'^/mnt/([a-z])/', lambda m: m[1].upper()+':/', raw)
                elif re.match(r'^[A-Za-z]:[\\/]', raw):
                    raw = '/mnt/'+raw[0].lower()+'/'+raw[3:].replace('\\', '/')
                sample = Path(raw)
                if sample.is_absolute() and sample.suffix.lower() in {'.png', '.webp', '.jpg', '.jpeg'} and sample.is_file():
                    return str(sample)
            except (OSError, ValueError, KeyError, IndexError, StopIteration, TypeError):
                pass
            return str(ROOT / '_unavailable_ground_evidence')
        return super().translate_path(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8798)
    args = parser.parse_args()
    print(f'http://localhost:{args.port}/TERRAIN_CONTENT_INDEX_2026-10-31.html', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), CatalogueHandler).serve_forever()
