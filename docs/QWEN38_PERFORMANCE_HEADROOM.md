# Qwen3.8 Flash-Next performance headroom in DS4

For the final branch audit and cumulative comparison including #1154, see
[accepted local improvements versus upstream](QWEN38_LOCAL_IMPROVEMENTS.md).

**Updated:** 2026-09-30  
**Project baseline:** `my-changes` at `39b2a3d`  
**Hardware:** Apple M5 Max, 128 GiB, macOS 26.6.2  
**Model:** DS4 Q4 GGUF (`Q4_K` gate/up, `MXFP4` expert down, BF16 PLE)  
**Scope:** prefill throughput, append latency, and an observed agent-loop latency comparison; decode remains a regression guard for DS4 prefill changes

This is the maintained version of the [downloaded session document](archive/QWEN38_PERFORMANCE_HEADROOM_CHATGPT_2026-09-29.md). The archived copy records the original proposals and estimates; this page records what the current code and measurements support. A proposed speedup is not a forecast until it survives a controlled A/B on the same model and workload.

For the later source review and proposed next experiments, see the
[9 October prefill-first optimization plan](QWEN38_PREFILL_OPTIMIZATION_PLAN.md).
Its source-review estimates are distinguished from the [executed first round](QWEN38_PREFILL_EXECUTION.md): retained exact Q4 register reuse measured +2.38% warmed fresh16K and +2.27% on C source. Older measurements below retain their original conditions. The completed
[E4–E8 reports](QWEN38_PREFILL_EXECUTION.md) retain a bounded checkpoint-placement
fix (#1200):36.92% less full workflow wall on the measured long-history fixture,
with approximately 1 GiB additional checkpoint data. This is replay avoidance,
not an additional kernel-throughput gain; E6/E8 defaults remain unchanged.

## Current result and size of the gap

| Workload | DS4 | oMLX | Interpretation |
| --- | ---: | ---: | --- |
| Fresh 16K prefill | 1,479 tok/s | ~2,592 tok/s | ~1.75× oMLX/DS4, same host and text; metrics and quant differ |
| Fresh 245K prefill | 1,350 tok/s | 2,306 tok/s | ~1.71×, same comparability caveats |
| Cached 8K append at 237K | 1,279 tok/s | 1,615 tok/s | 1.26× oMLX with SSD/GDN-sidecar cache |
| Cached 1K append at 245K | 1,043 tok/s | 547 tok/s | DS4's live-session path wins this short append |

The original document's **~1,400 → ~900 prefill curve** does not match this Q4 campaign. Its proposed 1,600–1,750 / 1,050–1,150 prefill targets have no measured basis for this checkout. The original generation and agent-session targets are outside the current scope; decode is checked only for regressions caused by prefill changes.

The cross-engine gap is real as an *observed end-to-end difference*, but it cannot be assigned to a DS4 kernel or treated as directly recoverable headroom. oMLX uses affine 4-bit experts and mostly lower-bit dense weights, a 29.8 GiB quantized PLE rather than DS4's 95.37 GiB BF16 table, different cache handling, and a TTFT-derived prefill metric rather than DS4's pure prefill window. Equal gate/up expert **byte counts** (43.07 GiB each) do not make Q4_K and affine-4 kernels equivalent.

### Where DS4 spends the fresh 16K request

The normal uninstrumented DS4 prefill took **11.075 s**. A separate instrumented run took **11.727 s**; its measured components are below. Keep the 5.9% instrumentation penalty separate from production timing.

| Component in instrumented run | Time | Share of GPU time |
| --- | ---: | ---: |
| GPU execution | 10.093 s | 100% |
| Routed MoE, including 3.108 s expert mid/down matmul | 3.686 s | 36.5% |
| GDN, including 1.939 s dense projections | 3.033 s | 30.1% |
| Attention, including 1.339 s attention matmul | 1.947 s | 19.3% |
| Hyper-connections | 1.351 s | 13.4% |
| PLE GPU kernels | 0.020 s | 0.2% |
| Host PLE staging, outside GPU work | 1.422 s | — |
| Logits/readback tail, outside GPU work | 0.212 s | — |

The oMLX trace measured **4.835 s of GPU execution** during its 5.950 s fresh-16K TTFT, but lacked usable shader names, so no oMLX operation-level breakdown exists. Comparing its 4.835 s with DS4's instrumented 10.093 s shows that the main time difference is GPU work; the instruments and formats still prevent causal attribution. The 1.422 s of serialized PLE staging is the clearest isolated host-side opportunity.

### What oMLX's recent prefill gains imply

Recent oMLX results point to a bundle of GPU execution changes, not a single scheduling trick. Before [#3903](https://github.com/jundot/omlx/pull/3903), oMLX measured **1,522 tok/s at fresh 16K** on M5 Max, close to DS4's **1,479 tok/s**; the PR's combined Flash-Next prefill changes raised that to **2,007 tok/s (+31.9%)**. Later [#3995](https://github.com/jundot/omlx/pull/3995) reports about **+10% end-to-end** from its M5 sorted gather-QMM MoE path; [#3982](https://github.com/jundot/omlx/pull/3982) roughly **+1–2%** for HC fusion; [#4006](https://github.com/jundot/omlx/pull/4006) roughly **+3–4%** for GDN recurrence; and [#4020](https://github.com/jundot/omlx/pull/4020) roughly **+5–8%** for QSA NAX, with expected numerical drift. These results use different baselines, model formats, shapes, and in some cases hardware; they are not additive forecasts for DS4. The near-parity pre-#3903 result suggests the gap accumulated through multiple engine and quantization changes rather than one missing optimization.


GDN fusion alone is also bounded: `conv_stream`, `gdn_prep`, and `gdn_out` total **360.6 ms** (3.1% of wall), while recurrence scan is **733.3 ms**. Even eliminating the entire former bucket cannot close much of the observed gap; fusion of only conv+prep would save less. A scan optimization and changes in dense formats or other GPU buckets would need separate evidence.

Chunking is also not an untested explanation: the local 16K comparison measured **1,480.34 tok/s at 8K chunks versus 1,436.74 tok/s at 16K**. Newer oMLX PLE overlap favors keeping multiple chunks, while its wide follow-on chunks can improve MoE row utilization. So simply raising DS4 to a single 16K chunk is not supported by the local result.

## Code audit of the downloaded proposals

| Proposal | State in DS4 at `39b2a3d` | Updated decision |
| --- | --- | --- |
| Selected-row QSA gather | Already implemented in the attention kernels: selected token IDs index K/V directly. The index scorer still scales with available blocks. | Profile index scoring, selection, and attention separately at 16K/128K/245K; do not plan a generic gather port or claim +5–12% long-context TG. |
| M5 wide/fused prefill | M5-specific vector index scoring and NAX dense/expert paths already exist. Fresh-16K GPU cost is dominated by expert matmuls and GDN dense projections. | Test a specific operation and shape using the current GGUF formats. The old +12–20% combined estimate is unsupported. |
| MTP verify specialization | Fused two/three row verify path and row-exact handling are present. | Outside prefill scope; run MTP decode only as a regression check if shared code changes. |
| Rejection capture/commit | Recurrent snapshots after verifier rows and swap-based restoration are present; rejected drafts do not normally replay the accepted trunk prefix. Exact-sampling replacement evaluates its new token as required. | Outside prefill scope; the claimed missing capture/commit path is already resolved. |
| Prefix tail reuse | `ds4_session_sync_internal` starts at the exact checkpoint length when the prompt begins with the live tokens. Disk checkpoints also exist. | Measure a real tool-loop request with live session and disk restore separately. oMLX partial-block-cache gains do not transfer directly. |
| PLE prefetch/hot rows | At baseline `39b2a3d`, BF16 rows were read from GGUF with `F_NOCACHE` and batch reads were sorted/parallelized, but next-chunk reads were serialized. One-chunk PLE read overlap is committed as `e38c9bd` on `my-changes`; the isolated upstream PR is [#1154](https://github.com/antirez/ds4/pull/1154). | The bounded overlap has post-transplant exact-logit checks; persistent hot-row caching remains a separate, memory-sensitive hypothesis. |
| Prompt/context-copy speculation | Native Qwen MTP exists; a Qwen history-copy proposal source was not found in this code audit. | Outside prefill scope. |
| Low-bit QSA KV / DFlash2 | No compatible Qwen DFlash2 drafter was established here; low-bit KV would change numerical behavior. | Outside prefill scope. |

The code locations behind this audit are `metal/qwen4.metal` (selected K/V access and attention), `ds4_metal.m` (index score/select and M5 dispatch), `ds4.c` (Qwen verifier snapshots, restore, PLE staging, exact-prefix continuation), and `ds4_server.c` (disk/live cache routing). This is a source audit, not a claim that every path was profiled in production.

## Controlled experiments completed after the source document

### PR #1149: NAX attention for fresh prefill

An isolated build of [PR #1149](https://github.com/antirez/ds4/pull/1149) at `c97a1a9` used the same GGUF, corpus, binary, and fresh-16K prompt in both arms. With full-16K warm-ups and ABBA/BAAB order, aggregate prefill throughput was **1,436.92 tok/s NAX vs 1,357.97 classic (+5.8%)**. The final top-1 token matched, but logits did **not** match exactly (maximum absolute difference **0.482179**). This is evidence for one prefill attention path, with run-to-run variation; it is not a measurement of the total oMLX gap or long-context generation. The PR code is not part of the `39b2a3d` project baseline.

A separate 64-token greedy check used the same 16K prompt once per arm (`/private/tmp/pr1149-control-64.txt` and `...nax-64.txt`). The continuations share their opening and later diverge. A matching prefill frontier/top-1 therefore does not establish trajectory stability; this tiny sample is not a statistical decode comparison.

A later same-binary check scored the six 2K–24K official code continuations (384 target tokens) with `--continued-prefill 256`, toggling only `DS4_QWEN4_NO_ATTN_MM_NAX`. Classic scored **0.093030 NLL** and NAX **0.092306** (NAX minus classic **−0.000724**). NAX improved three cases and worsened three; both had **375/384** hosted-reference top-token matches, while two greedy-prefix lengths changed. A descriptive paired case-bootstrap 95% interval for the NLL difference was **−0.00175 to +0.000394**. This small test found no aggregate continuation-likelihood regression; it does not prove equivalent behavior in long autonomous coding sessions with multiple compactions. Given the user's strict quality preference and the modest +5.8% prefill gain, keep the classic path as the trusted default while PR #1149 remains a separate quality decision.

### Bounded PLE staging overlap

The PLE overlap is transplanted from `53702bb` and committed as `e38c9bd` on `my-changes`; a checked-in regression is `27d301b`. A clean implementation-plus-test branch from `origin/main` is [PR #1154](https://github.com/antirez/ds4/pull/1154). It reads the next chunk's PLE rows while Metal processes the current chunk, using one extra host buffer capped at 128 MiB (80 MiB for the tested 8,192-token chunk). The prior controlled source-branch result was **1,431.25 vs 1,376.94 tok/s (+3.94%)**, with exact final logits across eight runs; a 768-token, three-chunk check was +6.0%. A post-transplant fresh-16K ABBA smoke measured **1,452.29 vs 1,366.63 tok/s (+6.27%)**, with exact final logits across all four runs. Treat that one-block result as integration evidence, not a replacement for the earlier multi-run measurement. A 1K append guard was **1,182.89 vs 1,179.24 tok/s (+0.31%)**, with exact logits. A real-session cancellation after the first 8,192-token chunk joined the worker, resumed to 16K, and matched rollback logits exactly. A fixture smoke forced an EBADF in the worker read; the synchronous retry returned exact rows. The checked-in Metal test exercised actual workers and compared exact chunk-frontier and decode logits with rollback for normal prefetch, cancel/resume, bad-fd synchronous retry, and unavailable thread. The `DS4_QWEN4_NO_PLE_PREFETCH=1` rollback remains available.

A separate 16K prefill + 64-token greedy decode guard ran control/prefetch/prefetch/control using `ds4-bench`. Mean generation throughput was **53.08 vs 53.49 tok/s** (steady tokens **53.54 vs 54.08 tok/s**) on the same Q4 GGUF. This small guard found no decode throughput regression; mean first-token latency was 26.63 vs 28.97 ms, too few runs to attribute that difference.

These two A/B results use different baselines and must not be added or compared as absolute throughput improvements. The PLE prototype was tested on a branch that includes PR #1149.

### Delegated prefill candidate check, 2026-09-29

A later bounded follow-up tested exact-logit candidates: Q4_K gate/up NAX32 (−3.40%), HC FFN combine+norm fusion (−3.50%), cap32→4 (−1.91% in a noisy ABBA block), and token-tile-first NAX grid reorder (−1.21%). All were rejected and their source edits removed. The cap result weakens the claim that excess inactive CTAs are a dominant cost; an active-tile compact scheduler remains only a hypothesis, not the source-audit conclusion. It would need a measured benefit large enough to justify its compaction and indirect-dispatch overhead. GDN prefill has staged parallel kernels and a separate token-serial decode-sized fused front; direct reuse at 8K is not justified. Full results: `speed-bench/results/2026-09-29-qwen-prefill-optimization/REPORT.md`.

The planned Q4_K gate/up pipeline change stopped at code inspection: the NAX kernel already loads the next raw block into registers before staging activations and running the current MMA. Dequantizing the next gate/up tile earlier would require an additional 8 KiB pair of threadgroup A tiles (about 10→18 KiB total), with a credible occupancy cost and no simple candidate to justify it. The MXFP4 expert-down kernel has the same one-block lookahead and analogous shared-memory issue. No kernel code was changed for these ideas.

A smaller, concrete Q8_0 direct-RHS NAX dispatch candidate **was** measured: use 64-token tiles instead of the existing 128-token tiles on Qwen prefill. One same-binary, same-GGUF fresh-16K ABBA block gave **1,343.47 tok/s candidate vs 1,395.15 tok/s control (−3.70%)**. All four full-vocabulary final logits matched exactly. The candidate was rejected and its temporary override removed; `make` and `make test-qwen4-kernels` passed. No long-context or decode run was needed for a losing prefill-only dispatch choice. See the local reports `speed-bench/results/2026-09-29-q4k-nax-prefill-prefetch/REPORT.md` and `speed-bench/results/2026-09-29-q8-nax-tile-prefill/REPORT.md`.

A Q8 unpack-to-F16 NAX prefill candidate also matched all **993,280/993,280** logits, but measured **−2.345%** in one fresh-16K ABBA block. Its prefill-only source change was reverted; see `speed-bench/results/2026-09-29-q8-unpack-f16-nax-no-go/REPORT.md`.

### Matched-shape routed expert microbenchmarks

On the M5 Max at E=512, top-10, K=2560, F=640, T=8192, DS4 measured **20.24 ms Q4_K mid + 12.27 ms MXFP4 down = 33.18 ms/layer**. A synthetic MXFP4 mid took **21.23 ms**, about 5% slower than Q4_K; MXFP4 mid+down totals about **33.5 ms** before DS4 list-build/surrounding costs. oMLX at matching geometry measured **24.64 ms segmented / 19.78 ms current NAX** with affine4 gs64, and **20.13 ms** with MXFP4 gs32. The MXFP4 comparison leaves about a **1.65×** DS4/oMLX timing ratio, but this is not a controlled kernel-only ratio: packing, output dtype, per-layer surrounding work, and synthetic weights still differ. Do not attribute the full timing delta to scheduling or MMA efficiency.

Two exact DS4 mid-kernel experiments were no-go: BM128 changed **18.58 ms to 36.85 ms (+98%)**; a K-pair variant changed **16.67 ms to 23.79 ms (+42.7%)**. Both source changes were reverted, and neither was tested end-to-end. These results do not validate a larger expert tile or paired-K path as headroom. Detailed microbench conditions and correctness results are in the corresponding `speed-bench/results/` expert comparison report.

## Quality gate: DS4 Q4 versus oMLX oQ4e

Both installed Qwen3.8 Flash Next artifacts were scored on the same official Alibaba continuations, one model process at a time on the M5 Max. DS4 used the local `score_official` on `my-changes` commit `e38c9bd`; oMLX used a direct teacher-forced scorer through `VLMBatchedEngine` and its Qwen4-exp adapter, with MTP unused. The local oMLX tokenizer and chat-template files have the same SHA-256 hashes as the fixture collection (`0997f410...7229b9f3` and `c3cf9e34...d7a81041`); prompt and target token counts matched in every case. Scores are total target negative log-likelihood divided by target tokens, lower being better.

| Fixture | Cases / target tokens | DS4 Q4, local Metal | oQ4e/oMLX, local Metal | oQ4e change |
| --- | ---: | ---: | ---: | ---: |
| Short | 100 / 5,696 | 0.290604 | 0.308918 | +0.018313 (+6.30%); worse on 75/100 cases |
| Long archive + code, 2K–24K prefix | 12 / 766 | 0.125333 | 0.128756 | +0.003424 (+2.73%); worse on 10/12 cases |
| Long code subset | 6 / 384 | 0.093503 | 0.097833 | +0.004331 (+4.63%); worse on 5/6 cases |

Descriptive paired case-bootstrap 95% intervals for the oQ4e-minus-DS4 NLL difference were **+0.0120 to +0.0254** on the short set and **+0.00113 to +0.00569** on the full long set (20,000 resamples). The older DGX Spark Q4 baselines (0.290297 short, 0.124611 long) are close to the local Metal controls, so backend variation does not explain the observed differences. This is an end-to-end comparison of the two installed model/runtime pairs: it does not isolate weight quantization from runtime arithmetic and does not measure success on autonomous coding sessions with compactions. The oQ4e file quantizes attention, GDN, hyper-connections and the PLE table as well as experts, so equal quality cannot be inferred from the shared base model name. For a user who does not accept quality degradation, **keep DS4 Q4 as the default**; the measured oQ4e pair does not clear a quality-neutral switch gate.

## Agentic coding latency: oMLX bulk prefill versus DS4 turns

Two Pi sessions on 2026-09-30 implemented the same blood-trail permanence task, one with oMLX oQ4e and one with DS4 Q4, both at medium thinking. They are useful *as-used setup* observations, not a controlled quantization A/B: their plans and tool histories diverged, both used different server/cache implementations, and the DS4 server had `--mtp` enabled. The earlier same-text prefill campaign remains the stronger bulk-prefill evidence: oMLX **2,691 tok/s and 6.16 s TTFT** on fresh 16K versus DS4 **1,479 tok/s and 11.08 s pure prefill** before PLE overlap; at 8K appended to 237K, oMLX's corrected cache measured **1,615 tok/s / 5.20 s TTFT** versus DS4 **1,279 tok/s / 6.41 s prefill**. The 2,691 rate corrects the raw TTFT for tokenization and one generated token; the opening table's ~2,592 is the uncorrected raw-TTFT equivalent. At 1K appended to 245K, DS4 won (**1,043 tok/s / 0.98 s prefill** versus oMLX **547 tok/s / 1.98 s TTFT**). The clocks differ slightly, but the large-versus-small append crossover is clear.

For Pi requests producing 100–500 tokens, `firstDeltaMs` measures time to the first text, thinking, or tool-call delta; the post-first rate divides remaining output tokens by the remaining request time. The most closely matched long-context bucket was **160–192K prompt tokens**, with median prompt sizes 171.6K oMLX and 173.4K DS4 and median output sizes 214 and 208. Descriptive medians:

| 160–192K coding-agent requests | oMLX oQ4e, 42 requests | DS4 Q4, 24 requests |
| --- | ---: | ---: |
| First streamed delta | 2.15 s | 0.51 s |
| Post-first output rate | 41.9 tok/s | 62.2 tok/s |
| Whole request | 7.38 s | 4.05 s |

Server traces corroborate the long-context decode rates: about **42.2 tok/s** for oMLX and **61.4 tok/s** for DS4 at 160–192K. At 64–96K, oMLX's post-first rate was **66.8** versus DS4 **64.0 tok/s**, so the DS4 decode advantage is specific to the longer observed contexts. Provider-reported new tokens outside cache reached 4K in only **12/303 oMLX requests (4.0%)** and **5/224 DS4 requests (2.2%)**. Those uncommon large-prefill requests consumed 4.58 and 4.55 minutes of first-delta time respectively; the remaining small-turn first-delta totals were 8.08 and 2.39 minutes. Cache accounting differs by runtime, so these counts describe each run rather than a matched cache-efficiency benchmark.

oMLX's raw task wall was 148.2 minutes versus DS4's 78.3, but its run included about 61.5 minutes of explicit user waits and ~13 minutes of initial connection/memory-ceiling failures; after excluding these, elapsed task work is roughly similar. The DS4 run produced **93,134** output tokens across **226** model requests versus oMLX's **139,484** across **312**, consistent with its shorter observed trajectory; this one pair cannot establish an intrinsic decisiveness advantage, and oMLX's initial plan covered one important edge case sooner. The defensible operational statement is: **for these long-context Pi runs, DS4 was faster on the frequent short turns and produced fewer turns and tokens, while oMLX was faster on infrequent bulk prefills.** That supports choosing DS4 for this workflow, but does not prove a net task-time advantage across tasks or repeated compactions (only oMLX's run compacted). Neither effect isolates quantization from runtime and cache behavior.

### Same-model DS4 Pi repeat, 2026-09-30

A second DS4/medium Pi run on the same blood-trail task reached its first edit in **8m59s** versus **10m26s** and its last edit in **36m23s** versus **46m25s**. It used **145 versus 226** model requests, **77,891 versus 93,134** output tokens, and **23.0 versus 31.7 minutes** of model request time. Matched 96–128K prompt requests had similar post-first rates (**62.3 versus 63.8 tok/s**) and whole-request medians (**3.506 versus 3.533 s**), so this is a shorter trajectory and changed Pi setup, not a measured DS4 decode speedup. Both code patches achieved in-race permanence. The repeat plan specified Pixi `clear: false` up front and its patch clears blood on an in-place race restart; the earlier patch retained the better 8 Hz blood batch cadence and pool-count instrumentation. The repeat's **976 unit tests and blood browser gates passed**, but two unrelated night browser gates kept the aggregate check red, as in the earlier run. Its Plan completion was rejected twice by Pi's exact check-ID mismatch. A separate DS4/Pi replay incompatibility then stalled the run: DS4 marked an unclosed reasoning item `incomplete` inside a response Pi treated as a successful stop; Pi replayed that item, DS4 rejected it with HTTP 400, and the process made no logged progress until the user's two-hour cutoff. Neither DS4 run compacted. Full comparison: `/Users/matthijs/Documents/Codex/2026-09-29/re/outputs/PI_DS4_REPEAT_COMPARISON.md`; root cause: `PI_STALL_ROOT_CAUSE.md` beside it.

### Third DS4 Pi run, 2026-10-01

The third same-task DS4/medium run completed its Plan and final summary. Raw elapsed was 103.1 minutes, including 53.2 minutes of reported human waits; approximately 49.9 minutes remained. It used 142 model requests, 94,619 output tokens and 27.8 minutes of model time: fewer turns than the first run, but output volume similar to the first and 21% above the second. Its adjusted time to first edit was 12m31s, slower than the earlier runs. The patch retained 8 Hz batching and pool-count instrumentation and strengthened the browser proof to require retention of original pixel addresses, plus one stamped pool per death. Final typecheck and 979 unit tests passed; blood gates 105–107 passed with 100% of original lit addresses held after 8 seconds. Aggregate browsercheck remained red only on two known night gates. The fallback no-onDone replay path still lacks blood clearing; both current application call sites supply onDone and allocate a new Scene per race. Two incomplete-reasoning errors occurred but the run recovered automatically and closed the Plan. The old bare-ID completion bug did not recur. At 160–192K, 11 requests had median first delta 0.378s and post-first generation 64.1 tok/s, consistent with earlier DS4 speed. Maximum prompt was 197,193 tokens; no compaction occurred. Comparison: `/Users/matthijs/Documents/Codex/2026-09-29/re/outputs/PI_DS4_THIRD_COMPARISON.md`.

## Next work: only proven or specified prefill changes

1. **PLE overlap is the proven local gain.** It is committed on `my-changes` (`e38c9bd` plus test `27d301b`) and proposed upstream in [PR #1154](https://github.com/antirez/ds4/pull/1154); bounded post-transplant exact-logit, append, cancellation, read-failure, thread-failure, and decode-throughput checks passed. The source review found that the PLE buffer is copied synchronously before the worker reuses it, the worker's model reads are offset-based, and all worker exits join before session progress is exposed. Retain `DS4_QWEN4_NO_PLE_PREFETCH=1` rollback.
2. **Keep PR #1149 NAX isolated for now.** Its +5.8% prefill A/B had max-absolute logit drift 0.482. The six-case long-code continuation score found no aggregate NLL loss, but one-run-per-arm greedy continuations diverged and repeated-compaction agent outcomes remain unmeasured. For the stated no-quality-degradation requirement, the evidence does not yet clear default enablement.
3. **For GPU parity, treat larger work as a project, not a single-kernel fix.** The matched-shape expert comparison still confounds Q4_K/MXFP4 with affine4, and its tested BM128/K-pair changes lost. GDN fusion, attention NAX, HC fusion, Q8 unpack+F16, and small tile/grid changes are also bounded, drift-prone, or measured losing. No evidenced single safe change in the remaining GDN, attention, or HC buckets clears 10% of full prefill. Any format change needs an explicit quality decision; otherwise, look for a multi-component same-format design and require exact logits plus decode regression checks where shared code changes. Do not project parity from any one measured result.

The observed fresh-16K DS4–oMLX wall gap is about 5.1 s; PLE overlap saved 0.452 s/request in its isolated A/B. Further progress likely requires multiple material gains across GPU execution and formats; none of the tested single-kernel variants justifies a parity projection.

## Evidence and update rules

Local project reports available at the time of this update:

- `speed-bench/results/2026-09-29-qwen38-fresh16k-profile/REPORT.md` — DS4 operation and host-staging breakdown.
- `speed-bench/results/2026-09-29-omlx-fresh16k-gpu-profile/REPORT.md` — oMLX GPU interval total and format inventory; shader categories unavailable.
- `speed-bench/results/2026-09-29-omlx-vs-ds4-pp/REPORT.md` — cross-engine prefill and cached-append comparison.
- [PR #1149 fresh-16K A/B](archive/PR1149-fresh16k-results.md) and [PLE prefetch A/B](archive/PLE-prefetch-results.md) — isolated experiment reports copied into this repository.

The `speed-bench/results/` artifacts are currently untracked in this checkout; preserve them when cleaning the working tree. For each subsequent change to this page, record the checkout commit, quantization, workload shape, metric definition, repetitions, correctness result, and whether the code is merged. Keep measured results separate from estimates. The original source document is an archive, not a current performance target.

### oMLX #4029 row-map optimization does not transfer directly

DS4 already performs routed-row mapping in the expert kernels: `metal/qwen4.metal` maps each `(token, slot)` pair from `lists` to the source activation inside the K32 loop (`kernel_qwen4_moe_mm_mid_nax_t`, lines 3930–4030; down path lines 4111–4165). oMLX [#4029](https://github.com/jundot/omlx/pull/4029) removed a separate `[T×topK,K]` activation Gather that its path materialized; that copy is not present in DS4. Replacing DS4's threadgroup staging with a pre-gathered direct-RHS path would require about **400 MiB** of compact half scratch at 8K/top-10/K2560, GPU packing/offset work, and a new expert kernel. A naive per-expert slab at DS4's 8K list capacity would be about **20 GiB**. Existing output tiles would still reread the routed rows. Any payoff is unmeasured; the PR's reported gather-copy saving was 0.65 ms/layer on M5 Ultra, not evidence for a large DS4 gain. A full one-hour prototype is not justified by current data.
