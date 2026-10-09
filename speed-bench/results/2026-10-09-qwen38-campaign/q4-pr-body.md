## What

Qwen NAX prefill currently reloads the same Q4_K header for each of eight
32-weight groups, and the same quant words for each low/high-nibble pair.
This change retains those registers in the gate/up and down lookahead loops:
the header reloads at a 256-weight superblock boundary and quant words reload
at each even group. Each new tile starts with the original complete load.

The dequantizer, arithmetic order, accumulators, barriers, expert ordering and
dispatch geometry are unchanged. Non-Q4 types call the original loader. There
is no additional buffer, production flag, model conversion or checkpoint
format change. The shared NAX templates cover half, float-activation and
compensated variants. Ordinary one-token GEMV kernels are unchanged.

Inspired by the Q4 register-reuse portion of StarForge commit
`08ea4d7eb2e780e2d31690766600880e8dea8718`; its other optimizations are excluded.

## Performance (Apple M5 Max, 128 GiB, Metal, Qwen3.8-Flash-Next-Q4)

macOS 26.6.2, AC/high-power mode, resident Q4 GGUF with Q4_K routed gate/up and
MXFP4 routed down. Fresh 16384-token prefill, 8192-token chunks, context
allocation 262144, 64 ordinary greedy decode tokens, batching off. Text prompt:
`speed-bench/promessi_sposi.txt`; second corpus: a frozen copy of `ds4.c`.

The measured patched-source host baseline was
`b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c`. **#1154 was already applied in both
arms; these gains are incremental to PLE prefetch.** Only the shader selected
before GPU initialization differed between arms.

| Measurement | Sequential runs / balanced blocks | Prefill throughput change | Ordinary decode change | Full frontier logits |
| --- | ---: | ---: | ---: | --- |
| Warmed text, fresh 16K | 16 / 4 | **+2.376%** | -0.061% | exact, 16/16 |
| Warmed C source, fresh 16K | 8 / 2 | **+2.274%** | -0.622% | exact, 8/8 |

Each process first warmed weights and a disposable complete prefill plus
64-token decode session, freed it, then measured fresh KV on the same engine.
There was only one live session/model process at a time. Weight warming alone
does not remove first-use specialized Metal pipeline compilation; the separate
session warmup does. Acceptance timing added no stage synchronization or state
dumps. Cold-process measurements are excluded from the estimates above.

ABBA/BAAB blocks compare mean B time / mean A time; the summary is the geometric
mean of block ratios, converted to throughput with `100 * (1 / ratio - 1)`.
Text block gains: +2.789%, +2.123%, +2.273%, +2.321%; code: +2.147%, +2.401%.
Conditional 95% block-bootstrap intervals: text **+2.172 to +2.660%**, code
**+2.147 to +2.401%**. These few-block intervals do not capture all host noise:
a warmed A/A block showed a false -1.83% difference, and text times drifted
approximately 6–7% first-to-last in each arm. No speedup at every context length
or MTP throughput improvement is claimed.

The executed per-arm benchmark command used a diagnostic copy of `ds4-bench`
that inserted the disposable session warmup described above. Paths normalized
below; `ds4-bench-warmed` and its generator are local experiment tooling, not
checked-in PR targets. `DS4_BENCH_DIAGNOSTIC_WARMUP` belongs to that tooling:

```sh
DS4_BENCH_DIAGNOSTIC_WARMUP=1 \
DS4_METAL_QWEN4_SOURCE=/tmp/qwen4-control.metal \
./ds4-bench-warmed --metal -m gguf/Qwen3.8-Flash-Next-Q4.gguf \
  --prompt-file speed-bench/promessi_sposi.txt \
  --ctx-start 16384 --ctx-max 16384 --step-mul 1 --step-incr 8192 \
  --ctx-alloc 262144 --prefill-chunk 8192 --gen-tokens 64 \
  --warm-weights --show-output --csv /tmp/control.csv \
  --dump-frontier-logits-dir /tmp/control-logits
# Repeat with the candidate shader and distinct output paths in ABBA/BAAB order.
```

For a stock-checkout before/after CSV check, use `./ds4-bench` with the same
model, prompt, context/chunk/generation settings and `--warm-weights`. Its first
prefill includes lazy pipeline creation, so it does not reproduce the fully
warmed estimate without the disposable-session insertion.

## Correctness and failure paths

The PR includes the new fixture in **`tests/test_qwen4_kernels.c`**, selected by
`DS4_TEST_QWEN4_RAW16_ONLY=1`. It runs the actual baseline and candidate shaders
in separate processes at the same NAX level, rather than comparing different
reduction variants or reimplementing the new load rule as its oracle.

- Covers both changed gate/up and down lookahead sites, NAX levels 0–6,
  Q4/Q4 at K512/2560, Q4/MXFP4, all-MXFP4 and IQ2XXS/Q2_K fallback paths.
- Distinct finite signed/zero Q4 scale/min headers expose accidental reuse
  across superblocks; random packed fields exercise low/high nibble selection.
- Shuffled routes and expert counts 0,1,7,8,9,15,16,17,31,32,33,63,64,65.
  Every stage requires finite, written, nonzero live output and unchanged
  reserved output slots/trailing write sentinels.
- `DS4_TEST_QWEN4_RAW16_DUMP` writes metadata and all output bits. **87,492,020
  bytes matched directly**; a fixture pass or equal printed hashes alone is
  not the exactness gate. Both dumps have SHA256
  `6cd1882c9ede246f78cad98f0e6d13b63a045a5d0ba332e186e25e57e5dba554`.
- All 24 warmed model runs matched their corpus's full 248320-float frontier.
  Complete persisted payloads at 16384/16896, save/load/resave, 128 ordinary
  decode vocabulary rows, token IDs and positions matched exactly. This covers
  serialized KV/GDN/convolution/PLE state, not all ephemeral MTP scratch.
- Retained prefixes at 131072, 245760 and 246272 matched full frontier logits,
  including the final 512-token append. These are correctness guards, not
  repeated long-context speed estimates.
- Existing real-model PLE rollback/prefetch/cancel/resume/read-failure/thread-
  failure tests passed. Checkpoint/restore/snapshot/rewind passed with MTP on
  and exact sampling off; the snapshot test exercised 16 speculative cycles.
- Ordinary/MTP vision completion smokes and collateral synthetic Metal
  resident/SSD Q4 comparisons passed. A local sampled tool/history/restart
  fixture passed 11 requests at temperature 0.6, with 102 verifier cycles and
  94 drafts accepted. That additional API fixture is outside this PR and is
  not a multi-hour agent soak or image-quality assessment.

A pre-existing masked-row issue remains: the old 64/32 NAX templates can form
inactive weight-row addresses past a 65-row logical tensor. This happens in
both arms; register reuse preserves/subsets those addresses. Output sentinels
check writes, not logical weight-read bounds. Deployed row dimensions are
multiples of 64; a bounds repair needs separate validation. The finite fixture
is not exhaustive over all possible bit patterns.

## Validation

On the isolated PR branch (upstream `fc80bd695da76ee14bcb86820bf900a5cdfda806`
plus this commit):

```sh
make -j4 all tests/test_qwen4_kernels
make -j4 cpu
git diff --check origin/main...HEAD
```

Builds passed; CPU inference was not run. The candidate shader/test are
byte-identical to the fully validated local integration, and the unmodified
upstream shader/test/Metal host match the campaign baseline. The complete
upstream host was not rerun through the model campaign. On that local
integration, the following checks passed:

```sh
make -j4
make test
./tests/test_qwen4_kernels
./tests/test_metal_ssd_experts --q4
./tests/test_qwen4_ple_prefetch gguf/Qwen3.8-Flash-Next-Q4.gguf
DS4_TEST_MODEL=gguf/Qwen3.8-Flash-Next-Q4.gguf \
DS4_TEST_GLM_MTP=1 DS4_TEST_MTP_EXACT=0 DS4_TEST_SNAPSHOT_CTX=8192 \
DS4_TEST_SNAPSHOT_PROMPT=/tmp/qwen-code-prompt.txt \
./ds4_test --qwen4-prefill-checkpoints --qwen4-restore-reuse \
  --session-snapshot --session-rewind
```

The snapshot prompt path above represents the saved 2444-token code fixture.
Run GPU/model checks sequentially with the managed server free. CUDA sources
are untouched; external CUDA/distributed execution was not performed.

To reproduce the checked-in focused exact test from the PR checkout on M5:

```sh
make tests/test_qwen4_kernels
git show fc80bd695da76ee14bcb86820bf900a5cdfda806:metal/qwen4.metal > /tmp/qwen4-control.metal
DS4_METAL_QWEN4_SOURCE=/tmp/qwen4-control.metal \
DS4_TEST_QWEN4_RAW16_ONLY=1 DS4_TEST_QWEN4_RAW16_DUMP=/tmp/qwen4-control.raw \
./tests/test_qwen4_kernels
DS4_METAL_QWEN4_SOURCE="$PWD/metal/qwen4.metal" \
DS4_TEST_QWEN4_RAW16_ONLY=1 DS4_TEST_QWEN4_RAW16_DUMP=/tmp/qwen4-candidate.raw \
./tests/test_qwen4_kernels
cmp /tmp/qwen4-control.raw /tmp/qwen4-candidate.raw
```
