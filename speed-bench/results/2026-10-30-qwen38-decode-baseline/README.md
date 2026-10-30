# Qwen3.8 decode baseline — 30 October 2026

Control for the decode plan in
[QWEN38_DECODE_IMPROVEMENTS.md](../../../docs/QWEN38_DECODE_IMPROVEMENTS.md).
Source `local-changes` at `f28e31e` (clean tree), `gguf/Qwen3.8-Flash-Next-Q4.gguf`,
Apple M5 Max 128 GiB, one model process at a time, managed server stopped for
the run and restarted afterwards with identical arguments
(`raw/server-before.txt`, `raw/server-after.txt`).

Reproduce with [`measure-decode.sh`](measure-decode.sh) from a normal terminal.
It builds the E8 session-API harness (`../2026-10-09-qwen38-e8/decode_bench.c`)
against the current objects, so it measures the code the server runs.

## Results

Greedy, 128 generated tokens per arm, single runs (no ABBA block yet).

| Arm | Corpus | Context | tok/s | ms/token | tokens/cycle |
| --- | --- | ---: | ---: | ---: | ---: |
| `ds4-bench` plain | prose | 2,048 | 54.41 (steady 54.65) | 18.4 | 1 |
| `ds4-bench` plain | prose | 16,384 | 53.59 (steady 54.02) | 18.7 | 1 |
| session API plain | code | 2,048 | 46.25 | 21.5 | 1 |
| session API plain | code | 16,384 | 53.68 | 18.5 | 1 |
| session API MTP (production auto depth) | code | 2,048 | 71.23 | 14.0 | 2.286 |
| session API MTP (production auto depth) | code | 16,384 | 71.73 | 13.9 | 2.207 |

The 2,048-token session-API plain arm is a single outlier that `ds4-bench`
does not reproduce at the same context; treat it as unexplained until a
balanced block repeats it.

`DS4_QWEN4_TIMING=1` steady single-token averages (50-call windows, prose):
host staging 0.27 ms, command encoding 0.47 ms, GPU wait 17.5–17.7 ms,
logit readback 0.04 ms. The GPU is 96% of a decoded token.

Raw files are in [`raw/`](raw/): `bench-prose.csv` and `.err` (timing lines),
`{plain,mtp}-{2048,16384}.result.json` and `.cycles.jsonl`, and the generated
tokens/text of each arm.
