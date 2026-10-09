## What and why

Save the complete incoming prompt before generation for eligible text-only Qwen Responses requests on Metal. This gives a long conversation a reusable checkpoint when the single server session switches to another task, so returning to that conversation can resume near the end of its history instead of evaluating tens of thousands of tokens again.

In the reproduced agent workflow, returning to a roughly 73K-token conversation restored only 16K tokens and replayed about 57K. With this change, the return restored roughly 73K tokens and evaluated only 48–51. Mean return time fell from **38.404 s to 0.976 s**, and the complete four-request workflow fell from **99.664 s to 62.872 s (−36.92%)** in one balanced measurement block. The improvement comes from avoiding repeated prefill work on affected returns. Eligible requests incur an additional full-state checkpoint write.

Two existing behaviors explain the missed reuse:

- Periodic continued checkpoints require an aligned token count. The long append started at 17,162 tokens (778 modulo 2,048), so 8,192-token prefill chunks never reached a multiple of the effective 10,240-token checkpoint interval. No continued checkpoint was saved.
- An outgoing checkpoint's Responses-visible key can cease to match the client-replayed history when sampled reasoning is represented differently. Saving the incoming prompt captures the history that the client already supplied, before new output is generated.

## Implementation and bounds

The save uses the existing exact-token payload and Responses-visible key/trailer mechanism at the already reached prompt frontier. A request is eligible only after at least one prefill chunk of new work beyond the greater of its incoming reusable frontier and any cold checkpoint successfully stored by that request. Prefill chunking, recurrent state, model arithmetic, MTP sampling/depth and the periodic checkpoint selector are unchanged.

Supplementary checkpoints are expendable:

- After successful publication, at most **two** supplementary files occupy at most **min(cache budget / 8, 16 GiB)**.
- Supplement admission never evicts ordinary checkpoints. Supplements are evicted first under ordinary cache pressure.
- Estimated-size and checked-inventory rejection happens before GPU readback/state staging. Actual-size and trailer checks still run after staging.
- Inventory failures skip saving; incompatible existing files are preserved. A supplementary attempt does not rewrite a compatible ordinary duplicate. An ordinary store can promote a compatible supplement by updating its reason byte.

Publication reuses the existing atomic per-file mechanism. Multi-file pruning is not transactional: an old supplement deleted before a later I/O failure cannot be restored. The bounds cover successfully published files; they do not repair externally modified caches at startup or include transient staging files.

The checkpoint file already contains a one-byte `reason` field recording why it was saved (for example, `cold` or `continued`). This change adds `near-tail` (`DS4_KVSTORE_REASON_NEAR_TAIL`, numeric value **7**) for the supplementary completed-prompt checkpoints. The cache uses this tag to identify them for the separate count/byte limits and to evict them before ordinary checkpoints. The file layout, key and state payload format are unchanged. Older readers can still load the state, but treat the new tag as unknown and do not apply its eviction priority.

## Performance

Hardware and configuration: Apple **M5 Max, 128 GiB**, Metal, resident Qwen3.8-Flash-Next-Q4 (**Q4_K gate/up, MXFP4 down**), native context **262,144 tokens**, prefill chunk **8,192 tokens**, KV budget **256,000 MiB**, requested continued interval **10,000 tokens** (effective **10,240** after alignment), temperature **0.6**, and opportunistic/non-exact MTP. Existing PLE prefetch (#1154) and Q4 register reuse (#1198) are included in the baseline.

Four independently initialized workflows ran in original/release/release/original order (ABBA). Each workflow consisted of an initial A request, a long A append, a switch to B, and a return to A. Initial/user inputs were the same; each arm retained its own sampled output history. Client wall times include state staging, checkpoint save/load and generation, and exclude engine startup. No capacity eviction occurred.

| Measurement | Original mean | Release mean |
| --- | ---: | ---: |
| Complete four-request workflow | 99.664 s | 62.872 s (−36.92%) |
| A-return client wall | 38.404 s | 0.976 s |
| A-return cached / evaluated tokens | 16,384 / 57,120–57,124 | 73,454–73,456 / 48–51 |
| Long append client wall, including saving | 37.120 s | 37.719 s |
| Logical write estimate from rounded save logs | 5.579 GiB | 6.575 GiB |

Mean newly published file bytes increased by **1,068,813,966.5 bytes (+17.84%)** per workflow. These file-byte measurements and rounded logical write estimates do not measure physical SSD writes. The existing logged save clock excludes GPU state staging/readback; complete client wall time includes it.

Initial request means were **12.063 s → 12.198 s (+1.12%)**. Those requests did not meet the new-save threshold, so this small block does not establish a causal first-use regression. One balanced block provides descriptive evidence, with no confidence interval or claim of identical generated histories. This change does not increase raw prefill-kernel throughput.

## Correctness and recovery

- **Checked-in portable store fixture:** exercises the actual store with tiny mock payloads, including exact mock-state restore, ordinary checkpoint preservation/promotion, namespace/context/model compatibility, count/byte bounds, zero staging for known oversized saves, and injected staging/write/rename/inventory/prune failures. It adds no production test hooks.
- **Checked-in model regression:** compares complete serialized payloads and all finite vocabulary logits before/after saving, immediately after restore before any append, and after matched appends and the next ordinary decode against an uninterrupted reference with the same boundaries. It uses one active session, 32 speculative-API history tokens sampled at temperature 0.6, and a synthetic visible key/trailer. It makes no claim about a particular draft acceptance count. Real API renderer eligibility is covered separately by the managed API gates.
- **Local managed API recovery gates:** passed fresh-process restart, branches before/after the supplement, prefill cancellation, decode cancellation, and fallback with copied truncated/temporary files. Prefill cancellation intentionally invalidates the selected cache; retry recovers from an older intact anchor. Decode-cancellation retry discards partial output. All tool IDs were restored. These local gates depend on existing local Qwen tool-history, EOS and parent fixes, which this PR does not include; they do not establish equivalent coverage for upstream's existing Qwen tool-map scanner.
- **Notable fixture failure:** a completed-only assertion initially rejected a bounded 512-token retry that correctly ended as incomplete/max_tokens. Independent offline validation of the preserved request, events and trace confirmed recovery. The failed summary was retained, and missing retry timing was not reconstructed.

## Validation

All commands below passed on the isolated upstream checkout at `fc80bd695da76ee14bcb86820bf900a5cdfda806` plus this patch:

```sh
make -j8
make -j4 test-kvstore-near-tail ds4_test
./ds4_test --server
make -j4 tests/test_qwen4_prompt_checkpoint
./tests/test_qwen4_prompt_checkpoint \
  /path/to/Qwen3.8-Flash-Next-Q4.gguf \
  tests/long_context_story_prompt.txt \
  131072 8192 /tmp/qwen-checkpoint-128k-new
make -j8 cpu
git diff --check
```

The default Metal build, portable store fixture, frontend checks and strengthened model gate with a **131,072-token prefix / 8,192-token append** passed. CPU compilation passed; CPU model inference was not run. The same public model test linked against the frozen local engine/store passed with a **16,384-token prefix / 8-token append**. The saved frontier includes the additional 32 speculative-API history tokens in both public gates.

The earlier local prototype also passed the **16K/128K prefixes × 1/8/8,192-token appends** matrix for save neutrality, restored logits, and matched append/next-decode full-state checks. The public regression strengthens this coverage with immediate restored-payload comparison before append.

A standalone upstream managed text smoke test passed the **15K → 71K → B → A** workflow. Its first return selected an ordinary outgoing checkpoint, so a separate fresh process containing only the cloned new supplementary file verified that the supplement itself restored **71,340 tokens in 0.892 s**. Local long-tool workflow/recovery gates and balanced timings ran separately atop the existing local history fixes. All model/server runs were sequential, with isolated test caches and managed launch/stop scripts.

Inference kernels and engine arithmetic are unchanged. The new server hook is Metal-only; Qwen SSD/distributed/TP paths already reject this model configuration. Shared store behavior has portable regression coverage, but external CUDA/distributed hardware and a multi-hour agent soak were not tested. Promotion flush/close and rollback-unlink failure paths were source-reviewed, not directly fault-injected. The PR contains the checkpoint policy and focused regression tests.
