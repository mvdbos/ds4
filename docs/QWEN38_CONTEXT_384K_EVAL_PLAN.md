# Qwen3.8 Flash Next: 384K context evaluation plan

[Back to Qwen3.8 Flash Next](QWEN38_FLASH_NEXT.md)

Question: can the local Q4 server move from the native 262,144-token context
to 393,216 (384K) without an unacceptable quality loss?

Going past native context requires static YaRN (`DS4_QWEN4_YARN_FACTOR`,
see `qwen4_rope_configure` in `ds4.c`). Static means the rescaled RoPE
frequencies and mscale apply to every position, so it can change short and
mid-length prompts as well as the new 256K–384K range. The plan measures both:

1. **Quality cost at lengths in daily use (≤ 256K)**: does YaRN make the model
   worse at what it already does?
2. **Quality and recall beyond 256K**: is the extra range usable?

No published long-context numbers exist for Qwen3.8 Flash Next. The model card
gives only the recipe: factor 2 for about 512K, factor 4 for 1M, enable only
when needed. The local results below are the only evidence there will be.

## Factors that limit the risk

- Only the 12 QSA layers and the MTP layer use RoPE, on 64 of 256 head
  dimensions. The 36 Gated DeltaNet layers carry no positions.
- Quant recipe (`gguf-tools/qwen4_pack.py`):
  - Routed experts: Q4_K gate/up.
  - QSA, the QSA indexer, DeltaNet, the shared expert and the output: Q8_0.
  - Embeddings and control tensors: BF16.
  - KV cache: f16 K/V. Indexer keys: f32.

  The long-range path is therefore near full precision. Tests still need to
  confirm that YaRN plus expert quantization does not compound.

## Arms

| Arm | `DS4_CTX` | `DS4_QWEN4_YARN_FACTOR` | Purpose |
| --- | ---: | --- | --- |
| A | 262144 | unset | Current production baseline |
| B | 393216 | 1.5 | Candidate (minimum factor for 384K) |
| C | 524288 | 2.0 | Optional: the model card's 512K recipe, for comparison |

Every arm uses the same Q4 GGUF and the same binary, with greedy decoding
(`temperature=0`), `--nothink` / no-thinking templates and MTP off. Before each
run, confirm the YaRN arm is active from the startup line
`ds4: Qwen3.8 YaRN factor ...`. Arm A must not print it.

## Prerequisites

- Stop the production server first. A second resident copy (about 70 GiB) does
  not fit in 128 GB alongside it.

  ```sh
  ds4-stop
  ```

- Use a separate KV directory so evaluation checkpoints do not evict
  production ones. Keep `DS4_KV_DIR=$HOME/.cache/ds4-q38fn-eval-kv` for every
  server run below, and delete the directory afterwards.
- Write results to `$OUT=$HOME/.cache/ds4-yarn-eval/<date>/`. Record the
  commit (`git rev-parse HEAD`) and the GGUF size/mtime in `$OUT/README`.
- New helpers to write (both small, stdlib Python, run with `python3 -I`):
  - `gguf-tools/quality-testing/make_padded_manifest.py`: builds the
    position-shifted manifests for phase 2.
  - `gguf-tools/quality-testing/needle_recall.py`: builds the haystacks,
    queries the server and grades the answers for phase 3.

## Phase 1: quality cost at existing lengths

Teacher-forced NLL and top-token agreement against Alibaba's official
continuations, with no generation involved. This is the most sensitive test
for "YaRN hurts short text".

```sh
SO=gguf-tools/quality-testing/score_official
M=gguf/Qwen3.8-Flash-Next-Q4.gguf
D=gguf-tools/quality-testing/data

# Arm A
$SO $M $D/qwen38-flash-alibaba-100/manifest.tsv  $OUT/p1-short-A.tsv 4096
$SO $M $D/qwen38-flash-alibaba-long/manifest.tsv $OUT/p1-long-A.tsv 32768

# Arm B (and C with 2.0)
DS4_QWEN4_YARN_FACTOR=1.5 $SO $M $D/qwen38-flash-alibaba-100/manifest.tsv  $OUT/p1-short-B.tsv 4096
DS4_QWEN4_YARN_FACTOR=1.5 $SO $M $D/qwen38-flash-alibaba-long/manifest.tsv $OUT/p1-long-B.tsv 32768

python3 -I gguf-tools/quality-testing/compare_scores.py $OUT/p1-short-A.tsv $OUT/p1-short-B.tsv
python3 -I gguf-tools/quality-testing/compare_scores.py $OUT/p1-long-A.tsv  $OUT/p1-long-B.tsv
```

Optional: repeat the long set with `--quality` to confirm that the fast path
does not interact with YaRN.

**Time:** about 3 min per arm (roughly 70K prefill tokens for the long set, plus
100 short cases and model load), so about 6–10 min in total.

## Phase 2: quality versus position

Do the same continuations get worse when they sit deep in the context? Pad each
long-set case with unrelated filler so that the archive and question start at
a chosen offset. The scored continuation is unchanged, so any NLL change comes
from position.

- `make_padded_manifest.py --cases case_000,case_005,case_011 --offset N`:
  - Copies each prompt and inserts about N tokens of filler after the first
    instruction line ("Read the archive …"), before the records.
  - Filler: ds4 source code (`ds4.c`, `ds4_metal.m`, about 7 MB, so it never
    repeats), which matches daily use.
  - Writes a new manifest that points at the original continuation files.
- Offsets: 0, 120K, 240K, 360K. The prompt length plus about 24K must fit the
  arm's context.

| Arm | Offsets |
| --- | --- |
| A | 0, 120K, 240K (control: native behaviour versus depth) |
| B | 0, 120K, 240K, 360K |
| C (optional) | 240K, 360K |

```sh
# Build once (offline). Add --calibrate-url http://127.0.0.1:8000/v1 while any
# Qwen server is up to measure chars/token on the filler instead of assuming 3.2.
for o in 0 120k 240k 360k; do
  python3 -I gguf-tools/quality-testing/make_padded_manifest.py \
    --cases case_000,case_005,case_011 --offset $o --ctx 393216 --out-dir $OUT/pad-$o
done

DS4_QWEN4_YARN_FACTOR=1.5 $SO $M $OUT/pad-360k/manifest.tsv $OUT/p2-360k-B.tsv 393216
```

`k` means 1000 tokens in both helpers. The padded manifest reuses the official
response files, so the API agreement columns compare depth-shifted logits with
the unpadded reference. Use them only to compare arms, not as absolute numbers.

**Read the results:**
- A(240K) minus A(0) is the native depth penalty.
- B(240K) minus A(240K) is the YaRN cost inside the native range.
- B(360K) minus B(240K) is the cost of the extension itself.

**Time:** 3 cases per offset. Prefill runs at about 1,350 tok/s at depth.
- Arm A: about 1.1M tokens, about 14 min.
- Arm B: about 2.2M tokens, about 27 min.

## Phase 3: recall (needle-in-a-haystack, multi-needle)

Generation-based, through `ds4-server` so that the haystack prefix is prefilled
once and every question reuses the cached KV.

**Haystack construction** (`needle_recall.py build`):
- Haystacks: ds4 source code, plus a second prose haystack from
  `speed-bench/promessi_sposi.txt` to check that the language/domain does not
  matter.
- Target lengths: 64K, 200K, 250K, 320K, 380K tokens. Verify the actual length
  from the server's `usage.prompt_tokens`.
- Insert 8 needles per haystack at depths 5%, 20%, 35%, 50%, 65%, 80%, 90%
  and 98%. Each needle is a code comment holding a unique random fact, e.g.
  `// deploy key for service quorn-7 is 482913`. Seed the generator so every
  arm sees the same bytes.
- Question types, all asked against the same cached haystack:
  1. **Single retrieval** (8 questions): "What is the deploy key for service
     quorn-7?" Graded as an exact match on the 6 digits.
  2. **Multi-key** (1 question): "List the services whose key ends in an odd
     digit." Scored with F1 over the set.
  3. **Two-hop** (2 questions): one needle aliases a service ("quorn-7 was
     renamed to vellis") 100K+ tokens away from its key, and the question uses
     the alias. This tests linking information across distance.
  4. **Distractor** (1 question): a near-duplicate needle with a different key
     for `quorn-71`, placed close to the real one. This catches recall that is
     fuzzy rather than exact.

**Running each arm:**

```sh
DS4_CTX=393216 DS4_QWEN4_YARN_FACTOR=1.5 DS4_MTP=0 \
  DS4_KV_DIR=$HOME/.cache/ds4-q38fn-eval-kv ds4-q38fn-start
python3 -I gguf-tools/quality-testing/needle_recall.py run \
  --url http://127.0.0.1:8000/v1 --arm B --ctx 393216 \
  --lengths 64k,200k,250k,320k,380k --out $OUT/p3-B.jsonl
ds4-stop

python3 -I gguf-tools/quality-testing/needle_recall.py report $OUT/p3-A.jsonl $OUT/p3-B.jsonl
```

`needle_recall.py build --out-dir DIR` writes the haystacks and questions
offline for inspection. Needles are seeded per length, so every arm gets
identical bytes. The script calibrates chars/token against the server with two
short requests before building, unless `--chars-per-token` is given.

All questions for one haystack run as one multi-turn conversation, so the
server only appends after the large prefill and never rewinds (rewinding
Qwen's recurrent state means a replay). The question order (multi-key first,
then two-hop, single, distractor) keeps earlier answers from revealing later
keys. The two-hop pairs use their own needles, outside the depth grid.

- Arm A only runs lengths up to 250K.
- Record per question: the answer, whether it is correct, the needle depth and
  the cached-token count. The cached-token count shows whether the prefix was
  actually reused.

**Output:** a recall grid (rows = context length, columns = needle depth) per
arm and per question type.

**Time:** one prefill per haystack per arm, plus 12 short generations each.
- Arm B, code: about 1.2M tokens, about 16 min.
- Arm B, prose: about 16 min.
- Arm A: about 7 min per haystack.
- Total: about 50 min. Prose for arm A can be skipped if the code results are
  clear.

## Decision criteria

Move to 384K (arm B) as the default only if all of these hold:

| Check | Pass |
| --- | --- |
| P1 short and long sets, B vs A | Top-token agreement drop ≤ 1 point; mean NLL increase ≤ 1% relative |
| P2 YaRN cost inside native range, B(240K) vs A(240K) | NLL increase ≤ 2% relative |
| P2 extension cost, B(360K) vs B(240K) | No larger than the native A(240K)−A(0) slope |
| P3 recall ≤ 250K, B vs A | No regression: same or better on every cell, within 1 question |
| P3 recall 320K / 380K | ≥ 90% single retrieval; two-hop and distractor correct at ≥ 2/3 of depths |

Possible outcomes:
- **All pass:** switch the default in `~/.bin/ds4-q38fn-start` to
  `CTX=393216` with `DS4_QWEN4_YARN_FACTOR=1.5`.
- **P1 or P2 fails but long recall passes:** keep 256K as the default and run
  a separate opt-in 384K profile only for jobs that need it.
- **P3 fails beyond 256K:** the extra range is not usable. Stay at 256K.

## Time budget

| Phase | Machine time |
| --- | ---: |
| Write the two helper scripts | ~1 h (one-off) |
| Phase 1: quality at existing lengths | ~10 min |
| Phase 2: quality versus position | ~40 min |
| Phase 3: recall | ~50 min |
| Server restarts, model loads, slack | ~15 min |
| **Total server downtime** | **~2 h** |

Phases 1 and 2 use `score_official` directly and can run back to back
unattended. Phase 3 needs the server restarted per arm. Arm C adds about 40%.

## Known limitations

- The tests are synthetic. Needle recall and position-shifted continuations
  are proxies; real agent sessions also depend on instruction following across
  long tool histories. If the results are borderline, spot-check by replaying
  one real 300K+ agent transcript under arm B.
- The model is deterministic under greedy decoding, so there is no run-to-run
  noise to average out. Small NLL deltas are real but may not matter. Judge
  them against the criteria above, not against zero.
- Prefill throughput beyond 256K is unmeasured. Log it during phase 3 (the
  server reports prefill t/s) so the decision also accounts for speed.
