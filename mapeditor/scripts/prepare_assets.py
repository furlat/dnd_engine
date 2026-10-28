"""Copy the explicitly selected colour sheets intact; retain source crop/pivot data."""

import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
NDCLIENT = Path('/home/tommaso/Dev/NDClient')
GODOT = Path('/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot')
BRIDGES = Path('/mnt/c/Users/tommaso/Documents/assets/fantasy-unified-catalog/triskelion-environment-2026-10-23/production/entrance-bridges')
OUT = ROOT / 'public/media'
POSES = ('e', 's', 'w', 'n')
catalog = {}
copied = {}


def read(path):
    return json.loads(path.read_text())


def frame(record, pivot, scale=1):
    path = record['path']
    source = (NDCLIENT / '.media' / path.removeprefix('/media/') if path.startswith('/media/') else
              Path('/mnt/c/' + path[3:]) if path.startswith('C:/') else GODOT / 'assets' / path)
    if source not in copied:
        target = OUT / f'{len(copied):03d}-{source.name}'
        shutil.copy2(source, target)
        copied[source] = '/media/' + target.name
    return {'url': copied[source], 'rect': record['rect'], 'pivot': pivot, 'scale': scale}


def library(key, filename):
    data = read(NDCLIENT / 'authoring/environment/library' / filename)
    catalog[key] = {pose: [frame(sample['colour'], sample['pivot'], sample.get('scale', 1))]
                    for pose in POSES
                    for sample in [next(s for s in data['samples'] if s['source_view'] == pose and s['frame_index'] == 0)]}


def measured(key, filename):
    data = read(GODOT / 'assets/measured/environment' / filename)
    catalog[key] = {pose: [frame(data['frames_by_pose'][pose][0], data.get('pivots_by_pose', {}).get(pose, data['ground_pivot']))]
                    for pose in POSES}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    library('ground', 'fantasy.ground.a1.json')
    library('wall', 'fantasy.wall.f8.json')
    library('timber_stairs', 'generated-timber-stair-flight.json')
    measured('wood', 'triskelion/surfaces/triskelion.floor.red-wood-panelling-0.json')
    measured('spiral_stairs', 'triskelion/architecture/triskelion.stair_exit.spiral_up_2h.native_v1.json')
    stairs = read(GODOT / 'assets/measured/environment/art/terrain.stairs.json')
    catalog['stone_stairs'] = {p: [frame({'path': f'art/media/environment/terrain/ground-g17-{p}.png', 'rect': [0, 0, 256, 256]}, stairs[f'terrain.stairs.{p}']['pivot'])] for p in POSES}
    measured('broad_stairs', 'triskelion/water-stairs/triskelion.auction114.flight.json')
    for key, name in [('window_frame', 'triskelion.window.outer46'), ('window_bars', 'triskelion.window97.bars'), ('window_glass', 'triskelion.window97.glass')]:
        measured(key, f'triskelion/windows/{name}.json')
    catalog['window'] = {p: catalog['window_frame'][p] + catalog['window_bars'][p] + catalog['window_glass'][p] for p in POSES}
    door = read(NDCLIENT / 'authoring/environment/banks/doors/indoor-door-shabby/outward.json')
    for name, index in [('door', 0), ('door_open', -1)]:
        catalog[name] = {p: [frame(door['frames_by_pose'][p][index], door['pivots_by_pose'][p], door['scale'])] for p in POSES}
    bridges = read(BRIDGES / 'manifest.json')
    for key, source_id in [('bridge_deck', 'timber-deck-0'), ('bridge_deck_alt', 'timber-deck-1'), ('bridge_bank', 'timber-abutment'), ('bridge_girders', 'timber-girders'), ('stone_bridge', 'stone-assembly-v5-bank-visible')]:
        asset = next(a for a in bridges['assets'] + bridges['runtime_registration_aliases'] if a['id'] == 'triskelion.entrance.' + source_id)
        catalog[key] = {p: [frame(record, record['pivot'], record.get('scale', 1))] for p, record in zip(POSES, asset['records'])}
    # Godot terrain.cliff: Ground G12, declared two-step cliff, pivot128/208.
    catalog['cliff'] = {p: [frame({'path': f'art/media/environment/terrain/ground-g12-{p}.png', 'rect': [0, 0, 256, 256]}, [128, 208])] for p in POSES}
    # Godot's matched stone D1/D2 pair supplies real corners; F9 is an F8 end post.
    for key, shape, source in [('wall', 'straight', 'd1'), ('wall_corner', 'corner', 'd2')]:
        measurements = read(GODOT / f'assets/measured/environment/art/stone.wall.{shape}.json')
        catalog[key] = {p: [frame({'path': f'art/media/environment/walls/static/wall-{source}-{p}.png',
                                 'rect': [0, 0, 256, 256]}, measurements[f'stone.wall.{shape}.{p}']['pivot'],
                                1.0078740157480317)] for p in POSES}
    (ROOT / 'public/catalog.json').write_text(json.dumps(catalog))
    (OUT / 'sources.json').write_text(json.dumps({v: str(k) for k, v in copied.items()}, indent=2))
    print(f'{len(catalog)} artwork entries, {len(copied)} intact source sheets copied ({sum(p.stat().st_size for p in OUT.glob("*.png")) / 1024**2:.1f} MiB)')


if __name__ == '__main__':
    main()
