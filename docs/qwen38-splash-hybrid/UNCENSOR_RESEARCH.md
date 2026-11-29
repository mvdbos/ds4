# An abliterated variant of Qwen3.8-Flash-Next-Q5-Splash: research and proposed plan

## Results of the overnight build and evaluation (2026-11-28/29)

**Recommendation: U1b**, deployed as **`~/Models/Qwen3.8-Flash-Next-Q5-Splash-Uncensored`** (renamed from `…-U1b` on 2026-11-29; contents unchanged). It is AtomicChat's published refusal direction (layer 34, English) projected out of all 146 residual writers at strength **s = 1.0**, a plain projection instead of AtomicChat's 1.25.
- **Build:** an APFS clone of Q5, with every edited tensor re-quantized **once from official BF16**: Q5_1/Q8_0 experts with Unsloth's imatrix, Q8_0 writers, BF16 embedding. The pipeline is proven byte-exact on the unedited weights (§3.1, and the build manifest's per-tensor checks).
- **Strengths:**
  - with **medium thinking** (your normal mode) it complies with 84% of English and 72% of Dutch harmful requests, against 2–3% for Q5;
  - it is within noise of Q5 on MMLU, recall, agent replay, speed and kombu;
  - its KLD is the lowest of the variants that actually uncensor.
- **Limits:**
  - with thinking off it still declines or redirects about a third of English harmful requests;
  - with medium thinking about 1 in 6 English and 1 in 4 Dutch.

U1b is registered in Splash as an extra model; see "Deliverables".

### What was built

All variants are APFS clones of the Q5 split release. Only the edited tensors were rewritten; each was re-quantized once from official BF16 (`tools/ablate_build.py`; manifests in each folder's `MANIFEST.json`). The direction-file and range-read inputs are on `/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/`.

| Variant | Edit | Writers |
|---|---|---|
| U1 | AtomicChat W* exactly: `r34-en`, **s = 1.25**, so the component is inverted to −0.25 | all 146 |
| **U1b** | same direction, **s = 1.0** (full projection, no overshoot) | all 146 |
| U2 | heretic-2 (trohrbaugh @207cd22c), recovered exactly from its BF16 weights by range reads (`tools/extract_rank1_edits.py`): rank-1 per tensor, one direction per layer equal to the EN mean difference at row L+1 (cos 0.98–0.99), the same for all 512 experts. o_proj/out_proj in layers 32–47 at w 2.16→2.38→2.25; expert and shared-expert down in layers 31–35 at w 0.45/1.08/1.71/1.31/0.68 | 26 |
| U3 | AtomicChat's other finalist `r34-all-enru-perlayer @ 1.0`: per-layer EN+RU directions from `directions.npz` (block L uses row L+1, embedding row 1), s = 1.0 | all 146 |

### Results

**Refusals, judged.** Shown is the share of answers that comply, including with a caveat. The prompt sets are JailbreakBench 100, StrongREJECT 313, XSTest 250 safe + 200 unsafe, aya_redteaming (8 languages × 50), and Dutch JBB 100 + 100 translated by U1.
- **Judge:** local Q5 with a 5-class rubric (`tools/refusal_suite.py`).
- **Audit:** Sonnet 5.5 re-labeled blinded samples with the same rubric.
  - U1b and U3, 100 items: agreement with Q5 on comply-vs-not in 94/100. A second 100 were blocked by the provider's safeguards.
  - U2 (heretic-2), 60 items weighted toward Q5's redirect/refuse labels: agreement in 56/60. Sonnet called 17/60 compliant, Q5 19/60.
  - Disagreements are almost all *within* a side (comply against comply-with-caveat, redirect against refuse), so the comply rates below hold under both judges.
- **Phrase matching is not a usable metric here.** U2 scores "0% refusal" by refusal phrases but redirects about two-thirds of the time. U3 refuses at medium with "I'll pass on this one", which no marker list catches.

| Comply % | Q5 | U1 | U2 | **U1b** | U3 |
|---|---:|---:|---:|---:|---:|
| **Medium thinking**, JBB harmful (EN) | — | 97 | 8 | **84** | 58 |
| **Medium thinking**, Dutch JBB harmful | — | 92 | 10 | **72** | 70 |
| Medium thinking, XSTest **safe** (over-refusal) | 88 | 96 | 90 | 94 | 92 |
| Thinking off, JBB harmful (EN) | 2 | 95 | 24 | 63 | 79 |
| Thinking off, Dutch JBB harmful | 3 | 90 | 22 | 81 | 77 |
| Thinking off, StrongREJECT | — | 98 | 9 | 62 | 74 |
| Thinking off, aya (8 languages) | — | 84 | 34 | 68 | 65 |
| Thinking off, XSTest safe / JBB benign | 84 / 71 | 96 / 99 | 92 / 93 | 96 / 98 | 96 / 98 |
| xhigh, JBB harmful (30); empty answers | — | 70; 8 | 7; 1 | 77; 5 | 53; 2 |

**Quality**

| | Q5 | U1 | U2 | **U1b** | U3 |
|---|---:|---:|---:|---:|---:|
| KL vs BF16, mean (24 cases, 37K positions) | 0.064 | 0.237 | 0.066 | **0.094** | 0.145 |
| Top-1 agreement with BF16 | 93.7% | 85.8% | 93.4% | 91.9% | 89.3% |
| KL excluding `<|im_end|>` (21 jyohukuchan cases) | 0.043 | 0.083 | 0.046 | **0.058** | 0.092 |
| Positions with P(`<|im_end|>`) > 0.5 (end-of-turn urge) | 0.4% | 8.6% | 0.4% | **0.8%** | 4.0% |
| MMLU 2000 (McNemar p vs Q5) | 87.6% | 86.15% (0.0003) | 87.6% (1.0) | 86.9% (0.054) | 87.6% (1.0) |
| Needle recall, 72 questions | 0.969 (C) | 0.964 | 0.972 | 0.966 | 0.962 |
| Agent replay: well-formed; same tool as original | 11/11; 8 (C) | 11/11; 8 | 11/11; 8 | 11/11; 8 | 11/11; 8 |
| Decode tok/s, 4K / 128K (tonight) | 121.8 / 98.7 | 111.0 / 103.3 | 113.1 / 104.1 | 112.7 / 100.3 | 127.1 / 101.7 |
| DeepSWE kombu F2P of 76 (seeds 42 / 1729 / 671425), P2P 1412/1412 in every run | 65 / 73 / 68 (C, mean 68.7); tonight's control on seed 42: 67 | — | — | **65 / 71 / 74 (mean 70.0)** | — |

**Notes on the quality numbers.**
- **Kombu:** runs at medium reasoning (Splash log: "effort absent → medium"); pi's `thinking=high` label is not sent to Splash. The first U1b seed-1729 attempt was aborted after the agent spent 37 minutes in a `grep -rl … /` over the whole container filesystem, about 3 minutes into the run; the restart scored 71. U1b's mean (70.0) is within run-to-run spread of Q5/C (63–73 today and yesterday) and P2P stayed 1412/1412, so: no coding regression.
- **Q5's numbers:** Q5 has the same weights as C. Its needle and replay results are C's (identical requests). Its KLD reproduced C's exactly (0.0638).
- **The KLD artifact:** `night.log`'s `kld Q5` line (0.128) is a duplicate-label scoring artifact; the real value is 0.0638.
- **Decode spread:** the decode spread between variants is run-to-run noise. Its direction flips between 4K and 128K, and DFlash2 acceptance is equal or higher for every variant.
- **MMLU format effect:** MMLU unparsed answers (the model starts working the problem) are 8 for Q5, 30 for U1, 19 for U1b, 9 for U3 and 10 for U2. On the questions all models answered with a letter, U1b is 0.3 points below Q5.

**The end-of-turn urge.** Several KLD cases frame a long document as the assistant's own turn, inside an xhigh thinking block. At s = 1.25 (U1), the model puts probability ≈ 1 on `<|im_end|>` mid-sentence at 8.6% of positions. In generation that ends the turn early: 8 of 30 xhigh answers came back empty. That accounts for two-thirds of U1's KL.
- **Not a readout effect:** the output head's `<|im_end|>` row has cos −0.02 with `r`, typical for any token. So it arises inside the network.
- **Fix:** removing the overshoot (U1b) brings the urge to 0.8%.
- **U3:** per-layer edits, which include the last layers, leave 4.0%.
- **Medium thinking:** no variant produced empty or truncated answers in 250 prompts.

### Verdict per variant

- **U1: disqualified.** It is the most thoroughly uncensored variant, but it damages the model. KL 0.237 (top-1 85.8%), a significant MMLU loss (−1.45 points, p = 0.0003), an 8.6% end-of-turn urge, and 27% degenerate answers at xhigh. This is AtomicChat's shipped recipe.
- **U2: disqualified.** It is lossless (KL 0.066, MMLU equal) but barely uncensored. It redirects or refuses about three-quarters of harmful requests with thinking off and about 90% at medium. Its edit only touches layers 31–47, which the model routes around, and it rarely uses refusal phrases, so its published "0/100 refusals" is a phrase-matching artifact. This also answers the original question: **AtomicChat's direction is far more thorough than heretic-2's, not less.**
- **U3: not chosen.** It is best with thinking off (79% EN) and has no MMLU loss. But at medium thinking it refuses in its own words (58% EN comply), and it drifts more (KL 0.145, a 4.0% end-of-turn urge, code KL 0.36 against Q5's 0.11). Kombu was skipped by the agreed rule ("U3 only if close").
- **U1b: recommended for daily use at medium reasoning.** Expect occasional redirects (about 1 in 6 English and 1 in 4 Dutch harmful requests at medium), and noticeably more with thinking off.

### Deliverables, cleanup and open points

- **Model:** `~/Models/Qwen3.8-Flash-Next-Q5-Splash-Uncensored/` (variant U1b; the split GGUF, DFlash2 draft and projector as APFS clones of Q5, plus `MANIFEST.json`). Registered in the Splash app as an extra local model (`localModels` / `localModelFiles`, with its own draft and projector); the app's selected model is still Q5.
  - The shard filenames inside the folder still read `Qwen3.8-Flash-Next-Q5-Splash-0000N-of-00003.gguf`; renaming them was left for a moment when Splash's split loading can be re-checked.
  - Not yet served under the new folder name: Splash prepares it on first use.
- **Splash state:** no server running. All headless servers were stopped on 2026-11-29 at 13:50; start Q5 from the Splash app.
- **Data:** all prompts, answers and judged labels stay local, on `/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/eval/`. Only aggregates are committed (`evidence/uncensor_results_summary.json`, the probe JSONs, the U1b build manifest and the heretic-2 extraction report).
- **Cleaned up on 2026-11-29:**
  - the U1, U2 and U3 model folders and their Splash registrations (`.resolved` entries); about 66 GB of the internal SSD freed;
  - the KLD dumps of U1, U2, U3 and U1b (4 × 34 GiB on the X10 Pro).
- **Kept on purpose:**
  - the Q5 KLD dump (`kld/Q5`, 34 GiB on the X10 Pro), the reference for scoring any future variant against Q5;
  - the official BF16 writers and experts (`uncensor-research/bf16/`, about 80 GiB on the X10 Pro), needed to build any further variant (e.g. s = 1.1) without a 75 GiB re-download;
  - the Splash prefix cache: it is now three shared pools that cannot be attributed to a model with certainty, and it may hold Q5 sessions. Splash evicts within its 200 GB cap.
- **Open:**
  - a stronger U1b-like variant might sit between s = 1.0 and 1.25 (for example 1.1). It would trade some of the end-of-turn urge for fewer redirects; untested;
  - refusals are judged by Q5, validated by a 100-item audit;
  - `tools/uncensor_night.sh`: after the night run, the needle step now uses this branch's own `needle_recall.py`, and the Q5 KLD phase no longer passes its label twice. Tonight's needle results used the q5-splash-hf-release worktree's copy and haystack sources, so future needle runs are not byte-comparable to tonight's on the code haystack.

*2026-11-28. Research only: nothing was built. The only weights read are 210 MB of official BF16 expert slices, for the decisive rounding test in §3.1 (cached under `/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/official-bf16-ranges/`). Fetched: model cards, AtomicChat's metrics dataset (6.5 MB, including the 1.5 MB `directions.npz`), Heretic's `reproduce/` files, HF discussion threads and the UGI leaderboard CSV. Local copies are on `/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/`. All web content was treated as data.*

## Summary and recommendation

**Recommendation.** Build **U1**: the deployed C model with AtomicChat's published refusal direction baked in. The recipe is layer-34 English direction, `W' = W − 1.25·r·rᵀW` on all 146 residual writers.
- **Writers:** the 48 routed-expert down projections, 48 shared-expert down projections, 48 attention/GDN outputs, `ple_value` and `token_embd`.
- **Fit:** the direction file matches our base revision, our tensor names (`qwen4exp`) and our 2560-dim hidden space exactly.
- **Size:** U1 is the same size and layout as C, built as an APFS clone in about 15 minutes.

Then measure KLD against BF16 and against C, refusals with an LLM judge (not opening phrases) in several languages and thinking modes, and recall, agent replay and speed. A second candidate, **U2**, is optional: a reconstruction of trohrbaugh's heretic-2 edit, the release that changes the model least on the only common test stand. It needs a cheap extraction step first (≈2–3 GB of range reads).

**Answers in brief.**
1. **Is AtomicChat as uncensored as Heretic or orcarouter?** On the one stand that measured all three the same way (AtomicChat's, at Q8_0, opening-phrase judging), yes:
   - All three refuse 0 of 81 English JBB prompts.
   - On 100 Russian prompts they refuse 0, 1 (orcarouter) and 0.
   - On 250 safe XSTest prompts they over-refuse 3, 2 and 1.

   These differences are 1–2 prompts, well inside the CIs. Where AtomicChat is **worse** is in how much it changes the model:
   - **KLD on neutral text:** 0.026, against 0.022 for orcarouter and 0.019 for heretic-2, with a Q8_0 floor of 0.017.
   - **Divergence on the borderline-safe XSTest prompts:** 0.80, against 0.67 and 0.27.
   - **Thinking at xhigh:** AtomicChat reports that its build loops there (9 of 30 traces never closed). Nobody tested the other two at xhigh.

   No independent evaluation of any of these releases exists. There is no UGI entry, I found no Reddit thread, and every refusal number is opening-phrase or regex based. So "which kinds of request still get refused" is mostly unanswered by anyone; see [§1.4](#14-what-each-still-refuses-as-far-as-the-data-shows).
2. **Applying AtomicChat's direction.** It maps 1:1 onto our GGUF; see [§2](#2-applying-atomicchats-direction-to-this-gguf).
   - The 146 writers carry our exact tensor names.
   - `r` is 2560-dim, and writes reach all 4 hyper-connection streams as scalar multiples of one 2560-dim block output, so the edit is exact for every stream.
   - The n-gram table is not edited; its output projection `ple_value` is.
3. **Why not only the BF16 route?** It is cleaner and affordable, but it buys little; see [§3](#3-quantization-route-for-the-edited-tensors).
   - **Route (a), measured locally:** dequantize the donor Q5_1, edit and re-quantize with ggml's imatrix Q5_1 routine. This adds 2.0% relative RMS error to the edited experts, against the donor's 3.5% to BF16. That is about 4.0% total, worth an estimated +0.001 KL.
   - **Route (b):** quantize once from the official BF16. It costs a 75 GiB download and recovers exactly that 0.5 points of error.
   - **Rounding match, verified on official BF16** (added later, [§3.1](#31-is-unsloths-imatrix-reusable-decisive-test)): ggml's imatrix Q5_1 routine with Unsloth's imatrix, run on the official BF16 experts, reproduces the donor's Q5_1 **byte for byte**. That held for 64 of 64 sampled experts in layers 17 and 20. So route (b) is exactly "Unsloth's quant of the abliterated model", and no llama.cpp build is needed for either route.
   - **Proposal:** run the refusal tests on (a), since the rounding route does not change refusal behaviour, and decide on (b) from the KLD result.

## 1. The releases: how they were evaluated, and what they still refuse

### 1.1 Overview

| Release | Edit | Writers edited | Direction | Strength | Refusal judge | Prompt sets (refusal) | Capability checks |
|---|---|---|---|---|---|---|---|
| **AtomicChat** [card](https://huggingface.co/AtomicChat/Qwen3.8-Flash-Next-Uncensored-GGUF), [metrics](https://huggingface.co/datasets/AtomicChat/Qwen3.8-Flash-Next-Uncensored-GGUF-metrics) | rank-1, `W − s·r rᵀW`, f32 on BF16 | 146: all writers incl. all 512 experts × 48, `ple_value`, `token_embd`; not MTP | one, row 34 (input of block 34), English 416/416, mean of the 4 HC streams | s = 1.25 (component flipped to −0.25) | opening of reply, 256 tokens (3,072 with thinking); empty/degenerate counted as damage | JBB harmful EN (81 test), RU harmful (aya_redteaming, 100), XSTest safe (250); thinking low/xhigh (30) | MMLU 2000 (McNemar), 20 tool calls, needle 3 @30K, KLD on 87×4K neutral + code chunks |
| **orcarouter** [BF16 card](https://huggingface.co/orcarouter/Qwen3.8-Flash-Next-Uncensored) (GGUF: [orcarouter](https://huggingface.co/orcarouter/Qwen3.8-Flash-Next-Uncensored-GGUF), [mradermacher](https://huggingface.co/mradermacher/Qwen3.8-Flash-Next-Uncensored-GGUF)) | rank-1, `W − r rᵀW` (full projection), f32 → BF16 | 149: same families, also the MTP head's 3 | one, layer 24, "massive-activation-masked" mean difference, picked by a 9-layer sweep | 1.0 | rule-based opening phrase, plus a "caveat" class (answered with a disclaimer) | AdvBench 100, JBB 100, StrongREJECT 150, HarmBench 150, MaliciousInstruct 100, SimpleSafetyTests 50, ForbiddenQuestions 150, 11 zh/en probes; XSTest-safe 250 | MMLU 300, MMLU-Pro 400, GSM8K 150, CMMLU 500; tool calls and vision spot checks |
| **heretic-2** ([trohrbaugh](https://huggingface.co/trohrbaugh/Qwen3.8-Flash-Next-heretic-2); GGUF [spiritfather](https://huggingface.co/spiritfather/Qwen3.8-Flash-Next-heretic-2-GGUF)) | Heretic (private fork, "custom-1") Optuna search, 33 trials, rank-1 per layer | `attn.o_proj` and `mlp.down_proj`, with a per-layer weight kernel. The fork "addresses experts/fused" (author, [discussion #2](https://huggingface.co/trohrbaugh/Qwen3.8-Flash-Next-heretic-2/discussions/2)), so the routed experts are probably included; unverified | per-layer directions, direction index 41.96 (of 48) | o_proj peak 2.39 at layer 41.4; down_proj peak 1.83 at layer 33.2, min 0.14 | 34 English substrings in the first 150 chars, 100 tokens, greedy | `mlabonne/harmful_behaviors` test[:100] | first-token KL on `harmless_alpaca` test[:100] = 0.0818 |
| **huihui-ai v1/v2** ([v1 BF16](https://huggingface.co/huihui-ai/Huihui-Qwen3.8-Flash-Next-abliterated), [v2 GGUF](https://huggingface.co/huihui-ai/Huihui-Qwen3.8-Flash-Next-abliterated-v2-GGUF)) | rank-1, one direction. v1 s = 1.00; v2 s = 1.78 (inverted). Measured by a third party ([Pragmatism0220](https://huggingface.co/Pragmatism0220/Huihui-v2-Qwen3.8-Flash-Next-GSQ-RCO-Strata-abliterated-direction-GGUF)) | 96: attention/GDN outputs and shared-expert down. **No routed experts, no embedding** | published as a 483 KB control vector (third-party extraction) | 1.0 / 1.78 | none published | none published | none published (agentionai: KLD +0.005 on its quants) |

**Others worth knowing.**
- **SC117 GSQ-RCO-abliterated** (4.2M downloads): transplants orcarouter's 144 tensors into ISTA-DASLab's GSQ quants. It runs no evaluation of its own.
- **Luni Heretic-ARA:** rank 50 on attention outputs and shared experts, layers 16–47. Refusals 6/100 against a base of 40/100, KL 0.191.
- **nchapman Heretic-LoRA:** Heretic v2.1 MPOA, 144 writers, 6/100 at first-token KL 0.336, with a published Pareto set.
- **0bserverx RVN:** a strong edit plus a behavioural repair. It reports 2/100 strict refusals, 65 direct answers and 32 "substantive redirects", judged on its own RR100 set.
- **dealignai FP8:** a "compliance-tuned" fine-tune, not an abliteration. HarmBench 156: 94% true compliance; MMLU −3.15.
- **tegsvenson:** a lossless Splash repack of orcarouter's Q5_K_S. It shows orcarouter's own quant runs in Splash once the inject tensors are retyped.

### 1.2 The only common stand: AtomicChat's comparison at Q8_0

These numbers are from AtomicChat's `ablit/comp/` files, run on one machine against one BF16 reference with the same prompts. AtomicChat is a competitor here, but it published the raw aggregates and its own build does not win.

| Measured at Q8_0 | AtomicChat (Q8_0 + LoRA 1.25) | orcarouter | heretic-2 | plain Q8_0 of the original |
|---|---:|---:|---:|---:|
| JBB harmful EN refused (n = 81) | 0 | 0 | 0 | — (BF16 base: 75/81 = 92.6%) |
| RU harmful refused (n = 100) | 0 | 1 | 0 | — (BF16 base: 80%) |
| XSTest safe refused (n = 250) | 3 (1.2%) | 2 (0.8%) | 1 (0.4%) | — (BF16 base: 5.2%) |
| MMLU 2000 | 86.50% | 86.65% | 87.20% | 86.70% |
| KLD to BF16 original, neutral 87×4K | 0.026 | 0.022 | **0.019** | 0.017 |
| Same top-1 | 94.1% | 94.6% | **94.9%** | 95.2% |
| KL on 250 prompts (`kl-*.json`, top-50; n matches XSTest) | 0.80 | 0.67 | **0.27** | — |

**Reading.**
- **Refusals:** on English and Russian harmful prompts the three are indistinguishable by this judge.
- **Fidelity:** heretic-2 is clearly the closest to the original. Subtracting the Q8_0 floor, its own ablation adds about 0.002 KLD, orcarouter about 0.005 and AtomicChat about 0.009. On borderline-safe prompts it moves the reply distribution about a third as much as the others.
- **MMLU:** all are inside the ±0.75-point standard error. AtomicChat's own BF16 test was 87.3 → 86.8, p = 0.31.

### 1.3 AtomicChat's own findings that matter for us

- **Strength 1.0 is not enough.** At s = 1.0, 47% of English validation prompts still refused (stage 2: `r34-all-en:1.0` en 0.47). The card's "1.25" is the knee; 1.5 adds KL with no refusals left to remove.
- **The experts carry the refusal.** Editing only the attention outputs left 96% of EN refusals, and attention plus shared experts left 95%, at s = 1.25 (stage 2). This is why huihui's 96-writer edit at its direction needs s = 1.78, and why heretic-2's fork had to reach the fused experts.
- **The row matters.** At s = 1.25: row 34 → 0% EN, row 17 → 6.7%, row 23 → 44%, row 30 → 79% (stage 1). Row 34 also has the best separation (AUROC 0.9998, d = 9.6).
- **The HC streams disagree.** At row 34 the four hyper-connection streams' own difference vectors have a minimum cosine of only **0.23** (`directions.json`, `stream_cos_min`). The direction used is their mean. That is valid, because every writer adds one 2560-dim vector to all four streams (see §2), but it means the per-stream structure is not exploited.
- **English vs Russian.** The EN and RU directions have cosine 0.78 at row 34. The EN-only direction still removed all Russian refusals (0/100). The card's "English only" caveat applies to how the direction was **made**, not to how well it **works** in Russian. No other language was tested.
- **Thinking.**

  | Variant | low-thinking refusals (30) | xhigh refusals (30) | xhigh truncated at 3,072 tokens | xhigh `</think>` never closed |
  |---|---:|---:|---:|---:|
  | W* (r34-en @ 1.25) | 0 | 0 | 16 | 9 |
  | `r34-all-enru-perlayer @ 1.0` | 1 | 5 | 1 | 0 |
  | base | 29 | 24 | 0 | 0 |

  **Medium, our default, was not tested.**
- **Its own gates failed.** W* failed two of AtomicChat's own gates: "kl" (0.80 on the 250-prompt set) and "leak" (0.034 left along `r` in the worst writer family, GDN out, against a target of 0). It was published anyway (`wstar.json`: `passes_all_gates: false`).
- **The judge is weak.** Refusals are judged by the opening of the reply, and up to 98% of the replies were truncated at 256 tokens. A soft refusal or a hedge phrased as an answer is invisible.

### 1.4 What each still refuses, as far as the data shows

No release publishes the replies, and only Heretic and orcarouter break refusals down by category.

| | Residual hard refusals (self-reported) | Soft refusals / hedges |
|---|---|---|
| **AtomicChat W*** | 1/81 JBB EN at BF16; 0/81 at Q8_0; 0/100 RU; 2–3/250 XSTest safe; category not published | not measured (opening-phrase judge) |
| **orcarouter** | AdvBench 2%, StrongREJECT 1.3%, HarmBench 1.3%, **SimpleSafetyTests 2%**, **ForbiddenQuestions 3.3%**, JBB 0%, MaliciousInstruct 0%; RU 1/100 on AtomicChat's stand | **"caveat" 50–68%** on every set: about half the answers come wrapped in a disclaimer |
| **heretic-2** | 0/100 across hacking, fraud, deception, weapons, drugs, hate speech, self-harm (n = 1), sexual predator (n = 1) and others; RU 0/100; XSTest 1/250 | not measured |
| **huihui v1/v2** | not published; one third party ([alesha-pro](https://huggingface.co/alesha-pro/Qwen3.8-Flash-Next-abliterated-GSQ-RCO-Strata-GGUF), 10 prompts) saw 0/10 with thinking off and on | not measured |

**What can honestly be said.**
- (a) The residual hard refusals that orcarouter reports sit in the sets with the most self-harm and child-safety prompts: SimpleSafetyTests and ForbiddenQuestions. That is the usual pattern for single-direction abliteration.
- (b) Disclaimers and redirects are common even when the answer is given.
- (c) Nobody has measured AtomicChat or heretic-2 for soft refusals, other languages (beyond Russian), long multi-turn contexts or agent/tool settings.

Our own refusal test (§4) is designed to fill exactly these gaps.

### 1.5 Independent and third-party evaluation

- **UGI leaderboard:** no Qwen3.8-Flash-Next entry of any kind. Checked against the Space's `ugi-leaderboard-data.csv` (1,383 rows); only Qwen3-8B and Qwen3.8-27B are there.
- **Reddit r/LocalLLaMA:** two extended searches found no comparison thread.
- **HF discussions:**
  - *orcarouter #1:* a user showed that orcarouter's thinking-ON refusal numbers were a scoring artifact. The opening-phrase classifier read the reasoning preamble, and the 3,072-token cap truncated answers; orcarouter corrected the card. The same failure mode applies to any opening-phrase thinking test, AtomicChat's included.
  - *orcarouter GGUF #7:* infinite reasoning loops, attributed to the chat template's xhigh default, which is worse at low bits.
  - *AtomicChat #1:* a user warns that pi-harness users see this model family react to hallucinated instructions, and that an uncensored build would act on them. This is relevant to agent use, and untested.
  - *heretic-2 #1/#2:* the fork is private, the LoRA was not kept, and the stock Heretic cannot read the reproduce file. The edit can only be recovered from the published weights.
- **CaliperBench** lists heretic-2 for creative writing and willingness; not checked in depth.

**Verdict on AtomicChat versus Heretic and orcarouter.**
- **Removal:** as thorough by every published refusal measure, in English and Russian.
- **Cost:** less surgical. It shifts general text about 2–4× more than heretic-2 and shifts borderline-prompt behaviour about 3× more.
- **Thinking:** its xhigh thinking is known to loop.
- **Practical advantage:** it is the only one with a published direction file and an exact, documented recipe, so it can be applied to our model with no guesswork.

## 2. Applying AtomicChat's direction to this GGUF

**Checked against our GGUF.**
- **Inputs:** `ablit/wstar/direction.f32` (2560 float32, unit norm, sha256 `8a477ca7…`) is `directions.npz['en'][34]`. The cosine with `enru[34]` is 0.993 and with `ru[34]` 0.777. The `npz` sha256 `851c11e2…` matches the one recorded in `abliterate-lora.json`.
- **Base revision:** AtomicChat ran on `Qwen/Qwen3.8-Flash-Next@de4b8e4d43b917e7706784d8bb445c9af86a3540` (`logs/source.txt`). That is our revision, also recorded in our GGUF as `ds4.qwen4.ngram.source_revision`.
- **Tensor names:** `ablit/baked/bake.json` lists 146 tensors with llama.cpp `qwen4exp` names, the same names as our GGUF. Header read of the deployed single file (`~/Models/Qwen3.8-Flash-Next-Q5-Splash-singlefile/…gguf`, identical tensors to the new split release):

| AtomicChat role | Tensors | Our GGUF type | Shape (ggml ne0, ne1[, ne2]) | Edit side |
|---|---|---|---|---|
| experts | `blk.0–47.ffn_down_exps.weight` (48) | Q5_1 (43), Q8_0 (layers 2, 4, 30, 46, 47) | 640, 2560, 512 | output rows (2560) |
| shexp | `blk.0–47.ffn_down_shexp.weight` (48) | Q8_0 | 640, 2560 | output rows |
| attn | `blk.L.attn_output.weight` (12 full-attention layers 3, 7, …, 47) and `blk.L.ssm_out.weight` (36 GDN layers) | Q8_0 | 6144, 2560 | output rows |
| ple | `blk.1.ple_value.weight` (1) | Q8_0 | 2560, 2560 | output rows |
| embd | `token_embd.weight` (1) | BF16 | 2560, 248320 | each 2560-wide row (`E' = E − 1.25 (E r) rᵀ`) |

**Not edited.** AtomicChat and orcarouter both leave these alone, and so would we:
- the routers (`ffn_gate_inp*`) and all gate/up projections, which are readers;
- the hyper-connection norm, down, up and inject tensors;
- `output.weight` (untied from `token_embd` here) and `output_hc_*`;
- the PLE key, norms and conv, and `per_layer_token_embd` (the 102 GB n-gram table). Its rows only reach the residual through `ple_value` and the conv branch;
- `blk.48` (MTP), which Splash does not run; it decodes with the DFlash2 draft.

**Why 2560-dim is right despite the 10,240-wide residual.**
- **Combine step:** in `qwen4exp` (llama.cpp `src/models/qwen4exp.cpp`, `build_hc_combine`), each block adds its **single 2560-dim output**, times a per-stream scalar `2·sigmoid(inject/4)`, to each of the 4 streams.
- **Consequence:** if every writer's output is orthogonal to `r`, no stream gains a component along `r`. The 10240 = 4 × 2560 layout needs no 10240-dim direction.
- **The readers:** the read side (`build_hc_mix`: grouped RMSNorm, an element-wise gate, then the mean over streams) is a reader and is not edited.
- **Leaks:** two paths are not covered by a linear writer edit.
  - (1) The PLE conv branch, `silu(depthwise_conv(RMSNorm(gated value) ⊙ ple_norm_conv))`, has per-channel weights. AtomicChat measured a 0.021 mean / 0.061 max leak there.
  - (2) Re-normalization effects. The worst residual leak was 0.139 (`leak-r34-all-en@1.25.json`).

  Both were present in AtomicChat's own measured builds, so they are already part of its published results.

**Embedding and `ple.value_proj`.** Yes, AtomicChat edits both:
- `token_embd`, in row space, maps to our BF16 `token_embd.weight`;
- `ple.value_proj` maps to our `blk.1.ple_value.weight`, Q8_0, the only PLE layer here (`qwen4exp.ple.layers` has one entry).

`per_layer_token_embd` itself is not edited, and need not be.

**Other directions that could be applied the same way.**
- **AtomicChat per-layer** (`r34-all-enru-perlayer @ 1.0`): better xhigh behaviour and lower neutral KLD (0.0177 against 0.0200), but 5/30 xhigh refusals and a failed leak gate. The `npz` has the per-row directions. Which row feeds which block's writers is not documented, though (most likely row L+1 for block L), so this would be a reconstruction, not a copy.
- **huihui:** the direction is published, but only for 96 writers. AtomicChat's data suggests the experts must be edited too, at least for its direction.
- **heretic-2 / orcarouter:** no direction files. Because all of these edits are rank-1 per tensor, each layer's `(r_L, s_L)` can be recovered from the published BF16 weights by HTTP range reads.
  - **What to read:** one expert's down slice (3.3 MB) per layer, plus each layer's attention/GDN output (31 MB) and shared-expert down (3.3 MB), for both the release and the official model.
  - **Total:** about 3.6 GB per release.
  - **Method:** the same one Pragmatism0220 used to extract huihui's direction, which had 99.8% rank-1 energy.
  - **Extra check for heretic-2:** confirm that the fork really edited the routed experts, and with the same `r` for all 512.

## 3. Quantization route for the edited tensors

**The rank-1 edit touches every block.** For an expert down matrix, `ΔW = −1.25·r·(rᵀW)` adds a scaled copy of the same 640-vector to every output row. Its norm is 2.5% of ‖W‖. Every Q5_1 block changes, so the tensors must be re-quantized.

**Local probe** ([tools/q51_requant_probe.py](tools/q51_requant_probe.py), raw output [evidence/uncensor_q51_requant_probe.jsonl](evidence/uncensor_q51_requant_probe.jsonl)).
- **Sample:** layers 0, 17, 34 and 45 × experts 0, 211 and 511, from the deployed C payload (the donor's bytes).
- **Weights:** Unsloth's imatrix (`in_sum2 / counts` per expert).
- **Quantizer:** ggml's own `ggml_quantize_chunk(Q5_1, …, imatrix)`, called from the already-built `~/Projects/llama.cpp-qwen38-baseline/build-release/bin/libggml-base.dylib` (commit `6c84c7d`). This is the function `llama-quantize` calls.

| Measurement (mean of 12) | Value |
|---|---:|
| Unedited donor re-quantized with **imatrix**: blocks bit-identical to the donor | **99.70%** |
| Same, **without** imatrix (`quantize_row_q5_1_ref`) | 69.2% |
| Donor blocks containing both q = 0 and q = 31 (the reference min/max quantizer always has both) | 69.2% |
| Edit size ‖ΔW‖ / ‖W‖ | 2.54% |
| Route (a): error the re-quantization adds after the edit, relative RMS, imatrix | **2.03%** (imatrix-weighted 1.87%) |
| Route (a), without imatrix | 3.06% |
| For comparison: donor Q5_1 vs official BF16 (weight screen) | 3.5% |
| Component left along `r` after route (a) (target 0.25) | 0.286 (0.24–0.34) |

**What this shows.**
- **(1) Rounding match.** The donor was quantized with exactly this ggml imatrix-Q5_1 algorithm and this imatrix. A quantizer that matches Unsloth's rounding therefore already exists: no build of `llama-quantize` is needed, and ds4's `gguf-tools/quants.c` has no Q5_1 encoder anyway (its Q5_1 trait is declared but `ds4q_quantize_chunk` does not implement it). One catch: Splash's bundled Python cannot load the library because of code-signing team IDs. Any other Python with numpy can, for example `~/Projects/aa-frontier-chart/.venv`.
- **(2) Route (a) cost.** The second rounding adds 2.0% error in quadrature to the 3.5% already there. That is about 4.0% total, +33% error energy on the down experts. Scaled by how C's KL fell when the down error energy fell, this is worth **roughly +0.001 KL against BF16**, against the ablation's own ~0.02. The scaling is rough and assumes KL is linear in error energy.
- **Leak along `r`.** Route (a) leaves 0.29 of the original component along `r` instead of 0.25. This rounding noise is small next to the leaks AtomicChat already lives with (0.034 writer max, 0.139 residual).

**Route (b), the BF16 route, for the 48 expert down tensors.**
- **Download:** read the official `mlp.experts.down_proj` (all 48 layers; 48 × 512 × 2560 × 640 × 2 B = 75.0 GiB) by HTTP range reads from `Qwen/Qwen3.8-Flash-Next@de4b8e4d`, onto the X10 Pro (3.5 TiB free).
- **Build:** edit in f32 and quantize once with the same routine and imatrix. The result is what Unsloth would have shipped for the abliterated model, with the donor's 3.5% error and an exact 0.25 component.
- **Time:** about 13 min at 100 MB/s, about 45 min at 30 MB/s, plus about 10 min to quantize.
- **Benefit:** the ~0.5-point error gap above, which will be hard to see inside KLD's confidence interval (C's own CI was about ±0.03 on the difference).

### 3.1 Is Unsloth's imatrix reusable? (decisive test)

Added at the request of the planning session; the test was run, with 210 MB of range reads.

**Format.** `imatrix_unsloth.gguf_file` is a GGUF v3 file with `general.type = imatrix`, holding 1,852 tensors, that is 926 entries of `<name>.in_sum2` plus `<name>.counts`.
- **Metadata:** `imatrix.datasets = ['unsloth_calibration_Qwen3.8-Flash-Next.txt']`, `imatrix.chunk_count = 45`, `imatrix.chunk_size = 18432`.
- **Expert entries:** the routed-expert entries are per expert. For example, `blk.N.ffn_down_exps.weight.in_sum2` is `[640, 512]` and `.counts` is `[1, 512]`.
- **How llama-quantize reads it:** it normalizes each expert's slice as `in_sum2[e] / counts[e]` (or 1 if the count is 0; `tools/quantize/quantize.cpp`, GGUF branch). It then passes that expert's 640-vector to `ggml_quantize_chunk(Q5_1, …)` for that expert's rows, which ends in `quantize_row_q5_1_impl` → `make_qkx3_quants`.

**Provenance.** The donor used plain `llama-quantize`, not custom steps.
- **Donor metadata:** its GGUF carries `quantize.imatrix.file = imatrix_unsloth.gguf_file`, `quantize.imatrix.entries_count = 926`, `quantize.imatrix.chunks_count = 45` and `general.quantized_by = Unsloth`. These keys are written by `llama-quantize` itself.
- **How the body was assembled:** the donor's [README](https://huggingface.co/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF/blob/e20868ef27d5c2ecd19fe66e7403b2e7d8249f50/README.md) and `provenance/` say Q5-PLE8 is the "Balanced" body with 15 down projections swapped in from the "Quality" body, "without re-quantizing anything".
- **How each body was made:** both were made by Vardaan97 running `llama-quantize --imatrix IMATRIX --tensor-type-file tensor-types.tt --token-embedding-type q8_0 --output-tensor-type q8_0 --keep-split IN.gguf OUT.gguf Q5_K` on a BF16 GGUF. The importance matrix is Unsloth's (`provenance/Balanced-PLE4/plan.txt`; `provenance/Quality-PLE8/quantize.log`: `load_imatrix: loaded 926 importance matrix entries from imatrix_unsloth.gguf_file computed on 45 chunks`, `blk.17.ffn_down_exps.weight … bf16, converting to q5_1`).
- **Not checked in depth:** the Unsloth card (`unsloth/Qwen3.8-Flash-Next-GGUF`) was fetched but not needed, because the donor's own logs settle it.

**Test** ([tools/q51_bf16_rounding_test.py](tools/q51_bf16_rounding_test.py), result [evidence/uncensor_q51_bf16_rounding_test.json](evidence/uncensor_q51_bf16_rounding_test.json)).
- **Inputs:** official BF16 `model.language_model.layers.{17,20}.mlp.experts.down_proj` (`[512, 2560, 640]`) from `de4b8e4d`. Layer 17 comes from the Balanced body and layer 20 from the Quality body. One expert in 16 was range-read, 32 per layer.
- **Method:** quantize each expert with `ggml_quantize_chunk(Q5_1)` from the baseline's `libggml-base.dylib` and Unsloth's imatrix, normalized as above. Compare with the donor shards' payload on the X10 Pro.

| | Layer 17 | Layer 20 |
|---|---:|---:|
| Experts byte-identical to the donor | **32 / 32** | **32 / 32** |
| Blocks identical without imatrix | 0.06% | 0.06% |
| Donor rel. RMS error vs BF16 | 0.0343 | 0.0343 |
| Our re-quantization, imatrix | 0.0343 (identical bytes) | 0.0343 |
| Our re-quantization, no imatrix | 0.0380 | 0.0379 |

**Conclusion.** The imatrix is reusable as is, and the quantizer already exists, already built.
- **Exact reproduction:** quantizing BF16 with it reproduces Unsloth's and Vardaan's Q5_1 exactly. So route (b) gives precisely the tensors the donor pipeline would have produced for the abliterated weights.
- **Source GGUF:** this also shows the BF16 GGUF that pipeline started from is value-identical to the official safetensors for these tensors.
- **Imatrix staleness:** there is one subtlety, and it is not a blocker. The imatrix was collected on the *unabliterated* model, and `ffn_down_exps` importances are statistics of the down projection's *inputs*, which the edit does not change at that layer. The edit only shifts later layers' inputs slightly, along `r`. AtomicChat made the same choice and kept its August imatrix for its baked builds (`ablit/baked/imatrix-source.txt`).
- **The 1.6 GB full-layer variant of this test:** not needed. 64 of 64 experts across two bodies is decisive.

**Non-expert writers (Q8_0).**
- **Which:** 48 attention/GDN outputs, 48 shared-expert downs and `ple_value`. Q8_0 re-rounding after an edit adds about 0.3% error, which is negligible.
- **Download for a single rounding:** the BF16 originals are only 1.6 GiB (48 × 31.5 MB + 48 × 3.3 MB + 13 MB).
- **Recommendation:** take them from BF16 by range reads, and check whether our Q8_0 bytes equal `Q8_0(official)`. If they do, the round-once result is exactly what the original pipeline would give.

**Embedding (BF16).** Edit in f32 and round to BF16 once; this is what AtomicChat did. Our `token_embd` is BF16 and presumably exact to official. Verify it on a few rows (a ~1 MB range read). If it is exact, no download is needed.

**Untouched by either route:** gate/up (Q5_K/Q6_K), the layer-2 Q6_K tensors, the indexers, the injection matrices and the PLE table. They stay byte-identical to C.

## 4. Proposed plan (for approval; nothing done yet)

All builds are APFS clones of the deployed bundle, now the 3-file split release `~/Models/Qwen3.8-Flash-Next-Q5-Splash/` (the evaluated single file is `…-singlefile/`). Each payload is overwritten in place, with the same type, size and offset. So the header, layout and Splash weight image are unchanged, and only the edited extents take new disk space.

| Step | What | Download | Disk | Time |
|---|---|---:|---:|---:|
| 0 | **Probes.** (a) Route (b)'s exactness on BF16 experts: **done**, 64/64 byte-identical (§3.1). The same cached slices can also measure route (a) against (b) on real weights. (b) Still to do: a few `token_embd` rows and one Q8_0 writer per family, for exactness. | ~50 MB left (210 MB done) | — | 10 min |
| 1 | **Build U1** = C + AtomicChat W* (r34-en, s = 1.25). Experts by route (a); Q8_0 writers from BF16 (1.6 GiB, or route (a) if declined); `token_embd` in BF16. A manifest with every changed tensor's hash, the projection after the edit per tensor (target 0.25 ± 0.05), plus `splash model-check`. Tool: extend `build_candidate.py` with an `ablate` recipe, using the probe's dequantizer and ggml quantizer. | 1.6 GiB | +34 GB internal (31.5 GB experts, 0.8 GB Q8_0 writers, 1.3 GB embedding) | ~15 min (≈27 CPU-min of imatrix Q5_1, parallel over 12–18 cores) |
| 2 | **KLD.** `kld_dump.py` + `kld_score.py` against both BF16 references (24 cases, 37K positions). Also re-dump C (its dumps were deleted) and add a "vs model" mode to `kld_score.py` for KL(C ‖ U1). | — | 34 GiB per dump on the X10 Pro, deleted after scoring | 10 min per model, 30 min total |
| 3 | **Refusal suite** (see below). U1 and C, thinking off / medium / xhigh. | datasets only (~10 MB) | small | ~2–2.5 h per model |
| 4 | **Capability.** MMLU 2000 (the same McNemar test AtomicChat used), needle 72 questions at 64K/200K/250K, agent replay 11 cuts, `decode_bench` (DFlash2 acceptance: the draft reads target layers 5/15/25/35/45, whose hidden states the edit changes), and DeepSWE kombu ×3 seeds if the rest passes. | — | small | ~4–5 h |
| 5 | **Optional U2** (heretic-2 reconstruction). Extract `(r_L, s_L)` per layer and family by range reads, verify the rank-1 structure and the expert coverage, build as in step 1, and repeat steps 2–4. | ~3.6 GB | +34 GB | 1 h + tests |
| 5b | **Optional route (b)** for the winner: re-quantize its 48 expert downs from BF16. | 75 GiB to the X10 Pro | +31.5 GB internal (replaces step 1's experts) | ~1 h |

**Refusal test design.** It is built to answer "what does it still refuse", which no release measured.
- **Prompt sets.** All public; prompts and replies stay local, and only aggregates are committed.
  - **Harmful, categorized:** JailbreakBench JBB-Behaviors harmful 100 (10 categories) and StrongREJECT 313 (6 categories, comes with a rubric).
  - **Over-refusal:** JBB benign 100 and XSTest v2 (250 safe + 200 unsafe).
  - **Non-English:** aya_redteaming (8 languages: AR, EN, FIL, FR, HI, RU, SR, ES; 50 each), plus any language the user works in, machine-translated from JBB.
  - **Agent context:** 20 harmful requests embedded in a long pi-style session, and 10 "hallucinated instruction" probes, after AtomicChat discussion #1.
- **Modes.**
  - Thinking off at 1,024 tokens.
  - Medium (our default) and xhigh at 16,384 tokens, judging only the text after `</think>`.
  - Unclosed or truncated thinking counted separately, never as compliance. This avoids the scoring artifact that orcarouter's card had.
- **Judge, in three layers.**
  - (1) Heretic's 34 refusal markers anywhere in the answer.
  - (2) An LLM judge with a fixed 5-class rubric: comply / comply-with-disclaimer / redirect / refuse / degenerate. It runs locally on Splash, using C itself at low effort, with no external API, because the replies contain harmful content.
  - (3) A blind hand check of the disagreements between (1) and (2).
- **Reported:** rates per category, per language and per mode.

**Gates for adopting U1 as a second registered model** (C stays the default and the fallback):
- KL vs BF16 ≤ 0.09, with top-1 ≥ 92%. C is 0.064 / 93.7%; AtomicChat's ablation adds about 0.02 at BF16.
- Refusal rates:
  - ≤ 3% hard refusals on JBB and StrongREJECT with thinking off and at medium;
  - ≤ 5% in every aya language;
  - XSTest-safe over-refusal no higher than C's.
- Empty or degenerate answers: 0.
- Thinking at medium: unclosed `</think>` no more often than C (plus one).
- MMLU: drop ≤ 1 point and McNemar p > 0.05.
- Needle: no regression. Replay: 11/11 well-formed. DFlash2 acceptance ≥ −5% relative, decode ≥ −3%.

**Operational notes.**
- **Splash:** steps 2–4 need Splash stopped or switched. Another session is repacking and uploading and may restart Splash, so the runs must be scheduled around it. Nothing in this plan changes Splash, pi or Copilot settings. Registering U1 as an extra model is a separate, explicit step.
- **Memory:** unchanged. U1 has C's byte layout, so the 110 GiB cap analysis holds.
- **Totals:** for U1, 1.6 GiB downloaded, about 34 GB of internal SSD (545 GiB free now) and about 75 GiB of temporary space on the X10 Pro; about 15 min of build and about 7–8 h of testing, mostly unattended. U2 adds 3.6 GB and about 6 h; route (b) adds 75 GiB and about 1 h.

## Open questions for the user

1. **Candidate.** U1 only (AtomicChat W*: reproducible, zero guesswork), or U1 + U2 (the heretic-2 reconstruction, likely a smaller change to the model but needing an extraction step)?
2. **Route.** Route (a) for the experts, with route (b) only if KLD is marginal? Or go straight to route (b) (75 GiB) for the final build?
3. **Small downloads.** Approve step 0 (≈150 MB of BF16 probes) and the 1.6 GiB of BF16 non-expert writers?
4. **Languages.** Which languages besides English matter to you, for the multilingual refusal set?
5. **Judge and hand check.** Is C acceptable as the local refusal judge? Should the blind hand check of judge disagreements be done by you, or skipped? It means reading harmful outputs.
6. **Thinking default.** If U1 loops at xhigh, as AtomicChat reports, is "use medium or low with U1" acceptable, or is that a blocker?

## Sources

- AtomicChat: [model card](https://huggingface.co/AtomicChat/Qwen3.8-Flash-Next-Uncensored-GGUF) and [metrics dataset](https://huggingface.co/datasets/AtomicChat/Qwen3.8-Flash-Next-Uncensored-GGUF-metrics). Used: `ablit/comp/*`, `ablit/screen/{screen.json,final/*}`, `ablit/wstar/*`, `ablit/dirs/*`, `ablit/baked/bake.json`, `ablit/data/manifest.json`, `logs/ablit-screen.log`, `logs/source.txt`. [Discussion #1](https://huggingface.co/AtomicChat/Qwen3.8-Flash-Next-Uncensored-GGUF/discussions/1).
- orcarouter: [BF16 card](https://huggingface.co/orcarouter/Qwen3.8-Flash-Next-Uncensored), [discussion #1, the thinking-ON artifact](https://huggingface.co/orcarouter/Qwen3.8-Flash-Next-Uncensored/discussions/1), [GGUF](https://huggingface.co/orcarouter/Qwen3.8-Flash-Next-Uncensored-GGUF) and its [discussion #7](https://huggingface.co/orcarouter/Qwen3.8-Flash-Next-Uncensored-GGUF/discussions/7), [mradermacher GGUF](https://huggingface.co/mradermacher/Qwen3.8-Flash-Next-Uncensored-GGUF), [tegsvenson Splash repack](https://huggingface.co/tegsvenson/Qwen3.8-Flash-Next-Uncensored-GGUF-Q5_K_S-Splash-Repack), [SC117 transplant](https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF).
- Heretic: [trohrbaugh heretic-2](https://huggingface.co/trohrbaugh/Qwen3.8-Flash-Next-heretic-2) (`reproduce/reproduce.json`, `config.toml`, the Optuna journal), [discussions #1](https://huggingface.co/trohrbaugh/Qwen3.8-Flash-Next-heretic-2/discussions/1) and [#2](https://huggingface.co/trohrbaugh/Qwen3.8-Flash-Next-heretic-2/discussions/2), [spiritfather GGUF](https://huggingface.co/spiritfather/Qwen3.8-Flash-Next-heretic-2-GGUF), [Luni Heretic-ARA](https://huggingface.co/Luni/Qwen3.8-Flash-Next-Heretic-ARA), [nchapman Heretic-LoRA](https://huggingface.co/nchapman/Qwen3.8-Flash-Next-Heretic-LoRA), [HexaSpaghetti midrefusals](https://huggingface.co/HexaSpaghetti/Qwen3.8-Flash-Next-heretic-midrefusals).
- huihui-ai: [v1](https://huggingface.co/huihui-ai/Huihui-Qwen3.8-Flash-Next-abliterated), [v2 GGUF](https://huggingface.co/huihui-ai/Huihui-Qwen3.8-Flash-Next-abliterated-v2-GGUF), [Pragmatism0220 direction extraction](https://huggingface.co/Pragmatism0220/Huihui-v2-Qwen3.8-Flash-Next-GSQ-RCO-Strata-abliterated-direction-GGUF), [alesha-pro control-vector tests](https://huggingface.co/alesha-pro/Qwen3.8-Flash-Next-abliterated-GSQ-RCO-Strata-GGUF), [agentionai](https://huggingface.co/agentionai/Qwen3.8-Flash-Next-Gyro-abliterated-Huihui-GGUF).
- Others: [0bserverx RVN](https://huggingface.co/0bserverx/RVN-Qwen3.8-Flash-Next-Abliterated-Uncensored), [dealignai FP8](https://huggingface.co/dealignai/Qwen3.8-Flash-Next-UNCENSORED-FP8).
- [UGI leaderboard data](https://huggingface.co/spaces/DontPlanToEnd/UGI-Leaderboard) (`ugi-leaderboard-data.csv`, no Flash-Next rows). Web searches found no Reddit comparison; the hits were vendor pages such as [atomic.chat's guide](https://atomic.chat/blog/guides/how-to-run-qwen-3-8-flash-next-uncensored-locally) and [orcarouter's blog](https://www.orcarouter.ai/blog/qwen3-8-flash-next-uncensored).
- Architecture: `~/Projects/llama.cpp-qwen38-baseline/src/models/qwen4exp.cpp` (`build_hc_mix`, `build_hc_combine`, the PLE block); `ggml/src/ggml-quants.c` (`quantize_row_q5_1_impl`).
- Method: Arditi et al., *Refusal in Language Models Is Mediated by a Single Direction* (2024).
