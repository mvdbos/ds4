#!/usr/bin/env bash
# Qwen3.8 Flash Next Q4 decode measurement on Metal: plain and production MTP.
#
# Run it from a normal terminal, not a sandboxed agent shell: it stops and
# restarts the managed server (ds4-stop / ds4-q38fn-start), which needs to
# signal that process, and every model process takes /tmp/ds4.lock.
#
#   measure-decode.sh OUT_DIR [DS4_TREE]
#
# DS4_TREE (default: this checkout) must hold built ds4-bench and ds4.o etc.;
# the session-API decode harness is linked from the E8 decode_bench.c against
# that tree's objects, so it measures the same code the server runs.
# The managed server is restarted from ~/Projects/ds4 on exit, even on failure.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
OUT="${1:?usage: measure-decode.sh OUT_DIR [DS4_TREE]}"
TREE="$(cd "${2:-$REPO}" && pwd)"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

cd "$TREE" || exit 1
git rev-parse HEAD > "$OUT/source-head.txt"
git status --short > "$OUT/source-status.txt"
cc -O3 -g -mcpu=native -Wall -Wextra -std=c99 -I. -c -o "$OUT/decode_bench.o" \
  "$REPO/speed-bench/results/2026-10-09-qwen38-e8/decode_bench.c" || exit 1
cc -O3 -ffast-math -g -mcpu=native -o "$OUT/decode-bench" "$OUT/decode_bench.o" \
  ds4.o ds4_image.o ds4_distributed.o ds4_tp.o ds4_ssd.o ds4_metal.o ds4_layer_pack.o ds4_engram.o \
  -lm -pthread -framework Foundation -framework Metal || exit 1
ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-before.txt"

restart() {
  echo "== restarting the managed server"
  "$HOME/.bin/ds4-q38fn-start" > "$OUT/restart.log" 2>&1
  echo "restart rc=$?" | tee -a "$OUT/restart.log"
  ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-after.txt"
  rm -f "$OUT/decode_bench.o" "$OUT/decode-bench"
  echo "results in $OUT"
}
trap restart EXIT

"$HOME/.bin/ds4-stop" | tee "$OUT/stop.log"
sleep 3
if ps -axo command | grep -qE '^[^ ]*ds4-server'; then
  echo "ds4-server still running; aborting" | tee -a "$OUT/stop.log"
  exit 1
fi

M="$REPO/gguf/Qwen3.8-Flash-Next-Q4.gguf"
F="$REPO/speed-bench/results/2026-10-09-qwen38-e4/fixtures/code-ds4.c"

echo "== ds4-bench plain decode, prose, 2K and 16K frontiers, per-token timing"
DS4_QWEN4_TIMING=1 ./ds4-bench -m "$M" --prompt-file "$REPO/speed-bench/promessi_sposi.txt" \
  --ctx-start 2048 --ctx-max 16384 --step-mul 8 --gen-tokens 128 \
  --csv "$OUT/bench-prose.csv" 2> "$OUT/bench-prose.err"
echo "ds4-bench rc=$?"

# Greedy, 128 tokens, EOS ignored, 64 disposable warm-up tokens (E8 protocol).
for prefix in 2048 16384; do
  for mode in plain mtp; do
    echo "== decode-bench $mode, code, prefix $prefix"
    "$OUT/decode-bench" "$M" "$F" "$prefix" 128 "$mode" 0 0 1.0 0.05 12345 \
      "$OUT/$mode-$prefix" 64 ignore-eos - > "$OUT/$mode-$prefix.stdout" 2> "$OUT/$mode-$prefix.stderr"
    echo "$mode $prefix rc=$?"
  done
done
echo "== measurements done"
