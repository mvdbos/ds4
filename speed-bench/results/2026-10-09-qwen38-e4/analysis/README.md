# Offline E4 attribution

`trace_analysis.py` reads diagnostic JSONL only. It never opens a model, starts a server, or changes production code. It emits JSON and Markdown with baseline requested rows, actual sorted partition row-call order, deduplication, global distinct rows, pass/stage reuse, and hypothetical metadata-inclusive 0/64/256/512 MiB cache results.

```sh
python3 speed-bench/results/2026-10-09-qwen38-e4/analysis/trace_analysis.py \
  speed-bench/results/2026-10-09-qwen38-e4/probe-code-1/trace.jsonl \
  --json-out speed-bench/results/2026-10-09-qwen38-e4/analysis/probe-code-1.json \
  --markdown-out speed-bench/results/2026-10-09-qwen38-e4/analysis/probe-code-1.md
python3 -m unittest discover -s speed-bench/results/2026-10-09-qwen38-e4/analysis -v
```

Each trace path is an independent process generation. The same model/table namespace retains simulated rows across session switches within that trace; model/table replacement invalidates all slots. This is a hypothetical per-model cache, not a process-global cache. If the same engine address and table identity can be torn down and recreated within one trace, an explicit `model_generation` is required to distinguish that ABA lifecycle. The experiment's one-engine lifetime excludes that case.

The default pass labels infer the first `stage` at pos=0 as `warm`, the second as `measured`; subsequent pos=0 starts are `session-N`. Background read events are assigned to the next chronological consumer stage because v1 background span positions are placeholders. Optional `--labels labels.json` replaces individual read labels: `{"trace/path.jsonl":{"read-id":{"pass":"measured","corpus":"code","stage":"pos=0,count=8192,sync"}}}`.

Optional `--wall-times wall-times.json` supplies matching whole-pass diagnostic wall durations in milliseconds: `{"trace/path.jsonl":{"warm":10603.016,"measured":10707.269}}`. Each duration must include the fresh prompt and the retained append. The measured CSV supplies tokens/tps (rounded tps limits reconstructed wall precision); stderr supplies warm wall. `--wall-ms` alternatively bounds the entire collection. Bounds use synchronous PLE read wall plus exposed join wall, exclude background service, and assume zero cache overhead. Hit-proportional removal is an explicitly hypothetical sensitivity; row-hit fractions do not identify latency savings.

The 4-way hash-LRU policy estimates a C slot as 320 original BF16 bytes plus 32 metadata bytes; a 4096-byte header contains locks/control. Slot counts round down within the total budget. The Python simulator's sparse dictionaries/lists have unrelated memory costs. No candidate cache was allocated or timed. The simulator concatenates each concurrently running reader partition in deterministic part-index order; the trace does not reveal actual cross-thread cache lookup order. Same-set eviction ordering may therefore differ in a real implementation.

Successful row-call counts identify baseline requests, not physical SSD traffic. The trace separately preserves pread calls, requested bytes, returned bytes, errors/EINTR, and process-wide disk accounting spans. Failed reads are reported separately and excluded from simulated hits to avoid treating a bad/truncated BF16 row as successfully cacheable. Zero generation gives no decode or MTP evidence.

`--stage-wall-times` gives separate diagnostic bounds for fresh and retained append workloads: `{"trace/path.jsonl":{"measured":{"fresh":10224.663,"append":483.617}}}`. The fixed experiment identifies the append by count=512. `analyze_completed.py` regenerates `row-attribution.json` and `row-attribution.md` from successful completed `probe-code-1`, `probe-code-2`, `probe-text`, `probe-metal`, and `probe-agent` runs, reconstructing measured fresh/append wall from the two CSV rows and warm whole-pass wall from stderr.

Page coverage uses the real table offset and each 320-byte row extent, including rows straddling page boundaries. Both 4096- and 16384-byte pages are reported. Distinct pages are table-aware across a stage; hypothetical page-fetch bytes sum unique touched pages per read event. This assumes perfect coalescing across that event's sub-batches and readers and excludes useful existing filesystem page reuse. It is a byte-amplification estimate, not a recommended I/O policy or physical-read measurement.

## Balanced cache acceptance

Run `python3 speed-bench/results/2026-10-09-qwen38-e4/analysis/acceptance_analysis.py` to regenerate `cache-acceptance.json` and `cache-acceptance.md`. Only `perf-{text,code,agent}-bN-{A|B}{1|2}` folders are eligible. A is the original source control; B is the 256 MiB candidate. Clear/cross/triage cases are rejected or excluded. Pending runs and incomplete blocks never enter timing estimates. Actual command-file creation order must be ABBA or BAAB. Planned campaign: four text blocks, two code blocks, two synthetic-agent blocks.

Each block ratio is the candidate geometric-mean tokens/s divided by the control geometric mean; aggregate ratios use the geometric mean over complete blocks. The conditional 95% block-bootstrap interval enumerates all `n^n` ordered resamples of the `n` observed block ratios and uses linearly interpolated percentile endpoints. This yields 256 draws for four blocks and just four for two blocks. It describes these observed blocks and is not a general thermal/host confidence claim. Fresh/append ordinary decode rates are separate; a fifth metric is the equal-weight geometric mean of both ordinary decode frontiers.

The analyzer compares complete 248320-float frontier rows after conversion back to their original f32 representation, separately for each corpus/frontier. Raw decoded greedy output is also compared where present, including embedded newlines. The benchmark does not emit generated token IDs, so decoded text equality cannot establish ID equality. Once-per-second process RSS and cumulative cache stats remain explicitly separate from isolated cache allocation, peak memory, or prefill-only counters.

### Separate release and prototype campaigns

Use `--root speed-bench/results/2026-10-09-qwen38-e4/release-performance --campaign-label fixed256-prompt-only-release` for the final release campaign; its reports are saved under that directory's `analysis/`. `--prefix` optionally selects another run-name prefix. A single invocation reads only direct children of its selected root and prefix; nested `replay-agent/`, triage and other qualification directories never enter acceptance statistics. Mixing candidate policies or binary identities within a campaign is rejected. The old root's all-row prototype campaign remains separate.

Release manifests name `fixed256-prompt-only-release` and omit diagnostic cache MIB/stats environment knobs; absent final cache counters are reported as unavailable. Primary gen64 runs require a nonzero first-frontier saved snapshot and no `replaying prefixes` warning. Agent runs additionally require `DS4_BENCH_SNAPSHOT_MAX_BYTES=2147483648` in the manifest and a payload fitting that cap. The append therefore follows restored-prefix ordinary generation, unlike the original gen0 live-prefix attribution probes. Old agent runs with the default 1 GiB cap and an untimed replay are excluded.

## Independent guards

`long_decode_analysis.py --root .../long-decode-code` reads only `b1/b2-{A|B}{1|2}` gen512 fresh-only code runs. Whole and steady ordinary decode are reported separately; no snapshot or retained append is expected. Its output remains separate from gen64 primary acceptance.

`cold_pages_analysis.py --root .../cold-pages-text` reads the analogous two text blocks at gen64 fresh/+512. B must identify the cold anonymous-pages diagnostic policy, set the after-warmup reset flag, and emit exactly one `E4 cold-pages: reset complete; fresh mapping before measured session` marker. A must emit none. Full logits/text, restored-snapshot conditions, source stability and balanced order are checked. These trials keep weights/pipelines warm and replace B's anonymous row-cache mapping after disposable warmup; they do not establish cold model or SSD/filesystem conditions. The restored append reuses rows populated by the measured first prompt.
