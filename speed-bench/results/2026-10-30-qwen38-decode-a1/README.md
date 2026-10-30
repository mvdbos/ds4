# A1: exact #1238 decode subset — gate, 30 October 2026

Experiment A1 of [QWEN38_DECODE_IMPROVEMENTS.md](../../../docs/QWEN38_DECODE_IMPROVEMENTS.md).
Control `local-changes` at `f28e31e`; candidate branch `qwen-decode-a1` at
`e0684e1` (worktree `.worktrees/qwen-decode`): seven cherry-picks from #1238
head `69462095` (`b440c3c2`, `6b7cb446`, `9000fb74`, `0f12ea45`, `6605c3ce`,
`f768d146`, `b5aedb9b`), two textual conflicts in `ds4_gpu.h` resolved by
keeping only the new declarations; 194 added lines, clean build, `make
test-qwen4-kernels` passed. Q4 GGUF, M5 Max 128 GiB, greedy, one model process
at a time, nothing else running; managed server restarted with identical
arguments.

Reproduce with [`gate.sh`](gate.sh) `OUT_DIR [CONTROL_TREE] [CANDIDATE_TREE]`
from a normal terminal, then [`analyze.py`](analyze.py) `OUT_DIR`.

## Exactness

All identical ([`analysis.txt`](analysis.txt), hashes in `raw/*.sha256`):

- plain 16K serial decode, all 129 full-vocabulary rows (128,133,120 bytes)
  and the 128 generated tokens;
- plain and production-MTP 16K tokens and cycle plans across all four ABBA
  arms;
- 2K and 16K prefill frontier logits across all four arms.

## Speed (one ABBA block)

| Arm | Control | Candidate | Change |
| --- | ---: | ---: | ---: |
| Plain decode, code, 16K (session API) | 53.16 | 56.78 | +6.8% |
| Plain decode, prose, 2K (`ds4-bench` steady) | 54.11 | 57.20 | +5.7% |
| Plain decode, prose, 16K (`ds4-bench` steady) | 53.66 | 57.55 | +7.3% |
| MTP decode, code, 16K (production auto depth) | 73.13 | 76.08 | +4.0% |
| Prefill, prose, 2K | 1,364 | 1,388 | +1.8% (noise) |
| Prefill, prose, 16K | 1,468 | 1,529 | +4.2% (noise) |

Within-side decode spreads are about 1% (`analysis.txt` lists every run),
so the decode gains are well outside run-to-run variation. Prefill code is not
changed (identical frontier logits); its control runs spread 1,389–1,547 tok/s,
so the prefill difference is read as no regression, not a gain.

An earlier block in the same session is excluded: its decode harness ran the
control binary from the candidate worktree, so the control loaded the
candidate's Metal sources (wrong output), and concurrent disk scans skewed its
timings.

## Not yet covered

Model-backed checkpoint, rewind and MTP-limit suites (`./ds4_test
--qwen4-prefill-checkpoints ...`, `tests/test_qwen4_mtp_limits.py`,
`tests/test_qwen4_checkpoint_replay.py`), 128K decode, sampled requests, and
the batched-session path. Run these before serving the branch as production.
