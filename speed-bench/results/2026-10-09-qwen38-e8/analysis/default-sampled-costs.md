# E8 cycle costs: diagnostic attribution

These copied-source/function-wall measurements are diagnostic only. No rate below qualifies an optimization; tracing/oracle I/O alter enclosing timing. Input is frozen raw public corpus, not chat/task-quality work.

| Run | Prefix / temp | Actual emitted / API-returned | Verify / fallback cycles | First accept / attempts | Second accept / proposals | Second conditional on first | Longest first-reject streak |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sampled-code-16384-auto-v1 | 16384 / 1 | 128 / 128 | 63 / 6 | 48/63 (76.19%) | 11/14 (78.57%) | 78.57% | 5 |
| sampled-agent-16384-auto-v1 | 16384 / 1 | 20 / 20 | 12 / 2 | 6/12 (50.00%) | 0/0 (—) | — | 2 |
| sampled-text-16384-auto-v1 | 16384 / 1 | 128 / 128 | 59 / 38 | 31/59 (52.54%) | 0/0 (—) | — | 5 |
| sampled-code-131072-auto-v1 | 131072 / 1 | 128 / 128 | 62 / 1 | 57/62 (91.94%) | 8/14 (57.14%) | 61.54% | 2 |

| Run | Cycle wall ms | Trunk/verify ms | Predictor ms | Chain ms | Restore ms | Nested embedding ms / cycle-wall fraction | Nested embedding / predictor+chain |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sampled-code-16384-auto-v1 | 1854.201 | 1646.824 | 163.322 | 31.858 | 0.003 | 0.311 / 0.0168% | 0.1593% |
| sampled-agent-16384-auto-v1 | 375.566 | 337.652 | 36.886 | 0.000 | 0.002 | 0.033 / 0.0088% | 0.0895% |
| sampled-text-16384-auto-v1 | 2267.700 | 2060.894 | 200.853 | 0.000 | 0.012 | 0.223 / 0.0098% | 0.1110% |
| sampled-code-131072-auto-v1 | 1791.724 | 1591.971 | 157.816 | 30.225 | 0.001 | 0.232 / 0.0129% | 0.1234% |

| Run | Engine open ms (separate) | Session create ms | Full prefill ms | Decode ms (diagnostic) | Request window ms | Generated IDs first mismatch vs oracle | Same-prefix differing / compared rows | Different-prefix rows | Internal stop / matched-policy oracle valid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sampled-code-16384-auto-v1 | 4286.750 | 478.025 | 10061.295 | 1924.004 | 12463.324 | -1 | 0 / 0 | 0 | 0 / None |
| sampled-agent-16384-auto-v1 | 4454.069 | 480.546 | 10485.924 | 390.792 | 11357.262 | -1 | 0 / 0 | 0 | 0 / None |
| sampled-text-16384-auto-v1 | 4449.454 | 505.749 | 10918.158 | 2366.078 | 13789.986 | -1 | 0 / 0 | 0 | 0 / None |
| sampled-code-131072-auto-v1 | 4546.186 | 503.655 | 86445.169 | 1854.407 | 88803.231 | -1 | 0 / 0 | 0 | 0 / None |

Embedding CPU+upload is nested inside predictor/chain and cannot be added again. Trunk includes existing encode/wait/readback; host spans are not pure GPU kernel time or a complete exclusive decomposition. Rejection restores already swap buffers. Second-proposal denominator includes deep cycles whose first draft was rejected; conditional second acceptance uses only accepted first drafts in those second-proposal cycles, excluding shallow cycles under auto depth.

Oracle numerical interpretation ends at first token divergence. Later rows have different histories. Internal unmasked stop proposals invalidate matching-policy ignore-stop oracle claims. Nonzero-temperature ordinary/MTP continuations are not expected to agree under the retained opportunistic policy.

- No pooling across corpora/context/sampling/depth/diagnostic and acceptance conditions.
- Ignore-stop matching-policy oracle is invalid if an internal stop draft was accepted, even if other same-prefix rows agree. API-returned versus emitted counts can differ at a stop; this harness frees that session rather than modeling server stop-boundary rewind.
- Cycle repetitions are sequential parts of one request, not statistical observations.
- Early EOS changes work/output lengths; fixed-size ignore-EOS runs are explicitly diagnostic conditions.
- Fresh request throughput includes session creation/prefill/sampling/decode. Startup engine load/weight warming and disposable pipeline warmup are separate.
- Nonzero-temperature output equality to ordinary sampling is not expected for the chosen nonexact policy. Task quality requires separate completed-task evaluation.
- Any greedy serial/verify mismatch is flagged before performance retention; no numerical fixes are implemented here.
