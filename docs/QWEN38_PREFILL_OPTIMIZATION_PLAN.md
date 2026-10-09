# DS4 Qwen3.8 Flash Next: prefill-first optimization plan

**Reviewed:** 9 October 2026 (Europe/Amsterdam)

**Target:** resident Q4 on Apple M5 Max, 128 GB unified memory; long autonomous coding sessions, tools, main-agent/subagent switching, and checkpoint reuse.

**Decision:** retain DS4, the existing model and numerical behavior. First improve useful prefill work and prevent unnecessary replay; optimize decode afterward.

**Execution:** the first local experiment round is recorded in
[QWEN38_PREFILL_EXECUTION.md](QWEN38_PREFILL_EXECUTION.md). The source review and
historical measurements below retain their original provenance; new measurements
and keep/reject decisions belong to that execution report.

**First-round outcome:** Q4_K register reuse is now applied locally, with +2.38%
warmed fresh16K prefill and +2.27% on C source. Treat it as baseline in future
experiments. Independent MXFP4 loads, small tails and deferred HC writes failed
the performance gate and were not retained. Normal agent reuse passed; cache
policy and non-exact MTP are unchanged.

**E4 follow-up outcome:** the bounded raw BF16 prompt-row cache improved reused
history (+4.90% prose, +3.04% code, +2.75% synthetic agent fresh prefill), but
failed first-use acceptance. Lazy initialization measured −3.25% fresh; startup
initialization measured −2.31% with mixed block signs. **Reject the default
cache; no E4 inference patch was applied.** See
[QWEN38_PLE_CACHE_E4.md](QWEN38_PLE_CACHE_E4.md) for separate conditions, exactness,
tests, uncertainty and retained experimental patches.

**E5 follow-up outcome:** actual expert-count attribution and the scratch audit
are complete. All 16 observer/control logit frontiers were exact. A stable
count-order GPU replay passed every numerical check, but both orders lost
roughly 3–7% on medium appends and high-skew full prose in both run orders.
**Reject this scheduling variant; no E5 inference patch was applied.** Scratch
reuse remains unqualified; 784 MiB is a plausible allocation bound, not a
measured saving. See [QWEN38_EXPERT_SCHEDULING_E5.md](QWEN38_EXPERT_SCHEDULING_E5.md).
**E6 completed:** scan attribution and exact NSG experiments are recorded in
[QWEN38_GDN_E6.md](QWEN38_GDN_E6.md). Shared-head staging remains on hold because
physical repeated-load stalls were not demonstrated. Existing NSG2 grouping
was exact but produced only about +0.6–0.9% aggregate whole-model gains, with
inconsistent individual windows; retain the default.

**E8 completed:** [decode/MTP report](QWEN38_DECODE_MTP_E8.md). Existing batching,
GPU argmax and state swaps already implement major donor mechanisms. Baseline
ordinary/MTP greedy rows diverge before the first token-ID mismatch, confirmed
with the original uninstrumented engine. CPU embedding gathering is negligible
in the measured diagnostic cycles. Exact decode ports remain on hold; retain
opportunistic MTP and its existing auto depth. No E8 inference patch was made.

**E7 completed and retained:** [checkpoint placement report](QWEN38_CHECKPOINT_E7.md).
[PR #1200](https://github.com/antirez/ds4/pull/1200) is imported into
`local-changes` using `cherry-pick -x`. One balanced workflow block reduced total
client wall 99.664→62.872s (36.92%) and returns 38.404→0.976s, at roughly1GiB
additional checkpoint data. This improves affected replay/reuse, not raw
prefill tokens/s. Full-state/logit, restart/branch/cancellation/failure gates
passed; numerical behavior and opportunistic MTP remain unchanged.

**All E0–E8 gates are resolved for this plan.** Retained changes are Q4 register
reuse (#1198) and bounded Metal Responses prompt checkpoints (#1200). Rejected
or held candidates remain documented; they are not shipped speedups.

## 1. Corrected baseline and recommendation

**DS4 PR #1154 is your work and is already applied locally. Its PLE prefetch benefit belongs entirely to the baseline. Do not apply it again or count its historical gain as new headroom.** Keep its existing rollback switch for diagnosis, not as an optimization experiment. [PR #1154][ds1154]

The first round tested these raw-prefill candidates; see the execution report
for measured keep/reject decisions:

1. Extract StarForge's Q4_K register reuse and MXFP4 packed staging loads, then test its small expert-tail kernels independently.
2. Test DS4 #1150's deferred hyper-connection writes, with strict equality checks and careful buffer-lifetime review.
3. Measure residual PLE waits with #1154 enabled; only then test a bounded cache of original BF16 rows and page-level read coalescing, informed by Strata.

Before those longer experiments, run a short agent-cache reproducer. Repeatedly replaying tens of thousands of tokens can dominate a few percent of kernel improvement. Your existing tool-replay and parent-history fixes are also baseline; the remaining candidates include #1170's eviction protection, #1194's fork healing, and #1157's ChatML cold anchor. Select them by reproduced failure, not by applying every cache PR.

**Do not make #1149 NAX attention the default.** Your local evidence already shows a +5.8% fresh-16K gain with changed logits and a diverging greedy continuation. It remains a separately evaluated numerical tradeoff. Strata's chunked WY DeltaNet, quantized activations/KV/PLE, and alternative model packs belong in the same separate category, not the quality-preserving queue.

There is no defensible forecast of a 20–40% resident-Q4 prefill improvement from the reviewed patches. A reasonable provisional target for the first two exact candidates is **0–5% additional raw prefill**, with zero still possible. This is a planning target, not a measured combination or confidence interval. Cache-reuse improvements can yield much larger savings on affected turns, without changing raw tokens/s.

## 2. What was actually inspected

This review used the referenced conversation, public repository documentation, source files, PR metadata and selected diffs, plus a read-only inspection of your local DS4 checkout. No model benchmark, server restart, model conversion, or inference-code edit was performed for this document. Measurements below are attributed historical evidence, not new measurements made during this review.

| Repository or local checkout | Reviewed revision | Meaning |
| --- | --- | --- |
| Local `/Users/matthijs/Projects/ds4`, branch `local-changes` | `b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c` | Actual checkout observed during review; benchmark the deployed binary's identity separately. |
| Upstream `antirez/ds4` main | [`fc80bd695da76ee14bcb86820bf900a5cdfda806`][dshead] | Latest main commit returned by the reviewed history; dated 7 October. |
| `Niko1221/Strata` main | [`fb58e0dbc8399662c0e47c76578c6e878b14f6cf`][stratahead] | 8 October; includes a release-gate response making stage-buffer pinning opt-in after corruption. |
| StarForge's Qwen child, `Chida82/sf-q3-8flash` | [`2d07f077ab5a75ea2ab3a0b2c63c7e2fea9a90b7`][sfhead] | 3 October. StarForge itself is an orchestrator; the child contains inference code. |

The local history includes:

- `3b31436`: PLE/GPU prefill overlap, corresponding to #1154.
- `4ce0f2a` and `8309d7b`: retained turn-end token and exact tool-replay spans, corresponding to the work described in #1169.
- `601bf73`: parent-history validation before live tool reuse, corresponding to #1175.

Those are implemented baseline features. Public PR head hashes need not equal local transplanted commits; compare patches and behavior rather than using hash inequality as evidence that a fix is missing. [#1169][ds1169], [#1175][ds1175]

The upstream main history between 20 September and the reviewed 7 October head does **not show a newly merged Qwen Metal prefill optimization requiring a wholesale rerun of the historical performance campaign**. The later changes concern DeepSeek/Spark/TP and quality-test infrastructure; the latest response-boundary rebuild fix is for DSpark, not Qwen MTP. Retain the previous campaign as historical evidence, but use a short paired control on the current local build for each new experiment. Avoid silently rebasing the baseline during the campaign. [Upstream history][dshistory], [latest commit][dshead]

### Configuration to preserve

| Setting | Baseline policy |
| --- | --- |
| Model | Existing `Qwen3.8-Flash-Next-Q4.gguf`; resident experts, original disk-backed BF16 PLE. Local file size observed: 177,280,286,720 bytes. Record the artifact hash or an existing verified hash before comparing builds. |
| Quantization | Local maintained performance notes describe Q4_K gate/up and MXFP4 routed down. Inspect the actual tensor manifest if using another GGUF; the name “Q4” alone is insufficient. |
| Context | `--ctx 262144`, native context. Allocate room for the generated suffix; do not use beyond-native YaRN contexts as the primary performance fixture. |
| MTP | `--mtp`, without `--mtp-exact-sampling`: opportunistic/non-exact at nonzero temperature. Preserve the client's real sampling and reasoning settings. |
| Weight warming | Existing `--warm-weights`. Keep weight residency warm in both arms; distinguish that from a fresh KV prefix and a warm PLE row cache. |
| Prefill geometry | Launcher leaves `--prefill-chunk` unset; Qwen's documented default is 8192. Verify effective runtime/environment overrides and callback behavior. Hold geometry fixed in exact comparisons. |
| Session batching | Off by default. Sequential agent/subagent switching is not equivalent to sustained concurrent decode. Keep batching off in the main comparison. |
| KV disk budget | `--kv-disk-space-mb 256000`; this is disk capacity, not a 256 GB RAM allocation. Preserve the configured directory and policy in production; use isolated copies/directories for experiments. |
| Continued checkpoint setting | Requested interval 10000, rounded to 10240 with 2048 alignment. Keep it as the control, while measuring actual reachable saves. |
| Vision | Existing Q8_0 encoder remains configured. Main throughput fixtures can be text-only; changes to lifetimes or caches must also pass image-history isolation tests. |
| Completion ceiling | 32768 by default; controlled throughput tests use fixed smaller outputs, followed by real completed coding tasks. |

Published DS4/StarForge Q4 accounting is roughly **69.74 GiB resident weights plus 95.37 GiB disk-only BF16 n-grams**. The whole approximately 165.11 GiB GGUF is not loaded into 128 GB of RAM. Context, recurrent state, transients, vision, checkpoints, row caches, and the user's other processes still compete for unified memory. Measure actual headroom; do not plan to make the full BF16 PLE table resident. [Qwen setup][dsqwen], [Qwen child README][sfreadme]

Non-exact MTP accepts matching greedy drafts directly at nonzero temperature, so it does not preserve the ordinary sampler's distribution. That is an existing chosen tradeoff. Bit-exact kernels preserve that baseline behavior; they do not turn it into exact sampling. Greedy verification can also differ from serial decode because of arithmetic geometry. Stronger verify-versus-serial equality is a separate correctness improvement, not the same claim as distribution-exact sampling. [DS4 speculation semantics][dsspec]

## 3. Local evidence that changes the plan

The most useful local sources are:

- `/Users/matthijs/Projects/ds4/docs/QWEN38_PERFORMANCE_HEADROOM.md`
- `/Users/matthijs/Projects/ds4/docs/archive/PR1149-fresh16k-results.md`
- `/Users/matthijs/Projects/ds4/docs/archive/PLE-prefetch-results.md`

These were inspected directly. They preserve older campaign conditions and should not be relabeled as measurements of the current `b51ae1c` build.

### A. Long-context DS4 prefill was stronger than the earlier conversation suggested

The maintained campaign reports fresh 16K at **1479 tok/s**, fresh 245K at **1350 tok/s**, an 8K append at 237K at **1279 tok/s**, and a 1K append at 245K at **1043 tok/s**. The earlier conversational “1400 → 900” curve is not the matching Q4 campaign. These figures also predate the applied PLE overlap and are not a current all-feature throughput promise.

The oMLX comparison uses different weights/PLE precision and timing definitions. It is evidence of an observed runtime/model-pair gap, not a forecast of DS4 headroom at equal quality. The local official-continuation comparison favored the installed DS4 Q4 pair over the installed oQ4e/oMLX pair. Preserve that quality constraint rather than importing its smaller tables or lower-precision dense weights.

### B. The old profile is a guide, not a post-#1154 budget

Fresh-16K production prefill took 11.075 s; a separate instrumented run took 11.727 s. Its GPU time was 10.093 s:

| GPU bucket | Time | Share of GPU execution |
| --- | ---: | ---: |
| Routed MoE | 3.686 s | 36.5% |
| GDN, including 1.939 s of dense projections | 3.033 s | 30.1% |
| Attention, including 1.339 s attention matmul | 1.947 s | 19.3% |
| Hyper-connections | 1.351 s | 13.4% |
| PLE GPU kernels | 0.020 s | 0.2% |

Host PLE staging was another 1.422 s in the serialized profile. **Some of that cost is already hidden by #1154.** Reprofile remaining exposed waits before estimating a new PLE-cache gain. Stage instrumentation adds synchronization and can destroy the overlap being investigated; use it for diagnosis, uninstrumented paired runs for the decision.

GDN conv/prep/output glue totaled 360.6 ms, about 3.1% of instrumented wall time; recurrence scan was 733.3 ms. Eliminating all glue would bound the throughput gain at about **3.2%** in that old profile, and a practical partial fusion saves less. A large GDN headline should not be inferred from a faster tiny epilogue.

### C. Do not repeat already rejected experiments unchanged

Local exact-logit experiments were reverted after losing: Q4_K NAX32 (−3.40%), HC FFN combine+norm fusion (−3.50%), cap32→4 (−1.91% in a noisy block), token-tile-first grid order (−1.21%), Q8 direct-RHS 64-token tiles (−3.70%), and Q8 unpack-to-F16 NAX (−2.345%). Larger expert BM128 and paired-K microbench variants were also much slower. Existing expert kernels already have raw-block lookahead; “add prefetch” is not a new idea by itself.

This does not disqualify #1150: it defers writes across graph stages and has explicit eager-consumer exceptions, which is a different implementation from the losing local fusion. It does require an isolated comparison instead of assuming all HC fusions help.

### D. #1149 is an already measured numerical tradeoff

Your isolated fresh-16K comparison reported **1436.92 vs 1357.97 tok/s (+5.8%)**, max absolute logit difference **0.482179**, and identical final top-1. A subsequent 64-token greedy continuation diverged. Six official code continuations showed a small mean NLL improvement, but three cases improved and three worsened; the case-bootstrap interval crossed zero. This supports further evaluation, not a no-quality-loss claim. [PR #1149][ds1149]

## 4. StarForge: implemented ideas worth extracting

StarForge's orchestrator removes unrelated models/backends to produce children. Deleting code is not itself evidence of faster inference. Use `sf-q3-8flash` as a source of small patches and measurement practices, not as a reason to switch engines. [Orchestrator][sfroot], [child][sfreadme]

### Priority transfer: Q4 expert staging and tails

The concrete source is commit [`08ea4d7`][sf60], “faster Q4 expert prefill tiles on M5”:

- **Q4_K:** retain the super-block header and quant words of a low/high-nibble pair in registers across K steps. Avoid reloading unchanged header data while preserving dequantized operands and summation order.
- **MXFP4:** read five aligned words for interior 17-byte blocks, with safe first/last-block handling, instead of seventeen byte loads. Keep exact unpacking and avoid out-of-row reads.
- **Expert tails:** use 16- and 8-token half tiles for the corresponding small remainders, retaining within-token arithmetic. This targets 512–2048-token agent appends more directly than making all tiles larger.

The commit reports about **+3.0% prefill at 8192 tokens, 95% interval +1.1% to +5.2%**, with unchanged decode and bitwise checks. Its section measurements include gate/up GPU time −13% and down −3.6% at approximately 2053 tokens. These section improvements are not whole-model improvements. The subsequent fixed-start performance record mixes cumulative steps; do not attribute all its append gains to this commit. [Commit and implementation][sf60], [performance record][sfperf]

The child README's broader Q4 sweep reports +2.2% to +11.5% prefill at 2K–64K against upstream `0aaea5a`, with only two runs per build and several changes combined. It does not establish that those gains remain incremental to your local #1154 baseline, or that they persist at 245K. Its Q2 tail and decode results do not describe your Q4_K/MXFP4 path. [Benchmark conditions][sfreadme]

**Rejected in StarForge:** double-buffered expert staging increased gate/up GPU time by about 29%; a 48-token remainder tile also lost. These agree with the need to account for register/threadgroup pressure and extra dispatches. Do not revive them without a new bottleneck or design. [Reviewed PR registry][sfregistry]

### Later transfer: MTP bookkeeping, with prefill cost included

StarForge implemented cache-only predictor priming, GPU token-embedding gathering, and chained draft submission. Priming increased code tokens/cycle from **1.83 to 2.46**, but initially cost about **4% MTP-mode prefill**; cache-only priming recovered about **2.1%** in its incremental experiment. A different acceptance/cost policy was measured and dropped after hurting code decode. These are useful ideas, not universal improvements. [Registry][sfregistry]

Its `82` work repaired a greedy divergence by making verifier rows follow serial-token arithmetic. Keep the distinction between plain-path bit equality, MTP-path equality to the previous build, and MTP equality to serial decode. If adopting predictor changes, budget the prefill overhead and validate persistent predictor state before considering their decode gain. Your local graph already has verifier snapshots and restore machinery; port only genuinely missing pieces.

## 5. Strata: source-level transfer assessment

Strata is a CUDA/HIP engine built around a consumer PC's limited VRAM, RAM-resident CPU experts, PCIe transfers, and disk PLE. Those placements differ materially from resident Q4 on unified memory. Its usual compressed PLE and quantized KV also differ from your artifact. Its benchmark tokens/s are not an M5 forecast. [Architecture][stratahow], [details][stratadetails]

The classifications below mean:

- **Implemented:** the feature exists in the inspected donor source; it is not thereby implemented or validated in DS4.
- **Transferable:** a specific DS4 adaptation is plausible without changing represented weights or intended arithmetic.
- **Speculative:** DS4 speed or parity has not been established, or the architecture/numerical change is substantial.

| Strata implementation inspected | DS4 transfer and status | Correctness or practical limit |
| --- | --- | --- |
| `PleReader`: bounded 8-way raw-row cache, page-coalesced jobs, sorted offsets, ticketed completion, one I/O worker | **Implemented donor; transferable after #1154.** Cache original BF16 bytes and merge duplicate/page-adjacent reads while retaining the existing overlap worker. | DS4 already sorts and deduplicates batches and parallelizes reads. New value is persistence across batches/turns and page coalescing. Extra memory and CPU locks can erase a benefit; retain DS4's errors rather than copying Strata's invalid-row zero-fill behavior. |
| Near-tail prompt checkpoint at an already completed chunk | **Implemented donor option; high-value transfer.** Save one additional useful frontier without altering chunk geometry. | Bounded cache; extra save/write time; not an arbitrary earlier prefix sliced from current recurrent state. Strata's checkpoint-grid alternative failed its local numerical gate. |
| Anticipatory message-boundary checkpoint | **Implemented opt-in donor; transferable policy, numerically conditional.** Useful for edited final messages and agent branches. | It may split chunks, changing rounding. Historical first-edit reduction of 33.1% combined boundary policy and chunk size; it is not an isolated DS4 estimate. |
| Conversation parking/parity gate compares GDN, PLE history, tail, pooled/indexer state, KV and tokens | **Implemented donor test pattern; directly transferable.** Build A→B→A restore and forced-pressure oracles around DS4 state. | A matching answer or claimed cache-hit count is insufficient. Prove a restore occurred and that pressure actually forced eviction/fallback. |
| Resident MoE grouping permutation, `STRATA_MMQ_RESIDENT_SORT_NE` | **Implemented opt-in donor; speculative performance, transferable scheduling idea.** Stable-sort fully resident experts by token count; keep each expert's row order and restore the original slot map. | DS4's current grid is different. Sort overhead, launch order and thermal effects may dominate. Do not reorder top-k reduction or turn this into activation-quantized MMQ. |
| Prompt output buffer aliases dead embedding buffer (`bo = emb`) | **Implemented donor; transferable lifetime audit.** Reuse DS4 scratch only after its last GPU consumer. | At fixed geometry this is a memory optimization, not a speed guarantee. Auto-growing chunks spends the saving and changes arithmetic. Strata reports 320 MiB saved at T=32768; the analogous T×2560×4 allocation is 80 MiB at 8192, only if DS4 actually has that dead allocation. |
| GDN key-head grouping and pipelined serial recurrence | **Implemented donor; transferable kernel-design idea.** Stage shared q/k once for value heads sharing a key head; keep sequential recurrence and reduction order. | CUDA occupancy requirements and warp layouts cannot be copied to Metal. DS4 already has specialized GDN paths; compare actual loads/register pressure before implementing. |
| GDN chunked WY recurrence (`STRATA_GDN_CHUNKED`) | **Implemented opt-in; speculative Metal port with numerical change.** Separate research lane. | Different accumulation order; first-token KL reported at 0.002–0.009 nats despite matching tested top tokens. Recurrence 1.8× on RTX 5090, slower on 3060/5070. Neither speed nor bit equality transfers. |
| Measured-cost draft policy chooses lookup versus MTP using expected accepted tokens per millisecond, with probes and stale-cost refresh | **Implemented donor; transferable decode idea.** Learn M5 cycle costs from the real session and re-probe after regime changes. | Do not copy RTX timing priors. Changing a draft source/depth may change opportunistic nonzero-temperature output even if greedy verification is correct. |
| Streamed KV prefetch and expert DMA/CPU overlap | **Implemented donor/opt-in paths; limited transfer.** Reuse lifetime/event discipline where DS4 has an actual asynchronous producer. | Resident unified-memory Q4 has no equivalent PCIe expert-miss bottleneck. Strata's historical KV-prefetch reduction of 4.1–5.3% came from streamed KV on two 3080s; its pure-upstream port had not established GPU speed/parity. |

Sources: [PLE reader][strataple], [near-tail checkpoint][stratatail], [message boundary][strataboundary], [conversation parity gate][stratacachegate], [resident sort][stratasort], [buffer implementation][strataprefill], [GDN parity/benchmark source][stratagdn], [draft policy][stratapolicy], [streamed KV caveats][stratakv].

### Numerical tradeoffs to reject from the default queue

Strata's CPU-expert versus GPU-cache comparison reported only **95.0–97.7% top-1 agreement** over its fixed texts, despite similar aggregate perplexity. That is not a byte-exact donor oracle. HIP MMQ uses quantized activations and reported nonzero numerical error; its 1.80–2.02× prefill comparison was against an existing HIP snapshot, not pristine upstream or DS4. [Cache comparison][stratacacheparity], [HIP performance and limitations][stratahip]

Do not port lower-bit KV, quantized PLE, activation quantization, half-the-experts “Coder” packs, or the experimental speed projection into a no-quality-loss engine optimization. The projection changes the residual itself and its measured answer distribution; it is a model-behavior change. Coupled/Gumbel exact sampling is interesting, but changes sampler mechanics and is outside the chosen opportunistic-MTP baseline. [Strata details][stratadetails]

The 8 October Strata head records IQ3_S decode corruption with stage pinning enabled, likely from buffer reuse before an asynchronous copy completed. This is a concrete reason to borrow its **ownership tests**, not its default scheduling assumptions. [Release-gate commit][stratahead]

## 6. Relevant open DS4 PRs and how to use them

Statuses are from this review on 9 October; recheck before integration. “Already local” refers to observed equivalent local work, not upstream merge status. The review covered the newest 100 open PRs plus selected older Qwen candidates and the donor registry; it is not a claim that every DS4 PR was audited.

| PR / reviewed head | Classification and decision |
| --- | --- |
| [#1154][ds1154] | **Already local baseline.** No application recommendation and no new gain assigned. |
| [#1150][ds1150], `04dbebe` | **Implemented unmerged prefill candidate.** Deferred HC residual write folded into next norm. Reported +2.4% at 8K, +1.3% at 32K, byte equality. Preserve eager writes for PLE consumers, final trunk capture, tiny verify rows, diagnostics and steering. |
| [#1179][ds1179], `b7093a2` | **Implemented WIP bundle; selective extraction only.** Includes exact verifier rows, lookup drafting, PLE caching/overlap, short first prefill head, expert tiles, decode fusions and command-buffer polling. Description is only “WIP”; no controlled whole-PR resident-M5 estimate was supplied. Its PLE overlap duplicates your baseline concept. |
| [#1056][ds1056], `37f66ba` | **Mixed donor.** Useful exact load reuse, predictor-state and dense-prefix ideas; wholesale SSD-streaming integration is a mismatch. Its latest body limits measured gains to short M1 Max Q2 streamed workloads, reports a −4.44% ordinary-decode tradeoff, and a changed Qwen checkpoint payload version. No “up to 40%” extrapolation to resident M5 Q4. |
| [#1062][ds1062] | **Partially upstream already.** Native session batching and several grouped kernels are not missing features. Use StarForge's per-commit registry to identify unmerged predictor ideas, then compare current DS4 source. Batch throughput is secondary to single-session latency here. |
| [#1170][ds1170], `80db39c` | **Transferable cache correctness/performance candidate.** Protect the incoming best checkpoint when storing the outgoing evict snapshot. Published reproducer was DeepSeek on M3 Max, not Qwen; reproduce main/subagent disk pressure locally. |
| [#1194][ds1194], `ce9fd0b` | **High-relevance cache candidate.** Stop repeatedly saving/reloading a forked Responses frontier; heal once against canonical text. Published Qwen M5 reproducer is pertinent, but text-only and narrow. A legitimate history rewrite still requires a rebuild. |
| [#1157][ds1157], `24c6197` | **Transferable cold-prefix selector.** Recognize ChatML role markers rather than absent dedicated user/assistant IDs. Local selector still has the older dedicated-marker interface. Useful for shared tools/system prefixes, not a raw kernel speedup. |
| [#1155][ds1155], `8f61ece` | **Accounting/state-validity fix.** Detect backend resets behind supposed live hits and report full rebuild progress. Use when auditing replay, so cached-token reports cannot masquerade as saved computation. |
| [#1169][ds1169], `995fba5` | **Equivalent local work already present.** Exact tool spans, EOS and restored replay identity. Retain tests; no second application. Published Qwen test used exact sampling, so exercise your non-exact production path too. |
| [#1175][ds1175], `9d471c4` | **Equivalent local guard already present.** Validate the replayed parent before tool-ID reuse; compaction must reach the model. Retain as correctness baseline even when it reduces cache hits. |
| [#1149][ds1149], `c97a1a9` | **Numerical tradeoff, already locally evaluated.** Keep classic QSA default; any reconsideration needs long agent-quality evidence. |
| [#1127][ds1127], `c71ca56` | **Scheduling analogy, not a direct Qwen patch.** Its eligible path is DeepSeek resident callback prefill at 32–512 tokens. Published +2–5% is not a Qwen estimate; copy ownership/drain discipline only if a Qwen trace exposes the same gap. |
| [#1185][ds1185], `777f4e3` | **Defer.** Optimizes exact MTP at nonzero temperature; explicitly leaves opportunistic mode unchanged. No expected benefit in the chosen configuration. |
| [#1167][ds1167] / [#1168][ds1168] | **Decode ideas only.** Current patches target DeepSeek/DSpark, not Qwen. Strata and #1179 provide more direct Qwen lookup and cost-policy references. |
| [#1115][ds1115] | **Split review.** Template correctness can matter; TurboQuant KV is a precision tradeoff and stays out. StarForge also split these rather than taking the PR wholesale. |
| [#1118][ds1118] | **Conditional scheduler knob.** Idle prefill quantum applies to batched serving. Keep out of the main baseline unless testing genuine concurrent sessions. |
| [#1182][ds1182], `b0ce338` | **Conditional native-agent persistence.** Supports image archives in `ds4-agent`; it does not provide generic server image-disk-cache reuse. Relevant only if that native-agent workflow is used. |

For #1179 specifically, its prefill commit [`7cd48a9`][ds1179prefill] introduces a roughly 640 MiB raw-row cache and a shortened first chunk. Do not take either default blindly: scope cache identity/lifetime to the loaded model, bound memory, and test concurrency/failure behavior. The first-head change alters chunk boundaries and needs a complete parity check even though its comment claims unchanged arithmetic for sufficiently large splits. Its M3 Ultra tile gates are not M5 tuning evidence. Its later draft-table/head changes also need review for draft precision and opportunistic acceptance effects.

## 7. Ordered experiments

Effort ranges are planning estimates for one engineer with working model fixtures, not donor measurements or delivery commitments. Each candidate gets a separate switch or binary; stack only candidates that passed individually.

### E0 — Freeze identities and establish a short current control

**Effort:** half a day. **Expected speed gain:** none; prevents misleading attribution.

Record source SHA, local patch set, compiler/macOS, binary hash, model and encoder identity, tensor formats, context allocation, actual chunk boundaries, power/thermal state, MTP depth policy, sampling/reasoning settings and KV directory/budget. Check the deployed binary rather than assuming it matches HEAD. Keep #1154 and the existing tool/history fixes enabled in every performance control.

Run one fresh-16K control, one small append at a long frontier, and a main→subagent→main cache sequence. This is a current anchor, not a repeat of the entire historical benchmark. Profile a separate representative request at 16K and 128K/approximately 245K to distinguish expert staging, dense projections, GDN recurrence, attention/indexer, residual PLE wait, and checkpoint I/O. Preserve production callback behavior in the server test.

**Stop condition:** unexplained changes versus the historical configuration, swap/page-fault pressure, invalid backend state, or a different quant. Resolve identity first.

### E1 — Eliminate repeated replay in the actual agent workflow

**Effort:** 1–2 days for reproducer plus narrow fixes. **Potential:** seconds to tens of seconds per affected turn; not an increase in raw prefill tokens/s.

Replay a sanitized captured request sequence with the actual API and reasoning settings. Cover uninterrupted tool calls, A→B→A switching, restart, cancellation, mid-history compaction/edit, and multiple sampled tool calls with client re-rendering. First retain the existing #1169/#1175-equivalent fixes. Log canonical prompt length, live frontier, common token prefix, actual restored tokens, actual evaluated tokens, save/load time, checkpoint reason, evicted entry, and first meaningful streamed delta.

Apply only missing changes that match a reproduced signature, in this order:

1. **#1170** when outgoing storage evicts the checkpoint about to be loaded.
2. **#1194** when the common prefix stays frozen and the same fork is reloaded repeatedly. Require one necessary heal, then cheap subsequent turns.
3. **#1157** when independent sessions cannot reuse the stable ChatML system/tools prefix.
4. **#1155** if a backend rebuild is being falsely reported as a live hit.

The #1170 published DeepSeek example reduced a return from 29.24 s prompt time to 0.36 s, but this is evidence of mechanism, not a Qwen forecast. Your launcher reports a 38 s replay after agent switches from a 14,336-token fallback in a 65,867-token session. At the same speed, a 3% raw throughput gain saves only **1.11 s** of that replay; avoiding the replay could save most of the 38 s, minus restore/suffix costs. [Eviction reproducer][ds1170]

**Tests:** prove exact prompt semantics, next logits and recurrent state after restore; force a genuinely tight disk budget; compare A→B→A with uninterrupted A; reject changed model/context/image identities; include failure while writing/loading. A compacted request must see the compacted history, even when rebuilding is slower.

### E2 — Port StarForge Q4 staging in three independent steps

**Effort:** 1–3 days. **Evidence-backed estimate:** donor +3.0% at 8192 for the whole staging/tail change; local incremental gain unknown. Aim for a reproducible low-single-digit improvement, allowing zero.

1. Q4_K header/nibble-pair register reuse only.
2. MXFP4 aligned packed loads, guarding first/last blocks and arbitrary row alignment.
3. 16/8-token expert remainders, preserving each token's MMA/K order.

Map [`08ea4d7`][sf60] onto your current `qwen4_load_raw16`/NAX staging paths rather than replacing whole donor files. Keep resident expert placement, PLE overlap, all precision levels, and default Q4/MXFP4 formats unchanged. Check extra registers and launch count. Do not add double buffering, NAX32 globally, larger BM, or grid reordering to this experiment.

**Shapes:** donor-like 8192 fresh, 512/2048 appends; 16K fresh; append 128/512/2048/8192 at 64K, 128K, 192K and about 245K frontiers. Use observed expert-count histograms as well as synthetic counts 0, 1, 7/8/9, 15/16/17, 31/32/33, 63/64/65; test block boundaries and guard bytes.

**Gate:** exact mid/down outputs, full-vocabulary frontier logits and continued state relative to the existing kernel at the same geometry. Decide tiny changes with alternating microbench section ratios, then confirm uninstrumented whole-prefill and ordinary/MTP decode guards. The donor recorded a no-op that looked +3% faster in its whole-prefill harness; include an A/A control before trusting a small win.

### E3 — Test #1150's deferred HC writes

**Effort:** 1–3 days. **Published estimate:** +1.3–2.4% end-to-end prefill at 8K/32K on M5 Q4. Additional gain on your baseline remains unmeasured. [#1150][ds1150]

Carry pending branch/injection state into the next stream norm, preserving original operation order and materialization rounding. Keep eager materialization when PLE, the final trunk predictor capture, steering, debug dumps, or tiny verification rows read the residual directly. Validate ping-pong injection buffers across exceptions and cancellation.

Use `DS4_QWEN4_NO_HC_DEFER=1` as the control on the isolated candidate build. Compare with StarForge staging off first, then run a small factorial check: baseline, staging only, HC only, both. Gains are not additive; shared bandwidth and thermal behavior can change their combination.

**Tests:** bytewise R/xn/injection parity across actual mixer formats, T=1/2/3/4/8/9 and larger batches, all eager-consumer boundaries, nonzero initial state, image path, steering enabled/disabled, prefill cancellation and recovery, subsequent ordinary and MTP continuation. The local losing combine+norm experiment is a reason for this careful split, not a reason to rerun that exact losing code.

### E4 — Strata-inspired BF16 PLE row caching and read coalescing

**Executed: default cache rejected.** Reused-history gains did not survive the
first-use gate, and pre-initializing the bounded mapping did not reliably cure
the problem. The original experiment design below is retained for provenance;
do not rerun or deploy its rejected candidates unchanged. Sparse baseline row-page
coverage also argued against coalescing; actual post-cache misses were not measured. A future retry needs attribution of
cold-miss lookup/insertion cost or a measured background-priming/admission
policy. Those ideas remain unimplemented. [E4 evidence](QWEN38_PLE_CACHE_E4.md)

**Effort:** 1–3 days. **Estimate:** unknown; bound it from exposed post-#1154 wait time, not the old 1.422 s serialized bucket.

Start with a bounded, per-model cache of raw 320-byte BF16 rows, separate from next-chunk staging. Suggested experimental budgets: **0, 64, 256 and 512 MiB total**, including metadata; allocate lazily or shrink safely under pressure. Keep all existing BF16-to-FP32 conversion and invalid/short-read rejection. Record cache hits, physical read count/bytes, deduplication, worker service time, consumer wait, metadata contention and resident-memory growth.

First compare row caching alone; then page-coalesced misses using Strata's issue/collect pattern. DS4 already sorts/deduplicates sub-batches and uses parallel readers, so those existing features do not count as new work. Reading a 4 KiB page for a random 320-byte row can increase bytes; measure rather than assuming coalescing wins. Keep #1154's bounded worker and cancellation join semantics.

Run separate conditions: first-use row cache, repeated identical corpus, different code documents, and long real agent history with revisits. A warm in-process cache is not equivalent to a warm filesystem cache; report both where known. Namespace entries by model/table identity and clear them on model replacement. Review concurrency explicitly instead of blindly copying #1179's process-global cache.

**Bound:** if residual PLE wait is fraction `f` of baseline wall time and caching removes fraction `q` of that wait, ideal throughput gain is `1/(1-f*q)-1`. For example, `f=3%`, `q=50%` gives only **1.52%**. These are illustrative inputs, not measured fractions. CPU overhead, memory pressure and checkpoint I/O can reduce or reverse the gain.

**Tests:** exact rows/logits/state with cache on/off; duplicates across worker partitions; collision/eviction; changed model/table; truncated file, invalid BF16, failed read and retry; cancellation, teardown and MTP rollback. Memory growth must plateau under a long soak.

### E5 — Strata resident expert scheduling and scratch lifetime audit

**Executed:** count/skew attribution and same-NAX2 Q4_K/MXFP4 GPU replay are
complete. Stable ascending/descending order failed the screening gate; no
production sorting or alias change was retained. Keep the following design
as experiment provenance, not a recommendation to rerun the rejected variant.
The [E5 report](QWEN38_EXPERT_SCHEDULING_E5.md) records conditions and limitations.

**Effort:** 1–2 days per idea. **Estimate:** no credible published DS4 speed estimate; memory savings and speed are separate outcomes.

Test a stable expert permutation by route count only if a profile shows occupancy or imbalance that existing remainder kernels do not solve. Preserve per-expert token order, original route IDs/weights and top-k reduction order. Reconstruct the original scatter map before reduction. Compare small-count-first, large-count-first and current order; include sort/packing time and empty-expert costs. This is distinct from the already losing token-tile-first grid reorder.

Separately audit dead prefill buffers using Strata's `bo = emb` as a model. Reuse only storage whose last GPU read has completed or is ordered before the next write. Hold chunk geometry and memory-planner choices fixed first. Claim a memory reduction even if speed is neutral; do not claim Strata's +3.9% from a larger auto chunk as an arithmetic-preserving gain.

**Tests:** exact gather/scatter and final logits; active/empty expert mixtures; repeated/multiple routes; cancellation and command-buffer ownership; no alias across MTP predictor capture, image processing, concurrent requests, or checkpoint serialization. Drop immediately on a reproducible slowdown.

### E6 — GDN reuse without reformulating the recurrence

**Resolved:** [E6 report](QWEN38_GDN_E6.md). HOLD shared-head staging and default NSG tuning; no inference patch. The original experiment specification follows.

**Effort:** 1–3 days after a targeted bottleneck is established. **Estimate:** unknown; use the old approximately 3.2% all-glue bound to constrain epilogue claims.

Compare Strata's shared-key-head staging and pipelined recurrence against the actual Metal scan. Reuse q/k loads across value heads only while preserving state layout, operation order, FMA behavior and output normalization. Keep a nonzero incoming recurrent state in the oracle; zero-state-only tests miss continued-session bugs.

Avoid wholesale reuse of a token-serial decode kernel for an 8K prefill. Large-batch parallelism, register occupancy and state traffic differ. Keep chunked WY/scan algebra, new reduction trees and altered softmax/normalization rounding out of this exact experiment.

**Tests:** every output row and final recurrent state bytewise, convolution history, multiple chunk offsets, tails 1–9, 8191/8192/8193, appends near the native limit, checkpoint restore and MTP rejected prefixes. Compare synthetic inputs to an independent high-precision oracle as a supplementary check, not as permission to change the baseline bits.

### E7 — Improve checkpoint placement only if E1 leaves substantial gaps

**Resolved:** [E7 report](QWEN38_CHECKPOINT_E7.md). Long-gap gate reproduced; bounded completed-prompt saves retained in #1200. Interval-only alternatives were eliminated by actual-offset congruence, without redundant model runs. The original experiment specification follows.

**Effort:** 2–4 days for policy and persistence tests. **Potential:** workload-dependent replay avoided, offset by write amplification.

Prefer Strata's **already-reached near-tail frontier**: save one extra checkpoint useful for branching, without splitting the prefill chunk. Bound it and evict that supplementary tail before valuable periodic/shared anchors. Keep sampled token IDs, tool spans, logits, GDN/conv/PLE/indexer state and predictor state consistent at the saved frontier.

Only consider an anticipatory exact message boundary after proving that existing completed frontiers are insufficient. It may require a chunk split and therefore becomes a numerical-geometry experiment. Do not move boundaries merely to make an interval prettier. Do not synthesize an old recurrent checkpoint by truncating current KV: recurrent state is history-dependent and must come from a retained real frontier.

Compare requested intervals **10000 (control), 20000 and 30000**, which round to 10240, 20480 and 30720 under current 2048 alignment, while holding chunk geometry fixed. These are candidate policies, not recommended new defaults. Measure actual saves and recovered prefixes; some offsets remain unreachable for a particular step.

**Reachability detail:** the selector requires `live_tokens % rounded_step == 0`. With uninterrupted 8192-token chunks starting at offset `o`, saves exist only when `gcd(8192, step)` divides `o`. At step 32768, only 8192-aligned offsets can land. At step 10240, every 2048-aligned offset can eventually land, but consecutive reachable full-chunk saves are **40960 tokens apart**, not 10240, under that fixed-chunk assumption. Final tails, decode callbacks or scheduler quanta can create more opportunities; logs must establish the actual cadence. This explains why the launcher setting fixes reachability without guaranteeing a save every 10K tokens. [Selector source][dskvsource]

For snapshot size approximately `a*n+b`, regular saves every effective `s` tokens write about `a*N²/(2*s)+b*N/s`; this is a rough model, not a DS4 serialization contract. Your launcher records around 250 GB written during a 180K conversation at the old 2048 setting. Track measured bytes written, deleted bytes, peak disk use, save latency and PLE-read contention. A larger disk budget can postpone eviction but does not fix selection correctness or reduce writes.

**Tests:** resume from offsets 0/2048/4096/6144 modulo 8192; periodic and near-tail overlap; branch just before/after a checkpoint; cancellation and partial writes; restart; budget too small for both incoming/outgoing snapshots; changed parent history; exact next logits and subsequent tokens. Accept only a lower end-to-end replay-plus-save cost in the captured agent sequence.

### E8 — Decode work after the prefill/reuse queue

**Resolved:** [E8 report](QWEN38_DECODE_MTP_E8.md). HOLD exact ports after confirmed baseline greedy geometry drift and narrow cost measurements; defaults unchanged. The original experiment specification follows.

**Effort:** 2–5 days for a selected change and long-session gates. **Estimate:** donor gains are workload-specific; no portable numerical forecast.

First compare ordinary serial decode with current MTP verifier rows, then inspect #1179's stronger exact-row tests and StarForge's divergence fix. Decide explicitly whether correcting a pre-existing greedy mismatch changes the reference baseline; do not bury a behavioral correction in a prefill benchmark.

Then evaluate missing cache-only predictor preparation, embedding gathering and chained submission. Charge added predictor prefill/restore work to request latency. Use Strata's expected-tokens-per-millisecond policy or Qwen lookup drafts only if code-copy density and measured cycle costs justify them. Measure plain cycles, first/second-draft acceptance, committed tokens/cycle, draft/verify/restore time, rejection streaks, and emitted tokens/s; more accepted tokens can still be slower.

Test at the production nonzero temperature as well as greedy. A changed opportunistic draft policy may alter the accepted-token mix and coding trajectory; require completed tool/coding task evaluations. #1185's exact-sampling results are not estimates for this lane. Keep sustained concurrency/idle-quantum tuning separate unless genuine simultaneous subagent requests are the workload.

## 8. Benchmark matrix and acceptance rules

### Fixtures and measurements

| Fixture | Required conditions | Primary outputs |
| --- | --- | --- |
| Fresh prefill | 8192, 16384, 65536, 131072, 196608 and about 245760 input tokens; zero KV reuse; warmed resident weights | Actual evaluated tokens/prefill seconds, total first-delta latency, exposed PLE waits, peak memory. Start with 16K and targeted shapes; expand only winners. |
| Live append | 128/512/2048/8192 new tokens at 64K, 128K, 192K and near 245K retained prefixes | Suffix tokens/s and seconds, exact retained/evaluated frontier, next logits and decode guard. |
| Agent replay | Stable system/tools prefix; sampled calls; A→B→A; restart/cancel; compaction and edits | Replay tokens, load/save cost, time to first useful delta, whole request/task time, exact intended history. |
| Decoder guard | Fixed 128–512 generated tokens, ordinary and existing opportunistic MTP; code and prose | Tokens/s, cycle breakdown, output/logit parity where claimed. Include post-prefill thermal effects. |
| Long task | Multi-hour coding session approaching native context, including compaction, tools and occasional images | Completed task tests, malformed calls/retries, unwanted rebuilds, memory/disk growth, p50/p95 turn latency. |

Use frozen code/document prompts and tokenized lengths. Keep model, renderer, reasoning, precision and native context identical. Separate no-KV-reuse from cold disk/cache conditions. A near-full context still needs room for the output. Avoid turning every microcandidate into a full multi-hour campaign: kernel oracle → targeted pair → long-frontier check → survivor soak.

Run warmed, interleaved **ABBA/BAAB** pairs. Begin with 4 observations per arm for triage; for expected 1–3% wins use at least 8 valid paired observations and extend only when uncertainty matters. Record raw times, GPU clock/thermal state, memory pressure and A/A variation. Bootstrap paired time ratios and report intervals, not just peak tokens/s. Normalize component microbench times against an unchanged section when appropriate; do not use synchronized stage timing to decide an overlap optimization.

### Correctness has four distinct levels

1. **Exact optimization:** same weights, same computation geometry, all changed outputs/state/logits bytewise equal to control. This is the default queue.
2. **Greedy token agreement:** useful additional evidence, but insufficient to claim exactness or sampling equivalence; near ties can diverge later.
3. **Numerical reformulation:** report max/mean full-logit error, KL, top-k/margin changes and teacher-forced NLL; evaluate independent completed coding tasks. Same tested top-1 is insufficient.
4. **Changed model/sampling:** quantization, steering projection, expert pruning or opportunistic-policy changes require a separate behavioral comparison. Do not label them no-loss engine optimization.

For an exact candidate, a positive speed result with failed parity is a rejection, not a reason to loosen tolerances. For cache changes, compare state only against a fresh/uninterrupted run using the same computation boundaries; when geometry differs, explicitly classify the numerical comparison. Validate actual next decode after restore, not just serialized bytes or final output text.

**Suggested decision rule:** keep a speed candidate when the paired interval supports a positive gain in the intended fixture and whole agent requests do not meaningfully regress. Treat a repeated >2% ordinary/MTP decode loss as a failure of an exact prefill candidate unless the measured task wall-time benefit clearly justifies the tradeoff and it is recorded separately. Memory-only savings can be retained with exactness and no demonstrated slowdown. No tiny uncertain win warrants taking a risky scheduling rewrite.

## 9. Concrete test entry points

### Local execution rules

Follow `AGENTS.md` and read `AGENT.md` before implementation. Use `~/.bin/ds4-q38fn-start`, `ds4-stop`, and `ds4-monitor q38fn` for managed server experiments, configuring `DS4_*` and `DS4_EXTRA_ARGS`. Use an isolated test KV directory. Run standalone model benchmarks sequentially in a scheduled model-loading window after stopping the managed server; never overlap huge model processes. Avoid large CPU inference on macOS.

Inspect each server test’s lifecycle before running it. `test_server_tool_replay.py` already uses the managed launchers with isolated directories; `test_server_turn_boundary.py` owns an unmanaged server subprocess and needs adaptation or a managed endpoint fixture. The tool-replay test uses exact MTP and 2048-token chunks as supplemental regression coverage; repeat agent reuse with production non-exact MTP and 8192-token chunks.

Keep each experiment based on the actual patched baseline with #1154 enabled. A new worktree must explicitly select that revision; a default upstream-main checkout would omit local patches. This review observed `local-changes`, while the repository instructions designate `my-changes` as the long-lived patch branch: resolve the relationship before integration. Do not switch branches or sync upstream as a side effect of measuring a candidate. When deliberately syncing, fetch `origin` and rebase `my-changes` onto `origin/main`.

Use `make` and the applicable regression/kernel tests. Preserve normal Metal, SSD streaming, CUDA, and distributed paths. When a major change can affect distributed inference, ask before testing it; when it can affect CUDA, request access to the CUDA host rather than claiming local Metal checks cover it.

These are instructions for the implementation campaign, **not checks executed during this document review**. Run them in an isolated candidate checkout during an available model-loading window, with an isolated KV directory. The target names and benchmark options below were checked against the local source.

```bash
# From an isolated DS4 checkout; use the same existing artifact in every arm.
MODEL=/Users/matthijs/Projects/ds4/gguf/Qwen3.8-Flash-Next-Q4.gguf
mkdir -p work

# Relevant model-free and kernel gates, selected according to changed code.
make -j4 ds4_test speed-bench/metal_prefill_variant_bench
./ds4_test --server
make test-qwen4-kernels test-qwen4-prefill-reuse test-q8-prefill-variants
make test-qwen4-ngrams

# Disk PLE failure/recovery on the real model.
make tests/test_qwen4_ngram_state
./tests/test_qwen4_ngram_state "$MODEL"

# Existing local tool/EOS/restart-reuse coverage.
# Adapt this unmanaged test to managed launchers before running:
# python3 tests/test_server_turn_boundary.py --model "$MODEL"
# This test already uses managed launchers (supplemental exact-MTP coverage):
python3 tests/test_server_tool_replay.py --model "$MODEL"

# Prefill checkpoint, restore, rewind, and MTP boundary checks.
DS4_TEST_MODEL="$MODEL" DS4_TEST_GLM_MTP=1 DS4_TEST_MTP_EXACT=1 \
  ./ds4_test --qwen4-prefill-checkpoints --qwen4-restore-reuse \
  --session-snapshot --session-rewind --session-rewind-resample
python3 tests/test_qwen4_checkpoint_replay.py --model "$MODEL"
python3 tests/test_qwen4_mtp_limits.py --model "$MODEL"
python3 tests/test_qwen4_logit_dump.py --model "$MODEL"
```

The exact-mode checkpoint run is supplemental lifecycle coverage; repeat the relevant real-session cases with the production opportunistic configuration. `test-qwen4-q2` guards shared low-bit code when touched, but is not the performance target. Use Metal API validation for altered asynchronous buffer ownership and the existing command-memory tests when changing submission or aliasing.

For an isolated #1150 build, the existing variant harness can compare the rollback switch in one binary:

```bash
./speed-bench/metal_prefill_variant_bench \
  -m "$MODEL" --prompt-file ds4.c \
  --candidate-env DS4_QWEN4_HC_DEFER_AB \
  --control-env DS4_QWEN4_NO_HC_DEFER=1 \
  --prefill-chunk 8192 --prefix-tokens 16384 \
  --ctx 262144 --warmup-tokens 16384 --repeats 4

# 2048-token append after an identically established 128K prefix.
./speed-bench/metal_prefill_variant_bench \
  -m "$MODEL" --prompt-file ds4.c \
  --candidate-env DS4_QWEN4_HC_DEFER_AB \
  --control-env DS4_QWEN4_NO_HC_DEFER=1 \
  --prefill-chunk 8192 --initial-tokens 131072 \
  --prefix-tokens 133120 --ctx 262144 \
  --warmup-tokens 16384 --repeats 4
```

Do not pass `--tolerate-drift` for the exact queue. The dummy candidate variable distinguishes the candidate arm; actual behavior is controlled by the PR's rollback variable. For new kernel candidates introduce similarly scoped switches or use paired binaries. The harness checks frontier logits; add intermediate state/draft checks where the changed code requires them. It does not reproduce disk-cache eviction, HTTP latency, production MTP or a completed autonomous task. Its source prompt also does not replace frozen realistic code/document fixtures.

For numerical candidates, the existing official scorer provides teacher-forced references:

```bash
# Build score_official using the repository's quality-testing instructions.
gguf-tools/quality-testing/score_official "$MODEL" \
  gguf-tools/quality-testing/data/qwen38-flash-alibaba-100/manifest.tsv \
  work/qwen-short.tsv 4096
gguf-tools/quality-testing/score_official "$MODEL" \
  gguf-tools/quality-testing/data/qwen38-flash-alibaba-long/manifest.tsv \
  work/qwen-long.tsv 32768 --continued-prefill 256
```

Use those small official fixtures as supporting evidence; their 2K–24K prefixes do not qualify 128K–245K agent quality. Add frozen long code continuations, schema-valid tool calls, edit/patch tasks with independent repository tests, and matched-budget completed tasks. Compare candidate and control at the same sampling policy. Near-equal NLL is not proof of identical long-task reliability. [Existing validation documentation][dsqwen]

## 10. Expected outcome and rollback

The most defensible initial deliverables are a measured exact Q4 staging patch, an isolated #1150 verdict, and an agent-cache report showing where replay time is actually spent. Next comes a bounded BF16 PLE-cache decision based on exposed waits. Strata is especially useful for cache placement, lifetime ownership and stronger restore oracles; its hardware-dependent streaming and numerical reformulations are lower priority.

Preserve a control binary and source revision, model identity, ordinary/MTP output and logit fixtures, and an isolated cache baseline for every step. Roll back a kernel or policy by its switch/binary; do not delete production checkpoints to make a benchmark cleaner. If a change alters the payload ABI, use a separate versioned experimental cache and account for the rebuild cost. Promote a combined build only after the exact gates, long-frontier checks, request-level regression checks and survivor soak pass.

Record each result as **implemented and locally measured**, **implemented donor only**, **transferable but unmeasured**, **numerical tradeoff**, or **rejected**, with workload, identities, raw times and an uncertainty interval. Keep #1154's historical benefit out of all incremental totals.

## 11. How to start: workflow, skills, and tools

1. **Read the execution report first.** E0/E1 and the Q4 reuse qualification are complete. Freeze the current working tree and binaries, including the retained Q4 patch, as the next baseline. Do not reapply #1154 or Q4 reuse, or rerun rejected candidates unchanged.
2. **Read the completed E4–E8 decisions before choosing new work.** E4 row
   caching and E5 count sorting failed the performance gate. E5 scratch reuse
   has a 784 MiB theoretical bound without an unlocked operating point. E6 scan
   attribution and NSG tests are complete; whole-model signals do not qualify a
   default change. E8 found baseline greedy verifier drift and negligible CPU
   gather cost. Revisit held candidates only with new mechanism evidence;
   exact MTP work first needs an explicit numerical reference and geometry
   diagnosis. E7 checkpoint publication is retained in PR #1200 with its documented write-cost tradeoff.
3. **Keep the same experiment discipline.** Save identities, patches, raw timings, numerical comparisons, memory/thermal observations and keep/reject decisions under `speed-bench/results/`. Run one huge process at a time, warm exercised pipelines in a separate session, and keep synchronized diagnostics out of paired acceptance timing. Preserve managed server and isolated test-cache rules.

**Skills:** start with ordinary Codex repository work under `AGENT.md`; no installed specialist Metal-performance skill is required. After the first controlled experiment, `$skill-creator` can package the proven sequence as a focused `ds4-perf-experiment` skill with report templates and explicit exactness/rollback gates. Use `$openai-docs` for Codex worktree/skill configuration questions. No additional plugin is required for the initial experiment. [Official skill guidance](https://developers.openai.com/plugins/build/skills)

**Tools:** use local source search/editing and Git for the narrow patch; an explicitly based isolated worktree for the candidate; GitHub source/PR tools for pinned donor diffs; the existing Metal kernel and `metal_prefill_variant_bench` harnesses for correctness and timing; `DS4_QWEN4_TIMING=2` for separate diagnostic profiles; the managed launcher/monitor for agent-cache traces; and Python for paired timing statistics and reports. Run measurement arms and model-loading tests sequentially. Profile separately from uninstrumented acceptance runs. A worktree isolates code, not model processes, server ports, or KV directories. [Official worktree guidance](https://developers.openai.com/blog/mastering-codex-remote-for-engineering)

**For future investigations:** freeze the final integrated source/binary and read
all completed reports. Do not reapply #1154/#1198, rerun unchanged rejected
candidates or combine donor cumulative gains. Use High reasoning for numerical,
ownership and release review; Medium for diagnostic tooling and statistics.
Keep one root-owned model process and isolated caches. Any new kernel candidate
must establish its mechanism, exact nonzero-state/lifecycle behavior and paired
whole-request benefit before retention. Numerical variants require a separate
quality decision, rather than relaxed exactness tolerances.

## Source URLs

Public file links are pinned to the inspected revisions where possible. PR links provide the discussion, current status and diffs; head hashes in the table record the review snapshot. Local reports are identified above because they contain additional evidence not established by the public PR pages.

- [DS4 reviewed main commit][dshead] and [main history][dshistory]
- [DS4 Qwen setup and validation][dsqwen]; [speculation semantics][dsspec]; [KV selector source][dskvsource]
- [DS4 #1154: baseline PLE prefetch][ds1154]
- [DS4 #1150: deferred HC writes][ds1150]; [#1149: NAX QSA][ds1149]
- [DS4 #1179: WIP Qwen bundle][ds1179]; [its prefill commit][ds1179prefill]
- [DS4 #1056: mixed kernel/MTP/SSD series][ds1056]; [#1062: session/MTP batching][ds1062]
- [DS4 #1170: protect incoming checkpoint][ds1170]; [#1194: heal forked Responses state][ds1194]
- [DS4 #1157: ChatML cold anchor][ds1157]; [#1155: reset/hit accounting][ds1155]
- [DS4 #1169: exact tool replay][ds1169]; [#1175: parent-history validation][ds1175]
- [DS4 #1127: DeepSeek callback overlap][ds1127]; [#1185: exact-MTP optimization][ds1185]
- [DS4 #1167: DSpark lookup][ds1167]; [#1168: DSpark backoff][ds1168]
- [DS4 #1115: template/KV changes][ds1115]; [#1118: idle quantum][ds1118]; [#1182: native-agent image persistence][ds1182]
- [StarForge orchestrator][sfroot]; [Qwen child README][sfreadme]; [reviewed child head][sfhead]
- [StarForge exact Q4 staging commit][sf60]; [performance record][sfperf]; [upstream per-commit registry][sfregistry]
- [Strata reviewed head/release-gate change][stratahead]; [architecture][stratahow]; [details][stratadetails]
- [Strata PLE reader implementation][strataple]; [resident expert sort][stratasort]; [prefill/buffer implementation][strataprefill]
- [Strata near-tail checkpoint][stratatail]; [message-boundary policy and confounded timings][strataboundary]
- [Strata full-model conversation parity gate][stratacachegate]; [tests of that gate][stratacachetests]
- [Strata GDN exact and chunked parity/benchmark source][stratagdn]; [draft cost policy][stratapolicy]
- [Strata streamed-KV prefetch and validation caveats][stratakv]; [CPU/GPU cache numerical comparison][stratacacheparity]; [HIP performance/activation numerics][stratahip]

[dshead]: https://github.com/antirez/ds4/commit/fc80bd695da76ee14bcb86820bf900a5cdfda806
[dshistory]: https://github.com/antirez/ds4/commits/fc80bd695da76ee14bcb86820bf900a5cdfda806/
[dsqwen]: https://github.com/antirez/ds4/blob/fc80bd695da76ee14bcb86820bf900a5cdfda806/docs/QWEN38_FLASH_NEXT.md
[dsspec]: https://github.com/antirez/ds4/blob/fc80bd695da76ee14bcb86820bf900a5cdfda806/docs/SPECULATIVE_DECODING.md
[dskvsource]: https://github.com/antirez/ds4/blob/fc80bd695da76ee14bcb86820bf900a5cdfda806/ds4_kvstore.c
[ds1154]: https://github.com/antirez/ds4/pull/1154
[ds1150]: https://github.com/antirez/ds4/pull/1150
[ds1149]: https://github.com/antirez/ds4/pull/1149
[ds1179]: https://github.com/antirez/ds4/pull/1179
[ds1179prefill]: https://github.com/antirez/ds4/commit/7cd48a9bc14571040d401eaa2c99f8af24292dcb
[ds1056]: https://github.com/antirez/ds4/pull/1056
[ds1062]: https://github.com/antirez/ds4/pull/1062
[ds1170]: https://github.com/antirez/ds4/pull/1170
[ds1194]: https://github.com/antirez/ds4/pull/1194
[ds1157]: https://github.com/antirez/ds4/pull/1157
[ds1155]: https://github.com/antirez/ds4/pull/1155
[ds1169]: https://github.com/antirez/ds4/pull/1169
[ds1175]: https://github.com/antirez/ds4/pull/1175
[ds1127]: https://github.com/antirez/ds4/pull/1127
[ds1185]: https://github.com/antirez/ds4/pull/1185
[ds1167]: https://github.com/antirez/ds4/pull/1167
[ds1168]: https://github.com/antirez/ds4/pull/1168
[ds1115]: https://github.com/antirez/ds4/pull/1115
[ds1118]: https://github.com/antirez/ds4/pull/1118
[ds1182]: https://github.com/antirez/ds4/pull/1182
[sfroot]: https://github.com/Chida82/StarForge
[sfhead]: https://github.com/Chida82/sf-q3-8flash/commit/2d07f077ab5a75ea2ab3a0b2c63c7e2fea9a90b7
[sfreadme]: https://github.com/Chida82/sf-q3-8flash/blob/2d07f077ab5a75ea2ab3a0b2c63c7e2fea9a90b7/README.md
[sf60]: https://github.com/Chida82/sf-q3-8flash/commit/08ea4d7eb2e780e2d31690766600880e8dea8718
[sfperf]: https://github.com/Chida82/sf-q3-8flash/blob/2d07f077ab5a75ea2ab3a0b2c63c7e2fea9a90b7/speed-bench/perf-record.md
[sfregistry]: https://github.com/Chida82/sf-q3-8flash/blob/2d07f077ab5a75ea2ab3a0b2c63c7e2fea9a90b7/docs/upstream-prs.md
[stratahead]: https://github.com/Niko1221/Strata/commit/fb58e0dbc8399662c0e47c76578c6e878b14f6cf
[stratahow]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/docs/HOW_IT_WORKS.md
[stratadetails]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/docs/DETAILS.md
[strataple]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/ngram/ple_reader.cpp
[stratasort]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/prefill/mmq_resident_sort.hpp
[strataprefill]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/prefill/prefill.cpp
[stratatail]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/docs/PROMPT_CACHE_TAIL.md
[strataboundary]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/docs/MESSAGE_BOUNDARY_CACHE.md
[stratacachegate]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/tools/conversation_cache_parity.py
[stratacachetests]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/tools/test_conversation_cache_parity.py
[stratagdn]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/prefill/gdn_rec_parity.cu
[stratapolicy]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/spec/draft_policy.cpp
[stratakv]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/docs/KV_PREFETCH.md
[stratacacheparity]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/bench/results/2026-09-27-cache-parity/README.md
[stratahip]: https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/docs/AMD_HIP_PERFORMANCE.md
