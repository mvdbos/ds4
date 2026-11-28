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

## Use with Splash

Tested with Splash 1.7.3 and the [incoai/Qwen3.8-Flash-Next-DFlash2](https://huggingface.co/incoai/Qwen3.8-Flash-Next-DFlash2) draft. Settings used for every number above:

```text
--max-memory 110G --max-context 262144 --kv-format bf16 --idle-release off
--default-reasoning-effort medium --max-cache-disk 200G --persistent-cache
```

The vision projector used in testing is included: `mmproj-Qwen3.8-Flash-Next-Splash.gguf`, 1.5 GB, F32/F16 tensors, `qwen3vl_merger`.

**Compatibility:** other GGUF runtimes are not tested. The file uses the `qwen4exp` architecture with Q5_1, Q5_K, Q6_K, Q8_0, F16, F32 and BF16 tensors.

## Limits

- **Not measured:** concurrent long requests, images at full context, and multi-hour agent sessions.
- **The KL references are not identical setups:** one is exllamav3 BF16 output, the other Splash's own CPU reference. Absolute KL values depend on the harness; the Q4-versus-this-model comparison is paired.
- **A different runtime or version may differ:** Splash re-quantizes the hyper-connection matrices at load, and engine updates can change numerics.

## Provenance and license

- **Base model:** Qwen/Qwen3.8-Flash-Next @ `de4b8e4d43b917e7706784d8bb445c9af86a3540`, under the Qwen Community License 1.0 (included as `LICENSE`). This model is a derivative and carries the same license.
- **Expert tensors:** from the Unsloth-quantized body published in Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF @ `e20868ef27d5c2ecd19fe66e7403b2e7d8249f50`.
- **Build:** a header rewrite plus payload transplant. All 144 changed tensors are listed with their SHA-256 values in `MANIFEST.json`.
- **Not affiliated** with Qwen, Unsloth or incoai.
