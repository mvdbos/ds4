#!/usr/bin/env python3
"""Balanced E4 acceptance statistics; CPU files only, triage is never pooled."""
import argparse
import collections
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import struct

def name_pattern(prefix):
    return re.compile(r'^'+re.escape(prefix)+r'-(text|code|agent)-b([1-9][0-9]*)-([AB])([12])$')


NAME=name_pattern('perf')
EXPECTED={'text':4,'code':2,'agent':2}


def geomean(values):
    if not values or any(v<=0 or not math.isfinite(v) for v in values):
        raise ValueError('geometric mean requires finite positive rates')
    return math.exp(sum(math.log(v) for v in values)/len(values))


def percentile(values, q):
    values=sorted(values); position=(len(values)-1)*q
    lo=math.floor(position); hi=math.ceil(position)
    return values[lo]+(values[hi]-values[lo])*(position-lo)


def summarize_ratios(ratios):
    n=len(ratios)
    # All n^n ordered draws are equally likely, so no random seed/Monte Carlo error.
    distribution=[geomean(draw) for draw in itertools.product(ratios,repeat=n)]
    return dict(blocks=n, aggregate_ratio=geomean(ratios),
                aggregate_gain_pct=100*(geomean(ratios)-1),
                block_gain_range_pct=[100*(min(ratios)-1),100*(max(ratios)-1)],
                conditional_block_bootstrap_95_gain_pct=[100*(percentile(distribution,.025)-1),100*(percentile(distribution,.975)-1)],
                exact_ordered_bootstrap_draws=len(distribution))


def frontier(path):
    value=json.loads(path.read_text())
    logits=value['logits']
    if len(logits)!=value['vocab'] or len(logits)!=248320 or any(not math.isfinite(v) for v in logits):
        raise ValueError(f'{path}: invalid full vocabulary logits')
    raw=struct.pack('<%df'%len(logits),*logits)
    return dict(frontier=value['frontier_tokens'],vocab=len(logits),sha256=hashlib.sha256(raw).hexdigest(),f32_bytes=raw)


def generated_text(stderr):
    # Actual bench text is raw, not JSON-escaped. Delimit at the bench closing quote
    # followed by a recognized diagnostic line or EOF; retain internal newlines.
    pattern=r'^ds4-bench: gen\[ctx=(\d+)\] decoded text: "(.*?)"\n(?=(?:ds4|diagnostic-warmup:)|\Z)'
    result={}
    for match in re.finditer(pattern,stderr,re.MULTILINE|re.DOTALL):
        ctx=int(match[1])
        if ctx in result: raise ValueError(f'duplicate generated text frontier {ctx}')
        result[ctx]=dict(utf8_sha256=hashlib.sha256(match[2].encode()).hexdigest(),text=match[2])
    return result


def snapshot_guard(corpus, command, rows, stderr):
    cap=command.get('env',{}).get('DS4_BENCH_SNAPSHOT_MAX_BYTES')
    snapshot_bytes=int(rows[0]['kvcache_bytes'])
    replay='replaying prefixes' in stderr.lower()
    if replay:
        raise ValueError('prefix replay is excluded from primary acceptance')
    if snapshot_bytes <= 0:
        raise ValueError('gen64 acceptance requires a saved first-frontier snapshot for restored append')
    if corpus=='agent' and str(cap)!='2147483648':
        raise ValueError('primary agent requires explicit 2147483648-byte snapshot cap in manifest')
    if cap is not None and snapshot_bytes>int(cap):
        raise ValueError('snapshot payload exceeds recorded cap')
    return dict(first_frontier_snapshot_bytes=snapshot_bytes,
                snapshot_cap_bytes=int(cap) if cap is not None else 1073741824,
                explicit_snapshot_cap=cap is not None,prefix_replay_observed=replay,
                append_condition='saved-frontier snapshot restored after ordinary generation')


def load_run(folder, pattern=NAME, condition="warm", run_identity=None):
    match=pattern.fullmatch(folder.name)
    if not match and run_identity is None: raise ValueError(f'not an acceptance run: {folder.name}')
    corpus,number,arm,rep=run_identity if run_identity is not None else match.groups()
    command=json.loads((folder/'command.json').read_text())
    status=json.loads((folder/'exit.json').read_text())
    if status['returncode']!=0: raise ValueError(f'{folder.name}: failed run')
    if command.get('first_use_cache') or command.get('cross_document'):
        raise ValueError(f'{folder.name}: clear/cross case cannot enter warmed acceptance')
    expected_budget=0 if arm=='A' else 256
    if command['budget_mib']!=expected_budget: raise ValueError(f'{folder.name}: arm budget mismatch')
    argv=command['argv']
    if argv[argv.index('--gen-tokens')+1]!='64': raise ValueError(f'{folder.name}: expected gen64')
    rows=list(csv.DictReader((folder/'raw.csv').open()))
    expected_start=32768 if corpus=='agent' else 16384
    if len(rows)!=2 or [int(r['ctx_tokens']) for r in rows]!=[expected_start,expected_start+512]:
        raise ValueError(f'{folder.name}: expected fresh and retained append frontiers')
    if [int(r['prefill_tokens']) for r in rows]!=[expected_start,512]:
        raise ValueError(f'{folder.name}: unexpected actual prefill count')
    metrics=dict(fresh_prefill_tps=float(rows[0]['prefill_tps']),append_prefill_tps=float(rows[1]['prefill_tps']),
                 fresh_ordinary_decode_tps=float(rows[0]['gen_tps']),append_ordinary_decode_tps=float(rows[1]['gen_tps']))
    metrics['both_frontiers_ordinary_decode_geomean_tps']=geomean([metrics['fresh_ordinary_decode_tps'],metrics['append_ordinary_decode_tps']])
    for rate in metrics.values(): geomean([rate])
    stderr=(folder/'stderr').read_text()
    snapshot_condition=snapshot_guard(corpus,command,rows,stderr)
    policy=command.get('cache_policy', 'original-source' if arm=='A' else 'diagnostic-prototype')
    cold_policy='fixed256-prompt-only-cold-anonymous-pages-diagnostic'
    initialized_policy='fixed256-prompt-only-initialized-empty-v2-diagnostic'
    initialized_empty_condition=None
    if arm=='B' and condition=='initialized_empty':
        if policy!=initialized_policy: raise ValueError(f'{folder.name}: expected initialized-empty v2 policy')
        if command.get('env',{}).get('DS4_E4_CACHE_COLD_PAGES_AFTER_WARMUP')!='1':
            raise ValueError(f'{folder.name}: missing initialized-empty reset flag')
        markers=re.findall(r'^E4 initialized-empty: reset_ms=([0-9.]+) ready=([01])$',stderr,re.MULTILINE)
        if len(markers)!=1 or markers[0][1]!='1' or 'trial invalid' in stderr or 'diagnostic-warmup: complete' not in stderr:
            raise ValueError(f'{folder.name}: expected one successful initialized-empty reset')
        initialized_empty_condition=dict(empty_row_keys=True,mapping_initialized_and_prefaulted=True,reset_ms=float(markers[0][0]),reset_outside_measured_interval=True)
    if arm=='A' and condition=='initialized_empty' and 'E4 initialized-empty:' in stderr:
        raise ValueError(f'{folder.name}: original control unexpectedly resets row cache')
    if condition=='warm' and policy==initialized_policy:
        raise ValueError(f'{folder.name}: initialized-empty diagnostic requires separate analyzer')
    if arm=='B' and condition=='cold' and policy!=cold_policy:
        raise ValueError(f'{folder.name}: expected cold anonymous-pages diagnostic policy')
    if arm=='B' and condition=='warm' and policy==cold_policy:
        raise ValueError(f'{folder.name}: cold campaign must remain separate')
    cold_condition=None
    if condition=='cold' and arm=='B':
        if command.get('env',{}).get('DS4_E4_CACHE_COLD_PAGES_AFTER_WARMUP')!='1':
            raise ValueError(f'{folder.name}: missing cold reset environment flag')
        if 'diagnostic-warmup: complete' not in stderr or 'trial invalid' in stderr or 'cold-page mapping reset failed' in stderr:
            raise ValueError(f'{folder.name}: cold reset/warmup failed')
        marker='E4 cold-pages: reset complete; fresh mapping before measured session'
        if stderr.count(marker)!=1:
            raise ValueError(f'{folder.name}: expected exactly one successful cold-page reset marker')
        cold_condition=dict(anonymous_row_cache_mapping_replaced=True,explicit_success_marker=True,
                            confirmation=marker)
    if condition=='cold' and arm=='A' and 'E4 cold-pages: reset complete' in stderr:
        raise ValueError(f'{folder.name}: original control unexpectedly resets row-cache mapping')
    if arm=='A' and policy!='original-source': raise ValueError(f'{folder.name}: expected original-source control')
    if policy=='fixed256-prompt-only-release' and any(key in command.get('env',{}) for key in ('DS4_E4_CACHE_MIB','DS4_E4_CACHE_STATS')):
        raise ValueError(f'{folder.name}: fixed release unexpectedly sets diagnostic cache knobs')
    stats_lines=re.findall(r'^ds4 E4 cache: (.*)$',stderr,re.MULTILINE)
    cache_stats={k:int(v) for k,v in re.findall(r'(\w+)=(-?\d+)',stats_lines[-1])} if stats_lines else None
    if arm=='B' and policy not in ('fixed256-prompt-only-release',cold_policy,initialized_policy) and cache_stats is None: raise ValueError(f'{folder.name}: missing final candidate cache stats')
    rss=[s['rss_kib']/1024 for s in status.get('memory_samples',[])]
    logits={}
    for path in sorted((folder/'logits').glob('*.json')):
        f=frontier(path)
        if f['frontier'] in logits: raise ValueError(f'{folder.name}: duplicate frontier')
        logits[f['frontier']]=f
    if sorted(logits)!=[expected_start,expected_start+512]: raise ValueError(f'{folder.name}: missing full frontier logits')
    return dict(name=folder.name,corpus=corpus,block=int(number),arm=arm,rep=int(rep),metrics=metrics,
                measured_generated_tokens=[int(r['gen_tokens']) for r in rows],
                binary_sha256=command['binary_sha256'], fixture_sha256=command['fixture_sha256'],
                shader_sha256=command['shader_sha256'],head=command['head'],
                command_mtime_ns=(folder/'command.json').stat().st_mtime_ns,
                sampled_rss_mib_range=[min(rss),max(rss)] if rss else None,
                source_policy=policy,cold_condition=cold_condition,initialized_empty_condition=initialized_empty_condition,snapshot_condition=snapshot_condition,cache_stats_available=cache_stats is not None,
                cache_stats=cache_stats,frontiers=logits,generated_text=generated_text(stderr))


def analyze(root, prefix='perf', campaign_label=None):
    pattern=name_pattern(prefix)
    discovered=[p for p in root.iterdir() if p.is_dir() and pattern.fullmatch(p.name)]
    pending=[p.name for p in discovered if not (p/'exit.json').exists()]
    runs=[load_run(p,pattern) for p in discovered if (p/'exit.json').exists()]
    policies={r['source_policy'] for r in runs if r['arm']=='B'}
    if len(policies)>1: raise ValueError('candidate source policies differ; use separate campaign directories/prefixes')
    for arm in 'AB':
        if len({r['binary_sha256'] for r in runs if r['arm']==arm})>1:
            raise ValueError(f'{arm} binary changes across corpora; separate campaigns required')
    by_corpus=collections.defaultdict(list)
    for run in runs: by_corpus[run['corpus']].append(run)
    report=dict(schema_version=2,campaign_label=campaign_label or root.name,campaign_root=str(root.resolve()),run_prefix=prefix,
                candidate_source_policy=next(iter(policies)) if policies else None,
                pending_runs=sorted(pending),corpora={},limitations=[
        'Conditional empirical block-bootstrap intervals reflect only these observed balanced blocks; they do not cover host/thermal uncertainty or unseen workloads.',
        'Bootstrap percentile endpoints use linear interpolation between exact ordered-draw outcomes.',
        'Two-block bootstrap has only four ordered draws and cannot establish a precise general population interval.',
        'CSV rates are rounded; geomeans weight each run and each block equally, not total elapsed time.',
        'Ordinary decode is gen_tps from the serial benchmark; no opportunistic MTP throughput inference.',
        'Cache stats are cumulative over warmup, measured fresh/append, decode and any restore/replay; they are not isolated prefill cache counters.',
        'RSS is sampled once per second over the entire process, including load/warmup; run maxima are sampled maxima, not allocation or a proven peak.',
        'Generated token IDs are unavailable: show-output emits decoded text only. Decoded text equality does not prove identical token IDs.',
        'Raw decoded text uses stderr quote delimiters, not structured escaping; unusual content resembling a closing diagnostic boundary can make parsing ambiguous.',
        'Gen64 append measurements restore a saved fresh-frontier snapshot; they differ from gen0 live-prefix attribution traces. Agent uses explicit 2 GiB snapshot cap; prefix replay is forbidden.',
        'Fixed prompt-only release omits cumulative cache diagnostics; absent counters are unavailable, not zero.',
        'Full frontier equality covers the two saved vocabulary rows, not all decode-step rows or complete internal state; separate state guards supply that evidence.',
        'Triage, cleared-cache and cross-document runs are excluded from every acceptance statistic.'])
    for corpus, corpus_runs in sorted(by_corpus.items()):
        identities={(r['fixture_sha256'],r['shader_sha256'],r['head']) for r in corpus_runs}
        if len(identities)!=1: raise ValueError(f'{corpus}: fixture/shader/head identities differ')
        for arm in 'AB':
            if len({r['binary_sha256'] for r in corpus_runs if r['arm']==arm})>1: raise ValueError(f'{corpus}: changing {arm} binary')
        if len({tuple(r['measured_generated_tokens']) for r in corpus_runs})!=1: raise ValueError(f'{corpus}: generation token counts differ')
        by_block=collections.defaultdict(list)
        for r in corpus_runs: by_block[r['block']].append(r)
        blocks=[]; incomplete=[]
        for number,group in sorted(by_block.items()):
            if {(r['arm'],r['rep']) for r in group}!={('A',1),('A',2),('B',1),('B',2)} or len(group)!=4:
                incomplete.append(number); continue
            ordered=sorted(group,key=lambda r:r['command_mtime_ns'])
            order=''.join(r['arm'] for r in ordered)
            if order not in ('ABBA','BAAB'): raise ValueError(f'{corpus}/b{number}: unbalanced order {order}')
            metrics={}
            for metric in group[0]['metrics']:
                a=geomean([r['metrics'][metric] for r in group if r['arm']=='A'])
                b=geomean([r['metrics'][metric] for r in group if r['arm']=='B'])
                metrics[metric]=dict(control_geomean_tps=a,candidate_geomean_tps=b,ratio=b/a,gain_pct=100*(b/a-1))
            blocks.append(dict(block=number,order=order,runs=[r['name'] for r in ordered],metrics=metrics))
        reference=next((r for r in sorted(corpus_runs,key=lambda r:r['name']) if r['arm']=='A'),None)
        exactness=[]
        if reference:
            for r in sorted(corpus_runs,key=lambda r:r['name']):
                for ctx,f in r['frontiers'].items():
                    ref=reference['frontiers'][ctx]
                    text=r['generated_text'].get(ctx); ref_text=reference['generated_text'].get(ctx)
                    exactness.append(dict(run=r['name'],reference=reference['name'],frontier=ctx,vocab=f['vocab'],
                                          f32_sha256=f['sha256'],f32_exact=f['f32_bytes']==ref['f32_bytes'],
                                          generated_text_present=text is not None,
                                          generated_text_exact=(text==ref_text) if text is not None and ref_text is not None else None))
        included_names={name for block in blocks for name in block['runs']}
        included=[r for r in corpus_runs if r['name'] in included_names]
        summaries={metric:summarize_ratios([b['metrics'][metric]['ratio'] for b in blocks]) for metric in blocks[0]['metrics']} if blocks else {}
        rss_summary={}
        stats_summary={}
        for arm in 'AB':
            arm_runs=[r for r in included if r['arm']==arm]
            maxima=[r['sampled_rss_mib_range'][1] for r in arm_runs if r['sampled_rss_mib_range']]
            rss_summary[arm]=dict(sampled_run_max_rss_mib_range=[min(maxima),max(maxima)] if maxima else None)
            stats=[r['cache_stats'] for r in arm_runs if r['cache_stats']]
            if stats:
                stats_summary[arm]={key:dict(min=min(s[key] for s in stats),max=max(s[key] for s in stats)) for key in set.intersection(*(set(s) for s in stats))}
        report['corpora'][corpus]=dict(expected_blocks=EXPECTED[corpus],complete_blocks=len(blocks),
             campaign_complete=len(blocks)==EXPECTED[corpus] and not incomplete,
             incomplete_blocks=incomplete,blocks=blocks,summaries=summaries,exactness=exactness,
             all_f32_exact=bool(exactness) and all(e['f32_exact'] for e in exactness),
             all_generated_text_exact=bool(exactness) and all(e['generated_text_exact'] is True for e in exactness),
             rss_summary=rss_summary,cache_stats_ranges=stats_summary,
             runs=[{k:v for k,v in r.items() if k!='frontiers'} for r in sorted(corpus_runs,key=lambda r:r['name'])])
    report['campaign_complete']=all(report['corpora'].get(corpus,{}).get('campaign_complete',False) for corpus in EXPECTED)
    report['missing_planned_runs']=[f'{prefix}-{corpus}-b{block}-{arm}{rep}' for corpus,count in EXPECTED.items() for block in range(1,count+1) for arm in 'AB' for rep in (1,2) if f'{prefix}-{corpus}-b{block}-{arm}{rep}' not in {r['name'] for r in runs}]
    return report


def markdown(report):
    lines=['# E4 balanced acceptance analysis','',f"Campaign: {report['campaign_label']}; candidate policy: {report['candidate_source_policy']}; root: `{report['campaign_root']}`.",'','Only completed balanced acceptance blocks enter timing statistics. A is the original source control; B is the 256 MiB candidate.','']
    for corpus,c in report['corpora'].items():
        lines += [f"## {corpus}",'',f"Completed blocks: {c['complete_blocks']}/{c['expected_blocks']}; campaign complete: {c['campaign_complete']}. Full frontier f32 equality: {c['all_f32_exact']}; generated text equality: {c['all_generated_text_exact']}.",'',
                  '| Metric | Aggregate gain | Conditional block-bootstrap 95% | Block range |','| --- | --- | --- | --- |']
        for metric,s in c['summaries'].items():
            low,high=s['conditional_block_bootstrap_95_gain_pct']; a,b=s['block_gain_range_pct']
            lines.append(f"| {metric} | {s['aggregate_gain_pct']:+.3f}% | {low:+.3f}…{high:+.3f}% | {a:+.3f}…{b:+.3f}% |")
        lines += ['','| Block | Order | Fresh gain | Append gain | Both-frontier ordinary decode gain |','| --- | --- | --- | --- | --- |']
        for b in c['blocks']:
            m=b['metrics']; lines.append(f"| {b['block']} | {b['order']} | {m['fresh_prefill_tps']['gain_pct']:+.3f}% | {m['append_prefill_tps']['gain_pct']:+.3f}% | {m['both_frontiers_ordinary_decode_geomean_tps']['gain_pct']:+.3f}% |")
        lines += ['',f"Sampled run maximum RSS ranges (MiB): {json.dumps(c['rss_summary'],sort_keys=True)}",'']
        snapshot_conditions=[r['snapshot_condition'] for r in c['runs']]
        if snapshot_conditions:
            caps=sorted({v['snapshot_cap_bytes'] for v in snapshot_conditions})
            payloads=[v['first_frontier_snapshot_bytes'] for v in snapshot_conditions]
            lines += [f"Append condition: snapshot restored after ordinary generation; no prefix replay. Snapshot caps: {caps}; first-frontier payload bytes: {min(payloads):,}…{max(payloads):,}.",'']
        candidate_stats=c['cache_stats_ranges'].get('B',{})
        if not candidate_stats:
            lines += ['Candidate cumulative cache counters: unavailable in this campaign.','']
        if candidate_stats:
            lines += ['| Candidate cumulative cache counter | Run range |','| --- | --- |']
            for key in ('allocated_bytes','mapped_bytes','owner_metadata_bytes','header_bytes','sets','slots','hits','misses','fills','evictions','stale_fills','invalidations','explicit_clears'):
                if key in candidate_stats:
                    value=candidate_stats[key]; lines.append(f"| {key} | {value['min']:,}…{value['max']:,} |")
            lines += ['']
    if report['pending_runs']: lines += ['Pending: '+', '.join(report['pending_runs']),'']
    lines += ['## Limits','']+['- '+v for v in report['limitations']]
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent)
    p.add_argument('--prefix',default='perf',help='acceptance run name prefix; campaigns never pool across roots/prefixes')
    p.add_argument('--campaign-label',help='human-readable separate experiment identity')
    p.add_argument('--json-out',type=Path)
    p.add_argument('--markdown-out',type=Path)
    a=p.parse_args()
    try: r=analyze(a.root,a.prefix,a.campaign_label)
    except (ValueError,KeyError,OSError) as error: p.error(str(error))
    json_out=a.json_out or a.root/'analysis/cache-acceptance.json'
    md_out=a.markdown_out or a.root/'analysis/cache-acceptance.md'
    json_out.parent.mkdir(parents=True,exist_ok=True); md_out.parent.mkdir(parents=True,exist_ok=True)
    json_out.write_text(json.dumps(r,indent=2)+'\n'); md_out.write_text(markdown(r))
    print(json.dumps({corpus:dict(complete_blocks=c['complete_blocks'],campaign_complete=c['campaign_complete'],summaries=c['summaries']) for corpus,c in r['corpora'].items()},indent=2))


if __name__=='__main__': main()
