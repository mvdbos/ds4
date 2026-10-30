#!/usr/bin/env bash
# Exact-change gate: control tree vs candidate tree, one model process at a time.
#   gate.sh OUT_DIR [CONTROL_TREE] [CANDIDATE_TREE]
# Defaults: ~/Projects/ds4 and ~/Projects/ds4/.worktrees/qwen-decode.
# Run from a normal terminal: it stops and restarts the managed server.
# Exactness: plain full-vocabulary decode rows, MTP tokens/cycles, prefill
# frontier logits. Speed: one ABBA block. Restarts the managed server on exit.
set -u
REPO="$HOME/Projects/ds4"
CTRL="${2:-$REPO}"
CAND="${3:-$REPO/.worktrees/qwen-decode}"
OUT="${1:?usage: gate.sh OUT_DIR [CONTROL_TREE] [CANDIDATE_TREE]}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
M="$REPO/gguf/Qwen3.8-Flash-Next-Q4.gguf"
F="$REPO/speed-bench/results/2026-10-09-qwen38-e4/fixtures/code-ds4.c"
P="$REPO/speed-bench/promessi_sposi.txt"
OBJS="ds4.o ds4_image.o ds4_distributed.o ds4_tp.o ds4_ssd.o ds4_metal.o ds4_layer_pack.o ds4_engram.o"

for arm in ctrl cand; do
  tree=$CTRL; [ "$arm" = cand ] && tree=$CAND
  ( cd "$tree" && make -j8 ds4-bench >/dev/null && git rev-parse HEAD > "$OUT/$arm-head.txt" &&
    cc -O3 -g -mcpu=native -Wall -Wextra -std=c99 -I. -c -o "$OUT/$arm-decode_bench.o" \
      "$REPO/speed-bench/results/2026-10-09-qwen38-e8/decode_bench.c" &&
    cc -O3 -ffast-math -g -mcpu=native -o "$OUT/$arm-decode-bench" "$OUT/$arm-decode_bench.o" $OBJS \
      -lm -pthread -framework Foundation -framework Metal ) || { echo "build $arm failed"; exit 1; }
done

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

decode() { # arm mode prefix tag [dump]
  local arm=$1 mode=$2 prefix=$3 tag=$4 dump=${5:-}
  # Metal sources load from the working directory: run each binary in its tree.
  local tree=$CTRL; [ "$arm" = cand ] && tree=$CAND
  cd "$tree" || return 1
  if [ -n "$dump" ]; then
    DS4_E8_DUMP_ROWS=1 "$OUT/$arm-decode-bench" "$M" "$F" "$prefix" 128 "$mode" 0 0 1.0 0.05 12345 \
      "$OUT/$tag" 64 ignore-eos - > /dev/null 2> "$OUT/$tag.stderr"
  else
    "$OUT/$arm-decode-bench" "$M" "$F" "$prefix" 128 "$mode" 0 0 1.0 0.05 12345 \
      "$OUT/$tag" 64 ignore-eos - > /dev/null 2> "$OUT/$tag.stderr"
  fi
  echo "$tag rc=$?"
}
bench() { # arm tag
  local tree=$CTRL; [ "$1" = cand ] && tree=$CAND
  mkdir -p "$OUT/$2-logits"
  ( cd "$tree" && ./ds4-bench -m "$M" --prompt-file "$P" --ctx-start 2048 --ctx-max 16384 --step-mul 8 \
      --gen-tokens 128 --csv "$OUT/$2.csv" --dump-frontier-logits-dir "$OUT/$2-logits" 2> "$OUT/$2.err" )
  echo "$2 rc=$?"
}

echo "== exactness: plain 16K serial rows"
decode ctrl plain 16384 rows-ctrl dump
decode cand plain 16384 rows-cand dump

echo "== ABBA block: ds4-bench prose (prefill+plain), plain 16K, MTP 16K"
i=0
for arm in ctrl cand cand ctrl; do
  i=$((i+1))
  bench "$arm" "b$i-$arm-bench"
  decode "$arm" plain 16384 "b$i-$arm-plain16k"
  decode "$arm" mtp 16384 "b$i-$arm-mtp16k"
done
echo "== gate runs done"
