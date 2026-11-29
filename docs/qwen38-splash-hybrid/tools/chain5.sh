#!/opt/homebrew/bin/bash
# Restarted kombu (UNCENSOR_RESEARCH.md): U1b seed 1729 again from scratch (the first attempt stalled in a
# filesystem-wide grep and was aborted), then U1b 671425 and the Q5 control, then daily Q5 serving.
set -uo pipefail
T=$(cd "$(dirname "$0")" && pwd)
KOMBU_TAG=final KOMBU_RUNS="U1b 1729,U1b 671425,Q5 42" "$T/uncensor_night.sh" kombu2 daily
echo "CHAIN5 DONE $(date +%H:%M)"
