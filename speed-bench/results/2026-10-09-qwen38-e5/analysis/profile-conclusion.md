# E5 measured profile conclusion

Counts identify representative replay cases, but do not establish occupancy loss or scheduler headroom. No usable scheduling prototype or measured candidate comparison exists; do not promote a production scheduling change on these profiles.

Four diagnostic runs contain 1,632 valid measured layer/chunk records: code, prose and synthetic-agent have 240 each; code at 128K has 912. All counts conserve T×10 over 512 experts. These are four workloads, not a repeated performance trial. The 16 prefix chunks of the long run are sequential stages of one workload. Observer-on/off comparison reports all 16 frontiers (15,892,480 f32 bytes) finite and byte exact.

| Append T | Code after 16K: mid+down ms | Code after 128K: mid+down ms | Lane utilization 16K / 128K | Active-count median range 16K / 128K | Empty observations 16K / 128K |
| --- | --- | --- | --- | --- | --- |
| 512 | 188.222 | 232.702 | 47.1% / 38.1% | [3.0, 24.0] / [4.0, 12.0] | 12949 / 7411 |
| 2048 | 423.398 | 465.447 | 75.4% / 70.2% | [4.0, 78.0] / [11.0, 32.5] | 9612 / 2735 |
| 8192 | 1411.157 | 1471.409 | 90.8% / 90.9% | [39.0, 122.0] / [39.0, 123.0] | 563 / 1173 |

The long-context short appends have broader active routing and lower padding efficiency than the short-prefix code appends. Appended content/history differ, so these differences cannot be assigned to context length alone. The first two 8K chunks have exactly the same counts in both code profiles, yet their routed timing sums differ (short: 1,381.349/1,373.648 ms; long: 1,447.022/1,501.017 ms). Routing statistics therefore do not explain all timing variation.

At 128K the 512-token append needs at most one stripe iteration; 2K needs up to four; the final 8K stage needs four mid and fourteen down. The cap limits parallel stripes, and remaining work loops. Short-appended lane utilization is 38.1%, versus 70.2% at 2K and 90.9% at 8K. Inactive launches return early: neither padding fractions nor empty-group counts equal wasted wall time.

Stable permutation leaves the grids, tile counts and padding unchanged. The six selected replay cases cover concentrated and broader routing, short/medium/full chunks, and early-layer setup-sensitive buckets. Synthetic replay reproduces count distributions rather than original prompt routing. Sorting/packing/scatter overhead, GPU execution order and cache effects remain unmeasured. FIFO scheduling illustrations provide no speed estimate.

The timing buckets synchronize commands, and count readback adds synchronization. Mid/down sums exclude attention, GDN and other prefill costs. Full diagnostic throughput is not acceptance timing. Scratch lifetime findings are separate from scheduling speed.
