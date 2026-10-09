# E5 scheduling replay screen

72 arms passed full bitwise payload/map/guard validation. 2 ordered blocks were analyzed per case.

Arithmetic mean of true original-source pre/post anchors, separately for sort-inclusive and frozen timing. Ratios are baseline time/candidate time (positive percent means faster).

Geometric mean of block ratios within each case; case mixtures are not pooled. Twenty repetitions are one batch average, not independent trials. No inferential interval is estimated from two ordered screens.

| Case | T | Ascending inclusive Δ throughput by block | Ascending frozen Δ by block | Descending inclusive Δ by block | Descending frozen Δ by block | Asc / desc map-only μs range |
| --- | --- | --- | --- | --- | --- | --- |
| profile-agent-short_lower_skew_slower_bucket-97 | 512 | -0.17% / +0.40% | -0.21% / +0.27% | +0.79% / +1.39% | +0.52% / +0.17% | 13.75–14.95 / 13.90–17.35 |
| profile-code-full_lower_skew_first_chunk_slower_bucket-1 | 8192 | -0.31% / +0.30% | -0.23% / +0.24% | -0.54% / +1.04% | -0.73% / +1.31% | 15.65–15.70 / 14.15–15.10 |
| profile-code-medium_high_skew_capped_loops-177 | 2048 | -4.52% / -4.68% | -4.83% / -5.26% | -5.73% / -5.27% | -4.75% / -6.11% | 16.50–16.55 / 14.65–16.10 |
| profile-code-short_high_skew-129 | 512 | +0.30% / -2.62% | -3.09% / -3.47% | -0.34% / -3.00% | -2.96% / -3.20% | 14.35–14.95 / 15.55–16.25 |
| profile-text-full_high_skew-93 | 8192 | -3.25% / -3.14% | -3.08% / -2.92% | -5.97% / -5.70% | -5.72% / -5.48% | 15.10–16.30 / 15.65–15.95 |
| profile-text-medium_near_full_hot_experts-190 | 2048 | -5.76% / -6.40% | -5.67% / -5.71% | -7.34% / -7.10% | -7.14% / -6.88% | 16.65–17.55 / 15.00–16.35 |

| Case | Candidate mode0 inclusive / frozen Δ | Identity inclusive / frozen Δ | Ascending inclusive / frozen Δ | Descending inclusive / frozen Δ |
| --- | --- | --- | --- | --- |
| profile-agent-short_lower_skew_slower_bucket-97 | +0.01% / -0.66% | +0.03% / -0.42% | +0.11% / +0.03% | +1.09% / +0.35% |
| profile-code-full_lower_skew_first_chunk_slower_bucket-1 | -0.49% / -0.52% | +0.06% / +0.06% | -0.01% / +0.00% | +0.25% / +0.29% |
| profile-code-medium_high_skew_capped_loops-177 | -0.36% / -0.44% | -0.56% / -0.79% | -4.60% / -5.04% | -5.50% / -5.43% |
| profile-code-short_high_skew-129 | +1.58% / -0.53% | +0.26% / -1.30% | -1.17% / -3.28% | -1.68% / -3.08% |
| profile-text-full_high_skew-93 | -0.08% / -0.27% | -0.19% / -0.32% | -3.19% / -3.00% | -5.83% / -5.60% |
| profile-text-medium_near_full_hot_experts-190 | -0.70% / -0.03% | -1.33% / -0.34% | -6.08% / -5.69% | -7.22% / -7.01% |

| Case / block | Original inclusive mean ms | Original frozen mean ms | Pre→post inclusive time drift | Pre→post frozen time drift |
| --- | --- | --- | --- | --- |
| profile-agent-short_lower_skew_slower_bucket-97 / 1 | 4.96740 | 4.92638 | +0.26% | -0.11% |
| profile-agent-short_lower_skew_slower_bucket-97 / 2 | 4.97643 | 4.92655 | -0.11% | +0.14% |
| profile-code-full_lower_skew_first_chunk_slower_bucket-1 / 1 | 27.19295 | 27.29283 | +1.18% | +1.85% |
| profile-code-full_lower_skew_first_chunk_slower_bucket-1 / 2 | 27.67122 | 27.88095 | +4.12% | +5.48% |
| profile-code-medium_high_skew_capped_loops-177 / 1 | 8.87128 | 8.93325 | +0.44% | -0.07% |
| profile-code-medium_high_skew_capped_loops-177 / 2 | 8.88342 | 8.88730 | -0.41% | -0.28% |
| profile-code-short_high_skew-129 / 1 | 3.87363 | 3.72995 | +0.36% | -0.02% |
| profile-code-short_high_skew-129 / 2 | 3.81632 | 3.71760 | -2.95% | +0.32% |
| profile-text-full_high_skew-93 / 1 | 27.09123 | 27.10703 | -0.13% | +0.01% |
| profile-text-full_high_skew-93 / 2 | 27.11730 | 27.11375 | -0.08% | +0.13% |
| profile-text-medium_near_full_hot_experts-190 / 1 | 8.59445 | 8.65495 | -0.10% | -0.55% |
| profile-text-medium_near_full_hot_experts-190 / 2 | 8.61143 | 8.68562 | +0.31% | -0.47% |

Both medium cases and the full high-skew prose case lose with ascending and descending order in both blocks. The full lower-skew code case is mixed and has substantial anchor drift (up to 5.48% in frozen timing). The losses persist with the map frozen, so isolated sorting overhead cannot explain the result. Map-only cost is small in absolute terms; its separate timing cannot be subtracted from the full run as an exact decomposition. Short high-skew code loses in frozen math in both blocks; its inclusive result is sensitive to anchor drift. Short synthetic-agent descending order has small positive results (+0.79/+1.39% inclusive, +0.52/+0.17% frozen), but these brief batches do not establish a general scheduling win. Reject this stable count-order permutation screen; do not integrate or claim a model speed gain.

- Synthetic count realization and synthetic finite quantized weights; not original routed inputs/list order/model cache history.
- Full timing includes map/sort plus mid/down; frozen math and isolated map runs are separate measurements, not additive components of the full timing.
- Original-source controls are mandatory; candidate mode0 is not the unmodified baseline.
- Neither a synthetic gain nor this rejection is a full-model throughput measurement.
- One GPU warm command precedes twenty repetitions (roughly 0.06–0.5 seconds per batch); short-batch clock noise and drift remain. Repetitions are not n=20 independent trials.
