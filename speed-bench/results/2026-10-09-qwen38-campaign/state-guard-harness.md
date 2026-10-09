# Exact persisted-state and ordinary-decode diagnostic

New isolated generator `prepare_state_guard.py` builds on the warmed diagnostic copy, leaving running binaries/production sources untouched. Root alone runs the model. It writes every measured prefill frontier's serialized snapshot payload and full raw float32 vocabulary row after each ordinary decode step, plus token-ID/position TSV. Save→load→resave in the same session must be byte-identical before writing, following `ds4_test --session-snapshot`. Speculative/MTP decode is rejected for this focused guard.

```sh
CAMPAIGN=/Users/matthijs/Projects/ds4/work/qwen38-campaign
python3 "$CAMPAIGN/prepare_state_guard.py" --source-root "$WORKTREE" \
  --output "$CAMPAIGN/state-guard-selected-worktree"
make -C "$WORKTREE" -f Makefile -f "$CAMPAIGN/state-guard-selected-worktree/state-guard.mk" diagnostic-state-guard
```

Root sequentially runs the same generated binary with baseline/Q4 shader overrides. Create fresh baseline/Q4 dump directories; no automatic server actions:

```sh
mkdir -p "$GUARD_OUT/baseline" "$GUARD_OUT/q4" "$GUARD_OUT/baseline-frontier-logits" "$GUARD_OUT/q4-frontier-logits"
# Then repeat identical arguments with Q4 source and Q4 destinations.
env -u DS4_QWEN4_NO_PLE_PREFETCH \
  DS4_BENCH_DIAGNOSTIC_WARMUP=1 \
  DS4_BENCH_SNAPSHOT_MAX_BYTES=1073741824 \
  DS4_BENCH_DUMP_FRONTIER_STATE_DIR="$GUARD_OUT/baseline" \
  DS4_METAL_QWEN4_SOURCE="$BASE_SHADER" \
  "$CAMPAIGN/state-guard-selected-worktree/ds4-bench-state-guard" \
  --metal -m "$MODEL" --prompt-file "$FIXTURE" --warm-weights --show-output \
  --ctx-start 16384 --ctx-max 16896 --step-mul 1 --step-incr 512 \
  --ctx-alloc 262144 --prefill-chunk 8192 --gen-tokens 64 \
  --csv "$GUARD_OUT/baseline.csv" \
  --dump-frontier-logits-dir "$GUARD_OUT/baseline-frontier-logits" \
  > "$GUARD_OUT/baseline.stdout" 2> "$GUARD_OUT/baseline.stderr"
python3 "$CAMPAIGN/compare_state_guard.py" "$GUARD_OUT/baseline" "$GUARD_OUT/q4" \
  --frontiers 16384 16896 --gen-tokens 64 --output "$GUARD_OUT/exact-state-decode.json"
```

Use16 decode tokens for initial triage, identically in both arms/comparator. The helper rejects cap>8GiB and payload above chosen cap rather than silently omitting state. Default1GiB is suitable only if actual16K payload fits; inspect reported bytes. Roundtrip briefly holds two payload copies: require headroom for2×actual payload plus engine/session/background memory. Fresh directories are essential; comparator rejects missing/additional files, wrong token positions, nonfinite decode rows and any byte/hash mismatch.

`qwen4_session_save_payload` (ds4.c:62709) includes deterministic uint32 header geometry/version/row position, exact checkpoint token IDs, full frontier logits, mtp_rows marker, all linear-layer GDN recurrent state and convolution history, active attention K/V plus indexer/block-key caches, PLE float history and preceding n-gram tokens, mrope delta and position vectors. Header is explicitly initialized, remaining fields zero; no timestamp/process pointer is serialized. Write only ptr[0:len], excluding cap and fmemopen trailingNUL. Full payload bytes are compared across processes without stripping fields.

This is full serialized execution state needed by ordinary restore, not every ephemeral scratch buffer or live speculative verifier/draft bookkeeping. Existing MTP restore/snapshot/rewind tests remain supplemental gates. No field is removed to hide inactive-cache mismatch. Per-token full logits and actual token IDs validate ordinary continuation after load/resave, stronger than rendered text alone.

Snapshot dump is after prefill endpoint/before generation timer. Decode dumps occur after each token endpoint; total generation duration subtracts measured dump overhead. Serialization/readback/disk synchronization still perturbs execution/thermals/cache: **do not use this correctness harness for speed claims**. Retain warmed uninstrumented ABBA for acceptance. Existing benchmark snapshot/replay restore after generation determines subsequent append exactly as before, with matching geometry across sources.

Validation: generated diagnostic C passed syntax-only on main source; Python generator/comparator syntax and comparator help passed. No GPU/model/server run. Regenerate against selected worktree for actual CPU build; keep binary/shader/fixture identities and raw logs. Existing local generated source is a compile specimen, not parity evidence.
