# E2c feasibility: donor 16/8-token expert tails

Read-only assessment on 9 October 2026. No third patch was created or applied.
Donor: [08ea4d7](https://github.com/Chida82/sf-q3-8flash/commit/08ea4d7eb2e780e2d31690766600880e8dea8718),
saved in `starforge-08ea4d7.patch`. Assess independently from Q4 reuse/MX loads.

## Transfer shape

The baseline already dispatches full 64-token half tiles plus one 32-token
tail kernel on M5 Q4_K/MXFP4. Counts stay GPU-resident. The donor adds half-only
NAX16/NAX8 kernels and dispatches both across experts; the shader selects only
the one matching an expert’s remainder. Thus it does not require CPU count
readback or per-expert host dispatch.

For half operands without compensation, remainder1..8 goes to 8, 9..16 to16,
17..32 to32, 33..63 stays64. No remainder means only full64 tiles. Float and
compensated tiers keep their existing 32/64 tail selection. Preserve the
baseline level/geometry when comparing control and candidate, and do not
enable NAX only in the candidate.

## Required source and host edits

Only `metal/qwen4.metal` and `ds4_metal.m` need production edits; profile cuts
and load changes in the donor are unnecessary.

- In both NAX templates use ceiling `NB = (NR1*4 + 127)/128`. The current
  floor gives NB=0 for NR1<32, so merely adding instantiations would stage no B.
- For half, uncompensated templates pick the narrower remainder width. Keep
  existing float/compensated policy.
- Guard B staging for inactive threads in small tiles. Only tid<NR1*4 writes
  for NR1<32; preserve full-threadgroup barriers (never early-return inactive
  staging threads before barriers). Existing xr/list setup already guards
  tokens beyond n_tile, and inactive pointers must never be dereferenced.
- Instantiate mid/down NR1=16 and8, XT=half, COMP=false: four host names.
- Add four matching kernel enum entries and names before the float/COMP
  entries. The specialization dispatch range currently extends through
  `QWEN4_K_MOE_MM_DOWN_NAXC64`; placing the new entries inside that range
  preserves weight-type and tail-base function-constant pipeline keys.
- In eligible half64-with-tails paths, dispatch64, then32, then16 and8, with
  tails_per_launch=1. Keep float/COMP paths at the old pair of launches.
- Scope the first local experiment to target Q4_K/MXFP4 on M5; the donor’s
  broadly shared host dispatch can otherwise affect explicit tails overrides
  for IQ2/Q2. Preserve unaffected tier behavior unless separately tested.

This is **not a source-override-only experiment**: the new host enums/names and
dispatches require a matching isolated executable. For a control, use the
old host route or a scoped diagnostic rollback with correctly matched shader
names; do not point a new host route at the original shader and expect missing
NAX16/8 names to exist. No permanent user-facing semantic variant is needed.

## Memory and resource reasoning

Mid’s half A arrays remain 8192 bytes; B is NR1*64 bytes. The small8/16 tiles
therefore use 8704/9216 staging bytes, and their C store uses 2048/4096 bytes
in the same memory after the K loop. The donor keeps the 32-token tail’s
10240-byte allocation for all small mid dispatches, which is sufficient.
Down A is4096 plus B512/1024, C2048/4096; the retained8192 allocation suffices.
Reducing the host allocation further would be another tuning change and is
not necessary for faithful extraction.

All 128 threads still participate in four SIMD groups and barriers. Smaller
token tiles do not change K=32 or row64 geometry, the dequantized A halves,
activation staging type, or per-token K/MMA sequence. Cooperative tensor
geometry nevertheless changes, so source-level arithmetic similarity is not
a bit-equality proof; local compiled output must be compared. The pre-existing
masked-row caveat described in `mxfp4-transfer.md` remains relevant.

## Verification and measurement gate

The corrected raw fixture’s counts0,1,7/8/9,15/16/17,31/32/33,63/64/65 directly
exercise all selection boundaries. Require exact baseline/candidate mid and
down bytes with unchanged per-token scatter and all guards, at levels1..6,
then full-vocabulary logits and continued ordinary/MTP state. Assert every
expert’s remainder is consumed once, with no omitted or duplicated token.
Use cap1 and larger caps to check loop ownership and changing function-constant
keys in one engine. Inactive-thread B writes require validation beyond only
nonzero/finite outputs.

Compare half32/64 baseline bytes first as a local geometry pin. Record actual
NAX16/8 dispatches so a speed result cannot be a silent no-op. Measure small
512/2048 appends and real route-count histograms as well as fresh8K/16K.
Additional empty expert dispatches and fixed overallocated shared memory can
erase the saving; donor section gains at small sizes do not establish a local
whole-model gain. Do not add48-token tails, double buffering, grid reordering,
or larger row tiles (previously losing ideas) in this step.

Verdict: **feasible small independent transfer, with host changes and strict
compiled-GPU parity required; not implemented locally**.
