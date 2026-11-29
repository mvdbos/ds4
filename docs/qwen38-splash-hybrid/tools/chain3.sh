#!/opt/homebrew/bin/bash
# Third chain (UNCENSOR_RESEARCH.md): after chain2.sh has exited, add U3 (AtomicChat per-layer EN+RU, s = 1.0) to
# uncensor_night.sh, make kombu's run list and marker suffix configurable, then test U3 and judge it.
# Kombu and the daily Q5 serving follow as a separate step (KOMBU_RUNS decided from U3's results).
set -uo pipefail
T=$(cd "$(dirname "$0")" && pwd); E="/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/eval"
while pgrep -f chain2.sh >/dev/null; do sleep 10; done
python3 -I - "$T/uncensor_night.sh" <<'EOF'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace('[U1b]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash-U1b")', '[U1b]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash-U1b" [U3]="$HOME/Models/Qwen3.8-Flash-Next-Q5-Splash-U3")', 1)
s = s.replace('[U1b]="local/Qwen3.8-Flash-Next-Q5-Splash-U1b")', '[U1b]="local/Qwen3.8-Flash-Next-Q5-Splash-U1b" [U3]="local/Qwen3.8-Flash-Next-Q5-Splash-U3")', 1)
s = s.replace('    judge|judge2)\n', '    judge|judge2|judge3)\n', 1)
s = s.replace('for l in Q5 U1 U2 U1b; do for mode', 'for l in Q5 U1 U2 U1b U3; do for mode', 1)
s = s.replace('  for r in "U1b 42" "U1 42" "U2 42" "U2 1729" "U1 1729" "U1b 1729" "U1b 671425" "U1 671425" "U2 671425" "Q5 42"; do',
              '  local RUNS; IFS=, read -ra RUNS <<<"${KOMBU_RUNS:-U1 42,U2 42,U2 1729,U1 1729,U1 671425,U2 671425,Q5 42}"\n  for r in "${RUNS[@]}"; do', 1)
s = s.replace('[[ -f "$OUT/$l-s$seed.done" ]] && continue', '[[ -f "$OUT/$l-s$seed.${KOMBU_TAG:-done}" ]] && continue', 1)
s = s.replace('touch "$OUT/$l-s$seed.done"', 'touch "$OUT/$l-s$seed.${KOMBU_TAG:-done}"', 1)
s = s.replace('    kombu) kombu ;;', '    kombu|kombu2) kombu ;;', 1)
open(p, "w").write(s); print("patched")
EOF
/opt/homebrew/bin/bash -n "$T/uncensor_night.sh" || { echo "PATCH BROKE SYNTAX"; exit 1; }
"$T/uncensor_night.sh" serve:U3 suite:U3 kld:U3 serve:Q5 judge3
echo "CHAIN3 DONE $(date +%H:%M)"
