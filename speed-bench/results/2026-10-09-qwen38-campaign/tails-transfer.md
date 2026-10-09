# E2c: independent 8/16-token half-tail candidate

Implemented 9 October 2026 in
`/Users/matthijs/.codex/worktrees/qwen38-small-tails/ds4`, based on
`b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c`. Exact diff: `tails.patch`.
The main checkout and the separate Q4/MX candidates were not modified. Q4
header reuse and MXFP4 packed loads are absent; this is an independent step.
No GPU initialization, GPU/model inference, or server operation ran here.

## Changes and scope

`metal/qwen4.metal` adds four half-only templates: mid/down with NR1=16 and8.
For an eligible M5 Q4_K/MXFP4 half64-with-tails route, each expert’s remainder
1..8 goes to8, 9..16 to16, 17..32 to32 and33..63 stays64. Complete64 tiles
remain in the existing64 kernel. Zero remainder has no tail work. Both NAX
templates retain K32, row64, weight loading/dequantization, activation types,
matmul order, barriers and epilogues.

`ds4_metal.m` adds the four names/enums and two extra tail dispatches only for
that eligible route. Low-bit IQ2/Q2, full-float, compensated, simdgroup,
non-M5 and other backends retain their original route. Level1 half32 has no
64-tail splitting and remains unchanged. `DS4_QWEN4_MOE_TAILS=0` also leaves
the old route unchanged. No route-count readback was introduced.

Diagnostic `DS4_QWEN4_NO_MOE_SMALL_TAILS=1` restores the original64/32 host
dispatches **and** shader selection. It is a campaign rollback, not a new
release precision/semantics choice. The shader uses boolean function constant
906; the pipeline key includes its value, alongside weight type and tail base.
The host gates eligibility using actual args.weight_type even when weight
specialization is disabled. Float/COMP/IQ2/Q2 bind false. This prevents a cached
candidate pipeline being reused for the old route during same-process ABBA.

Files and changed functions:

- `metal/qwen4.metal`: new constant906; `kernel_qwen4_moe_mm_mid_nax_t`,
  `kernel_qwen4_moe_mm_down_nax_t`; four new instantiations.
- `ds4_metal.m`: kernel enum/names, `qwen4_moe_mm_small_tails`,
  `qwen4_dispatch_resident` cache key/constants, mid/down tensor wrappers.
- `tests/test_qwen4_kernels.c`: opt-in `test_small_tails_exact`, raw record
  helper and an early test-only mode. Default test suite selection unchanged.

## New-template memory and masked-row safety

NB uses ceiling division, giving one B item per thread for8/16 instead of the
old floor zero. Small templates guard both B pointer setup and per-K writes
with tid<NR1*4. Inactive staging lanes still participate in all threadgroup
barriers and tensor operations; no early kernel return was added for them.
Each B token’s four8-wide slices is written once, with no out-of-range pointer
formed by inactive staging lanes.

New NR1<32 templates clamp min(row0+ar, out_rows-1) before unconditional raw
prefetch, keeping masked output-row loads within a valid weight row. Invalid
output lanes still stage zero A values. This changes no valid lane’s weight
address or arithmetic. Existing32/64 templates retain their baseline pointer
expression to keep this experiment isolated; the earlier documented baseline
masked-row issue is not claimed fixed for those templates.

Mid8/16 staging uses8192 A bytes plus512/1024 B bytes; C uses2048/4096 bytes
after the K loop. The retained10240-byte mid-tail allocation is sufficient,
including the unused residual tensor view. Down8/16 uses4096 A plus512/1024 B,
C2048/4096; retained8192 bytes suffice. Allocation tuning is excluded.
The two extra dispatch grids can impose overhead on experts that immediately
return, so section and whole-model measurements are required before retaining.

## Deterministic same-process exactness fixture

`DS4_TEST_QWEN4_SMALL_TAILS_ONLY=1` selects the dedicated fixture. At each
format/level it runs **old, new, old** using the same x, weights, frozen lists,
counts and output allocation. The second and third arms compare every float
bit with the first, including all output guards and untouched slots. Finite,
nontrivial live outputs and exact sentinels are separately required. Hashes
are printed for concise logs; equality is direct, not hash-based. Optional
`DS4_TEST_QWEN4_SMALL_TAILS_DUMP=/absolute/file.raw` writes the new arm only
after equality succeeds, with case/stage/length metadata and all array bytes.

Coverage:

- Q4 gate/up + Q4 down at gate K512 and2560, down K512.
- Target Q4/MXFP4 K2560, MXFP4/MXFP4 K512 and unchanged IQ2/Q2 K512.
- Levels0..6; only eligible level2 half64 should use the new policy.
- Counts0,1,7,8,9,15,16,17,31,32,33,63,64,65,127,128,129, totaling745
  tokens across17 experts. Zero/exact64/exact128 and multiple full tiles plus
  remainder are covered. Launch cap1 forces repeated full-tile iterations.
- Shuffled noncontiguous token/slot scatter with two routing slots and three
  output slots; 512 mid rows, padded65 down rows and17 trailing guards.
- Distinct finite signed Q4 superblock d/dmin; non-degenerate MXFP4 scales
  and normalized input for its all-MX fallback, avoiding the earlier generic
  generator’s exact down cancellation.
- Toggling back to old after new checks both pipeline-key correctness and
  transient half-mid handoff reuse. The original rollback environment is
  restored when the dedicated fixture completes.

Run the same fixture with `DS4_QWEN4_MOE_MM_SPECIALIZE=0` to check generic
weight dispatch too. Do not pass a shader override pointing at b51ae1ce to a
host route expecting the new8/16 names. Both rollback arms must use the new
matching shader/runtime; a separate frozen original build remains a useful
additional baseline identity check.

## Completed checks

- `make -j2 ds4_metal.o tests/test_qwen4_kernels.o` compiled successfully with
  project warning flags and no warnings. It compiled C/Objective-C only.
- `git diff --check` passed.
- CPU ownership simulation checked every count0..1024 at launch caps1/2/4/8
  for old and new routes: every token is consumed exactly once. It checked B
  writes for8/16/32/64 widths and bounded new masked-row addresses at row
  counts1,63,64,65,127,128,129,512. Result: `smalltails-cpu-ownership.txt`.
- Source inspection confirms the raw loader/dequantizer remain identical to
  b51ae1ce: no Q4 reuse or packed MXFP4 loads are present.

Metal runtime compilation, exact kernel outputs, full-model logits/state and
speed are **pending central execution**. Offline Metal compiler availability
was previously absent; no toolchain install was attempted.

## Commands for centrally scheduled execution

Run from the isolated small-tail checkout, with no huge model processes
overlapping. These are recipes, not commands executed by this agent.

```bash
cd /Users/matthijs/.codex/worktrees/qwen38-small-tails/ds4
CAMPAIGN=/Users/matthijs/Projects/ds4/work/qwen38-campaign
MODEL=/Users/matthijs/Projects/ds4/gguf/Qwen3.8-Flash-Next-Q4.gguf
SHADER=/Users/matthijs/.codex/worktrees/qwen38-small-tails/ds4/metal/qwen4.metal

make -j4 tests/test_qwen4_kernels speed-bench/metal_prefill_variant_bench

DS4_METAL_QWEN4_SOURCE="$SHADER" \
DS4_TEST_QWEN4_SMALL_TAILS_ONLY=1 \
DS4_TEST_QWEN4_SMALL_TAILS_DUMP="$CAMPAIGN/tails-exact.raw" \
./tests/test_qwen4_kernels > "$CAMPAIGN/tails-kernel.log" 2>&1

DS4_METAL_QWEN4_SOURCE="$SHADER" \
DS4_QWEN4_MOE_MM_SPECIALIZE=0 \
DS4_TEST_QWEN4_SMALL_TAILS_ONLY=1 \
./tests/test_qwen4_kernels > "$CAMPAIGN/tails-kernel-generic.log" 2>&1

DS4_METAL_QWEN4_SOURCE="$SHADER" \
./speed-bench/metal_prefill_variant_bench \
  -m "$MODEL" --prompt-file /Users/matthijs/Projects/ds4/ds4.c \
  --candidate-env DS4_QWEN4_SMALL_TAILS_AB \
  --control-env DS4_QWEN4_NO_MOE_SMALL_TAILS=1 \
  --prefill-chunk 8192 --prefix-tokens 8192 --ctx 262144 \
  --warmup-tokens 8192 --repeats 4 \
  > "$CAMPAIGN/tails-fresh8k.log" 2>&1

# Same geometry for a 512-token append after an identical live8K prefix.
DS4_METAL_QWEN4_SOURCE="$SHADER" \
./speed-bench/metal_prefill_variant_bench \
  -m "$MODEL" --prompt-file /Users/matthijs/Projects/ds4/ds4.c \
  --candidate-env DS4_QWEN4_SMALL_TAILS_AB \
  --control-env DS4_QWEN4_NO_MOE_SMALL_TAILS=1 \
  --prefill-chunk 8192 --initial-tokens 8192 --prefix-tokens 8704 \
  --ctx 262144 --warmup-tokens 8192 --repeats 4 \
  > "$CAMPAIGN/tails-append512.log" 2>&1
```

The candidate marker is inert; control’s rollback is the behavioral switch.
Do not use `--tolerate-drift`. Keep existing classic attention/defaults, PLE
prefetch, residency/warming, context/chunk geometry and MTP policy fixed.
Add the analogous2048 append, fresh16K, section microbench, ordinary/MTP decode
and continued-state guards after the exact kernel gate. Include A/A noise
controls and confirm actual NAX16/8 dispatches in a separate diagnostic trace.
The fresh8K/append recipes alone do not qualify production MTP or long agents.

## Source identities at handoff

- Shader: `55f507c44d0e7b2eb28e87f321891995fc6cdc0ac6be1ab40becd96c07026971`.
- Runtime: `d5046b928d2286d87a14a42f2c8724bfe62d705a3a421923749c07e032afd4f4`.
- Fixture: `06c480e6ab475af95563c8a0af1b1c03c4ad2ab7f33f3a7e05bdaf1ae81b6e88`.

Classification: **independent isolated candidate implemented; C/Objective-C
compile and CPU ownership/bounds checks passed; GPU/model verdict pending**.
