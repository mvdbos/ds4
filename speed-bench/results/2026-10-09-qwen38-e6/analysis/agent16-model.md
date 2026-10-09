# E6 same-binary NSG1/2 model screen

| Block | Order | Context / work | NSG1 mean s | NSG2 mean s | Δ throughput |
| --- | --- | --- | ---: | ---: | ---: |
| AgentB1 | [1, 2, 2, 1] | 16384 / 16384 | 11.129461 | 11.083515 | +0.415% |
| AgentB1 | [1, 2, 2, 1] | 16896 / 512 | 0.573082 | 0.561801 | +2.008% |
| AgentB1 | [1, 2, 2, 1] | 18944 / 2048 | 1.681536 | 1.659298 | +1.340% |
| AgentB1 | [1, 2, 2, 1] | 27136 / 8192 | 5.748330 | 5.659983 | +1.561% |
| AgentB1 | [1, 2, 2, 1] | all four prefill windows | 19.132409 | 18.964598 | +0.885% |

Complete finite byte-exact frontiers: 16; float32 bytes: 15892480. No generation was tested.

| Context / work | Block changes | Geometric mean Δ throughput |
| --- | --- | ---: |
| 16384 / 16384 | +0.415% | +0.415% |
| 16896 / 512 | +2.008% | +2.008% |
| 18944 / 2048 | +1.340% | +1.340% |
| 27136 / 8192 | +1.561% | +1.561% |

All-window descriptive geometric mean: +0.885%.

- Same binary/shader/input/session policy; only existing NSG prefill environment differs.
- Durations are reconstructed from CSV rates rounded to0.01tok/s, not original full-precision clock samples.
- Fresh prefix and live512/2048/8192 appends are distinct observations; all-prefix sum represents27136 processed tokens only at start16384.
- Within each ABBA/BAAB block arithmetic-mean durations give the throughput ratio; geometric means summarize block ratios per frontier, not mixed corpora.
- 1 ordered block provides descriptive evidence; no inferential confidence interval, stationarity or equivalence threshold is claimed.
- Zero-generation probes do not qualify decode/MTP, disk checkpoint/state round trips, vision, native-frontier or lifecycle/server behavior.
- Full-model environment screen is not a retained source/default policy. Physical q/k-load stalls and shared staging remain unmeasured.
