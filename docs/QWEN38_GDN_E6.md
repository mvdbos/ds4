# Qwen3.8 GDN attribution and existing NSG screen — E6

2026-10-09. **Decision: hold shared-key-head staging and keep the existing default.** The synchronized observer isolated a substantial recurrent-scan bucket, but did not measure physical q/k traffic or load stalls. No shared-staging kernel was implemented. A separate screen of the existing NSG2 launch geometry passed exact numerical checks and showed small whole-model gains, with flat, negative and sign-mixed individual windows. That evidence does not establish a robust no-regression default. No E6 inference change or PR was applied to `local-changes`.

This completes E6 attribution and the bounded existing-geometry screen. It does not qualify a new release path. The [optimization plan](QWEN38_PREFILL_OPTIMIZATION_PLAN.md) requires preservation of representation, operation/reduction order, chunk geometry and recurrent state. [AGENT.md](../AGENT.md) requires correctness before speed and protection of the other backends. Passing the numerical screen is necessary; it does not replace performance, state, decode or lifecycle qualification.

## Baseline and evidence identities

The experiment used the resident Q4 whole-model Metal baseline on the local M5 machine, HEAD `257e18c80624abdf2d672ffec881f558dd35f509`, branch `local-changes`. [PLE prefetch #1154](https://github.com/antirez/ds4/pull/1154) and [Q4 register reuse #1198](https://github.com/antirez/ds4/pull/1198) are baseline work; their gains are not E6 gains. The rejected [E4 cache](QWEN38_PLE_CACHE_E4.md) and [E5 scheduling](QWEN38_EXPERT_SCHEDULING_E5.md) candidates were absent.

| Source | SHA256 |
| --- | --- |
| `ds4.c` | `373b795376b1a9cdc636bf5497fb036907235fd4df8a46b2d6199829e718d753` |
| `ds4_metal.m` | `8fe598fa01d82abe9a191964434bae27af6d77d9ab7e3cda57fe05622c2721ff` |
| `metal/qwen4.metal` | `dff0b9e48e5d55b68a818d4ccc28ea3468ecd464b8eff83cf426dcb9a102b4cf` |
| Observer `ds4_e6_probe.c` | `a63858aa8631a486b74717d3c26ad9951ceb76db3858a541565039d486ae162b` |
| Observer `ds4_metal_e6_probe.m` | `c2c3097d5630fc24a635f1934f5f4e0a48ebc16eb6c8edec41794fd8b4b074a5` |
| Uninstrumented `ds4-bench-e6-control` | `eba425683c4a00904f3233b9bc00d2e6633eadfd78fa58e58571786ce9876e18` |
| Recurrent oracle source | `99b9d6f1610c4246054eaf440b90812667f15d01d7a63bad1db58689b49b3842` |
| Recurrent oracle binary | `6d8008f9be7435810c11581314e41548ab6979ad1d7e254fd212b9a53532bb8e` |

The artifact was `gguf/Qwen3.8-Flash-Next-Q4.gguf`, Q4_K gate/up and MXFP4 down, vocabulary248320, native context262144 and prefill chunk8192. Model provenance follows the frozen E5 file identity; this experiment did not rehash the large GGUF. Exact hook and fixture identities are retained in the [observer manifest](../speed-bench/results/2026-10-09-qwen38-e6/diagnostics/source-manifest.json) and [recurrent manifest](../speed-bench/results/2026-10-09-qwen38-e6/recurrent/source-manifest.json). Per-run manifests pin binary, runtime shader, input and schedule identities. Root centralized every build and GPU/model/server execution; preparing agents performed isolated source and offline analysis work.

Inputs were a frozen public-code fixture, synthetic public-code agent history and `speed-bench/promessi_sposi.txt`. The same-binary screen input SHA256 values were code `373b795376b1a9cdc636bf5497fb036907235fd4df8a46b2d6199829e718d753`, agent `185d04c64bfb91c7e308d9ea1ff28fca44281522084da8bd363a2fa4f8723422`, and prose `f53e0d80cb2d4492d24ebd63c7000c397b16ae70f9bf09b3763e5d8323ec209f`. No private conversation was used.

## Attribution, with the observer excluded from acceptance timing

The copied observer instruments ordinary `qwen4_graph_linear` prefill with T>8, covering36 linear-attention layers. It separates qkv, gate, alpha, beta and output dense projections; convolution; preparation; recurrent scan; and normalization/gating. Prior graph work is drained before the first clock and reported separately. Each original operation is followed by an explicit completion boundary, and the next clock starts after encoder restart. File opening and JSON output are outside the buckets. Warmup is skipped through `DS4_E6_WARMUP_ACTIVE=1`.

These buckets include host encoding and waits and change graph overlap. They are synchronized attribution, not GPU-only time, acceptance throughput, occupancy or physical load-stall measurements. The copied Metal host records actual dispatch metadata while calling the original operation with the same arguments and return value. The runtime shader is unchanged; reversing the hooks recovers the original source bytes.

Each short case had a disposable warmup, a fresh measured session at16384 tokens and live appends512/2048/8192, giving frontiers16384→16896→18944→27136. The long code case used131072→131584→133632→141824. All four observer cases were compared with the matching frozen E5 uninstrumented controls: **1224 ordered layer/chunk records and16 complete finite, byte-exact vocabulary frontiers**, comparing15,892,480 float32 bytes. The mocked observer host fixture also passed. Full records, strict metadata checks and comparisons are in [attribution results](../speed-bench/results/2026-10-09-qwen38-e6/analysis/all.md) and [JSON](../speed-bench/results/2026-10-09-qwen38-e6/analysis/all.json).

Representative totals across36 layers:

| Case / appended tokens | Dense projections ms | Conv+prep ms | Scan ms | Norm/gate ms | Total GDN ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Code /512 | 90.400 | 20.776 | 30.176 | 8.978 | 150.330 |
| Code /2048 | 246.913 | 63.326 | 90.771 | 17.582 | 418.592 |
| Code /8192 | 830.032 | 154.914 | 370.678 | 50.827 | 1406.451 |
| Agent /8192 | 926.053 | 164.384 | 384.279 | 51.040 | 1525.756 |
| Prose /8192 | 878.338 | 157.348 | 375.512 | 50.131 | 1461.329 |
| Long code, final /8192 | 819.258 | 153.697 | 380.472 | 50.681 | 1404.108 |

The code8192 scan is26.4% of its synchronized GDN total. Comparing370.678ms with the earlier original whole-append5.475s suggests the scan is a limited part of request time, but cannot supply a precise additive speedup bound because the observer changes execution. Layers and chunks are not independent repetitions. Differences between corpora and positions cannot be assigned to context length alone.

## Actual scan geometry and the staging hold

The [source audit](../speed-bench/results/2026-10-09-qwen38-e6/source-audit.md) found the release shape Hk16/Hv48/D128. State is `[value-head][dv][dk]`; each SIMD group owns four value rows, and each lane owns four key coordinates. Its state stays live through the token recurrence. Each token retains the original decay, four key-dot reductions, delta/update, four query-dot reductions and snapshot order. Heads `h`, `h+16`, `h+32` share a key head; adjacent heads do not.

On M5 the existing r4 prefill default is NSG1: grid[32,48,1], threadgroup[32,1,1], zero threadgroup scratch. Existing NSG2/4/8 group independent value-row SIMD groups of the **same value head**, producing grids[16/8/4,48,1] and threadgroups[64/128/256,1,1]. They do not stage shared q/k. The source-level persistent16 state floats per lane and temporary values are not measured register allocation or occupancy. The retained M3 Ultra NSG4 policy was not changed or qualified on that device here.

The plan's shared-key-head hypothesis refers to the pinned [Strata GDN source](https://github.com/Niko1221/Strata/blob/fb58e0dbc8399662c0e47c76578c6e878b14f6cf/src/prefill/gdn_rec_parity.cu). This experiment makes no donor speed or physical-traffic claim. Repeated operands in the Metal source do not establish repeated DRAM reads: compiler and cache behavior remain unmeasured. Cooperative staging would introduce resource costs and threadgroup barriers, with inactive-tail participation required. Since no physical q/k-load mechanism was established, there is no staging implementation, numerical reformulation or staging performance result.

## Exact existing-geometry oracle and micro-screen

The isolated [recurrent harness](../speed-bench/results/2026-10-09-qwen38-e6/recurrent/README.md) uses the frozen original Metal host and shader, reusing kernel-test allocation helpers. NSG1 writes the oracle; NSG2/4/8 compare against it. Inputs are bounded deterministic scan operands, not captured normalized model tensors. Every arm starts from finite **nonzero full recurrent state**. Before warmup, sentinel checks require written, finite, nonzero outputs and changed state. All output rows, final state and first/second-token snapshots are compared bytewise, with16-float guards on each tensor. An absent second snapshot remains sentinel for T1.

The exact matrix passed **16 cases×4 NSG arms=64 arms**: tails1–9, normal and exact-verification T3,8191/8192/8193, split8193 at chunk8192, split8192 at chunk512 and9 one-token dispatches. Synthetic offsets included offset+T=262144. These test same-schedule geometry equality, not full-model native-context planning or disk restore. T1/2 retain decode NSG1; normal T3–8 use the generic scan. Only T>8 and exact-verification T3 exercise prefill r4 grouping, so passing small tails is not a decode-performance result.

The micro-screen had two reverse-order blocks with original NSG1 pre/post anchors: block1 used20 batched scans and block2 used100. Each timed sample is one serial command batch after one outside-clock state reset; repetitions advance state and are not independent trials. Timing includes host wrapper work and the final wait, excludes snapshot writes, and is not whole-model throughput.

| Tokens | NSG2 throughput change, B1 / B2 | NSG4, B1 / B2 | NSG8, B1 / B2 |
| --- | --- | --- | --- |
| 2048 | +1.26% / +1.91% | +2.37% / +1.76% | +0.58% / +0.35% |
| 8192 | +9.34% / +7.32% | +8.74% / +5.45% | +4.58% / +3.32% |

NSG2's8192 descriptive geometric mean was+8.33%. T512 block1 had−32.78% original pre/post time drift and inconsistent arm results; it supports no robust small-tail gain. Different batch durations expose the two blocks to different clock noise. [Raw micro-screen analysis](../speed-bench/results/2026-10-09-qwen38-e6/analysis/nsg-screen.md) reports all samples and limits, without a confidence interval.

## Same-binary whole-model NSG1/2 screen

Root next used the same **uninstrumented** benchmark binary and unchanged shader with only existing `DS4_QWEN4_GDN_PREFILL_NSG=1/2` differing. Code had one ABBA and one BAAB block; agent and prose had one ABBA block each. Every arm used the same fresh16384 prefix and live512/2048/8192 appends. Generation was zero. **All64 arm/frontier observations were finite and byte-exact**, comparing63,569,920 float32 bytes: code32, agent16, prose16. This is complete frontier-logit equality, not a serialized-state or decode comparison.

Positive throughput change means faster:

| Workload | Blocks | Fresh16384 | Append512 | Append2048 | Append8192 | All four windows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Code | 2 | +0.062% | +1.367% | +0.461% | +1.880% | +0.692% |
| Agent | 1 | +0.415% | +2.008% | +1.340% | +1.561% | +0.885% |
| Prose | 1 | +0.812% | +0.639% | +1.428% | −0.133% | +0.564% |

Code's fresh window was−0.383%/+0.509%; its2048 append was+2.258%/−1.305%; its8192 append was+3.043%/+0.731%. Thus a repeatable synthetic scan improvement did not produce a uniform whole-model prefill improvement. Agent/prose have only one ordered block each. Within each block the ratio uses arithmetic-mean durations; code's across-block values are geometric means of matched ratios. Workloads are not pooled. Durations are reconstructed from CSV rates rounded to0.01tok/s. No confidence interval, equivalence margin or stationarity claim is made.

Complete manifests, durations and individual windows: [code](../speed-bench/results/2026-10-09-qwen38-e6/analysis/code16-model.md), [agent](../speed-bench/results/2026-10-09-qwen38-e6/analysis/agent16-model.md), [prose](../speed-bench/results/2026-10-09-qwen38-e6/analysis/text16-model.md). The analysis helper reports the actual block count; the corresponding lightweight guards passed.

## Qualification not executed and final disposition

There is no retained new source/default candidate. NSG2 was **not** qualified for full-model128K/native246K frontiers, ordinary long generation, checkpoint/state payload round trips, MTP rejection/rollback orchestration, vision, cancellation/concurrency, SSD streaming, distributed/CUDA backends or an RSS/lifecycle soak. The long observer run used baseline NSG1. Synthetic near-native offsets, snapshots and verification T3 cannot substitute for these release gates. Prior E4/E5 baseline gates do not qualify NSG2. Existing `test_gdn`'s nonzero-history double-reference tolerance is supplementary and cannot authorize drift in a future front-end change.

Shared-head staging remains **transferable but unmeasured, held for lack of a demonstrated physical load mechanism**. Existing NSG2 is **locally screened and exact within the stated scope, held from default qualification** because whole-model gains are small and frontier results are inconsistent. The default, arithmetic, shader, model representation and baseline patch set remain unchanged.

## Reproduction records

Evidence is under ignored `speed-bench/results/2026-10-09-qwen38-e6/`. These commands describe root-owned executions; they are not automatic rerun instructions while another model is active.

```sh
make -f Makefile -f speed-bench/results/2026-10-09-qwen38-e6/e6.mk \
  -f speed-bench/results/2026-10-09-qwen38-e6/diagnostics/probe.mk \
  e6-capture e6-capture-cpu-test
python3 speed-bench/results/2026-10-09-qwen38-e6/run_profile.py \
  capture-code16-v1 --probe --corpus code --schedule
make -f Makefile \
  -f speed-bench/results/2026-10-09-qwen38-e6/recurrent/recurrent.mk e6-gdn-oracle
python3 speed-bench/results/2026-10-09-qwen38-e6/recurrent/run_nsg.py \
  screen-b1 --block 1 --suite screen --reps 20
python3 speed-bench/results/2026-10-09-qwen38-e6/recurrent/run_nsg.py \
  screen-b2 --block 2 --suite screen --reps 100
python3 speed-bench/results/2026-10-09-qwen38-e6/recurrent/run_nsg.py \
  exact-v1 --suite exact
```

The [profile runner](../speed-bench/results/2026-10-09-qwen38-e6/run_profile.py) records individual whole-model arms through `--corpus code|agent|text --schedule --nsg 1|2`; the retained manifests provide each actual case name/order. Runtime shader paths are explicitly pinned. The [analysis instructions](../speed-bench/results/2026-10-09-qwen38-e6/analysis/README.md) reproduce the strict observer, oracle and whole-model comparisons from existing files without inference. Source manifests and build logs preserve provenance; inherited credential values are excluded from saved environment manifests.
