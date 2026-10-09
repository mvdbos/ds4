#!/usr/bin/env python3
"""Strict diagnostic cost report for root-completed E8 requests (CPU parsing)."""
import argparse,json,pathlib
from decode_analysis import analyze

def report(x):
 out=['# E8 cycle costs: diagnostic attribution','','These copied-source/function-wall measurements are diagnostic only. No rate below qualifies an optimization; tracing/oracle I/O alter enclosing timing. Input is frozen raw public corpus, not chat/task-quality work.','', '| Run | Prefix / temp | Actual emitted / API-returned | Verify / fallback cycles | First accept / attempts | Second accept / proposals | Second conditional on first | Longest first-reject streak |','| --- | --- | --- | --- | --- | --- | --- | --- |']
 for q in x['runs']:
  r=q['result'];s=q['diagnostic_cycle_stats']
  if not s:continue
  pct=lambda v:'—' if v is None else f'{v:.2%}'
  first=f"{s['first_draft_accepted']}/{s['first_draft_attempts']} ({pct(s['first_draft_acceptance'])})"
  second=f"{s['second_draft_accepted']}/{s['second_draft_attempts']} ({pct(s['second_draft_acceptance'])})"
  out.append(f"| {pathlib.Path(q['run']).name} | {r['prefix']} / {r['temperature']} | {r['generated_tokens']} / {r.get('api_returned_tokens','unavailable')} | {s['verify_cycles']} / {s['plain_fallback_cycles']} | {first} | {second} | {pct(s['second_acceptance_conditional_on_first'])} | {s['longest_first_draft_rejection_streak']} |")
 out+=['','| Run | Cycle wall ms | Trunk/verify ms | Predictor ms | Chain ms | Restore ms | Nested embedding ms / cycle-wall fraction | Nested embedding / predictor+chain |','| --- | --- | --- | --- | --- | --- | --- | --- |']
 for q in x['runs']:
  s=q['diagnostic_cycle_stats']
  if not s:continue
  p=s['spans_ms_sum'];out.append(f"| {pathlib.Path(q['run']).name} | {s['wall_ms']:.3f} | {p['verify']:.3f} | {p['draft']:.3f} | {p['chain']:.3f} | {p['restore']:.3f} | {p['embedding_cpu_upload']:.3f} / {s['embedding_fraction_of_internal_wall']:.4%} | {s['embedding_fraction_of_predictor_and_chain_wall']:.4%} |")
 out+=['','| Run | Engine open ms (separate) | Session create ms | Full prefill ms | Decode ms (diagnostic) | Request window ms | Generated IDs first mismatch vs oracle | Same-prefix differing / compared rows | Different-prefix rows | Internal stop / matched-policy oracle valid |','| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
 for q in x['runs']:
  r=q['result'];out.append(f"| {pathlib.Path(q['run']).name} | {r['engine_open_ms']:.3f} | {r['session_create_ms']:.3f} | {r['prefill_ms']:.3f} | {r['decode_ms']:.3f} | {r['request_ms']:.3f} | {r['oracle_token_first_mismatch']} | {r['oracle_mismatch_rows']} / {r['oracle_same_prefix_rows']} | {r['oracle_different_prefix_rows']} | {r['internal_stop_tokens']} / {r['oracle_matching_stop_policy_valid']} |")
 out+=['','Embedding CPU+upload is nested inside predictor/chain and cannot be added again. Trunk includes existing encode/wait/readback; host spans are not pure GPU kernel time or a complete exclusive decomposition. Rejection restores already swap buffers. Second-proposal denominator includes deep cycles whose first draft was rejected; conditional second acceptance uses only accepted first drafts in those second-proposal cycles, excluding shallow cycles under auto depth.','', 'Oracle numerical interpretation ends at first token divergence. Later rows have different histories. Internal unmasked stop proposals invalidate matching-policy ignore-stop oracle claims. Nonzero-temperature ordinary/MTP continuations are not expected to agree under the retained opportunistic policy.','']+[f'- {p}' for p in x['limits']]
 return '\n'.join(out)+'\n'
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('runs',nargs='+',type=pathlib.Path);p.add_argument('--json-out',type=pathlib.Path,required=True);p.add_argument('--markdown-out',type=pathlib.Path,required=True);a=p.parse_args();x=analyze(a.runs);a.json_out.write_text(json.dumps(x,indent=2)+'\n');a.markdown_out.write_text(report(x))
