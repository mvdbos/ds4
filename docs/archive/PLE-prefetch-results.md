# Qwen PLE prefetch A/B

The implementation is commit `53702bb` on branch `ple-prefetch-ab` in `work/ds4-pr1149`, based on PR #1149 commit `c97a1a9`. It reads the next prefill chunk's PLE n-gram rows on a worker while the current chunk runs on Metal. The worker owns a copy of the PLE history and its output buffer; the session thread retains GPU writes, graph state, callbacks, and cancellation. A failed worker read retries synchronously on the next chunk. `DS4_QWEN4_NO_PLE_PREFETCH=1` selects the old path for comparison.

The extra host buffer is limited to one chunk and at most 128 MiB. Prefetch activates only for multiple chunks of at least 256 tokens. At the tested 8192-token chunk and 2560-dimensional embedding, it uses 80 MiB.

| Case | Control | Prefetch | Change | Logits |
| --- | ---: | ---: | ---: | --- |
| Fresh 16K, 8192-token chunks, 32K context, two ABBA/BAAB repeats | 1376.94 tok/s | 1431.25 tok/s | +3.94% | Exact, 8/8 runs |
| Fresh 768, three 256-token chunks, 1024 context, one ABBA repeat | 815.03 tok/s | 863.92 tok/s | +6.00% | Exact, 4/4 runs |

The 16K result is the relevant throughput measurement. Its aggregate elapsed times were 47.595 s control and 45.789 s prefetch over four requests per arm. Every prefetch completed before the current GPU chunk ended (`join_ms` at most 0.013 ms in that run); disk reads were usually about 0.8 s, with one 2.0 s outlier. The short three-chunk run checks buffer reuse and PLE history across two boundaries; its throughput percentage is less predictive of long prompts.

`make -j8 speed-bench/metal_prefill_variant_bench ds4-bench` and `git diff --check` passed. The final memory-cap condition was compiled, then the three-chunk A/B passed exact-logit comparison. The 16K A/B was run immediately before that cap was added; 8192-token chunks remain inside the cap and take the same prefetch path.

The tests ran one model process at a time. A final process check found no DS4 or oMLX model process running. The original `/Users/matthijs/Projects/ds4` checkout was left unchanged; it is on a different branch. The patch in this output directory applies on top of PR #1149 commit `c97a1a9`.

Logs: `ple-fresh16k-ab.log`, `ple-three-chunk-ab.log`. Patch: `qwen-ple-prefetch.patch`.
