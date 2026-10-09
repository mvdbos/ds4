# Qwen3.8 benchmark audit — 9 October 2026

Read-only source audit, not new performance evidence. Read AGENTS.md, AGENT.md and the optimization plan. Observed HEAD b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c. No model process, server lifecycle action, build or test was run. Only this report was written. Existing documentation changes were left alone.

## Recommended sequence and commands

Run model-free kernel gates first. Run huge-model fixtures sequentially in a separately scheduled window, with the managed server stopped through `~/.bin/ds4-stop`; restore it through `~/.bin/ds4-q38fn-start`. Never start a server with a test script that owns its own server process. Do not run large CPU inference. Leave #1154 enabled: `DS4_QWEN4_NO_PLE_PREFETCH` must be absent for both arms.

```sh
make -j4 ds4_test ds4-bench speed-bench/metal_prefill_variant_bench tests/test_qwen4_kernels tests/test_qwen4_moe_mm_specialize tests/test_qwen4_ple_prefetch
make test-qwen4-kernels test-qwen4-prefill-reuse
```

`test-qwen4-prefill-reuse` runs convolution and MoE specialization tests. Also select Q8, n-gram, vision or command-memory gates if their code/lifetimes are affected; avoid unrelated expensive testing by default. **`./tests/test_qwen4_ple_prefetch "$MODEL"` is a real-model test**, scheduled sequentially in the model window: it includes ds4.c with hooks to compare every chunk frontier and subsequent decode across control, overlap, thread-start failure, read failure and cancellation/resume. It is stronger current coverage than the older local smoke sources.

After adding a **dispatch-time** rollback switch for a single exact candidate (placeholder `DS4_QWEN38_Q4K_REUSE` below, not currently implemented), the following is a reliable single-engine experiment:

```sh
MODEL=/Users/matthijs/Projects/ds4/gguf/Qwen3.8-Flash-Next-Q4.gguf
PROMPT=/Users/matthijs/Projects/ds4/speed-bench/promessi_sposi.txt
env -u DS4_QWEN4_NO_PLE_PREFETCH ./speed-bench/metal_prefill_variant_bench \
  --model "$MODEL" --prompt-file "$PROMPT" \
  --candidate-env DS4_QWEN38_Q4K_REUSE --control-value 0 --candidate-value 1 \
  --prefill-chunk 8192 --prefix-tokens 16384 --warmup-tokens 16384 \
  --ctx 262144 --repeats 4
```

For A/A use an inert marker instead of the real candidate selector with all real candidate behavior held at baseline. Four repeats are 16 measured requests, **8 observations per arm** (each repeat is ABBA or BAAB). Two repeats give 4 per arm for triage. Capture stdout/stderr verbatim. Do not use `--tolerate-drift`: even accepted drift runs print `exact=yes`, a known misleading label.

Append: retain the same options and set `--initial-tokens 131072 --prefix-tokens 133120`. The initial prefix is untimed but recomputed under each arm before every request, making this potentially ~25–30 minutes for 16 measured requests rather than a quick 2K test. Use fewer blocks for initial long-frontier triage, and freeze a prompt that tokenizes to at least 133120 tokens. A 1K append at 245K can use `--initial-tokens 250880 --prefix-tokens 251904`, with room for subsequent output under native 262144 context. Define “245K” explicitly in token counts.

128–512 token ordinary and production opportunistic-MTP decode guards require a separate fixture: the variant harness has no decode or MTP option and opens its engine with MTP disabled. Compare candidate/control under identical chunk geometry and policy, not just MTP versus serial. Time fixed output lengths and compare full logits or serialized float bits at each matched frontier as well as generated token IDs. Repeated >2% decode loss needs an explicit separate tradeoff verdict.

## What the existing variant harness proves

`speed-bench/metal_prefill_variant_bench.c` options: model, prompt-file, candidate-env/value, control-value, repeatable extra-env and control-env (16 each), prefill-chunk (default 4096), prefix-tokens (8192), initial-tokens, warmup-tokens (32), ctx, repeats (2), tolerate-drift and interleave. Context must exceed prefix/warmup maximum by at least one token. Corpus must tokenize to the needed maximum: it does not repeat or synthesize tokens.

Control applies control-only settings and removes candidate-only settings; candidate removes control-only settings and applies candidate settings. Model engine is opened once under control, warms weights, then runs one warmup session per arm. Every measured request creates/frees a fresh session, optionally establishes its initial prefix, measures session sync only, checks final position, poisons and copies host logit buffers, and memcmp-checks the **entire final vocabulary** against the first control. Aggregate tps is total tokens/total seconds. No internal-state comparison, decode, HTTP/callback latency, actual agent task or disk-cache eviction is covered. Warm PLE/OS cache is shared; fresh KV is not cold disk.

`--interleave` alternates arm per chunk within each fresh session and swaps parity next repeat; initial/final lengths must be chunk multiples. It can reduce machine drift and demonstrate mixed scheduling, but it is not an independent all-control/all-candidate measurement. Ordinary ABBA/BAAB is preferable for acceptance. Bootstrapping balanced block time ratios avoids treating correlated adjacent requests as independent; preserve A/A variability. Stage timing (`DS4_QWEN4_TIMING=2`, MoE profile and encoder timeline) synchronizes and is diagnostic only.

## Shader selection and exact kernel fixtures

`ds4_metal.m:4753` concatenates separate .metal files into a single library at engine initialization. `DS4_METAL_QWEN4_SOURCE=/absolute/path/qwen4.metal` is a source-file override. Default source paths are relative to cwd, so a different worktree/binary run from the wrong cwd can silently read another checkout's shaders. Preserve all shader hashes and cwd. Source overrides cannot switch shaders per ABBA arm inside this harness: use two distinct kernel entry points and a dispatch-time selector, or separate sequential processes/binaries. Init-cached switches are also unsuitable.

The most useful exact prefill fixture is `tests/test_qwen4_moe_mm_specialize.c`: Q4_K and MXFP4 alongside IQ2/Q2/Q8/Q4_0, token sizes 8,9,16,17,24,31,32,33,48,63,64,65,95,96,97,127,128,129,257,8191,8192,8193; hot/empty experts, scattered token-slot routing and poisoned fourth-slot padding. It byte-compares all gate/up and down outputs across specialization, tile, tail and reuse variants. It forces simdgroup arithmetic with NAX off. **For register reuse, add old/new candidate coverage to this oracle; the existing specialization switch cannot compare two revisions of the same kernel.** D=256 exercises only one Q4_K superblock; add D=2560 or a production width to cover repeated low/high-nibble pair transitions and multi-superblock reuse, preserving tails/guards.

`tests/test_qwen4_kernels.c:test_moe_mm_tiles_exact` uses T=641, E=F=256, frozen routing lists, a hot 21-tile expert, partial/empty experts, poisoned output guards and Q4_K with Q8 or MXFP4 down. Cap/tile simdgroup variants are exact; NAX portions use numerical comparisons, so suite PASS alone is not candidate bit equality. `test_q4k_ordered_exact` exercises E=2560, varied scales/minima, negative gates, T=1/2, F=640/641, shared experts and all NR1/2×NSG1..8, then downstream projection/reduction. It is a **decode** arithmetic oracle and won't prove the tiled prefill change. Target it via `DS4_TEST_QWEN4_Q4K_ORDERED_ONLY=1 ./tests/test_qwen4_kernels` if shared decode helpers change. `DS4_TEST_QWEN4_MV_EXACT=1` covers Q4_K/MXFP4 decode specialization.

Microbench: `QWEN4_BENCH=1 QWEN4_BENCH_ONLY='moe mm q4k/mxfp4' ./tests/test_qwen4_kernels`. The substring selects production-shaped 256-expert T2048×10-slot MoE. `bench_run` warms 20 calls, batches/synchronizes reps and reports us. It is useful for mechanism/pressure, not a whole-model claim or a drop-in ABBA oracle. HC norm reuse has separate model-free exact and timing modes `DS4_TEST_QWEN4_HC_NORM_REUSE_ONLY=1` and `..._BENCH=1`.

## Logits, cache and lifecycle guard limitations

`tests/test_qwen4_logit_dump.py` creates FT_LIST binary float32 all-row/teacher-forced dumps for 6/132/136 tokens, crossing a 128-row buffer. It permits max error <0.03 because row geometry differs. Its PASS is **not** an exact A/B gate. For exact candidate/control compare the same manifest/chunk geometry and raw `.bin` byte payloads. FT_LIST is a batch first-token diagnostic (`DS4_QWEN4_GPU=1 DS4_QWEN4_FT_LIST=manifest ./ds4 --metal -m ... --first-token-test -p hello`); token IDs and output paths determine all rows. CLI `--dump-logits` writes full final logits JSON at 9 significant digits (round-trippable finite float32), but raw binary is the stronger byte oracle. State/intermediate oracle still needs explicit harness coverage.

`tests/test_qwen4_mtp_limits.py` launches six sequential model processes (plain/MTP for one-row, two-row/depth-three and unfused 128 cases), each timeout 180s, small ctx256 and 24-token greedy continuation. It covers opportunistic `--mtp` at temp0 but not production nonzero-temperature distribution. `test_qwen4_steering.py` compares greedy output with exact-MTP and inspects draft activity; keep steering boundary cases for HC scheduling. `test_qwen4_checkpoint_replay.py` owns/restarts its server; adapt to managed launcher before using. The plan's ds4_test checkpoint/restore/snapshot/rewind suite loads a real model and exact-MTP mode is supplemental; repeat relevant cases under production opportunistic MTP. Model loading/residency dominates the small Python case runtimes; no current elapsed runtimes were measured.

Useful historical artifacts (ignored, require `rg --files --no-ignore`):

- `speed-bench/results/2026-09-29-qwen-ple-prefetch-integration/{REPORT.md,cancel_smoke.c,fallback_smoke.c,abba.stdout,append-1k.stdout}`. Cancel immediately after first 8192 chunk, resume to16K and compare rollback logits; forced EBADF retries synchronously. Rebuild smoke sources against current objects before use; do not trust stale binaries.
- `speed-bench/results/2026-09-29-qwen38-q4-pp/{run_one.sh,analyze.py,batch.sh,run_m5.sh,run_chunkconfirm.sh}`. Monitoring captures vm_stat, swap, iostat and process RSS but hardcodes repo/output paths and ds4-bench process name; page-byte conversion incorrectly hardcodes 4096 on machines with other page sizes. Adapt to actual page size and harness process name. It writes historical outputs and is not safe to invoke unchanged. Analyzer summarizes medians/peaks, not paired-bootstrap uncertainty.
- `speed-bench/results/2026-09-29-qwen38-fresh16k-profile/{run_diag.sh,gpu_breakdown.py,parse_timeline.py}` and archive PLE/PR1149 reports preserve profile and raw-run precedents. Instrumentation must be separate from acceptance; #1149's changed logits and #1154's already baseline gains must not enter new incremental totals.

## E3 feasibility and requirements

Current source has no `DS4_QWEN4_NO_HC_DEFER` implementation; referenced donor abbreviated commit 04dbebe is absent from this Git object database. This is a **local feasibility assessment from current code and the reviewed plan**, not a donor-diff review or a measured verdict. Porting E3 is a separate scheduling change after E2: expected donor estimate 1.3–2.4% is historical only. Compare E3 alone first, then baseline/staging/HC/both factorial; do not assume additive gains.

Materialize pending HC writes before PLE residual consumers, final trunk/predictor capture, steering, dumps and tiny verification rows; preserve operation order and rounding. Byte-check R, normalized xn and injection outputs for T1/2/3/4/8/9 and larger batches with nonzero initial state, every mixer format, image history, exception boundaries and ping-pong reuse. Preserve copied PLE history and worker ownership, join-before-callback/cancellation, completed-chunk logits/checkpoint frontier, failed-read synchronous fallback, cancellation/resume and no read after scratch reuse. Restore/checkpoint tests must compare next actual decode with uninterrupted same-boundary control, not only serialized bytes. MTP predictor persistent state, verify snapshots/restore and subsequent draft behavior need their own checks. Metal API validation and command-memory tests are appropriate if asynchronous ownership changes.

For E3's own build the plan command is valid only once rollback exists: inert `--candidate-env DS4_QWEN4_HC_DEFER_AB` with `--control-env DS4_QWEN4_NO_HC_DEFER=1`. Keep #1154 on in both arms. Reject any exactness failure regardless of speed.
