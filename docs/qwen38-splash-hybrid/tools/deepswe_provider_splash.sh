#!/usr/bin/env bash
# lib/providers/splash.sh — Splash provider: headless Splash server per task + pier shim
#
# Serves SPLASH_GGUF (required) headless through the Splash app's own launcher, with the same flags
# as daily use (110G cap, BF16 KV, 200G persistent SSD cache, medium reasoning). Every model is served
# under one alias (SPLASH_ALIAS, default qwen38-bench), so pi sends an identical model name whichever
# GGUF is under test. pi sends no reasoning field for this provider; Splash's default (medium) applies.
#
# The server listens on 0.0.0.0 (as the ds4 provider does) and allows the Host header
# host.docker.internal, so the task container can reach it.
set -euo pipefail

PROVIDER_DEFAULT_MODEL="${SPLASH_ALIAS:-qwen38-bench}"
SHIM_SRC="${SHIM_SRC:-$DEEPSWE_DIR/pier-shim.py}"
DS4_PORT="${SPLASH_PORT:-8000}"
SPLASH_RES="/Applications/Splash.app/Contents/Resources/splash"
SPLASH_PID_FILE="${SPLASH_PID_FILE:-/tmp/deep-swe-splash.pid}"

provider_start() {
  : "${SPLASH_GGUF:?SPLASH_GGUF must name the GGUF to serve}"
  local log="${DS4_LOG_DIR:-/tmp}/splash-server.log" stem
  stem=$(basename "$SPLASH_GGUF" .gguf)
  nohup "$SPLASH_RES/python/bin/python3" -I -B -u "$SPLASH_RES/install/launcher.py" serve \
    --model "local/$stem" --model-dir "$SPLASH_GGUF" \
    --mmproj "${SPLASH_MMPROJ:-$HOME/Models/Qwen3.8-Flash-Next-mmproj-Splash.gguf}" \
    --draft-model "${SPLASH_DRAFT:-$HOME/Models/Qwen3.8-Flash-Next-DFlash2}" \
    --port "$DS4_PORT" --host 0.0.0.0 --allowed-host host.docker.internal --offline \
    --served-model-name "$PROVIDER_DEFAULT_MODEL" \
    --max-memory 110G --max-context 262144 --kv-format bf16 --idle-release off \
    --default-reasoning-effort medium --max-cache-disk 200G --max-cache-disk-writes 200G --persistent-cache \
    > "$log" 2>&1 &
  echo $! > "$SPLASH_PID_FILE"
  echo "splash started: $stem (pid $(cat "$SPLASH_PID_FILE"), log $log)"
}

provider_wait_ready() {
  local timeout="${1:-900}"
  for i in $(seq 1 "$timeout"); do
    if [[ "$(curl -s --max-time 3 -o /dev/null -w '%{http_code}' "http://127.0.0.1:${DS4_PORT}/ready" 2>/dev/null)" == "200" ]]; then
      echo "splash ready (${i}s)"; return 0
    fi
    sleep 1
  done
  echo "ERROR: splash not ready after ${timeout}s" >&2
  return 1
}

provider_stop() {
  if [[ -f "$SPLASH_PID_FILE" ]]; then
    local pid; pid=$(cat "$SPLASH_PID_FILE")
    if kill -0 "$pid" 2>/dev/null; then
      kill -INT "$pid" 2>/dev/null || true
      for _ in $(seq 1 60); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
      kill -TERM "$pid" 2>/dev/null || true
    fi
    rm -f "$SPLASH_PID_FILE"
  fi
  local lingering
  lingering=$(lsof -nP -iTCP:${DS4_PORT} -sTCP:LISTEN -t 2>/dev/null || true)
  if [[ -n "$lingering" ]]; then
    kill -INT $lingering 2>/dev/null || true; sleep 10
    kill -TERM $lingering 2>/dev/null || true
  fi
}

provider_ensure_fresh() {
  provider_stop
  provider_start
  provider_wait_ready
}

provider_shim_setup() {
  PIER_SHIM_DIR="${PIER_SHIM_DIR:-$(mktemp -d)}"
  cp "$SHIM_SRC" "$PIER_SHIM_DIR/sitecustomize.py"
  export DEEP_SWE_PIER_SHIM=1
  export DEEP_SWE_PIER_BASE_URL="${DEEP_SWE_PIER_BASE_URL:-http://host.docker.internal:${DS4_PORT}/v1}"
  export DEEP_SWE_DOCKER_EXTRA_HOST="host.docker.internal:host-gateway"
  export DEEP_SWE_DOCKER_EXTRA_HOST_ALIAS="host.docker.internal"
  export DEEP_SWE_PI_PROVIDER="splash"
  export DEEP_SWE_PI_CONTEXT_WINDOW="262144"
  export DEEP_SWE_PI_MAX_TOKENS="32768"
  export DEEP_SWE_PI_API="openai-responses"
  local pp="$PIER_SHIM_DIR"
  [[ -n "${PI_AGENT_DIR:-}" ]] && pp="$PIER_SHIM_DIR:$PI_AGENT_DIR"
  export PYTHONPATH="${pp}${PYTHONPATH:+:$PYTHONPATH}"
  echo "Shim loaded from: $PIER_SHIM_DIR/sitecustomize.py"
}
