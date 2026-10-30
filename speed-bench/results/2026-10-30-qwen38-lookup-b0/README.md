# B0/B1: prompt-lookup drafting — 30 October 2026

Experiments B0 and B1 of [QWEN38_DECODE_IMPROVEMENTS.md](../../../docs/QWEN38_DECODE_IMPROVEMENTS.md).

- **B0** (offline): [`b0_lookup.py`](b0_lookup.py) replays 82 Pi sessions
  (11,589 ds4 Qwen turns, 8.39M emitted tokens) through mlx-serve's lookup
  policy; `report-*.json` per draft cap, split by turn type and segment.
  [`b1_cost.py`](b1_cost.py) prices lookup rounds with the measured verify
  widths in `raw-rows/` against MTP.
- **B1** (model): branch `qwen-decode-b1` (#1179 `bb42a6d9`, `b716e679`,
  `7e6ab2fc`) and `qwen-decode-b1v2` (fused MTP cycle kept), measured with
  [`battery3.sh`](battery3.sh) and [`battery4.sh`](battery4.sh) on 16K novel
  code and [`rewrite-fixture.txt`](rewrite-fixture.txt) (a 5.6K-token
  `ds4_kvstore.c` excerpt followed by the start of a verbatim copy; prefix
  6000, 256 generated tokens).

| MTP decode, tok/s | A1 | B1 lookup off | B1 | B1v2 |
| --- | ---: | ---: | ---: | ---: |
| Novel code 16K | 69.8 / 74.4* | 72.2 | 62.4 | 64.6 |
| Rewrite | 68.1 / 71.8* | 69.2 | 98.4 | 100.7 |

\* A1 control of battery3 / battery4. Plain decode on the rewrite: 52.2.
Greedy B1 MTP has 0 rows differing from a plain serial decode (A1: 54/56
rows, diverging at token 119); `test-qwen4-verify-exact` reports 0 differing
cycles at depths 2 and 3.
