# E4 PLE reader, identity and lifetime audit

Audited 9 October 2026 against `257e18c80624abdf2d672ffec881f558dd35f509`, including baseline #1154 and retained PR #1198. Read `AGENT.md`, `docs/QWEN38_PREFILL_EXECUTION.md` and E4 in `docs/QWEN38_PREFILL_OPTIMIZATION_PLAN.md`. No production-source edits, model/server/GPU runs, branch changes or upstream synchronization. CPU-only `make test-qwen4-ngrams test-engram` passed. Existing working-tree changes remained unchanged.

## Diagnostic insertion points

| Source location | Measurement |
| --- | --- |
| `ds4.c:57424–57432`, `qwen4_ngram_read` | Logical row requests, rejected IDs/counts, request identity and role: synchronous staging, background prefetch, ordinary/MTP batch. |
| `ds4.c:57449`, after sorting | Exact distinct rows per 4096-row block, adjacent duplicates, equal-row runs split at reader boundaries. |
| `ds4.c:57397–57405`, reader partition | Copied duplicate outputs versus actual row-reader calls, partition elapsed time/errors. |
| `ds4.c:57359–57365`, around `pread` | Attempted calls, requested bytes, positive returned bytes, EINTR/partial-read/EOF/error counts and service time. Preserve errno before diagnostics. |
| `ds4.c:57367–57374`, BF16 conversion | Conversion/validation time, successful finite rows versus EDOM. Cache insertion must follow full validation. |
| `ds4.c:58682–58699`, worker | Worker service time plus hash/read/convert totals. |
| `ds4.c:58711–58724` | Embedding/HC tiling, positioning and initial transfers. |
| `ds4.c:58725–58744` | PLE hashing/history advancement separately from synchronous reads. |
| `ds4.c:58745` | PLE GPU upload duration. |
| `ds4.c:75385`, `75395` | Thread launch and consumer join durations, separately. |

Use per-partition counters in `qwen4_ngram_batch`, reduced after `dispatch_apply_f`/joins. Non-atomic global counters race; session-thread TLS does not automatically propagate to dispatch workers. Aggregate outside hot loops, avoiding per-row logging. Cache hit/miss definitions must distinguish logical requests, duplicate output copies, row-reader lookups and successful fills; concurrent misses can produce more fills than distinct misses.

The existing reader sorts at most 4096 IDs and uses up to 16 readers. Deduplication applies within each partition, not across partitions, 4096-row blocks, 256-token PLE batches, chunks or turns. For successful blocks, actual row-read count equals distinct-row count plus the reader boundaries splitting identical-row runs. An all-identical 4096-row block performs 16 row reads on macOS, not one. Persistent cross-batch caching would be new work; sorting and existing deduplication are baseline.

Summing block uniques does not yield full-chunk uniqueness. An 8192-token Qwen chunk has 131072 logical row requests across 32 PLE batches; use a bounded temporary set or offline trace analysis to deduplicate the entire chunk. Label per-block and whole-chunk counts separately.

## File reads versus physical I/O

`pread` calls, requested bytes and returned bytes are application/file-read accounting, not physical SSD operations or bytes. `F_NOCACHE` and disabled read-ahead do not prove one physical operation per call. Filesystem/device caching, block granularity, alignment and aggregation can change physical work.

Use field names `pread_calls`, `pread_requested_bytes`, `pread_returned_bytes` and `distinct_file_pages`. Report physical I/O as unmeasured until independently observed through an OS/device trace. Host-wide device counters include checkpoints and other processes; attribution requires an isolated interval or trace correlation. Do not infer physical bytes from returned bytes.

The existing `join_ms` measures the exposed end-of-chunk join and excludes the initial synchronous stage. The first chunk stages synchronously even with `inputs_staged=true`; the next-chunk prefetch launches only after that stage. Every separate sync request, including a short append/return suffix, starts with a synchronous chunk. `read_ms` is worker service overlapping GPU work. Neither summed worker service nor all host staging is removable cache overhead.

## Identity and ownership

`model_unmap_qwen_ngrams` (`ds4.c:2798–2848`) validates original BF16 shape, trailing page-aligned placement, and reopened descriptor identity against the main descriptor using device, inode and file size. macOS configures uncached, non-read-ahead reads.

A cache should belong to a model instance with a fresh generation on every open. Table offset/type/dimensions must be part of its identity. Descriptor numbers and model pointers alone are unsafe namespaces because both can be reused. `model_close` (`ds4.c:2630–2640`) closes the row descriptor and frees tensor metadata; cache teardown must occur before owner destruction and after readers finish.

Existing prefetch state is stack-owned for one sync call. Tokens/model pointers are borrowed until join; output and copied PLE history are private. The session still advances live history when consuming prefetched rows. `ds4.c:75395` joins on success and GPU failure before callback/durable-frontier exposure, and buffer free occurs at `75422`. Cancellation is checked between chunks after the prior worker has joined; there is no mid-read cancellation. Failed background reads leave `prefetch_ready=false`, causing synchronous retry next chunk. Preserve these boundaries.

A model-owned cache is shared by sessions and all partition readers, so concurrency matters even with server batching off. A simple initial design copies a hit's raw bytes into the existing stack buffer under its set lock, unlocks before conversion, and unlocks before miss `pread`. After a fully validated miss, insert under lock. Concurrent duplicate misses are acceptable initially and measurable. In-flight reservations introduce extra failure/wait/teardown complexity and should require evidence.

## Failure hazards

Current reads reject invalid IDs, bad type/width, nonfinite BF16, EOF and read errors. They retry EINTR and complete positive short reads. Failed reads can partially write output, which callers must continue treating as invalid.

A warmed cache can hide in-place mutation or truncation. `tests/test_qwen4_ngrams.c` intentionally writes NaN into the same inode, repairs it, then truncates it. Preserve those EDOM/EIO tests or supply an explicit tested invalidation mechanism. Batch-boundary `fstat` comparison of size and nanosecond mtime/ctime can clear after observed mutation, but cannot prove safety under concurrent file modification. An immutable-artifact contract and explicit generation reset remain necessary. Device/inode/size alone misses same-size content changes.

Insert only after the entire row validates; failed/partial rows must never become valid hits. Failure-injection tests must force a miss or invalidate first, or warmed entries can accidentally bypass the intended failure.

Cache contents are derived immutable table data, so they need not be serialized or rewound with MTP/session state. Existing PLE history and snapshots must still advance/roll back normally. A rollback can retain raw-cache rows without semantic state drift.

## Memory bounds

Qwen uses 16 heads ×160 BF16 values: 320 bytes per raw row. An 8192-token chunk requests at most 131072 distinct rows: 40 MiB raw. Existing next-chunk FP32 staging is 80 MiB and remains separate from cache memory.

| Total budget | Raw-only ceiling | Illustrative 352-byte slots, rounded to 8-way sets |
| --- | ---: | ---: |
| 64 MiB | 209715 rows | 190648 rows |
| 256 MiB | 838860 rows | 762600 rows |
| 512 MiB | 1677721 rows | 1525200 rows |

The 352-byte estimate allows 320 raw bytes plus 32 bytes per slot for tags, replacement metadata and amortized set bookkeeping. Fixed tables, mutex allocation, allocator overhead and diagnostics still must fit inside the total, reducing capacity. Measure `sizeof` and every allocation before claiming exact capacities. Mini-model rows have smaller width; identity/layout must handle that explicitly.

512 MiB raw-only coverage is roughly 0.52% of the reported 95.37 GiB table. Locality must justify the cache. A first-use cache cannot eliminate cold misses but can remove duplicate/revisit reads. Lookup/copy/conversion/contention and memory-pressure costs remain. Raw hits still require BF16-to-FP32 conversion.

320-byte rows do not divide 4 KiB or 16 KiB pages. With a page-aligned table, 6.25% of rows cross 4 KiB boundaries and 1.5625% cross 16 KiB boundaries. Reading one page per isolated row represents 12.8× or 51.2× user-byte amplification before crossing rows. Measure neighboring-miss density before coalescing. A coalesced implementation must not insert unrequested neighboring rows without validating them or defer their validation safely until first use.

## Meaningful gates

1. Extend CPU fixtures with all-identical rows, equal runs across reader boundaries, duplicates across 4096 boundaries, collision/eviction, zero/small budgets, two generations with equal row IDs/different contents, descriptor reuse, mini-width rows, invalid/nonfinite/truncated rows after warming, injected EINTR/partial reads, failed-fill retry and allocation-failure fallback.
2. Force concurrent readers into one cache set and verify exact output and bounded allocations. Evict while another reader consumes a copied hit. If shrink exists, test shrink during readers and confirm no use-after-free/deadlock. Instrumentation totals should remain internally consistent under retries/errors.
3. Retain existing CPU tests. The Linux thread-exhaustion cases in `test_qwen4_ngrams` are not exercised by the macOS run.
4. Root-scheduled model gates: `test_qwen4_ple_prefetch` for exact callback/frontier/next-decode across rollback, cancellation, failed background reads and thread fallback; `test_qwen4_ngram_state` for failure invalidation, MTP rollback and recovery. Extend cache-enabled cases to prove both hits and forced misses occurred.
5. Compare full checkpoint/state and full vocabulary rows with cache off/on, repeated/different corpora and A→B→A restore. Keep warmed paired performance separate from synchronized attribution. Test production opportunistic MTP without changing its acceptance policy.
6. Demonstrate memory plateau at budget during a soak, recording hit/miss/eviction counts, synchronous PLE exposure, joins and memory pressure.

## V4.1 collateral distinction

`ds4_engram.c` is the separate V4.1 reader: 264-byte E4M3/E8M0 rows, not Qwen's 320-byte BF16. It has analogous bounded sorting and partitioned deduplication; `ds4_engram_table_open` validates file range and graph binding additionally compares device/inode with model.fd (`ds4.c:40349`). Its lifecycle is useful collateral context, but instrumenting/changing it alone does not measure Qwen E4. Keep its encoding, public API, streaming and backend behavior intact.

## Independent diagnostic-v1 instrumentation review

Reviewed `diagnostics/prepare_e4_probe.py`, `diagnostics/e4_hooks.h`, generated `diagnostics/build-v1/ds4_e4.c`, and the synthetic trace verifier. The generated source diff is limited to wrappers/accounting around the targeted reader, partition, worker, staging and join paths. Original row ordering, BF16 conversion, output scattering, read validation, fallback and join semantics remain intact. Production source and generated source hashes match the build-v1 manifest. Generator/hooks were updated concurrently after the initial review and no longer match that older manifest; the limits below describe frozen build-v1 unless separately qualified. The generated synthetic trace verifier passed all 17 reads, including exact per-partition accounting, validation failures without syscalls, nonfinite data and the 319-byte short read followed by EOF.

### Correct accounting and classification

- Partition wrapper explicitly installs `&batch.diag_stats[part]` into that worker's TLS and restores the prior pointer. Stats are exclusively written by their partition and reduced by the requesting thread after dispatch/join. TLS for the outer `e4_current_read` need not propagate: only the owner performs the reduction. Serial count<2 reads accumulate in `r.serial`. These mechanisms are structurally correct.
- `e4_pread` saves errno immediately after the actual syscall, counts requested and positive returned bytes separately, and restores errno after clock/accounting. Zero return is not recorded as a negative syscall error; the original row reader still turns EOF into EIO. The synthetic last-row failure records two calls, 321 requested bytes, 319 returned bytes and no negative syscall return, correctly.
- Service is captured by the requesting thread before dispatch. Synchronous stage reads are `stage_sync`; worker reads are `background`; other ordinary/MTP/reference calls are `other`. Explicit `prefetched` on stage events distinguishes actual prefetched data from caller-staged inputs. First chunks are correctly synchronous despite `inputs_staged=true`.
- Input row IDs are logged in original order; partition begin/end apply to sorted blocks with the supplied off. Successful per-partition row_calls match the distinct IDs in that partition. Sum of pread_ns is parallel worker service, not elapsed wall time, and must not be subtracted from span wall time.

### Actionable measurement limits

1. **Logging cost undercount:** `emit_ns` is computed before final `fprintf`, `fflush` and mutex unlock. It includes waiting for the log lock and most serialization but omits the final write/flush/tail. Full logging cost needs a separate completed-emission accumulator or sidecar/summary, measured after flush/unlock. Do not claim `emit_ns` is all trace overhead.
2. **Nested logging biases host attribution:** stage and background wall spans include every nested row-read event's formatting, fstat, lock wait and flush. `nested_read_wall_ns` excludes those emit operations. Their difference includes logging as well as hashing/embedding/transfers. Neither yields pure synchronous PLE cost without separately accounting for emission. Worker `read_sec` also includes nested read-event logging but excludes the final background-span event emitted by its wrapper. Join waits for that final emission as part of worker termination.
3. **Existing join trace is contaminated:** the new join clocks correctly end immediately after pthread_join, but the original `DS4_QWEN4_PLE_PREFETCH_TRACE` join_ms is computed after the new join-span logging. Use the E4 begin/end pair for diagnostic consumer wait; do not use the old join_ms from this build as an unchanged measurement.
4. **No-trace path has added work:** the copied binary still executes wrappers, TLS tests and pthread_once checks, zero-initializes 16 stats records (1024 extra bytes) per qwen4 batch, and always takes two new join clocks even when DS4_E4_TRACE is absent. The no-trace diagnostic path is not the original source timing path. Use the original source binary for acceptance or demonstrate an A/A overhead bound before relying on diagnostic no-trace timing.
5. **Process I/O is not PLE physical I/O:** `process_diskio_bytesread_*` correctly names process-wide OS accounting. Background spans overlap GPU/model mapped accesses; stage spans include embedding reads. File attribution and actual device operations are absent. Keep these deltas contextual and separate from exact PLE pread accounting. Never sum overlapping process deltas or label them physical PLE bytes.
6. **Minor errno hygiene:** `e4_collect_partitions` may change errno through failed realloc on an otherwise successful read. The wrapper later preserves this changed success errno. Failed row outcomes are restored from batch.error and still propagate correctly. Preserve errno within this helper if exact success-path errno behavior is desired; successful-call errno is otherwise not an API result.
7. **Trace schema caveats:** rows_valid means the input envelope is safe to traverse/log, not that each ID is in table range. EINVAL out-of-range IDs can have rows_valid=1. Rename or document before consumers treat it as row validation. IDs/model pointers are process-local; the trace path and source manifest must identify the run. fopen("w") overwrites an existing trace, so each run needs a fresh path. Trace I/O failures are not checked; parsing/completeness gates should reject missing/truncated evidence.

These are diagnostic interpretation issues, not evidence of changed model arithmetic or reader error results. No GPU/model test was run by the audit agent. Root owns all inference windows.

## Isolated raw-cache candidate: frozen v2

Root-authorized attribution supported a prototype: the first synchronous 8192-token code chunk had 77296 baseline row calls but 48510 unique rows, about 512 ms nested read wall within roughly 10.2 s fresh 16K prefill. The full warm/measured trace had 540672 logical requests, 270208 existing row calls and 68957 unique rows. These are contextual diagnostic counts/times, not a qualified cache speed result. Root retains all model/GPU measurements.

Source generator `cache/prepare_cache.py` and implementation `cache/raw_cache.h` create an isolated `cache/build-v2/ds4_cache.c` from the unchanged production ds4.c. Frozen candidate SHA256 is `aab96f204478b32cef3cb4c39d4cbf9e9f692e1cb3c512cf49071b1ba6107419`; its `cache.patch` is reviewable without applying it. `source-manifest.json` pins original source, candidate, generator/header and warmed benchmark object. The compiled candidate object is `cache/build-v2/ds4_cache.o`, and its warmed benchmark binary is `cache/build-v2/ds4-bench-cache`. No production source or release binary was changed.

The cache is per-model, 4-way hashed LRU with 64 striped mutexes. Hits copy original raw bytes under a stripe lock into the reader's existing stack buffer. Misses release the stripe before pread, run the original common BF16 conversion/finite checks, then insert only after full successful validation. Competing misses may redundantly read the same row; no in-flight reservation protocol is introduced. Model close destroys the cache before descriptor/tensor teardown, retaining the original requirement that session/partition readers have finished.

One page-rounded anonymous mapping contains cache header, stripes/locks, tags, replacement metadata and raw rows. Budget calculation also charges the added model-owner pointer and shared generation counter (16 bytes on this host; conservatively charged per model) before rounding down. Payload pages are lazy and total mapping allocation is fixed. For the 64 MiB configuration on this host, accounted allocation is 67092496 bytes, mapping 67092480, header 7384, each 4-way set 1376, and capacity 195012 rows. These are actual compiled-layout values, replacing the earlier illustrative layout estimates. Resident-page growth still needs a root-scheduled model soak.

Startup-only experimental configuration:

- `DS4_E4_CACHE_MIB=0|64|256|512`; absent/0 disables allocation. Failed cache mmap or mutex setup falls back to the original reader.
- `DS4_E4_CACHE_STATS=1` prints aggregate counts/allocation only during model close, outside the measured prefill interval. Counters are maintained under existing stripe/identity locks.
- `DS4_E4_CACHE_CLEAR_ON_SESSION_FREE=1` advances the epoch when the disposable warmup session is freed, providing a first-use cache arm after pipeline/weight warmup. Default retains rows across sessions. Cache remains available across sync calls and a 512-token append within one session.

Each open receives a fresh model generation. Every nonempty, validated qwen4_ngram_read call checks fd/device/inode/size/mtime/ctime and table offset/rows/width/type once, under the identity mutex. Observed changes update identity and atomically advance epoch; existing slots become inaccessible without a bulk clear. Fills that finish after their observed epoch changes are rejected. Explicit clears use the same epoch mechanism and are safe against immutable-table readers. These are batch-boundary checks, not an atomic transaction with pread: concurrent external file writes remain outside the immutable-during-request contract.

CPU-only gates all passed against this frozen source:

| Gate | Evidence |
| --- | --- |
| Compile/link | Candidate warmed benchmark, legacy CPU fixture and targeted CPU fixture compiled without reported warnings/errors. |
| Existing fixture, startup configurations 0/64/256/512 | Exact output, original malformed file/type/alignment failures, warmed NaN rejection, repair/retry and warmed truncation rejection. Generated fixture explicitly asserts cache activation, hits, at least three mutation invalidations, and budget accounting when enabled. |
| Targeted cache fixture | Forced same-set collisions/LRU eviction; duplicate rows across partitions/4096 boundaries; eight concurrent readers plus clear thread; deterministic stale-fill rejection; hot NaN never installed; INT_MAX descriptor failure; truncation/recovery; model generations; different-inode dup2 into the same descriptor number; close/reopen; mini-width exact bytes. |
| Separate syscall/fault fixture | Direct counters prove a warmed hit performs zero pread calls. EINTR and positive short reads complete with exact bytes. Failed EIO fill is not cached and retries successfully. Anonymous mmap failure leaves a functioning uncached model. CPU session-free clear increments epoch and forces the next miss. |
| ThreadSanitizer | Targeted fixture passed with `TSAN_OPTIONS=halt_on_error=1`, exit 0 and empty stderr. Cache/fixture source instrumented; existing collateral object files were not instrumented. |
| Independent review | Diagnostic agent inspected layout, generation/identity, stripe ownership, common conversion, mutable fixture behavior and frozen source; independently ran legacy0/64 and targeted tests with no blocking findings. |

`cache/build-v2/cpu-evidence.json` retains commands, statuses and source/object/binary hashes. Logs are `legacy-{0,64,256,512}.{stdout,stderr}`, `targeted.{stdout,stderr}`, `faults.{stdout,stderr}`, and `targeted-tsan.{stdout,stderr}` in that directory. The additional fault fixture is `test_cache_faults.c` and does not modify the frozen candidate.

Remaining qualification belongs to root: full vocabulary/state equality, native callback/prefetch failure/cancellation and MTP recovery using actual candidate source; independent corpora and first-use versus retained-warm conditions; original-source control versus cache candidate warmed paired timings; measured memory plateau and decode/agent collateral. Page coalescing is intentionally absent from this prototype because attribution showed high byte amplification for sparse pages. No performance retention or production integration is claimed by this audit.
