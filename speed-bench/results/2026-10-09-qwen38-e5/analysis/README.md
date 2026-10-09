# E5 offline expert attribution

`expert_analysis.py` reads only diagnostic JSONL. It never starts a model/server, builds, or edits production source. Example:

```sh
python3 speed-bench/results/2026-10-09-qwen38-e5/analysis/expert_analysis.py PROFILE/counts.jsonl \
  --json-out speed-bench/results/2026-10-09-qwen38-e5/analysis/expert-attribution.json \
  --markdown-out speed-bench/results/2026-10-09-qwen38-e5/analysis/expert-attribution.md
python3 -m unittest discover -s speed-bench/results/2026-10-09-qwen38-e5/analysis -v
```

The diagnostic's explicit `phase=measured` excludes disposable warmup; legacy inputs may use a JSONL `warmup_complete` marker or inferred first/second pos=0 minimum-layer session boundaries. Warmup remains excluded unless `--include-warmup` is requested. The final schema has `event=moe_counts`, counts[E], conserved T*K, layer/position, profile buckets, and exact flat `dispatches[]` for mid/down.

Grid threadgroups and loop stride are separate: SIMD tails may launch one stripe while retaining the main `tiles_per_launch` stride. Work above stripe cap is processed in additional loop iterations, not dropped. NAX64 tails use a 32-wide remainder kernel; SIMD tails choose 8/16/32/64. The analyzer checks conservation across these actual main/tail launches.

Count CV/Gini/entropy and active-count median describe skew. Padding counts describe token-lane capacity. Inactive dispatched threadgroups return early and do not cost a full GEMM. None proves GPU occupancy loss or scheduling headroom.

Current/small-count-first/large-count-first comparisons are deliberately coarse FIFO illustrations: each expert is treated as one indivisible bundle of replicated tile iterations on arbitrary equal workers. Actual GPU work is striped, execution order is unspecified, and cache/spatial effects, early returns and sort/packing/scatter overhead are absent. Proxy makespans cannot estimate speed gains. Permuting experts preserves tile/grid counts; any candidate requires measured end-to-end timing and exact token/route/reduction identity.

Seven synchronized MoE timing buckets exclude attention, GDN and other prefill work. Count readback synchronization is separate. Diagnostic whole-model rates are not acceptance timing. Scratch lifetime/memory aliasing is a separate ownership audit.
