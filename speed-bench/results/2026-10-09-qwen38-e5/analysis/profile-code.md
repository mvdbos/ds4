# E5 offline expert dispatch attribution

| Corpus / pass | Pos / T | Layers | Empty expert observations | Count CV range | Maximum expert-count range | Routed mid+down ms |
| --- | --- | --- | --- | --- | --- | --- |
| profile-code / measured | 0 / 8192 | 48 | 791 | 0.986…2.732 | 1292…4317 | 1381.349 |
| profile-code / measured | 8192 / 8192 | 48 | 1048 | 1.111…2.569 | 974…5623 | 1373.648 |
| profile-code / measured | 16384 / 512 | 48 | 12949 | 2.198…4.173 | 186…429 | 188.222 |
| profile-code / measured | 16896 / 2048 | 48 | 9612 | 2.082…4.206 | 734…1730 | 423.398 |
| profile-code / measured | 18944 / 8192 | 48 | 563 | 0.941…2.640 | 1137…4855 | 1411.157 |

| Corpus / pass / pos / T | Stage | Main tile widths / stripe caps | Active launch fraction | Token-lane utilization | Max stripe iterations |
| --- | --- | --- | --- | --- | --- |
| profile-code / measured / 0 / 8192 | mid | [64] / [32] | 0.0910 | 0.9061 | 3 |
| profile-code / measured / 0 / 8192 | down | [64] / [8] | 0.2779 | 0.9061 | 9 |
| profile-code / measured / 8192 / 8192 | mid | [64] / [32] | 0.0919 | 0.9064 | 3 |
| profile-code / measured / 8192 / 8192 | down | [64] / [8] | 0.2829 | 0.9064 | 11 |
| profile-code / measured / 16384 / 512 | mid | [64] / [8] | 0.0602 | 0.4709 | 1 |
| profile-code / measured / 16384 / 512 | down | [64] / [8] | 0.0602 | 0.4709 | 1 |
| profile-code / measured / 16896 / 2048 | mid | [64] / [8] | 0.1099 | 0.7536 | 4 |
| profile-code / measured / 16896 / 2048 | down | [64] / [8] | 0.1099 | 0.7536 | 4 |
| profile-code / measured / 18944 / 8192 | mid | [64] / [32] | 0.0910 | 0.9084 | 3 |
| profile-code / measured / 18944 / 8192 | down | [64] / [8] | 0.2835 | 0.9084 | 10 |

Skew alone does not qualify stable expert permutation. Exact token/route order and scatter/reduction identity must be preserved; sort/packing cost and end-to-end gains require measured candidate comparisons.

- Warmup is excluded by explicit JSONL marker where available, otherwise first/second pos0 minimum-layer session boundaries; measured groups are diagnostic only.
- Counts/skew are measured routing observations; they do not demonstrate GPU occupancy, critical path, or a scheduling speed gain.
- Permutation preserves counts and does not change tile padding, launched grids, or total tile work. Any gain depends on measured execution/cache behavior and added packing/sort/scatter cost.
- tiles_per_launch bounds parallel stripes, not work: each stripe loops over additional tiles. Counts above width*cap are not dropped.
- Empty launched threadgroups return early; their count is not wasted full-GEMM execution time.
- Token-lane padding is arithmetic lane capacity, not a measured time fraction.
- FIFO proxy bundles each expert as one indivisible job using replicated tile-iteration cost and arbitrary equal-worker counts; real striped groups are not indivisible. This is not a Metal scheduler or occupancy model and cannot estimate speedup.
- Current/ascending/descending proxy assumes expert-major order; real execution order, cache residency and parallel scheduling are unspecified.
- Profile bucket boundaries synchronize commands and counts readback adds separate synchronization; diagnostic rates are excluded from acceptance.
- MoE timing totals exclude attention, GDN and other prefill work; do not interpret their fractions as whole-prefill fractions.
- Observed tail kernels remain baseline; prior rejected tiny-tail changes are not counted as new opportunity.
- No scratch memory alias or reduction-order change is proposed by this routing analysis.
