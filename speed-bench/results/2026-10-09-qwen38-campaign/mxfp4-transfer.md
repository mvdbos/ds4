# E2b: independent MXFP4 packed staging candidate

Prepared 9 October 2026 from frozen DS4 b51ae1ce baseline, using the MXFP4 load
mechanism in [StarForge 08ea4d7](https://github.com/Chida82/sf-q3-8flash/commit/08ea4d7eb2e780e2d31690766600880e8dea8718).

Candidate: `qwen4-mxfp4-candidate.metal`; exact baseline-relative diff:
`mxfp4-packed-only.patch`. Candidate SHA-256:
`c6ce1242dfd26a1e012e2cfd10e9b9840aa2d82aa7d68ccb934778edccd080a0`.
Baseline SHA-256:
`13224aeae23802defef678877146ae8047a45c2d1be824361efa2f4f5aa25b28`.

Neither the isolated worktree shader nor its active test source was modified
for this step. No Q4 reuse is stacked into this candidate. No GPU/model/server
test, build of the active test executable, server mutation, fetch or rebase ran.

## Exact source changes

- Add `uint nb` (32-value blocks per row) to `qwen4_load_raw16`, passing the
  existing `nk` at its six NAX initial/lookahead call sites.
- For type 39 interior blocks only (`b > 0 && b + 1 < nb`), read five aligned
  32-bit words and reconstruct the original scale byte and 16 quant bytes.
- First/last blocks retain exactly the original 17 byte reads. Other formats
  retain their existing loader branches; their new `nb` argument is unused.
- Keep `qwen4_raw16` including `m[17]` and the **entire dequantizer unchanged**.
  Unlike the combined donor, this transfer does not remove m or move MXFP4’s
  representation into h/q. The reconstructed bytes populate the original m,
  isolating the packed-read mechanism from representation changes.

Source assertions verified Q4/Q2/IQ2 loader branches and the full dequantizer
are byte-identical to the frozen baseline. K ordering, scalar float arithmetic,
half conversion, q0 selection, barriers, matmul calls, tails and host code stay
unchanged. Full baseline/candidate GPU byte comparison remains required.

## Address-window proof

Let a row start at address R, contain nb blocks and end at R + 17*nb. Block b
starts at B = R + 17*b. The five-word path sets o = B mod 4 and reads the
20-byte interval [B-o, B-o+20). The first address is four-byte aligned.

For an interior block, b >= 1, so B-o >= R+17-3 = R+14. Also b <= nb-2, so
the exclusive end is at most R+17*(nb-2)+20 = R+17*nb-14. Thus both edges of
every packed read stay within the **same addressed row**, for all four row
alignments. Reading up to three neighboring bytes is confined to that row;
no trailing padding or next row is assumed. When nb <= 2 there are no packed
reads; all blocks take the byte fallback. This includes the minimum public
matmul K=64 case (nb=2). The CPU proof also covers hypothetical nb=1.

For reconstruction, w0>>8*o supplies the scale byte. Each quant word joins
adjacent 32-bit words into a 64-bit integer and shifts by 8*(o+1), which is
8/16/24/32. The 64-bit shift is valid even when it is 32; truncating to uint
produces the four original little-endian quant bytes. Unrolled extraction
writes exactly m[1..16]. Each row’s two threads still load the same block;
q0=0 chooses low nibbles and q0=2 high nibbles in the unchanged dequantizer.

The host’s `qwen4_bind_weight` (`ds4_metal.m:48074`) verifies each requested
tensor range lies within the model. It then uses `ds4_gpu_wrap_model_range`
(`ds4_metal.m:12831`) to return a containing model view, which can be much
larger than that tensor. A successful output sentinel check or Metal buffer
bounds check consequently does not prove the shader stayed inside a logical
weight row/tensor. The row-window proof is the relevant extra guarantee.

## Pre-existing masked-row caveat, separate from E2b

Baseline NAX source computes row pointers as `row0 + min(ar, out_rows-1)` and
loads raw words outside the `a_row` guard. With out_rows=65, the final tile’s
masked ar>0 can address rows66..127 instead of the last valid row64. Compiler
dead-read elimination may suppress them, but the source provides no guarantee.
The current large mapped test arena can hide those reads; output guards only
check writes. The packed-read proof is within each **addressed** row and does
not repair an invalid addressed row.

E2b deliberately leaves this pre-existing issue separate, preserving all Q4
pointer source. A true resource-bound GPU test should use complete 64-row
tiles or an independently reviewed correction such as clamping row0+ar or
guarding loads. Do not claim output guards prove padded-row read safety.
No such correction was applied to either frozen shader or active fixture.

## Verification completed and proposed

A deterministic CPU byte reconstruction check covered 8,320 block/alignment
cases (nb1..64, all four row-start mod4 values), asserted every packed read
span was inside its row, compared all 17 bytes to byte reads, and checked both
nibble lanes. All passed; compact result: `mxfp4-packed-cpu-check.txt`.

An offline Metal compile of an isolated loader unit was attempted. The Xcode
metal launcher is present but the Metal Toolchain component is missing, so it
could not compile. No toolchain download/install was attempted. This does not
preclude the app’s existing runtime shader compiler; the parent must confirm
the complete source compiles during its scheduled kernel run. No GPU compile
or execution was performed here.

Existing corrected raw fixture already covers target Q4/MXFP4 and MXFP4/MXFP4
fallback at K/F512, all levels0..6 and all count/tail boundaries. It will
validate core outputs against the same revised executable and baseline source.
Compare baseline versus this independent candidate, not versus Q4 reuse.

Optional `mxfp4-edge-fixture-proposed.patch` is prepared **but not applied**,
so active Q4 runs keep their frozen fixture. It adds an opt-in
`DS4_TEST_QWEN4_RAW16_MX_EDGES=1` selection within RAW16_ONLY, with MXFP4/MXFP4
K=F=64/128/192/640 and O=64 (no masked rows). These exercise no interior
blocks, short interior windows, 102-byte row strides (row starts alternate
mod4) and the production-sized 640-wide down input. Block positions within
these rows cover all four packed pointer alignments. Existing routing counts,
nonzero/finite/sentinel checks, levels0..6 and raw dumps remain. The ordinary
RAW16_ONLY selection is unchanged when the new variable is absent.

The proposed C fixture was compile-checked in a scratch object, leaving the
active executable and isolated source untouched. Apply only after the parent
finishes current Q4 comparison and rebuild once; both edge arms must use the
same updated executable. Resource-read safety still needs the address proof
or a dedicated exactly bounded loader test; containing model views alone
cannot detect logical row overruns.

## Risks and decision

Five word loads read 20 bytes instead of 17, trading three extra neighboring
bytes for fewer explicit load instructions. They add 64-bit shifts and byte
reconstruction; the compiler may collapse this or may generate costly unpack
work. Keeping the old m representation is the requested isolation, so donor
speed is not promised. On target MXFP4 down, nb=20 for F=640 means 18 interior
blocks and two byte edges. Measure down section cost, whole prefill and any
unchanged-format regression before stacking survivors.

Classification: **independent source candidate prepared, CPU byte/bounds proof
passed, GPU compile/exactness/performance unmeasured**.
