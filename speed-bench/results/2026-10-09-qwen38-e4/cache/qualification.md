# Held release build and CPU/general qualification

Source SHA256 `c704f8589494508fe6a6936faa25785de99f6d20cd81843851f043f4b1e34111` was substituted for ds4.c in an isolated copy of tracked files under `qualification-copy`. The production-form dedicated fixture includes the existing, unmodified `tests/test_qwen4_ngrams.c` with its main renamed. A private Make target builds/runs it without model/GPU dependencies, includes it in the test aggregate and removes its binary during clean. No checkout/index/branch/source or main build artifact was changed.

| Check | Result |
| --- | --- |
| `make clean`, `make -j4` | Default macOS Metal compile/link passed; no compiler warnings/errors. No Metal execution. |
| Compile only `ds4_test.o` with original normal flags plus `-DDS4_NO_GPU` | Passed. Its source then exposes only the server-unit group; model/GPU entries are compiled out. |
| `make -j4 test` with this CPU-only runner | Initial sandbox attempt stopped at the mock HTTP server's localhost bind. Rerun with local test-server permission passed. **This is the CPU/general aggregate, not the normal full model/GPU make-test qualification.** |
| Strengthened production-form cache fixture inside aggregate | Passed: permissions, no-I/O errors/empty call, complete9001 duplicate BF16 rows, model/fd namespaces, width4, and retained fault/LRU/concurrency/fallback tests. |
| `make -j4 cpu` | CPU CLI/server/bench/eval/agent compile/link passed, no warnings/errors. No CPU model inference. |
| Main checkout preservation | All38 captured top-level objects/binaries match their pre-copy hashes; all26 `.metal` shader files match the copied baseline. |
| Held patch read-only apply check | `git apply --check` passed against current local checkout. Initial packaging lacked new-file-mode for the new test; repaired the patch metadata and checked again. |

Commands, full logs, source/object/binary/fixture/shader hashes and limitations are retained in `qualification.json` and `qualification-copy/qualification-*.log`. Production-form test SHA256 is `13bc596516c5053bb1ea87b4fa85e7b22f7321113eb57854e0ef58023cd7111e`; the dedicated experiment fixture SHA remains `b6e829fb59c48a3db3437de782112bc0c2cdb9c07e3504e104972840390bf6e5`. The sole production-form difference is its include of the existing test fixture path.

`release-v1/held-production.patch` contains only ds4.c, Makefile and new tests/test_qwen4_ngram_cache.c. It remains unapplied. No PR was created; root noted the upstream base lacks required #1154.

CUDA/ROCm execution, real SSD streaming, distributed model inference, full Metal kernels/model tests and performance remain outside these CPU checks. Tiny local TP command/RDMA/TCP protocol unit fixtures are not distributed model inference. Root owns all actual model/state/native/Metal/performance qualification. The upstream no-speed-regression contribution requirement still governs whether the optimization is kept; successful builds/CPU units do not decide that gate.
