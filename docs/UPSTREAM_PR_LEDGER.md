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
  - **Rejected** — declined, reason given. Do not re-open without new evidence.
  - **Deferred** — blocked on a named measurement or gate.
  - **Out of scope** — not a throughput change on a path this engine uses
    (other hardware, other model, build fix, feature, docs).
- Evidence vocabulary: **reviewed** = diff and claims read against this source
  tree; **measured** = a local run exists (not claimed unless stated); **title**
  = classified from the PR description and file list only.

Nothing below claims a local measurement unless the row says so.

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

## 1b. Adopted upstream changes (2026-10-23)

Four upstream PRs are now in the local baseline, one commit each, in this order.
No kernel, sampler or checkpoint format changed.

| PR | Commit | What changed | Evidence |
| --- | --- | --- | --- |
| [#1216](https://github.com/antirez/ds4/pull/1216) kvstore prefix | `68bd18a` | one hash pass over sorted candidate lengths | `ds4_test --server` green; live Qwen restart reuse: `cached_tokens=556`, `cache_write_tokens=21`, `kv cache hit text tokens=556 load=11.3 ms` |
| [#1219](https://github.com/antirez/ds4/pull/1219) linear BPE | `fdcf010` | id-pair merge heap, arena token bytes | synthetic parity 8,808 pieces and Qwen-vocab parity 89,412 pieces against the verbatim old implementation; 106k-token transcript at 63.4 MB/s (≈6.8 ms), detokenize 3.3 G tokens/s; 20k-letter run 1085 ms → 0.88 ms |
| [#1212](https://github.com/antirez/ds4/pull/1212) Qwen reasoning-echo keys | `00f092e` | reasoning-echo tool turns persist under the token-text key | fixture 9/9 rows (echo → `token-text`, omit → `thinking-visible`, header changes miss); live after restart: `cached_tokens=2304`, 182 evaluated, edited parent `cached_tokens=0` |
| [#1221](https://github.com/antirez/ds4/pull/1221) vision memory-text tier | `9807bd3` | memory-text walk skips recorded image spans | model-free positive case plus swap / divergent-marker / truncated-text refusals; in-process multimodal reuse observed at 2668 tokens |

Two adaptations were needed beyond the patches. The #1212 fixture predates the local
EOS commitment in Qwen tool-visible keys (#1169), so its expected visible suffix
now carries `<|im_end|>`; and it needed stubs for `ds4_token_bytes`,
`ds4_tokens_append` and `ds4_session_payload_bytes` after #1219 and #1200 to link
the real kvstore. A fifth, test-only commit (`7ffccbb`) restores the kvstore
near-tail fixture for the same reason: it compiles the real `ds4_kvstore.c`, which
after the tokenizer change renders through `ds4_token_bytes` and appends spans in
bulk.

What the #1221 live gate cannot show: disk-text loads are skipped for multimodal
requests (`!multimodal` in the server's cache path), so a vision conversation
always rebuilds after a restart. The tier this PR revives is in-process only,
rescuing a live token-tier miss; the model-free probe tests are its real gate.

None of the four changes touches model arithmetic, and the numbers say so:
`ds4_test --local-golden-vectors` reports the same fingerprint before and after
(`top1 4371`, `top5 5/5`, `top20 18/20`, `top64 49/64`, `max_abs 4.25452`), and the
Qwen PLE gates still pass with exact chunk and decode logits for prefetch,
cancel/resume, read fallback and thread fallback. The live Qwen3.8 smoke (long
prompt, image, tool call, three turns) reused 1590 then 1742 cached tokens with
image fingerprints matching.

### Rejected after measurement

| PR | Decision | Measurement |
| --- | --- | --- |
| [#1244](https://github.com/antirez/ds4/pull/1244) `@autoreleasepool` in Metal tensor I/O | Rejected for this baseline | 20 `/ctx 65536` cycles in one CLI process: RSS plateaus at 31–33 GiB and drifts down, −21 MiB/s over the last 178 s. No leak reproduces on the Qwen3.8 Metal path, so the patch was not applied. The PR's own evidence is GLM 5.3 and V4.1; it stays worth taking upstream where that leak is measured. |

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
| [#1238](https://github.com/antirez/ds4/pull/1238) Qwen Metal decode bundle | paradise-runner | +10–17% decode (Q2), bit-exact | Rejected | Reviewed. Its PLE n-gram overlap is the same idea as #1154, which is already local; author's own sweep shows prefill −4…−7% above 14k; Q4 unmeasured. No part is unclaimed on our baseline. |
| [#1241](https://github.com/antirez/ds4/pull/1241) ragged prefill tail batching | emilianbold | +7–14% prefill t/s (M5 Max) | Deferred | Reviewed. Real gain, but it changes compressed-KV arithmetic for ragged tails: greedy flips on 2 of 5 test prompts. Needs the long-context and tool-call quality gates before it can be called "no quality compromise". V4 compressor path, not Qwen. |
| [#1204](https://github.com/antirez/ds4/pull/1204) V4.1 shared-experts fusion (Metal) | yijunyu | 3.2 ms → 2.1 ms per 40 layers in kernel timing (≈1 ms/token) | Recommend | Reviewed. Fused gate/up/SwiGLU keeps the A/BF16 rounding points and is bit-exact against the unfused sequence; `DS4_METAL_DISABLE_V41_SHARED_FUSION` is a diagnostic switch, not a semantic variant. Decode-only; author could not measure end-to-end on resident hardware. Not measurable locally: no resident V4.1 GGUF. |
| [#1236](https://github.com/antirez/ds4/pull/1236) V4.1 SSD medium appends in one sweep | nomishbhardwaj | Prefill 33 s → 16–24 s on streamed appends | Recommend | Reviewed. Same 2048-row arithmetic partitions, only one expert sweep; M5 Max state-equality runs across 127…49153-token appends. Directly affects the SSD-streaming path this repo treats as a first-class target. Verification needs the V4.1 IQ2_XXS SSD model, which is not on this machine. |
| [#1216](https://github.com/antirez/ds4/pull/1216) kvstore longest-prefix in one pass | emilianbold | Lookup cost no longer scales with entries × prompt bytes | Adopted `68bd18a` | Applied; server suite green; live restart reuse 556 cached / 21 evaluated. See §1b. |
| [#1219](https://github.com/antirez/ds4/pull/1219) linear BPE tokenizer/detokenizer | emilianbold | Tokenization 3–11 MB/s → 15–53 MB/s; unbroken runs 1.4 s → 1 ms | Adopted `fdcf010` | Applied; parity against the verbatim old implementation on the Qwen vocab; 106k-token transcript at 63.4 MB/s. See §1b. |
| [#1234](https://github.com/antirez/ds4/pull/1234) exact divisions in V4.1 FP4 quantizer | nomishbhardwaj | Midpoint correctness | Out of scope | Exactness fix, no throughput claim; it makes rare one-ulp flips impossible rather than faster. Left to the upstream owner. |
| [#1213](https://github.com/antirez/ds4/pull/1213) headless GLM MTP catch-up | Flor1an-B | Drops one full MTP forward per discarded draft | Deferred | Reviewed. Saving is real for GLM exact MTP, but GLM is not in our working baseline, and the early return after the KV store needs proof that no skipped stage feeds live state. |
| [#1207](https://github.com/antirez/ds4/pull/1207) Qwen decode on DGX Spark | matrixfede | +40% decode, +5.7% on stock weights | Rejected | CUDA-only kernels, and the headline number needs grafted/re-quantized weights (`graft_shared`, `retype_dense --hc-q8/--head-gptq`). Re-quantizing hyper-connections and the head is a quality change, not an engine optimization. The Q8_0 split-K matvec idea remains a Metal candidate. |
| [#1184](https://github.com/antirez/ds4/pull/1184) measured Metal choices on M4 | jiiim | Qwen Q4 prefill +9.1%, decode +9.9% on M4 | Out of scope | Adds M4 to device gates that M3/M5 already take. Zero effect on this M5 Max baseline; same arithmetic, so worth merging upstream for M4 users. |
| [#1212](https://github.com/antirez/ds4/pull/1212) Qwen Chat disk keys for reasoning-echo histories | fitchmultz | Recovers reuse for reasoning-echo tool turns | Adopted `00f092e` | Hand-rebased onto the branch carrying #1206; fixture needed the local EOS spelling and three post-#1219 stubs. See §1b. |

### Qwen3.8 Flash Next applicability

Which of the surveyed PRs execute when this engine loads Qwen3.8 Flash Next on
Metal. Checked per hunk against the model's own graph, not inferred from the
PR title. Boundaries that settle most rows: `qwen4_graph_*` never calls the V4
compressor, Engram or the `ds41_*` shared-expert path; `metal/qwen4.metal`,
`ds4_gpu_qwen4_*`, the tokenizer, the kvstore and the server reuse tiers are
shared with Qwen.

| PR | Reaches Qwen3.8 FNX? | What it would mean here |
| --- | --- | --- |
| #1216 kvstore longest-prefix | **Yes** — shared `ds4_kvstore_find_text_prefix` | Cheaper disk-checkpoint lookup on the path #1200 uses. |
| #1219 linear BPE | **Yes** — shared tokenizer, four families | Long agent transcripts and base64 tool output stop paying a quadratic merge. |
| #1212 Qwen reasoning-echo disk keys | **Yes** — Qwen server keys | Restores reuse for reasoning-echo tool turns; same family as my #1206. |
| #1238 Qwen decode bundle | **Yes** — `metal/qwen4.metal`, `qwen4_*` graph | Rejected: duplicates my #1154 PLE overlap and regresses prefill above 14k. |
| #1184 M4 Metal choices | **Yes, M4 hardware only** | Qwen +9–10% there; no-op on this M5 Max. |
| #1207 Qwen on DGX Spark | Partly — loader only | `expert_used_count`/shared width from GGUF is backend-neutral, but stock Q4 is unaffected; the CUDA kernels and grafted weights stay out. |
| #1241 ragged prefill tails | No — V4 `compressor_prefill_*` | Qwen attention never enters the compressor graph. |
| #1204 V4.1 shared-expert fusion | No — `ds41_moe` and V4/GLM call sites | Not a Qwen kernel. |
| #1236 V4.1 SSD sweeps | No — `ds41_prefill_count` | V4.1 streaming only. |
| #1234 V4.1 FP4 exactness | No — `metal/dsv41.metal` | Qwen uses `qwen4.metal` kernels. |
| #1213 GLM MTP catch-up | No — `glm_graph_mtp_step` | GLM-only decode saving. |

Order for a Qwen3.8 Flash Next baseline was #1216, then #1219, then #1212
(coordinated with #1206), then #1221; all four are adopted (§1b). #1238 and #1184
stay declined or inapplicable for the reasons above.

Patch applicability to `local-changes` at `cea942a` (2026-10-23, `git apply
--check` of each PR diff): #1216, #1219, #1244 and #1221 apply cleanly. #1212's
`ds4_server.c` hunk applies cleanly too; only its `.gitignore` and `Makefile`
test wiring conflicts, so the production change rebases by hand in one place.

Two PRs classified in §4 as correctness still reach both Qwen serving modes and
matter for long sessions: **#1244** (`@autoreleasepool` around Metal tensor
reads/writes, shared runtime, fixes the `/ctx` leak) and **#1221**
(`REUSE_MEMORY_TEXT` was permanently dead once an image was live, so Qwen vision
conversations missed the tier meant to rescue BPE drift). Neither is a speed
change, so neither enters the prefill/decode queue.

Risk correction for #1221: this tier is **not** the same hazard class as the
tool-ID tier #1175 guards. `REUSE_MEMORY_TEXT` still requires
`live_text_pos == live_pos` and a byte comparison of the incoming text against
the text that produced the live KV; the PR keeps that comparison and only skips
one known expansion span per image, after the pre-existing
`ds4_session_vision_fingerprint_prefix_matches` gate has proven image identity.
Its failure mode is therefore under-reuse (falls through to a rebuild), not
wrong reuse. Review notes: the span table caps at 16 images, so conversations
with more images fall back instead of reusing, and that cap needs to agree with
#1245, which raises the request limit to 256.

Gates for #1221: unit-test the probe with a swapped image fingerprint, changed
image order, an extra image and a truncated live text — all must refuse reuse;
then one live A(images)→B→A with an edited parent, checking the server log for
the chosen tier and the evaluated-token count. Gate for #1244: our own RSS loop
(alternate prompt with `/ctx 65536`, and create + 2K prefill + free, ~20 cycles)
must flatten, because the PR's stated ARC mechanism does not obviously hold in
our tree's plain-`memcpy` helpers; if the leak does not reproduce here, drop it.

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
- Correctness that does reach Qwen3.8 Flash Next: #1221 (`REUSE_MEMORY_TEXT` dead for
  vision conversations — adopted `9807bd3`), #1244 (session leak on `/ctx` — measured,
  not reproducible here, rejected for this baseline), #1226 (invalid UTF-8 → U+FFFD in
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

- Re-check status at the start of each upstream-PR session; a PR that was
  "Recommend" may have merged, and a merged PR moves to "Adopted" without
  further work here.
- Keep one row per PR. Change the status and append the reason for a reversal
  instead of deleting history.
- Anything that shows a logits change, a re-quantization, a reduced cache
  guarantee or a greedy-continuation divergence is not "no quality compromise";
  it moves to Rejected or Deferred with the measurement cited.
- A PR whose idea is already in a local branch is Adopted even while the
  upstream PR stays open.
