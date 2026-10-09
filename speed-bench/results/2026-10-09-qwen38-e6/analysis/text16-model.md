# E6 same-binary NSG1/2 model screen

| Block | Order | Context / work | NSG1 mean s | NSG2 mean s | Δ throughput |
| --- | --- | --- | ---: | ---: | ---: |
| TextB1 | [1, 2, 2, 1] | 16384 / 16384 | 11.403124 | 11.311252 | +0.812% |
| TextB1 | [1, 2, 2, 1] | 16896 / 512 | 0.532459 | 0.529076 | +0.639% |
| TextB1 | [1, 2, 2, 1] | 18944 / 2048 | 1.654176 | 1.630881 | +1.428% |
| TextB1 | [1, 2, 2, 1] | 27136 / 8192 | 6.086632 | 6.094740 | -0.133% |
| TextB1 | [1, 2, 2, 1] | all four prefill windows | 19.676390 | 19.565948 | +0.564% |

Complete finite byte-exact frontiers: 16; float32 bytes: 15892480. No generation was tested.

| Context / work | Block changes | Geometric mean Δ throughput |
| --- | --- | ---: |
| 16384 / 16384 | +0.812% | +0.812% |
| 16896 / 512 | +0.639% | +0.639% |
| 18944 / 2048 | +1.428% | +1.428% |
| 27136 / 8192 | -0.133% | -0.133% |

All-window descriptive geometric mean: +0.564%.

- Same binary/shader/input/session policy; only existing NSG prefill environment differs.
- Durations are reconstructed from CSV rates rounded to0.01tok/s, not original full-precision clock samples.
- Fresh prefix and live512/2048/8192 appends are distinct observations; all-prefix sum represents27136 processed tokens only at start16384.
- Within each ABBA/BAAB block arithmetic-mean durations give the throughput ratio; geometric means summarize block ratios per frontier, not mixed corpora.
- 1 ordered block provides descriptive evidence; no inferential confidence interval, stationarity or equivalence threshold is claimed.
- Zero-generation probes do not qualify decode/MTP, disk checkpoint/state round trips, vision, native-frontier or lifecycle/server behavior.
- Full-model environment screen is not a retained source/default policy. Physical q/k-load stalls and shared staging remain unmeasured.
