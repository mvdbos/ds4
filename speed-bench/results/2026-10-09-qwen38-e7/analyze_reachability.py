#!/usr/bin/env python3
"""Read-only E1 evidence and arithmetic reachability; no engine/build/server."""
import hashlib,json,math,pathlib,re
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[2]
CAMPAIGN=ROOT/'speed-bench/results/2026-10-09-qwen38-campaign'

def analyze():
    report={'scope':'source/CPU arithmetic only; no measured E7 replay gap yet',
            'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                            for name in ['ds4.c','ds4_server.c','ds4_kvstore.c']},'e1':{},'reachability':[]}
    for name in ['e1-agent-switch','e1-tight-budget','e1-q4-final']:
        p=CAMPAIGN/name/'summary.json'; x=json.loads(p.read_text())
        report['e1'][name]={'summary_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
            'config':x['configuration'],'requests':[{
                'label':r['label'],'input_tokens':r['usage']['input_tokens'],
                'cached_tokens':r['usage']['input_tokens_details']['cached_tokens'],
                'reported_prefill_tokens':r['reported_prefill_tokens'],
                'checkpoint_gap_tokens':r.get('checkpoint_gap_tokens'),
                'source':r['decision']['cache_source']} for r in x['requests']],
            'limits':x.get('limits')}
    for requested in [10000,20000,30000]:
        step=((requested+2047)//2048)*2048
        gcd=math.gcd(8192,step); spacing=math.lcm(8192,step)
        for offset in [0,2048,4096,6144,17214]:
            frontiers=[offset+8192*n for n in range(1,33)]
            hits=[f for f in frontiers if f%step==0]
            assert bool(hits)==(offset%gcd==0)
            report['reachability'].append({'requested':requested,'effective':step,
                'offset':offset,'offset_mod8192':offset%8192,'gcd':gcd,
                'reachable':offset%gcd==0,'spacing_if_reachable':spacing,
                'full_chunk_frontiers_through32_chunks':frontiers,'eligible_saves':hits})
    log=CAMPAIGN/'e1-q4-final/logs/ds4-q38fn-server.log'
    pattern=re.compile(r'kv cache stored tokens=(\d+) trimmed=(\d+) reason=(\S+) key=(\S+) size=([\d.]+) MiB save=([\d.]+) ms')
    report['e1_final_saves']=[dict(zip(['tokens','trimmed','reason','key','size_MiB','save_ms'],m.groups()))
                             for line in log.read_text().splitlines() if (m:=pattern.search(line))]
    report['e5_scratch_decision']={'implementation':'intentional hold; source-audit only',
        'plausible_allocation_saving_MiB':784,'planned_process_GiB':89.3,'host_GiB':128,
        'fraction_of_planned_process':784/1024/89.3,'nominal_headroom_GiB':128-89.3,
        'reason':'No required capacity point unlocked; no speed evidence; ownership/planner/state gates exceed current value.'}
    (HERE/'source-evidence.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

if __name__=='__main__':
    x=analyze()
    print(json.dumps({'e1_cases':list(x['e1']),'reachability_rows':len(x['reachability']),
                     'e1_final_continued_saves':sum(s['reason']=='continued' for s in x['e1_final_saves']),
                     'e5':x['e5_scratch_decision']},indent=2))
