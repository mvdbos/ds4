# E8 16K code: existing greedy baseline oracle and cycle attribution

Both current-MTP depths emit128 tokens and diverge from serial token IDs at zero-based generated index119. Before that divergence, depth2 differs in66/68 same-prefix boundary rows (first consumed boundary2, max absolute2.02186334); depth3 differs in49/51 (first boundary2, max absolute0.757647038). The later5/3 compared boundaries follow different token histories and are not numerical-equivalence comparisons. Internal stop count0 and matching stop-policy validitytrue for both. This is a baseline behavior finding; no numerical fix or reference change is applied.

| Existing depth | API cycles / emitted tokens | First accepted / attempts | Second accepted / proposals | Second conditional on first | Internal cycle wall ms | Trunk wall ms | Predictor catch-up ms | Chain ms | Restore ms | Nested embedding ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 72 / 128 | 56/70 (80.0%) | — | — | 1799.276 | 1642.067 | 151.715 | 0.000 | 0.005 | 0.186 |
| 3 | 53 / 128 | 42/52 (80.8%) | 33/52 (63.5%) | 78.6% | 1779.739 | 1498.155 | 168.228 | 100.775 | 0.002 | 0.529 |

Depth2 has2 plain fallback API calls (startup/tail), depth3 has1. Longest first-draft rejection streak is6 for both. Depth3 commits2.415 tokens/API cycle versus1.778 at depth2, but its cycle cost is also larger:33.580 versus24.990ms mean internal wall. These are single diagnostic requests, not independent repeated performance observations.

CPU embedding+upload is only0.0103% of depth2 internal cycle wall (0.123% of predictor wall), and0.0297% of depth3 wall (0.197% of predictor+chain wall). This narrow observed host span does not support a large gain from eliminating CPU gathering by itself. It excludes GPU staging/norm work; a GPU replacement still needs identical quantization rounding. Depth3 chain time is5.66% of internal wall, identifying a submission/compute region to inspect, not a removable-time or speedup estimate.

Existing swap restores cost0.005/0.002ms total; they are already cheap in this workload. Trunk/verify walls dominate91.3%/84.2%, with existing GPU encode/waits included. The full predictor history remains unprimed in the local baseline. A future priming proposal would add prefill cost and could change opportunistic proposal acceptance; no such candidate is implemented.

All request/decode rates in the underlying JSON are diagnostic: full-row readback/file comparison and internal trace emission perturb timing. Plain serial API evaluation totals2400.273ms for128 tokens; this is descriptive cost context, not a paired acceptance ratio. Fresh request windows include session creation/prefill/sampling/decode; engine opening, disposable warmup, reporting and final free remain separate. The raw public corpus is not a chat/task-quality benchmark.

The original-engine depth2 oracle independently reproduces every oracle metric/count and byte-identical generated token IDs from the clock-observer run. The mismatch predates timing instrumentation. This does not identify its layer/kernel cause; that requires a separate controlled layer oracle.
