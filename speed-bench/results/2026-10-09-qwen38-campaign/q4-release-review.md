# Q4-only release review

Prepared 9 October 2026 from `/Users/matthijs/.codex/worktrees/qwen38-prefill/ds4`, baseline `b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c`. This prepares a reviewable patch; it does not promote it. Main inference source, the active benchmark shader, its test source and binaries were not modified. GPU, model and server validation remain owned by the root agent.

## Exact release contents

`q4-release.patch` changes exactly two files: `metal/qwen4.metal` (20 insertions, 2 deletions; 22 changed lines) and `tests/test_qwen4_kernels.c` (129 insertions). Total: 149 insertions, 2 deletions. There are no runtime/host edits, new release flags, MXFP4 packed loads, small-tail templates or dispatch changes. The supplementary `DS4_TEST_QWEN4_RAW16_MX_EDGES` mode is excluded. The frozen active candidate's core fixture is otherwise unchanged: the same five case values, dimensions, weights, activations, RNG sequence, routes, levels and assertions.

SHA256:

- Patch: `d76d1d50be2e9763d110b8df3a949b2a3369ecf1052a61ed5cad19daa9310577`.
- Candidate shader: `dff0b9e48e5d55b68a818d4ccc28ea3468ecd464b8eff83cf426dcb9a102b4cf`.
- Baseline shader: `13224aeae23802defef678877146ae8047a45c2d1be824361efa2f4f5aa25b28`.
- Standalone focused fixture `q4-release-fixture.c`: `fc4d2198a43cefb8abd97553d9768af24e979481c81faff1d63eed090f39f7d3`.

The optimization is absent from b51ae1ce: that source already performs one-step prefetch, but reloads the Q4 header and quant chunk at every K step. This patch reuses those registers only where the original load would read identical bytes. The baseline already includes PLE prefetch #1154; it is common to both arms.

## Source correctness argument

Only three source locations change: a new `qwen4_load_raw16_next` helper immediately after the old loader, the guarded gate/up lookahead, and the guarded down lookahead. The raw structure, old initial/full loader and complete `qwen4_dequant_raw16` section are byte-identical to baseline (verified by direct source-section comparison). Arithmetic, barriers, MMA calls, activation handling, epilogues, dispatches, tile widths and accumulator types are unchanged.

Every staging thread has a fixed row and `q0 = aq * 2`, hence q0 is 0 or 2. Every token tile independently begins with the unchanged complete b=0 load. Its K-loop then visits consecutive b values. Q4 superblock s=b/8 occupies 144 bytes; group g=b%8 selects one of its eight 32-weight groups.

| Transition | Header h | Quant bytes q | Why it matches the original full load |
| --- | --- | --- | --- |
| Initial b=0, including a new token tile | Full old loader | Full old loader | No dependence on a previous tile or expert. |
| Odd g=1,3,5,7 | Retain | Retain | Header stays within s; `(g >> 1)` is the same as preceding even g. |
| Even g=2,4,6 | Retain | Reload | Same header; a new adjacent nibble pair starts. |
| g=0 at b=8,16,... | Reload | Reload | Both header and quant chunk belong to a new superblock. |

The q address remains `block + 16 + (g >> 1) * 32 + q0 * 8`; its aligned uint4 load is unchanged. The dequantizer still uses the current g to extract the packed scale/min fields, and `(g & 1) * 4` selects low or high nibbles. Consequently each dequantization call receives identical used h/q bits. Unused `m[17]` fields are not read on the Q4 branch. Products, subtraction and half conversion execute in the old source order; the helper adds no numerical computation.

`qwen4_expert_row_bytes` requires Q4 input dimensions to be multiples of 256, so nk=K/32 is a multiple of eight. The old `kb + 1 < nk` lookahead guard is retained. Valid rows use exactly the same read addresses and alignments, with redundant reads omitted. Per staging thread per complete superblock, explicit header/quant requests fall from 8+8 uint4 loads (256 bytes) to 1+4 (80 bytes). This is not a claim about actual device traffic or whole-model speed.

For every non-Q4 type the helper assigns the result of the original complete loader on every step. Supported NAX alternatives are Q2_K=10, IQ2XXS=16 and MXFP4=39. Their raw reads and dequantization are untouched, including MXFP4's original 17 byte reads. Q8_0 and Q4_0 may use the broader matmul API but are rejected from NAX selection and remain on their old paths. Simdgroup level 0, CPU, CUDA, SSD streaming, distributed inference, ordinary GEMV decode and graph selection have no edited source. All existing NAX template variants share the helper, including float-activation and compensated variants; the test covers levels 0 through 6 without changing their semantics.

## Meaningful kernel oracle

The opt-in `DS4_TEST_QWEN4_RAW16_ONLY=1` fixture is an early test-program mode. It runs the same executable in separate processes, selecting the frozen baseline or candidate shader with `DS4_METAL_QWEN4_SOURCE`. The comparison is baseline NAX versus candidate NAX at the same level. Cross-level equality or NAX-versus-simdgroup closeness is not the new exactness gate.

It covers:

- Q4 gate/up plus Q4 down at gate K=512 and 2560; Q4 down's input width is F=512 in both cases. This exercises both changed call sites, including a second down superblock. It does not separately test Q4 down at input width 2560.
- Q4 gate/up plus MXFP4 down at K=2560, all-MXFP4 at K=512, and IQ2XXS gate/up plus Q2_K down at K=512 as fallback guards.
- NAX levels 0..6, hence old simdgroup, half, float-activation and compensated kernels at 32/64-token geometries.
- Frozen shuffled routes with 14 expert counts `{0,1,7,8,9,15,16,17,31,32,33,63,64,65}`, T=361, two input slots, three reserved output slots, launch cap 1, output width 65 and 17 trailing sentinel elements.
- Distinct finite signed/zero Q4 d/dmin headers cycling across superblocks, with the existing random packed scales/mins and low/high nibbles. Constant headers would miss accidental reuse across b=7→8; these weights deliberately do not have constant headers.
- Finite, written live elements and nonzero live output at each stage; untouched reserved slots and trailing output sentinels. No allzero output can satisfy the stage oracle.

The all-MX fallback uses exponent variation across both 16-row and 8-block periods and normalized inputs. The generic original MX generator otherwise makes its down result cancel exactly; increasing input scale alone did not solve that. The revised inputs retain the nonzero assertion and keep half intermediates finite. The centrally passed baseline/candidate fixture already includes this revision.

`DS4_TEST_QWEN4_RAW16_DUMP=/absolute/arm.raw` serializes case/level metadata, stage, element count and every float bit, including output guards. Printed hashes are navigation aids. A byte comparison of the two complete dumps is required; a test-program pass or equal hashes alone does not establish baseline/candidate equality. The release fixture performs numerical and scatter checks rather than reimplementing the new load rule as a reference. Its baseline comes from the actual unchanged compiled shader.

Existing `test_moe_mm_tiles_exact` remains relevant for broad numerical checks and simdgroup/NAX differences, but its tolerance is not this patch's exactness oracle. Root has centrally reported matching ~87.5 MB raw dumps and the raw logs both show all guards passing. Root also reported the initial 16 alternating model runs with matched frontier logits and 64 greedy tokens, +2.64% prefill (bootstrap 2.30–3.19%) and −0.17% ordinary decode. Those timings are provisional: warmed A/A and A/B runs are still in progress to resolve lazy pipeline compilation. No release decision should rely solely on the cold result.

## Precise memory-guard limitation

The original NAX templates form masked row pointers with `row0 + min(ar, out_rows - 1)`, then perform unconditional raw loads before using `a_row` to zero invalid staging rows. This clamps ar, not row0+ar. For out_rows=65 and row0=64, inactive ar=1..63 can address rows 65..127. This pre-existing source issue is present in both frozen arms. This patch neither creates a new address nor repairs it; its masked Q4 reads are a subset of the previous reads.

The output sentinels prove scatter/write preservation, not the absence of masked weight reads outside an individual tensor. The fixture uses a large mapped arena; the production wrapper checks the requested tensor range lies in the model map and binds a containing model view, which may exceed that exact tensor. Neither arrangement proves tight logical tensor-read safety. Compiler dead-load elimination is possible but not a source guarantee. If a separate repair is pursued, clamp the complete absolute row or avoid invalid-row loads and validate it independently. Do not merge that untested semantic/source change into this reviewed patch.

Other limits: source equivalence does not by itself establish compiled Metal parity, the synthetic finite fixture is not exhaustive over every possible half header (including NaN/Inf), and device/backend coverage follows the centrally tested machine. Persistent checkpoints/cache continuation gates and final warmed model results remain root-owned promotion requirements.

## Checks performed for this preparation

No GPU, model or server runs were performed by this agent. The active worktree was only read. Main source was only checked, not patched.

```sh
cd /Users/matthijs/Projects/ds4
cc -O3 -ffast-math -g -mcpu=native -Wall -Wextra -std=c99 \
  -I /Users/matthijs/Projects/ds4 \
  -c work/qwen38-campaign/q4-release-fixture.c \
  -o work/qwen38-campaign/q4-release-fixture.o
git apply --check work/qwen38-campaign/q4-release.patch
git apply --stat work/qwen38-campaign/q4-release.patch
```

All three commands passed; the compile produced no warnings. The patch applies cleanly to the current main source and contains exactly the two intended files. Root may integrate it only after its central validation passes, then rebuild the official target and perform any required final checks. Source-path overrides must be selected before GPU initialization; changing the environment within an initialized process does not reload the shader library.
