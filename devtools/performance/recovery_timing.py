"""Stage timing matrix: fresh processes, paired trees interleaved per sample.

All raw Gallery reports are kept. ai_decision/off is undefined (no AI exists),
so that cell is explicitly N/A; turn_start covers both controller settings.
The two agreement checks are correctness cases outside the 31 timing cases.
"""

import argparse
import ast
from collections import Counter, deque
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import struct
import sys
import zlib


def cases(root):
    tree = ast.parse((root / 'devtools/performance/gallery_crowd.py').read_text())
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == 'CASES' for target in statement.targets):
            return [key.value for key in statement.value.keys if not key.value.startswith('agreement')]
    raise ValueError('Gallery CASES missing')


def summarize(report):
    values, signatures, incomparable = {}, {}, {}
    for row in report['samples']:
        operations = row['data'].get('operations', [])
        case = row['lane'].split('/')[0]
        kinds = tuple(op['kind'] for op in operations if 'total_ms' in op)
        signature = tuple((op['kind'], {key: op[key] for key in (
            'semantic_signature', 'event_versions', 'completed_facts', 'outcome',
            'deaths', 'damaged', 'arrived', 'departed', 'actor', 'turn_already_started',
            'logged_workload') if key in op})
            for op in operations if 'total_ms' in op)
        if row['data']['status'] != 'passed':
            continue
        if case != 'long_game':
            expected = signatures.setdefault(row['lane'], signature)
            if signature != expected:
                mismatch = {'tree': row['tree'], 'sample': row['sample'],
                    'expected': expected, 'actual': signature}
                incomparable.setdefault(row['lane'], []).append(mismatch)
                report['failures'].append({'lane': row['lane'], **mismatch,
                    'error': 'Operation coverage or semantic workload changed'})
        if case.startswith('choices_') and kinds != ('choices_miss', 'choices_hit', 'preview', 'command'):
            report['failures'].append({'lane': row['lane'], 'tree': row['tree'],
                'error': f'Choices lane did not exercise Preview and Command: {kinds}'})
        if case in ('long_game', 'ai_decision'):
            if case == 'ai_decision':
                values.setdefault(f'{row["lane"]}/turn_total/{row["tree"]}', []).append(
                    sum(op['total_ms'] for op in operations if 'total_ms' in op))
            for kind in dict.fromkeys(kinds):
                times = [op['total_ms'] for op in operations if op['kind'] == kind and 'total_ms' in op]
                key = f'{row["lane"]}/{kind}/{row["tree"]}'
                values.setdefault(key, []).append(sum(times) / len(times))
            for op in operations:
                if 'wall_ms' in op:
                    values.setdefault(f'{row["lane"]}/wall/{row["tree"]}', []).append(op['wall_ms'])
        else:
            for index, op in enumerate(operations):
                if 'total_ms' in op:
                    key = f'{row["lane"]}/{index}:{op["kind"]}/{row["tree"]}'
                    values.setdefault(key, []).append(op['total_ms'])
    report['summary'] = {key: {'median_ms': median(samples), 'spread_ms': max(samples) - min(samples),
        'samples': samples} for key, samples in values.items()}
    comparisons = {}
    if 'base' in report['roots']:
        for key in sorted({key.rsplit('/', 1)[0] for key in values}):
            lane = key.rsplit('/', 1)[0]
            if lane in incomparable:
                comparisons[key] = {'status': 'noncomparable_workload'}
                continue
            base = report['summary'].get(f'{key}/base')
            new = report['summary'].get(f'{key}/new')
            if base is None or new is None or min(len(base['samples']), len(new['samples'])) < 3:
                comparisons[key] = {'status': 'insufficient_samples'}
                continue
            fixed = report.get('fixed_allowances')
            if fixed is not None and key not in fixed:
                comparisons[key] = {'status': 'missing_fixed_allowance'}
                continue
            spread = fixed[key]['allowance_ms'] if fixed is not None else base['spread_ms']
            delta = new['median_ms'] - base['median_ms']
            comparisons[key] = {'status': 'regression' if delta > spread else 'passed',
                'base_median_ms': base['median_ms'], 'new_median_ms': new['median_ms'],
                'delta_ms': delta, 'allowed_spread_ms': spread,
                'base_samples': len(base['samples']), 'new_samples': len(new['samples'])}
    report['comparisons'] = comparisons
    report['workload_mismatches'] = incomparable
    report['comparison_rule'] = (
        'Exactly three interleaved samples per source; new median minus base median '
        'must not exceed the fixed pre-candidate allowance. '
        if report.get('fixed_allowances') is not None else
        'At least three successful samples per source; new median minus base median '
        'must not exceed the baseline max-minus-min spread. '
    ) + ('Candidate noise cannot enlarge its allowance. Operation coverage and supplied '
         'semantic signatures must match; mismatched workloads cannot pass. Failures remain separate.')
    report['timing_gate_passed'] = (bool(comparisons) and not report['failures']
        and all(row['status'] == 'passed' for row in comparisons.values()))


def add_ai_workload(data, path):
    """Compare actual AI targets/reactions after the measured process has exited."""
    batches = deque(maxlen=len(data['operations']))
    ended = False
    with path.open('rb') as source:
        if source.read(8) != b'DNDGAME\x01':
            raise ValueError('Unsupported timing evidence log')
        while prefix := source.read(4):
            length, = struct.unpack('!I', prefix)
            record = json.loads(zlib.decompress(source.read(length)))
            if record['kind'] == 'batch':
                batches.append(record)
            elif record['kind'] == 'gap':
                raise ValueError('Incomplete timing evidence log')
            elif record['kind'] == 'end':
                ended = record['complete']
    if not ended or len(batches) != len(data['operations']):
        raise ValueError('AI timing evidence is incomplete')
    for operation, batch in zip(data['operations'], batches):
        boundary = batch['boundary']
        if boundary['end_cursor'] - boundary['start_cursor'] != operation['event_versions']:
            raise ValueError('AI timing evidence does not match the measured operation')
        completed = Counter(version['event']['event_type'] for version in batch['versions']
            if version['event']['phase'] == 'completion' and not version['event'].get('canceled'))
        operation['logged_workload'] = {'completed_facts': dict(completed), 'actions': [
            {key: entry.get(key) for key in ('entry_type', 'source_name', 'target_name', 'success')}
            for _, entry in boundary['objective_logs']]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--base', type=Path)
    parser.add_argument('--source', type=Path, help='tree to measure (default: this checkout)')
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--allowances', type=Path, help='Immutable previously calibrated metric allowances')
    parser.add_argument('--case', action='append')
    parser.add_argument('--seats', nargs='+', default=['faction', 'character'])
    parser.add_argument('--ai-side', nargs='+', default=['off', 'on'])
    parser.add_argument('--turns', type=int, default=50)
    parser.add_argument('--identity-seed', type=int,
        help='optional identical UUID stream in both trees, fixing AI target tie-break order')
    args = parser.parse_args()
    if args.allowances is not None and args.rounds != 3:
        parser.error('Fixed-allowance qualification requires exactly three samples')
    root = args.source.resolve() if args.source else Path(__file__).resolve().parents[2]
    roots = {'new': root}
    if args.base:
        roots = {'base': args.base.resolve(), **roots}
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'roots': {label: str(path) for label, path in roots.items()}, 'identity_seed': args.identity_seed,
              'samples': [], 'not_applicable': [], 'failures': [], 'summary': {}}
    if args.allowances is not None:
        report['fixed_allowance_source'] = str(args.allowances.resolve())
        report['fixed_allowances'] = json.loads(args.allowances.read_text())
    for case in args.case or cases(root):
        for seats in args.seats:
            for ai in args.ai_side:
                lane = f'{case}/{seats}/{ai}'
                if case == 'ai_decision' and ai == 'off':
                    report['not_applicable'].append({'lane': lane, 'reason': 'No AI decision exists with AI disabled'})
                    continue
                for sample in range(args.rounds):
                    for label, source in list(roots.items())[::1 if sample % 2 == 0 else -1]:
                        stem = f'{args.output.name}-{label}-{case}-{seats}-{ai}-{sample}'
                        command = [sys.executable, '-m', 'devtools.performance.gallery_crowd',
                            '--case', case, '--seats', seats, '--ai-side', ai, '--mode', 'ordinary',
                            '--turns', str(args.turns), '--name', stem]
                        if args.identity_seed is not None:
                            # Install before engine imports, with a dedicated stream that
                            # cannot consume gameplay dice. This adds no transcript hook.
                            bootstrap = ('import random, runpy, uuid; '
                                f'generator = random.Random({args.identity_seed}); '
                                'uuid.uuid4 = lambda: uuid.UUID(int=generator.getrandbits(128), version=4); '
                                'runpy.run_module("devtools.performance.gallery_crowd", run_name="__main__")')
                            command = [sys.executable, '-c', bootstrap, *command[3:]]
                        env = dict(os.environ, PYTHONPATH=str(source), PYTHONHASHSEED='0',
                            DND_GAME_LOG_DIRECTORY=str(args.output.resolve() / 'logs' / stem))
                        provenance = source / '.source-revision'
                        if provenance.exists():
                            env['DND_BUILD_REVISION'] = provenance.read_text().strip()
                        result = subprocess.run(command, cwd=source, env=env, capture_output=True, text=True)
                        (args.output / f'{stem}.log').write_text(result.stdout + result.stderr)
                        raw = source / '.runtime/single-pass/gallery_crowd' / f'{stem}.json'
                        data = json.loads(raw.read_text()) if raw.exists() else {'status': 'missing_report'}
                        if case == 'ai_decision' and data['status'] == 'passed':
                            log_files = list(Path(env['DND_GAME_LOG_DIRECTORY']).glob('*/objective.dndlog'))
                            if len(log_files) != 1:
                                raise ValueError('AI timing requires one complete objective game log')
                            add_ai_workload(data, log_files[0])
                        row = {'lane': lane, 'tree': label, 'sample': sample, 'command': command,
                               'load': os.getloadavg(), 'returncode': result.returncode, 'data': data}
                        report['samples'].append(row)
                        if result.returncode or data['status'] != 'passed':
                            report['failures'].append({'lane': lane, 'tree': label, 'sample': sample,
                                'error': data.get('error', result.stderr[-1000:])})
                        print(f'{lane} {label} {sample}: {data["status"]}', flush=True)
                        (args.output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    summarize(report)
    (args.output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    if report['failures'] or (args.base and not report['timing_gate_passed']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
