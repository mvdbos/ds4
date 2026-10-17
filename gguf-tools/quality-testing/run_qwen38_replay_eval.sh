#!/usr/bin/env bash
# Replay real agent turns from ds4 KV checkpoints under arm A (native, no YaRN)
# and arm B (393216 ctx, static YaRN). Stops the production Qwen server and
# restarts it on exit. Progress goes to $OUT/replay-driver.log.

set -euo pipefail

DS4_DIR="${DS4_DIR:-$HOME/Projects/ds4}"
OUT="${OUT:-$HOME/.cache/ds4-yarn-eval/$(date +%Y-%m-%d)}"
MATCH="${MATCH:-Projects/death-rally}"
YARN_B="${YARN_B:-1.5}"
CTX_A=262144
CTX_B=393216
R="$OUT/replay"

cd "$DS4_DIR"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/replay-driver.log") 2>&1

SO=gguf-tools/quality-testing/score_official
M=gguf/Qwen3.8-Flash-Next-Q4.gguf
Q=gguf-tools/quality-testing

log() { echo "[$(date +%H:%M:%S)] $*"; }

restart_production() {
  log "restoring production server"
  ds4-stop || true
  env -u DS4_CTX -u DS4_QWEN4_YARN_FACTOR -u DS4_MTP -u DS4_KV_DIR -u DS4_LOG_DIR -u DS4_KV_MB \
    ds4-q38fn-start || log "WARNING: production restart failed; run ds4-q38fn-start"
  log "replay driver finished"
}

check_yarn() {  # check_yarn LOGFILE expect(yes|no)
  local got=no
  grep -q "Qwen3.8 YaRN factor" "$1" && got=yes
  [[ "$got" == "$2" ]] || { log "YaRN state mismatch in $1 (expected $2)"; exit 1; }
  log "YaRN check ok ($2)"
}

if [[ ! -f "$R/manifest.tsv" ]]; then
  log "building replay manifest (match: $MATCH)"
  python3 -I "$Q/make_replay_manifest.py" --match "$MATCH" --sessions 6 \
    --depths 60k,140k,220k --think-depths 220k --out-dir "$R"
fi

trap restart_production EXIT
log "stopping production server"
ds4-stop

log "score replay arm A (ctx $CTX_A)"
env -u DS4_QWEN4_YARN_FACTOR "$SO" "$M" "$R/manifest.tsv" "$OUT/replay-A.tsv" "$CTX_A" \
  --rendered-prompt 2>"$OUT/replay-A.stderr"
check_yarn "$OUT/replay-A.stderr" no

log "score replay arm B (ctx $CTX_B, YaRN $YARN_B)"
DS4_QWEN4_YARN_FACTOR=$YARN_B "$SO" "$M" "$R/manifest.tsv" "$OUT/replay-B.tsv" "$CTX_B" \
  --rendered-prompt 2>"$OUT/replay-B.stderr"
check_yarn "$OUT/replay-B.stderr" yes

python3 -I "$Q/compare_scores.py" "$OUT/replay-A.tsv" "$OUT/replay-B.tsv" \
  | tee "$OUT/replay-compare.txt" || true
log "=== replay complete ==="
