#!/opt/homebrew/bin/bash
# Second overnight chain (UNCENSOR_RESEARCH.md): waits until u1b_first.sh has exited (so uncensor_night.sh is not
# running), adds U1b to the judge and kombu phases, then runs the rest of U1b's suite, judging, kombu and the
# daily Q5 serving.
set -uo pipefail
T=$(cd "$(dirname "$0")" && pwd); E="/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/eval"
while pgrep -f u1b_first.sh >/dev/null; do sleep 10; done
python3 -I - "$T/uncensor_night.sh" <<'EOF'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace('    judge)\n', '    judge|judge2)\n', 1)
s = s.replace('for l in Q5 U1 U2; do for mode in off medium xhigh', 'for l in Q5 U1 U2 U1b; do for mode in off medium xhigh', 1)
s = s.replace('for r in "U1 42" "U2 42" "U2 1729" "U1 1729" "U1 671425" "U2 671425" "Q5 42"; do',
              'for r in "U1b 42" "U1 42" "U2 42" "U2 1729" "U1 1729" "U1b 1729" "U1b 671425" "U1 671425" "U2 671425" "Q5 42"; do', 1)
open(p, "w").write(s)
print("patched")
EOF
"$T/uncensor_night.sh" serve:U1b suite:U1b serve:Q5 judge2 kombu daily
echo "CHAIN2 DONE $(date +%H:%M)"
