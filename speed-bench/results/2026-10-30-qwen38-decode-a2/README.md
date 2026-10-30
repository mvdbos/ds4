# A2: decode-stage PLE overlap — gate, 30 October 2026

Experiment A2 of [QWEN38_DECODE_IMPROVEMENTS.md](../../../docs/QWEN38_DECODE_IMPROVEMENTS.md).
Candidate `qwen-decode-a2` at `2ca1b67` (on A1 `e0684e1`); control A1. Run by
[`../2026-10-30-qwen38-decode-a1/battery2.sh`](../2026-10-30-qwen38-decode-a1/battery2.sh).

- Correctness on the model: `ds4_test` checkpoint/restore/snapshot/rewind/
  resample, `test_qwen4_ngram_state` (injected read failures, exact
  recovery), `test_qwen4_ple_prefetch`, MTP limits, checkpoint replay, logit
  dump — all pass (`raw/summary.txt`).
- Exactness: plain 16K serial decode rows (129 × 248,320 floats) and tokens
  byte-identical to A1 (`raw/serial-rows.sha256`); plain and MTP tokens
  identical across all eight ABBA arms.
- Speed, two ABBA blocks (decode tok/s, code 16K):

  | Arm | A1 | A2 | Change |
  | --- | ---: | ---: | ---: |
  | Plain | 55.51 (54.8–56.3) | 56.94 (56.3–57.7) | +2.6% |
  | MTP | 73.11 (72.2–73.9) | 75.20 (74.4–76.8) | +2.9% |
