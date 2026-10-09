# E3 isolated implementation handoff

Status: **implemented, compile-checked, runtime unmeasured** (2026-10-09). Root agent exclusively schedules all GPU/model/server runs. This agent ran none. Current main source, model files, deployed server executable and managed server lifecycle were untouched.

- Worktree: `/Users/matthijs/.codex/worktrees/qwen38-hc-defer/ds4`.
- Base: `b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c` (#1154 included).
- Patch: `/Users/matthijs/Projects/ds4/work/qwen38-campaign/hc-defer.patch`.
- Patch SHA256: `38e167f2865d471fc13e94acb270f25487b0ec3cc3d390e985c0cb1fa80571cb`.
- Files changed: `ds4.c`, `ds4_gpu.h`, `ds4_metal.m`, `metal/qwen4.metal`, `tests/test_qwen4_kernels.c`. No commits created.

Read the source/risk review `hc-review.md` alongside this handoff. Root subsequently authorized this isolated implementation; the review's initial implementation gate is satisfied. The runtime/release gates remain open.

## Implementation

The Metal row kernel combines the pending branch in-place and norms each stream with the existing 128-thread RMS and per-chunk inject reduction order. The RMS barrier also fences device memory, because chunk offsets can change the owning thread of an R element. Inject operands still use the existing F16/F32/Q8 readers. No expert staging/dequantizer edits were imported.

Metal trunk T>3 can defer attention/GDN branch combine into FFN norm and selected MoE residual updates into the next layer's attention norm. Next-PLE layers, final trunk/predictor streams and enabled FFN steering retain eager MoE writes. Required residual flushing happens in the bool-returning forward caller before FFN debug dumps; failures stop inference. Ping-pong inj buffers swap only on successful encoding. An in-place fused failure aborts instead of retrying a possibly executed write. Reset clears pending; successful trunk exit rejects unexpected pending, and failure drains the existing command batch before the caller invalidates the checkpoint. All predictor/native-batch MoE calls pass false.

Rollback: set `DS4_QWEN4_NO_HC_DEFER=1` (presence disables; read per forward). Q4 staging is entirely absent from this worktree. Compare HC alone against this rollback arm first.

## Compile checks completed

`make -j4 ds4 ds4-server speed-bench/metal_prefill_variant_bench tests/test_qwen4_kernels` succeeded in the isolated worktree. Its compile/link output showed no warnings. No resulting executable was run.

`git diff --check` passed. An exit-code diff confirmed CUDA, distributed, TP and SSD source files are unchanged. CPU-disabled-GPU syntax-only compilation (`cc -fsyntax-only -DDS4_NO_GPU -Wall -Wextra -std=c99 ds4.c`) succeeded with 38 unused-function warnings; this is compile evidence only, not CPU inference validation.

Non-Apple preprocessing of both `ds4.c` and the shared kernel-test source succeeded. The new `ds4_gpu_qwen4_hc_combine_norm_rows_tensor` symbol and new test functions are absent from both outputs. The non-Apple engine has `const _Bool hc_defer = 0`, so each changed MoE caller supplies false and all residual/norm GPU operations remain the existing eager path. This establishes source-level isolation, not CUDA backend runtime equality. No CUDA compiler/hardware, SSD workload or distributed machines were exercised. Those compatibility checks remain unverified.

`xcrun --find metal` finds the wrapper, but invoking it reports `cannot execute tool 'metal' due to missing Metal Toolchain; use: xcodebuild -downloadComponent MetalToolchain`. No toolchain install was attempted. The executable build checks Objective-C/C only; the new Metal shader still needs root's runtime compilation/oracle gate.

## Added exactness tests, not yet run

Focused entry:

```sh
DS4_TEST_QWEN4_HC_DEFER_ONLY=1 ./tests/test_qwen4_kernels
```

The new Apple-only suite also runs in the ordinary kernel suite. It covers F16/F32/Q8 inject formats, E=2560/hc=4 at T=1/2/3/4/8/9/256, irregular E=40 and E=264 chunk boundaries, eager norm reuse 0/1/default, saturated positive/negative injection and mixed-magnitude nonzero R. Each case performs three successive passes, swapping old/new injection partials between passes. It compares finite FP32 bits of R, xn, new injection and blk; checks 17-element guards; rejects R/xn and old/new-injection aliases.

MoE boundary cases cover no shared output, shared part slot and dense shared buffer at T=4/9/256 for every mixer format. They compare the baseline reduce's in-kernel R update + norm against reduce-to-blk + deferred norm, closing the donor test's missing materialization/fast-math boundary oracle.

Optional full-prefill-size synthetic oracle:

```sh
DS4_TEST_QWEN4_HC_DEFER_ONLY=1 DS4_TEST_QWEN4_HC_DEFER_LARGE=1 ./tests/test_qwen4_kernels
```

This adds T=8192 standalone and dense-shared-MoE cases for all formats. The larger oracle allocates several GiB of transient synthetic arrays/buffers and is deliberately optional. It must obey the root's single-session/exclusive GPU scheduling; do not run alongside a model benchmark/server.

## Remaining root gates

1. Run the focused synthetic oracle (production math settings) before any model performance test. Fix or reject any byte mismatch; no `--tolerate-drift`.
2. HC-alone same-binary exact fresh16K ABBA/BAAB against rollback, #1154 enabled, geometry 8192 held fixed. A/A first for the small expected effect. If losing reproducibly, stop and revert without a long sweep.
3. For a survivor, exact retained-prefix append; ordinary/MTP continued logits/state; PLE/final-trunk/predictor boundaries; T1/2/3 verifier and rejected-prefix restore; nonzero GDN/conv/PLE state; all_rows/final-row behavior; images, both steering scales and actual debug dumps.
4. Cancel between completed prefills and resume; progress-triggered checkpoint save/load/rewind; failed next-chunk PLE read/thread recovery with #1154; required flush encode failure at a debug boundary; fused dispatch failure; shared-arena A→B→A and batched/ragged decode after deferred prefill. These lifecycle tests are proposed, not newly implemented or run here. Add targeted failure injection if existing harnesses cannot reach a required condition.
5. Metal API validation/command-memory coverage, applicable SSD smoke, CUDA compile/runtime on its external machine and authorized distributed regression if shared API/build changes warrant it. Current source isolation does not replace these backend gates.
6. Only then evaluate combination with the separately measured Q4 candidate. Do not sum donor/historical gains or count #1154 again.
