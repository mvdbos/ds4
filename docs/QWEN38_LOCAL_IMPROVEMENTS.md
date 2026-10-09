# Accepted local Qwen3.8 improvements versus upstream

Audited on 9 October 2026. All accepted production changes are present on
`local-changes`. E0–E8 have decisions recorded; rejected and held experiments
are excluded from production. The current upstream main is
`fc80bd695da76ee14bcb86820bf900a5cdfda806`; all three performance/cache PRs
below remain open upstream. This audit did not sync or rebase the branch.
`local-changes` does not include the nine newer upstream commits after its
shared base `0aaea5a238fb41a35106a551e73c8409dfb751ac`.

## Applied changes and measured benefits

| Change | Local commit | Benefit and evidence |
| --- | --- | --- |
| [#1154: PLE prefetch](https://github.com/antirez/ds4/pull/1154), authored by the user | `3b314360e6834ca27b63a4d1e6ccece28035f66f` | Reads the next chunk's BF16 PLE rows while Metal processes the current chunk. Primary eight-run fresh-16K A/B: **1,376.94 → 1,431.25 tok/s (+3.94%)**, with byte-identical full logits. Later four-run integration smoke: +6.27%; this is weaker evidence and is not an additional gain. Extra temporary host buffer is capped at 128 MiB (80 MiB at the tested 8K chunk). |
| [#1198: Q4 register reuse](https://github.com/antirez/ds4/pull/1198) | `257e18c80624abdf2d672ffec881f558dd35f509` | Reuses packed Q4_K header/quant loads without changing arithmetic or dispatch geometry. On a baseline already containing #1154: **+2.376%** warmed fresh-16K text and **+2.274%** C source. Conditional text block-bootstrap interval: +2.172…+2.660%. Full frontier logits, serialized state and ordinary decode comparisons are exact. |
| [#1200: bounded completed-prompt checkpoints](https://github.com/antirez/ds4/pull/1200) | `cbf386ccf6d2b2235235015e8acc7e1ff39d147f` | On a baseline containing #1154 and #1198, one balanced long A→B→A workflow block measured **99.664 → 62.872 s (36.92% less wall time)**. A-return: **38.404 → 0.976 s**; replay fell from roughly 57K to 48–51 tokens. Saves text-only Metal Qwen Responses prompt frontiers before generation. Costs roughly **1 GiB extra logical checkpoint data (+17.84%)** per measured workflow; published supplements are bounded to two files and min(cache budget / 8, 16 GiB). |

The raw-prefill gains from #1154 and #1198 give the arithmetic illustration
`1.0394 × 1.02376 − 1 = 6.41%`. **This is an indicative cumulative estimate,
not a measured all-patches-versus-upstream result.** The campaigns used
different dates, baseline hosts, context allocation/warmup conditions, and
attention-path backgrounds (the historical source-branch PLE campaign included
#1149). The later PLE integration smoke would give a higher arithmetic estimate,
but is not used as the primary result. These numbers do not establish a
universal gain at 128K/245K or for every append size.

The #1200 result is avoidance of repeated prefill work, and must not be added
to a raw-throughput percentage or multiplied into a claimed upstream workflow
speedup. Its measured return was about **39.3 times faster (97.46% less time)**,
while full workflow improvement includes the additional checkpoint writes.
One balanced block gives no confidence interval or identical sampled-history
claim. No complete stock-upstream-versus-final-local workflow comparison was
run.

## Other retained agent-session improvements

These pre-existing local fixes remain applied and materially affect long
coding sessions:

- `4ce0f2a`: commits the turn-end token into live KV, avoiding a replay-prefix
  mismatch. The original failure re-prefilled 111,299 tokens and took roughly
  76 s to first token; this is a reproduced failure cost, not a universal
  speedup estimate.
- `8309d7b`: persists exact sampled tool-replay spans and EOS-aware visible
  keys across checkpoint restart. A tested restart restored 12 tool IDs and
  reused 47,604 tokens with only 27 prefill tokens. A copied TOOL_MAP-off
  control restored no IDs and evaluated 46,336 tokens. The next live append
  evaluated 22 tokens without disk fallback.
- `601bf73`: validates replayed parent history before live tool-KV reuse.
  Compacted/edited history reaches the model rather than silently reusing
  obsolete context. This is a correctness fix; valid cache hits remain usable,
  while necessary misses can increase prefill work.

These history fixes were already baseline for the optimization campaign and
are not assigned another percentage gain. Other local settings, including the
64-image limit and development configuration, have no measured Qwen prefill
throughput benefit.

## Decode, correctness and exclusions

No new decode-throughput improvement was accepted. #1154's small ordinary
64-token guard found no throughput regression; #1198 measured −0.061% on text
and −0.622% on code, with no repeated greater-than-2% regression. Those guards
do not establish an MTP speedup. Production retains opportunistic/non-exact
MTP and the existing depth policy. E8 identified a pre-existing greedy
serial/verifier mismatch; no repair or speculative port was qualified.

The always-on E4 row cache, MXFP4 load variant, small expert-tail variant,
deferred HC writes and E5 expert sorting were rejected. E5 scratch reuse,
E6 shared-head staging/NSG default changes and E8 speculative ports remain
held. Their diagnostic gains are not counted. No lower-precision PLE/KV,
Strata numerical reformulation or #1149 attention variant was added by this
campaign.

## Integration and verification

Compared each public PR's added/removed lines, per file, with its local import.
All files match for #1154 (four files), #1198 (three) and #1200 (seven), including
focused tests and build/ignore entries. All three local commits are ancestors
of `local-changes`. #1198 and #1200 record their original PR commit SHAs through
`cherry-pick -x`; there is no separate duplicate optimization commit.

Public PR heads:

- #1154: `1ce2be806d66ee43ced3e95eb0fcb92ec66414c1`.
- #1198: `401855a36ab966e73fad5b7b7328bcb6e3221aff`.
- #1200: `d18057e96b0fc6a7092979d845d3d6e5a0c8f6c7`.

The final audit reran the portable actual-store regression and model-free
server suite successfully. Prior accepted-change validation includes default
Metal and CPU builds, the full Qwen kernel suite, real-model PLE fallback and
cancellation tests, full-state/logit/checkpoint oracles at 16K/128K and near-native
frontiers, managed restart/branch/cancellation gates, and vision smokes.
Exact scope and limitations are in the [execution report](QWEN38_PREFILL_EXECUTION.md),
[Q4 report](QWEN38_Q4_REGISTER_REUSE.md) and [checkpoint report](QWEN38_CHECKPOINT_E7.md).
No additional model process or server request was needed for this audit.
External CUDA/distributed hardware and a multi-hour agent soak were not tested.
