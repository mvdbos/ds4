# E4: raw BF16 PLE row-cache experiments

**Decision, 9 October 2026: reject an always-on row cache.** Reused-history prefill improved, but neither tested initialization policy passed the first-use performance gate. No E4 inference change, commit or PR was applied to `local-changes`. The experimental implementation and regression tests are retained as reviewable patches.

The production server has been restored on the existing #1154/#1198 baseline, with native 262144 context, 32768 completion ceiling, 256000 MiB production KV budget, batching off, opportunistic/non-exact MTP and continued checkpoint interval 10000/effective 10240. `/v1/models` returned HTTP 200, PID 71149. Its managed launcher remains in a persistent terminal session; the normal stop script controls it.

## Baseline and identities

Machine: Apple M5 Max, 128 GiB; resident Qwen3.8 Flash Next Q4 weights, original disk-backed BF16 PLE, Metal, chunk 8192. All model/GPU runs were sequential with the production server stopped. Sol 6.1 High subagents reviewed cache lifetime/source correctness and CPU fixtures; Medium handled independent statistics. Only the root agent ran models or managed servers.

User-authored [DS4 #1154](https://github.com/antirez/ds4/pull/1154) PLE prefetch is already baseline. [DS4 #1198](https://github.com/antirez/ds4/pull/1198) Q4 register reuse is also baseline. Neither benefit is counted again. Existing history fixes, checkpoint geometry and non-exact MTP were preserved.

| Item | Identity |
| --- | --- |
| Checkout | `local-changes`, `257e18c80624abdf2d672ffec881f558dd35f509` |
| Baseline `ds4.c` SHA256 | `373b795376b1a9cdc636bf5497fb036907235fd4df8a46b2d6199829e718d753` |
| Unchanged Qwen Metal shader SHA256 | `dff0b9e48e5d55b68a818d4ccc28ea3468ecd464b8eff83cf426dcb9a102b4cf` |
| Prompt-only release-v1 source SHA256 | `c704f8589494508fe6a6936faa25785de99f6d20cd81843851f043f4b1e34111` |
| Prompt-only release-v2 source SHA256 | `a45b094418d1664e70964ddeb9fae3f7a8b9064ad5a626f3974ce1282b4432e7` |
| Model | `gguf/Qwen3.8-Flash-Next-Q4.gguf`, 177280286720 bytes, inode 33203599, mtime_ns 1789487925226815863 |

Historical model SHA256 `680944460a8cbe93ba8b6d7b6107213ffb7e22320bd913000e563ca0a0f25a8a` was not recomputed. File identity, source, shader, binary, fixture, exact command, exit status and sampled RSS are retained per run. The source and shader above were verified unchanged at the end.

Evidence root: [`speed-bench/results/2026-10-09-qwen38-e4/`](../speed-bench/results/2026-10-09-qwen38-e4/), ignored by Git. These are local experimental records, not upstream CI artifacts.

## Ordered experiments and decisions

1. **Attribute exposed PLE work with #1154 enabled.** Five diagnostic probes covered C source twice, Metal source, prose and synthetic 32K agent history. Across warm and measured passes, 3,227,648 logical row requests produced 1,939,246 baseline row-read calls. Existing sort/dedup and parallel readers are baseline. Measured background joins were only 0.007–0.033 ms per pass; background reader service was predominantly hidden. Removing all exposed synchronous work gives diagnostic ceilings of about +5.28% fresh code, +7.77% prose and +2.81% agent history. These optimistic ceilings include work a cache cannot eliminate and are not forecasts. [Attribution](../speed-bench/results/2026-10-09-qwen38-e4/analysis/row-attribution.md)
2. **Simulate and triage 0/64/256/512 MiB budgets.** The simulations and singleton model comparisons justified investigating 256 MiB. They did not establish acceptance estimates. The 64 MiB budget lost useful prose coverage; 512 MiB doubled memory for limited extra evidence. A single different-document trial showed essentially no fresh-prefill benefit. A cache with cleared keys but previously touched pages was explicitly separated from a newly allocated mapping.
3. **Reject the all-row prototype-v2 (`aab96f20…`).** Its balanced warm campaign improved prefill, but prose ordinary decode fell about 0.80%. The replacement limited cache permission to prompt staging/prefetch; ordinary, batched and MTP decode and CPU reference reads remained uncached. Tails below 256 PLE rows also bypassed it.
4. **Measure the prompt-only version on reused history.** Release-v1 completed 32 balanced runs with exact frontier logits and generated text. Results below were promising, but this condition begins with a populated cache after a disposable warmup session.
5. **Test first use with empty keys and a fresh lazy mapping.** Eight release-v1 diagnostic runs showed a fresh-prefill penalty. Reject this default policy despite its reused-history benefit.
6. **Test startup initialization as a possible cure.** Release-v2 added only initialization of the bounded mapping before mutex setup. CPU and sanitizer tests passed; eight new first-use runs did not establish a reliable cure. Reject this policy too. No further release-v2 promotion campaign was warranted.

This borrows [Strata](https://github.com/Niko1221/Strata)'s profiling, ownership and bounded-cache ideas, rather than its backend scheduling or numerical reformulations. Sparse baseline row-page coverage estimates were approximately 13.4 times logical row bytes at 4 KiB and 52 times at 16 KiB. Coalescing was therefore deferred; these are neither post-cache miss measurements nor measured physical SSD traffic. No lower-precision PLE, activation/KV quantization, WY recurrence or new reduction order was introduced. [Original source review and plan](QWEN38_PREFILL_OPTIMIZATION_PLAN.md)

## Performance evidence

The reused-history release-v1 campaign uses four ABBA/BAAB prose blocks and two each for C source and synthetic agent history. Each arm warms a disposable full session on the same engine, then measures fresh KV: 16K+512 for prose/code, 32K+512 for agent history, with 64 ordinary greedy decode tokens at each frontier. The append restores its saved frontier without replay; the 1.15 GB agent snapshot explicitly fits a 2 GiB cap. Profiling, stage synchronization and full-state dumps are excluded from acceptance timing.

| Reused-history release-v1 | Fresh prefill | 512-token append | Ordinary decode, both frontiers |
| --- | --- | --- | --- |
| Prose, four blocks | **+4.899%** | **+9.323%** | −0.072% |
| C source, two blocks | **+3.042%** | **+1.549%** | −0.263% |
| Synthetic agent history, two blocks | **+2.749%** | **+3.002%** | +0.355% |

Conditional 95% block-bootstrap fresh-prefill intervals: prose +2.592…+6.584%, code +2.276…+3.814%, agent +2.569…+2.928%. Every prefill block favored the candidate. All 64 full-vocabulary frontier rows and all 64 generated texts match. Text equality alone does not prove token-ID equality; the separate state guard supplies stronger decode evidence. [Complete analysis](../speed-bench/results/2026-10-09-qwen38-e4/release-performance/analysis/cache-acceptance.md)

The separate eight-run code guard generated 512 tokens per run. Whole ordinary decode changed **−0.042%**, steady 511-token decode **−0.019%**. Block signs disagree, and the conditional intervals span zero. This supports a near-zero longer result, not proof of zero regression, and does not erase the shorter code measurement. [Long-decode guard](../speed-bench/results/2026-10-09-qwen38-e4/long-decode-code/analysis/long-decode-acceptance.md)

| First-use condition, eight balanced runs each | Fresh prefill | Append | Interpretation |
| --- | --- | --- | --- |
| Release-v1, empty keys/new lazy mapping | **−3.246%** | −0.183% | Both fresh blocks lose: −5.776%/−0.649%; controls drifted substantially. |
| Release-v2, empty keys/new initialized mapping | **−2.312%** | +1.038% | Fresh blocks disagree: −5.014%/+0.466%; conditional interval −4.811…+0.258%. |

Release-v2 ordinary decode across both frontiers changed −0.247% in this short first-use campaign, with both blocks negative. All 16 frontier rows and texts match in each first-use campaign. Release-v2 reset/destroy/recreate/initialize costs were 11.959–14.877 ms, outside measured prefill. Five tiny CPU constructor trials measured 9.886–10.953 ms, median 10.487 ms. These are allocation observations, not end-to-end server startup estimates. [Lazy-map first use](../speed-bench/results/2026-10-09-qwen38-e4/cold-pages-text/analysis/cold-pages-acceptance.md), [initialized-empty first use](../speed-bench/results/2026-10-09-qwen38-e4/fresh-initialized-text-v2/analysis/initialized-empty-acceptance.md)

The first pair's −8.9% observation is not the balanced campaign estimate. Host drift, few blocks and different initialization campaigns prevent a universal penalty estimate or a causal claim about page faults. Pre-initializing pages did not reliably solve the observed problem. [CONTRIBUTING.md](../CONTRIBUTING.md) permits a speed regression only for an important correctness fix; this optimization provides no such justification.

Intervals condition on observed balanced blocks, not all thermal, scheduling or workload uncertainty. Two-block bootstraps have only four ordered draws. Reported gains are geometric means of rounded rate ratios, not pooled elapsed-time ratios. macOS reported no thermal/performance warnings; swap remained around 4 GiB. No filesystem cache clearing was done. `pread` counts/bytes are logical traffic, and process-wide disk-read accounting cannot isolate PLE physical reads. No MTP throughput improvement is claimed.

## Implementation, memory and numerical behavior

Both prompt-only candidates used one model-owned, four-way, 64-stripe cache of original 320-byte BF16 rows. File descriptor/device/inode, size, nanosecond timestamps and tensor shape/type/offset form the identity; batch checks retry interrupted `fstat`, identity changes invalidate epochs, and stale fills are rejected. Failed, incomplete or invalid rows are not cached; short reads may be retried to a complete validated row. Teardown follows the existing reader joins and destroys the cache before closing the table descriptor. The model file must remain immutable while a request runs.

The fixed Metal-only budget includes metadata, locks, tags and owner pointer: **268419080 bytes**, below 256 MiB. Generic CPU/CUDA model opening, inspection and unsupported SSD/distributed Qwen routes do not allocate it. Release-v1 allocation was lazy but populated runs consumed approximately the full extra 256 MiB RSS; release-v2 intentionally commits that memory at startup. Neither shrinks under pressure. Weight mapping/residency, PLE conversion, inference arithmetic, public APIs and checkpoint formats are unchanged.

## Tests and qualification scope

| Check | Result and exact scope |
| --- | --- |
| Strengthened CPU fixture, release-v1 and v2 | Pass: original uncached tests; 255/256-row permissions; uncached large batches; invalid/empty calls with no I/O; 9001 duplicate rows across partitions; signed zero/subnormal/extreme finite BF16; model/fd replacement/reopen; LRU/collision/stale fills; concurrent readers/invalidation; EINTR/short/EIO/stat errors; truncation/NaN; allocation fallback. |
| ThreadSanitizer, both versions | Exit 0, no race diagnostics. Cache implementation/fixture instrumented; collateral CPU objects were not. Expected malformed-GGUF negative-test errors remain on stderr. |
| Normal Metal build and CPU build | Pass in an isolated tracked-file copy for release-v1. Release-v2 Metal extras and CPU fixture also compile/link. |
| General `make test` aggregate | Pass for release-v1 with only the `ds4_test` runner compiled CPU-only to exclude its model/GPU entries. This is **not** a full normal model/GPU aggregate claim. The production-form cache test is included. |
| Full serialized state, per-step logits and token positions | Release-v1: 131 exact files at 16384/16896, including 128 decode-logit rows, payloads and token/position records, against the verified existing Q4 baseline. |
| Native context | Release-v1: exact finite 248320-logit rows at 131072, 245760 and retained append 246272; no replay. A numerical guard, not a paired native-speed estimate. |
| PLE lifecycle | Release-v1: exact callbacks, cancellation/resume, failed background fd and thread-creation fallback pass. |
| Checkpoint, restore, rewind and non-exact MTP | Release-v1 passes; snapshot fixture exercises 16 speculative cycles and 24 tokens. Some existing lifecycle assertions use tolerances and supplement the stronger full-state guard. |
| Vision | Release-v1 ordinary/MTP: both distinct image turns and text follow-ups complete. Completion/error coverage, not image-answer quality. |
| Collateral Metal SSD library | Synthetic resident/streamed expert, bounded-view and eviction tests pass for IQ2_XXS/Q4_K/MXFP4. No Qwen SSD inference claim. |

Release-v2's first-use model frontiers/texts and CPU/TSan checks passed. Its warmed 32-run campaign, full state/native/vision/checkpoint promotion suite and bounded 91-request managed soak were **not run after performance rejection**. The soak tooling is retained as prepared, unexecuted work. No multi-hour real agent soak, external CUDA or distributed model execution is claimed. Synthetic agent history is not a captured user coding session.

## Reproduction and retained patches

Use one model process at a time and stop managed servers before experiments. Exact per-run argv/environment, logs, CSVs, source/binary hashes and exit records are under the evidence root. Scripts fail on existing output directories; use a fresh evidence root/names for reruns.

```sh
E4_ROOT=/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4
# CPU-only regression target once the experimental patch is applied in isolation:
make test-qwen4-ngram-cache
# Historical isolated-source builders and checks:
make -f Makefile -f "$E4_ROOT/cache/release-v1/release.mk" e4-release-cpu-build
"$E4_ROOT/cache/release-v1/test_release_cache"
python3 "$E4_ROOT/analysis/acceptance_analysis.py" \
  --root "$E4_ROOT/release-performance" --campaign-label fixed256-prompt-only-release
python3 "$E4_ROOT/analysis/long_decode_analysis.py" --root "$E4_ROOT/long-decode-code"
python3 "$E4_ROOT/analysis/cold_pages_analysis.py" --root "$E4_ROOT/cold-pages-text"
python3 "$E4_ROOT/analysis/initialized_empty_analysis.py" \
  --root "$E4_ROOT/fresh-initialized-text-v2"
```

The [release-v1 held patch](../speed-bench/results/2026-10-09-qwen38-e4/cache/release-v1/held-production.patch) and [release-v2 held patch](../speed-bench/results/2026-10-09-qwen38-e4/cache/release-v2/held-production.patch) each contain only `ds4.c`, the dedicated regression fixture and its Make build/test/clean integration. Both pass read-only apply checks against the measured local checkout. **They are rejected experimental patches, not recommended deployment changes.** No upstream PR was created. Their local prefetch edits also depend on #1154; a future upstream port needs its actual base qualified.

Next ordered work is **E5 attribution**, then an exact scheduling/scratch experiment only if measured expert skew or ownership evidence supports it. A future E4 retry should measure cold-miss lookup/insertion cost and consider priming on already hidden background work or measured cache admission. Those are speculative ideas without a speed estimate. Preserve the current runtime and checkpoint/MTP policy while investigating them.
