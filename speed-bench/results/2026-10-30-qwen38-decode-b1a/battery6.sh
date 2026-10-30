#!/usr/bin/env bash
# B1b session: exact verify rows + prompt lookup gated to tool calls
# (branch qwen-decode-b1b) against production local-changes. Correctness, plain-vs-MTP oracle, and a balanced
# speed block on novel code and on a copy-heavy rewrite. One model process at
# a time, each binary in its own tree; restarts the managed server on exit.
#
#   battery3.sh OUT_DIR
set -u
REPO="$HOME/Projects/ds4"
A1="$REPO"
B1="$REPO/.worktrees/qwen-decode-b1b"
OUT="${1:?usage: battery3.sh OUT_DIR}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
M="$REPO/gguf/Qwen3.8-Flash-Next-Q4.gguf"
CODE="$REPO/speed-bench/results/2026-10-09-qwen38-e4/fixtures/code-ds4.c"
REWRITE="$REPO/speed-bench/results/2026-10-30-qwen38-lookup-b0/rewrite-fixture.txt"
TOOL="$REPO/speed-bench/results/2026-10-30-qwen38-decode-b1a/toolcall-fixture.txt"
tool() { # tag name temp [env...]
  local tag=$1 name=$2 temp=$3; shift 3
  run "$tag" "$name" env "$@" "$OUT/$tag-decode-rendered" "$M" "$TOOL" 6110 256 mtp "$temp" 20 0.95 0.0 12345 "$OUT/$name" 64 ignore-eos -
}
sampled() { # tag name
  run "$1" "$2" "$OUT/$1-decode-bench" "$M" "$CODE" 16384 128 mtp 1.0 20 0.95 0.0 12345 "$OUT/$2" 64 ignore-eos -
}
OBJS="ds4.o ds4_image.o ds4_distributed.o ds4_tp.o ds4_ssd.o ds4_metal.o ds4_layer_pack.o ds4_engram.o"

log() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$OUT/summary.txt"; }
for t in a1:$A1 b1:$B1; do
  tag=${t%%:*}; tree=${t#*:}
  ( cd "$tree" && make -j8 ds4 ds4-server ds4_test tests/test_qwen4_ngram_state $( [ $tag = b1 ] && echo tests/test_qwen4_verify_exact ) \
      > "$OUT/$tag-build.log" 2>&1 && git rev-parse HEAD > "$OUT/$tag-head.txt" &&
    cc -O3 -g -mcpu=native -Wall -Wextra -std=c99 -I. -c -o "$OUT/$tag-decode_bench.o" \
      "$REPO/speed-bench/results/2026-10-09-qwen38-e8/decode_bench.c" &&
    cc -O3 -ffast-math -g -mcpu=native -o "$OUT/$tag-decode-bench" "$OUT/$tag-decode_bench.o" $OBJS \
      -lm -pthread -framework Foundation -framework Metal &&
    cc -O3 -g -mcpu=native -Wall -Wextra -std=c99 -I. -c -o "$OUT/$tag-decode_bench_rendered.o" \
      "$REPO/speed-bench/results/2026-10-30-qwen38-decode-b1a/decode_bench_rendered.c" &&
    cc -O3 -ffast-math -g -mcpu=native -o "$OUT/$tag-decode-rendered" "$OUT/$tag-decode_bench_rendered.o" $OBJS \
      -lm -pthread -framework Foundation -framework Metal ) || { echo "build $tag failed"; exit 1; }
done
ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-before.txt"
restart() {
  log "restarting the managed server"
  "$HOME/.bin/ds4-q38fn-start" > "$OUT/restart.log" 2>&1
  log "restart rc=$?"
  ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-after.txt"
  rm -f "$OUT"/*-decode_bench*.o "$OUT"/*-decode-bench "$OUT"/*-decode-rendered
}
trap restart EXIT
"$HOME/.bin/ds4-stop" | tee "$OUT/stop.log"; sleep 3
if ps -axo command | grep -qE '^[^ ]*ds4-server'; then echo "server still running; abort"; exit 1; fi

tree_of() { case $1 in a1) echo "$A1";; b1) echo "$B1";; esac; }
run() { # tag name command...
  local tag=$1 name=$2; shift 2
  local t0=$SECONDS
  ( cd "$(tree_of "$tag")" && "$@" ) > "$OUT/$name.log" 2>&1
  log "$(printf '%-34s rc=%-3s %5ss' "$name" "$?" "$((SECONDS - t0))")"
}
decode() { # tag name fixture prefix gen mode oracle [env...]
  local tag=$1 name=$2 fx=$3 prefix=$4 gen=$5 mode=$6 oracle=$7; shift 7
  run "$tag" "$name" env "$@" "$OUT/$tag-decode-bench" "$M" "$fx" "$prefix" "$gen" "$mode" 0 0 1.0 0.05 12345 \
    "$OUT/$name" 64 ignore-eos "$oracle"
}

log "== B1b: correctness"
run b1 b1-kernels make test-qwen4-kernels
run b1 b1-verify-exact env DS4_TEST_MODEL="$M" make test-qwen4-verify-exact
run b1 b1-mtp_limits python3 tests/test_qwen4_mtp_limits.py --model "$M" --output "$OUT/b1-mtp-limits"
run b1 b1-ds4_test env DS4_TEST_MODEL="$M" DS4_TEST_GLM_MTP=1 DS4_TEST_MTP_EXACT=1 ./ds4_test \
  --qwen4-prefill-checkpoints --qwen4-restore-reuse --session-snapshot --session-rewind --session-rewind-resample
run b1 b1-ngram_state ./tests/test_qwen4_ngram_state "$M"
run b1 b1-checkpoint_replay python3 tests/test_qwen4_checkpoint_replay.py --model "$M" --output "$OUT/b1-ckpt-replay"
run b1 b1-logit_dump uv run --with numpy python tests/test_qwen4_logit_dump.py --model "$M" --output "$OUT/b1-logit-dump"
log "== B1b: exactness"
decode a1 a1-plain-code-rows "$CODE" 16384 128 plain - DS4_E8_DUMP_ROWS=1
decode b1 b1-plain-code-rows "$CODE" 16384 128 plain - DS4_E8_DUMP_ROWS=1
decode a1 a1-mtp-code-oracle "$CODE" 16384 128 mtp "$OUT/a1-plain-code-rows.rows.f32"
decode b1 b1-mtp-code-oracle "$CODE" 16384 128 mtp "$OUT/a1-plain-code-rows.rows.f32"
log "== B1b: balanced speed block"
i=0
for arm in a1 b1 b1 a1 b1 a1; do
  i=$((i+1))
  decode "$arm" "s$i-$arm-code" "$CODE" 16384 128 mtp -
  sampled "$arm" "s$i-$arm-sampled"
  tool "$arm" "s$i-$arm-tool" 0
  tool "$arm" "s$i-$arm-toolsampled" 1.0
done
tool b1 b1-tool-lookupoff 0 DS4_QWEN4_LOOKUP=0
tool b1 b1-tool-lookupall 0 DS4_QWEN4_LOOKUP=all
log "== battery done"
