# B1a / B1b: exact verify rows and gated prompt lookup — 30 October 2026

[QWEN38_DECODE_IMPROVEMENTS.md](../../../docs/QWEN38_DECODE_IMPROVEMENTS.md), section 6.

## B1a — exact verify rows alone (`qwen-decode-b1a`, battery5)

`bb42a6d9` and `b716e679` on production `local-changes` (`df5feb4`).
All model-backed tests pass (`raw/summary.txt`); `test-qwen4-verify-exact`
reports 0 differing cycles. Plain decode rows are byte-identical to
production. Greedy MTP has 0 rows differing from a plain serial decode (code
16K: 0/60; rewrite: 0/138), where production differs on 54/56 and 136/138
rows and diverges at token 119.

| MTP decode, tok/s (three balanced runs) | Production | B1a | Change |
| --- | ---: | ---: | ---: |
| Greedy, novel code 16K | 73.25 (71.0–75.2) | 70.60 (68.7–73.1) | −3.6% |
| Greedy, rewrite | 69.17 | 68.71 | −0.7% |
| Sampled non-exact (T 1.0, top-k 20, top-p 0.95), code | 70.53 (69.2–72.0) | 67.39 (64.4–69.3) | −4.5% |

Tokens per cycle are unchanged (2.10–2.21). Not adopted on its own.

## B1b — lookup gated to tool calls (`qwen-decode-b1b`, battery6 pending)

B1a's kernels and test, the two-row MTP verify restored to production's
fused path (`905aaa0`), the #1179 lookup drafter (`7e6ab2fc`, conflicts with
A2's `qwen4_graph_stage_ple` resolved), and a gate drafting only while the
newest `<tool_call>`/`</tool_call>` is an opening one (`8fd5d77`).
`DS4_QWEN4_LOOKUP=0` disables lookup, `=all` restores the ungated drafter.

[`battery6.sh`](battery6.sh) is the gate: correctness suites, plain rows and
MTP tokens against production, and a balanced block on novel code (greedy and
sampled) and on [`toolcall-fixture.txt`](toolcall-fixture.txt), a rendered chat
where the agent read `ds4_kvstore.c` and starts a `write` call copying it
(prefix 6110, 256 tokens), through the rendered-chat harness
[`decode_bench_rendered.c`](decode_bench_rendered.c).
