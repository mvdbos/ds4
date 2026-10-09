#!/usr/bin/env python3
"""Strict offline E6 observer validation. No model/GPU/server actions."""
import argparse,collections,hashlib,json,math,struct
from pathlib import Path
STAGES=('qkv_dense','gate_dense','alpha_dense','beta_dense','conv','prep','scan','norm_gate','out_dense')
LAYERS=tuple(i for i in range(48) if (i+1)%4)
SHADER='dff0b9e48e5d55b68a818d4ccc28ea3468ecd464b8eff83cf426dcb9a102b4cf'
def require(condition,message):
    if not condition:raise ValueError(message)
def nonnegative(x):return type(x) in (int,float) and math.isfinite(x) and x>=0
def chunks(start):
    require(start>0 and start%8192==0,'start must be a positive full-chunk multiple')
    return [(p,8192) for p in range(0,start,8192)]+[(start,512),(start+512,2048),(start+2560,8192)]
def validate_records(records,start,nsg=1):
    expected=[(pos,T,layer) for pos,T in chunks(start) for layer in LAYERS]
    require(len(records)==len(expected),f'expected {len(expected)} measured records, got {len(records)}')
    namespaces=set();groups=collections.defaultdict(list)
    for index,(r,key) in enumerate(zip(records,expected),1):
        require(r.get('schema')==1 and r.get('event')=='gdn_profile' and r.get('phase')=='measured','wrong event/schema/phase')
        require(r.get('ok') is True and r.get('valid') is True,'failed/invalid observer event')
        require(type(r.get('sequence')) is int and r['sequence']==index,'missing/repeated/out-of-order sequence')
        require(all(type(r.get(k)) is int for k in ('pos','T','layer','Hk','Hv','D')),'nonintegral metadata')
        require((r['pos'],r['T'],r['layer'])==key,'missing/extra/warm/duplicate layer or chunk')
        require((r['Hk'],r['Hv'],r['D'])==(16,48,128),'unexpected release head geometry')
        require(r.get('projection_types')==[8,8,0,0,8],'unexpected current GGUF projection quantization')
        require(nonnegative(r.get('prior_wait_ms')),'invalid prior-work wait')
        buckets=r.get('stages_ms',{})
        require(set(buckets)==set(STAGES) and all(nonnegative(v) for v in buckets.values()) and sum(buckets.values())>0,'missing/invalid timing buckets')
        d=r.get('scan_dispatch',{})
        require(d.get('ok') is True and d.get('kernel')=='kernel_qwen4_gdn_scan_r4','wrong/failed actual scan path')
        require((d.get('n_tokens'),d.get('n_k_head'),d.get('n_v_head'),d.get('head_dim'))==(r['T'],16,48,128),'scan argument mismatch')
        require(d.get('snap_tok')==2**32-1 and d.get('snap2_tok')==2**32-1,'unexpected prompt snapshots')
        require(d.get('grid')==[(128+4*nsg-1)//(4*nsg),48,1] and d.get('threadgroup')==[32*nsg,1,1] and d.get('dynamic_shared_bytes')==0,'scan launch geometry mismatch')
        require(bool(r.get('model_instance')) and bool(r.get('graph_instance')),'missing model/graph namespace')
        namespaces.add((r['model_instance'],r['graph_instance']));groups[(r['pos'],r['T'])].append(r)
    require(len(namespaces)==1,'multiple measured sessions/namespaces')
    result=[]
    for (pos,T),rows in groups.items():
        sums={k:sum(r['stages_ms'][k] for r in rows) for k in STAGES};total=sum(sums.values())
        dense=sum(sums[k] for k in ('qkv_dense','gate_dense','alpha_dense','beta_dense','out_dense'))
        result.append({'pos':pos,'T':T,'layers':len(rows),'stages_ms':sums,'total_gdn_ms':total,'dense_projection_ms':dense,
                       'conv_prep_ms':sums['conv']+sums['prep'],'scan_fraction_of_diagnostic_gdn':sums['scan']/total,
                       'prior_wait_ms':sum(r['prior_wait_ms'] for r in rows),'scan_dispatch_nsg':nsg})
    return result
def compare_frontiers(control,capture,start):
    expected={f'frontier_{p:06d}.logits.json' for p in (start,start+512,start+2560,start+10752)}
    require({p.name for p in control.glob('*.json')}==expected,'original-control frontier set mismatch')
    require({p.name for p in capture.glob('*.json')}==expected,'observer frontier set mismatch')
    result=[]
    for name in sorted(expected):
        a=json.loads((control/name).read_text());b=json.loads((capture/name).read_text())
        for r in (a,b):
            values=r.get('logits',[])
            require(r.get('vocab')==248320 and len(values)==248320,'incomplete vocabulary frontier')
            require(all(type(v) in (int,float) and math.isfinite(v) for v in values),'nonfinite/invalid logits')
        pack=lambda values:struct.pack('<'+'f'*len(values),*values)
        first=pack(a['logits']);second=pack(b['logits'])
        require(first==second,f'float32 frontier mismatch: {name}')
        require({k:v for k,v in a.items() if k!='logits'}=={k:v for k,v in b.items() if k!='logits'},f'frontier metadata mismatch: {name}')
        result.append({'file':name,'vocab':248320,'bytes':len(first),'sha256_f32':hashlib.sha256(first).hexdigest(),'finite_and_exact':True})
    return result
def case(label,start,control,capture):
    for p in (control,capture):require(json.loads((p/'exit.json').read_text())['returncode']==0,f'failed/incomplete run: {p}')
    a=json.loads((control/'command.json').read_text());b=json.loads((capture/'command.json').read_text())
    require(a['fixture_sha256']==b['fixture_sha256'],'different corpus fixture')
    require(a['shader_sha256']==b['shader_sha256']==SHADER,'different/nonbaseline observer shader')
    require(b['env'].get('DS4_E6_GDN_PROFILE')=='1','capture profiling was not enabled')
    rows=[json.loads(line) for line in (capture/'gdn.jsonl').read_text().splitlines() if line.strip()]
    return {'label':label,'start':start,'control':str(control),'capture':str(capture),'fixture_sha256':a['fixture_sha256'],
            'records':len(rows),'groups':validate_records(rows,start),'frontiers':compare_frontiers(control/'logits',capture/'logits',start)}
def markdown(r):
    lines=['# E6 synchronized GDN attribution','',
           'Observer/control complete frontiers are finite and byte-exact. These synchronized buckets include host encoding and waits, alter overlap, and are not acceptance throughput, GPU-only time or measured load stalls.','',
           '| Case | Position / T | Layers | Dense projections ms | Conv+prep ms | Scan ms | Norm/gate ms | Total GDN ms |',
           '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for c in r['cases']:
        for g in c['groups']:
            s=g['stages_ms'];lines.append(f"| {c['label']} | {g['pos']} / {g['T']} | {g['layers']} | {g['dense_projection_ms']:.3f} | {g['conv_prep_ms']:.3f} | {s['scan']:.3f} | {s['norm_gate']:.3f} | {g['total_gdn_ms']:.3f} |")
    lines+=['',f"Validated {r['records']} exact layer/chunk records and {r['frontiers']} complete vocabulary frontiers ({r['frontier_bytes']} float32 bytes).",'',
            'Layers and prefix chunks are not independent repetitions. Corpus/position/chunk comparisons confound inputs and state; do not assign differences to context alone. Scan share does not establish q/k-load cost or a staging gain.']
    return '\n'.join(lines)+'\n'
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--case',nargs=4,action='append',metavar=('LABEL','START','CONTROL_DIR','CAPTURE_DIR'),required=True)
    p.add_argument('--json-out',type=Path,required=True);p.add_argument('--markdown-out',type=Path,required=True);a=p.parse_args()
    try:
        cases=[case(label,int(start),Path(control),Path(capture)) for label,start,control,capture in a.case]
        frontiers=[f for c in cases for f in c['frontiers']]
        r={'schema':1,'cases':cases,'records':sum(c['records'] for c in cases),'frontiers':len(frontiers),
           'frontier_bytes':sum(f['bytes'] for f in frontiers),'all_finite_and_exact':True,'acceptance_timing':False,'physical_load_stalls_measured':False}
    except (ValueError,KeyError,TypeError,OSError,OverflowError,struct.error) as e:p.error(str(e))
    a.json_out.write_text(json.dumps(r,indent=2)+'\n');a.markdown_out.write_text(markdown(r));print(json.dumps({k:v for k,v in r.items() if k!='cases'}))
if __name__=='__main__':main()
