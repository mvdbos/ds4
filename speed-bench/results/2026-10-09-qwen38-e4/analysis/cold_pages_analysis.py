#!/usr/bin/env python3
"""Separate first-use anonymous-cache-page diagnostic; CPU files only."""
import argparse
import json
from pathlib import Path
import re
from acceptance_analysis import load_run,geomean,summarize_ratios

NAME=re.compile(r'^b([12])-([AB])([12])$')


def analyze(root):
    folders=[p for p in root.iterdir() if p.is_dir() and NAME.fullmatch(p.name)]
    pending=[p.name for p in folders if not (p/'exit.json').exists()]
    runs=[load_run(p,condition='cold',run_identity=('text',*NAME.fullmatch(p.name).groups()))
          for p in folders if (p/'exit.json').exists()]
    if len({(r['fixture_sha256'],r['shader_sha256'],r['head'],tuple(r['measured_generated_tokens'])) for r in runs})>1:
        raise ValueError('source/fixture/shape identity differs')
    for arm in 'AB':
        if len({r['binary_sha256'] for r in runs if r['arm']==arm})>1: raise ValueError('changing binary')
    blocks=[]
    for number in (1,2):
        group=[r for r in runs if r['block']==number]
        if len(group)!=4:continue
        if {(r['arm'],r['rep']) for r in group}!={('A',1),('A',2),('B',1),('B',2)}: raise ValueError('missing/duplicate block arm')
        ordered=sorted(group,key=lambda r:r['command_mtime_ns']);order=''.join(r['arm'] for r in ordered)
        if order not in ('ABBA','BAAB'):raise ValueError('unbalanced order')
        metrics={}
        for metric in group[0]['metrics']:
            a=geomean([r['metrics'][metric] for r in group if r['arm']=='A']);b=geomean([r['metrics'][metric] for r in group if r['arm']=='B'])
            metrics[metric]=dict(control_geomean_tps=a,candidate_geomean_tps=b,ratio=b/a,gain_pct=100*(b/a-1))
        blocks.append(dict(block=number,order=order,runs=[r['name'] for r in ordered],metrics=metrics))
    reference=next((r for r in sorted(runs,key=lambda r:r['name']) if r['arm']=='A'),None)
    exactness=[]
    if reference:
        for run in runs:
            for ctx,f in run['frontiers'].items():
                text=run['generated_text'].get(ctx);reftext=reference['generated_text'].get(ctx)
                exactness.append(dict(run=run['name'],reference=reference['name'],frontier=ctx,
                    f32_exact=f['f32_bytes']==reference['frontiers'][ctx]['f32_bytes'],f32_sha256=f['sha256'],
                    generated_text_exact=(text==reftext) if text is not None and reftext is not None else None))
    included={name for b in blocks for name in b['runs']}
    rss={arm:[r['sampled_rss_mib_range'][1] for r in runs if r['name'] in included and r['arm']==arm and r['sampled_rss_mib_range']] for arm in 'AB'}
    controls=sorted((r for r in runs if r['arm']=='A'),key=lambda r:r['command_mtime_ns'])
    drift=dict(control_fresh_tps_chronological=[r['metrics']['fresh_prefill_tps'] for r in controls],
               control_first_to_last_fresh_change_pct=(100*(controls[-1]['metrics']['fresh_prefill_tps']/controls[0]['metrics']['fresh_prefill_tps']-1)) if controls else None,
               control_append_decode_tps_chronological=[r['metrics']['append_ordinary_decode_tps'] for r in controls])
    return dict(host_drift=drift,campaign='first-use-anonymous-row-cache-pages-text-gen64',campaign_root=str(root.resolve()),complete=len(blocks)==2,
        pending_runs=pending,blocks=blocks,summaries={metric:summarize_ratios([b['metrics'][metric]['ratio'] for b in blocks]) for metric in blocks[0]['metrics']} if blocks else {},
        exactness=exactness,all_f32_exact=bool(exactness) and all(e['f32_exact'] for e in exactness),
        all_generated_text_exact=bool(exactness) and all(e['generated_text_exact'] is True for e in exactness),
        sampled_run_max_rss_mib_ranges={arm:[min(v),max(v)] if v else None for arm,v in rss.items()},
        runs=[{k:v for k,v in r.items() if k!='frontiers'} for r in sorted(runs,key=lambda r:r['name'])],limitations=[
            'Separate diagnostic helper appended to final release source; not pooled with primary warmed release, prototype epoch clear, triage or long decode.',
            'Weights/pipelines remain warm; B replaces its anonymous row-cache mapping after the disposable session is freed. This is cold row-cache pages, not controlled cold filesystem/SSD or cold model weights.',
            'B requires env=1, successful warmup/exit0 and exactly one explicit successful reset marker before the measured session; A must have none.',
            'First measured prompt starts with cold row-cache pages; the subsequent 512-token restored append reuses rows populated during that prompt.',
            'Control timing drifts substantially across this short campaign; a balanced order mitigates monotonic drift but cannot remove irregular host-state changes or identify their cause.',
            'Cold-page cost is a mechanism hypothesis: this comparison does not independently isolate anonymous page faults from cold cache misses, metadata work or host drift.',
            'Two balanced blocks provide only four exact ordered bootstrap draws; conditional intervals do not establish general host uncertainty.',
            'Full saved vocabulary rows and decoded text are checked; generated IDs and all decode-step logits are unavailable.',
            'Cache counters are unavailable; one-second RSS sampling over whole process does not prove allocation or peak memory.'])


def markdown(r):
    lines=['# Separate E4 cold anonymous-row-page diagnostic','',f"Complete: {r['complete']}; full frontier f32 exact: {r['all_f32_exact']}; generated text exact: {r['all_generated_text_exact']}.",'',
          '| Metric | Gain | Conditional block-bootstrap 95% | Block range |','| --- | --- | --- | --- |']
    for k,s in r['summaries'].items():
        a,b=s['conditional_block_bootstrap_95_gain_pct'];c,d=s['block_gain_range_pct']
        lines.append(f"| {k} | {s['aggregate_gain_pct']:+.3f}% | {a:+.3f}…{b:+.3f}% | {c:+.3f}…{d:+.3f}% |")
    lines+=['',f"Control fresh rates chronologically: {r['host_drift']['control_fresh_tps_chronological']}; first-to-last change: {r['host_drift']['control_first_to_last_fresh_change_pct']:.3f}%."]
    lines+=['',f"Sampled run maximum RSS ranges (MiB): {json.dumps(r['sampled_run_max_rss_mib_ranges'],sort_keys=True)}",'']
    lines+=['- '+v for v in r['limitations']]
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent/'cold-pages-text');a=p.parse_args()
    try:r=analyze(a.root)
    except (ValueError,KeyError,OSError) as error:p.error(str(error))
    out=a.root/'analysis';out.mkdir(exist_ok=True)
    (out/'cold-pages-acceptance.json').write_text(json.dumps(r,indent=2)+'\n');(out/'cold-pages-acceptance.md').write_text(markdown(r))
    print(json.dumps(dict(complete=r['complete'],summaries=r['summaries'],all_f32_exact=r['all_f32_exact'],all_generated_text_exact=r['all_generated_text_exact']),indent=2))


if __name__=='__main__':main()
