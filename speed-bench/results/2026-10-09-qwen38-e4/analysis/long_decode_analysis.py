#!/usr/bin/env python3
"""Independent 512-token ordinary decode guard, never pooled with gen64 acceptance."""
import argparse
import csv
import json
from pathlib import Path
import re
from acceptance_analysis import geomean, summarize_ratios, frontier, generated_text

NAME=re.compile(r'^b([12])-([AB])([12])$')


def load(folder):
    match=NAME.fullmatch(folder.name)
    block,arm,rep=match.groups()
    command=json.loads((folder/'command.json').read_text())
    status=json.loads((folder/'exit.json').read_text())
    if status['returncode']!=0: raise ValueError(f'{folder.name}: failed run')
    if command.get('first_use_cache') or command.get('cross_document'): raise ValueError('cleared/cross cases excluded')
    if command['budget_mib']!=(0 if arm=='A' else 256): raise ValueError('arm budget mismatch')
    argv=command['argv']
    if argv[argv.index('--gen-tokens')+1]!='512': raise ValueError('expected requested gen512')
    rows=list(csv.DictReader((folder/'raw.csv').open()))
    if len(rows)!=1 or int(rows[0]['ctx_tokens'])!=16384 or int(rows[0]['prefill_tokens'])!=16384:
        raise ValueError('expected fresh-only16K row')
    row=rows[0]
    stderr=(folder/'stderr').read_text()
    if 'replaying prefixes' in stderr: raise ValueError('unexpected replay in fresh-only run')
    logits=list((folder/'logits').glob('*.json'))
    if len(logits)!=1: raise ValueError('expected one full frontier logit row')
    f=frontier(logits[0])
    if f['frontier']!=16384: raise ValueError('unexpected frontier')
    text=generated_text(stderr).get(16384)
    rss=[s['rss_kib']/1024 for s in status.get('memory_samples',[])]
    policy=command.get('cache_policy','original-source' if arm=='A' else None)
    if policy!=('original-source' if arm=='A' else 'fixed256-prompt-only-release'):
        raise ValueError('unexpected long-decode source policy')
    metrics=dict(ordinary_decode_tps=float(row['gen_tps']),steady_ordinary_decode_tps=float(row['gen_steady_tps']),
                 fresh_prefill_tps=float(row['prefill_tps']))
    for v in metrics.values(): geomean([v])
    return dict(name=folder.name,block=int(block),arm=arm,rep=int(rep),metrics=metrics,
        actual_generation_tokens=int(row['gen_tokens']),steady_generation_tokens=int(row['gen_steady_tokens']),
        first_generation_ms=float(row['gen_first_ms']),snapshot_bytes=int(row['kvcache_bytes']),
        append_condition='fresh only; no retained append or snapshot restoration measured',
        binary_sha256=command['binary_sha256'],fixture_sha256=command['fixture_sha256'],
        shader_sha256=command['shader_sha256'],head=command['head'],source_policy=policy,
        cache_stats_available=False,command_mtime_ns=(folder/'command.json').stat().st_mtime_ns,
        sampled_run_max_rss_mib=max(rss) if rss else None,frontier=f,generated_text=text)


def analyze(root):
    folders=[p for p in root.iterdir() if p.is_dir() and NAME.fullmatch(p.name)]
    pending=[p.name for p in folders if not (p/'exit.json').exists()]
    runs=[load(p) for p in folders if (p/'exit.json').exists()]
    if len({(r['fixture_sha256'],r['shader_sha256'],r['head'],r['actual_generation_tokens'],r['steady_generation_tokens']) for r in runs})>1:
        raise ValueError('identity or generation count differs')
    for arm in 'AB':
        if len({r['binary_sha256'] for r in runs if r['arm']==arm})>1: raise ValueError('changing source binary')
    blocks=[]
    for number in (1,2):
        group=[r for r in runs if r['block']==number]
        if len(group)!=4: continue
        if {(r['arm'],r['rep']) for r in group}!={('A',1),('A',2),('B',1),('B',2)}: raise ValueError('duplicate/missing block arm')
        ordered=sorted(group,key=lambda r:r['command_mtime_ns'])
        order=''.join(r['arm'] for r in ordered)
        if order not in ('ABBA','BAAB'): raise ValueError('unbalanced order')
        metrics={}
        for metric in group[0]['metrics']:
            a=geomean([r['metrics'][metric] for r in group if r['arm']=='A']); b=geomean([r['metrics'][metric] for r in group if r['arm']=='B'])
            metrics[metric]=dict(control_geomean_tps=a,candidate_geomean_tps=b,ratio=b/a,gain_pct=100*(b/a-1))
        blocks.append(dict(block=number,order=order,runs=[r['name'] for r in ordered],metrics=metrics))
    reference=next((r for r in sorted(runs,key=lambda r:r['name']) if r['arm']=='A'),None)
    exactness=[]
    if reference:
        for run in runs:
            exactness.append(dict(run=run['name'],reference=reference['name'],frontier=16384,
                f32_exact=run['frontier']['f32_bytes']==reference['frontier']['f32_bytes'],
                f32_sha256=run['frontier']['sha256'],generated_text_present=run['generated_text'] is not None,
                generated_text_exact=(run['generated_text']==reference['generated_text']) if run['generated_text'] and reference['generated_text'] else None))
    included={name for b in blocks for name in b['runs']}
    rss={arm:[r['sampled_run_max_rss_mib'] for r in runs if r['name'] in included and r['arm']==arm and r['sampled_run_max_rss_mib'] is not None] for arm in 'AB'}
    return dict(schema_version=1,campaign='fixed256-prompt-only-release-independent-code-gen512',campaign_root=str(root.resolve()),
        complete=len(blocks)==2,pending_runs=pending,blocks=blocks,
        summaries={metric:summarize_ratios([b['metrics'][metric]['ratio'] for b in blocks]) for metric in blocks[0]['metrics']} if blocks else {},
        exactness=exactness,all_f32_exact=bool(exactness) and all(e['f32_exact'] for e in exactness),
        all_generated_text_exact=bool(exactness) and all(e['generated_text_exact'] is True for e in exactness),
        sampled_run_max_rss_mib_ranges={arm:[min(v),max(v)] if v else None for arm,v in rss.items()},
        runs=[{k:v for k,v in r.items() if k!='frontier'} for r in sorted(runs,key=lambda r:r['name'])],limitations=[
          'Independent gen512 fresh-only code guard; never pooled with gen64 fresh-plus-append qualification.',
          'Two observed balanced blocks yield only four exact ordered bootstrap resamples; conditional percentile interval is not broad host uncertainty.',
          'Whole generation and steady generation rates are separate; steady excludes the first cycle. Rates are rounded CSV values.',
          'Full frontier equality covers one saved 248320-float row per run, not every decode step. Decoded text equality does not establish token ID equality; IDs are unavailable.',
          'This measures ordinary serial decode, not opportunistic MTP.',
          'Fixed release cache counters are unavailable; sampled RSS maxima include load/warmup and do not prove a memory peak.',
          'Fresh-only guard performs no retained append or snapshot restoration; zero snapshot bytes here are expected, unlike the primary gen64 append campaign.'])


def markdown(r):
    lines=['# Independent E4 long ordinary decode guard','',f"Campaign complete: {r['complete']}; full frontier f32 equality: {r['all_f32_exact']}; generated text equality: {r['all_generated_text_exact']}.",'',
           '| Metric | Aggregate gain | Conditional block-bootstrap 95% | Block range |','| --- | --- | --- | --- |']
    for metric,s in r['summaries'].items():
        a,b=s['conditional_block_bootstrap_95_gain_pct']; c,d=s['block_gain_range_pct']
        lines.append(f"| {metric} | {s['aggregate_gain_pct']:+.3f}% | {a:+.3f}…{b:+.3f}% | {c:+.3f}…{d:+.3f}% |")
    lines+=['',f"Sampled run maximum RSS ranges (MiB): {json.dumps(r['sampled_run_max_rss_mib_ranges'],sort_keys=True)}",'']
    lines+=['- '+s for s in r['limitations']]
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent/'long-decode-code')
    a=p.parse_args()
    try:r=analyze(a.root)
    except (ValueError,KeyError,OSError) as error:p.error(str(error))
    out=a.root/'analysis';out.mkdir(exist_ok=True)
    (out/'long-decode-acceptance.json').write_text(json.dumps(r,indent=2)+'\n')
    (out/'long-decode-acceptance.md').write_text(markdown(r))
    print(json.dumps(dict(complete=r['complete'],summaries=r['summaries'],all_f32_exact=r['all_f32_exact'],all_generated_text_exact=r['all_generated_text_exact']),indent=2))


if __name__=='__main__':main()
