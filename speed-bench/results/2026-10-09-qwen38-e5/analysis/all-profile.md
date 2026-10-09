# E5 offline expert dispatch attribution

| Corpus / pass | Pos / T | Layers | Empty expert observations | Count CV range | Maximum expert-count range | Routed mid+down ms |
| --- | --- | --- | --- | --- | --- | --- |
| profile-code / measured | 0 / 8192 | 48 | 791 | 0.986…2.732 | 1292…4317 | 1381.349 |
| profile-code / measured | 8192 / 8192 | 48 | 1048 | 1.111…2.569 | 974…5623 | 1373.648 |
| profile-code / measured | 16384 / 512 | 48 | 12949 | 2.198…4.173 | 186…429 | 188.222 |
| profile-code / measured | 16896 / 2048 | 48 | 9612 | 2.082…4.206 | 734…1730 | 423.398 |
| profile-code / measured | 18944 / 8192 | 48 | 563 | 0.941…2.640 | 1137…4855 | 1411.157 |
| profile-text / measured | 0 / 8192 | 48 | 3725 | 1.747…5.342 | 2428…8145 | 1530.976 |
| profile-text / measured | 8192 / 8192 | 48 | 4536 | 1.850…5.506 | 2102…8176 | 1575.256 |
| profile-text / measured | 16384 / 512 | 48 | 13510 | 2.168…5.569 | 232…512 | 190.738 |
| profile-text / measured | 16896 / 2048 | 48 | 8517 | 1.946…5.483 | 597…2045 | 468.790 |
| profile-text / measured | 18944 / 8192 | 48 | 3838 | 1.849…5.456 | 2172…8153 | 1544.364 |
| profile-agent / measured | 0 / 8192 | 48 | 1063 | 0.963…2.868 | 1200…6079 | 1391.688 |
| profile-agent / measured | 8192 / 8192 | 48 | 727 | 0.955…3.418 | 1219…7316 | 1420.622 |
| profile-agent / measured | 16384 / 512 | 48 | 7800 | 1.202…3.104 | 104…423 | 227.809 |
| profile-agent / measured | 16896 / 2048 | 48 | 2123 | 1.031…3.414 | 315…1796 | 465.951 |
| profile-agent / measured | 18944 / 8192 | 48 | 1061 | 1.341…4.112 | 1394…7918 | 1456.566 |
| profile-code-128k / measured | 0 / 8192 | 48 | 791 | 0.986…2.732 | 1292…4317 | 1447.022 |
| profile-code-128k / measured | 8192 / 8192 | 48 | 1048 | 1.111…2.569 | 974…5623 | 1501.017 |
| profile-code-128k / measured | 16384 / 8192 | 48 | 676 | 1.168…2.473 | 1575…5315 | 1490.364 |
| profile-code-128k / measured | 24576 / 8192 | 48 | 559 | 0.958…2.707 | 1090…5189 | 1502.723 |
| profile-code-128k / measured | 32768 / 8192 | 48 | 653 | 0.956…2.676 | 1301…5236 | 1511.802 |
| profile-code-128k / measured | 40960 / 8192 | 48 | 558 | 0.862…2.683 | 1038…5035 | 1504.671 |
| profile-code-128k / measured | 49152 / 8192 | 48 | 1102 | 1.100…3.453 | 1205…5871 | 1506.325 |
| profile-code-128k / measured | 57344 / 8192 | 48 | 684 | 1.069…2.797 | 1083…6093 | 1497.434 |
| profile-code-128k / measured | 65536 / 8192 | 48 | 789 | 0.958…2.722 | 1089…5919 | 1511.172 |
| profile-code-128k / measured | 73728 / 8192 | 48 | 1041 | 1.010…3.304 | 978…7140 | 1504.097 |
| profile-code-128k / measured | 81920 / 8192 | 48 | 649 | 0.918…3.087 | 688…6688 | 1500.806 |
| profile-code-128k / measured | 90112 / 8192 | 48 | 680 | 0.951…2.720 | 885…5643 | 1500.708 |
| profile-code-128k / measured | 98304 / 8192 | 48 | 719 | 0.916…2.867 | 930…5035 | 1523.898 |
| profile-code-128k / measured | 106496 / 8192 | 48 | 695 | 0.989…2.900 | 857…6252 | 1511.247 |
| profile-code-128k / measured | 114688 / 8192 | 48 | 823 | 0.978…3.101 | 826…6891 | 1497.161 |
| profile-code-128k / measured | 122880 / 8192 | 48 | 729 | 1.016…3.077 | 941…6872 | 1497.309 |
| profile-code-128k / measured | 131072 / 512 | 48 | 7411 | 1.370…3.829 | 83…488 | 232.702 |
| profile-code-128k / measured | 131584 / 2048 | 48 | 2735 | 1.083…3.379 | 253…1821 | 465.447 |
| profile-code-128k / measured | 133632 / 8192 | 48 | 1173 | 1.077…3.196 | 1170…6930 | 1471.409 |

| Corpus / pass / pos / T | Stage | Main tile widths / stripe caps | Active launch fraction | Token-lane utilization | Max stripe iterations |
| --- | --- | --- | --- | --- | --- |
| profile-code / measured / 0 / 8192 | mid | [64] / [32] | 0.0910 | 0.9061 | 3 |
| profile-code / measured / 0 / 8192 | down | [64] / [8] | 0.2779 | 0.9061 | 9 |
| profile-code / measured / 8192 / 8192 | mid | [64] / [32] | 0.0919 | 0.9064 | 3 |
| profile-code / measured / 8192 / 8192 | down | [64] / [8] | 0.2829 | 0.9064 | 11 |
| profile-code / measured / 16384 / 512 | mid | [64] / [8] | 0.0602 | 0.4709 | 1 |
| profile-code / measured / 16384 / 512 | down | [64] / [8] | 0.0602 | 0.4709 | 1 |
| profile-code / measured / 16896 / 2048 | mid | [64] / [8] | 0.1099 | 0.7536 | 4 |
| profile-code / measured / 16896 / 2048 | down | [64] / [8] | 0.1099 | 0.7536 | 4 |
| profile-code / measured / 18944 / 8192 | mid | [64] / [32] | 0.0910 | 0.9084 | 3 |
| profile-code / measured / 18944 / 8192 | down | [64] / [8] | 0.2835 | 0.9084 | 10 |
| profile-text / measured / 0 / 8192 | mid | [64] / [32] | 0.0818 | 0.9079 | 4 |
| profile-text / measured / 0 / 8192 | down | [64] / [8] | 0.2335 | 0.9079 | 16 |
| profile-text / measured / 8192 / 8192 | mid | [64] / [32] | 0.0797 | 0.9083 | 4 |
| profile-text / measured / 8192 / 8192 | down | [64] / [8] | 0.2145 | 0.9083 | 16 |
| profile-text / measured / 16384 / 512 | mid | [64] / [8] | 0.0586 | 0.4811 | 1 |
| profile-text / measured / 16384 / 512 | down | [64] / [8] | 0.0586 | 0.4811 | 1 |
| profile-text / measured / 16896 / 2048 | mid | [64] / [8] | 0.1096 | 0.7368 | 4 |
| profile-text / measured / 16896 / 2048 | down | [64] / [8] | 0.1096 | 0.7368 | 4 |
| profile-text / measured / 18944 / 8192 | mid | [64] / [32] | 0.0809 | 0.9083 | 4 |
| profile-text / measured / 18944 / 8192 | down | [64] / [8] | 0.2218 | 0.9083 | 16 |
| profile-agent / measured / 0 / 8192 | mid | [64] / [32] | 0.0904 | 0.9074 | 3 |
| profile-agent / measured / 0 / 8192 | down | [64] / [8] | 0.2788 | 0.9074 | 12 |
| profile-agent / measured / 8192 / 8192 | mid | [64] / [32] | 0.0903 | 0.9082 | 4 |
| profile-agent / measured / 8192 / 8192 | down | [64] / [8] | 0.2848 | 0.9082 | 15 |
| profile-agent / measured / 16384 / 512 | mid | [64] / [8] | 0.0804 | 0.3798 | 1 |
| profile-agent / measured / 16384 / 512 | down | [64] / [8] | 0.0804 | 0.3798 | 1 |
| profile-agent / measured / 16896 / 2048 | mid | [64] / [8] | 0.1377 | 0.6910 | 4 |
| profile-agent / measured / 16896 / 2048 | down | [64] / [8] | 0.1377 | 0.6910 | 4 |
| profile-agent / measured / 18944 / 8192 | mid | [64] / [32] | 0.0895 | 0.9062 | 4 |
| profile-agent / measured / 18944 / 8192 | down | [64] / [8] | 0.2713 | 0.9062 | 16 |
| profile-code-128k / measured / 0 / 8192 | mid | [64] / [32] | 0.0910 | 0.9061 | 3 |
| profile-code-128k / measured / 0 / 8192 | down | [64] / [8] | 0.2779 | 0.9061 | 9 |
| profile-code-128k / measured / 8192 / 8192 | mid | [64] / [32] | 0.0919 | 0.9064 | 3 |
| profile-code-128k / measured / 8192 / 8192 | down | [64] / [8] | 0.2829 | 0.9064 | 11 |
| profile-code-128k / measured / 16384 / 8192 | mid | [64] / [32] | 0.0911 | 0.9078 | 3 |
| profile-code-128k / measured / 16384 / 8192 | down | [64] / [8] | 0.2797 | 0.9078 | 11 |
| profile-code-128k / measured / 24576 / 8192 | mid | [64] / [32] | 0.0910 | 0.9076 | 3 |
| profile-code-128k / measured / 24576 / 8192 | down | [64] / [8] | 0.2807 | 0.9076 | 11 |
| profile-code-128k / measured / 32768 / 8192 | mid | [64] / [32] | 0.0906 | 0.9077 | 3 |
| profile-code-128k / measured / 32768 / 8192 | down | [64] / [8] | 0.2776 | 0.9077 | 11 |
| profile-code-128k / measured / 40960 / 8192 | mid | [64] / [32] | 0.0908 | 0.9084 | 3 |
| profile-code-128k / measured / 40960 / 8192 | down | [64] / [8] | 0.2797 | 0.9084 | 10 |
| profile-code-128k / measured / 49152 / 8192 | mid | [64] / [32] | 0.0898 | 0.9064 | 3 |
| profile-code-128k / measured / 49152 / 8192 | down | [64] / [8] | 0.2682 | 0.9064 | 12 |
| profile-code-128k / measured / 57344 / 8192 | mid | [64] / [32] | 0.0909 | 0.9079 | 3 |
| profile-code-128k / measured / 57344 / 8192 | down | [64] / [8] | 0.2867 | 0.9079 | 12 |
| profile-code-128k / measured / 65536 / 8192 | mid | [64] / [32] | 0.0911 | 0.9075 | 3 |
| profile-code-128k / measured / 65536 / 8192 | down | [64] / [8] | 0.2879 | 0.9075 | 12 |
| profile-code-128k / measured / 73728 / 8192 | mid | [64] / [32] | 0.0907 | 0.9068 | 4 |
| profile-code-128k / measured / 73728 / 8192 | down | [64] / [8] | 0.2868 | 0.9068 | 14 |
| profile-code-128k / measured / 81920 / 8192 | mid | [64] / [32] | 0.0906 | 0.9094 | 4 |
| profile-code-128k / measured / 81920 / 8192 | down | [64] / [8] | 0.2954 | 0.9094 | 13 |
| profile-code-128k / measured / 90112 / 8192 | mid | [64] / [32] | 0.0912 | 0.9085 | 3 |
| profile-code-128k / measured / 90112 / 8192 | down | [64] / [8] | 0.2917 | 0.9085 | 11 |
| profile-code-128k / measured / 98304 / 8192 | mid | [64] / [32] | 0.0910 | 0.9071 | 3 |
| profile-code-128k / measured / 98304 / 8192 | down | [64] / [8] | 0.2884 | 0.9071 | 10 |
| profile-code-128k / measured / 106496 / 8192 | mid | [64] / [32] | 0.0911 | 0.9081 | 4 |
| profile-code-128k / measured / 106496 / 8192 | down | [64] / [8] | 0.2937 | 0.9081 | 13 |
| profile-code-128k / measured / 114688 / 8192 | mid | [64] / [32] | 0.0907 | 0.9084 | 4 |
| profile-code-128k / measured / 114688 / 8192 | down | [64] / [8] | 0.2942 | 0.9084 | 14 |
| profile-code-128k / measured / 122880 / 8192 | mid | [64] / [32] | 0.0904 | 0.9083 | 4 |
| profile-code-128k / measured / 122880 / 8192 | down | [64] / [8] | 0.2843 | 0.9083 | 14 |
| profile-code-128k / measured / 131072 / 512 | mid | [64] / [8] | 0.0809 | 0.3813 | 1 |
| profile-code-128k / measured / 131072 / 512 | down | [64] / [8] | 0.0809 | 0.3813 | 1 |
| profile-code-128k / measured / 131584 / 2048 | mid | [64] / [8] | 0.1342 | 0.7017 | 4 |
| profile-code-128k / measured / 131584 / 2048 | down | [64] / [8] | 0.1342 | 0.7017 | 4 |
| profile-code-128k / measured / 133632 / 8192 | mid | [64] / [32] | 0.0900 | 0.9086 | 4 |
| profile-code-128k / measured / 133632 / 8192 | down | [64] / [8] | 0.2837 | 0.9086 | 14 |

Skew alone does not qualify stable expert permutation. Exact token/route order and scatter/reduction identity must be preserved; sort/packing cost and end-to-end gains require measured candidate comparisons.

- Warmup is excluded by explicit JSONL marker where available, otherwise first/second pos0 minimum-layer session boundaries; measured groups are diagnostic only.
- Counts/skew are measured routing observations; they do not demonstrate GPU occupancy, critical path, or a scheduling speed gain.
- Permutation preserves counts and does not change tile padding, launched grids, or total tile work. Any gain depends on measured execution/cache behavior and added packing/sort/scatter cost.
- tiles_per_launch bounds parallel stripes, not work: each stripe loops over additional tiles. Counts above width*cap are not dropped.
- Empty launched threadgroups return early; their count is not wasted full-GEMM execution time.
- Token-lane padding is arithmetic lane capacity, not a measured time fraction.
- FIFO proxy bundles each expert as one indivisible job using replicated tile-iteration cost and arbitrary equal-worker counts; real striped groups are not indivisible. This is not a Metal scheduler or occupancy model and cannot estimate speedup.
- Current/ascending/descending proxy assumes expert-major order; real execution order, cache residency and parallel scheduling are unspecified.
- Profile bucket boundaries synchronize commands and counts readback adds separate synchronization; diagnostic rates are excluded from acceptance.
- MoE timing totals exclude attention, GDN and other prefill work; do not interpret their fractions as whole-prefill fractions.
- Observed tail kernels remain baseline; prior rejected tiny-tail changes are not counted as new opportunity.
- No scratch memory alias or reduction-order change is proposed by this routing analysis.
