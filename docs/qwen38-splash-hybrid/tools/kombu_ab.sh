#!/usr/bin/env bash
# DeepSWE kombu-virtual-queue-dead-lettering A/B: baseline vs C, 3 seeds each, ABBA order
# (QWEN38_SPLASH_HYBRID_PLAN.md, code-quality check). Uses deep-swe's run-benchmark.sh with the
# splash provider (lib/providers/splash.sh): the pi agent, identical model alias, identical flags.
# Afterwards it serves C headless under the daily model name so pi works as before.
set -uo pipefail
DSW=/Users/matthijs/Projects/deep-swe
BASE=/Users/matthijs/Projects/ds4/gguf/Qwen3.8-Flash-Next-Q4-Splash.gguf
C=/Users/matthijs/Models/qwen38-splash-hybrid/Qwen3.8-Flash-Next-Q4-Splash-C.gguf
TASK=kombu-virtual-queue-dead-lettering
STAMP=$(date +%Y%m%d-%H%M%S)
OUT="$DSW/jobs/kombu-ab-$STAMP"; mkdir -p "$OUT"
RUNS=("C 42" "baseline 42" "baseline 1729" "C 1729" "C 671425" "baseline 671425")
cd "$DSW"
for r in "${RUNS[@]}"; do
  read -r label seed <<<"$r"
  gguf=$C; [[ $label == baseline ]] && gguf=$BASE
  echo "=== $(date +%H:%M:%S) $label seed $seed ===" | tee -a "$OUT/driver.log"
  SPLASH_GGUF="$gguf" RESULTS_DIR="$OUT/$label-s$seed" ./run-benchmark.sh --provider splash --agent pi \
    --tasks "$TASK" --default-seed "$seed" --model splash/qwen38-bench 2>&1 | tail -25 | tee -a "$OUT/driver.log"
done
echo "=== $(date +%H:%M:%S) all runs done: $OUT ===" | tee -a "$OUT/driver.log"
# Daily use: C under the name pi is configured for.
exec /Applications/Splash.app/Contents/Resources/splash/python/bin/python3 -I -B -u \
  /Applications/Splash.app/Contents/Resources/splash/install/launcher.py serve \
  --model local/Qwen3.8-Flash-Next-Q4-Splash-C --model-dir "$C" \
  --mmproj /Users/matthijs/Models/Qwen3.8-Flash-Next-mmproj-Splash.gguf \
  --draft-model /Users/matthijs/Models/Qwen3.8-Flash-Next-DFlash2 --port 8000 --offline \
  --served-model-name local/Qwen3.8-Flash-Next-Q4-Splash \
  --max-memory 110G --max-context 262144 --kv-format bf16 --idle-release off --default-reasoning-effort medium \
  --max-cache-disk 200G --max-cache-disk-writes 200G --persistent-cache
