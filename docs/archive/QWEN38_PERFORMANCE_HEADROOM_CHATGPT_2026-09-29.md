# Qwen 3.8 Flash-Next: DS4 performance headroom and porting priorities

## TL;DR

Current observed DS4 performance on the M5 Max:

> **PP:** ~1400 → ~900 tok/s  
> **TG:** ~85 → ~55 tok/s  
> from short context to ~256K.

If the **highest-value candidates in this document** were implemented successfully, without changing the current quality-biased DS4 quant, my estimate is:

| Metric | Current DS4 | Plausible optimized DS4 | Gain |
|---|---:|---:|---:|
| Early PP | ~1400 | **1600–1750** | **+15–25%** |
| ~256K PP | ~900 | **1050–1150** | **+17–28%** |
| Early TG, novel generation | ~85 | **93–100** | **+9–18%** |
| ~256K TG, novel generation | ~55 | **62–68** | **+13–24%** |
| Effective TG over autonomous coding session | baseline | **~20–35% higher overall** | workload dependent |
| Edit / file-rewrite turns | baseline | **~40–80% higher effective TG possible** | highly workload dependent |

The **~20–35% session-level TG estimate** is higher than the raw-model TG increase because prompt/context-copy speculation can commit large spans of existing code per target-model forward. It is particularly relevant to OpenCode-style workloads containing file edits, function rewrites, configuration changes and re-emission of existing source.

The top candidates, roughly in order of expected value, are:

1. **Long-context QSA selected-row gather/attention optimization**  
   Main target for reducing the current 85 → 55 TG decay.

2. **M5-specific wide/fused prefill path**  
   Main target for moving ~1400 → 900 PP toward roughly **1600–1750 → 1050–1150 PP**.

3. **MTP verify-window specialization + capture/commit**  
   Reduce the cost of every speculative round and eliminate any rejection repair/re-forward.

4. **Prompt/context-copy speculative drafting**  
   Probably the largest *agent-workload-specific* opportunity. mlx-serve measured **+17% across mixed agent tasks** and ~1.3–1.5× on copy/edit workloads.

5. **24–48-token adaptive/fuzzy copy speculation**  
   Builds on #4 for file rewrites and small edits to existing code.

6. **PLE hot-row caching / asynchronous lookahead**, if profiling confirms SSD/page-cache stalls.

7. **Metal command-buffer / scheduling cleanup at 128–256K**, if profiling exposes GPU bubbles.

The percentages are **not additive**. Several techniques accelerate overlapping portions of the same forward pass. The combined figures above are therefore the estimate to use rather than summing individual PR benchmark percentages.

A reasonable end-state target for the current DS4 quant is approximately:

> **PP:** **~1700 early / ~1100 at 256K**  
> **Raw TG:** **~95 early / ~65 at 256K**  
> **Effective coding-agent TG:** roughly **20–35% above today's DS4 over a full session**, with considerably larger gains during edit/re-emission phases.

---

This analysis considers two layers of additional performance work for **DS4 running Qwen 3.8 Flash-Next on an M5 Max**:

1. techniques already demonstrated in current **oMLX `main`** that DS4 does not appear to fully exploit;
2. additional ideas from **mlx-serve, MTPLX, and Splash** that can stack on top.

The target workload is a long-running autonomous coding agent reaching up to approximately 256K context.

Current observed DS4 performance is approximately:

- **PP:** 1400 → 900 tok/s from short to ~256K context;
- **TG:** 85 → 55 tok/s over the same range.

The DS4 quant is also relatively quality-biased compared with Jundot oQ4e, so preserving the existing quant while improving the runtime is preferable to simply switching to a faster/lighter quant.

# Phase 1: port the remaining oMLX-main improvements to DS4

These are ordered by expected impact for long-context autonomous coding rather than by implementation difficulty.

## 1. Long-context QSA gather and attention path

**Highest-priority raw TG optimization.**

This is the clearest gap between current DS4 and the long-context work demonstrated in oMLX.

The key idea is that once QSA has identified the relevant sparse blocks, the runtime should avoid any operation whose cost still scales with the complete 100K–256K cache.

The target pipeline should effectively be:

```text
QSA index
    -> selected block IDs
    -> gather only selected K/V rows
    -> attention directly over gathered rows
```

There should be no:

- full-cache transpose;
- full-cache copy;
- materialization proportional to total context;
- intermediate dense representation of the sparse selection.

oMLX's analogous optimization produced increasingly large benefits as context grew because an old context-proportional operation was replaced by selected-row gathering.

DS4 already has real block-sparse QSA, so the full oMLX gain does not transfer. However, DS4's observed **85 → 55 TG** decline strongly suggests that context-dependent cost still matters.

### Expected DS4 impact

Approximate incremental gain:

- short context: **0–3% TG**
- ~128K: **3–7% TG**
- ~256K: **5–12% TG**

At 256K this could approximately move:

> **55 → 58–62 TG**

without changing model output or quantization.

### What to profile

Per QSA layer at 16K, 128K and 240–256K:

```text
indexer
top-k / block selection
selected-row address generation
K gather
V gather
attention
cache writes
copies / transposes / materialization
GPU synchronization
```

The important question is whether anything other than actual sparse-attention computation still grows materially with total context.

---

## 2. M5-specific prefill path: wider chunks + fused GDN/HC/MoE/QSA

**Largest remaining PP opportunity.**

Current oMLX has moved substantially beyond a generic MLX implementation for M5.

Its recent Flash-Next prefill work combines:

- wider prompt chunks;
- fused GDN prework;
- hyper-connection fusion;
- native top-k MoE reductions;
- more efficient QSA;
- vectorized PLE processing;
- M5 tensor-unit/NAX-specific matrix paths.

On the exact Jundot oQ4e/M5 Max combination, one major oMLX change measured approximately:

- 4K: **1579 → 1952 PP**
- 16K: **1522 → 2007**
- 64K: **1326 → 1716**

or roughly **+24–32%** inside oMLX.

DS4 already does several of these things structurally, so another +30% should not be expected.

The missing work appears to be predominantly:

- tuning specifically for M5 rather than older Apple GPU generations;
- increasing prefill width where 128 GB provides sufficient transient headroom;
- reducing intermediate HC/GDN memory traffic;
- more aggressive row-count-specific kernel selection;
- making QSA prefill follow the best M5 tensor path;
- overlapping host preparation with GPU work more effectively.

### Expected DS4 impact

Combined realistic PP headroom:

> **approximately +12–20%**

Applied to the observed DS4 curve:

| | Current | After this work |
|---|---:|---:|
| Early PP | ~1400 | **1550–1700** |
| 256K PP | ~900 | **1000–1100** |

An aggressive M5-specific implementation might reach approximately:

- ~1750 early;
- ~1150 near 256K.

That should be considered an optimistic ceiling rather than the planning target.

---

## 3. MTP verify-window fusion and row-exact multi-token kernels

**Next-largest TG opportunity after QSA.**

Current oMLX increasingly optimizes the **speculative verify window as a first-class execution shape** instead of treating it as several ordinary decode rows.

Relevant work includes:

- multi-row GDN recurrence/prework kernels;
- verify-width MoE paths;
- row-exact sparse attention;
- fewer launches between verify operations;
- avoiding repeated intermediate materialization;
- specialized handling for the common 2–8-row MTP shapes.

The important principle is:

> optimize the complete speculative target verification cycle, not individual S=1 autoregressive operations.

DS4 already implements multi-row verification, adaptive MTP and chained drafting, so this is an incremental improvement rather than an architectural rewrite.

### Expected DS4 impact

Approximately:

> **+3–8% TG**

with the result depending strongly on:

- MTP acceptance;
- selected draft depth;
- how much of DS4's current verify path already uses specialized kernels;
- context length.

This work is particularly valuable when combined with later context-copy speculation because long copied candidate blocks make efficient target verification even more important.

---

## 4. Rejection handling / recurrent-state capture-commit

For a hybrid GDN architecture, speculative rejection is more complicated than truncating a conventional KV cache.

The runtime should avoid re-running expensive target-model work simply to reconstruct the accepted recurrent state after a partial speculative rejection.

The ideal architecture is:

```text
verify speculative rows
    -> capture state required at every candidate boundary
    -> determine accepted length
    -> commit captured state at accepted boundary
```

rather than:

```text
verify speculative rows
    -> reject
    -> restore old state
    -> rerun accepted prefix
```

Recent oMLX work increasingly folds speculative state handling into its verify kernels.

MTPLX independently demonstrated how significant this can be: its Flash-Next capture-commit implementation reduced one measured verify-round path from approximately **51.7 ms to 38.8 ms** by eliminating rejection re-forwards.

DS4 already has sophisticated MTP state handling, so this needs profiling before assuming it is missing.

### Priority

Inspect DS4's partial-accept path and answer:

- Is any backbone work replayed?
- Is GDN recurrence recomputed after rejection?
- Are accepted intermediate states already retained?
- How much of a typical speculative cycle is rollback/repair?

If repair/re-forward consumes measurable time, this can overlap with the **+3–8% verify-path** opportunity above.

Do not add the percentages independently.

---

## 5. M5 tensor-unit/NAX specialization where it genuinely wins

Current oMLX contains explicit M5-only code paths rather than treating M5 as simply a faster version of M1–M4.

Relevant areas include:

- QSA;
- hyper-connections;
- selected matrix multiplications;
- gathered quantized matrix operations;
- prefill-specific GEMM shapes.

This should be evaluated operation by operation. Tensor/NAX paths are not automatically faster for small decode matrices.

That distinction is important: several projects found tensor-unit paths highly effective for wide prefill but neutral or worse for some S=1 decode shapes.

### Expected DS4 impact

If separated from the larger prefill work above:

> **approximately +2–5% PP**

Potential TG benefit is likely small unless a specific long-context QSA operation maps unusually well to the hardware.

This gain substantially overlaps item 2 and should **not** be added on top of its +12–20%.

---

## 6. Partial-tail prefix caching for agent turns

This does not increase benchmark PP or TG but can materially reduce **tool-result → first-next-token latency**.

Traditional block-oriented prefix caching often restores only complete cache blocks. If the agent conversation ends partway through a block, the runtime may re-prefill that tail on every turn.

oMLX added partial-tail reuse.

One measured M5 Max conversation changed approximately:

- cached: **8192 → 10,160 tokens**
- TTFT: **1.57 → 0.36 s**

for the same ~10K conversation.

The absolute multiplier will not transfer to DS4 because DS4 already has good live-session cache reuse.

Nevertheless this matters disproportionately for autonomous coding:

```text
model
-> tool
-> tool output
-> model
-> tool
-> tool output
-> model
```

There may be hundreds of these boundaries in a long session.

### DS4 requirement

A live agent session should ideally reprocess only genuinely new tokens after a tool return.

Measure separately:

- cached prefix tokens;
- unavoidable appended tokens;
- unnecessarily reprocessed tail;
- time from HTTP request arrival to first generated token.

This is a **wall-time optimization**, not PP/TG headroom.

---

## 7. SSD-backed PLE prefetch/vectorization

oMLX has also improved its SSD-backed PLE path with:

- asynchronous prefetch;
- vectorized accesses;
- separation of warm and genuinely cold pages.

Controlled cold-page tests showed large improvements inside oMLX, but the benefit depends heavily on OS cache state.

DS4's situation is different because its quality-biased quant preserves a very large **BF16 PLE**, making storage/cache behavior potentially more important.

For normal warm operation this is probably a small raw-engine optimization:

> **roughly 0–3% TG/PP unless profiling shows real PLE stalls.**

This becomes more interesting later in combination with the dedicated PLE hot-row caching discussed below.

---

# Expected result after Phase 1

Starting from:

> **1400 → 900 PP**  
> **85 → 55 TG**

a realistic target after importing the useful current-oMLX ideas is approximately:

| | Current DS4 | Phase-1 target |
|---|---:|---:|
| Early PP | ~1400 | **1550–1700** |
| 256K PP | ~900 | **1000–1100** |
| Early TG | ~85 | **90–95** |
| 256K TG | ~55 | **59–63** |

Approximate overall raw headroom:

> **PP: +12–20%**  
> **TG: +6–12% session-wide**  
> **TG at 200–256K: potentially +10–15%**

These are combined estimates. The individual optimization percentages above overlap and must not be summed mechanically.

The most useful implementation order is therefore:

```text
1. Long-context QSA selected-row path
2. M5-specific prefill stack
3. Verify-window specialization
4. Inspect/optimize capture-commit rollback
5. Additional M5 tensor-unit specialization
6. Partial-tail agent prefix caching
7. PLE cold-path/prefetch tuning
```

# Phase 2: additional ideas beyond current oMLX

Once DS4 has broadly reached the current oMLX-main execution level, several further ideas from mlx-serve, MTPLX and Splash remain additive.

The main conclusion is that the low-level kernel space has already converged significantly. There is unlikely to be another generic 20–30% uplift simply by porting another project's existing Metal kernels.

The largest remaining opportunity is instead **agent-aware speculative decoding**, particularly prompt/context-copy speculation.

## Candidate improvements

| Technique | Source | Already in oMLX? | DS4 applicability | Expected additional effect |
|---|---|---|---|---|
| Prompt/context-copy speculative drafting | mlx-serve / MTPLX | No equivalent found | Excellent | TG +10–20% session average; +30–50% on edit/rewrite turns |
| Long-block + fuzzy copy drafting (RAMP) | MTPLX | No | Excellent, optional | Potentially considerably higher on repetitive edits |
| Copy-lane cost/acceptance gating | mlx-serve / MTPLX | No | Excellent | Makes copy speculation safe on novel output |
| PLE/ngram hot-row cache | MTPLX | Not equivalent | Potentially useful | ~0–10% TG depending on storage behavior |
| Long-generation MTP scheduling improvements | MTPLX | Partial | Worth auditing | Avoids unnecessary GPU/host gaps |
| Command-buffer consolidation | MTPLX | MLX-specific implementation | Concept transfers | Possible long-context TG headroom |
| External DFlash2 drafter | Splash | Framework exists, no Flash-Next drafter | Research project | Perhaps +5–15% TG |
| Low-bit QSA KV | Splash / oMLX experimental pieces | Partial | Difficult | Likely single-digit TG gain |
| More GDN/MoE/QSA microkernels | All three | Mostly absorbed | Limited | Probably ~0–3% additional |

# 8. Prompt/context-copy speculation

This is the most compelling additional optimization after the current-oMLX work.

Instead of always asking the native MTP head to predict the next few tokens, the runtime detects whether the output currently being generated matches material already present in the prompt or previous generated context.

If so, it proposes a longer continuation copied from that earlier text and verifies the complete candidate using the normal target-model speculative verification path.

This is especially applicable to coding agents because they frequently:

- edit existing files;
- reproduce mostly unchanged functions;
- rewrite configuration files;
- return modified JSON or structured tool payloads;
- emit patches or complete files containing substantial unchanged text.

### mlx-serve results

mlx-serve reports approximately:

- 11 agent-style tasks: **185.6 → 216.5 tok/s**, about **+17%**;
- file copy/edit workloads: roughly **1.31–1.48×**;
- new code, prose, JSON and other novel output: approximately neutral.

The lookup is cost-gated so ordinary MTP remains the fallback.

The architectural point is that this **stacks with all target-verifier optimizations from Phase 1**:

```text
if strong prompt/history continuation exists:
    speculative source = context copy
else:
    speculative source = native MTP
```

The expensive target-model verify pass remains the same optimized DS4 implementation.

### MTPLX implementation

MTPLX develops the idea further under **context-copy**.

For Flash-Next, it can propose blocks of roughly 24 prompt tokens through the normal verifier.

It also introduces a probation mechanism:

- start with small candidate blocks;
- monitor acceptance and verify cost;
- expand only when profitable;
- suspend quickly on novel output.

This is preferable to blindly attempting long prompt copies.

# 9. RAMP: larger and fuzzy copy speculation

MTPLX's experimental RAMP extension adds:

- candidate windows up to roughly 48 tokens;
- shorter fuzzy n-gram re-anchoring when exact matching fails;
- support for edits where identifiers or small fragments change but most surrounding text remains unchanged.

Reported gains on 27B edit-oriented coding workloads are approximately **+45.9% to +71.4%**, but these numbers should not be assumed to transfer directly to Flash-Next.

A sensible DS4 implementation sequence is:

1. exact context-copy;
2. measured profitability/probation gate;
3. 24-token candidates;
4. larger candidate experiments;
5. fuzzy re-anchoring.

# 10. Command-buffer and GPU scheduling behavior

MTPLX exposed an interesting long-context effect from MLX's command-buffer memory limit.

At approximately 128K context, one experiment changed:

> **~51–54 TG → ~65.9 TG**

when the usual command-buffer touched-memory limit was removed.

However, prefill peak memory increased from roughly:

> **92 → 104 GB**

and under tighter memory pressure the change became detrimental.

The exact setting does not transfer to DS4, which owns its Metal execution, but the experiment demonstrates that long-context inference can still contain substantial **submission-boundary and GPU-idle overhead**.

DS4 should profile:

```text
per speculative cycle:
    command-buffer count
    encoder count
    CPU submission time
    forced synchronization
    inter-buffer GPU idle gaps
```

before assuming all remaining late-context loss comes from arithmetic or bandwidth.

# 11. Dedicated PLE/ngram hot-row caching

MTPLX streams its n-gram table and maintains a bounded hot-row cache.

Reported benefits were approximately:

- **+5–10% plain decode**
- **+7.5–16% MTP decode**

but this is highly dependent on storage and filesystem cache behavior.

DS4 is particularly interesting because its BF16 PLE is much larger than the heavily quantized PLE representations used by some other runtimes.

Measure at 16K, 128K and 240K:

```text
PLE lookup:
    index calculation
    page fault / storage wait
    staging/copy
    GPU idle waiting for row
```

If PLE handling consumes more than roughly 3–5% of the speculative cycle, a dedicated hot-row cache plus asynchronous lookahead becomes worthwhile.

Do not assume MTPLX's full reported improvement transfers.

# 12. Splash and DFlash2

Splash currently focuses on models such as Qwen3.8-27B rather than Flash-Next.

Its low-level kernel designs are less interesting as another source because oMLX has already adopted related ideas.

The genuinely interesting component is **DFlash2 speculative drafting**.

On Qwen3.8-27B, reported mean accepted speculative length is approximately:

- native MTP: **4.28**
- DFlash2: **4.80**

across several workloads.

For Flash-Next, the missing component is primarily a trained compatible DFlash2 drafter.

A future architecture could therefore be:

```text
strong prompt match
    -> 24–48 token context-copy proposal

otherwise
    -> DFlash2 block proposal

fallback
    -> native MTP

all proposals
    -> same optimized target verifier
```

A rough expectation for a successful Flash-Next DFlash2 drafter might be another **+5–15% TG**, but that remains speculative until such a drafter exists.

# 13. Low-bit QSA KV

Splash aggressively uses low-bit target KV.

For Flash-Next the expected benefit is more limited because:

- only part of the network uses full attention;
- QSA already reads a sparse block subset;
- KV bandwidth is therefore less dominant than in a conventional dense transformer.

Potential upside is probably **single-digit TG percentage** unless memory pressure is causing secondary scheduling or paging effects.

Unlike context-copy speculation, this also changes numerical inference behavior.

It is a lower-priority direction.

# Combined DS4 ceiling

Combining the realistic Phase-1 raw-engine work with credible later improvements:

| Metric | Current DS4 | After oMLX-class work | Plus additional techniques |
|---|---:|---:|---:|
| Early PP | ~1400 | 1550–1700 | **1600–1750** |
| 256K PP | ~900 | 1000–1100 | **1050–1150** |
| Early TG, novel generation | ~85 | 90–95 | **93–100** |
| 256K TG, novel generation | ~55 | 59–63 | **62–68** |
| Early TG, edit/re-emission | ~85 | 90–95 | **~120–145 effective** |
| 256K TG, edit/re-emission | ~55 | 59–63 | **~80–100 effective** |

The edit/re-emission figures are **effective output throughput**, not raw one-token model throughput. They result from committing many output tokens with each target verification call.

For an entire autonomous coding session, context-copy speculation plausibly provides another **~8–18% effective generation throughput** beyond the low-level runtime improvements, depending on how much output consists of edits and re-emission.

# Overall implementation order

For DS4 on an M5 Max and this specific autonomous coding workload:

```text
1. Long-context QSA gather/index/attention profiling and optimization
2. M5-specific wide/fused prefill path
3. MTP verify-window specialization
4. Eliminate any rejection repair/re-forward work
5. Prompt/context-copy speculative drafting + profitability gate
6. Extend copy speculation toward 24-token blocks
7. Partial-tail prefix reuse for tool-loop TTFT
8. Profile PLE stalls and add hot-row caching if justified
9. Profile Metal command-buffer / GPU scheduling gaps
10. Experiment with fuzzy 48-token RAMP-style copy drafting
11. Additional M5 tensor-unit specialization where measured
12. Research a Flash-Next-specific DFlash2 drafter
13. Consider low-bit QSA KV only after the exact-output opportunities are exhausted
```

## Bottom line

There are two distinct layers of headroom.

First, DS4 appears capable of gaining approximately:

> **+12–20% PP and +6–12% raw TG**

by catching up with the most relevant current-oMLX execution work, especially long-context QSA, M5-specific prefill and verify-window specialization.

Adding the strongest workload-specific techniques, especially prompt/context-copy speculation, moves the practical target closer to:

> **+15–25% PP**  
> **+10–25% raw TG depending on context**  
> **+20–35% effective TG over a representative autonomous coding session**

with considerably larger gains during turns dominated by editing or re-emitting existing source.