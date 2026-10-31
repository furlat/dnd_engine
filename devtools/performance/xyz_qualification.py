"""Interleaved XYZ/base samples (default 9); each lane's median delta in ms and %.

This joins the existing native, content, Gallery and kernel fixtures without
redefining their measured spans. A metric counts as slower when its median delta
is larger than both its own base spread and 5%; every lane runs and all samples
are kept. `--base-only` records base medians. Imports, operation timings, CPU and
drain remain distinct.
"""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

from devtools.performance.recovery_timing import add_ai_workload, cases as gallery_cases

ROOT = Path(__file__).resolve().parents[2]
GALLERY_WRAPPER = Path(__file__).with_name('xyz_gallery_timing.py')
KERNEL_WRAPPER = Path(__file__).with_name('xyz_kernel_timing.py')
NATIVE = ('traps', 'objects_plain', 'objects_hidden')
KERNEL_MAPS = ('crypt', 'gallery', 'open_floor', 'workshop', 'buildings', 'exercise')
KERNEL = (tuple(f'{kind}.{name}' for kind in ('sight', 'effect') for name in KERNEL_MAPS) + ('door.exercise',)
          + tuple(f'flight.{feet}' for feet in (30, 60, 120)) + ('light.crypt', 'light.buildings')
          + tuple(f'spell.{wall}.{name}' for wall in ('stone', 'force', 'fire') for name in ('crypt', 'exercise')))
CONTENT = ('sparse', 'visible-100', 'remote-100')
GALLERY = tuple(gallery_cases(ROOT))
CASES = (tuple('native.'+c for c in NATIVE) + tuple('content.'+c for c in CONTENT) + tuple('gallery.'+c for c in GALLERY)
         + tuple('kernel.'+c for c in KERNEL))
# Workload differences accepted only so the lane's timing is still compared: the same actions, with exactly these
# fields different (a dotted name is one count inside a field). Their causes are not isolated (not touch, not the
# carried torch's height) and are open in the status doc; any other difference still stops the lane.
ACCEPTED_WORKLOAD_DIFFERENCES = {
    'gallery.turn_start': frozenset({'event_versions'}),
    'gallery.room_reentry': frozenset({'event_versions', 'completed_facts.sensory_update'}),
    # One AI creature walks an equal-length route to the next end cell; four others see it at other steps (+8 updates).
    'gallery.round_step_zones': frozenset({'event_versions'}),
    # No cell changes level when a dying carrier's torch goes out, so it is published as a light-source change.
    'gallery.chain_lightning': frozenset({'completed_facts.spatial_light_changed',
                                          'completed_facts.spatial_light_sources_changed'}),
}


def workload_differences(base, new) -> set[str]:
    """The fields, or counts inside a field, in which two workloads of the same operations differ."""
    if len(base) != len(new) or any(kind_b != kind_n for (kind_b, _), (kind_n, _) in zip(base, new)):
        return {'operations'}
    differences = set()
    for (_, before), (_, after) in zip(base, new):
        for key in set(before) | set(after):
            first, second = before.get(key), after.get(key)
            if first == second:
                continue
            if isinstance(first, dict) and isinstance(second, dict):
                differences |= {f'{key}.{sub}' for sub in set(first) | set(second) if first.get(sub) != second.get(sub)}
            else:
                differences.add(key)
    return differences


# Lanes whose work a decided change alters: both workloads are recorded and timing is still compared.
DECIDED_WORKLOAD_CHANGES = {'gallery.choices_fighter': 'C7', 'gallery.choices_caster': 'C7',
                            'gallery.fireball': 'C2', 'gallery.spirit_guardians_walk': 'C2',
                            **{'kernel.'+c: 'C2 (low props)' for c in KERNEL
                               if c.split('.')[0] in ('sight', 'effect', 'spell') and c.endswith('crypt')
                               or c.split('.')[-1] in ('gallery', 'open_floor', 'workshop')},
                            **{'kernel.'+c: 'C1/C2 (walls at the crossing height, low props)' for c in KERNEL
                               if c.split('.')[-1] in ('buildings', 'exercise') and not c.startswith('light.')},
                            **{'kernel.'+c: 'C1 and the flight rule (M3)' for c in KERNEL if c.startswith('flight.')}}


def lane_parts(case):
    head, *settings = case.split('@')
    family, name = head.split('.', 1)
    seats, ai = settings or ('faction', 'on')
    return family, name, seats, ai


def metrics(case, data):
    family, name, _, _ = lane_parts(case)
    result = {}
    if family == 'native':
        row = data['result']['traps/six/400'] if name == 'traps' else data
        result.update((key, value) for key, value in row.items()
                      if key not in ('logging', 'remembered', 'perceived', 'whole'))
        logging = row['logging']
        result['setup_ms'] = logging['setup_ms_excluded']
        for operation, values in logging['operations'].items():
            result[f'{operation}/logged_total_ms'] = values['logged_total_ms']
        if name == 'traps':
            result.update(('whole/'+key, value) for key, value in data['elapsed'].items())
        else:
            result.update(('whole/'+key, value) for key, value in data.get('whole', {}).items())
    elif family == 'kernel':
        result.update(data['metrics'])
        result.update(('whole/'+key, value) for key, value in data['whole'].items())
    elif family == 'content':
        for phase in ('startup', 'setup', 'log_finish_and_drain', 'whole_fixture'):
            result.update((phase+'/'+key, value) for key, value in data[phase].items())
        for index, operation in enumerate(data['operations']):
            result.update((f'{index}:{operation["kind"]}/{key}', value)
                          for key, value in operation['total'].items())
    else:
        for key in ('startup_ms', 'setup_ms'):
            result[key] = data[key]
        for index, operation in enumerate(data['operations'] if name != 'long_game' else ()):
            if 'total_ms' not in operation:
                continue
            result.update((f'{index}:{operation["kind"]}/{key}', operation[key])
                          for key in ('total_ms', 'wrapper_wall_ms', 'wrapper_process_cpu_ms', 'wrapper_main_cpu_ms')
                          if key in operation)
        if name in ('ai_decision', 'long_game'):
            operations = [op for op in data['operations'] if 'total_ms' in op]
            for metric in ('total_ms', 'wrapper_wall_ms', 'wrapper_process_cpu_ms', 'wrapper_main_cpu_ms'):
                if all(metric in op for op in operations):
                    result['complete_turn/'+metric] = sum(op[metric] for op in operations)
            if name == 'long_game':
                for kind in dict.fromkeys(op['kind'] for op in operations):
                    values = [op['total_ms'] for op in operations if op['kind'] == kind]
                    result['grouped/'+kind+'/mean_total_ms'] = sum(values)/len(values)
        result.update(('whole/'+key, value) for key, value in data.get('whole', {}).items())
    return {case+'/'+key: value for key, value in result.items()}


def workload(case, data):
    family, name, seats, ai = lane_parts(case)
    if family == 'native':
        row = data['result']['traps/six/400'] if name == 'traps' else data
        assert row['logging']['complete'] and not row['logging']['failure']
        return {key: row[key] for key in ('remembered', 'perceived') if key in row}
    assert data['status'] == 'passed', data
    if family == 'kernel':
        return data['workload']
    assert data['game_log']['complete'], data['game_log']
    if family == 'gallery' and name.startswith('choices_'):
        assert tuple(op['kind'] for op in data['operations'] if 'total_ms' in op) == (
            'choices_miss', 'choices_hit', 'preview', 'command'), 'Choices did not exercise the complete command flow'
    operations = data['operations']
    return [(op['kind'], {key: op[key] for key in (
        'semantic_signature', 'event_versions', 'completed_facts', 'outcome',
        'deaths', 'damaged', 'arrived', 'departed', 'actor', 'turn_already_started',
        'logged_workload', 'rows', 'target_rows', 'can_confirm', 'measured_behavior', 'choice_workload',
        'behavior', 'round', 'request', 'error', 'human_turns', 'expected_turns', 'stop')
        if key in op}) for op in operations]


def sample(source, case, output, label, index):
    family, name, seats, ai = lane_parts(case)
    stem = f'{case}-{label}-{index}'
    path = output / (stem+'.json')
    environment = dict(os.environ, PYTHONPATH=str(source), PYTHONHASHSEED='0',
                       DND_GAME_LOG_DIRECTORY=str(output/'logs'/stem))
    if family == 'native' and name == 'traps':
        command = [sys.executable, '-m', 'devtools.performance.logging_cost', '--case', 'traps', '--output', str(path)]
    elif family == 'native':
        program = ('from devtools.performance.hidden_objects_timing import sample, bootstrap_content_system, SERVER_CONTENT_SYSTEM_RUNTIME; '
            'import json,sys,time; from pathlib import Path; SERVER_CONTENT_SYSTEM_RUNTIME.install(bootstrap_content_system()); '
            'wall,cpu,main=time.perf_counter_ns(),time.process_time_ns(),time.thread_time_ns(); '
            f"row=sample(200, {name == 'objects_hidden'}, 'six', 0, log_native=True); "
            "row['whole']={'wall_ms':(time.perf_counter_ns()-wall)/1e6,'process_cpu_ms':(time.process_time_ns()-cpu)/1e6,"
            "'main_thread_cpu_ms':(time.thread_time_ns()-main)/1e6}; Path(sys.argv[1]).write_text(json.dumps(row))")
        command = [sys.executable, '-c', program, str(path)]
    elif family == 'kernel':
        command = [sys.executable, str(KERNEL_WRAPPER), '--case', name, '--output', str(path)]
    elif family == 'content':
        command = [sys.executable, '-m', 'devtools.performance.triskelion_content', '--sample', '--case', name, '--output', str(path)]
    else:
        command = [sys.executable, str(GALLERY_WRAPPER), '--case', name, '--mode', 'ordinary',
                   '--seats', seats, '--ai-side', ai, '--name', output.name+'-'+stem]
    with (output/(stem+'.log')).open('w') as log:
        completed = subprocess.run(command, cwd=source, env=environment, stdout=log, stderr=log)
    if family == 'gallery':
        origin = source/'.runtime/single-pass/gallery_crowd'/(output.name+'-'+stem+'.json')
        if origin.exists():
            path.write_bytes(origin.read_bytes())
    if completed.returncode:
        raise RuntimeError(f'{stem} failed; see {output/(stem+".log")}')
    data = json.loads(path.read_text())
    if family == 'gallery' and name.startswith('choices_'):
        # Inspect the full menu in a separate seeded process. Its serialization
        # and verification must not enter either request or whole-fixture cost.
        audit_path = output / f'{case}-{label}-menu.json'
        if not audit_path.exists():
            audit_name = output.name + f'-{case}-{label}-menu'
            audit_command = [sys.executable, str(GALLERY_WRAPPER), '--case', name, '--mode', 'counts',
                             '--seats', seats, '--ai-side', ai, '--name', audit_name, '--audit-choices']
            audit_environment = dict(environment, DND_GAME_LOG_DIRECTORY=str(output/'logs'/audit_name))
            with audit_path.with_suffix('.log').open('w') as log:
                audited = subprocess.run(audit_command, cwd=source, env=audit_environment, stdout=log, stderr=log)
            if audited.returncode:
                raise RuntimeError(f'{case}: menu audit failed; see {audit_path.with_suffix(".log")}')
            audit_path.write_bytes((source/'.runtime/single-pass/gallery_crowd'/(audit_name+'.json')).read_bytes())
        audit = json.loads(audit_path.read_text())
        assert audit['status'] == 'passed' and audit['game_log']['complete']
        assert data['operations'][0]['target_rows'] == audit['operations'][0]['target_rows']
        data['operations'][0]['choice_workload'] = audit['operations'][0]['choice_workload']
        path.write_text(json.dumps(data, indent=2)+'\n')
    if family == 'gallery' and name == 'ai_decision':
        add_ai_workload(data, Path(data['game_log']['path']))
        path.write_text(json.dumps(data, indent=2)+'\n')
    workload(case, data)
    print(stem, 'recorded', flush=True)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', action='append', choices=CASES)
    parser.add_argument('--samples', type=int, default=9)
    parser.add_argument('--seats', nargs='+', choices=('faction', 'character'), default=['faction', 'character'])
    parser.add_argument('--ai-side', nargs='+', choices=('off', 'on'), default=['off', 'on'])
    parser.add_argument('--base-only', action='store_true')
    args = parser.parse_args()
    if not args.base_only and args.source is None:
        parser.error('--source is required for paired measurements')
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'base': str(args.base.resolve()), 'source': str(args.source.resolve()) if args.source else None,
              'samples': [], 'comparisons': {}, 'workload_changes': {}}
    lanes = []
    for case in args.case or CASES:
        if not case.startswith('gallery.'):
            lanes.append(case)
            continue
        for seats in args.seats:
            for ai in args.ai_side:
                if case == 'gallery.ai_decision' and ai == 'off':
                    print(f'{case}/{seats}/off: N/A (AI disabled)', flush=True)
                    continue
                lanes.append(case if (seats, ai) == ('faction', 'on') else f'{case}@{seats}@{ai}')
    slower = {}
    for case in lanes:
        selected = {'base': [], 'new': []}
        for index in range(args.samples):
            labels = ('base',) if args.base_only else (('base', 'new') if index % 2 == 0 else ('new', 'base'))
            for label in labels:
                source = (args.base if label == 'base' else args.source).resolve()
                data = sample(source, case, args.output, label, index)
                selected[label].append(data)
                report['samples'].append(dict(case=case, tree=label, sample=index, data=data))
                (args.output/'raw.json').write_text(json.dumps(report['samples'], indent=2)+'\n')
        base, new = ([metrics(case, row) for row in selected[label]] for label in ('base', 'new'))
        work = workload(case, selected['base'][0])
        assert all(workload(case, row) == work for row in selected['base']), f'{case}: unstable base workload'
        assert all(set(row) == set(base[0]) for row in base+new), f'{case}: changed metric coverage'
        changed = [found for found in (workload(case, row) for row in selected['new']) if found != work]
        if changed:
            lane = case.split('@')[0]
            decision = DECIDED_WORKLOAD_CHANGES.get(lane)
            accepted = ACCEPTED_WORKLOAD_DIFFERENCES.get(lane)
            if decision is None and accepted is not None and all(
                    workload_differences(work, found) <= accepted for found in changed):
                decision = 'accepted: ' + ', '.join(sorted(accepted)) + ' (cause open)'
            if decision is None:
                raise AssertionError(f'{case}: changed semantic workload')
            report['workload_changes'][case] = dict(decision=decision, base=work, new=changed[0])
        for key in base[0]:
            before = [row[key] for row in base]
            middle, spread = median(before), max(before)-min(before)
            row: dict[str, object] = dict(base=before, base_median=middle, base_spread=spread)
            if new:
                after = [r[key] for r in new]
                delta = median(after)-middle
                percent = 100*delta/middle if middle else 0.0
                is_slower = delta > spread and delta > 0.05*middle
                row.update(new=after, delta_ms=delta, delta_pct=percent, slower=is_slower)
                if is_slower:
                    slower[key] = (round(delta, 3), round(percent, 1))
            report['comparisons'][key] = row
        (args.output/'summary.json').write_text(json.dumps(
            {key: report[key] for key in ('base', 'source', 'comparisons', 'workload_changes')}, indent=2)+'\n')
        print(json.dumps({'case': case, 'slower': {k: v for k, v in slower.items() if k.startswith(case+'/')}}),
              flush=True)
    if slower:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
