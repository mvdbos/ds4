#!/usr/bin/env bash
# Model-backed Qwen3.8 correctness suite plus long-context and sampled decode
# arms, run for each given tree in turn (one model process at a time).
#
#   suite.sh OUT_DIR TREE...
#
# Each tree is built and every binary runs from its own tree, because Metal
# sources load from the working directory. Run from a normal terminal: the
# managed server is stopped first and restarted on exit.
set -u
REPO="$HOME/Projects/ds4"
OUT="${1:?usage: suite.sh OUT_DIR TREE...}"; shift
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
M="$REPO/gguf/Qwen3.8-Flash-Next-Q4.gguf"
F="$REPO/speed-bench/results/2026-10-09-qwen38-e4/fixtures/code-ds4.c"
P="$REPO/speed-bench/promessi_sposi.txt"
OBJS="ds4.o ds4_image.o ds4_distributed.o ds4_tp.o ds4_ssd.o ds4_metal.o ds4_layer_pack.o ds4_engram.o"

ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-before.txt"
restart() {
  echo "== restarting the managed server"
  "$HOME/.bin/ds4-q38fn-start" > "$OUT/restart.log" 2>&1
  echo "restart rc=$?" | tee -a "$OUT/restart.log"
  ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-after.txt"
  echo "results in $OUT"
}
trap restart EXIT
"$HOME/.bin/ds4-stop" | tee "$OUT/stop.log"
sleep 3
if ps -axo command | grep -qE '^[^ ]*ds4-server'; then echo "server still running; abort"; exit 1; fi

step() { # name command...
  local name=$1; shift
  local t0=$SECONDS
  "$@" > "$OUT/$tag-$name.log" 2>&1
  local rc=$?
  printf '%-28s rc=%-3s %5ss\n' "$tag $name" "$rc" "$((SECONDS - t0))" | tee -a "$OUT/summary.txt"
}
decode() { # name prefix mode temp top_k top_p min_p
  "$OUT/$tag-decode-bench" "$M" "$F" "$2" 128 "$3" "$4" "$5" "$6" "$7" 12345 \
    "$OUT/$tag-$1" 64 ignore-eos -
}

for tree in "$@"; do
  tree="$(cd "$tree" && pwd)"
  tag="$(basename "$tree")"; [ "$tree" = "$REPO" ] && tag=ctrl
  cd "$tree" || exit 1
  git rev-parse HEAD > "$OUT/$tag-head.txt"
  echo "== $tag ($(cut -c1-12 "$OUT/$tag-head.txt")) $tree"
  make -j8 ds4 ds4-server ds4_test tests/test_qwen4_ngram_state tests/test_qwen4_ple_prefetch \
    tests/test_qwen4_prefill > "$OUT/$tag-build.log" 2>&1 || { echo "build failed"; exit 1; }
  cc -O3 -g -mcpu=native -Wall -Wextra -std=c99 -I. -c -o "$OUT/$tag-decode_bench.o" \
    "$REPO/speed-bench/results/2026-10-09-qwen38-e8/decode_bench.c" &&
  cc -O3 -ffast-math -g -mcpu=native -o "$OUT/$tag-decode-bench" "$OUT/$tag-decode_bench.o" $OBJS \
    -lm -pthread -framework Foundation -framework Metal || { echo "harness build failed"; exit 1; }

  step ds4_test env DS4_TEST_MODEL="$M" DS4_TEST_GLM_MTP=1 DS4_TEST_MTP_EXACT=1 ./ds4_test \
    --qwen4-prefill-checkpoints --qwen4-restore-reuse --session-snapshot --session-rewind --session-rewind-resample
  step ngram_state ./tests/test_qwen4_ngram_state "$M"
  step ple_prefetch ./tests/test_qwen4_ple_prefetch "$M"
  step prefill ./tests/test_qwen4_prefill "$M" "$P" 8192
  step mtp_limits python3 tests/test_qwen4_mtp_limits.py --model "$M" --output "$OUT/$tag-mtp-limits"
  step checkpoint_replay python3 tests/test_qwen4_checkpoint_replay.py --model "$M" --output "$OUT/$tag-ckpt-replay"
  step logit_dump uv run --with numpy python tests/test_qwen4_logit_dump.py --model "$M" --output "$OUT/$tag-logit-dump"
  step plain128k decode plain128k 131072 plain 0 0 1.0 0.05
  step mtp128k decode mtp128k 131072 mtp 0 0 1.0 0.05
  step sampled_plain16k decode sampled-plain16k 16384 plain 1.0 20 0.95 0.0
  step sampled_mtp16k decode sampled-mtp16k 16384 mtp 1.0 20 0.95 0.0
  rm -f "$OUT/$tag-decode_bench.o" "$OUT/$tag-decode-bench"
done
echo "== suite done"
