# E1 incoming-checkpoint protection review

Reviewed 9 October 2026 against baseline `b51ae1ce` and the complete [#1170 patch](https://github.com/antirez/ds4/pull/1170), including the final grace-period removal (`80db39c`). No server/model/process command, cache modification, binary rebuild, or inference/cache source edit was performed by this reviewer.

## Measured control and pressure verdict

The controller completed all eleven requests in `e1-agent-switch/summary.json` with the 8192 MiB experiment budget and zero findings. Restart restored 16384 tokens and evaluated a 909-token suffix. Subsequent unchanged requests evaluated 20-token suffixes. The explicit first-task edit rebuilt, then its two continuations evaluated 21-token suffixes. These observations do not establish exact state/logit parity, but they exclude the repeated-fork symptom in this bounded fixture.

The completed 1024 MiB arm (`e1-tight-budget/summary.json`) reports three large switch gaps and full return prefills. **It does not reproduce #1170's specific incoming-checkpoint victim.**

| Event | Existing disk entry | Outgoing parking | Later victim and cause |
| --- | --- | --- | --- |
| B-initial | A cold key `9c2b36c…`, 605.91 MiB | A visible snapshot `07c324a…`, 674.02 MiB | B cold-save later deletes `07c324a…`; only B cold key `a2468a6…` remains. |
| A-return-1 | Only B cold key `a2468a6…`, 605.91 MiB | B visible snapshot `04f64d7…`, 650.71 MiB | Outgoing B-save deletes B's cold key, **not incoming A**. A's checkpoint was already lost during the prior B prefill. A cold-save later deletes B's visible snapshot. |
| B-return | Only A cold key `9c2b36c…` | A visible snapshot `2634092…`, 675.19 MiB | B was already lost; later B cold-save deletes A's visible snapshot. |
| A-return-2 | Only B cold key `a2468a6…` | B visible snapshot `ee2d0d1…`, 651.95 MiB | A was already lost; later A cold-save deletes B's visible snapshot. |

Incoming A and B share only 15304 canonical tokens; both cold checkpoints are at 16384, inside differing first tasks. Thus the surviving B cold key is not an A prefix and vice versa. Two 606–675 MiB snapshots cannot coexist under a 1024 MiB budget. #1170 protects a selected **already-existing** incoming entry during the outgoing save; it cannot protect A during B's unrelated cold/continued prefill, and there is no A entry to protect on these return requests. The observed case is one-checkpoint capacity churn, compounded by the missing ChatML shared anchor. A larger experimental budget is a distinct control, not an optimization claim.

The tight arm also reports a full restart prefill, followed by cheap live continuation and successful edited-history rejection. The preceding one-entry replacement policy and visible-key rendering must be distinguished before assigning that restart miss to an eviction fix. The 8192 MiB arm restores its retained token-text checkpoint successfully.

## Narrow source review

Current `generate_job_inner` parks the outgoing session before calling `kv_cache_try_load` (server lines 13848–13863). `ds4_kvstore_evict` refreshes the directory, calculates the budget target, and deletes minimum-score entries. There is no incoming request identifier/text protection. The passed eviction context describes the **outgoing file being written** and influences continued-prefix supersession; it is not the incoming lookup.

#1170's final mechanism is narrow:

1. Extract the existing longest-text-prefix selector into one helper used by lookup and protection. Preserve all existing filters and tie-breaking: prompt byte length, minimum token count, model ID, stored context <= requesting context, conditional quant rejection, longest text first, most stored tokens on equal text length, and SHA of the corresponding prompt prefix. Do not replace it with token-prefix, score, or nearest-frontier heuristics.
2. Pass incoming request `prompt_text` only for the outgoing `"evict"` store immediately before lookup. Cold, continued, shutdown and native-agent default stores receive no protection.
3. Protect the selected entry's index during eviction. Decrement the protected index when an earlier victim is removed by `memmove`.
4. Before deleting anything, if the protected entry plus the outgoing estimated file cannot fit, return false. Skip the outgoing store and retain all files. This prioritizes the request about to resume over opportunistic parking.
5. Preserve the existing eviction score formula; the final donor deliberately removes the young-snapshot grace period.

The implementation necessarily touches `ds4_kvstore.c` and `ds4_kvstore.h` in addition to server glue/tests. A server-only workaround would duplicate selection or mutate global budget/score policy and is less safe. At this baseline the direct `ds4_kvstore_store_live_prefix_text` callers are the server and the default store wrapper; the wrapper passes NULL for protection so native-agent paths retain their policy. No cache payload ABI/model arithmetic change is needed.

The donor returns true for `extra_bytes > budget`, relying on the preexisting store size-fit gate to reject oversize writes. Preserve that distinction or explicitly redefine/document the public eviction return contract; do not silently interpret true as a guarantee of fit for every direct caller. Filesystem unlink failures and an invalid/corrupt selected payload remain existing separate behaviors and are not grounds to broaden this patch.

## Causal oracle before a live verdict

A qualifying fixture must record a compatible A checkpoint **before** the A-return outgoing B save. The actual selector, run with A's canonical rendered prompt and exact engine model/quant/context policy, must select that file. Then the same request must delete it during B's outgoing save, lose reuse, and replay. Capture selector identity before store, evicted file identity/reason, and selected/restored file after store. A manifest showing A disappeared during B's earlier cold prefill does not qualify.

Use a fresh isolated cache with room for more than one snapshot but genuine contention. Warm unrelated X with one genuine disk hit, then establish A, B, and growing A return; tune the budget from **measured** file sizes, not donor DeepSeek sizes. X's retained hits can make fresh A the minimum-score victim. Hold sampling, hidden reasoning/tool replay, geometry and checkpoint policy constant. This remains a bounded sequential endpoint experiment owned by the controller.

## Model-free regression map if the causal condition is met

Use existing text/header stub helpers in `DS4_SERVER_TEST`; validate actual files with `stat`, not only in-memory `kc.len`:

- **Needed incoming victim:** fresh A evict snapshot at zero hits plus older X with hits. Budget requires one eviction when B is parked. The unprotected control removes A; protection retains A and removes X. The exact same shared selector must still choose A for its growing return. Remaining file bytes plus incoming bytes must fit the budget.
- **Victim shuffle:** discover directory/selector iteration order first, designate its last entry as protected and cheapest, force two earlier victims. Protection must follow both `memmove` shifts and leave the required file. Never assume filesystem enumeration order.
- **Impossible fit:** protected A size exceeds `budget - outgoing_size`, with at least one unrelated file also present. Eviction returns false **without deleting either file** and the outgoing store is skipped. Verify unchanged stat-total and paths.
- **Selector compatibility:** candidates with different model, too-large stored context, insufficient tokens, or a different quant when rejection is enabled must not be protected; when cross-quant is accepted it must agree with actual lookup. Include a shorter matching text prefix and a longer matching one to ensure protection follows the actual longest-prefix choice.
- **No-protection regressions:** existing cold/continued supersession, anchor preference, hit decay, tie-age and oversize behavior must remain unchanged.

For meaningful failure-before/failure-after evidence, first run the needed-victim stub case against the current implementation and demonstrate that the selected A file is deleted. After the minimal patch, dropping protection, the index adjustment, or impossible-fit preflight should fail the corresponding test. A full server model-free suite and ordinary build are appropriate only after controller authorization; no model or GPU test should be started by this reviewer.

## Decision

Do not import #1170 from the 1 GiB result: its causal condition was not observed. The ordinary bounded fixture has no replay blocker. The narrow source-established shared-prefix issue remains #1157's missing ChatML cold anchor, but that is a separate candidate with its own stable-prefix/save-geometry measurements. Continue the kernel campaign under its existing gates unless the controller chooses a further specifically targeted cache arm.
