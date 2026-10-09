#!/usr/bin/env python3
"""Strict offline same-binary NSG1/2 model campaign. No inference actions."""
import argparse,csv,hashlib,json,math,struct
from pathlib import Path
def require(condition,message):
    if not condition:raise ValueError(message)
def normalized_argv(argv):
    result=list(argv);i=0
    while i<len(result):
        if result[i] in ('--csv','--dump-frontier-logits-dir'):
            require(i+1<len(result),'truncated output argv');del result[i:i+2]
        else:i+=1
    return result
def load_frontiers(path,start):
    expected={f'frontier_{v:06d}.logits.json' for v in (start,start+512,start+2560,start+10752)}
    require({p.name for p in (path/'logits').glob('*.json')}==expected,'incomplete frontier set: '+str(path))
    values={}
    for name in sorted(expected):
        r=json.loads((path/'logits'/name).read_text());v=r.pop('logits')
        require(r['vocab']==248320 and len(v)==248320 and all(type(x) in (int,float) and math.isfinite(x) for x in v),'invalid/incomplete finite vocabulary')
        packed=struct.pack('<'+'f'*len(v),*v);values[name]=(r,packed)
    return values
def load_run(path):
    require(json.loads((path/'exit.json').read_text())['returncode']==0,'failed/incomplete run: '+str(path))
    m=json.loads((path/'command.json').read_text());env=m['env'];argv=m['argv']
    require('capture' not in Path(argv[0]).name,'instrumented binary excluded from campaign')
    require(env.get('DS4_BENCH_DIAGNOSTIC_WARMUP')=='1' and env.get('DS4_E6_FRONTIERS')=='1','wrong warmed live-prefix schedule')
    require(not any(k in env for k in ('DS4_E6_GDN_PROFILE','DS4_QWEN4_TIMING','DS4_QWEN4_MOE_PROFILE','DS4_METAL_ENCODER_TIMELINE')),'diagnostic timing excluded')
    nsg=int(env.get('DS4_QWEN4_GDN_PREFILL_NSG','1'));require(nsg in (1,2),'campaign arms must be NSG1/2')
    start=int(argv[argv.index('--ctx-start')+1]);maximum=int(argv[argv.index('--ctx-max')+1])
    require(maximum==start+10752 and argv[argv.index('--gen-tokens')+1]=='0' and argv[argv.index('--prefill-chunk')+1]=='8192','wrong whole-prefix/frontier policy')
    with (path/'raw.csv').open() as f:rows=list(csv.DictReader(f))
    keys=[(start,start),(start+512,512),(start+2560,2048),(start+10752,8192)]
    require(len(rows)==4 and [(int(r['ctx_tokens']),int(r['prefill_tokens'])) for r in rows]==keys,'wrong CSV frontier/work count')
    seconds=[]
    for r in rows:
        tps=float(r['prefill_tps']);require(math.isfinite(tps) and tps>0,'invalid prefill rate')
        require(int(r['gen_tokens'])==int(r['gen_steady_tokens'])==0 and float(r['gen_tps'])==0 and float(r['gen_first_ms'])==0,'unexpected generated work')
        seconds.append(int(r['prefill_tokens'])/tps)
    return dict(path=str(path),manifest=m,nsg=nsg,start=start,keys=keys,prefill_seconds=seconds,total_prefill_seconds=sum(seconds),
                frontiers=load_frontiers(path,start),normalized_env={k:v for k,v in env.items() if k!='DS4_QWEN4_GDN_PREFILL_NSG'},normalized_argv=normalized_argv(argv))
def compare(values,baseline):
    require(set(values)==set(baseline),'frontier names differ')
    for name,(metadata,packed) in values.items():
        require(metadata==baseline[name][0] and packed==baseline[name][1],'complete float32/metadata mismatch: '+name)
def analyze(block_specs):
    blocks=[];campaign_identity=None;baseline=None;frontiers=0;frontier_bytes=0
    for label,paths in block_specs:
        runs=[load_run(Path(p)) for p in paths];order=[r['nsg'] for r in runs]
        require(order in ([1,2,2,1],[2,1,1,2]),'block must be ABBA or BAAB')
        identities={(r['manifest']['binary_sha256'],r['manifest']['shader_sha256'],r['manifest']['fixture_sha256'],r['start'],json.dumps(r['normalized_env'],sort_keys=True),tuple(r['normalized_argv'])) for r in runs}
        require(len(identities)==1,'arms differ in source/input/arguments beyond NSG')
        identity=next(iter(identities))
        if campaign_identity is None:campaign_identity=identity
        require(identity==campaign_identity,'campaign mixes corpus/shape/binary/shader; analyze separately')
        if baseline is None:baseline=next(r['frontiers'] for r in runs if r['nsg']==1)
        for r in runs:
            compare(r['frontiers'],baseline);frontiers+=4;frontier_bytes+=sum(len(v[1]) for v in r['frontiers'].values())
        observations=[]
        for index,key in enumerate(runs[0]['keys']):
            old=[r['prefill_seconds'][index] for r in runs if r['nsg']==1];new=[r['prefill_seconds'][index] for r in runs if r['nsg']==2]
            observations.append(dict(ctx_tokens=key[0],prefill_tokens=key[1],original_seconds=old,candidate_seconds=new,
                    original_mean_seconds=sum(old)/2,candidate_mean_seconds=sum(new)/2,throughput_change_percent=(sum(old)/sum(new)-1)*100))
        old=[r['total_prefill_seconds'] for r in runs if r['nsg']==1];new=[r['total_prefill_seconds'] for r in runs if r['nsg']==2]
        total=(sum(old)/sum(new)-1)*100
        blocks.append(dict(label=label,order=order,runs=[{k:v for k,v in r.items() if k not in ('frontiers','manifest','normalized_env','normalized_argv','keys')} for r in runs],
                           frontiers=observations,total_original_mean_seconds=sum(old)/2,total_candidate_mean_seconds=sum(new)/2,total_prefill_throughput_change_percent=total))
    means=[]
    for i,g in enumerate(blocks[0]['frontiers']):
        values=[b['frontiers'][i]['throughput_change_percent'] for b in blocks]
        means.append(dict(ctx_tokens=g['ctx_tokens'],prefill_tokens=g['prefill_tokens'],block_changes_percent=values,
            geometric_mean_throughput_change_percent=(math.exp(sum(math.log1p(v/100) for v in values)/len(values))-1)*100))
    total=(math.exp(sum(math.log1p(b['total_prefill_throughput_change_percent']/100) for b in blocks)/len(blocks))-1)*100
    count=len(blocks)
    return dict(schema=1,block_count=count,blocks=blocks,frontier_summary=means,total_geometric_mean_throughput_change_percent=total,frontiers=frontiers,frontier_bytes=frontier_bytes,
                all_finite_and_exact=True,decode_tested=False,confidence_interval=None,
                limitations=['Same binary/shader/input/session policy; only existing NSG prefill environment differs.',
                'Durations are reconstructed from CSV rates rounded to0.01tok/s, not original full-precision clock samples.',
                'Fresh prefix and live512/2048/8192 appends are distinct observations; all-prefix sum represents27136 processed tokens only at start16384.',
                'Within each ABBA/BAAB block arithmetic-mean durations give the throughput ratio; geometric means summarize block ratios per frontier, not mixed corpora.',
                f'{count} ordered block'+('s' if count!=1 else '')+' provide'+('' if count!=1 else 's')+' descriptive evidence; no inferential confidence interval, stationarity or equivalence threshold is claimed.',
                'Zero-generation probes do not qualify decode/MTP, disk checkpoint/state round trips, vision, native-frontier or lifecycle/server behavior.',
                'Full-model environment screen is not a retained source/default policy. Physical q/k-load stalls and shared staging remain unmeasured.'])
def markdown(r):
    lines=['# E6 same-binary NSG1/2 model screen','',
           '| Block | Order | Context / work | NSG1 mean s | NSG2 mean s | Δ throughput |',
           '| --- | --- | --- | ---: | ---: | ---: |']
    for b in r['blocks']:
        for f in b['frontiers']:lines.append(f"| {b['label']} | {b['order']} | {f['ctx_tokens']} / {f['prefill_tokens']} | {f['original_mean_seconds']:.6f} | {f['candidate_mean_seconds']:.6f} | {f['throughput_change_percent']:+.3f}% |")
        lines.append(f"| {b['label']} | {b['order']} | all four prefill windows | {b['total_original_mean_seconds']:.6f} | {b['total_candidate_mean_seconds']:.6f} | {b['total_prefill_throughput_change_percent']:+.3f}% |")
    lines+=['',f"Complete finite byte-exact frontiers: {r['frontiers']}; float32 bytes: {r['frontier_bytes']}. No generation was tested.",'',
            '| Context / work | Block changes | Geometric mean Δ throughput |','| --- | --- | ---: |']
    for f in r['frontier_summary']:lines.append(f"| {f['ctx_tokens']} / {f['prefill_tokens']} | "+' / '.join(f'{v:+.3f}%' for v in f['block_changes_percent'])+f" | {f['geometric_mean_throughput_change_percent']:+.3f}% |")
    lines+=['',f"All-window descriptive geometric mean: {r['total_geometric_mean_throughput_change_percent']:+.3f}%.",'']+['- '+v for v in r['limitations']]
    return '\n'.join(lines)+'\n'
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--block',nargs=5,action='append',required=True,metavar=('LABEL','RUN0','RUN1','RUN2','RUN3'))
    p.add_argument('--json-out',type=Path,required=True);p.add_argument('--markdown-out',type=Path,required=True);a=p.parse_args()
    try:r=analyze([(b[0],b[1:]) for b in a.block])
    except (ValueError,KeyError,TypeError,OSError,OverflowError,struct.error) as e:p.error(str(e))
    a.json_out.write_text(json.dumps(r,indent=2)+'\n');a.markdown_out.write_text(markdown(r));print(json.dumps({k:v for k,v in r.items() if k not in ('blocks','frontier_summary','limitations')}))
if __name__=='__main__':main()
