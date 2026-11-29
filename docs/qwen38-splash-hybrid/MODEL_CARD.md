---
license: other
license_name: qwen-community-1.0
license_link: LICENSE
base_model:
- Qwen/Qwen3.8-Flash-Next
tags:
- gguf
- qwen4exp
- splash
- apple-silicon
- mixed-precision
- quantized
pipeline_tag: image-text-to-text
---

# Qwen3.8-Flash-Next-Q5-Splash (GGUF)

This is a mixed-precision GGUF of [Qwen/Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) (revision `de4b8e4d`), built for the [Splash](https://github.com/incoai/splash) runtime on Apple silicon. It pairs Q5-class routed experts with Q8_0 attention, shared experts and head, and keeps the **per-layer n-gram table in its original BF16**.

The experts sit between Unsloth's two nearest dynamic quants. Gate/up use the same types as [UD-Q5_K_XL](https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF/tree/main/UD-Q5_K_XL), and down uses the same types as [UD-Q4_K_XL](https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF/tree/main/UD-Q4_K_XL). The n-gram table is lossless, where those quants ship it as IQ4_NL and Q8_0. In the same Splash harness it has 15% lower mean KL than UD-Q5_K_XL, with equal top-1, while using about 10 GiB less memory. See [Compared with Unsloth's dynamic quants](#compared-with-unsloths-dynamic-quants).

It fits a 128 GB Mac with a full 256K context: about 87 GiB of resident weights, with the n-gram table streamed from SSD.

## What is in it

| Part | Format | Source |
|---|---|---|
| Routed experts, gate/up (48 layers) | Q5_K, Q6_K in layer 2 | Unsloth imatrix quant, via [Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF](https://huggingface.co/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF) `Q5-PLE8` @ `e20868ef` |
| Routed experts, down (48 layers) | Q5_1, Q8_0 in layers 2, 4, 30, 46, 47 | same |
| Attention, GDN, shared experts, output head | Q8_0 | Q8_0 of the official weights |
| QSA indexer Q/K projections (12 layers) | F32, exact to the official BF16 values | official checkpoint |
| Hyper-connection injection matrices | F32, exact to the official BF16 values | official checkpoint |
| Hyper-connection up/down | F16 (Splash loads these as Q8_0) | F16 of the official weights |
| Per-layer n-gram table (`per_layer_token_embd`, 320M × 160) | **BF16, unquantized** | official checkpoint |
| Token embedding | BF16 | official checkpoint |
| MTP block (`blk.48`) | Q4_K/MXFP4 experts; kept, unused by Splash | — |

The expert tensors were copied byte for byte from the donor. Each was decoded and checked against the official BF16 weights: 3 experts per tensor, plus one per tensor again after the build.

## Quality

Measured in Splash 1.7.3's production runtime (`teacher-logits`; BF16 KV, FP32 state), against BF16 reference logits.

> **How to read these numbers.** Quantizing a model makes it smaller by storing its weights with fewer bits, which changes its predictions slightly. These tests feed the same text to this model and to the full-precision (BF16) original, and compare their predictions for each next word.
> - **KL divergence** measures how far the two predictions are apart. 0 means identical, and lower is better.
> - **Top-1 agreement** is how often both models pick the same most likely next word.

| Measure | This model |
|---|---:|
| Mean KL vs BF16 (24 cases, 37,236 positions)¹ | 0.0638 |
| 99% / 99.9% KL | 0.89 / 5.31 |
| Top-1 agreement with BF16 | 93.7% |
| Multi-needle recall, 64K/200K/250K, code and prose (72 questions) | 0.969 |
| Agent replay, 11 real coding-agent turns at 20K–210K tokens: well-formed tool calls | 11/11 |
| DeepSWE `kombu-virtual-queue-dead-lettering`, pi agent, mean of 3 seeds: target tests passed² | 68.7 of 76 |

¹ The references are BF16 logits from [jyohukuchan/qwen38-flash-next-bf16-logits](https://huggingface.co/datasets/jyohukuchan/qwen38-flash-next-bf16-logits) (21 cases: code, agent, prose, WikiText-2) and [nitinpanj/Qwen3.8-Flash-Next-reference-logits](https://huggingface.co/nitinpanj/Qwen3.8-Flash-Next-reference-logits) (3 Splash passages). KL is computed in FP64 over the 248,077 valid token ids.
² One task, three seeds: a smoke test that the model works in an agent loop, not a benchmark score.

KL is lowest on prose, Chinese and Japanese text, and agent-style code (0.015–0.03). It is highest on SQL, Python, one WikiText-2 passage and long 4K code (0.11–0.13).

## Compared with Unsloth's dynamic quants

[unsloth/Qwen3.8-Flash-Next-GGUF](https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF) (Dynamic v3.1) is the closest public reference. Its UD-Q4_K_XL and UD-Q5_K_XL, as shipped, were run through the same harness as [Quality](#quality): Splash 1.7.3 `teacher-logits` with the same 24 cases and BF16 references. Each was paired per case against this model.

> **Why this card doesn't quote Unsloth's own KL numbers.** Unsloth publishes KL scores for its quants, but measured with its own tools on its own text. KL depends strongly on what text is tested and how, so scores from different setups can't be put side by side. It's like comparing marks from two different exams. Here, all three models took the same exam: the same runtime, the same 24 texts, the same reference, compared text by text.

| | UD-Q4_K_XL | **This model** | UD-Q5_K_XL |
|---|---:|---:|---:|
| Mean KL vs BF16 | 0.0869 | **0.0638** | 0.0751 |
| Mean KL relative to this model (95% CI)¹ | +36% (+11% to +62%) | — | +18% (+3% to +32%) |
| 99% / 99.9% KL | 1.48 / 5.50 | 0.89 / 5.31 | 1.16 / 4.94 |
| Top-1 agreement with BF16 | 92.50% | 93.69% | 93.62% |
| Top-1 relative to this model (95% CI)¹ | −1.2 pt (−1.7 to −0.8) | — | −0.1 pt (−0.4 to +0.2) |
| Cases with lower KL than this model | 4 of 24 | — | 13 of 24 |

¹ Case-block bootstrap over the 24 cases (10,000 resamples), weighted by positions.

**Against UD-Q5_K_XL the result is close and mixed.** This model has 15% lower mean KL, and the interval excludes zero. Top-1 is equal within noise, and UD-Q5_K_XL has the lower 99.9% KL. Per case it is nearly even: UD-Q5_K_XL is lower on 13 of 24, including all four prose cases, SQL and Python. This model is lower on 11: Rust, agent code, structured text, 4K code, the long Splash passage and six of the ten WikiText-2 passages. Its wins are larger and on longer cases, which is why the position-weighted mean favours it.

**Against UD-Q4_K_XL this model is clearly better:** 27% lower mean KL, 1.2 points more top-1, and lower KL on 20 of 24 cases.

How they differ (tensor types read from the GGUF headers):

| | UD-Q4_K_XL | **This model** | UD-Q5_K_XL |
|---|---|---|---|
| Routed experts, gate/up | Q4_K (Q5_K in 1 layer) | **Q5_K** (Q6_K in 1 layer) | Q5_K (Q6_K in 1 layer) |
| Routed experts, down | Q5_1 (Q8_0 in 5 layers) | **Q5_1** (Q8_0 in 5 layers) | Q8_0 |
| Attention, GDN, shared experts, head | Q8_0 | Q8_0 | Q8_0 |
| Per-layer n-gram table | IQ4_NL | **BF16** | Q8_0 |
| Token embedding | Q8_0 | BF16 | Q8_0 |
| Model files | 111.3 GB | 197.8 GB (95.4 GB + 102.4 GB table) | 158.3 GB |
| Resident weights in Splash² | ~77 GiB | 86.9 GiB | ~97 GiB |
| Full 256K windows of KV at `--max-memory 110G`² | 4 | 2 | 1 |

² For the Unsloth quants, estimated from their GGUF headers with the byte model that reproduces this model's measured 86.9 GiB. Window counts assume about 6.3 GiB of KV and state per full 256K session.

Sampled byte ranges of the attention and shared-expert tensors are identical to Unsloth's. The routed experts come from an Unsloth imatrix quant via the donor, but their payloads differ from the current v3.1 files.

## Speed and memory (M5 Max, 128 GB)

| | This model |
|---|---:|
| Resident weights (Splash) | 86.9 GiB |
| Decode, 1,024 tokens at 4K / 128K depth | 124.5 / 107.9 tok/s |
| Cold prefill, 200K tokens | ~1,870 tok/s |
| DFlash2 draft acceptance, 4K / 128K | 0.42 / 0.38 |

At `--max-memory 110G`, Splash keeps about 18 GiB for KV cache: two full 256K windows, or three 200K sessions. Host-available memory dipped to 7.6 GiB in a worst-case run (several cached 200K–256K sessions plus a cold 256K request), with normal memory pressure and no swap. Lower `--max-memory` for more host headroom.

## Files

| File | Size | Contents |
|---|---:|---|
| `Qwen3.8-Flash-Next-Q5-Splash-00001-of-00003.gguf` | 48.0 GB | metadata, tokenizer, layers 0–24 (first 635 tensors) |
| `Qwen3.8-Flash-Next-Q5-Splash-00002-of-00003.gguf` | 47.4 GB | layers 24–47 and the MTP block (620 tensors) |
| `Qwen3.8-Flash-Next-Q5-Splash-00003-of-00003.gguf` | 102.4 GB | the BF16 per-layer n-gram table alone (one tensor, 95.4 GiB) |
| `mmproj-Qwen3.8-Flash-Next-Splash.gguf` | 1.5 GB | vision projector (`clip`, `qwen3vl_merger`, F32/F16 tensors), the one used in testing |
| `dflash2/` | 1.2 GB | the [incoai/Qwen3.8-Flash-Next-DFlash2](https://huggingface.co/incoai/Qwen3.8-Flash-Next-DFlash2) draft @ `a22a1744`, unmodified, Apache-2.0 (`dflash2/LICENSE-dflash2`) |
| `MANIFEST.json` | | SHA-256 of every file, the per-tensor SHA-256 of every payload, the recipe and revisions |
| `LICENSE` | | Qwen Community License 1.0 |

The model is a llama.cpp-style split GGUF (`split.no`, `split.count`, `split.tensors.count`; whole tensors per part). The n-gram table is a single 95.4 GiB tensor, so it needs a part of its own. The parts hold the same 1,256 tensors as the single-file build that was evaluated, with identical names, types, shapes and payload bytes.

## Use with Splash

Tested with Splash 1.7.3 and the included DFlash2 draft. Download the repository, then point Splash at the folder (or at any part), the projector and the draft:

```sh
hf download mvdbos/Qwen3.8-Flash-Next-Q5-Splash-GGUF --local-dir ~/Models/Qwen3.8-Flash-Next-Q5-Splash-GGUF
M=~/Models/Qwen3.8-Flash-Next-Q5-Splash-GGUF
splash serve --model local/Qwen3.8-Flash-Next-Q5-Splash \
  --model-dir "$M" \
  --mmproj "$M/mmproj-Qwen3.8-Flash-Next-Splash.gguf" \
  --draft-model "$M/dflash2" \
  --offline --max-memory 110G --max-context 262144 --kv-format bf16 --idle-release off \
  --default-reasoning-effort medium --max-cache-disk 200G --persistent-cache
```

In the Splash app, choose **Add Model from This Mac…** and select the downloaded folder, then set its projector and draft to the files above. The app names a local model after the folder or file you add, so a folder named `Qwen3.8-Flash-Next-Q5-Splash` is served as `local/Qwen3.8-Flash-Next-Q5-Splash`. If you add a single part instead, the name includes `-00001-of-00003`.

`--model-dir` takes the folder, which holds the three parts of one name beside the projector, or any one part. The other parts must lie beside it. `--model` only names the model in the API. Splash links the files in place and makes no network request. The flags after `--offline` are the settings used for every number above. Without `--draft-model`, Splash looks for the family's released draft in the Hugging Face cache instead. Without `--mmproj`, the model serves text only. Files over 50 GB download through `hf_xet`, which recent `huggingface_hub` releases install by default.

**Compatibility:** other GGUF runtimes are not tested. The file uses the `qwen4exp` architecture with Q5_1, Q5_K, Q6_K, Q8_0, F16, F32 and BF16 tensors, plus Q4_K and MXFP4 in the unused MTP block.

## Limits

- **Not measured:** concurrent long requests, images at full context, and multi-hour agent sessions.
- **The two KL references are different setups:** one is exllamav3 BF16 output, the other Splash's own CPU reference. Absolute KL values depend on the harness.
- **A different runtime or version may differ:** Splash re-quantizes the hyper-connection matrices at load, and engine updates can change numerics.

## Provenance and license

- **Base model:** Qwen/Qwen3.8-Flash-Next @ `de4b8e4d43b917e7706784d8bb445c9af86a3540`, under the Qwen Community License 1.0 (included as `LICENSE`). This model is a derivative and carries the same license.
- **Expert tensors:** from the Unsloth-quantized body published in Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF @ `e20868ef27d5c2ecd19fe66e7403b2e7d8249f50`.
- **Build:** a header rewrite plus payload transplant, then a compact repack into split parts. All 144 transplanted expert tensors and the 120 indexer and injection tensors are listed with their sources and SHA-256 values in `MANIFEST.json`, next to the SHA-256 of all 1,256 payloads.
- **DFlash2 draft (`dflash2/`):** incoai/Qwen3.8-Flash-Next-DFlash2 @ `a22a1744e85c17364dcc54a6a420af7135d4c7f6`, under Apache-2.0, redistributed unchanged.
- **Not affiliated** with Qwen, Unsloth or incoai.
