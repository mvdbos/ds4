#!/usr/bin/env python3
"""Offline request/cycle summary. Never schedules model or server work."""
import argparse,collections,json,math,pathlib,statistics

def load(run):
 m=json.loads((run/'command.json').read_text());r=json.loads((run/'measured.result.json').read_text());ex=json.loads((run/'exit.json').read_text())
 if ex['returncode']!=0:raise ValueError(f'{run}: nonzero exit')
 if r['mode']!=m['mode'] or r['prefix']!=m['prefix']:raise ValueError('manifest/result disagreement')
 for key in ('temperature','top_k','top_p','min_p','seed','ignore_eos'):
  if key in r and key in m['sampling'] and not math.isclose(float(r[key]),float(m['sampling'][key]),rel_tol=1e-6,abs_tol=1e-8):raise ValueError('manifest/result sampling disagreement')
 if 'requested_tokens' in r and r['requested_tokens']!=m['gen']:raise ValueError('manifest/result generation disagreement')
 cycles=[json.loads(q) for q in (run/'measured.cycles.jsonl').read_text().splitlines()]
 if len(cycles)!=r['cycles'] or sum(q['committed'] for q in cycles)!=r['generated_tokens']:raise ValueError('cycle token conservation')
 for i,q in enumerate(cycles):
  if q['committed']<0 or q['committed']>3 or q['eval_ms']<0:raise ValueError('invalid API cycle')
  if q.get('api_returned_tokens',q['committed'])<q['committed']:raise ValueError('emitted exceeds API return')
  if 'cycle' in q and q['cycle']!=i:raise ValueError('API cycle ordering')
 if 'api_returned_tokens' in r and sum(q.get('api_returned_tokens',q['committed']) for q in cycles)!=r['api_returned_tokens']:raise ValueError('API returned-token conservation')
 ids=json.loads((run/'measured.tokens.json').read_text())
 if len(ids)!=r['generated_tokens']:raise ValueError('token count mismatch')
 if 'vocab' in r and any(type(t)!=int or not 0<=t<r['vocab'] for t in ids):raise ValueError('token value/range')
 tracefile=run/'mtp.jsonl';trace=[json.loads(q) for q in tracefile.read_text().splitlines()] if tracefile.exists() else []
 stats=None
 if trace:
  if any(q['phase']!='measured' or not q['ok'] for q in trace):raise ValueError('invalid diagnostic trace')
  if len(trace)!=r['cycles']:raise ValueError('Internal trace/API cycle count mismatch')
  if all('returned_tokens' in q for q in trace) and sum(q['returned_tokens'] for q in trace)!=r.get('api_returned_tokens',r['generated_tokens']):raise ValueError('Internal/API returned-token conservation')
  for i,q in enumerate(trace):
   if 'sequence' in q and q['sequence']!=i+1:raise ValueError('Internal cycle ordering')
   if not math.isfinite(q['wall_ms']) or q['wall_ms']<0 or any(not math.isfinite(v) or v<0 for v in q['spans_ms'].values()):raise ValueError('invalid diagnostic wall')
   if q['accepted_first']>q['attempted_first'] or q['accepted_second']>q['attempted_second'] or q['accepted_second']>q['accepted_first']:raise ValueError('Per-cycle acceptance conservation')
  attempts=sum(q['attempted_first'] for q in trace);second=sum(q['attempted_second'] for q in trace);accepts=sum(q['accepted_first'] for q in trace);accepts2=sum(q['accepted_second'] for q in trace)
  deep_first_accepts=sum(q['accepted_first'] for q in trace if q['attempted_second'])
  if accepts>attempts or accepts2>second:raise ValueError('acceptance conservation')
  longest=streak=0
  for q in trace:
   if q['attempted_first']:streak=0 if q['accepted_first'] else streak+1;longest=max(longest,streak)
  sums={k:sum(q['spans_ms'][k] for q in trace) for k in trace[0]['spans_ms']}
  stats={'internal_cycles':len(trace),'verify_cycles':attempts,'plain_fallback_cycles':len(trace)-attempts,'first_draft_attempts':attempts,'first_draft_accepted':accepts,'first_draft_acceptance':accepts/attempts if attempts else None,'second_draft_attempts':second,'second_draft_accepted':accepts2,'second_draft_acceptance':accepts2/second if second else None,'longest_first_draft_rejection_streak':longest,'wall_ms':sum(q['wall_ms'] for q in trace),'spans_ms_sum':sums,'nested_embedding_ms':sums['embedding_cpu_upload'],'note':'Embedding is nested in draft/chain, not additive. Existing GPU waits only; measured host function walls are not pure GPU kernel time. Event emission overhead lies outside internal wall but inside enclosing API eval.'}
  wall=stats['wall_ms'];pred=sums['draft']+sums['chain']
  stats.update({'span_fraction_of_internal_wall':{k:v/wall if wall else None for k,v in sums.items()},'embedding_fraction_of_predictor_and_chain_wall':sums['embedding_cpu_upload']/pred if pred else None,'embedding_fraction_of_internal_wall':sums['embedding_cpu_upload']/wall if wall else None,'first_draft_accepted_in_second_proposal_cycles':deep_first_accepts,'second_acceptance_conditional_on_first':accepts2/deep_first_accepts if deep_first_accepts else None,'whole_internal_cycle_mean_ms':wall/len(trace),'wall_ms_per_emitted_token':wall/r['generated_tokens'] if r['generated_tokens'] else None})
 return {'run':str(run),'manifest':m,'result':r,'token_ids':ids,'diagnostic_cycle_stats':stats}

def analyze(paths):
 runs=[load(p) for p in paths];pairs=[];grouped=collections.defaultdict(list)
 for q in runs:
  m=q['manifest'];protocol=(m['fixture_sha256'],m['source_sha256'],m['shader_sha256'],m['warm_gen'],m['diagnostic_kind']);k=(m['corpus'],m['prefix'],m['gen'],json.dumps(m['sampling'],sort_keys=True),m['diagnostic'],m['block'],protocol);grouped[k].append(q)
 for k,rs in grouped.items():
  plain=[q for q in rs if q['manifest']['mode']=='plain'];mtp=[q for q in rs if q['manifest']['mode']=='mtp']
  if not plain or not mtp:continue
  for arm in (plain,mtp):
   if len({q['manifest']['binary_sha256'] for q in arm})!=1:raise ValueError('Mixed build identity within same arm/protocol/block')
  # Balanced root schedules may have two observations of each mode in a block.
  # Ratios are descriptive unless an explicit repeated-block campaign exists.
  if len({q['manifest']['depth_policy'] for q in mtp})!=1:continue
  def rate(metric,items):
   values=[q['result'][metric] for q in items]
   return math.exp(statistics.mean(map(math.log,values))) if all(v>0 for v in values) else None
  a,b=plain[0],mtp[0];ai,bi=a['token_ids'],b['token_ids'];first=next((i for i,(u,v) in enumerate(zip(ai,bi)) if u!=v),None)
  same=ai==bi
  ratios={metric:rate(metric,mtp)/rate(metric,plain) if rate(metric,mtp) and rate(metric,plain) else None for metric in ('decode_tps','request_generated_tps')}
  pairs.append({'corpus':k[0],'prefix':k[1],'requested_tokens':k[2],'sampling':json.loads(k[3]),'diagnostic':k[4],'block':k[5],'plain_observations':len(plain),'mtp_observations':len(mtp),'depth_policy':b['manifest']['depth_policy'],'protocol_identity':{'fixture_sha256':k[6][0],'source_sha256':k[6][1],'shader_sha256':k[6][2],'warm_gen':k[6][3],'diagnostic_kind':k[6][4],'plain_binary_sha256':a['manifest']['binary_sha256'],'mtp_binary_sha256':b['manifest']['binary_sha256']},'mtp_vs_plain_throughput_ratio':ratios,'first_pair_token_ids_identical':same,'first_pair_first_mismatch':first,'first_pair_length_difference':len(bi)-len(ai),'interpretation':'Greedy mismatch is a separate baseline behavior/correctness result.' if json.loads(k[3])['temperature']==0 and not same else 'Nonzero-temperature opportunistic MTP need not equal ordinary sampling; same seed is not a distribution or quality equivalence gate.' if json.loads(k[3])['temperature']>0 else 'Exact token equality does not establish bitwise logit equality.'})
 return {'schema':1,'runs':runs,'within_block_comparisons':pairs,'limits':['No pooling across corpora/context/sampling/depth/diagnostic and acceptance conditions.','Ignore-stop matching-policy oracle is invalid if an internal stop draft was accepted, even if other same-prefix rows agree. API-returned versus emitted counts can differ at a stop; this harness frees that session rather than modeling server stop-boundary rewind.','Cycle repetitions are sequential parts of one request, not statistical observations.','Early EOS changes work/output lengths; fixed-size ignore-EOS runs are explicitly diagnostic conditions.','Fresh request throughput includes session creation/prefill/sampling/decode. Startup engine load/weight warming and disposable pipeline warmup are separate.','Nonzero-temperature output equality to ordinary sampling is not expected for the chosen nonexact policy. Task quality requires separate completed-task evaluation.','Any greedy serial/verify mismatch is flagged before performance retention; no numerical fixes are implemented here.']}

def markdown(x):
 out=['# E8 ordinary / opportunistic MTP measurements','','| Run | Mode | Prefix | Temp | Generated | Cycles | Tokens/cycle | Decode tok/s | Request generated tok/s | Diagnostic |','| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
 for q in x['runs']:
  r=q['result'];out.append(f"| {pathlib.Path(q['run']).name} | {r['mode']} | {r['prefix']} | {r['temperature']} | {r['generated_tokens']} | {r['cycles']} | {r['tokens_per_cycle']:.3f} | {r['decode_tps']:.3f} | {r['request_generated_tps']:.3f} | {r['diagnostic']} |")
 out+=['']+[f'- {s}' for s in x['limits']]
 return '\n'.join(out)+'\n'
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('runs',nargs='+',type=pathlib.Path);p.add_argument('--json-out',type=pathlib.Path,required=True);p.add_argument('--markdown-out',type=pathlib.Path,required=True);a=p.parse_args();x=analyze(a.runs);a.json_out.write_text(json.dumps(x,indent=2)+'\n');a.markdown_out.write_text(markdown(x))
