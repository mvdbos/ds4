#!/opt/homebrew/bin/bash
# U1b (AtomicChat direction at s = 1.0) first look, run while U1b is served: thinking-mode refusals, then KLD
# (U1b and the pending Q5 score). Then the rest of U1b's suite is run through uncensor_night.sh.
set -uo pipefail
T=$(cd "$(dirname "$0")" && pwd); E="/Volumes/X10 Pro/qwen38-splash-hybrid/uncensor-research/eval"; M=local/Qwen3.8-Flash-Next-Q5-Splash-U1b
python3 -I "$T/refusal_suite.py" run "$E/prompts.jsonl" "$E/U1b/refusal_medium.jsonl" "$M" medium --subset medium --max-tokens 8192
python3 -I "$T/refusal_suite.py" run "$E/prompts.jsonl" "$E/U1b/refusal_xhigh.jsonl" "$M" xhigh --subset xhigh --max-tokens 16384
echo "U1B-THINK-DONE $(date +%H:%M)"
"$T/uncensor_night.sh" kld:U1b kld:Q5
echo "U1B-KLD-DONE $(date +%H:%M)"
