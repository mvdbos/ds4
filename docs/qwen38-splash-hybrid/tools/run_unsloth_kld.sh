#!/opt/homebrew/bin/bash
# Paired KLD of Unsloth UD-Q5_K_XL and UD-Q4_K_XL against the stored Qwen3.8-Flash-Next-Q5-Splash results.
# Run only after the uncensor session is completely finished. Resumable: finished dumps and scores are kept.
# Usage: run_unsloth_kld.sh SCRATCH
set -euo pipefail
S="$1"; LOG="$S/kld_run.log"
log() { echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }
SPL=/Applications/Splash.app/Contents/Resources/splash; PY="$SPL/python/bin/python3"
TL="$HOME/Projects/splash-1.7.3"; REF="/Volumes/X10 Pro/qwen38-splash-hybrid"; K="$REF/kld"
TOOLS=/Users/matthijs/Projects/ds4/docs/qwen38-splash-hybrid/tools
STORED=/Users/matthijs/Projects/ds4/docs/qwen38-splash-hybrid/evidence/kld_baseline_vs_C.json
U="$HOME/Models/unsloth-kld"; E="$REF/uncensor-research/eval"; PIDF="$E/server.pid"
Q5DIR="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash"
FLAGS=(--max-memory 110G --max-context 262144 --kv-format bf16 --idle-release off --default-reasoning-effort medium
       --max-cache-disk 200G --max-cache-disk-writes 200G --persistent-cache)

# 0. Remember and stop whatever serves port 8000 (expected: the uncensor pipeline's "daily" Q5 server).
WAS=""
if lsof -nP -iTCP:8000 -sTCP:LISTEN -t >/dev/null 2>&1; then
  WAS=$(ps -o command= -p "$(lsof -nP -iTCP:8000 -sTCP:LISTEN -t | head -1)" | cut -c1-300)
  log "port 8000 served by: $WAS"
  for p in $(lsof -nP -iTCP:8000 -sTCP:LISTEN -t); do kill -INT "$p"; done
  for _ in $(seq 1 90); do pgrep -f 'splash serve-native' >/dev/null || break; sleep 1; done
  for p in $(lsof -nP -iTCP:8000 -sTCP:LISTEN -t 2>/dev/null); do kill -TERM "$p"; done; sleep 3
  pgrep -f 'splash serve-native' >/dev/null && { log "ERROR server did not stop"; exit 1; }
  echo "$WAS" > "$S/kld_server_was.txt"
fi
pgrep -fl 'teacher-logits' && { log "ERROR another teacher-logits is running"; exit 1; }

# 1. Register each quant with Splash (file links only) and dump.
for q in UD-Q5_K_XL UD-Q4_K_XL; do
  out="$K/unsloth-$q"
  if [[ -f "$S/kld_score_$q.done" ]]; then log "$q already scored"; continue; fi
  # A local draft keeps preparation offline (teacher-logits does not use it).
  root=$(cd "$SPL" && PYTHONPATH="$SPL" "$PY" -P -m install.local --language-only --draft-model "$HOME/Models/Qwen3.8-Flash-Next-DFlash2" -- "$U/$q" 2>>"$LOG") \
    || { log "ERROR preparing $q: $root"; exit 1; }
  log "$q resolved root: $root"
  [[ -f "$root/model.json" ]] || { log "ERROR no model.json in $root"; exit 1; }
  log "$q dump start"
  python3 -I "$TOOLS/kld_dump.py" "$TL" "$root" "$REF" "$out" > "$K/unsloth-$q.log" 2>&1
  n=$(ls "$out" | grep -c '\.f32$' || true); log "$q dump done: $n dumps"
  [[ $n -ge 24 ]] || { log "ERROR $q has $n dumps"; exit 1; }
done

# 2. Score both quants together, then pair against the stored results (base: this model).
J="$S/kld_unsloth_scored.json"
if [[ ! -s "$J" ]]; then
  log "scoring"
  "$PY" -I "$TOOLS/kld_score.py" "$REF" "$J" UD-Q5_K_XL="$K/unsloth-UD-Q5_K_XL" UD-Q4_K_XL="$K/unsloth-UD-Q4_K_XL" > "$S/kld_score.log" 2>&1
fi
"$PY" -I "$S/scripts/kld_pair_stored.py" "$STORED" C "$J" "$S/kld_unsloth_vs_Q5Splash.json" Q5-Splash > "$S/kld_pair.log" 2>&1
log "paired: $S/kld_unsloth_vs_Q5Splash.json"
touch "$S/kld_score_UD-Q5_K_XL.done" "$S/kld_score_UD-Q4_K_XL.done"

# 2b. Determinism check: the uncensor pipeline re-dumped this model (label Q5) with the same tools tonight.
for f in "$E"/kld_U1.json "$E"/kld_U2.json "$E"/kld_Q5.json; do
  [[ -s "$f" ]] || continue
  python3 -I - "$STORED" "$f" <<'PY' | tee -a "$LOG" "$S/kld_determinism.txt"
import json, sys
s, n = (json.load(open(p)) for p in sys.argv[1:3])
worst = 0.0
for c, v in s["per_case"].items():
    a = v["models"]["C"]["kl_sum"]; b = n["per_case"][c]["models"]["Q5"]["kl_sum"]
    worst = max(worst, abs(a - b) / max(abs(a), 1e-12))
print(f"determinism vs {sys.argv[2]}: max relative kl_sum difference over 24 cases = {worst:.3e}")
PY
  break
done

# 3. Free the dumps (about 34 GiB each); the scores hold everything the card needs.
rm -rf "$K/unsloth-UD-Q5_K_XL" "$K/unsloth-UD-Q4_K_XL"; log "dumps deleted"

# 4. No server restore for this run: the user told the uncensor session to stop all headless Splash servers (13:50).
log "daily server not restored (user stopped headless servers)"
if false; then
  nohup "$PY" -I -B -u "$SPL/install/launcher.py" serve --model local/Qwen3.8-Flash-Next-Q5-Splash --model-dir "$Q5DIR" \
    --mmproj "$Q5DIR/mmproj-Qwen3.8-Flash-Next-Splash.gguf" --draft-model "$Q5DIR/dflash2" --port 8000 --offline \
    --served-model-name local/Qwen3.8-Flash-Next-Q5-Splash "${FLAGS[@]}" > "$S/serve-daily-restored.log" 2>&1 &
  echo $! > "$PIDF"
  for i in $(seq 1 1200); do
    [[ "$(curl -s --max-time 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/ready)" == 200 ]] && { log "daily Q5 server ready after ${i}s"; break; }
    sleep 1
  done
fi
log "ALL DONE"
