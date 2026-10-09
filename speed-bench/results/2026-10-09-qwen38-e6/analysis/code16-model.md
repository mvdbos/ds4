# E6 same-binary NSG1/2 model screen

| Block | Order | Context / work | NSG1 mean s | NSG2 mean s | Δ throughput |
| --- | --- | --- | ---: | ---: | ---: |
| B1 | [1, 2, 2, 1] | 16384 / 16384 | 10.397778 | 10.437710 | -0.383% |
| B1 | [1, 2, 2, 1] | 16896 / 512 | 0.468718 | 0.462803 | +1.278% |
| B1 | [1, 2, 2, 1] | 18944 / 2048 | 1.418668 | 1.387340 | +2.258% |
| B1 | [1, 2, 2, 1] | 27136 / 8192 | 5.670380 | 5.502908 | +3.043% |
| B1 | [1, 2, 2, 1] | all four prefill windows | 17.955544 | 17.790760 | +0.926% |
| B2 | [2, 1, 1, 2] | 16384 / 16384 | 10.435906 | 10.383026 | +0.509% |
| B2 | [2, 1, 1, 2] | 16896 / 512 | 0.469079 | 0.462345 | +1.456% |
| B2 | [2, 1, 1, 2] | 18944 / 2048 | 1.405084 | 1.423664 | -1.305% |
| B2 | [2, 1, 1, 2] | 27136 / 8192 | 5.554185 | 5.513891 | +0.731% |
| B2 | [2, 1, 1, 2] | all four prefill windows | 17.864254 | 17.782926 | +0.457% |

Complete finite byte-exact frontiers: 32; float32 bytes: 31784960. No generation was tested.

| Context / work | Block changes | Geometric mean Δ throughput |
| --- | --- | ---: |
| 16384 / 16384 | -0.383% / +0.509% | +0.062% |
| 16896 / 512 | +1.278% / +1.456% | +1.367% |
| 18944 / 2048 | +2.258% / -1.305% | +0.461% |
| 27136 / 8192 | +3.043% / +0.731% | +1.880% |

All-window descriptive geometric mean: +0.692%.

- Same binary/shader/input/session policy; only existing NSG prefill environment differs.
- Durations are reconstructed from CSV rates rounded to0.01tok/s, not original full-precision clock samples.
- Fresh prefix and live512/2048/8192 appends are distinct observations; all-prefix sum represents27136 processed tokens only at start16384.
- Within each ABBA/BAAB block arithmetic-mean durations give the throughput ratio; geometric means summarize block ratios per frontier, not mixed corpora.
- 2 ordered blocks provide descriptive evidence; no inferential confidence interval, stationarity or equivalence threshold is claimed.
- Zero-generation probes do not qualify decode/MTP, disk checkpoint/state round trips, vision, native-frontier or lifecycle/server behavior.
- Full-model environment screen is not a retained source/default policy. Physical q/k-load stalls and shared staging remain unmeasured.
