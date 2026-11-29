#!/opt/homebrew/bin/bash
# Final chain (UNCENSOR_RESEARCH.md): after chain3 (PID given) has exited, run DeepSWE kombu on the two remaining
# candidates, U3 and U1b (3 seeds each, interleaved), plus one Q5 control, then serve Q5 for daily use.
set -uo pipefail
T=$(cd "$(dirname "$0")" && pwd)
while kill -0 "$1" 2>/dev/null; do sleep 10; done
KOMBU_TAG=final KOMBU_RUNS="U3 42,U1b 42,U1b 1729,U3 1729,U3 671425,U1b 671425,Q5 42" "$T/uncensor_night.sh" kombu2 daily
echo "CHAIN4 DONE $(date +%H:%M)"
