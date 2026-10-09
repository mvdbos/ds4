# Offline E4 row attribution

Requests: 31,074; baseline row calls: 9,476; boundary duplicate row calls: 3,696; distinct requested rows: 2,000; distinct actually read rows: 2,000.

| Budget MiB | Estimated total MiB | Slots | Hypothetical hits / reads avoided | Misses | Evictions |
| --- | --- | --- | --- | --- | --- |
| 0 | 0.0000 | 0 | 0 | 9,476 | 0 |
| 64 | 63.9991 | 190,636 | 7,476 | 2,000 | 0 |
| 256 | 255.9996 | 762,588 | 7,476 | 2,000 | 0 |
| 512 | 511.9994 | 1,525,188 | 7,476 | 2,000 | 0 |

| Trace / pass / corpus / stage | Requests | Unique requested | Baseline row calls | Unique read | Reused from earlier read events | Read service ms |
| --- | --- | --- | --- | --- | --- | --- |
| synthetic.jsonl / unknown / build-v1 / other | 31,074 | 2,000 | 9,476 | 2,000 | 5,636 | 15.746 |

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

Excluded failed read events: 7; inspect JSON before drawing workload conclusions.
