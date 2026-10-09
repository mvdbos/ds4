#!/usr/bin/env python3
"""Descriptive CPU-only analysis of count-replay screens; no acceptance inference."""
import argparse,json,math,pathlib,statistics

def analyze(paths):
    raw=[]
    for p in paths:
        rows=json.loads(p.read_text())
        if len(rows)!=36: raise ValueError(f'{p}: expected six complete six-arm cases, got {len(rows)}')
        raw.extend(rows)
    grouped={}
    for r in raw:
        if r['oracle']!='bitwise_ok': raise ValueError('Nonexact arm')
        for k in ('map_mid_down_ms','frozen_mid_down_ms','map_only_ms'):
            if not math.isfinite(r[k]) or r[k]<0: raise ValueError('Invalid timing')
        grouped.setdefault((r['case'],r['block']),[]).append(r)
    blocks=[]
    for (case,block),arms in sorted(grouped.items()):
        arms.sort(key=lambda r:r['index'])
        if [r['index'] for r in arms]!=list(range(6)): raise ValueError('Incomplete arm indexes')
        a,z=arms[0],arms[-1]
        if a['arm']!='original' or z['arm']!='original': raise ValueError('Missing baseline anchors')
        expected=[0,1,2,3] if block==1 else [3,2,1,0]
        if [r['mode'] for r in arms[1:-1]]!=expected: raise ValueError('Unexpected arm order')
        metrics=('map_mid_down_ms','frozen_mid_down_ms')
        anchor={k:statistics.mean([a[k],z[k]]) for k in metrics}
        modes={}
        for r in arms[1:-1]:
            modes[r['mode']]={**{k:r[k] for k in (*metrics,'map_only_ms')},'throughput_ratio_vs_original':{k:anchor[k]/r[k] for k in metrics},'time_delta_ms_vs_original':{k:r[k]-anchor[k] for k in metrics}}
        blocks.append({'case':case,'T':a['T'],'block':block,'reps_per_batch':a['reps'],'baseline_anchor_arithmetic_mean_ms':anchor,'baseline_pre_ms':{k:a[k] for k in metrics},'baseline_post_ms':{k:z[k] for k in metrics},'baseline_post_vs_pre_time_change_pct':{k:100*(z[k]/a[k]-1) for k in metrics},'modes':modes})
    cases=[]
    for case in sorted({b['case'] for b in blocks}):
        bs=[b for b in blocks if b['case']==case]
        summary={}
        for mode in range(4):
            summary[mode]={}
            for metric in ('map_mid_down_ms','frozen_mid_down_ms'):
                ratios=[b['modes'][mode]['throughput_ratio_vs_original'][metric] for b in bs]
                summary[mode][metric]={'geometric_mean_throughput_change_pct':100*(math.exp(statistics.mean(map(math.log,ratios)))-1),'block_throughput_change_pct':[100*(q-1) for q in ratios]}
            costs=[b['modes'][mode]['map_only_ms'] for b in bs]
            summary[mode]['map_only_ms_range']=[min(costs),max(costs)]
        cases.append({'case':case,'T':bs[0]['T'],'blocks':len(bs),'modes':summary})
    return {'source_files':[str(p) for p in paths],'arms':len(raw),'all_bitwise_pass':True,'decision':'Reject this stable count-order scheduling candidate: reproducible sort-inclusive losses in both medium cases and full high-skew prose persist with frozen maps. No full-model acceptance campaign warranted by this screen.','baseline':'Arithmetic mean of true original-source pre/post anchors, separately for sort-inclusive and frozen timing. Ratios are baseline time/candidate time (positive percent means faster).','aggregation':'Geometric mean of block ratios within each case; case mixtures are not pooled. Twenty repetitions are one batch average, not independent trials. No inferential interval is estimated from two ordered screens.','mode_labels':{0:'candidate args/branch, no map',1:'identity map',2:'stable count ascending',3:'stable count descending'},'blocks':blocks,'cases':cases,'limitations':['Synthetic count realization and synthetic finite quantized weights; not original routed inputs/list order/model cache history.','Full timing includes map/sort plus mid/down; frozen math and isolated map runs are separate measurements, not additive components of the full timing.','Original-source controls are mandatory; candidate mode0 is not the unmodified baseline.','Neither a synthetic gain nor this rejection is a full-model throughput measurement.','One GPU warm command precedes twenty repetitions (roughly 0.06–0.5 seconds per batch); short-batch clock noise and drift remain. Repetitions are not n=20 independent trials.']}

def markdown(x):
    out=['# E5 scheduling replay screen','',f"{x['arms']} arms passed full bitwise payload/map/guard validation. {len(x['source_files'])} ordered blocks were analyzed per case.",'',x['baseline'],'',x['aggregation'],'','| Case | T | Ascending inclusive Δ throughput by block | Ascending frozen Δ by block | Descending inclusive Δ by block | Descending frozen Δ by block | Asc / desc map-only μs range |','| --- | --- | --- | --- | --- | --- | --- |']
    for c in x['cases']:
        def gains(mode,metric):return ' / '.join(f'{v:+.2f}%' for v in c['modes'][mode][metric]['block_throughput_change_pct'])
        costs=['–'.join(f'{v*1000:.2f}' for v in c['modes'][m]['map_only_ms_range']) for m in (2,3)]
        out.append(f"| {c['case']} | {c['T']} | {gains(2,'map_mid_down_ms')} | {gains(2,'frozen_mid_down_ms')} | {gains(3,'map_mid_down_ms')} | {gains(3,'frozen_mid_down_ms')} | {' / '.join(costs)} |")
    out+=['','| Case | Candidate mode0 inclusive / frozen Δ | Identity inclusive / frozen Δ | Ascending inclusive / frozen Δ | Descending inclusive / frozen Δ |','| --- | --- | --- | --- | --- |']
    for c in x['cases']:
        vals=[]
        for mode in range(4):
            vals.append(' / '.join(f"{c['modes'][mode][k]['geometric_mean_throughput_change_pct']:+.2f}%" for k in ('map_mid_down_ms','frozen_mid_down_ms')))
        out.append('| '+c['case']+' | '+' | '.join(vals)+' |')
    out+=['','| Case / block | Original inclusive mean ms | Original frozen mean ms | Pre→post inclusive time drift | Pre→post frozen time drift |','| --- | --- | --- | --- | --- |']
    for b in x['blocks']:
        a=b['baseline_anchor_arithmetic_mean_ms'];d=b['baseline_post_vs_pre_time_change_pct']
        out.append(f"| {b['case']} / {b['block']} | {a['map_mid_down_ms']:.5f} | {a['frozen_mid_down_ms']:.5f} | {d['map_mid_down_ms']:+.2f}% | {d['frozen_mid_down_ms']:+.2f}% |")
    out+=['','Both medium cases and the full high-skew prose case lose with ascending and descending order in both blocks. The full lower-skew code case is mixed and has substantial anchor drift (up to 5.48% in frozen timing). The losses persist with the map frozen, so isolated sorting overhead cannot explain the result. Map-only cost is small in absolute terms; its separate timing cannot be subtracted from the full run as an exact decomposition. Short high-skew code loses in frozen math in both blocks; its inclusive result is sensitive to anchor drift. Short synthetic-agent descending order has small positive results (+0.79/+1.39% inclusive, +0.52/+0.17% frozen), but these brief batches do not establish a general scheduling win. Reject this stable count-order permutation screen; do not integrate or claim a model speed gain.','']+[f'- {q}' for q in x['limitations']]
    return '\n'.join(out)+'\n'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('inputs',nargs='+',type=pathlib.Path);p.add_argument('--json-out',required=True,type=pathlib.Path);p.add_argument('--markdown-out',required=True,type=pathlib.Path);a=p.parse_args();x=analyze(a.inputs);a.json_out.write_text(json.dumps(x,indent=2)+'\n');a.markdown_out.write_text(markdown(x))
