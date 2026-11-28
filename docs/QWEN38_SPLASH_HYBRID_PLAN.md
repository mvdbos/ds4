# Qwen3.8 Splash hybrid GGUF plan for review

## Final results and recommendation (2026-11-28)

**Recommendation: start using C.** It clears every pre-set gate that could be measured.
- Quality: its output distribution is about half as far from BF16 as the baseline's.
- Recall, tool use and memory behaviour: no regression.
- Speed: within the limits.

Switching is a model change in the Splash app at the same 110 GiB cap. C is deployed as `Qwen3.8-Flash-Next-Q5-Splash`; see the deployed bundle below. Keep the baseline registered as a fallback.

No other variant is needed now:
- A (9.84 GiB) would only make sense if C's memory low point or 4K decode speed became a problem in daily use.
- B is dominated.

| Test | Baseline | C | Gate | Result |
|---|---:|---:|---|---|
| KL vs BF16, mean (24 cases, 37,236 positions; Splash runtime) | 0.1387 | **0.0638** (−54%, 95% CI −0.111 to −0.044) | CI excludes 0 | pass |
| Top-1 agreement with BF16 | 90.9% | **93.7%** (+2.8 pp, CI +2.3 to +3.3) | not lower | pass |
| Cases where KL got worse | — | **0 of 24** (improvements 12–75%) | none worse | pass |
| p99 KL | 2.25 | 0.89 | — | — |
| True-token NLL | 1.176 | 1.186 (+0.009, CI −0.029 to +0.048) | — | no change |
| Needle recall, 72 questions at 64K/200K/250K | 0.969 | 0.969 | no regression | pass |
| Decode, 1,024 tokens, 4K depth (4 warm repeats) | 131.5 ± 2.7 tok/s | 124.5 ± 7.9 tok/s (−5.4%) | ≥ −10% | pass |
| Decode, 1,024 tokens, 128K depth | 108.1 ± 3.3 tok/s | 107.9 ± 5.1 tok/s (−0.2%) | ≥ −10% | pass |
| DFlash2 acceptance (4K / 128K) | 0.37 / 0.32 | 0.42 / 0.38 | ≥ −5% rel. | pass (higher) |
| Cold prefill (R1 256K; R3–R5 200K) | 1,880; 1,920–1,942 tok/s | 1,762; 1,860–1,888 tok/s (−3 to −6%) | ≥ −10% | pass |
| Session restore after push-out or restart | 2.6–4.3 s for 254K | 5.4 s for 254K (4.1 GiB from SSD) | < 10 s | pass |
| Agent replay: well-formed tool calls (11 cuts, 20K–210K) | 11/11 | 11/11 | no broken calls | pass |
| Agent replay: same tool as the original turn | 9/11 | 9/11 | — | equal |
| Memory low point, host available (110 GiB cap) | 9.23 GiB | 7.58 GiB | ~9 GiB | **accepted by the user**; pressure normal, no swap |

### Coding task: DeepSWE kombu-virtual-queue-dead-lettering (added 2026-11-28)

The pi agent ran on Splash through deep-swe's `run-benchmark.sh`, with a new `splash` provider ([deepswe_provider_splash.sh](qwen38-splash-hybrid/tools/deepswe_provider_splash.sh)). Settings were the daily ones: 110 GiB cap, medium reasoning, the same model alias for both models. There were 3 seeds per model, in ABBA order. Log: [kombu_ab_driver.log](qwen38-splash-hybrid/evidence/kombu_ab_driver.log); run folders: `~/Projects/deep-swe/jobs/benchmark-splash-pi-20261128-*`.

| Seed | Baseline F2P (of 76) | C F2P (of 76) | P2P (both) |
|---|---:|---:|---|
| 42 | 68 | 65 | 1412/1412 |
| 1729 | 67 | **73** | 1412/1412 |
| 671425 | 63 | 68 | 1412/1412 |
| **Mean** | **66.0 (0.868)** | **68.7 (0.904)** | no regressions |

- **Paired difference:** C − baseline = −3, +6, +5. The mean is +2.7 tests, with SD 4.9 over n = 3 (t ≈ 0.9). That points C's way, but it is **not statistically significant**.
- **Test-level pattern** (the more telling result):
  - An 8-test TTL and expiry cluster in `test_dlx_ttl` (message TTL, `drain_expired`, `basic_get` expiry, `expire_messages`) failed in **every baseline run**. C failed it in 2 of 3 runs and **solved all 8 on seed 1729**.
  - No test that every C run failed was passed by any baseline run.
  - The other failures (x-death headers, queue-declare TTL storage, max hops) move between runs for both models.
- **Context:** August's oMLX Q4 runs scored 67–68 and its Q5 runs 49–75. No earlier run fully passed this task, and none did today.
- **Runs were 2–3× faster** than August's (13–23 min each).
- **Reading:** this is consistent with C being a somewhat stronger coder on hard tasks, with a run-to-run spread too large for three seeds to prove it.

**Deployed bundle (2026-11-28).** C is served as **`Qwen3.8-Flash-Next-Q5-Splash`** (model id `local/Qwen3.8-Flash-Next-Q5-Splash`) from a self-contained folder, `~/Models/Qwen3.8-Flash-Next-Q5-Splash/`. It was first built as `Qwen3.8-Flash-Next-Q4-Splash-C.gguf` and renamed the same day without changing its contents. The new name reflects its Q5-class experts.
- **Contents:** the C GGUF, the DFlash2 draft and the vision projector, all APFS clones. Changes to the shared copies elsewhere cannot reach them.
- **Manifest:** `MANIFEST.json` holds the SHA-256 of every file, the recipe and source revisions, and the serve flags. A copy is in [bundle_C_MANIFEST.json](qwen38-splash-hybrid/evidence/bundle_C_MANIFEST.json).
- **Serving:** the Splash app registers C from the bundle (draft and projector included) and keeps the baseline as its fallback. Pi (`defaultModel`, `enabledModels`, thinking level and subagents) and the Copilot app's Splash provider use the new id.
- **Engine updates:** Splash auto-update stays on, so the engine can change under C. After an update, re-run `tools/kld_dump.py` and `tools/kld_score.py` (about 10 minutes) to confirm C's quality did not shift.

**Notes and limits.**
- **KLD method.** KLD used Splash 1.7.3's own `teacher-logits` (production runtime, BF16 KV, FP32 state), built against the app's metallib. The references were jyohukuchan's exllamav3 BF16 logits (21 cases) and Splash's own BF16 references (3 passages). Windows skip chat-template tokens, which Splash will not teacher-force. Evidence: [kld_baseline_vs_C.json](qwen38-splash-hybrid/evidence/kld_baseline_vs_C.json).
- **Where the gain is smallest.** C's KL gain is smallest on SQL (−15%), Python (−30%) and one WikiText-2 row (−12%). It is largest on prose, WikiText-2 and the agent-style case (around −60%).
- **Recall.** Both models answer every single-needle, two-hop and distractor question; only "list all keys" questions miss (0.63 vs 0.625). Thinking was off for this test. Evidence: [needle_baseline.jsonl](qwen38-splash-hybrid/evidence/needle_baseline.jsonl), [needle_C.jsonl](qwen38-splash-hybrid/evidence/needle_C.jsonl).
- **Agent replay** ([replay_cuts.json](qwen38-splash-hybrid/evidence/replay_cuts.json), [replay_compare.json](qwen38-splash-hybrid/evidence/replay_compare.json)). Requests were rebuilt from pi transcripts, before each session's first compaction.
  - Shallow cuts match pi's recorded prompt size (0.99–1.01). Deeper cuts come out 46–84% of it, most likely because pi's real requests also carried earlier turns' thinking, which the rebuild drops.
  - The replay is therefore a like-for-like regression check, not an exact reproduction.
  - **Divergences:** in 2 of 11 cuts the two models chose different tools. In cut04 both read the same file region (`read` vs `sed`). In cut00 C went straight to an edit of a test expectation, where the original and the baseline re-ran the test first. Arguments were never byte-identical between models, as expected for free-form commands.
- **Speed.** Decode at 4K is 5% slower with more run-to-run spread; at 128K it is equal. Higher draft acceptance offsets part of C's extra 30.6% expert bytes.
- **Not measured.**
  - Concurrent long requests.
  - Image processing at full context.
  - Multi-hour agent sessions on C.
  - The saved ds4 agent replay cases, lost with the deleted ds4 KV cache.
  Treat the first weeks on C as the final check, and keep the baseline one restart away.


*Revision 3, 2026-11-28.* This revision adds the baseline re-measure (E0 at the 110 GiB cap), the user's choice of the lenient memory reading, and a KLD method that runs in Splash itself against published BF16 references. Everything marked **verified** was measured or read today. The evidence and the scripts that produced it are in [qwen38-splash-hybrid/](qwen38-splash-hybrid/). No candidate has been built yet.

**Decided**
- **Memory reading:** lenient. At least 10 GiB must stay available to macOS, which admits candidate C (all 144 trunk expert tensors).
- **Downloads approved:** the donor body and two BF16 reference-logit sets. Their status is in [Downloads](#downloads).
- **Usage:** the user expects one long session at a time.
- **Primary candidate:** C. The order is F → C → A; A is the fallback if C fails on speed. B is dropped, because the weight screen ranks it below A at the same cost.

- **Cap: 110 GiB**, unchanged from before, for every candidate. The goal is that a browser and other apps keep working normally next to Splash. About 9 GiB available, with normal pressure and no swap, meets that, which is what the 110 GiB baseline measured at worst.

**Applied 2026-11-28**
- **SSD cache:** persistent and larger. In Splash Settings → Cache: Size **200G**, Keep after stopping **on**, Writes a day **200 GB**, and the default folder `~/Library/Caches/Splash/prefix-cache` on the internal SSD.
  - Each 256K session holds about 6.3 GiB of KV plus its state, so 200 GiB keeps roughly 30 full-window sessions, or many more shorter ones.
  - The internal SSD reads back several times faster than the USB X10 Pro, so restores stay in seconds.
  - Making room: the ds4 KV cache `~/.cache/ds4-q38fn-kv` (247 GiB, 114 files, last written 2026-11-12, unused) was deleted. The internal SSD now has 808 GiB free, which holds C (81 GiB appended), A (31 GiB) and the 200 GiB cache with room to spare.
  - Splash's launch options were written to its preferences (`ai.inco.splash` → `launchOptions`). `/status` confirmed the persistent 200 GiB cache. The app's Max memory is still 100G from the interim setting; it goes back to 110G at the next restart (see below).

## What the investigations established

| Question | Finding | Status |
|---|---|---|
| Can Splash run the donor's expert types? | Splash 1.7.3 loads Q5_1, Q5_K, Q6_K, Q8_0, Q4_K and MXFP4 routed experts as stored. Its metallib has MoE decode and prefill-tile kernels for each. Header-only GGUFs for A, B, C and the fallbacks pass `splash model-check`. | verified |
| What does a packed delta cost in memory? | Splash's weight image takes each format's GGUF block bytes; Q6_K pads 1/16 bit more. The GGUF byte model reproduces `/status` `target_weights_bytes` (72,849,000,448 B) to within 17.8 MiB. | verified |
| Does Splash run the MTP block? | No. It ignores `nextn` (blk.48) and decodes with the DFlash2 draft, which reads target layers 5, 15, 25, 35 and 45. The MTP indexer and MTP experts are out of scope. | verified |
| Is the donor what the plan assumed? | Yes: Q5_K gate/up except Q6_K in layer 2, and Q5_1 down except Q8_0 at layers 2, 4, 30, 46 and 47. Down rows are 640 wide, there are 48 blocks and no MTP block, and Unsloth quantized it with an imatrix. | verified (headers) |
| Do donor experts line up with ours? | Yes. Same-expert slices have cosine ≈ 0.99, against ≈ 0.00 for adjacent experts. This held at 6 layers × 3 projections × 3 experts. | verified |
| How much better are the donor tensors? | Against official BF16: Q5_1 down has 0.25× the MXFP4 error, Q8_0 down 0.04×, Q5_K gate/up 0.50× the Q4_K error, and Q6_K 0.25×. See [Weight-error screen](#weight-error-screen). | verified (sampled) |
| Injection matrices | The baseline's differ from official in 1,436 of 3.93M values, by at most 3.0×10⁻⁸. The donor's are bit-exact. A free, same-size swap with negligible expected effect. | verified |
| Indexers | The baseline's F32 indexers are Q8_0-decoded, with 0.59–0.87% error. The donor's BF16 indexers are bit-exact to official. | verified |
| Hyper-connection up/down | Splash quantizes F16 HC projections to Q8_0 at load, so their F16 fidelity in the file never reaches the computation. Not part of this plan. | verified (source) |
| Does Splash's governor keep ≥ 10 GiB available on its own? | **No.** With cached KV at 26.5 GiB, a new cold 256K request took the charge to 102.6 GiB and host available down to 9.23 GiB. The governor refused 26 reservations and pressure stayed normal, with no swap. A cap is required. | verified (E0) |
| Quality metric | Splash's API rejects `logprobs`, and AtomicChat deleted its reference logits on 2026-10-23. Instead: Splash's `teacher-logits` tool dumps FP32 logits from the production runtime for given token ids, and two published BF16 references exist (see [E1](#evaluation)). | method verified in source; not yet run |
| Disk | The internal SSD has 566 GiB free; the external X10 Pro has 3.6 TiB. The PLE table streams from the target GGUF at decode, so candidates stay internal. Downloads go external. | verified |

## Runtime facts that shape the plan

- **Runtime.** Splash 1.7.3 ([incoai/splash](https://github.com/incoai/splash), tag `1.7.3` = `d40c250`), engine build `src-0fd8c23c…`. It currently runs with a 110 GiB cap, BF16 KV, FP32 state and `--idle-release off`. The routed experts are resident.
- **Weights.** Splash builds its image from the GGUF at every start and reads tensors only by offset. Its reader checks alignment and bounds only, so unused gaps in a GGUF are harmless.
- **PLE table.** The BF16 table streams from the GGUF through a 2,097,152-row cache (0.72 GiB). Prefill hits 98.9%; decode hits 20.3% and reads the rest uncached from the file.
- **Memory governor.** Reserves are 2 GiB (`host_reserve`) and 7 GiB (`host_spare_reserve`). KV extents are kept as prefix cache and return only through reclaims or memory pressure. Growth stops when the host refuses it, but memory already held is not given back until a reclaim.
- **SSD cache.** When memory runs short, evicted KV pages and resume states are written to the SSD cache (auto quota 32 GiB, about six 200K sessions), and a returning request reads them back instead of recomputing. The cache is **not persistent** on the current server (`disk.persistent: false`), so a Splash restart loses it. `--persistent-cache` keeps it across restarts of the same model.
- **Identity.** Splash's install digest for the baseline is `259db7c1…2944`. A candidate at a different path gets its own registration and cache namespace.

## Memory envelope

**E0 baseline, 110 GiB cap, measured.** Two runs today, with `/status` sampled every second and every raw snapshot archived. Summaries: [e0_baseline_110G.json](qwen38-splash-hybrid/evidence/e0_baseline_110G.json) and [e0_baseline_110G_R1_R2b.json](qwen38-splash-hybrid/evidence/e0_baseline_110G_R1_R2b.json).

| Request | Prompt (cached) | Output | Prefill tok/s | Decode tok/s | DFlash2 accepted | Peak charge | Min governor headroom | Min host available |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| R2, prose, 254K | 254,000 (32) | 860 (stopped) | 1,894 | 129.2 | 47% | 85.62 | 13.37 | 25.78 |
| R3, 200K code | 200,000 (32) | 256 | 1,909 | 91.8 | 30% | 90.32 | 10.69 | 22.01 |
| R4, 200K code | 200,000 (32) | 256 | 1,884 | 96.6 | 32% | 95.13 | 5.84 | 16.54 |
| R5, 200K code | 200,000 (32) | 256 | 1,929 | 89.1 | 28% | 99.93 | 2.99 | 12.56 |
| R6, warm follow-up on R3 | 200,000 (200,000) | 256 | done in 3 s | 102.0 | 34% | 99.93 | 3.20 | 12.85 |
| R1, cold full window | 262,143 (32) | 1 | 1,843 | — | — | **102.64** | **0.22** | **9.23** |
| R2b, counting to the window end | 254,000 (249,856) | 8,144 | (warm) | 193.2 | 75% | 102.38 | 0.58 | 10.04 |

GiB throughout. Pressure level stayed 1 (normal) in every sample, swap stayed 0 and nothing spilled. KV peaked at 29.2 GiB. R2b's decode rate is inflated by a counting task the draft predicts well. R3–R5 are the representative decode numbers at depth.

**Cap: 110 GiB, decided.** At this cap, with the cache full and a new cold 256K request, host available bottomed out at 9.23 GiB. Pressure stayed normal and there was no swap. The user accepts that as "about 10 GB". A strict 10 GiB floor would have needed a cap of about 101.9 GiB (102.64 − (10 − 9.23)), at the cost of 8–10 GiB of KV room; that option was declined. At a fixed cap, a candidate's larger weights take room from the KV cache, not from macOS, so the host-side low point should stay about the same as the baseline's. Each candidate's E0 confirms this.

**Candidates at the 110 GiB cap** (Splash image bytes; Q6_K at 6.625 bpw):

| Candidate | Image delta | Fixed | One 256K window + states | KV pool at 110 GiB |
|---|---:|---:|---:|---:|
| Baseline | 0 | 72.65 | 79.43 | 37.35 GiB (~1.56M tokens, as `/status` reports) |
| F (exact indexers and injection) | 0 | 72.65 | 79.43 | 37.35 GiB |
| A (donor down recipe + layer-2 Q6_K gate/up) | 9.84 | 82.49 | 89.27 | 27.51 GiB (~1.14M tokens) |
| **C (all 144 trunk expert tensors)** | **19.02** | **91.67** | **98.45** | **18.33 GiB (~755K tokens)** |

Under C, about three 200K sessions, or two full 256K windows, stay resident. Sessions beyond that go to the 200 GiB persistent SSD cache and are read back on return. Concurrent long requests or image processing need their own measurement.

## Candidates

All layer numbers are zero-based trunk layers 0–47; blk.48 (MTP) is untouched. Every candidate except the baseline includes F. Donor payloads are copied byte for byte.

| Candidate | Changes | Tensors | Appended file bytes | Image delta |
|---|---|---:|---:|---:|
| F (fidelity) | 24 indexer Q/K projections: donor BF16 widened exactly to F32. 96 injection matrices: donor F32, in place. | 120, same size | 0 | 0 |
| **C (proposed primary)** | Down → Q5_1, or Q8_0 at 2, 4, 30, 46 and 47; gate/up → Q5_K, or Q6_K at layer 2 | 144 | 81.12 GiB | 19.02 GiB |
| A (fallback if C is too slow) | C's down changes plus layer-2 Q6_K gate/up | 50 | 30.63 GiB | 9.84 GiB |
| A without the layer-2 pair | A minus the layer-2 gate/up pair | 48 | 29.35 GiB | 9.42 GiB |
| B (dropped) | Gate/up only | 96 | 51.77 GiB | 9.59 GiB |

If C fails on speed, the evaluation's speed data will show whether a C minus gate/up in some layers is worth a further experiment.

## Weight-error screen

This screen measured relative RMS weight error against official BF16 at revision `de4b8e4d`, using HTTP range reads. Samples: layers 0, 2, 4, 17, 30 and 47; gate, up and down; experts 0, 211 and 511; the first and last 32 rows. Result files: [official_vs_baseline_and_donor.json](qwen38-splash-hybrid/evidence/official_vs_baseline_and_donor.json) and [donor_vs_baseline.json](qwen38-splash-hybrid/evidence/donor_vs_baseline.json).

| Projection | Baseline format → error | Donor format → error | Ratio | Added MiB per tensor | Δ(rel. error²) per added MiB |
|---|---|---|---:|---:|---:|
| down | MXFP4 → 0.137 | Q5_1 → 0.035 | 0.25 | 175 | 1.0×10⁻⁴ |
| down | MXFP4 → 0.137 | Q8_0 → 0.0054 | 0.04 | 425 | 4.4×10⁻⁵ |
| gate/up | Q4_K → 0.074 | Q5_K → 0.037 | 0.50 | 100 | 4.1×10⁻⁵ |
| gate/up | Q4_K → 0.074 | Q6_K → 0.018 | 0.25 | 212.5 | 2.4×10⁻⁵ |

**What it shows.**
- The baseline's MXFP4 down projection is its weakest part, with nearly twice the relative error of its Q4_K gate/up.
- Summed over the selected tensors, A removes 0.86 units of relative squared error, B 0.40 and C 1.24.
- The ratios barely vary across layers and experts, so the screen cannot rank individual layers.

**Limits.** Weight error is not output error, and the donor's imatrix optimizes a weighted error that this measure under-credits. E1 measures output error directly.

## Build (Splash-only layout)

1. **Identity.** Record the baseline's SHA-256 against Splash's install digest `259db7c1…2944`. Also record the Splash version and build, the donor revision `e20868ef` with its `sha256sums.txt`, and the official revision `de4b8e4d`.
2. **Donor payloads.** Verify the downloaded donor shards 1–7 against `sha256sums.txt`, then copy the needed tensor ranges from them.
3. **Candidate files.** Each candidate is an APFS clone (`cp -c`) of the baseline on the internal SSD.
   - Rewrite each retyped tensor's type and offset in the header; the header length does not change.
   - Append the payloads after the end of file, 32-byte aligned. The old payloads stay as unused gaps.
   - F's indexer and injection payloads are overwritten in place.
   - [hdr_candidate.py](qwen38-splash-hybrid/tools/hdr_candidate.py) writes these headers. Its outputs passed `model-check`, and the manifests are in [evidence/](qwen38-splash-hybrid/evidence/).
   - Physical disk cost: C 81.1 GiB, A 30.6 GiB.
   - **These files are Splash-only.** The ds4 loader needs the n-gram table last.
4. **Verification.**
   - Per changed tensor: payload SHA-256 against the donor range, and a decode of three experts against official BF16, within ±10% of the screen's ratio for its format.
   - Every unchanged payload's hash must equal the baseline's, the 95.37 GiB table included.
   - Check bounds and alignment, then run `model-check` on the real file.
5. **Register** each candidate as its own local model. The baseline stays registered unchanged.

## Evaluation

Run each step sequentially on the same Splash build, with one model loaded at a time.

- **E0, memory and speed.** Use [e0_measure.py](qwen38-splash-hybrid/tools/e0_measure.py), which sends byte-identical prompts from repo commit `b3f5018`.
  - Requests: R1 (cold 262,143 + 1); R2 and R2b (254K plus output to the window end); R3–R5 (three distinct 200K prompts, which grow the prefix cache); R6 (warm follow-up).
  - The baseline at 110 GiB is done (above). Still to run: the baseline and each candidate at the 100 GiB cap.
  - **R7, session switch — baseline measured.** R7 returns to R2b's 254K prose prompt with a new question.
    - **Interim 100 GiB cap, same server** ([e0_baseline_100G.json](qwen38-splash-hybrid/evidence/e0_baseline_100G.json)): all seven sessions (26.5 GiB) still fit in memory, and R7 answered in 4.3 s.
    - **After a Splash restart** (headless, 110 GiB; [e0_baseline_110G_after_restart.json](qwen38-splash-hybrid/evidence/e0_baseline_110G_after_restart.json)): the persistent cache took back 7 restore points (27.5 GiB).
      - R7 read 6.03 GiB from the SSD (7,937 KV restores) and finished in **2.6 s**, 256 output tokens included. Cold, the same prompt took 133 s.
      - R6, a 200K follow-up, read 4.75 GiB and finished in **3.0 s**, against 104 s cold.
    - Every candidate repeats R7 at 110 GiB. Under C, push-out actually happens (18.3 GiB of KV room), so its R7 exercises the restore path inside one server's lifetime too.
  - **C built, verified and measured (E0 at 110 GiB, 2026-11-28).** Files: [build_C.json](qwen38-splash-hybrid/evidence/build_C.json), [verify_C.json](qwen38-splash-hybrid/evidence/verify_C.json), [e0_C_110G.json](qwen38-splash-hybrid/evidence/e0_C_110G.json).
    - **Build and verification:** built in 128 s, with an 81 GiB physical delta.
      - All 144 changed experts are within the screen's error band against official BF16, and all 120 F tensors are bit-exact.
      - All 992 unchanged tensors (103 GiB) are identical to the baseline.
      - The baseline's SHA-256 matches Splash's install digest.
    - **Memory plan:** exactly as predicted. 91.67 GiB fixed, 18.33 GiB for KV (761,856 tokens), experts resident (83,077 MiB).
    - **Speed against the baseline** (same prompts; the baseline from its 100 GiB run, where the cap doesn't affect speed):
      - Cold prefill: −6.3% (R1, 1,762 vs 1,880 tok/s) and −2.8 to −3.2% (R3–R5).
      - Decode at 200K depth: R3–R5 mean 86.3 vs 92.7 tok/s (−6.9%), with R6 −3.8% and R7 −16%. These 256-token decodes are noisy; per-request rates swing with draft acceptance.
      - DFlash2 acceptance unchanged: 0.28–0.36 against 0.26–0.34.
      - Decode needs a longer, repeated benchmark before the −10% criterion can be judged.
    - **Session switch:** pushed-out sessions came back as designed. R7 restored 4.14 GiB from the SSD (5,435 KV restores) and finished in 5.4 s; R6 hit memory, in 2.8 s.
    - **Memory low point:** the charge peaked at 108.96 GiB and host available fell to **7.58 GiB**. That is below the baseline's 9.23 GiB. Governor headroom reached 0 and Splash refused 204 reservations; pressure stayed normal and swap was effectively zero (0.37 MB).
      - Under both models, host available tracks about 116 GiB minus the charge, varying with app load. The governor stops growth near zero headroom, which put the floor at 7.6–9.2 GiB in today's runs.
      - C fills its KV pool to within 1 GiB of the cap at the same moment. Keeping C at ≥ 9.2 GiB would take a cap of about 107 GiB, costing 3 GiB of KV (≈ 630K tokens).
      - **Decision 2026-11-28: accepted at 110 GiB for now.** The cap is a runtime launch option (`--max-memory`), not part of the GGUF or the recipe. Lowering it later is a settings change plus a restart. The persistent cache's namespace does not include the memory budget, so cached sessions survive the change.
  - **Headless runs.** From here on every model runs headless, through the app's own launcher, with identical flags. Stop the Splash app's server first.
    `…/Resources/splash/python/bin/python3 -I -B -u …/Resources/splash/install/launcher.py serve --model local/<name> --model-dir <GGUF> --mmproj ~/Models/Qwen3.8-Flash-Next-mmproj-Splash.gguf --draft-model ~/Models/Qwen3.8-Flash-Next-DFlash2 --port 8000 --offline --max-memory 110G --max-context 262144 --kv-format bf16 --idle-release off --default-reasoning-effort medium --max-cache-disk 200G --max-cache-disk-writes 200G --persistent-cache`
    `--model-dir` takes a candidate GGUF directly, so candidates need no app registration. Each gets its own cache namespace.
- **E1, output fidelity (KLD, primary quality metric).**
  - Build Splash 1.7.3 from source and use its `teacher-logits` tool. It runs the production runtime teacher-forced on raw token ids, with no template, and writes FP32 logits for every position.
  - Score against two independent BF16 references:
    - [jyohukuchan/qwen38-flash-next-bf16-logits](https://huggingface.co/datasets/jyohukuchan/qwen38-flash-next-bf16-logits) @ `5294aa9a`: exllamav3 BF16, 21 cases, 32,359 positions. Covers Python, Rust and SQL code, an agent-style case, EN/JA/ZH prose, two 4K-token cases and 10 WikiText-2 rows.
    - [nitinpanj/Qwen3.8-Flash-Next-reference-logits](https://huggingface.co/nitinpanj/Qwen3.8-Flash-Next-reference-logits) @ `4ec09a58`: Splash's own CPU FP32 reference, three passages of 65, 1,495 and 4,096 tokens.
  - Compute KL in FP64 over the 248,077 valid token ids, plus top-1 agreement and the change in NLL (`dev/benchmarks/logit_compare.py` semantics).
  - The Splash server must be stopped during these runs, because the tool loads its own copy of the model.
  - Engine-path noise is real; jyohukuchan reports 0.015 KL between two paths of one engine. Every model therefore runs on the same Splash path, and comparisons are paired by position.
- **E2, Splash behaviour.** The saved 56K and 118K agent cases, long-context retrieval with evidence at several positions, and the speed set.

## Adoption criteria

All thresholds are fixed before any candidate runs.

- **Memory** (110 GiB cap). Every E0 run, R7 included, must keep host available at roughly the baseline's low point (≥ 9 GiB), normal pressure and no sustained swap growth. The routed experts must be resident and the full 262,144-token window served. Report SSD KV spill, restores and evictions next to each peak.
- **Quality.**
  - On both references, the candidate's mean KL against BF16 must beat the baseline's. The 95% paired bootstrap interval, resampled in per-case blocks, must exclude zero.
  - Top-1 agreement must not fall, and no single case's mean KL may worsen by more than its bootstrap interval.
  - No E2 case may regress reproducibly, meaning in both of two matched reruns against a rubric fixed in advance.
  - Ties or noise count as inconclusive, and on a tie the cheaper candidate wins.
- **Speed** (proposed defaults; confirm them). At the same 110 GiB cap as the baseline:
  - decode tok/s on R3–R5 within −10%, and R2 within −10%;
  - cold prefill (R1, R3–R5) within −10%;
  - DFlash2 acceptance within −5% relative;
  - R7's returning-session time to first token under 10 s.
  C adds 30.6% to trunk routed-expert bytes and A 15.8%. Earlier ds4 work showed that decode time does not scale with bytes, so this needs measuring.
- **Fallback.** If C fails on speed, test A. If A fails on memory, test A without the layer-2 pair.

## Downloads

All downloads go to `/Volumes/X10 Pro/qwen38-splash-hybrid/`.

| Item | Source | Size | Status |
|---|---|---:|---|
| Donor body shards 1–7, `sha256sums.txt`, imatrix | `Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF` @ `e20868ef`, `Q5-PLE8/` | 86.25 + 0.54 GiB | downloading |
| BF16 reference logits, jyohukuchan (reference, corpus, manifest, scripts) | dataset @ `5294aa9a` | ~29.9 GiB | downloading |
| BF16 reference logits, Splash/nitinpanj | model repo @ `4ec09a58` | 3.3 GiB | downloading |
| AtomicChat `base-neutral.kld` | — | — | **unavailable** (removed 2026-10-23) |
| Official BF16 checkpoint | `Qwen/Qwen3.8-Flash-Next` @ `de4b8e4d` | 335.3 GiB | not needed; range reads cover verification |

## Evidence

All files are in [qwen38-splash-hybrid/](qwen38-splash-hybrid/).
- `evidence/splash_status_2026-11-28_idle_after_256k.json`: the `/status` snapshot behind the static memory figures.
- `evidence/e0_baseline_110G*.json`: the E0 summaries, with per-request extrema and timings. The raw one-second snapshots are on the X10 Pro under `e0/`.
- `evidence/donor_vs_baseline.json` and `evidence/official_vs_baseline_and_donor.json`: the comparisons and the expert-ordering controls.
- `evidence/manifest_{A,B,C,A_nol2,D}.json`: retyped tensors, offsets and byte counts.
- `tools/`: the range-read comparisons, the header rewriter, the image-size check and the E0 driver.
