# Qwen3.8 E1 cache audit — 9 October 2026

## Verdict

The controller's subsequent bounded 8192 MiB replay fixture completed all eleven requests with no findings: switches and restart restored 16384 tokens, and both post-restart and post-edit continuations reused live state. A 1024 MiB pressure arm exposed full return replays because two 606–675 MiB snapshots cannot fit; it did **not** reproduce #1170's deletion of an already-existing incoming checkpoint during that same request's outgoing save. No pathological replay blocker was established by these fixtures. See `cache-protection-review.md` for the measured causal map.

Production metadata confirms expensive replay, including 26.475 s and 28.805 s prompt phases on two consecutive requests today. It does **not** establish that these were avoidable returns to the same agent, repeated restoration of a corrupted/forked payload, or false cache accounting. Request/session identities and the contemporaneous canonical token windows are absent from the recent trace. Do not label a particular cache PR as the measured remedy.

The current source lacks incoming-checkpoint eviction protection (#1170), Responses fork healing (#1194), ChatML cold-anchor recognition (#1157), and the backend-state reuse predicate from #1155. Of these, the ChatML anchor mismatch is directly established from the source. Missing mechanisms are not evidence that they caused the recent long replays. A bounded, identity-labelled replay fixture is the next step before a cache patch. No cache patch was made during this audit.

## Scope and identity

- Read AGENTS.md, AGENT.md, and the E0/E1 sections of `docs/QWEN38_PREFILL_OPTIMIZATION_PLAN.md`.
- Inspected checkout HEAD `b51ae1ce23a59e5e5f7031c0144e76ac35f13e6c`. Existing #1154 PLE overlap and #1169/#1175-equivalent tool/history changes are baseline.
- Read `/Users/matthijs/Library/Logs/ds4/ds4-q38fn-server.log` and **only selected metadata** from `/Users/matthijs/Library/Logs/ds4/ds4-q38fn-trace.txt`. Did not copy private prompts or generated text into this report.
- Last startup recorded in the current log: 3 October 16:23:25. Startup configuration: Metal, Apple M5 Max/128 GiB, context 262144, prefill chunk 8192, disk budget 256000 MiB, minimum 512 tokens, cold maximum 262144, requested continued interval 10000, trim 32, alignment 2048, cross-quant **accept**. The effective continued step is 10240.
- The deployed binary's build/source identity is not proven by these logs; E0 must establish it separately. These are observations of the deployed process, not a benchmark of freshly built HEAD.
- No endpoint request, server/model start or stop, production cache modification, inference-code edit, or new live correctness measurement was performed.

## Direct observations from recent logs

All rows below are from 9 October. Line numbers identify the append-only log at audit time. All five misses used `reason=token-mismatch`, `vision=match`, and Responses protocol. They restored the **same token-text** file, `567300fa63bce9efc78c6a8113b85e092800eda0.kv`, at 10240 tokens.

| Miss line/time | Live frontier | Canonical prompt | Common tokens | Logged evaluated span | Prompt seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| 268580 / 12:32:53 | 201890 | 15946 | 13556 | 5706 | 4.506 |
| 270438 / 12:55:37 | 221191 | 35606 | 13556 | 25366 | 17.216 |
| 270477 / 12:56:18 | 36911 | 39224 | 14136 | 28984 | 19.992 |
| 273111 / 13:27:51 | 221236 | 43780 | 13581 | 33540 | 26.475 |
| 273131 / 13:28:26 | 44069 | 45634 | 15287 | 35394 | 28.805 |

The final pair loaded in 60.9 ms and 62.0 ms. Their outgoing `responses-visible` stores took 1694.0 ms (221236 tokens) and 260.6 ms (44069 tokens). Prompt times begin after those save/load operations; they are not complete request wall time or time to first useful delta.

At 13:27:52 the store evicted two *continued* checkpoints (163840 and 174080 tokens), then stored the outgoing 221236-token visible snapshot. The subsequent lookup still found the 10240-token shared anchor. This proves disk pressure, but **does not prove that either deleted checkpoint belonged to the returning request**. Incoming-prefix identity is absent.

The `common` prefix then moved from 13581 to 15287, and the sequence after 13:28:57 reused live state: suffix spans 102, 81, 375, 66, 232, 25, 1261, and 102 tokens, with prompt phases 0.297–1.480 s. Thus today’s final pair is **not** the persistent frozen-common/same-fork loop described by #1194. Large 221K→44K history reductions are also compatible with a deliberate compaction or another agent using the same system/tools prefix. Both are inferences, not established client events.

Older logs contain stronger-looking but still ambiguous signatures: on 4 October, `common=10320` repeatedly loaded the same 27907-token `responses-visible` checkpoint (`dabdd27f73527f34a00353b906179051934bf1b8.kv`) nine times between 20:16:32 and 20:37:23. These loads alternate with shorter histories restoring the 10240-token anchor. That can be two independent sessions switching; frozen `common` across different sessions is not a fork oracle.

Continued checkpoints are demonstrably reachable under the current 10000→10240 policy: today's logs include 112640, 122880, 133120, 153600, 174080, and 215040-token stores. The older 32768-interval unreachable-grid failure is not evidence against today's setting. There were no `payload staging failed` messages in the inspected main log.

The trace file dates from 2 October and has only two cache-decision blocks, both 3378-token prompts restored from a 2048-token checkpoint. It does not contain the contemporary mismatch windows or request identities needed to diagnose today's requests. Startup truncates the trace; retain distinct trace paths across fixture restarts.

## Source mechanisms and limits

| Candidate | Local evidence | Decisive reproducer signature |
| --- | --- | --- |
| [#1170](https://github.com/antirez/ds4/pull/1170) | `generate_job_inner` stores outgoing state before disk lookup (`ds4_server.c:13848`). `ds4_kvstore_evict` has no incoming lookup protection; its eviction context describes the *newly stored* snapshot. | Prove a specific compatible longest-prefix checkpoint exists for incoming A before saving B, and that this very file is deleted during B's outgoing store. A then loads less or none. |
| [#1194](https://github.com/antirez/ds4/pull/1194) | Disk loader preserves exact payload tokens and tokenizes the suffix; no post-load check against the canonical request. No explicit fork-heal guard. | Same **identified** session, same unchanged earliest history edit, repeated frozen mismatch and same incompatible restored payload; one heal must make subsequent unchanged continuations cheap. |
| [#1157](https://github.com/antirez/ds4/pull/1157) | `ds4_kvstore_chat_anchor_pos` immediately returns -1 for negative user/assistant marker IDs (`ds4_kvstore.c:737`). Qwen uses ChatML role text rather than those marker IDs. Server falls back to aligned/trimmed prompt length (`ds4_server.c:13956`). | Independent A/B tasks with identical stable system/tools text and differing first user messages; cold key lies inside A's task, or shared-prefix tail is repeatedly evaluated. |
| [#1155](https://github.com/antirez/ds4/pull/1155) | Probe checks only `ds4_session_checkpoint_valid` (`ds4_server.c:11849`). That accessor only reads a bool (`ds4.c:85333`); Qwen rewind can reset its graph while keeping that bool. Sync later rebuilds when graph position is detached (`ds4.c:75320`). | Force detached backend state, then show nominal cached prefix despite callback work starting at zero. Inspect actual progress, not only usage. |

The #1194 patch was reviewed directly. Its heuristic (`Responses && text-only && old_pos>0 && 0<common<old_pos && common<prompt`) also matches ordinary A→B switching with shared system text. It skips outgoing parking on that entire shape and may reject visible-keyed checkpoints whose hidden reasoning intentionally differs from canonical visible tokens. Applying it wholesale before proving the request's relationship to its live slot could regress legitimate switching/restart reuse. Existing code comments explicitly state why sampled tokens and hidden reasoning may differ from canonical re-tokenization.

Likewise, #1155 exposes why usage-derived `prompt-cached` is an estimate until actual callback work is checked. Today's chunk logs advance consistently for the restored suffixes; no false-hit diagnosis was established. A state/logit oracle is still required for correctness.

## Existing fixtures

- `tests/test_server_tool_replay.py` already uses the PID-file managed launchers in this checkout. The plan's general statement that every server fixture owns unmanaged processes is stale for this file. It provides exact sampled tool replay, legacy visible-key recovery, restart, missing-map negative control, and interrupted-answer recovery. However, it uses Chat Completions, context 65536, chunk 2048, interval 8192, and `--mtp-exact-sampling`; it is supplemental regression coverage, not a production Responses/non-exact-MTP reproducer.
- `tests/test_server_turn_boundary.py` and `tests/test_qwen4_checkpoint_replay.py` still launch server subprocesses directly. Do not invoke them unchanged under the managed-server rules. The checkpoint fixture uses context 16384, chunk 1024, exact MTP, and 512 MiB disk budget.
- `tests/test_server_vision_cache.py` is already endpoint-based (`--url`) and provides image-history isolation. Adapt it to Qwen fixtures/model identity as appropriate before interpreting it as a Qwen guard.
- Server model-free tests cover eviction scores, continued-prefix supersession, cold/continued duplication, visible/tool replay and parent-history binding. They do not by themselves prove state/logit parity after a real Qwen disk restore.

## Bounded managed-endpoint reproducer

Run in a scheduled model-loading window with one managed model process, an isolated experiment KV directory, isolated run/log paths, and the explicitly identified control binary. Preserve native 262144 context, actual 8192 prefill geometry, vision artifact, production opportunistic MTP, sampling/reasoning settings, and 10000 continued interval. Do not point fixtures at the production cache or restart the production server as a side effect. The HTTP runner should accept an existing endpoint and own no process lifecycle; the operator/campaign controller alone uses `ds4-q38fn-start` and `ds4-stop`.

Use deterministic numbered code/archive text, explicit A/B/X identifiers, stable system/tools text, and 16–64 output tokens after each request. Save sanitized request bodies and label each request before sending it. At most roughly 20 requests plus one controlled restart:

1. Establish uninterrupted A for two turns. Replay the actual response objects/tool bytes, preserving sampled call IDs and parent history. Keep a small return fixture; do not use identical resend as the A-return test.
2. Establish B with a different first user task but identical stable prefix, then return to **growing A** with its actual assistant response plus a new user turn. Repeat B→A once. Record each outgoing/incoming identity.
3. In a separate tight-budget arm, add warmed X with one genuine disk hit. Size the budget from observed snapshot sizes so there is contention but the desired incoming A snapshot fits. Require a pre-store selector/file manifest and post-store manifest to prove victim identity. Test the impossible-budget case separately: protecting A should skip B's save without destructive eviction when no valid fit exists.
4. Restart the isolated managed endpoint once with the same KV directory, a new trace path, and the same binary/config. Send full A history; a suffix-only live call ID need not survive restart and its documented 409 is a valid negative control. Prove actual disk restore and exact tool-map recovery before continuing.
5. Edit one known middle message in identified A, preserving the stable prefix, then send two unchanged continuations of the **edited** history. Compare against independently established canonical edited A. The first rebuild is necessary; repeated restoration of a pre-edit incompatible frontier is the failure. Add one deliberately discarded streaming answer/retry if the first cases fit the bound.

Per request collect canonical prompt length/hash, client A/B identity, live frontier, exact common index and mismatch token window, reuse tier, restored payload count/key/path/ext flags, callback start/finish and **actual** evaluated tokens, checkpoint reason/victim, save/load times, useful first SSE content/tool delta and whole HTTP wall time. Ignore prefill keepalive comments when timing a useful delta. Preserve private raw traces only in the isolated campaign artifact directory; publish metadata and sanitized fixtures.

For restored A, compare recurrent/PLE/conv/KV/predictor state and next logits against uninterrupted A at **the same computation boundaries**. When restart/canonical healing changes geometry or drops omitted hidden reasoning, classify that separately; output agreement and cached-token usage alone do not prove parity. Include cross-model/quant/context and changed-image rejection controls. Production currently accepts cross-quant entries; freeze and report that policy rather than silently tightening it during a performance comparison.

## Narrow next fix and stop rule

First run the identity-labelled A→B→A and one edited-history case. If outgoing B deletes A's actual selected file, implement only #1170-style shared selector/protection plus stub-file regression tests (moved victim index and impossible budget included), then repeat the exact fixture. If an identified A loops on the same incompatible payload, design a fork fix that distinguishes history edit from ordinary slot replacement and preserves legitimate hidden-reasoning continuations; do not use the blanket #1194 heuristic unqualified.

The smallest source-established correction is #1157's ChatML role-aware anchor scan, with a model-free role-marker test that ignores role words inside message content and chooses the last user opener before the first assistant opener. Measure its independent-session benefit with the stable-prefix fixture before claiming savings; it cannot explain or fix every 30K-token replay.

No cache implementation is justified solely by the recent metadata. The controller has now completed the bounded normal-budget and pressure fixtures. The normal fixture switches/restarts correctly and heals the edited history; the pressure fixture shows capacity churn rather than the proposed same-request incoming-victim mechanism. Proceed to E2 under its existing gates; do not broaden the cache investigation based on historical donor claims.

## Implemented fixture handoff

At the campaign controller's request, added `tests/test_server_agent_switch.py` in the isolated worktree `/Users/matthijs/.codex/worktrees/qwen38-prefill/ds4`. It sends 11 sequential streaming Responses requests: A twice, B, A, B, A; one managed restart; A twice; an explicit edit of A's first task; two unchanged edited-A continuations. Default numbered archive aims at a roughly 13–16K stable prefix; every completed request is checked against a 32768-token ceiling, and the initial prompt must be 8192–24576 tokens. Independent task text separates A and B. Temperature is 0.6, reasoning low, native context 262144, chunk 8192, requested continued interval 10000, and MTP enabled **without exact sampling**.

The fixture uses the existing managed helper from `test_server_tool_replay.py`, fresh KV/run/log directories, and separate before/after trace files. It checks default managed PID files for live servers before starting; the campaign controller must additionally ensure no standalone huge model process is active. Output directory reuse fails before launch. It saves exact synthetic request/response JSON, SSE events, per-request log slices, trace decisions, request/history hashes, A/B identity, useful first delta time, wall time, and before/after checkpoint manifests. Sampled tool-call IDs and argument strings are retained verbatim and answered by synthetic local results. Missing sampled-tool coverage is reported explicitly; `--no-tools` supports an additional text-only control.

The early edited-history negative control requires an actual early common-prefix mismatch and rejects reported reuse beyond that semantic boundary or an unchanged full live-frontier binding. Live replay and large switch-checkpoint gaps are recorded as observations while allowing the remaining cases to run. This is a diagnostic fixture; summary text explicitly makes no exact state/logit claim. Reported prefill spans may still be inaccurate after a detached-backend rebuild, the #1155 limitation described above.

Validated syntax, argument help, and model-free retention of sampled argument bytes/call IDs plus stable hashes/checkpoint size accounting. This agent did not invoke the model, launchers, or endpoint. The controller owns the live run:

```sh
python3 tests/test_server_agent_switch.py \
  --model /Users/matthijs/Projects/ds4/gguf/Qwen3.8-Flash-Next-Q4.gguf \
  --output /Users/matthijs/Projects/ds4/work/qwen38-campaign/agent-switch-control
```

Run from the isolated worktree with a fresh output directory after the baseline model process has exited. Vision is inferred alongside the model or can be supplied with `--vision`. The default 8192 MiB experiment budget covers an ordinary switch audit; repeat only if needed with `--kv-mb` calibrated from its observed manifests to force genuine contention. A tight-budget variant without warmed-X and a proven incoming selector is not a complete #1170 causal oracle.
