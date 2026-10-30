# Qwen3.8 Flash Next decode: survey, baseline and approved plan

[Back to Qwen3.8 Flash Next](QWEN38_FLASH_NEXT.md)

**Updated:** 30 October 2026 (first survey 25 October)
**Baseline:** `local-changes` at `f28e31e`, Q4 GGUF (`Q4_K` gate/up, `MXFP4`
expert down, Q8_0 dense, F16 hyper-connections, BF16 n-grams on disk)
**Hardware:** Apple M5 Max, 128 GiB
**Status:** all four experiments ran on 30 October; see section 6 for the
recommendation. A1 and A2 are adopted on `local-changes` (fast-forward to
`2ca1b67`) and serve production; B1 is not adopted.

| Experiment | Branch | Output vs control | Plain decode | MTP decode | Verdict |
| --- | --- | --- | ---: | ---: | --- |
| A1 #1238 exact subset | `qwen-decode-a1` | byte-identical | +5.4…+7.4% | +2.0…+4.0% | adopted |
| A2 decode PLE overlap | `qwen-decode-a2` (on A1) | byte-identical | +2.6% over A1 | +2.9% over A1 | adopted |
| B1a exact verify rows | `qwen-decode-b1a` | MTP now equals plain decoding | unchanged | −3.6% greedy, −4.5% sampled | not alone; base for B1b |
| B1 prompt lookup | `qwen-decode-b1`, `-b1v2` | equals plain decoding | — | rewrite +40…+45%, novel code −11…−13% | ungated: no |
| B1b lookup gated to tool calls | `qwen-decode-b1b` | production outside tool calls | — | gate pending ([battery6](../speed-bench/results/2026-10-30-qwen38-decode-b1a/README.md)) | decide after gate |
| C1 Q8_0 HC mixers | `qwen-decode-c1` + retyped GGUF | NLL within noise | +0.3% | −1.0% | drop |

The prefill campaign (E0–E8, [local improvements](QWEN38_LOCAL_IMPROVEMENTS.md))
retained no decode optimization. This page reviews other Apple-silicon runtimes,
ds4 forks and open PRs for decode, records a fresh control, and fixes the order,
quality impact and gates of the four approved experiments. Estimates are labelled
as such; only the baseline table is a local measurement.

## 1. Measured baseline

Full conditions and raw files:
[2026-10-30 decode baseline](../speed-bench/results/2026-10-30-qwen38-decode-baseline/README.md).

| Arm (greedy, 128 tokens) | 2K context | 16K context |
| --- | ---: | ---: |
| Plain, `ds4-bench`, prose | 54.4 tok/s | 53.6 tok/s |
| Plain, session API, code | 46.3 tok/s (single outlier) | 53.7 tok/s |
| MTP, production auto depth, session API, code | 71.2 tok/s, 2.29 tok/cycle | 71.7 tok/s, 2.21 tok/cycle |

A steady plain token costs about 18.4 ms: 0.27 ms host staging (embedding,
16 n-gram row reads, upload), 0.47 ms command encoding, 17.6 ms GPU, 0.04 ms
logit readback. Host-side work is about 4% of the token; the GPU is 96%.

### Bytes read per decoded token

From the GGUF header (`gguf/Qwen3.8-Flash-Next-Q4.gguf`); the n-gram table is
excluded (16 rows per token from disk).

| Tensors | Format | GiB per token |
| --- | --- | ---: |
| Attention, GDN, shared-expert projections and LM head | Q8_0 | ≈3.40 |
| Hyper-connection `hc_{attn,ffn}_{down,up}` (192 tensors) | F16 | ≈1.20 |
| Router `ffn_gate_inp` | F32 | ≈0.24 |
| Routed experts, 10 of 512 × 48 layers | Q4_K / MXFP4 | ≈1.24 |
| **Total** | | **≈6.4 (6.8 GB)** |

6.8 GB in 17.6 ms is about 390 GB/s of effective bandwidth. Kapitsa decodes
the same model from a 4-bit pack reading 4.1 GB per token at 84.9 tok/s, about
350 GB/s. The survey read this as a bytes-per-token gap. C1 later refuted it
for the hyper-connection mixers: halving their 1.2 GiB per token left decode
unchanged, so decode time is not proportional to bytes and the Kapitsa gap is
not explained by weight formats alone. The 49 F32 router tensors were
checked: every value has zero low 16 bits, so a BF16 copy is exact.

An M5 Ultra run of DS4 Q4 (Ivan Fioravanti's fork, below) decodes only
≈73 tok/s despite much more bandwidth; that does not contradict the M5 Max
breakdown, which is GPU-bound and byte-proportional, but it means byte savings
should be forecast below proportional.

## 2. Survey

### Other runtimes (M5 Max 128 GiB, Flash-Next)

From Kapitsa's published harness (`bench/README.md`, 18–22 October; not
re-measured since). Decode is the median of five 512-token answers after a
short prompt; prefill is cold-prompt length divided by time to first token.

| Engine, weights | Plain decode | Speculative decode | Prefill 16K |
| --- | ---: | ---: | ---: |
| Kapitsa, Nace 4-bit pack (6-bit attention/HC, 8-bit router) | 84.9 | 107.6 (MTP) | 868 |
| oMLX, same pack | 59.5 | 106.4 (MTP depth 3) | 1,394 |
| mlx-serve, iQ-MLX 4.7 bpw | — | 107.6 (MTP) | 2,136 |
| llama.cpp, IQ4_NL | 46.4 | 96.1 (MTP) | 913 |
| DS4 Q4 (section 1, different harness) | ≈54 | ≈71.5 (MTP) | ≈1,450 |

Transferable ideas and their disposition:

| Source | Idea | Disposition |
| --- | --- | --- |
| Kapitsa (`nace-ai/kapitsa`) | 4–6-bit dense/HC weights | Byte reduction; quality change → C1 for HC only |
| Kapitsa | Decode gated residual in two split-K GEMVs; n-gram rows gathered in a completion handler | Covered by A1/A2 for DS4's structure |
| Splash (`incoai/splash`) | Loads Flash-Next HC mixers as Q8_0 ("every decode cycle reads all of them") | → C1 |
| Splash | DFlash2 drafter for Flash-Next (`incoai/Qwen3.8-Flash-Next-DFlash2`, 0.6B) | Declined for now, see section 4 |
| mlx-serve (`ddalcu/mlx-serve`) | Prompt-lookup drafts inside MTP rounds (`src/mtp_lookup.zig`), 1.3–1.5× claimed on rewrites | → B0/B1 |
| mlx-serve | Whole-table GPU PLE, mixed 4/8-bit packs | Memory or quality tradeoff; declined |

### ds4 forks and PRs

All 2,273 forks returned by the GitHub API were scanned by branch name; the
Qwen performance branches were fetched and compared with upstream `main`.
Branch heads were unchanged between 25 and 30 October.

| Donor | Relevance |
| --- | --- |
| [#1238](https://github.com/antirez/ds4/pull/1238) / `paradise-runner/ds4 qwen38-decode-pr`, head `69462095` | Bit-exact decode bundle. Third-party Q4 / M5 Max / MTP: 64.8 → 69.4 tok/s (+7.1%), prefill within drift. 11 of 13 commits cherry-pick cleanly onto `f28e31e` and build without warnings; its two PLE commits conflict with #1154. → A1, A2 |
| [#1179](https://github.com/antirez/ds4/pull/1179) / `kernelpool/ds4 qwen-perf`, head `79c914cd` | Exact verify rows, prompt-lookup drafting inside MTP, lookup state replay. → B1 donor |
| `ivanfioravanti/ds4-metal codex/qwen38-m5-ultra-optimization` | 20 experiment families on Q4 under exact-logit gates; decode +2% plain, +0.5% MTP; most tile/kernel variants slower or inconclusive. Evidence against kernel retuning |
| `fairfieldt/ds4 qwen-1…qwen-15` | Mostly CUDA; Metal NVFP4 and Q4_0-down support. No Q4 Metal decode donor |
| [#1286](https://github.com/antirez/ds4/pull/1286), [#1290](https://github.com/antirez/ds4/pull/1290) | Shared Q8_0/F16 weight loads for 2–8 decode rows. V4/V4.1 callers only; Qwen's `qwen4_gemv_rows` already reads Q8_0 once per four rows. Does not reach Qwen |

## 3. Approved experiments

Order: A1, A2, B0, then C1 and B1. Each change is one commit on a branch from
`local-changes`, so it can be measured and dropped alone. Section 5 gives the
run protocol shared by all of them.

### A1 — exact decode commits from #1238

Original commits (head `69462095`):

| Commit | Change | Q4 path |
| --- | --- | --- |
| `b440c3c2` | Unrolled F32 row dot, so the decode GDN alpha/beta loads issue ahead | Yes, `ssm_alpha/beta` are F32 |
| `6b7cb446` | BF16 copy of the BF16-valued F32 router rows for single-token routing | Yes; exact values checked for all 49 tensors |
| `9000fb74`, `0f12ea45` | HC norm prefetches its down projection into the system cache | Yes, F16 HC |
| `6605c3ce` | Attention merge loads split maxima sixteen at a time | Yes |
| `f768d146` | Decode attention: two query heads per simdgroup over six simdgroups (was three over four; 1.6× slower tile on M5) | Yes |
| `b5aedb9b` | HC loads norm squares and inject partials ahead of their in-order sums | Yes |
| `4ed25e4f` | Fold the weighted reduce into the single-token down kernel | Reported inert on Q4; take only if it changes the Q4 dispatch, with the named struct slot from `69462095` |

Excluded: `47c34fb4`, `fd16a72f`, `a3a7e2de` (IQ2_XXS/Q2_K only) and the PLE
commits (A2).

- **Quality impact:** none intended. Every commit claims bit-exact decode
  logits. Acceptance requires byte-identical full-vocabulary rows; any commit
  that changes a byte is dropped, not tuned.
- **Expected gain (estimate):** +4–7% plain and MTP decode. The +7.1% Q4
  report includes the PLE overlap.
- **Cost:** +0.12 GiB resident for the router copy.
- **Gates:** `make`, `make test-qwen4-kernels`, `make test-qwen4-prefill-reuse`;
  plain serial rows at 16K code identical to the baseline (E8 harness with
  `DS4_E8_DUMP_ROWS=1`); MTP token IDs and cycle plan identical to the
  baseline MTP run; fresh-16K prefill frontier logits identical and prefill
  throughput within noise; balanced decode block with a positive interval.
- **Result (30 October,
  [gate evidence](../speed-bench/results/2026-10-30-qwen38-decode-a1/README.md)):**
  the seven commits apply with two declaration-only conflicts (194 lines).
  All 129 full-vocabulary plain decode rows, plain and MTP tokens, MTP cycle
  plans and prefill frontier logits are byte-identical to the control. One
  ABBA block: plain decode +5.7% to +7.3% (53.2 → 56.8 tok/s at 16K), MTP
  +4.0% (73.1 → 76.1 tok/s), prefill unchanged within noise. `4ed25e4f` was
  not taken. The model-backed suite then passed on control and A1 alike
  (`ds4_test` checkpoint/restore/snapshot/rewind/resample, n-gram failure
  recovery, PLE prefetch fallbacks, prefill replay, MTP limits, checkpoint
  replay server test, logit dump; [suite.sh](../speed-bench/results/2026-10-30-qwen38-decode-a1/suite.sh)).
  128K plain/MTP and sampled (T 1.0) plain/MTP tokens are identical to the
  control: plain +5.4% at 128K and +7.4% sampled, MTP +2.0…+2.1%.

### A2 — decode-stage PLE overlap

Hand port of `d2ae13ea` plus the `DS4_QWEN4_NO_PLE_OVERLAP` rollback from
`69462095`: for decode and verify rows, submit layer 0 before the host gathers
the 16 n-gram rows of each token (the PLE block is layer 1). Prefill keeps the
#1154 next-chunk worker unchanged.

- **Quality impact:** none: same rows, same arithmetic, different timing.
- **Expected gain (estimate):** at most ≈1.5% (host staging is 0.27 ms of an
  18.4 ms token); the M5 Ultra study measured +1.2% plain, +0.9% MTP.
- **Risk:** a read failure now surfaces after layer 0 is committed; the
  session must still fail cleanly and recover exactly. MTP snapshots
  (`snap_ple_prev`, `snap2_ple_prev`) must be taken at the same points.
- **Gates:** A1's exactness gates; `tests/test_qwen4_ngram_state MODEL`
  (injected read failures in prefill, decode and MTP, exact recovery);
  `tests/test_qwen4_ple_prefetch`; the MTP and checkpoint suite in
  [QWEN38_FLASH_NEXT.md](QWEN38_FLASH_NEXT.md#validation). Drop it if the
  balanced block shows no measurable gain: the complexity is only worth a
  real saving.
- **Result ([evidence](../speed-bench/results/2026-10-30-qwen38-decode-a2/README.md)):**
  commit `2ca1b67` on A1, 37 lines in `ds4.c`: the host staging splits into
  embedding and n-gram parts; T ≤ 3 forwards commit layer 0, read the rows,
  and flush once more after layer 3. Full-vocabulary rows and tokens are
  byte-identical to A1; all model-backed tests pass, including injected read
  failures. Two ABBA blocks: plain 55.5 → 56.9 tok/s (+2.6%), MTP 73.1 →
  75.2 tok/s (+2.9%), runs barely overlapping. The gain exceeds the 0.27 ms
  of staging, so the extra flush likely helps as well.

### B0 — offline lookup feasibility (no model run)

Replay recorded Pi agent sessions: tokenize each request's prompt and the
model's emitted tokens with the DS4 tokenizer, run mlx-serve's lookup policy
(4-gram index over prompt plus committed output, best of the last 8
occurrences, drafts of 7, or 14 after a 16-token agreement), and count the
emitted tokens a greedy match would have accepted.

- Output: share of output tokens covered, accepted length per lookup round,
  split by turn type (edit/rewrite, tool call, prose, reasoning).
- Go condition for B1 (proposed): copy-run coverage large enough that the
  modelled cycle saving beats the wider verify's measured cost on real turns.
- **Result ([b0_lookup.py](../speed-bench/results/2026-10-30-qwen38-lookup-b0/b0_lookup.py),
  [b1_cost.py](../speed-bench/results/2026-10-30-qwen38-lookup-b0/b1_cost.py)):**
  82 Pi sessions, 11,589 ds4 Qwen turns, 8.39M emitted tokens (Qwen3.8
  tokenizer, SHA-256 `0997f410…`, same as the official fixtures). Measured
  verify cost per forward at 1K context: 1 row 17.9 ms, 2: 22.8, 3: 32.3,
  4: 39.1, 8: 60.1, 9: 52.4, 12: 58.4, 16: 70.2 (above eight rows the grouped
  expert path takes over). Priced against A1 MTP (76.1 tok/s):

  | Segment | Share of output | Lookup-accepted | Always lookup | Oracle gate |
  | --- | ---: | ---: | ---: | ---: |
  | Reasoning | 66.0% | 6.4% | −1.0% | +2.5% |
  | Visible text | 2.7% | 6.7% | −1.8% | +2.4% |
  | Tool-call arguments | 31.3% | 38.6% | +16.3% | +25.7% |
  | All | 100% | 16.5% | +3.8% | +8.8% |

  The gain is in tool-call arguments (edits copying earlier reads); reasoning
  behaves like prose. Draft caps of 3/5/7 price lower than the 7/14 policy.

### B1 — prompt-lookup drafting in the MTP cycle

Port from #1179 (`kernelpool/ds4 qwen-perf`): exact verify rows and their
bit-for-bit test (`bb42a6d9`, `b716e679`), lookup drafting (`7e6ab2fc`) and
lookup-state replay with copy-draft re-anchoring (`a4d48049`).

- **Prerequisite:** the explicit E8 reference decision for the existing
  serial/verifier mismatch
  ([E8](QWEN38_DECODE_MTP_E8.md#original-baseline-greedy-mismatch)); the
  current verify is limited to four rows (`qwen4_verify_logits`).
- **Quality impact:** greedy output identical to plain decoding. For sampled
  requests, lookup drafts use exact point-mass acceptance
  (`speculative_point_accept`: accept with the target probability of the
  draft, otherwise sample the residual). The sampling distribution is then
  unchanged. Accepting lookup drafts only when they equal the argmax, as the
  production MTP policy does, would make sampled replies more greedy and is
  not proposed.
- **Expected gain (estimate):** none on novel text; mlx-serve reports
  1.3–1.5× on file rewrites and edits. B0 sizes it for this workload.
- **Gates:** verify-row exactness test; MTP limit/rewind/checkpoint tests;
  server tool-call and story tests; no regression on novel prose (a measured
  cost model must turn lookup off where it does not pay).
- **Result ([evidence](../speed-bench/results/2026-10-30-qwen38-lookup-b0/README.md)):**
  `bb42a6d9`, `b716e679` and `7e6ab2fc` apply onto A1 with two mechanical
  conflicts (branch `qwen-decode-b1`, 1,098 lines); `a4d48049` depends on
  unported #1179 commits and was not taken. The donor makes every MTP verify
  exact (previously depth 3 only) and, as observed, also routes MTP drafts
  through its lookup block; its lookup at T > 0 under the production
  non-exact policy accepts drafts equal to the argmax, like MTP today.
  All correctness tests pass. `test-qwen4-verify-exact`: 0 cycles with
  differing logits at depths 2 and 3. Against a plain serial decode, greedy
  B1 MTP has 0 differing rows on 16K code and the rewrite, where A1's MTP
  differs on 54/56 rows (max 0.76) and diverges at token 119, as in E8.
  Speed (MTP, tok/s): novel code A1 69.8, B1 lookup off 72.2, B1 62.4;
  rewrite fixture A1 68.1, lookup off 69.2, B1 98.4 (plain decode 52.2).
  A variant keeping the fused MTP cycle when no lookup block is chosen
  (`qwen-decode-b1v2`) still measures −13.1% on code and +40.2% on the
  rewrite, so the loss comes from lookup engaging on novel text.

### C1 — Q8_0 hyper-connection mixers (quality change)

Store the 192 `hc_{attn,ffn}_{down,up}` tensors as Q8_0 instead of F16;
`hc_*_inject` stays F16, which the fused single-token path requires.

- **Quality impact: yes.** The down mixers are folded F32 products stored as
  F16 (`prod_hc_mix_f32` in `gguf-tools/qwen4_pack_to_qwen4exp.py`), not BF16
  originals, so Q8_0 is a genuine rounding change. Splash ships this choice
  and reports gate changes below one BF16 step; that is not evidence for this
  model's NLL. Adoption is your decision against the gates below.
- **Expected gain (estimate):** 0.56 GiB less per token, about +8% plain
  decode if decode stays byte-proportional; less with MTP. Prefill effect
  unknown: `qwen4_graph_hc_mix` currently sends a Q8_0 `up` mixer down the
  per-row gate/mix kernel at prefill sizes, so the GEMM path must be enabled
  for Q8_0 first or prefill regresses.
- **Step 1, speed probe:** a diagnostic switch that builds a reference-rounded
  Q8_0 copy of the mixers at load and uses it for decode/verify rows only.
  It is not a production variant; it answers whether the gain is real before
  any quality work.
- **Step 2, artifact:** a Q8_0-HC GGUF, either from
  `gguf-tools/qwen4_exp_convert.py --hc-type q8_0` (needs the BF16 checkpoint)
  or a small GGUF-to-GGUF retype of the 192 tensors. Either needs about
  165 GB for the new GGUF.
- **Step 3, quality gates:** `score_official` on the short (100) and long (12)
  official sets, with `--quality`, `--continued-prefill 1` and `256`, paired
  case-bootstrap intervals for the NLL difference against the current Q4;
  `tests/test_server_story.py` (16/16 facts); replay of recorded agent turns
  for identical tool choices and tool-call NLL. Proposed acceptance (to
  confirm before running): the short-set NLL interval includes zero or stays
  below +0.002, no tool-choice change, story 16/16.
- **Result ([evidence](../speed-bench/results/2026-10-30-qwen38-decode-c1/README.md)):**
  `gguf-tools/qwen4_retype_hc_q8.py` retypes the 200 mixers (ggml reference
  rounding, n-gram table kept last and page-aligned; 586 MB smaller).
  Branch `qwen-decode-c1` sends Q8_0 up mixers through the prefill GEMM; the
  old per-token path prefills at ≈465 tok/s. Same binary, F16 vs Q8_0:
  ΔNLL short +0.00010 [−0.00119, +0.00133], long −0.00029, long continued
  prefill −0.00037, agent replay (21 turns, 60K–220K) +0.00170
  [−0.00141, +0.00429]; all intervals include zero. ABBA speed: plain decode
  +0.3%, MTP −1.0%, prefill within noise. Halving the mixer bytes buys no
  decode time, so decode is not byte-proportional for these kernels. Dropped.

## 4. Declined or deferred

| Idea | Reason |
| --- | --- |
| C1 Q8_0 hyper-connection mixers | Measured: no decode gain, NLL change within noise but not zero on deep agent turns |
| Dense Q8_0 → 6-bit (Kapitsa's recipe) | A larger quality change; C1 showed byte cuts need not speed up decode, so the gain is unproven |
| DFlash2 drafter port | Acceptance 2.83–3.26 vs MTP 2.50–3.08 tokens/step, measured on a GB300 only; large port (drafter, capture of four-stream means, wider verify) |
| GPU sampling / logit-free decode | Readback is 0.04 ms and top-k sampling about 0.1 ms of 18.4 ms |
| #1286, #1290 | Do not reach the Qwen graph |
| INT8 KV, quantized n-gram table, #1149 NAX attention | Quality tradeoffs already declined |
| Expert/attention tile retuning | Ivan Fioravanti's 20-family M5 Ultra study and E5/E6 found little exact headroom |

## 5. Run protocol

Model runs need the managed server stopped. `ds4-stop` signals the server, so
run measurements from a normal terminal, not a sandboxed agent shell. A
sandbox that cannot signal the process makes `ds4-stop` delete the PID file
of a still-running server.

```sh
# control and candidate, one model process at a time
speed-bench/results/2026-10-30-qwen38-decode-baseline/measure-decode.sh /tmp/qwen-decode-control
speed-bench/results/2026-10-30-qwen38-decode-baseline/measure-decode.sh /tmp/qwen-decode-candidate .worktrees/qwen-decode
```

Alternate control and candidate (ABBA/BAAB) for acceptance and add a 128K arm
for attention-sensitive changes. Run every binary from its own tree: Metal
sources load from the working directory (`metal/*.metal`, unless the
`DS4_METAL_*_SOURCE` overrides are set), so a control binary started in a
candidate worktree silently runs the candidate's shaders against the control's
host code and produces wrong output. To serve a candidate for real sessions:

```sh
ds4-stop && DS4_DIR=$PWD/.worktrees/qwen-decode ds4-q38fn-start
```

`DS4_DIR` selects the binary and model directory, so the worktree needs the
`gguf/` files or `DS4_MODEL`/`DS4_VISION` pointing at the main checkout.
Exact candidates (A1, A2, B1) can share the production KV checkpoints. A C1
model must not: the server accepts cross-quant checkpoints
(`cross-quant=accept` in its log), so serve it with its own
`DS4_KV_DIR=$HOME/.cache/ds4-q38fn-kv-hcq8`. Return to production with
`ds4-stop && ds4-q38fn-start`.

After each experiment, record the decision and its evidence here and in
[UPSTREAM_PR_LEDGER.md](UPSTREAM_PR_LEDGER.md).

## 6. Recommendation

Implement, in this order, on `local-changes`:

1. **A1 + A2** — adopted 30 October: `local-changes` fast-forwarded to `qwen-decode-a2` (seven #1238 cherry-picks plus
   `2ca1b67`). Byte-identical output, all model-backed tests pass; plain
   decode ≈ +8–10%, MTP ≈ +5–7% combined. Rollbacks:
   `DS4_QWEN4_NO_BF16_ROUTER=1`, `DS4_QWEN4_NO_PREFETCH=1`,
   `DS4_QWEN4_NO_PLE_OVERLAP=1`.
2. **B1a, exact verify rows** — measured alone (`qwen-decode-b1a`, [evidence](../speed-bench/results/2026-10-30-qwen38-decode-b1a/README.md)):
   greedy MTP becomes identical to plain decoding, but ordinary MTP slows by
   3.6% (greedy) to 4.5% (sampled non-exact, the production mode). It fixes
   a numerical drift with no measured quality cost, so it is not worth that
   on its own; its kernels serve B1b.
3. **B1b, lookup drafting gated to tool calls** — built on `qwen-decode-b1b`:
   B1a's kernels with the two-row MTP verify kept on production's fused path,
   the #1179 lookup drafter, and a gate on the newest `<tool_call>` token.
   Outside tool calls the arithmetic is production's (two-row cycles; the
   3-row verify takes one-token arithmetic, since its old 2/1 split is gone).
   Inside, lookup blocks are exact. Expected: production speed in reasoning
   and prose, +40–45% on copied tool-call content, ≈ +5% averaged over all
   decoding. Adopt if [battery6](../speed-bench/results/2026-10-30-qwen38-decode-b1a/battery6.sh)
   confirms both.

Do not implement C1. Investigate separately why 4–8-row forwards
(39–60 ms) cost more than nine rows (52 ms): the grouped expert path that
starts above eight rows could make MTP depth-3 verifies and short lookup
blocks cheaper.
