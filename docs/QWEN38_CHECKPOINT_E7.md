# E7: checkpoint placement for long Qwen agent histories

Target: M5 Max 128 GiB, resident Qwen3.8 Flash Next Q4, native context 262144,
prefill chunk 8192, one session, opportunistic/non-exact MTP and requested
continued interval 10000 (effective 10240). User-authored
[DS4 #1154](https://github.com/antirez/ds4/pull/1154) and
[Q4 register reuse #1198](https://github.com/antirez/ds4/pull/1198) are baseline.

**KEEP: published in [PR #1200](https://github.com/antirez/ds4/pull/1200) and
imported into `local-changes` with recorded PR provenance.** Final local and
standalone upstream builds, portable store/frontend tests, CPU compilation,
strengthened model oracles and managed recovery gates passed.
The candidate saves an already reached complete text Responses prompt before
new sampled reasoning can make its visible checkpoint key differ from replay.
It preserves exact tokens, payload format, prompt rendering, periodic schedule,
prefill geometry and MTP policy. No state is manufactured by truncating or
rewinding a recurrent frontier.

## Failure reproduced

The short E1 fixture recovered16K anchors with return suffixes below 1K. It did
not establish long-history continued-save coverage. A new isolated four-request
A-initial → long A append → B → A-return fixture began the long append at the
actual sampled frontier 17162: offset778 modulo2048. No full8192 chunk can land
on a multiple of10240 from that offset. Increasing the interval to20480 or30720
cannot fix that congruence; their greatest common divisor with8192 still
requires2048 alignment. No redundant interval arms were run after this proof.

The original engine made zero continued saves. A reached73456 input tokens,
but A-return recovered only 16384 and evaluated57127 tokens in38.240 seconds.
There were no capacity evictions under the256000MiB budget. This is a placement
and key-prefix miss, distinct from the earlier1GiB capacity-churn fixture.

Inspection of actual stored/incoming key bytes found an outgoing sampled
reasoning span diverging from the replayed Responses-visible history. Exact
prefix matching correctly rejected that file. Saving the completed incoming
prompt provides a reusable prefix in this tested Responses protocol.

## Candidate policy and costs

Only complete text-only Qwen Responses prompts on Metal are eligible. A supplementary
save needs at least one prefill chunk of new work beyond the incoming cached
frontier or a cold anchor successfully saved by this request. A periodic count
from another branch does not count as coverage. The policy admits no ordinary
checkpoint eviction: supplements leave first, with at most two published files
and published bytes bounded by min(cache budget/8,16GiB) after successful
publication. Known oversized or ineligible files skip before GPU state staging/readback.
Inventory errors skip saving; incompatible same-name files are
preserved; compatible ordinary files are not rewritten. Existing atomic file
publication is reused. Pruning several old files is not a transactional group;
an I/O failure after one deletion cannot restore that old file.

The final release was tested in one original/release/release/original block,
with independent empty test caches and the same initial/user inputs. Each arm
retained its own sampled output history:

| Client wall / work | Original mean | Release mean |
| --- | ---: | ---: |
| Complete four-request workflow, including saves |99.664s|62.872s|
| A-return |38.404s|0.976s|
| Return cached tokens |16384|73454–73456|
| Return evaluated suffix |57120–57124|48–51|
| Long append wall, including saves |37.120s|37.719s|
| Logical checkpoint write estimate |5.579GiB|6.575GiB|

The complete workflow reduced wall by 36.92%. One balanced block gives no
confidence interval or identical generated-history claim. It is a replay-work
saving, not a raw prefill-kernel speedup. Mean new published file bytes increased
by 1,068,813,966.5 (+17.84%) for this workflow; logical write estimates come from
rounded save logs and are not physical SSD-device counters. Mean logged save
clock increased 883.25→1570.45ms and excludes GPU staging/readback; client walls
include that cost. The extra full-state writes are the policy's material
tradeoff. Initial request times differed by 1.12% in this small block, although
those requests are below the new-save gap threshold. No causal first-use
regression is inferred from that two-run-per-arm difference.

The earlier single prototype pair (98.045→62.454s) is separate evidence and is
not pooled with this release block. All runs had no capacity evictions and used
the same unchanged inference engine/shader. Sources, complete client timings,
cache decisions, per-request save lines and exact file inventories are retained
in [release ABBA analysis](../speed-bench/results/2026-10-09-qwen38-e7/analysis/release-abba.md).

## Correctness and recovery evidence

- Actual full serialized payload and all 248320 finite vocabulary floats match
  before/after save and after restore, at16K and128K frontiers after 32 sampled
  MTP tokens. Matched appends 1, 8 and 8192 plus the next ordinary decode all match
  the uninterrupted reference byte for byte. One active session at a time.
  The checked-in strengthened regression additionally compares the complete
  restored payload immediately before any append; its final local16K/append8
  gate and standalone upstream128K/append8192 gate both passed.
- Portable fixture exercises the actual candidate store with small mock
  payloads: namespace collisions, ordinary preservation/promotion, two-file
  and byte bounds, old reason-code compatibility, and injected inventory,
  staging, writing, rename and prune failures. This is storage coverage rather
  than a model numerical oracle.
- Fresh managed processes reuse the actual prompt tail and restore tool-map
  IDs after restart. A branch after the tail reuses73456 tokens; an edit before
  the tail correctly falls back to 16384 and never selects a key beyond the
  incoming byte-prefix divergence.
- Cancellation and partial-publication gates passed. Cancelled prefill
  intentionally discards its loaded file in the existing server; retry must
  prove fallback to an intact older anchor. Partial assistant output is never
  retained in the retry fixture. Decode retry recovered 73456 tokens and ended
  at its intended 512-token cap; a strict fixture assertion was corrected by
  independent offline revalidation of retained trace/events, preserving the
  original failed summary. No model rerun or retry timing was invented. A
  copied truncated payload plus temporary file fell back to an intact anchor.

The real payload oracle uses a synthetic visible key/trailer; separate managed
API tests establish renderer and tool-map eligibility. Sampled API tests do not
prove generated-token or distribution equality. No multi-hour real agent soak,
physical SSD-I/O attribution or external CUDA/distributed hardware run is
claimed.

## Standalone upstream scope

The clean policy-only patch also built and passed the actual-store fixture and
upstream frontend tests againstfc80bd. A pure-text15K→71K→B→A Responses sequence
passed. Its first return selected an ordinary outgoing checkpoint; a separate
fresh process with only a cloned new supplementary checkpoint then recovered
71340 tokens in 0.892 s, proving that the new file is loadable/reusable upstream.
No production KV files were copied or edited. These are eligibility smokes,
not a balanced upstream throughput estimate.

The local tool-ID gates depend on existing local Qwen tool-history/EOS/parent
fixes. The standalone patch does not bundle them and cannot use those local
results to claim equivalent upstream tool-map coverage.

## Reproduction and provenance

Evidence, source pins, commands, observed decisions and test-owned KV snapshots:
[ignored E7 evidence directory](../speed-bench/results/2026-10-09-qwen38-e7/).
The numerical runner is `near-tail/run_oracle.py`; managed recovery runner is
`near-tail/qualify_managed.py`. Both require root-owned exclusive execution.
Use the PID-backed managed scripts and isolated KV/run/log directories. Never
run a second model process or use the production cache for these fixtures.

The release has no experimental activation switch. The standalone PR commit is
`d18057e96b0fc6a7092979d845d3d6e5a0c8f6c7`, based on fc80bd. Its sole import is
`cbf386ccf6d2b2235235015e8acc7e1ff39d147f` in `local-changes`, using
`cherry-pick -x`. Build/ignore-file conflicts preserved existing local entries.
Every added/removed line in all seven PR files matches the import; both tests
are byte-identical, and all three production files match the qualified local
release manifests. Existing local history fixes and upstream-only commits
were not bundled or synchronized.

Post-import default build, actual-store regression, public model-test build and
`ds4_test --server` passed. The normal managed Qwen server is restored with
native 262144 context, 32768 output ceiling, 256000MiB KV, continued 10000,
vision configured, batching off and non-exact MTP. `/v1/models` returned HTTP 200,
PID 84459. No production cache was removed or copied.

Large temporary experimental state dumps/cache files were retired after the
completed comparisons. Sources, numerical pass logs, request/response traces,
source pins, file inventories and checkpoint envelopes/visible keys remain;
the public16K full payloads are retained for direct offline review. See
`retired-model-state-inventory.json`. Recreate a value gate before repeating
cloned-cache qualification. This restored approximately 190 GiB of physical
free disk space; the inventory's 257.9 GiB logical count includes shared clones.
