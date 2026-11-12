# Upstream PR ledger

Decision record for `antirez/ds4` pull requests considered against the
`local-changes` baseline. It exists so that a PR is not re-reviewed from
scratch, and so that "already looked at" is never confused with "already
merged".

- Baseline: `origin/main` at `5379c1c` (2026-10-23), patch branch `local-changes`.
- Supersedes the per-PR status column of `docs/QWEN38_PREFILL_OPTIMIZATION_PLAN.md` §6,
  which was the 9 October review. That document keeps the reasoning; this file
  keeps the current status.
- Status vocabulary:
  - **Adopted** — the change or an equivalent is in the local baseline (my own PR
    or an already-local fix). Do not apply a second copy.
  - **Recommend** — evidence supports merging upstream; no quality tradeoff found.
    Not applied locally yet.
  - **Rejected** — declined as-is for the recorded upstream revision, reason given.
    Do not repair, retest or re-review the same revision automatically. A changed
    upstream head makes it a new candidate, not an automatic adoption or review.
  - **Deferred** — blocked on a named measurement or gate.
  - **Out of scope** — not a throughput change on a path this engine uses
    (other hardware, other model, build fix, feature, docs).
- Evidence vocabulary: **reviewed** = diff and claims read against this source
  tree; **measured** = a local run exists (not claimed unless stated); **title**
  = classified from the PR description and file list only.

Nothing below claims a local measurement unless the row says so.

The current adoption decisions (§1b) are adopt-or-reject **as tested**, for
Qwen3.8 Flash Next Q4 with the Q8_0 vision projection on M5 Max: no quality
compromise and a demonstrated
performance increase. Rejection for inadequate evidence is not a claim that the
implementation is defective. There is no follow-up repair/testing queue for
rejected third-party PRs.

Pin a decision to the full **upstream PR-head SHA**, separately from any local
adoption commit. Before considering a PR again, compare its current head with the
recorded SHA. An unchanged rejected head stays closed; a changed head may warrant
an explicitly requested new evaluation. Legacy survey rows without a recorded
upstream SHA are unpinned historical notes, not revision-specific verdicts.

## 1. My open PRs

| PR | Branch / worktree | Head | Rebase | Verification at head |
| --- | --- | --- | --- | --- |
| [#1169](https://github.com/antirez/ds4/pull/1169) exact tool replay | `fix/tool-replay-checkpoints` / `.worktrees/tool-replay` | `88c50be` | rebased onto `5379c1c` (was 30 behind) | Metal build, `ds4_test --server` pass |
| [#1175](https://github.com/antirez/ds4/pull/1175) parent history guard | `codex/live-tool-parent-proof` / `.worktrees/live-tool-parent` | `cdd7e49` | rebased onto `5379c1c` (was 30 behind) | Metal build, `ds4_test --server` pass |
| [#1154](https://github.com/antirez/ds4/pull/1154) PLE prefetch | `ple-prefetch-qwen3.8` / `.worktrees/ple-prefetch` | `cfa5fb0` | rebased onto `5379c1c` (was 30 behind) | Metal build, `ds4_test --server` pass. Model-level parity test not re-run: the instance lock is held by the live Qwen server (pid 54949), and the rebase did not change patch content |
| [#1198](https://github.com/antirez/ds4/pull/1198) Q4_K raw reuse | `qwen38-q4-register-reuse` / `.worktrees/q4-register` | `1a35761` | already on `origin/main` | Metal build, `ds4_test --server` pass |
| [#1200](https://github.com/antirez/ds4/pull/1200) prompt checkpoints | `qwen38-prompt-checkpoint` / `.worktrees/prompt-checkpoint` | `baa72cb` | already on `origin/main` | Metal build, `ds4_test --server` pass |
| [#1206](https://github.com/antirez/ds4/pull/1206) final-answer replay | `codex/qwen-responses-final-reasoning` / `.worktrees/final-reasoning` | `e4f7a2e` | already on `origin/main` | Metal build, `ds4_test --server` pass |

The three rebased branches kept their patch identity (`range-diff` clean, one
Makefile-context line in the #1154 test commit); no source conflict was hit, so
nothing needed fixing. Rebased heads are pushed to `fork` and match the PR heads
(`88c50be`, `cdd7e49`, `cfa5fb0`); `git diff --check` is clean on all three. Live
model gates from each PR body were not re-run for the rebase, because the rebase
changed no patch content; the PLE parity test additionally needs the instance
lock, which a running Qwen server holds.

Merge order used for review: #1169 → #1175 → #1200, with #1206 stacked on #1169.
#1198 and #1154 are throughput changes and independent of that stack.

## 1b. Rejected as-is after local evaluation (2026-10-23)

The initial adoption decision was reversed after review of the retained evidence.
All four changes and the dependent fixture repair (`7ffccbb`) have been removed
from the working source. Source, headers, build wiring and tests match the
pre-adoption local baseline `cea942aaae6d891d48d43e81beb6c0a2eaa3e966`.
The local adoption commits remain historical provenance, not retained changes.
No fixes or additional acceptance runs are planned for these revisions.

The upstream heads below were retrieved from GitHub and their PR diffs compared
byte-for-byte with the archived patches used for evaluation: all five matched.
These are **upstream** revisions, not the local cherry-pick/adaptation hashes.

| PR | Evaluated upstream head SHA | Historical local adoption | Final decision and reason |
| --- | --- | --- | --- |
| [#1216](https://github.com/antirez/ds4/pull/1216) kvstore prefix | `402c80b059bf14f93844cb1ce41eb8d1e7f25d1d` | `68bd18a` | **Rejected — inadequate performance evidence.** Selection appears preserved and repeated hashing is reduced, but no controlled lookup-speed A/B establishes a net gain after allocation/sorting overhead. |
| [#1219](https://github.com/antirez/ds4/pull/1219) BPE heap/token arena | `b3f552f7c41ed917179ac249bbec48df40f77f7c` | `fdcf010` | **Rejected — incomplete acceptance evidence.** Strong long-letter-run speedup and sampled piece parity, but no full baseline/tip token-ID comparison and like-for-like prose timing on a proven ≥100k-token prompt. |
| [#1212](https://github.com/antirez/ds4/pull/1212) Qwen reasoning-echo keys | `a05decc495c8cf54a79a78f56ef9569c0ffc4339` | `00f092e` | **Rejected — benefit not demonstrated.** The fixture supports the key policy, but live restart reuse loaded a pre-tool cold checkpoint, not a post-tool frontier attributable to this change. |
| [#1221](https://github.com/antirez/ds4/pull/1221) vision memory-text tier | `2b720e8f996b2e90155b300e36dd377f60eda77b` | `9807bd3` | **Rejected — correctness defect and inadequate live evidence.** Length-only image skips can accept a relocated image across literal expansion text; live hits were not attributed to memory-text. |
| [#1244](https://github.com/antirez/ds4/pull/1244) Metal tensor I/O autorelease pools | `542b1ca3abbc9e98a1650d9cc8275cf646dc783e` | Not applied | **Rejected — no demonstrated benefit in the tested workload.** The short-prompt RSS loop did not show sustained growth. This does not prove absence of a leak on all Qwen workloads. |

### Cleanup validation — 30 October 2026

The removal is finalized in this cleanup commit. Before adding this validation
record, every tracked file except this ledger matched pre-adoption `cea942a`.
The retained accepted optimizations/history fixes are therefore preserved, and
the four rejected adoptions plus dependent fixture repair are removed without
rewriting history.

Passed on the local Apple Metal host:

```sh
make -B -j8 cpu
make -B -j8 all test-frontends test-kvstore-near-tail test-ssd-cache test-qwen4-ngrams tests/test_session_state
./tests/test_session_state
git diff --check
```

CPU was compilation only. Frontend, web-recovery, actual-store mock-payload,
SSD-cache, native n-gram and model-free session-state checks passed. The expected
invalid n-gram fixture diagnostics are negative-test coverage. No new full-model
speed/quality sweep or external CUDA/distributed run is claimed for this exact
rollback. Compact logs, source identities and the rebuilt Metal server hash are
retained under `speed-bench/results/2026-10-30-baseline-cleanup/`.

### Evidence retained, with limits

Reviewed implementation snapshot: `686fc579adbbfa642ef79eaf921be456c1302b66`,
against `cea942a`. Historical test output is under
`.pi/tasks/01a165ba-8ab4-7052-a0e7-c0acd30c0e5f-85407/`.

- **#1216:** `be7015ec5.output` records restart reuse of 556 cached / 21 evaluated
  tokens, load 10.1 ms. Functional reuse is not a lookup-speed comparison.
- **#1219:** `b444f294a.output` records 8,808 synthetic and 89,412 corpus BPE-piece
  comparisons; transcript 57.35 MB/s (about 13.3M tokens/s); 20k-letter run old
  1149.384 ms versus new 0.907 ms. In the reviewed `tests/test_tokenizer.c`,
  `check_text()` bounds whole/line/word comparisons to 4096 bytes and samples
  smaller substrings; the full rendered reference uses the current BPE path.
  This is not full-corpus baseline-build token-ID equality. The claimed 106k
  transcript token count was not retained as proof. The approximately 2.9G
  tokens/s “detokenize” benchmark measures byte-view lookup/length accumulation,
  not full transcript rendering or a baseline/tip rendering comparison.
- **#1212:** the nine-row model-free fixture passed; its visible expected EOS
  suffix was adapted to the existing local #1169 contract. `b11c1de10.output`
  records restart 2304 cached / 182 evaluated and edited parent 0 / 2478.
  The corresponding publication in `/tmp/p3b-server-1.log` is `reason=cold`,
  before the tool turn. It does not establish the new tool-key policy's benefit.
- **#1221:** model-free probe tests manually supply image lengths and cover a
  positive case, fingerprint/order mismatch, divergent marker and truncated
  text. They do not cover real span extraction plus materialization. The final
  smoke (`b41923dd5.output`) records 1590 cached / 24 evaluated, then 0 / 1729;
  1742 is that second turn's total-token count, not another cache-hit count in
  this run. Generic multimodal-hit logs do not identify the reuse tier. Disk
  loading is disabled for multimodal requests, and the proposed live
  A(images)→B→A gate was not demonstrated. A trailing new image is a valid
  suffix, not intrinsically a refusal case.
- **#1221 correctness:** the reviewed walk at `ds4_server.c:12082–12090` stores
  expansion lengths without binding skips to checkpoint byte offsets. Let `E`
  be the rendered image expansion. Live `intro [IMAGE] [literal E] tail` and
  request `intro [literal E] [SAME IMAGE] tail next` pass the byte walk despite
  relocating the image. Fingerprint/order equality does not check placement;
  `build_live_prompt_suffix()` rebases it to the old placement. A read-only
  reproduction of the cursor calculations accepted this layout; this was not
  a live-model reproduction. The former “only under-reuse, never wrong reuse”
  conclusion is withdrawn. The 16-span cap is also below the existing 64-image
  request limit, not just #1245's proposed 256-image limit.
- **Quality scope:** `b444f294a.output` has identical aggregate DeepSeek golden
  summaries (top1 4371, overlaps 5/5, 18/20, 49/64, max_abs 4.25452), not bytewise
  Qwen logits equality. `bcd10982e.json` runs PLE parity in
  `.worktrees/ple-prefetch`, not the combined adoption branch. No arithmetic
  edits is a source observation, not proof that tokenization/reuse preserves
  quality. Selected frontend fixtures passed; a full `make test-frontends`
  run was not established.
- **#1244:** `b720eba33.output` records peak 38,191,040 KiB and later net
  −3325 MiB over 178 seconds (endpoint rate −18.7 MiB/s). The retained
  `/tmp/p4-rss-check.sh` uses 20 prompt↔`/ctx 65536` cycles with `Hello` and
  four generated tokens, not create + 2K prefill + free. Positive RSS samples
  exclude the exit-zero point. The binary is not clearly the unmodified
  baseline. Result: no sustained growth observed for this workload only.

## 1c. Adopted — Qwen control-token masking (2026-11-12)

Problem: literal `<|im_end|>` in message data (tool output, PR titles) was
tokenized as Qwen's end-of-turn control token and cut reasoning off mid-turn
(four pi "incomplete reasoning" errors in one 6 November session).

| PR | Evaluated upstream head SHA | Local adoption | Decision and evidence |
| --- | --- | --- | --- |
| [#1284](https://github.com/antirez/ds4/pull/1284) chat content cannot inject control tokens | `138cb394cbba9a0a7a924422945c84ec6fd29b7d` | `9afd155` (with #1288) | **Adopted.** Base of the #1288 stack. |
| [#1288](https://github.com/antirez/ds4/pull/1288) mask GLM and Qwen renderers | `02523717f0403f9d692c23fd92c0f2b85d128f18` | `9afd155` | **Adopted, measured.** Message bytes stay exact; only renderer boundaries become control tokens. On 2026-11-12, deployed: `--special-token-injection-qwen` against the Q4 model, 18/18 synthetic API checks (Chat Completions, Messages, Responses; buffered and streamed; tool arguments; stop strings) and 9/9 replays of the three failing 6 November requests with MTP on. On 6 November, applied to upstream `b3f5018`: 6/6 replays. |
| [#1327](https://github.com/antirez/ds4/pull/1327) keep literal ChatML markers as data (mine, closed) | `9bd8f29529411d8976dc2d6bc212796521ec455f` | `841feb1` (escaping, superseded) | **Superseded by #1288.** HTML escaping fixed the cut-offs but merged distinct inputs into one prompt key, changed tool arguments on round trip and matched stop strings against encoded output; one of six replays still failed. `841feb1` remains in history; `9afd155` removes its code. |

Remaining limit: the model can still sample end-of-turn inside `<think>` with no
control-token text in context (about 1 in 2,000 Responses requests, October and
12 November). No open upstream PR addresses it; pi's
`ds4-incomplete-reasoning.ts` retry stays in place. Rebase note: once #1284/#1288
merge upstream, `841feb1` + `9afd155` should collapse to nothing.

## 2. Prior review (9 October) carried forward

Source of detail: `docs/QWEN38_PREFILL_OPTIMIZATION_PLAN.md` §6.

| PR | Status | Reason |
| --- | --- | --- |
| #1154 PLE prefetch | Adopted | Own PR, local baseline. |
| #1169 exact tool replay | Adopted | Own PR, local baseline. |
| #1175 parent history guard | Adopted | Own PR, local baseline. |
| #1150 deferred HC residual write | Deferred | Unmerged prefill candidate, byte-equal per author; needs an A/B on the current baseline and eager-consumer audit. |
| #1179 Qwen3.8 speed bundle | Rejected as a whole | WIP bundle, no controlled whole-PR estimate; PLE overlap duplicates #1154; introduces a ~640 MiB raw-row cache and changed first-chunk geometry. Individual exact-row verifier ideas remain extractable. |
| #1056 mixed donor | Rejected as a whole | Useful exact-load/prefix ideas, but the SSD-streaming integration is a mismatch; author's own numbers limit it to short M1 Max Q2 streamed runs with a −4.4% ordinary-decode tradeoff. |
| #1062 | Rejected | Partly already upstream; remaining value is predictor-state ideas, and batch throughput is secondary to single-session latency here. |
| #1170 checkpoint eviction protection | Deferred | Cache-correctness candidate; reproduce disk-pressure eviction locally first. |
| #1194 forked-frontier heal | Deferred | Overlaps #1175's parent validation; re-check after #1175 lands. |
| #1157 ChatML cold-prefix selector | Deferred | Only helps independent sessions sharing a system/tools prefix. |
| #1155 false live-hit accounting | Deferred | Diagnostic/accounting fix; adopt only when auditing replay. |
| #1149 NAX attention | Rejected | +5.8% fresh-16K prefill with max-abs logit drift 0.482 and a diverging greedy continuation. Numerical tradeoff. |
| #1185 exact MTP draft changes | Rejected | Changes exact MTP only; opportunistic mode unchanged, so no gain in the production configuration. |
| #1167 / #1168 n-gram drafting | Rejected | DeepSeek/DSpark-only decode drafts, not Qwen. |
| #1115 | Rejected | TurboQuant KV is a precision tradeoff; template part is separate. |
| #1118 idle prefill quantum | Deferred | Batched-serving knob, no single-session gain. |
| #1182 native-agent image persistence | Out of scope | `ds4-agent` only, not server image cache reuse. |
| #1127 callback prefill overlap | Out of scope | DeepSeek resident 32–512-token path; published +2–5% is not a Qwen estimate. |

## 3. Survey of newer PRs (after 9 October)

Scope: open PRs by others numbered ≥ 1195 plus older candidates the October review
did not cover (#1184, #1212), classified by title and file list; the ones with a
claimed prefill/decode gain read in full.

| PR | Author | Claim | Status | Evidence and reason |
| --- | --- | --- | --- | --- |
| [#1238](https://github.com/antirez/ds4/pull/1238) Qwen Metal decode bundle | paradise-runner | +10–17% decode (Q2), bit-exact | Rejected | Reviewed; whole-bundle rejection retained. Author reports Q2 decode +10–17%, but prefill −4…−7% above 14k and Q4 is unmeasured. Source correction (30 October): its within-forward PLE overlap is distinct from #1154 next-chunk prefill prefetch. Decode overlap and quant-independent attention changes are possible component donors, not accepted patches; see §3c. |
| [#1241](https://github.com/antirez/ds4/pull/1241) ragged prefill tail batching | emilianbold | +7–14% prefill t/s (M5 Max) | Deferred | Reviewed. Real gain, but it changes compressed-KV arithmetic for ragged tails: greedy flips on 2 of 5 test prompts. Needs the long-context and tool-call quality gates before it can be called "no quality compromise". V4 compressor path, not Qwen. |
| [#1204](https://github.com/antirez/ds4/pull/1204) V4.1 shared-experts fusion (Metal) | yijunyu | 3.2 ms → 2.1 ms per 40 layers in kernel timing (≈1 ms/token) | Recommend | Reviewed. Fused gate/up/SwiGLU keeps the A/BF16 rounding points and is bit-exact against the unfused sequence; `DS4_METAL_DISABLE_V41_SHARED_FUSION` is a diagnostic switch, not a semantic variant. Decode-only; author could not measure end-to-end on resident hardware. Not measurable locally: no resident V4.1 GGUF. |
| [#1236](https://github.com/antirez/ds4/pull/1236) V4.1 SSD medium appends in one sweep | nomishbhardwaj | Prefill 33 s → 16–24 s on streamed appends | Recommend | Reviewed. Same 2048-row arithmetic partitions, only one expert sweep; M5 Max state-equality runs across 127…49153-token appends. Directly affects the SSD-streaming path this repo treats as a first-class target. Verification needs the V4.1 IQ2_XXS SSD model, which is not on this machine. |
| [#1216](https://github.com/antirez/ds4/pull/1216) kvstore longest-prefix in one pass | emilianbold | Lookup cost no longer scales with entries × prompt bytes | Rejected | Removed; no measured lookup A/B. Upstream revision and evidence: §1b. |
| [#1219](https://github.com/antirez/ds4/pull/1219) linear BPE tokenizer/detokenizer | emilianbold | Tokenization 3–11 MB/s → 15–53 MB/s; unbroken runs 1.4 s → 1 ms | Rejected | Removed; incomplete full-prompt parity and representative prose A/B. Upstream revision and evidence: §1b. |
| [#1234](https://github.com/antirez/ds4/pull/1234) exact divisions in V4.1 FP4 quantizer | nomishbhardwaj | Midpoint correctness | Out of scope | Exactness fix, no throughput claim; it makes rare one-ulp flips impossible rather than faster. Left to the upstream owner. |
| [#1213](https://github.com/antirez/ds4/pull/1213) headless GLM MTP catch-up | Flor1an-B | Drops one full MTP forward per discarded draft | Deferred | Reviewed. Saving is real for GLM exact MTP, but GLM is not in our working baseline, and the early return after the KV store needs proof that no skipped stage feeds live state. |
| [#1207](https://github.com/antirez/ds4/pull/1207) Qwen decode on DGX Spark | matrixfede | +40% decode, +5.7% on stock weights | Rejected | CUDA-only kernels, and the headline number needs grafted/re-quantized weights (`graft_shared`, `retype_dense --hc-q8/--head-gptq`). Re-quantizing hyper-connections and the head is a quality change, not an engine optimization. The Q8_0 split-K matvec idea remains a Metal candidate. |
| [#1184](https://github.com/antirez/ds4/pull/1184) measured Metal choices on M4 | jiiim | Qwen Q4 prefill +9.1%, decode +9.9% on M4 | Out of scope | Adds M4 to device gates that M3/M5 already take. Zero effect on this M5 Max baseline; same arithmetic, so worth merging upstream for M4 users. |
| [#1212](https://github.com/antirez/ds4/pull/1212) Qwen Chat disk keys for reasoning-echo histories | fitchmultz | Recovers reuse for reasoning-echo tool turns | Rejected | Removed; live reuse was a pre-existing cold checkpoint, not the new tool frontier. Upstream revision and evidence: §1b. |

### Qwen3.8 Flash Next applicability

Which of the surveyed PRs execute when this engine loads Qwen3.8 Flash Next on
Metal. Checked per hunk against the model's own graph, not inferred from the
PR title. Boundaries that settle most rows: `qwen4_graph_*` never calls the V4
compressor, Engram or the `ds41_*` shared-expert path; `metal/qwen4.metal`,
`ds4_gpu_qwen4_*`, the tokenizer, the kvstore and the server reuse tiers are
shared with Qwen.

| PR | Reaches Qwen3.8 FNX? | What it would mean here |
| --- | --- | --- |
| #1216 kvstore longest-prefix | **Yes** — shared `ds4_kvstore_find_text_prefix` | Intended cheaper disk-checkpoint lookup on the path #1200 uses; net gain not measured. |
| #1219 linear BPE | **Yes** — shared tokenizer, four families | Long agent transcripts and base64 tool output stop paying a quadratic merge. |
| #1212 Qwen reasoning-echo disk keys | **Yes** — Qwen server keys | Intended reasoning-echo tool-turn reuse; same family as my #1206, but incremental live benefit not demonstrated. |
| #1238 Qwen decode bundle | **Yes** — `metal/qwen4.metal`, `qwen4_*` graph | Rejected: duplicates my #1154 PLE overlap and regresses prefill above 14k. |
| #1184 M4 Metal choices | **Yes, M4 hardware only** | Qwen +9–10% there; no-op on this M5 Max. |
| #1207 Qwen on DGX Spark | Partly — loader only | `expert_used_count`/shared width from GGUF is backend-neutral, but stock Q4 is unaffected; the CUDA kernels and grafted weights stay out. |
| #1241 ragged prefill tails | No — V4 `compressor_prefill_*` | Qwen attention never enters the compressor graph. |
| #1204 V4.1 shared-expert fusion | No — `ds41_moe` and V4/GLM call sites | Not a Qwen kernel. |
| #1236 V4.1 SSD sweeps | No — `ds41_prefill_count` | V4.1 streaming only. |
| #1234 V4.1 FP4 exactness | No — `metal/dsv41.metal` | Qwen uses `qwen4.metal` kernels. |
| #1213 GLM MTP catch-up | No — `glm_graph_mtp_step` | GLM-only decode saving. |

Evaluation order was #1216, #1219, #1212 (coordinated with #1206), then #1221.
All four were subsequently rejected as-is and removed (§1b). #1238 and #1184
stay declined or inapplicable for the reasons above.

Patch applicability to `local-changes` at `cea942a` (2026-10-23, `git apply
--check` of each PR diff): #1216, #1219, #1244 and #1221 apply cleanly. #1212's
`ds4_server.c` hunk applies cleanly too; only its `.gitignore` and `Makefile`
test wiring conflicts, so the production change rebases by hand in one place.

Two correctness candidates also reach Qwen serving: **#1244** (shared Metal
runtime autorelease pools, proposed `/ctx` leak fix) and **#1221** (vision
memory-text reuse). Both are rejected for the recorded revisions (§1b).
The earlier planned gates and “under-reuse only” reasoning did not justify
retention; they are superseded by the final decisions, not pending work.

## 3b. Revision-pinned source review — 30 October 2026

Baseline for this survey is the restored `local-changes` source, matching the
pre-adoption engine/build/test tree at `cea942a`. Historical adoption commits
still present in Git history do not imply that their code is retained.
This section records source/claim review only: no cherry-picks, model runs or
new performance measurements were made. For these candidates, this section
supersedes earlier title-only feature classifications; §1b rejections remain
unchanged. An inapplicable path is **Out of scope**, not a demonstrated defect.
A **Deferred** row is a conditional candidate, not an automatic repair/test queue.

| PR | Upstream head reviewed | Decision for resident Qwen Q4 / M5 Max | Evidence and reason |
| --- | --- | --- | --- |
| [#1281](https://github.com/antirez/ds4/pull/1281) short live prefix versus disk | `296a5123d45b7a17a34a2d9eadd6c9cfcf4c58a2` | **Deferred — first candidate only if the trigger is reproduced.** | Reviewed diff. A complete short live token prefix can prevent lookup of a materially longer disk checkpoint. The shared server path reaches Qwen and complements #1200, but ordinary unrelated subagent histories already miss the live tier and look on disk. Author's 32.6 → 11.7 s example uses V4.1, not Qwen. Require attribution to this exact reuse decision, valid matching #1200 checkpoint selection, edited-history protection and lower total save/load/replay wall on the current Q4 configuration before adoption. |
| [#1280](https://github.com/antirez/ds4/pull/1280) segment long reads for periodic saves | `caad877de0780da5c4a8de8ad650d4a4ec8bae93` | **Out of scope for the current interval; do not cherry-pick for speed.** | Published policy activates at steps ≥16,384; the launcher requests 10,000 (effective 10,240). Author's V4.1 SSD example costs 85.2 → 108.1 s to add intermediate crash checkpoints. This is an explicit safety/write-versus-read-speed tradeoff, not a Qwen prefill gain. |
| [#1286](https://github.com/antirez/ds4/pull/1286) Q8_0 small-row load reuse | `ecfa7a1e060ef643de055a4a6ed79a6de96cdc41` | **Out of scope for the current Qwen graph.** | Reviewed host diff/call sites. Changes `ds4_gpu_matmul_q8_0_decode_rows_exact_tensor`; Qwen dense projections use `ds4_gpu_qwen4_matmul_q8_0_tensor` and separate batch paths. Published V4.1/DSpark gains are not Qwen gains. Porting the idea would be a new implementation requiring independent qualification. |
| [#1290](https://github.com/antirez/ds4/pull/1290) F16 small-row load reuse | `14de426156dd094303bda58ad96ad8e34d432d2f` | **Out of scope for the current Qwen graph.** | Reviewed host diff/call sites. Changes the V4.1 exact-row projection and DSpark grouped output path; Qwen uses `ds4_gpu_matmul_f16_tensor`, not that new dispatcher. Its published 2.7–3.4% DSpark gains do not forecast a benefit here. |
| [#1296](https://github.com/antirez/ds4/pull/1296) blank reasoning normalization | `a087703e3020b38d39923c70da2f6de402dc8983` | **Deferred — client/API-specific.** | Reviewed diff. Normalizes blank `reasoning_content` in Chat Completions message parsing; relevant when a client pads empty reasoning with whitespace. The new renderer regression is DeepSeek-only, and the author reports an unrelated existing NaN test failure. Require the actual client trigger and Qwen rendering/reuse checks; no demonstrated benefit for the normal Responses path. |
| [#1251](https://github.com/antirez/ds4/pull/1251) incremental Qwen tool arguments | `c98b4446c45121ab75ac72c6057c76df3a9f57d5` | **Out of scope for Responses throughput; conditional Chat Completions UX feature.** | Reviewed routing/diff. Extends the OpenAI Chat streaming translator; Responses has a separate translator. Can reduce buffering/client idle time for long tool arguments but does not make inference or prefill faster. Final multiple-call/value fixes have model-free coverage; published live runs predate those last fixes. |
| [#1059](https://github.com/antirez/ds4/pull/1059) rendered-token disk lookup | `0e4d448b1fd258b100a4ae2d9e9a1b6f108bb968` | **Out of scope for the current Responses path.** | Reviewed diff. Alternative lookup explicitly excludes `API_RESPONSES`. Potentially useful for Chat/Completions source-text marker round trips; its large V4.1 restart savings are not evidence for the current Qwen Responses configuration. |
| [#1278](https://github.com/antirez/ds4/pull/1278) persistent vision embeddings | `deb67646769e337cfc925e161b3b318bdae25cd1` | **Deferred — broad stacked feature, not a focused cherry-pick.** | Reviewed description/file list and server cache hunks. Includes #1276/#1277 vision-budget/media work. Published timings use V4.1 SSD image batching, not Qwen. A cache-only extraction would need encoder/model-identity validation and Qwen image-reuse evidence; no such port or new test was made. |
| [#1228](https://github.com/antirez/ds4/pull/1228) bounded cold prefixes | `659889d68ed1e1d3cb8af272dbd0ecf435603817` | **Out of scope for the current cold-limit configuration.** | Description/launcher review. Helps when an otherwise eligible prompt exceeds the cold-save cap. The current launcher sets that cap to the context length, so the reported low-cap trigger is not established here. Do not count the author's separate Qwen 28,672-token reuse result as an incremental gain on this setup. |

### What #1281 would mean for main/subagent switching

One model/server with one session is necessary for this particular live-slot
interaction, but does not by itself reproduce the bug. The resumed main prompt
must start with the **entire** short live token sequence, not merely share the
system/tools prefix with the subagent. The PR checks the `REUSE_MEMORY_TOKEN`
tier and yields only when disk coverage exceeds the live match by more than
`min_tokens`. Ordinary short suffix continuations avoid the extra lookup.

If the subagent used different task/history text, that complete-token-prefix
condition normally fails. The existing live-miss path already checks disk, so
#1281 adds no benefit to that ordinary return. #1200 still helps by placing a
reusable main-conversation checkpoint; #1169 and #1175 preserve identity and
validate history. #1281 would help the narrower case where a valid longer disk
checkpoint is hidden by a complete but short live prefix. Its additional rewind
preservation change is GLM-specific.

### StarForge survey

`Chida82/sf-q3-8flash` has only upstream syncs/documentation since the October 9
campaign, through head `4b175d518648207e890e9d090001fc94dcd43713` (October 12).
Its sole open PR, [#1](https://github.com/Chida82/sf-q3-8flash/pull/1), head
`b36f85479d8aad6d77cba35cd26f7c3584856cd3`, targets M4 device gates: **Out of scope** on M5 Max.
The parent `Chida82/StarForge` additions through
`c8e095ffdb08be54d3beed5cde485645f56e937f` (October 29) concern orchestration/parity-check
workflow scripts, not new Qwen inference kernels. No additional StarForge
cherry-pick is recommended from this survey.

## 3c. Generation follow-up — 30 October 2026

The completed campaign prioritized prefill and avoiding replay. E8 collected
MTP cost/correctness evidence but retained no decode optimization. This is a
source-level generation review only, not a new benchmark or an automatic
repair/retest queue for unchanged rejected bundles.

| Donor | Current head checked | Generation disposition |
| --- | --- | --- |
| [#1238](https://github.com/antirez/ds4/pull/1238) | `694620956b8160b443b4a354953affe319aa770d` | Whole bundle stays rejected: Q2-only speed evidence and a long-prefill regression. Its decode-stage PLE overlap and attention occupancy/merge changes are plausible separately scoped Q4 experiments. IQ2_XXS/Q2_K tuning does not describe the Q4_K/MXFP4 model. No isolated component gain is established. |
| [#1062](https://github.com/antirez/ds4/pull/1062) | `1ab00b54b895b94f8dda6e2396c33d08150d546e` | Whole bundle remains declined. Existing batching is already baseline; only genuinely missing single-session predictor priming/chained-submission mechanisms are possible donors. Charge added prefill/restore cost to complete request latency and preserve the chosen non-exact MTP policy. |
| [#1179](https://github.com/antirez/ds4/pull/1179) | `79c914cd434cf8495155ae43a3e1ab0119268a0e` | Still draft/WIP; no whole-bundle adoption. Exact verifier geometry and full-vocabulary serial/verifier oracles are useful correctness references before changing MTP arithmetic or predictor state. E8's historical serial/verifier mismatch needs an explicit reference decision before such changes. |
| [#1185](https://github.com/antirez/ds4/pull/1185) | `777f4e30624e2e78a1430b3255ff9a6a081df1b5` | Out of scope for production opportunistic MTP: the proposal changes exact sampling, with opportunistic decoding unchanged. Its published mixed Q8/Q4 model also differs from the resident Q4_K/MXFP4 setup. |

The earlier classification incorrectly equated #1238 PLE overlap with #1154.
#1154 reads the **next prefill chunk** on a worker while the current chunk runs.
#1238 instead submits GPU layers before the PLE layer, then performs the PLE
read while those layers execute. The current source gathers PLE before the
forward GPU work; that decode opportunity is not already supplied by #1154.
An extraction must preserve the existing prefill worker path, PLE history,
MTP snapshot/rollback state and error handling. Rejecting the complete donor
bundle does not establish that every individual idea is already implemented.

Recommended order if a generation experiment is authorized: obtain a balanced
plain/non-exact-MTP control at representative coding contexts; test decode-only
PLE overlap in isolation; then inspect Q4-relevant attention tuning. Require
full-logit/state old-versus-new comparisons, MTP restore/continuation coverage,
and no prefill regression. These preserve the current baseline reference;
new verifier arithmetic/predictor policies require the separate E8 correctness
decision. CPU embedding gather alone was negligible in E8 and is not the first
target. No Q4 speed percentage is forecast from the Q2 bundle or unlike donor
measurements.

## 3d. Approved decode experiments — 30 October 2026

The generation follow-up above became an approved plan with a measured
control; see [QWEN38_DECODE_IMPROVEMENTS.md](QWEN38_DECODE_IMPROVEMENTS.md).
Nothing here is adopted: each component needs its own gates and measurement.

| Donor | Head | Decision |
| --- | --- | --- |
| [#1238](https://github.com/antirez/ds4/pull/1238) | `694620956b8160b443b4a354953affe319aa770d` | Whole bundle still rejected. Approved component experiments: A1 (`b440c3c2`, `6b7cb446`, `9000fb74`, `0f12ea45`, `6605c3ce`, `f768d146`, `b5aedb9b`; `4ed25e4f` only if it changes the Q4 dispatch) and A2 (hand port of `d2ae13ea` plus the `69462095` rollback, preserving #1154). Eleven of the thirteen commits cherry-pick cleanly onto `f28e31e` and build without warnings; the two PLE commits conflict with #1154. **A1 measured (branch `qwen-decode-a1`, `e0684e1`):** byte-identical full-vocabulary decode rows, MTP tokens/cycles and prefill logits; plain decode +5.7…+7.3%, MTP +4.0%, prefill unchanged ([evidence](../speed-bench/results/2026-10-30-qwen38-decode-a1/README.md)). The model-backed suite then passed; A2 (hand port, `2ca1b67`) is byte-identical and adds +2.6% plain, +2.9% MTP. **Adopted (A1+A2)** on `local-changes` at `2ca1b67`, 30 October ([plan §6](QWEN38_DECODE_IMPROVEMENTS.md#6-recommendation)). |
| [#1179](https://github.com/antirez/ds4/pull/1179) | `79c914cd434cf8495155ae43a3e1ab0119268a0e` | Donor for B1 (prompt-lookup drafting: `bb42a6d9`, `b716e679`, `7e6ab2fc`, `a4d48049`), Measured: exact verify rows (`bb42a6d9`) make greedy MTP equal plain decoding at no MTP cost — recommend; lookup (`7e6ab2fc`) +40…45% on a rewrite but −11…13% on novel text — recommend only gated to tool-call arguments. `a4d48049` not portable without unported #1179 commits. |
| [#1286](https://github.com/antirez/ds4/pull/1286) | `ecfa7a1e060ef643de055a4a6ed79a6de96cdc41` | Out of scope: changes `ds4_gpu_matmul_q8_0_decode_rows_exact_tensor`, which only V4/V4.1 graphs call. Qwen's `qwen4_gemv_rows` already reads Q8_0 once per four rows. |
| [#1290](https://github.com/antirez/ds4/pull/1290) | `14de426156dd094303bda58ad96ad8e34d432d2f` | Out of scope: F16 decode rows and batched DSpark draft groups for V4.1 callers; does not reach `qwen4_*`. |

## 4. Classified out of scope

Grouped so a future survey does not re-read them. All are open; none is a
prefill/decode throughput change on this engine's Metal Qwen path. Qwen3.8 Flash
Next applicability is stated where a fix still reaches a Qwen session.

- New model support: #1246 (Muse Spark), #1237 (V4.1 IQ1_S resident), #1208 (MiMo V2.6),
  #1183 (Kolibri-1), #1191 (qwen35moe CPU). None reaches Qwen3.8 Flash Next runtimes;
  #1246 and #1208 only touch `metal/qwen4.metal`/`ds4.c` additively, so they are a
  merge-conflict risk for Qwen kernel work, not a benefit.
- ROCm / CUDA / other hardware: #1210, #1217, #1218, #1220, #1222, #1233, #1252, #1253,
  #1193, #1190 (Blackwell build), #1180 (CUDA expert profiler).
- GLM serving path (real gains, but a different model family than the working
  baseline): #1174 (Q2 SSD streaming), #1177 (prefill router on tensor units),
  #1192 (top-k block sort), #1160, #1152.
- Correctness that does reach Qwen3.8 Flash Next: #1221 (vision memory-text reuse —
  rejected and removed; §1b), #1244 (proposed `/ctx` leak fix — rejected, no sustained
  growth observed in the tested short-prompt workload; §1b), #1226 (invalid UTF-8 → U+FFFD in
  server JSON), #1245 (256 images per request), #1197 (WebP via ImageIO), #1153
  (image-prefix snapshot), #1145 (duplicate tensor names).
- Correctness on other model families or tooling only: #1230 (nearest_int overflow),
  #1247 (Engram unmap), #1248 (quantized embeddings on non-Apple), #1225 (1017 vision
  GGUF match), #1242 (download checksum), #1232 (download file name), #1158 (stale
  imatrix buffers), #1156 (GGUF block sizes).
- Server/API features and observability: #1251 (stream Qwen tool-call arguments), #1203
  (`/v1/status`), #1217 (agent invalid-tool-call stop), #1228 (cold cache prefixes —
  policy, adjacent to #1200), #1205 (GLM KV rewind).
- Docs and benchmarks: #1227 (M3 Ultra numbers, includes Qwen3.8 Q2/Q4 rows), #1229
  (Qwen client guide), #1250 (typo), #1144, #1143.

Coverage boundary: the 9 October review read the newest 100 open PRs and this pass
re-read everything numbered ≥ 1195 plus the Qwen/V4.1 throughput candidates older
than that. PRs below 1195 that are absent from §2 keep an unknown status; they were
not re-reviewed here and must not be assumed rejected.

## 5. Maintenance

- Re-check upstream status and head at the start of a requested PR session.
  Upstream merging alone does not mean locally Adopted: record adoption only
  when the accepted change is actually retained in this baseline.
- Keep one canonical decision per PR (revision-pinned in §1b for this evaluation).
  Survey summaries must agree with it. Preserve prior adoption hashes as history
  when a decision is reversed; do not present them as upstream revisions.
- Record the full upstream PR-head SHA when evaluating a candidate. A changed SHA
  may justify a new evaluation if requested; never silently reuse the old verdict
  for changed code or automatically reopen an unchanged rejected revision.
- Anything that shows a logits change, a re-quantization, a reduced cache
  guarantee or a greedy-continuation divergence is not "no quality compromise";
  it moves to Rejected or Deferred with the measurement cited.
- A PR whose idea is retained in the working source is Adopted even while the
  upstream PR stays open. A historical commit whose changes were removed is not
  an adoption.
