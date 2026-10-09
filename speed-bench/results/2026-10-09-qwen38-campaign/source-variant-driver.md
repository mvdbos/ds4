# Sequential source-variant driver

`source_variant_bench.py` has been checked with Python syntax compilation and `--help` only. No model/GPU run or server action was performed. It uses one fixed built `ds4-bench` with source override at process initialization, one child at a time. Nonzero child exit, timeout, missing output, full float32 frontier mismatch, insufficient decode length or changed greedy text stops the campaign before another child starts. It refuses known existing DS4 model processes; this is a precaution, not a substitute for the scheduler checking other huge models. It never stops/restarts servers.

Prepare frozen shaders and fixture outside the build tree if edits continue. Supply a historical model SHA256 to avoid rereading the entire 177GB artifact for metadata; it is labeled `historical-not-reverified`, with inode/device/mtime/size recorded. Without that option the driver hashes the full model once before timing. A full hash also warms filesystem pages and must be treated consistently across experiment invocations. Other .metal files and DS4 environment are recorded, with credential names containing KEY/TOKEN/SECRET/PASSWORD redacted (numeric `*_TOKENS` settings remain visible). The same worktree cwd supplies all unchanged shaders. #1154 rollback is removed from both arms; synchronized timing/profile diagnostics are rejected. Fresh child startup/Metal compilation/residency is excluded from reported component timings and included in per-run process wall time.

E0 command, substituting the already built worktree and frozen fixture/shader paths:

```sh
python3 /Users/matthijs/Projects/ds4/work/qwen38-campaign/source_variant_bench.py \
  --binary "$WORKTREE/ds4-bench" --cwd "$WORKTREE" \
  --model /Users/matthijs/Projects/ds4/gguf/Qwen3.8-Flash-Next-Q4.gguf \
  --prompt "$FIXTURE" --baseline-shader "$BASE_SHADER" --candidate-shader "$CAND_SHADER" \
  --model-sha256 "$VERIFIED_MODEL_SHA256" \
  --ctx-start 16384 --ctx-max 16384 --step-incr 8192 \
  --prefill-chunk 8192 --ctx-alloc 262144 --gen-tokens 64 --e0 \
  --output /Users/matthijs/Projects/ds4/work/qwen38-campaign/e0-source-driver
```

Success prints `SUCCESS: .../e0-source-driver/summary.json`. Expected artifacts: `manifest.json`, `results.json`, `summary.json`, `run-01-A/command.{json,txt}`, `raw.csv`, `stdout`, `stderr`, `exit.json`, `logit-hashes.json`, and `logits/frontier_016384.logits.json`. The dump option must already exist in this built benchmark; this script does not edit inference/benchmark C code.

Then remove `--e0`, change to a fresh output directory and use `--repeats 2` for eight process runs/four observations per arm, or `--repeats 4` for sixteen/eight. `--a-a` uses the same baseline source in both arms regardless of candidate path, estimating same-source variation. ABBA alternates with BAAB. It compares every frontier's JSON values reconstituted as IEEE little-endian float32 (9-digit JSON format round-trips finite float32), rejecting null/nonfinite values. Hashes must agree across all control/candidate runs. Paired candidate/control time ratios are computed from balanced block totals with a seeded block bootstrap; ratio <1 is faster. Four balanced blocks yield coarse uncertainty, and process restarts retain OS cache/thermal history. CSV tps has two-decimal precision; reconstructed times and bootstrap inherit that precision.

Long append example: `--ctx-start 131072 --ctx-max 133120 --step-incr 2048 --gen-tokens 64`; baseline prefix timing and 2K append are reported separately. Further near-native example: `--ctx-start 245760 --ctx-max 253952 --step-incr 8192`. Fixture must tokenize to the maximum frontier; teacher-forced decode additionally requires generated-token suffix in the corpus. Append generation is followed by checkpoint/snapshot restore or replay as selected by existing benchmark. `restore-policy.json` detects the snapshot cap replay warning; summary lists affected runs and labels initial-prefix replay outside CSV prefill/generation timing (included in process wall time). Explicit `--snapshot-max-gib 8` selects a bounded 8GiB cap **only after root verifies sufficient memory headroom**; absent this flag the driver retains the existing policy. It never sets the force-snapshot switch. Root's E0 long-frontier run reported 128K baseline 1448.86 tps and 512-token append 904.23 tps; the default 1GiB cap caused an additional untimed 128K prefix replay, so CSV component timings alone do not describe that run's total wall time. These are root-reported results, not runs executed by this driver audit.

The ordinary decode guard requests 64 tokens and compares printed greedy decoded text, including multiline content. Text equality is weaker than token-ID equality; frontier hashes cover pre-decode logits only. This driver does not establish per-decode-row/full internal-state or production opportunistic-MTP parity. Those remain separate required correctness gates. `--teacher-forced-decode` can stabilize the decode workload but suppresses the meaningful greedy-output guard. All raw logs remain available.

Fast pre-model mechanism triage exists in `tests/test_qwen4_kernels.c`:

```sh
DS4_METAL_QWEN4_SOURCE="$BASE_SHADER" QWEN4_BENCH=1 \
  QWEN4_BENCH_ONLY='moe mm q4k/mxfp4' "$WORKTREE/tests/test_qwen4_kernels"
```

Run from `$WORKTREE`, then sequentially repeat with `$CAND_SHADER` in ABBA/BAAB order. `bench_p_moe_mm_q4k` and `bench_p_moe_mm_q4k_lo` benchmark gate/up+down production widths, T2048×10 slots at 32 and 256 expert densities. `bench_run` warms 20 calls then batches ten timed calls under synchronization. Normalize against an unchanged selected component where useful. This exercises no huge model; it is a mechanism triage, and exact gate/up mid outputs still require the frozen old/new oracle described in the audit. The microbench does not substitute for end-to-end #1154-enabled evidence.
