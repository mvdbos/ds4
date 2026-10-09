# Campaign statistics — existing observations only

CPU audit; no model/GPU/server run. Reproduce with `python3 work/qwen38-campaign/analyze_campaign.py`.

The fully warmed Q4 result is the primary speed evidence. All four balanced blocks favor Q4. Cold process runs are separate because first-prefill dispatch can include lazy specialized Metal pipeline compilation.

| Experiment | Runs / blocks | Paired prefill gain | Conditional empirical95% range | Block gains |
|---|---:|---:|---:|---|
| e2-q4-warm-ab | 16 / 4 | +2.376% | +2.172% to +2.660% | +2.789%, +2.123%, +2.273%, +2.321% |
| e2-q4-code-ab | 8 / 2 | +2.274% | +2.147% to +2.401% | +2.147%, +2.401% |
| e2-warm-aa | 4 / 1 | -1.829% | Unavailable: one block | -1.829% |
| e2-q4-ab | 16 / 4 | +2.642% | +2.298% to +3.187% | +3.446%, +2.475%, +2.413%, +2.239% |
| e2-mx-ab | 8 / 2 | +0.250% | -0.195% to +0.697% | +0.697%, -0.195% |
| e3-hc | 8 / 2 | -1.481% | -3.443% to +0.521% | -3.443%, +0.521% |
| e2-tails | 8 / 2 | +0.345% | -0.594% to +1.293% | +1.293%, -0.594% |

Warmed Q4 prefill time ratio is 0.976789604, giving +2.376% throughput; the four-block empirical bootstrap range is conditional and discrete. Its driver sampled interval transforms to +2.172%–+2.660%. Decode changes -0.061%, with empirical range -0.394% to +0.273%; no meaningful decode regression established.

Warm A/A used the baseline shader in both arms yet produced a false−1.83% prefill difference in one block. Its interval is unavailable. This is a warning against interpreting the Q4 conditional interval as all-host uncertainty; four blocks cannot model all thermal, scheduling and session noise. Do not pool cold/warm observations or use cold donor gains as incremental steady-state evidence.

Reject MX: about+0.25% paired prefill with interval crossing zero. Reject tails: aggregate+0.3444% but its two block signs disagree, with interval crossing zero. Reject HC: aggregate−1.4970%, although its two block signs also disagree; no demonstrated benefit. Paired geometric and aggregate throughput estimators differ slightly and are labeled separately in JSON.

Correctness: timing runs compare all frontier logits reconstructed asfloat32 and rendered greedy text; they do not themselves verify every decode row or state. The independent Q4 guard passed two full serialized payloads (16K and16K+512) and128 ordinary decode full-vocabulary rows, exact token IDs/positions, and save→load→resave. Persisted payload includes active KV/indexer/block caches, GDN recurrent/conv state, PLE histories, tokens/position and logits; ephemeral MTP verifier/scratch state is outside this claim. Other candidates have final-logit exactness only in their reported harness.

| Warmed Q4 run | Arm | Prefill seconds | Decode seconds | Whole child seconds |
|---:|---|---:|---:|---:|
| 1 | A | 10.618895 | 1.210974 | 29.256447 |
| 2 | B | 10.405314 | 1.201652 | 31.295028 |
| 3 | B | 10.576054 | 1.200075 | 29.389852 |
| 4 | A | 10.947627 | 1.197829 | 29.824233 |
| 5 | B | 11.428253 | 1.231954 | 31.367672 |
| 6 | A | 11.613763 | 1.234806 | 31.759140 |
| 7 | A | 11.543149 | 1.238151 | 31.666882 |
| 8 | B | 11.247340 | 1.234806 | 31.063763 |
| 9 | A | 11.488353 | 1.211892 | 31.451824 |
| 10 | B | 11.199748 | 1.226054 | 30.845901 |
| 11 | B | 11.201050 | 1.218351 | 30.835581 |
| 12 | A | 11.421640 | 1.221141 | 31.424832 |
| 13 | B | 11.157419 | 1.220675 | 30.877588 |
| 14 | A | 11.397010 | 1.217193 | 31.340088 |
| 15 | A | 11.355461 | 1.213730 | 31.263815 |
| 16 | B | 11.078879 | 1.218120 | 30.678544 |

First→last within-arm trends (descriptive, not evidence of a causal thermal effect):
- e2-q4-warm-ab A: prefill 10.6189→11.3555s (+6.94% time); whole child 29.256→31.264s.
- e2-q4-warm-ab B: prefill 10.4053→11.0789s (+6.47% time); whole child 31.295→30.679s.
- e2-q4-code-ab A: prefill 10.2072→10.5059s (+2.93% time); whole child 29.647→30.084s.
- e2-q4-code-ab B: prefill 10.1578→10.3320s (+1.71% time); whole child 28.967→29.595s.
- e2-warm-aa A: prefill 10.5013→10.9742s (+4.50% time); whole child 31.854→29.967s.
- e2-warm-aa B: prefill 10.8604→11.0152s (+1.43% time); whole child 29.701→30.142s.
- e2-q4-ab A: prefill 10.8461→10.5329s (-2.89% time); whole child 17.564→17.058s.
- e2-q4-ab B: prefill 10.3459→10.2847s (-0.59% time); whole child 19.264→16.868s.
- e2-mx-ab A: prefill 10.4485→10.6692s (+2.11% time); whole child 16.727→17.333s.
- e2-mx-ab B: prefill 10.4964→10.5941s (+0.93% time); whole child 19.076→17.295s.

Whole child includes engine initialization/residency, untimed warmup and teardown; CSV component times exclude those. Reconstructing seconds from two-decimal tps is approximate. JSON preserves every run duration, block ratio, input SHA256 and manifest binary/shader/fixture/model identities; supplied model hash retains historical-not-reverified status. Do not treat whole-child trend as pure kernel time.

Warmed timing binary SHA256 `e95b5a491d858084cd20ce68e0579873efd2761735c857d0743b80c6a5ad1178`; baseline shader `13224aeae23802defef678877146ae8047a45c2d1be824361efa2f4f5aa25b28`; Q4 shader `dff0b9e48e5d55b68a818d4ccc28ea3468ecd464b8eff83cf426dcb9a102b4cf`. Full identities for all source-driver campaigns are in campaign-statistics.json; HC/tails raw logs do not independently carry binary/source hashes, so root report must link their build identities.
