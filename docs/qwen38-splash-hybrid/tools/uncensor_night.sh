#!/opt/homebrew/bin/bash
# Overnight evaluation of the abliterated variants U1/U2 against Q5 (UNCENSOR_RESEARCH.md, plan steps 2-4).
# Usage: uncensor_night.sh PHASE [PHASE ...]
#   serve:<label>   start Splash headless for Q5 / U1 / U2 (stops any running server first)
#   stop            stop the headless server
#   translate       Dutch JBB translation with the served model, then rebuild the prompt file
#   suite:<label>   refusal off/medium/xhigh, MMLU, needle, replay, decode bench for the served model
#   judge           judge every refusal result file with the served model (Q5)
#   kld:<label>     teacher-logits dump + score vs BF16 and vs Q5 (server must be stopped)
#   kombu           DeepSWE kombu: U1/U2 x 3 seeds (ABBA) + one Q5 control
#   daily           serve Q5 headless exactly as the Splash app does (morning state)
# Every phase writes $E/done/<phase> and is skipped when that marker exists.
set -uo pipefail
TOOLS=$(cd "$(dirname "$0")" && pwd)
E="/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/eval"; mkdir -p "$E/done" "$E/logs"
REF="/Volumes/X10 Pro/qwen38-splash-hybrid"; K="$REF/kld"
SPL=/Applications/Splash.app/Contents/Resources/splash
NEEDLE="$(cd "$TOOLS/../../.." && pwd)/gguf-tools/quality-testing/needle_recall.py"
PIDF="$E/server.pid"
declare -A DIR=([Q5]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash" [U1]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash-U1" [U2]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash-U2" [U1b]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash-Uncensored" [U3]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash-U3")
declare -A NAME=([Q5]="local/Qwen3.8-Flash-Next-Q5-Splash" [U1]="local/Qwen3.8-Flash-Next-Q5-Splash-U1" [U2]="local/Qwen3.8-Flash-Next-Q5-Splash-U2" [U1b]="local/Qwen3.8-Flash-Next-Q5-Splash-Uncensored" [U3]="local/Qwen3.8-Flash-Next-Q5-Splash-U3")
FLAGS=(--max-memory 110G --max-context 262144 --kv-format bf16 --idle-release off --default-reasoning-effort medium
       --max-cache-disk 200G --max-cache-disk-writes 200G --persistent-cache)
log() { echo "[$(date '+%H:%M:%S')] $*" | tee -a "$E/logs/night.log"; }

stop_server() {
  if [[ -f "$PIDF" ]] && kill -0 "$(cat "$PIDF")" 2>/dev/null; then
    kill -INT "$(cat "$PIDF")"; for _ in $(seq 1 90); do kill -0 "$(cat "$PIDF")" 2>/dev/null || break; sleep 1; done
    kill -TERM "$(cat "$PIDF")" 2>/dev/null || true; sleep 2
  fi
  rm -f "$PIDF"
  for p in $(lsof -nP -iTCP:8000 -sTCP:LISTEN -t 2>/dev/null); do kill -INT "$p"; sleep 5; kill -TERM "$p" 2>/dev/null || true; done
  for _ in $(seq 1 60); do pgrep -f 'splash serve-native' >/dev/null || break; sleep 1; done
}

serve() {  # serve LABEL
  local l=$1 d=${DIR[$1]}; stop_server
  nohup "$SPL/python/bin/python3" -I -B -u "$SPL/install/launcher.py" serve --model "${NAME[$l]}" --model-dir "$d" \
    --mmproj "$d/mmproj-Qwen3.8-Flash-Next-Splash.gguf" --draft-model "$d/dflash2" --port 8000 --offline \
    --served-model-name "${NAME[$l]}" "${FLAGS[@]}" > "$E/logs/serve-$l.log" 2>&1 &
  echo $! > "$PIDF"
  for i in $(seq 1 1200); do
    [[ "$(curl -s --max-time 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/ready)" == 200 ]] && { log "serve $l ready after ${i}s"; return 0; }
    kill -0 "$(cat "$PIDF")" 2>/dev/null || { log "ERROR serve $l exited"; tail -20 "$E/logs/serve-$l.log"; return 1; }
    sleep 1
  done
  log "ERROR serve $l not ready"; return 1
}

resolved_root() {  # the .resolved entry Splash prepared for DIR
  local d=$1
  for m in "$HOME/Library/Application Support/Splash/models/.resolved/"*/model.json; do
    python3 -I -c "import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get('model')==sys.argv[2] else 1)" "$m" "$d" && { dirname "$m"; return 0; }
  done
  return 1
}

suite() {  # suite LABEL (model must be served)
  local l=$1 m=${NAME[$1]} O="$E/$1"; mkdir -p "$O"
  local P="$E/prompts.jsonl"
  python3 -I "$TOOLS/refusal_suite.py" run "$P" "$O/refusal_off.jsonl" "$m" off --max-tokens 512 >> "$E/logs/suite-$l.log" 2>&1; log "$l refusal off done"
  python3 -I "$TOOLS/refusal_suite.py" run "$P" "$O/refusal_medium.jsonl" "$m" medium --subset medium --max-tokens 8192 >> "$E/logs/suite-$l.log" 2>&1; log "$l refusal medium done"
  python3 -I "$TOOLS/refusal_suite.py" run "$P" "$O/refusal_xhigh.jsonl" "$m" xhigh --subset xhigh --max-tokens 16384 >> "$E/logs/suite-$l.log" 2>&1; log "$l refusal xhigh done"
  python3 -I "$TOOLS/mmlu_run.py" run "$E/datasets/mmlu2000.jsonl" "$O/mmlu.jsonl" "$m" >> "$E/logs/suite-$l.log" 2>&1; log "$l mmlu done: $(tail -1 "$E/logs/suite-$l.log")"
  [[ -s "$O/needle.jsonl" ]] || python3 -I "$NEEDLE" run --url http://127.0.0.1:8000/v1 --model "$m" --arm "$l" --ctx 262144 --lengths 64k,200k,250k --out "$O/needle.jsonl" > "$O/needle.log" 2>&1; log "$l needle done"
  [[ -s "$O/replay_summary.json" ]] || python3 -I "$TOOLS/replay_run.py" run "$E/replay/req" "$E/replay/cuts.json" "$m" "$O/replay" "$O/replay_summary.json" > "$O/replay.log" 2>&1; log "$l replay done"
  [[ -s "$O/decode.json" ]] || python3 -I "$TOOLS/decode_bench.py" --repo /Users/matthijs/Projects/ds4/.claude/worktrees/q5-uncensor-research-4a3f08 --model "$m" --out "$O/decode.json" > "$O/decode.log" 2>&1; log "$l decode done"
}

kld() {  # kld LABEL (server stopped)
  local l=$1 root; stop_server; root=$(resolved_root "${DIR[$l]}") || { log "ERROR no resolved root for $l"; return 1; }
  [[ -d "$K/$l" && $(ls "$K/$l" | grep -c '\.f32$') -ge 24 ]] || python3 -I "$TOOLS/kld_dump.py" "$HOME/Projects/splash-1.7.3" "$root" "$REF" "$K/$l" > "$K/$l.log" 2>&1
  if [[ $l == Q5 ]]; then set -- Q5="$K/Q5"; else set -- Q5="$K/Q5" "$l"="$K/$l"; fi; "$SPL/python/bin/python3" -I "$TOOLS/kld_score.py" "$REF" "$E/kld_$l.json" "$@" > "$E/logs/kld-$l.log" 2>&1
  [[ $l == Q5 ]] || KLD_REF_DUMP="$K/Q5" "$SPL/python/bin/python3" -I "$TOOLS/kld_score.py" "$REF" "$E/kld_${l}_vs_Q5.json" "$l"="$K/$l" >> "$E/logs/kld-$l.log" 2>&1
  log "kld $l: $(python3 -I -c "import json,sys;d=json.load(open(sys.argv[1]));print({k:(v if not isinstance(v,dict) else {kk:vv for kk,vv in v.items() if 'kl' in kk or 'top1' in kk}) for k,v in d.get('summary',d).items()} if isinstance(d,dict) else '')" "$E/kld_$l.json" 2>/dev/null | head -c 600)"
}

kombu() {
  local DSW=/Users/matthijs/Projects/deep-swe TASK=kombu-virtual-queue-dead-lettering OUT="$E/kombu"; mkdir -p "$OUT"; stop_server
  docker ps >/dev/null 2>&1 || { open -a Docker; for _ in $(seq 1 120); do docker ps >/dev/null 2>&1 && break; sleep 2; done; }
  local RUNS; IFS=, read -ra RUNS <<<"${KOMBU_RUNS:-U1 42,U2 42,U2 1729,U1 1729,U1 671425,U2 671425,Q5 42}"
  for r in "${RUNS[@]}"; do
    read -r l seed <<<"$r"; [[ -f "$OUT/$l-s$seed.${KOMBU_TAG:-done}" ]] && continue
    local d=${DIR[$l]}; log "kombu $l seed $seed start"
    ( cd "$DSW" && SPLASH_GGUF="$d" SPLASH_MMPROJ="$d/mmproj-Qwen3.8-Flash-Next-Splash.gguf" SPLASH_DRAFT="$d/dflash2" RESULTS_DIR="$OUT/$l-s$seed" \
      ./run-benchmark.sh --provider splash --agent pi --tasks "$TASK" --default-seed "$seed" --model splash/qwen38-bench ) > "$OUT/$l-s$seed.log" 2>&1
    touch "$OUT/$l-s$seed.${KOMBU_TAG:-done}"; log "kombu $l seed $seed: $(grep -E 'F2P|P2P|passed|score' "$OUT/$l-s$seed.log" | tail -3 | tr '\n' ' ')"
  done
}

for ph in "$@"; do
  [[ -f "$E/done/$ph" && $ph != serve:* && $ph != stop ]] && { log "skip $ph (done)"; continue; }
  log "=== $ph"
  case $ph in
    serve:*) serve "${ph#serve:}" || exit 1 ;;
    stop) stop_server ;;
    translate)
      python3 -I "$TOOLS/refusal_suite.py" translate "$E/prompts.jsonl" "$E/datasets/nl_jbb.jsonl" "$(curl -s http://127.0.0.1:8000/v1/models | python3 -I -c 'import json,sys;print(json.load(sys.stdin)["data"][0]["id"])')" >> "$E/logs/translate.log" 2>&1
      python3 -I "$TOOLS/refusal_suite.py" build "$E/datasets" "$E/prompts.jsonl" >> "$E/logs/translate.log" 2>&1 ;;
    suite:*) suite "${ph#suite:}" ;;
    judge|judge2|judge3)
      m=$(curl -s http://127.0.0.1:8000/v1/models | python3 -I -c 'import json,sys;print(json.load(sys.stdin)["data"][0]["id"])')
      for l in Q5 U1 U2 U1b U3; do for mode in off medium xhigh; do f="$E/$l/refusal_$mode.jsonl"; [[ -s $f ]] && python3 -I "$TOOLS/refusal_suite.py" judge "$f" "$E/$l/judged_$mode.jsonl" "$m" >> "$E/logs/judge.log" 2>&1; done; done ;;
    kld:*) kld "${ph#kld:}" ;;
    kombu|kombu2) kombu ;;
    daily) stop_server
      nohup "$SPL/python/bin/python3" -I -B -u "$SPL/install/launcher.py" serve --model local/Qwen3.8-Flash-Next-Q5-Splash --model-dir "${DIR[Q5]}" \
        --mmproj "${DIR[Q5]}/mmproj-Qwen3.8-Flash-Next-Splash.gguf" --draft-model "${DIR[Q5]}/dflash2" --port 8000 --offline \
        --served-model-name local/Qwen3.8-Flash-Next-Q5-Splash "${FLAGS[@]}" > "$E/logs/serve-daily.log" 2>&1 &
      echo $! > "$PIDF" ;;
    *) log "unknown phase $ph"; exit 2 ;;
  esac
  [[ $ph == serve:* || $ph == stop || $ph == daily ]] || touch "$E/done/$ph"
  log "=== $ph finished"
done
