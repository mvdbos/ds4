# Existing native-frontier PLE trace audit

No new GPU/model/server run. Long guards used zero decode tokens; exact frontier f32 at131072/245760/246272 is correctness evidence, not decode performance.

| Arm | Joins | Worker reads sum/max(ms) | Join waits sum/max(ms) | Approx prefill(s) | Observed join wait % |
|---|---:|---:|---:|---:|---:|
| baseline | 28 | 22094.363 / 926.421 | 0.348 / 0.063 | 170.240 | 0.000204% |
| q4 | 28 | 21951.619 / 807.937 | 0.299 / 0.018 | 168.279 | 0.000178% |

Join sum is observed residual consumer wait only, not all PLE/staging cost.
Worker service read sum is overlapped; never add to GPU wall time or claim removable time.
First chunk of each session-sync segment stages synchronously; single512 append launches no next-chunk reader. These costs are absent from join traces.
Trace logs and cold-process dispatch compilation may perturb times; no uninstrumented paired speed claim.
Approximate fraction uses CSV tps rounded to two decimals; min observable exposure floor, not total PLE bottleneck bound.

The tiny exposed join total argues against a wait-removal gain on these warm filesystem conditions. It does not bound first-chunk PLE staging or512-tail staging; separate host-staging diagnostics are required before E4 caching/coalescing. E5 histogram/dispatch skew and E6 scan buckets remain missing evidence. Reproduce with analyze_native_ple.py; raw trace rows retained in JSON.
