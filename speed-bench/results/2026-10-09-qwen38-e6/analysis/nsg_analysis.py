#!/usr/bin/env python3
"""Offline descriptive NSG screen; batched repeats are not independent trials."""
import argparse,collections,json,math
from pathlib import Path
def require(condition,message):
    if not condition:raise ValueError(message)
def analyze(paths):
    grouped=collections.defaultdict(list);identities=set();case_inputs={};arms=0
    for path in paths:
        manifest=json.loads((path/'manifest.json').read_text());rows=json.loads((path/'results.json').read_text())
        require(manifest['suite']=='screen','exact-only matrix timings are excluded')
        identities.add((manifest['binary_sha256'],manifest['shader_sha256'],json.dumps(manifest['source'],sort_keys=True)))
        cases=collections.defaultdict(list)
        for r in rows:cases[r['case_name']].append(r)
        require(set(cases)=={c['name'] for c in manifest['cases']},'incomplete case results')
        for name,rs in cases.items():
            declared=[c for c in manifest['cases'] if c['name']==name]
            require(len(declared)==1,'duplicate case declaration')
            shape=tuple(declared[0][k] for k in ('T','chunk','offset','verify'))
            require(all(tuple(r[k] for k in ('T','chunk','offset','verify'))==shape for r in rs),'result input differs from declared case')
            if name not in case_inputs:case_inputs[name]=shape
            require(case_inputs[name]==shape,'same case name mixes shapes between blocks')
            rs.sort(key=lambda r:r['index']);block=manifest['block'];expected=[1,2,4,8,1] if block%2 else [1,8,4,2,1]
            require(len(rs)==5 and [r['index'] for r in rs]==list(range(5)) and [r['nsg'] for r in rs]==expected,'missing/misordered anchors or grouping arms')
            require(all(r['block']==block and r['reps']==manifest['reps'] and r['oracle']=='all_outputs_state_snapshots_bitwise_ok' for r in rs),'mixed block/repetition/failed oracle')
            require(len({(r['T'],r['chunk'],r['offset'],r['verify']) for r in rs})==1,'mixed input/schedule')
            require(all(type(r['scan_ms']) in (int,float) and math.isfinite(r['scan_ms']) and r['scan_ms']>0 for r in rs),'invalid timing')
            require(all(r['state_reset_inside_timer'] is False and r['timing_snapshots'] is False for r in rs),'changed timing semantics')
            pre,post=rs[0]['scan_ms'],rs[-1]['scan_ms'];anchor=(pre+post)/2
            grouped[name].append(dict(block=block,T=rs[0]['T'],chunk=rs[0]['chunk'],offset=rs[0]['offset'],verify=rs[0]['verify'],reps=rs[0]['reps'],
                original_pre_ms=pre,original_post_ms=post,original_anchor_ms=anchor,anchor_time_drift_percent=(post/pre-1)*100,
                throughput_change_percent={str(r['nsg']):(anchor/r['scan_ms']-1)*100 for r in rs[1:-1]},
                scan_ms={str(r['nsg']):r['scan_ms'] for r in rs[1:-1]}));arms+=len(rs)
    require(len(identities)==1,'mixed source/binary/shader identities')
    cases=[]
    for name,blocks in sorted(grouped.items()):
        blocks.sort(key=lambda x:x['block']);require(len({b['block'] for b in blocks})==len(blocks),'duplicate block')
        mean={str(nsg):(math.exp(sum(math.log(1+b['throughput_change_percent'][str(nsg)]/100) for b in blocks)/len(blocks))-1)*100 for nsg in (2,4,8)}
        cases.append(dict(case=name,blocks=blocks,geometric_mean_throughput_change_percent=mean,
                          all_blocks_positive={str(nsg):all(b['throughput_change_percent'][str(nsg)]>0 for b in blocks) for nsg in (2,4,8)}))
    return dict(schema=1,arms=arms,cases=cases,scope='original-wrapper synthetic grouping screen only',independent_repetitions=False,confidence_interval=None,
                limitations=['Each sample is one command batch; REPS scans evolve state from one outside-clock reset and are not independent trials.',
                             'True original NSG1 pre/post arithmetic-mean anchors are local to each case/block; grouping ratios use that matching anchor.',
                             'Geometric means summarize block ratios within each workload only; workloads are not pooled.',
                             'Two ordered blocks do not establish a confidence interval or robust whole-model gain; anchor drift and short-batch clock noise remain.',
                             'No new kernel, q/k staging, physical load-stall measurement, full-model candidate, conv/history/checkpoint/MTP/server qualification is implied.'])
def markdown(r):
    lines=['# E6 original-wrapper NSG screen','',
           '| Case | Block | Batched repetitions | Original anchor ms | Pre→post time drift | NSG2 Δ throughput | NSG4 Δ throughput | NSG8 Δ throughput |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for c in r['cases']:
        for b in c['blocks']:
            d=b['throughput_change_percent'];lines.append(f"| {c['case']} | {b['block']} | {b['reps']} | {b['original_anchor_ms']:.6f} | {b['anchor_time_drift_percent']:+.2f}% | {d['2']:+.2f}% | {d['4']:+.2f}% | {d['8']:+.2f}% |")
    lines+=['','| Case | Geometric mean NSG2 | NSG4 | NSG8 |','| --- | ---: | ---: | ---: |']
    for c in r['cases']:
        d=c['geometric_mean_throughput_change_percent'];lines.append(f"| {c['case']} | {d['2']:+.2f}% | {d['4']:+.2f}% | {d['8']:+.2f}% |")
    repetitions={b['reps'] for c in r['cases'] for b in c['blocks']}
    lines+=['','Positive means faster. No workload mixture or inferential interval is reported.','']
    if len(repetitions)>1:lines+=['The blocks used different batch lengths ('+', '.join(str(x) for x in sorted(repetitions))+' repetitions). Their sample durations and clock-noise exposure differ; geometric means are descriptive ratios, not a matched-duration acceptance campaign.','']
    lines+=['- '+s for s in r['limitations']]
    return '\n'.join(lines)+'\n'
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('screens',nargs='+',type=Path);p.add_argument('--json-out',required=True,type=Path);p.add_argument('--markdown-out',required=True,type=Path);a=p.parse_args()
    try:r=analyze(a.screens)
    except (ValueError,KeyError,TypeError,OSError) as e:p.error(str(e))
    a.json_out.write_text(json.dumps(r,indent=2)+'\n');a.markdown_out.write_text(markdown(r))
if __name__=='__main__':main()
