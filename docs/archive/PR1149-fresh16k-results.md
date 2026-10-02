# DS4 PR #1149: fresh-16K attention A/B on M5 Max

**Date:** 2026-09-29  
**Host:** Apple M5 Max, 128 GiB; macOS 26.6.2 (25G83)  
**Code:** [antirez/ds4 PR #1149](https://github.com/antirez/ds4/pull/1149), head `c97a1a98259f1846008100c397007a626d628de8`  
**Binary:** `speed-bench/metal_prefill_variant_bench`, SHA-256 `425be09d836125193bdfb49972426c9f67f2b538607f41f657a66299e9f3b91d`

## Result

On this Qwen3.8 Flash-Next Q4 fresh-16,384-token prompt, the PR's NAX attention path was **5.8% faster by aggregate throughput** than the same build with `DS4_QWEN4_NO_ATTN_MM_NAX=1`. Median per-run throughput improved **5.3%**. Both balanced rounds favored NAX, though individual control timings varied. This is a measured gain for this workload, not a measurement of how much of the DS4–oMLX gap remains.

| Full-16K warm-up per variant; ABBA then BAAB | Classic control | NAX candidate |
|---|---:|---:|
| Measured requests | 4 | 4 |
| Aggregate throughput | 1,357.97 tok/s | **1,436.92 tok/s** |
| Median request throughput | 1,370.29 tok/s | **1,442.78 tok/s** |
| Median prefill wall | 11.957 s | **11.356 s** |
| Throughput range | 1,272.10–1,428.71 tok/s | 1,401.35–1,462.21 tok/s |

Measured requests, in execution order:

| Run | Variant | Prefill wall | Throughput |
|---:|---|---:|---:|
| 1 | Classic | 11.468 s | 1,428.71 tok/s |
| 2 | NAX | 11.205 s | 1,462.21 tok/s |
| 3 | NAX | 11.297 s | 1,450.32 tok/s |
| 4 | Classic | 11.942 s | 1,371.97 tok/s |
| 5 | NAX | 11.415 s | 1,435.25 tok/s |
| 6 | Classic | 12.879 s | 1,272.10 tok/s |
| 7 | Classic | 11.971 s | 1,368.61 tok/s |
| 8 | NAX | 11.692 s | 1,401.35 tok/s |

Round 1 favored NAX by 4.0% and round 2 by 7.5% using each round's total times. The 12.879 s control is an outlier, so the 5.8% aggregate should not be read as a precise universal improvement. A preliminary run with only 32-token warm-ups also favored NAX by 4.5%; the full-16K warm-up run above is the primary estimate.

## Method and checks

- Same binary, GGUF, and corpus for both arms. The 177,280,286,720-byte model was `/Users/matthijs/Projects/ds4/gguf/Qwen3.8-Flash-Next-Q4.gguf`; the corpus was `/Users/matthijs/Projects/ds4/speed-bench/promessi_sposi.txt` (SHA-256 `f53e0d80cb2d4492d24ebd63c7000c397b16ae70f9bf09b3763e5d8323ec209f`). No DS4 or oMLX server was running at the start.
- Each request used a fresh session, 16,384 prompt tokens, 8,192-token chunks, and a 32,768-token context allocation. Both variants had one untimed full-16K warm-up; four measured requests per variant followed in ABBA/BAAB order. The harness sets an inert candidate marker and sets `DS4_QWEN4_NO_ATTN_MM_NAX=1` only for the classic control.
- The full `make test-qwen4-kernels` suite passed on Metal 4. The PR diff from its base modifies only `ds4_metal.m`, `metal/qwen4.metal`, and `tests/test_qwen4_kernels.c`; `git diff --check` passed.
- A **separate 64-token, two-chunk diagnostic** recorded actual `kernel_qwen4_attn_mm_nax` dispatches on this macOS version. In its measured NAX requests, each 32-token chunk had 12 NAX attention dispatches; measured classic requests had 12 `kernel_qwen4_attn_mm` dispatches per chunk. This diagnostic was excluded from the throughput result. See [dispatch summary](pr1149-dispatch-summary.txt) and [full trace](pr1149-dispatch.timeline.gz).
- Final-frontier logits from the four full-16K NAX runs had **max absolute difference 0.482179** and **mean absolute difference 0.0651902** against the classic control across the 248,320-value vocabulary. The top-1 token remained ID **2920** in every measured run; the control top-1 margin was 1.1545. Repeated control logits were bit-identical, and NAX drift statistics repeated exactly. The harness prints `exact=yes` when `--tolerate-drift` accepts a run; that label does **not** mean NAX logits are bit-identical. Generated text was not tested.

## Limits and next step

This A/B isolates the PR's attention code path with the same quantized model. It does not identify the cause of the larger DS4–oMLX difference, and the current run's absolute control throughput should not be compared directly with the earlier 1,479 tok/s baseline from another measurement session. The measured benefit is modest and includes run-to-run variation.

The next independent DS4 experiment from the prior investigation is bounded PLE staging overlap. Its fresh-16K ceiling is the second chunk's roughly 0.807 s of serialized staging; it needs its own controlled A/B and correctness checks.

Raw data: [full warm-up A/B log](pr1149-fresh16k-ab-fullwarm.log), [short warm-up A/B log](pr1149-fresh16k-ab-shortwarm.log).
