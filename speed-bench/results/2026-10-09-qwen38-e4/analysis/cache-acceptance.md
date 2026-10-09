# E4 balanced acceptance analysis

Only completed balanced acceptance blocks enter timing statistics. A is the original source control; B is the 256 MiB candidate.

## code

Completed blocks: 2/2; campaign complete: True. Full frontier f32 equality: True; generated text equality: True.

| Metric | Aggregate gain | Conditional block-bootstrap 95% | Block range |
| --- | --- | --- | --- |
| fresh_prefill_tps | +3.645% | +3.606…+3.684% | +3.603…+3.687% |
| append_prefill_tps | +1.443% | +0.790…+2.102% | +0.737…+2.155% |
| fresh_ordinary_decode_tps | +1.402% | +1.209…+1.595% | +1.194…+1.610% |
| append_ordinary_decode_tps | +1.325% | +1.298…+1.351% | +1.296…+1.353% |
| both_frontiers_ordinary_decode_geomean_tps | +1.363% | +1.254…+1.473% | +1.245…+1.482% |

| Block | Order | Fresh gain | Append gain | Both-frontier ordinary decode gain |
| --- | --- | --- | --- | --- |
| 1 | ABBA | +3.687% | +0.737% | +1.245% |
| 2 | BAAB | +3.603% | +2.155% | +1.482% |

Sampled run maximum RSS ranges (MiB): {"A": {"sampled_run_max_rss_mib_range": [91798.84375, 91799.0]}, "B": {"sampled_run_max_rss_mib_range": [92051.765625, 92052.28125]}}

| Candidate cumulative cache counter | Run range |
| --- | --- |
| allocated_bytes | 268,419,088…268,419,088 |
| mapped_bytes | 268,419,072…268,419,072 |
| owner_metadata_bytes | 16…16 |
| header_bytes | 7,384…7,384 |
| sets | 195,066…195,066 |
| slots | 780,264…780,264 |
| hits | 204,287…204,288 |
| misses | 68,992…68,993 |
| fills | 68,992…68,993 |
| evictions | 43…44 |
| stale_fills | 0…0 |
| invalidations | 0…0 |
| explicit_clears | 0…0 |

## text

Completed blocks: 4/4; campaign complete: True. Full frontier f32 equality: True; generated text equality: True.

| Metric | Aggregate gain | Conditional block-bootstrap 95% | Block range |
| --- | --- | --- | --- |
| fresh_prefill_tps | +4.335% | +1.762…+5.811% | +0.448…+5.811% |
| append_prefill_tps | +9.251% | +7.786…+10.391% | +6.969…+10.507% |
| fresh_ordinary_decode_tps | -1.318% | -1.611…-0.774% | -1.621…-0.497% |
| append_ordinary_decode_tps | -0.286% | -0.829…+0.391% | -0.907…+0.774% |
| both_frontiers_ordinary_decode_geomean_tps | -0.803% | -1.208…-0.187% | -1.264…+0.136% |

| Block | Order | Fresh gain | Append gain | Both-frontier ordinary decode gain |
| --- | --- | --- | --- | --- |
| 1 | ABBA | +0.448% | +6.969% | -1.152% |
| 2 | BAAB | +5.811% | +10.275% | -0.928% |
| 3 | ABBA | +5.373% | +9.290% | +0.136% |
| 4 | BAAB | +5.810% | +10.507% | -1.264% |

Sampled run maximum RSS ranges (MiB): {"A": {"sampled_run_max_rss_mib_range": [91792.109375, 91792.90625]}, "B": {"sampled_run_max_rss_mib_range": [92047.96875, 92048.484375]}}

| Candidate cumulative cache counter | Run range |
| --- | --- |
| allocated_bytes | 268,419,088…268,419,088 |
| mapped_bytes | 268,419,072…268,419,072 |
| owner_metadata_bytes | 16…16 |
| header_bytes | 7,384…7,384 |
| sets | 195,066…195,066 |
| slots | 780,264…780,264 |
| hits | 301,771…301,776 |
| misses | 222,894…222,899 |
| fills | 222,894…222,899 |
| evictions | 6,913…6,918 |
| stale_fills | 0…0 |
| invalidations | 0…0 |
| explicit_clears | 0…0 |

Pending: perf-agent-b1-A1

## Limits

- Conditional empirical block-bootstrap intervals reflect only these observed balanced blocks; they do not cover host/thermal uncertainty or unseen workloads.
- Bootstrap percentile endpoints use linear interpolation between exact ordered-draw outcomes.
- Two-block bootstrap has only four ordered draws and cannot establish a precise general population interval.
- CSV rates are rounded; geomeans weight each run and each block equally, not total elapsed time.
- Ordinary decode is gen_tps from the serial benchmark; no opportunistic MTP throughput inference.
- Cache stats are cumulative over warmup, measured fresh/append, decode and any restore/replay; they are not isolated prefill cache counters.
- RSS is sampled once per second over the entire process, including load/warmup; run maxima are sampled maxima, not allocation or a proven peak.
- Generated token IDs are unavailable: show-output emits decoded text only. Decoded text equality does not prove identical token IDs.
- Raw decoded text uses stderr quote delimiters, not structured escaping; unusual content resembling a closing diagnostic boundary can make parsing ambiguous.
- Full frontier equality covers the two saved vocabulary rows, not all decode-step rows or complete internal state; separate state guards supply that evidence.
- Triage, cleared-cache and cross-document runs are excluded from every acceptance statistic.
