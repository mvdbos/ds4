# E6 synchronized GDN attribution

Observer/control complete frontiers are finite and byte-exact. These synchronized buckets include host encoding and waits, alter overlap, and are not acceptance throughput, GPU-only time or measured load stalls.

| Case | Position / T | Layers | Dense projections ms | Conv+prep ms | Scan ms | Norm/gate ms | Total GDN ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| code16 | 0 / 8192 | 36 | 790.851 | 156.382 | 368.294 | 49.949 | 1365.476 |
| code16 | 8192 / 8192 | 36 | 812.365 | 153.148 | 369.793 | 50.943 | 1386.249 |
| code16 | 16384 / 512 | 36 | 90.400 | 20.776 | 30.176 | 8.978 | 150.330 |
| code16 | 16896 / 2048 | 36 | 246.913 | 63.326 | 90.771 | 17.582 | 418.592 |
| code16 | 18944 / 8192 | 36 | 830.032 | 154.914 | 370.678 | 50.827 | 1406.451 |
| agent16 | 0 / 8192 | 36 | 850.122 | 154.441 | 368.313 | 50.091 | 1422.967 |
| agent16 | 8192 / 8192 | 36 | 907.309 | 162.531 | 386.268 | 50.928 | 1507.036 |
| agent16 | 16384 / 512 | 36 | 94.893 | 24.060 | 31.534 | 9.010 | 159.497 |
| agent16 | 16896 / 2048 | 36 | 255.890 | 58.477 | 97.814 | 17.950 | 430.131 |
| agent16 | 18944 / 8192 | 36 | 926.053 | 164.384 | 384.279 | 51.040 | 1525.756 |
| text16 | 0 / 8192 | 36 | 873.016 | 155.523 | 371.122 | 50.526 | 1450.187 |
| text16 | 8192 / 8192 | 36 | 899.701 | 158.363 | 375.735 | 50.667 | 1484.466 |
| text16 | 16384 / 512 | 36 | 95.511 | 21.333 | 32.202 | 8.977 | 158.023 |
| text16 | 16896 / 2048 | 36 | 247.972 | 68.804 | 97.484 | 17.598 | 431.858 |
| text16 | 18944 / 8192 | 36 | 878.338 | 157.348 | 375.512 | 50.131 | 1461.329 |

Validated 540 exact layer/chunk records and 12 complete vocabulary frontiers (11919360 float32 bytes).

Layers and prefix chunks are not independent repetitions. Corpus/position/chunk comparisons confound inputs and state; do not assign differences to context alone. Scan share does not establish q/k-load cost or a staging gain.
