# Qwen3.8 optimization plan execution — 9 October 2026

For the final branch audit and cumulative comparison including #1154, see
[accepted local improvements versus upstream](QWEN38_LOCAL_IMPROVEMENTS.md).

**All E0–E8 experiments are resolved.** Retain Q4 register reuse
([#1198](https://github.com/antirez/ds4/pull/1198)) and bounded Metal Responses
prompt checkpoints ([#1200](https://github.com/antirez/ds4/pull/1200)). Both are
imported into `local-changes` from their PR commits with `cherry-pick -x`.
E4 row caching and E5 count sorting were rejected; E5 scratch reuse, E6 GDN
staging/default tuning and E8 exact decode ports are held for the documented
missing evidence or numerical issue. No donor numerical variant was imported.

The E7 balanced block reduced a long A→B→A workflow 99.664→62.872s (36.92%)
including extra save costs; A-return fell 38.404→0.976s. It adds approximately
1GiB of checkpoint data in this fixture. This is reuse/replay improvement,
not raw prefill throughput. See the [E7 report](QWEN38_CHECKPOINT_E7.md) for
exact gates, write costs, scope and provenance. The [E6](QWEN38_GDN_E6.md) and
[E8](QWEN38_DECODE_MTP_E8.md) reports distinguish diagnostic signals from
qualified gains. Normal managed server restored, HTTP 200, PID 84459.

Executed the first optimization round from the [plan](QWEN38_PREFILL_OPTIMIZATION_PLAN.md).
**Keep Q4_K register reuse only.** It improves warmed fresh 16K prefill by **2.38%** on the standard text fixture and **2.27%** on actual C source. MXFP4 packed loads, small expert tails and deferred HC writes did not demonstrate a consistent gain and were not integrated. Cache policy, quantization, dispatch geometry, checkpoint format and chosen non-exact MTP behavior remain unchanged.

Final integrated `make`, `make test`, full Qwen kernel suite, exact release-fixture byte comparison and ordinary/MTP vision tests **passed**. The focused optimization is published in [PR #1198](https://github.com/antirez/ds4/pull/1198) and imported into `local-changes` with recorded PR provenance. The actual rebuilt project smoke delivered 1576.03 tok/s fresh 16K and 52.60 tok/s ordinary decode, with the baseline full-frontier hash; this single run is a health/speed check, not the paired gain estimate.

**Subsequent E4 round completed:** reject the always-on BF16 prompt-row cache.
It improved warmed repeated-history prefill (+4.90% prose, +3.04% code, +2.75%
synthetic agent), but lazy first use lost 3.25%, and initializing pages at startup
did not establish a reliable cure (−2.31%, mixed blocks). All measured frontiers
match; detailed state/lifecycle qualification also passed for the first
prompt-only candidate. No E4 inference change or PR was made. The baseline
managed server was restored, `/v1/models` HTTP 200, PID71149. See the self-contained
[E4 report and tested experimental patches](QWEN38_PLE_CACHE_E4.md).

**Subsequent E5 round completed:** expert-count attribution and captured-count
GPU replay passed exactness but rejected stable count sorting for reproducible
performance losses. Scratch reuse remains a source audit. No E5 inference patch
or PR was made. The unchanged managed server was restored, `/v1/models` HTTP 200,
PID74755. See the [E5 report](QWEN38_EXPERT_SCHEDULING_E5.md). The subsequent
[E6 report](QWEN38_GDN_E6.md) resolves targeted GDN attribution and NSG tuning:
64 whole-model frontiers were byte-identical, but the modest/inconsistent
window gains do not justify changing the default. Shared-head staging is on
hold pending physical stall evidence.

## PR provenance

[PR #1198](https://github.com/antirez/ds4/pull/1198) contains commit `401855a36ab966e73fad5b7b7328bcb6e3221aff` on `mvdbos:qwen38-q4-register-reuse`, based on upstream `fc80bd695da76ee14bcb86820bf900a5cdfda806`. It contains only the shader change, focused kernel fixture and `docs/QWEN38_Q4_REGISTER_REUSE.md` with per-run measurements and reproduction instructions. The shader and test are byte-identical to the validated local candidate; the upstream baseline shader/test/Metal host are byte-identical to the campaign baseline. A fresh build of the isolated PR checkout passed; the full model campaign was not rerun on the complete upstream host. No inference was run while packaging the PR.

At the user's choice, only the PR commit was imported into `local-changes` using `cherry-pick -x`, producing local commit `257e18c80624abdf2d672ffec881f558dd35f509`. Its message records the original PR commit `401855a36ab966e73fad5b7b7328bcb6e3221aff`. Stable patch IDs match, and all three imported files are byte-identical to the PR. This is a provenance-linked import, not a merge of PR ancestry: the nine newer upstream commits on the PR's base were not imported. The prior byte-identical working-tree shader/test edits were backed up and reconciled, so those files now have no uncommitted duplicate patch. All pre-existing files were hash-verified unchanged before this report update. The broader plan, API fixture, other local patches and user-owned DOCX remain outside the optimization commit. No upstream PR merge was performed.

PR #1200 is based on upstream fc80bd and contains commit d18057e. Its import
cbf386c records that original SHA. Every added/removed line in all seven files
matches; local build/ignore entries were preserved during conflict resolution,
and all production source/test pins match the qualified release. No upstream
merge or sync occurred. Its description is self-contained and both focused
portable and model-backed regressions are checked in.

## Baseline and experimental control

The starting source was `b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c`, actual branch `local-changes`. No upstream sync, rebase, branch switch, commit or model conversion. This is a rebuilt patched-source baseline, not an assertion that the previously deployed executable was that exact build. User-authored [#1154](https://github.com/antirez/ds4/pull/1154) and existing tool/history fixes are baseline throughout.

Resident Q4_K gate/up, MXFP4 routed down, original disk-backed BF16 PLE, M5 Max 128 GiB, native context 262144, chunk 8192, warm weights and batching off. Production MTP remains opportunistic/non-exact at nonzero temperature. The production KV budget and requested continued interval 10000/effective 10240 were not changed. Temporary server fixtures use isolated KV/run/log directories.

All GPU/model/server runs were centrally scheduled, sequential and exclusive. Subagents used Sol 6.1 High for kernel/cache correctness review and Medium for benchmark tooling/statistics; they performed source work and CPU checks only. Server lifecycle used the PID-backed managed scripts.

Historical verified model SHA256: `680944460a8cbe93ba8b6d7b6107213ffb7e22320bd913000e563ca0a0f25a8a`. It was not recomputed; matching size 177280286720, inode 33203599 and mtime 1789487925226815863 were recorded. Each source comparison records binary, fixture, shader and model identities.

Evidence root: [`speed-bench/results/2026-10-09-qwen38-campaign/`](../speed-bench/results/2026-10-09-qwen38-campaign/), ignored by Git. Original command/manifest paths under `work/qwen38-campaign` remain historical records after relocation. Regenerate diagnostic binaries against the desired checkout instead of relying on an old absolute Makefile path.

## Keep/reject decisions

| Experiment | New evidence | Decision |
| --- | --- | --- |
| E0 current control | Fresh 16K1561.06 tok/s;128K1448.86 tok/s;512-token append at 128K904.23 tok/s. | Current anchors, not paired improvement estimates. |
| E1 normal agent reuse | Eleven sampled Responses requests with 8 GiB cache pass A/B switching, restart and edited-history continuation. Returns recover 16K checkpoints. | Preserve cache policy. |
| E1 tight budget | At 1 GiB, approximately 606–675 MiB snapshots cannot coexist. B cold saving evicts parked A before A returns. | Capacity churn, not the incoming-file victim required to reproduce #1170. No blanket fork-healing patch. |
| E2a Q4 reuse |16 fully warmed runs/four balanced blocks: **+2.38%**, conditional 95% block-bootstrap **+2.17…+2.66%**. Eight code runs/two blocks: **+2.27%**, range **+2.15…+2.40%**. | **Integrated.** All blocks favor Q4 on both corpora. |
| E2b MX packed loads | Exact synthetic edge/core outputs and model frontier. Eight cold-process runs:+0.25%; block range−0.20…+0.70%. | Reject for lack of demonstrated speed benefit. |
| E2c 8/16 expert tails | Specialized and generic old/new/old exact kernel oracles pass. Eight warmed 512-token append runs: aggregate+0.34%; block gains+1.29%,−0.59%. | Reject; block signs disagree. |
| E3 deferred HC writes | Exact mixer/MoE boundary oracle through 8192 rows under Metal validation. Eight warmed model frontiers exact. Aggregate−1.50%; blocks−3.44%,+0.52%. | Reject; no consistent benefit. Full lifecycle promotion tests not needed for this rejected candidate. |

The adopted idea comes from StarForge's [08ea4d7](https://github.com/Chida82/sf-q3-8flash/commit/08ea4d7eb2e780e2d31690766600880e8dea8718); it does not import the donor's combined patch or count #1154 again. E3 is a reviewed Metal-only adaptation of [DS4 #1150](https://github.com/antirez/ds4/pull/1150), with device fencing and error propagation corrected before testing. Its patch remains archived for review, not in the release path. [Strata](https://github.com/Niko1221/Strata) supplies transferable profiling/cache/lifetime ideas; no CUDA/HIP scheduling or numerical reformulation was copied into production.

Ordinary decode changes−0.061% on the main warmed fixture (conditional range−0.394…+0.273%) and−0.622% on code. No repeated>2% decode regression was found. These are ordinary decode measurements; the sampled MTP fixture is a lifecycle smoke, not a paired MTP throughput claim.

### Timing limits

Weight warming does not remove first-use specialized Metal pipeline compilation. Initial cold-process Q4 observations gave+2.64% but are kept separate. A diagnostic copy warms a disposable complete prefill/decode session, frees it and measures fresh KV on the same engine/source. Acceptance uses this fully warmed executable without stage synchronization, state dumps or profiling.

Four balanced ABBA/BAAB blocks yield a conditional empirical interval, not universal host uncertainty. Warmed same-source A/A produced a false−1.83% difference in one block; no interval can be estimated from it. Main A/B prefill durations also drifted approximately 6–7% first-to-last within each arm. All four balanced Q4 blocks and both independent code blocks still favored Q4. See [statistics and raw durations](../speed-bench/results/2026-10-09-qwen38-campaign/campaign-statistics.md). Do not pool cold/warm data, equate this interval with all thermal/scheduling noise, or extrapolate a 2.38% gain to every context length.

The older E0 long run exceeded its default 1 GiB snapshot cap and performed an untimed 128K replay between generation and append. Later near-native guards used zero generation and retained live prefixes, avoiding that extra work and any forced large snapshot allocation.

## Exactness and lifecycle evidence

- **Changed-kernel oracle:** frozen old/new shaders produce 87, 492, 020 directly compared bytes across gate/up and down, Q4/Q4, Q4/MX, MX/MX and IQ2/Q2; K512/2560, levels 0–6, shuffled routes, empty/full/partial experts, finite nonzero outputs, untouched slots and write guards. Final release fixture must reproduce this same dump.
- **Full frontier logits:** all 24 warmed model timing runs match their respective corpus's entire 248320-float vocabulary row. Initial cold comparisons also match.
- **Persisted state and decode:** at 16384 and 16896, payloads 635258972 and 651391068 bytes match completely across sources. Save→load→resave is exact. All 128 ordinary decode vocabulary rows, token IDs and positions match. Payloads contain active KV/indexer/block caches, GDN recurrent/convolution state, PLE histories, tokens, positions and logits. This covers serialized restore state, not every ephemeral MTP verifier/scratch buffer.
- **Near native limit:** exact full logits at 131072, 245760 and 246272, including a final 512-token retained append. One sequential process per source; no long-context decode or statistical speed claim from these guards. Raw baseline/candidate rates are 1508.90/1523.31 for initial 128K, 1385.09/1404.30 for 114688-token append, and 894.52/904.45 for the final 512. These single observations are contextual evidence only.
- **PLE lifecycle:** existing real-model 256-row oracle passes exact callback frontiers and next decode across prefetch rollback, normal prefetch, cancellation/resume, failed background read and thread-creation fallback.
- **Checkpoint/MTP:** prefill-checkpoint, restore-reuse, snapshot and rewind tests pass with MTP enabled and exact sampling disabled. The 2444-token code snapshot runs 16 speculative cycles (eight single/eight double), 24 tokens, exact payload roundtrip and restored continuation. Some existing lifecycle comparisons use top-eight tolerances; they supplement the stronger full-state/row oracle above.
- **Sampled API/MTP:** the integrated-candidate managed fixture completes 11 sequential tool/history/restart/edit requests, temperature 0.6, no findings, **102 verify cycles/94 drafts accepted**. Existing non-exact MTP policy is exercised, not converted into distribution-exact sampling.
- **Collateral SSD:** synthetic Metal Q4 resident-versus-streamed expert comparisons pass, including bounded views and eviction. Qwen SSD/distributed inference is explicitly rejected by existing admission checks, so this is collateral library coverage, not Qwen SSD inference. CUDA sources are untouched; no external CUDA/distributed run is claimed.

The synthetic API sequence is bounded and does not replace a multi-hour real agent soak. Vision tests check completion/error behavior, not image-answer quality. Finite kernel fixtures are not an exhaustive proof for all possible bit patterns.

## Further work: evidence gates, not unmeasured ports

**E4:** ordinary native traces show 28 background reads per source taking approximately 22s of worker service, but total exposed joins only 0.348 ms baseline/0.299 ms Q4. Max join 0.063 ms/0.018 ms; reads are hidden by #1154. Never add those 22s to consumer wall time.

Separate synchronized code diagnostics find host stage 529.684 ms at the first 8192 tokens, 18.576 ms at the prefetched second chunk and 10.898 ms for a 512-token append. Host staging includes PLE, embedding, positioning, transfer and worker launch. Eliminating *all* host staging would bound this diagnostic fresh 16K gain at 5.44% and short-append gain at 2.01%; a BF16 row cache removes only part. These are optimistic diagnostic bounds, not forecasts. The subsequent [E4 experiment](QWEN38_PLE_CACHE_E4.md) added row attribution, model/thread/error tests and isolated raw-BF16 caches. Repeated-history gains did not pass first-use acceptance, so both default initialization policies were rejected. Experimental source/tests are retained; no RAM row cache was integrated. Physical SSD reads remain distinct from syscall traffic, and page-fault causation is unproven. Keep the existing representation and overlap; no lower-precision PLE port.

**E5:** [expert scheduling and scratch report](QWEN38_EXPERT_SCHEDULING_E5.md). Four exclusive profiles produced 1,632 valid layer/chunk count records; all 16 complete vocabulary frontiers matched the original control exactly. Real hot experts justified a captured-count GPU replay, but both stable count orders lost roughly 3–7% on medium appends and high-skew full prose, in both run orders. All 72 replay arms passed full mid/partial-output and guard checks; candidate map checks also passed. Reject this scheduling variant; no inference patch or PR was made. Four plausible scratch aliases could save 784 MiB at chunk 8192, but this remains a source-level bound with no measured saving or qualification. Existing arena/blk reuse is baseline.

**E6:** [targeted attribution and NSG report](QWEN38_GDN_E6.md). Synchronized
scan attribution, 64 synthetic nonzero-state arms and 64 whole-model frontier
checks passed. NSG2 improved the isolated 8192-row scan by roughly 7–9%, but
whole-model gains were only about 0.6–0.9% across code/agent/prose campaigns;
fresh and individual append windows were mixed. Keep the default. Physical
shared-head load stalls remain unproven, so no staged-q/k kernel was written.
Strata WY/reduction/precision changes remain separate numerical tradeoffs.

**E7:** [long-history checkpoint report](QWEN38_CHECKPOINT_E7.md). A new long
sampled fixture reproduced57K replay with zero continued saves and no capacity
eviction; its actual off-grid frontier cannot reach periodic multiples via8K
chunks. A completed-prompt checkpoint reduced the first candidate return to 40
replayed tokens. Full16K/128K payload/logit/appends were byte-exact, and restart,
branch, cancellation and copied partial-file recovery gates passed. The flag-free Metal policy is
retained as PR #1200 (local import cbf386c). Final local/upstream builds, portable/store
and frontend checks, CPU compilation, strengthened full restored-payload model
oracles and API recovery gates passed. Extra staging/save cost and bounded file
volume are included in workflow acceptance.

**E8:** [decode/MTP report](QWEN38_DECODE_MTP_E8.md). Greedy ordinary/verifier
full-row differences are present in the original baseline before the first
120th-token mismatch. Keep this numerical issue separate from the chosen
non-exact sampling policy. Four default sampled diagnostic captures cover
code/agent/prose16K and code128K; acceptance varies by fixture and the agent
sample stops early. CPU embedding gathering is negligible, and major donor
batching/argmax/swap mechanisms are already present. Hold additional exact
ports and retain current MTP policy. No inference patch or new decode gain is
claimed.

## Reproduction, source and rollback

`metal/qwen4.metal` adds a small next-step raw loader and changes two lookahead sites. Q4_K retains its header for eight 32-value groups and quant words for each low/high-nibble pair. Initial loads, dequantization, summation, expert ordering, barriers and dispatch geometry are unchanged; other types delegate to the old loader. No new buffer, public API, semantic flag or checkpoint field.

Focused new fixture:

```sh
make tests/test_qwen4_kernels
DS4_TEST_QWEN4_RAW16_ONLY=1 DS4_TEST_QWEN4_RAW16_DUMP=/tmp/candidate.raw ./tests/test_qwen4_kernels
# Repeat in a separate process with frozen baseline shader, then byte-compare.
```

Evidence contains `q4-release.patch`, independent reviews, frozen shaders, generator scripts for warmed/state/profile binaries, exact comparison scripts, full manifests, CSV/logs, rejected independent patches and managed fixture outputs. Recreate binaries against the selected checkout with the generator instructions; one huge process at a time. The standalone managed `tests/test_server_agent_switch.py` records sampled reuse and actual MTP cycle evidence. Its 8 GiB default is an isolated test budget, not a production setting.

A separate existing masked-row issue is documented: old 64/32 templates can form inactive weight-row addresses past a 65-row logical tensor. Output sentinels prove writes, not absence of such reads. Q4 reuse preserves/subsets those original addresses, and deployed dimensions are 64-row multiples. No untested bounds repair is stacked in this speed patch.

Rollback: stop the managed server, revert local optimization commit `257e18c80624abdf2d672ffec881f558dd35f509`, rebuild as needed and start the normal managed launcher. Preserve the other uncommitted work before reverting. The standalone API test can remain. PR provenance is recorded above.

At the end of E0–E3, the normal PID-managed Qwen server was restored and `/v1/models` returned HTTP 200 (historical PID54952), with native 262144 context, 32768 completion ceiling,256000MiB production cache, MTP on, batching off and continued interval 10000. That historical restoration used a persistent terminal session from the managed launcher; E4 subsequently stopped it for exclusive experiments and restored the baseline as PID71149. The usual stop script controls the latest server. Experimental worktrees were archived recoverably after their patches, binaries and evidence were retained.
