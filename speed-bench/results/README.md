# Compact Qwen3.8 optimization evidence

Supporting results for the completed 9 October 2026 campaign on M5 Max, resident
Q4 and one session at a time. The [execution report](../../docs/QWEN38_PREFILL_EXECUTION.md)
and [cumulative local comparison](../../docs/QWEN38_LOCAL_IMPROVEMENTS.md) contain
the decisions, qualifications and measured gains.

| Experiment | Analysis and results |
| --- | --- |
| E0–E3: controls, cache audit, Q4/MXFP4/tails/HC | [Statistics](2026-10-09-qwen38-campaign/campaign-statistics.md), [structured timings](2026-10-09-qwen38-campaign/campaign-statistics.json), [final guard audit](2026-10-09-qwen38-campaign/final-guard-audit.md) |
| E4: PLE row cache | [Acceptance](2026-10-09-qwen38-e4/analysis/cache-acceptance.md), [decision](2026-10-09-qwen38-e4/analysis/default-cache-decision.json), [row attribution](2026-10-09-qwen38-e4/analysis/row-attribution.md) |
| E5: expert scheduling | [Profile conclusion](2026-10-09-qwen38-e5/analysis/profile-conclusion.md), [replay results](2026-10-09-qwen38-e5/analysis/replay-results.md) |
| E6: GDN/NSG | [Attribution](2026-10-09-qwen38-e6/analysis/all.md), [NSG screen](2026-10-09-qwen38-e6/analysis/nsg-screen.md) |
| E7: prompt checkpoints | [Balanced timing block](2026-10-09-qwen38-e7/analysis/release-abba.md), [structured timings](2026-10-09-qwen38-e7/analysis/release-abba.json), [qualification](2026-10-09-qwen38-e7/near-tail/qualification.md), [accepted patch audit](2026-10-09-qwen38-e7/accepted-patch-audit.json) |
| E8: decode/MTP | [Baseline oracle](2026-10-09-qwen38-e8/analysis/oracle-code16.md), [sampled costs](2026-10-09-qwen38-e8/analysis/default-sampled-costs.md) |
| 30 October decode baseline | [Plain/MTP control and per-token timing](2026-10-30-qwen38-decode-baseline/README.md), [measurement script](2026-10-30-qwen38-decode-baseline/measure-decode.sh); plan in [QWEN38_DECODE_IMPROVEMENTS.md](../../docs/QWEN38_DECODE_IMPROVEMENTS.md) |
| 30 October A2 gate (decode PLE overlap) | [Exactness and timing](2026-10-30-qwen38-decode-a2/README.md) |
| 30 October C1 (Q8_0 mixers, dropped) | [Quality and speed](2026-10-30-qwen38-decode-c1/README.md) |
| 30 October B0/B1 (prompt lookup) | [Offline sizing and model runs](2026-10-30-qwen38-lookup-b0/README.md) |
| 30 October A1 gate (#1238 exact subset) | [Exactness and ABBA timing](2026-10-30-qwen38-decode-a1/README.md), [gate script](2026-10-30-qwen38-decode-a1/gate.sh), [analysis](2026-10-30-qwen38-decode-a1/analysis.txt) |

[archive-manifest.json](archive-manifest.json) lists every archived result with
its size and SHA-256. Verify the selected original bytes with:

```sh
python3 speed-bench/results/verify_archive.py
```

The supporting set is approximately 2 MB. Root build/test logs, finite
model/API pass/fail summaries and analysis scripts are included. Original
failed/incomplete summaries are preserved alongside corrected validation.

Raw traces, request/response bodies, full logits/state/oracle arrays, caches,
binaries, copied source trees and large detailed profiles remain local and
ignored. These selected summaries do not replace those raw numerical oracles;
a fresh clone can inspect the decisions and bounded results but must regenerate
excluded raw data to repeat their byte comparisons. Historical paths and
source pins are retained as recorded. Existing September PLE measurements are
also preserved in the tracked [PLE report](../../docs/archive/PLE-prefetch-results.md)
and [performance page](../../docs/QWEN38_PERFORMANCE_HEADROOM.md).
