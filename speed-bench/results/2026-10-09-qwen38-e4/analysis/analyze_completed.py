#!/usr/bin/env python3
"""Generate offline reports for completed attribution probes only."""
import csv
import json
import re
from pathlib import Path
from trace_analysis import analyze, stage_bounds, workload_bounds, markdown

root=Path(__file__).resolve().parent.parent
runs=['probe-code-1','probe-code-2','probe-text','probe-metal','probe-agent']
paths=[]; stage_times={}; pass_times={}
for run in runs:
    folder=root/run
    status=folder/'exit.json'
    if not status.exists() or json.loads(status.read_text())['returncode'] != 0:
        continue
    trace=folder/'trace.jsonl'
    if not trace.exists(): continue
    paths.append(trace)
    rows=list(csv.DictReader((folder/'raw.csv').open()))
    if len(rows)!=2: raise ValueError(f'{run}: expected fresh + append CSV')
    fresh,append=[int(r['prefill_tokens'])/float(r['prefill_tps'])*1000 for r in rows]
    stage_times[str(trace)]={'measured':{'fresh':fresh,'append':append}}
    warm=re.search(r'diagnostic-warmup:.*seconds=([0-9.]+)',(folder/'stderr').read_text())
    pass_times[str(trace)]={'measured':fresh+append}
    if warm: pass_times[str(trace)]['warm']=float(warm.group(1))*1000
if not paths: raise SystemExit('No successful completed probe traces')
out=root/'analysis'
(out/'stage-wall-times.json').write_text(json.dumps(stage_times,indent=2)+'\n')
(out/'pass-wall-times.json').write_text(json.dumps(pass_times,indent=2)+'\n')
r=analyze(paths,[0,64,256,512])
r['stage_amdahl']=stage_bounds(r,stage_times)
r['workload_amdahl']=workload_bounds(r,pass_times)
r['limitations'].append('Measured wall denominators reconstruct tokens/tps from rounded CSV rates; warm whole-pass wall uses stderr timer.')
(out/'row-attribution.json').write_text(json.dumps(r,indent=2)+'\n')
(out/'row-attribution.md').write_text(markdown(r))
print(json.dumps({'completed_runs':[p.parent.name for p in paths],'totals':r['totals'],'measured_stage_bounds':r['stage_amdahl']},indent=2))
