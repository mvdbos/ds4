#!/usr/bin/env bash
# Second model session of the 30 October decode plan: A2 gate against A1,
# verify-width cost sweep for B1, and C1 (Q8_0 hyper-connection mixers)
# speed and quality. One model process at a time; every binary runs from its
# own tree. Stops the managed server and restarts it on exit.
#
#   battery2.sh OUT_DIR
set -u
REPO="$HOME/Projects/ds4"
A1="$REPO/.worktrees/qwen-decode"
A2="$REPO/.worktrees/qwen-decode-a2"
C1="$REPO/.worktrees/qwen-decode-c1"
OUT="${1:?usage: battery2.sh OUT_DIR}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
M16="$REPO/gguf/Qwen3.8-Flash-Next-Q4.gguf"
MQ8="$REPO/gguf/Qwen3.8-Flash-Next-Q4-HCQ8.gguf"
F="$REPO/speed-bench/results/2026-10-09-qwen38-e4/fixtures/code-ds4.c"
P="$REPO/speed-bench/promessi_sposi.txt"
QT="$REPO/gguf-tools/quality-testing"
REPLAY="$HOME/.cache/ds4-yarn-eval/2026-10-17/replay/manifest.tsv"
OBJS="ds4.o ds4_image.o ds4_distributed.o ds4_tp.o ds4_ssd.o ds4_metal.o ds4_layer_pack.o ds4_engram.o"

log() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$OUT/summary.txt"; }
for t in a1:$A1 a2:$A2 c1:$C1; do
  tag=${t%%:*}; tree=${t#*:}
  ( cd "$tree" && make -j8 ds4 ds4-bench ds4-server ds4_test tests/test_qwen4_ngram_state \
      tests/test_qwen4_ple_prefetch gguf-tools/quality-testing/score_official > "$OUT/$tag-build.log" 2>&1 &&
    git rev-parse HEAD > "$OUT/$tag-head.txt" &&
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

tree_of() { case $1 in a1) echo "$A1";; a2) echo "$A2";; c1) echo "$C1";; esac; }
run() { # tag name command... (in the tag's tree)
  local tag=$1 name=$2; shift 2
  local t0=$SECONDS
  ( cd "$(tree_of "$tag")" && "$@" ) > "$OUT/$name.log" 2>&1
  log "$(printf '%-34s rc=%-3s %5ss' "$name" "$?" "$((SECONDS - t0))")"
}
decode() { # tag model name prefix mode [dump]
  local tag=$1 model=$2 name=$3 prefix=$4 mode=$5 dump=${6:-}
  run "$tag" "$name" env ${dump:+DS4_E8_DUMP_ROWS=1} "$OUT/$tag-decode-bench" "$model" "$F" "$prefix" 128 \
    "$mode" 0 0 1.0 0.05 12345 "$OUT/$name" 64 ignore-eos -
}
bench() { # tag model name [env...]
  local tag=$1 model=$2 name=$3; shift 3
  run "$tag" "$name" env "$@" ./ds4-bench -m "$model" --prompt-file "$P" --ctx-start 2048 --ctx-max 16384 \
    --step-mul 8 --gen-tokens 128 --csv "$OUT/$name.csv"
}

log "== A2: correctness"
run a2 a2-ds4_test env DS4_TEST_MODEL="$M16" DS4_TEST_GLM_MTP=1 DS4_TEST_MTP_EXACT=1 ./ds4_test \
  --qwen4-prefill-checkpoints --qwen4-restore-reuse --session-snapshot --session-rewind --session-rewind-resample
run a2 a2-ngram_state ./tests/test_qwen4_ngram_state "$M16"
run a2 a2-ple_prefetch ./tests/test_qwen4_ple_prefetch "$M16"
run a2 a2-mtp_limits python3 tests/test_qwen4_mtp_limits.py --model "$M16" --output "$OUT/a2-mtp-limits"
run a2 a2-checkpoint_replay python3 tests/test_qwen4_checkpoint_replay.py --model "$M16" --output "$OUT/a2-ckpt-replay"
run a2 a2-logit_dump uv run --with numpy python tests/test_qwen4_logit_dump.py --model "$M16" --output "$OUT/a2-logit-dump"
log "== A2: exactness rows"
decode a1 "$M16" rows-a1 16384 plain dump
decode a2 "$M16" rows-a2 16384 plain dump
log "== A2: two ABBA blocks (plain and MTP 16K)"
i=0
for tag in a1 a2 a2 a1 a2 a1 a1 a2; do
  i=$((i+1))
  decode "$tag" "$M16" "a2b$i-$tag-plain16k" 16384 plain
  decode "$tag" "$M16" "a2b$i-$tag-mtp16k" 16384 mtp
done

log "== B1 sizing: forward time by rows (A1, 1K context, prefill chunks)"
for rows in 1 2 3 4 5 6 8 9 12 16; do
  run a1 "rows-$rows" ./ds4-bench -m "$M16" --prompt-file "$P" --ctx-start 1024 --ctx-max 1024 \
    --gen-tokens 0 --prefill-chunk "$rows" --csv "$OUT/rows-$rows.csv"
done

log "== C1: speed, same binary, F16 vs Q8_0 mixers (ABBA)"
i=0
for arm in f16 q8 q8 f16; do
  i=$((i+1)); model=$M16; [ "$arm" = q8 ] && model=$MQ8
  bench c1 "$model" "c1b$i-$arm-bench"
  decode c1 "$model" "c1b$i-$arm-plain16k" 16384 plain
  decode c1 "$model" "c1b$i-$arm-mtp16k" 16384 mtp
done
bench c1 "$MQ8" c1-q8-oldprefill-bench DS4_QWEN4_HC_Q8_NO_GEMM=1

log "== C1: quality, same binary, F16 vs Q8_0 mixers"
SO=gguf-tools/quality-testing/score_official
for arm in f16 q8; do
  model=$M16; [ "$arm" = q8 ] && model=$MQ8
  run c1 "c1-short-$arm" $SO "$model" "$QT/data/qwen38-flash-alibaba-100/manifest.tsv" "$OUT/c1-short-$arm.tsv" 4096
  run c1 "c1-long-$arm" $SO "$model" "$QT/data/qwen38-flash-alibaba-long/manifest.tsv" "$OUT/c1-long-$arm.tsv" 32768
  run c1 "c1-long-cp1-$arm" $SO "$model" "$QT/data/qwen38-flash-alibaba-long/manifest.tsv" "$OUT/c1-long-cp1-$arm.tsv" 32768 \
    --continued-prefill 1
  run c1 "c1-replay-$arm" $SO "$model" "$REPLAY" "$OUT/c1-replay-$arm.tsv" 262144 --rendered-prompt
done
for s in short long long-cp1 replay; do
  python3 -I "$QT/compare_scores.py" "$OUT/c1-$s-f16.tsv" "$OUT/c1-$s-q8.tsv" > "$OUT/c1-$s-compare.txt" 2>&1
done
log "== battery done"
