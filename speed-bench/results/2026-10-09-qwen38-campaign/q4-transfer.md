# E2a proposal: Q4_K header and nibble-pair register reuse

Reviewed 9 October 2026 against local HEAD
`b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c`. The initial review was read-only;
the subsequent authorized isolated implementation is recorded at the end.
Main inference source is unchanged, no kernel/model/server test ran, and the
main checkout was not fetched, rebased, or switched. The user’s pre-existing
documentation changes remain.
The baseline already includes PLE prefetch #1154; its gain is not attributable
to this proposal.

## Verdict and scope

The optimization is **absent** from this baseline. The NAX loops already have
one-step raw-block lookahead, but `qwen4_load_raw16` reloads both `uint4 h` and
`uint4 q` on every 32-value K step for Q4_K. The existing lookahead alone is
not the proposed optimization.

The smallest faithful transfer touches only `metal/qwen4.metal`: add one
stateful lookahead helper, then replace the next-block assignment in each of
the mid and down NAX loops with calls to that helper. It preserves the first
load, raw structure, all dequantization, activations, K-loop order, matmul
calls, barriers, epilogues, shapes, dispatches, function constants, and host
code. The helper falls back to the existing full loader for every non-Q4
type, including MXFP4. No new user option is necessary for the final patch.

Donor: [StarForge commit 08ea4d7](https://github.com/Chida82/sf-q3-8flash/commit/08ea4d7eb2e780e2d31690766600880e8dea8718).
An exact downloaded patch is saved beside this report as
`starforge-08ea4d7.patch`. The donor bundles Q4 reuse, MXFP4 packed loads,
16/8-token half tails, profiling, and tests. Its reported combined +3.0%
prefill at 8192 and gate/up section saving are donor observations, not a local
forecast and not a Q4-only whole-model result.

## Current functions and expected edits

Baseline line numbers:

| Function or structure | Location | Action |
| --- | --- | --- |
| `qwen4_raw16` | `metal/qwen4.metal:3535` | Keep `uint4 h; uint4 q; uchar m[17];` unchanged. |
| `qwen4_load_raw16` | `metal/qwen4.metal:3536` | Keep four-argument signature and entire body unchanged. |
| New `qwen4_load_raw16_next` | Immediately after current loader, before line 3566 | Add stateful Q4 reload rule; use old loader for other formats. |
| `qwen4_dequant_raw16` | `metal/qwen4.metal:3566` | Entire body unchanged. |
| `kernel_qwen4_moe_mm_mid_nax_t` | `metal/qwen4.metal:3915` | Replace next-load assignments at 4006 only. Keep initial loads at 3995. |
| `kernel_qwen4_moe_mm_down_nax_t` | `metal/qwen4.metal:4076` | Replace next-load assignment at 4156 only. Keep initial load at 4150. |

Expected helper (the donor’s Q4 rule, without its later MXFP4 row-count
argument):

```metal
/* Prefetch step b from step b - 1: Q4_K shares a header across eight
 * groups and quant bytes across each low/high-nibble pair. */
static inline void qwen4_load_raw16_next(thread qwen4_raw16 &r,
        device const char *row, uint b, uint q0, uint type) {
    if (type == 12) {
        const uint group = b % 8;
        device const uchar *blk = (device const uchar *)(row + (uint64_t)(b / 8) * 144);
        if (group == 0) r.h = *(device const uint4 *)blk;
        if ((group & 1u) == 0)
            r.q = *(device const uint4 *)(blk + 16 + (group >> 1) * 32 + q0 * 8);
        return;
    }
    r = qwen4_load_raw16(row, b, q0, type);
}
```

Mid’s guarded prefetch becomes:

```metal
if (kb + 1 < nk) {
    qwen4_load_raw16_next(rg, grow, kb + 1, aq * 2, type);
    qwen4_load_raw16_next(ru, urow, kb + 1, aq * 2, type);
}
```

Down’s guarded prefetch becomes:

```metal
if (kb + 1 < nk)
    qwen4_load_raw16_next(rd, drow, kb + 1, aq * 2, type);
```

The saved `q4-reuse-proposed.patch` contains this exact minimal diff. It was
subsequently applied in the isolated worktree only, as recorded below.

Do **not** take these donor edits in E2a: remove `m[17]`, add `nb` to the
initial loader, rewrite MXFP4 packing/dequantization, change `NB`, tail
selection, new NAX16/NAX8 template instantiations, host enum/names/dispatches,
or profiler boundaries. Those are separate E2b/E2c experiments.

## Why the loaded bits and arithmetic remain the same

Each staging thread has fixed `q0 = aq * 2` (0 or 2), fixed expert row, and
consecutive K steps beginning at zero inside each token tile. For Q4_K,
`b / 8` identifies the 144-byte, 256-weight superblock; `b % 8` identifies its
32-weight group. The header address is unchanged for eight groups. The quant
address uses `(group >> 1) * 32`, so groups 0/1, 2/3, 4/5, and 6/7 read the
same 16 bytes for a given q0, while dequantization chooses the nibble with
`(group & 1) * 4`.

Induction over b: the unchanged initial loader establishes h/q for b=0.
At an odd next step, the previous h and q already equal the complete load.
At an even nonzero group, only q changes. At group zero of the next
superblock, both h and q change and both are loaded. Consequently every call
to the unchanged dequantizer receives identical used fields. The float
scale/min products, subtraction and half conversion stay in the same source
order, followed by the same matmul and barriers. This is a source-level
exactness argument; it does not substitute for compiled-GPU parity.

The host rejects Q4 dimensions not divisible by 256 in
`qwen4_expert_row_bytes` (`ds4_metal.m:48469`). Thus Q4’s K-step count is a
multiple of eight; test at least two superblocks to exercise header reload.
The `kb + 1 < nk` guard is retained, so no new final-step or out-of-row read
is introduced. Existing padded output-row handling is also retained exactly.

Per thread per complete superblock, the old Q4 loader requests eight 16-byte
headers plus eight 16-byte quant chunks (256 bytes); reuse requests one header
and four quant chunks (80 bytes). This is a 68.75% reduction in those explicit
staging-load bytes, not in device memory traffic or overall GPU time. Cache
hits, lane sharing, compiler transformations, other operands and occupancy
bound the actual benefit.

## Dispatch coverage and numerical baseline

`ds4_metal.m:49789` defaults Q4/MXFP4/IQ2/Q2 expert matmul to NAX level 2
when the tensor API is available: 64-token half-operand tiles. Level 0 forces
simdgroup; 1/2 use half operands at 32/64, 3/4 use float operands at 64/32,
5/6 use compensated operands at 64/32. Existing template instantiations at
`metal/qwen4.metal:4199`–4210 all receive the helper change. Q4 down is also
covered by the helper even though the target pack uses MXFP4 routed down.

On Metal, `qwen4_graph_moe` (`ds4.c:58542`) chooses routed tiled GEMM for
T>64, subject to existing shape/type gates. Ordinary single-token decode and
tiny MTP verify rows use the other kernels. The proposal leaves graph
selection and shared-expert dense GEMMs intact.

Compare **baseline NAX against candidate NAX at the same level/geometry**.
Current NAX accumulation already differs from simdgroup; its existing bounded
drift is baseline behavior. Do not enable NAX in only the candidate or call
NAX-versus-simdgroup closeness the new exactness proof. Keep classic attention
and all production flags fixed, including #1154.

## Existing harnesses and their limits

1. `make` validates host build; the Metal source is loaded/compiled on GPU
   initialization, so successful kernel tests are needed too.
2. `make test-qwen4-kernels` includes `test_moe_mm_tiles_exact` at
   `tests/test_qwen4_kernels.c:2534`, with Q4 gate/up and MXFP4 down. Its NAX
   section runs levels 1..5, checks sentinels, bounds differences from
   simdgroup at 2e-3, and prints mid/down hashes. Save baseline and candidate
   hash lines on the same device/fixture; all must match. A suite pass alone
   does **not** assert baseline/candidate byte equality. Prefer actual raw
   arrays and memcmp for the final exactness gate; hashes are a compact pin.
3. That fixture has E=F=256 (one Q4 superblock per row) and T=641, with counts
   641/321/320/0. It misses the next-superblock header boundary, most count
   remainders, level 6, and Q4-down NAX. Expand an isolated diagnostic fixture
   or use a separate scratch harness for those meaningful coverage gaps.
4. `make test-qwen4-q2` covers shared low-bit callers. Its kernel suite runs
   IQ2/Q2 NAX levels 0/1/2/5. Keep their baseline/candidate hashes equal.
5. `make test-qwen4-moe-mm-specialize` exercises type/shape/padding pipeline
   reuse but explicitly forces NAX=0 (`tests/test_qwen4_moe_mm_specialize.c:54`).
   It guards unaffected paths; it does not execute the changed helper.
6. `QWEN4_BENCH=1 QWEN4_BENCH_ONLY='moe mm q4k/mxfp4'` selects the existing
   T=2048, E=2560, F=640 synthetic Q4/MXFP4 matmul benchmark. It has a dense
   32-expert and sparse 256-expert case (`tests/test_qwen4_kernels.c:3082`,
   3291/3293). Its timing includes list building, gate/up and down, and
   measures ten repeated dispatches; it is not an isolated gate/up GPU timer
   or a built-in paired statistics harness. Use alternating fresh-process
   baseline/candidate runs and include an A/A null test. Do not run while a
   huge production server is competing for GPU/memory unless scheduled.
7. `speed-bench/metal_prefill_variant_bench` compares full-vocabulary frontier
   logits by memcmp (unless `--tolerate-drift`, which is forbidden here) and
   supports ABBA/BAAB plus live-prefix append shapes. It switches environment
   options inside one process. An inert candidate marker does not switch
   this source-only patch: `DS4_METAL_QWEN4_SOURCE` is read while creating the
   library at initialization (`ds4_metal.m:4787`, 6946). Use frozen source
   variants in separate processes, or add a temporary diagnostic function
   constant plus correctly keyed host pipelines for an in-process A/B. Do
   not assume changing the source-path env after initialization reloads it.
8. Model-backed state/continuation gates: `ds4_test` prefill-checkpoint,
   restore, session snapshot/rewind coverage; `test_qwen4_checkpoint_replay.py`,
   `test_qwen4_mtp_limits.py`, `test_qwen4_logit_dump.py`. Adapt scripts owning
   a server to the managed-launcher rule before execution. Production MTP is
   opportunistic; exact-sampling tests are supplemental.

## Required isolated correctness fixtures

Freeze weights, activations, routing lists/counts and unused output sentinels.
Compare all mid/down bytes, unused slots and guard values against baseline
on the same device, with levels 1..6 and level 0 as an unaffected guard.

- Q4 gate/up + MXFP4 down at E=256, 512 and 2560. E=512 or 2560 is essential
  for transitions b=7→8, 15→16 and differing superblock scale/min values.
- Q4-down synthetic rows at K=256 and 512, so the second changed call site
  is exercised directly; target MXFP4-down tests alone cannot validate it.
- Both q0 halves; randomized low/high nibbles, packed six-bit scale/min
  layouts for groups 0..7, zeros and signed/varied finite half headers.
- Padded output rows 63/64/65 and noncontiguous token/slot scatter, empty
  experts, reserved slots and multiple tiles per expert/launch.
- Counts 0,1,7,8,9,15,16,17,31,32,33,63,64,65 and T=75/161 as donor-style
  tail diagnostics. This checks existing 32/64 tails, without adding 16/8
  kernels. Also check repeated tiles and tail mode on/off at fixed geometry.
- Q2/IQ2/MXFP4 fallback formats, alternating formats/levels in one engine to
  catch pipeline or state mix-ups. Keep their existing numerical behavior.

Do not make a copied old production kernel permanent solely for tests.
Frozen source/process variants or a scoped diagnostic pipeline suffice.

## Risks and keep rule

- **Compiler/register pressure:** h/q now live across more K steps. The raw
  struct retains unused MXFP4 storage intentionally, so no struct/packing
  optimization is credited to E2a. Check compiled pipeline thread limits,
  register/spill/occupancy diagnostics where available; the reduced source
  loads may produce no performance win.
- **Sequential-state invariant:** the helper requires r to hold step b-1
  for the same row/q0. Keep it only at the two current consecutive-lookahead
  sites; never use it as a random-access initial loader or carry r between
  token tiles/rows without reinitialization.
- **Shader/source identity:** record source hash as well as binary hash.
  The runtime compiles Metal sources; an executable identity alone does not
  prove which shader arm ran. Use absolute frozen source paths per process.
- **Shared templates and device scope:** arithmetic is Q4-local, but all
  NAX activation tiers compile the helper. Non-Q4 takes the old loader;
  still check Q2/IQ2 regression output. CUDA, CPU, other Metal kernels and
  distributed scheduling have no source edits in the minimal proposal.
- **Measurement:** donor’s no-op step appeared +3% in whole-prefill timing.
  Require alternating section measurements plus A/A noise control, then
  fresh 8192/16K and 512/2048 appends with realistic warm resident weights,
  production chunk geometry, same PLE state and MTP policy. Longer frontier
  append gates follow the plan (64K,128K,192K,about245K).
- **No tolerance relaxation:** any unexplained output/state/logit byte
  mismatch rejects E2a. Greedy agreement is supplementary. No positive
  throughput estimate is yet established. Keep only a reproducible positive
  intended-workload gain, with ordinary/MTP decode and request regressions
  guarded; do not stack E2b/E2c until E2a’s verdict is recorded.

## Review result

Initial review classification: **implemented donor only; transferable locally,
unmeasured**.
The source proof is strong and the patch is small. The current test suite has
useful NAX hash pins but needs baseline/candidate comparison and multi-Q4-
superblock coverage before claiming bit-exact local execution. Implementation
ownership was subsequently assigned as recorded below; scheduled model runs
remain with the parent agent.

## Authorized isolated implementation, 9 October 2026

The parent assigned implementation ownership after this proposal was saved.
The exact minimal shader diff is now applied to
`/Users/matthijs/.codex/worktrees/qwen38-prefill/ds4/metal/qwen4.metal`.
No host source changes, MXFP4 packing changes, tail changes, branch switches,
fetches or rebases were made. The isolated worktree remains based on b51ae1ce.

Added an opt-in deterministic diagnostic to the isolated
`tests/test_qwen4_kernels.c`, leaving the default suite unchanged:

```bash
# Execute only during the centrally scheduled GPU window. The same executable
# runs both shader arms in separate processes, with absolute shader paths.
DS4_TEST_QWEN4_RAW16_ONLY=1 \
DS4_TEST_QWEN4_RAW16_DUMP=/absolute/baseline.raw \
DS4_METAL_QWEN4_SOURCE=/Users/matthijs/Projects/ds4/work/qwen38-campaign/qwen4-baseline.metal \
./tests/test_qwen4_kernels

DS4_TEST_QWEN4_RAW16_ONLY=1 \
DS4_TEST_QWEN4_RAW16_DUMP=/absolute/candidate.raw \
DS4_METAL_QWEN4_SOURCE=/Users/matthijs/.codex/worktrees/qwen38-prefill/ds4/metal/qwen4.metal \
./tests/test_qwen4_kernels

cmp /absolute/baseline.raw /absolute/candidate.raw
```

`qwen4-baseline.metal` was obtained directly with `git show b51ae1ce:...`.
Both runs use the new test executable and the same deterministic data. The
diagnostic requires M5, checks finite nontrivial live values and exact untouched
reserved slots/guards, prints hashes and writes all bytes (with deterministic
case/stage/length metadata) for direct comparison. It does not assert equality
to an embedded old kernel or silently treat bounded drift as exactness.

Fixture coverage: levels 0..6; Q4 gate/up plus Q4 down at gate K=512 and
2560, down K=512; target Q4/MXFP4 K=2560; MXFP4/MXFP4 and IQ2/Q2 fallback
cases. Counts are 0,1,7,8,9,15,16,17,31,32,33,63,64,65 (361 live tokens), with
permuted token/slot scatter, three output slots, down output width 65 and 17
trailing guards. Launch cap one exercises multiple tile iterations for count
65. Q4 superblocks use distinct finite signed d/dmin values; the existing
random packed six-bit scales and low/high nibbles remain deterministic.

Completed checks: `make tests/test_qwen4_kernels.o` compiled with the project
flags without warnings; `git diff --check` passed. No GPU initialization,
kernel execution, model load, server mutation, or inference run was performed.
GPU parity/performance verdict remains pending, with execution owned by parent.

Shader SHA-256 pins at handoff:

- Baseline: `13224aeae23802defef678877146ae8047a45c2d1be824361efa2f4f5aa25b28`.
- Candidate: `dff0b9e48e5d55b68a818d4ccc28ea3468ecd464b8eff83cf426dcb9a102b4cf`.

Current classification: **implemented isolated local candidate, compile-checked,
GPU/model exactness and speed unmeasured**.

### Fallback-fixture correction after central baseline run

The parent’s first GPU run with the **unchanged baseline shader** reached the
MXFP4/MXFP4 level-0 mid record, then failed the nontrivial-live-output assertion
for down. This was a fixture defect, not evidence against the candidate shader.
The generic MXFP4 generator repeats each 16 weight rows. Its down blocks eight
apart have opposite nibble signs and equal scales; they annihilate the periodic
mid over F=512. Increasing input amplitude alone would preserve this cancellation.

Only the opt-in MXFP4/MXFP4 test case was corrected: all three matrices use
exponent byte `120 + (row / 16 + block / 8) % 4`, breaking both periodicities;
that case’s input amplitude is 1.0 instead of 0.0625. Other cases and both shader
sources are unchanged. All nonzero, finite and guard assertions remain. The
maximum possible weight magnitude is 0.375, giving a conservative gate/up bound
of 192 and mid bound of 36864 at K=512 and |x|<=1, within finite half range.

Supplementary CPU arithmetic with a deterministic sine input confirmed the
original structure gave max absolute down 0, while the revised structure gave
max absolute down 12.02097 and mid 19.796875. This proves the fixture no longer
has that algebraic cancellation; it is not a GPU exactness result. Whitespace
checks passed. No GPU execution or rebuild was performed by this agent after
the correction; the parent owns recompilation and the paired rerun. Earlier
baseline raw files and hashes must be discarded and regenerated with the same
revised test executable for both arms.
