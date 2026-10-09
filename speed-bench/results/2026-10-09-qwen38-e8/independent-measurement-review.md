# Independent E8 measurement/source review

Read-only source/CPU review; no compilation, model, GPU or server work. AGENT.md read. Production source unchanged. This review records the observed files; fixes by the owning agent require new pins.

## Sound measurement boundaries

Fresh session creation, complete prefill, boundary sampling, all API eval work and token bookkeeping lie inside request time. Decode includes initial serial fallback, predictor draft-head check/load, draft generation, chained draft, catch-up and rejection restores. Disposable 8K/64-token warm session is freed before measured session creation. Predictor graph-owned state is not reused across sessions. Engine open/weight warming and output serialization are excluded and reported separately. First-cycle timing includes boundary sample and entire eval, including lazy predictor preparation.

Diagnostic emission is outside the internal cycle wall but inside enclosing API eval. Row dump/oracle I/O contaminates diagnostic decode/request rates; initial frontier row I/O occurs inside request but before decode. Diagnostic rates cannot serve acceptance evidence.

Counter checks are sound for successful fresh Qwen cycles: first attempt derives from qwen4_spec_cycles increase, first accept from qwen4_depth_accepted increase; successful three-row verify attempts the second draft, returned3 implies second acceptance. These count internal accepted drafts, which need not all become emitted tokens when a generation stop occurs inside the block. No extra GPU barrier is introduced.

## Actionable limits sent to root and owner

1. **Stop predicates:** benchmark initially checks/masks only eos_id; production generation-stop also recognizes endoftext_id. Use public ds4_token_is_stop (HIGH-mode equivalent) for keep-stop boundaries and accepted tokens; ignore-stop boundary masking and warmup should exclude all generation-stop IDs. This is a benchmark fix, not a numerical-policy change.
2. **Internal ignore-stop asymmetry:** Qwen spec cycle ignores eos_token/ignore_eos; internal drafts are accepted against unmasked target argmax. Masking only sampled boundaries cannot guarantee serial and MTP have identical ignore-stop policy. Record internal stop IDs and qualify/invalidate matched-policy interpretation if encountered. Do not alter production verifier to make the oracle agree.
3. **Returned versus emitted:** a stop within a verified block may leave session position past the emitted prefix. The server normally rewinds a partially kept block; the benchmark disposes the session, so there is no reuse corruption, but report returned/evaluated versus emitted counts. Actual extra work remains charged to elapsed time.
4. **Same-prefix oracle:** current token-ID gating correctly restricts numerical mismatch counters to initial frontier and cycle boundaries before first generated-token divergence. After divergence, later rows are different-prefix observations, not verifier error. This oracle does not cover intermediate or rejected verifier rows. Matching output IDs do not prove equal f32 logits. A detected same-prefix mismatch remains a separate pre-existing correctness result.
5. **Nested spans:** embedding CPU dequantize/upload is inside draft or chain. Replay check may itself call wrapped forward_tokens during an actual stale replay, so replay/verify can overlap and max verify_rows can then include replay geometry. Current fresh synchronized workload makes replay a no-op; do not generalize these fields into an exclusive full decomposition or GPU kernel timings.
6. **Aggregation identities:** before pooling repeats, validate source/shader/fixture, warm-gen and build identity per arm; separate trace-only, dump and oracle diagnostic protocols rather than one diagnostic boolean. Current analyzer groups corpus/context/sampling/block/depth but does not enforce all those provenance identities. Default positive temperature1 is server-default-knob coverage, not every actual client override or completed-task quality.

## Independent reverse proof

Dry-run generator prefix (without its output writes) reconstructs the existing generated source exactly. Reversing recorded edits restores production ds4.c byte for byte. Generated source and hooks hashes match source-manifest.json. This proves source text preservation after wrapper removal, not zero instrumentation overhead or semantic equivalence of a particular compiled binary.

## File pins

- `decode_bench.c`: `1fb0ca47b7413ad453232331a9d0a919fc5378836fdff61a4b99ca639d5a752c`
- `run_decode.py`: `ede576fc22541397ac2651fc0ec28e95aa17713c60a77b3be61fc15825daefa5`
- `prepare_diagnostics.py`: `cec91deda5df714c5e731fc111b00b73bdc106ccf2641e5efca0bb6efce9a774`
- `e8_hooks.h`: `e7d402382b31fcb284f64ac26170f395aba5d6bec06c725c629397b570a6fd19`
- `diagnostics/ds4_e8.c`: `b221411af6e03b3ea031e1b5a199c8f5520fe4f1fa18af7a46b9f96b35a47d21`
- `analysis/decode_analysis.py`: `e39fa610b5f6c4d6852f06c2ca8895812c5fe47f8cdbd5e7390f991e7b54b23c`
