# E3 deferred HC write feasibility and risk review

Reviewed 2026-10-09. Source baseline: `b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c`, isolated checkout `/Users/matthijs/.codex/worktrees/qwen38-prefill/ds4`. Donor: exact fetched `work/qwen38-campaign/hc-pr1150.json`, PR https://github.com/antirez/ds4/pull/1150. Read repository `AGENTS.md`, `AGENT.md`, and `docs/QWEN38_PREFILL_OPTIMIZATION_PLAN.md`. This review changed no inference source and ran no model, GPU, server, or build. Q4 staging edits in `metal/qwen4.metal` / `tests/test_qwen4_kernels.c` remain owned by the other campaign agent.

## Verdict

**Transferable but locally unmeasured.** A small Metal-only port is feasible, with existing allocation sizes and no persistent-state or checkpoint-format change. Do not apply the donor verbatim: fix its device-memory synchronization and propagate deferred-write flush failures at debug boundaries. Keep CUDA eager and avoid introducing the donor's CUDA implementation at all. Implementation and inference tests remain gated on the root agent's authorization after the first Q4 experiment.

The full reconstructed donor diff passes both `git apply --check --cached` against the baseline index and `git apply --check` against the current worktree, including the existing concurrent Q4 edits. Both completed successfully without applying anything. Patch applicability is distinct from correctness.

## Concrete donor risks

1. **Missing device-memory fence in the in-place kernel.** The new `kernel_qwen4_hc_combine_norm_rows` stores `r[i]` with `i = tid + k*128`. It subsequently reads `r[i]` with `i = chunk*per + tid + k*128`, where `per = ceil(E/8)`. Its intervening barrier specifies only `mem_flags::mem_threadgroup`. For the production E=2560, per=320, odd chunks shift ownership by 64 threads: a thread reads residual values written by another thread/SIMD group. The barrier must also fence device memory, e.g. `threadgroup_barrier(mem_flags::mem_threadgroup | mem_flags::mem_device)` at the RMS reduction barrier before any reread. Execution convergence alone is insufficient to establish device-memory visibility. This is a source-level memory-ordering concern, not locally observed corruption. Do not infer safety from one passing random fixture. The extra fence is part of the candidate's cost and must be included in benchmarking.

2. **Debug flush failures can be swallowed.** Donor `qwen4_hc_flush_write` clears `hc_pending` before the combine's success is known. Donor `qwen4_graph_dump_last_ffn` returns void and returns early when that new flush fails. The forward caller then proceeds without learning that the residual write failed, and the cleared pending flag lets subsequent mixer work continue. The minimal correction is to flush in the bool-returning forward path immediately before a residual-consuming dump, propagate failure into `ok`, and call the existing void dump only on success. Clear pending only after successful encoding; clear it on the forward failure cleanup before exposing the graph to other flows. A dump's existing readback failure is diagnostic; a required residual combine failure is an inference failure.

3. **A zero return from an in-place fused operation must have a precise contract.** The donor graph falls back to eager combine+norm for every fused zero return. Most Metal wrapper failures occur before encoding (shape/binding/pipeline/command-buffer acquisition), but an owned dispatch can fail after submitting a command buffer. Retrying a possibly executed in-place write can double-add the branch. The forward normally has an open command batch, so this is substantially less likely there: `ds4_gpu_finish_command_buffer` returns 1 for a non-owned buffer, and execution failure propagates at end-of-batch. Still, make the graph fail closed on a fused error unless the wrapper explicitly guarantees no write was encoded; use eager selection before invocation for unsupported cases. Do not add a CUDA eager-pair fallback with a partially mutating zero-return path. Preserve forward command completion/draining on failure.

4. **Donor CUDA API type mismatch.** Donor header declares new `n_embd` as uint32_t; donor `ds4_qwen4_cuda.cuh` defines its corresponding E argument as uint64_t. `ds4_cuda.cu` historically does not include the public GPU header, so a compile need not catch the mismatch. This is an API/ABI inconsistency, not a confirmed CUDA runtime failure. A Metal-only port can omit this implementation and compile-guard all new call sites, including CUDA's reuse of the same kernel test source.

## Arithmetic and reduction review

The new kernel reuses `qwen4_w_f16`, `qwen4_w_f32`, and `qwen4_w_q8`; it changes neither the inject dequantization nor any Q4_K/MXFP4 expert reader. It calls the existing `qwen4_hc_inject_weight`, preserving the serial `src=0..hc*8-1` partial sum, division by hc, and sigmoid. Use the same 128-thread full-stream RMS loop, `simd_sum`, four-SIMD partial combination, and per-chunk inject loops/partial layout. Do not merge the eight inject dots or replace their reduction tree. Its separate chunk scratch `[8][4][4]` avoids the existing reuse kernel's need for a second barrier before the next chunk overwrites scratch.

The donor writes the combined FP32 residual into R before normalizing. This preserves the intended materialization boundary better than recomputing an algebraically equivalent expression in the normalization loop. Nevertheless, production Metal compilation uses fast math by default; equivalence of expression spelling is not proof of identical machine arithmetic. Require byte equality of R, xn, and inject partials with the production compile settings. Do not globally change math mode to make the experiment pass.

**MoE requires an additional oracle beyond donor tests.** Baseline `kernel_qwen4_moe_reduce` computes the routed/shared accumulator, stores blk, and immediately updates R using that accumulator. Deferred mode disables its R update, stores blk, then uses the new kernel to update R. The route-slot order and shared add remain unchanged in source, but moving through a kernel/memory boundary can change compiler contraction/reassociation. Compare the whole eager `moe_reduce(with R/inj) + norm` against `moe_reduce(NULL R/inj) + deferred norm` with identical inputs. Check blk as well as R/xn/new inject. Cover both shared sources (`part` slot and dense shared buffer), no-shared source, and realistic nonzero initial R/injection. The donor's random precomputed-blk combine test does not cover this boundary.

## Eager consumers and lifetimes

| Boundary | Required behavior |
| --- | --- |
| Attention/GDN branch → FFN norm | Set pending only after successful branch projection and attention steering. The next FFN norm consumes blk/old inj before either is overwritten. |
| MoE → next attention norm | Reduce to blk without R only when next layer has no PLE and no enabled FFN steering. The next norm consumes pending before next layer produces blk. |
| PLE layer | Prior FFN materializes eagerly (or explicitly flush before PLE gate/conv). Those kernels read/write R and recurrent PLE history. |
| FFN steering | Materialize before directional projection of R. Simplest donor policy disables MoE deferral when FFN steering is active. Attention steering modifies blk before its deferred combine and stays ordered. |
| FFN debug dump | Required write must succeed before synchronizing and reading R. Router dump alone does not consume R. Attention dump consumes blk before pending is introduced. |
| Last trunk layer and final mixer | Keep final MoE eager. Both all-row and last-row output mixing, and later predictor capture, must see full pre-mixer streams. Never silently clear an unexpected pending write on a successful exit. |
| T=1/2/3 decode/verification | Stay eager, retaining existing decode fusions, snapshots and exact verifier arithmetic. T=3 prefill tail also remains eager under donor cutoff. |
| Predictor and native session batches | Pass `defer_hc=false` at every non-trunk MoE caller. Keep these paths eager even when batched T>3. |
| Command flush/profile synchronization | Keep blk and old inj alive across the ordered queue. A mid-trunk flush does not authorize staging the next request into shared scratch; existing forward end waits remain necessary. |
| Error/cancellation/reset | Pending exists only within a forward; successful returns require false, failed forwards drain commands and discard pending. Clear at reset/entry defensively. Cancel between chunks leaves the completed frontier intact. |

Existing inj_alt has the same capacity as inj and is already part of the engine's shared scratch arena. Swap inj/inj_alt only after the combined norm was successfully encoded. Eager exceptions must not accidentally overwrite old inj before its deferred weight was used. No new allocation is needed. Per-graph pending metadata must never outlive the forward, particularly when separate sessions share the scratch pair or a batched flow repurposes R as predictor storage.

Session cancellation is checked between completed chunks in `ds4_session_sync_internal`. Successful forward completes command buffers before checkpoint progress callbacks, and #1154's next-chunk PLE worker is joined before exposing the frontier. Preserve that ordering. A failed layer can have changed recurrent/KV state; clearing pending is not rollback. Existing checkpoint invalidation/reset/rebuild remains required and must be exercised. No pending HC state belongs in disk payloads.

## Smallest recommended port

- Add the three Metal row kernels, corrected device fence, and one matching narrow GPU wrapper/declaration. Keep wrapper argument widths consistent. Validate disjoint residual/xn and old/new injection buffers; graph scratch is already disjoint from blk.
- Add `hc_pending`, a checked eager flush helper, and the guarded pending path in `qwen4_graph_hc_mix`. Keep new kernel calls under `DS4_HAS_QWEN4_METAL`; do not add any CUDA symbol dependency. Select eager behavior for unsupported configurations before invoking an in-place kernel.
- Add one `defer_hc` argument to `qwen4_graph_moe` so its existing reduce passes NULL R/inj when deferred. Update all six callers: only ordinary trunk prefill may pass true; predictor steps, predictor chain, fixed/ragged native session batching, and batched MTP drafts pass false.
- Enable only T>3 Metal trunk prefill with `DS4_QWEN4_NO_HC_DEFER` rollback read per forward. Preserve existing T=1 residual/injection ping-pong decode fusion. Keep next-PLE/final-trunk/FFN-steering MoE writes eager; materialize before residual debug consumers with propagated failure. Enforce no pending state on success instead of clearing it blindly.
- Add focused byte-oracle tests to the existing kernel suite, guarded for Metal because `tests/test_qwen4_cuda.o` compiles that same source. Do not carry donor benchmark wrappers unless useful to the actual controlled experiment. Keep all expert staging changes independently disabled for HC's first comparison.

## Existing losing fusion

Local `speed-bench/results/2026-09-29-qwen-prefill-optimization/REPORT.md` records the corrected, fully indexed FFN-only extension of the old chunk-parallel combine+norm kernel: −3.50% fresh-16K, with all 248,320 final vocabulary logits identical in all four runs. It is **a performance counterexample, not evidence that HC fusion inherently changes bits**. Earlier HC artifacts were invalid/diagnostic; the valid result is `corrected-ffn-only-v3`.

The donor instead uses one group per token/stream, computes RMS once, and additionally defers selected MoE writes across layers. This differs from the losing chunk-parallel FFN-only extension. Baseline already selects HC norm reuse at T>=8192 for the production shape on M5/M3 Ultra, so removing duplicated RMS work is partly baseline benefit and must not be counted as new gain. Smaller T may lose occupancy with one group per stream; measure tails and appends separately.

## Required release gates (root runs only)

1. Kernel byte parity for R/xn/injection across inject F16/F32/Q8, production E=2560/hc=4 and irregular per-chunk boundaries (E=40/264), T=1/2/3/4/8/9 and representative 256/8192. Pin the eager norm reuse setting to 0 and 1 separately and test the production default. Add saturated positive/negative injection, mixed residual magnitude/cancellation, nonzero R, repeated invocations, alias rejection and guard regions.
2. Separate MoE reduction+deferred-norm oracle described above. This tests the boundary donor fixtures miss. Exact intermediate outputs before trusting full-vocabulary frontier equality.
3. Build and existing kernel/model-free regression checks, then same-binary exact HC-on/off frontier comparisons at fresh16K and one retained-prefix append, with Q4 staging off. Keep model identity, chunk=8192, warm state and #1154 enabled. ABBA/BAAB and A/A first; do not tolerate drift. Stop a reproducible losing candidate before the long sweep.
4. If surviving: all PLE/final-trunk boundaries, actual configured inject formats, ordinary/MTP continuation, T=1/2/3 verifier/rejected-prefix restore, nonzero GDN/conv/PLE state and checkpoint save/load/rewind. Test all_rows as well as final-row logits; image-history isolation and both steering scales; debug dumps equal eager values.
5. Prefill cancel/resume, read failure/recovery with #1154's worker enabled, failure to encode the deferred flush (especially debug boundary), fused dispatch failure before/after encoding, shared-arena A→B→A, and ordinary batched/ragged decode after a deferred prefill. Metal API validation/command-memory tests for changed asynchronous R ownership.
6. Only after HC alone survives, a small baseline/staging-only/HC-only/both comparison. Published donor gains are not a measured forecast and are not additive to #1154 or Q4 staging.

## Backend impact and untested compatibility

**Normal resident Metal Qwen:** direct target; locally untested.

**CUDA:** keep the graph eager and all new symbol references Metal-guarded. This preserves the current CUDA runtime path by source construction rather than adding an untested fallback. Shared `ds4.c` signature edits and CUDA's shared kernel-test source still require compile validation. No CUDA hardware/build was run; CUDA compatibility is **not verified**. If future work adds a CUDA API, fix the E-width mismatch and do not retry an eager pair after its first in-place kernel succeeded.

**SSD streaming:** changed functions are Qwen whole-model graph functions; generic DeepSeek/GLM expert streaming code, residency, mmap policy and loading overlap are untouched. Qwen's diagnostic whole-model dispatch does not forward generic SSD parameters into `generate_qwen4_metal_argmax`. This is source-level scope assessment, not proof of SSD runtime compatibility; run the applicable SSD regression/build smoke before release as required by AGENT.md.

**Distributed/TP:** no protocol, planner, payload or communication change. Distributed sessions route to their separate sync before the local Qwen branch; native session batches remain eager. No distributed or TP hardware was exercised, and compatibility is **untested**. Root should decide whether shared build/API changes warrant the user-authorized distributed check; do not claim a distributed inference pass.

**CPU/ROCm/other model families:** no new runtime path, new symbols must be compile-guarded. CPU remains reference/debug only. No large CPU runs are needed or authorized for this review. Backend isolation is supported by inspected call sites, not by external runtime measurements.
