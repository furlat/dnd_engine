"""Use the original Gallery operation span for paired wall/process/main CPU.

Run this file with cwd/PYTHONPATH pointing at the measured source tree. The
identity stream and wrapper span match the first M4/M5 CPU samples.
"""
import random
import json
import cProfile
import sys
import uuid
from pathlib import Path
from time import perf_counter_ns, process_time_ns, thread_time_ns

sys.path.insert(0, str(Path.cwd()))
AUDIT_CHOICES = '--audit-choices' in sys.argv
if AUDIT_CHOICES:
    sys.argv.remove('--audit-choices')
generator = random.Random(20261028)
uuid.uuid4 = lambda: uuid.UUID(int=generator.getrandbits(128), version=4)

from devtools.performance import gallery_crowd as gallery

original = gallery.Measurement._run
original_report = gallery.Measurement.report
original_request = gallery.measured_request
original_setup = gallery.prepare_world
setup_profiler = None


def profile_rows(profiler):
    profiler.create_stats()
    return [{'file': file, 'line': line, 'function': name, 'calls': calls,
             'self_ms': own * 1000, 'inclusive_ms': total * 1000}
            for (file, line, name), (_, calls, own, total, _) in profiler.stats.items()]


def profiled_setup(*args):
    global setup_profiler
    setup_profiler = cProfile.Profile()
    return setup_profiler.runcall(original_setup, *args)


def choices_workload(value):
    """Menu targets outside the timed request; normalize only the XY/XYZ wire shape.

    Only Jump/flying paths changed deliberately from sampled air cells to
    supported endpoints. Walking paths, safety flags and costs remain compared.
    """
    positions = [p if len(p) == 3 else [*p, 0] for p in value['positions']]
    actions = [row for family in ('self_actions', 'entity_actions', 'position_actions', 'object_actions')
               for row in value[family]]
    def transfer(action):
        return action['behavior_id'] == 'action.jump' or (action['behavior_id'] == 'action.move' and any(
            f['key'] == 'movement' and f['value'] == 'flying' for f in action['variant_facets']))

    transfer_pools = ({a['target_set'] for a in actions if transfer(a)}
                      - {a['target_set'] for a in actions if not transfer(a)})
    pools = []
    for pool_index, pool in enumerate(value['target_sets']):
        targets = []
        for target in pool:
            row = {key: item for key, item in target.items() if key != 'index'}
            if 'position' in target:
                row['position'] = positions[target['position']]
            if 'subject' in target:
                subject = value['subjects'][target['subject']]
                row['subject'] = [subject['kind'], subject['name']]
            for key in ('path', 'safe_path'):
                if key in row:
                    row[key] = [positions[index] for index in row[key]]
            for key in ('opportunity_attack_exposures', 'safe_path_opportunity_attack_exposures'):
                if key in row:
                    row[key] = [{**exposure, 'from_position': positions[exposure['from_position']],
                                 'to_position': positions[exposure['to_position']]} for exposure in row[key]]
            if pool_index in transfer_pools:
                for key in ('path', 'safe_path', 'opportunity_attack_exposures', 'safe_path_opportunity_attack_exposures'):
                    row.pop(key, None)
            targets.append(row)
        pools.append(targets)
    return {'pools': pools, 'actions': [
        {key: row[key] for key in ('behavior_id', 'cast_at_level', 'can_afford', 'target_set',
            'availability_status', 'cost_type', 'cost_amount', 'costs', 'conditional_costs',
            'restricted_action_budget', 'variant_facets', 'target_type', 'position_selection',
            'num_projectiles', 'allow_same_target', 'allocation_completion', 'item_charge_cost',
            'item_stack_count', 'requires_concentration')}
        for row in actions]}


def measured_request(driver, mode, kind, request):
    response, row = original_request(driver, mode, kind, request)
    if kind == 'choices_miss':
        row['choice_workload'] = choices_workload(response.choices.model_dump(mode='json'))
    return response, row


def measured(self, operation):
    wall, cpu, thread = perf_counter_ns(), process_time_ns(), thread_time_ns()
    try:
        return original(self, operation)
    finally:
        self.query_cpu = {'wrapper_wall_ms': (perf_counter_ns()-wall)/1e6,
            'wrapper_process_cpu_ms': (process_time_ns()-cpu)/1e6,
            'wrapper_main_cpu_ms': (thread_time_ns()-thread)/1e6}


def report(self):
    result = {**original_report(self), **self.query_cpu}
    if self.profiler is not None:
        result['profile_functions'] = profile_rows(self.profiler)
    return result


gallery.Measurement._run = measured
gallery.Measurement.report = report
if AUDIT_CHOICES:
    gallery.measured_request = measured_request
if '--mode' in sys.argv and sys.argv[sys.argv.index('--mode')+1] == 'profile':
    gallery.prepare_world = profiled_setup

if __name__ == '__main__':
    wall, cpu, main = perf_counter_ns(), process_time_ns(), thread_time_ns()
    gallery.entry()
    whole = {'wall_ms': (perf_counter_ns()-wall)/1e6,
             'process_cpu_ms': (process_time_ns()-cpu)/1e6,
             'main_thread_cpu_ms': (thread_time_ns()-main)/1e6}
    name = sys.argv[sys.argv.index('--name')+1]
    path = gallery.OUTPUT/(name+'.json')
    data = json.loads(path.read_text())
    data['whole'] = whole
    if setup_profiler is not None:
        data['setup_profile'] = profile_rows(setup_profiler)
    path.write_text(json.dumps(data, indent=2)+'\n')
