#!/usr/bin/env python3
"""Summarize existing native-frontier PLE traces (CPU only)."""
import json
from pathlib import Path
import re
root=Path(__file__).resolve().parent
result={'scope':'Existing cold-process native frontier exactness guard, gen_tokens=0; not decode performance or paired speed evidence.', 'arms':{}}
for arm in ('baseline','q4'):
 folder=root/f'e2-native-{arm}'; text=(folder/'run-01-A/stderr').read_text()
 rows=json.loads((folder/'results.json').read_text())
 traces=[dict(pos=int(p),count=int(c),read_ms=float(r),join_ms=float(j),ready=int(ok)) for p,c,r,j,ok in re.findall(r'Qwen PLE prefetch pos=(\d+) count=(\d+) read_ms=([0-9.]+) join_ms=([0-9.]+) ready=(\d+)',text)]
 csv_sec=sum(int(r['prefill_tokens'])/float(r['prefill_tps']) for r in rows)
 reads=[t['read_ms'] for t in traces]; joins=[t['join_ms'] for t in traces]
 result['arms'][arm]={'count':len(traces), 'ready_count':sum(t['ready'] for t in traces),
  'read_ms_sum':sum(reads), 'read_ms_max':max(reads), 'join_ms_sum':sum(joins), 'join_ms_max':max(joins),
  'csv_prefill_seconds_approx':csv_sec, 'observed_join_wait_fraction_approx':sum(joins)/1000/csv_sec,
  'observed_join_wait_percent_approx':100*sum(joins)/1000/csv_sec,
  'frontiers':[{k:r[k] for k in ('ctx_tokens','prefill_tokens','prefill_tps','gen_tokens')} for r in rows],
  'traces':traces}
result['limits']=['Join sum is observed residual consumer wait only, not all PLE/staging cost.',
 'Worker service read sum is overlapped; never add to GPU wall time or claim removable time.',
 'First chunk of each session-sync segment stages synchronously; single512 append launches no next-chunk reader. These costs are absent from join traces.',
 'Trace logs and cold-process dispatch compilation may perturb times; no uninstrumented paired speed claim.',
 'Approximate fraction uses CSV tps rounded to two decimals; min observable exposure floor, not total PLE bottleneck bound.']
(root/'native-ple-summary.json').write_text(json.dumps(result,indent=2)+'\n')
lines=['# Existing native-frontier PLE trace audit','','No new GPU/model/server run. Long guards used zero decode tokens; exact frontier f32 at131072/245760/246272 is correctness evidence, not decode performance.','','| Arm | Joins | Worker reads sum/max(ms) | Join waits sum/max(ms) | Approx prefill(s) | Observed join wait % |','|---|---:|---:|---:|---:|---:|']
for arm,s in result['arms'].items():
 lines.append(f"| {arm} | {s['count']} | {s['read_ms_sum']:.3f} / {s['read_ms_max']:.3f} | {s['join_ms_sum']:.3f} / {s['join_ms_max']:.3f} | {s['csv_prefill_seconds_approx']:.3f} | {s['observed_join_wait_percent_approx']:.6f}% |")
lines += ['',*result['limits'],'','The tiny exposed join total argues against a wait-removal gain on these warm filesystem conditions. It does not bound first-chunk PLE staging or512-tail staging; separate host-staging diagnostics are required before E4 caching/coalescing. E5 histogram/dispatch skew and E6 scan buckets remain missing evidence. Reproduce with analyze_native_ple.py; raw trace rows retained in JSON.']
(root/'native-ple-summary.md').write_text('\n'.join(lines)+'\n')
print('\n'.join(lines[:9]))
