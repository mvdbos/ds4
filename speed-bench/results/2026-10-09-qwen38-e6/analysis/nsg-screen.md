# E6 original-wrapper NSG screen

| Case | Block | Batched repetitions | Original anchor ms | Pre→post time drift | NSG2 Δ throughput | NSG4 Δ throughput | NSG8 Δ throughput |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| T2048-full | 1 | 20 | 2.274650 | +0.06% | +1.26% | +2.37% | +0.58% |
| T2048-full | 2 | 100 | 2.209190 | +0.24% | +1.91% | +1.76% | +0.35% |
| T512-full | 1 | 20 | 0.776375 | -32.78% | -16.29% | +29.68% | -15.68% |
| T512-full | 2 | 100 | 0.615035 | -2.20% | +1.21% | +0.56% | +2.71% |
| T8192-full | 1 | 20 | 9.690700 | -1.49% | +9.34% | +8.74% | +4.58% |
| T8192-full | 2 | 100 | 9.512605 | +0.44% | +7.32% | +5.45% | +3.32% |

| Case | Geometric mean NSG2 | NSG4 | NSG8 |
| --- | ---: | ---: | ---: |
| T2048-full | +1.58% | +2.07% | +0.47% |
| T512-full | -7.96% | +14.20% | -6.94% |
| T8192-full | +8.33% | +7.08% | +3.95% |

Positive means faster. No workload mixture or inferential interval is reported.

The blocks used different batch lengths (20, 100 repetitions). Their sample durations and clock-noise exposure differ; geometric means are descriptive ratios, not a matched-duration acceptance campaign.

- Each sample is one command batch; REPS scans evolve state from one outside-clock reset and are not independent trials.
- True original NSG1 pre/post arithmetic-mean anchors are local to each case/block; grouping ratios use that matching anchor.
- Geometric means summarize block ratios within each workload only; workloads are not pooled.
- Two ordered blocks do not establish a confidence interval or robust whole-model gain; anchor drift and short-batch clock noise remain.
- No new kernel, q/k staging, physical load-stall measurement, full-model candidate, conv/history/checkpoint/MTP/server qualification is implied.
