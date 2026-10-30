#!/usr/bin/env bash
# B1 session (plus the C1 speed rerun): #1179 exact verify rows + prompt-lookup drafting (branch
# qwen-decode-b1) against A1. Correctness, plain-vs-MTP oracle, and a balanced
# speed block on novel code and on a copy-heavy rewrite. One model process at
# a time, each binary in its own tree; restarts the managed server on exit.
#
#   battery3.sh OUT_DIR
set -u
REPO="$HOME/Projects/ds4"
A1="$REPO/.worktrees/qwen-decode"
B1="$REPO/.worktrees/qwen-decode-b1"
C1="$REPO/.worktrees/qwen-decode-c1"
OUT="${1:?usage: battery3.sh OUT_DIR}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
M="$REPO/gguf/Qwen3.8-Flash-Next-Q4.gguf"
CODE="$REPO/speed-bench/results/2026-10-09-qwen38-e4/fixtures/code-ds4.c"
REWRITE="$REPO/speed-bench/results/2026-10-30-qwen38-lookup-b0/rewrite-fixture.txt"
OBJS="ds4.o ds4_image.o ds4_distributed.o ds4_tp.o ds4_ssd.o ds4_metal.o ds4_layer_pack.o ds4_engram.o"

log() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$OUT/summary.txt"; }
for t in a1:$A1 b1:$B1 c1:$C1; do
  tag=${t%%:*}; tree=${t#*:}
  ( cd "$tree" && make -j8 ds4 ds4-server ds4_test tests/test_qwen4_ngram_state $( [ $tag = b1 ] && echo tests/test_qwen4_verify_exact ) \
      > "$OUT/$tag-build.log" 2>&1 && git rev-parse HEAD > "$OUT/$tag-head.txt" &&
    cc -O3 -g -mcpu=native -Wall -Wextra -std=c99 -I. -c -o "$OUT/$tag-decode_bench.o" \
      "$REPO/speed-bench/results/2026-10-09-qwen38-e8/decode_bench.c" &&
    cc -O3 -ffast-math -g -mcpu=native -o "$OUT/$tag-decode-bench" "$OUT/$tag-decode_bench.o" $OBJS \
      -lm -pthread -framework Foundation -framework Metal ) || { echo "build $tag failed"; exit 1; }
done
ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-before.txt"
restart() {
  log "restarting the managed server"
  "$HOME/.bin/ds4-q38fn-start" > "$OUT/restart.log" 2>&1
  log "restart rc=$?"
  ps -axo pid,command | grep -E '[d]s4-server' > "$OUT/server-after.txt"
  rm -f "$OUT"/*-decode_bench.o "$OUT"/*-decode-bench
}
trap restart EXIT
"$HOME/.bin/ds4-stop" | tee "$OUT/stop.log"; sleep 3
if ps -axo command | grep -qE '^[^ ]*ds4-server'; then echo "server still running; abort"; exit 1; fi

tree_of() { case $1 in a1) echo "$A1";; b1) echo "$B1";; c1) echo "$C1";; esac; }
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

log "== B1: correctness"
run b1 b1-kernels make test-qwen4-kernels
run b1 b1-verify-exact env DS4_TEST_MODEL="$M" make test-qwen4-verify-exact
run b1 b1-mtp_limits python3 tests/test_qwen4_mtp_limits.py --model "$M" --output "$OUT/b1-mtp-limits"
run b1 b1-ds4_test env DS4_TEST_MODEL="$M" DS4_TEST_GLM_MTP=1 DS4_TEST_MTP_EXACT=1 ./ds4_test \
  --qwen4-prefill-checkpoints --qwen4-restore-reuse --session-snapshot --session-rewind --session-rewind-resample
run b1 b1-ngram_state ./tests/test_qwen4_ngram_state "$M"
run b1 b1-checkpoint_replay python3 tests/test_qwen4_checkpoint_replay.py --model "$M" --output "$OUT/b1-ckpt-replay"

log "== B1: plain serial rows as the oracle for greedy MTP (code 16K, rewrite 6000)"
decode b1 b1-plain-code-rows "$CODE" 16384 128 plain - DS4_E8_DUMP_ROWS=1
decode b1 b1-mtp-code-oracle "$CODE" 16384 128 mtp "$OUT/b1-plain-code-rows.rows.f32"
decode a1 a1-mtp-code-oracle "$CODE" 16384 128 mtp "$OUT/b1-plain-code-rows.rows.f32"
decode b1 b1-plain-rewrite-rows "$REWRITE" 6000 256 plain - DS4_E8_DUMP_ROWS=1
decode b1 b1-mtp-rewrite-oracle "$REWRITE" 6000 256 mtp "$OUT/b1-plain-rewrite-rows.rows.f32"
decode a1 a1-mtp-rewrite-oracle "$REWRITE" 6000 256 mtp "$OUT/b1-plain-rewrite-rows.rows.f32"

log "== B1: balanced speed block"
i=0
for arm in a1 b1 b1off b1off b1 a1; do
  i=$((i+1)); tag=$arm; extra=; [ "$arm" = b1off ] && { tag=b1; extra=DS4_QWEN4_LOOKUP=0; }
  decode "$tag" "s$i-$arm-code" "$CODE" 16384 128 mtp - $extra
  decode "$tag" "s$i-$arm-rewrite" "$REWRITE" 6000 256 mtp - $extra
done
decode a1 a1-plain-rewrite "$REWRITE" 6000 256 plain -

log "== C1: speed, same binary, F16 vs Q8_0 mixers (ABBA)"
P="$REPO/speed-bench/promessi_sposi.txt"
MQ8="$REPO/gguf/Qwen3.8-Flash-Next-Q4-HCQ8.gguf"
i=0
for arm in f16 q8 q8 f16; do
  i=$((i+1)); model=$M; [ "$arm" = q8 ] && model=$MQ8
  run c1 "c1b$i-$arm-bench" ./ds4-bench -m "$model" --prompt-file "$P" --ctx-start 2048 --ctx-max 16384 \
    --step-mul 8 --gen-tokens 128 --csv "$OUT/c1b$i-$arm-bench.csv"
  run c1 "c1b$i-$arm-plain16k" "$OUT/c1-decode-bench" "$model" "$CODE" 16384 128 plain 0 0 1.0 0.05 12345 \
    "$OUT/c1b$i-$arm-plain16k" 64 ignore-eos -
  run c1 "c1b$i-$arm-mtp16k" "$OUT/c1-decode-bench" "$model" "$CODE" 16384 128 mtp 0 0 1.0 0.05 12345 \
    "$OUT/c1b$i-$arm-mtp16k" 64 ignore-eos -
done
run c1 c1-q8-oldprefill-bench env DS4_QWEN4_HC_Q8_NO_GEMM=1 ./ds4-bench -m "$MQ8" --prompt-file "$P" \
  --ctx-start 2048 --ctx-max 16384 --step-mul 8 --gen-tokens 128 --csv "$OUT/c1-q8-oldprefill-bench.csv"
log "== battery done"
