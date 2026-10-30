# C1: Q8_0 hyper-connection mixers — 30 October 2026

Experiment C1 of [QWEN38_DECODE_IMPROVEMENTS.md](../../../docs/QWEN38_DECODE_IMPROVEMENTS.md).
Model `gguf/Qwen3.8-Flash-Next-Q4-HCQ8.gguf` from
`gguf-tools/qwen4_retype_hc_q8.py` (200 mixers, n-gram table kept last and
page-aligned). Binary `qwen-decode-c1` (A1 plus the Q8_0 prefill GEMM) for
both arms. Quality from battery2, speed from
[`battery3.sh`](../2026-10-30-qwen38-lookup-b0/battery3.sh); the first speed
attempt failed on the unaligned first GGUF and is excluded.

Quality (`raw/c1-*-compare.txt`, paired case bootstrap, 20,000 resamples):

| Set | ΔNLL Q8 − F16 | 95% interval | Case wins Q8/F16 |
| --- | ---: | --- | --- |
| Short (100) | +0.00010 | [−0.00119, +0.00133] | 43/57 |
| Long (12) | −0.00029 | [−0.00189, +0.00133] | 6/6 |
| Long, continued prefill 1 | −0.00037 | [−0.00204, +0.00139] | 7/5 |
| Agent replay (21, 60K–220K) | +0.00170 | [−0.00141, +0.00429] | 10/11 |

Speed, ABBA: plain 16K 53.85 → 54.02 (+0.3%), MTP 16K 68.12 → 67.47
(−1.0%), prefill 16K 1,355 → 1,414 (within the control spread); the
per-token mixer path (`DS4_QWEN4_HC_Q8_NO_GEMM=1`) prefills at ≈465 tok/s.
Verdict: no decode gain; dropped.
