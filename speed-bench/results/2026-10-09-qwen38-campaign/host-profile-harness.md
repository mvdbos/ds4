# Separate host staging diagnostic

`prepare_profile_bench.py` copies selected checkout ds4.c into a new output directory and inserts a short line in qwen4_graph_forward_tokens_impl, before its existing accumulator. It prints pos/T/stage_ms=t1−t0/wholeforward_ms/end−t0/inputs_staged/ok for T>1 only when timing is enabled. It captures the end timestamp before printing and uses that same captured value for the existing read accumulator, preventing its own report cost from entering that bucket. Original stage/encode/end/read endpoints and acceptance sources/binaries remain unchanged.

```sh
CAMPAIGN=/Users/matthijs/Projects/ds4/work/qwen38-campaign
python3 "$CAMPAIGN/prepare_profile_bench.py" --source-root "$WORKTREE" \
  --bench-object "$CAMPAIGN/warmed-q4-harness/ds4_bench_warmed.o" \
  --output "$CAMPAIGN/host-profile-selected-worktree"
make -C "$WORKTREE" -f Makefile -f "$CAMPAIGN/host-profile-selected-worktree/profile-bench.mk" diagnostic-host-profile
```

Supplemental Makefile replaces ds4.o with diagnostic object while linking the supplied existing warmed benchmark object and all other selected checkout inference objects. No production file is edited. Ensure supplied object matches the selected headers/ABI; root owns GPU/model/server execution. New binary is `ds4-bench-host-profile`; do not feed this synchronized diagnostic into throughput acceptance statistics.

Example root-run settings: source override frozen baseline, `DS4_QWEN4_TIMING=2 DS4_QWEN4_PLE_PREFETCH_TRACE=1 DS4_BENCH_DIAGNOSTIC_WARMUP=1`, same native262144/chunk8192, code fixture16K→16896 with step512, `--gen-tokens 0`. Save stderr/stdout/CSV and hashes. Warmup completion marker separates untimed warmup chunk reports from measured fresh-session reports. Compare stage cost at pos0/T8192, pos8192/T8192 and pos16384/T512 plus existing six-bucket profile lines. Inputs_staged means the caller staged inputs; it does **not** prove cache/prefetched-row hit. First chunk in a multi-chunk sync has true inputs_staged yet does synchronous PLE reads. A single512 append has no overlap allocation and stages in forward (false).

stage_ms includes host embedding/position/upload/PLE stage and, for inputs_staged, the caller-to-forward elapsed interval (including worker launch). wholeforward_ms includes staged-start-to-output-read but excludes later PLE join/progress callback. PLE read_ms measures background service; join_ms measures exposed consumer wait separately. Never add overlapped read duration to wall time. TIMING2 introduces six-bucket synchronization and can make overlap artificially easy; use it for attribution only. Native trace summary from ordinary cold-process guards independently shows negligible join exposure and does not include first-chunk/tail stage cost.

Validation executed here: diagnostic source generated into host-profile-specimen; `cc -std=c99 -Wall -Wextra -I. -fsyntax-only` passed; no model/GPU/server execution. Root can CPU build selected-worktree copy with command above. Source-only E4–E6 gates remain in gate-audit.md: first/tail host stage versus joins for E4; route histogram and dispatch skew before E5 permutation; live-range ownership before scratch alias; actual scan bucket/shared-head mechanism before E6 staging. No cache-hit speed claim is established by these diagnostics.
