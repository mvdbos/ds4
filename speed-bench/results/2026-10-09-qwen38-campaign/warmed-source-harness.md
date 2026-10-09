# Warmed same-source benchmark diagnostic

Source-only audit confirms lazy PSO creation in `ds4_metal.m:qwen4_dispatch_resident`: tiled MoE specialization caches by kernel/type/tail and calls `newFunctionWithName:constantValues:` plus `newComputePipelineStateWithFunction:` on the first matching dispatch. Engine initialization and `--warm-weights` alone do not exclude that first-dispatch CPU compilation from `ds4_session_sync` timing. Prior cold per-process source runs therefore mix kernel runtime and first-use compile costs.

`prepare_warmed_bench.py` creates a **diagnostic copy** of the selected checkout's current ds4_bench.c, inserting warmup immediately after prompt validation and before measured session creation. No production C/Metal file is edited. Output includes `ds4_bench_warmed.c` and a small supplemental Makefile linking the selected checkout's unchanged inference objects. Restricts warmup to ordinary single-device Metal; no MTP/distributed test is implied.

```sh
CAMPAIGN=/Users/matthijs/Projects/ds4/work/qwen38-campaign
python3 "$CAMPAIGN/prepare_warmed_bench.py" \
  --source-root "$WORKTREE" --output "$CAMPAIGN/warmed-harness-worktree"
# Run from the selected WORKTREE; compile/link only, no GPU execution:
make -C "$WORKTREE" -f Makefile -f "$CAMPAIGN/warmed-harness-worktree/warmed-bench.mk" diagnostic-warmed-bench
```

Invoke the existing driver with the generated `--binary "$CAMPAIGN/warmed-harness-worktree/ds4-bench-warmed"`, selected `--cwd "$WORKTREE"`, frozen baseline/candidate shaders and fixture, **`--warmup-session`**, and the normal ctx/chunk/64-token settings. Use `--a-a --repeats 2` for warmed same-source variance, then a fresh output path without `--a-a` for source ABBA. `--e0` gives one warmed baseline smoke if root schedules it. One process at a time; root owns all actual GPU/model/server runs.

Per process, one disposable session syncs the same complete prompt frontier sequence (including final tail/append shape), then performs64 greedy decode tokens at the last frontier, and is freed. A fresh measured session is created on the **same engine and source**. Pipeline cache and weight/OS/PLE warmth persist, KV/recurrent state does not. There are never two live sessions from this insertion. Warmup cost is outside CSV timing but inside process wall time, with an explicit completion marker and `warmup.json`. Missing/mismatched completion marker is fatal when the driver requires warmup, preventing an ordinary old binary from silently providing cold data.

The measured benchmark retains its original timing boundaries, snapshots/replay behavior, frontier float32 JSON hashes and greedy text guard. Long append warmup can be expensive: it builds through every requested frontier before the measured initial prefix. Decode warmup at final frontier warms ordinary decode shapes; it does not claim predictor/MTP or all possible dynamic branches are warmed. Exact candidate routing and identical fixture make exercised tiled shapes match; unseen specialization keys can still compile later. Diagnose residual first-run anomalies separately if necessary. Warmup itself does not change timing arithmetic or the baseline reference bits. Compare warmed A/A and warmed A/B; do not pool old cold-process observations with new warmed observations.

Validation executed here: generator ran on main source into `work/qwen38-campaign/warmed-harness`, generated diagnostic C passed `cc -std=c99 -Wall -Wextra -I. -fsyntax-only`, both Python files passed syntax compilation, updated driver `--help` passed. No engine opened, GPU/model benchmark or server lifecycle operation occurred. Root should build the generated copy against its selected candidate worktree, whose ds4-bench includes frontier dump support. Keep generator/source/binary hashes with the experiment.
