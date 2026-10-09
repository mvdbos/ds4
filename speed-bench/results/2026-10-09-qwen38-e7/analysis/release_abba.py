#!/usr/bin/env python3
"""CPU-only analysis of four completed E7 release workflows. Never runs models."""
import argparse
import hashlib
import json
import math
import pathlib
import re
import statistics

LABELS = ['A-initial', 'A-long-append', 'B-switch', 'A-return']
NAMES = ['release-abba-0-control', 'release-abba-1-candidate',
         'release-abba-2-candidate', 'release-abba-3-control']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path, arm):
    s = read(path/'summary.json')
    m = read(path/'candidate-command.json')
    require(s['status'] == 'complete', f'{path.name}: not complete')
    require(s['arm'] == m['arm'] == arm, 'Arm disagreement')
    require(s['server_sha256'] == m['server_sha256'], 'Binary pin disagreement')
    pin = m['held_candidate_source_manifest']
    require(m['expected_source_identity'] == pin['inputs' if arm == 'control' else 'outputs'], 'Source pins disagree')
    require(sha(path/'A-initial.request.json') == m['frozen_A_initial_sha256'], 'Frozen A input mismatch')
    require(sha(path/'B-switch.request.json') == m['frozen_B_initial_sha256'], 'Frozen B input mismatch')
    require([r['label'] for r in s['requests']] == LABELS, 'Expected exactly four workflow requests')
    rows = []
    for r in s['requests']:
        label = r['label']
        response = read(path/(label+'.response.json'))
        require(response['status'] == 'completed', 'Incomplete request')
        usage = response['usage']
        require(r['input_tokens'] == usage['input_tokens'] and r['cached_tokens'] == usage['input_tokens_details']['cached_tokens'], 'Usage/summary disagreement')
        require(0 <= r['cached_tokens'] <= r['input_tokens'], 'Invalid cached count')
        require(r['reported_evaluated'] == r['input_tokens']-r['cached_tokens'], 'Evaluated count disagreement')
        require(math.isfinite(r['seconds']) and r['seconds'] > 0, 'Invalid request wall')
        require(not r['eviction_lines'], 'Capacity eviction confounds workflow')
        logs = (path/(label+'.log.txt')).read_text()
        require('reason=disk-cache-full' not in logs, 'Capacity eviction in logs')
        saves = []
        for line in r['save_lines']:
            match = re.search(r'tokens=(\d+) trimmed=(\d+) reason=(\S+).*size=([\d.]+) MiB save=([\d.]+) ms', line)
            require(match is not None, 'Unparsed save log')
            saves.append({'tokens': int(match[1]), 'trimmed': int(match[2]), 'reason': match[3],
                          'reported_MiB': float(match[4]), 'save_ms_excluding_staging': float(match[5])})
        before = {f['file']: f['bytes'] for f in r['cache_before']['files']}
        after = {f['file']: f['bytes'] for f in r['cache_after']['files']}
        require(sum(before.values()) == r['cache_before']['bytes'] and sum(after.values()) == r['cache_after']['bytes'], 'Cache inventory byte sum mismatch')
        rows.append({'label': label, 'seconds': r['seconds'], 'first_useful_delta_seconds': r['first_useful_delta_seconds'],
                     'input_tokens': r['input_tokens'], 'cached_tokens': r['cached_tokens'],
                     'evaluated_tokens': r['reported_evaluated'], 'cache_source': r['decision']['cache_source'],
                     'saves': saves, 'save_count': len(saves),
                     'reported_save_ms_excluding_staging': sum(q['save_ms_excluding_staging'] for q in saves),
                     'reported_write_bytes_approx': sum(q['reported_MiB']*1024**2 for q in saves),
                     'new_file_bytes_exact': sum(n for name, n in after.items() if name not in before),
                     'inventory_net_bytes_exact': sum(after.values())-sum(before.values())})
    return {'name': path.name, 'arm': arm, 'binary_sha256': m['server_sha256'],
            'source_identity': m['expected_source_identity'], 'source_manifest': pin,
            'shader_sha256': m['shader_sha256'], 'frozen_A_initial_sha256': m['frozen_A_initial_sha256'],
            'frozen_B_initial_sha256': m['frozen_B_initial_sha256'],
            'protocol': {k: s[k] for k in ['interval_requested', 'interval_effective', 'chunk', 'ctx', 'kv_MiB', 'mtp']},
            'workflow_seconds': sum(q['seconds'] for q in rows), 'requests': rows,
            'checkpoint_gap_tokens': s['checkpoint_gap_tokens'],
            'save_ms_excluding_staging': sum(q['reported_save_ms_excluding_staging'] for q in rows),
            'write_bytes_approx': sum(q['reported_write_bytes_approx'] for q in rows),
            'new_file_bytes_exact': sum(q['new_file_bytes_exact'] for q in rows)}


def analyze(root):
    # Check every completion before parsing any timing: incomplete blocks never produce a comparison.
    for name in NAMES:
        require((root/name/'summary.json').is_file(), f'{name}: missing summary')
        require(read(root/name/'summary.json')['status'] == 'complete', f'{name}: not complete')
    runs = [load(root/name, 'control' if i in (0, 3) else 'candidate') for i, name in enumerate(NAMES)]
    for key in ['shader_sha256', 'frozen_A_initial_sha256', 'frozen_B_initial_sha256', 'protocol', 'source_manifest']:
        require(all(q[key] == runs[0][key] for q in runs), f'Mixed {key}')
    for arm in ('control', 'candidate'):
        require(len({q['binary_sha256'] for q in runs if q['arm'] == arm}) == 1, f'Mixed {arm} binaries')
    control = [q for q in runs if q['arm'] == 'control']
    candidate = [q for q in runs if q['arm'] == 'candidate']
    a = statistics.mean(q['workflow_seconds'] for q in control)
    b = statistics.mean(q['workflow_seconds'] for q in candidate)
    gm = lambda rs: math.exp(statistics.mean(math.log(q['workflow_seconds']) for q in rs))
    comparisons = []
    for i, label in enumerate(LABELS):
        ca = statistics.mean(q['requests'][i]['seconds'] for q in control)
        cb = statistics.mean(q['requests'][i]['seconds'] for q in candidate)
        comparisons.append({'label': label, 'control_mean_seconds': ca, 'candidate_mean_seconds': cb,
                            'candidate_wall_reduction_fraction': 1-cb/ca,
                            'control_cached_tokens': [q['requests'][i]['cached_tokens'] for q in control],
                            'candidate_cached_tokens': [q['requests'][i]['cached_tokens'] for q in candidate]})
    return {'schema': 1, 'campaign': 'release ABBA only', 'runs': runs,
            'whole_workflow': {'control_mean_seconds': a, 'candidate_mean_seconds': b,
                               'candidate_wall_reduction_fraction': 1-b/a,
                               'geomean_candidate_over_control_wall_ratio': gm(candidate)/gm(control),
                               'control_last_over_first_wall_ratio': control[1]['workflow_seconds']/control[0]['workflow_seconds'],
                               'candidate_last_over_first_wall_ratio': candidate[1]['workflow_seconds']/candidate[0]['workflow_seconds']},
            'per_request': comparisons,
            'save_costs': {'control_mean_new_file_bytes_exact': statistics.mean(q['new_file_bytes_exact'] for q in control),
                          'candidate_mean_new_file_bytes_exact': statistics.mean(q['new_file_bytes_exact'] for q in candidate),
                          'control_mean_write_bytes_approx': statistics.mean(q['write_bytes_approx'] for q in control),
                          'candidate_mean_write_bytes_approx': statistics.mean(q['write_bytes_approx'] for q in candidate),
                          'control_mean_save_ms_excluding_staging': statistics.mean(q['save_ms_excluding_staging'] for q in control),
                          'candidate_mean_save_ms_excluding_staging': statistics.mean(q['save_ms_excluding_staging'] for q in candidate)},
            'limits': ['One balanced ABBA block, two workflows per arm; no independent-block uncertainty estimate or CI.',
                       'Fixed initial A/B input hashes and source/shader policies match; each run retains its own sampled generated history.',
                       'Whole workflow sums all four client request walls, including checkpoint staging and saves; engine startup is excluded.',
                       'Save log timings exclude staging; rounded MiB are approximate logical per-write volume, not physical device bytes.',
                       'New-file and net inventory byte counts are exact directory observations, not total writes including replacement.',
                       'Cache-source/work avoidance evidence is not raw prefill/decode tokens-per-second improvement or generated-output equivalence.',
                       'Initial prototype pair, pure-text upstream smoke and release ABBA are separate campaigns.']}


def markdown(x):
    w = x['whole_workflow']
    out = ['# E7 release: one balanced ABBA workflow block', '',
           f"Mean complete four-request workflow: control {w['control_mean_seconds']:.3f}s, candidate {w['candidate_mean_seconds']:.3f}s; observed wall reduction {w['candidate_wall_reduction_fraction']:.2%}. No CI is inferred from this one block.", '',
           '| Order / arm | Whole workflow s | Return cached / evaluated | Checkpoint gap | Save count | Save ms, staging excluded | Approx write GiB | Exact new-file GiB |',
           '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for i, q in enumerate(x['runs']):
        r = q['requests'][-1]
        out.append(f"| {i} / {q['arm']} | {q['workflow_seconds']:.3f} | {r['cached_tokens']} / {r['evaluated_tokens']} | {q['checkpoint_gap_tokens']} | {sum(r['save_count'] for r in q['requests'])} | {q['save_ms_excluding_staging']:.1f} | {q['write_bytes_approx']/2**30:.3f} | {q['new_file_bytes_exact']/2**30:.3f} |")
    out += ['', '| Request | Control mean s | Candidate mean s | Wall reduction | Control cached tokens | Candidate cached tokens |', '| --- | --- | --- | --- | --- | --- |']
    for q in x['per_request']:
        out.append(f"| {q['label']} | {q['control_mean_seconds']:.3f} | {q['candidate_mean_seconds']:.3f} | {q['candidate_wall_reduction_fraction']:.2%} | {q['control_cached_tokens']} | {q['candidate_cached_tokens']} |")
    out += ['', '| Run / request | Input / cached / evaluated | Wall s | Saves | Approx write GiB | Exact new-file GiB / net inventory GiB |', '| --- | --- | --- | --- | --- | --- |']
    for q in x['runs']:
        for r in q['requests']:
            out.append(f"| {q['name']} / {r['label']} | {r['input_tokens']} / {r['cached_tokens']} / {r['evaluated_tokens']} | {r['seconds']:.3f} | {r['save_count']} | {r['reported_write_bytes_approx']/2**30:.3f} | {r['new_file_bytes_exact']/2**30:.3f} / {r['inventory_net_bytes_exact']/2**30:.3f} |")
    c = x['save_costs']
    out += ['', f"Mean logical write volume: {c['control_mean_write_bytes_approx']/2**30:.3f} GiB control versus {c['candidate_mean_write_bytes_approx']/2**30:.3f} GiB candidate. Exact mean new-file bytes increase by {c['candidate_mean_new_file_bytes_exact']-c['control_mean_new_file_bytes_exact']:.1f} bytes ({c['candidate_mean_new_file_bytes_exact']/c['control_mean_new_file_bytes_exact']-1:.2%}). Logged save time excluding staging increases from {c['control_mean_save_ms_excluding_staging']:.2f} to {c['candidate_mean_save_ms_excluding_staging']:.2f} ms; complete client walls already include the workflow's save/staging cost.", '', f"Control last/first workflow wall ratio: {w['control_last_over_first_wall_ratio']:.4f}; candidate last/first: {w['candidate_last_over_first_wall_ratio']:.4f}. This describes drift within the block, not a stability guarantee.", '', 'All completion, initial-input, source/shader, arm-binary, usage, logical cache-inventory and no-capacity-eviction guards passed.', '']
    out += ['- '+s for s in x['limits']]
    return '\n'.join(out)+'\n'


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1])
    p.add_argument('--json-out', type=pathlib.Path, required=True)
    p.add_argument('--markdown-out', type=pathlib.Path, required=True)
    a = p.parse_args()
    x = analyze(a.root)
    a.json_out.write_text(json.dumps(x, indent=2)+'\n')
    a.markdown_out.write_text(markdown(x))
