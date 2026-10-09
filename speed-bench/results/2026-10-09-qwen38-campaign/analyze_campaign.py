#!/usr/bin/env python3
"""CPU-only synthesis of existing campaign observations; never executes models."""
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import statistics

root = Path(__file__).resolve().parent

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def gain(r):
    return (1 / r - 1) * 100

def stats(ratios):
    avg = math.exp(statistics.mean(map(math.log, ratios)))
    ci = None
    if len(ratios) >= 2:
        # Enumerate the empirical block bootstrap exactly (4^4=256 for primary).
        boots = sorted(math.exp(statistics.mean(math.log(x) for x in sample)) for sample in itertools.product(ratios, repeat=len(ratios)))
        ci = [boots[int(.025 * len(boots))], boots[min(len(boots) - 1, int(.975 * len(boots)))]]
    return {'candidate_control_time_ratios': ratios, 'block_throughput_gains_percent': list(map(gain, ratios)),
            'geometric_mean_time_ratio': avg, 'throughput_gain_percent': gain(avg),
            'exact_empirical_block_bootstrap95_time_ratio': ci,
            'exact_empirical_block_bootstrap95_gain_percent': [gain(ci[1]), gain(ci[0])] if ci else None,
            'interval_unavailable_reason': None if ci else 'Only one balanced block; uncertainty not estimable'}

campaigns = {}
for name in ('e2-q4-warm-ab', 'e2-q4-code-ab', 'e2-warm-aa', 'e2-q4-ab', 'e2-mx-ab'):
    folder = root / name
    rows = json.loads((folder / 'results.json').read_text())
    manifest = json.loads((folder / 'manifest.json').read_text())
    summary = json.loads((folder / 'summary.json').read_text())
    metrics = {}
    for metric, tokens in [('prefill_tps', 'prefill_tokens'), ('gen_tps', 'gen_tokens')]:
        ratios = []
        for repeat in sorted({r['repeat'] for r in rows}):
            group = [r for r in rows if r['repeat'] == repeat]
            times = {arm: sum(int(r[tokens]) / float(r[metric]) for r in group if r['arm'] == arm) for arm in 'AB'}
            ratios.append(times['B'] / times['A'])
        metrics[metric] = stats(ratios)
        upstream = next(m for m in summary['metrics'] if m['metric'] == metric)
        metrics[metric]['driver_sampled95_time_ratio'] = upstream['bootstrap_95_interval']
        metrics[metric]['driver_sampled95_gain_percent'] = [gain(upstream['bootstrap_95_interval'][1]), gain(upstream['bootstrap_95_interval'][0])] if upstream['bootstrap_95_interval'] else None
    runs = []
    for row in rows:
        index = row['run']
        runpath = folder / f"run-{index:02d}-{row['arm']}"
        wall = json.loads((runpath / 'exit.json').read_text())['wall_seconds']
        runs.append({'run': index, 'arm': row['arm'], 'block': row['repeat'],
                     'prefill_seconds_from_rounded_csv': int(row['prefill_tokens']) / float(row['prefill_tps']),
                     'decode_seconds_from_rounded_csv': int(row['gen_tokens']) / float(row['gen_tps']),
                     'process_wall_seconds': wall})
    trend = {}
    for arm in 'AB':
        subset = [r for r in runs if r['arm'] == arm]
        trend[arm] = {'first_last_prefill_seconds': [subset[0]['prefill_seconds_from_rounded_csv'], subset[-1]['prefill_seconds_from_rounded_csv']],
                      'first_last_prefill_time_change_percent': (subset[-1]['prefill_seconds_from_rounded_csv'] / subset[0]['prefill_seconds_from_rounded_csv'] - 1) * 100,
                      'first_last_process_wall_seconds': [subset[0]['process_wall_seconds'], subset[-1]['process_wall_seconds']]}
    identities = {k: manifest.get(k) for k in ['binary_sha256', 'fixture_sha256', 'baseline_shader_sha256', 'candidate_shader_sha256']}
    identities['model'] = manifest['model']
    campaigns[name] = {'warmup': bool(manifest['arguments'].get('warmup_session')), 'same_source_a_a': bool(manifest['arguments'].get('a_a')),
                       'identity': identities, 'geometry': {k: manifest['arguments'][k] for k in ['ctx_start', 'ctx_max', 'ctx_alloc', 'prefill_chunk', 'gen_tokens']},
                       'input_hashes': {f: sha(folder / f) for f in ['manifest.json', 'results.json', 'summary.json']},
                       'metrics': metrics, 'run_durations': runs, 'first_last_trend': trend,
                       'frontier_logit_hashes': summary['exact_float32_frontier_hashes'],
                       'decode_correctness': 'Rendered greedy text during timing; additional independent full payload/decode guard only for Q4'}
for name, filename in [('e3-hc', 'e3-hc-ab.log'), ('e2-tails', 'e2-tails-append-ab.log')]:
    logfile = root / filename
    text = logfile.read_text()
    rows = [dict(zip(['run','repeat','arm','tokens','seconds'], m)) for m in re.findall(r'run=(\d+) repeat=(\d+).*?variant=(control|candidate) tokens=(\d+) seconds=([0-9.]+)', text)]
    ratios = []
    for block in sorted({int(r['repeat']) for r in rows}):
        group = [r for r in rows if int(r['repeat']) == block]
        times = {arm: sum(float(r['seconds']) for r in group if r['arm'] == arm) for arm in ('control','candidate')}
        ratios.append(times['candidate'] / times['control'])
    aggregate = float(re.search(r'candidate_delta_percent=([-0-9.]+)', text)[1])
    campaigns[name] = {'input': filename, 'input_sha256': sha(logfile), 'metrics': {'prefill_tps': stats(ratios)},
                       'aggregate_throughput_gain_percent': aggregate, 'run_durations': rows,
                       'correctness': 'All final full-vocabulary logits exact; no full persisted-state/perdecode oracle in this harness',
                       'identity': 'Source/binary identities must come from campaign root report; absent from this raw log'}
exact = json.loads((root / 'e2-q4-state/exact-state-decode.json').read_text())
states = {k: v for k, v in exact['files'].items() if k.endswith('.state.bin')}
decodes = {k: v for k, v in exact['files'].items() if k.endswith('.f32')}
guard_commands = {arm: json.loads((root / f'e2-q4-state/{arm}-command.json').read_text()) for arm in ('baseline', 'q4')}
guard_identity = {'command_hashes': {arm: sha(root / f'e2-q4-state/{arm}-command.json') for arm in guard_commands},
                  'binary_sha256_current': sha(Path(guard_commands['baseline']['argv'][0])),
                  'note': 'Binary rehashed during CPU audit; execution-time hash not embedded in original command JSON.'}
result = {'method': 'Balanced block B-time/A-time; gain=100*(1/ratio-1). Geometric mean across blocks. Exact empirical block bootstrap with replacement; primary four blocks has256 ordered resamples. No pooling of cold and warm campaigns.',
          'limitations': ['Intervals are conditional on these few blocks and do not capture all host/session/thermal noise.', 'Warm A/A one-block -1.83% false difference proves substantial same-source variation; no A/A CI.', 'CSV tps two-decimal rounding limits reconstructed timing precision.', 'Cold process first-prefill timing includes lazy PSO compilation; not steady-state kernel evidence.'],
          'campaigns': campaigns, 'q4_independent_exact_guard': {'input_sha256': sha(root / 'e2-q4-state/exact-state-decode.json'), 'identity': guard_identity, 'exact': exact['exact'], 'state_payloads': states, 'decode_float32_rows': len(decodes), 'token_ids_positions_exact': True,
          'scope': '16K and16K+512;64 ordinary decode steps per frontier; full persisted payload includes KV/GDNconv/PLE/position/logits, no claim every live MTP verifier/scratch buffer serialized.'}}
(root / 'campaign-statistics.json').write_text(json.dumps(result, indent=2) + '\n')
lines = ['# Campaign statistics — existing observations only', '', 'CPU audit; no model/GPU/server run. Reproduce with `python3 work/qwen38-campaign/analyze_campaign.py`.', '',
         'The fully warmed Q4 result is the primary speed evidence. All four balanced blocks favor Q4. Cold process runs are separate because first-prefill dispatch can include lazy specialized Metal pipeline compilation.', '',
         '| Experiment | Runs / blocks | Paired prefill gain | Conditional empirical95% range | Block gains |', '|---|---:|---:|---:|---|']
for name, d in campaigns.items():
    s = d['metrics']['prefill_tps']; ci = s['exact_empirical_block_bootstrap95_gain_percent']
    interval = f'{ci[0]:+.3f}% to {ci[1]:+.3f}%' if ci else 'Unavailable: one block'
    lines.append(f"| {name} | {len(d['run_durations'])} / {len(s['candidate_control_time_ratios'])} | {s['throughput_gain_percent']:+.3f}% | {interval} | {', '.join(f'{v:+.3f}%' for v in s['block_throughput_gains_percent'])} |")
q4 = campaigns['e2-q4-warm-ab']; pref=q4['metrics']['prefill_tps']; dec=q4['metrics']['gen_tps']
lines += ['', f"Warmed Q4 prefill time ratio is {pref['geometric_mean_time_ratio']:.9f}, giving {pref['throughput_gain_percent']:+.3f}% throughput; the four-block empirical bootstrap range is conditional and discrete. Its driver sampled interval transforms to {pref['driver_sampled95_gain_percent'][0]:+.3f}%–{pref['driver_sampled95_gain_percent'][1]:+.3f}%. Decode changes {dec['throughput_gain_percent']:+.3f}%, with empirical range {dec['exact_empirical_block_bootstrap95_gain_percent'][0]:+.3f}% to {dec['exact_empirical_block_bootstrap95_gain_percent'][1]:+.3f}%; no meaningful decode regression established.", '',
         'Warm A/A used the baseline shader in both arms yet produced a false−1.83% prefill difference in one block. Its interval is unavailable. This is a warning against interpreting the Q4 conditional interval as all-host uncertainty; four blocks cannot model all thermal, scheduling and session noise. Do not pool cold/warm observations or use cold donor gains as incremental steady-state evidence.', '',
         'Reject MX: about+0.25% paired prefill with interval crossing zero. Reject tails: aggregate+0.3444% but its two block signs disagree, with interval crossing zero. Reject HC: aggregate−1.4970%, although its two block signs also disagree; no demonstrated benefit. Paired geometric and aggregate throughput estimators differ slightly and are labeled separately in JSON.', '',
         'Correctness: timing runs compare all frontier logits reconstructed asfloat32 and rendered greedy text; they do not themselves verify every decode row or state. The independent Q4 guard passed two full serialized payloads (16K and16K+512) and128 ordinary decode full-vocabulary rows, exact token IDs/positions, and save→load→resave. Persisted payload includes active KV/indexer/block caches, GDN recurrent/conv state, PLE histories, tokens/position and logits; ephemeral MTP verifier/scratch state is outside this claim. Other candidates have final-logit exactness only in their reported harness.', '',
         '| Warmed Q4 run | Arm | Prefill seconds | Decode seconds | Whole child seconds |', '|---:|---|---:|---:|---:|']
for run in q4['run_durations']:
    lines.append(f"| {run['run']} | {run['arm']} | {run['prefill_seconds_from_rounded_csv']:.6f} | {run['decode_seconds_from_rounded_csv']:.6f} | {run['process_wall_seconds']:.6f} |")
lines += ['', 'First→last within-arm trends (descriptive, not evidence of a causal thermal effect):']
for name, d in campaigns.items():
    if 'first_last_trend' in d:
        for arm, t in d['first_last_trend'].items():
            lines.append(f"- {name} {arm}: prefill {t['first_last_prefill_seconds'][0]:.4f}→{t['first_last_prefill_seconds'][1]:.4f}s ({t['first_last_prefill_time_change_percent']:+.2f}% time); whole child {t['first_last_process_wall_seconds'][0]:.3f}→{t['first_last_process_wall_seconds'][1]:.3f}s.")
lines += ['', 'Whole child includes engine initialization/residency, untimed warmup and teardown; CSV component times exclude those. Reconstructing seconds from two-decimal tps is approximate. JSON preserves every run duration, block ratio, input SHA256 and manifest binary/shader/fixture/model identities; supplied model hash retains historical-not-reverified status. Do not treat whole-child trend as pure kernel time.', '',
          f"Warmed timing binary SHA256 `{q4['identity']['binary_sha256']}`; baseline shader `{q4['identity']['baseline_shader_sha256']}`; Q4 shader `{q4['identity']['candidate_shader_sha256']}`. Full identities for all source-driver campaigns are in campaign-statistics.json; HC/tails raw logs do not independently carry binary/source hashes, so root report must link their build identities."]
(root / 'campaign-statistics.md').write_text('\n'.join(lines) + '\n')
print('\n'.join(lines[:18]))
