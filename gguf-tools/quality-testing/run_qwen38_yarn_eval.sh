#!/usr/bin/env bash
# Driver for docs/QWEN38_CONTEXT_384K_EVAL_PLAN.md (phases 1-3, arms A and B).
# Stops the production Qwen server, runs everything, and restarts it on exit,
# including on failure or Ctrl-C. Progress goes to $OUT/driver.log.

set -euo pipefail

DS4_DIR="${DS4_DIR:-$HOME/Projects/ds4}"
OUT="${OUT:-$HOME/.cache/ds4-yarn-eval/$(date +%Y-%m-%d)}"
YARN_B="${YARN_B:-1.5}"
CTX_A=262144
CTX_B=393216
URL=http://127.0.0.1:8000/v1
EVAL_KV="$HOME/.cache/ds4-q38fn-eval-kv"

cd "$DS4_DIR"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/driver.log") 2>&1

SO=gguf-tools/quality-testing/score_official
M=gguf/Qwen3.8-Flash-Next-Q4.gguf
D=gguf-tools/quality-testing/data
Q=gguf-tools/quality-testing
CASES=case_000,case_005,case_011

log() { echo "[$(date +%H:%M:%S)] $*"; }

restart_production() {
  log "restoring production server"
  ds4-stop || true
  env -u DS4_CTX -u DS4_QWEN4_YARN_FACTOR -u DS4_MTP -u DS4_KV_DIR -u DS4_LOG_DIR -u DS4_KV_MB \
    ds4-q38fn-start || log "WARNING: production restart failed; run ds4-q38fn-start"
  log "driver finished"
}

wait_ready() {
  for _ in $(seq 1 360); do
    curl -sf "$URL/models" >/dev/null 2>&1 && return 0
    sleep 5
  done
  log "server did not become ready"; return 1
}

check_yarn() {  # check_yarn LOGFILE expect(yes|no)
  if grep -q "Qwen3.8 YaRN factor" "$1"; then got=yes; else got=no; fi
  [[ "$got" == "$2" ]] || { log "YaRN state mismatch in $1 (expected $2)"; exit 1; }
  log "YaRN check ok ($2): $(grep -m1 'Qwen3.8 YaRN factor' "$1" || echo 'not active')"
}

score() {  # score ARM NAME MANIFEST CTX
  local arm=$1 name=$2 manifest=$3 ctx=$4
  local err="$OUT/$name.stderr"
  log "score $name (arm $arm, ctx $ctx)"
  if [[ "$arm" == B ]]; then
    DS4_QWEN4_YARN_FACTOR=$YARN_B "$SO" "$M" "$manifest" "$OUT/$name.tsv" "$ctx" 2>"$err"
    check_yarn "$err" yes
  else
    env -u DS4_QWEN4_YARN_FACTOR "$SO" "$M" "$manifest" "$OUT/$name.tsv" "$ctx" 2>"$err"
    check_yarn "$err" no
  fi
  log "done $name"
}

serve() {  # serve ARM
  local arm=$1
  mkdir -p "$EVAL_KV" "$OUT/server-$arm"
  if [[ "$arm" == B ]]; then
    DS4_CTX=$CTX_B DS4_QWEN4_YARN_FACTOR=$YARN_B DS4_MTP=0 DS4_KV_DIR="$EVAL_KV" \
      DS4_KV_MB=60000 DS4_LOG_DIR="$OUT/server-$arm" ds4-q38fn-start
  else
    env -u DS4_QWEN4_YARN_FACTOR DS4_CTX=$CTX_A DS4_MTP=0 DS4_KV_DIR="$EVAL_KV" \
      DS4_KV_MB=60000 DS4_LOG_DIR="$OUT/server-$arm" ds4-q38fn-start
  fi
  wait_ready
  check_yarn "$OUT/server-$arm/ds4-q38fn-server.log" "$([[ $arm == B ]] && echo yes || echo no)"
}

{
  echo "commit $(git rev-parse HEAD)"
  ls -l "$M"
  echo "yarn_b $YARN_B ctx_a $CTX_A ctx_b $CTX_B cases $CASES"
} > "$OUT/README"

log "building score_official from the current tree"
make -C gguf-tools quality-score >/dev/null

log "building padded manifests (calibrating against the running server)"
for o in 0 120k 240k 360k; do
  [[ -f "$OUT/pad-$o/manifest.tsv" ]] && continue
  python3 -I "$Q/make_padded_manifest.py" --cases "$CASES" --offset "$o" \
    --ctx "$CTX_B" --calibrate-url "$URL" --out-dir "$OUT/pad-$o"
done

trap restart_production EXIT
log "stopping production server"
ds4-stop

log "=== phase 1: quality at existing lengths ==="
score A p1-short-A "$D/qwen38-flash-alibaba-100/manifest.tsv" 4096
score A p1-long-A "$D/qwen38-flash-alibaba-long/manifest.tsv" 32768
score B p1-short-B "$D/qwen38-flash-alibaba-100/manifest.tsv" 4096
score B p1-long-B "$D/qwen38-flash-alibaba-long/manifest.tsv" 32768
python3 -I "$Q/compare_scores.py" "$OUT/p1-short-A.tsv" "$OUT/p1-short-B.tsv" | tee "$OUT/p1-short-compare.txt" || true
python3 -I "$Q/compare_scores.py" "$OUT/p1-long-A.tsv" "$OUT/p1-long-B.tsv" | tee "$OUT/p1-long-compare.txt" || true

log "=== phase 2: quality versus position ==="
for o in 0 120k 240k; do score A "p2-$o-A" "$OUT/pad-$o/manifest.tsv" "$CTX_A"; done
for o in 0 120k 240k 360k; do score B "p2-$o-B" "$OUT/pad-$o/manifest.tsv" "$CTX_B"; done

log "=== phase 3: recall ==="
serve A
python3 -I "$Q/needle_recall.py" run --url "$URL" --arm A --ctx "$CTX_A" \
  --lengths 64k,200k,250k --haystacks code,prose --out "$OUT/p3-A.jsonl"
ds4-stop
rm -rf "$EVAL_KV"
serve B
python3 -I "$Q/needle_recall.py" run --url "$URL" --arm B --ctx "$CTX_B" \
  --lengths 64k,200k,250k,320k,380k --haystacks code,prose --out "$OUT/p3-B.jsonl"
ds4-stop
rm -rf "$EVAL_KV"
python3 -I "$Q/needle_recall.py" report "$OUT/p3-A.jsonl" "$OUT/p3-B.jsonl" | tee "$OUT/p3-report.txt"

log "=== all phases complete ==="
