#!/usr/bin/env python3
"""Offline E5 routing/dispatch attribution; scheduling proxies are not speed measurements."""
import argparse
import collections
import heapq
import json
import math
from pathlib import Path


def quantile(values,q):
    v=sorted(values);p=(len(v)-1)*q;a=int(p);b=min(a+1,len(v)-1)
    return v[a]+(v[b]-v[a])*(p-a)


def skew(counts):
    n=len(counts);total=sum(counts);mean=total/n
    sd=math.sqrt(sum((c-mean)**2 for c in counts)/n)
    ordered=sorted(counts)
    gini=sum((2*i-n-1)*c for i,c in enumerate(ordered,1))/(n*total) if total else 0
    entropy=-sum((c/total)*math.log(c/total) for c in counts if c) if total else 0
    limits=[0,7,8,15,16,31,32,63,64,127,128,255,256,511,512,1023,2047,4095]
    hist={};lower=0
    for upper in limits:
        hist[f'{lower}..{upper}']=sum(lower<=c<=upper for c in counts);lower=upper+1
    hist[f'{lower}+']=sum(c>=lower for c in counts)
    active=[c for c in counts if c]
    return dict(active_count_median=quantile(active,.5) if active else None,active_count_max=max(active) if active else None,routes=total,experts=n,empty_experts=sum(c==0 for c in counts),active_experts=sum(c>0 for c in counts),
                min=min(counts),max=max(counts),mean=mean,sd=sd,coefficient_of_variation=sd/mean if mean else 0,
                p50=quantile(counts,.5),p90=quantile(counts,.9),p95=quantile(counts,.95),p99=quantile(counts,.99),
                max_over_mean=max(counts)/mean if mean else 0,gini=gini,
                normalized_entropy=entropy/math.log(n) if n>1 else 0,
                top_10pct_route_share=sum(sorted(counts,reverse=True)[:max(1,math.ceil(n*.1))])/total if total else 0,
                count_histogram=hist)


def effective_count(count,desc):
    width=desc['token_tile_width'];base=desc.get('tail_base',0)
    if not base:return count
    rem=count%base
    if str(desc['path']).startswith('nax'):
        tail_width=32 if rem<=32 else 64
    elif desc['path']=='simdgroup':
        tail_width=8 if rem<=8 else 16 if rem<=16 else 32 if rem<=32 else 64
    else:raise ValueError('unknown kernel tail semantics')
    if width<base:return rem if rem and tail_width==width else 0
    return count-rem if rem and tail_width<width else count


def launch(counts,desc):
    width=desc['token_tile_width'];cap=desc['tiles_per_launch'];rows=desc['row_blocks']
    grid=desc.get('grid',desc.get('main_grid'))
    if any(type(v) is not int or v<1 for v in (width,cap,rows)) or not grid or len(grid)!=3:
        raise ValueError('invalid explicit dispatch geometry')
    launched=math.prod(grid)
    stripes=desc.get('launched_stripes',launched//(len(counts)*rows))
    if stripes<1 or launched!=len(counts)*stripes*rows:
        raise ValueError('dispatch grid does not match expert*launched_stripe*row_blocks')
    work=[effective_count(c,desc) for c in counts]
    tiles=[(c+width-1)//width for c in work]
    loops=[[max(0,(n-stripe+cap-1)//cap) for stripe in range(stripes)] for n in tiles]
    active=sum(min(n,stripes) for n in tiles)*rows
    if sum(sum(v) for v in loops)!=sum(tiles): raise ValueError('stripe grid/stride does not cover all logical tiles')
    tile_iterations=sum(tiles)*rows
    lanes=sum(tiles)*width
    return dict(kernel=desc.get('kernel'),dynamic_shared_bytes=desc.get('dynamic_shared_bytes'),threadgroup=desc.get('threadgroup'),path=desc['path'],token_tile_width=width,tiles_per_launch=cap,launched_stripes=stripes,row_blocks=rows,
                tail_base=desc.get('tail_base',0),grid=grid,expert_major=desc.get('expert_major'),
                launched_threadgroups=launched,active_threadgroups=active,empty_threadgroups=launched-active,
                active_launch_fraction=active/launched,logical_routes=sum(work),logical_tile_iterations=sum(tiles),
                replicated_tile_iterations=tile_iterations,padded_token_lanes=lanes,
                unused_token_lanes=lanes-sum(work),token_lane_utilization=sum(work)/lanes if lanes else None,
                max_stripe_loop_iterations=max((max(v) for v in loops),default=0),
                experts_with_multiple_stripe_iterations=sum(n>cap for n in tiles),
                route_share_in_experts_exceeding_stripe_capacity=sum(c for c in counts if c>width*cap)/sum(counts) if sum(counts) else 0,
                effective_work_share_requiring_multiple_stripe_iterations=sum(c for c in work if c>width*cap)/sum(work) if sum(work) else 0,
                _loops=loops,_work=work)


def makespan(jobs,workers):
    heap=[0]*workers
    for cost in jobs:
        load=heapq.heappop(heap);heapq.heappush(heap,load+cost)
    return max(heap)


def schedules(counts,launches):
    orders={'current':list(range(len(counts))),
            'small_count_first':sorted(range(len(counts)),key=lambda e:(counts[e],e)),
            'large_count_first':sorted(range(len(counts)),key=lambda e:(-counts[e],e))}
    # Coarse indivisible expert bundles, not GPU threadgroups. This deliberately
    # stays lightweight and cannot model stripe-level execution or empty cost.
    results=[]
    for workers in (32,128,512):
        row={}
        for name,order in orders.items():
            jobs=[sum(sum(l['_loops'][expert])*l['row_blocks'] for l in launches) for expert in order]
            row[name]=makespan(jobs,workers)
        results.append(dict(hypothetical_equal_workers=workers,tile_iteration_proxy_makespans=row))
    return results


def analyze(paths, include_warmup=False):
    records=[];warnings=[]
    for path in paths:
        events=[];marker_seen=False;has_marker=False
        for line_num,line in enumerate(path.read_text().splitlines(),1):
            if not line.strip():continue
            try:e=json.loads(line)
            except ValueError as error:raise ValueError(f'{path}:{line_num}: invalid JSON') from error
            if e.get('event')=='warmup_complete': marker_seen=True;has_marker=True
            if e.get('event')=='moe_counts':events.append(dict(e,_after_warmup_marker=marker_seen))
        if not events:raise ValueError(f'{path}: no moe_counts events')
        min_layer=min(e['layer'] for e in events);session=0
        for e in events:
            counts=e['counts'];n=e['n_expert'];T=e['T'];slots=e['n_slots']
            if len(counts)!=n or any(type(c) is not int or not 0<=c<=min(T,e['list_cap']) for c in counts):
                raise ValueError('invalid routed expert counts/capacity')
            if sum(counts)!=T*slots or e.get('sum_counts',sum(counts))!=sum(counts) or not e.get('valid',True) or not e.get('ok',True):
                raise ValueError('route count conservation failure')
            if e['pos']==0 and e['layer']==min_layer:session+=1
            inferred_pass=('measured' if e['_after_warmup_marker'] else 'warm') if has_marker else ('warm' if session==1 else 'measured' if session==2 else f'session-{session}')
            pass_name=e.get('pass',e.get('phase',inferred_pass))
            if pass_name=='warm' and not include_warmup:continue
            dispatch=e.get('dispatch',{})
            result=dict(source=str(path),model_instance=e.get('model_instance'),graph_instance=e.get('graph_instance'),sequence=e.get('sequence'),n_slots=slots,list_cap=e['list_cap'],pass_name=pass_name,pos=e['pos'],T=T,layer=e['layer'],weight_name=e.get('weight_name'),
                        counts=counts,skew=skew(counts),dispatch={},profile_enabled=e.get('profile_enabled',False),
                        profile_ms=e.get('profile_ms',{}),readback_sync_ms=e.get('readback_sync_ms'),schedule_proxy={})
            for stage in ('mid','down'):
                flat=[v for v in e.get('dispatches',[]) if v['phase']==stage]
                d=dispatch.get(stage,e.get(stage))
                if flat:
                    d=flat[0]
                    descriptors=[dict(v,row_blocks=(v['out_rows']+v['row_tile_width']-1)//v['row_tile_width']) for v in flat]
                    if any(not v.get('ok',True) for v in descriptors):raise ValueError('failed dispatch event')
                elif d:
                    descriptors=[dict(d,grid=d['main_grid'])]+[dict(t,path=t.get('path',d['path']),tail_base=t.get('tail_base',d.get('tail_base',0)),expert_major=t.get('expert_major',d.get('expert_major'))) for t in d.get('tail_launches',[])]
                else:
                    warnings.append(f'{path}:layer{e["layer"]} missing {stage} dispatch; no geometry inferred')
                    continue
                launches=[launch(counts,v) for v in descriptors]
                if sum(l['logical_routes'] for l in launches)!=sum(counts):
                    raise ValueError(f'layer{e["layer"]} {stage}: main/tail routes do not conserve original routes')
                result['schedule_proxy'][stage]=schedules(counts,launches)
                result['dispatch'][stage]=dict(weight_type=d['weight_type'],path=d['path'],
                    launches=[{k:v for k,v in l.items() if not k.startswith('_')} for l in launches],
                    launched_threadgroups=sum(l['launched_threadgroups'] for l in launches),
                    active_threadgroups=sum(l['active_threadgroups'] for l in launches),
                    logical_tile_iterations=sum(l['logical_tile_iterations'] for l in launches),
                    unused_token_lanes=sum(l['unused_token_lanes'] for l in launches),
                    padded_token_lanes=sum(l['padded_token_lanes'] for l in launches))
            records.append(result)
    grouped=collections.defaultdict(list)
    for r in records:grouped[(Path(r['source']).parent.name,r['pass_name'],r['pos'],r['T'])].append(r)
    groups=[]
    for key,rs in grouped.items():
        buckets=collections.Counter()
        for r in rs:
            if r['profile_enabled']:
                for bucket,ms in r['profile_ms'].items():buckets[bucket]+=ms
        groups.append(dict(corpus=key[0],pass_name=key[1],pos=key[2],T=key[3],layers=len(rs),
                           empty_expert_observations=sum(r['skew']['empty_experts'] for r in rs),
                           cv_range=[min(r['skew']['coefficient_of_variation'] for r in rs),max(r['skew']['coefficient_of_variation'] for r in rs)],
                           max_count_range=[min(r['skew']['max'] for r in rs),max(r['skew']['max'] for r in rs)],
                           profile_bucket_sum_ms=dict(buckets),dispatch_totals={stage:dict(
                               main_caps=sorted({x['dispatch'][stage]['launches'][0]['tiles_per_launch'] for x in rs if stage in x['dispatch']}),
                               main_tile_widths=sorted({x['dispatch'][stage]['launches'][0]['token_tile_width'] for x in rs if stage in x['dispatch']}),
                               launched_threadgroups=sum(x['dispatch'][stage]['launched_threadgroups'] for x in rs if stage in x['dispatch']),
                               active_threadgroups=sum(x['dispatch'][stage]['active_threadgroups'] for x in rs if stage in x['dispatch']),
                               padded_token_lanes=sum(x['dispatch'][stage]['padded_token_lanes'] for x in rs if stage in x['dispatch']),
                               unused_token_lanes=sum(x['dispatch'][stage]['unused_token_lanes'] for x in rs if stage in x['dispatch']),
                               max_stripe_iterations=max((l['max_stripe_loop_iterations'] for x in rs if stage in x['dispatch'] for l in x['dispatch'][stage]['launches']),default=0)) for stage in ('mid','down')},
                           routed_mid_down_fraction_of_profiled_moe=sum(buckets[k] for k in ('mid','down'))/sum(buckets.values()) if sum(buckets.values()) else None))
    return dict(schema_version=1,sources=[str(p) for p in paths],groups=groups,records=records,warnings=warnings,limitations=[
        'Warmup is excluded by explicit JSONL marker where available, otherwise first/second pos0 minimum-layer session boundaries; measured groups are diagnostic only.',
        'Counts/skew are measured routing observations; they do not demonstrate GPU occupancy, critical path, or a scheduling speed gain.',
        'Permutation preserves counts and does not change tile padding, launched grids, or total tile work. Any gain depends on measured execution/cache behavior and added packing/sort/scatter cost.',
        'tiles_per_launch bounds parallel stripes, not work: each stripe loops over additional tiles. Counts above width*cap are not dropped.',
        'Empty launched threadgroups return early; their count is not wasted full-GEMM execution time.',
        'Token-lane padding is arithmetic lane capacity, not a measured time fraction.',
        'FIFO proxy bundles each expert as one indivisible job using replicated tile-iteration cost and arbitrary equal-worker counts; real striped groups are not indivisible. This is not a Metal scheduler or occupancy model and cannot estimate speedup.',
        'Current/ascending/descending proxy assumes expert-major order; real execution order, cache residency and parallel scheduling are unspecified.',
        'Profile bucket boundaries synchronize commands and counts readback adds separate synchronization; diagnostic rates are excluded from acceptance.',
        'MoE timing totals exclude attention, GDN and other prefill work; do not interpret their fractions as whole-prefill fractions.',
        'Observed tail kernels remain baseline; prior rejected tiny-tail changes are not counted as new opportunity.',
        'No scratch memory alias or reduction-order change is proposed by this routing analysis.'])


def markdown(r):
    lines=['# E5 offline expert dispatch attribution','','| Corpus / pass | Pos / T | Layers | Empty expert observations | Count CV range | Maximum expert-count range | Routed mid+down ms |','| --- | --- | --- | --- | --- | --- | --- |']
    for g in r['groups']:
        cv=g['cv_range'];mx=g['max_count_range'];b=g['profile_bucket_sum_ms']
        lines.append(f"| {g['corpus']} / {g['pass_name']} | {g['pos']} / {g['T']} | {g['layers']} | {g['empty_expert_observations']} | {cv[0]:.3f}…{cv[1]:.3f} | {mx[0]}…{mx[1]} | {b.get('mid',0)+b.get('down',0):.3f} |")
    lines+=['','| Corpus / pass / pos / T | Stage | Main tile widths / stripe caps | Active launch fraction | Token-lane utilization | Max stripe iterations |','| --- | --- | --- | --- | --- | --- |']
    for g in r['groups']:
        for stage,d in g['dispatch_totals'].items():
            if not d['launched_threadgroups']:continue
            active=d['active_threadgroups']/d['launched_threadgroups']
            utilization=(d['padded_token_lanes']-d['unused_token_lanes'])/d['padded_token_lanes'] if d['padded_token_lanes'] else 0
            lines.append(f"| {g['corpus']} / {g['pass_name']} / {g['pos']} / {g['T']} | {stage} | {d['main_tile_widths']} / {d['main_caps']} | {active:.4f} | {utilization:.4f} | {d['max_stripe_iterations']} |")
    lines+=['','Skew alone does not qualify stable expert permutation. Exact token/route order and scatter/reduction identity must be preserved; sort/packing cost and end-to-end gains require measured candidate comparisons.','']
    lines+=['- '+v for v in r['limitations']]
    if r['warnings']:lines+=['','Warnings:']+['- '+v for v in r['warnings']]
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--include-warmup',action='store_true');p.add_argument('profiles',nargs='+',type=Path);p.add_argument('--json-out',required=True,type=Path);p.add_argument('--markdown-out',required=True,type=Path);a=p.parse_args()
    try:r=analyze(a.profiles,a.include_warmup)
    except (ValueError,KeyError,TypeError,OSError) as error:p.error(str(error))
    a.json_out.write_text(json.dumps(r,indent=2)+'\n');a.markdown_out.write_text(markdown(r))


if __name__=='__main__':main()
