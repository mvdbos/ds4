# E7 cache placement/source audit

2026-10-09. Read `AGENT.md`, E1/E7 and execution evidence. Source and CPU arithmetic only; no builds, model, GPU or server run. Production KV directories and source are unchanged. Reproducible source/evidence pins and arithmetic are in `source-evidence.json`, produced by `analyze_reachability.py`.

**Decision:** preserve the existing checkpoint policy pending one longer observation gate. E1 establishes good short sampled agent reuse and separates capacity churn; it does not establish long continued save cadence. There is a concrete source-level reachability limitation, but no E7 measured large gap yet. Do not implement near-tail or change interval based solely on this arithmetic.

## What E1 does and does not cover

Final E1 ran eleven sampled Responses requests, temperature0.6, low reasoning, opportunistic non-exact MTP, native context262144, chunk8192, requested continued10000/effective10240, isolated8GiB KV budget. Inputs were17066–17457 tokens. A switch returns restored16384 and evaluated850/886 tokens; restart evaluated921. Immediate continued turns evaluated20–38. Edited history correctly rebuilt and then resumed cheaply. The log contains cold, exact evict and shutdown saves but **zero continued saves**. Thus this sequence never exercises periodic save cadence.

At1GiB, approximately606–675MiB entries cannot coexist and switches replayed16–17K; this is capacity churn. At8GiB, all eleven requests fit without the pathological replay. Preserve this distinction from an incoming victim eviction bug. E1 final metadata explicitly says reported work is not an exact backend state/logit oracle.

Outgoing A checkpoints were stored at17214/17250/17286 using responses-visible keys, but returning A selected the16384 token-text cold key. This proves that an existing exact outgoing snapshot need not be text-prefix eligible for the next client rendering; it does not by itself prove a key bug. Longer growth behind the cold anchor may expose a placement gap that the17K fixture leaves small. A branch to an earlier history also cannot load a later full frontier merely by truncating its recurrent state.

## Actual selector and frontier ownership

`ds4_kvstore.c:756–773` rounds the requested interval upward to alignment2048 and selects only when `live_tokens % effective_step == 0`, above the minimum and later than the last stored frontier. Qwen prefill (`ds4.c:75358–75429`) evaluates chunks relative to the existing checkpoint, up to8192; it does not realign arbitrary resumed offsets to a global grid.

For uninterrupted full chunks starting at offset o, eligibility requires `gcd(8192,step)` to divide o. The CPU table below gives the first save and repeat spacing; it excludes final tails, decode callbacks, cold-boundary splits and scheduler quanta.

| Requested/effective | o=0 | o=2048 | o=4096 | o=6144 | Consecutive reachable full-chunk saves |
|---|---:|---:|---:|---:|---:|
|10000/10240|40960|10240|20480|30720|40960|
|20000/20480|40960|unreachable|20480|unreachable|40960|
|30000/30720|122880|92160|61440|30720|122880|

The actual E1 sampled live frontier17214 is not divisible by2048. None of these three intervals can be reached by adding full8192 chunks to it. A final prompt tail or serial decode can land on an eligible count, so source math is not a guarantee of zero observed saves. MTP may advance multiple tokens and tool-call decoding suppresses continued saving; both change actual opportunities. Logs, not the rounded label, establish cadence.

The exact frontier contract is already strong:

- Every successful Qwen chunk computes logits, completes GPU commands, joins its PLE reader, appends checkpoint token IDs and marks the checkpoint valid **before** exposing the progress callback (`ds4.c:75365–75429`).
- Server continued storage runs on those callbacks, after sync and before safe decode iterations; it never manufactures an earlier recurrent state (`ds4_server.c:11656,12955,14049,14188`).
- `ds4_kvstore_store_live_prefix_text` requires live tokens to exactly equal the proposed prefix, not merely contain it (`ds4_kvstore.c:974`). Qwen serialization rejects rewind/position mismatch and synchronizes before reading state (`ds4.c:62709`). Payloads include token IDs, logits, GDN/convolution state, KV/indexer/block rows, PLE history/context, MTP attention rows and positions. A supplementary near-tail save must own one such real frontier.
- Saves stage the payload in a unique temporary file, check space, write an isolated `.kv.tmp.PID`, flush/close and rename to publish. Failure unlinks the new temporary file; refresh discovers `.kv` files rather than arbitrary temp names. This protects completed-file publication during ordinary interruption, not power-loss durability: no fsync transaction is present. Pre-eviction occurs before final write, so a failed write can still have evicted other files under pressure. Use a sufficient-budget matrix first.

Existing server unit cases (`ds4_server.c:22462–22507`) cover rounded selector endpoints, duplicate suppression/retry and bounded size arithmetic. Existing managed tool replay covers a discarded streaming generation and resumed disk frontier, but uses2048 chunks/exact MTP and therefore supplements rather than proves this production-like geometry. No further compilation or live test was run in this audit.

## Root-only observation gate and conditional matrix

`root_long_probe.py` is prepared, syntax checked, and **not executed**. It uses existing sanitized E1 request templates and managed launcher helpers. A grows by at least32768 actual tokens after a sampled turn, switches to B and returns to A. It records actual input/live/restored/evaluated counts, progress/save lines, file manifests and first useful delta. A gap of at least8192 prior A tokens is a substantial-gap gate; inspect semantics and save reachability before attributing it to placement. The threshold is triage, not a policy acceptance criterion.

It uses fresh directories under this E7 evidence root, native262144, chunk8192, normal sampled opportunistic MTP and the production-like256000MiB KV budget. The large budget is a limit, not an eager allocation; the script rejects any `disk-cache-full` eviction as a confound. All new PID/log/KV directories are isolated. Root must stop other model processes using managed scripts and restore the normal managed server afterward. The probe never touches operator KV directories. Interval20000/30000 arms require an earlier summary with an observed substantial control gap.

Root invocation during its exclusive model window:

```sh
python3 speed-bench/results/2026-10-09-qwen38-e7/root_long_probe.py --root-run \
  --model gguf/Qwen3.8-Flash-Next-Q4.gguf \
  --vision gguf/mmproj-Qwen3.8-Flash-Next-Q8_0.gguf \
  --output speed-bench/results/2026-10-09-qwen38-e7/control-long
```

Do not interpret sampled text agreement as byte-exact state or next-logit parity. A retained policy candidate needs a state/logit oracle with **the same computation boundaries**, plus actual next decode after restore. If current placement shows no substantial gap, stop E7 at the observation/report gate and leave the broader fault matrix intentionally unexecuted.

If the gap is real, the root-only matrix in `conditional-matrix.json` covers aligned and actual unaligned offsets, requested intervals, branches before/after real checkpoints, restart, cancellation and copied partial files. Compare replay-plus-save wall time and measured write/deleted bytes/peak storage; preserve prompt/token/tool semantics. An already-reached near-tail save may be tested only after proving it is useful and bounding supplementary eviction priority. Do not split8192 prefill merely to hit a checkpoint interval, invent a recurrent prefix by truncation, or import all cache PRs without a matching signature.

## E5 scratch closure

**Intentional hold, source-audit only.** The plausible784MiB allocation-capacity saving is0.766GiB, about0.86% of the planned89.3GiB process on a128GiB host. Nominal arithmetic headroom is38.7GiB before OS/other use; this saving does not unlock a demonstrated required capacity point and has no measured speed value. It is not a measured RSS saving. The4-pair upper bound is not an implemented allocator.

The narrowest `blk`/`ple_val` reuse could save80MiB at8192 rows, but even it requires independent tensor views, ownership/free/accounting changes and ordinary/native/ragged/MTP/image/cancel/teardown gates. At this operating point those risks and qualification costs outweigh the unrequested memory margin. Keep the lifetime audit as provenance; implement nothing unless a later measured memory-pressure requirement changes the value calculation. This closes the scratch lane deliberately rather than claiming it completed an alias optimization.
