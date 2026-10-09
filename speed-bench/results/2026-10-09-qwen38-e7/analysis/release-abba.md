# E7 release: one balanced ABBA workflow block

Mean complete four-request workflow: control 99.664s, candidate 62.872s; observed wall reduction 36.92%. No CI is inferred from this one block.

| Order / arm | Whole workflow s | Return cached / evaluated | Checkpoint gap | Save count | Save ms, staging excluded | Approx write GiB | Exact new-file GiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 / control | 100.259 | 16384 / 57120 | 57072 | 5 | 1019.7 | 5.579 | 5.579 |
| 1 / candidate | 62.364 | 73456 / 48 | 0 | 5 | 1540.9 | 6.575 | 6.575 |
| 2 / candidate | 63.380 | 73454 / 51 | 0 | 5 | 1600.0 | 6.574 | 6.574 |
| 3 / control | 99.070 | 16384 / 57124 | 57070 | 5 | 746.8 | 5.579 | 5.579 |

| Request | Control mean s | Candidate mean s | Wall reduction | Control cached tokens | Candidate cached tokens |
| --- | --- | --- | --- | --- | --- |
| A-initial | 12.063 | 12.198 | -1.12% | [0, 0] | [0, 0] |
| A-long-append | 37.120 | 37.719 | -1.61% | [17162, 17160] | [17162, 17160] |
| B-switch | 12.077 | 11.980 | 0.81% | [0, 0] | [0, 0] |
| A-return | 38.404 | 0.976 | 97.46% | [16384, 16384] | [73456, 73454] |

| Run / request | Input / cached / evaluated | Wall s | Saves | Approx write GiB | Exact new-file GiB / net inventory GiB |
| --- | --- | --- | --- | --- | --- |
| release-abba-0-control / A-initial | 17066 / 0 / 17066 | 11.787 | 1 | 0.592 | 0.592 / 0.592 |
| release-abba-0-control / A-long-append | 73456 / 17162 / 56294 | 37.207 | 0 | 0.000 | 0.000 / 0.000 |
| release-abba-0-control / B-switch | 16472 / 0 / 16472 | 12.373 | 2 | 3.039 | 3.039 / 3.039 |
| release-abba-0-control / A-return | 73504 / 16384 / 57120 | 38.893 | 2 | 1.948 | 1.948 / 1.948 |
| release-abba-1-candidate / A-initial | 17066 / 0 / 17066 | 11.962 | 1 | 0.592 | 0.592 / 0.592 |
| release-abba-1-candidate / A-long-append | 73456 / 17162 / 56294 | 37.461 | 1 | 2.309 | 2.309 / 2.309 |
| release-abba-1-candidate / B-switch | 16472 / 0 / 16472 | 11.993 | 2 | 3.039 | 3.039 / 3.039 |
| release-abba-1-candidate / A-return | 73504 / 73456 / 48 | 0.948 | 1 | 0.636 | 0.636 / 0.636 |
| release-abba-2-candidate / A-initial | 17066 / 0 / 17066 | 12.433 | 1 | 0.592 | 0.592 / 0.592 |
| release-abba-2-candidate / A-long-append | 73454 / 17160 / 56294 | 37.978 | 1 | 2.309 | 2.309 / 2.309 |
| release-abba-2-candidate / B-switch | 16472 / 0 / 16472 | 11.967 | 2 | 3.039 | 3.039 / 3.039 |
| release-abba-2-candidate / A-return | 73505 / 73454 / 51 | 1.003 | 1 | 0.635 | 0.635 / 0.635 |
| release-abba-3-control / A-initial | 17066 / 0 / 17066 | 12.339 | 1 | 0.592 | 0.592 / 0.592 |
| release-abba-3-control / A-long-append | 73454 / 17160 / 56294 | 37.034 | 0 | 0.000 | 0.000 / 0.000 |
| release-abba-3-control / B-switch | 16472 / 0 / 16472 | 11.781 | 2 | 3.039 | 3.039 / 3.039 |
| release-abba-3-control / A-return | 73508 / 16384 / 57124 | 37.915 | 2 | 1.949 | 1.949 / 1.949 |

Mean logical write volume: 5.579 GiB control versus 6.575 GiB candidate. Exact mean new-file bytes increase by 1068813966.5 bytes (17.84%). Logged save time excluding staging increases from 883.25 to 1570.45 ms; complete client walls already include the workflow's save/staging cost.

Control last/first workflow wall ratio: 0.9881; candidate last/first: 1.0163. This describes drift within the block, not a stability guarantee.

All completion, initial-input, source/shader, arm-binary, usage, logical cache-inventory and no-capacity-eviction guards passed.

- One balanced ABBA block, two workflows per arm; no independent-block uncertainty estimate or CI.
- Fixed initial A/B input hashes and source/shader policies match; each run retains its own sampled generated history.
- Whole workflow sums all four client request walls, including checkpoint staging and saves; engine startup is excluded.
- Save log timings exclude staging; rounded MiB are approximate logical per-write volume, not physical device bytes.
- New-file and net inventory byte counts are exact directory observations, not total writes including replacement.
- Cache-source/work avoidance evidence is not raw prefill/decode tokens-per-second improvement or generated-output equivalence.
- Initial prototype pair, pure-text upstream smoke and release ABBA are separate campaigns.
