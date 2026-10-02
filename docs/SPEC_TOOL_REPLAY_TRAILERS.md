# Spec: Tool-replay trailers for Qwen-template conversations

Status: draft, not published to a tracker (see "Publication" at the end).
Area: server-side KV checkpoint trailers / exact tool-call replay.

## Problem Statement

Restarting the server costs a long agent session a full re-prefill of its history.
A conversation that had been resuming at ~100% cache reuse comes back from disk with
only a fraction of its prefix, and the next turn spends 40+ seconds re-prefilling tens
of thousands of tokens instead of generating.

The same punishment lands when a turn is interrupted: pressing ESC leaves the client's
history shorter than the server's live state, the Responses-level continuation no
longer matches, and the request falls back to disk.

Diagnosis from the server's own trace: the token-level live-prefix comparison is
permanently pinned at the first tool block of the retained history
(`live_prompt_common` fixed at one value, `memory_miss_reason: token-mismatch`), and
the replay map never reports a single id restored from disk (`disk=0` on every traced
request). The blocks in question are re-rendered canonically, which produces the same
text with a different tokenization, so the token comparison can never advance past
them. The disk checkpoint path still works, so the pain is masked on ordinary turns
and only surfaces exactly when the deep reuse path is unavailable — after a restart or
an interrupt.

## Solution

Checkpoints written for Qwen-template conversations carry the tool-replay trailer, and
a freshly started server restores those ids before rendering the prompt. After that,
the token-level live prefix advances to the real frontier instead of stopping at the
first canonically re-rendered tool block, restarts no longer orphan the retained
history's tool calls, and an interrupted turn can resume from the live prefix instead
of from disk.

The user-visible outcome: restarting the server (for a flag change, a rebuild, or a
crash) no longer adds a re-prefill to the next turn of a long session, and the
tool-replay counters in the trace report ids restored from disk when they are.

## User Stories

1. As a pi user in a long agent session on Qwen3.8 Flash Next, I want a server restart
   to preserve my session's tool-call replay state, so that the first turn after a
   restart does not re-prefill most of my history.
2. As a pi user who interrupted a turn, I want the next request to still reuse the live
   prefix, so that aborting a turn is not punished with a large re-prefill.
3. As an operator reading the cache-decision trace, I want the tool-replay counters to
   distinguish "replayed from RAM", "restored from a checkpoint trailer", and "rendered
   canonically, id unknown", so that I can tell a real replay-map gap from an ordinary
   tokenization difference.

## Implementation Decisions

- Extend the marker scanner that decides whether a checkpoint's text contains replayable
  tool blocks, so it recognises the Qwen chat-template forms in addition to the
  DeepSeek/DS41 forms and `<tool_calls>` it already handles.

  The exact marker pairs to add, following the table's existing convention of listing
  each form both with and without a leading blank line:

  ```
  <tool_call>   …  </tool_call>
  ```

- Nothing else in the trailer path changes: same trailer format and version, same
  extension flag, same "write when the measured size is non-zero" gate, same restore
  scan before prompt rendering, same RAM map and pruning behaviour.
- The renderer is not modified. Its existing behaviour (replay the sampled bytes when
  the id is known, otherwise re-serialise from parsed arguments) is correct; the fix is
  to stop losing the ids.
- Earliest-match semantics of the scanner are preserved, so adding forms cannot change
  which block is found in text that already matched.
- Ids orphaned by earlier restarts stay orphaned. The benefit begins with the first
  checkpoint written by the fixed build; the current session's already-orphaned blocks
  are a one-time loss.
- The same scanner feeds both the size measurement and the trailer write; both inherit
  the fix. No new option, flag, or user-facing surface is added.

## Testing Decisions

What makes a good test here: assert the externally observable contract — "text in a
given syntax yields a trailer, and a second process restores ids from it before prompt
rendering" — rather than asserting the scanner's internal table contents.

- Marker scanner, exercised through the trailer size measurement: Qwen-syntax text
  containing the block form above yields a non-zero serialized size; text with no
  recognised block yields zero; the existing DeepSeek/DS41 and `<tool_calls>` forms
  still yield non-zero.
- Trailer round-trip: write a trailer for Qwen-syntax text in one server instance and
  restore it in another, asserting the ids come back and are tagged as restored from
  disk (the counter the trace exposes).
- Restore-before-prompt-render ordering, so that a replayed block is resolved *before*
  the text is tokenized — this is the property the whole fix exists to deliver.
- Resulting behaviour at the session level: with the map restored, the token-level
  comparison is no longer stuck at the first tool block.

Prior art: the existing model-free tool-replay tests in the C test runner cover exactly
these shapes for the DSML syntax (a text-filter test and a write-then-restore-in-a-
second-instance test), so the new cases extend those rather than introducing a new
harness. The scanner is used only by the tool-map measure and write paths, so these
tests are contained and need no model.

Per the repository's contributing rules: run the model-free suite (the server subset is
enough for this area) and report the machine, backend, and quant in the commit notes,
together with the checkpoint-size delta caused by enabling trailers for this syntax.

## Out of Scope

- Live-state displacement by a parent session's subagent: with the default single
  resident session, a subagent run replaces the parent's live state. Mitigations
  (resident session count, routing subagents elsewhere) are operational and already
  reasoned about.
- The Responses-protocol continuation path and its matching rules, including why an
  interrupted turn stops matching. Related, but a separate behaviour.
- Already-orphaned ids from earlier server processes.
- Disk KV cache step/interval, budget, and eviction policy. These were tuned
  operationally and are unchanged by this spec.
- The requested `--batched-session`/slot-count decision, and any prefill-throughput
  trade-off that comes with it.
- Upstream acceptance. The repository tracks an upstream remote plus a long-lived local
  patch branch; where the commit lands is a process question, not a behaviour one.

## Unresolved Decisions

1. Single source of truth for the marker forms. The narrow fix duplicates the Qwen form
   into the scanner's table; the alternative is deriving both the renderer's and the
   scanner's markers from shared definitions so a future syntax cannot silently disable
   trailer persistence again. Consequence of choosing the narrow fix: the same class of
   bug can recur for the next template. Not blocking — the narrow fix is implementable
   as specified; the choice belongs in review.
2. Whether other template families that emit the same `<tool_call>` form (the GLM
   renderer among them) are confirmed in scope. Expected to be covered by the same
   marker pair; needs a verification pass rather than a decision.
3. Trailer size and write cost at long contexts. A long history carries hundreds of tool
   blocks, so each checkpoint's trailer grows accordingly (hundreds of KB) and every
   save pays for it. Whether a cap, a compaction, or nothing is needed should follow a
   measurement. Not blocking implementation.
4. Whether the fix should also record ids for blocks the current process never sampled
   at all (for example tool calls produced by a different model in the same session's
   history), which the marker fix alone does not address. No agreed design; recording
   them from the replayed request would be a new mechanism.

## Further Notes

Evidence gathered from the running server while diagnosing this (Oct 2, Qwen3.8 Flash
Next Q4, Metal, single resident session):

- `tool_replay: mem=163 disk=0 canonical=25 missing_ids=25` on 185 of 231 traced
  requests; `missing_ids=0` on 46.
- `live kv cache miss … common=91499 reason=token-mismatch` on every request, with the
  divergence window showing identical text tokenized differently (`"L"+"um"` in the
  live stream versus `"lum"` in the re-rendered prompt).
- None of the 80 checkpoints on disk carried the tool-map extension flag, while the text
  region of a single checkpoint contained 169–198 `<tool_call>` blocks and zero
  `<tool_calls>` or DSML markers.
- Consequence measured end to end: an interrupted turn's follow-up request restored
  112 640 of 169 034 tokens from disk and spent 43.6 s re-prefilling. With the ids
  intact the same request would have matched the live prefix to ~169 034 tokens, about
  one token of prefill.
- The server documentation promises that the bounded replay map can be stored in cache
  files; for this model template it silently never was. This is intended behaviour that
  is not happening, not a new feature request.

Operational context already handled outside this spec: the continued-checkpoint step was
changed to a value that a resumed session can actually land on, and cache tracing became
opt-in via `DS4_TRACE`, so the evidence above can be regenerated on demand.

### Publication

- Intended label: `ready-for-agent` — the specified behaviour is implementable without
  further decisions; the unresolved items are either review-time choices or
  measure-then-decide, and none of them changes what to build.
- Blocker: this repository has no `docs/agents/issue-tracker.md` or
  `docs/agents/triage-labels.md`, so there is no configured destination to publish to
  and no label vocabulary to apply. Run the `setup-matt-pocock-skills` setup for this
  repo. Note that `origin` points at the upstream project, so a GitHub tracker choice
  would file issues in the upstream repository; a local-markdown tracker is the
  sensible default unless a personal fork becomes the remote.
