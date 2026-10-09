# Offline E4 row attribution

Requests: 3,227,648; baseline row calls: 1,939,246; boundary duplicate row calls: 0; distinct requested rows: 392,975; distinct actually read rows: 392,975.

| Budget MiB | Estimated total MiB | Slots | Hypothetical hits / reads avoided | Misses | Evictions |
| --- | --- | --- | --- | --- | --- |
| 0 | 0.0000 | 0 | 0 | 1,939,246 | 0 |
| 64 | 63.9991 | 190,636 | 1,215,809 | 723,437 | 242,173 |
| 256 | 255.9996 | 762,588 | 1,387,865 | 551,381 | 8,141 |
| 512 | 511.9994 | 1,525,188 | 1,393,807 | 545,439 | 744 |

| Trace / pass / corpus / stage | Requests | Unique requested | Baseline row calls | Unique read | Reused from earlier read events | Read service ms |
| --- | --- | --- | --- | --- | --- | --- |
| trace.jsonl / warm / probe-code-1 / pos=0,count=8192,sync | 131,072 | 48,510 | 77,296 | 48,510 | 28,786 | 511.739 |
| trace.jsonl / warm / probe-code-1 / pos=8192,count=8192,background | 131,072 | 28,480 | 56,968 | 28,480 | 36,521 | 391.311 |
| trace.jsonl / warm / probe-code-1 / pos=16384,count=512,sync | 8,192 | 440 | 840 | 440 | 840 | 9.469 |
| trace.jsonl / measured / probe-code-1 / pos=0,count=8192,sync | 131,072 | 48,510 | 77,296 | 48,510 | 77,296 | 512.424 |
| trace.jsonl / measured / probe-code-1 / pos=8192,count=8192,background | 131,072 | 28,480 | 56,968 | 28,480 | 56,968 | 391.391 |
| trace.jsonl / measured / probe-code-1 / pos=16384,count=512,sync | 8,192 | 440 | 840 | 440 | 840 | 7.387 |
| trace.jsonl / warm / probe-code-2 / pos=0,count=8192,sync | 131,072 | 48,510 | 77,296 | 48,510 | 28,786 | 513.428 |
| trace.jsonl / warm / probe-code-2 / pos=8192,count=8192,background | 131,072 | 28,480 | 56,968 | 28,480 | 36,521 | 398.928 |
| trace.jsonl / warm / probe-code-2 / pos=16384,count=512,sync | 8,192 | 440 | 840 | 440 | 840 | 9.764 |
| trace.jsonl / measured / probe-code-2 / pos=0,count=8192,sync | 131,072 | 48,510 | 77,296 | 48,510 | 77,296 | 511.053 |
| trace.jsonl / measured / probe-code-2 / pos=8192,count=8192,background | 131,072 | 28,480 | 56,968 | 28,480 | 56,968 | 391.370 |
| trace.jsonl / measured / probe-code-2 / pos=16384,count=512,sync | 8,192 | 440 | 840 | 440 | 840 | 6.725 |
| trace.jsonl / warm / probe-text / pos=0,count=8192,sync | 131,072 | 112,022 | 127,176 | 112,022 | 15,154 | 788.002 |
| trace.jsonl / warm / probe-text / pos=8192,count=8192,background | 131,072 | 109,006 | 125,799 | 109,006 | 26,516 | 782.027 |
| trace.jsonl / warm / probe-text / pos=16384,count=512,sync | 8,192 | 7,552 | 7,824 | 7,552 | 2,524 | 51.503 |
| trace.jsonl / measured / probe-text / pos=0,count=8192,sync | 131,072 | 112,022 | 127,176 | 112,022 | 127,176 | 784.262 |
| trace.jsonl / measured / probe-text / pos=8192,count=8192,background | 131,072 | 109,006 | 125,799 | 109,006 | 125,799 | 793.921 |
| trace.jsonl / measured / probe-text / pos=16384,count=512,sync | 8,192 | 7,552 | 7,824 | 7,552 | 7,824 | 52.326 |
| trace.jsonl / warm / probe-metal / pos=0,count=8192,sync | 131,072 | 41,846 | 70,672 | 41,846 | 28,826 | 465.196 |
| trace.jsonl / warm / probe-metal / pos=8192,count=8192,background | 131,072 | 37,668 | 58,352 | 37,668 | 25,755 | 396.654 |
| trace.jsonl / warm / probe-metal / pos=16384,count=512,sync | 8,192 | 3,784 | 4,416 | 3,784 | 3,176 | 32.357 |
| trace.jsonl / measured / probe-metal / pos=0,count=8192,sync | 131,072 | 41,846 | 70,672 | 41,846 | 70,672 | 461.027 |
| trace.jsonl / measured / probe-metal / pos=8192,count=8192,background | 131,072 | 37,668 | 58,352 | 37,668 | 58,352 | 411.263 |
| trace.jsonl / measured / probe-metal / pos=16384,count=512,sync | 8,192 | 3,784 | 4,416 | 3,784 | 4,416 | 33.446 |
| trace.jsonl / warm / probe-agent / pos=0,count=8192,sync | 131,072 | 56,988 | 93,184 | 56,988 | 36,196 | 617.996 |
| trace.jsonl / warm / probe-agent / pos=8192,count=8192,background | 131,072 | 52,382 | 83,608 | 52,382 | 55,387 | 590.458 |
| trace.jsonl / warm / probe-agent / pos=16384,count=8192,background | 131,072 | 25,199 | 47,304 | 25,199 | 38,259 | 326.678 |
| trace.jsonl / warm / probe-agent / pos=24576,count=8192,background | 131,072 | 50,619 | 80,248 | 50,619 | 59,872 | 526.782 |
| trace.jsonl / warm / probe-agent / pos=32768,count=512,sync | 8,192 | 440 | 832 | 440 | 832 | 9.295 |
| trace.jsonl / measured / probe-agent / pos=0,count=8192,sync | 131,072 | 56,988 | 93,184 | 56,988 | 93,184 | 615.684 |
| trace.jsonl / measured / probe-agent / pos=8192,count=8192,background | 131,072 | 52,382 | 83,608 | 52,382 | 83,608 | 585.902 |
| trace.jsonl / measured / probe-agent / pos=16384,count=8192,background | 131,072 | 25,199 | 47,304 | 25,199 | 47,304 | 327.257 |
| trace.jsonl / measured / probe-agent / pos=24576,count=8192,background | 131,072 | 50,619 | 80,248 | 50,619 | 80,248 | 536.249 |
| trace.jsonl / measured / probe-agent / pos=32768,count=512,sync | 8,192 | 440 | 832 | 440 | 832 | 11.414 |

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-1/trace.jsonl / measured / whole pass: exposed synchronous PLE + joins 519.821 ms / 10708.280 ms; ideal eliminate-all upper bound 5.102%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-1/trace.jsonl / warm / whole pass: exposed synchronous PLE + joins 521.218 ms / 10603.016 ms; ideal eliminate-all upper bound 5.170%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-2/trace.jsonl / measured / whole pass: exposed synchronous PLE + joins 517.788 ms / 10889.589 ms; ideal eliminate-all upper bound 4.992%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-2/trace.jsonl / warm / whole pass: exposed synchronous PLE + joins 523.200 ms / 10588.864 ms; ideal eliminate-all upper bound 5.198%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-text/trace.jsonl / measured / whole pass: exposed synchronous PLE + joins 836.595 ms / 11394.545 ms; ideal eliminate-all upper bound 7.924%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-text/trace.jsonl / warm / whole pass: exposed synchronous PLE + joins 839.516 ms / 10983.054 ms; ideal eliminate-all upper bound 8.276%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-metal/trace.jsonl / measured / whole pass: exposed synchronous PLE + joins 494.488 ms / 11089.924 ms; ideal eliminate-all upper bound 4.667%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-metal/trace.jsonl / warm / whole pass: exposed synchronous PLE + joins 497.564 ms / 10724.366 ms; ideal eliminate-all upper bound 4.865%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-agent/trace.jsonl / measured / whole pass: exposed synchronous PLE + joins 627.131 ms / 23079.182 ms; ideal eliminate-all upper bound 2.793%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-agent/trace.jsonl / warm / whole pass: exposed synchronous PLE + joins 627.317 ms / 21601.399 ms; ideal eliminate-all upper bound 2.991%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-1/trace.jsonl / measured / fresh: exposed synchronous PLE + joins 512.434 ms / 10224.663 ms; ideal eliminate-all upper bound 5.276%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-1/trace.jsonl / measured / append: exposed synchronous PLE + joins 7.387 ms / 483.617 ms; ideal eliminate-all upper bound 1.551%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-2/trace.jsonl / measured / fresh: exposed synchronous PLE + joins 511.063 ms / 10412.920 ms; ideal eliminate-all upper bound 5.161%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-code-2/trace.jsonl / measured / append: exposed synchronous PLE + joins 6.725 ms / 476.669 ms; ideal eliminate-all upper bound 1.431%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-text/trace.jsonl / measured / fresh: exposed synchronous PLE + joins 784.269 ms / 10877.561 ms; ideal eliminate-all upper bound 7.770%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-text/trace.jsonl / measured / append: exposed synchronous PLE + joins 52.326 ms / 516.984 ms; ideal eliminate-all upper bound 11.261%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-metal/trace.jsonl / measured / fresh: exposed synchronous PLE + joins 461.042 ms / 10543.861 ms; ideal eliminate-all upper bound 4.573%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-metal/trace.jsonl / measured / append: exposed synchronous PLE + joins 33.446 ms / 546.063 ms; ideal eliminate-all upper bound 6.525%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-agent/trace.jsonl / measured / fresh: exposed synchronous PLE + joins 615.717 ms / 22544.824 ms; ideal eliminate-all upper bound 2.808%.

/Users/matthijs/Projects/ds4/speed-bench/results/2026-10-09-qwen38-e4/probe-agent/trace.jsonl / measured / append: exposed synchronous PLE + joins 11.414 ms / 534.358 ms; ideal eliminate-all upper bound 2.183%.

| Trace / pass / corpus / stage | 4 KiB touched pages | 4 KiB byte amplification | 16 KiB touched pages | 16 KiB byte amplification |
| --- | --- | --- | --- | --- |
| trace.jsonl / warm / probe-code-1 / pos=0,count=8192,sync | 51,545 | 13.621× | 49,095 | 52.009× |
| trace.jsonl / warm / probe-code-1 / pos=8192,count=8192,background | 30,266 | 13.591× | 28,885 | 52.057× |
| trace.jsonl / warm / probe-code-1 / pos=16384,count=512,sync | 463 | 13.425× | 449 | 52.297× |
| trace.jsonl / measured / probe-code-1 / pos=0,count=8192,sync | 51,545 | 13.621× | 49,095 | 52.009× |
| trace.jsonl / measured / probe-code-1 / pos=8192,count=8192,background | 30,266 | 13.591× | 28,885 | 52.057× |
| trace.jsonl / measured / probe-code-1 / pos=16384,count=512,sync | 463 | 13.425× | 449 | 52.297× |
| trace.jsonl / warm / probe-code-2 / pos=0,count=8192,sync | 51,545 | 13.621× | 49,095 | 52.009× |
| trace.jsonl / warm / probe-code-2 / pos=8192,count=8192,background | 30,266 | 13.591× | 28,885 | 52.057× |
| trace.jsonl / warm / probe-code-2 / pos=16384,count=512,sync | 463 | 13.425× | 449 | 52.297× |
| trace.jsonl / measured / probe-code-2 / pos=0,count=8192,sync | 51,545 | 13.621× | 49,095 | 52.009× |
| trace.jsonl / measured / probe-code-2 / pos=8192,count=8192,background | 30,266 | 13.591× | 28,885 | 52.057× |
| trace.jsonl / measured / probe-code-2 / pos=16384,count=512,sync | 463 | 13.425× | 449 | 52.297× |
| trace.jsonl / warm / probe-text / pos=0,count=8192,sync | 118,769 | 13.591× | 112,858 | 51.991× |
| trace.jsonl / warm / probe-text / pos=8192,count=8192,background | 115,677 | 13.601× | 109,803 | 51.976× |
| trace.jsonl / warm / probe-text / pos=16384,count=512,sync | 7,955 | 13.489× | 7,638 | 51.828× |
| trace.jsonl / measured / probe-text / pos=0,count=8192,sync | 118,769 | 13.591× | 112,858 | 51.991× |
| trace.jsonl / measured / probe-text / pos=8192,count=8192,background | 115,677 | 13.601× | 109,803 | 51.976× |
| trace.jsonl / measured / probe-text / pos=16384,count=512,sync | 7,955 | 13.489× | 7,638 | 51.828× |
| trace.jsonl / warm / probe-metal / pos=0,count=8192,sync | 44,503 | 13.645× | 42,409 | 52.050× |
| trace.jsonl / warm / probe-metal / pos=8192,count=8192,background | 39,932 | 13.608× | 38,118 | 51.981× |
| trace.jsonl / warm / probe-metal / pos=16384,count=512,sync | 4,023 | 13.620× | 3,836 | 51.896× |
| trace.jsonl / measured / probe-metal / pos=0,count=8192,sync | 44,503 | 13.645× | 42,409 | 52.050× |
| trace.jsonl / measured / probe-metal / pos=8192,count=8192,background | 39,932 | 13.608× | 38,118 | 51.981× |
| trace.jsonl / measured / probe-metal / pos=16384,count=512,sync | 4,023 | 13.620× | 3,836 | 51.896× |
| trace.jsonl / warm / probe-agent / pos=0,count=8192,sync | 60,613 | 13.626× | 57,696 | 52.045× |
| trace.jsonl / warm / probe-agent / pos=8192,count=8192,background | 55,592 | 13.606× | 53,037 | 52.033× |
| trace.jsonl / warm / probe-agent / pos=16384,count=8192,background | 26,763 | 13.566× | 25,580 | 52.088× |
| trace.jsonl / warm / probe-agent / pos=24576,count=8192,background | 53,726 | 13.609× | 51,202 | 51.996× |
| trace.jsonl / warm / probe-agent / pos=32768,count=512,sync | 463 | 13.462× | 449 | 52.185× |
| trace.jsonl / measured / probe-agent / pos=0,count=8192,sync | 60,613 | 13.626× | 57,696 | 52.045× |
| trace.jsonl / measured / probe-agent / pos=8192,count=8192,background | 55,592 | 13.606× | 53,037 | 52.033× |
| trace.jsonl / measured / probe-agent / pos=16384,count=8192,background | 26,763 | 13.566× | 25,580 | 52.088× |
| trace.jsonl / measured / probe-agent / pos=24576,count=8192,background | 53,726 | 13.609× | 51,202 | 51.996× |
| trace.jsonl / measured / probe-agent / pos=32768,count=512,sync | 463 | 13.462× | 449 | 52.185× |

| Trace / pass | Interval | Pos / count | Wall ms | Process-wide disk-read bytes delta |
| --- | --- | --- | --- | --- |
| probe-code-1 / warm | stage | 0 / 8192 | 550.156 | 1286602752 |
| probe-code-1 / warm | background | 0 / 8192 | 399.330 | 949075968 |
| probe-code-1 / warm | join | 8192 / 8192 | 0.010 | unavailable |
| probe-code-1 / warm | stage | 8192 / 8192 | 26.428 | 0 |
| probe-code-1 / warm | stage | 16384 / 512 | 11.099 | 14057472 |
| probe-code-1 / measured | stage | 0 / 8192 | 537.762 | 1286602752 |
| probe-code-1 / measured | background | 0 / 8192 | 398.741 | 949075968 |
| probe-code-1 / measured | join | 8192 / 8192 | 0.010 | unavailable |
| probe-code-1 / measured | stage | 8192 / 8192 | 18.492 | 0 |
| probe-code-1 / measured | stage | 16384 / 512 | 9.380 | 14057472 |
| probe-code-2 / warm | stage | 0 / 8192 | 552.605 | 1286602752 |
| probe-code-2 / warm | background | 0 / 8192 | 407.009 | 949075968 |
| probe-code-2 / warm | join | 8192 / 8192 | 0.008 | unavailable |
| probe-code-2 / warm | stage | 8192 / 8192 | 28.095 | 0 |
| probe-code-2 / warm | stage | 16384 / 512 | 11.405 | 14057472 |
| probe-code-2 / measured | stage | 0 / 8192 | 536.387 | 1286602752 |
| probe-code-2 / measured | background | 0 / 8192 | 398.671 | 949075968 |
| probe-code-2 / measured | join | 8192 / 8192 | 0.010 | unavailable |
| probe-code-2 / measured | stage | 8192 / 8192 | 18.362 | 0 |
| probe-code-2 / measured | stage | 16384 / 512 | 8.812 | 14057472 |
| probe-text / warm | stage | 0 / 8192 | 828.141 | 2116501504 |
| probe-text / warm | background | 0 / 8192 | 789.537 | 2093039616 |
| probe-text / warm | join | 8192 / 8192 | 0.011 | unavailable |
| probe-text / warm | stage | 8192 / 8192 | 29.399 | 0 |
| probe-text / warm | stage | 16384 / 512 | 53.117 | 129810432 |
| probe-text / measured | stage | 0 / 8192 | 810.153 | 2116501504 |
| probe-text / measured | background | 0 / 8192 | 801.347 | 2093039616 |
| probe-text / measured | join | 8192 / 8192 | 0.007 | unavailable |
| probe-text / measured | stage | 8192 / 8192 | 19.164 | 0 |
| probe-text / measured | stage | 16384 / 512 | 54.109 | 129810432 |
| probe-metal / warm | stage | 0 / 8192 | 505.562 | 1177305088 |
| probe-metal / warm | background | 0 / 8192 | 404.840 | 970768384 |
| probe-metal / warm | join | 8192 / 8192 | 0.011 | unavailable |
| probe-metal / warm | stage | 8192 / 8192 | 29.690 | 0 |
| probe-metal / warm | stage | 16384 / 512 | 33.982 | 73367552 |
| probe-metal / measured | stage | 0 / 8192 | 486.657 | 1177305088 |
| probe-metal / measured | background | 0 / 8192 | 419.036 | 970768384 |
| probe-metal / measured | join | 8192 / 8192 | 0.015 | unavailable |
| probe-metal / measured | stage | 8192 / 8192 | 19.534 | 0 |
| probe-metal / measured | stage | 16384 / 512 | 35.234 | 73367552 |
| probe-agent / warm | stage | 0 / 8192 | 658.730 | 1552220160 |
| probe-agent / warm | background | 0 / 8192 | 598.721 | 1392361472 |
| probe-agent / warm | join | 8192 / 8192 | 0.010 | unavailable |
| probe-agent / warm | stage | 8192 / 8192 | 27.425 | 0 |
| probe-agent / warm | background | 0 / 8192 | 333.764 | 788561920 |
| probe-agent / warm | join | 16384 / 8192 | 0.010 | unavailable |
| probe-agent / warm | stage | 16384 / 8192 | 19.843 | 0 |
| probe-agent / warm | background | 0 / 8192 | 533.941 | 1335492608 |
| probe-agent / warm | join | 24576 / 8192 | 0.006 | unavailable |
| probe-agent / warm | stage | 24576 / 8192 | 18.906 | 0 |
| probe-agent / warm | stage | 32768 / 512 | 10.861 | 13893632 |
| probe-agent / measured | stage | 0 / 8192 | 641.739 | 1552220160 |
| probe-agent / measured | background | 0 / 8192 | 593.833 | 1392361472 |
| probe-agent / measured | join | 8192 / 8192 | 0.014 | unavailable |
| probe-agent / measured | stage | 8192 / 8192 | 19.503 | 0 |
| probe-agent / measured | background | 0 / 8192 | 334.552 | 788561920 |
| probe-agent / measured | join | 16384 / 8192 | 0.009 | unavailable |
| probe-agent / measured | stage | 16384 / 8192 | 18.486 | 0 |
| probe-agent / measured | background | 0 / 8192 | 543.951 | 1335492608 |
| probe-agent / measured | join | 24576 / 8192 | 0.010 | unavailable |
| probe-agent / measured | stage | 24576 / 8192 | 19.952 | 0 |
| probe-agent / measured | stage | 32768 / 512 | 13.152 | 13893632 |

Simulation policy: 4-way deterministic hashed LRU, 320-byte original BF16 payload, 32 bytes estimated per-slot tags/LRU, 4096-byte header. Namespace uses explicit process generation, model instance and complete table identity; replacement clears the cache.

- Global distinct rows use table identity across processes; per-generation distinct counts are also reported. Cache hits never cross process generations.
- Totals and cache simulations include successful read events only; failed attempts are retained separately.
- Cache results are hypothetical reads avoided, not measured speed gains.
- Reader parts run concurrently; simulation concatenates sorted parts by index, not observed inter-thread order.
- Metadata is an explicit C-layout estimate, not measured allocation or contention.
- Namespaces reset on process/model/table replacement; cache is not process-global.
- Without explicit model_generation, same-file same-pointer same-table ABA reuse is excluded by the single-engine harness lifetime contract, not detectable from rows alone.
- Zero-generation runs provide no ordinary decode or MTP coverage.
- Warm/measured labels infer first/second pos=0 sessions unless explicit read-id labels supplied.
- Page coverage models one fetch per touched page per successful read event; cross-partition/sub-batch coalescing is optimistic, not a measured I/O policy.
- Raw row reads/pread calls are not physical SSD reads; process disk accounting is process-wide, includes other I/O and page granularity, and overlapping intervals must not be summed.
- Mapped weights were warmed; PLE reads use the existing F_NOCACHE path. No system cache clearing was performed; no controlled cold SSD versus warm filesystem-cache claim.
- Measured wall denominators reconstruct tokens/tps from rounded CSV rates; warm whole-pass wall uses stderr timer.
