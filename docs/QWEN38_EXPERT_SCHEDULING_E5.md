# E5: expert scheduling and scratch audit

Executed 9 October 2026 on an Apple M5 Max with 128 GiB unified memory.

**Decision: reject this stable count-order scheduling variant.** Actual expert
skew justified testing it, and every numerical check passed. Both ascending and
descending orders nevertheless lost on the two medium-append cases and the
high-skew full prose case in both run orders. No E5 inference patch, commit or
PR was made. The production server is restored and healthy.

Scratch reuse remains an unimplemented memory opportunity. Four plausible
separate-phase aliases would save 784 MiB of allocation capacity at chunk 8192;
this is a source-level bound, not a measured memory saving or speedup.

## Baseline and scope

- Actual branch `local-changes`, commit `257e18c80624abdf2d672ffec881f558dd35f509`.
  No branch switch, upstream sync or rebase.
- User-authored [DS4 #1154](https://github.com/antirez/ds4/pull/1154) PLE prefetch
  and [#1198](https://github.com/antirez/ds4/pull/1198) Q4 register reuse are
  already baseline. The rejected E4 row cache was absent.
- Resident `gguf/Qwen3.8-Flash-Next-Q4.gguf`: Q4_K gate/up, MXFP4 down,
  512 experts, top 10, embedding 2560, expert width 640. File size 177280286720;
  inode 33203599 and mtime identity match earlier experiments. The large model
  was not rehashed; no fresh model-content hash is claimed.
- Original disk-backed BF16 PLE; native context 262144 and chunk 8192. The
  existing tensor/NAX level 2 path and remainder kernels were preserved.
- Code fixture is frozen public DS4 C source; prose is `promessi_sposi.txt`;
  agent fixture is a synthetic public-code tool history, not a captured private
  coding conversation.
- Root owned every model/GPU run. High-effort subagents prepared and audited
  Metal/ownership code; a Medium-effort subagent analyzed statistics. Their
  work was CPU/source only. Managed production was stopped throughout model
  and GPU experiments; no concurrent huge process was launched.

Frozen source SHA256:

```text
ds4.c          373b795376b1a9cdc636bf5497fb036907235fd4df8a46b2d6199829e718d753
ds4_metal.m    8fe598fa01d82abe9a191964434bae27af6d77d9ab7e3cda57fe05622c2721ff
qwen4.metal    dff0b9e48e5d55b68a818d4ccc28ea3468ecd464b8eff83cf426dcb9a102b4cf
```

## Actual route attribution

An opt-in probe in copied C/Metal hosts read the 512 expert counts after list
construction and recorded actual dispatched kernels, grids, widths, stripe
caps, tails and seven synchronized MoE timing buckets. It excluded disposable
warmup records. Reversing the inserted hooks gives byte-identical original
hosts; production sources and shaders were not edited.

Code, prose and synthetic-agent cases each used fresh 16384 followed by
512/2048/8192-token appends, ending at 16896/18944/27136. A separate code case
used fresh 131072 followed by the same appends, ending at 131584/133632/141824.
Each process warmed exercised pipelines in a disposable session, then used a
fresh measured session with a live prefix across appends.

All **1,632 measured layer/chunk records** are valid: every count is bounded,
all counts sum to T× 10, and dispatch metadata matches the actual NAX64 main
and NAX32 tail launches. The long case's sixteen prefix chunks are not treated
as independent repetitions. All **16 complete vocabulary frontiers** are finite
and byte-exact against original controls: 248,320 floats per frontier,
15,892,480 compared float32 bytes, with identical frontier metadata.

For full 8192 chunks on M5, gate/up uses 32 stripes and down uses 8, with64-token
tiles. Thus a down stripe can execute multiple tiles for experts above 512
routes. In the short code profiles, roughly42–46% of full-chunk routes belong
to such experts. The short-prefix code maximum was 5623 routes; prose reached 8176/8192.
At 128K, the final 8192 append had an expert with 6930 routes and up to 14 down
iterations per stripe. Existing tails already handle small remainders.

| Diagnostic append | Code at16K mid / down ms | Prose at16K mid+down ms | Synthetic agent at16K mid+down ms | Code at128K mid / down ms |
| --- | ---: | ---: | ---: | ---: |
| 512 | 115.843 / 72.379 | 190.738 | 227.809 | 142.506 / 90.196 |
| 2048 | 262.987 / 160.411 | 468.790 | 465.951 | 286.440 / 179.007 |
| 8192 | 860.585 / 550.572 | 1544.364 | 1456.566 | 896.382 / 575.027 |

These are synchronized sums over 48 layers, excluding attention, GDN and other
prefill work. The mid bucket includes float-to-half conversion/setup; dispatch
metadata records MoE tiles only. Count readback resets the next bucket's timer but still changes
wall time and overlap. **They are attribution, not acceptance throughput or
whole-prefill speed forecasts.** Frontier positions and prompt content also
differ; the long/short differences cannot be assigned to context length alone.
Indeed, identical first-two-chunk counts in the short/long code profiles had
different timing totals.

Low active-launch fractions and padded token lanes do not equal wasted time:
empty threadgroups return early. Sorting preserves counts, launched grids,
padding and stripe lengths. It changes task ordering, whose actual GPU issue
order and cache behavior must be measured. FIFO illustrations are not a Metal
scheduler model and supplied no gain estimate.

## Exact scheduling screen and verdict

[Strata's pinned resident-sort implementation](https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/prefill/mmq_resident_sort.hpp)
provided the scheduling hypothesis. Its host/MMQ repacking was not ported:
DS4 constructs per-expert lists with atomic appends. The isolated candidate
kept lists unchanged and mapped dispatch ordinal to original expert ID before
all count/list/weight accesses. Original pair scatter, route weights, K-loop
arithmetic and final top-k reduction order remained unchanged.

Six captured-count cases span 512/2048/8192, concentrated and broader routing,
and all three corpora. Deterministic synthetic routing reproduces each expert's
degree, selects ten distinct experts per token and covers every pair exactly
once. Synthetic valid nonzero Q4_K/MXFP4 weights retain full 512-expert geometry;
original and candidate share identical inputs and frozen lists. This does not
reconstruct original routed inputs, atomic list order or whole-model cache
history, so it is a screening experiment.

The candidate appends a 2 KiB permutation to the count buffer. A separate
512-thread bitonic map/sort dispatch preserves original counts and stable
expert-ID ties. Both NAX main/tail templates use the same permutation. Arms:
true original source, candidate 0 with no map, identity map, ascending count,
descending count. Candidate0 has layout/branch overhead and is not the baseline.

Two ordered blocks ran original controls before and after every case; candidate
order reversed in the second block. Each timing is one batch average of 20
repetitions after one GPU warm command. Full timing includes sort/map+mid+down.
A separate frozen-map timing tests math after sorting, and isolated map timing
measures its extra dispatch. These separate timings are not additive components.

| Captured-count case | T | Ascending throughput change | Descending throughput change | Verdict |
| --- | ---: | ---: | ---: | --- |
| Code, concentrated short append | 512 | −1.17% | −1.68% | No win; drift affects inclusive timing |
| Synthetic agent, broader short append | 512 | +0.11% | +1.09% | Small positive signal; insufficient |
| Code, concentrated medium append | 2048 | −4.60% | −5.50% | Both orders lose in both blocks |
| Prose, near-full hot experts | 2048 | −6.08% | −7.22% | Both orders lose in both blocks |
| Prose, high-skew full chunk | 8192 | −3.19% | −5.83% | Both orders lose in both blocks |
| Code, broader full chunk | 8192 | −0.01% | +0.25% | Mixed, substantial anchor drift |

Positive means faster. Each block uses the arithmetic mean of its original
pre/post times; the table gives the geometric mean of those two block ratios
within each case. Workload mixtures are not pooled. No confidence interval is
inferred from two blocks, and 20 batched repetitions are not 20 independent trials.
Short batches lasted roughly 0.06–0.5s; GPU clock noise remains. Original frozen
timing drift reached 5.48% on the broader full-code case, so its small result is
not a gain claim. Medium/prose controls were substantially steadier.

Sorting alone cost **13.75–17.55 microseconds** in separate measurements. The
medium and high-skew full-prose losses persisted with maps already frozen:
ascending roughly−3.00% to−5.69%, descending−5.43% to−7.01%. Removing the extra
sort dispatch therefore does not explain those losses. Their precise GPU/cache
cause was not established. A future fused-list sort would be a new experiment;
this result neither qualifies it nor disproves every possible scheduling idea.

**Reject this variant and stop before a full-model acceptance campaign.** Its
small short-agent signal does not overcome reproducible losses in relevant
prefill cases. No production count sort or permanent mode flag was added.

## Tests and limits

- Original-control and capture Metal builds passed without warnings. Mocked
  host checks cover warmup/tiny skips, producer synchronization, timer reset,
  JSON metadata and invalid-count visibility. Four CPU analyzer tests passed.
- All 16 observer/control full logit frontiers matched exactly as described above.
- Replay original/candidate builds and independent source review passed.
  All **72 GPU arms** passed validation: six baseline writers established the
  oracles, and 66 later arms compared complete mid and partial outputs byte-for-byte.
  Finite-bit, written/nonzero payload and 16-value guard checks passed throughout.
  Six original oracles contain 2752512000 payload bytes plus headers/guards;
  the 66 comparisons check about 30.28 GB of payload.
- Candidate map preflight passed 27 vectors per process: NE 1/257/512, empty,
  all-equal and boundary counts 1/31/32/33/63/64/65/T, with padded entries and
  identity/ascending/descending modes. Original counts remain unchanged and
  GPU permutation matches the independent host sort.
- Exactness is same-NAX2 Q4_K/MXFP4 synthetic replay, not a SG/CPU tolerance.
  Production arithmetic was untouched. A full-model scheduling candidate,
  persisted-state/MTP/vision/cancellation soak, and SSD/CUDA/distributed candidate
  qualification were **not run**, because the screen failed before promotion.
  No collateral production source was changed.
- No new decode optimization, checkpoint policy, quantization or sampling change.
  No physical SSD traffic, GPU occupancy or cache-stall claim is made.

## Separate scratch audit

[Strata's pinned prefill source](https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/prefill/prefill.cpp#L1133)
aliases an embedding buffer after its GPU consumer. DS4 already shares an
engine-owned scratch arena between fitting sessions; that is baseline. Its PLE
embedding survives through layer 1, so early `blk` writes cannot safely borrow it.

| Plausible separate-phase pair | Allocation-capacity saving at 8192 | Required proof |
| --- | ---: | --- |
| `blk` / `ple_val` | 80 MiB | PLE value's last GPU read precedes block output |
| `ple_key` / `qkv` | 320 MiB | PLE finishes before GDN projection on every path |
| `ple_gated` / `z` | 192 MiB | Convolution finishes before GDN use |
| `ple_normed` / `lin_o` | 192 MiB | PLE finishes before GDN output use |

These four disjoint pairs total 784 MiB. A more intrusive `score`/`part` reuse
could add 880 MiB at native context, giving 1664 MiB for this set of aliases;
this is not a proven maximal packing. None was implemented or measured. Direct
handle assignment would risk double-free and wrong memory accounting: independent
views need explicit backing ownership and planner correction. Validate ordered
GPU completion, asynchronous prefixes, private-arena fallback, native/ragged
batching, MTP capture/rollback, images, cancellation and teardown. Hold chunk
and memory-planner choices fixed; do not spend a saving on larger arithmetic
and call it kernel speed.

## Restoration and next experiment

Production C/Metal sources, shader and server executable match their frozen
baseline hashes. Managed Qwen server restored with vision, native 262144 context,
max 32768, 256000 MiB KV budget, batching off, opportunistic/non-exact MTP and
requested continued checkpoint interval 10000/effective10240. `/v1/models` returned
HTTP 200, PID 74755. Production checkpoints were not cleared or modified for tests.
Host snapshots recorded no thermal/performance warnings; existing swap usage
remained near 4 GiB. Existing files and the user-owned DOCX were preserved.

**Recommended next: E6 targeted GDN attribution.** Separate scan from dense
projections, convolution and other GDN work before testing shared-head q/k
staging. Establish measured repeated-load cost and an exact nonzero-state
oracle first. Keep High for Metal/numerical/lifetime work, Medium for profiling
and statistics, and root-only exclusive GPU/server control. E6 was not started
in this round. Scratch reuse can be a separate memory experiment if that saving
becomes useful; it currently supplies no prefill-speed evidence.

## Reproduction and evidence

Evidence root: `speed-bench/results/2026-10-09-qwen38-e5/` (ignored research
artifacts; source/docs in the project retain the outcome).

```sh
make -f Makefile -f speed-bench/results/2026-10-09-qwen38-e5/e5.mk e5-control
make -f Makefile -f speed-bench/results/2026-10-09-qwen38-e5/e5.mk -f speed-bench/results/2026-10-09-qwen38-e5/diagnostics/probe.mk e5-capture e5-capture-cpu-test
python3 speed-bench/results/2026-10-09-qwen38-e5/analysis/test_expert_analysis.py
make -f Makefile -f speed-bench/results/2026-10-09-qwen38-e5/scheduling/extras.mk e5-scheduling
```

The root-only runners `run_profile.py` and `run_replay.py` reject existing model
processes and record argv, environment, binary/shader/fixture hashes. New output
names are required to rerun. Only run them while the managed server is free and
stopped; restore it with the managed script afterward. Do not launch an unmanaged
server or delete production KV checkpoints.

- [Baseline identity](../speed-bench/results/2026-10-09-qwen38-e5/baseline.json),
  [build identity](../speed-bench/results/2026-10-09-qwen38-e5/build-identity.json),
  [observer exactness](../speed-bench/results/2026-10-09-qwen38-e5/observer-correctness.json).
- [All count/timing attribution](../speed-bench/results/2026-10-09-qwen38-e5/analysis/all-profile.md),
  [long-context conclusion](../speed-bench/results/2026-10-09-qwen38-e5/analysis/profile-conclusion.md),
  [two-block replay results](../speed-bench/results/2026-10-09-qwen38-e5/analysis/replay-results.md).
- [Source/lifetime audit](../speed-bench/results/2026-10-09-qwen38-e5/scheduling-audit.md),
  [probe reproduction](../speed-bench/results/2026-10-09-qwen38-e5/diagnostics/README.md),
  [held scheduling reproduction](../speed-bench/results/2026-10-09-qwen38-e5/scheduling/README.md),
  [unapplied experimental patch](../speed-bench/results/2026-10-09-qwen38-e5/scheduling/build-v1/candidate.patch).
  That patch is replay-only: it assumes expanded count storage and an explicit
  map dispatch supplied by the harness. It is not a complete production patch.
- [Host end conditions](../speed-bench/results/2026-10-09-qwen38-e5/host-end.json),
  [server restoration](../speed-bench/results/2026-10-09-qwen38-e5/production-restored.json).
