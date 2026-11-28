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

This is a mixed-precision GGUF of [Qwen/Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) (revision `de4b8e4d`), built for the [Splash](https://github.com/incoai/splash) runtime on Apple silicon. It pairs Q5-class routed experts with Q8_0 attention, shared experts and head, and the **original BF16 per-layer n-gram table**. On the evaluation below, it halves the KL divergence of a Q4 build against BF16 while keeping long-context recall, tool calling and decode speed.

It fits a 128 GB Mac with a full 256K context: about 87 GiB of resident weights, with the n-gram table streamed from SSD.

## What is in it

| Part | Format | Source |
|---|---|---|
| Routed experts, gate/up (48 layers) | Q5_K, Q6_K in layer 2 | Unsloth imatrix quant, via [Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF](https://huggingface.co/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF) `Q5-PLE8` @ `e20868ef` |
| Routed experts, down (48 layers) | Q5_1, Q8_0 in layers 2, 4, 30, 46, 47 | same |
| Attention, GDN, shared experts, output head | Q8_0 | Q4 Splash build |
| QSA indexer Q/K projections (12 layers) | F32, exact to the official BF16 values | official checkpoint |
| Hyper-connection injection matrices | F32, exact to the official BF16 values | official checkpoint |
| Hyper-connection up/down | F16 (Splash loads these as Q8_0) | Q4 Splash build |
| Per-layer n-gram table (`per_layer_token_embd`, 320M × 160) | **BF16, unquantized** | official checkpoint |
| Token embedding | BF16 | official checkpoint |
| MTP block (`blk.48`) | kept, unused by Splash | Q4 Splash build |

The donor tensors were copied byte for byte. Each changed tensor was decoded and checked against the official BF16 weights: 3 experts per tensor, plus one per tensor again after the build. Every unchanged tensor is byte-identical to the Q4 build it started from.

## Quality

The measurements were run in Splash 1.7.3's production runtime (`teacher-logits`; BF16 KV, FP32 state). Each was paired against the Q4 build this model replaces. That build has Q4_K gate/up and MXFP4 down experts, with everything else identical.

| Measure | Q4 build | **This model** |
|---|---:|---:|
| Mean KL vs BF16 (24 cases, 37,236 positions)¹ | 0.1387 | **0.0638** (−54%, 95% CI −0.111 to −0.044) |
| Top-1 agreement with BF16 | 90.9% | **93.7%** |
| Cases where KL got worse | — | 0 of 24 |
| Multi-needle recall, 64K/200K/250K, code and prose (72 questions) | 0.969 | 0.969 |
| Agent replay, 11 real coding-agent turns at 20K–210K tokens: well-formed tool calls | 11/11 | 11/11 |
| DeepSWE `kombu-virtual-queue-dead-lettering`, pi agent, 3 seeds: target tests passed (of 76)² | 66.0 | 68.7 |

¹ The references are BF16 logits from [jyohukuchan/qwen38-flash-next-bf16-logits](https://huggingface.co/datasets/jyohukuchan/qwen38-flash-next-bf16-logits) (21 cases: code, agent, prose, WikiText-2) and [nitinpanj/Qwen3.8-Flash-Next-reference-logits](https://huggingface.co/nitinpanj/Qwen3.8-Flash-Next-reference-logits) (3 Splash passages). KL is computed in FP64 over the 248,077 valid token ids. The confidence interval comes from a case-block bootstrap.
² The coding difference is **not statistically significant** (seed-paired +2.7 ± 4.9 tests). One cluster of 8 TTL tests failed in every Q4 run; this model solved it once in three runs.

How the gain is distributed:
- **Smallest gains:** SQL (−15% KL) and Python (−30%).
- **Largest gains:** prose, WikiText-2 and agent-style text (around −60%).

## Speed and memory (M5 Max, 128 GB)

| | Q4 build | This model |
|---|---:|---:|
| Resident weights (Splash) | 67.8 GiB | 86.9 GiB |
| Decode, 1,024 tokens at 4K / 128K depth | 131.5 / 108.1 tok/s | 124.5 / 107.9 tok/s |
| Cold prefill, 200K tokens | ~1,930 tok/s | ~1,870 tok/s |
| DFlash2 draft acceptance, 4K / 128K | 0.37 / 0.32 | 0.42 / 0.38 |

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

The model is a llama.cpp-style split GGUF (`split.no`, `split.count`, `split.tensors.count`; whole tensors per part). The n-gram table is a single 95.4 GiB tensor, so it needs a part of its own. The parts hold the same 1,256 tensors as the single-file build that was evaluated. Each tensor's name, type, shape and payload bytes are identical. The single-file build carried 67 GB of unreferenced payloads from its in-place build; the repack drops them.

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

**Compatibility:** other GGUF runtimes are not tested. The file uses the `qwen4exp` architecture with Q5_1, Q5_K, Q6_K, Q8_0, F16, F32 and BF16 tensors.

## Limits

- **Not measured:** concurrent long requests, images at full context, and multi-hour agent sessions.
- **The KL references are not identical setups:** one is exllamav3 BF16 output, the other Splash's own CPU reference. Absolute KL values depend on the harness; the Q4-versus-this-model comparison is paired.
- **A different runtime or version may differ:** Splash re-quantizes the hyper-connection matrices at load, and engine updates can change numerics.

## Provenance and license

- **Base model:** Qwen/Qwen3.8-Flash-Next @ `de4b8e4d43b917e7706784d8bb445c9af86a3540`, under the Qwen Community License 1.0 (included as `LICENSE`). This model is a derivative and carries the same license.
- **Expert tensors:** from the Unsloth-quantized body published in Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF @ `e20868ef27d5c2ecd19fe66e7403b2e7d8249f50`.
- **Build:** a header rewrite plus payload transplant, then a compact repack into split parts. All 144 transplanted expert tensors and the 120 indexer and injection tensors are listed with their sources and SHA-256 values in `MANIFEST.json`, next to the SHA-256 of all 1,256 payloads.
- **DFlash2 draft (`dflash2/`):** incoai/Qwen3.8-Flash-Next-DFlash2 @ `a22a1744e85c17364dcc54a6a420af7135d4c7f6`, under Apache-2.0, redistributed unchanged.
- **Not affiliated** with Qwen, Unsloth or incoai.
