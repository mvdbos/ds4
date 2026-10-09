# Offline E4 row attribution

Requests: 540,672; baseline row calls: 270,208; boundary duplicate row calls: 0; distinct requested rows: 68,957; distinct actually read rows: 68,957.

| Budget MiB | Estimated total MiB | Slots | Hypothetical hits / reads avoided | Misses | Evictions |
| --- | --- | --- | --- | --- | --- |
| 0 | 0.0000 | 0 | 0 | 270,208 | 0 |
| 64 | 63.9991 | 190,636 | 197,761 | 72,447 | 4,437 |
| 256 | 255.9996 | 762,588 | 201,195 | 69,013 | 68 |
| 512 | 511.9994 | 1,525,188 | 201,251 | 68,957 | 0 |

| Trace / pass / corpus / stage | Requests | Unique requested | Baseline row calls | Unique read | Reused from earlier read events | Read service ms |
| --- | --- | --- | --- | --- | --- | --- |
| trace.jsonl / warm / probe-code-1 / pos=0,count=8192,sync | 131,072 | 48,510 | 77,296 | 48,510 | 28,786 | 511.739 |
| trace.jsonl / warm / probe-code-1 / pos=8192,count=8192,background | 131,072 | 28,480 | 56,968 | 28,480 | 36,521 | 391.311 |
| trace.jsonl / warm / probe-code-1 / pos=16384,count=512,sync | 8,192 | 440 | 840 | 440 | 840 | 9.469 |
| trace.jsonl / measured / probe-code-1 / pos=0,count=8192,sync | 131,072 | 48,510 | 77,296 | 48,510 | 77,296 | 512.424 |
| trace.jsonl / measured / probe-code-1 / pos=8192,count=8192,background | 131,072 | 28,480 | 56,968 | 28,480 | 56,968 | 391.391 |
| trace.jsonl / measured / probe-code-1 / pos=16384,count=512,sync | 8,192 | 440 | 840 | 440 | 840 | 7.387 |

Simulation policy: 4-way deterministic hashed LRU, 320-byte original BF16 payload, 32 bytes estimated per-slot tags/LRU, 4096-byte header. Namespace uses explicit process generation, model instance and complete table identity; replacement clears the cache.

- Totals and cache simulations include successful read events only; failed attempts are retained separately.
- Cache results are hypothetical reads avoided, not measured speed gains.
- Reader parts run concurrently; simulation concatenates sorted parts by index, not observed inter-thread order.
- Metadata is an explicit C-layout estimate, not measured allocation or contention.
- Namespaces reset on process/model/table replacement; cache is not process-global.
- Without explicit model_generation, same-file same-pointer same-table ABA reuse is excluded by the single-engine harness lifetime contract, not detectable from rows alone.
- Zero-generation runs provide no ordinary decode or MTP coverage.
- Warm/measured labels infer first/second pos=0 sessions unless explicit read-id labels supplied.
- Raw row reads/pread calls are not physical SSD reads; filesystem cache state is not established.
